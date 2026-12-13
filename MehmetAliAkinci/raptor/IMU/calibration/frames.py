"""Coordinate frames, rotations and the sensor-to-body mounting transform (standard library only).

Frames (all right-handed):
    sensor_raw   MPU axes as printed on the board; raw SI measurements.
    sensor_cal   the same axes after bias/scale correction. The diagonal model does not rotate or orthogonalize the
                 axes (cross-axis terms are not calibrated), so sensor_raw and sensor_cal share their axes.
    body         RAPTOR body frame: x forward, y left, z up (FLU, ROS REP 103). Reached only through a mounting
                 transform v_body = R_body_from_sensor v_sensor.
    nav          local navigation frame: z up (opposite to gravity), x/y horizontal with an ARBITRARY yaw fixed at
                 initialization (east/north are not observable without a heading reference).
Specific force of a sensor at rest points UP: about (0, 0, +g) in nav. Gravity alone fixes roll and pitch, never yaw.

Quaternions are Hamilton, scalar first (w, x, y, z), and active: q rotates source-frame vectors into the target frame.
"""
import math

from calibration.errors import CalibrationConfigError, MountingError

ROTATION_TOLERANCE = 1e-6

FRAME_SENSOR_RAW = "sensor_raw"
FRAME_SENSOR_CAL = "sensor_cal"
FRAME_BODY = "body"
FRAME_NAV = "nav"
FRAMES = {
    FRAME_SENSOR_RAW: "MPU axes as printed on the board, uncorrected",
    FRAME_SENSOR_CAL: "MPU axes as printed on the board, bias/scale corrected (axes not orthogonalized)",
    FRAME_BODY: "RAPTOR body frame, x forward, y left, z up (FLU)",
    FRAME_NAV: "local level frame, z up, yaw arbitrary at initialization",
}

IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


# --- small 3-vector / 3x3 helpers --------------------------------------------------------------------------------

def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a):
    return math.sqrt(dot(a, a))


def unit(a):
    n = norm(a)
    if not n > 0.0 or not math.isfinite(n):
        raise ValueError("cannot normalize a zero or non-finite vector")
    return (a[0] / n, a[1] / n, a[2] / n)


def mat_vec(m, v):
    return (dot(m[0], v), dot(m[1], v), dot(m[2], v))


def mat_mul(a, b):
    bt = transpose(b)
    return tuple(tuple(dot(row, col) for col in bt) for row in a)


def transpose(m):
    return tuple(tuple(m[r][c] for r in range(3)) for c in range(3))


def det(m):
    return dot(m[0], cross(m[1], m[2]))


def angle_between(a, b):
    """Angle in radians between two non-zero vectors (numerically safe near 0 and pi)."""
    return math.atan2(norm(cross(a, b)), dot(a, b))


# --- validation and conversion ------------------------------------------------------------------------------------

def as_matrix(value):
    """3x3 tuple of floats from nested sequences; raises MountingError on a wrong shape or non-finite entry."""
    try:
        m = tuple(tuple(float(x) for x in row) for row in value)
    except (TypeError, ValueError) as error:
        raise MountingError(f"rotation matrix must be 3x3 numbers: {error}") from None
    if len(m) != 3 or any(len(row) != 3 for row in m):
        raise MountingError("rotation matrix must be 3x3")
    if not all(math.isfinite(x) for row in m for x in row):
        raise MountingError("rotation matrix contains a non-finite entry")
    return m


def validate_rotation_matrix(value, tolerance=ROTATION_TOLERANCE):
    """Return the matrix if it is a proper rotation: R R^T = I and det R = +1 within the tolerance."""
    m = as_matrix(value)
    product = mat_mul(m, transpose(m))
    error = max(abs(product[r][c] - (1.0 if r == c else 0.0)) for r in range(3) for c in range(3))
    if error > tolerance:
        raise MountingError(f"rotation matrix is not orthonormal (max |R R^T - I| = {error:.3g} > {tolerance:g})")
    d = det(m)
    if abs(d - 1.0) > tolerance:
        raise MountingError(f"rotation matrix has det {d:.6f}: a reflection or scaling, not a proper rotation")
    return m


