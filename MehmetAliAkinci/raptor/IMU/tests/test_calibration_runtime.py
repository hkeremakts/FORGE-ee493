"""Runtime calibration module (calibration/): profiles, corrections, startup bias, timestamps, frames, replay.

Standard library + PyYAML only (synthetic data), so these tests also run on the Raspberry Pi.
"""
import contextlib
import copy
import io
import json
import math
from pathlib import Path
import shutil
import tempfile
import unittest

from tests import calibration_fixtures as fx

import yaml

from acquisition import schema
from calibration import frames, noise, profiles, replay, temperature
from calibration.calibrator import CalibrationStatus, ImuCalibrator
from calibration.errors import (CalibrationConfigError, CalibrationNotReadyError, ExperimentalProfileError,
                                MountingError, RawDataProtectionError, StartupCalibrationError, UnknownProfileError)
from calibration.interface import (HOST_SHARED_READ, RawImuSample, TS_BACKWARDS, TS_DUPLICATE, TS_GAP, TS_INVALID,
                                   TS_IRREGULAR, TS_OK, TimestampChecker)
from calibration.profiles import StartupSettings
from calibration.startup import (FAILED, R_ACCEL_DEV, R_ACCEL_NORM, R_GRAVITY, R_GYRO_BIAS, R_GYRO_DEV, R_GYRO_STD,
                                 R_INSUFFICIENT, R_REJECTED, R_SATURATION, SUCCEEDED, StartupBiasEstimator)

G = 9.80665
DEG = math.pi / 180
PROFILE_B = profiles.PROFILES_DIR / "validated_default.yaml"
B_BIAS = (0.416504, 0.080752, 0.277667)
B_SCALE = (1.00174802, 1.00182631, 1.02279698)
C_GYRO_SCALE = (0.991975172, 1.004854949, 1.003110198)


def raw_profile_dict(name="validated_default"):
    return yaml.safe_load((profiles.PROFILES_DIR / f"{name}.yaml").read_text(encoding="utf-8"))


def sample(i, accel=(0.0, 0.0, G), gyro=(0.0, 0.0, 0.0), t=None, host=None, counts=None, temp=28.0):
    return RawImuSample(sample_id=i, t_sensor_ns=i * fx.PERIOD_NS if t is None else t, accel_m_s2=accel,
                        gyro_rad_s=gyro, temperature_c=temp, t_host_ns=host, raw_counts=counts)


def measured_accel(true=(0.0, 0.0, G)):
    """What the sensor with profile B's errors reports for a true specific force."""
    return tuple(B_SCALE[k] * true[k] + B_BIAS[k] for k in range(3))


def feed_stationary(cal, n, bias=(0.01, -0.02, 0.005), noise_amplitude=0.0, start=0):
    out = []
    for i in range(start, start + n):
        wiggle = noise_amplitude * math.sin(i * 1.7)
        out.append(cal.process(sample(i, accel=measured_accel(), gyro=tuple(b + wiggle for b in bias))))
    return out


class Profiles(unittest.TestCase):
    def test_registry_has_three_profiles_and_b_is_default(self):
        reg = profiles.registry()
        self.assertEqual({p.profile_letter for p in reg.values()}, {"A", "B", "C"})
        default = profiles.load_profile()
        self.assertEqual(default.profile_id, "validated_default")
        self.assertEqual(default.status, "validated")
        self.assertEqual(default.effective_gyro_scale, (1.0, 1.0, 1.0))
        self.assertEqual(default.startup.duration_s, 30.0)
        self.assertFalse(isinstance(default.temperature_model, temperature.LinearTemperatureModel))

    def test_validated_coefficients_loaded_exactly(self):
        p = profiles.load_profile("B")
        self.assertEqual(p.accel_bias_m_s2, B_BIAS)
        self.assertEqual(p.accel_scale, B_SCALE)
        self.assertEqual(p.gravity_m_s2, G)

    def test_unknown_profile_rejected(self):
        with self.assertRaises(UnknownProfileError):
            profiles.load_profile("does_not_exist")
        with self.assertRaises(UnknownProfileError):
            profiles.load_profile("D")

    def test_experimental_requires_explicit_opt_in(self):
        with self.assertRaises(ExperimentalProfileError):
            profiles.load_profile("experimental_gyro_scale")
        with self.assertRaises(ExperimentalProfileError):
            profiles.load_profile("C")
        c = profiles.load_profile("C", allow_experimental=True)
        self.assertEqual(c.gyro_scale, C_GYRO_SCALE)
        self.assertFalse(c.default)

    def test_profile_isolation(self):
        b1 = profiles.load_profile()
        profiles.load_profile("C", allow_experimental=True)
        b2 = profiles.load_profile()
        self.assertEqual(b1.effective_gyro_scale, b2.effective_gyro_scale)
        self.assertEqual(b2.effective_gyro_scale, (1.0, 1.0, 1.0))
        self.assertEqual(b1.sha256, b2.sha256)

    def test_raw_baseline_disables_everything(self):
        a = profiles.load_profile("A")
        self.assertEqual(a.effective_accel_bias, (0.0, 0.0, 0.0))
        self.assertEqual(a.effective_accel_scale, (1.0, 1.0, 1.0))
        self.assertFalse(a.requires_startup_bias)

    def test_sha256_is_line_ending_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = PROFILE_B.read_bytes().replace(b"\r\n", b"\n")
            (Path(tmp) / "lf.yaml").write_bytes(text)
            (Path(tmp) / "crlf.yaml").write_bytes(text.replace(b"\n", b"\r\n"))
            self.assertEqual(profiles.file_sha256(Path(tmp) / "lf.yaml"), profiles.file_sha256(Path(tmp) / "crlf.yaml"))


