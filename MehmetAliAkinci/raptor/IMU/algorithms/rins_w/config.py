"""Configuration of the RINS-W stage (configs/ins/rins_w.yaml). Strict: unknown keys and invalid values are refused."""
from dataclasses import asdict, dataclass, field
import math
from pathlib import Path
from typing import Optional, Tuple

from algorithms.baseline_ins.config import IMU_ROOT, InsConfigError, display_path, file_sha256

DEFAULT_CONFIG = IMU_ROOT / "configs" / "ins" / "rins_w.yaml"
CONFIG_FORMAT = "raptor-imu-rins-w-config/1"
IEKF_KEYS = ("th_max_zupt", "th_min_zupt", "max_omega_norm", "max_omega", "max_acc_norm", "max_acc",
             "zupt_omega_std", "zupt_acc_std", "N_init", "N_normalize")
PROCESS_NOISE = ("mpu6500_noise_model", "upstream")
DETECTOR_KINDS = ("auto", "imunet", "heuristic")


@dataclass(frozen=True)
class DetectorSettings:
    kind: str = "auto"
    weights: Optional[str] = None
    model_card: Optional[str] = None
    stride: int = 1
    heuristic_config: str = "configs/ins/zupt_zaru_ins.yaml"

    def resolve(self, name):
        value = getattr(self, name)
        if value is None:
            return None
        p = Path(value)
        return p if p.is_absolute() else IMU_ROOT / p


@dataclass(frozen=True)
class RinsWConfig:
    iekf: dict = field(default_factory=lambda: {"th_max_zupt": 0.98, "th_min_zupt": 0.98, "max_omega_norm": 0.1,
                                                 "max_omega": 0.1, "max_acc_norm": 0.6, "max_acc": 0.6,
                                                 "zupt_omega_std": 0.04, "zupt_acc_std": 0.4, "N_init": 200,
                                                 "N_normalize": 10000})
    process_noise: str = "mpu6500_noise_model"
    pseudo_std_m_s: Tuple[float, float, float] = (1.0, 2.0, 3.0)   # zupt_forward, lateral, vertical
    lever_arm_m: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    detector: DetectorSettings = field(default_factory=DetectorSettings)
    max_bridge_s: float = 0.05
    config_id: str = "rins_w_stage4"
    config_version: str = "0.1.0"
    status: str = "experimental"
    source: Optional[str] = None
    sha256: Optional[str] = None

    def as_dict(self):
        d = asdict(self)
        d["pseudo_std_m_s"] = list(self.pseudo_std_m_s)
        d["lever_arm_m"] = list(self.lever_arm_m)
        return d


def _fail(source, msg):
    raise InsConfigError(f"{source}: {msg}")


def _keys(source, section, d, allowed):
    if not isinstance(d, dict):
        _fail(source, f"{section} must be a mapping")
    extra = set(d) - set(allowed)
    if extra:
        _fail(source, f"{section}: unknown keys {sorted(extra)}")


def _num(source, name, v, positive=False, minimum=None):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        _fail(source, f"{name} must be a finite number")
    if positive and v <= 0:
        _fail(source, f"{name} must be > 0")
    if minimum is not None and v < minimum:
        _fail(source, f"{name} must be >= {minimum}")
    return float(v)


def parse_config(data, source="rins_w config"):
    _keys(source, "top level", data, {"format", "config_id", "config_version", "status", "iekf", "process_noise",
                                      "pseudo_measurement_std_m_s", "lever_arm_m", "detector", "timing"})
    if data.get("format") != CONFIG_FORMAT:
        _fail(source, f"format must be {CONFIG_FORMAT}")
    ik = data.get("iekf", {})
    _keys(source, "iekf", ik, IEKF_KEYS)
    missing = [k for k in IEKF_KEYS if k not in ik]
    if missing:
        _fail(source, f"iekf: missing keys {missing}")
    iekf = {}
    for k in IEKF_KEYS:
        if k in ("N_init", "N_normalize"):
            if isinstance(ik[k], bool) or not isinstance(ik[k], int) or ik[k] < 1:
                _fail(source, f"iekf.{k} must be an integer >= 1")
            iekf[k] = int(ik[k])
        else:
            iekf[k] = _num(source, f"iekf.{k}", ik[k], positive=True)
    if not 0 < iekf["th_min_zupt"] <= iekf["th_max_zupt"] < 1:
        _fail(source, "need 0 < th_min_zupt <= th_max_zupt < 1")
    pn = data.get("process_noise", "mpu6500_noise_model")
    if pn not in PROCESS_NOISE:
        _fail(source, f"process_noise must be one of {PROCESS_NOISE}")
    ps = data.get("pseudo_measurement_std_m_s", {})
    _keys(source, "pseudo_measurement_std_m_s", ps, {"zupt_forward", "lateral", "vertical"})
    pstd = tuple(_num(source, f"pseudo_measurement_std_m_s.{k}", ps.get(k), positive=True)
                 for k in ("zupt_forward", "lateral", "vertical"))
    lever = data.get("lever_arm_m", [0.0, 0.0, 0.0])
    if not isinstance(lever, (list, tuple)) or len(lever) != 3:
        _fail(source, "lever_arm_m must be a list of three numbers (m, body frame)")
    lever = tuple(_num(source, "lever_arm_m", x) for x in lever)
    dd = data.get("detector", {})
    _keys(source, "detector", dd, {"kind", "weights", "model_card", "stride", "heuristic_config"})
    kind = dd.get("kind", "auto")
    if kind not in DETECTOR_KINDS:
        _fail(source, f"detector.kind must be one of {DETECTOR_KINDS}")
    stride = dd.get("stride", 1)
    if isinstance(stride, bool) or not isinstance(stride, int) or stride < 1:
        _fail(source, "detector.stride must be an integer >= 1")
    if (dd.get("weights") is None) != (dd.get("model_card") is None):
        _fail(source, "detector.weights and detector.model_card must be given together")
    det = DetectorSettings(kind, dd.get("weights"), dd.get("model_card"), stride,
                           dd.get("heuristic_config", DetectorSettings.heuristic_config))
    tm = data.get("timing", {})
    _keys(source, "timing", tm, {"max_bridge_s"})
    bridge = _num(source, "timing.max_bridge_s", tm.get("max_bridge_s", 0.05), positive=True)
    return RinsWConfig(iekf, pn, pstd, lever, det, bridge, str(data.get("config_id", "")),
                       str(data.get("config_version", "")), str(data.get("status", "")), source)


def load_config(path=DEFAULT_CONFIG, **overrides) -> RinsWConfig:
    import yaml
    from dataclasses import replace
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise InsConfigError(f"{path}: {error}") from None
    cfg = replace(parse_config(data, source=display_path(path)), sha256=file_sha256(path))
    return replace(cfg, **overrides) if overrides else cfg
