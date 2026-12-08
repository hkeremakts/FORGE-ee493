"""IMU-only 2D odometry. No hardware access and no third-party packages.

live.py (on the Pi) and analyze.py (CSV replay) both use this module, so the same
samples and the same Params always give the same result.

Frame: origin and heading are those of the IMU at the end of calibration.
x forward, y left, yaw counter-clockwise (the IMU lies flat, X forward, Z up).
Units: s, g, deg/s in; m, m/s, deg out.
"""
from collections import deque
from dataclasses import dataclass
import math
from typing import NamedTuple

G = 9.80665


class Sample(NamedTuple):
    t: float
    ax: float
    ay: float
    az: float
    gx: float
    gy: float
    gz: float


class State(NamedTuple):
    t: float
    x: float
    y: float
    vx: float
    vy: float
    yaw: float      # deg, not wrapped: a full left turn reads 360
    still: bool     # the detector's decision, also when zupt is off


@dataclass(frozen=True)
class Params:
    """Stationary detector. Initial values from imu_odom.py, not yet tuned on hardware."""
    window: int = 50           # samples (0.5 s at 100 Hz)
    acc_std: float = 0.008     # g, spread within the window
    gyro_std: float = 0.3      # deg/s
    acc_max: float = 0.03      # g, window mean relative to calibration
    gyro_max: float = 1.0      # deg/s
    bias_gain: float = 0.02    # per sample while stationary; 0 keeps the calibration biases
    zupt: bool = True          # False: plain integration, the stationary flag changes nothing


class Calibration(NamedTuple):
    mean: Sample
    std: Sample
    still: bool


def mean_std(values):
    values = list(values)
    mean = sum(values) / len(values)
    return mean, math.sqrt(sum((v - mean) ** 2 for v in values) / len(values))


def calibrate(samples, params=Params()):
    """Biases from samples taken at rest. `still` is False if the IMU seems to have moved."""
    if len(samples) < max(params.window, 2):
        raise ValueError(f"calibration has {len(samples)} samples, at least {max(params.window, 2)} needed")
    mean, std = zip(*(mean_std(axis) for axis in zip(*samples)))
    mean, std = Sample(*mean), Sample(*std)
    still = max(std.ax, std.ay, std.az) < params.acc_std and std.gz < params.gyro_std
    return Calibration(mean, std, still)


class Odometry:
    """Gyro yaw + double-integrated acceleration + zero-velocity update (ZUPT)."""

    def __init__(self, calibration_samples, params=Params()):
        self.params = params
        self.calibration = calibrate(calibration_samples, params)
        mean = self.calibration.mean
        self.bias_ax, self.bias_ay, self.bias_gz = mean.ax, mean.ay, mean.gz
        # Starting with a full window lets the detector work from the first sample.
        self.window = deque(calibration_samples[-params.window:], maxlen=params.window)
        self.t = calibration_samples[-1].t
        self.x = self.y = self.vx = self.vy = self.yaw = 0.0

    def update(self, sample):
        dt = sample.t - self.t
        if dt <= 0:
            raise ValueError(f"time does not advance at t = {sample.t} s")
        self.t = sample.t
        self.window.append(sample)
        still, mean_ax, mean_ay, mean_gz = self._detect()
        if still and self.params.zupt:
            gain = self.params.bias_gain
            self.vx = self.vy = 0.0
            self.bias_ax += gain * (mean_ax - self.bias_ax)
            self.bias_ay += gain * (mean_ay - self.bias_ay)
            self.bias_gz += gain * (mean_gz - self.bias_gz)
        else:
            self.yaw += math.radians(sample.gz - self.bias_gz) * dt
            fx = (sample.ax - self.bias_ax) * G
            fy = (sample.ay - self.bias_ay) * G
            ax = fx * math.cos(self.yaw) - fy * math.sin(self.yaw)
            ay = fx * math.sin(self.yaw) + fy * math.cos(self.yaw)
            self.x += self.vx * dt + 0.5 * ax * dt * dt
            self.y += self.vy * dt + 0.5 * ay * dt * dt
            self.vx += ax * dt
            self.vy += ay * dt
        return State(sample.t, self.x, self.y, self.vx, self.vy, math.degrees(self.yaw), still)

    def _detect(self):
        p, start = self.params, self.calibration.mean
        _, ax, ay, az, _, _, gz = zip(*self.window)
        mean_ax, std_ax = mean_std(ax)
        mean_ay, std_ay = mean_std(ay)
        mean_gz, std_gz = mean_std(gz)
        # Means are compared with the calibration, not with the refreshed bias. A refreshed
        # bias follows a slowly starting turn, so the turn would never be detected.
        still = (max(std_ax, std_ay, mean_std(az)[1]) < p.acc_std
                 and std_gz < p.gyro_std
                 and abs(mean_ax - start.ax) < p.acc_max
                 and abs(mean_ay - start.ay) < p.acc_max
                 and abs(mean_gz - start.gz) < p.gyro_max)
        return still, mean_ax, mean_ay, mean_gz


def replay(calibration_samples, samples, params=Params()):
    """States for a whole recording."""
    odometry = Odometry(calibration_samples, params)
    return [odometry.update(s) for s in samples]
