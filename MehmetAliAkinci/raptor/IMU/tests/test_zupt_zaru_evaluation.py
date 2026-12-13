"""S2 evaluation infrastructure: detector confusion metrics, ground-truth labels, scenario determinism, truth
alignment of the INS heading convention, chi-square bounds, oracle interface."""
import math
import unittest

import tests.helpers  # noqa: F401

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "numpy not installed")
class MetricsTests(unittest.TestCase):
    def test_detector_metrics_toy(self):
        from analysis.aided_evaluation.metrics import detector_metrics
        t = np.arange(20) * 0.1
        label = np.array([0] * 5 + [1] * 10 + [0] * 5, dtype=bool)
        pred = np.array([0] * 7 + [1] * 10 + [0] * 3, dtype=bool)      # entry 0.2 s late, exit 0.2 s late
        m = detector_metrics(t, label, pred)
        self.assertEqual((m["TP"], m["TN"], m["FP"], m["FN"]), (8, 8, 2, 2))
        self.assertAlmostEqual(m["precision"], 0.8)
        self.assertAlmostEqual(m["recall"], 0.8)
        self.assertAlmostEqual(m["f1"], 0.8)
        self.assertAlmostEqual(m["entry_latency"]["mean_s"], 0.2, places=9)
        self.assertAlmostEqual(m["exit_latency"]["mean_s"], 0.2, places=9)
        self.assertAlmostEqual(m["false_stationary_duration_s"], 0.2, places=9)

    def test_chi2_bounds(self):
        from analysis.aided_evaluation.metrics import chi2_mean_bounds
        lo, hi = chi2_mean_bounds(3, 25)
        self.assertLess(lo, 3.0)
        self.assertGreater(hi, 3.0)
        self.assertAlmostEqual(lo, 47.21 / 25, delta=0.01)   # chi2(75) 0.5 % and 99.5 % quantiles / 25
        self.assertAlmostEqual(hi, 110.29 / 25, delta=0.01)

    def test_truth_in_the_ins_heading_frame(self):
        """The INS starts at yaw 0 by convention; the truth is rotated by -yaw0 before comparison."""
        from algorithms.zupt_zaru_ins import load_config
        from analysis import synthetic_motion as sm
        from analysis.aided_evaluation.metrics import TruthComparison
        from analysis.aided_evaluation.synthetic_eval import gyro_residual_offset, navigate
        traj = sm.EulerTrajectory(10.0, x=sm.Scalar(ramps=((2.0, 4.0, 1.0),)), yaw=sm.Scalar(math.radians(30)))
        run = sm.sample(traj, prefix_s=30.0)
        outs, pipe, _ = navigate(run, load_config(mode="baseline"))
        cmp = TruthComparison(run, outs, gyro_residual_offset(pipe))
        self.assertAlmostEqual(math.degrees(cmp.yaw0_rad), 30.0, places=6)
        s = cmp.summary()
        self.assertLess(abs(s["final_yaw_error_deg"]), 0.05)
        self.assertLess(s["final_horizontal_error_m"], 0.05)


class ScenarioTests(unittest.TestCase):
    def test_labels_and_determinism(self):
        from analysis.aided_evaluation import scenarios as S
        a = S.build_all({"05"})[0]
        b = S.build_all({"05"})[0]
        self.assertEqual(a.run.f_body[:5000], b.run.f_body[:5000])
        self.assertEqual(a.labels, b.labels)
        k0 = a.run.nav_start_index
        self.assertTrue(all(a.labels[:k0]))                       # startup prefix at rest
        moving = [k for k, lab in enumerate(a.labels) if not lab]
        self.assertTrue(moving)
        k = moving[len(moving) // 2]
        self.assertGreater(math.hypot(*a.run.truth_v[k][:2]) + math.hypot(*a.run.truth_a[k][:2]), 0.0)

    def test_every_scenario_number_is_registered(self):
        from analysis.aided_evaluation import scenarios as S
        nums = [n for n, _ in S.BUILDERS]
        base = sorted({n.rstrip("abc") for n in nums}, key=int)
        self.assertEqual(base, [f"{i:02d}" for i in range(1, 18)])
        self.assertEqual(len(nums), len(set(nums)))

    def test_oracle_interface(self):
        from analysis.aided_evaluation.oracle import OracleDetector
        od = OracleDetector({10: True, 20: False})
        self.assertTrue(od.is_oracle)
        for name in ("update", "invalidate", "reset_all", "metadata"):
            self.assertTrue(callable(getattr(od, name)))


if __name__ == "__main__":
    unittest.main()
