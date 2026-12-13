"""The shared IMU calibration stage: raw sample in, standardized calibrated sample out.

    raw sample -> data-integrity checks -> accelerometer correction -> startup gyro bias (session state)
               -> gyroscope correction -> [temperature: none] -> [mounting rotation] -> CalibratedImuSample

The calibrator holds only calibration state (startup bias and its result, timestamp continuity). It holds no
navigation state, so any algorithm (INS, ZUPT, NHC, RINS-W, AI-IMU, UWB-IMU or visual-inertial fusion) can consume the
same stream. It is causal: a sample is corrected only with information available when it arrives.
"""
from typing import Iterable, Iterator, Optional, Tuple

from acquisition.schema import DEG_TO_RAD
from calibration import frames
from calibration.errors import CalibrationNotReadyError, StartupCalibrationError
from calibration.interface import (CalibratedImuSample, RawImuSample, SampleQuality, TimestampChecker,
                                   TS_USABLE, is_finite_vector, saturation_flags)
from calibration.profiles import CalibrationProfile
from calibration.startup import COLLECTING, FAILED, NOT_STARTED, SUCCEEDED, StartupBiasEstimator, StartupResult

CALIBRATOR_VERSION = "1.0.0"


class CalibrationStatus:
    RAW_BASELINE = "raw_baseline"                 # profile A: no correction intended; not a navigation calibration
    AWAITING_STARTUP_BIAS = "awaiting_startup_bias"  # startup window still collecting; gyro NOT bias-corrected
    STARTUP_FAILED = "startup_failed"             # stationarity requirements violated; gyro NOT bias-corrected
    CALIBRATED = "calibrated"                     # every correction of the profile is applied
    EXTERNAL_BIAS = "calibrated_external_bias"    # bias set by set_gyro_bias() (e.g. offline replay of a session)


READY_STATUSES = (CalibrationStatus.RAW_BASELINE, CalibrationStatus.CALIBRATED, CalibrationStatus.EXTERNAL_BIAS)


