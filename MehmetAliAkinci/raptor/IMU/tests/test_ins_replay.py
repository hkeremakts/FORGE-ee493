"""Baseline INS replay of real recordings (skipped when the raw recordings are not on this computer)."""
import json
import tempfile
import unittest
from pathlib import Path

import tests.helpers  # noqa: F401
from algorithms.baseline_ins import load_config, load_default_mounting
from algorithms.baseline_ins import replay as ins_replay
from calibration import profiles
from calibration import replay as cal_replay
from calibration.errors import RawDataProtectionError


def _find(tag):
    try:
        return cal_replay.find_recording(tag)
    except FileNotFoundError:
        return None


STATIC = _find("IMUSTATICV1")


@unittest.skipIf(STATIC is None, "IMUSTATICV1 raw recording not on this computer")
class StaticRecordingRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.outputs = []
        cls.meta = ins_replay.replay(STATIC, profiles.load_profile("B"), load_default_mounting(), load_config(),
                                     covariance=False, write_csv=False, sink=cls.outputs.append)

    def test_epochs_and_status(self):
        nav = self.meta["navigation"]
        self.assertEqual(nav["status"], "ok")
        self.assertEqual(nav["counts"]["inputs_before_navigation"], 3000)
        self.assertEqual(len(self.outputs), 57056)
        self.assertEqual(nav["counts"]["integrated_steps"], 57055)
        self.assertEqual(nav["counts"]["bridged_steps"], 0)
        self.assertTrue(nav["initialization"]["succeeded"])
        self.assertAlmostEqual(self.outputs[-1].elapsed_s, 570.55, places=6)

    def test_attitude_matches_independent_integration(self):
        """Orientation change of the navigator = the calibration study's independent numpy integration of the same
        calibrated rates (recomputed here, not a hard-coded value)."""
        try:
            import numpy as np
            from analysis.calibration_study.static_drift import quaternion_attitude_error
        except ImportError:
            self.skipTest("numpy not installed")
        from algorithms.baseline_ins import quaternion as quat
        gyro = np.array([o.gyro for o in self.outputs])
        independent = quaternion_attitude_error(gyro, 0.01)
        q0 = quat.conjugate(self.outputs[0].q)
        nav = np.array([__import__("math").degrees(quat.rotation_angle(quat.multiply(q0, o.q))) for o in self.outputs])
        self.assertLess(np.abs(nav - independent).max(), 1e-9)
        self.assertGreater(nav[-1], 1.0)          # a real, unsuppressed drift

    def test_no_artificial_constraint(self):
        """Unaided INS: the stationary recording drifts freely (no velocity reset, no clamped z)."""
        last = self.outputs[-1]
        self.assertGreater(abs(last.p[2]), 1.0)
        self.assertGreater(max(abs(x) for x in last.v), 1.0)

    def test_raw_folder_protected(self):
        with self.assertRaises(RawDataProtectionError):
            ins_replay.replay(STATIC, profiles.load_profile("B"), out_dir=STATIC / "nav", limit=10)


@unittest.skipIf(STATIC is None, "IMUSTATICV1 raw recording not on this computer")
class ReplayOutputs(unittest.TestCase):
    def test_csv_metadata_and_profiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            for letter in ("A", "B", "C"):
                prof = profiles.load_profile(letter, allow_experimental=letter == "C")
                out = Path(tmp) / letter
                meta = ins_replay.replay(STATIC, prof, load_default_mounting(), load_config(), covariance=False,
                                         out_dir=out, limit=3500)
                self.assertEqual(meta["navigation"]["status"], "ok", letter)
                lines = (out / "navigation.csv").read_text(encoding="utf-8").splitlines()
                self.assertEqual(len(lines), 1 + 500)       # 3000 startup-window inputs, 500 epochs
                saved = json.loads((out / "navigation_metadata.json").read_text(encoding="utf-8"))
                self.assertEqual(saved["calibration"]["profile"]["profile_id"], prof.profile_id)
                self.assertIn("mounting", saved["calibration"])
                self.assertIn("conventions", saved["navigation"])
                self.assertTrue(saved["input"]["checksums_verified_before_and_after"])

    def test_experimental_profile_needs_authorization(self):
        from calibration.errors import CalibrationConfigError
        with self.assertRaises(CalibrationConfigError):
            profiles.load_profile("C")


if __name__ == "__main__":
    unittest.main()
