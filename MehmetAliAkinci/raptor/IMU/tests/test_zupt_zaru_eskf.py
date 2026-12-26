"""Error-state measurement updates of the S2 INS (numpy): Jacobians by finite differences, Joseph update, gain,
gating, Schmidt consider states, reset Jacobian, PSD, unobservable states, observability rank."""
import math
import unittest

import tests.helpers  # noqa: F401

try:
    import numpy as np
except ImportError:          # the Pi may run without numpy: the updates need it, these tests skip
    np = None


def needs_numpy(cls):
    return unittest.skipIf(np is None, "numpy not installed")(cls)


class Cov:
    def __init__(self, P):
        self.P = P


def random_P(seed=0, scale=None):
    rng = np.random.default_rng(seed)
    A = rng.normal(size=(15, 15))
    s = np.array(scale if scale is not None else [1.0] * 3 + [0.1] * 3 + [0.01] * 3 + [1e-3] * 3 + [0.03] * 3)
    return (A @ A.T / 15 + np.eye(15) * 0.1) * np.outer(s, s)


def inject(state, dx):
    """Navigator injection convention: additive p, v, biases; q <- Exp(dtheta) (x) q (global left)."""
    from algorithms.baseline_ins import quaternion as quat
    p, v, q, bg, ba = state
    q2 = quat.normalize(quat.multiply(quat.exp_rotation_vector(tuple(dx[6:9])), q))
    return (p + dx[0:3], v + dx[3:6], q2, bg + dx[9:12], ba + dx[12:15])


@needs_numpy
class JacobianTests(unittest.TestCase):
    def setUp(self):
        from algorithms.baseline_ins import quaternion as quat
        self.state = (np.array([1.0, -2.0, 0.3]), np.array([0.2, -0.1, 0.05]),
                      quat.normalize((0.9, 0.1, -0.2, 0.3)), np.array([1e-3, -2e-3, 5e-4]),
                      np.array([0.02, -0.01, 0.03]))

    def numeric_H(self, h, eps=1e-6):
        h0 = np.asarray(h(self.state))
        cols = []
        for i in range(15):
            d = np.zeros(15)
            d[i] = eps
            cols.append((np.asarray(h(inject(self.state, d))) - h0) / eps)
        return np.array(cols).T

    def test_zupt_jacobian(self):
        from algorithms.zupt_zaru_ins.eskf import zupt_measurement
        H = zupt_measurement(tuple(self.state[1]), np.eye(3)).H
        np.testing.assert_allclose(self.numeric_H(lambda s: s[1]), H, atol=1e-8)
        m = zupt_measurement(tuple(self.state[1]), np.eye(3))
        np.testing.assert_allclose(m.residual, -self.state[1])

    def test_zaru_jacobian_and_residual(self):
        from algorithms.zupt_zaru_ins.eskf import zaru_measurement
        H = zaru_measurement((0, 0, 0), tuple(self.state[3]), np.eye(3)).H
        np.testing.assert_allclose(self.numeric_H(lambda s: s[3]), H, atol=1e-8)
        # z = mean CALIBRATED rate (residual correction not applied): at rest it equals the true residual bias;
        # r = z - bg_ins = dbg (not z - 2 bg_ins: no double subtraction)
        bg_true = self.state[3] + np.array([1e-4, -1e-4, 2e-4])
        m = zaru_measurement(tuple(bg_true), tuple(self.state[3]), np.eye(3))
        np.testing.assert_allclose(m.residual, bg_true - self.state[3], atol=1e-15)

    def test_reset_jacobian_finite_difference(self):
        """New attitude error after injecting dtheta_hat: Log(Exp(dtheta_hat + e) Exp(-dtheta_hat)) ~ G e,
        G = I + 1/2 [dtheta_hat x] (to first order in dtheta_hat)."""
        from algorithms.baseline_ins import quaternion as quat
        from algorithms.baseline_ins.covariance import skew
        for dth in (np.array([0.01, -0.02, 0.015]), np.array([0.05, 0.0, -0.03])):
            G = np.eye(3) + 0.5 * skew(dth)

            def new_err(e):
                q = quat.multiply(quat.exp_rotation_vector(tuple(dth + e)), quat.exp_rotation_vector(tuple(-dth)))
                w, x, y, z = q
                n = math.sqrt(x * x + y * y + z * z)
                ang = 2 * math.atan2(n, w)
                return np.array([x, y, z]) * (ang / n if n > 0 else 2.0)
            J = np.array([(new_err(np.eye(3)[i] * 1e-7) - new_err(-np.eye(3)[i] * 1e-7)) / 2e-7 for i in range(3)]).T
            # residual is second order in |dtheta|
            self.assertLess(np.max(np.abs(J - G)), 0.2 * float(dth @ dth) + 1e-7)
            self.assertGreater(np.max(np.abs(J - np.eye(3))), 0.4 * np.max(np.abs(0.5 * skew(dth))))