def validate_quaternion(q, tolerance=ROTATION_TOLERANCE):
    """Return (w, x, y, z) as floats if finite and of unit norm within the tolerance."""
    try:
        q = tuple(float(x) for x in q)
    except (TypeError, ValueError):
        raise MountingError("quaternion must be four numbers (w, x, y, z)") from None
    if len(q) != 4 or not all(math.isfinite(x) for x in q):
        raise MountingError("quaternion must be four finite numbers (w, x, y, z)")
    n = math.sqrt(sum(x * x for x in q))
    if abs(n - 1.0) > tolerance:
        raise MountingError(f"quaternion norm {n:.9f} is not 1 (tolerance {tolerance:g})")
    return q


def quaternion_to_matrix(q):
    w, x, y, z = validate_quaternion(q)
    return ((1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)),
            (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)),
            (2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)))


def matrix_to_quaternion(value):
    """Unit quaternion (w >= 0) of a proper rotation matrix (Shepperd's method)."""
    m = validate_rotation_matrix(value)
    trace = m[0][0] + m[1][1] + m[2][2]
    if trace > 0:
        s = 2.0 * math.sqrt(1.0 + trace)
        q = (0.25 * s, (m[2][1] - m[1][2]) / s, (m[0][2] - m[2][0]) / s, (m[1][0] - m[0][1]) / s)
    elif m[0][0] > m[1][1] and m[0][0] > m[2][2]:
        s = 2.0 * math.sqrt(1.0 + m[0][0] - m[1][1] - m[2][2])
        q = ((m[2][1] - m[1][2]) / s, 0.25 * s, (m[0][1] + m[1][0]) / s, (m[0][2] + m[2][0]) / s)
    elif m[1][1] > m[2][2]:
        s = 2.0 * math.sqrt(1.0 + m[1][1] - m[0][0] - m[2][2])
        q = ((m[0][2] - m[2][0]) / s, (m[0][1] + m[1][0]) / s, 0.25 * s, (m[1][2] + m[2][1]) / s)
    else:
        s = 2.0 * math.sqrt(1.0 + m[2][2] - m[0][0] - m[1][1])
        q = ((m[1][0] - m[0][1]) / s, (m[0][2] + m[2][0]) / s, (m[1][2] + m[2][1]) / s, 0.25 * s)
    n = math.sqrt(sum(x * x for x in q))
    q = tuple(x / n for x in q)
    return q if q[0] >= 0 else tuple(-x for x in q)


def axis_angle_matrix(axis, angle_rad):
    """Rotation matrix of a right-handed rotation by angle_rad about axis (Rodrigues)."""
    k = unit(axis)
    c, s = math.cos(angle_rad), math.sin(angle_rad)
    v = 1.0 - c
    x, y, z = k
    return ((c + x * x * v, x * y * v - z * s, x * z * v + y * s),
            (y * x * v + z * s, c + y * y * v, y * z * v - x * s),
            (z * x * v - y * s, z * y * v + x * s, c + z * z * v))


# --- gravity ------------------------------------------------------------------------------------------------------

def gravity_up_direction(mean_specific_force):
    """Unit vector pointing UP, expressed in the frame of the measurement, from a stationary mean specific force.

    Valid only for a stationary sensor (no linear acceleration). The magnitude is not used, so the result does not
    depend on the accelerometer scale error, but it does depend on bias errors and on misalignment."""
    return unit(tuple(float(x) for x in mean_specific_force))


def roll_pitch_from_gravity(up):
    """Roll and pitch (rad) of the frame in which `up` is expressed, relative to the local level.

    Convention: R_nav_from_frame = Rz(yaw) Ry(pitch) Rx(roll); at rest the specific force in that frame is
    g (-sin(pitch), sin(roll) cos(pitch), cos(roll) cos(pitch)). Yaw is NOT observable from gravity."""
    x, y, z = unit(up)
    return math.atan2(y, z), math.atan2(-x, math.hypot(y, z))