class InvalidConfigurations(unittest.TestCase):
    def assertRejected(self, data, message=None):
        with self.assertRaises(CalibrationConfigError) as ctx:
            profiles.parse_profile(data, "test")
        if message:
            self.assertIn(message, str(ctx.exception))

    def test_rejections(self):
        base = raw_profile_dict()
        cases = []
        d = copy.deepcopy(base); d["format"] = "other"; cases.append((d, "format"))
        d = copy.deepcopy(base); d["accelerometer"]["bias_m_s2"]["x"] = float("nan"); cases.append((d, "finite"))
        d = copy.deepcopy(base); d["accelerometer"]["bias_m_s2"]["x"] = 5.0; cases.append((d, "outside"))
        d = copy.deepcopy(base); d["accelerometer"]["scale"]["y"] = 0.5; cases.append((d, "outside"))
        d = copy.deepcopy(base); del d["accelerometer"]["scale"]["z"]; cases.append((d, "x, y, z"))
        d = copy.deepcopy(base); d["accelerometer"]["cross_axis"] = "full"; cases.append((d, "cross-axis"))
        d = copy.deepcopy(base); d["gyroscope"]["cross_axis"] = "matrix"; cases.append((d, "cross-axis"))
        d = copy.deepcopy(base); d["accelerometer"]["model"] = "full_matrix"; cases.append((d, "diagonal"))
        d = copy.deepcopy(base); d["status"] = "approved"; cases.append((d, "status"))
        d = copy.deepcopy(base); d["gyroscope"]["scale_correction"] = True
        d["gyroscope"]["scale"] = {"x": 0.99, "y": 1.0, "z": 1.0}; cases.append((d, "validated profile cannot"))
        d = copy.deepcopy(base); d["gyroscope"]["scale"] = {"x": 0.99, "y": 1.0, "z": 1.0}; cases.append((d, "non-unity"))
        d = copy.deepcopy(base); d["temperature_compensation"] = {"enabled": True, "model": "linear"}
        cases.append((d, "temperature compensation cannot"))
        d = copy.deepcopy(base); d["temperature_compensation"] = {"enabled": False, "model": "cubic"}
        cases.append((d, "unknown temperature model"))
        d = copy.deepcopy(base); d["gyroscope"]["bias"]["method"] = "stored"; cases.append((d, "method"))
        d = copy.deepcopy(base); d["gyroscope"]["bias"]["startup"]["duration_s"] = 0.5; cases.append((d, "at least 1 s"))
        d = copy.deepcopy(base); d["gyroscope"]["bias"]["startup"]["max_gyro_std_deg_s"] = -1; cases.append((d, "positive"))
        d = copy.deepcopy(base); d["gyroscope"]["bias"]["startup"]["typo_key"] = 1; cases.append((d, "unknown keys"))
        d = copy.deepcopy(base); d["unexpected"] = 1; cases.append((d, "unknown keys"))
        d = copy.deepcopy(base); d["gravity_m_s2"] = 1.0; cases.append((d, "outside"))
        d = copy.deepcopy(base); d["default"] = "yes"; cases.append((d, "true or false"))
        for data, message in cases:
            with self.subTest(message=message):
                self.assertRejected(data, message)

    def test_experimental_cannot_be_default(self):
        d = raw_profile_dict("experimental_gyro_scale")
        d["default"] = True
        self.assertRejected(d, "only a validated profile may be the default")

    def test_baseline_must_disable_corrections(self):
        d = raw_profile_dict("raw_baseline")
        d["accelerometer"]["bias_correction"] = True
        self.assertRejected(d, "baseline")

    def test_registry_needs_exactly_one_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("validated_default", "raw_baseline"):
                shutil.copy(profiles.PROFILES_DIR / f"{name}.yaml", tmp)
            d = raw_profile_dict()
            d["profile_id"] = "second_default"
            d["profile_letter"] = "Z"
            (Path(tmp) / "second_default.yaml").write_text(yaml.safe_dump(d), encoding="utf-8")
            with self.assertRaises(CalibrationConfigError):
                profiles.registry(tmp)

    def test_temperature_model_only_in_experimental(self):
        model = temperature.build({"enabled": True, "model": "linear",
                                   "parameters": {"reference_c": 28.0, "gyro_slope_rad_s_per_c": [1e-5, 0, 0]}},
                                  "experimental")
        self.assertFalse(model.validated)
        self.assertAlmostEqual(model.gyro_offset_rad_s(30.0)[0], 2e-5)
        with self.assertRaises(CalibrationConfigError):
            temperature.build({"enabled": True, "model": "linear"}, "validated")


