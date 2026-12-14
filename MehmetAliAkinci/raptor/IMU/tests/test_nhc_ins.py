"""Focused S3.1 tests of the NHC-aided ESKF (numpy): residual, Jacobian vs finite differences, frames, lever arm,
lateral / vertical isolation, gating, injection + covariance reset, PSD, synthetic straight / curved / rotational
motion, scheduling and validity checks, and S1/S2 equality when NHC is disabled. Deterministic (no random seeds
except fixed-seed white noise)."""
import math
import unittest

import tests.helpers  # noqa: F401

try:
    import numpy as np
except ImportError:          # the Pi may run without numpy: the updates need it, these tests skip
    np = None


def needs_numpy(cls):
    return unittest.skipIf(np is None, "numpy not installed")(cls)


def _profile(letter="B"):
    from calibration import profiles
    return profiles.load_profile(letter)


def _rot(roll, pitch, yaw):
    from algorithms.baseline_ins import quaternion as quat
    return np.array(quat.to_matrix(quat.from_euler(roll, pitch, yaw)))


def _expm(theta):
    from algorithms.baseline_ins import quaternion as quat
    return np.array(quat.to_matrix(quat.exp_rotation_vector(tuple(theta))))


# --- synthetic trajectories ------------------------------------------------------------------------------------------

class PivotTrajectory:
    """Rotation in place about a FIXED constraint point c at the origin; the IMU sits at -l_B from c (l_B = c - IMU,
    body frame), so it moves on a circle. Yaw psi(t) from a Scalar profile; level floor.
    p = -u, u = Rz(psi) l;  v = psi' (u_y, -u_x, 0);  a = -psi'' (-u_y, u_x, 0) + psi'^2 (u_x, u_y, 0)."""

    def __init__(self, duration_s, heading, lever_B, name="pivot"):
        self.duration_s, self.heading, self.l, self.name = float(duration_s), heading, lever_B, name

    def _u(self, t):
        psi = self.heading.value(t)
        c, s = math.cos(psi), math.sin(psi)
        lx, ly, lz = self.l
        return (c * lx - s * ly, s * lx + c * ly, lz)

    def position(self, t):
        u = self._u(t)
        return (-u[0], -u[1], -u[2])

    def velocity(self, t):
        u, d = self._u(t), self.heading.d1(t)
        return (d * u[1], -d * u[0], 0.0)

    def accel_nav(self, t):
        u, d, dd = self._u(t), self.heading.d1(t), self.heading.d2(t)
        return (dd * u[1] + d * d * u[0], -dd * u[0] + d * d * u[1], 0.0)

    def euler(self, t):
        return (0.0, 0.0, self.heading.value(t))

    def attitude(self, t):
        from analysis import synthetic_motion as sm
        return sm.rot_z(self.heading.value(t))

    def omega_body(self, t):
        return (0.0, 0.0, self.heading.d1(t))


def _drive(turn=math.pi / 2, accel_bias=(0.0, 0.0, 0.0), noise=False):
    """Stop (1 s) - accelerate to 0.5 m/s - cruise with a smooth turn (5-9 s) - stop at 19 s - rest. 30 s prefix."""
    from analysis import synthetic_motion as sm
    traj = sm.PlanarRobotTrajectory(20.0, sm.CruiseScalar(0.5, 1.0, 1.0, 18.0),
                                    sm.Scalar(ramps=((5.0, 4.0, turn),)) if turn else sm.ZERO)
    run = sm.sample(traj, prefix_s=30.0)
    if any(accel_bias):
        sm.add_bias(run, accel=accel_bias, from_tau=0.0)
    if noise:
        sm.add_white_noise(run, (0.006,) * 3, (6e-4,) * 3, seed=11)
    return run


def _navigate(run, cfg, pipeline_cls=None, sink=None, **kw):
    """(pipeline, integrated outputs) on the full raw path: raw -> ImuCalibrator profile B -> navigator."""
    from analysis import synthetic_motion as sm
    from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
    from algorithms.nhc_ins import NhcNavigationPipeline
    cls = pipeline_cls or NhcNavigationPipeline
    pipe = cls(_profile(), config=cfg, period_ns=run.period_ns, update_sink=sink, **kw)
    outs = []
    for raw in sm.raw_stream(run, _profile(), GYRO_OFFSET):
        o = pipe.process(raw)
        if o is not None and o.step in ("initial", "propagated", "propagated_gap"):
            outs.append(o)
    return pipe, outs


