"""Configuration of the strapdown INS baseline (configs/ins/baseline_ins.yaml): loading, validation, defaults.

Standard library + PyYAML. Unknown keys, unknown method names and non-finite or non-positive values are refused
before any data are processed, so a typo cannot silently change the baseline.
"""
from dataclasses import dataclass, field, replace
import hashlib
import math
from pathlib import Path
from typing import Dict, Optional, Tuple

IMU_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = IMU_ROOT / "configs" / "ins" / "baseline_ins.yaml"
CONFIG_FORMAT = "raptor-imu-ins-config/1"

ATTITUDE_METHODS = ("midpoint", "midpoint_coning")
ACCEL_SATURATION_POLICIES = ("skip_and_degrade",)
GYRO_SATURATION_POLICIES = ("invalidate",)
INVALID_POLICIES = ("stop",)
PROFILE_STATUSES = ("baseline", "validated", "experimental")
FROM_NOISE_MODEL = "noise_model"


class InsConfigError(ValueError):
    pass


def _fail(source, message):
    raise InsConfigError(f"{source}: {message}")


def _keys(source, section, data, allowed, required=()):
    if not isinstance(data, dict):
        _fail(source, f"{section} must be a mapping")
    unknown = set(data) - set(allowed)
    if unknown:
        _fail(source, f"{section}: unknown keys {sorted(unknown)}")
    missing = [k for k in required if k not in data]
    if missing:
        _fail(source, f"{section}: missing keys {missing}")


