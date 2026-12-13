"""Focused S3.2 tests: NEES-spike cause (prior model), adaptive NHC covariance, stationary-detector refinements
(startup norm reference, bounded f_ref adaptation), ZUPT speed guard, S2 preservation with the refinements off,
synthetic vehicle trajectory kinematics, CLI and the simulated live session (bit-for-bit replay). Deterministic."""
import csv
from dataclasses import replace
import math
from pathlib import Path
import tempfile
import unittest

import tests.helpers  # noqa: F401
from tests.helpers import FakeClock

try:
    import numpy as np
except ImportError:          # the updates need numpy: these tests skip without it
    np = None


def needs_numpy(cls):
    return unittest.skipIf(np is None, "numpy not installed")(cls)


def _profile(letter="B"):
    from calibration import profiles
    return profiles.load_profile(letter)


def _simulate(run, cfg, keep=None):
    from analysis.nhc_evaluation.study import simulate
    return simulate(run, cfg, P_every=keep)


@needs_numpy
class NeesSpikeCause(unittest.TestCase):
    def test_step_bias_after_alignment_causes_the_spike_p0_consistent_bias_does_not(self):
        """S3.1 probe: a 0.03 m/s^2 lateral accelerometer bias as a STEP at the first navigation epoch (after the
        alignment) gives a large early velocity NEES; the same bias present during the alignment (the P0 model)
        does not. Same trajectory, same filter, no covariance change."""
        from analysis.nhc_evaluation.study import Study
        res = Study(progress=lambda *a: None).nees_diagnosis()
        step, p0 = res["bias_step_at_navigation_start"], res["bias_present_during_alignment"]
        self.assertGreater(step["velocity_nees_max"], 30.0)
        self.assertLess(p0["velocity_nees_max"], 7.81)          # chi-square 3 dof, 95 %


@needs_numpy
class AdaptiveCovariance(unittest.TestCase):
    def _cov(self, **kw):
        from algorithms.nhc_ins import load_config
        from algorithms.nhc_ins.navigator import InnovationAdaptiveCovariance
        cfg = load_config().with_nhc(adaptive=True, adaptive_window_epochs=4, **kw).nhc
        return cfg, InnovationAdaptiveCovariance(cfg)

    def test_bounded_causal_matching(self):
        from algorithms.zupt_zaru_ins.eskf import UpdateResult
        cfg, cov = self._cov(adaptive_max_scale=10.0)
        R0 = cov(cfg, 0.1)
        np.testing.assert_allclose(R0, np.diag(np.square(cfg.sigmas())))
        hph = np.array([1e-4, 1e-4])
        for r in ([0.3, 0.0], [0.3, 0.0], [0.3, 0.0]):           # 3 of 4: still R0 (causal warm-up)
            cov.observe(UpdateResult("nhc", 0, True, "accepted", np.array(r), hph + np.diag(R0), 1.0, None, 2), R0)
            np.testing.assert_allclose(cov(cfg, 0.1), R0)
        cov.observe(UpdateResult("nhc", 0, True, "accepted", np.array([0.3, 0.0]), hph + np.diag(R0), 1.0, None, 2),
                    R0)
        R = cov(cfg, 0.1)
        self.assertAlmostEqual(R[0, 0], 10.0 * R0[0, 0])         # 0.09 - 1e-4 >> 10 R0: upper bound
        self.assertAlmostEqual(R[1, 1], R0[1, 1])                 # below R0: lower bound
        self.assertEqual(R[0, 1], 0.0)
        cov.reset()
        np.testing.assert_allclose(cov(cfg, 0.1), R0)

    def test_skip_without_innovation_is_ignored_and_navigator_uses_it(self):
        from algorithms.zupt_zaru_ins.eskf import UpdateResult
        cfg, cov = self._cov()
        cov.observe(UpdateResult("nhc", 0, False, "skip:yaw_rate", np.zeros(2), None, math.nan, None, 2), None)
        self.assertEqual(len(cov.samples), 0)
        from analysis.nhc_evaluation import scenarios as NS
        from algorithms.nhc_ins import load_config
        sc = NS.build_all(NS.DEV_SEED_BASE, ("V2",))[0]
        from analysis.nhc_evaluation.study import scenario_cfg
        outs, pipe, _, _ = _simulate(sc.run, scenario_cfg(load_config().with_nhc(adaptive=True), sc))
        md = pipe.navigator.metadata()["nhc"]
        self.assertEqual(md["covariance_model"], "innovation_adaptive_covariance")
        self.assertGreater(md["adaptive"]["epochs_with_R_above_R0"], 0)    # the slip windows raise R
        self.assertEqual(pipe.navigator.aid_counts["psd_violations"], 0)


