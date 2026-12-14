"""All parameters of acquisition, timing and output, with units. A full copy goes into every session.

Override on the command line with ``--set section.name=value`` (for example ``--set timing.reorder_hold_s=0.2``)
or with ``--params file.json`` holding the same nested structure. Invalid values are refused.
"""
from dataclasses import asdict, dataclass, field, fields, replace
import json
import math

from . import paths  # noqa: F401
from odometry import Params as ImuParams   # imu_odometry's own parameters, unchanged


@dataclass(frozen=True)
class TimingParams:
    reorder_hold_s: float = 0.15     # s, events are held this long for time ordering (reorder.py)
    tick_s: float = 0.05             # s, live: no input this long -> tick (releases held events)
    imu_period_s: float = 0.01       # s, IMU read period (100 Hz, as imu_odometry)
    imu_latency_s: float = 0.0       # s, subtracted from the IMU read time. 0: not measured, not corrected
    uwb_latency_s: float = 0.0       # s, subtracted from the UWB receive time. 0: not measured, not corrected
    imu_gap_s: float = 0.05          # s, a larger IMU dt is a gap (counted; the EKF does not integrate over it)
    imu_stale_s: float = 0.5         # s, no IMU sample this long -> IMU stale
    uwb_stale_s: float = 1.0         # s, no UWB packet this long -> UWB stale (as the live map)

    def check(self):
        for f in fields(self):
            value = getattr(self, f.name)
            if not (isinstance(value, (int, float)) and math.isfinite(value) and value >= 0):
                raise ValueError(f'timing.{f.name} must be a finite number >= 0, got {value!r}')
        for name in ('tick_s', 'imu_period_s', 'imu_gap_s', 'imu_stale_s', 'uwb_stale_s'):
            if getattr(self, name) <= 0:
                raise ValueError(f'timing.{name} must be positive')
        if max(self.imu_latency_s, self.uwb_latency_s) >= self.reorder_hold_s:
            raise ValueError('a latency correction must be smaller than timing.reorder_hold_s; '
                             'longer delays are not supported by this version (they would all arrive late)')


@dataclass(frozen=True)
class OutputParams:
    publish_period_s: float = 0.05   # s of data time between IMU/fused messages to the browser
    record_period_s: float = 0.05    # s of data time between IMU/fused estimates in outputs.jsonl
    queue_size: int = 2000           # input events waiting for the estimator thread (20 s of IMU)

    def check(self):
        if not (self.publish_period_s > 0 and self.record_period_s > 0):
            raise ValueError('output periods must be positive')
        if type(self.queue_size) is not int or self.queue_size < 100:
            raise ValueError('output.queue_size must be an integer >= 100')


def _positive(section, obj, names):
    for name in names:
        value = getattr(obj, name)
        if not (isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0):
            raise ValueError(f'{section}.{name} must be a positive number, got {value!r}')


@dataclass(frozen=True)
class MountParams:
    body_from_sensor: tuple = ('+x', '+y', '+z')   # signed sensor axis of body x (forward), y (left), z (up)
    tag_offset_m: tuple = (0.0, 0.0)              # tag antenna minus IMU, body frame (forward, left), m. MEASURE IT

    def check(self):
        from .frames import body_from_sensor
        body_from_sensor(self.body_from_sensor)
        offset = self.tag_offset_m
        if len(offset) != 2 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in offset):
            raise ValueError('mount.tag_offset_m must be [forward, left] in metres')
        if math.hypot(*offset) > 2.0:
            raise ValueError('mount.tag_offset_m is over 2 m; it is in metres, not cm')


