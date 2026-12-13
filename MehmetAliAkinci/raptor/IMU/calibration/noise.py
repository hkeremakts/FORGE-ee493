"""Reusable IMU noise model (configs/noise/*.yaml) with explicit continuous / discrete conversions.

    N      white-noise coefficient (two-sided PSD N^2): ARW (gyro) / VRW (accel)
    sigma  discrete per-sample noise = N * sqrt(1/dt); variance = N^2 / dt
    K      bias random-walk coefficient; increment per step sigma = K * sqrt(dt); here only an UPPER BOUND
    B      bias instability (Allan flicker floor / 0.664): diagnostic, deliberately not offered as process noise
"""
import math
from pathlib import Path

import yaml

from calibration.errors import CalibrationConfigError

IMU_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_NOISE_MODEL = IMU_ROOT / "configs" / "noise" / "mpu6500_noise_model.yaml"
NOISE_FORMAT = "raptor-imu-noise-model-config/1"
AXES = ("x", "y", "z")
DEG = math.pi / 180.0


def _triple(data, path, positive=True):
    node = data
    for key in path:
        if not isinstance(node, dict) or key not in node:
            raise CalibrationConfigError(f"noise model: missing {'.'.join(path)}")
        node = node[key]
    if not isinstance(node, dict) or set(node) != set(AXES):
        raise CalibrationConfigError(f"noise model: {'.'.join(path)} must map x, y, z")
    values = tuple(float(node[a]) for a in AXES)
    if not all(math.isfinite(v) and (v > 0 or not positive) for v in values):
        raise CalibrationConfigError(f"noise model: {'.'.join(path)} must be finite and positive")
    return values


class NoiseModel:
    def __init__(self, data, source="noise model"):
        if not isinstance(data, dict) or data.get("format") != NOISE_FORMAT:
            raise CalibrationConfigError(f"{source}: format must be {NOISE_FORMAT}")
        self.source = source
        self.data = data
        self.noise_model_id = data.get("noise_model_id")
        self.status = data.get("status")
        self.gyro_N = _triple(data, ("gyroscope", "white_noise", "N_rad_s_per_sqrt_hz"))
        self.gyro_B = _triple(data, ("gyroscope", "bias_instability", "B_rad_s"))
        self.gyro_K_bound = _triple(data, ("gyroscope", "bias_random_walk", "K_rad_s_per_sqrt_s_upper_bound"))
        self.accel_N = _triple(data, ("accelerometer", "white_noise", "N_m_s2_per_sqrt_hz"))
        self.accel_B = _triple(data, ("accelerometer", "bias_instability", "B_m_s2"))
        self.accel_K_bound = _triple(data, ("accelerometer", "bias_random_walk", "K_m_s2_per_sqrt_s_upper_bound"))
        self.recommended = data.get("recommended_filter_initialization") or {}
        arw = _triple(data, ("gyroscope", "white_noise", "angle_random_walk_deg_per_sqrt_h"))
        vrw = _triple(data, ("accelerometer", "white_noise", "velocity_random_walk_m_s_per_sqrt_h"))
        # Internal consistency: the stored unit conversions must agree with N within the 4-digit rounding.
        for n, value, factor, name in ((self.gyro_N, arw, 60 / DEG, "angle random walk"),
                                       (self.accel_N, vrw, 60.0, "velocity random walk")):
            for a, b in zip(n, value):
                if abs(a * factor - b) > 1e-3 * b:
                    raise CalibrationConfigError(f"{source}: {name} {b} inconsistent with N {a}")

    @classmethod
    def load(cls, path=DEFAULT_NOISE_MODEL):
        path = Path(path)
        try:
            return cls(yaml.safe_load(path.read_text(encoding="utf-8")), source=str(path))
        except (OSError, yaml.YAMLError) as error:
            raise CalibrationConfigError(f"{path}: {error}") from None

    # --- conversions -----------------------------------------------------------------------------------------------

    @staticmethod
    def discrete_sigma(N, dt_s):
        """Per-sample standard deviation of white noise with coefficient N sampled every dt_s."""
        return tuple(n / math.sqrt(dt_s) for n in N)

    @staticmethod
    def random_walk_step_sigma(K, dt_s):
        """Standard deviation of the bias increment over one step dt_s for a random walk with coefficient K."""
        return tuple(k * math.sqrt(dt_s) for k in K)

    def gyro_sample_sigma(self, dt_s=0.01):
        return self.discrete_sigma(self.gyro_N, dt_s)

    def accel_sample_sigma(self, dt_s=0.01):
        return self.discrete_sigma(self.accel_N, dt_s)

    def gyro_one_sided_density(self):
        return tuple(math.sqrt(2.0) * n for n in self.gyro_N)

    def accel_one_sided_density(self):
        return tuple(math.sqrt(2.0) * n for n in self.accel_N)

    def angle_random_walk_deg_per_sqrt_h(self):
        return tuple(n / DEG * 60.0 for n in self.gyro_N)

    def velocity_random_walk_m_s_per_sqrt_h(self):
        return tuple(n * 60.0 for n in self.accel_N)

    def recommended_value(self, name):
        item = self.recommended.get(name)
        if not isinstance(item, dict) or "value" not in item:
            raise CalibrationConfigError(f"noise model: no recommended value {name!r}")
        return tuple(float(item["value"][a]) for a in AXES)

    def summary(self):
        return {"noise_model_id": self.noise_model_id, "status": self.status, "source": self.source,
                "gyro_N_rad_s_per_sqrt_hz": list(self.gyro_N), "accel_N_m_s2_per_sqrt_hz": list(self.accel_N),
                "gyro_sample_sigma_100hz_rad_s": list(self.gyro_sample_sigma(0.01)),
                "accel_sample_sigma_100hz_m_s2": list(self.accel_sample_sigma(0.01)),
                "gyro_K_upper_bound": list(self.gyro_K_bound), "accel_K_upper_bound": list(self.accel_K_bound),
                "bias_instability_is_not_process_noise": True}
