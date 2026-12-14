"""Stage S6 hybrid IMU-only INS (algorithms/hybrid_ins): S3 bit equivalence, configuration, guard, independent gating,
bounded learned covariance and stationarity veto with deterministic fallbacks, fusion interface, CLI and the
simulated live session. Deterministic; synthetic data only."""
import contextlib
import csv
import io
import math
from pathlib import Path
import tempfile
import unittest

import tests.helpers  # noqa: F401
from tests.helpers import FakeClock

try:
    import numpy as np
except ImportError:
    np = None

N = 2500          # samples of each synthetic stream used here (25 s at 100 Hz)


def needs_numpy(cls):
    return unittest.skipIf(np is None, "numpy not installed")(cls)


def _profile(letter="B"):
    from calibration import profiles
    return profiles.load_profile(letter)


def _stream(spec, n=N):
    from analysis.aided_evaluation.synthetic_eval import _profile as eval_profile
    from analysis.comparative_evaluation import study as cmp
    from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
    from analysis import synthetic_motion as sm
    key, run, lever, *_ = cmp.case(spec)
    raws = tuple(sm.raw_stream(run, eval_profile(), GYRO_OFFSET))
    return run, lever, raws[:run.nav_start_index + n] if n else raws


def _run(pipe, raws, fusion=False):
    outs, states = [], []
    for raw in raws:
        o = pipe.process(raw)
        if o is not None:
            outs.append(o)
            if fusion:
                states.append(pipe.fusion_state(o))
    pipe.finish()
    return outs, states


def _s3(mode, run, lever):
    from analysis.aided_evaluation.synthetic_eval import _profile as eval_profile
    from algorithms.nhc_ins import NhcNavigationPipeline, load_config
    cfg = load_config(mode=mode)
    if any(lever):
        cfg = cfg.with_nhc(lever_arm_m=tuple(lever))
    return NhcNavigationPipeline(eval_profile(), config=cfg, covariance=True, period_ns=run.period_ns)


def _s6(cfg, run, lever, **kw):
    from analysis.aided_evaluation.synthetic_eval import _profile as eval_profile
    from algorithms.hybrid_ins import HybridNavigationPipeline
    return HybridNavigationPipeline(eval_profile(), config=cfg.with_lever(lever) if any(lever) else cfg,
                                    period_ns=run.period_ns, **kw)


def _same(test, a, b):
    test.assertEqual(len(a), len(b))
    for x, y in zip(a, b):
        test.assertEqual((x.t_sensor_ns, x.step), (y.t_sensor_ns, y.step))
        test.assertEqual(tuple(x.p) + tuple(x.v) + tuple(x.q), tuple(y.p) + tuple(y.v) + tuple(y.q))


def _bundle(seed=0, cov0=(1.0, 3.0)):
    from algorithms.ai_imu.model import ModelBundle
    rng = np.random.default_rng(seed)
    arrays = {"conv1_w": rng.normal(0, .1, (32, 6, 5)), "conv1_b": np.zeros(32), "conv2_w": rng.normal(0, .1, (32, 32, 5)),
              "conv2_b": np.zeros(32), "lin_w": rng.normal(0, 1, (2, 32)), "lin_b": np.zeros(2),
              "beta_measurement": np.array([2.0, 2.0]), "u_loc": np.zeros(6), "u_std": np.ones(6),
              "q_factors": np.ones(6), "p0_factors": np.ones(6)}
    card = {"model_id": "test", "causal": True, "input": "calibrated_body_gyro_accel_si",
            "base_parameters": {"cov_lat": cov0[0], "cov_up": cov0[1]}}
    return ModelBundle(arrays, card)