def _truth_k(run, out):
    return int(round(out.t_sensor_ns / run.period_ns))


def _body_velocity_error(run, out):
    """(v_est - v_true) expressed in the TRUE body frame (x forward, y left, z up)."""
    k = _truth_k(run, out)
    R = np.array(run.truth_R[k])
    return R.T @ (np.array(out.v) - np.array(run.truth_v[k]))


def _cfg(mode="nhc", **nhc):
    from algorithms.nhc_ins import load_config
    cfg = load_config(mode=mode)
    return cfg.with_nhc(**nhc) if nhc else cfg


# --- measurement model -----------------------------------------------------------------------------------------------

@needs_numpy
class MeasurementModel(unittest.TestCase):
    def setUp(self):
        self.C = _rot(0.1, -0.2, 2.3)
        self.v = np.array([0.4, -0.7, 0.05])
        self.w = np.array([0.03, -0.02, 0.6])
        self.l = np.array([-0.2, 0.05, -0.08])

    def test_residual_is_minus_body_lateral_and_vertical(self):
        from algorithms.nhc_ins.measurement import nhc_measurement
        meas, v_c = nhc_measurement(self.v, self.C, self.w, self.l, (1, 2), np.eye(2) * 0.01)
        expected = self.C.T @ self.v + np.cross(self.w, self.l)
        np.testing.assert_allclose(v_c, expected, atol=1e-15)
        np.testing.assert_allclose(meas.residual, -expected[1:], atol=1e-15)
        self.assertEqual(meas.labels, ("vy_body", "vz_body"))
        self.assertEqual(meas.H.shape, (2, 15))

    def test_jacobian_matches_central_finite_differences(self):
        from algorithms.nhc_ins.measurement import constraint_velocity, jacobian
        H = jacobian(self.v, self.C, self.l)
        h = 1e-6
        Hn = np.zeros((3, 15))
        for i in range(15):
            col = []
            for sgn in (1.0, -1.0):
                dx = np.zeros(15)
                dx[i] = sgn * h
                v = self.v + dx[3:6]
                C = _expm(dx[6:9]) @ self.C                 # global (left) attitude error, eskf.py convention
                w = self.w - dx[9:12]                       # w_true = w_cal - bg_ins - dbg
                col.append(constraint_velocity(v, C, w, self.l))
            Hn[:, i] = (col[0] - col[1]) / (2 * h)
        np.testing.assert_allclose(H, Hn, atol=1e-8)
        self.assertTrue(np.all(H[:, 0:3] == 0.0) and np.all(H[:, 12:15] == 0.0))

    def test_body_frame_transformation(self):
        from algorithms.nhc_ins.measurement import constraint_velocity
        # yaw 90 deg (x forward points north = +y of N): moving north is pure forward motion
        C = _rot(0.0, 0.0, math.pi / 2)
        np.testing.assert_allclose(constraint_velocity([0, 1.0, 0], C, [0, 0, 0], [0, 0, 0]), [1, 0, 0], atol=1e-15)
        # moving west at yaw 90 deg is pure LEFT (+y body) motion
        np.testing.assert_allclose(constraint_velocity([-1.0, 0, 0], C, [0, 0, 0], [0, 0, 0]), [0, 1, 0],
                                   atol=1e-15)
        # pitch up 30 deg moving forward along the body: no lateral / vertical body velocity at any heading
        for yaw in (0.0, 1.0, -2.5):
            C = _rot(0.0, math.radians(-30.0), yaw)       # Ry(pitch) with pitch < 0 = nose up (z up, y left)
            v_N = C @ np.array([0.8, 0.0, 0.0])
            vb = constraint_velocity(v_N, C, [0, 0, 0], [0, 0, 0])
            np.testing.assert_allclose(vb, [0.8, 0, 0], atol=1e-15)

    def test_lever_arm_compensation(self):
        from algorithms.nhc_ins.measurement import nhc_measurement
        # constraint point 0.15 m behind the IMU, yaw rate 1 rad/s: the IMU itself moves sideways at -w l_x
        l = np.array([-0.15, 0.0, 0.0])
        w = np.array([0.0, 0.0, 1.0])
        v_imu_B = np.array([0.3, 0.15, 0.0])
        C = _rot(0.0, 0.0, 0.7)
        meas, v_c = nhc_measurement(C @ v_imu_B, C, w, l, (1, 2), np.eye(2) * 1e-4)
        np.testing.assert_allclose(v_c, [0.3, 0.0, 0.0], atol=1e-15)          # compensated: constraint satisfied
        meas0, _ = nhc_measurement(C @ v_imu_B, C, w, [0, 0, 0], (1, 2), np.eye(2) * 1e-4)
        self.assertAlmostEqual(meas0.residual[0], -0.15, places=12)            # uncompensated: violated
        # gyro white noise entering through the lever arm: R += ([l x] Sg/dt [l x]^T)[A, A]
        Q = np.diag([1e-4, 2e-4, 3e-4])
        meas_q, _ = nhc_measurement(C @ v_imu_B, C, w, l, (1, 2), np.eye(2) * 1e-4, gyro_cov=Q)
        from algorithms.baseline_ins.covariance import skew
        L = skew(l)
        np.testing.assert_allclose(meas_q.R, np.eye(2) * 1e-4 + (L @ Q @ L.T)[1:, 1:], atol=1e-18)
        np.testing.assert_allclose(meas_q.H[:, 9:12], L[1:, :], atol=1e-15)

    def test_axis_selection_and_validation(self):
        from algorithms.nhc_ins.measurement import nhc_measurement
        for axes, row in (((1,), 1), ((2,), 2)):
            meas, v_c = nhc_measurement(self.v, self.C, self.w, self.l, axes, [[0.01]])
            self.assertEqual(meas.H.shape, (1, 15))
            self.assertAlmostEqual(meas.residual[0], -v_c[row], places=15)
        for bad in ((), (0,), (1, 3)):
            with self.assertRaises(ValueError):
                nhc_measurement(self.v, self.C, self.w, self.l, bad, np.eye(max(1, len(bad))))


