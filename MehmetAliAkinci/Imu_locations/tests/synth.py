"""Synthetic MPU6500 samples for the heading tests: a body that turns about world up, a sensor mounted with any
fixed rotation, white gyro and accelerometer noise, raw int16 counts like imu_raw.csv."""
import math
import random

import fakes  # noqa: F401  (import path)
import dataset

T0_NS = 10_000_000_000


def rot_x(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return ((1, 0, 0), (0, c, -s), (0, s, c))


def rot_y(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return ((c, 0, s), (0, 1, 0), (-s, 0, c))


def matmul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def to_sensor(mount, v):
    """mount: sensor-to-body rotation; returns mount^T v (a body vector in sensor axes)."""
    return tuple(sum(mount[k][i] * v[k] for k in range(3)) for i in range(3))


def samples(profile, mount=rot_x(0), bias_dps=(0.95, 0.09, -0.85), gyro_noise=0.04, acc_noise=0.0008,
            acc_shake=0.0, rate_hz=100.0, seed=1, flags=lambda t: 0, temp_raw=950):
    """profile(t_s) -> yaw rate about world up (deg/s). acc_shake(t) or a number: extra |a| noise (g) to imitate
    handling. Bias may be a function of t. Yields (t_ns, raw, flags)."""
    rng = random.Random(seed)
    n = 0
    while True:
        t = n / rate_hz
        r = profile(t)
        if r is None:
            return
        b = bias_dps(t) if callable(bias_dps) else bias_dps
        w = to_sensor(mount, (0.0, 0.0, r))
        shake = acc_shake(t) if callable(acc_shake) else acc_shake
        a = to_sensor(mount, (0.0, 0.0, 1.0))
        gyro = [w[i] + b[i] + rng.gauss(0, gyro_noise) for i in range(3)]
        acc = [a[i] + rng.gauss(0, acc_noise + shake) for i in range(3)]
        raw = tuple(int(round(v * dataset.ACCEL_LSB_PER_G)) for v in acc) + (temp_raw,) + \
            tuple(int(round(v * dataset.GYRO_LSB_PER_DPS)) for v in gyro)
        yield T0_NS + round(t * 1e9), raw, flags(t)
        n += 1


def turn(start_s, duration_s, angle_deg):
    """Yaw rate of a smooth (raised-cosine) turn by angle_deg; 0 outside [start, start + duration)."""
    def rate(t):
        if start_s <= t < start_s + duration_s:
            x = (t - start_s) / duration_s
            return angle_deg / duration_s * (1 - math.cos(2 * math.pi * x))
        return 0.0
    return rate


def until(total_s, *parts):
    """Sum of rate functions, None after total_s (end of the stream)."""
    return lambda t: None if t >= total_s else sum(p(t) for p in parts)
