"""Deterministic synthetic IMU motion with known ground truth, for testing navigation algorithms (pure Python).

Independence from the navigator under test (algorithms/baseline_ins): this module shares no code with it. Truth
attitude is built from closed-form rotation matrices (Euler angles, axis-angle products), body angular rates come
from the analytic Euler-rate kinematics (or closed-form coning rates), positions are closed-form or obtained by
5-point Gauss-Legendre quadrature of an analytic velocity, and specific force is f_B = R^T (a_N - g_N) with
g_N = (0, 0, -g). Ground truth is returned separately and never passed to an estimator.

Smooth transitions use the raised-cosine ramp h(u) = u - sin(2 pi u) / (2 pi), u in [0, 1]: h(0) = 0, h(1) = 1,
h'(0) = h'(1) = 0 and h''(0) = h''(1) = 0, so rates and accelerations are continuous.
"""
import math
import random

G = 9.80665
TWO_PI = 2.0 * math.pi

# 5-point Gauss-Legendre nodes and weights on [-1, 1]
_GL_X = (0.0, -0.5384693101056831, 0.5384693101056831, -0.9061798459386640, 0.9061798459386640)
_GL_W = (0.5688888888888889, 0.4786286704993665, 0.4786286704993665, 0.2369268850561891, 0.2369268850561891)


# --- small matrix helpers (independent of the navigator) --------------------------------------------------------------

def _mm(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def _mt(a):
    return tuple(tuple(a[j][i] for j in range(3)) for i in range(3))


def _mv(a, v):
    return tuple(a[i][0] * v[0] + a[i][1] * v[1] + a[i][2] * v[2] for i in range(3))


def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return ((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c))


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return ((c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c))


def rot_z(a):
    c, s = math.cos(a), math.sin(a)
    return ((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0))


def euler_matrix(roll, pitch, yaw):
    """R_nav_body = Rz(yaw) Ry(pitch) Rx(roll)."""
    return _mm(rot_z(yaw), _mm(rot_y(pitch), rot_x(roll)))


def rotation_error_angle(r_true, r_est):
    """Angle (rad) of R_true^T R_est, stable near 0 (atan2 of the skew part and the trace)."""
    m = _mm(_mt(r_true), r_est)
    sx, sy, sz = m[2][1] - m[1][2], m[0][2] - m[2][0], m[1][0] - m[0][1]
    return math.atan2(0.5 * math.sqrt(sx * sx + sy * sy + sz * sz), 0.5 * (m[0][0] + m[1][1] + m[2][2] - 1.0))


def matrix_from_quaternion_wxyz(q):
    """Independent conversion of an estimator's (w, x, y, z) output to a matrix, for comparisons only."""
    w, x, y, z = q
    n = math.sqrt(w * w + x * x + y * y + z * z)
    w, x, y, z = w / n, x / n, y / n, z / n
    return ((1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)),
            (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)),
            (2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)))


# --- scalar profiles -----------------------------------------------------------------------------------------------

def ramp(u):
    if u <= 0.0:
        return 0.0
    if u >= 1.0:
        return 1.0
    return u - math.sin(TWO_PI * u) / TWO_PI


def ramp_d(u):
    return 0.0 if u <= 0.0 or u >= 1.0 else 1.0 - math.cos(TWO_PI * u)


def ramp_dd(u):
    return 0.0 if u <= 0.0 or u >= 1.0 else TWO_PI * math.sin(TWO_PI * u)


class Scalar:
    """s(t) = v0 + rate0 t + acc0 t^2 / 2 + sum_i delta_i h((t - t_i) / T_i), with exact first and second derivatives.

    A ramp on a POSITION gives a velocity bump: acceleration followed by deceleration, net displacement delta_i.
    A ramp on an ANGLE gives a smooth turn by delta_i. A ramp on a SPEED gives a smooth speed change."""

    def __init__(self, v0=0.0, rate0=0.0, acc0=0.0, ramps=()):
        self.v0, self.rate0, self.acc0 = float(v0), float(rate0), float(acc0)
        self.ramps = tuple((float(t), float(d), float(x)) for t, d, x in ramps)

    def value(self, t):
        return self.v0 + self.rate0 * t + 0.5 * self.acc0 * t * t + sum(x * ramp((t - t0) / d)
                                                                         for t0, d, x in self.ramps)

    def d1(self, t):
        return self.rate0 + self.acc0 * t + sum(x / d * ramp_d((t - t0) / d) for t0, d, x in self.ramps)

    def d2(self, t):
        return self.acc0 + sum(x / (d * d) * ramp_dd((t - t0) / d) for t0, d, x in self.ramps)