# --- Kalman update on the S2 ErrorStateUpdater -----------------------------------------------------------------------

class _Cov:
    def __init__(self, P):
        self.P = P


@needs_numpy
class KalmanUpdate(unittest.TestCase):
    def _P(self):
        rng = np.random.default_rng(3)
        A = rng.normal(size=(15, 15)) * 0.05
        return A @ A.T + np.diag([1e-2] * 3 + [4e-2] * 3 + [1e-3] * 3 + [1e-6] * 3 + [1e-3] * 3)

    def test_lateral_vertical_isolation_and_forward_unconstrained(self):
        """Diagonal P, level attitude, IMU at the constraint point: a lateral-only update changes only vy; a
        vertical-only update only vz; the forward velocity error is never corrected (no information)."""
        from algorithms.nhc_ins.measurement import nhc_measurement
        from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater
        C = np.eye(3)
        v = np.array([0.5, 0.04, -0.03])
        for axes, changed in (((1,), 4), ((2,), 5)):
            P = np.diag([1.0] * 15)
            up = ErrorStateUpdater(_Cov(P.copy()))
            meas, _ = nhc_measurement(v, C, [0, 0, 0], [0, 0, 0], axes, [[0.05 ** 2]])
            res, dx = up.update(meas, 0, None)
            self.assertTrue(res.accepted)
            nz = set(np.flatnonzero(np.abs(dx) > 1e-15))
            # dtheta columns are C^T [v x]: the attitude also gets a (physical) correction, never dv_x or dp
            self.assertIn(changed, nz)
            self.assertNotIn(3, nz)
            self.assertFalse(nz & {0, 1, 2, 9, 10, 11, 12, 13, 14, 4 if changed == 5 else 5})
            self.assertEqual(up.cov.P[3, 3], 1.0)              # forward velocity variance untouched

    def test_innovation_gating(self):
        from algorithms.nhc_ins.config import chi2_quantile
        from algorithms.nhc_ins.measurement import nhc_measurement
        from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater
        self.assertAlmostEqual(chi2_quantile(0.9999, 1), 15.1367052, places=6)
        self.assertAlmostEqual(chi2_quantile(0.9999, 2), 18.4206807, places=6)
        P = self._P()
        up = ErrorStateUpdater(_Cov(P.copy()))
        meas, _ = nhc_measurement([0.0, 3.0, 0.0], np.eye(3), [0, 0, 0], [0, 0, 0], (1, 2), np.eye(2) * 0.0025)
        res, dx = up.update(meas, 0, chi2_quantile(0.9999, 2))
        self.assertFalse(res.accepted)
        self.assertEqual(res.reason, "gate")
        self.assertIsNone(dx)
        np.testing.assert_array_equal(up.cov.P, P)              # nothing changes on rejection

    def test_joseph_update_reset_and_psd(self):
        from algorithms.nhc_ins.measurement import nhc_measurement
        from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater
        from algorithms.baseline_ins.covariance import skew
        P = self._P()
        up = ErrorStateUpdater(_Cov(P.copy()))
        C = _rot(0.05, -0.02, 1.1)
        meas, _ = nhc_measurement([0.3, 0.2, 0.01], C, [0, 0, 0.4], [-0.1, 0.02, 0.0], (1, 2), np.eye(2) * 0.0025)
        res, dx = up.update(meas, 0, None)
        H, R = meas.H, meas.R
        K = P @ H.T @ np.linalg.inv(H @ P @ H.T + R)
        np.testing.assert_allclose(dx, K @ meas.residual, rtol=1e-10, atol=1e-14)
        IKH = np.eye(15) - K @ H
        Pj = IKH @ P @ IKH.T + K @ R @ K.T
        np.testing.assert_allclose(up.cov.P, 0.5 * (Pj + Pj.T), rtol=1e-9, atol=1e-15)
        up.reset(dx[6:9])
        G = np.eye(15)
        G[6:9, 6:9] += 0.5 * skew(dx[6:9])
        np.testing.assert_allclose(up.cov.P, G @ (0.5 * (Pj + Pj.T)) @ G.T, rtol=1e-9, atol=1e-15)
        self.assertTrue(up.check_psd())
        self.assertGreaterEqual(np.linalg.eigvalsh(up.cov.P).min(), -1e-12)


