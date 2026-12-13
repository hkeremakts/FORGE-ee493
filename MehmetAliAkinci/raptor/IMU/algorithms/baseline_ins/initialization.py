"""Stationary initialization of the strapdown INS (standard library only).

At the first navigation epoch:
    position = configured (default 0), velocity = configured (default 0; the robot is at rest),
    roll, pitch from the mean specific force of the stationary startup window (gravity points down, so the mean
    specific force points UP in the body frame), yaw = configured (default 0): an ARBITRARY relative heading
    reference. Yaw is not observable from gravity, and the INS never claims an absolute heading.

Window per calibration profile:
    B, C   the calibrator's own startup window (the first 30 s of sensor time, profile stationarity checks). Its mean
           calibrated specific force (sensor frame) is rotated into the body frame with the mounting transform.
           The gyro bias of that window is applied by the calibrator, never by the INS.
    A      no calibrator window exists (raw baseline). The INS runs the SAME StartupBiasEstimator, with the
           stationarity settings of the validated default profile, on the uncorrected stream (body frame). Only the
           calibrated-norm limit is widened (configs/ins/baseline_ins.yaml, raw_profile_window), because raw norms
           differ from g by up to the datasheet offset and sensitivity tolerances. No gyro bias is applied.
In both cases the window samples are never integrated, and navigation starts at the first ready sample after a
successful window. A failed window means no navigation (NavStatus.INIT_FAILED).
"""
from dataclasses import replace
import math

from calibration import frames
from calibration.calibrator import CalibrationStatus
from calibration.profiles import load_profile
from calibration.startup import FAILED, SUCCEEDED, StartupBiasEstimator

from algorithms.baseline_ins import quaternion as quat

SOURCE_CALIBRATOR = "calibrator_startup_window"
SOURCE_INS_WINDOW = "ins_uncorrected_startup_window"

COLLECTING, READY, FAILED_INIT = "collecting", "ready", "failed"


class InitializationResult:
    def __init__(self, succeeded, source, reasons=(), startup=None, accel_mean_body=None, up_body=None,
                 roll=None, pitch=None, yaw=None, q0=None, samples=0, accel_std_body=None, note=""):
        self.succeeded = succeeded
        self.source = source
        self.reasons = list(reasons)
        self.startup = startup                    # StartupResult of the window
        self.accel_mean_body = accel_mean_body
        self.up_body = up_body
        self.roll, self.pitch, self.yaw = roll, pitch, yaw
        self.q0 = q0
        self.samples = samples
        self.accel_std_body = accel_std_body
        self.note = note

    def leveling_noise_sigma_rad(self, gravity):
        """Standard deviation of the roll/pitch error caused by sensor noise in the window mean (about 2e-5 rad).

        Conservative: the largest per-axis window std (the std vector is only approximately rotated into the body
        frame for a non-identity mounting)."""
        if not self.samples or self.accel_std_body is None:
            return 0.0
        return max(self.accel_std_body) / math.sqrt(self.samples) / gravity

    def as_dict(self):
        d = {"succeeded": self.succeeded, "source": self.source, "reasons": self.reasons, "note": self.note,
             "window_samples_accepted": self.samples}
        if self.succeeded:
            d.update({"accel_mean_body_m_s2": list(self.accel_mean_body), "gravity_up_body": list(self.up_body),
                      "roll_deg": math.degrees(self.roll), "pitch_deg": math.degrees(self.pitch),
                      "yaw_deg": math.degrees(self.yaw), "q0_nav_body_wxyz": list(self.q0),
                      "yaw_meaning": "arbitrary relative heading reference fixed at initialization; not observable "
                                     "from gravity"})
        if self.startup is not None:
            d["window"] = self.startup.as_dict()
        return d


def raw_window_settings(config):
    """Stationarity settings for the profile-A window: the default profile's settings, norm limit widened."""
    base = load_profile(config.raw_window_settings_profile)
    if base.startup is None:
        raise ValueError(f"profile {base.profile_id} has no startup settings to copy")
    return replace(base.startup, max_accel_norm_error_m_s2=config.raw_window_max_accel_norm_error_m_s2)


