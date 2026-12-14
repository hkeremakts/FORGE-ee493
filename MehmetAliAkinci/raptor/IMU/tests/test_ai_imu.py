"""Focused tests of IMU stage S5 (AI-IMU): upstream reuse and provenance, configuration, causal covariance network,
model bundles, the IEKF navigator behind the S1 front end, the synthetic dataset split and the torch training path.

numpy-only tests run on the Pi; torch tests skip without torch; the real-replay test skips without the recording.
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import tests.helpers  # noqa: F401

try:
    import numpy as np
except ImportError:          # the Pi may run without numpy: S5 needs it, these tests skip
    np = None
try:
    import torch
except ImportError:
    torch = None

from algorithms.ai_imu import upstream

HAVE_UPSTREAM = (upstream.UPSTREAM_SRC / "utils_numpy_filter.py").is_file()


def needs_numpy(cls):
    cls = unittest.skipIf(np is None, "numpy not installed")(cls)
    return unittest.skipUnless(HAVE_UPSTREAM, "third_party/ai-imu-dr not cloned")(cls)


def needs_torch(cls):
    return unittest.skipIf(torch is None, "torch not installed")(needs_numpy(cls))


def random_arrays(seed=0, scale=0.3):
    rng = np.random.default_rng(seed)
    return {"conv1_w": scale * rng.normal(size=(32, 6, 5)), "conv1_b": scale * rng.normal(size=32),
            "conv2_w": scale * rng.normal(size=(32, 32, 5)), "conv2_b": scale * rng.normal(size=32),
            "lin_w": scale * rng.normal(size=(2, 32)), "lin_b": scale * rng.normal(size=2),
            "beta_measurement": np.array([3.0, 3.0]), "u_loc": np.zeros(6), "u_std": np.ones(6),
            "q_factors": np.ones(6), "p0_factors": np.ones(6)}


def short_run(seconds=8.0):
    from analysis.nhc_evaluation import scenarios as NS
    sc = NS.build_all(only=("C1",))[0]
    n = sc.run.nav_start_index + int(seconds * 100)
    return sc.run, n


def navigate(pipe, run, n=None, raws=None):
    from analysis import synthetic_motion as sm
    from analysis.aided_evaluation.synthetic_eval import _profile
    from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
    raws = raws if raws is not None else sm.raw_stream(run, _profile(), GYRO_OFFSET)[:n]
    outs = [o for o in (pipe.process(r) for r in raws) if o is not None]
    pipe.finish()
    return outs


@needs_numpy
class UpstreamReuseTest(unittest.TestCase):
    def test_provenance_pinned_and_unmodified(self):
        info = upstream.provenance()
        self.assertEqual(info["pinned_commit"], upstream.PINNED_COMMIT)
        if info["checked_out_commit"] is not None:
            self.assertEqual(info["checked_out_commit"], upstream.PINNED_COMMIT)
            self.assertFalse(info["tree_modified"])
        self.assertTrue((upstream.UPSTREAM_DIR / "LICENSE").is_file())

    def test_numpy_filter_is_the_upstream_class(self):
        cls = upstream.numpy_iekf()
        self.assertEqual(cls.__name__, "NUMPYIEKF")
        self.assertTrue(Path(__import__(cls.__module__).__file__).resolve().is_relative_to(upstream.UPSTREAM_SRC))

    def test_lie_group_helpers(self):
        N = upstream.numpy_iekf()
        phi = np.array([0.3, -0.2, 0.5])
        R = N.so3exp(phi)
        self.assertAlmostEqual(np.linalg.det(R), 1.0, places=12)
        np.testing.assert_allclose(R @ R.T, np.eye(3), atol=1e-12)
        np.testing.assert_allclose(N.from_rpy(*N.to_rpy(R)), R, atol=1e-12)


class ConfigTest(unittest.TestCase):
    def test_default_and_modes(self):
        from algorithms.ai_imu import MODES, load_config
        cfg = load_config()
        self.assertEqual(cfg.mode, "fixed")
        self.assertEqual(set(MODES), {"fixed", "learned"})
        self.assertEqual(load_config(mode="learned").mode, "learned")

    def test_invalid_rejected(self):
        import yaml
        from algorithms.ai_imu import config as C
        from algorithms.baseline_ins.config import InsConfigError
        data = yaml.safe_load(C.DEFAULT_CONFIG.read_text(encoding="utf-8"))
        for change in ({"mode": "magic"}, {"lever_arm_m": [0.1, 0.2]}, {"format": "x"}):
            bad = dict(data, **change)
            with tempfile.TemporaryDirectory() as d:
                p = Path(d) / "c.yaml"
                p.write_text(yaml.safe_dump(bad), encoding="utf-8")
                with self.assertRaises(InsConfigError):
                    C.load_config(p)

    @needs_numpy
    def test_upstream_values_from_noise_model(self):
        from algorithms.ai_imu import load_config
        from calibration.noise import NoiseModel
        cfg = load_config()
        nm = NoiseModel.load(cfg.ins.noise_model_file())
        v = cfg.upstream_values(nm, "validated", 100.0)
        self.assertAlmostEqual(v["cov_omega"], max(nm.gyro_N) ** 2 * 100.0, places=15)
        self.assertGreater(v["cov_lat"], 0.0)
        self.assertEqual(len(v["g"]), 3)


@needs_numpy
class CausalNetworkTest(unittest.TestCase):
    def test_stream_equals_batch_and_is_causal(self):
        from algorithms.ai_imu.model import CausalMesNet
        net = CausalMesNet(random_arrays(1), (1e-2, 1e-1))
        rng = np.random.default_rng(2)
        u = rng.normal(size=(300, 6))
        batch = net.batch(u)
        net.reset()
        stream = np.array([net.step(x[:3], x[3:]) for x in u])
        np.testing.assert_allclose(stream, batch, rtol=1e-12)
        u2 = u.copy()
        u2[150:] += 4.0
        b2 = CausalMesNet(random_arrays(1), (1e-2, 1e-1)).batch(u2)
        np.testing.assert_array_equal(b2[:150], batch[:150])
        self.assertGreater(np.abs(b2[150:] - batch[150:]).max(), 0.0)
        self.assertTrue(np.all(batch > 0))

    def test_bundle_roundtrip_checksum_and_compatibility(self):
        from algorithms.ai_imu.model import ModelBundle, ModelError
        from algorithms.ai_imu.navigator import check_compatibility
        card = {"model_id": "test", "causal": True, "rate_hz": 100.0, "gravity_m_s2": 9.80665,
                "base_parameters": {"cov_lat": 1e-2, "cov_up": 1e-1}}
        with tempfile.TemporaryDirectory() as d:
            ModelBundle(random_arrays(3), card).save(d)
            b = ModelBundle.load(d)
            self.assertEqual(b.model_id, "test")
            check_compatibility(b, 100.0, 9.80665)
            with self.assertRaises(ModelError):
                check_compatibility(b, 200.0, 9.80665)
            with open(Path(d) / "model.npz", "ab") as fh:
                fh.write(b"x")
            with self.assertRaises(ModelError):
                ModelBundle.load(d)
            card2 = json.loads((Path(d) / "model.json").read_text(encoding="utf-8"))
            card2["causal"] = False
            ModelBundle(random_arrays(3), card2).save(d)
            with self.assertRaises(ModelError):
                ModelBundle.load(d)


@needs_numpy
class NavigatorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from algorithms.ai_imu import AiImuNavigationPipeline, load_config
        from analysis.aided_evaluation.synthetic_eval import _profile
        cls.run_, cls.n = short_run()
        cls.pipe = AiImuNavigationPipeline(_profile(), config=load_config(mode="fixed"), period_ns=cls.run_.period_ns)
        cls.outs = navigate(cls.pipe, cls.run_, cls.n)

    def test_starts_like_s1_and_stays_finite(self):
        steps = [o.step for o in self.outs]
        self.assertEqual(steps[0], "initial")
        self.assertTrue(all(s in ("initial", "propagated") for s in steps))
        p = np.array([o.p for o in self.outs])
        self.assertTrue(np.all(np.isfinite(p)))
        self.assertLess(np.linalg.norm(p[-1, :2]), 5.0)
        np.testing.assert_allclose(self.outs[0].p, (0.0, 0.0, 0.0))

    def test_covariance_healthy_and_mapped(self):
        cov = self.pipe.navigator.covariance
        h = cov.health()
        self.assertTrue(h["finite"])
        self.assertEqual(h["failures"], [])
        P = np.array(cov.P)
        self.assertEqual(P.shape, (15, 15))
        np.testing.assert_allclose(P, P.T, atol=1e-12)
        self.assertGreater(np.linalg.eigvalsh(P).min(), -1e-12)
        self.assertEqual(len(self.outs[-1].sigma), 15)

    def test_output_row_matches_header(self):
        self.assertEqual(len(self.outs[-1].as_row()), len(self.pipe.output_header))
        self.assertEqual(len(self.outs[-1].meas_var), 2)

    def test_s1_with_identity_shares_startup(self):
        from algorithms.baseline_ins import NavigationPipeline
        from analysis.aided_evaluation.synthetic_eval import _profile
        s1 = navigate(NavigationPipeline(_profile(), period_ns=self.run_.period_ns), self.run_, self.n)
        self.assertEqual(s1[0].sample_id, self.outs[0].sample_id)
        np.testing.assert_allclose(s1[0].q, self.outs[0].q, atol=1e-12)

    def test_learned_mode_with_bundle(self):
        from algorithms.ai_imu import AiImuNavigationPipeline, load_config
        from algorithms.ai_imu.model import ModelBundle
        from analysis.aided_evaluation.synthetic_eval import _profile
        card = {"model_id": "rnd", "causal": True, "rate_hz": 100.0, "gravity_m_s2": 9.80665,
                "base_parameters": {"cov_lat": 4e-3, "cov_up": 4e-3}}
        bundle = ModelBundle(random_arrays(4, 0.05), card)
        pipe = AiImuNavigationPipeline(_profile(), config=load_config(mode="learned"), model=bundle,
                                       period_ns=self.run_.period_ns)
        outs = navigate(pipe, self.run_, self.n)
        mv = np.array([o.meas_var for o in outs if o.meas_var is not None])
        self.assertTrue(np.all(np.isfinite(mv)) and np.all(mv > 0))
        self.assertGreater(mv.std(axis=0).max(), 0.0)
        self.assertTrue(pipe.navigator.covariance.health()["finite"])
        self.assertEqual(pipe.navigator.metadata()["model"]["model_id"], "rnd")

    def test_missing_model_fails_clearly(self):
        from algorithms.ai_imu import AiImuNavigationPipeline, load_config
        from algorithms.ai_imu.model import ModelError
        from analysis.aided_evaluation.synthetic_eval import _profile
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ModelError):
                AiImuNavigationPipeline(_profile(), config=load_config(mode="learned", model=d))

    def test_gap_and_duplicate_handled_by_s1_front_end(self):
        from algorithms.ai_imu import AiImuNavigationPipeline, load_config
        from analysis import synthetic_motion as sm
        from analysis.aided_evaluation.synthetic_eval import _profile
        from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
        raws = sm.raw_stream(self.run_, _profile(), GYRO_OFFSET)[:self.n]
        k = self.run_.nav_start_index + 300
        raws = raws[:k] + [raws[k]] + raws[k:k + 50] + raws[k + 53:]
        pipe = AiImuNavigationPipeline(_profile(), config=load_config(), period_ns=self.run_.period_ns)
        outs = navigate(pipe, self.run_, raws=raws)
        steps = {o.step for o in outs}
        self.assertIn("propagated_gap", steps)
        self.assertTrue(np.all(np.isfinite(outs[-1].p)))
        self.assertTrue(pipe.navigator.covariance.health()["finite"])


@needs_numpy
class DatasetTest(unittest.TestCase):
    def test_split_by_whole_trajectory(self):
        from analysis.ai_imu_evaluation import dataset as ds
        s = ds.split_indices()
        self.assertEqual(s, ds.split_indices())
        by = {name: set(idxs) for name, idxs in s.items()}
        self.assertEqual(set(by), {"train", "validation", "test"})
        self.assertFalse(by["train"] & by["test"] or by["train"] & by["validation"] or by["validation"] & by["test"])

    def test_trajectory_deterministic(self):
        from analysis.ai_imu_evaluation import dataset as ds
        a, b = ds.make_trajectory(5), ds.make_trajectory(5)
        self.assertEqual(a.description, b.description)
        np.testing.assert_array_equal(np.array(a.run.f_body[:500]), np.array(b.run.f_body[:500]))

    def test_rpe_windows(self):
        from algorithms.ai_imu.train import rpe_windows
        n = 2001
        p = np.zeros((n, 3))
        p[:, 0] = np.linspace(0.0, 10.0, n)
        R = np.repeat(np.eye(3)[None], n, axis=0)
        i0, i1, ls, dp = rpe_windows(R, p, (1.0, 2.0))
        np.testing.assert_allclose(dp[:, 0], ls, atol=0.06)
        self.assertTrue(all(b > a for a, b in zip(i0, i1)))


@needs_torch
class TorchTrainingPathTest(unittest.TestCase):
    def test_torch_causal_equals_numpy_and_upstream_weights_load(self):
        from algorithms.ai_imu.model import CausalMesNet, arrays_from_state_dict, torch_filter
        from algorithms.ai_imu.train import base_values
        vals = base_values()
        rng = np.random.default_rng(0)
        u = rng.normal(size=(200, 6))
        torch.manual_seed(0)
        orig = torch_filter(vals, np.zeros(6), np.ones(6), causal=False)
        caus = torch_filter(vals, np.zeros(6), np.ones(6), causal=True)
        with torch.no_grad():
            for p in orig.mes_net.parameters():
                p.add_(0.3 * torch.randn_like(p))
        caus.load_state_dict(orig.state_dict())
        caus.eval()
        with torch.no_grad():
            yt = caus.forward_nets(torch.tensor(u)).numpy()
        yn = CausalMesNet(arrays_from_state_dict(caus.state_dict(), np.zeros(6), np.ones(6)),
                          (vals["cov_lat"], vals["cov_up"])).batch(u)
        np.testing.assert_allclose(yn, yt, rtol=1e-6)

    def test_torch_filter_matches_numpy_runtime(self):
        from algorithms.ai_imu import AiImuNavigationPipeline, load_config, upstream as up
        from algorithms.ai_imu.train import base_values, torch_filter
        from analysis.ai_imu_evaluation import dataset as ds
        from analysis.aided_evaluation.synthetic_eval import _profile
        run, n = short_run(6.0)
        pipe = AiImuNavigationPipeline(_profile(), config=load_config(mode="fixed"), period_ns=run.period_ns)
        outs = [o for o in navigate(pipe, run, n) if o.step in ds.INTEGRATED]
        t_ns, u, rot0 = ds.front_end(run)[:3]
        m = len(outs)
        a = {"t_s": (t_ns[:m] - t_ns[0]) / 1e9, "u": u[:m], "rot0": rot0}
        iekf = torch_filter(base_values(), np.zeros(6), np.ones(6))
        iekf.set_Q()
        m = len(a["t_s"])
        covs = iekf.cov0_measurement.unsqueeze(0).repeat(m, 1)
        with torch.no_grad():
            _, _, p, *_ = iekf.run(torch.tensor(a["t_s"]), torch.tensor(a["u"]), covs, torch.zeros(m, 3).double(),
                                   torch.zeros(m, 3).double(), m,
                                   torch.tensor(up.numpy_iekf().to_rpy(a["rot0"])))
        np.testing.assert_allclose(np.array([o.p for o in outs])[:m], p.numpy(), atol=2e-3)


@needs_numpy
class RealReplayTest(unittest.TestCase):
    def test_static_replay_short(self):
        from calibration import replay as cal_replay
        try:
            folder = cal_replay.find_recording("IMUSTATICV1")
        except (FileNotFoundError, ValueError):
            self.skipTest("IMUSTATICV1 not available locally")
        from algorithms.ai_imu import AiImuNavigationPipeline, load_config
        from algorithms.baseline_ins import load_default_mounting
        from algorithms.baseline_ins import replay as ins_replay
        from calibration import profiles
        prof, mounting = profiles.load_profile("validated_default"), load_default_mounting()
        out = Path(tempfile.mkdtemp())
        try:
            last = {}
            meta = ins_replay.replay(folder, prof, mounting, None, out_dir=out, write_csv=False, limit=9000,
                                     sink=lambda o: last.__setitem__("o", o), algorithm="ai_imu",
                                     pipeline_factory=lambda md: AiImuNavigationPipeline.for_recording(
                                         md, prof, mounting, load_config()))
        finally:
            shutil.rmtree(out, ignore_errors=True)
        self.assertTrue(meta["navigation"]["initialization"]["succeeded"])
        o = last["o"]
        # Static recording (truth: no motion). NHC constrains the lateral / vertical body velocity only; the forward
        # channel is the unaided INS (no ZUPT in AI-IMU), so only the lateral position is bounded here, and the
        # forward drift has to stay inside the filter's own 3-sigma.
        self.assertLess(abs(o.p[1]), 0.5)
        self.assertLess(abs(o.p[0]), 3.0 * o.sigma[0])
        self.assertTrue(meta["navigation"]["covariance"]["health"]["finite"])


PI_RUNTIME_SCRIPT = r"""
import sys
BLOCKED = {"torch", "scipy", "matplotlib", "termcolor"}
class Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in BLOCKED:
            raise ModuleNotFoundError(f"blocked for the Pi run-time test: {name}")
        return None
