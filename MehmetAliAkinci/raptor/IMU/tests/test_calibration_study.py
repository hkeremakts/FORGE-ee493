"""Offline calibration study (analysis/calibration_study/) on synthetic recordings with known answers.

Needs numpy, pandas and PyYAML (requirements-analysis.txt); skipped where they are missing (the Raspberry Pi).
"""
import math
from pathlib import Path
import shutil
import tempfile
import unittest
import zlib

from tests import calibration_fixtures as fx

try:
    import numpy as np
    import yaml
    from analysis.calibration_study import accel, registry, rotation, static_drift, study
    from analysis.calibration_study.data import Rec, cumulative_trapezoid, trapezoid
    MISSING = None
except ImportError as error:
    MISSING = str(error)

from calibration import profiles
from calibration.errors import DatasetLeakageError

G = fx.G
IMU = Path(__file__).resolve().parent.parent
BIAS = (0.40, -0.10, 0.30)
SCALE = (1.002, 0.998, 1.02)


def poses(prefix):
    return {"+x": f"{prefix}XPOS", "-x": f"{prefix}XNEG", "+y": f"{prefix}YPOS", "-y": f"{prefix}YNEG",
            "+z": f"{prefix}ZPOS", "-z": f"{prefix}ZNEG"}


def registry_yaml(root):
    data = {
        "format": "raptor-imu-calibration-experiments/1", "registry_version": "test",
        "accelerometer": {"six_position": {"sets": {"SET01": {"role": "fit", "poses": poses("FITA")},
                                                    "SET02": {"role": "fit", "poses": poses("FITB")},
                                                    "SET03": {"role": "validation", "poses": poses("VALA")}}},
                          "tilt": {"validation": {"TILTA": {"nominal": "45 deg about x"}},
                                   "excluded": {"TILTBAD": "placed wrongly"}},
                          "static_validation": {"STATICA": {"role": "validation"}}},
        "gyroscope": {"axes": {"x": {"fit": {"ROTXP": 360, "ROTXN": -360}, "validation": {"ROTXV": 90}},
                               "y": {"fit": {}, "validation": {}}, "z": {"fit": {}, "validation": {}}},
                      "excluded": {}},
        "static_drift": {"experiment": "STATICA", "startup_s": 30.0, "checkpoints_s": [60, 120]},
    }
    path = Path(root) / "experiments.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def analysis_cfg():
    return yaml.safe_load((IMU / "configs" / "calibration" / "analysis.yaml").read_text(encoding="utf-8"))


