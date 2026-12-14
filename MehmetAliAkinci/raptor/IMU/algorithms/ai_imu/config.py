"""Configuration of the AI-IMU stage S5 (configs/ins/ai_imu.yaml): strict loading, validation and the mapping to the
upstream NUMPYIEKF.Parameters.

The S5 configuration references the S1 baseline configuration (gravity, stationary initialization, integrity policy,
noise model, initial bias sigmas), which is loaded unchanged. "noise_model" entries are derived from the MPU6500
noise model and the S1 initial sigmas, so S5 uses the same measured sensor characteristics as S1-S3.
"""
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Dict, Optional, Tuple

from algorithms.baseline_ins.config import (IMU_ROOT, InsConfig, InsConfigError, display_path, file_sha256,
                                            load_config as load_ins_config)
from algorithms.zupt_zaru_ins.config import _choice, _fail, _keys, _num

DEFAULT_CONFIG = IMU_ROOT / "configs" / "ins" / "ai_imu.yaml"
CONFIG_FORMAT = "raptor-imu-ai-imu-config/1"
MODES = ("fixed", "learned")
NOISE_MODEL = "noise_model"
PROCESS_KEYS = ("gyro", "accel", "gyro_bias", "accel_bias", "mounting_rotation", "lever_arm")
INITIAL_KEYS = ("roll_pitch", "velocity", "gyro_bias", "accel_bias", "mounting_rotation", "lever_arm")
# upstream attribute names (utils_numpy_filter.NUMPYIEKF.Parameters)
UPSTREAM_Q = dict(zip(PROCESS_KEYS, ("cov_omega", "cov_acc", "cov_b_omega", "cov_b_acc", "cov_Rot_c_i", "cov_t_c_i")))
UPSTREAM_P0 = dict(zip(INITIAL_KEYS, ("cov_Rot0", "cov_v0", "cov_b_omega0", "cov_b_acc0", "cov_Rot_c_i0",
                                      "cov_t_c_i0")))


@dataclass(frozen=True)
class Numerics:
    normalize_rotation_every: int = 100
    normalize_mounting_every: int = 1000
    health_check_every: int = 100
    max_relative_asymmetry: float = 1e-9


@dataclass(frozen=True)
class AiImuConfig:
    ins: InsConfig
    mode: str = "fixed"
    model_path: Optional[str] = None
    process_noise: Dict[str, Optional[float]] = field(default_factory=dict)       # None = from the noise model
    initial_covariance: Dict[str, Optional[float]] = field(default_factory=dict)
    lateral_variance: float = 4e-3
    vertical_variance: float = 4e-3
    lever_arm_m: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    numerics: Numerics = Numerics()
    config_id: str = "ai_imu_stage5"
    config_version: str = "0"
    status: str = "candidate"
    source: Optional[str] = None
    sha256: Optional[str] = None

    @property
    def learned(self):
        return self.mode == "learned"

    def with_overrides(self, **changes):
        return replace(self, **changes)

    def model_dir(self):
        if self.model_path is None:
            return None
        path = Path(self.model_path)
        return path if path.is_absolute() else IMU_ROOT / path

    def upstream_values(self, noise_model, profile_status, rate_hz):
        """Attributes of the upstream Parameters class: g, the Q diagonal (cov_*), the P0 diagonal (cov_*0) and the
        base pseudo-measurement variances cov_lat, cov_up (all SI units, variances)."""
        ins = self.ins
        values = {"g": (0.0, 0.0, -ins.gravity_m_s2), "cov_lat": self.lateral_variance,
                  "cov_up": self.vertical_variance,
                  "n_normalize_rot": self.numerics.normalize_rotation_every,
                  "n_normalize_rot_c_i": self.numerics.normalize_mounting_every}
        derived_q = {"gyro": max(noise_model.gyro_N) ** 2 * rate_hz,
                     "accel": max(noise_model.accel_N) ** 2 * rate_hz,
                     "gyro_bias": max(noise_model.recommended_value("gyro_bias_random_walk_K_rad_s_per_sqrt_s")) ** 2
                     * rate_hz,
                     "accel_bias": max(noise_model.recommended_value("accel_bias_random_walk_K_m_s2_per_sqrt_s")) ** 2
                     * rate_hz}
        for key in PROCESS_KEYS:
            value = self.process_noise.get(key)
            if value is None:
                if key not in derived_q:
                    raise InsConfigError(f"{self.source}: process_noise.{key} has no noise-model value")
                value = derived_q[key]
            values[UPSTREAM_Q[key]] = float(value)
        sig = ins.initial_bias_sigmas[profile_status]
        bg0 = (max(noise_model.recommended_value("gyro_initial_bias_sigma_rad_s"))
               if sig.gyro_bias_sigma_rad_s is None else sig.gyro_bias_sigma_rad_s)
        ba0 = (max(noise_model.recommended_value("accel_initial_bias_sigma_m_s2"))
               if sig.accel_bias_sigma_m_s2 is None else sig.accel_bias_sigma_m_s2)
        derived_p0 = {"roll_pitch": (ba0 / ins.gravity_m_s2) ** 2, "velocity": ins.initial_velocity_sigma_m_s ** 2,
                      "gyro_bias": bg0 ** 2, "accel_bias": ba0 ** 2}
        for key in INITIAL_KEYS:
            value = self.initial_covariance.get(key)
            if value is None:
                if key not in derived_p0:
                    raise InsConfigError(f"{self.source}: initial_covariance.{key} has no noise-model value")
                value = derived_p0[key]
            values[UPSTREAM_P0[key]] = float(value)
        return values

    def metadata(self):
        return {"config_id": self.config_id, "config_version": self.config_version, "status": self.status,
                "source": self.source, "sha256": self.sha256, "mode": self.mode, "model": self.model_path,
                "process_noise": dict(self.process_noise), "initial_covariance": dict(self.initial_covariance),
                "pseudo_measurement": {"lateral_variance": self.lateral_variance,
                                       "vertical_variance": self.vertical_variance},
                "lever_arm_m": list(self.lever_arm_m), "numerics": self.numerics.__dict__,
                "baseline": self.ins.metadata()}


