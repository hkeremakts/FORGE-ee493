"""Configuration of the ZUPT/ZARU error-state INS (configs/ins/zupt_zaru_ins.yaml): strict loading and validation.

Standard library + PyYAML. The aided configuration references the S1 baseline configuration (mechanization,
integrity policy, initialization, noise model, initial covariance), which is loaded unchanged, so the propagation of
every mode is the baseline propagation. Unknown keys, unknown choices and non-finite values are refused before any
data are processed.
"""
from dataclasses import dataclass, field, replace
import math
from pathlib import Path
from typing import Dict, Optional

from algorithms.baseline_ins.config import (IMU_ROOT, InsConfig, InsConfigError, display_path, file_sha256,
                                            load_config as load_base_config)

DEFAULT_CONFIG = IMU_ROOT / "configs" / "ins" / "zupt_zaru_ins.yaml"
CONFIG_FORMAT = "raptor-imu-aided-ins-config/1"
DEG = math.pi / 180.0

MODES = ("baseline", "zupt", "zaru", "combined")
MODE_UPDATES = {"baseline": (False, False), "zupt": (True, False), "zaru": (False, True), "combined": (True, True)}
DETECTOR_MODES = ("gyro", "accel", "combined")
NORM_REFERENCES = ("gravity", "startup")
ZUPT_METHODS = ("kalman", "hard_reset_ablation")
STATE_TREATMENT = ("estimate", "consider")
# Statistic name -> (YAML key, factor to SI). Config values are in deg/s for rates for readability.
STATISTICS = {
    "gyro_rms": ("gyro_rms_deg_s", DEG),
    "gyro_axis_std": ("gyro_axis_std_deg_s", DEG),
    "accel_norm_dev": ("accel_norm_deviation_m_s2", 1.0),
    "accel_axis_std": ("accel_axis_std_m_s2", 1.0),
    "motion_energy": ("motion_energy", 1.0),
}
MODE_TESTS = {"gyro": ("gyro_rms", "gyro_axis_std"),
              "accel": ("accel_norm_dev", "accel_axis_std"),
              "combined": ("gyro_rms", "gyro_axis_std", "accel_norm_dev", "accel_axis_std", "motion_energy")}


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