@needs_numpy
class UpdateTests(unittest.TestCase):
    def test_tilt_only_uses_constrained_joseph_gain_for_one_update(self):
        from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater, zaru_measurement, zupt_measurement
        for meas in (zupt_measurement((.5, -.2, .1), np.eye(3) * .001),
                     zaru_measurement((.002, -.001, .003), (0, 0, 0), np.eye(3) * 1e-6)):
            with self.subTest(measurement=meas.name):
                P = random_P(19)
                cov = Cov(P.copy())
                up = ErrorStateUpdater(cov)
                normal, full = ErrorStateUpdater(Cov(P.copy())).update(meas)
                result, dx = up.update(meas, tilt_only=True)
                self.assertTrue(result.accepted)
                self.assertEqual(normal.nis, result.nis)
                self.assertNotEqual(full[8], 0.0)
                self.assertEqual(dx[8], 0.0)
                self.assertGreater(np.linalg.norm(dx[6:8]), 0.0)
                np.testing.assert_allclose(np.delete(dx, 8), np.delete(full, 8))
                H, R = meas.H, meas.R
                K = P @ H.T @ np.linalg.inv(H @ P @ H.T + R)
                K[8] = 0
                A = np.eye(15) - K @ H
                np.testing.assert_allclose(cov.P, A @ P @ A.T + K @ R @ K.T, atol=1e-14)
                self.assertEqual(cov.P[8, 8], P[8, 8])
                self.assertTrue(up.check_psd())
                # A later unrestricted measurement on this updater must still correct yaw.
                _, later = up.update(meas)
                self.assertNotEqual(later[8], 0.0)

    def test_joseph_equals_standard_form_for_the_optimal_gain(self):
        from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater, zupt_measurement
        P = random_P(1)
        cov = Cov(P.copy())
        R = np.eye(3) * 1e-4
        res, dx = ErrorStateUpdater(cov).update(zupt_measurement((0.1, -0.05, 0.02), R), 0, None)
        self.assertTrue(res.accepted)
        H = zupt_measurement((0, 0, 0), R).H
        S = H @ P @ H.T + R
        K = P @ H.T @ np.linalg.inv(S)
        np.testing.assert_allclose(cov.P, (np.eye(15) - K @ H) @ P, atol=1e-12)
        np.testing.assert_allclose(dx, K @ np.array([-0.1, 0.05, -0.02]), atol=1e-12)
        self.assertAlmostEqual(res.nis, float(np.array([-0.1, 0.05, -0.02]) @ np.linalg.solve(S, [-0.1, 0.05, -0.02])))
        np.testing.assert_allclose(cov.P, cov.P.T, atol=0)
        self.assertGreater(np.linalg.eigvalsh(cov.P).min(), 0)

    def test_gate_rejects_without_changing_anything(self):
        from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater, zupt_measurement
        P = random_P(2) * 1e-4
        cov = Cov(P.copy())
        up = ErrorStateUpdater(cov)
        res, dx = up.update(zupt_measurement((1.0, 0.0, 0.0), np.eye(3) * 1e-6), 5, 21.108)
        self.assertFalse(res.accepted)
        self.assertEqual(res.reason, "gate")
        self.assertIsNone(dx)
        self.assertGreater(res.nis, 21.108)
        np.testing.assert_array_equal(cov.P, P)
        res, dx = up.update(zupt_measurement((1.0, 0.0, 0.0), np.eye(3) * 1e-6), 6, None)
        self.assertTrue(res.accepted)

    def test_non_positive_definite_innovation_is_rejected(self):
        from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater, zupt_measurement
        cov = Cov(np.zeros((15, 15)))
        res, dx = ErrorStateUpdater(cov).update(zupt_measurement((0.1, 0, 0), np.zeros((3, 3))), 0, None)
        self.assertFalse(res.accepted)
        self.assertTrue(res.reason.startswith("numerical"))

    def test_consider_states_get_no_correction(self):
        from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater, zupt_measurement
        P = random_P(3)
        mask = np.ones(15, dtype=bool)
        mask[12:15] = False                   # accelerometer bias as Schmidt consider states
        cov = Cov(P.copy())
        res, dx = ErrorStateUpdater(cov, mask).update(zupt_measurement((0.1, 0.2, -0.1), np.eye(3) * 1e-3), 0, None)
        np.testing.assert_array_equal(dx[12:15], 0.0)
        np.testing.assert_allclose(cov.P[12:15, 12:15], P[12:15, 12:15], atol=1e-14)
        self.assertGreater(np.linalg.eigvalsh(cov.P).min(), 0)

    def test_unobservable_position_and_yaw_do_not_collapse(self):
        """Uncorrelated with the measured states, position and yaw covariance are exactly unchanged by ZUPT/ZARU."""
        from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater, zaru_measurement, zupt_measurement
        P = np.diag([4.0, 4.0, 1.0, 0.01, 0.01, 0.01, 1e-4, 1e-4, 1e-2, 1e-6, 1e-6, 1e-6, 1e-3, 1e-3, 1e-3])
        cov = Cov(P.copy())
        up = ErrorStateUpdater(cov)
        for _ in range(50):
            up.update(zupt_measurement((0.0, 0.0, 0.0), np.eye(3) * 1e-4), 0, None)
            up.update(zaru_measurement((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), np.eye(3) * 1e-8), 0, None)
        np.testing.assert_allclose(np.diag(cov.P)[[0, 1, 2, 8]], np.diag(P)[[0, 1, 2, 8]], rtol=0, atol=1e-15)
        self.assertLess(cov.P[4, 4], P[4, 4] * 0.1)

    def test_psd_after_many_updates_and_resets(self):
        from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater, zupt_measurement
        cov = Cov(random_P(4))
        up = ErrorStateUpdater(cov)
        rng = np.random.default_rng(4)
        for k in range(300):
            res, dx = up.update(zupt_measurement(tuple(rng.normal(0, 0.01, 3)), np.eye(3) * 1e-8), k, None)
            up.reset(dx[6:9])
            self.assertTrue(up.check_psd())
        self.assertGreaterEqual(up.min_eig_relative, -1e-9)

    def test_velocity_inflation_keeps_psd_and_lets_the_update_pass(self):
        from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater, zupt_measurement
        cov = Cov(random_P(5) * 1e-6)
        up = ErrorStateUpdater(cov)
        m = zupt_measurement((0.4, 0.0, 0.0), np.eye(3) * 1e-4)
        res, _ = up.update(m, 0, 21.108)
        self.assertEqual(res.reason, "gate")
        up.inflate_velocity(res.residual)
        res2, dx = up.update(m, 0, 21.108)
        self.assertTrue(res2.accepted)
        self.assertLess(res2.nis, 3.0 + 1e-9)
        self.assertTrue(up.check_psd())
        self.assertEqual(up.summary()["velocity_recoveries"], 1)

    def test_generic_measurement_interface(self):
        """A later aiding source (e.g. NHC) only has to provide z, h, H, R: here a 1-D lateral velocity."""
        from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater, Measurement
        H = np.zeros((1, 15))
        H[0, 4] = 1.0
        m = Measurement("lateral_velocity", np.array([0.0]), np.array([0.05]), H, np.array([[1e-4]]), ("vy",))
        cov = Cov(random_P(6))
        up = ErrorStateUpdater(cov)
        res, dx = up.update(m, 0, 6.63)
        self.assertTrue(res.accepted)
        self.assertEqual(res.dim, 1)
        self.assertEqual(up.summary()["updates"]["lateral_velocity"]["accepted"], 1)


@needs_numpy
class ObservabilityTests(unittest.TestCase):
    def test_ranks_match_theory(self):
        from analysis.aided_evaluation.observability import study
        cases = study()["cases"]
        expected = {"static_level_zupt": 8, "static_level_zaru": 3, "static_level_zupt_zaru": 9,
                    "two_stops_90deg_yaw_zupt_zaru": 11}
        for name, rank in expected.items():
            self.assertEqual(cases[name]["rank"], rank, name)
        for name, c in cases.items():
            self.assertTrue(c["theory_spans_null_space"], name)
            if "zupt" in name:
                for d in ("position_x", "position_y", "position_z", "yaw"):
                    self.assertTrue(c["theoretical_unobservable_directions"][d], (name, d))


if __name__ == "__main__":
    unittest.main()