@needs_numpy
class DetectorRefinements(unittest.TestCase):
    def _det(self, **changes):
        from algorithms.zupt_zaru_ins import load_config
        from algorithms.zupt_zaru_ins.detector import StationaryDetector
        cfg = load_config().detector
        return StationaryDetector(replace(cfg, **changes), 9.80665, 10_000_000)

    def _samples(self, scale, n=600, drift=0.0):
        from calibration.interface import CalibratedImuSample
        rng = np.random.default_rng(3)
        out = []
        for k in range(n):
            f = np.array([0.0, 0.0, 9.80665 * scale]) + rng.normal(0, 0.003, 3)
            f[0] += drift * k / 100.0
            w = rng.normal(0, 2e-4, 3)
            out.append(CalibratedImuSample(sample_id=k, t_sensor_ns=k * 10_000_000, t_host_ns=None, dt_s=0.01,
                                           accel_raw_m_s2=tuple(f), gyro_raw_rad_s=tuple(w), accel_m_s2=tuple(f),
                                           gyro_rad_s=tuple(w), temperature_c=25.0, profile_id="test",
                                           calibration_status="test", sensor_frame="body", output_frame="body"))
        return out

    def test_startup_norm_reference_removes_static_scale_error(self):
        """|f| = 1.006 g at rest (0.059 m/s^2 above g, above the 0.042 entry threshold): the S2 detector never
        declares STATIONARY; with norm_reference = startup and g_ref = the startup |mean f| it does."""
        s = self._samples(1.006)
        d2 = self._det()
        self.assertFalse(any(d2.update(x).stationary for x in s))
        d3 = self._det(norm_reference="startup")
        d3.set_norm_reference(9.80665 * 1.006)
        self.assertTrue(any(d3.update(x).stationary for x in s))
        d4 = self._det()                                    # gravity reference: set_norm_reference is ignored
        d4.set_norm_reference(9.80665 * 1.006)
        self.assertEqual(d4.g_ref, 9.80665)

    def test_bounded_reference_adaptation(self):
        """Slow drift of f_x (0.01 m/s^2 per s) during a long stop: with the fixed entry reference the stop is split
        by accel_change exits; the low-pass reference (tau 1 s: lag = drift rate x tau = 0.01 m/s^2, below the
        0.022 m/s^2 exit threshold) follows it; the bound caps the total change."""
        s = self._samples(1.0, n=3000, drift=0.01)
        fixed = self._det()
        exits_fixed = sum(fixed.update(x).transition == "exit" for x in s)
        adapt = self._det(reference_tau_s=1.0, reference_max_drift_m_s2=1.0)
        exits_adapt = sum(adapt.update(x).transition == "exit" for x in s)
        self.assertGreater(exits_fixed, 0)
        self.assertEqual(exits_adapt, 0)
        bounded = self._det(reference_tau_s=1.0, reference_max_drift_m_s2=0.05)
        for x in s:
            bounded.update(x)
            if bounded.f_ref is not None:
                self.assertLessEqual(math.dist(bounded.f_ref, bounded.f_ref_entry), 0.05 + 1e-12)
        self.assertGreater(bounded.counts["reference_drift_limited"], 0)

    def test_navigator_sets_startup_reference_and_s2_default_is_unchanged(self):
        from algorithms.zupt_zaru_ins import AidedNavigationPipeline, load_config
        from analysis.aided_evaluation import scenarios as S2
        from analysis.aided_evaluation.synthetic_eval import GYRO_OFFSET
        from analysis import synthetic_motion as sm
        sc = S2.build_all(("09a",))[0]
        raws = list(sm.raw_stream(sc.run, _profile(), GYRO_OFFSET))
        cfg = load_config()
        self.assertEqual(cfg.detector.norm_reference, "gravity")
        self.assertIsNone(cfg.detector.reference_tau_s)
        ref = cfg.with_overrides(detector=replace(cfg.detector, norm_reference="startup"))
        pipe = AidedNavigationPipeline(_profile(), config=ref, period_ns=sc.run.period_ns)
        for r in raws[:4000]:
            pipe.process(r)
        g_ref = pipe.navigator.detector.g_ref
        self.assertNotEqual(g_ref, 9.80665)
        self.assertLess(abs(g_ref - 9.80665), 0.1)


