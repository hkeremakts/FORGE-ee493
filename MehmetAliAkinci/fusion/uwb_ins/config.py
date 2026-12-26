"""Parameters of the UWB + IMU error-state fusion, with units and the source of every default.

Override on the command line with ``--set section.name=value`` (for example ``--set uwb.update=position``) or with a
YAML file of the same sections. Unknown names and invalid values are refused, never ignored.
"""
from dataclasses import asdict, dataclass, field, fields, replace
import math

import yaml

MODES = ('fused', 'imu_only', 'uwb_only')
UPDATES = ('range', 'position')


def _positive(section, obj, *names):
    for name in names:
        value = getattr(obj, name)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f'{section}.{name} must be a positive number, got {value!r}')


@dataclass(frozen=True)
class InertialParams:
    algorithm: str = 'S3_nhc_zupt_zaru'  # inertial.ALGORITHMS; S3 NHC + ZUPT + ZARU (stationary aiding at rest)
    profile: str = 'B'                   # S0 calibration profile: B validated default (needs 30 s at rest), A raw baseline
    nhc_lever_arm_m: tuple = (0.0, 0.0, 0.0)   # IMU -> NHC constraint point (rear axle centre), body axes, m
    limit_nhc_xy: bool = False  # experimental 0.20 m per direct NHC position correction
    limit_stop_xy: bool = False  # experimental 0.30 m per gravity or ZUPT correction
    protect_nhc_tilt: bool = False
    limit_accel_bias: bool = False
    adaptive: str = ''  # S3_adaptive_* only: 'key=value;...' overrides of AdaptiveConfig (experimental profiles)

    def check(self):
        if not isinstance(self.limit_accel_bias, bool):
            raise ValueError('inertial.limit_accel_bias must be boolean')
        if not isinstance(self.protect_nhc_tilt, bool):
            raise ValueError('inertial.protect_nhc_tilt must be boolean')
        if not isinstance(self.limit_nhc_xy, bool):
            raise ValueError('inertial.limit_nhc_xy must be boolean')
        if not isinstance(self.limit_stop_xy, bool):
            raise ValueError('inertial.limit_stop_xy must be boolean')
        if not isinstance(self.adaptive, str):
            raise ValueError("inertial.adaptive must be a 'key=value;key=value' string")
        if self.profile not in ('A', 'B'):
            raise ValueError("inertial.profile must be 'A' or 'B' (profile C is experimental and not used for fusion)")
        if len(self.nhc_lever_arm_m) != 3:
            raise ValueError('inertial.nhc_lever_arm_m must be three numbers in metres')


