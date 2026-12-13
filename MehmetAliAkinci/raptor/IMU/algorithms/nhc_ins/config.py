"""Configuration of the NHC-aided error-state INS (configs/ins/nhc_ins.yaml): strict loading and validation.

The NHC configuration references the S2 aided configuration (detector, ZUPT, ZARU, bias treatment), which in turn
references the S1 baseline (propagation, integrity, initialization, noise model, initial covariance). Both are loaded
unchanged; the NHC mode only selects which S2 updates run and whether the NHC update runs. The optional `detector`
section applies the S3.2 detector refinements (startup norm reference, bounded f_ref adaptation) on top of the S2
detector; without it the detector is exactly the S2 detector.
"""
from dataclasses import dataclass, field, replace
import math
from pathlib import Path
from statistics import NormalDist
from typing import Optional, Tuple

from algorithms.baseline_ins.config import IMU_ROOT, InsConfigError, display_path, file_sha256
from algorithms.zupt_zaru_ins.config import (NORM_REFERENCES, AidedConfig, _choice, _fail, _flag, _keys, _num,
                                             load_config as load_aided_config)
from algorithms.nhc_ins.measurement import LATERAL, VERTICAL

DEFAULT_CONFIG = IMU_ROOT / "configs" / "ins" / "nhc_ins.yaml"
CONFIG_FORMAT = "raptor-imu-nhc-ins-config/1"
DEG = math.pi / 180.0

# mode -> (S2 aided mode, NHC enabled). The S2 modes keep their S2 meaning (NHC disabled: output equals S2).
MODES = {"baseline": ("baseline", False), "zupt": ("zupt", False), "zaru": ("zaru", False),
         "combined": ("combined", False),
         "nhc": ("baseline", True), "nhc_zupt": ("zupt", True), "nhc_zaru": ("zaru", True),
         "nhc_zupt_zaru": ("combined", True)}
NHC_MODES = tuple(m for m, (_, on) in MODES.items() if on)
# always: every due epoch | defer_to_zupt: skipped while the detector reports STATIONARY and ZUPT is enabled (ZUPT
# already constrains the full velocity there; applying both would count the same stop twice)
SCHEDULES = ("always", "defer_to_zupt")


def chi2_quantile(probability, dof):
    """Chi-square quantile for 1 or 2 degrees of freedom (closed form; standard library only)."""
    if dof == 1:
        return NormalDist().inv_cdf(0.5 * (1.0 + probability)) ** 2
    if dof == 2:
        return -2.0 * math.log(1.0 - probability)
    raise ValueError("NHC measurements have 1 or 2 degrees of freedom")


@dataclass(frozen=True)
class NhcConfig:
    """NHC pseudo-measurement settings (SI units)."""
    lateral: bool = True
    vertical: bool = True
    sigma_lateral_m_s: float = 0.05
    sigma_vertical_m_s: float = 0.05
    update_interval_s: float = 0.1
    correlation_time_s: float = 0.1
    gate_probability: Optional[float] = 0.9999
    lever_arm_m: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    schedule: str = "defer_to_zupt"
    # Causal validity checks on the current sample (None: disabled)
    max_yaw_rate_rad_s: Optional[float] = 90.0 * DEG
    max_roll_pitch_rate_rad_s: Optional[float] = 20.0 * DEG
    max_accel_norm_deviation_m_s2: Optional[float] = 2.0
    # Hysteresis of the validity checks: after a failing check, NHC stays off for this long (minimum-duration window;
    # an impact or slip episode lasts longer than the single sample that tripped the check). 0: no hold-off
    validity_holdoff_s: float = 0.0
    # Causal innovation-based covariance matching (navigator.InnovationAdaptiveCovariance); off: constant R
    adaptive: bool = False
    adaptive_window_epochs: int = 20
    adaptive_max_scale: float = 25.0

    @property
    def axes(self):
        return tuple(a for a, on in ((LATERAL, self.lateral), (VERTICAL, self.vertical)) if on)

    def sigmas(self):
        return tuple(s for s, on in ((self.sigma_lateral_m_s, self.lateral), (self.sigma_vertical_m_s, self.vertical))
                     if on)

    def inflation(self, interval_s):
        """R inflation for time-correlated constraint violations: max(1, tau / update interval)."""
        return max(1.0, self.correlation_time_s / interval_s) if interval_s > 0 else 1.0

    def gate(self, dof):
        return None if self.gate_probability is None else chi2_quantile(self.gate_probability, dof)

    def as_dict(self):
        def deg(x):
            return None if x is None else x / DEG
        return {"lateral": {"enabled": self.lateral, "sigma_m_s": self.sigma_lateral_m_s},
                "vertical": {"enabled": self.vertical, "sigma_m_s": self.sigma_vertical_m_s},
                "update_interval_s": self.update_interval_s, "correlation_time_s": self.correlation_time_s,
                "gate_probability": self.gate_probability,
                "gate_chi2": {"1dof": self.gate(1), "2dof": self.gate(2)},
                "lever_arm_m": list(self.lever_arm_m), "schedule": self.schedule,
                "adaptive_covariance": {"enabled": self.adaptive, "window_epochs": self.adaptive_window_epochs,
                                        "max_scale": self.adaptive_max_scale,
                                        "method": "R_i = clip(mean over the last epochs of r_i^2 - (H P H^T)_ii, "
                                                  "R0_i, max_scale R0_i), applied to the NEXT epoch (causal)"},
                "validity": {"max_yaw_rate_deg_s": deg(self.max_yaw_rate_rad_s),
                             "max_roll_pitch_rate_deg_s": deg(self.max_roll_pitch_rate_rad_s),
                             "max_accel_norm_deviation_m_s2": self.max_accel_norm_deviation_m_s2,
                             "holdoff_s": self.validity_holdoff_s},
                "assumptions": "body frame = vehicle frame (x forward, y left, z up) through the S1 mounting; identity "
                               "mounting and the lever arm are UNVERIFIED experimental assumptions"}


