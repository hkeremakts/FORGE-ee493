"""Loads a recording, repeats its integrity checks (vectorized, full file) and analyses its two time columns."""
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from acquisition import schema
from analysis.validate_dataset import read_checksums, sha256_file


def checksum_report(folder):
    """SHA-256 of every listed file against checksums.sha256, plus the read-only state. Nothing is written."""
    folder = Path(folder)
    listed = read_checksums(folder / schema.CHECKSUMS_NAME)
    files = {}
    for name, digest in listed.items():
        path = folder / name
        actual = sha256_file(path) if path.exists() else None
        files[name] = {"expected": digest, "actual": actual, "ok": actual == digest,
                       "bytes": path.stat().st_size if path.exists() else None,
                       "read_only": path.exists() and not os.access(path, os.W_OK)}
    return {"all_ok": bool(files) and all(f["ok"] for f in files.values()) and schema.CSV_NAME in files,
            "all_read_only": all(f["read_only"] for f in files.values()), "files": files}


class Recording:
    """One recording in memory. `x` is (N, 6): accelerometer m/s^2 and gyroscope rad/s, from the raw counts."""

    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        self.id = self.folder.name
        self.metadata = json.loads((self.folder / schema.METADATA_NAME).read_text(encoding="utf-8"))
        summary = self.folder / schema.SUMMARY_NAME
        self.summary = json.loads(summary.read_text(encoding="utf-8")) if summary.exists() else {}
        self.scales = schema.Scales.from_metadata(self.metadata)
        self.period_ns = int(self.metadata["sampling"]["nominal_period_ns"])
        table = pd.read_csv(self.folder / schema.CSV_NAME, dtype=dict.fromkeys(schema.CSV_HEADER[:10], np.int64))
        if tuple(table.columns) != schema.CSV_HEADER:
            raise ValueError("unexpected CSV header")
        if len(table) < 1000:
            raise ValueError(f"{len(table)} samples: too short to characterize")
        self.sample_id = table["sample_id"].to_numpy()
        self.t_nominal_ns = table["t_nominal_ns"].to_numpy()
        self.host_ns = table["t_host_read_ns"].to_numpy()
        raw = table[list(schema.RAW_COLUMNS)].to_numpy()
        self.scale = np.array([self.scales.accel] * 3 + [self.scales.gyro] * 3)
        self.x = raw[:, :6] * self.scale
        self.temp = raw[:, 6] / self.scales.temp_lsb_per_c + self.scales.temp_offset_c
        self.integrity = self._integrity(table, raw)
        self.n = len(raw)
        self.tick = self.t_nominal_ns // self.period_ns
        cuts = np.flatnonzero(np.diff(self.tick) != 1) + 1
        edges = [0, *cuts.tolist(), self.n]
        self.segments = list(zip(edges[:-1], edges[1:]))
        self.timing, self.host_interval_ms = self._timing()
        self.fs = self.timing["effective_rate_hz"]
        self.t = (self.tick - self.tick[0]) / self.fs          # seconds of Pi time since the first sample
        self.duration_s = float(self.t[-1])

    def _integrity(self, table, raw):
        si = table[list(schema.SI_COLUMNS)].to_numpy()
        expected = np.column_stack([self.x, self.temp])
        tolerance = np.array([1e-7] * 3 + [1e-9] * 3 + [1e-4])
        step = np.diff(self.t_nominal_ns)
        checks = {
            "rows": len(table),
            "rows_match_summary": len(table) == self.summary.get("samples_written", -1),
            "missing_values": int(table.isna().to_numpy().sum()),
            "sample_id_continuous": bool(self.sample_id[0] == 0 and (np.diff(self.sample_id) == 1).all()),
            "t_nominal_steps_whole_periods": bool(((step % self.period_ns) == 0).all() and (step > 0).all()),
            "t_nominal_gaps": int((step != self.period_ns).sum()),
            "missing_samples_by_t_nominal": int((step // self.period_ns - 1).sum()),
            "t_host_read_never_decreases": bool((np.diff(self.host_ns) >= 0).all()),
            "raw_values_int16": bool((raw >= -32768).all() and (raw <= 32767).all()),
            "saturated_samples": int(((raw[:, :6] == 32767) | (raw[:, :6] == -32768)).sum()),
            "si_columns_equal_raw_times_scale": bool((np.abs(si - expected) <= tolerance).all()),
        }
        checks["ok"] = bool(checks["rows_match_summary"] and not checks["missing_values"]
                            and checks["sample_id_continuous"] and checks["t_nominal_steps_whole_periods"]
                            and checks["t_host_read_never_decreases"] and checks["raw_values_int16"]
                            and checks["si_columns_equal_raw_times_scale"])
        return checks

    def _timing(self):
        """Two different clocks: the sample index (sensor clock) and the Pi's FIFO read time. No sampling jitter."""
        k = (self.tick - self.tick[0]).astype(float)
        h = (self.host_ns - self.host_ns[0]) / 1e9
        period, offset = np.polyfit(k, h, 1)
        reads, per_read = np.unique(self.host_ns, return_counts=True)
        interval_ms = np.diff(reads) / 1e6
        residual_ms = (h - (offset + period * k)) * 1e3
        local = []
        width = int(round(600 / period))
        for a in range(0, self.n - width + 1, width):
            p = np.polyfit(k[a:a + width] - k[a], h[a:a + width] - h[a], 1)[0]
            local.append({"t_mid_min": float((k[a] + width / 2) * period / 60), "rate_hz": float(1 / p),
                          "temperature_c": float(self.temp[a:a + width].mean())})
        rates = np.array([b["rate_hz"] for b in local])
        rate = 1 / period
        report = {
            "effective_rate_hz": float(rate),
            "effective_rate_hz_in_metadata": self.metadata["sampling"].get("effective_rate_hz"),
            "nominal_rate_hz": 1e9 / self.period_ns,
            "rate_error_ppm": float((rate * self.period_ns / 1e9 - 1) * 1e6),
            "method": "least-squares slope of t_host_read_ns against the sample index (Pi CLOCK_MONOTONIC units)",
            "local_rate_10min": local,
            "local_rate_range_hz": [float(rates.min()), float(rates.max())] if len(rates) else None,
            "t_nominal_distinct_steps_ns": np.unique(np.diff(self.t_nominal_ns))[:10].tolist(),
            "t_nominal_statement": "t_nominal_ns is the sample index times the nominal period by construction. Its "
                                   "constant step says nothing about sampling jitter.",
            "host_read_interval_ms": {"median": float(np.median(interval_ms)), "mean": float(interval_ms.mean()),
                                      "std": float(interval_ms.std()), "p0.1": float(np.percentile(interval_ms, .1)),
                                      "p99.9": float(np.percentile(interval_ms, 99.9)),
                                      "max": float(interval_ms.max())},
            "samples_per_host_read": {str(int(v)): int(c) for v, c in zip(*np.unique(per_read, return_counts=True))},
            "host_minus_linear_fit_ms": {"std": float(residual_ms.std()), "min": float(residual_ms.min()),
                                         "max": float(residual_ms.max())},
            "host_statement": "t_host_read_ns is when the Pi finished reading the FIFO. Its spread is polling and I2C "
                              "delay plus slow clock drift, not the sensor's sampling jitter. Sampling jitter cannot "
                              "be measured with this recording.",
            "segments": len(self.segments),
        }
        return report, interval_ms

    def slice(self, t0_s, t1_s=None):
        """Index range [i0, i1) of t0 <= t < t1."""
        i0 = int(np.searchsorted(self.t, t0_s, "left"))
        i1 = self.n if t1_s is None else int(np.searchsorted(self.t, t1_s, "left"))
        return i0, i1

    def segments_in(self, i0, i1):
        """Gap-free index ranges inside [i0, i1)."""
        return [(max(a, i0), min(b, i1)) for a, b in self.segments if min(b, i1) - max(a, i0) > 1]


def block_means(values, size):
    """Means over consecutive blocks of `size` samples (an incomplete last block is dropped)."""
    m = len(values) // size
    return values[:m * size].reshape((m, size) + values.shape[1:]).mean(axis=1)


def block_stds(values, size):
    m = len(values) // size
    return values[:m * size].reshape((m, size) + values.shape[1:]).std(axis=1, ddof=1)