class Corrections(unittest.TestCase):
    def test_accelerometer_bias_and_scale(self):
        p = profiles.load_profile()
        for true in ((0.0, 0.0, G), (G, 0.0, 0.0), (0.0, -G, 0.0), (3.0, -4.0, 5.0)):
            corrected = p.correct_accel(measured_accel(true))
            for k in range(3):
                self.assertAlmostEqual(corrected[k], true[k], places=12)

    def test_bias_only_profile(self):
        d = raw_profile_dict()
        d["accelerometer"]["scale_correction"] = False
        p = profiles.parse_profile(d, "bias only")
        self.assertEqual(p.correct_accel(B_BIAS), (0.0, 0.0, 0.0))
        self.assertAlmostEqual(p.correct_accel((1.0 + B_BIAS[0], 0, 0))[0], 1.0, places=12)

    def test_raw_baseline_is_identity(self):
        a = profiles.load_profile("A")
        cal = ImuCalibrator(a)
        out = cal.process(sample(0, accel=(0.1, 0.2, 10.3), gyro=(0.02, -0.01, 0.03)))
        self.assertEqual(out.accel_m_s2, (0.1, 0.2, 10.3))
        self.assertEqual(out.gyro_rad_s, (0.02, -0.01, 0.03))
        self.assertEqual(out.calibration_status, CalibrationStatus.RAW_BASELINE)
        self.assertEqual(out.output_frame, "sensor_raw")

    def test_three_axis_gyro_bias_after_startup(self):
        cal = ImuCalibrator(profiles.load_profile())
        bias = (0.0196, 0.0018, -0.0200)            # about +1.12 / +0.10 / -1.14 deg/s
        startup = feed_stationary(cal, 3000, bias)
        self.assertTrue(all(s.calibration_status == CalibrationStatus.AWAITING_STARTUP_BIAS for s in startup))
        self.assertTrue(all(s.gyro_rad_s == bias for s in startup))     # not corrected while unknown
        self.assertFalse(any(s.ready for s in startup))
        rate = (0.1, -0.2, 0.3)
        out = cal.process(sample(3000, accel=measured_accel(), gyro=tuple(b + r for b, r in zip(bias, rate))))
        self.assertEqual(out.calibration_status, CalibrationStatus.CALIBRATED)
        self.assertTrue(out.ready)
        for k in range(3):
            self.assertAlmostEqual(out.gyro_rad_s[k], rate[k], places=12)
            self.assertAlmostEqual(cal.gyro_bias_rad_s[k], bias[k], places=12)
        self.assertEqual(cal.startup_result.samples_accepted, 3000)

    def test_experimental_scale_division(self):
        c = profiles.load_profile("C", allow_experimental=True)
        cal = ImuCalibrator(c)
        bias = (0.01, 0.02, -0.03)
        feed_stationary(cal, 3000, bias)
        true = (0.5, -0.4, 1.0)
        measured = tuple(C_GYRO_SCALE[k] * true[k] + bias[k] for k in range(3))
        out = cal.process(sample(3000, accel=measured_accel(), gyro=measured))
        for k in range(3):
            self.assertAlmostEqual(out.gyro_rad_s[k], true[k], places=12)
        b = ImuCalibrator(profiles.load_profile())
        feed_stationary(b, 3000, bias)
        out_b = b.process(sample(3000, accel=measured_accel(), gyro=measured))
        self.assertAlmostEqual(out_b.gyro_rad_s[0], measured[0] - bias[0], places=12)   # B: no scale

    def test_si_conversion_from_counts(self):
        s = RawImuSample.from_counts(7, 70_000_000, (16384, -8192, 0, 131, -262, 0), temp_count=2400)
        self.assertAlmostEqual(s.accel_m_s2[0], G, places=12)
        self.assertAlmostEqual(s.accel_m_s2[1], -G / 2, places=12)
        self.assertAlmostEqual(s.gyro_rad_s[0], math.radians(1.0), places=15)
        self.assertAlmostEqual(s.gyro_rad_s[1], math.radians(-2.0), places=15)
        self.assertAlmostEqual(s.temperature_c, 2400 / 333.87 + 21.0, places=12)
        self.assertEqual(s.raw_counts, (16384, -8192, 0, 131, -262, 0))
        scales = schema.Scales(16384, 131, 333.87, 21)
        self.assertAlmostEqual(scales.accel, s.accel_m_s2[0] / 16384, places=15)


