"""Calibration profiles: loading, validation and the rules that keep experimental parameters out of the default.

A profile is one YAML file in configs/calibration/profiles/ (format raptor-imu-calibration-profile/1).

Rules enforced here (each violation raises CalibrationConfigError or a subclass):
  * status is baseline, validated or experimental; exactly one profile of the registry is the default, and it is
    validated. An experimental profile is never the default and is only returned with allow_experimental=True.
  * A baseline profile disables every correction.
  * A validated profile may not carry a gyroscope scale other than 1 (the candidate scales are not validated) and may
    not enable temperature compensation.
  * Only the diagonal accelerometer model exists; any cross-axis term is refused (not validated).
  * All numbers are finite and inside physical sanity ranges.
"""
from dataclasses import dataclass, field
import hashlib
import math
from pathlib import Path
from typing import Dict, Optional, Tuple

import yaml

from calibration import temperature
from calibration.errors import CalibrationConfigError, ExperimentalProfileError, UnknownProfileError

IMU_ROOT = Path(__file__).resolve().parent.parent
PROFILES_DIR = IMU_ROOT / "configs" / "calibration" / "profiles"
PROFILE_FORMAT = "raptor-imu-calibration-profile/1"
STATUSES = ("baseline", "validated", "experimental")
AXES = ("x", "y", "z")

ACCEL_BIAS_LIMIT_M_S2 = 2.0      # sanity bound (datasheet zero-g tolerance is 0.59 m/s^2)
SCALE_LIMITS = (0.9, 1.1)        # sanity bound for diagonal scale factors

_TOP_KEYS = {"format", "profile_id", "profile_letter", "config_version", "status", "default", "description", "sensor",
             "gravity_m_s2", "accelerometer", "gyroscope", "temperature_compensation"}
_ACCEL_KEYS = {"model", "bias_correction", "scale_correction", "bias_m_s2", "scale", "cross_axis", "provenance"}
_GYRO_KEYS = {"bias", "scale_correction", "scale", "cross_axis", "provenance"}
_STARTUP_KEYS = {"duration_s", "min_valid_fraction", "max_rejected_fraction", "reject_on_saturation",
                 "max_gyro_std_deg_s", "max_gyro_abs_deviation_deg_s", "max_gyro_bias_magnitude_deg_s",
                 "max_accel_std_m_s2", "max_accel_abs_deviation_m_s2", "max_accel_norm_error_m_s2",
                 "max_gravity_direction_change_deg"}


def _fail(source, message, kind=CalibrationConfigError):
    raise kind(f"{source}: {message}")