ZERO = Scalar()


class SumScalar:
    """Sum of scalar profiles (each with value, d1, d2)."""

    def __init__(self, *parts):
        self.parts = parts

    def value(self, t):
        return sum(p.value(t) for p in self.parts)

    def d1(self, t):
        return sum(p.d1(t) for p in self.parts)

    def d2(self, t):
        return sum(p.d2(t) for p in self.parts)


def _ramp_integral(u):
    """int_0^u h(s) ds: 0 for u <= 0, u^2/2 + (cos(2 pi u) - 1) / (4 pi^2) on [0, 1], u - 1/2 beyond."""
    if u <= 0.0:
        return 0.0
    if u >= 1.0:
        return u - 0.5
    return 0.5 * u * u + (math.cos(TWO_PI * u) - 1.0) / (TWO_PI * TWO_PI)


class CruiseScalar:
    """Position of a smooth accelerate - cruise - decelerate motion: the velocity rises from 0 to `speed` over
    [t_start, t_start + t_ramp] (raised-cosine ramp), stays constant, and returns to 0 over [t_stop, t_stop + t_ramp].
    Value, velocity and acceleration are exact; the cruise phase has zero acceleration (constant velocity)."""

    def __init__(self, speed, t_start, t_ramp, t_stop):
        if t_stop < t_start + t_ramp:
            raise ValueError("t_stop must not precede the end of the acceleration ramp")
        self.speed, self.t0, self.T, self.t1 = float(speed), float(t_start), float(t_ramp), float(t_stop)

    def value(self, t):
        return self.speed * self.T * (_ramp_integral((t - self.t0) / self.T) - _ramp_integral((t - self.t1) / self.T))

    def d1(self, t):
        return self.speed * (ramp((t - self.t0) / self.T) - ramp((t - self.t1) / self.T))

    def d2(self, t):
        return self.speed / self.T * (ramp_d((t - self.t0) / self.T) - ramp_d((t - self.t1) / self.T))


class SineScalar:
    """Vibration amp * E(t) * sin(2 pi f (t - t_on)) with a smooth envelope E rising over `fade` s after t_on and
    falling over `fade` s after t_off (exact derivatives, no velocity jump)."""

    def __init__(self, amp, freq_hz, t_on, t_off, fade=0.5):
        self.amp, self.w, self.t_on, self.t_off, self.fade = float(amp), TWO_PI * float(freq_hz), t_on, t_off, fade

    def _env(self, t):
        u0, u1 = (t - self.t_on) / self.fade, (t - self.t_off) / self.fade
        e = ramp(u0) - ramp(u1)
        e1 = (ramp_d(u0) - ramp_d(u1)) / self.fade
        e2 = (ramp_dd(u0) - ramp_dd(u1)) / (self.fade * self.fade)
        return e, e1, e2

    def value(self, t):
        e, _, _ = self._env(t)
        return self.amp * e * math.sin(self.w * (t - self.t_on))

    def d1(self, t):
        e, e1, _ = self._env(t)
        a = self.w * (t - self.t_on)
        return self.amp * (e1 * math.sin(a) + e * self.w * math.cos(a))

    def d2(self, t):
        e, e1, e2 = self._env(t)
        a = self.w * (t - self.t_on)
        return self.amp * (e2 * math.sin(a) + 2.0 * e1 * self.w * math.cos(a) - e * self.w * self.w * math.sin(a))


# --- trajectories --------------------------------------------------------------------------------------------------