# --- configuration ---------------------------------------------------------------------------------------------------

@needs_numpy
class Configuration(unittest.TestCase):
    def test_modes_select_updates(self):
        from algorithms.nhc_ins import MODES, load_config
        expected = {"nhc": (True, False, False), "nhc_zupt": (True, True, False), "nhc_zaru": (True, False, True),
                    "nhc_zupt_zaru": (True, True, True), "baseline": (False, False, False),
                    "zupt": (False, True, False), "zaru": (False, False, True), "combined": (False, True, True)}
        self.assertEqual(set(MODES), set(expected))
        for mode, (n, z, r) in expected.items():
            cfg = load_config(mode=mode)
            self.assertEqual((cfg.nhc_enabled, cfg.aided.zupt_enabled, cfg.aided.zaru_enabled), (n, z, r), mode)
        self.assertEqual(load_config().mode, "nhc_zupt_zaru")
        self.assertEqual(load_config().status, "candidate")      # S3.2 status (configs/ins/nhc_ins.yaml, README, LOG)

    def test_strict_validation(self):
        import copy
        import yaml
        from algorithms.baseline_ins.config import InsConfigError
        from algorithms.nhc_ins.config import DEFAULT_CONFIG, parse_config
        data = yaml.safe_load(DEFAULT_CONFIG.read_text(encoding="utf-8"))
        parse_config(copy.deepcopy(data))
        for mutate in (lambda d: d["nhc"].update(unknown=1),
                       lambda d: d["nhc"]["lateral"].update(sigma_m_s=0.0),
                       lambda d: d["nhc"].update(lever_arm_m=[0.0, 0.0]),
                       lambda d: d["nhc"].update(gate_probability=1.0),
                       lambda d: d["nhc"].update(schedule="sometimes"),
                       lambda d: (d["nhc"]["lateral"].update(enabled=False),
                                  d["nhc"]["vertical"].update(enabled=False)),
                       lambda d: d.update(mode="nhc_only")):
            bad = copy.deepcopy(data)
            mutate(bad)
            with self.assertRaises(InsConfigError):
                parse_config(bad)


# --- navigator: injection, reset, scheduling, validity ---------------------------------------------------------------

