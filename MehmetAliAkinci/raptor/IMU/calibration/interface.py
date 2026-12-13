"""Standardized IMU sample types shared by every consumer (INS, ZUPT/ZARU, NHC, RINS-W, AI-IMU, fusion).

Units: specific force m/s^2, angular rate rad/s, temperature degC, times in integer nanoseconds.

Timestamps (see calibration/README.md, "Timestamps"):
    t_sensor_ns  the recorder's t_nominal_ns: sample index on the sensor clock times the NOMINAL period (10 ms).
                 Consecutive samples of one FIFO segment differ by exactly one period. This is the integration time
                 base of every historical result. The true sensor rate was 100.09 Hz in Pi-clock units (+0.09 %).
    t_host_ns    the recorder's t_host_read_ns: Pi CLOCK_MONOTONIC at the end of the FIFO block read. Samples read in
                 one block SHARE this value; that does not mean they were sampled simultaneously. Never used as dt.
"""
from dataclasses import dataclass, field
import math
from typing import Optional, Tuple

from acquisition.schema import DEG_TO_RAD, STANDARD_GRAVITY

Vector3 = Tuple[float, float, float]

INT16_MIN, INT16_MAX = -32768, 32767

# Timestamp states of one sample relative to the previous accepted one.
TS_FIRST = "first"            # first sample of the stream (or after a reset)
TS_OK = "ok"                  # exactly one nominal period after the previous sample
TS_GAP = "gap"                # an integer number of periods > 1: samples are missing (count in missing_before)
TS_DUPLICATE = "duplicate"    # same sample_id or same t_sensor_ns as the previous sample: dropped
TS_BACKWARDS = "backwards"    # earlier than the previous sample: invalid
TS_IRREGULAR = "irregular"    # not a whole number of nominal periods: invalid
TS_INVALID = "invalid"        # missing or negative sensor timestamp
TIMESTAMP_STATES = (TS_FIRST, TS_OK, TS_GAP, TS_DUPLICATE, TS_BACKWARDS, TS_IRREGULAR, TS_INVALID)
TS_USABLE = (TS_FIRST, TS_OK, TS_GAP)

HOST_OK = "ok"
HOST_SHARED_READ = "shared_fifo_read"   # same host time as the previous sample: normal FIFO batching
HOST_BACKWARDS = "backwards"
HOST_MISSING = "missing"


@dataclass(frozen=True)
class RawImuSample:
    """One measurement before calibration, already converted to SI from raw counts.

    raw_counts (ax, ay, az, gx, gy, gz), when available, are used for exact saturation detection."""
    sample_id: int
    t_sensor_ns: Optional[int]
    accel_m_s2: Vector3
    gyro_rad_s: Vector3
    temperature_c: Optional[float] = None
    t_host_ns: Optional[int] = None
    raw_counts: Optional[Tuple[int, int, int, int, int, int]] = None
    frame: str = "sensor_raw"

    @classmethod
    def from_counts(cls, sample_id, t_sensor_ns, counts, temp_count=None, t_host_ns=None, accel_lsb_per_g=16384.0,
                    gyro_lsb_per_dps=131.0, temp_lsb_per_c=333.87, temp_offset_c=21.0):
        """Build from int16 register values (ax, ay, az, gx, gy, gz) with the recorder's exact conversion."""
        a = STANDARD_GRAVITY / accel_lsb_per_g
        g = DEG_TO_RAD / gyro_lsb_per_dps
        counts = tuple(int(c) for c in counts)
        temp = None if temp_count is None else temp_count / temp_lsb_per_c + temp_offset_c
        return cls(sample_id=int(sample_id), t_sensor_ns=None if t_sensor_ns is None else int(t_sensor_ns),
                   accel_m_s2=(counts[0] * a, counts[1] * a, counts[2] * a),
                   gyro_rad_s=(counts[3] * g, counts[4] * g, counts[5] * g), temperature_c=temp,
                   t_host_ns=None if t_host_ns is None else int(t_host_ns), raw_counts=counts)


@dataclass(frozen=True)
class SampleQuality:
    finite: bool = True
    accel_saturated: Tuple[bool, bool, bool] = (False, False, False)
    gyro_saturated: Tuple[bool, bool, bool] = (False, False, False)
    timestamp: str = TS_OK
    missing_before: int = 0
    host_time: str = HOST_OK

    @property
    def saturated(self) -> bool:
        return any(self.accel_saturated) or any(self.gyro_saturated)

    @property
    def valid(self) -> bool:
        """Finite, unsaturated, and with a usable sensor timestamp."""
        return self.finite and not self.saturated and self.timestamp in TS_USABLE

    def flags(self) -> int:
        """Bit mask for CSV output: bits 0-2 accel x/y/z saturated, 3-5 gyro x/y/z, 6 non-finite."""
        bits = [*self.accel_saturated, *self.gyro_saturated, not self.finite]
        return sum(1 << i for i, b in enumerate(bits) if b)