class Startup(unittest.TestCase):
    def settings(self, **changes):
        return StartupSettings(**{**StartupSettings().__dict__, **changes})

    def run_window(self, gyro_fn, accel_fn=lambda i: (0.0, 0.0, G), n=3000, settings=None, saturated=(),
                   non_finite=()):
        est = StartupBiasEstimator(settings or self.settings())
        for i in range(n):
            est.add(i * fx.PERIOD_NS, gyro_fn(i), accel_fn(i), 28.0, finite=i not in non_finite,
                    saturated=i in saturated)
        est.add(n * fx.PERIOD_NS, (0, 0, 0), (0, 0, G))     # first sample after the window closes it
        return est.result

    def test_success_and_window_closes_at_duration(self):
        r = self.run_window(lambda i: (0.02 + 0.001 * math.sin(i), -0.01, 0.005))
        self.assertEqual(r.status, SUCCEEDED, r.reasons)
        self.assertAlmostEqual(r.gyro_bias_rad_s[1], -0.01, places=12)
        self.assertEqual(r.samples_accepted, 3000)
        self.assertEqual(r.samples_expected, 3000)
        self.assertAlmostEqual(r.roll_pitch_deg[0], 0.0, places=9)

    def test_rotation_rejected(self):
        r = self.run_window(lambda i: (0.0, 0.0, math.radians(20) * math.sin(i / 300)))     # turning by hand
        self.assertEqual(r.status, FAILED)
        self.assertIn(R_GYRO_STD, r.reasons)
        self.assertIsNone(r.gyro_bias_rad_s)
        self.assertIsNotNone(r.gyro_mean_rad_s)     # kept only as a diagnostic

    def test_short_bump_rejected(self):
        r = self.run_window(lambda i: (math.radians(3.0) if 1500 <= i < 1503 else 0.0, 0.0, 0.0))
        self.assertIn(R_GYRO_DEV, r.reasons)

    def test_constant_fast_rotation_rejected_but_slow_one_cannot_be(self):
        fast = self.run_window(lambda i: (0.0, 0.0, math.radians(10.0)))
        self.assertIn(R_GYRO_BIAS, fast.reasons)
        slow = self.run_window(lambda i: (0.0, 0.0, math.radians(2.0)))   # documented limitation
        self.assertEqual(slow.status, SUCCEEDED)

    def test_tilting_and_shaking_rejected(self):
        tilt = self.run_window(lambda i: (0, 0, 0), lambda i: (G * math.sin(math.radians(i / 300)), 0.0,
                                                                G * math.cos(math.radians(i / 300))))
        self.assertIn(R_GRAVITY, tilt.reasons)
        knock = self.run_window(lambda i: (0, 0, 0), lambda i: (0.0, 0.0, G + (3.0 if i == 1000 else 0.0)))
        self.assertIn(R_ACCEL_DEV, knock.reasons)
        wrong_g = self.run_window(lambda i: (0, 0, 0), lambda i: (0.0, 0.0, 10.3))   # uncalibrated norm
        self.assertIn(R_ACCEL_NORM, wrong_g.reasons)

    def test_saturation_rejected(self):
        r = self.run_window(lambda i: (0, 0, 0), saturated={10})
        self.assertIn(R_SATURATION, r.reasons)

    def test_insufficient_data(self):
        est = StartupBiasEstimator(self.settings())
        for i in range(1000):
            est.add(i * fx.PERIOD_NS, (0, 0, 0), (0, 0, G))
        r = est.finalize()
        self.assertEqual(r.status, FAILED)
        self.assertIn(R_INSUFFICIENT, r.reasons)
        self.assertIsNone(r.gyro_bias_rad_s)

    def test_gap_reduces_valid_fraction(self):
        est = StartupBiasEstimator(self.settings())
        for i in list(range(1000)) + list(range(1500, 3000)):          # 5 s missing inside the window
            est.add(i * fx.PERIOD_NS, (0, 0, 0), (0, 0, G), missing_before=500 if i == 1500 else 0)
        est.add(3000 * fx.PERIOD_NS, (0, 0, 0), (0, 0, G))
        self.assertIn(R_INSUFFICIENT, est.result.reasons)
        self.assertEqual(est.result.missing_by_timestamp, 500)

    def test_non_finite_samples_rejected(self):
        r = self.run_window(lambda i: (0, 0, 0), non_finite=set(range(0, 3000, 50)))   # 2 %
        self.assertIn(R_REJECTED, r.reasons)

    def test_configurable_duration(self):
        r = self.run_window(lambda i: (0.001, 0, 0), n=500, settings=self.settings(duration_s=5.0))
        self.assertEqual(r.status, SUCCEEDED)
        self.assertEqual(r.samples_expected, 500)

    def test_closed_window_refuses_more_samples(self):
        est = StartupBiasEstimator(self.settings(duration_s=1.0))
        for i in range(101):
            est.add(i * fx.PERIOD_NS, (0, 0, 0), (0, 0, G))
        with self.assertRaises(StartupCalibrationError):
            est.add(200 * fx.PERIOD_NS, (0, 0, 0), (0, 0, G))