@needs_numpy
class NavigatorIntegration(unittest.TestCase):
    def test_injection_and_covariance_reset_in_navigator(self):
        """First accepted NHC epoch of a run with a lateral accelerometer bias: the navigator injects exactly dx
        (v += dv, q <- Exp(dtheta) q, biases += ...) and resets P <- G P_joseph G^T."""
        from algorithms.baseline_ins import quaternion as quat
        from algorithms.baseline_ins.covariance import skew
        from algorithms.nhc_ins.measurement import nhc_measurement
        run = _drive(turn=0.0, accel_bias=(0.0, 0.03, 0.0))
        from algorithms.nhc_ins import NhcNavigationPipeline
        from analysis import synthetic_motion as sm
        from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
        cfg = _cfg("nhc")
        pipe = NhcNavigationPipeline(_profile(), config=cfg, period_ns=run.period_ns)
        nav = pipe.navigator
        captured = []
        orig = nav._nhc_epoch

        def wrapped(sample):
            before = (nav.covariance.P.copy(), np.array(nav.state.v), tuple(nav.state.q), tuple(nav.state.bg_ins),
                      tuple(nav.state.ba_ins), sample)
            ok = orig(sample)
            if ok and nav._nhc_res.accepted and len(captured) < 1 and np.linalg.norm(before[1]) > 0.2:
                captured.append((before, nav._nhc_res, nav.covariance.P.copy(), np.array(nav.state.v),
                                 tuple(nav.state.q), tuple(nav.state.ba_ins)))
            return ok
        nav._nhc_epoch = wrapped
        for raw in sm.raw_stream(run, _profile(), GYRO_OFFSET):
            pipe.process(raw)
            if captured:
                break
        self.assertTrue(captured, "no accepted NHC epoch while moving")
        (P0, v0, q0, bg0, ba0, sample), res, P1, v1, q1, ba1 = captured[0]
        w = np.array(sample.gyro_rad_s) - np.array(bg0)
        C0 = np.array(quat.to_matrix(q0))
        meas, _ = nhc_measurement(v0, C0, w, [0, 0, 0], (1, 2),
                                  np.diag(np.square(cfg.nhc.sigmas())) * cfg.nhc.inflation(0.1))
        H, R = meas.H, meas.R
        K = P0 @ H.T @ np.linalg.inv(H @ P0 @ H.T + R)
        dx = K @ meas.residual
        np.testing.assert_allclose(res.residual, meas.residual, atol=1e-12)
        np.testing.assert_allclose(v1, v0 + dx[3:6], atol=1e-12)
        q_exp = quat.normalize(quat.multiply(quat.exp_rotation_vector(tuple(dx[6:9])), q0))
        np.testing.assert_allclose(q1, q_exp, atol=1e-12)
        np.testing.assert_allclose(ba1, np.array(ba0) + dx[12:15], atol=1e-12)
        IKH = np.eye(15) - K @ H
        Pj = IKH @ P0 @ IKH.T + K @ R @ K.T
        Pj = 0.5 * (Pj + Pj.T)
        G = np.eye(15)
        G[6:9, 6:9] += 0.5 * skew(dx[6:9])
        np.testing.assert_allclose(P1, G @ Pj @ G.T, rtol=1e-8, atol=1e-16)
        # the update reduced the body lateral velocity of the estimate (it does not overwrite it)
        vb0, vb1 = C0.T @ v0, np.array(quat.to_matrix(q1)).T @ v1
        self.assertLess(abs(vb1[1]), abs(vb0[1]))
        self.assertNotEqual(vb1[1], 0.0)

    def test_schedule_defer_to_zupt_and_always(self):
        run = _drive(turn=0.0)
        pipe, _ = _navigate(run, _cfg("nhc_zupt"))
        nav = pipe.navigator
        self.assertGreater(nav.aid_counts["zupt_accepted"], 0)
        self.assertGreater(nav.nhc_skips.get("schedule_stationary", 0), 0)
        self.assertEqual(nav.aid_counts["nhc_due"],
                         nav.aid_counts["nhc_accepted"] + nav.aid_counts["nhc_rejected"] + nav.aid_counts["nhc_skipped"])
        pipe2, _ = _navigate(run, _cfg("nhc_zupt", schedule="always"))
        self.assertEqual(pipe2.navigator.nhc_skips.get("schedule_stationary", 0), 0)
        # NHC-only: the detector never defers (no ZUPT enabled)
        pipe3, _ = _navigate(run, _cfg("nhc"))
        self.assertEqual(pipe3.navigator.aid_counts["nhc_skipped"], 0)

    def test_validity_checks_skip_epochs(self):
        from analysis import synthetic_motion as sm
        run = sm.sample(PivotTrajectory(6.0, sm.Scalar(ramps=((1.0, 3.0, math.pi / 2),)), (0.0, 0.0, 0.0)),
                        prefix_s=30.0)                       # peak yaw rate 60 deg/s
        pipe, outs = _navigate(run, _cfg("nhc", max_yaw_rate_rad_s=math.radians(30.0)))
        skips = pipe.navigator.nhc_skips
        self.assertGreater(skips.get("yaw_rate", 0), 0)
        self.assertTrue(any(o.nhc is not None and o.nhc.reason == "skip:yaw_rate" for o in outs))
        # specific-force norm check: the forward acceleration ramp changes |f| by up to 0.0127 m/s^2
        pipe2, _ = _navigate(_drive(turn=0.0), _cfg("nhc", max_accel_norm_deviation_m_s2=0.005))
        self.assertGreater(pipe2.navigator.nhc_skips.get("accel_norm", 0), 0)

    def test_custom_covariance_hook(self):
        """Extension point for S3.2 adaptive covariance: called with the constraint-point body velocity and the
        corrected rate / specific force; its R is used."""
        calls = []

        def huge(cfg, interval_s, v_c, w_B, f_B):
            calls.append((np.array(v_c), w_B, f_B))
            return np.eye(len(cfg.axes)) * 1e6
        run = _drive(turn=0.0, accel_bias=(0.0, 0.03, 0.0))
        pipe, outs = _navigate(run, _cfg("nhc"), nhc_covariance=huge)
        base, outs0 = _navigate(run, _cfg("baseline"))
        self.assertTrue(calls and calls[0][0].shape == (3,))
        self.assertLess(np.max(np.abs(np.array(outs[-1].p) - np.array(outs0[-1].p))), 0.05)