@dataclass(frozen=True)
class InitParams:
    calibration_s: float = 5.0          # s at rest at the start: IMU calibration (as imu_odometry) and UWB start
    uwb_min_fixes: int = 5              # UWB start: FIX records needed inside the calibration time
    uwb_max_spread_m: float = 0.15      # UWB start: refused if the fixes spread more (RMS about their mean)
    position_sigma_m: float = 0.05      # typed x0, y0 (tape on the floor). Initial assumption
    uwb_position_sigma_m: float = 0.15  # x0, y0 from the UWB mean. Initial assumption, not a measured accuracy
    yaw_sigma_deg: float = 3.0          # typed yaw0 (alignment by eye to a taped line). Initial assumption
    bias_sigma_dps: float = 0.2         # residual vertical gyro bias after calibration. Initial assumption

    def check(self):
        _positive('init', self, ('calibration_s', 'uwb_max_spread_m', 'position_sigma_m', 'uwb_position_sigma_m',
                                 'yaw_sigma_deg', 'bias_sigma_dps'))
        if type(self.uwb_min_fixes) is not int or self.uwb_min_fixes < 1:
            raise ValueError('init.uwb_min_fixes must be an integer >= 1')


@dataclass(frozen=True)
class EkfParams:
    """Noise values are INITIAL ASSUMPTIONS, not measurements; the field data is meant to check them."""
    accel_noise: float = 0.3            # m/s^2/sqrt(Hz): white acceleration noise; NOT persistent bias/tilt covariance
    gyro_noise_dps: float = 0.3         # deg/s/sqrt(Hz) on the vertical rate
    bias_walk_dps: float = 0.01         # deg/s/sqrt(s) random walk of the vertical rate bias
    gap_accel_sigma: float = 1.0        # m/s^2 assumed during an IMU gap (no accelerometer used)
    engine: str = 'planar'              # 'planar': this EKF + imu_odometry; 'uwb_ins': fusion/uwb_ins (ESKF, S1-S6)
                                        # default planar so old sessions replay unchanged; live/station/record/demo set uwb_ins
    clipped_accel_sigma: float = 20.0   # m/s^2 (2 g), strapdown only: what a clipped accelerometer sample may miss
    uwb_range_sigma_m: float = 0.06     # per-range sigma; start value from the T2-A1 raw static RMSE (59 mm, one link)
    uwb_sigma_min_m: float = 0.05       # floor of the position sigma
    uwb_use_hdop: bool = True           # position sigma = range sigma * HDOP (geometry); residual is NOT a sigma
    uwb_degraded: str = 'inflate'       # DEGRADED fixes (3 anchors or high residual): 'inflate' or 'reject'
    uwb_degraded_factor: float = 3.0    # sigma multiplier for DEGRADED fixes
    uwb_gate_chi2: float = 13.82        # NIS gate, 2 dof, 99.9 %
    uwb_reset_after: int = 10           # consecutive gated rejections of consistent fixes -> position reset
    uwb_reset_spread_m: float = 0.5     # those fixes must lie within this distance of their mean
    uwb_timeout_s: float = 1.0          # no accepted UWB this long -> fusion DEGRADED
    use_uwb: bool = True                # start state of the page switch "use UWB in the fusion"
    zupt: bool = True                   # zero-velocity update while the IMU detector says still
    zupt_sigma_mps: float = 0.02
    zupt_gate_chi2: float = 13.82       # strapdown only: 2 dof, 99.9%; a confirmed rest beyond it fails the filter
    zupt_period_s: float = 0.1          # at most one ZUPT per this time (the detector windows overlap)
    zaru: bool = True                   # vertical-rate bias update while still
    zaru_sigma_dps: float = 0.2
    nhc: bool = False                   # no sideways body velocity (wheeled vehicle). Off: an unverified assumption
    nhc_sigma_mps: float = 0.05

    def check(self):
        _positive('ekf', self, ('accel_noise', 'gyro_noise_dps', 'bias_walk_dps', 'gap_accel_sigma', 'clipped_accel_sigma',
                                'uwb_range_sigma_m', 'uwb_sigma_min_m', 'uwb_degraded_factor', 'uwb_gate_chi2',
                                'uwb_reset_spread_m', 'uwb_timeout_s', 'zupt_sigma_mps', 'zupt_gate_chi2', 'zupt_period_s',
                                'zaru_sigma_dps', 'nhc_sigma_mps'))
        if self.engine not in ('planar', 'uwb_ins'):
            raise ValueError("ekf.engine must be 'planar' or 'uwb_ins'")
        if self.uwb_degraded not in ('inflate', 'reject'):
            raise ValueError("ekf.uwb_degraded must be 'inflate' or 'reject'")
        if type(self.uwb_reset_after) is not int or self.uwb_reset_after < 2:
            raise ValueError('ekf.uwb_reset_after must be an integer >= 2')