def _num(source, name, value, positive=False, nonnegative=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        _fail(source, f"{name} must be a finite number, not {value!r}")
    if positive and value <= 0:
        _fail(source, f"{name} must be positive")
    if nonnegative and value < 0:
        _fail(source, f"{name} must not be negative")
    return float(value)


def _vec3(source, name, value):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        _fail(source, f"{name} must be a list of three numbers")
    return tuple(_num(source, f"{name}[{i}]", v) for i, v in enumerate(value))


def _choice(source, name, value, options):
    if value not in options:
        _fail(source, f"{name} must be one of {list(options)}, not {value!r}")
    return value


@dataclass(frozen=True)
class BiasSigmas:
    """Initial residual bias standard deviations; None = take the noise model's recommended value."""
    gyro_bias_sigma_rad_s: Optional[float]
    accel_bias_sigma_m_s2: Optional[float]

    def as_dict(self):
        return {"gyro_bias_sigma_rad_s": self.gyro_bias_sigma_rad_s if self.gyro_bias_sigma_rad_s is not None
                else FROM_NOISE_MODEL,
                "accel_bias_sigma_m_s2": self.accel_bias_sigma_m_s2 if self.accel_bias_sigma_m_s2 is not None
                else FROM_NOISE_MODEL}


@dataclass(frozen=True)
class InsConfig:
    config_id: str = "baseline_ins_stage1"
    config_version: str = "1.0.0"
    status: str = "baseline"
    description: str = ""
    attitude_integration: str = "midpoint"
    gravity_m_s2: float = 9.80665
    max_integration_gap_s: float = 0.05
    accel_saturation: str = "skip_and_degrade"
    gyro_saturation: str = "invalidate"
    on_invalid: str = "stop"
    initial_position_m: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    initial_velocity_m_s: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    initial_yaw_rad: float = 0.0
    raw_window_settings_profile: str = "validated_default"
    raw_window_max_accel_norm_error_m_s2: float = 1.2
    covariance_enabled: bool = True
    noise_model_path: Optional[str] = "configs/noise/mpu6500_noise_model.yaml"
    initial_velocity_sigma_m_s: float = 0.001
    initial_bias_sigmas: Dict[str, BiasSigmas] = field(default_factory=lambda: {
        "validated": BiasSigmas(None, None), "experimental": BiasSigmas(None, None),
        "baseline": BiasSigmas(0.0872665, 0.588399)})
    source: Optional[str] = None
    sha256: Optional[str] = None

    @property
    def coning_correction(self):
        return self.attitude_integration == "midpoint_coning"

    def with_overrides(self, **changes):
        """A copy with changed fields (the hash is cleared: the result no longer equals the file)."""
        return replace(self, sha256=None, source=f"{self.source} (overridden: {sorted(changes)})", **changes)

    def noise_model_file(self):
        if self.noise_model_path is None:
            return None
        path = Path(self.noise_model_path)
        return path if path.is_absolute() else IMU_ROOT / path

    def metadata(self):
        return {
            "config_id": self.config_id, "config_version": self.config_version, "status": self.status,
            "source": self.source, "sha256": self.sha256,
            "mechanization": {"attitude_integration": self.attitude_integration,
                              "attitude_update": "exact exponential map of the rotation vector, normalized every step",
                              "velocity_integration": "trapezoidal", "position_integration": "trapezoidal",
                              "gravity_m_s2": self.gravity_m_s2, "earth_rotation": "neglected",
                              "transport_rate_coriolis": "neglected (local level frame, about 5 m operating radius)"},
            "integrity": {"max_integration_gap_s": self.max_integration_gap_s,
                          "accel_saturation": self.accel_saturation, "gyro_saturation": self.gyro_saturation,
                          "on_invalid": self.on_invalid},
            "initialization": {"position_m": list(self.initial_position_m),
                               "velocity_m_s": list(self.initial_velocity_m_s),
                               "yaw_deg": math.degrees(self.initial_yaw_rad),
                               "raw_profile_window": {"settings_from_profile": self.raw_window_settings_profile,
                                                      "max_accel_norm_error_m_s2":
                                                          self.raw_window_max_accel_norm_error_m_s2}},
            "covariance": {"enabled": self.covariance_enabled, "noise_model": self.noise_model_path,
                           "initial_velocity_sigma_m_s": self.initial_velocity_sigma_m_s,
                           "initial_bias_sigmas": {k: v.as_dict() for k, v in self.initial_bias_sigmas.items()}},
        }


def file_sha256(path):
    """SHA-256 of a text file with LF line endings (same digest on a Windows and a Linux checkout)."""
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def parse_config(data, source="ins config") -> InsConfig:
    _keys(source, "config", data, {"format", "config_id", "config_version", "status", "description",
                                     "mechanization", "integrity", "initialization", "covariance", "output"},
          required=("format", "config_id", "config_version", "mechanization", "integrity", "initialization",
                    "covariance"))
    if data["format"] != CONFIG_FORMAT:
        _fail(source, f"format must be {CONFIG_FORMAT}")
    m = data["mechanization"]
    _keys(source, "mechanization", m, {"attitude_integration", "velocity_integration", "position_integration",
                                        "gravity_m_s2", "earth_rotation", "quaternion_normalization"},
          required=("attitude_integration", "gravity_m_s2"))
    for name, allowed in (("velocity_integration", ("trapezoidal",)), ("position_integration", ("trapezoidal",)),
                          ("earth_rotation", ("neglected",)), ("quaternion_normalization", ("every_step",))):
        if name in m:
            _choice(source, f"mechanization.{name}", m[name], allowed)
    i = data["integrity"]
    _keys(source, "integrity", i, {"max_integration_gap_s", "accel_saturation", "gyro_saturation", "on_invalid"},
          required=("max_integration_gap_s",))
    n = data["initialization"]
    _keys(source, "initialization", n, {"position_m", "velocity_m_s", "yaw_deg", "raw_profile_window"})
    raw = n.get("raw_profile_window", {})
    _keys(source, "initialization.raw_profile_window", raw, {"settings_from_profile", "max_accel_norm_error_m_s2"})
    c = data["covariance"]
    _keys(source, "covariance", c, {"enabled", "noise_model", "initial"}, required=("enabled",))
    if c["enabled"] not in (True, False):
        _fail(source, "covariance.enabled must be true or false")
    initial = c.get("initial", {})
    _keys(source, "covariance.initial", initial, {"velocity_sigma_m_s", *PROFILE_STATUSES})
    sigmas = {}
    for status in PROFILE_STATUSES:
        entry = initial.get(status, {"gyro_bias_sigma_rad_s": FROM_NOISE_MODEL,
                                     "accel_bias_sigma_m_s2": FROM_NOISE_MODEL})
        _keys(source, f"covariance.initial.{status}", entry, {"gyro_bias_sigma_rad_s", "accel_bias_sigma_m_s2"},
              required=("gyro_bias_sigma_rad_s", "accel_bias_sigma_m_s2"))
        values = []
        for key in ("gyro_bias_sigma_rad_s", "accel_bias_sigma_m_s2"):
            v = entry[key]
            values.append(None if v == FROM_NOISE_MODEL else
                          _num(source, f"covariance.initial.{status}.{key}", v, nonnegative=True))
        sigmas[status] = BiasSigmas(*values)
    if "output" in data:
        _keys(source, "output", data["output"], {"euler_convention"})
        _choice(source, "output.euler_convention", data["output"].get("euler_convention", "ZYX"), ("ZYX",))
    cfg = InsConfig(
        config_id=str(data["config_id"]), config_version=str(data["config_version"]),
        status=str(data.get("status", "baseline")), description=str(data.get("description", "")).strip(),
        attitude_integration=_choice(source, "mechanization.attitude_integration", m["attitude_integration"],
                                     ATTITUDE_METHODS),
        gravity_m_s2=_num(source, "mechanization.gravity_m_s2", m["gravity_m_s2"], positive=True),
        max_integration_gap_s=_num(source, "integrity.max_integration_gap_s", i["max_integration_gap_s"],
                                   positive=True),
        accel_saturation=_choice(source, "integrity.accel_saturation", i.get("accel_saturation", "skip_and_degrade"),
                                 ACCEL_SATURATION_POLICIES),
        gyro_saturation=_choice(source, "integrity.gyro_saturation", i.get("gyro_saturation", "invalidate"),
                                GYRO_SATURATION_POLICIES),
        on_invalid=_choice(source, "integrity.on_invalid", i.get("on_invalid", "stop"), INVALID_POLICIES),
        initial_position_m=_vec3(source, "initialization.position_m", n.get("position_m", [0, 0, 0])),
        initial_velocity_m_s=_vec3(source, "initialization.velocity_m_s", n.get("velocity_m_s", [0, 0, 0])),
        initial_yaw_rad=math.radians(_num(source, "initialization.yaw_deg", n.get("yaw_deg", 0.0))),
        raw_window_settings_profile=str(raw.get("settings_from_profile", "validated_default")),
        raw_window_max_accel_norm_error_m_s2=_num(source, "raw_profile_window.max_accel_norm_error_m_s2",
                                                  raw.get("max_accel_norm_error_m_s2", 1.2), positive=True),
        covariance_enabled=bool(c["enabled"]),
        noise_model_path=c.get("noise_model"),
        initial_velocity_sigma_m_s=_num(source, "covariance.initial.velocity_sigma_m_s",
                                        initial.get("velocity_sigma_m_s", 0.001), nonnegative=True),
        initial_bias_sigmas=sigmas,
        source=source,
    )
    if cfg.max_integration_gap_s < 0.01:
        _fail(source, "integrity.max_integration_gap_s must be at least one nominal period (0.01 s)")
    if cfg.covariance_enabled and not cfg.noise_model_path:
        _fail(source, "covariance.noise_model is required when covariance is enabled")
    return cfg


def load_config(path=DEFAULT_CONFIG) -> InsConfig:
    import yaml
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise InsConfigError(f"{path}: {error}") from None
    cfg = parse_config(data, source=display_path(path))
    return replace(cfg, sha256=file_sha256(path))


def display_path(path):
    """Path relative to the IMU folder when inside it (no machine-specific absolute paths in recorded metadata)."""
    try:
        return Path(path).resolve().relative_to(IMU_ROOT).as_posix()
    except ValueError:
        return str(path)
