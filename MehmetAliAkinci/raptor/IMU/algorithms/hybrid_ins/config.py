"""Configuration of the S6 hybrid INS (configs/ins/hybrid_ins.yaml): strict loading and validation.

The S6 file references the S3 configuration (nhc_config), which is loaded unchanged and then put in the S3 mode that
matches the three independent constraint switches. Only the S6 gating policy and the two optional learned
components are new here.
"""
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Optional

from algorithms.baseline_ins.config import IMU_ROOT, InsConfigError, display_path, file_sha256
from algorithms.nhc_ins.config import NhcInsConfig, load_config as load_nhc_config
from algorithms.zupt_zaru_ins.config import _choice, _fail, _flag, _keys, _num

DEFAULT_CONFIG = IMU_ROOT / "configs" / "ins" / "hybrid_ins.yaml"
CONFIG_FORMAT = "raptor-imu-hybrid-ins-config/1"
NHC_SCHEDULES = ("defer_to_accepted_zupt", "defer_to_detector")
ZARU_GATES = ("gyro_quiet", "detector")
GUARD_MODES = ("significance", "s3", "s3_recovery", "off")


def s3_mode(nhc, zupt, zaru):
    """S3 mode name for the three independent switches (all eight combinations exist in S3)."""
    s2 = {(False, False): "baseline", (True, False): "zupt", (False, True): "zaru", (True, True): "combined"}
    if not nhc:
        return s2[(zupt, zaru)]
    return {"baseline": "nhc", "zupt": "nhc_zupt", "zaru": "nhc_zaru", "combined": "nhc_zupt_zaru"}[s2[(zupt, zaru)]]


@dataclass(frozen=True)
class ZuptGuard:
    mode: str = "significance"
    min_speed_m_s: float = 0.03
    significance_k: float = 3.0
    absolute_guard_m_s: Optional[float] = 0.2
    max_suppression_s: Optional[float] = 10.0


@dataclass(frozen=True)
class AdaptiveNhc:
    enabled: bool = False
    model_dir: str = "models/ai_imu/aiimu_family_v1_pilot2"
    max_scale: float = 25.0

    def path(self):
        p = Path(self.model_dir)
        return p if p.is_absolute() else IMU_ROOT / p


@dataclass(frozen=True)
class LearnedStationarity:
    enabled: bool = False
    model_dir: str = "models/rins_w/s42"
    min_probability: float = 0.5

    def path(self):
        p = Path(self.model_dir)
        return p if p.is_absolute() else IMU_ROOT / p


@dataclass(frozen=True)
class HybridInsConfig:
    core: NhcInsConfig
    nhc: bool = True
    zupt: bool = True
    zaru: bool = True
    nhc_schedule: str = "defer_to_accepted_zupt"
    zaru_gate: str = "gyro_quiet"
    guard: ZuptGuard = field(default_factory=ZuptGuard)
    adaptive: AdaptiveNhc = field(default_factory=AdaptiveNhc)
    learned_stationarity: LearnedStationarity = field(default_factory=LearnedStationarity)
    config_id: str = "hybrid_ins_stage6"
    config_version: str = "0.1.0"
    status: str = "experimental"
    description: str = ""
    source: Optional[str] = None
    sha256: Optional[str] = None
    core_source: Optional[str] = None

    @property
    def mode(self):
        return self.core.mode

    @property
    def base(self):
        return self.core.base

    @property
    def covariance_enabled(self):
        return True

    def with_changes(self, **changes):
        """A copy with changed S6 fields (constraint switches, gating, guard, adaptive, learned_stationarity); the
        S3 core is re-moded to match the switches; the hash is cleared."""
        cfg = replace(self, **changes)
        cfg = replace(cfg, core=cfg.core.with_mode(s3_mode(cfg.nhc, cfg.zupt, cfg.zaru)), sha256=None,
                      source=f"{self.source} (overridden: {sorted(changes)})")
        return validate(cfg, cfg.source)

    def with_guard(self, **changes):
        return self.with_changes(guard=replace(self.guard, **changes))

    def with_lever(self, lever_arm_m):
        """Constraint-point lever arm (body frame, m) of the S3 NHC; the hash is cleared."""
        core = self.core.with_nhc(lever_arm_m=tuple(lever_arm_m)) if self.core.nhc_enabled else self.core
        return replace(self, core=core, sha256=None, source=f"{self.source} (lever arm overridden)")

    def metadata(self):
        g, a, l = self.guard, self.adaptive, self.learned_stationarity
        return {"config_id": self.config_id, "config_version": self.config_version, "status": self.status,
                "source": self.source, "sha256": self.sha256, "core_source": self.core_source,
                "constraints": {"nhc": self.nhc, "zupt": self.zupt, "zaru": self.zaru}, "s3_mode": self.core.mode,
                "gating": {"nhc_schedule": self.nhc_schedule, "zaru_gate": self.zaru_gate,
                           "zupt_guard": {"mode": g.mode, "min_speed_m_s": g.min_speed_m_s,
                                          "significance_k": g.significance_k,
                                          "absolute_guard_m_s": g.absolute_guard_m_s,
                                          "max_suppression_s": g.max_suppression_s}},
                "adaptive_nhc_covariance": {"enabled": a.enabled, "model_dir": a.model_dir,
                                            "max_scale": a.max_scale},
                "learned_stationarity": {"enabled": l.enabled, "model_dir": l.model_dir,
                                         "min_probability": l.min_probability},
                "core": self.core.metadata()}