def _check_imu(params):
    _positive('imu', params, ('window', 'acc_std', 'gyro_std', 'acc_max', 'acc_horizontal_max', 'gyro_max',
                              'bias_gain'))


SECTIONS = {'timing': TimingParams, 'output': OutputParams, 'mount': MountParams, 'init': InitParams,
            'ekf': EkfParams, 'imu': ImuParams}


@dataclass(frozen=True)
class FusionConfig:
    timing: TimingParams = field(default_factory=TimingParams)
    output: OutputParams = field(default_factory=OutputParams)
    mount: MountParams = field(default_factory=MountParams)
    init: InitParams = field(default_factory=InitParams)
    ekf: EkfParams = field(default_factory=EkfParams)
    imu: ImuParams = field(default_factory=ImuParams)

    def check(self):
        for name in SECTIONS:
            section = getattr(self, name)
            if name == 'imu':
                _check_imu(section)
                if section.window * self.timing.imu_period_s > self.init.calibration_s:
                    raise ValueError('init.calibration_s is shorter than one IMU detector window')
            else:
                section.check()
        return self

    def as_dict(self):
        return asdict(self)


def _convert(old, text):
    """A --set value in the type of the default."""
    if isinstance(old, bool):
        if str(text).lower() in ('1', 'true', 'yes', 'on'):
            return True
        if str(text).lower() in ('0', 'false', 'no', 'off'):
            return False
        raise ValueError(f'{text!r} is not true/false')
    if isinstance(old, int) and not isinstance(old, bool):
        return int(text)
    if isinstance(old, float):
        return float(text)
    if isinstance(old, tuple):
        values = text
        if isinstance(text, str):
            try:
                values = json.loads(text)
            except ValueError:   # Windows PowerShell drops double quotes: accept -y,+x,+z or [-y,+x,+z] too
                values = [v.strip() for v in text.strip().strip('[]').split(',') if v.strip()]
                if old and all(isinstance(v, (int, float)) for v in old):
                    values = [float(v) for v in values]
        if not isinstance(values, (list, tuple)):
            raise ValueError(f'{text!r} is not a list')
        return tuple(values)
    return None if text in (None, '', 'none', 'null') and old is None else str(text)


def from_dict(document, base=None):
    """Apply a nested {section: {name: value}} document to base (default: all defaults)."""
    config = base or FusionConfig()
    if not document:
        return config.check()
    if not isinstance(document, dict):
        raise ValueError('parameters must be an object of sections')
    sections = {}
    for section, values in document.items():
        if section not in SECTIONS:
            raise ValueError(f'unknown parameter section {section!r}; known: {", ".join(SECTIONS)}')
        if not isinstance(values, dict):
            raise ValueError(f'{section} must be an object')
        current = getattr(config, section)
        known = {f.name for f in fields(current)}
        changes = {}
        for name, value in values.items():
            if name not in known:
                raise ValueError(f'unknown parameter {section}.{name}')
            changes[name] = _convert(getattr(current, name), value)
        sections[section] = replace(current, **changes)
    return replace(config, **sections).check()


def apply_overrides(config, assignments):
    """--set section.name=value, several allowed."""
    document = {}
    for assignment in assignments or ():
        key, sep, value = assignment.partition('=')
        section, dot, name = key.strip().partition('.')
        if not sep or not dot:
            raise ValueError(f'--set needs section.name=value, got {assignment!r}')
        document.setdefault(section, {})[name] = value.strip()
    return from_dict(document, config)


def load(path=None, assignments=()):
    config = FusionConfig()
    if path:
        with open(path, encoding='utf-8') as handle:
            config = from_dict(json.load(handle), config)
    return apply_overrides(config, assignments)
