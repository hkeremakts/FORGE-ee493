"""All tunable values in one place. Every number here is a starting value, not a measured one.

Change a value from the command line with --set name=value (e.g. --set kf.uwb_sigma_fix_m=0.15).
"""
from dataclasses import dataclass, field, fields, asdict, is_dataclass
import math

G_STANDARD = 9.80665
ACCEL_LSB_PER_G = 16384.0      # +-2 g
GYRO_LSB_PER_DPS = 131.0       # +-250 deg/s


@dataclass
class ImuConfig:
    rate_hz: float = 100.0
    gyro_dlpf: int = 3                 # CONFIG DLPF_CFG 3: 41 Hz (datasheet table)
    accel_dlpf: int = 3                # ACCEL_CONFIG2 A_DLPF_CFG 3: 41 Hz
    forward_axis: str = '+x'           # sensor axis that points to the robot's front (+x, -x, +y, -y, +z, -z)
    calib_s: float = 3.0               # robot must not move during this time at start
    calib_max_tries: int = 20          # restarts of the calibration when it saw motion
    hampel_half_window: int = 2        # 5-sample median window: one or two bad samples in a row are replaced
    hampel_k: float = 4.0              # replace a sample further than k robust sigmas from the window median
    hampel_floor_counts: float = 8.0   # robust sigma never below this (int16 counts), so quantised data pass
    still_window_s: float = 0.25
    still_on_s: float = 0.30           # needs to look still this long before ZUPT/ZARU start
    still_k: float = 4.0               # threshold = mean deviation at rest + k robust sigmas (from calibration)
    still_accel_floor: float = 0.04    # m/s^2, lowest allowed threshold of the mean | |a| - g0 |
    still_gyro_floor_dps: float = 0.5  # deg/s, lowest allowed threshold of the mean |w - bias|
    zaru_tau_s: float = 5.0            # gyro bias follows the reading at rest with this time constant
    gravity_tau_s: float = 30.0        # measured gravity vector follows the reading at rest
    accel_deadband: float = 0.05       # m/s^2, horizontal acceleration below this is taken as 0 (IMU-only path)
    max_speed: float = 1.5             # m/s, IMU-only speed is clamped to this
    max_dt_s: float = 0.05             # a longer gap between samples is not integrated
    norm_bad_low_g: float = 0.3        # |a| outside [low, high] x g0 is a broken sample (e.g. a reset sensor)
    norm_bad_high_g: float = 3.0
    publish_hz: float = 20.0


@dataclass
class KfConfig:
    accel_sigma: float = 0.6           # m/s^2, trust in the IMU horizontal acceleration (process noise)
    uwb_sigma_fix_m: float = 0.10      # UWB FIX position noise floor
    uwb_sigma_degraded_m: float = 0.30
    gate_chi2: float = 13.8            # 2 dof, 99.9 %
    reinit_after_rejects: int = 5      # this many UWB fixes in a row rejected: start again at UWB
    zupt_sigma: float = 0.03           # m/s, velocity 0 when the IMU says the robot stands still
    zupt_gate_chi2: float = 9.2        # 2 dof, 99 %: a 'still' IMU is ignored when UWB clearly shows motion
                                       # (a robot at constant speed without vibration looks still to an IMU)
    zupt_uwb_veto_m: float = 0.12      # no ZUPT when the mean UWB position of the last 0.5 s moved more than
                                       # this from the 0.5 s before it (0 = off)
    coast_degraded_s: float = 1.0      # no UWB for this long: DEGRADED (IMU only)
    coast_max_s: float = 5.0           # no UWB for this long: NO_FIX
    coast_velocity_tau_s: float = 2.0  # while coasting the velocity decays with this time constant
    imu_stale_s: float = 0.2           # without IMU samples for this long the filter runs constant velocity
    heading_from_track: bool = True    # pull the heading towards the UWB direction of travel when driving
    track_min_speed: float = 0.25      # m/s
    track_max_turn_dps: float = 10.0
    track_tau_s: float = 3.0
    track_max_step_deg: float = 5.0
    max_speed: float = 2.0


@dataclass
class Config:
    imu: ImuConfig = field(default_factory=ImuConfig)
    kf: KfConfig = field(default_factory=KfConfig)

    def as_dict(self):
        return asdict(self)

    def set(self, text):
        """name=value, e.g. kf.accel_sigma=0.8 or imu.forward_axis=-y."""
        if '=' not in text:
            raise ValueError(f'--set needs name=value, got {text!r}')
        name, value = text.split('=', 1)
        parts = name.strip().split('.')
        target = self
        for part in parts[:-1]:
            target = getattr(target, part, None)
            if not is_dataclass(target):
                raise ValueError(f'unknown setting {name!r}')
        kinds = {f.name: f.type for f in fields(target)}
        key = parts[-1]
        if key not in kinds:
            raise ValueError(f'unknown setting {name!r}')
        current = getattr(target, key)
        value = value.strip()
        if isinstance(current, bool):
            parsed = value.lower() in ('1', 'true', 'yes', 'on')
        elif isinstance(current, int):
            parsed = int(value)
        elif isinstance(current, float):
            parsed = float(value)
        else:
            parsed = value
        setattr(target, key, parsed)


def deg(value):
    return math.radians(value)
