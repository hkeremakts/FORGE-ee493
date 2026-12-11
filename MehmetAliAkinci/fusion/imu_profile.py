"""An accelerometer calibration profile (imu_odometry/accel_profile.py) for the experimental strapdown, on request.

Nothing selects a profile by itself: without --imu-profile none is used, whatever files exist. The values reach the
configuration as imu.accel_bias_g and imu.accel_scale and so into every recording; the sensor is compared with the
profile when it is opened, and one that is not the calibrated part is refused instead of being corrected wrongly.
tilt and yaw do not use these two parameters.
"""
from . import paths  # noqa: F401
from . import config as config_module
import accel_profile

USES = ('imu.accel_bias_g', 'imu.accel_scale')


def select(profile_path, params_path=None, assignments=()):
    """(FusionConfig, profile or None). Raises ValueError if the profile cannot be used as asked."""
    config = config_module.load(params_path, assignments)
    if not profile_path:
        return config, None
    profile = accel_profile.load(profile_path)
    if profile.get('synthetic'):
        raise ValueError(f"{profile['file']}: synthetic profile, not for a real sensor")
    if any(item.partition('=')[0].strip() in USES for item in assignments):
        raise ValueError('--imu-profile and --set imu.accel_bias_g / imu.accel_scale exclude each other')
    defaults = config_module.FusionConfig().imu
    if (config.imu.accel_bias_g, config.imu.accel_scale) != (defaults.accel_bias_g, defaults.accel_scale):
        raise ValueError('--imu-profile: the --params file already sets imu.accel_bias_g or imu.accel_scale')
    bias, scale = accel_profile.body_values(profile, config.mount.body_from_sensor)
    return config_module.from_dict({'imu': {'accel_bias_g': list(bias), 'accel_scale': list(scale)}}, config), profile


def checked(opener, profile):
    """The same opener, but a sensor that the profile was not made for is closed and refused."""
    if profile is None:
        return opener

    def open_checked():
        imu = opener()
        try:
            accel_profile.check(profile, imu.description())
        except accel_profile.ProfileMismatch:
            imu.close()
            raise
        return imu
    return open_checked


def summary(profile):
    return None if profile is None else {key: profile.get(key) for key in (
        'name', 'file', 'sha256', 'created_local', 'sensor', 'accel_bias_g', 'accel_scale')} | {
            'validation': (profile.get('validation') or {}).get('status')}


def notice(profile, config):
    lines = [f"IMU profile {profile['file']} ({profile['sensor'].get('id')}), independent check: "
             f"{(profile.get('validation') or {}).get('status', '?')}"]
    if config.imu.algorithm != 'strapdown':
        lines.append(f"NOTE: the algorithm is {config.imu.algorithm}; only strapdown (experimental) uses a profile.")
    return '\n'.join(lines)


def packed(profile_path):
    """The file as bytes for the copy to the Pi."""
    with open(profile_path, 'rb') as handle:
        return handle.read()