def _number(source, name, value, low=None, high=None, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        _fail(source, f"{name} must be a finite number, not {value!r}")
    if positive and value <= 0:
        _fail(source, f"{name} must be positive")
    if (low is not None and value < low) or (high is not None and value > high):
        _fail(source, f"{name} = {value} outside [{low}, {high}]")
    return float(value)


def _flag(source, name, value):
    if value not in (True, False):
        _fail(source, f"{name} must be true or false")
    return bool(value)


def _triple(source, name, value, low=None, high=None) -> Tuple[float, float, float]:
    if not isinstance(value, dict) or set(value) != set(AXES):
        _fail(source, f"{name} must map exactly x, y, z")
    return tuple(_number(source, f"{name}.{a}", value[a], low, high) for a in AXES)


def _keys(source, section, data, allowed):
    if not isinstance(data, dict):
        _fail(source, f"{section} must be a mapping")
    unknown = set(data) - allowed
    if unknown:
        _fail(source, f"{section}: unknown keys {sorted(unknown)}")


@dataclass(frozen=True)
class StartupSettings:
    """Stationarity requirements of the startup gyroscope bias estimate (heuristics; see startup.py)."""
    duration_s: float = 30.0
    min_valid_fraction: float = 0.95
    max_rejected_fraction: float = 0.01
    reject_on_saturation: bool = True
    max_gyro_std_deg_s: float = 0.15
    max_gyro_abs_deviation_deg_s: float = 1.0
    max_gyro_bias_magnitude_deg_s: float = 5.0
    max_accel_std_m_s2: float = 0.05
    max_accel_abs_deviation_m_s2: float = 0.5
    max_accel_norm_error_m_s2: float = 0.15
    max_gravity_direction_change_deg: float = 0.5

    @classmethod
    def from_config(cls, data, source):
        _keys(source, "gyroscope.bias.startup", data, _STARTUP_KEYS)
        values = {}
        for name in _STARTUP_KEYS:
            if name not in data:
                continue
            if name == "reject_on_saturation":
                values[name] = _flag(source, name, data[name])
            elif name in ("min_valid_fraction", "max_rejected_fraction"):
                values[name] = _number(source, name, data[name], 0.0, 1.0)
            else:
                values[name] = _number(source, name, data[name], positive=True)
        settings = cls(**values)
        if settings.duration_s < 1.0:
            _fail(source, "startup duration_s must be at least 1 s")
        return settings

    def as_dict(self):
        return dict(self.__dict__)


@dataclass(frozen=True)
class CalibrationProfile:
    profile_id: str
    profile_letter: str
    config_version: str
    status: str
    default: bool
    description: str
    gravity_m_s2: float
    accel_bias_correction: bool
    accel_scale_correction: bool
    accel_bias_m_s2: Tuple[float, float, float]
    accel_scale: Tuple[float, float, float]
    gyro_bias_method: str
    gyro_scale_correction: bool
    gyro_scale: Tuple[float, float, float]
    startup: Optional[StartupSettings]
    temperature_model: temperature.TemperatureModel
    sensor: Dict = field(default_factory=dict)
    source: Optional[str] = None
    sha256: Optional[str] = None
    raw: Dict = field(default_factory=dict, repr=False, compare=False)

    # Effective parameters: what is actually applied (a disabled correction is the identity).
    @property
    def effective_accel_bias(self):
        return self.accel_bias_m_s2 if self.accel_bias_correction else (0.0, 0.0, 0.0)

    @property
    def effective_accel_scale(self):
        return self.accel_scale if self.accel_scale_correction else (1.0, 1.0, 1.0)

    @property
    def effective_gyro_scale(self):
        return self.gyro_scale if self.gyro_scale_correction else (1.0, 1.0, 1.0)

    @property
    def requires_startup_bias(self):
        return self.gyro_bias_method == "startup_estimate"

    @property
    def is_experimental(self):
        return self.status == "experimental"

    def correct_accel(self, a):
        b, k = self.effective_accel_bias, self.effective_accel_scale
        return ((a[0] - b[0]) / k[0], (a[1] - b[1]) / k[1], (a[2] - b[2]) / k[2])

    def correct_gyro(self, w, bias):
        k = self.effective_gyro_scale
        return ((w[0] - bias[0]) / k[0], (w[1] - bias[1]) / k[1], (w[2] - bias[2]) / k[2])

    def equations(self):
        return {"accelerometer": "a_cal = (a_raw - bias) / scale  (element-wise; diagonal model)",
                "gyroscope": "w_cal = (w_raw - startup_bias) / scale  (element-wise)",
                "units": "m/s^2, rad/s"}

    def metadata(self):
        return {
            "profile_id": self.profile_id, "profile_letter": self.profile_letter,
            "config_version": self.config_version, "status": self.status, "default": self.default,
            "source": self.source, "sha256": self.sha256, "equations": self.equations(),
            "gravity_m_s2": self.gravity_m_s2,
            "accelerometer": {"model": "diagonal", "bias_correction": self.accel_bias_correction,
                              "scale_correction": self.accel_scale_correction,
                              "bias_m_s2": list(self.effective_accel_bias), "scale": list(self.effective_accel_scale),
                              "cross_axis": "none"},
            "gyroscope": {"bias_method": self.gyro_bias_method, "scale_correction": self.gyro_scale_correction,
                          "scale": list(self.effective_gyro_scale), "cross_axis": "none",
                          "startup": self.startup.as_dict() if self.startup else None},
            "temperature_compensation": self.temperature_model.metadata(),
            "sensor": self.sensor,
        }


def file_sha256(path):
    """SHA-256 of a text file with line endings normalized to LF (same digest on Windows and on the Pi)."""
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def parse_profile(data, source="profile") -> CalibrationProfile:
    """Validate a profile mapping and build the profile. Raises CalibrationConfigError on any rule violation."""
    _keys(source, "profile", data, _TOP_KEYS)
    if data.get("format") != PROFILE_FORMAT:
        _fail(source, f"format must be {PROFILE_FORMAT}")
    for name in ("profile_id", "config_version", "status"):
        if not isinstance(data.get(name), str) or not data[name].strip():
            _fail(source, f"{name} must be a non-empty string")
    status = data["status"]
    if status not in STATUSES:
        _fail(source, f"status must be one of {STATUSES}, not {status!r}")
    default = _flag(source, "default", data.get("default", False))
    if default and status != "validated":
        _fail(source, f"only a validated profile may be the default (this one is {status})")
    gravity = _number(source, "gravity_m_s2", data.get("gravity_m_s2"), 9.7, 9.9)

    acc = data.get("accelerometer")
    _keys(source, "accelerometer", acc, _ACCEL_KEYS)
    if acc.get("model") != "diagonal":
        _fail(source, f"accelerometer.model {acc.get('model')!r} unsupported: only 'diagonal' exists")
    if acc.get("cross_axis", "none") != "none":
        _fail(source, "accelerometer cross-axis calibration is not validated and is not supported")
    acc_bias_on = _flag(source, "accelerometer.bias_correction", acc.get("bias_correction"))
    acc_scale_on = _flag(source, "accelerometer.scale_correction", acc.get("scale_correction"))
    acc_bias = _triple(source, "accelerometer.bias_m_s2", acc.get("bias_m_s2"), -ACCEL_BIAS_LIMIT_M_S2,
                       ACCEL_BIAS_LIMIT_M_S2)
    acc_scale = _triple(source, "accelerometer.scale", acc.get("scale"), *SCALE_LIMITS)

    gyr = data.get("gyroscope")
    _keys(source, "gyroscope", gyr, _GYRO_KEYS)
    if gyr.get("cross_axis", "none") != "none":
        _fail(source, "gyroscope cross-axis / misalignment calibration is not validated and is not supported")
    bias_cfg = gyr.get("bias")
    if not isinstance(bias_cfg, dict):
        _fail(source, "gyroscope.bias must be a mapping")
    method = bias_cfg.get("method")
    if method not in ("none", "startup_estimate"):
        _fail(source, f"gyroscope.bias.method must be none or startup_estimate, not {method!r}")
    _keys(source, "gyroscope.bias", bias_cfg, {"method", "startup"})
    startup = None
    if method == "startup_estimate":
        startup = StartupSettings.from_config(bias_cfg.get("startup") or {}, source)
    elif bias_cfg.get("startup"):
        _fail(source, "gyroscope.bias.startup given but method is none")
    gyro_scale_on = _flag(source, "gyroscope.scale_correction", gyr.get("scale_correction"))
    gyro_scale = _triple(source, "gyroscope.scale", gyr.get("scale"), *SCALE_LIMITS)

    temp_model = temperature.build(data.get("temperature_compensation"), status)

    if status == "baseline" and (acc_bias_on or acc_scale_on or method != "none" or gyro_scale_on
                                 or not isinstance(temp_model, temperature.NoTemperatureCompensation)):
        _fail(source, "a baseline profile must disable every correction")
    if status == "validated" and gyro_scale_on and any(k != 1.0 for k in gyro_scale):
        _fail(source, "a validated profile cannot apply a gyroscope scale other than 1: no gyroscope scale factor "
                      "has been validated (use an experimental profile)")
    if status == "validated" and not gyro_scale_on and any(k != 1.0 for k in gyro_scale):
        _fail(source, "a validated profile lists non-unity gyroscope scales; keep them in an experimental profile")

    return CalibrationProfile(
        profile_id=data["profile_id"].strip(), profile_letter=str(data.get("profile_letter", "")).strip(),
        config_version=data["config_version"], status=status, default=default,
        description=" ".join(str(data.get("description", "")).split()), gravity_m_s2=gravity,
        accel_bias_correction=acc_bias_on, accel_scale_correction=acc_scale_on, accel_bias_m_s2=acc_bias,
        accel_scale=acc_scale, gyro_bias_method=method, gyro_scale_correction=gyro_scale_on, gyro_scale=gyro_scale,
        startup=startup, temperature_model=temp_model, sensor=dict(data.get("sensor") or {}), source=source,
        raw=data)


def load_profile_file(path) -> CalibrationProfile:
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise CalibrationConfigError(f"{path}: {error}") from None
    profile = parse_profile(data, source=_display(path))
    if path.parent.resolve() == PROFILES_DIR.resolve() and profile.profile_id != path.stem:
        raise CalibrationConfigError(f"{path.name}: profile_id {profile.profile_id!r} must equal the file name")
    return _with_digest(profile, path)


def _with_digest(profile, path):
    from dataclasses import replace
    return replace(profile, sha256=file_sha256(path))


def _display(path):
    try:
        return Path(path).resolve().relative_to(IMU_ROOT).as_posix()
    except ValueError:
        return str(path)


def registry(profiles_dir=None) -> Dict[str, CalibrationProfile]:
    """Every profile in the directory, validated individually and as a set (exactly one validated default)."""
    folder = Path(profiles_dir) if profiles_dir else PROFILES_DIR
    profiles = {}
    for path in sorted(folder.glob("*.yaml")):
        p = load_profile_file(path)
        if p.profile_id in profiles:
            raise CalibrationConfigError(f"duplicate profile_id {p.profile_id!r}")
        profiles[p.profile_id] = p
    defaults = [p.profile_id for p in profiles.values() if p.default]
    if len(defaults) != 1:
        raise CalibrationConfigError(f"{_display(folder)}: exactly one default profile required, found {defaults}")
    letters = [p.profile_letter for p in profiles.values() if p.profile_letter]
    if len(letters) != len(set(letters)):
        raise CalibrationConfigError("duplicate profile_letter in the registry")
    return profiles


def default_profile(profiles_dir=None) -> CalibrationProfile:
    return next(p for p in registry(profiles_dir).values() if p.default)


def load_profile(name=None, allow_experimental=False, profiles_dir=None) -> CalibrationProfile:
    """Profile by id, by letter (A/B/C) or by YAML path; the default profile when name is None.

    An experimental profile is returned only with allow_experimental=True (explicit selection)."""
    if name is None:
        return default_profile(profiles_dir)
    candidate = Path(name)
    if candidate.suffix in (".yaml", ".yml") and candidate.exists():
        profile = load_profile_file(candidate)
    else:
        profiles = registry(profiles_dir)
        matches = [p for p in profiles.values() if name in (p.profile_id, p.profile_letter)]
        if not matches:
            known = ", ".join(f"{p.profile_letter}={p.profile_id}" for p in profiles.values())
            raise UnknownProfileError(f"unknown calibration profile {name!r}; known: {known}")
        profile = matches[0]
    if profile.is_experimental and not allow_experimental:
        raise ExperimentalProfileError(
            f"profile {profile.profile_id!r} is experimental; select it explicitly with allow_experimental=True "
            "(command line: --allow-experimental)")
    return profile
