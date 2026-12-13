"""Three-axis gyroscope startup bias estimation at standstill (standard library only).

The estimator collects the first `duration_s` of NOMINAL sensor time (t_sensor - t_first < duration; 3000 samples at
100 Hz for 30 s, the convention of the IMUSTATICV1 result) and then decides once:

    bias_i = mean(w_raw_i) over the accepted samples, per axis, in rad/s

Accepted samples are finite, unsaturated, and carry a usable timestamp. The result is SUCCEEDED only if every
stationarity check passes; otherwise FAILED with the list of reasons, and no bias is exposed as valid.

The checks are HEURISTICS. They detect handling, vibration bursts, tilting and fast rotation. They cannot distinguish
standstill from a slow constant rotation whose rate is inside the gyro bias tolerance (the bias magnitude check only
rejects rates above max_gyro_bias_magnitude_deg_s), nor from constant-velocity translation (an accelerometer measures
the same specific force at rest and at constant velocity).
"""
from dataclasses import dataclass, field
import math
from typing import List, Optional, Tuple

from calibration import frames
from calibration.errors import StartupCalibrationError
from calibration.interface import TS_USABLE
from calibration.profiles import StartupSettings

DEG = math.pi / 180.0

NOT_STARTED, COLLECTING, SUCCEEDED, FAILED = "not_started", "collecting", "succeeded", "failed"

# Failure reason codes
R_INSUFFICIENT = "insufficient_data"
R_REJECTED = "too_many_rejected_samples"
R_SATURATION = "saturation_detected"
R_GYRO_STD = "gyro_std_exceeded"
R_GYRO_DEV = "gyro_deviation_exceeded"
R_GYRO_BIAS = "gyro_mean_out_of_bias_range"
R_ACCEL_STD = "accel_std_exceeded"
R_ACCEL_DEV = "accel_deviation_exceeded"
R_ACCEL_NORM = "accel_norm_error_exceeded"
R_GRAVITY = "gravity_direction_changed"
R_TIMESTAMP = "timestamp_backwards_or_invalid"


def _mean(values):
    return sum(values) / len(values)


def _std(values, mean):
    n = len(values)
    return math.sqrt(sum((v - mean) ** 2 for v in values) / (n - 1)) if n > 1 else 0.0


@dataclass
class StartupResult:
    status: str
    reasons: List[str] = field(default_factory=list)
    gyro_bias_rad_s: Optional[Tuple[float, float, float]] = None      # set only when SUCCEEDED
    gyro_mean_rad_s: Optional[Tuple[float, float, float]] = None      # measured mean, also when FAILED (diagnostic)
    gyro_std_rad_s: Optional[Tuple[float, float, float]] = None
    gyro_max_abs_deviation_rad_s: Optional[Tuple[float, float, float]] = None
    accel_mean_m_s2: Optional[Tuple[float, float, float]] = None
    accel_std_m_s2: Optional[Tuple[float, float, float]] = None
    accel_max_abs_deviation_m_s2: Optional[Tuple[float, float, float]] = None
    accel_norm_mean_m_s2: Optional[float] = None
    gravity_up_unit: Optional[Tuple[float, float, float]] = None
    gravity_direction_change_deg: Optional[float] = None
    roll_pitch_deg: Optional[Tuple[float, float]] = None
    temperature_c: Optional[Tuple[float, float, float]] = None   # mean, min, max
    samples_expected: int = 0
    samples_received: int = 0
    samples_accepted: int = 0
    rejected_non_finite: int = 0
    rejected_saturated: int = 0
    rejected_timestamp: int = 0
    duplicates_ignored: int = 0
    missing_by_timestamp: int = 0
    t_first_ns: Optional[int] = None
    t_last_ns: Optional[int] = None
    t_end_ns: Optional[int] = None
    settings: dict = field(default_factory=dict)

    @property
    def succeeded(self):
        return self.status == SUCCEEDED

    def as_dict(self):
        def conv(v):
            return list(v) if isinstance(v, tuple) else v
        out = {k: conv(v) for k, v in self.__dict__.items()}
        if self.gyro_bias_rad_s is not None:
            out["gyro_bias_deg_s"] = [b / DEG for b in self.gyro_bias_rad_s]
        if self.gyro_mean_rad_s is not None:
            out["gyro_mean_deg_s"] = [b / DEG for b in self.gyro_mean_rad_s]
            out["gyro_std_deg_s"] = [s / DEG for s in self.gyro_std_rad_s]
        out["limits"] = ("Stationarity checks are heuristics: slow constant rotation within the bias tolerance and "
                         "constant-velocity motion cannot be distinguished from standstill by an IMU.")
        return out


