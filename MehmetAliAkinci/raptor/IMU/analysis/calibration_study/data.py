"""Loads one raw recording into numpy arrays from the RAW COUNTS (full precision), after verifying its checksums."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from acquisition import schema
from analysis.characterization.dataset import checksum_report
from analysis.validate_dataset import sha256_file

INT16 = (-32768, 32767)


class Rec:
    """accel (N,3) m/s^2 raw SI, gyro (N,3) rad/s raw SI, temp (N,), tn (N,) nominal seconds from the first sample."""

    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        self.id = self.folder.name
        self.tag = self.id.split("_")[0]
        self.checksums = checksum_report(self.folder)
        if not self.checksums["all_ok"]:
            raise ValueError(f"{self.id}: checksum verification failed: "
                             f"{ {k: v['ok'] for k, v in self.checksums['files'].items()} }")
        self.csv_sha256 = self.checksums["files"][schema.CSV_NAME]["actual"]
        self.metadata = json.loads((self.folder / schema.METADATA_NAME).read_text(encoding="utf-8"))
        self.summary = json.loads((self.folder / schema.SUMMARY_NAME).read_text(encoding="utf-8"))
        scales = schema.Scales.from_metadata(self.metadata)
        table = pd.read_csv(self.folder / schema.CSV_NAME, dtype=dict.fromkeys(schema.CSV_HEADER[:10], np.int64))
        if tuple(table.columns) != schema.CSV_HEADER:
            raise ValueError(f"{self.id}: unexpected CSV header")
        self.counts = table[["raw_ax", "raw_ay", "raw_az", "raw_gx", "raw_gy", "raw_gz"]].to_numpy()
        self.accel = self.counts[:, :3] * scales.accel
        self.gyro = self.counts[:, 3:] * scales.gyro
        self.temp = table["raw_temp"].to_numpy() / scales.temp_lsb_per_c + scales.temp_offset_c
        self.sample_id = table["sample_id"].to_numpy()
        self.t_nominal_ns = table["t_nominal_ns"].to_numpy()
        self.t_host_ns = table["t_host_read_ns"].to_numpy()
        self.period_ns = int(self.metadata["sampling"]["nominal_period_ns"])
        self.tn = (self.t_nominal_ns - self.t_nominal_ns[0]) / 1e9
        self.dt_nominal = self.period_ns / 1e9
        self.effective_rate_hz = float(self.metadata["sampling"].get("effective_rate_hz") or 1e9 / self.period_ns)
        self.n = len(table)
        steps = np.diff(self.t_nominal_ns)
        self.gaps = int((steps != self.period_ns).sum())
        self.saturated = {"accel": ((self.counts[:, :3] <= INT16[0]) | (self.counts[:, :3] >= INT16[1])).sum(axis=0),
                          "gyro": ((self.counts[:, 3:] <= INT16[0]) | (self.counts[:, 3:] >= INT16[1])).sum(axis=0)}
        self.mounting = self.metadata.get("mounting", {}).get("description", "")

    @property
    def duration_s(self):
        return float(self.tn[-1])

    def provenance(self):
        return {"experiment_id": self.id, "csv_sha256": self.csv_sha256, "samples": self.n,
                "duration_nominal_s": self.duration_s, "effective_rate_hz": self.effective_rate_hz,
                "gaps": self.gaps, "checksums_ok": self.checksums["all_ok"], "mounting": self.mounting,
                "complete": self.summary.get("complete"), "verdict": self.summary.get("verdict")}


def trapezoid(y, dt):
    """Trapezoidal integral along axis 0 with a constant step."""
    y = np.asarray(y, dtype=float)
    return float(((y[1:] + y[:-1]) * 0.5).sum() * dt) if y.ndim == 1 else ((y[1:] + y[:-1]) * 0.5).sum(axis=0) * dt


def cumulative_trapezoid(y, dt):
    """Running trapezoidal integral starting at 0 (same length as y)."""
    y = np.asarray(y, dtype=float)
    inc = (y[1:] + y[:-1]) * 0.5 * dt
    zero = np.zeros((1,) + y.shape[1:])
    return np.concatenate([zero, np.cumsum(inc, axis=0)])


def file_digest(path):
    return sha256_file(path)
