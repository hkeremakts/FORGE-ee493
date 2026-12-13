"""Live INS runner against the register-level simulated sensor with a fake clock (no hardware).

This verifies the software path only; the runner is NOT hardware-validated.
"""
import csv
import json
import tempfile
import unittest
from pathlib import Path

import tests.helpers  # noqa: F401
from tests.helpers import FakeClock
from acquisition import config as acq_config
from acquisition.sensor_lock import SensorLock
from algorithms.baseline_ins import load_config, load_default_mounting
from algorithms.baseline_ins import replay as ins_replay
from algorithms.baseline_ins.live import EXIT_OK, EXIT_REFUSED, EXIT_STARTUP_FAILED, LiveRunner
from calibration import profiles


def make_runner(tmp, letter, duration_s=40.0, simulate=True, covariance="off"):
    clock = FakeClock()
    return LiveRunner(profiles.load_profile(letter), load_default_mounting(), load_config(), covariance=covariance,
                      duration_s=duration_s, out_root=Path(tmp) / "live", simulate=simulate,
                      status_file=Path(tmp) / "status.json", clock=clock, sleep=clock.sleep, install_signals=False,
                      quiet=True)


class LiveRunnerSimulated(unittest.TestCase):
    def test_profile_a_session_is_replayable_bit_for_bit(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = make_runner(tmp, "A")
            self.assertEqual(runner.run(), EXIT_OK)
            d = runner.session_dir
            names = {p.name for p in d.iterdir()}
            for name in ("imu_raw.csv", "metadata.json", "events.log", "navigation.csv", "summary.json",
                         "checksums.sha256"):
                self.assertIn(name, names)
            summary = json.loads((d / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["exit_reason"], "duration_reached")
            self.assertIn("NOT hardware-validated", summary["validation"])
            self.assertGreater(summary["navigation_outputs"], 900)
            self.assertIsNotNone(summary["processing_time_per_sample"]["p95_us"])
            self.assertAlmostEqual(summary["output_rate_hz_mean"], 100.0, delta=2.0)
            status = json.loads((Path(tmp) / "status.json").read_text(encoding="utf-8"))
            self.assertTrue(status["status"].startswith("stopped"))
            # The recorded raw stream replays offline to the identical navigation output
            out = Path(tmp) / "replay"
            ins_replay.replay(d, profiles.load_profile("A"), load_default_mounting(), load_config(), covariance=False,
                              out_dir=out)
            with open(d / "navigation.csv", newline="") as a, open(out / "navigation.csv", newline="") as b:
                self.assertEqual(list(csv.reader(a)), list(csv.reader(b)))

    def test_profile_b_startup_rejected(self):
        """The simulated scene has a 0.44 m/s^2 accelerometer norm error after profile B: startup is refused."""
        with tempfile.TemporaryDirectory() as tmp:
            runner = make_runner(tmp, "B")
            self.assertEqual(runner.run(), EXIT_STARTUP_FAILED)
            summary = json.loads((runner.session_dir / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["navigation_outputs"], 0)
            self.assertEqual(summary["exit_reason"], "startup_rejected")

    def test_refused_when_the_sensor_is_owned(self):
        """Same I2C lock as the raw recorder: a second owner is refused before the bus is opened."""
        cfg = acq_config.load()
        lock = SensorLock(int(cfg["sensor"]["bus"]), int(cfg["sensor"]["address"]), label="test-recorder")
        try:
            with tempfile.TemporaryDirectory() as tmp:
                runner = make_runner(tmp, "B", simulate=False)
                self.assertEqual(runner.run(), EXIT_REFUSED)
                self.assertIsNone(runner.session_dir)
        finally:
            lock.release()

    def test_covariance_on_in_live(self):
        try:
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest("numpy not installed")
        with tempfile.TemporaryDirectory() as tmp:
            runner = make_runner(tmp, "A", duration_s=32.0, covariance="on")
            self.assertEqual(runner.run(), EXIT_OK)
            with open(runner.session_dir / "navigation.csv", newline="") as handle:
                row = next(csv.DictReader(handle))
            self.assertNotEqual(row["sigma_px_m"], "")


if __name__ == "__main__":
    unittest.main()
