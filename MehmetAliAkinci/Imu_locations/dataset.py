"""Dataset folder format of Imu_locations: one recording is one folder.

    datasets/<YYYYmmdd_HHMMSS>_<label>/
        imu_raw.csv   t_mono_ns, ax, ay, az, temp, gx, gy, gz, flags
                      raw signed 16-bit counts exactly as read; t_mono_ns is time.monotonic_ns() of the Pi at the
                      midpoint of the 14-byte read; flags bits in imu_driver (1 gap, 2 reinit, 4 retry)
        events.csv    t_mono_ns, kind, detail (JSON object)
        meta.json     registers, DLPF settings, scale factors, conditions, note; final statistics and status

Writer: standard library only (runs on the Pi). load(): NumPy.
"""
import csv
import json
import os
from pathlib import Path
import re
import time

FORMAT = "imu_locations.raw/1"
COLUMNS = ("t_mono_ns", "ax", "ay", "az", "temp", "gx", "gy", "gz", "flags")
EVENT_COLUMNS = ("t_mono_ns", "kind", "detail")
ACCEL_LSB_PER_G = 16384.0       # ACCEL_CONFIG 0x00: +-2 g
GYRO_LSB_PER_DPS = 131.0        # GYRO_CONFIG 0x00: +-250 deg/s
# MPU-6500: TEMP_degC = TEMP_OUT / 333.87 + 21 (sensitivity 333.87 LSB/degC, 21 degC at 0 LSB; datasheet values
# not re-downloaded on 2026-12-14). Absolute temperature is unverified; only changes are used.
TEMP_LSB_PER_C, TEMP_OFFSET_C = 333.87, 21.0
SCALES = {"accel_lsb_per_g": ACCEL_LSB_PER_G, "gyro_lsb_per_dps": GYRO_LSB_PER_DPS,
          "temp_c": f"raw / {TEMP_LSB_PER_C} + {TEMP_OFFSET_C} (absolute value unverified)"}


def temp_c(raw):
    return raw / TEMP_LSB_PER_C + TEMP_OFFSET_C


def safe_label(text):
    label = re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")
    if not label:
        raise ValueError("label must contain letters or digits")
    return label[:60]


def new_folder(root, label, now=None):
    """root/<YYYYmmdd_HHMMSS>_<label>, with a numeric suffix if that already exists. Not created here."""
    stamp = time.strftime("%Y%m%d_%H%M%S", now or time.localtime())
    base = Path(root) / f"{stamp}_{safe_label(label)}"
    folder, n = base, 1
    while folder.exists():
        n += 1
        folder = base.with_name(f"{base.name}_{n}")
    return folder


class Writer:
    """Writes one dataset folder. meta.json is written at once (status "recording") and again by close()."""

    def __init__(self, folder, meta):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=False)
        self.meta = dict(meta, format=FORMAT, columns=list(COLUMNS), status="recording")
        self._write_meta()
        self._samples = open(self.folder / "imu_raw.csv", "w", newline="", encoding="utf-8")
        self._samples.write(",".join(COLUMNS) + "\n")
        self._events_file = open(self.folder / "events.csv", "w", newline="", encoding="utf-8")
        self._events = csv.writer(self._events_file)
        self._events.writerow(EVENT_COLUMNS)

    def _write_meta(self):
        tmp = self.folder / "meta.json.tmp"
        tmp.write_text(json.dumps(self.meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, self.folder / "meta.json")

    def sample(self, sample):
        self._samples.write(f"{sample.t_ns},{','.join(map(str, sample.raw))},{sample.flags}\n")

    def event(self, t_ns, kind, detail):
        self._events.writerow((t_ns, kind, json.dumps(detail, sort_keys=True)))

    def flush(self):
        self._samples.flush()
        self._events_file.flush()

    def close(self, status, **final):
        for handle in (self._samples, self._events_file):
            if not handle.closed:
                handle.close()
        self.meta.update(final, status=status)
        self._write_meta()


def load(folder):
    """{'folder', 'meta', 't_ns' int64 (N,), 'raw' int64 (N, 7), 'flags' int64 (N,), 'events' [dict]}."""
    import numpy as np
    folder = Path(folder)
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    with open(folder / "imu_raw.csv", encoding="utf-8") as handle:
        header = handle.readline().strip().split(",")
        if tuple(header) != COLUMNS:
            raise ValueError(f"{folder}: unexpected columns {header}")
        table = np.loadtxt(handle, delimiter=",", dtype=np.int64, ndmin=2)
    if table.shape[0] == 0:
        table = np.zeros((0, len(COLUMNS)), dtype=np.int64)
    events = []
    with open(folder / "events.csv", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            events.append({"t_ns": int(row["t_mono_ns"]), "kind": row["kind"], "detail": json.loads(row["detail"])})
    return {"folder": folder, "meta": meta, "t_ns": table[:, 0], "raw": table[:, 1:8], "flags": table[:, 8],
            "events": events}
