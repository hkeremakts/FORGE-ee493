"""analyze_heading_tests on synthetic recordings of the acceptance procedures (replayed with config.yaml)."""
from pathlib import Path
import tempfile
import unittest

import synth
import analyze_heading_tests as aht
import dataset
import imu_driver


def write_recording(folder, label, stream):
    writer = dataset.Writer(folder, {"label": label, "note": "synthetic", "rate_hz_nominal": 100.0,
                                     "dlpf": {"gyro": {"DLPF_CFG": 4}, "accel": {"A_DLPF_CFG": 4}}})
    n, last = 0, None
    for t_ns, raw, flags in stream:
        writer.sample(imu_driver.Sample(t_ns, raw, flags))
        first = t_ns if n == 0 else first
        n, last = n + 1, t_ns
    span = (last - first) / 1e9
    writer.close("complete", stats={"samples": n, "duration_s": span, "mean_rate_hz": (n - 1) / span, "gaps": 0,
                                    "long_gaps": 0, "read_errors": 0, "outages": 0, "register_changes": 0,
                                    "cpu_percent_one_core": 2.0, "late_cycles": 0})


class AcceptanceTest(unittest.TestCase):
    def run_test(self, label, profile, **options):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        folder = Path(root.name) / f"20261215_120000_{label}"
        write_recording(folder, label, synth.samples(profile, **options))
        summary, _, _ = aht.analyze(folder)
        self.assertTrue((folder / "acceptance" / "summary.json").exists())
        self.assertIn(summary["test"], aht.report(summary))
        return summary

    def test_t1_static_passes_with_frozen_heading(self):
        s = self.run_test("T1_static", synth.until(330))
        r = s["result"]
        self.assertEqual(s["test"], "T1")
        self.assertTrue(s["rate"]["pass"])
        self.assertTrue(r["pass"], r)
        self.assertLess(abs(r["drift_deg_per_min"]), 0.05)
        self.assertGreater(r["stationary_fraction"], 0.98)

    def test_t2_turns_errors_by_direction(self):
        parts, t = [], 25.0
        for i in range(10):
            parts.append(synth.turn(t, 3.0, 90.0 if i % 2 == 0 else -90.0))
            t += 10.0
        s = self.run_test("T2_turns", synth.until(t + 5, *parts))
        r = s["result"]
        self.assertEqual(r["turns_counted"], 10, r)
        self.assertEqual(r["ccw_plus90"]["n"], 5)
        self.assertEqual(r["cw_minus90"]["n"], 5)
        self.assertLess(r["all"]["max_abs"], 1.0)
        self.assertNotIn("warning", r)

    def test_t2_expected_sequence_must_match_the_count(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        folder = Path(root.name) / "20261215_120000_T2_turns"
        write_recording(folder, "T2_turns", synth.samples(synth.until(40, synth.turn(25, 3, 90))))
        summary, _, _ = aht.analyze(folder, expected=[90.0, -90.0])
        self.assertIn("1 turns found, 2 expected", summary["result"]["error"])
        summary, _, _ = aht.analyze(folder, expected=[90.0])
        self.assertLess(abs(summary["result"]["turns"][0]["error_deg"]), 1.0)

    def test_t3_closure(self):
        s = self.run_test("T3_360", synth.until(45, synth.turn(25, 8, 360.0)))
        r = s["result"]
        self.assertEqual(r["expected_deg"], 360.0)
        self.assertLess(abs(r["closure_error_deg"]), 1.0)

    def test_t4_wait_after_motion(self):
        s = self.run_test("T4_wait", synth.until(65, synth.turn(25, 4, 45.0)))
        (w,) = s["result"]["waits"]
        self.assertLess(w["delay_s"], 4.0)
        self.assertGreater(w["stationary_duration_s"], 30.0)
        self.assertLess(abs(w["max_abs_heading_change_while_stationary_deg"]), 0.01)   # provisional increment only

    def test_t5_lift_and_return(self):
        out = synth.until(50, synth.turn(25, 2, 20.0), synth.turn(27, 2, -20.0))
        s = self.run_test("T5_lift", out, acc_shake=lambda t: 0.05 if 25 <= t < 29 else 0.0)
        r = s["result"]
        self.assertEqual(r["spurious_rotation"]["n"], 1)
        self.assertLess(r["spurious_rotation"]["max_abs"], 0.5)
        self.assertGreater(r["lifts"][0]["max_abs_excursion_during_handling_deg"], 10.0)

    def test_label_inference(self):
        self.assertEqual(aht.infer_test("T3_360"), "T3")
        self.assertEqual(aht.infer_test("t2"), "T2")
        self.assertIsNone(aht.infer_test("T12"))
        self.assertIsNone(aht.infer_test("static"))


if __name__ == "__main__":
    unittest.main()