class CalibratorBehaviour(unittest.TestCase):
    def test_motion_during_startup_never_yields_a_valid_calibration(self):
        cal = ImuCalibrator(profiles.load_profile())
        for i in range(3001):
            w = (0.0, 0.0, math.radians(30) * math.sin(i / 100))
            out = cal.process(sample(i, accel=measured_accel(), gyro=w))
        self.assertEqual(cal.status, CalibrationStatus.STARTUP_FAILED)
        self.assertIsNone(cal.gyro_bias_rad_s)
        self.assertFalse(out.ready)
        self.assertEqual(out.gyro_rad_s, out.gyro_raw_rad_s)

    def test_require_ready_raises_after_failed_startup(self):
        cal = ImuCalibrator(profiles.load_profile(), require_ready=True)
        with self.assertRaises(CalibrationNotReadyError):
            for i in range(3001):
                cal.process(sample(i, accel=measured_accel(), gyro=(0.0, 0.0, math.radians(10.0))))

    def test_reset_clears_session_and_reestimates(self):
        cal = ImuCalibrator(profiles.load_profile())
        feed_stationary(cal, 3001, (0.01, 0.0, 0.0))
        self.assertAlmostEqual(cal.gyro_bias_rad_s[0], 0.01)
        cal.reset_session()
        self.assertIsNone(cal.gyro_bias_rad_s)
        self.assertEqual(cal.status, CalibrationStatus.AWAITING_STARTUP_BIAS)
        feed_stationary(cal, 3001, (0.03, 0.0, 0.0), start=10_000)
        self.assertAlmostEqual(cal.gyro_bias_rad_s[0], 0.03)

    def test_external_bias_is_labelled(self):
        cal = ImuCalibrator(profiles.load_profile())
        cal.set_gyro_bias((0.01, 0.02, 0.03), source="unit test")
        out = cal.process(sample(0, accel=measured_accel(), gyro=(0.01, 0.02, 0.03)))
        self.assertEqual(out.calibration_status, CalibrationStatus.EXTERNAL_BIAS)
        self.assertEqual(out.gyro_rad_s, (0.0, 0.0, 0.0))
        self.assertIn("unit test", cal.metadata()["session"]["gyro_bias_source"])
        with self.assertRaises(StartupCalibrationError):
            cal.set_gyro_bias((float("nan"), 0, 0), source="bad")

    def test_saturated_sample_is_flagged_and_invalid(self):
        cal = ImuCalibrator(profiles.load_profile("A"))
        out = cal.process(sample(0, counts=(32767, 0, 16384, 0, 0, -32768), accel=(19.6, 0, G),
                                 gyro=(0, 0, -4.36)))
        self.assertEqual(out.quality.accel_saturated, (True, False, False))
        self.assertEqual(out.quality.gyro_saturated, (False, False, True))
        self.assertFalse(out.valid)
        self.assertEqual(out.quality.flags(), 0b100001)
        si_only = cal.process(sample(1, accel=(0, 0, 2 * G), gyro=(0, 0, 0)))   # no counts: SI limit
        self.assertTrue(si_only.quality.accel_saturated[2])

    def test_non_finite_sample(self):
        cal = ImuCalibrator(profiles.load_profile())
        out = cal.process(sample(0, accel=(float("nan"), 0, G)))
        self.assertFalse(out.quality.finite)
        self.assertFalse(out.valid)
        self.assertEqual(cal.startup.result, None)
        self.assertEqual(cal.counts["non_finite"], 1)

    def test_mounting_rotates_into_body_frame(self):
        r = frames.axis_angle_matrix((0, 0, 1), math.pi / 2)       # sensor x -> body y
        cal = ImuCalibrator(profiles.load_profile("A"), frames.MountingTransform(r, status="measured"))
        out = cal.process(sample(0, accel=(1.0, 0.0, G), gyro=(0.1, 0.0, 0.0)))
        self.assertEqual(out.output_frame, "body")
        self.assertAlmostEqual(out.accel_m_s2[0], 0.0, places=12)
        self.assertAlmostEqual(out.accel_m_s2[1], 1.0, places=12)
        self.assertAlmostEqual(out.gyro_rad_s[1], 0.1, places=12)
        self.assertEqual(out.accel_raw_m_s2, (1.0, 0.0, G))         # raw kept in the sensor frame

    def test_metadata_contents(self):
        mounting = frames.MountingTransform.load(Path(profiles.IMU_ROOT) / "configs/mounting/assumed_identity.yaml")
        cal = ImuCalibrator(profiles.load_profile(), mounting)
        feed_stationary(cal, 3001)
        m = cal.metadata()
        json.dumps(m)                                               # serializable
        self.assertEqual(m["profile"]["profile_id"], "validated_default")
        self.assertEqual(m["profile"]["sha256"], profiles.file_sha256(PROFILE_B))
        self.assertEqual(m["status"], CalibrationStatus.CALIBRATED)
        self.assertEqual(m["session"]["gyro_bias_source"], "startup_estimate")
        self.assertEqual(m["mounting"]["status"], "assumed")
        self.assertFalse(m["mounting"]["validated_on_robot"])
        self.assertEqual(m["frames"]["output_frame"], "body")
        self.assertEqual(m["profile"]["accelerometer"]["cross_axis"], "none")
        self.assertIn("integration_time_base", m["timestamps"])