class EulerTrajectory:
    """Position from three scalar profiles (closed form); attitude from Z-Y-X Euler angle profiles.

    Body rate from the Euler kinematics:
        w_B = (phi' - psi' sin theta,
               theta' cos phi + psi' cos theta sin phi,
               -theta' sin phi + psi' cos theta cos phi)"""

    def __init__(self, duration_s, x=ZERO, y=ZERO, z=ZERO, roll=ZERO, pitch=ZERO, yaw=ZERO, name="euler"):
        self.duration_s = float(duration_s)
        self.pos = (x, y, z)
        self.eul = (roll, pitch, yaw)
        self.name = name

    def position(self, t):
        return tuple(s.value(t) for s in self.pos)

    def velocity(self, t):
        return tuple(s.d1(t) for s in self.pos)

    def accel_nav(self, t):
        return tuple(s.d2(t) for s in self.pos)

    def euler(self, t):
        return tuple(s.value(t) for s in self.eul)

    def attitude(self, t):
        return euler_matrix(*self.euler(t))

    def omega_body(self, t):
        phi, theta, _ = self.euler(t)
        dphi, dtheta, dpsi = (s.d1(t) for s in self.eul)
        sp, cp, st, ct = math.sin(phi), math.cos(phi), math.sin(theta), math.cos(theta)
        return (dphi - dpsi * st, dtheta * cp + dpsi * ct * sp, -dtheta * sp + dpsi * ct * cp)


class PlanarRobotTrajectory:
    """Differential-drive style motion on a level floor: speed s(t) along body x, heading psi(t).

    v_N = s (cos psi, sin psi, 0); a_N = (s' cos psi - s psi' sin psi, s' sin psi + s psi' cos psi, 0);
    f_B = (s', s psi', g); w_B = (0, 0, psi'). Position by Gauss-Legendre quadrature of v_N (no closed form)."""

    def __init__(self, duration_s, speed, heading, name="planar"):
        self.duration_s = float(duration_s)
        self.speed, self.heading = speed, heading
        self.name = name

    def velocity(self, t):
        s, psi = self.speed.value(t), self.heading.value(t)
        return (s * math.cos(psi), s * math.sin(psi), 0.0)

    def accel_nav(self, t):
        s, ds = self.speed.value(t), self.speed.d1(t)
        psi, dpsi = self.heading.value(t), self.heading.d1(t)
        c, si = math.cos(psi), math.sin(psi)
        return (ds * c - s * dpsi * si, ds * si + s * dpsi * c, 0.0)

    def euler(self, t):
        return (0.0, 0.0, self.heading.value(t))

    def attitude(self, t):
        return rot_z(self.heading.value(t))

    def omega_body(self, t):
        return (0.0, 0.0, self.heading.d1(t))

    def position_increment(self, t0, t1, pieces=2):
        """int_t0^t1 v_N dt by composite 5-point Gauss-Legendre (local error far below 1e-12 m for these inputs)."""
        out = [0.0, 0.0, 0.0]
        h = (t1 - t0) / pieces
        for k in range(pieces):
            a = t0 + k * h
            mid, half = a + 0.5 * h, 0.5 * h
            for x, w in zip(_GL_X, _GL_W):
                v = self.velocity(mid + half * x)
                for i in range(3):
                    out[i] += w * half * v[i]
        return tuple(out)


class ConingTrajectory:
    """Classical coning motion at a fixed position: R(t) = Rz(W t) Rx(beta) Rz(-W t).

    The body z axis describes a cone of half-angle beta about the vertical. Closed-form body rate:
        w_B = W (-sin(beta) sin(W t), sin(beta) cos(W t), cos(beta) - 1).
    The attitude is periodic (R = Rx(beta) at t = k 2 pi / W), while a naive integration accumulates a drift about z."""

    def __init__(self, duration_s, beta_rad, omega_rad_s, name="coning"):
        self.duration_s = float(duration_s)
        self.beta, self.W = float(beta_rad), float(omega_rad_s)
        self.name = name

    def position(self, t):
        return (0.0, 0.0, 0.0)

    def velocity(self, t):
        return (0.0, 0.0, 0.0)

    def accel_nav(self, t):
        return (0.0, 0.0, 0.0)

    def attitude(self, t):
        a = self.W * t
        return _mm(rot_z(a), _mm(rot_x(self.beta), rot_z(-a)))

    def euler(self, t):
        r = self.attitude(t)
        return (math.atan2(r[2][1], r[2][2]), math.asin(max(-1.0, min(1.0, -r[2][0]))), math.atan2(r[1][0], r[0][0]))

    def omega_body(self, t):
        a, b, w = self.W * t, self.beta, self.W
        return (-w * math.sin(b) * math.sin(a), w * math.sin(b) * math.cos(a), w * (math.cos(b) - 1.0))


