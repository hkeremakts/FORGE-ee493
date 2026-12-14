"""analyze_static on a synthetic static recording with known noise, bias-temperature slope and events."""
from pathlib import Path
import tempfile
import unittest

import numpy as np

import fakes  # noqa: F401  (import path)
import analyze_static
import dataset
import imu_driver


def synthetic(folder, seconds=120.0, rate=100.0, seed=1):
    """Static sensor, z up. Gyro x bias rises 0.02 deg/s per degC while the temperature goes 30 -> 32 C;
    gyro noise 0.05 deg/s, accel noise 2 mg; one register event with 1 s of reinit samples at 60 s."""
    rng = np.random.default_rng(seed)
    n = int(seconds * rate)
    t_ns = 5_000_000_000 + np.round(np.arange(n) * 1e9 / rate + rng.normal(0, 2e5, n)).astype(np.int64)
    t_s = (t_ns - t_ns[0]) / 1e9
    temp = 30 + 2 * t_s / seconds
    gyro = np.stack([0.5 + 0.02 * (temp - 30), np.full(n, -0.3), np.full(n, 0.1)], axis=1)
    gyro += rng.normal(0, 0.05, (n, 3))
    acc = np.array([0.0, 0.0, 1.0]) + rng.normal(0, 0.002, (n, 3))
    raw = np.column_stack([np.round(acc * dataset.ACCEL_LSB_PER_G), np.round((temp - 21) * 333.87),
                           np.round(gyro * dataset.GYRO_LSB_PER_DPS)]).astype(int)
    raw = raw[:, [0, 1, 2, 3, 4, 5, 6]]
    flags = np.where((t_s >= 60) & (t_s < 61), imu_driver.FLAG_REINIT, 0)
    writer = dataset.Writer(folder, {"label": "synthetic", "note": "test", "rate_hz_nominal": rate,
                                     "dlpf": {"gyro": {"DLPF_CFG": 4}, "accel": {"A_DLPF_CFG": 4}}})
    writer.event(int(t_ns[0]), "start", {})
    for i in range(n):
        writer.sample(imu_driver.Sample(int(t_ns[i]), tuple(int(v) for v in raw[i]), int(flags[i])))
        if i == int(60 * rate):
            writer.event(int(t_ns[i]), "register_changed", {"changed": {"CONFIG": ["0x04", "0x00"]}})
    writer.event(int(t_ns[-1]), "stop", {"status": "complete"})
    writer.close("complete")


class AnalyzeStaticTest(unittest.TestCase):
    def test_statistics_match_the_synthetic_truth(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "20261215_120000_synthetic"
            synthetic(folder)
            s = analyze_static.analyze(folder)
            self.assertAlmostEqual(s["timing"]["mean_rate_hz"], 100, delta=0.5)
            self.assertEqual(s["timing"]["flagged"]["reinit"], 100)
            self.assertEqual(s["events"], {"start": 1, "register_changed": 1, "stop": 1})
            self.assertAlmostEqual(s["gyro_dps"]["z"]["std_dps"], 0.05, delta=0.005)
            self.assertAlmostEqual(s["gyro_dps"]["y"]["mean_dps"], -0.3, delta=0.01)
            self.assertAlmostEqual(s["accel_g"]["x"]["std_g"], 0.002, delta=0.0003)
            fit = s["bias_vs_temperature"]["fit"]
            self.assertAlmostEqual(fit["x"]["slope_dps_per_c"], 0.02, delta=0.005)
            self.assertAlmostEqual(fit["z"]["slope_dps_per_c"], 0.0, delta=0.005)
            w = s["windows"]
            self.assertEqual(w["start_windows"], 40)
            self.assertIn("5.0", w["metrics"]["omega_dps"]["k"])
            self.assertLess(w["combined"]["5.0"]["fraction_later_above_either"], 0.1)
            h = s["plain_heading"]
            self.assertLess(h["tilt_of_sensor_z_from_up_deg"], 0.5)
            self.assertLess(abs(h["slope_deg_per_min"]), 0.5)        # z bias constant: drift only from noise
            for name in ("summary.json", "timeseries.png", "bias_vs_temp.png", "windows.png"):
                self.assertTrue((folder / "analysis" / name).stat().st_size > 0, name)
            self.assertIn("synthetic", analyze_static.report(s))
            self.assertIn("gyro DLPF 4", analyze_static.comparison([s, s]))

    def test_window_threshold_counts_motion_declarations(self):
        flags = np.array([True, True, True, False, True, True, True, True, False])
        self.assertEqual(analyze_static._runs(flags, 3), 2)


if __name__ == "__main__":
    unittest.main()
