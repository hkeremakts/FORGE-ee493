"""SIMULATED data (no hardware): a robot driving a loop, its MPU6500 raw counts and UWB tag packets.

Everything produced here is synthetic and is labelled so everywhere it is shown. The UWB packets are made by
the existing raptor/UWB simulator (localization.simulation.make_packet) and go through the real UWB solver.
Noise levels are rough values from the 2026-12-14 static recording (Imu_locations/datasets), not a model fit.
"""
import math
import random

from . import paths  # noqa: F401
from .config import ACCEL_LSB_PER_G, GYRO_LSB_PER_DPS, G_STANDARD
from localization.simulation import make_packet

FLAG_REINIT = 2


def _clamp16(v):
    return max(-32768, min(32767, int(round(v))))


def trajectory(arena_config, rate_hz=100.0, laps=2, still_s=5.0, speed=0.4, accel=0.4, turn_dps=60.0,
               stop_s=1.5, side_m=None):
    """[(t, x, y, yaw, v, a_fwd, yaw_rate)] at rate_hz: still, then a square driven ``laps`` times
    (straight with trapezoid speed, stop, turn 90 deg left in place, stop). Square centred in the arena."""
    cx = arena_config.origin[0] + arena_config.width / 2
    cy = arena_config.origin[1] + arena_config.height / 2
    side = side_m or 0.5 * min(arena_config.width, arena_config.height)
    dt = 1.0 / rate_hz
    x, y, yaw = cx - side / 2, cy - side / 2, 0.0
    out, t = [], 0.0

    def hold(seconds):
        nonlocal t
        for _ in range(int(round(seconds * rate_hz))):
            out.append((t, x, y, yaw, 0.0, 0.0, 0.0))
            t += dt

    def straight(length):
        nonlocal t, x, y
        t_acc = speed / accel
        d_acc = 0.5 * accel * t_acc ** 2
        cruise = max(0.0, length - 2 * d_acc) / speed
        total = 2 * t_acc + cruise
        travelled = 0.0
        for i in range(int(round(total * rate_hz))):
            tau = i * dt
            if tau < t_acc:
                v, a = accel * tau, accel
            elif tau < t_acc + cruise:
                v, a = speed, 0.0
            else:
                v, a = max(0.0, speed - accel * (tau - t_acc - cruise)), -accel
            out.append((t, x, y, yaw, v, a, 0.0))
            travelled += v * dt
            x += v * dt * math.cos(yaw)
            y += v * dt * math.sin(yaw)
            t += dt

    def turn(angle_deg):
        nonlocal t, yaw
        rate = math.radians(turn_dps) * (1 if angle_deg > 0 else -1)
        steps = int(round(abs(math.radians(angle_deg) / rate) * rate_hz))
        for _ in range(steps):
            out.append((t, x, y, yaw, 0.0, 0.0, rate))
            yaw = (yaw + rate * dt + math.pi) % (2 * math.pi) - math.pi
            t += dt

    hold(still_s)
    for _ in range(laps):
        for _ in range(4):
            straight(side)
            hold(stop_s)
            turn(90.0)
            hold(stop_s)
    hold(2.0)
    return out