def _variances(source, section, data, keys):
    _keys(source, section, data, keys, required=keys)
    out = {}
    for key in keys:
        value = data[key]
        out[key] = None if value == NOISE_MODEL else _num(source, f"{section}.{key}", value, nonnegative=True)
    return out


def parse_config(data, source="ai_imu config", base_dir=IMU_ROOT):
    _keys(source, "config", data, {"format", "config_id", "config_version", "status", "description",
                                    "baseline_config", "mode", "model", "process_noise", "initial_covariance",
                                    "pseudo_measurement", "lever_arm_m", "numerics"},
          required=("format", "baseline_config", "mode", "process_noise", "initial_covariance",
                    "pseudo_measurement"))
    if data["format"] != CONFIG_FORMAT:
        _fail(source, f"format must be {CONFIG_FORMAT}")
    base = Path(data["baseline_config"])
    ins = load_ins_config(base if base.is_absolute() else base_dir / base)
    pm = data["pseudo_measurement"]
    _keys(source, "pseudo_measurement", pm, {"lateral_variance", "vertical_variance"},
          required=("lateral_variance", "vertical_variance"))
    lever = data.get("lever_arm_m", [0.0, 0.0, 0.0])
    if not isinstance(lever, (list, tuple)) or len(lever) != 3:
        _fail(source, "lever_arm_m must be three numbers")
    num = data.get("numerics") or {}
    _keys(source, "numerics", num, set(Numerics.__dataclass_fields__))
    numerics = Numerics(**{k: (int(_num(source, f"numerics.{k}", v, positive=True)) if k != "max_relative_asymmetry"
                               else _num(source, f"numerics.{k}", v, positive=True)) for k, v in num.items()})
    model = data.get("model")
    if model is not None and not isinstance(model, str):
        _fail(source, "model must be a path")
    return AiImuConfig(
        ins=ins, mode=_choice(source, "mode", data["mode"], MODES), model_path=model,
        process_noise=_variances(source, "process_noise", data["process_noise"], PROCESS_KEYS),
        initial_covariance=_variances(source, "initial_covariance", data["initial_covariance"], INITIAL_KEYS),
        lateral_variance=_num(source, "pseudo_measurement.lateral_variance", pm["lateral_variance"], positive=True),
        vertical_variance=_num(source, "pseudo_measurement.vertical_variance", pm["vertical_variance"],
                               positive=True),
        lever_arm_m=tuple(_num(source, "lever_arm_m", x) for x in lever), numerics=numerics,
        config_id=str(data.get("config_id", "ai_imu")), config_version=str(data.get("config_version", "0")),
        status=str(data.get("status", "candidate")), source=source)


def load_config(path=DEFAULT_CONFIG, mode=None, model=None) -> AiImuConfig:
    import yaml
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise InsConfigError(f"{path}: {error}") from None
    cfg = replace(parse_config(data, source=display_path(path)), sha256=file_sha256(path))
    if mode is not None:
        cfg = replace(cfg, mode=_choice(cfg.source, "mode", mode, MODES))
    if model is not None:
        cfg = replace(cfg, model_path=str(model))
    return cfg