class ImuCalibrator:
    def __init__(self, profile: CalibrationProfile, mounting: Optional[frames.MountingTransform] = None, *,
                 period_ns: int = 10_000_000, accel_full_scale_g: float = 2.0, gyro_full_scale_dps: float = 250.0,
                 require_ready: bool = False):
        self.profile = profile
        self.mounting = mounting
        self.period_ns = int(period_ns)
        self.require_ready = require_ready
        # Saturation limits for SI-only input: full scale minus half a count.
        self.accel_limit = accel_full_scale_g * profile.gravity_m_s2 * (1 - 0.5 / 32768)
        self.gyro_limit = gyro_full_scale_dps * DEG_TO_RAD * (1 - 0.5 / 32768)
        self.timestamps = TimestampChecker(self.period_ns)
        self.startup = (StartupBiasEstimator(profile.startup, profile.gravity_m_s2, self.period_ns)
                        if profile.requires_startup_bias else None)
        self.reset_session()

    # --- session state ---------------------------------------------------------------------------------------------

    def reset_session(self):
        """Forget the session calibration (startup bias, timestamp continuity). Profile and mounting are kept."""
        self.timestamps.reset()
        if self.startup:
            self.startup.reset()
        self._bias: Optional[Tuple[float, float, float]] = None
        self._bias_source = None
        self.counts = {"processed": 0, "valid": 0, "ready": 0, "saturated": 0, "non_finite": 0}

    def set_gyro_bias(self, bias_rad_s, source: str):
        """Use an externally determined gyro bias (rad/s) for this session instead of the startup estimate.

        Intended for offline replays and tests; the source is recorded in every metadata export."""
        if not self.profile.requires_startup_bias:
            raise StartupCalibrationError(f"profile {self.profile.profile_id} applies no gyro bias")
        if not is_finite_vector(bias_rad_s):
            raise StartupCalibrationError("bias must be three finite numbers (rad/s)")
        self._bias = tuple(float(x) for x in bias_rad_s)
        self._bias_source = f"external: {source}"

    @property
    def startup_result(self) -> Optional[StartupResult]:
        return self.startup.result if self.startup else None

    @property
    def gyro_bias_rad_s(self) -> Optional[Tuple[float, float, float]]:
        return self._bias

    @property
    def status(self) -> str:
        if not self.profile.requires_startup_bias:
            return CalibrationStatus.CALIBRATED if self.profile.status != "baseline" else CalibrationStatus.RAW_BASELINE
        if self._bias_source and self._bias_source.startswith("external"):
            return CalibrationStatus.EXTERNAL_BIAS
        if self.startup.status == SUCCEEDED:
            return CalibrationStatus.CALIBRATED
        if self.startup.status == FAILED:
            return CalibrationStatus.STARTUP_FAILED
        return CalibrationStatus.AWAITING_STARTUP_BIAS

    def finish_startup(self) -> Optional[StartupResult]:
        """Close a startup window that is still open (end of a finite dataset)."""
        if self.startup and self.startup.status in (NOT_STARTED, COLLECTING) and self._bias is None:
            result = self.startup.finalize()
            if result.succeeded:
                self._bias, self._bias_source = result.gyro_bias_rad_s, "startup_estimate"
            return result
        return self.startup_result

    # --- processing ------------------------------------------------------------------------------------------------

    def process(self, raw: RawImuSample) -> CalibratedImuSample:
        finite = (is_finite_vector(raw.accel_m_s2) and is_finite_vector(raw.gyro_rad_s))
        acc_sat, gyr_sat = saturation_flags(raw, self.accel_limit, self.gyro_limit)
        ts_state, missing, host_state, dt = self.timestamps.check(raw.sample_id, raw.t_sensor_ns, raw.t_host_ns)
        quality = SampleQuality(finite=finite, accel_saturated=acc_sat, gyro_saturated=gyr_sat, timestamp=ts_state,
                                missing_before=missing, host_time=host_state)

        p = self.profile
        accel = p.correct_accel(raw.accel_m_s2) if finite else raw.accel_m_s2
        if self.startup and self._bias is None and self.startup.status in (NOT_STARTED, COLLECTING):
            in_window = self.startup.add(raw.t_sensor_ns, raw.gyro_rad_s, accel, raw.temperature_c, finite=finite,
                                         saturated=quality.saturated, timestamp_state=ts_state,
                                         missing_before=missing)
            if not in_window and self.startup.result.succeeded:
                self._bias, self._bias_source = self.startup.result.gyro_bias_rad_s, "startup_estimate"
        status = self.status
        if self._bias is not None and finite:
            gyro = p.correct_gyro(raw.gyro_rad_s, self._bias)
        elif not p.requires_startup_bias and finite:
            gyro = p.correct_gyro(raw.gyro_rad_s, (0.0, 0.0, 0.0))
        else:
            gyro = raw.gyro_rad_s      # bias unknown: passed through uncorrected and flagged by the status
        # Temperature compensation: every current profile uses the 'none' model (zero offsets).
        frame = frames.FRAME_SENSOR_RAW if p.status == "baseline" else frames.FRAME_SENSOR_CAL
        out_frame = frame
        if self.mounting is not None and finite:
            accel, gyro = self.mounting.apply(accel), self.mounting.apply(gyro)
            out_frame = self.mounting.target_frame
        sample = CalibratedImuSample(
            sample_id=raw.sample_id, t_sensor_ns=raw.t_sensor_ns, t_host_ns=raw.t_host_ns,
            dt_s=dt if ts_state in TS_USABLE else None, accel_raw_m_s2=tuple(raw.accel_m_s2),
            gyro_raw_rad_s=tuple(raw.gyro_rad_s), accel_m_s2=tuple(accel), gyro_rad_s=tuple(gyro),
            temperature_c=raw.temperature_c, profile_id=p.profile_id, calibration_status=status,
            sensor_frame=frame, output_frame=out_frame, quality=quality)
        self._count(sample)
        if self.require_ready and status == CalibrationStatus.STARTUP_FAILED:
            reasons = ", ".join(self.startup_result.reasons)
            raise CalibrationNotReadyError(f"sample {raw.sample_id}: startup calibration failed ({reasons}); "
                                           "reset_session() and repeat the startup at standstill")
        return sample

    def process_many(self, samples: Iterable[RawImuSample]) -> Iterator[CalibratedImuSample]:
        for raw in samples:
            yield self.process(raw)

    def _count(self, sample):
        c = self.counts
        c["processed"] += 1
        c["valid"] += sample.quality.valid
        c["ready"] += sample.ready
        c["saturated"] += sample.quality.saturated
        c["non_finite"] += not sample.quality.finite

    # --- export ----------------------------------------------------------------------------------------------------

    def metadata(self):
        """Everything needed to interpret a calibrated stream: profile, session bias, frames, conventions."""
        result = self.startup_result
        return {
            "calibrator_version": CALIBRATOR_VERSION,
            "profile": self.profile.metadata(),
            "status": self.status,
            "session": {
                "gyro_bias_rad_s": list(self._bias) if self._bias else None,
                "gyro_bias_deg_s": [b / DEG_TO_RAD for b in self._bias] if self._bias else None,
                "gyro_bias_source": self._bias_source,
                "startup": result.as_dict() if result else None,
            },
            "frames": {"sensor_frame": frames.FRAME_SENSOR_RAW if self.profile.status == "baseline"
                       else frames.FRAME_SENSOR_CAL,
                       "output_frame": self.mounting.target_frame if self.mounting else (
                           frames.FRAME_SENSOR_RAW if self.profile.status == "baseline" else frames.FRAME_SENSOR_CAL),
                       "definitions": frames.FRAMES},
            "mounting": self.mounting.metadata() if self.mounting else None,
            "timestamps": {"integration_time_base": "t_sensor_ns (nominal sensor time, period "
                                                    f"{self.period_ns} ns)",
                           "host_time": "t_host_ns is a FIFO read time; equal values within one read are normal and "
                                        "are not treated as simultaneous sampling",
                           "counts": dict(self.timestamps.counts), "missing_samples": self.timestamps.missing_total,
                           "host_time_backwards": self.timestamps.host_backwards},
            "counts": dict(self.counts),
            "units": {"accel": "m/s^2", "gyro": "rad/s", "temperature": "degC", "time": "ns"},
        }
