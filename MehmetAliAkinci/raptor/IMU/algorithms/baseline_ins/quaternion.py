"""Quaternion and rotation utilities of the strapdown INS (standard library only; runs on the Raspberry Pi).

Conventions (identical to calibration/frames.py and documented in algorithms/baseline_ins/README.md):

    component order      (w, x, y, z), scalar first
    multiplication       Hamilton product, p (x) q; right-handed, i*j = k
    meaning              ACTIVE rotation: q_nav_body rotates a body-frame vector into the navigation frame,
                         v_nav = q (x) (0, v_body) (x) q*  =  R(q) v_body
    composition          q_nav_body(t + dt) = q_nav_body(t) (x) dq, where dq is the body-frame increment
    rotation vector      theta = angle * unit axis (rad); exp(theta) = (cos |theta|/2, sin(|theta|/2) theta/|theta|)
    Euler angles         Z-Y-X (yaw, pitch, roll): R = Rz(yaw) Ry(pitch) Rx(roll); roll in (-180, 180],
                         pitch in [-90, 90], yaw in (-180, 180]; only for display, logging and evaluation

A quaternion and its negative describe the same rotation. Propagated quaternions are not sign-normalized (that would
make the logged components jump); functions that compare rotations use |w|.
"""
import math

IDENTITY = (1.0, 0.0, 0.0, 0.0)

# Below this rotation angle (rad) exp/log use Taylor series. The truncation error of the series used is of order
# angle^6 / 46080 < 3e-23 for angle < 1e-3, far below double precision.
SMALL_ANGLE = 1e-3


def multiply(p, q):
    """Hamilton product p (x) q."""
    pw, px, py, pz = p
    qw, qx, qy, qz = q
    return (pw * qw - px * qx - py * qy - pz * qz,
            pw * qx + px * qw + py * qz - pz * qy,
            pw * qy - px * qz + py * qw + pz * qx,
            pw * qz + px * qy - py * qx + pz * qw)


def conjugate(q):
    return (q[0], -q[1], -q[2], -q[3])


def norm(q):
    return math.sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3])


def normalize(q):
    n = norm(q)
    if not n > 0.0 or not math.isfinite(n):
        raise ValueError("cannot normalize a zero or non-finite quaternion")
    return (q[0] / n, q[1] / n, q[2] / n, q[3] / n)


def exp_rotation_vector(theta):
    """Unit quaternion of the rotation vector theta (rad): the exact exponential map.

    Exact for any angle (large steps included); a Taylor series near zero avoids 0/0. theta = 0 gives the identity
    exactly."""
    x, y, z = theta
    angle2 = x * x + y * y + z * z
    if angle2 < SMALL_ANGLE * SMALL_ANGLE:
        # cos(a/2) and sin(a/2)/a by their series in a^2
        w = 1.0 - angle2 / 8.0 + angle2 * angle2 / 384.0
        s = 0.5 - angle2 / 48.0 + angle2 * angle2 / 3840.0
    else:
        angle = math.sqrt(angle2)
        w = math.cos(0.5 * angle)
        s = math.sin(0.5 * angle) / angle
    return (w, s * x, s * y, s * z)


def log_rotation_vector(q):
    """Rotation vector (rad) of a unit quaternion, with the angle in [0, pi]."""
    w, x, y, z = q
    if w < 0.0:
        w, x, y, z = -w, -x, -y, -z
    v = math.sqrt(x * x + y * y + z * z)
    if v < 1e-12:
        # angle ~ 2 v / w; first-order exact for tiny rotations
        k = 2.0 / w if w > 0 else 0.0
        return (k * x, k * y, k * z)
    angle = 2.0 * math.atan2(v, w)
    k = angle / v
    return (k * x, k * y, k * z)


def rotation_angle(q):
    """Rotation angle (rad) in [0, pi] of a unit quaternion; numerically safe near 0 and pi."""
    v = math.sqrt(q[1] * q[1] + q[2] * q[2] + q[3] * q[3])
    return 2.0 * math.atan2(v, abs(q[0]))