class StationaryInitializer:
    """Feeds on the calibrated stream until the startup window is decided.

    add(sample) returns COLLECTING while the window runs, READY when initialization succeeded (from then on the
    first ready sample is the first navigation epoch), FAILED_INIT when the window was rejected."""

    def __init__(self, calibrator, config):
        self.calibrator = calibrator
        self.config = config
        self.gravity = calibrator.profile.gravity_m_s2
        self.uses_calibrator_window = calibrator.profile.requires_startup_bias
        self.estimator = None
        if not self.uses_calibrator_window:
            self.estimator = StartupBiasEstimator(raw_window_settings(config), self.gravity, calibrator.period_ns)
        self.result = None

    @property
    def window_settings(self):
        return (self.calibrator.profile.startup if self.uses_calibrator_window else self.estimator.settings)

    def progress(self):
        """(samples collected, samples expected) of the running window."""
        est = self.calibrator.startup if self.uses_calibrator_window else self.estimator
        return est._received, est.expected_samples

    def add(self, sample):
        if self.result is not None:
            return READY if self.result.succeeded else FAILED_INIT
        if self.uses_calibrator_window:
            return self._from_calibrator(sample)
        return self._own_window(sample)

    # --- profiles B / C -------------------------------------------------------------------------------------------

    def _from_calibrator(self, sample):
        status = sample.calibration_status
        if status == CalibrationStatus.AWAITING_STARTUP_BIAS:
            return COLLECTING
        startup = self.calibrator.startup_result
        if status == CalibrationStatus.STARTUP_FAILED:
            self.result = InitializationResult(False, SOURCE_CALIBRATOR, startup.reasons if startup else ["failed"],
                                               startup=startup, note="calibrator startup window rejected")
            return FAILED_INIT
        if status == CalibrationStatus.EXTERNAL_BIAS or startup is None or not startup.succeeded:
            self.result = InitializationResult(False, SOURCE_CALIBRATOR, ["no_successful_startup_window"],
                                               startup=startup,
                                               note="the INS needs the stationary startup window for roll and pitch; "
                                                    "an externally set gyro bias provides none")
            return FAILED_INIT
        mean_sensor = startup.accel_mean_m_s2
        std_sensor = startup.accel_std_m_s2
        mounting = self.calibrator.mounting
        mean_body = mounting.apply(mean_sensor) if mounting else tuple(mean_sensor)
        std_body = tuple(abs(x) for x in (mounting.apply(std_sensor) if mounting else std_sensor))
        return self._level(SOURCE_CALIBRATOR, startup, mean_body, std_body, startup.samples_accepted)

    # --- profile A ------------------------------------------------------------------------------------------------

    def _own_window(self, sample):
        q = sample.quality
        in_window = self.estimator.add(sample.t_sensor_ns, sample.gyro_rad_s, sample.accel_m_s2,
                                       sample.temperature_c, finite=q.finite, saturated=q.saturated,
                                       timestamp_state=q.timestamp, missing_before=q.missing_before)
        if in_window:
            return COLLECTING
        startup = self.estimator.result
        if startup.status == FAILED:
            self.result = InitializationResult(False, SOURCE_INS_WINDOW, startup.reasons, startup=startup,
                                               note="uncorrected startup window rejected")
            return FAILED_INIT
        # The window was fed with output-frame (body) values, so its mean is already in the body frame.
        return self._level(SOURCE_INS_WINDOW, startup, startup.accel_mean_m_s2, startup.accel_std_m_s2,
                           startup.samples_accepted,
                           note="profile A: roll/pitch from the UNCORRECTED accelerometer; the window's gyro mean is "
                                "a diagnostic only and is not applied")

    def finish(self):
        """End of a finite stream while the window is still open (profile A); B/C use calibrator.finish_startup()."""
        if self.result is None and self.estimator is not None and self.estimator.status not in (SUCCEEDED, FAILED):
            startup = self.estimator.finalize()
            self.result = InitializationResult(False, SOURCE_INS_WINDOW, startup.reasons or ["stream_ended"],
                                               startup=startup, note="stream ended inside the startup window")
        return self.result

    # --- leveling -------------------------------------------------------------------------------------------------

    def _level(self, source, startup, mean_body, std_body, samples, note=""):
        try:
            up = frames.gravity_up_direction(mean_body)
        except ValueError:
            self.result = InitializationResult(False, source, ["zero_specific_force"], startup=startup)
            return FAILED_INIT
        roll, pitch = frames.roll_pitch_from_gravity(up)
        yaw = self.config.initial_yaw_rad
        q0 = quat.normalize(quat.from_euler(roll, pitch, yaw))
        self.result = InitializationResult(True, source, (), startup=startup, accel_mean_body=tuple(mean_body),
                                           up_body=tuple(up), roll=roll, pitch=pitch, yaw=yaw, q0=q0,
                                           samples=samples, accel_std_body=tuple(std_body), note=note)
        return READY
