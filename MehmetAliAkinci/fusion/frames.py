"""Frames and units: the only place where they are converted.

World W   = the UWB arena frame of the arena file: origin at the arena's (0, 0) floor mark, +x and +y as
            drawn in the arena file, +z up (right-handed, seen from above). Metres here; the arena file
            and the UWB fix records are in their own units (cm today) and are converted by uwb_fix_m only.
Body B    = the robot. Origin: the robot reference point = the IMU (its centre, projected on the floor).
            x forward, y left, z up.
Yaw       = angle from W +x to B +x about +z, counter-clockwise seen from above. Radians inside the
            estimators, degrees on the page and in files (*_deg). 0 = robot faces arena +x, 90 = faces +y.
            Estimates keep a continuous (unwrapped) yaw, so a full left turn reads 360; differences and
            innovations are wrapped to (-180, 180].
Sensor S  = the MPU6500 axes as printed on the board. ``body_from_sensor`` says which signed sensor axis is
            each body axis; the default (+x, +y, +z) is the imu_odometry convention: IMU flat, X forward,
            Z up. Only proper rotations are accepted (an upside-down IMU is (+x, -y, -z)).
Tag       = the UWB tag antenna, at ``tag_offset_m`` = (forward, left) metres from the IMU in B. UWB-only
            reports the TAG position; it is never moved to the IMU with another estimator's yaw.
IMU-only  = imu_odometry's own frame O (origin and heading of the IMU at the end of calibration),
            placed in W by the initial pose (x0, y0, yaw0) only.
"""
import math

from . import paths  # noqa: F401
from localization.coordinate_system import to_metres

G = 9.80665          # m/s^2 per g, as imu_odometry.odometry.G
AXES = {'+x': (0, 1), '-x': (0, -1), '+y': (1, 1), '-y': (1, -1), '+z': (2, 1), '-z': (2, -1)}


# ---- UWB: fix record units -> metres
def uwb_fix_m(record):
    """x, y, residual RMS and the ranges given to the solver of a LocalizationEngine record, in metres."""
    units = record['units']

    def m(value):
        return None if value is None else to_metres(value, units)

    ranges = {key: round(m(entry['corrected']), 4) for key, entry in record['anchors'].items() if entry.get('used')}
    return {'x_m': m(record['x']), 'y_m': m(record['y']), 'residual_rms_m': m(record['residual_rms']),
            'ranges_used_m': ranges}


# ---- IMU: units
def imu_si(acc_g, gyro_dps):
    """(m/s^2, rad/s) from (g, deg/s)."""
    return tuple(a * G for a in acc_g), tuple(math.radians(w) for w in gyro_dps)


# ---- sensor -> body
def body_from_sensor(spec=('+x', '+y', '+z')):
    """A function mapping a sensor-frame 3-vector to the body frame. spec: signed sensor axis of body x, y, z."""
    try:
        picks = [AXES[s.strip().lower()] for s in spec]
    except (KeyError, AttributeError):
        raise ValueError(f'body_from_sensor must be three of {", ".join(AXES)}, got {spec!r}') from None
    if len(picks) != 3 or sorted(p[0] for p in picks) != [0, 1, 2]:
        raise ValueError(f'body_from_sensor must use each sensor axis once, got {spec!r}')
    matrix = [[0, 0, 0] for _ in range(3)]
    for row, (axis, sign) in enumerate(picks):
        matrix[row][axis] = sign
    det = (matrix[0][0] * (matrix[1][1] * matrix[2][2] - matrix[1][2] * matrix[2][1])
           - matrix[0][1] * (matrix[1][0] * matrix[2][2] - matrix[1][2] * matrix[2][0])
           + matrix[0][2] * (matrix[1][0] * matrix[2][1] - matrix[1][1] * matrix[2][0]))
    if det != 1:
        raise ValueError(f'body_from_sensor {spec!r} is a mirror image, not a rotation; check the signs')

    def apply(vector):
        return tuple(sum(matrix[r][c] * vector[c] for c in range(3)) for r in range(3))
    apply.matrix = matrix
    return apply


# ---- angles
def wrap_pi(angle):
    """To (-pi, pi]."""
    wrapped = math.fmod(angle + math.pi, 2 * math.pi)
    if wrapped <= 0:
        wrapped += 2 * math.pi
    return wrapped - math.pi


def wrap_deg(angle):
    return math.degrees(wrap_pi(math.radians(angle)))


def yaw_error_deg(estimate, reference):
    """Shortest signed difference estimate - reference in degrees, (-180, 180]."""
    return wrap_deg(estimate - reference)


# ---- planar transforms
def rotate(yaw, x, y):
    c, s = math.cos(yaw), math.sin(yaw)
    return c * x - s * y, s * x + c * y


def tag_position(x, y, yaw, offset):
    """World position of the tag antenna for the IMU at (x, y) with yaw (rad); offset (forward, left) m."""
    dx, dy = rotate(yaw, offset[0], offset[1])
    return x + dx, y + dy


def imu_position(tag_x, tag_y, yaw, offset):
    """Inverse of tag_position, for a yaw that is KNOWN (user input or a measured reference)."""
    dx, dy = rotate(yaw, offset[0], offset[1])
    return tag_x - dx, tag_y - dy


def odometry_to_world(pose0, x, y, yaw_deg):
    """imu_odometry frame O -> W. pose0 = (x0 m, y0 m, yaw0 deg) of the IMU at the end of calibration."""
    x0, y0, yaw0 = pose0
    wx, wy = rotate(math.radians(yaw0), x, y)
    return x0 + wx, y0 + wy, yaw0 + yaw_deg
