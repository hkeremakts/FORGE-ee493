"""config.yaml of the heading module: loader and validation. Standard library only (runs on the Pi).

The Pi side is limited to Python 3 + NumPy + smbus, so instead of PyYAML this reads the small YAML subset that
config.yaml uses: nested "key: value" mappings by indentation (spaces), comments after "#", and scalars
(integers, floats, true/false, null, bare or quoted strings). Anything else is rejected with its line number.
Every key of SCHEMA must be present and no other key is accepted, so config.yaml is the one place of the values.
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_PATH = HERE / "config.yaml"

SCHEMA = {
    "imu": {"rate_hz": float, "gyro_dlpf": int, "accel_dlpf": int, "smplrt_div": int},
    "start": {"duration_s": float, "max_window_omega_dps": float, "max_window_acc_var_g2": float,
              "max_bias_dps": float, "min_acc_norm_g": float, "max_acc_norm_g": float, "min_sample_fraction": float},
    "stationarity": {"window_s": float, "k": float, "motion_windows": int, "still_windows": int},
    "zaru": {"after_still_s": float, "alpha": float},
    "heading": {"q_deg2_per_s": float, "skip_q_deg2_per_s": float, "max_dt_s": float, "max_valid_sigma_deg": float},
    "output": {"print_hz": float, "udp_enabled": bool, "udp_host": str, "udp_port": int},
}
RULES = (   # (section.key, check, text)
    ("imu.rate_hz", lambda v: v > 0, "> 0"), ("imu.gyro_dlpf", lambda v: 0 <= v <= 7, "0-7"),
    ("imu.accel_dlpf", lambda v: 0 <= v <= 7, "0-7"), ("imu.smplrt_div", lambda v: 0 <= v <= 255, "0-255"),
    ("start.duration_s", lambda v: v > 0, "> 0"), ("start.min_sample_fraction", lambda v: 0 < v <= 1, "in (0, 1]"),
    ("stationarity.window_s", lambda v: v > 0, "> 0"), ("stationarity.k", lambda v: v >= 0, ">= 0"),
    ("stationarity.motion_windows", lambda v: v >= 1, ">= 1"), ("stationarity.still_windows", lambda v: v >= 1, ">= 1"),
    ("zaru.alpha", lambda v: 0 < v <= 1, "in (0, 1]"), ("zaru.after_still_s", lambda v: v >= 0, ">= 0"),
    ("heading.q_deg2_per_s", lambda v: v >= 0, ">= 0"), ("heading.max_valid_sigma_deg", lambda v: v > 0, "> 0"),
    ("heading.skip_q_deg2_per_s", lambda v: v >= 0, ">= 0"), ("heading.max_dt_s", lambda v: v > 0, "> 0"),
    ("output.udp_port", lambda v: 0 < v < 65536, "1-65535"), ("output.print_hz", lambda v: v > 0, "> 0"),
)


class ConfigError(ValueError):
    pass


def _strip_comment(line):
    quote = None
    for i, char in enumerate(line):
        if quote:
            quote = None if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i]
    return line


def scalar(text):
    """YAML-subset scalar: true/false, null, int, float, quoted or bare string."""
    lowered = text.lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    if lowered in ("null", "~"):
        return None
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        return text[1:-1]
    for kind in (int, float):
        try:
            return kind(text)
        except ValueError:
            pass
    if text[:1] in "[{&*!|>%@`":
        raise ConfigError(f"unsupported YAML value {text!r}")
    return text


def parse(text, source="config"):
    root = {}
    stack = [(-1, root)]
    for number, line in enumerate(text.splitlines(), 1):
        body = _strip_comment(line).rstrip()
        if not body.strip():
            continue
        indent = len(body) - len(body.lstrip(" "))
        if body[indent] == "\t" or "\t" in body[:indent]:
            raise ConfigError(f"{source}:{number}: tabs are not allowed for indentation")
        key, sep, value = body.strip().partition(":")
        key, value = key.strip(), value.strip()
        if not sep or not key or (value and not body.strip().startswith(key + ":")):
            raise ConfigError(f"{source}:{number}: expected 'key: value'")
        while indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if not isinstance(parent, dict):
            raise ConfigError(f"{source}:{number}: value under a scalar")
        if key in parent:
            raise ConfigError(f"{source}:{number}: duplicate key {key!r}")
        if value:
            parent[key] = scalar(value)
            stack.append((indent, None))        # deeper lines under a scalar are an error
        else:
            parent[key] = {}
            stack.append((indent, parent[key]))
    return root


def validate(cfg):
    problems = []
    for section, keys in SCHEMA.items():
        values = cfg.get(section)
        if not isinstance(values, dict):
            problems.append(f"missing section {section}")
            continue
        for key, kind in keys.items():
            if key not in values:
                problems.append(f"missing {section}.{key}")
                continue
            value = values[key]
            if kind is float and isinstance(value, int) and not isinstance(value, bool):
                values[key] = value = float(value)
            if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
                problems.append(f"{section}.{key} must be {kind.__name__}, got {value!r}")
        problems += [f"unknown key {section}.{key}" for key in values if key not in keys]
    problems += [f"unknown section {section}" for section in cfg if section not in SCHEMA]
    if not problems:
        for name, check, text in RULES:
            section, key = name.split(".")
            if not check(cfg[section][key]):
                problems.append(f"{name} must be {text}, got {cfg[section][key]!r}")
        if cfg["start"]["min_acc_norm_g"] >= cfg["start"]["max_acc_norm_g"]:
            problems.append("start.min_acc_norm_g must be below start.max_acc_norm_g")
    if problems:
        raise ConfigError("; ".join(problems))
    return cfg


def apply_overrides(cfg, overrides):
    """overrides: ["section.key=value", ...] (value parsed like config.yaml)."""
    for item in overrides or ():
        name, sep, value = item.partition("=")
        section, dot, key = name.strip().partition(".")
        if not sep or not dot:
            raise ConfigError(f"override {item!r}: expected section.key=value")
        if section not in cfg or key not in cfg[section]:
            raise ConfigError(f"override {item!r}: unknown key {name.strip()}")
        cfg[section][key] = scalar(value.strip())
    return validate(cfg)


def load(path=DEFAULT_PATH, overrides=None):
    path = Path(path)
    cfg = parse(path.read_text(encoding="utf-8"), str(path))
    return apply_overrides(validate(cfg), overrides)