@needs_numpy
class Equivalence(unittest.TestCase):
    """With S3 gating the S6 pipeline is the S3 pipeline, bit for bit (S0-S3 numerics preserved)."""

    def test_s3_combined_policy_is_bit_identical(self):
        from algorithms.hybrid_ins import load_config
        run, lever, raws = _stream(("development", "V1"))
        cfg = load_config().with_changes(nhc_schedule="defer_to_detector", zaru_gate="detector")
        cfg = cfg.with_guard(mode="s3")
        _same(self, _run(_s3("nhc_zupt_zaru", run, lever), raws)[0], _run(_s6(cfg, run, lever), raws)[0])

    def test_nhc_only_preset_is_bit_identical(self):
        from algorithms.hybrid_ins.config import load_config, IMU_ROOT as ROOT
        cfg = load_config(ROOT / "configs/ins/hybrid_ins_s3_nhc.yaml")
        self.assertEqual(cfg.mode, "nhc")
        run, lever, raws = _stream(("held_out", 0))
        _same(self, _run(_s3("nhc", run, lever), raws)[0], _run(_s6(cfg, run, lever), raws)[0])


class Configuration(unittest.TestCase):
    def test_default_and_strict_parsing(self):
        from algorithms.hybrid_ins.config import load_config, parse_config, s3_mode
        cfg = load_config()
        self.assertEqual((cfg.mode, cfg.guard.mode, cfg.zaru_gate), ("nhc_zupt_zaru", "significance", "gyro_quiet"))
        self.assertFalse(cfg.adaptive.enabled)
        self.assertFalse(cfg.learned_stationarity.enabled)
        self.assertEqual(s3_mode(True, False, False), "nhc")
        self.assertEqual(s3_mode(False, True, True), "combined")
        import yaml
        raw = yaml.safe_load(Path(cfg.source).read_text(encoding="utf-8"))
        for change in ({"unknown": 1}, {"gating": dict(raw["gating"], zaru_gate="maybe")},
                       {"gating": dict(raw["gating"], zupt_guard=dict(raw["gating"]["zupt_guard"],
                                                                     significance_k=float("nan")))}):
            with self.assertRaises(Exception):
                parse_config(dict(raw, **change), source="test")


@needs_numpy
class Gating(unittest.TestCase):
    def test_guard_refuses_significant_speed_and_releases(self):
        from algorithms.hybrid_ins import load_config
        run, lever, raws = _stream(("held_out", 0), n=300)
        pipe = _s6(load_config(), run, lever)
        _run(pipe, raws)
        nav = pipe.navigator
        nav.state.v = (0.5, 0.0, 0.0)
        self.assertEqual(nav._guard_reason(), "speed_guard")
        nav.state.v = (0.1, 0.0, 0.0)
        nav.covariance.P[3:6, 3:6] = np.eye(3) * 1e-4          # sigma 0.01 m/s: 0.1 m/s is significant
        self.assertEqual(nav._guard_reason(), "speed_significant")
        nav.covariance.P[3:6, 3:6] = np.eye(3) * 1e-2          # sigma 0.1 m/s: consistent with a stop
        self.assertIsNone(nav._guard_reason())
        nav.state.v = (0.02, 0.0, 0.0)                         # below min_speed: never refused
        nav.covariance.P[3:6, 3:6] = np.eye(3) * 1e-8
        self.assertIsNone(nav._guard_reason())

    def test_zaru_runs_on_its_own_gyro_gate_and_nhc_defers_only_to_accepted_zupt(self):
        from algorithms.hybrid_ins import load_config
        run, lever, raws = _stream(("development", "C1"), n=6000)
        outs, _ = _run(_s6(load_config(), run, lever), raws)
        zaru = sum(1 for o in outs if o.zaru is not None and o.zaru.accepted)
        moving_zaru = sum(1 for o in outs if o.zaru is not None and o.zaru.accepted and o.det_state != "stationary")
        self.assertGreater(zaru, 0)
        self.assertGreater(moving_zaru, 0, "gyro-quiet ZARU also runs while driving straight")
        for o in outs:          # never two velocity constraints in the same epoch
            self.assertFalse(o.zupt is not None and o.zupt.accepted and o.nhc is not None and o.nhc.accepted)