# --- sampling ------------------------------------------------------------------------------------------------------

class SyntheticRun:
    """Sampled measurements and truth. Index k = sample k; motion time tau = t - prefix_s (navigation starts at 0)."""

    def __init__(self, name, period_ns, prefix_s):
        self.name = name
        self.period_ns = int(period_ns)
        self.prefix_s = prefix_s
        self.t_ns, self.tau = [], []
        self.f_body, self.w_body = [], []
        self.truth_p, self.truth_v, self.truth_R, self.truth_euler = [], [], [], []
        self.truth_w, self.truth_a = [], []  # true body rate and navigation acceleration (before any error)
        self.gyro_bias, self.accel_bias = [], []   # injected body-frame biases per sample (truth, for evaluation)
        self.events = []                     # (sample index, description) of injected faults
        self.t_ns_override = {}              # sample index -> timestamp to emit (timestamp faults)
        self.dropped = set()                 # sample indices removed from the stream (gaps)
        self.duplicates = set()              # sample indices emitted twice

    @property
    def nav_start_index(self):
        return int(round(self.prefix_s * 1e9 / self.period_ns))

    def truth_at_tau(self, tau):
        k = self.nav_start_index + int(round(tau * 1e9 / self.period_ns))
        return self.truth_p[k], self.truth_v[k], self.truth_R[k]


def sample(traj, rate_hz=100.0, prefix_s=0.0, duration_s=None, gravity=G):
    """Sample a trajectory. prefix_s: time before the motion (tau < 0) during which the IMU measures zero rate and
    zero acceleration at the initial attitude: the stationary startup window. The motion starts at tau = 0, the
    first navigation epoch, so the prefix is never integrated by a navigator that starts there."""
    period_ns = int(round(1e9 / rate_hz))
    run = SyntheticRun(traj.name, period_ns, prefix_s)
    duration = traj.duration_s if duration_s is None else duration_s
    n_pre = int(round(prefix_s * 1e9 / period_ns))
    n_mov = int(round(duration * 1e9 / period_ns)) + 1
    planar = isinstance(traj, PlanarRobotTrajectory)
    p_cum = (0.0, 0.0, 0.0)
    for k in range(n_pre + n_mov):
        tau = (k - n_pre) * period_ns / 1e9
        tt = max(tau, 0.0)
        R = traj.attitude(tt)
        if tau < 0.0:
            a_n, w_b, v_n = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), traj.velocity(0.0)
            p = (0.0, 0.0, 0.0) if planar else traj.position(0.0)
        else:
            a_n, w_b, v_n = traj.accel_nav(tau), traj.omega_body(tau), traj.velocity(tau)
            if planar:
                if tau > 0.0:
                    inc = traj.position_increment(tau - period_ns / 1e9, tau)
                    p_cum = (p_cum[0] + inc[0], p_cum[1] + inc[1], p_cum[2] + inc[2])
                p = p_cum
            else:
                p = traj.position(tau)
        f_b = _mv(_mt(R), (a_n[0], a_n[1], a_n[2] + gravity))
        run.t_ns.append(k * period_ns)
        run.tau.append(tau)
        run.f_body.append(f_b)
        run.w_body.append(w_b)
        run.truth_p.append(p)
        run.truth_v.append(v_n)
        run.truth_R.append(R)
        run.truth_euler.append(traj.euler(tt))
        run.truth_w.append(tuple(w_b))
        run.truth_a.append(tuple(a_n))
        run.gyro_bias.append((0.0, 0.0, 0.0))
        run.accel_bias.append((0.0, 0.0, 0.0))
    return run