# --- synthetic motion ------------------------------------------------------------------------------------------------

@needs_numpy
class SyntheticMotion(unittest.TestCase):
    def test_exact_motion_is_not_disturbed(self):
        """Noise-free straight and curved driving: the constraint holds exactly, NHC corrections are ~0 and the
        FORWARD motion is reproduced (no artificial forward constraint)."""
        from analysis import synthetic_motion as sm
        for turn in (0.0, math.pi / 2):
            run = _drive(turn=turn)
            pipe, outs = _navigate(run, _cfg("nhc"))
            err = sm.compare(run, outs)
            self.assertLess(err["max"]["position_m"], 2e-3, turn)
            self.assertLess(err["max"]["velocity_m_s"], 1e-3, turn)
            self.assertEqual(pipe.navigator.aid_counts["nhc_rejected"], 0)
            self.assertGreater(pipe.navigator.aid_counts["nhc_accepted"], 150)
            self.assertEqual(pipe.navigator.aid_counts["psd_violations"], 0)

    def test_lateral_bias_straight_and_curved(self):
        """Body-y accelerometer bias 0.03 m/s^2 (outside the stationary calibration): without NHC the lateral body
        velocity error grows; with NHC it stays bounded while the forward error is not forced to zero."""
        for turn in (0.0, math.pi / 2):
            run = _drive(turn=turn, accel_bias=(0.0, 0.03, 0.0))
            _, base = _navigate(run, _cfg("baseline"))
            # S3.1 condition sigma 0.05 m/s (pinned): with the S3.2 value 0.02 m/s tuned for nhc_zupt_zaru, the
            # NHC-only position error of this P0-inconsistent step bias on the curve is no better than the baseline
            # (4.45 vs 4.48 m; measured 2026-12-13, README "Limitations")
            pipe, nhc = _navigate(run, _cfg("nhc", sigma_lateral_m_s=0.05, sigma_vertical_m_s=0.05))
            lat_base = max(abs(_body_velocity_error(run, o)[1]) for o in base)
            lat_nhc = max(abs(_body_velocity_error(run, o)[1]) for o in nhc)
            vert_nhc = max(abs(_body_velocity_error(run, o)[2]) for o in nhc)
            # measured 2026-12-13: baseline 0.60 / 0.40 m/s, NHC 0.072 / 0.067 m/s (straight / curved)
            self.assertGreater(lat_base, 0.3, turn)
            self.assertLess(lat_nhc, 0.1, turn)
            self.assertLess(vert_nhc, 0.03, turn)
            e_base = np.linalg.norm(np.array(base[-1].p) - (np.array(run.truth_p[_truth_k(run, base[-1])]) -
                                                            np.array(run.truth_p[run.nav_start_index])))
            e_nhc = np.linalg.norm(np.array(nhc[-1].p) - (np.array(run.truth_p[_truth_k(run, nhc[-1])]) -
                                                          np.array(run.truth_p[run.nav_start_index])))
            self.assertLess(e_nhc, 0.6 * e_base, turn)
            nav = pipe.navigator
            self.assertEqual(nav.aid_counts["psd_violations"], 0)
            self.assertGreaterEqual(nav.updater.min_eig_relative, -1e-9)

    def test_rotation_in_place_with_lever_arm(self):
        """Pivot about a constraint point 0.15 m behind the IMU (yaw rate up to 60 deg/s): with the true lever
        arm the constraint holds (tiny NIS, truth reproduced); with the zero lever arm the IMU's sideways motion
        w x l violates it (large residuals)."""
        from analysis import synthetic_motion as sm
        lever = (-0.15, 0.0, 0.0)
        run = sm.sample(PivotTrajectory(6.0, sm.Scalar(ramps=((1.0, 3.0, math.pi / 2),)), lever), prefix_s=30.0)
        pipe, outs = _navigate(run, _cfg("nhc", lever_arm_m=lever))
        err = sm.compare(run, outs)
        self.assertLess(err["max"]["position_m"], 2e-3)
        nis = [o.nhc.nis for o in outs if o.nhc is not None and o.nhc.accepted]
        self.assertGreater(len(nis), 50)
        self.assertLess(max(nis), 1e-2)
        res = [abs(o.nhc.residual[0]) for o in outs if o.nhc is not None and o.nhc.residual is not None]
        self.assertLess(max(res), 2e-3)
        pipe0, outs0 = _navigate(run, _cfg("nhc"))
        res0 = [abs(o.nhc.residual[0]) for o in outs0 if o.nhc is not None and o.nhc.residual is not None]
        self.assertGreater(max(res0), 0.1)


