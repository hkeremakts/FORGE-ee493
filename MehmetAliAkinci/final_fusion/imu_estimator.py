"""IMU-only position, written from scratch for final_fusion. Standard library only.

Pipeline per sample (100 Hz, MPU6500 +-2 g, +-250 deg/s):
  raw int16 counts -> Hampel filter (one or two spiky samples replaced by the window median)
  -> SI units -> start-up calibration (robot still: gyro bias, gravity vector g_b and its norm g0,
  noise levels for the still detector) -> still detector -> heading from the gyro rate about the
  measured 'up' axis (ZARU: no heading change and bias update at rest) -> horizontal acceleration
  (reading minus the measured gravity vector, split into forward / left) -> velocity, position
  (ZUPT: velocity 0 at rest; speed clamped).

Lessons from raptor-audit/IMU_AUDIT.md built in:
  - the still detector compares |a| with g0 measured at start, never with 9.80665;
  - its thresholds come from the noise measured at start (median / MAD), with floors;
  - ZUPT and ZARU are always on;
  - a broken sample (|a| far from g0, e.g. all zeros after a chip reset) is dropped and counted;
  - samples inside the driver's re-initialisation window (FLAG_REINIT) are not integrated.

Frames: heading (yaw) is radians, counter-clockwise from arena +x, as the map expects. The robot is
assumed to drive on a flat floor; the sensor can be mounted at any fixed tilt (gravity is measured).
"""
from collections import deque
import math

from .config import ACCEL_LSB_PER_G, GYRO_LSB_PER_DPS, ImuConfig

FLAG_GAP, FLAG_REINIT, FLAG_RETRY = 1, 2, 4     # same bits as Imu_locations/imu_driver.py
AXES = {'+x': (1.0, 0.0, 0.0), '-x': (-1.0, 0.0, 0.0), '+y': (0.0, 1.0, 0.0), '-y': (0.0, -1.0, 0.0),
        '+z': (0.0, 0.0, 1.0), '-z': (0.0, 0.0, -1.0)}


def median(values):
    s = sorted(values)
    n = len(s)
    if n == 0:
        raise ValueError('median of nothing')
    mid = n // 2
    return s[mid] if n % 2 else 0.5 * (s[mid - 1] + s[mid])


def mad(values, centre=None):
    centre = median(values) if centre is None else centre
    return median([abs(v - centre) for v in values])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a):
    return math.sqrt(dot(a, a))


