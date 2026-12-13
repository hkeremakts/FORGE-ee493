"""Focused S4.1 tests of the RINS-W integration (algorithms/rins_w): upstream provenance, Lie algebra, streaming vs
upstream batch filter, lever-arm Jacobian, causal network streaming, model loading and refusal, labelled heuristic
fallback, timestamps, replay of a recording, and synthetic navigation with an oracle detector (test-only).
Skipped when torch is not installed. Deterministic."""
import hashlib
import json
import math
from pathlib import Path
import tempfile
import unittest

import tests.helpers  # noqa: F401

try:
    import torch
except ImportError:          # the Pi may run without torch: RINS-W needs it, these tests skip
    torch = None

IMU = Path(__file__).resolve().parent.parent
RW = IMU / "algorithms" / "rins_w"


def needs_torch(cls):
    return unittest.skipIf(torch is None, "torch not installed")(cls)


def _profile():
    from calibration import load_profile
    return load_profile()


class OracleDetector:
    """TEST ONLY: truth stationarity labels as the zero-velocity probability (never a model)."""
    source, trained = "oracle_truth_labels_TEST_ONLY", False

    def __init__(self, run, labels):
        self.idx = {t: i for i, t in enumerate(run.t_ns)}
        self.labels = labels

    def probability(self, s):
        return 1.0 if self.labels[self.idx[s.t_sensor_ns]] else 0.0

    def invalidate(self, s=None):
        pass

    def reset(self):
        pass

    def metadata(self):
        return {"source": self.source}


_SCENARIOS = {}


def scenario(key):
    if key not in _SCENARIOS:
        from analysis.nhc_evaluation import scenarios
        _SCENARIOS[key] = getattr(scenarios, key)()
    return _SCENARIOS[key]


def navigate(sc, cfg, detector=None, limit=None):
    from analysis import synthetic_motion as sm
    from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
    from algorithms.rins_w import RinsWPipeline
    prof = _profile()
    pipe = RinsWPipeline(prof, config=cfg, period_ns=sc.run.period_ns, detector=detector)
    raws = sm.raw_stream(sc.run, prof, GYRO_OFFSET)
    outs = [o for o in map(pipe.process, raws[:limit] if limit else raws) if o is not None]
    pipe.finish()
    return outs, pipe


def horizontal_errors(sc, outs):
    idx = {t: i for i, t in enumerate(sc.run.t_ns)}
    p0 = sc.run.truth_p[idx[outs[0].t_sensor_ns]]
    errs = []
    for o in outs:
        tp = sc.run.truth_p[idx[o.t_sensor_ns]]
        errs.append(math.hypot(o.p[0] - (tp[0] - p0[0]), o.p[1] - (tp[1] - p0[1])))
    return math.sqrt(sum(e * e for e in errs) / len(errs)), errs[-1]


# --- provenance -----------------------------------------------------------------------------------------------------