@needs_numpy
class LearnedComponents(unittest.TestCase):
    def test_learned_covariance_is_bounded_and_falls_back(self):
        from algorithms.hybrid_ins import load_config
        from algorithms.hybrid_ins.learned import LearnedNhcCovariance
        from algorithms.nhc_ins.navigator import constant_covariance
        cfg = load_config()
        core = cfg.core.nhc
        lc = LearnedNhcCovariance(cfg.adaptive, bundle=_bundle())
        self.assertTrue(lc.status.active)
        R0 = constant_covariance(core, 0.1)
        self.assertTrue(np.array_equal(lc(core, 0.1), R0), "no sample yet: deterministic R0")
        rng = np.random.default_rng(1)
        for _ in range(200):
            lc.step(rng.normal(0, 0.5, 3), rng.normal(0, 3, 3) + (0, 0, 9.8))
            R = np.diag(lc(core, 0.1)) / np.diag(R0)
            self.assertTrue(np.all(R >= 1.0) and np.all(R <= cfg.adaptive.max_scale))
        lc.invalidate()
        self.assertTrue(np.array_equal(lc(core, 0.1), R0))
        lc.step(np.array([math.nan] * 3), np.zeros(3))
        self.assertTrue(np.array_equal(lc(core, 0.1), R0))
        missing = LearnedNhcCovariance(cfg.adaptive.__class__(True, "models/does_not_exist", 25.0))
        self.assertFalse(missing.status.active)
        self.assertTrue(missing.status.reason.startswith("fallback"))
        self.assertTrue(np.array_equal(missing(core, 0.1), R0))

    def test_adaptive_pipeline_runs_and_reports(self):
        from algorithms.hybrid_ins import load_config
        from algorithms.hybrid_ins.learned import LearnedNhcCovariance
        cfg = load_config()
        run, lever, raws = _stream(("held_out", 0), n=1500)
        lc = LearnedNhcCovariance(cfg.adaptive, bundle=_bundle())
        outs, states = _run(_s6(cfg, run, lever, nhc_covariance=lc), raws, fusion=True)
        self.assertGreater(lc.status.counts.get("epochs_learned", 0), 0)
        self.assertTrue(all(np.isfinite(o.p).all() for o in outs))
        self.assertTrue(states[-1].valid)

    def test_learned_veto_only_removes_zupts(self):
        from algorithms.hybrid_ins import load_config
        from algorithms.hybrid_ins.learned import LearnedStationarityVeto

        class Fake:
            model_id = "fake"

            def __init__(self, p):
                self.p = p

            def probability(self, sample):
                if self.p == "error":
                    raise RuntimeError("model failure")
                return self.p

            def invalidate(self, sample=None):
                pass
        cfg = load_config()
        run, lever, raws = _stream(("development", "C1"), n=3000)
        counts = {}
        for p in (None, 1.0, 0.0, "error"):
            veto = LearnedStationarityVeto(cfg.learned_stationarity, detector=Fake(p))
            outs, _ = _run(_s6(cfg, run, lever, learned_veto=veto), raws)
            counts[p] = sum(1 for o in outs if o.zupt is not None and o.zupt.accepted)
        self.assertGreater(counts[None], 0)
        self.assertEqual(counts[None], counts[1.0], "a confident 'stationary' never adds a ZUPT")
        self.assertEqual(counts["error"], counts[None], "a failing model falls back to the deterministic decision")
        self.assertEqual(counts[0.0], 0, "a confident 'moving' vetoes every ZUPT")
        missing = LearnedStationarityVeto(cfg.learned_stationarity.__class__(True, "models/does_not_exist", 0.5))
        self.assertFalse(missing.vetoes())