def _num(source, name, value, positive=False, nonnegative=False, minimum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        _fail(source, f"{name} must be a finite number, not {value!r}")
    if positive and value <= 0:
        _fail(source, f"{name} must be positive")
    if nonnegative and value < 0:
        _fail(source, f"{name} must not be negative")
    if minimum is not None and value < minimum:
        _fail(source, f"{name} must be at least {minimum}")
    return float(value)


def _choice(source, name, value, options):
    if value not in options:
        _fail(source, f"{name} must be one of {list(options)}, not {value!r}")
    return value


def _flag(source, name, value):
    if value not in (True, False):
        _fail(source, f"{name} must be true or false")
    return bool(value)


@dataclass(frozen=True)
class DetectorConfig:
    """Causal rolling-window stationary detector. Thresholds in SI units (rad/s, m/s^2, energy dimensionless)."""
    mode: str = "combined"
    window_s: float = 0.5
    min_stationary_s: float = 0.3
    exit_factor: float = 1.5
    entry: Dict[str, float] = field(default_factory=dict)
    instant_gyro_rad_s: float = 1.0 * DEG
    instant_accel_norm_dev_m_s2: float = 0.2
    instant_consecutive: int = 2
    # Exit-only tests against the specific-force reference captured at the stationary entry (None: disabled)
    exit_accel_change_m_s2: Optional[float] = None
    instant_accel_change_m_s2: Optional[float] = None
    energy_gyro_sigma_rad_s: Optional[float] = None    # None: from the noise model (rms of the per-sample sigmas)
    energy_accel_sigma_m_s2: Optional[float] = None
    reset_on_gap: bool = True
    # Stage S3.2 refinements (off by default: the S2 configuration and results are unchanged; detector.py docstring)
    norm_reference: str = "gravity"                     # gravity | startup (|mean f| of the INS startup window)
    reference_tau_s: Optional[float] = None             # f_ref low-pass time constant while STATIONARY (None: fixed)
    reference_max_drift_m_s2: Optional[float] = None    # bound on |f_ref - f_ref(entry)| (None: unbounded)

    @property
    def tests(self):
        return MODE_TESTS[self.mode]

    def exit(self, name):
        return self.entry[name] * self.exit_factor

    def as_dict(self):
        def show(name, value):
            key, factor = STATISTICS[name]
            return key, value / factor
        return {"mode": self.mode, "tests": list(self.tests), "window_s": self.window_s,
                "min_stationary_s": self.min_stationary_s, "exit_factor": self.exit_factor,
                "entry_thresholds": dict(show(n, v) for n, v in self.entry.items()),
                "exit_thresholds": dict(show(n, self.exit(n)) for n in self.entry),
                "exit_tests": {"accel_change_m_s2": self.exit_accel_change_m_s2,
                               "definition": "|window mean f - f_ref|, f_ref = window mean at the stationary entry"},
                "instant_exit": {"gyro_deg_s": self.instant_gyro_rad_s / DEG,
                                 "accel_norm_deviation_m_s2": self.instant_accel_norm_dev_m_s2,
                                 "accel_change_m_s2": self.instant_accel_change_m_s2,
                                 "consecutive_samples": self.instant_consecutive},
                "energy_normalization": {"gyro_sigma_rad_s": self.energy_gyro_sigma_rad_s,
                                         "accel_sigma_m_s2": self.energy_accel_sigma_m_s2},
                "reset_on_gap": self.reset_on_gap,
                "norm_reference": self.norm_reference,
                "reference_adaptation": {"tau_s": self.reference_tau_s,
                                         "max_drift_m_s2": self.reference_max_drift_m_s2},
                "score": "max over the enabled tests of statistic / entry threshold (heuristic, NOT a probability)"}


@dataclass(frozen=True)
class ZuptConfig:
    method: str = "kalman"
    update_interval_s: float = 0.1
    sigma_m_s: float = 0.01
    correlation_time_s: float = 0.1
    gate_chi2: Optional[float] = 21.108
    # Divergence recovery: after this many seconds of consecutive gate rejections inside ONE stationary interval the
    # velocity covariance is inflated by diag(r^2) and the update retried (None: disabled; see eskf.inflate_velocity)
    recovery_after_s: Optional[float] = 1.0

    def inflation(self, interval_s):
        """R inflation for correlated pseudo-measurement errors: max(1, tau / update interval)."""
        return max(1.0, self.correlation_time_s / interval_s) if interval_s > 0 else 1.0

    def as_dict(self):
        return {"method": self.method, "update_interval_s": self.update_interval_s, "sigma_m_s": self.sigma_m_s,
                "correlation_time_s": self.correlation_time_s, "gate_chi2_3dof": self.gate_chi2,
                "recovery_after_s": self.recovery_after_s,
                "hard_reset_is_ablation": self.method == "hard_reset_ablation"}


@dataclass(frozen=True)
class ZaruConfig:
    window_s: float = 1.0
    sigma_floor_rad_s: float = 7.3e-5
    gate_chi2: Optional[float] = 21.108

    def as_dict(self):
        return {"window_s": self.window_s, "sigma_floor_rad_s": self.sigma_floor_rad_s,
                "gate_chi2_3dof": self.gate_chi2,
                "measurement": "mean calibrated body rate over a non-overlapping window (before the residual bias "
                               "correction); R = Sg / T + floor^2"}


@dataclass(frozen=True)
class AidedConfig:
    base: InsConfig
    config_id: str = "zupt_zaru_ins_stage2"
    config_version: str = "1.0.0"
    status: str = "candidate"
    description: str = ""
    mode: str = "combined"
    detector: DetectorConfig = field(default_factory=DetectorConfig)
    zupt: ZuptConfig = field(default_factory=ZuptConfig)
    zaru: ZaruConfig = field(default_factory=ZaruConfig)
    gyro_bias: str = "estimate"
    accel_bias: str = "estimate"
    source: Optional[str] = None
    sha256: Optional[str] = None
    base_source: Optional[str] = None

    @property
    def zupt_enabled(self):
        return MODE_UPDATES[self.mode][0]

    @property
    def zaru_enabled(self):
        return MODE_UPDATES[self.mode][1]

    @property
    def aided(self):
        return self.zupt_enabled or self.zaru_enabled

    @property
    def covariance_enabled(self):
        """Measurement updates need the covariance; the baseline mode follows the S1 configuration."""
        return True if self.aided else self.base.covariance_enabled

    def with_mode(self, mode):
        _choice("mode override", "mode", mode, MODES)
        return replace(self, mode=mode)

    def with_overrides(self, **changes):
        """A copy with changed fields; the hash is cleared (the result no longer equals the file)."""
        return replace(self, sha256=None, source=f"{self.source} (overridden: {sorted(changes)})", **changes)

    def metadata(self):
        return {"config_id": self.config_id, "config_version": self.config_version, "status": self.status,
                "source": self.source, "sha256": self.sha256, "mode": self.mode,
                "updates": {"zupt": self.zupt_enabled, "zaru": self.zaru_enabled},
                "detector": self.detector.as_dict(), "zupt": self.zupt.as_dict(), "zaru": self.zaru.as_dict(),
                "estimation": {"gyro_bias": self.gyro_bias, "accel_bias": self.accel_bias,
                               "consider": "Schmidt consider state: kept in P, never corrected (gain row = 0)"},
                "base": self.base.metadata()}


def _detector(source, d, period_s=0.01):
    _keys(source, "detector", d, {"mode", "window_s", "min_stationary_s", "exit_factor", "entry_thresholds",
                                  "exit_tests", "instant_exit", "energy_normalization", "reset_on_gap",
                                  "norm_reference"},
          required=("mode", "window_s", "min_stationary_s", "exit_factor", "entry_thresholds"))
    mode = _choice(source, "detector.mode", d["mode"], DETECTOR_MODES)
    thr = d["entry_thresholds"]
    keys = {v[0]: k for k, v in STATISTICS.items()}
    _keys(source, "detector.entry_thresholds", thr, set(keys), required=tuple(STATISTICS[n][0]
                                                                              for n in MODE_TESTS[mode]))
    entry = {keys[k]: _num(source, f"detector.entry_thresholds.{k}", v, positive=True) * STATISTICS[keys[k]][1]
             for k, v in thr.items()}
    inst = d.get("instant_exit", {})
    _keys(source, "detector.instant_exit", inst, {"gyro_deg_s", "accel_norm_deviation_m_s2", "accel_change_m_s2",
                                                  "consecutive_samples"})
    ex = d.get("exit_tests", {})
    _keys(source, "detector.exit_tests", ex, {"accel_change_m_s2", "reference_tau_s", "reference_max_drift_m_s2"})

    def optional(section, data, key):
        v = data.get(key)
        return None if v in (None, "off") else _num(source, f"detector.{section}.{key}", v, positive=True)
    en = d.get("energy_normalization", {})
    _keys(source, "detector.energy_normalization", en, {"gyro_sigma_rad_s", "accel_sigma_m_s2"})

    def sigma(key):
        v = en.get(key, "noise_model")
        return None if v == "noise_model" else _num(source, f"detector.energy_normalization.{key}", v, positive=True)
    consecutive = inst.get("consecutive_samples", 2)
    if isinstance(consecutive, bool) or not isinstance(consecutive, int) or consecutive < 1:
        _fail(source, "detector.instant_exit.consecutive_samples must be an integer >= 1")
    cfg = DetectorConfig(
        mode=mode, window_s=_num(source, "detector.window_s", d["window_s"], minimum=2 * period_s),
        min_stationary_s=_num(source, "detector.min_stationary_s", d["min_stationary_s"], nonnegative=True),
        exit_factor=_num(source, "detector.exit_factor", d["exit_factor"], minimum=1.0),
        entry=entry,
        instant_gyro_rad_s=_num(source, "detector.instant_exit.gyro_deg_s", inst.get("gyro_deg_s", 1.0),
                                positive=True) * DEG,
        instant_accel_norm_dev_m_s2=_num(source, "detector.instant_exit.accel_norm_deviation_m_s2",
                                         inst.get("accel_norm_deviation_m_s2", 0.2), positive=True),
        instant_consecutive=consecutive,
        exit_accel_change_m_s2=optional("exit_tests", ex, "accel_change_m_s2"),
        instant_accel_change_m_s2=optional("instant_exit", inst, "accel_change_m_s2"),
        energy_gyro_sigma_rad_s=sigma("gyro_sigma_rad_s"), energy_accel_sigma_m_s2=sigma("accel_sigma_m_s2"),
        reset_on_gap=_flag(source, "detector.reset_on_gap", d.get("reset_on_gap", True)),
        norm_reference=_choice(source, "detector.norm_reference", d.get("norm_reference", "gravity"),
                               NORM_REFERENCES),
        reference_tau_s=optional("exit_tests", ex, "reference_tau_s"),
        reference_max_drift_m_s2=optional("exit_tests", ex, "reference_max_drift_m_s2"))
    return cfg


def _gate(source, name, value):
    if value is None or value == "off":
        return None
    return _num(source, name, value, positive=True)


def parse_config(data, source="aided ins config", base: Optional[InsConfig] = None) -> AidedConfig:
    _keys(source, "config", data, {"format", "config_id", "config_version", "status", "description", "base_config",
                                   "mode", "detector", "zupt", "zaru", "estimation"},
          required=("format", "config_id", "config_version", "base_config", "mode", "detector", "zupt", "zaru"))
    if data["format"] != CONFIG_FORMAT:
        _fail(source, f"format must be {CONFIG_FORMAT}")
    mode = _choice(source, "mode", data["mode"], MODES)
    det = _detector(source, data["detector"])
    z = data["zupt"]
    _keys(source, "zupt", z, {"method", "update_interval_s", "sigma_m_s", "correlation_time_s", "gate_chi2",
                              "recovery_after_s"},
          required=("update_interval_s", "sigma_m_s"))
    zupt = ZuptConfig(method=_choice(source, "zupt.method", z.get("method", "kalman"), ZUPT_METHODS),
                      update_interval_s=_num(source, "zupt.update_interval_s", z["update_interval_s"], minimum=0.01),
                      sigma_m_s=_num(source, "zupt.sigma_m_s", z["sigma_m_s"], positive=True),
                      correlation_time_s=_num(source, "zupt.correlation_time_s", z.get("correlation_time_s", 0.0),
                                              nonnegative=True),
                      gate_chi2=_gate(source, "zupt.gate_chi2", z.get("gate_chi2", 21.108)),
                      recovery_after_s=(None if z.get("recovery_after_s") in (None, "off") else
                                        _num(source, "zupt.recovery_after_s", z["recovery_after_s"], positive=True)))
    r = data["zaru"]
    _keys(source, "zaru", r, {"window_s", "sigma_floor_rad_s", "gate_chi2"}, required=("window_s",))
    zaru = ZaruConfig(window_s=_num(source, "zaru.window_s", r["window_s"], minimum=0.01),
                      sigma_floor_rad_s=_num(source, "zaru.sigma_floor_rad_s", r.get("sigma_floor_rad_s", 0.0),
                                             nonnegative=True),
                      gate_chi2=_gate(source, "zaru.gate_chi2", r.get("gate_chi2", 21.108)))
    est = data.get("estimation", {})
    _keys(source, "estimation", est, {"gyro_bias", "accel_bias"})
    base_path = Path(data["base_config"])
    if not base_path.is_absolute():
        base_path = IMU_ROOT / base_path
    if base is None:
        base = load_base_config(base_path)
    cfg = AidedConfig(
        base=base, config_id=str(data["config_id"]), config_version=str(data["config_version"]),
        status=str(data.get("status", "candidate")), description=str(data.get("description", "")).strip(),
        mode=mode, detector=det, zupt=zupt, zaru=zaru,
        gyro_bias=_choice(source, "estimation.gyro_bias", est.get("gyro_bias", "estimate"), STATE_TREATMENT),
        accel_bias=_choice(source, "estimation.accel_bias", est.get("accel_bias", "estimate"), STATE_TREATMENT),
        source=source, base_source=display_path(base_path))
    validate(cfg, source)
    return cfg


def validate(cfg: AidedConfig, source="aided ins config"):
    if cfg.zaru_enabled and cfg.detector.mode == "accel":
        _fail(source, "ZARU needs a detector that tests the angular rate (mode gyro or combined): an accelerometer-only "
                      "detector classifies a rotation in place as stationary, and ZARU would absorb the rotation into "
                      "the gyro bias")
    if cfg.aided and not cfg.base.noise_model_path:
        _fail(source, "measurement updates need the covariance and the noise model of the base configuration")
    if cfg.detector.instant_consecutive < 1:
        _fail(source, "detector.instant_exit.consecutive_samples must be >= 1")
    return cfg


def load_config(path=DEFAULT_CONFIG, mode=None) -> AidedConfig:
    import yaml
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise InsConfigError(f"{path}: {error}") from None
    cfg = replace(parse_config(data, source=display_path(path)), sha256=file_sha256(path))
    return cfg.with_mode(mode) if mode else cfg
