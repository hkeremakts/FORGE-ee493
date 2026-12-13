"""Regression tests on the real calibration recordings (datasets/raw/static/, not in Git).

Each test is skipped when its recordings are not on this computer (download them with scripts/download.ps1) or when
numpy is missing. The expected values are the historical results; tolerances are the reproduction tolerances of the
report (exact to the printed digits where the historical value was reproduced exactly).
"""
import math
from pathlib import Path
import unittest

import tests.helpers  # noqa: F401

from calibration import profiles, replay
from calibration.calibrator import CalibrationStatus

IMU = Path(__file__).resolve().parent.parent
RAW = IMU / "datasets" / "raw" / "static"

try:
    import numpy as np  # noqa: F401
    import yaml
    from analysis.calibration_study import registry, study
    NUMPY = None
except ImportError as error:
    NUMPY = str(error)


def have(*tags):
    return all(any(RAW.glob(f"{tag}_*")) for tag in tags)


SIX = [f"CALS{n:02d}{a}{s}" for n in (1, 2, 3) for a in "XYZ" for s in ("POS", "NEG")]


@unittest.skipIf(not have("IMUSTATICV1"), "IMUSTATICV1 is not on this computer")
class StaticRecordingRuntime(unittest.TestCase):
    """Runtime module only (no numpy): also runs on the Raspberry Pi if the recording is there."""

    @classmethod
    def setUpClass(cls):
        cls.folder = replay.find_recording("IMUSTATICV1")
        cls.result = replay.replay(cls.folder, profiles.load_profile(), write_csv=False)

    def test_startup_bias_reproduced(self):
        cal = self.result["calibration"]
        self.assertEqual(cal["status"], CalibrationStatus.CALIBRATED)
        bias = [math.degrees(b) for b in cal["session"]["gyro_bias_rad_s"]]
        for got, want in zip(bias, (1.12324682, 0.10265140, -1.14422646)):
            self.assertAlmostEqual(got, want, places=7)
        self.assertEqual(cal["session"]["startup"]["samples_accepted"], 3000)

    def test_accelerometer_norm(self):
        st = self.result["statistics"]
        self.assertEqual(st["samples"], 60056)
        self.assertEqual(st["ready_samples"], 57056)
        self.assertAlmostEqual(st["accel_norm_rmse_vs_g_m_s2"]["raw"], 0.44784546, places=7)
        self.assertAlmostEqual(st["accel_norm_rmse_vs_g_m_s2"]["calibrated"], 0.01820550, places=7)
        self.assertAlmostEqual(st["accel_norm_mean_m_s2"]["calibrated"], 9.80656778, places=7)

    def test_residual_gyro_mean(self):
        mean = self.result["statistics"]["gyro_mean_deg_s"]["calibrated"]
        for got, want in zip(mean, (-0.00538632, -0.00031415, 0.00596923)):
            self.assertAlmostEqual(got, want, places=7)


@unittest.skipIf(NUMPY, NUMPY)
class Study(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cfg = yaml.safe_load((IMU / "configs/calibration/analysis.yaml").read_text(encoding="utf-8"))
        cls.hist = cfg["historical"]
        cls.study = study.Study(registry.Registry(), cfg, progress=lambda *a: None)

    @unittest.skipIf(not have(*SIX), "six-position recordings are not on this computer")
    def test_accelerometer_coefficients_and_validation(self):
        result = self.study.accelerometer()
        fit = result["fit"]
        for k, axis in enumerate("xyz"):
            self.assertAlmostEqual(fit["bias_m_s2"][k], self.hist["accelerometer"]["bias_m_s2"][axis], delta=1e-6)
            self.assertAlmostEqual(fit["scale"][k], self.hist["accelerometer"]["scale"][axis], delta=1e-7)
        m = result["metrics"]["configured"]["SET03"]
        self.assertEqual(m["role"], "validation")
        self.assertAlmostEqual(m["norm_rmse_of_means_raw"], 0.323392, places=6)
        self.assertAlmostEqual(m["norm_rmse_of_means_calibrated"], 0.014529, places=6)
        tilt = result["tilt_metrics"]["configured"]
        self.assertAlmostEqual(tilt["norm_rmse_of_means_raw"], 0.360055, places=6)
        self.assertAlmostEqual(tilt["norm_rmse_of_means_calibrated"], 0.027571, places=6)
        self.assertEqual([t["tag"] for t in result["tilt"]], ["CALTILT01R2", "CALTILT02", "CALTILT03", "CALTILT04"])
        static = result["static"]["configured"]
        self.assertAlmostEqual(static["raw_rmse"], 0.44784546, places=8)
        self.assertAlmostEqual(static["calibrated_rmse"], 0.01820550, places=8)

    @unittest.skipIf(not have("IMUSTATICV1"), "IMUSTATICV1 is not on this computer")
    def test_static_drift_reproduced(self):
        r = self.study.static_drift()
        a = r["angles"]
        self.assertAlmostEqual(a["raw_z"]["final_deg"], -649.432443, places=5)
        self.assertAlmostEqual(a["raw_z"]["rmse_deg"], 375.099084, places=5)
        self.assertAlmostEqual(a["bias_corrected_z"]["final_deg"], 3.405966, places=5)
        self.assertAlmostEqual(a["bias_corrected_z"]["rmse_deg"], 1.825670, places=5)
        self.assertAlmostEqual(a["bias_corrected_projected"]["final_deg"], 3.807966, places=5)
        self.assertAlmostEqual(a["bias_corrected_projected"]["rmse_deg"], 2.045938, places=5)
        self.assertEqual(r["windows"]["startup_samples"], [0, 3000])

    @unittest.skipIf(not have("GXCALP01", "GYCALP01", "GZCALP01", "GXVALP90", "GYVALP90", "GZVALN180"),
                     "rotation recordings are not on this computer")
    def test_gyro_scales_and_validation_conclusions(self):
        """Scales agree with the historical ones within the window sensitivity; conclusions are unchanged."""
        g = self.study.gyroscope()["axes"]
        for axis in "xyz":
            hist = self.hist["gyroscope"]["scale"][axis]
            sc = g[axis]["scale"]
            self.assertLess(abs(sc["main_offline"]["scale"] - hist), 2.5e-4, axis)
            self.assertLess(abs(sc["main_offline"]["scale"] - hist), sc["window_sensitivity"]["range"], axis)
        v = {axis: g[axis]["validation"]["historical_scale"] for axis in "xyz"}
        self.assertLess(v["x"]["rmse_bias_and_scale_deg"], v["x"]["rmse_bias_only_deg"])     # scale helps x
        self.assertGreater(v["y"]["rmse_bias_and_scale_deg"], v["y"]["rmse_bias_only_deg"])  # but not y
        self.assertGreater(v["z"]["rmse_bias_and_scale_deg"], v["z"]["rmse_bias_only_deg"])  # nor z
        for axis, (before, after) in {"x": (1.177, 0.777), "y": (0.927, 1.043), "z": (1.929, 2.154)}.items():
            self.assertAlmostEqual(v[axis]["rmse_bias_only_deg"], before, delta=0.05, msg=axis)
            self.assertAlmostEqual(v[axis]["rmse_bias_and_scale_deg"], after, delta=0.05, msg=axis)


if __name__ == "__main__":
    unittest.main()