@unittest.skipIf(MISSING, MISSING)
class SixPosition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        for prefix, bias in (("FITA", BIAS), ("FITB", BIAS), ("VALA", (5.0, 5.0, 5.0))):   # validation set is wrong
            for label, tag in poses(prefix).items():
                up = [0.0, 0.0, 0.0]
                up[accel.pose_axis(label)[0]] = accel.pose_axis(label)[1] * G
                truth = fx.stationary(1200, tuple(up))
                fx.write_recording(cls.tmp, f"{tag}_MPU6500_12S_20261212_120000", truth, accel_bias=bias,
                                   accel_scale=SCALE, accel_noise=0.01, seed=zlib.crc32(tag.encode()))
        cls.reg = registry.Registry(registry_yaml(cls.tmp), Path(cls.tmp) / "raw")

    @classmethod
    def tearDownClass(cls):
        fx.make_writable(cls.tmp)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_fit_recovers_bias_and_scale(self):
        st = study.Study(self.reg, analysis_cfg(), progress=lambda *a: None)
        result = st.accelerometer()
        self.assertTrue(result["available"])
        for k in range(3):
            self.assertAlmostEqual(result["fit"]["bias_m_s2"][k], BIAS[k], delta=2e-3)
            self.assertAlmostEqual(result["fit"]["scale"][k], SCALE[k], delta=2e-4)

    def test_validation_data_cannot_influence_the_fit(self):
        """The validation set has a 5 m/s^2 bias; the fit must not see it (it would move the bias by ~1.5)."""
        st = study.Study(self.reg, analysis_cfg(), progress=lambda *a: None)
        result = st.accelerometer()
        self.assertLess(abs(result["fit"]["bias_m_s2"][0] - BIAS[0]), 0.01)
        self.assertEqual(result["fit"]["sets"], ["SET01", "SET02"])
        val = result["metrics"]["reproduced"]["SET03"]
        self.assertEqual(val["role"], "validation")
        self.assertGreater(val["norm_rmse_of_means_calibrated"], 1.0)      # wrong data is exposed, not absorbed

    def test_leakage_guard(self):
        self.assertEqual(self.reg.role("VALAXPOS"), "validation")
        with self.assertRaises(DatasetLeakageError):
            self.reg.require_role("VALAXPOS", "fit", "accelerometer fit")
        with self.assertRaises(DatasetLeakageError):
            self.reg.require_role("FITAXPOS", "validation", "accelerometer validation")
        with self.assertRaises(DatasetLeakageError):
            self.reg.require_role("TILTBAD", "validation", "tilt validation")
        with self.assertRaises(DatasetLeakageError):
            self.reg.require_role("UNKNOWN", "fit", "anything")

    def test_a_tag_cannot_have_two_roles(self):
        path = registry_yaml(self.tmp)
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        data["accelerometer"]["six_position"]["sets"]["SET03"]["poses"]["+x"] = "FITAXPOS"
        path.write_text(yaml.safe_dump(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            registry.Registry(path, Path(self.tmp) / "raw")

    def test_vector_error_and_norm_metrics(self):
        v = accel.pose_vector_error(np.array([0.0, 0.1, G]), "+z", G)
        self.assertAlmostEqual(v["along_axis_error_m_s2"], 0.0)
        self.assertAlmostEqual(v["off_axis_tilt_deg"], math.degrees(math.atan2(0.1, G)))
        self.assertAlmostEqual(accel.norm_rmse_of_means([[0, 0, G + 0.1], [0, 0, G - 0.1]], G), 0.1)


@unittest.skipIf(MISSING, MISSING)
class Rotation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cfg = analysis_cfg()["rotation"]
        self.profile = profiles.load_profile("A")      # identity accelerometer for exact synthetic gravity

    def tearDown(self):
        fx.make_writable(self.tmp)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make(self, tag, angle, scale=1.0, bias_deg=(1.0, 0.1, -1.1), up=(0.0, 0.0, G), axis=2, drift=None):
        truth = fx.rotation_profile(2000, 1500, angle, axis=axis, up=up)
        rec_bias = tuple(math.radians(b) for b in bias_deg)
        scales = [1.0, 1.0, 1.0]
        scales[axis] = scale
        folder = fx.write_recording(self.tmp, f"{tag}_MPU6500_55S_20261212_120000", truth, gyro_bias=rec_bias,
                                    gyro_scale=tuple(scales), gyro_noise=0.0008, accel_noise=0.005)
        return Rec(folder)

    def test_known_scale_recovered(self):
        rec = self.make("SCALEP", 360.0, scale=1.004)
        r = rotation.analyse(rec, "z", 360.0, self.cfg, self.profile, G)
        self.assertAlmostEqual(r["scale_candidate"]["main_offline"], 1.004, delta=1.5e-4)
        self.assertAlmostEqual(r["angles"]["offline_interpolated"]["main_deg"], 360 * 1.004, delta=0.05)
        self.assertLess(r["transverse"]["peak_angle_deg"], 0.2)
        self.assertLess(r["reverse_angle_deg"], 0.01)
        self.assertTrue(r["quality"]["checks"]["axis_aligned"])
        # With hysteresis every window definition integrates the whole turn; single-threshold windows lose the slow
        # start and end of the turn (the reason the hysteresis was introduced; both stay in the sensitivity grid).
        grid = r["sensitivity"]["grid"]
        hysteresis = [g["angle_deg"] for g in grid if g["release"] is not None]
        single = [g["angle_deg"] for g in grid if g["release"] is None]
        self.assertLess(max(hysteresis) - min(hysteresis), 0.1)
        self.assertGreater(max(abs(a - 360 * 1.004) for a in single), 1.0)
        self.assertAlmostEqual(r["timing"]["angle_ratio_effective_over_nominal"], 1.0)

    def test_tilted_sensor_main_axis_underestimates_projected_does_not(self):
        tilt = math.radians(5.5)
        up = (G * math.sin(tilt), 0.0, G * math.cos(tilt))
        # rotation about the true vertical, expressed in the tilted sensor frame
        truth = fx.stationary(2000, up)
        n = 1500
        for i in range(n):
            rate = math.radians(360) / (n * 0.01) * (1 - math.cos(2 * math.pi * (i + 0.5) / n))
            truth.append((up, (rate * math.sin(tilt), 0.0, rate * math.cos(tilt))))
        truth += fx.stationary(2000, up)
        rec = Rec(fx.write_recording(self.tmp, "TILTED_MPU6500_55S_20261212_120000", truth, gyro_noise=0.0005))
        r = rotation.analyse(rec, "z", 360.0, self.cfg, self.profile, G)
        self.assertAlmostEqual(r["angles"]["offline_interpolated"]["projected_deg"], 360.0, delta=0.05)
        self.assertAlmostEqual(r["angles"]["offline_interpolated"]["main_deg"], 360 * math.cos(tilt), delta=0.05)
        self.assertAlmostEqual(r["axis_misalignment_deg"], 5.5, delta=0.05)
        self.assertFalse(r["quality"]["checks"]["axis_aligned"])

    def test_offline_bias_removes_linear_drift_causal_does_not(self):
        truth = fx.rotation_profile(2000, 1500, 180.0)
        # a bias that ramps by 0.1 deg/s over the recording (applied to the loaded array)
        rec = Rec(fx.write_recording(self.tmp, "RAMP_MPU6500_55S_20261212_120000", truth))
        ramp = np.linspace(0, math.radians(0.1), rec.n)
        rec.gyro = rec.gyro + np.column_stack([ramp * 0, ramp * 0, ramp])
        r = rotation.analyse(rec, "z", 180.0, self.cfg, self.profile, G)
        off = r["angles"]["offline_interpolated"]["main_deg"]
        causal = r["angles"]["startup_causal"]["main_deg"]
        self.assertAlmostEqual(off, 180.0, delta=0.03)
        self.assertGreater(abs(causal - 180.0), 0.5 * abs(off - 180.0) + 0.02)

    def test_reverse_rotation_detected(self):
        truth = fx.rotation_profile(2000, 1000, 400.0)[:3000]
        truth += fx.rotation_profile(0, 500, -40.0, n_rest_after=2000)
        rec = Rec(fx.write_recording(self.tmp, "REV_MPU6500_55S_20261212_120000", truth))
        r = rotation.analyse(rec, "z", 360.0, self.cfg, self.profile, G)
        self.assertAlmostEqual(r["angles"]["offline_interpolated"]["main_deg"], 360.0, delta=0.1)
        self.assertGreater(r["reverse_angle_deg"], 35.0)
        self.assertFalse(r["quality"]["checks"]["no_reverse_rotation"])

    def test_no_motion_is_an_error(self):
        rec = Rec(fx.write_recording(self.tmp, "STILL_MPU6500_55S_20261212_120000", fx.stationary(3000)))
        with self.assertRaises(rotation.WindowError):
            rotation.analyse(rec, "z", 90.0, self.cfg, self.profile, G)

    def test_direction_balanced_and_validation(self):
        agg = rotation.direction_balanced({"P1": (360, 1.01), "P2": (360, 1.03), "N1": (-360, 0.99)})
        self.assertAlmostEqual(agg["scale"], (1.02 + 0.99) / 2)
        self.assertAlmostEqual(agg["plain_mean"], (1.01 + 1.03 + 0.99) / 3)
        with self.assertRaises(ValueError):
            rotation.direction_balanced({"P1": (360, 1.0)})
        rows = [{"tag": "V", "reference_deg": 90.0, "angles": {"offline_interpolated": {"main_deg": 90.9}}}]
        v = rotation.validation_errors(rows, 1.01)
        self.assertAlmostEqual(v["rmse_bias_only_deg"], 0.9)
        self.assertAlmostEqual(v["rmse_bias_and_scale_deg"], 0.0, places=9)

    def test_integration_helpers(self):
        y = np.array([0.0, 1.0, 2.0, 3.0])
        self.assertAlmostEqual(trapezoid(y, 0.5), 2.25)
        self.assertTrue(np.allclose(cumulative_trapezoid(y, 0.5), [0.0, 0.25, 1.0, 2.25]))


@unittest.skipIf(MISSING, MISSING)
class StaticDrift(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        fx.make_writable(self.tmp)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_startup_and_evaluation_are_separate(self):
        bias = (math.radians(1.0), 0.0, math.radians(-1.0))
        truth = fx.stationary(15000, (0.0, 0.0, G))
        rec = Rec(fx.write_recording(self.tmp, "STATIC_MPU6500_150S_20261212_120000", truth, gyro_bias=bias,
                                     accel_bias=(0.416504, 0.080752, 0.277667),
                                     accel_scale=(1.00174802, 1.00182631, 1.02279698), gyro_noise=0.0005,
                                     accel_noise=0.01))
        b = profiles.load_profile()
        first = static_drift.analyse(rec, b, 30.0, [60, 120, 570])
        # Perturb only the evaluation part: the startup bias must not change (no leakage), the drift must.
        rec.gyro[3000:, 2] += math.radians(0.01)
        second = static_drift.analyse(rec, b, 30.0, [60, 120, 570])
        self.assertEqual(first["startup_bias_deg_s"], second["startup_bias_deg_s"])
        self.assertEqual(first["windows"]["startup_samples"], [0, 3000])
        self.assertEqual(first["windows"]["evaluation_samples"], [3000, 15000])
        self.assertAlmostEqual(second["angles"]["bias_corrected_z"]["final_deg"]
                               - first["angles"]["bias_corrected_z"]["final_deg"], 0.01 * 119.99, delta=1e-6)
        cp = {c["checkpoint_s"]: c for c in first["checkpoints"]}
        self.assertTrue(cp[60]["available"])
        self.assertAlmostEqual(cp[60]["elapsed_nominal_s"], 60.0)
        self.assertFalse(cp[570]["available"])
        self.assertAlmostEqual(first["startup_bias_deg_s"][0], 1.0, delta=0.01)
        self.assertLess(first["attitude_error_3d_deg"]["final"], 1.0)

    def test_quaternion_attitude_error(self):
        omega = np.tile([0.0, 0.0, math.radians(1.0)], (1001, 1))
        err = static_drift.quaternion_attitude_error(omega, 0.01)
        self.assertAlmostEqual(err[-1], 10.0, places=9)


if __name__ == "__main__":
    unittest.main()
