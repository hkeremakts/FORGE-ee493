"""Strapdown mechanization in a local level navigation frame (standard library only; the Raspberry Pi runtime).

Model (N: local level, z up; B: body; g_N = (0, 0, -g)):

    q_dot = 1/2 q (x) (0, w_B)                 attitude, q = q_nav_body
    v_dot = R(q) f_B + g_N                     f_B = specific force measured by the accelerometer
    p_dot = v

Earth rotation, transport rate and Coriolis terms are neglected (local frame, slow robot, about 5 m radius; the
Earth rate of 0.0042 deg/s is below the residual gyro bias after the startup estimate).

Discretization between two consecutive used samples k-1 and k, dt = t[k] - t[k-1] (sensor time base):

    theta = (w[k-1] + w[k]) / 2 * dt                                    midpoint (trapezoidal mean) body rate
          [+ (w[k-1] x w[k]) * dt^2 / 12]                               optional two-sample coning term
    q[k]  = normalize(q[k-1] (x) exp(theta))                            exact exponential map
    a[k]  = R(q[k]) f[k] + g_N                                          gravity compensation, once per sample
    v[k]  = v[k-1] + (a[k-1] + a[k]) / 2 * dt                           trapezoidal
    p[k]  = p[k-1] + (v[k-1] + v[k]) / 2 * dt                           trapezoidal

Exactness: for a constant body rate the attitude update is exact. For a constant navigation-frame acceleration the
velocity and position updates are exact. Otherwise the local errors are O(dt^3) per step (global O(dt^2)); the
coning term removes the leading attitude error of a linearly varying rate (non-commutativity).
"""
import math

from algorithms.baseline_ins import quaternion as quat


def rotation_increment(w_prev, w_cur, dt, coning=False):
    """Body-frame rotation vector (rad) over one interval from the rates at its two ends (rad/s)."""
    h = 0.5 * dt
    theta = ((w_prev[0] + w_cur[0]) * h, (w_prev[1] + w_cur[1]) * h, (w_prev[2] + w_cur[2]) * h)
    if coning:
        c = quat.cross(w_prev, w_cur)
        k = dt * dt / 12.0
        theta = (theta[0] + c[0] * k, theta[1] + c[1] * k, theta[2] + c[2] * k)
    return theta


def attitude_update(q, theta):
    """q (x) exp(theta), normalized."""
    return quat.normalize(quat.multiply(q, quat.exp_rotation_vector(theta)))


def specific_force_nav(q, f_body):
    """R(q) f_B: specific force expressed in the navigation frame."""
    return quat.rotate(q, f_body)


def gravity_compensate(f_nav, gravity):
    """a_N = R(q) f_B + g_N with g_N = (0, 0, -g). Applied exactly once per sample."""
    return (f_nav[0], f_nav[1], f_nav[2] - gravity)


class Mechanization:
    """One propagation step; holds only constants (gravity, attitude scheme)."""

    def __init__(self, gravity_m_s2, coning=False):
        if not gravity_m_s2 > 0 or not math.isfinite(gravity_m_s2):
            raise ValueError("gravity must be positive and finite")
        self.gravity = float(gravity_m_s2)
        self.coning = bool(coning)

    def initial_acceleration(self, q, f_body):
        """(f_N, a_N) at an epoch where the attitude is known (start of navigation)."""
        f_nav = specific_force_nav(q, f_body)
        return f_nav, gravity_compensate(f_nav, self.gravity)

    def propagate(self, p, v, q, a_prev, w_prev, w_cur, f_cur, dt):
        """Advance (p, v, q) by dt. a_prev is the gravity-compensated acceleration of the previous epoch.

        Returns (p, v, q, f_nav, a_nav) of the new epoch."""
        theta = rotation_increment(w_prev, w_cur, dt, self.coning)
        q_new = attitude_update(q, theta)
        f_nav = specific_force_nav(q_new, f_cur)
        a_new = gravity_compensate(f_nav, self.gravity)
        h = 0.5 * dt
        v_new = (v[0] + (a_prev[0] + a_new[0]) * h,
                 v[1] + (a_prev[1] + a_new[1]) * h,
                 v[2] + (a_prev[2] + a_new[2]) * h)
        p_new = (p[0] + (v[0] + v_new[0]) * h,
                 p[1] + (v[1] + v_new[1]) * h,
                 p[2] + (v[2] + v_new[2]) * h)
        return p_new, v_new, q_new, f_nav, a_new