@dataclass(frozen=True)
class UwbParams:
    update: str = 'range'                # 'range': calibrated per-anchor ranges; 'position': the solver's fix (existing)
    range_method: str = ''               # '' = the arena file's processing.range_method (raw, calibrated, ...)
    solver: str = ''                     # '' = the arena file's solver (UWB-only fix and position updates)
    latency_s: float = 0.0               # subtracted from the UWB receive time (fusion timing.uwb_latency_s; not measured)
    range_sigma_m: float = 0.06          # T2-A1 static raw RMSE of one link (fusion/DESIGN.md); not measured in motion
    position_sigma_min_m: float = 0.05   # position update: sigma = max(range_sigma_m * HDOP, this) (fusion ekf)
    degraded_factor: float = 2.0         # position update: sigma factor of a DEGRADED (3-anchor / high residual) fix
    gate_nis_range: float = 9.0          # per-range innovation gate, chi-square 1 dof (3 sigma)
    gate_nis_position: float = 13.82     # position update gate, chi-square 2 dof, p = 0.999
    exclude_after: int = 5               # consecutive gated rejections of one anchor -> excluded (NLOS or moved anchor)
    readmit_after: int = 10              # consecutive consistent innovations of an excluded anchor -> used again
    suspect_after_s: float = 10.0        # excluded longer -> reported as "anchor position suspect"
    reset_after: int = 5                 # consecutive packets whose every range is rejected -> position re-initialised
    reset_sigma_m: float = 1.0           # position sigma after such a re-initialisation
    bias_floor_m: float = 0.03           # horizontal position sigma floor before each UWB update: per-anchor range
                                         # bias (calibration residual, antenna delay) is constant over minutes, so
                                         # repeated white-noise updates must not average it away; 0 = off. Value =
                                         # the assumed residual bias bound, NOT measured on the arena
    max_time_offset_s: float = 0.05      # |measurement time - state time| above -> late, not used (first-order dt
                                         # correction inside); the reorder hold keeps normal offsets below 1 IMU period

    def check(self):
        if self.update not in UPDATES:
            raise ValueError(f'uwb.update must be one of {UPDATES}')
        if not (isinstance(self.latency_s, (int, float)) and 0.0 <= self.latency_s < 0.1):
            raise ValueError('uwb.latency_s must be in [0, 0.1) s')
        _positive('uwb', self, 'range_sigma_m', 'position_sigma_min_m', 'degraded_factor', 'gate_nis_range',
                  'gate_nis_position', 'suspect_after_s', 'reset_sigma_m', 'max_time_offset_s')
        if not (isinstance(self.bias_floor_m, (int, float)) and 0.0 <= self.bias_floor_m < 1.0):
            raise ValueError('uwb.bias_floor_m must be in [0, 1) m')
        for name in ('exclude_after', 'readmit_after', 'reset_after'):
            if not isinstance(getattr(self, name), int) or getattr(self, name) < 1:
                raise ValueError(f'uwb.{name} must be an integer >= 1')


@dataclass(frozen=True)
class GeometryParams:
    tag_lever_arm_m: tuple = (0.0, 0.0, 0.0)   # IMU -> tag antenna, body axes (forward, left, up), m; measure it
    body_from_sensor: tuple = ('+x', '+y', '+z')   # signed sensor axis of body x, y, z (fusion mount convention)
    floor_sigma_m: float = 0.05          # planar-floor constraint on the IMU height with each UWB update; 0 = off

    def check(self):
        if len(self.tag_lever_arm_m) != 3 or max(abs(float(x)) for x in self.tag_lever_arm_m) > 2.0:
            raise ValueError('geometry.tag_lever_arm_m must be [forward, left, up] in metres (each below 2 m)')
        if not (isinstance(self.floor_sigma_m, (int, float)) and math.isfinite(self.floor_sigma_m)
                and self.floor_sigma_m >= 0):
            raise ValueError('geometry.floor_sigma_m must be a number >= 0 (0 = off)')


@dataclass(frozen=True)
class InitParams:
    position_sigma_m: float = 0.05       # manual start: measured position (fusion init.position_sigma_m)
    uwb_position_sigma_m: float = 0.15   # start from the UWB mean (fusion init.uwb_position_sigma_m)
    unknown_position_sigma_m: float = 3.0   # no usable start fix: the first UWB updates must converge
    height_sigma_m: float = 0.02         # IMU height above the floor (tag_z of the arena minus the lever arm)
    yaw_sigma_deg: float = 3.0           # heading entered by the operator (fusion init.yaw_sigma_deg)
    max_yaw_sigma_deg: float = 45.0      # larger: refused (heading capture of the linearised filter not validated)
    uwb_min_fixes: int = 5               # start from UWB: FIX records needed during the startup window
    uwb_max_spread_m: float = 0.15       # their largest distance from the mean

    def check(self):
        _positive('init', self, 'position_sigma_m', 'uwb_position_sigma_m', 'unknown_position_sigma_m',
                  'height_sigma_m', 'yaw_sigma_deg', 'max_yaw_sigma_deg', 'uwb_max_spread_m')
        if self.yaw_sigma_deg > self.max_yaw_sigma_deg:
            raise ValueError('init.yaw_sigma_deg exceeds init.max_yaw_sigma_deg')


