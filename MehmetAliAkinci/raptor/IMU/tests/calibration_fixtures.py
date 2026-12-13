"""Synthetic recordings in the exact raw-recorder format (imu_raw.csv, metadata.json, summary.json, checksums).

Pure Python (random module), so the runtime tests also run on the Raspberry Pi without numpy. Sensor model used to
generate counts: measured = scale * true + bias + noise, rounded to int16 counts and clipped like the sensor.
"""
import hashlib
import json
import math
from pathlib import Path
import random
import stat

import tests.helpers  # noqa: F401  (puts the IMU folder on sys.path)

from acquisition import schema

G = schema.STANDARD_GRAVITY
ACCEL_LSB = 16384.0
GYRO_LSB = 131.0
A_COUNT = G / ACCEL_LSB                 # m/s^2 per count
W_COUNT = math.pi / 180 / GYRO_LSB      # rad/s per count
PERIOD_NS = 10_000_000


def to_counts(value, per_count):
    return max(-32768, min(32767, int(round(value / per_count))))


def stationary(n, up=(0.0, 0.0, G)):
    """Constant specific force (sensor at rest) and zero rate."""
    return [(up, (0.0, 0.0, 0.0))] * n


def rotation_profile(n_rest, n_move, angle_deg, axis=2, up=(0.0, 0.0, G), n_rest_after=None):
    """Rest, a smooth (raised-cosine rate) rotation by angle_deg about `axis` over n_move samples, rest."""
    n_rest_after = n_rest if n_rest_after is None else n_rest_after
    total = math.radians(angle_deg)
    rows = stationary(n_rest, up)
    for i in range(n_move):
        rate = total / (n_move * PERIOD_NS / 1e9) * (1 - math.cos(2 * math.pi * (i + 0.5) / n_move))
        w = [0.0, 0.0, 0.0]
        w[axis] = rate
        rows.append((up, tuple(w)))
    return rows + stationary(n_rest_after, up)


def write_recording(root, experiment_id, truth, accel_bias=(0.0, 0.0, 0.0), accel_scale=(1.0, 1.0, 1.0),
                    gyro_bias=(0.0, 0.0, 0.0), gyro_scale=(1.0, 1.0, 1.0), accel_noise=0.0, gyro_noise=0.0,
                    seed=493, temp_c=28.0, mounting="synthetic", kind="static", read_only=True, effective_rate=100.0):
    """truth: list of (specific force m/s^2, rate rad/s) per sample. Returns the folder."""
    rng = random.Random(seed)
    folder = Path(root) / "raw" / kind / experiment_id
    folder.mkdir(parents=True)
    scales = schema.Scales(ACCEL_LSB, GYRO_LSB, 333.87, 21.0)
    temp_count = int(round((temp_c - 21.0) * 333.87))
    host0 = 5_000_000_000_000
    lines = [",".join(schema.CSV_HEADER) + "\n"]
    for i, (f, w) in enumerate(truth):
        a = [to_counts(accel_scale[k] * f[k] + accel_bias[k] + rng.gauss(0, accel_noise), A_COUNT) for k in range(3)]
        g = [to_counts(gyro_scale[k] * w[k] + gyro_bias[k] + rng.gauss(0, gyro_noise), W_COUNT) for k in range(3)]
        host = host0 + (i // 2) * 2 * PERIOD_NS + 3_000_000      # FIFO batching: two samples per read
        lines.append(scales.line(i, i * PERIOD_NS, host, *a, temp_count, *g))
    (folder / schema.CSV_NAME).write_text("".join(lines), encoding="utf-8", newline="\n")
    metadata = {"units": scales.as_dict(),
                "sampling": {"nominal_rate_hz": 100.0, "nominal_period_ns": PERIOD_NS, "effective_rate_hz": effective_rate},
                "sensor": {"model_detected": "MPU6500", "label": "SYNTH", "fingerprint": {"hex": "synthetic"},
                           "configuration": {"accel_range_g": 2, "gyro_range_dps": 250}},
                "mounting": {"description": mounting},
                "time": {"start_local": "2026-12-12T20:00:00+03:00"}}
    (folder / schema.METADATA_NAME).write_text(json.dumps(metadata), encoding="utf-8")
    summary = {"samples_written": len(truth), "complete": True, "verdict": "clean"}
    (folder / schema.SUMMARY_NAME).write_text(json.dumps(summary), encoding="utf-8")
    for name in (schema.EVENTS_NAME, schema.LOG_NAME):
        (folder / name).write_text("", encoding="utf-8")
    digests = []
    for name in schema.DATASET_FILES:
        digests.append(f"{hashlib.sha256((folder / name).read_bytes()).hexdigest()}  {name}\n")
    (folder / schema.CHECKSUMS_NAME).write_text("".join(digests), encoding="ascii")
    if read_only:
        for path in folder.iterdir():
            path.chmod(stat.S_IREAD)
    return folder


def make_writable(folder):
    """Allow a temporary directory to be removed on Windows."""
    for path in Path(folder).rglob("*"):
        if path.is_file():
            path.chmod(stat.S_IREAD | stat.S_IWRITE)