class Timestamps(unittest.TestCase):
    def test_states(self):
        ts = TimestampChecker(fx.PERIOD_NS)
        self.assertEqual(ts.check(0, 0, 100)[0], "first")
        self.assertEqual(ts.check(1, fx.PERIOD_NS, 100)[:3], (TS_OK, 0, HOST_SHARED_READ))   # same FIFO read
        self.assertEqual(ts.check(1, fx.PERIOD_NS, 120)[0], TS_DUPLICATE)
        self.assertEqual(ts.check(2, 0, 130)[0], TS_BACKWARDS)
        self.assertEqual(ts.check(2, fx.PERIOD_NS + 3_000_000, 130)[0], TS_IRREGULAR)
        self.assertEqual(ts.check(2, None, 130)[0], TS_INVALID)
        state, missing, _, dt = ts.check(5, 5 * fx.PERIOD_NS, 200)
        self.assertEqual((state, missing), (TS_GAP, 3))
        self.assertAlmostEqual(dt, 0.04)
        self.assertEqual(ts.missing_total, 3)

    def test_shared_host_time_is_not_simultaneous_sampling(self):
        cal = ImuCalibrator(profiles.load_profile("A"))
        a = cal.process(sample(0, host=1000))
        b = cal.process(sample(1, host=1000))
        self.assertTrue(b.valid)
        self.assertEqual(b.quality.host_time, HOST_SHARED_READ)
        self.assertAlmostEqual(b.dt_s, 0.01)           # dt from the sensor time base, never from host time
        self.assertIsNone(a.dt_s)

    def test_invalid_timestamps_are_not_valid_samples(self):
        cal = ImuCalibrator(profiles.load_profile())
        cal.process(sample(0))
        self.assertFalse(cal.process(sample(0)).valid)                    # duplicate
        self.assertFalse(cal.process(sample(1, t=-5)).valid)              # invalid
        self.assertTrue(cal.process(sample(1)).valid)
        self.assertEqual(cal.startup._dupes, 1)