# --- measurement errors and stream faults (applied to a SyntheticRun in place) -----------------------------------------

def add_bias(run, accel=(0.0, 0.0, 0.0), gyro=(0.0, 0.0, 0.0), from_tau=None):
    """Constant body-frame biases, from motion time from_tau on (None: every sample, startup window included)."""
    for k, tau in enumerate(run.tau):
        if from_tau is None or tau >= from_tau:
            run.f_body[k] = tuple(f + b for f, b in zip(run.f_body[k], accel))
            run.w_body[k] = tuple(w + b for w, b in zip(run.w_body[k], gyro))
            if run.gyro_bias:
                run.gyro_bias[k] = tuple(x + b for x, b in zip(run.gyro_bias[k], gyro))
                run.accel_bias[k] = tuple(x + b for x, b in zip(run.accel_bias[k], accel))
    run.events.append((None, f"bias accel={accel} gyro={gyro} from_tau={from_tau}"))


def add_bias_profile(run, gyro=None, accel=None, from_tau=0.0, label="bias profile"):
    """Time-varying body-frame biases gyro(tau), accel(tau) (callables returning 3 values) from from_tau on."""
    for k, tau in enumerate(run.tau):
        if tau < from_tau:
            continue
        bg = gyro(tau) if gyro else (0.0, 0.0, 0.0)
        ba = accel(tau) if accel else (0.0, 0.0, 0.0)
        run.w_body[k] = tuple(w + b for w, b in zip(run.w_body[k], bg))
        run.f_body[k] = tuple(f + b for f, b in zip(run.f_body[k], ba))
        run.gyro_bias[k] = tuple(x + b for x, b in zip(run.gyro_bias[k], bg))
        run.accel_bias[k] = tuple(x + b for x, b in zip(run.accel_bias[k], ba))
    run.events.append((None, label))


def add_bias_random_walk(run, gyro_K, accel_K, seed=1, from_tau=0.0):
    """Bias random walks (K per axis: sigma of the increment K sqrt(dt)) starting at zero at from_tau."""
    rng = random.Random(seed)
    dt = run.period_ns / 1e9
    bg, ba = [0.0] * 3, [0.0] * 3
    for k, tau in enumerate(run.tau):
        if tau < from_tau:
            continue
        for i in range(3):
            bg[i] += rng.gauss(0.0, gyro_K[i] * math.sqrt(dt))
            ba[i] += rng.gauss(0.0, accel_K[i] * math.sqrt(dt))
        run.w_body[k] = tuple(w + b for w, b in zip(run.w_body[k], bg))
        run.f_body[k] = tuple(f + b for f, b in zip(run.f_body[k], ba))
        run.gyro_bias[k] = tuple(x + b for x, b in zip(run.gyro_bias[k], bg))
        run.accel_bias[k] = tuple(x + b for x, b in zip(run.accel_bias[k], ba))
    run.events.append((None, f"bias random walk K_g={gyro_K} K_a={accel_K} seed={seed}"))


def stationary_labels(run, reference=None, tol=1e-12):
    """Ground-truth stationarity per sample: True when the true velocity, navigation acceleration and body rate are
    all zero (|x| <= tol). `reference` (a SyntheticRun of the motion WITHOUT superimposed vibration) labels a
    vibrating platform by its mean motion. Evaluation only: never passed to an estimator."""
    ref = reference or run
    out = []
    for v, a, w in zip(ref.truth_v, ref.truth_a, ref.truth_w):
        out.append(max(abs(x) for x in (*v, *a, *w)) <= tol)
    return out


def add_white_noise(run, accel_sigma, gyro_sigma, seed=1):
    """Independent Gaussian noise per sample and axis (sigma per sample, m/s^2 and rad/s; three values each)."""
    rng = random.Random(seed)
    for k in range(len(run.t_ns)):
        run.f_body[k] = tuple(f + rng.gauss(0.0, s) for f, s in zip(run.f_body[k], accel_sigma))
        run.w_body[k] = tuple(w + rng.gauss(0.0, s) for w, s in zip(run.w_body[k], gyro_sigma))
    run.events.append((None, f"white noise seed={seed}"))