@needs_numpy
class FusionInterface(unittest.TestCase):
    def test_state_validity_and_invalid_samples(self):
        from algorithms.hybrid_ins import load_config
        run, lever, raws = _stream(("s2_development", "13"), n=0)   # timestamp gaps and an invalid sample
        outs, states = _run(_s6(load_config(), run, lever), raws, fusion=True)
        from analysis.ai_imu_evaluation.dataset import INTEGRATED
        for o, s in zip(outs, states):
            self.assertEqual(s.valid, o.step in INTEGRATED and o.status in ("ok", "degraded"), (o.step, o.status))
            if s.valid:
                self.assertEqual(s.P.shape, (15, 15))
                self.assertTrue(np.all(np.isfinite(s.P)))
        self.assertTrue(any(not s.valid for s in states))
        d = states[-1].as_dict()
        self.assertEqual(d["version"], "raptor-imu-fusion-state/1")
        self.assertEqual(len(d["p_N"]), 3)

    def test_external_measurement_updates_the_same_error_state(self):
        from algorithms.hybrid_ins import load_config
        from algorithms.zupt_zaru_ins.eskf import Measurement
        run, lever, raws = _stream(("held_out", 0), n=1000)
        pipe = _s6(load_config(), run, lever)
        outs, _ = _run(pipe, raws)
        nav = pipe.navigator
        P0 = nav.covariance.P[:3, :3].copy()
        p0 = np.array(nav.state.p)
        H = np.zeros((3, 15))
        H[:, :3] = np.eye(3)
        res = nav.apply_measurement(Measurement("position_fix", p0 + (0.05, 0, 0), p0, H, np.eye(3) * 0.01))
        self.assertTrue(res.accepted)
        self.assertLess(np.trace(nav.covariance.P[:3, :3]), np.trace(P0))
        self.assertGreater(nav.state.p[0], p0[0])


class CliAndLive(unittest.TestCase):
    def test_cli_validate_and_show_config(self):
        from algorithms.hybrid_ins.cli import main
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["validate"]), 0)
            self.assertEqual(main(["--config", "configs/ins/hybrid_ins_s3_nhc.yaml", "validate"]), 0)
            self.assertEqual(main(["show-config"]), 0)
        self.assertIn("hybrid_ins_stage6", buf.getvalue())
        self.assertIn("hybrid_ins_s3_nhc", buf.getvalue())

    @unittest.skipIf(np is None, "numpy not installed")
    def test_simulated_live_session_replays_bit_for_bit(self):
        from algorithms.baseline_ins import load_default_mounting
        from algorithms.baseline_ins import replay as ins_replay
        from algorithms.baseline_ins.live import EXIT_OK, LiveRunner
        from algorithms.hybrid_ins import HybridNavigationPipeline, load_config
        cfg = load_config()
        prof = _profile("A")
        with tempfile.TemporaryDirectory() as tmp:
            clock = FakeClock()
            runner = LiveRunner(prof, load_default_mounting(), cfg, covariance="on", duration_s=34.0,
                                out_root=Path(tmp) / "live", simulate=True, status_file=Path(tmp) / "status.json",
                                clock=clock, sleep=clock.sleep, install_signals=False, quiet=True,
                                pipeline_factory=HybridNavigationPipeline, label="algorithms.hybrid_ins.live")
            self.assertEqual(runner.run(), EXIT_OK)
            d = runner.session_dir
            out = Path(tmp) / "replay"
            ins_replay.replay(d, prof, load_default_mounting(), None, out_dir=out, algorithm="hybrid_ins",
                              pipeline_factory=lambda md: HybridNavigationPipeline.for_recording(
                                  md, prof, load_default_mounting(), cfg))
            with open(d / "navigation.csv", newline="") as a, open(out / "navigation.csv", newline="") as b:
                live_rows, replay_rows = list(csv.reader(a)), list(csv.reader(b))
            self.assertEqual(live_rows, replay_rows)
            self.assertIn("zupt_guard", live_rows[0])


if __name__ == "__main__":
    unittest.main()
