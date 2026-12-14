"""2D linear Kalman filter, state [x, y, vx, vy] in the arena frame (metres, m/s). Standard library only.

predict(dt, ax, ay): constant-acceleration step with the IMU horizontal acceleration as input; its noise
                     (accel_sigma) is the process noise. ax = ay = 0 gives a constant-velocity model.
update_position(x, y, sigma): UWB position, with a chi-square gate; returns (accepted, nis).
update_velocity_zero(sigma): ZUPT pseudo-measurement when the IMU says the robot is standing still.
"""
import math


def zeros(n, m):
    return [[0.0] * m for _ in range(n)]


def matmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(len(b))) for j in range(len(b[0]))] for i in range(len(a))]


def transpose(a):
    return [list(row) for row in zip(*a)]


def add(a, b):
    return [[x + y for x, y in zip(ra, rb)] for ra, rb in zip(a, b)]


def inv2(m):
    det = m[0][0] * m[1][1] - m[0][1] * m[1][0]
    if abs(det) < 1e-18:
        raise ZeroDivisionError('singular 2x2 matrix')
    return [[m[1][1] / det, -m[0][1] / det], [-m[1][0] / det, m[0][0] / det]]


def symmetrise(p):
    n = len(p)
    for i in range(n):
        for j in range(i + 1, n):
            v = 0.5 * (p[i][j] + p[j][i])
            p[i][j] = p[j][i] = v
    return p


class Kf2d:
    def __init__(self, accel_sigma=0.6):
        self.accel_sigma = accel_sigma
        self.s = [0.0, 0.0, 0.0, 0.0]
        self.P = zeros(4, 4)
        self.initialised = False

    def init(self, x, y, pos_sigma, vx=0.0, vy=0.0, vel_sigma=0.5):
        self.s = [float(x), float(y), float(vx), float(vy)]
        self.P = zeros(4, 4)
        self.P[0][0] = self.P[1][1] = pos_sigma ** 2
        self.P[2][2] = self.P[3][3] = vel_sigma ** 2
        self.initialised = True

    def predict(self, dt, ax=0.0, ay=0.0, accel_sigma=None):
        if not self.initialised or dt <= 0:
            return
        q = (self.accel_sigma if accel_sigma is None else accel_sigma) ** 2
        x, y, vx, vy = self.s
        self.s = [x + vx * dt + 0.5 * ax * dt * dt, y + vy * dt + 0.5 * ay * dt * dt, vx + ax * dt, vy + ay * dt]
        F = [[1, 0, dt, 0], [0, 1, 0, dt], [0, 0, 1, 0], [0, 0, 0, 1]]
        P = matmul(matmul(F, self.P), transpose(F))
        a, b, c = dt ** 4 / 4 * q, dt ** 3 / 2 * q, dt * dt * q
        Q = [[a, 0, b, 0], [0, a, 0, b], [b, 0, c, 0], [0, b, 0, c]]
        self.P = symmetrise(add(P, Q))

    def _update(self, H, z, R, gate=None):
        """Generic 2-row update. Returns (accepted, nis)."""
        Hx = [sum(H[i][k] * self.s[k] for k in range(4)) for i in range(2)]
        r = [z[0] - Hx[0], z[1] - Hx[1]]
        S = add(matmul(matmul(H, self.P), transpose(H)), R)
        Si = inv2(S)
        nis = r[0] * (Si[0][0] * r[0] + Si[0][1] * r[1]) + r[1] * (Si[1][0] * r[0] + Si[1][1] * r[1])
        if gate is not None and nis > gate:
            return False, nis
        K = matmul(matmul(self.P, transpose(H)), Si)
        self.s = [self.s[i] + K[i][0] * r[0] + K[i][1] * r[1] for i in range(4)]
        KH = matmul(K, H)
        I_KH = [[(1.0 if i == j else 0.0) - KH[i][j] for j in range(4)] for i in range(4)]
        # Joseph form keeps P positive definite
        P = matmul(matmul(I_KH, self.P), transpose(I_KH))
        P = add(P, matmul(matmul(K, R), transpose(K)))
        self.P = symmetrise(P)
        return True, nis

    def update_position(self, x, y, sigma, gate=None):
        H = [[1, 0, 0, 0], [0, 1, 0, 0]]
        return self._update(H, (x, y), [[sigma ** 2, 0], [0, sigma ** 2]], gate)

    def update_velocity_zero(self, sigma, gate=None):
        H = [[0, 0, 1, 0], [0, 0, 0, 1]]
        return self._update(H, (0.0, 0.0), [[sigma ** 2, 0], [0, sigma ** 2]], gate)

    def scale_velocity(self, k):
        """Velocity decay while coasting without UWB (state only; the uncertainty is not reduced)."""
        self.s[2] *= k
        self.s[3] *= k

    def clamp_speed(self, vmax):
        speed = math.hypot(self.s[2], self.s[3])
        if speed > vmax:
            self.s[2] *= vmax / speed
            self.s[3] *= vmax / speed

    @property
    def pos_sigma(self):
        return math.sqrt(max(0.0, 0.5 * (self.P[0][0] + self.P[1][1])))

    @property
    def vel_sigma(self):
        return math.sqrt(max(0.0, 0.5 * (self.P[2][2] + self.P[3][3])))