class StartupBiasEstimator:
    """Collects a stationary startup window and estimates the three-axis gyroscope bias once.

    add() takes the RAW gyro (rad/s) and the accelerometer AFTER accelerometer calibration (m/s^2), because the norm
    check needs a calibrated norm. Returns True while it still needs samples; the window closes when a sample at or
    beyond t_first + duration arrives (that sample is not part of the window) or when finalize() is called."""

    def __init__(self, settings: StartupSettings, gravity_m_s2: float = 9.80665, period_ns: int = 10_000_000):
        self.settings = settings
        self.gravity = gravity_m_s2
        self.period_ns = int(period_ns)
        self.duration_ns = int(round(settings.duration_s * 1e9))
        self.reset()

    def reset(self):
        self.status = NOT_STARTED
        self.result: Optional[StartupResult] = None
        self._gyro, self._accel, self._temp = [], [], []
        self._received = self._non_finite = self._saturated = self._bad_ts = self._dupes = self._missing = 0
        self._t_first = self._t_last = None

    @property
    def expected_samples(self):
        return int(round(self.duration_ns / self.period_ns))

    def window_contains(self, t_sensor_ns):
        return self._t_first is None or t_sensor_ns - self._t_first < self.duration_ns

    def add(self, t_sensor_ns, gyro_raw_rad_s, accel_cal_m_s2, temperature_c=None, *, finite=True, saturated=False,
            timestamp_state="ok", missing_before=0):
        """Feed one sample. Returns True if the sample belongs to the window, False if the window is closed."""
        if self.status in (SUCCEEDED, FAILED):
            raise StartupCalibrationError("startup window already closed; reset() to start a new estimate")
        if timestamp_state == "duplicate":
            self._dupes += 1
            return True
        if timestamp_state not in TS_USABLE or t_sensor_ns is None:
            self._received += 1
            self._bad_ts += 1
            return True
        if self._t_first is None:
            self._t_first = t_sensor_ns
            self.status = COLLECTING
        elif t_sensor_ns - self._t_first >= self.duration_ns:
            self.finalize(end_ns=self._t_first + self.duration_ns)
            return False
        self._received += 1
        self._missing += int(missing_before)
        self._t_last = t_sensor_ns
        if not finite:
            self._non_finite += 1
            return True
        if saturated:
            self._saturated += 1
            return True
        self._gyro.append(tuple(float(x) for x in gyro_raw_rad_s))
        self._accel.append(tuple(float(x) for x in accel_cal_m_s2))
        if temperature_c is not None and math.isfinite(temperature_c):
            self._temp.append(float(temperature_c))
        return True

    def finalize(self, end_ns=None) -> StartupResult:
        """Close the window and decide. Called automatically when the window is full; call it at the end of a
        finite dataset or to stop collecting early (the result is then normally insufficient_data)."""
        if self.result is not None:
            return self.result
        s = self.settings
        expected = self.expected_samples
        r = StartupResult(status=FAILED, samples_expected=expected, samples_received=self._received,
                          samples_accepted=len(self._gyro), rejected_non_finite=self._non_finite,
                          rejected_saturated=self._saturated, rejected_timestamp=self._bad_ts,
                          duplicates_ignored=self._dupes, missing_by_timestamp=self._missing,
                          t_first_ns=self._t_first, t_last_ns=self._t_last, t_end_ns=end_ns, settings=s.as_dict())
        reasons = []
        if self._bad_ts:
            reasons.append(R_TIMESTAMP)
        if self._saturated and s.reject_on_saturation:
            reasons.append(R_SATURATION)
        rejected = self._non_finite + self._saturated + self._bad_ts
        if self._received and rejected / self._received > s.max_rejected_fraction:
            reasons.append(R_REJECTED)
        n = len(self._gyro)
        if n < max(2, math.ceil(s.min_valid_fraction * expected)):
            reasons.append(R_INSUFFICIENT)
        if n >= 2:
            g_mean = tuple(_mean([v[i] for v in self._gyro]) for i in range(3))
            g_std = tuple(_std([v[i] for v in self._gyro], g_mean[i]) for i in range(3))
            g_dev = tuple(max(abs(v[i] - g_mean[i]) for v in self._gyro) for i in range(3))
            a_mean = tuple(_mean([v[i] for v in self._accel]) for i in range(3))
            a_std = tuple(_std([v[i] for v in self._accel], a_mean[i]) for i in range(3))
            a_dev = tuple(max(abs(v[i] - a_mean[i]) for v in self._accel) for i in range(3))
            norm_mean = _mean([frames.norm(v) for v in self._accel])
            half = n // 2
            first = tuple(_mean([v[i] for v in self._accel[:half]]) for i in range(3))
            second = tuple(_mean([v[i] for v in self._accel[half:]]) for i in range(3))
            try:
                change = frames.angle_between(first, second) / DEG
                up = frames.gravity_up_direction(a_mean)
                roll, pitch = frames.roll_pitch_from_gravity(up)
            except ValueError:
                change, up, roll, pitch = float("inf"), None, None, None
            r.gyro_mean_rad_s, r.gyro_std_rad_s, r.gyro_max_abs_deviation_rad_s = g_mean, g_std, g_dev
            r.accel_mean_m_s2, r.accel_std_m_s2, r.accel_max_abs_deviation_m_s2 = a_mean, a_std, a_dev
            r.accel_norm_mean_m_s2, r.gravity_up_unit, r.gravity_direction_change_deg = norm_mean, up, change
            r.roll_pitch_deg = None if roll is None else (roll / DEG, pitch / DEG)
            if max(g_std) > s.max_gyro_std_deg_s * DEG:
                reasons.append(R_GYRO_STD)
            if max(g_dev) > s.max_gyro_abs_deviation_deg_s * DEG:
                reasons.append(R_GYRO_DEV)
            if max(abs(x) for x in g_mean) > s.max_gyro_bias_magnitude_deg_s * DEG:
                reasons.append(R_GYRO_BIAS)
            if max(a_std) > s.max_accel_std_m_s2:
                reasons.append(R_ACCEL_STD)
            if max(a_dev) > s.max_accel_abs_deviation_m_s2:
                reasons.append(R_ACCEL_DEV)
            if abs(norm_mean - self.gravity) > s.max_accel_norm_error_m_s2:
                reasons.append(R_ACCEL_NORM)
            if change > s.max_gravity_direction_change_deg:
                reasons.append(R_GRAVITY)
        if self._temp:
            r.temperature_c = (_mean(self._temp), min(self._temp), max(self._temp))
        r.reasons = reasons
        r.status = SUCCEEDED if not reasons else FAILED
        # Only a successful estimate exposes a bias; a failed one keeps its mean as a diagnostic (gyro_mean_rad_s).
        r.gyro_bias_rad_s = r.gyro_mean_rad_s if r.succeeded else None
        self.status = r.status
        self.result = r
        self._gyro, self._accel = [], []    # free memory; the statistics are in the result
        return r