class TestProvenance(unittest.TestCase):
    def test_license_and_markers(self):
        lic = (RW / "upstream" / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("MIT License", lic)
        self.assertIn("Copyright (c) 2020 Martin Brossard", lic)
        patch = (RW / "upstream" / "upstream.patch").read_text(encoding="utf-8")
        hunks = patch.split("\n@@")[1:]
        self.assertGreater(len(hunks), 5)
        for hunk in hunks:   # every change hunk to the vendored upstream code is marked or is an import-path edit
            self.assertTrue("[RAPTOR]" in hunk or "+from ." in hunk, hunk[:200])

    def test_provenance_hashes_recorded(self):
        prov = (RW / "PROVENANCE.md").read_text(encoding="utf-8")
        self.assertIn("35fa92c14e8e5076ed9f0c9b860b165a260eeb62", prov)
        self.assertIn("82b0a16b16f591baa61a1e92f3dac417491f0f0798fb674fbca469d19dbed4ea", prov)

    def test_no_binaries_committed(self):
        for p in RW.rglob("*"):
            if p.is_file():
                self.assertNotIn(p.suffix, (".pt", ".pth", ".p", ".pkl", ".npy"), p)
                self.assertLess(p.stat().st_size, 200_000, p)


# --- mathematics ----------------------------------------------------------------------------------------------------

@needs_torch
class TestLieAndFilterMath(unittest.TestCase):
    def setUp(self):
        from algorithms.rins_w.upstream.iekf import BaseIEKF
        self.SO3 = BaseIEKF.SO3
        torch.manual_seed(4)

    def test_so3_exp_orthonormal_and_matches_quaternion(self):
        from algorithms.baseline_ins import quaternion as quat
        for _ in range(20):
            phi = torch.randn(3, dtype=torch.float64)
            R = self.SO3.exp(phi)
            self.assertLess(float((R.t().mm(R) - torch.eye(3, dtype=torch.float64)).abs().max()), 1e-12)
            self.assertAlmostEqual(float(torch.det(R)), 1.0, places=12)
            Rq = torch.tensor(quat.to_matrix(quat.exp_rotation_vector(tuple(phi.tolist()))), dtype=torch.float64)
            self.assertLess(float((R - Rq).abs().max()), 1e-12)

    def test_left_jacobian_finite_difference(self):
        # d/dt Exp(phi + t d)|_0 = (J_l(phi) d)^ Exp(phi)
        phi, d, h = torch.tensor([0.3, -0.7, 0.4], dtype=torch.float64), torch.tensor([0.2, 0.1, -0.5],
                                                                                         dtype=torch.float64), 1e-6
        dR = (self.SO3.exp(phi + h * d) - self.SO3.exp(phi - h * d)) / (2 * h)
        pred = self.SO3.wedge(self.SO3.left_jacobian(phi).mv(d)).mm(self.SO3.exp(phi))
        self.assertLess(float((dR - pred).abs().max()), 1e-8)

    def test_from_2vectors(self):
        v1, v2 = torch.tensor([0.1, -0.2, -9.7], dtype=torch.float64), torch.tensor([0, 0, -9.80665],
                                                                                       dtype=torch.float64)
        R = self.SO3.from_2vectors(v1, v2)
        self.assertLess(float((R.mv(v1 / v1.norm()) - v2 / v2.norm()).abs().max()), 1e-12)

    def test_from_2vectors_degenerate_cases(self):
        """S4.2 regression: parallel, nearly parallel, antiparallel and nearly antiparallel vectors give a finite proper
        rotation that maps v1 onto v2 (upstream returned NaN for parallel vectors)."""
        import math as m
        g = torch.tensor([0.0, 0.0, -9.80665], dtype=torch.float64)
        cases = {"parallel": -g * 0.5, "level_accel": torch.tensor([0.0, 0.0, -9.8], dtype=torch.float64)}
        for eps in (1e-12, 1e-9, 1e-6, 1e-3):
            cases[f"near_parallel_{eps}"] = torch.tensor([m.sin(eps), 0.0, -m.cos(eps)], dtype=torch.float64)
            cases[f"near_antiparallel_{eps}"] = torch.tensor([m.sin(eps), 0.0, m.cos(eps)], dtype=torch.float64)
        cases["antiparallel"] = torch.tensor([0.0, 0.0, 9.80665], dtype=torch.float64)
        cases["antiparallel_x"] = torch.tensor([3.0, 0.0, 0.0], dtype=torch.float64)
        for name, v1 in cases.items():
            for v2 in (g, torch.tensor([3.0, 0.0, 0.0], dtype=torch.float64), torch.tensor([0.2, -1.0, 0.4],
                                                                                           dtype=torch.float64)):
                with self.subTest(case=name, v2=v2.tolist()):
                    R = self.SO3.from_2vectors(v1, v2)
                    self.assertTrue(bool(torch.isfinite(R).all()))
                    self.assertLess(float((R.t().mm(R) - torch.eye(3, dtype=torch.float64)).abs().max()), 1e-12)
                    self.assertAlmostEqual(float(torch.det(R)), 1.0, places=12)
                    self.assertLess(float((R.mv(v1 / v1.norm()) - v2 / v2.norm()).abs().max()), 1e-12)

    def test_filter_start_on_exactly_level_gravity(self):
        """S4.2 regression: alignment on noise-free gravity along z (parallel vectors) no longer gives NaN."""
        from algorithms.rins_w.config import RinsWConfig
        from algorithms.rins_w.filter import StreamingIEKF
        kf = StreamingIEKF(RinsWConfig().iekf)
        us = torch.zeros(50, 6, dtype=torch.float64)
        us[:, 5] = 9.80665
        kf.start(us)
        self.assertTrue(bool(torch.isfinite(kf.Rot).all()))
        self.assertLess(float((kf.Rot - torch.eye(3, dtype=torch.float64)).abs().max()), 1e-12)

    def test_vendored_batch_lie_algebra_roundtrip(self):
        from algorithms.rins_w.upstream.lie_algebra import SO3
        phi = torch.randn(5, 3) * 0.5
        self.assertLess(float((SO3.log(SO3.exp(phi)) - phi).abs().max()), 1e-4)
        q = SO3.to_quaternion(SO3.exp(phi), ordering="wxyz")
        self.assertLess(float((SO3.from_quaternion(q, ordering="wxyz") - SO3.exp(phi)).abs().max()), 1e-5)

    def _kf(self, lever=(0.0, 0.0, 0.0)):
        from algorithms.rins_w.config import RinsWConfig
        from algorithms.rins_w.filter import StreamingIEKF
        kf = StreamingIEKF(RinsWConfig().iekf, lever_arm_m=lever)
        us = torch.zeros(50, 6, dtype=torch.float64)
        us[:, 3:6] = torch.tensor([0.05, -0.03, 9.8], dtype=torch.float64)   # tilted start (upstream from_2vectors was
        kf.start(us)                                                         # NaN for parallel; fixed in S4.2)
        kf.Rot = self.SO3.exp(torch.tensor([0.05, -0.03, 0.8], dtype=torch.float64))
        kf.v = torch.tensor([0.6, 0.1, -0.02], dtype=torch.float64)
        kf.b_omega = torch.tensor([1e-3, -2e-3, 5e-4], dtype=torch.float64)
        return kf

    def test_lever_update_equals_upstream_for_zero_lever(self):
        u = torch.tensor([0.01, -0.02, 0.3, 0.2, 0.1, 9.7], dtype=torch.float64)
        cov = torch.tensor([1.0, 0.04, 0.09], dtype=torch.float64)
        for zupt in (0, 1):
            a, b = self._kf(), self._kf()
            from algorithms.rins_w.upstream.iekf import BaseIEKF
            BaseIEKF.update(a, 1, u, cov.clone(), zupt)
            b.update_lever(1, u, cov.clone(), zupt)
            for x, y in ((a.Rot, b.Rot), (a.v, b.v), (a.P, b.P), (a.b_omega, b.b_omega), (a.ps, b.ps)):
                self.assertLess(float((x - y).abs().max()), 1e-12)

    def test_lever_jacobian_finite_difference(self):
        """h(x) = R^T v + (u - b_w) x l under the upstream retraction; H from update_lever (non-ZUPT rows 1, 2)."""
        lever = torch.tensor([-0.25, 0.05, 0.1], dtype=torch.float64)
        kf = self._kf(tuple(lever.tolist()))
        u = torch.tensor([0.05, -0.04, 0.7, 0.2, 0.1, 9.7], dtype=torch.float64)

        def h(Rot, v, bw):
            return Rot.t().mv(v) + torch.linalg.cross(u[:3] - bw, lever)

        kf.max_omega_norm = 0.0   # disable the ZUPT IMU rows: only the velocity rows matter here
        H = kf.H
        P_before = kf.P.clone()
        kf.update_lever(1, u, torch.tensor([1.0, 1.0, 1.0], dtype=torch.float64), 0)
        Hv = H[1:3].clone()
        kf.P = P_before
        Rot, v, bw = kf.Rot, kf.v, kf.b_omega
        eps = 1e-6
        for j in range(15):
            xi = torch.zeros(15, dtype=torch.float64)
            xi[j] = eps
            Rd = self.SO3.exp(xi[:3])
            Xi = self.SO3.left_jacobian(xi[:3]).mv(xi[3:6])
            hp = h(Rd.mm(Rot), Rd.mv(v) + Xi, bw + xi[9:12])
            xi[j] = -eps
            Rd = self.SO3.exp(xi[:3])
            Xi = self.SO3.left_jacobian(xi[:3]).mv(xi[3:6])
            hm = h(Rd.mm(Rot), Rd.mv(v) + Xi, bw + xi[9:12])
            num = (hp - hm)[1:3] / (2 * eps)
            self.assertLess(float((num - Hv[:, j]).abs().max()), 1e-7, f"column {j}")

    def test_noise_model_q(self):
        from calibration.noise import NoiseModel
        from algorithms.rins_w.filter import q_from_noise_model
        nm = NoiseModel.load()
        Q = q_from_noise_model(nm, 0.01)
        self.assertAlmostEqual(float(Q[0, 0]), nm.gyro_N[0] ** 2 / 0.01, places=15)
        self.assertAlmostEqual(float(Q[3, 3]), nm.gyro_sample_sigma(0.01)[0] ** 2 * 0 + nm.accel_N[0] ** 2 / 0.01,
                               places=12)
        k = nm.recommended_value("gyro_bias_random_walk_K_rad_s_per_sqrt_s")[0]
        self.assertAlmostEqual(float(Q[6, 6]), k * k / 0.01, places=18)


@needs_torch
class TestStreamingEqualsUpstream(unittest.TestCase):
    def test_streaming_reproduces_upstream_forward(self):
        """Upstream BaseIEKF.forward over a sequence == start() + step() per sample (same inputs, same order)."""
        from algorithms.rins_w.config import RinsWConfig
        from algorithms.rins_w.filter import StreamingIEKF
        from algorithms.rins_w.upstream.iekf import BaseIEKF
        torch.manual_seed(7)
        N, n_init, dt = 400, 50, 0.01
        t = torch.arange(N, dtype=torch.float64) * dt
        us = torch.zeros(N, 6, dtype=torch.float64)
        us[:, 5] = 9.80665
        us[n_init:, 0:3] += 0.2 * torch.sin(t[n_init:, None] * torch.tensor([1.0, 2.0, 3.0], dtype=torch.float64))
        us[n_init:, 3:6] += 0.3 * torch.cos(t[n_init:, None] * torch.tensor([1.5, 0.7, 2.2], dtype=torch.float64))
        us += 1e-3 * torch.randn(N, 6, dtype=torch.float64)
        prob = torch.where((t > 2.5) & (t < 3.0), 0.99, 0.1).double()
        covs = torch.tensor([1.0, 4.0, 9.0], dtype=torch.float64).repeat(N, 1)
        params = dict(RinsWConfig().iekf, N_init=n_init)
        up = BaseIEKF(**params)
        up.forward(t, us.clone(), prob.clone(), covs)
        st = StreamingIEKF(params)
        st.start(us[:n_init])
        zupts = (prob > params["th_max_zupt"]).double()
        zupts[:n_init] = 1
        for i in range(1, N):
            st.step(dt, us[i], int(zupts[i]), covs[i])
        self.assertLess(float((up.ps[-1] - st.p).abs().max()), 1e-12)
        self.assertLess(float((up.v - st.v).abs().max()), 1e-12)
        self.assertLess(float((up.Rot - st.Rot).abs().max()), 1e-12)
        self.assertLess(float((up.P - st.P).abs().max()), 1e-12)


# --- network --------------------------------------------------------------------------------------------------------

def _sample(gyro, accel, t_ns=0, sid=0):
    class S:
        pass
    s = S()
    s.gyro_rad_s, s.accel_m_s2, s.t_sensor_ns, s.sample_id = tuple(gyro), tuple(accel), t_ns, sid
    return s


@needs_torch
class TestImuNetStreaming(unittest.TestCase):
    def _det(self, stride=1):
        from algorithms.rins_w.detector import RAPTOR_NET_PARAMS, SOURCE_UNTRAINED, ImuNetZuptDetector
        from algorithms.rins_w.upstream.networks import IMUNet
        torch.manual_seed(3)
        net = IMUNet(**RAPTOR_NET_PARAMS)   # RANDOM weights: shape/causality tests only, never a model
        return ImuNetZuptDetector(net, RAPTOR_NET_PARAMS, source=SOURCE_UNTRAINED, stride=stride)

    def test_receptive_field(self):
        self.assertEqual(self._det().rf, 511)

    def test_streaming_equals_batch_and_is_causal(self):
        det = self._det()
        torch.manual_seed(1)
        N = 700
        us = torch.randn(N, 6)
        us[:, 5] += 9.8
        batch = det.batch(us)
        stream = torch.tensor([det.probability(_sample(us[i, :3].tolist(), us[i, 3:].tolist())) for i in range(N)])
        self.assertLess(float((batch - stream).abs().max()), 1e-5)
        us2 = us.clone()
        us2[600:] += 5.0                      # change the future only
        self.assertLess(float((det.batch(us2)[:600] - batch[:600]).abs().max()), 1e-6)
        self.assertFalse(det.trained)

    def test_stride_holds_probability(self):
        det = self._det(stride=5)
        ps = [det.probability(_sample((0.01 * i, 0, 0), (0, 0, 9.8))) for i in range(12)]
        self.assertEqual(ps[0:5], [ps[0]] * 5)
        self.assertEqual(ps[5:10], [ps[5]] * 5)


@needs_torch
class TestModelLoading(unittest.TestCase):
    def setUp(self):
        from algorithms.rins_w.detector import RAPTOR_CHANNELS, RAPTOR_NET_PARAMS
        from algorithms.rins_w.upstream.networks import IMUNet
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        torch.manual_seed(0)
        self.w = self.dir / "net.pt"
        torch.save(IMUNet(**RAPTOR_NET_PARAMS).state_dict(), self.w)
        digest = hashlib.sha256(self.w.read_bytes()).hexdigest()
        self.card = {"format": "raptor-rins-w-model-card/1", "weights_sha256": digest, "training_status": "trained",
                     "input_channels": list(RAPTOR_CHANNELS), "input_frame": "body_flu", "sample_rate_hz": 100,
                     "trained_on": "unit-test fixture", "calibration_profile": "validated_default",
                     "training_record_id": "test"}

    def tearDown(self):
        self.tmp.cleanup()

    def _load(self, **change):
        from algorithms.rins_w.detector import load_trained_detector
        card = dict(self.card, **change)
        p = self.dir / "card.json"
        p.write_text(json.dumps(card), encoding="utf-8")
        return load_trained_detector(self.w, p)

    def test_valid_card_loads(self):
        det = self._load()
        self.assertTrue(det.trained)
        self.assertEqual(det.metadata()["provenance"]["weights_sha256"], self.card["weights_sha256"])

    def test_refusals(self):
        from algorithms.rins_w.detector import IncompatibleModelError
        for change in ({"training_status": "random_init"}, {"weights_sha256": "0" * 64}, {"sample_rate_hz": 200},
                       {"input_channels": ["g"] * 6}, {"input_frame": "sensor"}, {"trained_on": ""},
                       {"format": "x"}):
            with self.assertRaises(IncompatibleModelError, msg=str(change)):
                self._load(**change)

    def test_known_upstream_kaist_weights_refused(self):
        from algorithms.rins_w import detector as D
        digest = self.card["weights_sha256"]
        D.KNOWN_UPSTREAM_WEIGHTS[digest] = dict(next(iter(D.KNOWN_UPSTREAM_WEIGHTS.values())))
        try:
            with self.assertRaisesRegex(D.IncompatibleModelError, "magnetometer"):
                self._load()
        finally:
            del D.KNOWN_UPSTREAM_WEIGHTS[digest]


# --- pipeline -------------------------------------------------------------------------------------------------------

@needs_torch
class TestPipeline(unittest.TestCase):
    def test_config_strict(self):
        import yaml
        from algorithms.baseline_ins.config import InsConfigError
        from algorithms.rins_w.config import DEFAULT_CONFIG, parse_config
        data = yaml.safe_load(DEFAULT_CONFIG.read_text(encoding="utf-8"))
        parse_config(data)
        for mutate in (lambda d: d.update(extra=1), lambda d: d["iekf"].update(N_init=0),
                       lambda d: d["detector"].update(weights="w.pt"), lambda d: d["detector"].update(kind="x")):
            bad = yaml.safe_load(DEFAULT_CONFIG.read_text(encoding="utf-8"))
            mutate(bad)
            with self.assertRaises(InsConfigError):
                parse_config(bad)

    def test_heuristic_fallback_is_labelled(self):
        from algorithms.rins_w import load_config
        outs, pipe = navigate(scenario("c1_square"), load_config(), limit=4500)
        md = pipe.metadata()
        self.assertFalse(md["detector_is_trained_model"])
        self.assertIn("HEURISTIC", md["WARNING"])
        self.assertEqual(md["detector_fallback_reason"], "no trained RAPTOR IMUNet configured")
        self.assertTrue(outs)
        self.assertEqual({o.zupt_source for o in outs}, {"heuristic_fallback"})

    def test_imunet_kind_without_model_refused(self):
        from algorithms.rins_w import RinsWPipeline, load_config
        from dataclasses import replace
        cfg = load_config()
        cfg = replace(cfg, detector=replace(cfg.detector, kind="imunet"))
        with self.assertRaises(ValueError):
            RinsWPipeline(_profile(), config=cfg)

    def test_untrained_network_refused_without_flag(self):
        from algorithms.rins_w import RinsWPipeline
        from algorithms.rins_w.detector import RAPTOR_NET_PARAMS, SOURCE_UNTRAINED, ImuNetZuptDetector
        from algorithms.rins_w.upstream.networks import IMUNet
        det = ImuNetZuptDetector(IMUNet(**RAPTOR_NET_PARAMS), RAPTOR_NET_PARAMS, source=SOURCE_UNTRAINED)
        with self.assertRaises(ValueError):
            RinsWPipeline(_profile(), detector=det)
        pipe = RinsWPipeline(_profile(), detector=det, allow_untrained_detector=True)
        self.assertFalse(pipe.metadata()["detector_is_trained_model"])

    def test_oracle_zupt_tight_nhc_square(self):
        """Synthetic, oracle (truth) ZUPT, tight pseudo-measurement std: the integrated filter tracks the square."""
        from algorithms.rins_w import load_config
        sc = scenario("c1_square")
        outs, pipe = navigate(sc, load_config(pseudo_std_m_s=(0.05, 0.05, 0.05)), OracleDetector(sc.run, sc.labels))
        rmse, final = horizontal_errors(sc, outs)
        self.assertLess(rmse, 0.1)
        self.assertLess(final, 0.1)
        self.assertEqual(pipe.counts["unusable"], 0)

    def test_lever_arm_pivot(self):
        from algorithms.rins_w import load_config
        sc = scenario("c3_pivot_lever")
        det = OracleDetector(sc.run, sc.labels)
        with_l, _ = navigate(sc, load_config(pseudo_std_m_s=(0.05, 0.05, 0.05), lever_arm_m=sc.lever), det)
        without, _ = navigate(sc, load_config(pseudo_std_m_s=(0.05, 0.05, 0.05)), det)
        r1, _ = horizontal_errors(sc, with_l)
        r0, _ = horizontal_errors(sc, without)
        self.assertLess(r1, 0.05)
        self.assertLess(r1, r0 / 5)

    def test_pipeline_causal(self):
        """Outputs up to sample k do not change when later raw samples change."""
        from analysis import synthetic_motion as sm
        from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
        from algorithms.rins_w import RinsWPipeline, load_config
        from calibration.interface import RawImuSample
        sc = scenario("c1_square")
        prof = _profile()
        raws = sm.raw_stream(sc.run, prof, GYRO_OFFSET)[:4000]
        cut = 3600
        changed = raws[:cut] + [RawImuSample(r.sample_id, r.t_sensor_ns, tuple(a + 1.0 for a in r.accel_m_s2),
                                             r.gyro_rad_s, r.temperature_c, r.t_host_ns) for r in raws[cut:]]
        rows = []
        for stream in (raws, changed):
            pipe = RinsWPipeline(prof, config=load_config(), period_ns=sc.run.period_ns)
            rows.append([o.as_row() for o in map(pipe.process, stream) if o is not None and o.sample_id < cut])
        self.assertTrue(rows[0])
        self.assertEqual(rows[0], rows[1])

    def test_dropped_samples_bridged_and_flagged(self):
        from analysis import synthetic_motion as sm
        from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
        from algorithms.rins_w import RinsWPipeline, Status, load_config
        sc = scenario("c1_square")
        prof = _profile()
        raws = sm.raw_stream(sc.run, prof, GYRO_OFFSET)[:4000]
        raws = raws[:3500] + raws[3510:]          # 10 samples (0.1 s) missing
        pipe = RinsWPipeline(prof, config=load_config(), period_ns=sc.run.period_ns)
        outs = [o for o in map(pipe.process, raws) if o is not None]
        self.assertEqual(pipe.counts["bridged_steps"], 1)
        self.assertEqual(outs[-1].status, Status.DEGRADED)
        dts = [b.t_sensor_ns - a.t_sensor_ns for a, b in zip(outs, outs[1:])]
        self.assertEqual(max(dts), 11 * sc.run.period_ns)

    def test_replay_static_recording(self):
        """Raw recording (recorder format) -> replay: stationary drift stays small, header and metadata written."""
        from tests import calibration_fixtures as cf
        from algorithms.rins_w.cli import replay
        from algorithms.rins_w import load_config
        from algorithms.baseline_ins.navigator import load_default_mounting
        with tempfile.TemporaryDirectory() as tmp:
            from tests.test_calibration_runtime import B_BIAS, B_SCALE   # the validated_default profile's sensor
            truth = cf.stationary(3600)
            folder = cf.write_recording(tmp, "RINSWSTATIC", truth, accel_bias=B_BIAS, accel_scale=B_SCALE,
                                        gyro_bias=(0.002, -0.001, 0.0005), accel_noise=0.01, gyro_noise=0.0008,
                                        read_only=False)
            out = Path(tmp) / "out"
            rows, pipe = replay(folder, _profile(), load_default_mounting(), load_config(), out)
            self.assertTrue(rows)
            self.assertLess(math.hypot(rows[-1][4], rows[-1][5]), 0.01)
            header = (out / "navigation.csv").read_text(encoding="utf-8").splitlines()[0].split(",")
            self.assertEqual(tuple(header), pipe.output_header)
            md = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
            self.assertEqual(md["upstream"]["license"], "MIT")
            self.assertGreater(pipe.counts["zupt_steps"], 0.9 * pipe.counts["steps"])

    def test_simulated_live(self):
        from analysis import synthetic_motion as sm
        from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
        from algorithms.rins_w import RinsWPipeline, load_config
        from algorithms.rins_w.cli import simulated_live
        sc = scenario("c1_square")
        prof = _profile()
        pipe = RinsWPipeline(prof, config=load_config(), period_ns=sc.run.period_ns)
        outs, lat, over = simulated_live(pipe, sm.raw_stream(sc.run, prof, GYRO_OFFSET), sc.run.period_ns,
                                         duration_s=35.0, realtime=False)
        self.assertEqual(len(lat), 3500)
        self.assertTrue(outs)


if __name__ == "__main__":
    unittest.main()