class SimSensors:
    """Turns a trajectory into time-ordered events: ('imu', t, raw, flags), ('imu_event', t, kind, detail),
    ('uwb', t, packet). ``truth(t)`` gives the true (x, y, yaw)."""

    def __init__(self, arena_config, seed=1, uwb_rate_hz=10.0, uwb_noise_m=0.05, tilt_deg=(2.0, -1.5),
                 accel_bias=(0.05, 0.03, -0.10), gyro_bias_dps=(0.96, 0.09, -0.86), accel_noise=0.015,
                 gyro_noise_dps=0.045, spike_prob=0.002, scale_error=1.06, uwb_dropout=(None, None),
                 nlos_prob=0.02, reset_at=None, vibration=(0.25, 0.8), **trajectory_args):
        self.config, self.rng = arena_config, random.Random(seed)
        self.path = trajectory(arena_config, **trajectory_args)
        self.uwb_period, self.uwb_noise = 1.0 / uwb_rate_hz, uwb_noise_m
        roll, pitch = (math.radians(a) for a in tilt_deg)
        cr, sr, cp, sp = math.cos(roll), math.sin(roll), math.cos(pitch), math.sin(pitch)
        # sensor from robot: R = Rx(roll) * Ry(pitch), applied as v_s = R^T v_r
        self.R = [[cp, 0, sp], [sr * sp, cr, -sr * cp], [-cr * sp, sr, cr * cp]]
        self.accel_bias, self.gyro_bias = accel_bias, tuple(math.radians(b) for b in gyro_bias_dps)
        self.accel_noise, self.gyro_noise = accel_noise, math.radians(gyro_noise_dps)
        self.spike_prob, self.scale_error = spike_prob, scale_error
        self.dropout, self.nlos_prob, self.reset_at = uwb_dropout, nlos_prob, reset_at
        # extra noise while the wheels turn: (accel m/s^2, gyro deg/s); (0, 0) = no vibration at all
        self.vibration = (vibration[0], math.radians(vibration[1]))

    def _to_sensor(self, v):
        R = self.R
        return tuple(R[0][i] * v[0] + R[1][i] * v[1] + R[2][i] * v[2] for i in range(3))

    def truth(self, t):
        i = max(0, min(len(self.path) - 1, int(round(t / (self.path[1][0] - self.path[0][0])))))
        _, x, y, yaw, *_ = self.path[i]
        return x, y, yaw

    @property
    def duration(self):
        return self.path[-1][0]

    def events(self):
        rng, cfg = self.rng, self.config
        next_uwb, sequence = 0.05, 1000
        reset_done = False
        reinit_until = -1.0
        for t, x, y, yaw, v, a, w in self.path:
            # IMU: specific force in the robot frame (level): forward accel, centripetal (v * w) and +g up
            f_robot = (a, v * w, G_STANDARD)
            f = self._to_sensor(f_robot)
            g = self._to_sensor((0.0, 0.0, w))
            moving = v > 0 or w != 0
            na = math.hypot(self.accel_noise, self.vibration[0]) if moving else self.accel_noise
            ng = math.hypot(self.gyro_noise, self.vibration[1]) if moving else self.gyro_noise
            accel = [self.scale_error * f[i] + self.accel_bias[i] + rng.gauss(0, na) for i in range(3)]
            gyro = [g[i] + self.gyro_bias[i] + rng.gauss(0, ng) for i in range(3)]
            if rng.random() < self.spike_prob:
                accel[rng.randrange(3)] += rng.choice((-1, 1)) * 1.5
            flags = 0
            raw = tuple(_clamp16(accel[i] / G_STANDARD * ACCEL_LSB_PER_G) for i in range(3)) + (936,) + \
                tuple(_clamp16(math.degrees(gyro[i]) * GYRO_LSB_PER_DPS) for i in range(3))
            if self.reset_at is not None and not reset_done and t >= self.reset_at:
                # a chip reset: the data registers read 0 until the driver's watchdog re-configures it
                if t < self.reset_at + 0.3:
                    raw = (0, 0, 0, 0, 0, 0, 0)
                else:
                    reset_done = True
                    yield ('imu_event', t, 'register_changed', {'PWR_MGMT_1': ['0x01', '0x40']})
                    yield ('imu_event', t, 'reconfigured', {})
                    reinit_until = t + 1.0
            if t < reinit_until:
                flags |= FLAG_REINIT
            yield ('imu', t, raw, flags)
            if t >= next_uwb:
                next_uwb += self.uwb_period
                sequence += 1
                start, end = self.dropout
                if start is not None and start <= t < end:
                    continue
                bias = {}
                if rng.random() < self.nlos_prob:
                    bias = {rng.choice(sorted(cfg.anchors)): rng.uniform(0.5, 1.2)}
                packet = make_packet(cfg, x, y, sequence, 200000 + int(t * 1000), rng, self.uwb_noise, bias)
                yield ('uwb', t + 0.01, packet)

