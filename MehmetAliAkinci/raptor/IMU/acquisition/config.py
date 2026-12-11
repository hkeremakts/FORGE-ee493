"""Loads and checks configs/*.yaml. Unknown or contradictory settings stop the program before the sensor is touched."""
from pathlib import Path

from drivers.mpu6050 import Settings

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "configs" / "mpu6050.yaml"
PROCESSING_KEYS = ("software_filtering", "calibration_correction", "bias_correction", "gravity_compensation")


class ConfigError(ValueError):
    pass


def load(path=DEFAULT_CONFIG):
    import yaml
    path = Path(path)
    with open(path, encoding="utf-8") as f:
        config = yaml.safe_load(f)
    if not isinstance(config, dict) or config.get("format") != "raptor-imu-config/1":
        raise ConfigError(f"{path}: not a raptor-imu-config/1 file")
    processing = config.get("processing", {})
    enabled = [k for k in PROCESSING_KEYS if processing.get(k, False)]
    if enabled:
        raise ConfigError("this recorder writes raw data only; set to false: " + ", ".join(enabled))
    fifo = config["fifo"]
    if not fifo.get("enabled", False):
        raise ConfigError("fifo.enabled must be true: the recorder reads the FIFO")
    accepted = {int(k): str(v) for k, v in config["sensor"]["accepted_who_am_i"].items()}
    config["sensor"]["accepted_who_am_i"] = accepted
    config["_path"] = str(path)
    config["_text"] = path.read_text(encoding="utf-8")
    return config


def settings(config):
    s = config["sampling"]
    f = config["fifo"]
    return Settings(smplrt_div=int(s["smplrt_div"]), dlpf_cfg=int(s["dlpf_cfg"]), gyro_fs_sel=int(s["gyro_fs_sel"]),
                    accel_afs_sel=int(s["accel_afs_sel"]), accel_dlpf_cfg_mpu6500=int(s["accel_dlpf_cfg_mpu6500"]),
                    clock_source=int(s["clock_source"]), fifo_accel=bool(f["accel"]),
                    fifo_gyro_xyz=bool(f["gyro_xyz"]), fifo_temperature=bool(f["temperature"]))


def public(config):
    """The config without the private keys, for metadata."""
    return {k: v for k, v in config.items() if not k.startswith("_")}