@dataclass(frozen=True)
class CalibratedImuSample:
    """The standardized calibrated sample. Raw and calibrated values are both kept and never overwrite each other.

    dt_s is the nominal sensor-time interval to the previous usable sample (None for the first sample and after an
    unusable one). calibration_status is one of calibration.calibrator.CalibrationStatus."""
    sample_id: int
    t_sensor_ns: Optional[int]
    t_host_ns: Optional[int]
    dt_s: Optional[float]
    accel_raw_m_s2: Vector3
    gyro_raw_rad_s: Vector3
    accel_m_s2: Vector3
    gyro_rad_s: Vector3
    temperature_c: Optional[float]
    profile_id: str
    calibration_status: str
    sensor_frame: str
    output_frame: str
    quality: SampleQuality = field(default_factory=SampleQuality)

    @property
    def valid(self) -> bool:
        return self.quality.valid

    @property
    def ready(self) -> bool:
        """Usable by a navigation algorithm: valid data and a complete calibration for this profile."""
        from calibration.calibrator import READY_STATUSES
        return self.quality.valid and self.calibration_status in READY_STATUSES


def is_finite_vector(v) -> bool:
    try:
        return len(v) == 3 and all(math.isfinite(float(x)) for x in v)
    except (TypeError, ValueError):
        return False


def saturation_flags(raw: RawImuSample, accel_limit_m_s2: float, gyro_limit_rad_s: float):
    """Per-axis saturation. Exact from raw counts (int16 limits); from SI values (|x| >= full scale) otherwise."""
    if raw.raw_counts is not None:
        sat = tuple(c >= INT16_MAX or c <= INT16_MIN for c in raw.raw_counts)
        return sat[:3], sat[3:]
    acc = tuple(not math.isfinite(x) or abs(x) >= accel_limit_m_s2 for x in raw.accel_m_s2)
    gyr = tuple(not math.isfinite(x) or abs(x) >= gyro_limit_rad_s for x in raw.gyro_rad_s)
    return acc, gyr


class TimestampChecker:
    """Classifies each sample's timestamps against the previous usable sample. Holds no calibration state."""

    def __init__(self, period_ns: int = 10_000_000):
        if period_ns <= 0:
            raise ValueError("period_ns must be positive")
        self.period_ns = int(period_ns)
        self.reset()

    def reset(self):
        self.last_t = None
        self.last_id = None
        self.last_host = None
        self.counts = {state: 0 for state in TIMESTAMP_STATES}
        self.missing_total = 0
        self.host_backwards = 0

    def check(self, sample_id, t_sensor_ns, t_host_ns=None):
        """(state, missing_before, host_state, dt_s). Usable states update the reference sample."""
        if t_sensor_ns is None or t_sensor_ns < 0:
            state, missing, dt = TS_INVALID, 0, None
        elif self.last_t is None:
            state, missing, dt = TS_FIRST, 0, None
        elif sample_id == self.last_id or t_sensor_ns == self.last_t:
            state, missing, dt = TS_DUPLICATE, 0, None
        elif t_sensor_ns < self.last_t:
            state, missing, dt = TS_BACKWARDS, 0, None
        else:
            step = t_sensor_ns - self.last_t
            if step % self.period_ns:
                state, missing, dt = TS_IRREGULAR, 0, None
            else:
                missing = step // self.period_ns - 1
                state = TS_OK if missing == 0 else TS_GAP
                dt = step / 1e9
        if t_host_ns is None:
            host = HOST_MISSING
        elif self.last_host is not None and t_host_ns < self.last_host:
            host = HOST_BACKWARDS
        elif self.last_host is not None and t_host_ns == self.last_host:
            host = HOST_SHARED_READ
        else:
            host = HOST_OK
        self.counts[state] += 1
        if host == HOST_BACKWARDS:
            self.host_backwards += 1
        if state in TS_USABLE:
            self.missing_total += missing
            self.last_t, self.last_id = t_sensor_ns, sample_id
            if t_host_ns is not None:
                self.last_host = max(t_host_ns, self.last_host or t_host_ns)
        return state, missing, host, dt
