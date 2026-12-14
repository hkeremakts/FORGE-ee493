"""S4.2 training / evaluation tooling (analysis.rins_w_evaluation). Synthetic, small and CPU-only: no trained weights
are needed (a tiny training run writes its own into a temporary folder)."""
from dataclasses import replace
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

try:
    import torch
except ImportError:                      # torch is optional for the rest of the suite
    torch = None


def _fake_set(n_traj, n, seed):
    """Labelled arrays shaped like trajectories.build output: rest = gravity only, motion = extra excitation."""
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n_traj):
        lab = np.zeros(n, dtype=bool)
        lab[: n // 3] = True
        lab[2 * n // 3:] = True
        us = np.zeros((n, 6), dtype=np.float32)
        us[:, 5] = 9.80665
        us += rng.normal(0, 0.01, (n, 6)).astype(np.float32)
        us[~lab, 2] += rng.normal(0, 0.3, int((~lab).sum())).astype(np.float32)
        us[~lab, 0] += rng.normal(0, 0.5, int((~lab).sum())).astype(np.float32)
        out.append({"us": us, "labels": lab, "t_ns": np.arange(n, dtype=np.int64) * 10_000_000})
    return out


class Splits(unittest.TestCase):
    def test_partitions_use_disjoint_seeds(self):
        from analysis.rins_w_evaluation import trajectories as T
        seeds = {p: {T.seed_of(p, i) for i in range(T.DEFAULT_COUNTS[p])} for p in T.DEFAULT_COUNTS}
        self.assertFalse(seeds["train"] & seeds["val"])
        self.assertFalse(seeds["train"] & seeds["test"])
        self.assertFalse(seeds["val"] & seeds["test"])
        # whole trajectories per partition: no index range can overlap the next partition
        for p, off in T.PARTITION_OFFSET.items():
            self.assertLess(T.DEFAULT_COUNTS[p], 10000, p)

    def test_mission_is_deterministic_and_starts_at_rest(self):
        import random
        from analysis.rins_w_evaluation import trajectories as T
        a = T._mission(random.Random(T.seed_of("val", 3)))
        b = T._mission(random.Random(T.seed_of("val", 3)))
        self.assertEqual(a, b)
        speed, _, _, _ = a
        first_motion = min(t for t, _, _ in speed)
        self.assertGreaterEqual(first_motion, 2.5)     # covers the 2 s RINS-W alignment window


@unittest.skipIf(torch is None, "torch not installed")
class TrainingSmoke(unittest.TestCase):
    def test_tiny_training_writes_a_loadable_model(self):
        from algorithms.rins_w.detector import load_trained_detector
        from analysis.rins_w_evaluation import train as TR
        sets = {"train": _fake_set(4, 2400, 1), "val": _fake_set(2, 2400, 2)}
        settings = replace(TR.TrainSettings(), max_epochs=2, steps_per_epoch=3, batch=2, crop=600, patience=2,
                           threads=1)
        with tempfile.TemporaryDirectory() as d:
            net, record = TR.train(sets, d, settings, progress=lambda *_: None)
            self.assertEqual(record["epochs_run"], 2)
            self.assertEqual(len(record["normalisation"]["mean_u"]), 6)
            w = Path(d) / record["weights"]
            card = TR.write_model_card(Path(d) / "card.json", record, {"note": "test"}, {})
            self.assertEqual(card["model_status"], "pilot_synthetic_not_validated")
            det = load_trained_detector(w, Path(d) / "card.json")
            self.assertTrue(det.trained)
            # normalisation travels inside the state_dict
            state = torch.load(w, map_location="cpu", weights_only=True)
            mean = [v for k, v in state.items() if k.endswith("mean_u")][0]
            np.testing.assert_allclose(mean.numpy().ravel(), record["normalisation"]["mean_u"], rtol=1e-6)
            # a tampered card is refused
            bad = dict(json.loads((Path(d) / "card.json").read_text()), weights_sha256="0" * 64)
            (Path(d) / "bad.json").write_text(json.dumps(bad))
            with self.assertRaises(Exception):
                load_trained_detector(w, Path(d) / "bad.json")

    def test_sequence_logits_are_causal(self):
        from algorithms.rins_w.detector import RAPTOR_NET_PARAMS
        from algorithms.rins_w.upstream.networks import IMUNet
        from analysis.rins_w_evaluation import train as TR
        torch.manual_seed(0)
        net = IMUNet(**RAPTOR_NET_PARAMS)
        net.set_normalized_factors(torch.zeros(6), torch.ones(6))
        us = _fake_set(1, 900, 3)[0]["us"]
        z = TR.sequence_logits(net, us)
        us2 = us.copy()
        us2[600:] += 5.0                           # future change must not move earlier outputs
        z2 = TR.sequence_logits(net, us2)
        torch.testing.assert_close(z[:600], z2[:600])
        self.assertFalse(torch.allclose(z[600:], z2[600:]))


class DetectorMetrics(unittest.TestCase):
    def test_false_stop_breakdown_counts_conditions(self):
        from analysis.rins_w_evaluation import detector_eval as DE
        cond = {"moving": np.array([1, 1, 1, 1, 0, 0], bool), "constant_velocity": np.array([1, 1, 0, 0, 0, 0], bool),
                "slow": np.array([0, 0, 1, 0, 0, 0], bool), "vibrating": np.array([0, 0, 0, 0, 1, 0], bool)}
        pred = np.array([1, 0, 1, 1, 1, 0], bool)
        b = DE.false_stop_breakdown(cond, pred)
        self.assertAlmostEqual(b["false_stop_s"], 0.03)
        self.assertAlmostEqual(b["constant_velocity_declared_stationary_fraction"], 0.5)
        self.assertAlmostEqual(b["slow_declared_stationary_fraction"], 1.0)
        self.assertAlmostEqual(b["other_motion_false_stop_s"], 0.01)
        self.assertAlmostEqual(b["vibrating_rest_detected_fraction"], 1.0)   # sample 4: vibrating rest, detected


if __name__ == "__main__":
    unittest.main()
