"""S2 navigator and pipeline: baseline reproduction (bit-for-bit against S1), mode isolation, update scheduling,
bias estimation without double subtraction, faults, simulated live = replay, partitions and raw-data immutability.
Synthetic data unless stated; real-data tests skip when the recording is missing."""
import csv
from dataclasses import replace
import json
import math
import tempfile
import unittest
from pathlib import Path

import tests.helpers  # noqa: F401
from tests.helpers import FakeClock

try:
    import numpy as np
except ImportError:
    np = None


def needs_numpy(cls):
    return unittest.skipIf(np is None, "numpy not installed")(cls)


def _profile(letter="B"):
    from calibration import profiles
    return profiles.load_profile(letter)


def _rest_run(seconds=40.0, gyro=(2e-4, -1e-4, 3e-4), seed=7):
    from analysis import synthetic_motion as sm
    run = sm.sample(sm.EulerTrajectory(seconds), prefix_s=30.0)
    sm.add_bias(run, gyro=gyro, from_tau=0.0)
    sm.add_white_noise(run, (0.006,) * 3, (6e-4,) * 3, seed=seed)
    return run


def _navigate(run, cfg, detector=None, sink=None):
    from analysis.aided_evaluation.synthetic_eval import navigate
    return navigate(run, cfg, detector=detector, keep=sink)


@needs_numpy
class BaselineReproduction(unittest.TestCase):
    """Same raw stream: S1 NavigationPipeline (covariance on) and the S2 pipeline in baseline mode give identical
    S1 output columns (the detector runs but never acts)."""

    def _compare(self, raws, profile, period_ns=10_000_000):
        from algorithms.baseline_ins import NavigationPipeline
        from algorithms.baseline_ins.state import OUTPUT_HEADER
        from algorithms.zupt_zaru_ins import AidedNavigationPipeline, load_config
        s1 = NavigationPipeline(profile, covariance=True, period_ns=period_ns)
        s2 = AidedNavigationPipeline(profile, config=load_config(mode="baseline"), period_ns=period_ns)
        n = 0
        for raw in raws:
            a, b = s1.process(raw), s2.process(raw)
            self.assertEqual(a is None, b is None)
            if a is not None:
                self.assertEqual(a.as_row(), b.as_row()[:len(OUTPUT_HEADER)])
                n += 1
        self.assertGreater(n, 100)
        return s2

    def test_synthetic_stream(self):
        from analysis import synthetic_motion as sm
        from analysis.aided_evaluation import scenarios as S
        from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
        sc = S.build_all({"05"})[0]
        s2 = self._compare(sm.raw_stream(sc.run, _profile(), GYRO_OFFSET), _profile())
        self.assertGreater(s2.navigator.detector.counts["stationary_samples"], 0)
        self.assertEqual(s2.navigator.aid_counts["zupt_due"], 0)

    def test_real_recording_prefix(self):
        from calibration import replay as cal_replay
        try:
            folder = cal_replay.find_recording("IMUSTATICV1")
        except FileNotFoundError:
            self.skipTest("IMUSTATICV1 not available")
        meta = cal_replay.load_metadata(folder)
        raws = list(cal_replay.iter_raw_samples(folder, meta, limit=4500))
        from algorithms.baseline_ins import NavigationPipeline, load_default_mounting
        from algorithms.baseline_ins.state import OUTPUT_HEADER
        from algorithms.zupt_zaru_ins import AidedNavigationPipeline, load_config
        prof = _profile()
        s1 = NavigationPipeline.for_recording(meta, prof, load_default_mounting(), None, covariance=True)
        s2 = AidedNavigationPipeline.for_recording(meta, prof, load_default_mounting(), load_config(mode="baseline"))
        n = 0
        for raw in raws:
            a, b = s1.process(raw), s2.process(raw)
            if a is not None:
                self.assertEqual(a.as_row(), b.as_row()[:len(OUTPUT_HEADER)])
                n += 1
        self.assertGreater(n, 1000)