# --- S1 / S2 compatibility -------------------------------------------------------------------------------------------

@needs_numpy
class S2Compatibility(unittest.TestCase):
    def test_nhc_disabled_equals_s2_and_s1(self):
        from algorithms.baseline_ins.navigator import NavigationPipeline
        from algorithms.baseline_ins.state import OUTPUT_HEADER
        from algorithms.nhc_ins import NHC_COLUMNS, NhcNavigationPipeline
        from algorithms.zupt_zaru_ins import AIDED_HEADER, AidedNavigationPipeline, load_config as load_s2
        from analysis import synthetic_motion as sm
        from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
        run = _drive(turn=math.pi / 2, accel_bias=(0.0, 0.03, 0.0), noise=True)
        raws = list(sm.raw_stream(run, _profile(), GYRO_OFFSET))
        n_s2 = len(AIDED_HEADER)
        for mode in ("baseline", "zupt", "zaru", "combined"):
            s3 = _cfg(mode)
            a = AidedNavigationPipeline(_profile(), config=load_s2(mode=mode), period_ns=run.period_ns)
            b = NhcNavigationPipeline(_profile(), config=s3, period_ns=run.period_ns)
            s1 = NavigationPipeline(_profile(), config=load_s2().base, covariance=True,
                                    period_ns=run.period_ns) if mode == "baseline" else None
            n = 0
            for raw in raws:
                oa, ob = a.process(raw), b.process(raw)
                o1 = s1.process(raw) if s1 is not None else None
                if oa is None:
                    self.assertIsNone(ob)
                    continue
                ra, rb = oa.as_row(), ob.as_row()
                self.assertEqual(ra, rb[:n_s2], mode)
                self.assertEqual(rb[n_s2:], [""] * len(NHC_COLUMNS))
                if s1 is not None:
                    self.assertEqual(o1.as_row(), rb[:len(OUTPUT_HEADER)])
                n += 1
            self.assertGreater(n, 1000)
            self.assertEqual(b.navigator.aid_counts["nhc_due"], 0)
            if mode in ("zupt", "combined"):
                self.assertGreater(a.navigator.aid_counts["zupt_accepted"], 0)


if __name__ == "__main__":
    unittest.main()
