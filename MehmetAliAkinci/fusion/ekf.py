"""Planar loosely coupled EKF: IMU-driven prediction, UWB tag-position updates, zero-velocity updates.

State x (units):
    0 px, 1 py   m      position of the robot reference point (the IMU) in the arena frame W
    2 vx, 3 vy   m/s    velocity in W
    4 yaw        rad    heading of body +x from W +x, counter-clockwise; continuous (not wrapped)
    5 bg         rad/s  residual bias of the vertical rate after the start calibration

Prediction (input u = horizontal specific force f = (fx, fy) in the level heading frame, m/s^2, gravity
already removed by levelling; and the vertical rate w, rad/s):
    a = R(yaw) f
    p += v dt + a dt^2 / 2,  v += a dt,  yaw += (w - bg) dt,  bg constant (random walk)
Process noise (continuous white-noise densities, all "initial assumptions", see FusionParams):
    acceleration q_a [m/s^2/sqrt(Hz)] on p, v (white-noise acceleration model; it does NOT consistently
    model persistent accelerometer bias or levelling error, which are not states). Covariance is
    conditional on those inputs, not total navigation uncertainty. Rate q_w on yaw; bias walk q_b on bg.
Measurements:
    UWB tag position z = p + R(yaw) l (l: tag offset in the body frame, m), R_uwb = sigma^2 I.
    Zero velocity v = 0 (ZUPT), zero rate w - bg = 0 (bias update while still), optional yaw.
Updates use the Joseph form and keep P symmetric. Pure Python: 6x6 lists, no numpy.
"""
import math

PX, PY, VX, VY, YAW, BG = range(6)
N = 6
CHI2_2DOF = {0.99: 9.21, 0.999: 13.82}


def zeros(rows, cols):
    return [[0.0] * cols for _ in range(rows)]


def identity(n):
    m = zeros(n, n)
    for i in range(n):
        m[i][i] = 1.0
    return m


def matmul(a, b):
    bt = list(zip(*b))
    return [[sum(x * y for x, y in zip(row, col)) for col in bt] for row in a]


def transpose(a):
    return [list(col) for col in zip(*a)]


def symmetrize(p):
    n = len(p)
    for i in range(n):
        for j in range(i + 1, n):
            v = 0.5 * (p[i][j] + p[j][i])
            p[i][j] = p[j][i] = v
    return p


def wrap_pi(angle):
    wrapped = math.fmod(angle + math.pi, 2 * math.pi)
    if wrapped <= 0:
        wrapped += 2 * math.pi
    return wrapped - math.pi


class FilterError(ArithmeticError):
    """The covariance lost positive variance or became non-finite."""