sys.meta_path.insert(0, Block())
sys.path.insert(0, sys.argv[1])
from algorithms.ai_imu import AiImuNavigationPipeline, load_config
from algorithms.ai_imu.model import ModelBundle
from analysis import synthetic_motion as sm
from analysis.nhc_evaluation import scenarios as NS
from calibration.profiles import load_profile
run = NS.build_all(only=("C1",))[0].run
prof = load_profile("validated_default")
raws = sm.raw_stream(run, prof, (0.02, -0.015, 0.01))[:run.nav_start_index + 300]
for mode, model in (("fixed", None), ("learned", ModelBundle.load(sys.argv[2]))):
    pipe = AiImuNavigationPipeline(prof, config=load_config(mode=mode), model=model, period_ns=run.period_ns)
    outs = [o for o in (pipe.process(r) for r in raws) if o is not None]
    assert len(outs) == 300 and pipe.navigator.covariance.health()["finite"], mode
loaded = sorted(m for m in sys.modules if m.split(".")[0] in BLOCKED and
                not getattr(sys.modules[m], "__raptor_placeholder__", False))
print("OK" if not loaded else f"LOADED {loaded}")
"""


@needs_numpy
class PiRuntimeTest(unittest.TestCase):
    """The run-time path (configuration, upstream NUMPYIEKF import, both modes, model loading) needs numpy only:
    torch, scipy, matplotlib and termcolor are made unimportable in a fresh interpreter (Raspberry Pi ARM64 proxy;
    no Pi hardware was used)."""

    def test_runtime_without_torch_scipy_matplotlib(self):
        import subprocess
        import sys
        from algorithms.ai_imu.model import ModelBundle
        root = Path(__file__).resolve().parents[1]
        card = {"model_id": "pi", "causal": True, "rate_hz": 100.0, "gravity_m_s2": 9.80665,
                "base_parameters": {"cov_lat": 4e-3, "cov_up": 4e-3}}
        with tempfile.TemporaryDirectory() as d:
            ModelBundle(random_arrays(5, 0.05), card).save(d)
            res = subprocess.run([sys.executable, "-c", PI_RUNTIME_SCRIPT, str(root), d], capture_output=True,
                                 text=True, timeout=300, cwd=str(root))
        self.assertEqual(res.returncode, 0, res.stderr[-2000:])
        self.assertEqual(res.stdout.strip().splitlines()[-1], "OK", res.stdout[-500:])


if __name__ == "__main__":
    unittest.main()