def _opt(source, name, value):
    return None if value in (None, "off") else _num(source, name, value, positive=True)


def validate(cfg: HybridInsConfig, source="hybrid ins config"):
    if cfg.adaptive.enabled and not cfg.nhc:
        _fail(source, "adaptive_nhc_covariance needs the NHC constraint")
    if cfg.learned_stationarity.enabled and not cfg.zupt:
        _fail(source, "learned_stationarity only gates ZUPT: enable zupt")
    if not 0.0 < cfg.learned_stationarity.min_probability < 1.0:
        _fail(source, "learned_stationarity.min_probability must be in (0, 1)")
    if cfg.adaptive.max_scale < 1.0:
        _fail(source, "adaptive_nhc_covariance.max_scale must be >= 1")
    if cfg.core.mode != s3_mode(cfg.nhc, cfg.zupt, cfg.zaru):
        _fail(source, f"core mode {cfg.core.mode} does not match the constraint switches")
    return cfg


def parse_config(data, source="hybrid ins config", core: Optional[NhcInsConfig] = None) -> HybridInsConfig:
    _keys(source, "config", data, {"format", "config_id", "config_version", "status", "description", "nhc_config",
                                   "constraints", "gating", "adaptive_nhc_covariance", "learned_stationarity"},
          required=("format", "config_id", "config_version", "nhc_config", "constraints", "gating"))
    if data["format"] != CONFIG_FORMAT:
        _fail(source, f"format must be {CONFIG_FORMAT}")
    c = data["constraints"]
    _keys(source, "constraints", c, {"nhc", "zupt", "zaru"}, required=("nhc", "zupt", "zaru"))
    nhc, zupt, zaru = (_flag(source, f"constraints.{k}", c[k]) for k in ("nhc", "zupt", "zaru"))
    g = data["gating"]
    _keys(source, "gating", g, {"nhc_schedule", "zaru_gate", "zupt_guard"},
          required=("nhc_schedule", "zaru_gate", "zupt_guard"))
    zg = g["zupt_guard"]
    _keys(source, "gating.zupt_guard", zg, {"mode", "min_speed_m_s", "significance_k", "absolute_guard_m_s",
                                             "max_suppression_s"}, required=("mode",))
    guard = ZuptGuard(mode=_choice(source, "gating.zupt_guard.mode", zg["mode"], GUARD_MODES),
                      min_speed_m_s=_num(source, "gating.zupt_guard.min_speed_m_s", zg.get("min_speed_m_s", 0.03),
                                         nonnegative=True),
                      significance_k=_num(source, "gating.zupt_guard.significance_k", zg.get("significance_k", 3.0),
                                          positive=True),
                      absolute_guard_m_s=_opt(source, "gating.zupt_guard.absolute_guard_m_s",
                                              zg.get("absolute_guard_m_s", 0.2)),
                      max_suppression_s=_opt(source, "gating.zupt_guard.max_suppression_s",
                                             zg.get("max_suppression_s", 10.0)))
    ad = data.get("adaptive_nhc_covariance", {})
    _keys(source, "adaptive_nhc_covariance", ad, {"enabled", "model_dir", "max_scale"})
    adaptive = AdaptiveNhc(enabled=_flag(source, "adaptive_nhc_covariance.enabled", ad.get("enabled", False)),
                           model_dir=str(ad.get("model_dir", AdaptiveNhc.model_dir)),
                           max_scale=_num(source, "adaptive_nhc_covariance.max_scale", ad.get("max_scale", 25.0),
                                          minimum=1.0))
    ls = data.get("learned_stationarity", {})
    _keys(source, "learned_stationarity", ls, {"enabled", "model_dir", "min_probability"})
    learned = LearnedStationarity(
        enabled=_flag(source, "learned_stationarity.enabled", ls.get("enabled", False)),
        model_dir=str(ls.get("model_dir", LearnedStationarity.model_dir)),
        min_probability=_num(source, "learned_stationarity.min_probability", ls.get("min_probability", 0.5),
                             positive=True))
    core_path = Path(data["nhc_config"])
    if not core_path.is_absolute():
        core_path = IMU_ROOT / core_path
    if core is None:
        core = load_nhc_config(core_path)
    core = core.with_mode(s3_mode(nhc, zupt, zaru))
    cfg = HybridInsConfig(
        core=core, nhc=nhc, zupt=zupt, zaru=zaru,
        nhc_schedule=_choice(source, "gating.nhc_schedule", g["nhc_schedule"], NHC_SCHEDULES),
        zaru_gate=_choice(source, "gating.zaru_gate", g["zaru_gate"], ZARU_GATES), guard=guard, adaptive=adaptive,
        learned_stationarity=learned, config_id=str(data["config_id"]),
        config_version=str(data["config_version"]), status=str(data.get("status", "experimental")),
        description=str(data.get("description", "")).strip(), source=source, core_source=display_path(core_path))
    return validate(cfg, source)


def load_config(path=DEFAULT_CONFIG) -> HybridInsConfig:
    import yaml
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise InsConfigError(f"{path}: {error}") from None
    return replace(parse_config(data, source=display_path(path)), sha256=file_sha256(path))