class PlanarEkf:
    def __init__(self, x0, p0_diag, accel_noise, gyro_noise, bias_walk):
        self.x = [float(v) for v in x0]
        self.P = zeros(N, N)
        for i, value in enumerate(p0_diag):
            self.P[i][i] = float(value)
        self.q_a, self.q_w, self.q_b = accel_noise ** 2, gyro_noise ** 2, bias_walk ** 2
        self.check()

    # ---- prediction
    def predict(self, dt, f, w, unknown_accel=0.0):
        """dt s > 0; f = (fx, fy) m/s^2 in the heading frame; w rad/s vertical rate (bias not removed).
        unknown_accel: m/s^2, 1 sigma of an extra acceleration over this step that f does not hold (a clipped
        accelerometer); the velocity uncertainty grows by unknown_accel * dt, as in coast()."""
        if not dt > 0:
            raise ValueError('dt must be positive')
        x = self.x
        c, s = math.cos(x[YAW]), math.sin(x[YAW])
        ax, ay = c * f[0] - s * f[1], s * f[0] + c * f[1]
        x[PX] += x[VX] * dt + 0.5 * ax * dt * dt
        x[PY] += x[VY] * dt + 0.5 * ay * dt * dt
        x[VX] += ax * dt
        x[VY] += ay * dt
        x[YAW] += (w - x[BG]) * dt
        F = identity(N)
        F[PX][VX] = F[PY][VY] = dt
        F[PX][YAW], F[PY][YAW] = -0.5 * ay * dt * dt, 0.5 * ax * dt * dt   # d(R f)/dyaw = (-ay, ax)
        F[VX][YAW], F[VY][YAW] = -ay * dt, ax * dt
        F[YAW][BG] = -dt
        self.P = matmul(matmul(F, self.P), transpose(F))
        self._add_process_noise(dt, self.q_a + (unknown_accel ** 2) * dt)
        symmetrize(self.P)
        self.check()

    def coast(self, dt, accel_sigma):
        """IMU gap: constant velocity, no accelerometer, extra velocity uncertainty accel_sigma * dt."""
        if not dt > 0:
            raise ValueError('dt must be positive')
        x = self.x
        x[PX] += x[VX] * dt
        x[PY] += x[VY] * dt
        x[YAW] -= x[BG] * dt
        F = identity(N)
        F[PX][VX] = F[PY][VY] = dt
        F[YAW][BG] = -dt
        self.P = matmul(matmul(F, self.P), transpose(F))
        self._add_process_noise(dt, self.q_a + (accel_sigma ** 2) * dt)
        symmetrize(self.P)
        self.check()

    def _add_process_noise(self, dt, q_a):
        P = self.P
        for p, v in ((PX, VX), (PY, VY)):
            P[p][p] += q_a * dt ** 3 / 3
            P[p][v] += q_a * dt ** 2 / 2
            P[v][p] += q_a * dt ** 2 / 2
            P[v][v] += q_a * dt
        P[YAW][YAW] += self.q_w * dt
        P[BG][BG] += self.q_b * dt

    # ---- updates
    def _update(self, H, innovation, r_diag, gate=None):
        """Generic EKF update with diagonal measurement variances r_diag. Returns (accepted, NIS).
        The state is left unchanged when NIS > gate."""
        P = self.P
        PHt = matmul(P, transpose(H))
        S = matmul(H, PHt)
        m = len(H)
        for i in range(m):
            S[i][i] += r_diag[i]
        Sinv = _inverse(S)
        nis = sum(innovation[i] * Sinv[i][j] * innovation[j] for i in range(m) for j in range(m))
        self.last_update = {'innovation': list(innovation), 'innovation_covariance': S, 'nis': nis}
        if gate is not None and nis > gate:
            return False, nis
        K = matmul(PHt, Sinv)
        self.last_update = {'innovation': list(innovation), 'innovation_covariance': S,
                            'gain': K, 'nis': nis}
        for i in range(N):
            self.x[i] += sum(K[i][j] * innovation[j] for j in range(m))
        IKH = identity(N)
        KH = matmul(K, H)
        for i in range(N):
            for j in range(N):
                IKH[i][j] -= KH[i][j]
        Rm = [[r_diag[i] if i == j else 0.0 for j in range(m)] for i in range(m)]
        self.P = matmul(matmul(IKH, P), transpose(IKH))
        KRKt = matmul(matmul(K, Rm), transpose(K))
        for i in range(N):
            for j in range(N):
                self.P[i][j] += KRKt[i][j]
        symmetrize(self.P)
        self.check()
        return True, nis

    def tag_prediction(self, offset):
        c, s = math.cos(self.x[YAW]), math.sin(self.x[YAW])
        lx, ly = offset
        return self.x[PX] + c * lx - s * ly, self.x[PY] + s * lx + c * ly

    def update_position(self, z, sigma, offset=(0.0, 0.0), gate=None):
        """UWB tag position z = (x, y) m with standard deviation sigma m per axis.
        Returns (accepted, NIS, innovation (dx, dy))."""
        c, s = math.cos(self.x[YAW]), math.sin(self.x[YAW])
        lx, ly = offset
        hx, hy = self.tag_prediction(offset)
        innovation = [z[0] - hx, z[1] - hy]
        H = zeros(2, N)
        H[0][PX] = H[1][PY] = 1.0
        H[0][YAW] = -s * lx - c * ly
        H[1][YAW] = c * lx - s * ly
        accepted, nis = self._update(H, innovation, [sigma ** 2, sigma ** 2], gate)
        return accepted, nis, innovation

    def update_zero_velocity(self, sigma, gate=None):
        H = zeros(2, N)
        H[0][VX] = H[1][VY] = 1.0
        accepted, _ = self._update(H, [-self.x[VX], -self.x[VY]], [sigma ** 2, sigma ** 2], gate)
        self.last_zero_velocity_update = dict(self.last_update, accepted=accepted)
        return accepted

    def update_rate_bias(self, w, sigma):
        """While still: the true vertical rate is 0, so the measured rate w observes the bias."""
        H = zeros(1, N)
        H[0][BG] = 1.0
        return self._update(H, [w - self.x[BG]], [sigma ** 2])[0]

    def update_yaw(self, yaw, sigma, gate=None):
        """A heading measurement in rad; the innovation is wrapped to (-pi, pi]."""
        H = zeros(1, N)
        H[0][YAW] = 1.0
        innovation = wrap_pi(yaw - self.x[YAW])
        accepted, nis = self._update(H, [innovation], [sigma ** 2], gate)
        return accepted, nis, innovation

    def reset_position(self, x, y, sigma):
        """Re-initialise position (and zero velocity) after repeated rejections; cross terms cleared."""
        self.x[PX], self.x[PY], self.x[VX], self.x[VY] = x, y, 0.0, 0.0
        for i in (PX, PY, VX, VY):
            for j in range(N):
                self.P[i][j] = self.P[j][i] = 0.0
        self.P[PX][PX] = self.P[PY][PY] = sigma ** 2
        self.P[VX][VX] = self.P[VY][VY] = 0.25
        self.check()

    # ---- checks
    def check(self):
        for i in range(N):
            if not math.isfinite(self.x[i]):
                raise FilterError(f'state {i} is not finite')
            if not (math.isfinite(self.P[i][i]) and self.P[i][i] > 0):
                raise FilterError(f'variance {i} is {self.P[i][i]!r}')

    def std(self, i):
        return math.sqrt(self.P[i][i])


def _inverse(S):
    if len(S) == 1:
        if not S[0][0] > 0:
            raise FilterError('innovation variance is not positive')
        return [[1.0 / S[0][0]]]
    (a, b), (c, d) = S
    det = a * d - b * c
    if not det > 0 or not a > 0:
        raise FilterError('innovation covariance is not positive definite')
    return [[d / det, -b / det], [-c / det, a / det]]
