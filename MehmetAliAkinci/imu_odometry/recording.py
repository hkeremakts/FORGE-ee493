"""Recording format and checks shared by live.py, simulate.py and analyze.py. Standard library only.

<name>.csv   every raw sample: phase (cal or run), t in s, acceleration in g, rate in deg/s
<name>.json  test name, measured ground truth, sensor information, live result
"""
import csv
import json
from pathlib import Path
import time
from typing import NamedTuple

from odometry import Sample

COLUMNS = ("phase", "t_s", "ax_g", "ay_g", "az_g", "gx_dps", "gy_dps", "gz_dps")

# WHO_AM_I values: 0x68 as given for the MPU6050 set-up, 0x70 read from the MPU6500 in the
# 2026-12-09 recordings, 0x73 the reset value in the MPU-9255 register map (RM-000008 rev 1.0, sec. 3).
SENSOR_NAMES = {0x68: "MPU6050", 0x70: "MPU6500", 0x73: "MPU9255"}


def sensor_name(who_am_i):
    """who_am_i: int or a hex string such as "0x70"."""
    if isinstance(who_am_i, str):
        who_am_i = int(who_am_i, 16)
    return SENSOR_NAMES.get(who_am_i, "unknown")


# Nominal end pose (x m, y m, yaw deg) and default duration (s, None: until Ctrl+C).
TESTS = {
    "static": ((0.0, 0.0, 0.0), 60.0),
    "straight": ((1.0, 0.0, 0.0), None),
    "lturn": ((1.0, 1.0, 90.0), None),
    "rotate360": ((0.0, 0.0, 360.0), None),
}


class Recording(NamedTuple):
    path: Path
    calibration: list
    samples: list
    meta: dict


def new_path(folder, test, run):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{test}_r{run}_{time.strftime('%Y%m%d_%H%M%S')}.csv"


def write_meta(csv_path, meta):
    text = json.dumps(meta, indent=2, ensure_ascii=False) + "\n"
    Path(csv_path).with_suffix(".json").write_text(text, encoding="utf-8")


def make_truth(values, measured):
    """values: (x, y, yaw) or None; measured: the names among x_m, y_m, yaw_deg really measured."""
    if values is None:
        return None
    return dict(zip(("x_m", "y_m", "yaw_deg"), values), measured=list(measured))


def calibration_warnings(calibration):
    warnings = []
    if not calibration.still:
        warnings.append("kalibrasyonda hareket veya titreşim var; testi tekrarla.")
    if not 0.9 < calibration.mean.az < 1.1:
        warnings.append(f"Z ekseni {calibration.mean.az:+.2f} g (yaklaşık +1 olmalı): IMU düz ve yüzü yukarı mı?")
    return warnings


def load(csv_path):
    """Read a recording. Raises ValueError if the CSV is not usable."""
    path = Path(csv_path)
    phases = {"cal": [], "run": []}
    with open(path, newline="", encoding="utf-8") as f:
        rows = csv.reader(f)
        if tuple(next(rows, ())) != COLUMNS:
            raise ValueError(f"{path.name}: unexpected columns")
        for row in rows:
            try:
                phases[row[0]].append(Sample(*map(float, row[1:])))
            except (KeyError, IndexError, ValueError, TypeError):
                # Power loss can cut the last row short; anything else is a damaged file.
                if next(rows, None) is not None:
                    raise ValueError(f"{path.name}: bad row at line {rows.line_num - 1}") from None
    if not phases["cal"] or not phases["run"]:
        raise ValueError(f"{path.name}: calibration or run samples are missing")
    meta_path = path.with_suffix(".json")
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    return Recording(path, phases["cal"], phases["run"], meta)