@needs_numpy
class SpeedGuard(unittest.TestCase):
    def test_guard_blocks_false_zupt_in_cruise_and_keeps_true_stops(self):
        """17b (constant 0.5 m/s cruise, IMU samples identical to rest): S2 policy ZUPTs freeze the robot; the guard
        refuses them. Square with stops (C1): true stops still get ZUPTs."""
        from algorithms.nhc_ins import load_config
        from analysis.aided_evaluation import scenarios as S2
        from analysis.nhc_evaluation import scenarios as NS
        from analysis.nhc_evaluation.study import score
        cfg = load_config(mode="nhc_zupt_zaru")
        sc = S2.build_all(("17b",))[0]
        s2pol = cfg.with_zupt(speed_guard_m_s=None, recovery_after_s=1.0)
        guard = cfg.with_zupt(speed_guard_m_s=0.2, speed_guard_max_s=None)       # never released: 60 s false stop
        o1, p1, u1, _ = _simulate(sc.run, s2pol)
        o2, p2, u2, _ = _simulate(sc.run, guard)
        m1, _ = score(sc.run, o1, p1, u1)
        m2, _ = score(sc.run, o2, p2, u2)
        self.assertGreater(p2.navigator.aid_counts["zupt_speed_guard"], 0)
        self.assertLess(m2["final_horizontal_error_m"], 0.5 * m1["final_horizontal_error_m"])
        c1 = NS.build_all(NS.DEV_SEED_BASE, ("C1",))[0]
        o3, p3, u3, _ = _simulate(c1.run, guard)
        self.assertGreater(p3.navigator.aid_counts["zupt_accepted"], 50)

    def test_guard_releases_after_max_duration(self):
        """No lock-out: inside a stationary interval longer than speed_guard_max_s the guard releases and the S2
        ZUPT runs even with a large velocity estimate (the hand-rotation failure of the unbounded guard)."""
        from types import SimpleNamespace
        from unittest import mock
        from algorithms.nhc_ins.navigator import NhcNavigator
        from algorithms.zupt_zaru_ins.navigator import AidedNavigator
        nav = NhcNavigator.__new__(NhcNavigator)
        nav.zupt_speed_guard, nav.zupt_speed_guard_max_s = 0.2, 10.0
        nav.state = SimpleNamespace(v=(5.0, 0.0, 0.0))
        nav.aid_counts = {"zupt_due": 0, "zupt_speed_guard": 0}
        with mock.patch.object(AidedNavigator, "_zupt", return_value=True) as s2_zupt:
            nav._det = SimpleNamespace(stationary_duration_s=2.0)
            self.assertFalse(nav._zupt(0))
            self.assertEqual(nav._zupt_res.reason, "skip:speed_guard")
            self.assertEqual(s2_zupt.call_count, 0)
            nav._det = SimpleNamespace(stationary_duration_s=10.0)
            self.assertTrue(nav._zupt(0))
            self.assertEqual(s2_zupt.call_count, 1)
        self.assertEqual(nav.aid_counts["zupt_speed_guard"], 1)

    def test_guard_is_inactive_in_s2_modes(self):
        from algorithms.nhc_ins import load_config
        cfg = load_config(mode="combined").with_zupt(speed_guard_m_s=0.01)
        from analysis.aided_evaluation import scenarios as S2
        sc = S2.build_all(("17b",))[0]
        _, pipe, _, _ = _simulate(sc.run, cfg)
        self.assertIsNone(pipe.navigator.zupt_speed_guard)
        self.assertNotIn("zupt_speed_guard", pipe.navigator.aid_counts)


@needs_numpy
@needs_numpy
class ValidityHoldoff(unittest.TestCase):
    def test_holdoff_extends_a_failed_check(self):
        """A failing specific-force check starts a hold-off: the next epochs inside it are skipped as 'holdoff',
        epochs after it are applied again; holdoff 0 (default) keeps the S3.1 behaviour."""
        from types import SimpleNamespace
        from algorithms.nhc_ins import load_config
        from algorithms.nhc_ins.navigator import NhcNavigator
        cfg = load_config(mode="nhc").with_nhc(max_accel_norm_deviation_m_s2=0.5, validity_holdoff_s=0.3)
        nav = NhcNavigator.__new__(NhcNavigator)
        nav.nhc, nav.aided, nav._det = cfg.nhc, cfg.aided, None
        nav.config = SimpleNamespace(gravity_m_s2=9.80665)
        nav._nhc_hold_until_ns = None
        w, ok, bump = (0.0, 0.0, 0.0), (0.0, 0.0, 9.80665), (0.0, 0.0, 11.0)
        ms = 1_000_000
        self.assertIsNone(nav._skip_reason(w, ok, 0))
        self.assertEqual(nav._skip_reason(w, bump, 100 * ms), "accel_norm")
        self.assertEqual(nav._skip_reason(w, ok, 200 * ms), "holdoff")
        self.assertEqual(nav._skip_reason(w, ok, 399 * ms), "holdoff")
        self.assertIsNone(nav._skip_reason(w, ok, 400 * ms))
        nav.nhc = load_config(mode="nhc").with_nhc(max_accel_norm_deviation_m_s2=0.5).nhc
        nav._nhc_hold_until_ns = None
        self.assertEqual(nav._skip_reason(w, bump, 500 * ms), "accel_norm")
        self.assertIsNone(nav._skip_reason(w, ok, 600 * ms))