def scale(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def wrap(angle):
    return (angle + math.pi) % (2 * math.pi) - math.pi


class Hampel:
    """Per-channel Hampel filter on a centred window. Output is delayed by ``half`` samples.

    push(t, values, flags) returns (t, values, flags, replaced_count) of the middle sample, or None
    until the window is full.
    """

    def __init__(self, half=2, k=4.0, floor=8.0):
        self.half, self.k, self.floor = half, k, floor
        self.window = deque(maxlen=2 * half + 1)
        self.replaced = 0

    def reset(self):
        self.window.clear()

    def push(self, t, values, flags=0):
        self.window.append((t, tuple(values), flags))
        if len(self.window) < self.window.maxlen:
            return None
        t_mid, mid, flags_mid = self.window[self.half]
        out, count = list(mid), 0
        for i in range(len(mid)):
            column = [sample[1][i] for sample in self.window]
            centre = median(column)
            sigma = max(1.4826 * mad(column, centre), self.floor)
            if abs(mid[i] - centre) > self.k * sigma:
                out[i] = centre
                count += 1
        self.replaced += count
        return t_mid, tuple(out), flags_mid, count


def counts_to_si(raw, g_standard=9.80665):
    """(ax, ay, az, temp, gx, gy, gz) int16 counts -> (accel m/s^2, gyro rad/s)."""
    ax, ay, az, _temp, gx, gy, gz = raw
    k_a = g_standard / ACCEL_LSB_PER_G
    k_g = math.radians(1.0 / GYRO_LSB_PER_DPS)
    return (ax * k_a, ay * k_a, az * k_a), (gx * k_g, gy * k_g, gz * k_g)


class ImuEstimator:
    """Feed it with ``sample(t_s, raw_counts, flags)``. Read the result from the attributes / ``state()``.

    phase: 'calibrating' -> 'waiting_origin' (calibrated, no start position yet) -> 'running'.
    """

    def __init__(self, config=None):
        self.c = config or ImuConfig()
        if self.c.forward_axis not in AXES:
            raise ValueError(f'imu.forward_axis must be one of {", ".join(AXES)}')
        self.hampel = Hampel(self.c.hampel_half_window, self.c.hampel_k, self.c.hampel_floor_counts)
        self.warnings = []          # (t, text) new warnings for the caller; it empties this list
        self.counters = {'samples': 0, 'used': 0, 'bad_norm': 0, 'reinit_skipped': 0, 'gaps': 0,
                         'calib_restarts': 0, 'spikes_replaced': 0, 'not_still': 0}
        self._restart_calibration(None)
        self.x = self.y = 0.0
        self.vx = self.vy = 0.0
        self.yaw = 0.0
        self.yaw_rate = 0.0
        self.a_fwd = self.a_left = 0.0   # horizontal linear acceleration in the robot frame, m/s^2
        self.ax_w = self.ay_w = 0.0      # the same in the arena frame (with the IMU heading)
        self.still = False
        self.t = None
        self.valid_sample = False
        self.total_turn = 0.0

    # ------------------------------------------------------------------ set-up
    def _restart_calibration(self, t):
        self.phase = 'calibrating'
        self.calibration = None
        self.calib = []             # (accel, gyro)
        self.calib_start = t
        self.gyro_bias = (0.0, 0.0, 0.0)
        self.g_vec = (0.0, 0.0, 0.0)
        self.g0 = None
        self.up = self.fwd = self.left = None
        self.thr_a = self.thr_g = None
        self.window = deque()
        self.still_since = None

    def set_origin(self, x, y, yaw):
        """Start position (arena metres) and heading (rad). Allowed after calibration; resets velocity."""
        self.x, self.y, self.yaw = float(x), float(y), float(yaw)
        self.vx = self.vy = 0.0
        if self.phase == 'waiting_origin':
            self.phase = 'running'

    @property
    def calibrated(self):
        return self.phase != 'calibrating'

    def calibration_progress(self):
        if self.phase != 'calibrating' or self.calib_start is None or self.t is None:
            return None
        return min(1.0, (self.t - self.calib_start) / self.c.calib_s)

    def _warn(self, t, text):
        self.warnings.append((t, text))

    def _finish_calibration(self, t):
        accel = [a for a, _ in self.calib]
        gyro = [w for _, w in self.calib]
        bias = tuple(median([w[i] for w in gyro]) for i in range(3))
        g_vec = tuple(median([a[i] for a in accel]) for i in range(3))
        g0 = norm(g_vec)
        dev_a = [abs(norm(a) - g0) for a in accel]
        dev_g = [norm(sub(w, bias)) for w in gyro]
        sigma_a = 1.4826 * mad([norm(a) for a in accel])
        sigma_g = 1.4826 * mad(dev_g)
        # Motion during the calibration: too much spread, or a large part of the window far from rest.
        moved = (sigma_a > 0.15 or median(dev_g) > math.radians(3.0)
                 or sum(d > 0.5 for d in dev_a) > 0.05 * len(dev_a)
                 or sum(d > math.radians(10.0) for d in dev_g) > 0.05 * len(dev_g))
        if moved:
            self.counters['calib_restarts'] += 1
            if self.counters['calib_restarts'] <= self.c.calib_max_tries:
                self._warn(t, 'Kalibrasyon sırasında hareket algılandı; robotu kıpırdatmayın, kalibrasyon yeniden başlıyor.')
                self._restart_calibration(t)
                return
            self._warn(t, 'Kalibrasyon defalarca hareket gördü; yine de son ölçümle devam ediliyor (güvenilmez).')
        if g0 < 0.5 * 9.80665 or g0 > 1.5 * 9.80665:
            self._warn(t, f'Ölçülen yerçekimi normu {g0:.2f} m/s^2, beklenen ~9.81. Sensör ölçeği/ayarı yanlış olabilir.')
        self.gyro_bias, self.g_vec, self.g0 = bias, g_vec, g0
        self._set_frame()
        mean_a = sum(dev_a) / len(dev_a)
        mean_g = sum(dev_g) / len(dev_g)
        self.thr_a = max(self.c.still_accel_floor, mean_a + self.c.still_k * sigma_a)
        self.thr_g = max(math.radians(self.c.still_gyro_floor_dps), mean_g + self.c.still_k * sigma_g)
        self.calibration = {'gyro_bias_dps': [round(math.degrees(b), 4) for b in bias],
                            'gravity_body': [round(v, 4) for v in g_vec], 'g0': round(g0, 4),
                            'accel_norm_sigma': round(sigma_a, 4), 'gyro_sigma_dps': round(math.degrees(sigma_g), 4),
                            'still_accel_threshold': round(self.thr_a, 4),
                            'still_gyro_threshold_dps': round(math.degrees(self.thr_g), 4),
                            'samples': len(self.calib)}
        self.calib = []
        self.phase = 'waiting_origin'
        self.still = True
        self.still_since = t

    def _set_frame(self):
        up = scale(self.g_vec, 1.0 / norm(self.g_vec))
        axis = AXES[self.c.forward_axis]
        along = dot(axis, up)
        fwd = sub(axis, scale(up, along))
        if norm(fwd) < 0.3:
            raise ValueError(f'imu.forward_axis {self.c.forward_axis} points (almost) up; choose a horizontal axis')
        self.up = up
        self.fwd = scale(fwd, 1.0 / norm(fwd))
        self.left = cross(self.up, self.fwd)

    # ------------------------------------------------------------------ data
    def sample(self, t, raw, flags=0):
        """One raw sample: t seconds (monotonic), raw (ax, ay, az, temp, gx, gy, gz) counts, driver flags."""
        self.counters['samples'] += 1
        out = self.hampel.push(t, raw, flags)
        if out is None:
            return False
        t, raw, flags, replaced = out
        self.counters['spikes_replaced'] += replaced
        accel, gyro = counts_to_si(raw)
        return self._process(t, accel, gyro, flags)

    def _process(self, t, accel, gyro, flags):
        previous = self.t
        self.t = t
        self.valid_sample = False
        if flags & FLAG_REINIT:
            self.counters['reinit_skipped'] += 1
            return False
        a_norm = norm(accel)
        reference = self.g0 or 9.80665
        if not self.c.norm_bad_low_g * reference <= a_norm <= self.c.norm_bad_high_g * reference:
            self.counters['bad_norm'] += 1
            if self.counters['bad_norm'] in (1, 10, 100) or self.counters['bad_norm'] % 1000 == 0:
                self._warn(t, f'Bozuk IMU örneği atlandı (|a| = {a_norm:.2f} m/s^2; toplam {self.counters["bad_norm"]}). '
                              'Sensör resetlenmiş ya da bağlantı bozuk olabilir.')
            return False
        if self.phase == 'calibrating':
            if self.calib_start is None:
                self.calib_start = t
            self.calib.append((accel, gyro))
            if t - self.calib_start >= self.c.calib_s and len(self.calib) >= 20:
                self._finish_calibration(t)
            return False
        self.valid_sample = True
        self.counters['used'] += 1
        dt = 0.0 if previous is None else t - previous
        if dt <= 0 or dt > self.c.max_dt_s:
            if previous is not None and dt > self.c.max_dt_s:
                self.counters['gaps'] += 1
            dt = 0.0
        w = sub(gyro, self.gyro_bias)
        self._still_update(t, accel, w)
        if not self.still:
            self.counters['not_still'] += 1
        if self.still:
            k = 1.0 - math.exp(-dt / self.c.zaru_tau_s) if dt else 0.0
            self.gyro_bias = tuple(b + k * (g - b) for b, g in zip(self.gyro_bias, gyro))
            k = 1.0 - math.exp(-dt / self.c.gravity_tau_s) if dt else 0.0
            if k:
                self.g_vec = tuple(g + k * (a - g) for g, a in zip(self.g_vec, accel))
                self.g0 = norm(self.g_vec)
                self._set_frame()
            self.yaw_rate = 0.0
        else:
            self.yaw_rate = dot(w, self.up)
        lin = sub(accel, self.g_vec)
        self.a_fwd, self.a_left = dot(lin, self.fwd), dot(lin, self.left)
        if self.still:
            self.a_fwd = self.a_left = 0.0
        if self.phase != 'running':
            return True
        self.yaw = wrap(self.yaw + self.yaw_rate * dt)
        self.total_turn += abs(self.yaw_rate * dt)
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        self.ax_w = c * self.a_fwd - s * self.a_left
        self.ay_w = s * self.a_fwd + c * self.a_left
        if self.still:
            self.vx = self.vy = 0.0           # ZUPT
            return True
        ax, ay = self.ax_w, self.ay_w
        if math.hypot(ax, ay) < self.c.accel_deadband:
            ax = ay = 0.0
        self.vx += ax * dt
        self.vy += ay * dt
        speed = math.hypot(self.vx, self.vy)
        if speed > self.c.max_speed:
            self.vx *= self.c.max_speed / speed
            self.vy *= self.c.max_speed / speed
        self.x += self.vx * dt
        self.y += self.vy * dt
        return True

    def _still_update(self, t, accel, w):
        self.window.append((t, abs(norm(accel) - self.g0), norm(w)))
        while self.window and self.window[0][0] < t - self.c.still_window_s:
            self.window.popleft()
        n = len(self.window)
        mean_a = sum(e[1] for e in self.window) / n
        mean_g = sum(e[2] for e in self.window) / n
        quiet = mean_a < self.thr_a and mean_g < self.thr_g
        if not quiet:
            self.still, self.still_since = False, None
            return
        if self.still_since is None:
            self.still_since = t
        if t - self.still_since >= self.c.still_on_s:
            self.still = True

    def state(self):
        return {'phase': self.phase, 'x': self.x, 'y': self.y, 'vx': self.vx, 'vy': self.vy, 'yaw': self.yaw,
                'yaw_rate': self.yaw_rate, 'still': self.still, 'calibration_progress': self.calibration_progress(),
                'counters': dict(self.counters)}