@dataclass(frozen=True)
class NhcInsConfig:
    aided: AidedConfig
    nhc: NhcConfig = field(default_factory=NhcConfig)
    mode: str = "nhc_zupt_zaru"
    config_id: str = "nhc_ins_stage3"
    config_version: str = "0.1.0"
    status: str = "experimental"
    description: str = ""
    source: Optional[str] = None
    sha256: Optional[str] = None
    aided_source: Optional[str] = None
    detector_overrides: dict = field(default_factory=dict)
    # ZUPT policy in the NHC modes (S3.2): recovery override of the S2 ZUPT and a speed guard (navigator._zupt)
    zupt_overrides: dict = field(default_factory=dict)
    zupt_speed_guard_m_s: Optional[float] = None
    zupt_speed_guard_max_s: Optional[float] = None    # guard active only in the first T s of a stationary interval

    @property
    def nhc_enabled(self):
        return MODES[self.mode][1]

    @property
    def base(self):
        return self.aided.base

    def with_mode(self, mode):
        _choice("mode override", "mode", mode, tuple(MODES))
        return replace(self, mode=mode, aided=self.aided.with_mode(MODES[mode][0]))

    def with_nhc(self, **changes):
        """A copy with changed NHC fields; the hash is cleared (the result no longer equals the file)."""
        cfg = replace(self, nhc=replace(self.nhc, **changes), sha256=None,
                      source=f"{self.source} (nhc overridden: {sorted(changes)})")
        return validate(cfg, cfg.source)

    def with_zupt(self, speed_guard_m_s="keep", speed_guard_max_s="keep", **changes):
        """A copy with a changed ZUPT policy: speed_guard_m_s (None: off), speed_guard_max_s (None: unlimited) and S2
        ZUPT fields (e.g. recovery_after_s=None); the hash is cleared."""
        cfg = self
        if speed_guard_max_s != "keep":
            cfg = replace(cfg, zupt_speed_guard_max_s=speed_guard_max_s)
        if changes:
            aided = replace(self.aided, zupt=replace(self.aided.zupt, **changes), sha256=None)
            cfg = replace(cfg, aided=aided, zupt_overrides=dict(self.zupt_overrides, **changes))
        if speed_guard_m_s != "keep":
            cfg = replace(cfg, zupt_speed_guard_m_s=speed_guard_m_s)
        return replace(cfg, sha256=None, source=f"{self.source} (zupt overridden)")

    def with_detector(self, **changes):
        """A copy with changed S2 detector fields (e.g. norm_reference); the hash is cleared."""
        aided = replace(self.aided, detector=replace(self.aided.detector, **changes), sha256=None)
        return replace(self, aided=aided, sha256=None, detector_overrides=dict(self.detector_overrides, **changes),
                       source=f"{self.source} (detector overridden: {sorted(changes)})")

    def metadata(self):
        return {"config_id": self.config_id, "config_version": self.config_version, "status": self.status,
                "source": self.source, "sha256": self.sha256, "mode": self.mode,
                "updates": {"nhc": self.nhc_enabled, "zupt": self.aided.zupt_enabled, "zaru": self.aided.zaru_enabled},
                "nhc": self.nhc.as_dict(), "detector_overrides": dict(self.detector_overrides),
                "zupt_policy": {"overrides_of_s2_zupt": dict(self.zupt_overrides),
                                "speed_guard_m_s": self.zupt_speed_guard_m_s,
                                "speed_guard_max_s": self.zupt_speed_guard_max_s,
                                "speed_guard": "NHC modes only: a due ZUPT is skipped (skip:speed_guard) while the "
                                               "estimated speed |v_N| exceeds the guard; the S2 recovery counter is "
                                               "not advanced; after speed_guard_max_s of continuous STATIONARY the "
                                               "guard releases and the S2 policy (gate + recovery) applies, so a real "
                                               "stop with a large velocity error is not locked out"},
                "aided": self.aided.metadata()}