class Frames(unittest.TestCase):
    def test_rotation_matrix_validation(self):
        frames.validate_rotation_matrix(frames.IDENTITY)
        with self.assertRaises(MountingError):
            frames.validate_rotation_matrix(((1, 0, 0), (0, 1, 0), (0, 0, -1)))          # reflection
        with self.assertRaises(MountingError):
            frames.validate_rotation_matrix(((1.01, 0, 0), (0, 1, 0), (0, 0, 1)))        # not orthonormal
        with self.assertRaises(MountingError):
            frames.validate_rotation_matrix(((1, 0), (0, 1)))
        with self.assertRaises(MountingError):
            frames.validate_rotation_matrix(((float("nan"), 0, 0), (0, 1, 0), (0, 0, 1)))

    def test_quaternion_validation_and_round_trip(self):
        with self.assertRaises(MountingError):
            frames.quaternion_to_matrix((1.0, 0.1, 0.0, 0.0))
        with self.assertRaises(MountingError):
            frames.quaternion_to_matrix((1.0, 0.0, 0.0))
        for axis, angle in (((0, 0, 1), 0.7), ((1, 2, 3), -2.5), ((1, 0, 0), math.pi), ((0, 1, 0), 3.1)):
            r = frames.axis_angle_matrix(axis, angle)
            q = frames.matrix_to_quaternion(r)
            r2 = frames.quaternion_to_matrix(q)
            for i in range(3):
                for j in range(3):
                    self.assertAlmostEqual(r[i][j], r2[i][j], places=12)

    def test_mounting_config_forms(self):
        half = math.sqrt(0.5)
        m = frames.MountingTransform.from_config({"format": "raptor-imu-mounting/1", "quaternion_wxyz":
                                                  [half, 0, 0, half], "status": "measured"})
        self.assertAlmostEqual(m.apply((1, 0, 0))[1], 1.0, places=12)
        with self.assertRaises(MountingError):
            frames.MountingTransform.from_config({"format": "raptor-imu-mounting/1", "status": "assumed",
                                                  "rotation_matrix": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
                                                  "quaternion_wxyz": [1, 0, 0, 0]})
        with self.assertRaises(MountingError):
            frames.MountingTransform.from_config({"format": "raptor-imu-mounting/1", "status": "guessed",
                                                  "rotation_matrix": [[1, 0, 0], [0, 1, 0], [0, 0, 1]]})
        assumed = frames.MountingTransform.load(Path(profiles.IMU_ROOT) / "configs/mounting/assumed_identity.yaml")
        self.assertTrue(assumed.is_identity)
        self.assertEqual(assumed.status, "assumed")

    def test_gravity_alignment(self):
        r_true = frames.mat_mul(frames.axis_angle_matrix((0, 1, 0), math.radians(8)),
                                frames.axis_angle_matrix((1, 0, 0), math.radians(-3)))   # Ry(pitch) Rx(roll)
        f_body = frames.mat_vec(frames.transpose(r_true), (0.0, 0.0, G))             # specific force at rest
        roll, pitch = frames.roll_pitch_from_gravity(frames.gravity_up_direction(f_body))
        self.assertAlmostEqual(math.degrees(roll), -3.0, places=9)
        self.assertAlmostEqual(math.degrees(pitch), 8.0, places=9)
        level = frames.level_rotation(f_body)
        up_nav = frames.mat_vec(level, f_body)
        self.assertAlmostEqual(up_nav[2], G, places=9)
        self.assertAlmostEqual(abs(up_nav[0]) + abs(up_nav[1]), 0.0, places=9)

    def test_projected_rate(self):
        up = (math.sin(math.radians(5)), 0.0, math.cos(math.radians(5)))
        w = tuple(0.5 * u for u in up)                       # rotation about the true vertical
        self.assertAlmostEqual(frames.projected_rate(w, up), 0.5, places=12)
        self.assertLess(w[2], 0.5)                           # the z axis alone underestimates it


class NoiseModel(unittest.TestCase):
    def test_conversions(self):
        n = noise.NoiseModel.load()
        self.assertAlmostEqual(n.angle_random_walk_deg_per_sqrt_h()[0], 0.3715, places=3)
        self.assertAlmostEqual(n.velocity_random_walk_m_s_per_sqrt_h()[2], 0.1117, places=3)
        self.assertAlmostEqual(n.gyro_sample_sigma(0.01)[0], n.gyro_N[0] * 10, places=15)
        self.assertAlmostEqual(n.gyro_one_sided_density()[0], math.sqrt(2) * n.gyro_N[0], places=15)
        self.assertAlmostEqual(n.random_walk_step_sigma(n.gyro_K_bound, 0.01)[0], n.gyro_K_bound[0] * 0.1, places=15)
        self.assertAlmostEqual(math.degrees(n.gyro_B[0]) * 3600, 12.7, delta=0.05)
        self.assertEqual(len(n.recommended_value("gyro_initial_bias_sigma_rad_s")), 3)
        self.assertTrue(n.summary()["bias_instability_is_not_process_noise"])

    def test_inconsistent_noise_model_rejected(self):
        data = yaml.safe_load(noise.DEFAULT_NOISE_MODEL.read_text(encoding="utf-8"))
        data["gyroscope"]["white_noise"]["angle_random_walk_deg_per_sqrt_h"]["x"] = 0.9
        with self.assertRaises(CalibrationConfigError):
            noise.NoiseModel(data)