def drop(run, indices):
    run.dropped.update(indices)
    run.events.append((min(indices), f"dropped {len(indices)} samples"))


def saturate_accel(run, index, axis=0, full_scale=2.0 * G):
    f = list(run.f_body[index])
    f[axis] = full_scale
    run.f_body[index] = tuple(f)
    run.events.append((index, f"accel axis {axis} at full scale"))


def saturate_gyro(run, index, axis=2, full_scale=math.radians(250.0)):
    w = list(run.w_body[index])
    w[axis] = full_scale
    run.w_body[index] = tuple(w)
    run.events.append((index, f"gyro axis {axis} at full scale"))


def make_non_finite(run, index):
    run.f_body[index] = (float("nan"), run.f_body[index][1], run.f_body[index][2])
    run.events.append((index, "non-finite accel x"))


def duplicate(run, index):
    run.duplicates.add(index)
    run.events.append((index, "emitted twice"))


def set_timestamp(run, index, t_ns):
    run.t_ns_override[index] = int(t_ns)
    run.events.append((index, f"timestamp {t_ns}"))


# --- conversion to the calibration module's raw sample type ---------------------------------------------------------

def raw_stream(run, profile, gyro_offset_rad_s=(0.0, 0.0, 0.0)):
    """calibration.RawImuSample list whose calibration by `profile` returns the synthetic measurements.

    The profile's own correction is inverted (raw = scale * value + bias), so the calibrated stream equals the
    synthetic one to rounding. gyro_offset_rad_s is a constant raw gyro offset that the startup window must remove
    (profiles B/C). Faults (dropped, duplicated, re-timed samples) are applied here."""
    from calibration.interface import RawImuSample
    ba, sa = profile.effective_accel_bias, profile.effective_accel_scale
    sg = profile.effective_gyro_scale
    out = []
    sid = 0
    for k in range(len(run.t_ns)):
        if k in run.dropped:
            sid += 1
            continue
        f, w = run.f_body[k], run.w_body[k]
        a_raw = tuple(sa[i] * f[i] + ba[i] for i in range(3))
        w_raw = tuple(sg[i] * w[i] + gyro_offset_rad_s[i] for i in range(3))
        t = run.t_ns_override.get(k, run.t_ns[k])
        sample = RawImuSample(sample_id=sid, t_sensor_ns=t, accel_m_s2=a_raw, gyro_rad_s=w_raw, temperature_c=28.0,
                              t_host_ns=10_000_000_000 + (k // 2) * 2 * run.period_ns)
        out.append(sample)
        if k in run.duplicates:
            out.append(sample)
        sid += 1
    return out


# --- comparison ----------------------------------------------------------------------------------------------------

def compare(run, outputs, quaternion_attr="q"):
    """Errors of integrated navigation outputs against the truth at the same sample times.

    Returns max/final position error (m), velocity error (m/s) and attitude error (deg), over all integrated epochs."""
    start = run.nav_start_index
    p0 = run.truth_p[start]
    worst = {"position_m": 0.0, "velocity_m_s": 0.0, "attitude_deg": 0.0}
    final = None
    used = 0
    for out in outputs:
        if out.step not in ("initial", "propagated", "propagated_gap"):
            continue
        k = int(round(out.t_sensor_ns / run.period_ns))
        tp, tv, tR = run.truth_p[k], run.truth_v[k], run.truth_R[k]
        ep = math.sqrt(sum((out.p[i] - (tp[i] - p0[i])) ** 2 for i in range(3)))
        ev = math.sqrt(sum((out.v[i] - tv[i]) ** 2 for i in range(3)))
        ea = math.degrees(rotation_error_angle(tR, matrix_from_quaternion_wxyz(getattr(out, quaternion_attr))))
        final = {"position_m": ep, "velocity_m_s": ev, "attitude_deg": ea, "tau_s": out.elapsed_s}
        worst = {"position_m": max(worst["position_m"], ep), "velocity_m_s": max(worst["velocity_m_s"], ev),
                 "attitude_deg": max(worst["attitude_deg"], ea)}
        used += 1
    return {"max": worst, "final": final, "epochs": used}