def angle_between(p, q):
    """Angle (rad) of the rotation that takes p to q (body-frame relative rotation p* (x) q)."""
    return rotation_angle(multiply(conjugate(p), q))


def to_matrix(q):
    """Rotation matrix R(q) (rows) of a unit quaternion; v_target = R v_source."""
    w, x, y, z = q
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    return ((1.0 - 2.0 * (yy + zz), 2.0 * (xy - wz), 2.0 * (xz + wy)),
            (2.0 * (xy + wz), 1.0 - 2.0 * (xx + zz), 2.0 * (yz - wx)),
            (2.0 * (xz - wy), 2.0 * (yz + wx), 1.0 - 2.0 * (xx + yy)))


def rotate(q, v):
    """R(q) v for a unit quaternion q, without forming the matrix (v' = v + 2 w (u x v) + 2 u x (u x v))."""
    w, ux, uy, uz = q
    vx, vy, vz = v
    tx = 2.0 * (uy * vz - uz * vy)
    ty = 2.0 * (uz * vx - ux * vz)
    tz = 2.0 * (ux * vy - uy * vx)
    return (vx + w * tx + (uy * tz - uz * ty),
            vy + w * ty + (uz * tx - ux * tz),
            vz + w * tz + (ux * ty - uy * tx))


def from_matrix(m):
    """Unit quaternion (w >= 0) of a proper rotation matrix (Shepperd's method). The matrix is not validated."""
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
    q = normalize(q)
    return q if q[0] >= 0 else (-q[0], -q[1], -q[2], -q[3])


def from_euler(roll, pitch, yaw):
    """q_nav_body of R = Rz(yaw) Ry(pitch) Rx(roll) (radians)."""
    cr, sr = math.cos(0.5 * roll), math.sin(0.5 * roll)
    cp, sp = math.cos(0.5 * pitch), math.sin(0.5 * pitch)
    cy, sy = math.cos(0.5 * yaw), math.sin(0.5 * yaw)
    return (cy * cp * cr + sy * sp * sr,
            cy * cp * sr - sy * sp * cr,
            cy * sp * cr + sy * cp * sr,
            sy * cp * cr - cy * sp * sr)


def to_euler(q):
    """(roll, pitch, yaw) in radians of R(q) = Rz(yaw) Ry(pitch) Rx(roll).

    roll and yaw are wrapped to (-pi, pi]; pitch is in [-pi/2, pi/2]. At pitch = +-90 deg (gimbal lock) roll and yaw
    are not separable: the returned pair is one valid decomposition."""
    w, x, y, z = q
    r20 = 2.0 * (x * z - w * y)
    r21 = 2.0 * (y * z + w * x)
    r22 = 1.0 - 2.0 * (x * x + y * y)
    r10 = 2.0 * (x * y + w * z)
    r00 = 1.0 - 2.0 * (y * y + z * z)
    pitch = math.asin(max(-1.0, min(1.0, -r20)))
    roll = math.atan2(r21, r22)
    yaw = math.atan2(r10, r00)
    return wrap_angle(roll), pitch, wrap_angle(yaw)


def wrap_angle(a):
    """Angle wrapped to (-pi, pi]."""
    a = math.fmod(a + math.pi, 2.0 * math.pi)
    if a <= 0.0:
        a += 2.0 * math.pi
    return a - math.pi


class AngleUnwrapper:
    """Continuous angle from a wrapped sequence: adds the wrapped difference of consecutive values.

    Correct as long as the true change between two calls is below pi (at 100 Hz: below 18000 deg/s)."""

    __slots__ = ("last", "value")

    def __init__(self):
        self.last = None
        self.value = None

    def update(self, wrapped):
        if self.last is None:
            self.value = wrapped
        else:
            self.value += wrap_angle(wrapped - self.last)
        self.last = wrapped
        return self.value


# --- small 3-vector helpers -----------------------------------------------------------------------------------------

def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def mat_vec(m, v):
    return (m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
            m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
            m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2])


def vnorm(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