def level_rotation(up):
    """R_nav_from_frame with roll and pitch from gravity and yaw fixed to 0 (an arbitrary, documented choice)."""
    roll, pitch = roll_pitch_from_gravity(up)
    cr, sr, cp, sp = math.cos(roll), math.sin(roll), math.cos(pitch), math.sin(pitch)
    ry = ((cp, 0.0, sp), (0.0, 1.0, 0.0), (-sp, 0.0, cp))
    rx = ((1.0, 0.0, 0.0), (0.0, cr, -sr), (0.0, sr, cr))
    return mat_mul(ry, rx)


def projected_rate(omega, up):
    """Angular rate about the vertical (rad/s): omega . up_unit.

    For PLANAR experiments only (a sensor whose tilt does not change). It is not an attitude solution: during general
    3D motion the vertical direction moves in the sensor frame and must be propagated with a quaternion."""
    return dot(omega, unit(up))


# --- mounting -----------------------------------------------------------------------------------------------------

MOUNTING_STATUSES = ("assumed", "measured", "validated")


class MountingTransform:
    """Rigid rotation from the calibrated sensor frame to the body frame. Lever arm is stored, never applied."""

    def __init__(self, rotation, mounting_id="custom", status="assumed", lever_arm_m=None, description="",
                 source=None):
        if status not in MOUNTING_STATUSES:
            raise MountingError(f"mounting status must be one of {MOUNTING_STATUSES}, not {status!r}")
        self.R = validate_rotation_matrix(rotation)
        self.mounting_id = mounting_id
        self.status = status
        self.lever_arm_m = None if lever_arm_m is None else tuple(float(x) for x in lever_arm_m)
        self.description = description
        self.source = source
        self.source_frame = FRAME_SENSOR_CAL
        self.target_frame = FRAME_BODY

    @classmethod
    def identity(cls, status="assumed"):
        return cls(IDENTITY, mounting_id="assumed_identity", status=status,
                   description="identity rotation; assumed, not validated on the robot")

    @classmethod
    def from_config(cls, data, source=None):
        if not isinstance(data, dict) or data.get("format") != "raptor-imu-mounting/1":
            raise MountingError(f"{source or 'mounting'}: format must be raptor-imu-mounting/1")
        has_matrix, has_quat = data.get("rotation_matrix") is not None, data.get("quaternion_wxyz") is not None
        if has_matrix == has_quat:
            raise MountingError(f"{source or 'mounting'}: give exactly one of rotation_matrix or quaternion_wxyz")
        rotation = data["rotation_matrix"] if has_matrix else quaternion_to_matrix(data["quaternion_wxyz"])
        lever = data.get("lever_arm_m")
        if lever is not None and (len(lever) != 3 or not all(math.isfinite(float(x)) for x in lever)):
            raise MountingError("lever_arm_m must be three finite numbers or null")
        return cls(rotation, mounting_id=str(data.get("mounting_id", "custom")), status=str(data.get("status", "")),
                   lever_arm_m=lever, description=str(data.get("description", "")).strip(), source=source)

    @classmethod
    def load(cls, path):
        import yaml
        from pathlib import Path
        path = Path(path)
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as error:
            raise CalibrationConfigError(f"{path}: {error}") from None
        return cls.from_config(data, source=str(path))

    def apply(self, vector):
        return mat_vec(self.R, vector)

    @property
    def is_identity(self):
        return all(abs(self.R[r][c] - IDENTITY[r][c]) <= ROTATION_TOLERANCE for r in range(3) for c in range(3))

    def metadata(self):
        return {"mounting_id": self.mounting_id, "status": self.status, "source_frame": self.source_frame,
                "target_frame": self.target_frame, "R_body_from_sensor": [list(r) for r in self.R],
                "quaternion_wxyz": list(matrix_to_quaternion(self.R)), "lever_arm_m": self.lever_arm_m,
                "lever_arm_applied": False, "description": self.description, "source": self.source,
                "validated_on_robot": self.status == "validated"}