@needs_numpy
class ModesAndScheduling(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from algorithms.zupt_zaru_ins import load_config
        cls.run_ = _rest_run()
        cls.res = {}
        for mode in ("baseline", "zupt", "zaru", "combined"):
            outs, pipe, updates = _navigate(cls.run_, load_config(mode=mode))
            cls.res[mode] = (outs, pipe, updates)

    def test_identical_inputs_in_every_mode(self):
        """Every mode receives the identical calibrated stream (recorded at the calibrator's output; the OUTPUT gyro
        column is the rate after the mode's own residual-bias correction and legitimately differs)."""
        from algorithms.zupt_zaru_ins import AidedNavigationPipeline, load_config
        from analysis import synthetic_motion as sm
        from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
        streams = {}
        for mode in ("baseline", "zupt", "zaru", "combined"):
            pipe = AidedNavigationPipeline(_profile(), config=load_config(mode=mode), period_ns=self.run_.period_ns)
            seen = []
            orig = pipe.calibrator.process

            def rec(raw, _orig=orig, _seen=seen):
                s = _orig(raw)
                _seen.append((s.t_sensor_ns, s.gyro_rad_s, s.accel_m_s2, s.calibration_status))
                return s
            pipe.calibrator.process = rec
            for raw in sm.raw_stream(self.run_, _profile(), GYRO_OFFSET):
                pipe.process(raw)
            streams[mode] = seen
        for mode in ("zupt", "zaru", "combined"):
            self.assertEqual(streams[mode], streams["baseline"], mode)

    def test_mode_isolation(self):
        c = {m: r[1].navigator.aid_counts for m, r in self.res.items()}
        self.assertEqual((c["baseline"]["zupt_due"], c["baseline"]["zaru_due"]), (0, 0))
        self.assertGreater(c["zupt"]["zupt_due"], 0)
        self.assertEqual(c["zupt"]["zaru_due"], 0)
        self.assertGreater(c["zaru"]["zaru_due"], 0)
        self.assertEqual(c["zaru"]["zupt_due"], 0)
        self.assertGreater(c["combined"]["zupt_due"], 0)
        self.assertGreater(c["combined"]["zaru_due"], 0)
        names = {m: {u.name for u in r[2]} for m, r in self.res.items()}
        self.assertEqual(names["baseline"], set())
        self.assertEqual(names["zupt"], {"zupt"})
        self.assertEqual(names["zaru"], {"zaru"})

    def test_scheduling(self):
        outs, pipe, updates = self.res["combined"]
        nav = pipe.navigator
        st = [o for o in outs if o.det_state == "stationary"]
        first = st[0]
        zupts = [u for u in updates if u.name == "zupt"]
        zarus = [u for u in updates if u.name == "zaru"]
        self.assertEqual(zupts[0].t_ns, first.t_sensor_ns, "first ZUPT at the entry sample")
        gaps = {round((b.t_ns - a.t_ns) / 1e6) for a, b in zip(zupts, zupts[1:])}
        self.assertEqual(gaps, {nav._zupt_every * 10})
        self.assertEqual(len(zupts), math.ceil(len(st) / nav._zupt_every))
        self.assertEqual(len(zarus), len(st) // nav._zaru_n)
        self.assertEqual(nav._zupt_every, 10)
        self.assertEqual(nav._zaru_n, 100)

    def test_position_is_never_reset(self):
        outs, _, updates = self.res["combined"]
        self.assertTrue(all(u.reason in ("accepted", "gate", "recovered") for u in updates))
        p = np.array([o.p for o in outs])
        self.assertLess(np.max(np.abs(np.diff(p, axis=0))), 1e-3)

    def test_gyro_bias_estimated_without_double_subtraction(self):
        from analysis.aided_evaluation.synthetic_eval import gyro_residual_offset
        outs, pipe, updates = self.res["combined"]
        truth = np.array((2e-4, -1e-4, 3e-4)) + np.array(gyro_residual_offset(pipe))
        bg = np.array(outs[-1].bg_ins)
        sig = np.array(outs[-1].sigma[9:12]) / (180 / math.pi)
        self.assertTrue(np.all(np.abs(bg - truth) < 4 * sig + 2e-6), (bg, truth, sig))
        late = [u.residual for u in updates if u.name == "zaru"][-10:]
        # residual = mean calibrated rate - bg_ins ~ 0 once converged (it would be ~ -bg with a double subtraction)
        self.assertLess(np.max(np.abs(np.mean(late, axis=0))), 3e-5)
        # the navigation uses w_cal - bg_ins: yaw drift stops being b t
        yaw_b = abs(self.res["baseline"][0][-1].yaw_unwrapped)
        yaw_c = abs(outs[-1].yaw_unwrapped)
        self.assertLess(yaw_c, 0.3 * yaw_b)

    def test_covariance_psd_and_unobservable_growth(self):
        outs, pipe, _ = self.res["combined"]
        self.assertEqual(pipe.navigator.aid_counts["psd_violations"], 0)
        s = np.array([o.sigma for o in outs])
        self.assertGreater(s[-1, 0], s[len(s) // 4, 0])          # position sigma keeps growing
        self.assertGreater(s[-1, 8], s[len(s) // 4, 8] - 1e-12)  # yaw sigma never collapses

    def test_hard_reset_only_as_labelled_ablation(self):
        from algorithms.zupt_zaru_ins import load_config
        cfg = load_config(mode="combined")
        self.assertEqual(cfg.zupt.method, "kalman")
        abl = cfg.with_overrides(zupt=replace(cfg.zupt, method="hard_reset_ablation"))
        self.assertTrue(abl.zupt.as_dict()["hard_reset_is_ablation"])
        outs, pipe, updates = _navigate(self.run_, abl)
        self.assertEqual({u.reason for u in updates if u.name == "zupt"}, {"hard_reset"})
        self.assertGreater(pipe.navigator.aid_counts["hard_resets"], 0)


@needs_numpy
class FaultsAndRecovery(unittest.TestCase):
    def test_gap_and_saturation_follow_the_s1_policy(self):
        from algorithms.zupt_zaru_ins import load_config
        from analysis.aided_evaluation import scenarios as S
        for num in ("12", "13"):
            sc = S.build_all({num})[0]
            b = _navigate(sc.run, load_config(mode="baseline"))
            c = _navigate(sc.run, load_config(mode="combined"))
            self.assertEqual(b[1].status, c[1].status, num)
            self.assertEqual(len(b[0]), len(c[0]), num)
            self.assertEqual([o.step for o in b[0]], [o.step for o in c[0]], num)
            self.assertEqual(c[1].navigator.aid_counts["psd_violations"], 0)

    def test_divergence_recovery_and_its_ablation(self):
        from algorithms.zupt_zaru_ins import load_config
        from analysis.aided_evaluation import scenarios as S
        sc = S.build_all({"16"})[0]
        cfg = load_config(mode="combined")
        with_rec = _navigate(sc.run, cfg)
        without = _navigate(sc.run, cfg.with_overrides(zupt=replace(cfg.zupt, recovery_after_s=None)))
        self.assertGreater(with_rec[1].navigator.aid_counts["zupt_recoveries"], 0)
        self.assertEqual(without[1].navigator.aid_counts["zupt_recoveries"], 0)
        self.assertIn("recovered", {u.reason for u in with_rec[2]})
        acc = lambda r: sum(u.accepted for u in r[2] if u.name == "zupt")  # noqa: E731
        self.assertGreater(acc(with_rec), acc(without))


@needs_numpy
class OracleSeparation(unittest.TestCase):
    def test_oracle_is_separate_and_labelled(self):
        from algorithms.zupt_zaru_ins import load_config
        from analysis.aided_evaluation.oracle import OracleDetector
        run = _rest_run(seconds=10.0)
        labels = {t: True for t in run.t_ns}
        outs, pipe, _ = _navigate(run, load_config(), detector=OracleDetector(labels))
        md = pipe.navigator.metadata()
        self.assertTrue(md["aiding"]["detector_injected"])
        self.assertTrue(pipe.navigator.detector.is_oracle)
        self.assertIn("oracle", json.dumps(md["detector"]).lower())
        import algorithms.zupt_zaru_ins.navigator as nav_module
        self.assertNotIn("oracle", Path(nav_module.__file__).read_text(encoding="utf-8").split("class AidedNavigator")
                         [0].lower().replace("oracle detector", ""))


@needs_numpy
class LiveEqualsReplay(unittest.TestCase):
    def test_simulated_live_session_replays_bit_for_bit(self):
        """Live runner (register-level simulated sensor, fake clock, profile A) with the S2 pipeline; the recorded
        raw stream replays offline to the identical aided navigation CSV. Detector thresholds are relaxed x20 for
        this test only, so that ZUPT/ZARU actually run on the simulated sensor's noise."""
        from algorithms.baseline_ins import load_default_mounting
        from algorithms.baseline_ins import replay as ins_replay
        from algorithms.baseline_ins.live import EXIT_OK, LiveRunner
        from algorithms.zupt_zaru_ins import AidedNavigationPipeline, load_config
        cfg = load_config()
        det = cfg.detector
        cfg = cfg.with_overrides(detector=replace(det, entry={k: v * 20 for k, v in det.entry.items()},
                                                  exit_accel_change_m_s2=det.exit_accel_change_m_s2 * 20,
                                                  instant_gyro_rad_s=det.instant_gyro_rad_s * 20,
                                                  instant_accel_norm_dev_m_s2=det.instant_accel_norm_dev_m_s2 * 20,
                                                  instant_accel_change_m_s2=det.instant_accel_change_m_s2 * 20))
        prof = _profile("A")
        with tempfile.TemporaryDirectory() as tmp:
            clock = FakeClock()
            runner = LiveRunner(prof, load_default_mounting(), cfg, covariance="on", duration_s=36.0,
                                out_root=Path(tmp) / "live", simulate=True, status_file=Path(tmp) / "status.json",
                                clock=clock, sleep=clock.sleep, install_signals=False, quiet=True,
                                pipeline_factory=AidedNavigationPipeline, label="algorithms.zupt_zaru_ins.live")
            self.assertEqual(runner.run(), EXIT_OK)
            d = runner.session_dir
            out = Path(tmp) / "replay"
            ins_replay.replay(d, prof, load_default_mounting(), None, out_dir=out, algorithm="zupt_zaru_ins",
                              pipeline_factory=lambda md: AidedNavigationPipeline.for_recording(
                                  md, prof, load_default_mounting(), cfg))
            with open(d / "navigation.csv", newline="") as a, open(out / "navigation.csv", newline="") as b:
                live_rows, replay_rows = list(csv.reader(a)), list(csv.reader(b))
            self.assertEqual(live_rows, replay_rows)
            hdr = live_rows[0]
            zi = hdr.index("zupt_result")
            self.assertTrue(any(r[zi] == "accepted" for r in live_rows[1:]), "ZUPTs ran in the live session")


class PartitionsAndRawData(unittest.TestCase):
    def test_partitions_are_disjoint_and_thresholds_refuse_evaluation_data(self):
        from analysis.aided_evaluation.partitions import PartitionError, Partitions
        p = Partitions()
        self.assertTrue(p.check())
        self.assertFalse(set(p.development) & set(p.evaluation))
        self.assertIn("IMUSTATICV1", p.eval_regression)
        for tag in ("IMUSTATICV1", "CALS03XPOS", "GZVALP90R2"):
            with self.assertRaises(PartitionError):
                p.require_development(tag)
        self.assertEqual(p.require_development("CALS01XPOS"), "CALS01XPOS")

    def test_raw_recording_unchanged_by_replay(self):
        from algorithms.baseline_ins import load_default_mounting
        from algorithms.baseline_ins import replay as ins_replay
        from algorithms.zupt_zaru_ins import AidedNavigationPipeline, load_config
        from calibration import replay as cal_replay
        if np is None:
            self.skipTest("numpy not installed")
        try:
            folder = cal_replay.find_recording("CALS03XPOS")
        except FileNotFoundError:
            self.skipTest("CALS03XPOS not available")
        before = {p.name: cal_replay.sha256_file(p) for p in folder.iterdir() if p.is_file()}
        prof = _profile()
        cfg = load_config()
        with tempfile.TemporaryDirectory() as tmp:
            ins_replay.replay(folder, prof, load_default_mounting(), None, out_dir=Path(tmp) / "o", limit=4000,
                              algorithm="zupt_zaru_ins",
                              pipeline_factory=lambda md: AidedNavigationPipeline.for_recording(
                                  md, prof, load_default_mounting(), cfg))
            with self.assertRaises(Exception):
                ins_replay.replay(folder, prof, load_default_mounting(), None, out_dir=folder / "x", limit=10,
                                  algorithm="zupt_zaru_ins",
                                  pipeline_factory=lambda md: AidedNavigationPipeline.for_recording(
                                      md, prof, load_default_mounting(), cfg))
        after = {p.name: cal_replay.sha256_file(p) for p in folder.iterdir() if p.is_file()}
        self.assertEqual(before, after)


class ConfigTests(unittest.TestCase):
    def test_strict_and_modes(self):
        import yaml
        from algorithms.zupt_zaru_ins.config import DEFAULT_CONFIG, MODES, InsConfigError, load_config, parse_config
        cfg = load_config()
        self.assertEqual(cfg.mode, "combined")
        for m in MODES:
            c = load_config(mode=m)
            self.assertEqual((c.zupt_enabled, c.zaru_enabled), {"baseline": (False, False), "zupt": (True, False),
                                                                 "zaru": (False, True),
                                                                 "combined": (True, True)}[m])
        data = yaml.safe_load(DEFAULT_CONFIG.read_text(encoding="utf-8"))
        data["zupt"]["unknown_key"] = 1
        with self.assertRaises(InsConfigError):
            parse_config(data, source="test")
        data = yaml.safe_load(DEFAULT_CONFIG.read_text(encoding="utf-8"))
        data["zupt"]["gate_chi2"] = "off"
        data["zupt"]["recovery_after_s"] = "off"
        c = parse_config(data, source="test")
        self.assertIsNone(c.zupt.gate_chi2)
        self.assertIsNone(c.zupt.recovery_after_s)
        self.assertEqual(cfg.base.config_id, "baseline_ins_stage1")

    def test_r_inflation_for_correlated_updates(self):
        from algorithms.zupt_zaru_ins import load_config
        z = load_config().zupt
        self.assertEqual(z.inflation(0.1), 1.0)
        self.assertAlmostEqual(z.inflation(0.01), 10.0)
        self.assertEqual(z.inflation(1.0), 1.0)


if __name__ == "__main__":
    unittest.main()