@dataclass(frozen=True)
class HealthParams:
    reorder_hold_s: float = 0.15         # time-ordering hold (fusion timing.reorder_hold_s); older input is late
    imu_stale_s: float = 0.5             # no IMU for longer -> INVALID (fusion timing.imu_stale_s)
    uwb_stale_s: float = 1.0             # no accepted UWB update for longer -> DEGRADED, coasting on the IMU
    degraded_position_sigma_m: float = 0.25   # 1-sigma horizontal above -> DEGRADED
    max_position_sigma_m: float = 1.0    # 1-sigma horizontal above -> INVALID
    degraded_yaw_sigma_deg: float = 10.0 # 1-sigma heading above -> DEGRADED (heading not yet observed)
    nis_window: int = 50                 # scalar UWB innovations in the consistency window
    output_period_s: float = 0.05        # estimate records per second of data time (20 Hz)

    def check(self):
        _positive('health', self, 'reorder_hold_s', 'imu_stale_s', 'uwb_stale_s', 'degraded_position_sigma_m',
                  'max_position_sigma_m', 'degraded_yaw_sigma_deg', 'output_period_s')
        if not isinstance(self.nis_window, int) or self.nis_window < 10:
            raise ValueError('health.nis_window must be an integer >= 10')


SECTIONS = {'inertial': InertialParams, 'uwb': UwbParams, 'geometry': GeometryParams, 'init': InitParams,
            'health': HealthParams}


@dataclass(frozen=True)
class UwbInsConfig:
    mode: str = 'fused'                  # fused | imu_only | uwb_only
    inertial: InertialParams = field(default_factory=InertialParams)
    uwb: UwbParams = field(default_factory=UwbParams)
    geometry: GeometryParams = field(default_factory=GeometryParams)
    init: InitParams = field(default_factory=InitParams)
    health: HealthParams = field(default_factory=HealthParams)

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError(f'mode must be one of {MODES}')
        for name in SECTIONS:
            getattr(self, name).check()
        if self.mode != 'imu_only' or self.inertial.algorithm != 'S3_stop_recovery':
            for option in ('limit_nhc_xy', 'limit_stop_xy', 'protect_nhc_tilt', 'limit_accel_bias'):
                if getattr(self.inertial, option):
                    raise ValueError(f'{option} requires imu_only and S3_stop_recovery')
        if self.uwb.latency_s >= self.health.reorder_hold_s:
            raise ValueError('uwb.latency_s must be smaller than health.reorder_hold_s')

    def as_dict(self):
        return asdict(self)

    def with_set(self, assignments):
        """A copy with 'section.name=value' (or 'mode=value') assignments applied; values are YAML scalars/lists."""
        data = self.as_dict()
        for text in assignments or ():
            key, sep, value = text.partition('=')
            if not sep:
                raise ValueError(f'{text!r}: expected section.name=value')
            parsed = yaml.safe_load(value)
            if key.strip() == 'mode':
                data['mode'] = parsed
                continue
            section, _, name = key.strip().partition('.')
            if section not in SECTIONS or name not in data[section]:
                raise ValueError(f'unknown parameter {key!r}')
            data[section][name] = parsed
        return from_dict(data)


def from_dict(data):
    data = dict(data or {})
    unknown = set(data) - set(SECTIONS) - {'mode'}
    if unknown:
        raise ValueError(f'unknown sections: {sorted(unknown)}')
    sections = {}
    for name, cls in SECTIONS.items():
        values = dict(data.get(name) or {})
        known = {f.name: f for f in fields(cls)}
        extra = set(values) - set(known)
        if extra:
            raise ValueError(f'{name}: unknown parameters {sorted(extra)}')
        for key, value in values.items():
            if isinstance(known[key].default, tuple):
                values[key] = tuple(value) if key == 'body_from_sensor' else tuple(float(x) for x in value)
            elif isinstance(known[key].default, float) and isinstance(value, int) and not isinstance(value, bool):
                values[key] = float(value)
        sections[name] = replace(cls(), **values)
    return UwbInsConfig(mode=data.get('mode', 'fused'), **sections)


def load(path=None, assignments=()):
    base = UwbInsConfig()
    if path:
        with open(path, encoding='utf-8') as handle:
            base = from_dict(yaml.safe_load(handle) or {})
    return base.with_set(assignments)