class VehicleTrajectory(unittest.TestCase):
    def test_kinematics_slip_and_constraint_point(self):
        """Closed-form trajectory: velocity, acceleration and body rate agree with finite differences; the
        constraint-point body velocity is (speed, slip, heave)."""
        from analysis.nhc_evaluation import scenarios as NS
        D = math.radians
        sp, hd, T = NS._arc_profile(turns=((6.0, 2.0, D(150)),))
        tr = NS.VehicleTrajectory(T, sp, hd, slip=NS._pulse(10.5, 0.3, 0.6, -0.2), lever=(-0.25, 0.05, 0.0))
        h = 1e-5
        for t in np.linspace(4.0, 14.0, 60):
            v_fd = np.array(tr.position_increment(t - h, t + h, pieces=2)) / (2 * h)
            np.testing.assert_allclose(v_fd, tr.velocity(t), atol=1e-6)
            a_fd = (np.array(tr.velocity(t + h)) - np.array(tr.velocity(t - h))) / (2 * h)
            np.testing.assert_allclose(a_fd, tr.accel_nav(t), atol=1e-5)
        t = 11.0
        R, v, w = np.array(tr.attitude(t)), np.array(tr.velocity(t)), np.array(tr.omega_body(t))
        vc = R.T @ v + np.cross(w, np.array(tr.lever))
        np.testing.assert_allclose(vc, [tr.speed.value(t), tr.slip.value(t), 0.0], atol=1e-9)


@needs_numpy
class CliAndLive(unittest.TestCase):
    def test_cli_validate_and_show_config(self):
        import contextlib
        import io
        from algorithms.nhc_ins.cli import main
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["validate"]), 0)
            self.assertEqual(main(["show-config", "--mode", "nhc"]), 0)
        self.assertIn("nhc_ins_stage3", buf.getvalue())

    def test_simulated_live_session_replays_bit_for_bit(self):
        """Live runner (register-level simulated sensor, fake clock, profile A) with the NHC pipeline in mode nhc;
        the recorded raw stream replays offline to the identical navigation CSV, NHC columns included."""
        from algorithms.baseline_ins import load_default_mounting
        from algorithms.baseline_ins import replay as ins_replay
        from algorithms.baseline_ins.live import EXIT_OK, LiveRunner
        from algorithms.nhc_ins import NhcNavigationPipeline, load_config
        cfg = load_config(mode="nhc")
        prof = _profile("A")
        with tempfile.TemporaryDirectory() as tmp:
            clock = FakeClock()
            runner = LiveRunner(prof, load_default_mounting(), cfg, covariance="on", duration_s=34.0,
                                out_root=Path(tmp) / "live", simulate=True, status_file=Path(tmp) / "status.json",
                                clock=clock, sleep=clock.sleep, install_signals=False, quiet=True,
                                pipeline_factory=NhcNavigationPipeline, label="algorithms.nhc_ins.live")
            self.assertEqual(runner.run(), EXIT_OK)
            d = runner.session_dir
            out = Path(tmp) / "replay"
            ins_replay.replay(d, prof, load_default_mounting(), None, out_dir=out, algorithm="nhc_ins",
                              pipeline_factory=lambda md: NhcNavigationPipeline.for_recording(
                                  md, prof, load_default_mounting(), cfg))
            with open(d / "navigation.csv", newline="") as a, open(out / "navigation.csv", newline="") as b:
                live_rows, replay_rows = list(csv.reader(a)), list(csv.reader(b))
            self.assertEqual(live_rows, replay_rows)
            i = live_rows[0].index("nhc_result")
            self.assertTrue(any(r[i] == "accepted" for r in live_rows[1:]), "NHC updates ran in the live session")


if __name__ == "__main__":
    unittest.main()