def _optional(source, name, value, factor=1.0):
    return None if value in (None, "off") else _num(source, name, value, positive=True) * factor


def _nhc(source, d):
    _keys(source, "nhc", d, {"lateral", "vertical", "update_interval_s", "correlation_time_s", "gate_probability",
                             "lever_arm_m", "schedule", "validity", "adaptive"},
          required=("lateral", "vertical", "update_interval_s"))
    axis = {}
    for name in ("lateral", "vertical"):
        a = d[name]
        _keys(source, f"nhc.{name}", a, {"enabled", "sigma_m_s"}, required=("enabled", "sigma_m_s"))
        axis[name] = (_flag(source, f"nhc.{name}.enabled", a["enabled"]),
                      _num(source, f"nhc.{name}.sigma_m_s", a["sigma_m_s"], positive=True))
    gp = d.get("gate_probability", 0.9999)
    if gp not in (None, "off"):
        gp = _num(source, "nhc.gate_probability", gp, positive=True)
        if gp >= 1.0:
            _fail(source, "nhc.gate_probability must be below 1")
    else:
        gp = None
    lever = d.get("lever_arm_m", [0.0, 0.0, 0.0])
    if not isinstance(lever, (list, tuple)) or len(lever) != 3:
        _fail(source, "nhc.lever_arm_m must be a list of three numbers (m, body frame)")
    lever = tuple(_num(source, "nhc.lever_arm_m", x) for x in lever)
    ad = d.get("adaptive", {})
    _keys(source, "nhc.adaptive", ad, {"enabled", "window_epochs", "max_scale"})
    window = ad.get("window_epochs", 20)
    if isinstance(window, bool) or not isinstance(window, int) or window < 2:
        _fail(source, "nhc.adaptive.window_epochs must be an integer >= 2")
    v = d.get("validity", {})
    _keys(source, "nhc.validity", v, {"max_yaw_rate_deg_s", "max_roll_pitch_rate_deg_s",
                                      "max_accel_norm_deviation_m_s2", "holdoff_s"})
    return NhcConfig(
        lateral=axis["lateral"][0], sigma_lateral_m_s=axis["lateral"][1],
        vertical=axis["vertical"][0], sigma_vertical_m_s=axis["vertical"][1],
        update_interval_s=_num(source, "nhc.update_interval_s", d["update_interval_s"], minimum=0.01),
        correlation_time_s=_num(source, "nhc.correlation_time_s", d.get("correlation_time_s", 0.0), nonnegative=True),
        gate_probability=gp, lever_arm_m=lever,
        schedule=_choice(source, "nhc.schedule", d.get("schedule", "defer_to_zupt"), SCHEDULES),
        max_yaw_rate_rad_s=_optional(source, "nhc.validity.max_yaw_rate_deg_s",
                                     v.get("max_yaw_rate_deg_s"), DEG),
        max_roll_pitch_rate_rad_s=_optional(source, "nhc.validity.max_roll_pitch_rate_deg_s",
                                            v.get("max_roll_pitch_rate_deg_s"), DEG),
        max_accel_norm_deviation_m_s2=_optional(source, "nhc.validity.max_accel_norm_deviation_m_s2",
                                                v.get("max_accel_norm_deviation_m_s2")),
        validity_holdoff_s=_num(source, "nhc.validity.holdoff_s", v.get("holdoff_s", 0.0), nonnegative=True),
        adaptive=_flag(source, "nhc.adaptive.enabled", ad.get("enabled", False)), adaptive_window_epochs=window,
        adaptive_max_scale=_num(source, "nhc.adaptive.max_scale", ad.get("max_scale", 25.0), minimum=1.0))