class Replay(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.bias_w = (math.radians(1.1), math.radians(0.1), math.radians(-1.1))
        truth = fx.stationary(3500)
        self.folder = fx.write_recording(self.tmp, "SYNTH_MPU6500_35S_20261212_200000", truth, accel_bias=B_BIAS,
                                         accel_scale=B_SCALE, gyro_bias=self.bias_w, accel_noise=0.01,
                                         gyro_noise=0.0008)

    def tearDown(self):
        fx.make_writable(self.tmp)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_replay_writes_outside_raw_and_keeps_raw_unchanged(self):
        before = {p.name: p.read_bytes() for p in self.folder.iterdir()}
        out = Path(self.tmp) / "processed"
        result = replay.replay(self.folder, profiles.load_profile(), out_dir=out)
        after = {p.name: p.read_bytes() for p in self.folder.iterdir()}
        self.assertEqual(before, after)
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), sorted(before))
        self.assertTrue((out / "calibrated.csv").exists())
        meta = json.loads((out / "calibration_metadata.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["calibration"]["status"], CalibrationStatus.CALIBRATED)
        bias = meta["calibration"]["session"]["gyro_bias_rad_s"]
        for k in range(3):
            self.assertAlmostEqual(bias[k], self.bias_w[k], delta=2e-4)
        st = result["statistics"]
        self.assertEqual(st["samples"], 3500)
        self.assertEqual(st["ready_samples"], 500)
        self.assertLess(st["accel_norm_rmse_vs_g_m_s2"]["calibrated"], 0.03)
        self.assertGreater(st["accel_norm_rmse_vs_g_m_s2"]["raw"], 0.2)
        rows = (out / "calibrated.csv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(rows[0].split(","), list(replay.CALIBRATED_HEADER))
        self.assertEqual(len(rows), 3501)

    def test_output_inside_raw_folder_refused(self):
        with self.assertRaises(RawDataProtectionError):
            replay.replay(self.folder, profiles.load_profile(), out_dir=self.folder / "calibrated")

    def test_modified_raw_file_detected(self):
        fx.make_writable(self.folder)
        with open(self.folder / schema.CSV_NAME, "a", encoding="utf-8") as handle:
            handle.write("\n")
        with self.assertRaises(RawDataProtectionError):
            replay.replay(self.folder, profiles.load_profile(), write_csv=False)

    def test_replay_with_raw_baseline_profile(self):
        result = replay.replay(self.folder, profiles.load_profile("A"), write_csv=False)
        self.assertEqual(result["statistics"]["ready_samples"], 3500)
        self.assertAlmostEqual(result["statistics"]["gyro_mean_deg_s"]["calibrated"][0], 1.1, delta=0.01)

    def test_cli_startup_check_exit_codes(self):
        from calibration import cli
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.main(["startup-check", str(self.folder)]), 0)
            self.assertEqual(cli.main(["startup-check", str(self.folder), "--profile", "C"]), 1)   # no opt-in
            self.assertEqual(cli.main(["profiles"]), 0)
            self.assertEqual(cli.main(["validate"]), 0)
        self.assertIn("SUCCEEDED", out.getvalue())
        self.assertIn("experimental", err.getvalue())


class ReplayFailure(unittest.TestCase):
    def test_startup_check_reports_motion(self):
        tmp = tempfile.mkdtemp()
        try:
            folder = fx.write_recording(tmp, "SYNTH_MPU6500_40S_20261212_200000",
                                        fx.rotation_profile(500, 1000, 90.0, n_rest_after=2500))
            from calibration import cli
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(cli.main(["startup-check", str(folder)]), 2)
            self.assertIn("NOT a valid bias", out.getvalue())
            result = replay.replay(folder, profiles.load_profile(), write_csv=False)
            self.assertEqual(result["calibration"]["status"], CalibrationStatus.STARTUP_FAILED)
            self.assertEqual(result["statistics"]["ready_samples"], 0)
        finally:
            fx.make_writable(tmp)
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