def _detector_overrides(source, aided, d):
    """S3.2 detector refinements applied on top of the S2 detector (absent section: the S2 detector unchanged)."""
    if d is None:
        return aided, {}
    _keys(source, "detector", d, {"norm_reference", "reference_tau_s", "reference_max_drift_m_s2"})
    ch = {}
    if "norm_reference" in d:
        ch["norm_reference"] = _choice(source, "detector.norm_reference", d["norm_reference"], NORM_REFERENCES)
    for key in ("reference_tau_s", "reference_max_drift_m_s2"):
        if key in d:
            ch[key] = _optional(source, f"detector.{key}", d[key])
    if not ch:
        return aided, {}
    return replace(aided, detector=replace(aided.detector, **ch), sha256=None,
                   source=f"{aided.source} (detector refined by {source}: {sorted(ch)})"), ch


def _zupt_policy(source, aided, d):
    """ZUPT policy of the NHC modes (absent section: the S2 ZUPT unchanged, no speed guard)."""
    if d is None:
        return aided, {}, (None, None)
    _keys(source, "zupt", d, {"recovery_after_s", "speed_guard_m_s", "speed_guard_max_s"})
    over = {}
    if "recovery_after_s" in d:
        over["recovery_after_s"] = _optional(source, "zupt.recovery_after_s", d["recovery_after_s"])
    guard = _optional(source, "zupt.speed_guard_m_s", d.get("speed_guard_m_s"))
    guard_max = _optional(source, "zupt.speed_guard_max_s", d.get("speed_guard_max_s"))
    if over:
        aided = replace(aided, zupt=replace(aided.zupt, **over), sha256=None,
                        source=f"{aided.source} (zupt policy from {source}: {sorted(over)})")
    return aided, over, (guard, guard_max)


def validate(cfg: NhcInsConfig, source="nhc ins config"):
    if cfg.nhc_enabled and not cfg.nhc.axes:
        _fail(source, "an NHC mode needs at least one enabled constraint (lateral or vertical)")
    if cfg.nhc_enabled and not cfg.base.noise_model_path:
        _fail(source, "NHC updates need the covariance and the noise model of the base configuration")
    if MODES[cfg.mode][0] != cfg.aided.mode:
        _fail(source, f"mode {cfg.mode} needs the S2 mode {MODES[cfg.mode][0]}, not {cfg.aided.mode}")
    return cfg


def parse_config(data, source="nhc ins config", aided: Optional[AidedConfig] = None) -> NhcInsConfig:
    _keys(source, "config", data, {"format", "config_id", "config_version", "status", "description", "aided_config",
                                   "mode", "nhc", "detector", "zupt"},
          required=("format", "config_id", "config_version", "aided_config", "mode", "nhc"))
    if data["format"] != CONFIG_FORMAT:
        _fail(source, f"format must be {CONFIG_FORMAT}")
    mode = _choice(source, "mode", data["mode"], tuple(MODES))
    aided_path = Path(data["aided_config"])
    if not aided_path.is_absolute():
        aided_path = IMU_ROOT / aided_path
    if aided is None:
        aided = load_aided_config(aided_path)
    aided, overrides = _detector_overrides(source, aided, data.get("detector"))
    aided, zupt_over, (guard, guard_max) = _zupt_policy(source, aided, data.get("zupt"))
    cfg = NhcInsConfig(
        aided=aided.with_mode(MODES[mode][0]), nhc=_nhc(source, data["nhc"]), mode=mode, detector_overrides=overrides,
        zupt_overrides=zupt_over, zupt_speed_guard_m_s=guard, zupt_speed_guard_max_s=guard_max,
        config_id=str(data["config_id"]), config_version=str(data["config_version"]),
        status=str(data.get("status", "experimental")), description=str(data.get("description", "")).strip(),
        source=source, aided_source=display_path(aided_path))
    return validate(cfg, source)


def load_config(path=DEFAULT_CONFIG, mode=None) -> NhcInsConfig:
    import yaml
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise InsConfigError(f"{path}: {error}") from None
    cfg = replace(parse_config(data, source=display_path(path)), sha256=file_sha256(path))
    return validate(cfg.with_mode(mode), cfg.source) if mode else cfg
