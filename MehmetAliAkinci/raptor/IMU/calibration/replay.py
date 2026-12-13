"""Offline replay of a raw recording through the calibrator (standard library only; runs on the Pi and the PC).

Reads datasets/raw/<kind>/<id>/imu_raw.csv from the RAW COUNTS (full precision; the SI columns are rounded), feeds
every row to ImuCalibrator and writes the calibrated stream to a separate folder (default
datasets/processed/<id>/<profile_id>/). The raw folder is never written: the output path is refused if it lies inside
it, and the raw checksums are verified before and after the replay.
"""
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path

from acquisition import schema
from analysis.validate_dataset import read_checksums, sha256_file
from calibration.calibrator import ImuCalibrator
from calibration.errors import RawDataProtectionError
from calibration.interface import RawImuSample

IMU_ROOT = Path(__file__).resolve().parent.parent
RAW_ROOT = IMU_ROOT / "datasets" / "raw"
PROCESSED_ROOT = IMU_ROOT / "datasets" / "processed"

CALIBRATED_HEADER = ("sample_id", "t_sensor_ns", "t_host_ns", "dt_s",
                     "ax_raw", "ay_raw", "az_raw", "gx_raw", "gy_raw", "gz_raw",
                     "ax", "ay", "az", "gx", "gy", "gz", "temperature_c",
                     "calibration_status", "valid", "ready", "timestamp_state", "missing_before", "quality_flags")


def find_recording(name_or_path):
    """Recording folder from a path, an experiment id or a unique tag (e.g. IMUSTATICV1)."""
    path = Path(name_or_path)
    if path.is_dir():
        return path.resolve()
    matches = [p for p in RAW_ROOT.glob("*/*") if p.is_dir() and (p.name == name_or_path or
                                                                 p.name.split("_")[0] == name_or_path)]
    if len(matches) != 1:
        raise FileNotFoundError(f"{name_or_path!r}: {len(matches)} matching recordings under {RAW_ROOT}")
    return matches[0].resolve()


def verify_checksums(folder):
    """{file: ok} for every file listed in checksums.sha256; raises if the list is missing."""
    listed = read_checksums(Path(folder) / schema.CHECKSUMS_NAME)
    if not listed:
        raise RawDataProtectionError(f"{folder}: no checksums.sha256; refusing to treat it as a closed recording")
    return {name: (Path(folder) / name).exists() and sha256_file(Path(folder) / name) == digest
            for name, digest in listed.items()}


def load_metadata(folder):
    return json.loads((Path(folder) / schema.METADATA_NAME).read_text(encoding="utf-8"))


def iter_raw_samples(folder, metadata=None, limit=None):
    """RawImuSample per CSV row, converted from the raw counts with the recording's own scales."""
    metadata = metadata or load_metadata(folder)
    scales = schema.Scales.from_metadata(metadata)
    with open(Path(folder) / schema.CSV_NAME, newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        header = tuple(next(reader))
        if header != schema.CSV_HEADER:
            raise ValueError(f"{folder}: unexpected CSV header")
        for n, row in enumerate(reader):
            if limit is not None and n >= limit:
                break
            counts = tuple(int(row[i]) for i in range(3, 9))
            yield RawImuSample.from_counts(
                sample_id=int(row[0]), t_sensor_ns=int(row[1]), counts=counts, temp_count=int(row[9]),
                t_host_ns=int(row[2]), accel_lsb_per_g=scales.accel_lsb_per_g,
                gyro_lsb_per_dps=scales.gyro_lsb_per_dps, temp_lsb_per_c=scales.temp_lsb_per_c,
                temp_offset_c=scales.temp_offset_c)


def _inside(child, parent):
    try:
        Path(child).resolve().relative_to(Path(parent).resolve())
        return True
    except ValueError:
        return False


def make_calibrator(profile, metadata, mounting=None):
    period = int(metadata["sampling"]["nominal_period_ns"])
    configuration = (metadata.get("sensor") or {}).get("configuration") or {}
    accel_g = float(configuration.get("accel_range_g", 2))
    gyro_dps = float(configuration.get("gyro_range_dps", 250))
    expected = (profile.sensor.get("accel_full_scale_g"), profile.sensor.get("gyro_full_scale_dps"))
    if expected != (None, None) and (expected[0] != accel_g or expected[1] != gyro_dps):
        raise ValueError(f"profile {profile.profile_id} was made for +-{expected[0]} g / +-{expected[1]} deg/s, the "
                         f"recording uses +-{accel_g:g} g / +-{gyro_dps:g} deg/s")
    return ImuCalibrator(profile, mounting, period_ns=period, accel_full_scale_g=accel_g,
                         gyro_full_scale_dps=gyro_dps)


def replay(folder, profile, mounting=None, out_dir=None, write_csv=True, verify=True, progress=None):
    """Calibrate a whole recording. Returns the metadata dict that is also written to calibration_metadata.json."""
    folder = Path(folder).resolve()
    metadata = load_metadata(folder)
    out_dir = Path(out_dir) if out_dir else PROCESSED_ROOT / folder.name / profile.profile_id
    if _inside(out_dir, folder) or (write_csv and _inside(out_dir, RAW_ROOT)):
        raise RawDataProtectionError(f"{out_dir}: output inside a raw recording folder is not allowed")
    before = verify_checksums(folder) if verify else None
    if before is not None and not all(before.values()):
        raise RawDataProtectionError(f"{folder}: checksum mismatch before replay: {before}")

    cal = make_calibrator(profile, metadata, mounting)
    stats = _Stats()
    writer = handle = None
    if write_csv:
        out_dir.mkdir(parents=True, exist_ok=True)
        handle = open(out_dir / "calibrated.csv", "w", newline="", encoding="utf-8")
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(CALIBRATED_HEADER)
    try:
        for n, sample in enumerate(cal.process_many(iter_raw_samples(folder, metadata))):
            stats.add(sample, profile.gravity_m_s2)
            if writer:
                q = sample.quality
                writer.writerow([sample.sample_id, sample.t_sensor_ns, sample.t_host_ns,
                                 "" if sample.dt_s is None else f"{sample.dt_s:.9f}",
                                 *(f"{v:.7f}" for v in sample.accel_raw_m_s2), *(f"{v:.9f}" for v in sample.gyro_raw_rad_s),
                                 *(f"{v:.7f}" for v in sample.accel_m_s2), *(f"{v:.9f}" for v in sample.gyro_rad_s),
                                 "" if sample.temperature_c is None else f"{sample.temperature_c:.4f}",
                                 sample.calibration_status, int(q.valid), int(sample.ready), q.timestamp,
                                 q.missing_before, q.flags()])
            if progress and n and n % 500000 == 0:
                progress(f"  {n} samples")
        cal.finish_startup()
    finally:
        if handle:
            handle.close()
    after = verify_checksums(folder) if verify else None
    if after is not None and after != before:
        raise RawDataProtectionError(f"{folder}: raw files changed during replay: {before} -> {after}")
    result = {
        "format": "raptor-imu-calibrated-replay/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "experiment_id": folder.name,
        "input": {"folder": folder.name, "csv_sha256": sha256_file(folder / schema.CSV_NAME),
                  "checksums_verified_before_and_after": bool(verify), "source_columns": "raw counts"},
        "output": {"folder": str(out_dir) if write_csv else None, "csv": "calibrated.csv" if write_csv else None,
                   "columns": list(CALIBRATED_HEADER),
                   "quality_flags_bits": "0-2 accel x/y/z saturated, 3-5 gyro x/y/z saturated, 6 non-finite"},
        "calibration": cal.metadata(),
        "statistics": stats.summary(),
    }
    if write_csv:
        (out_dir / "calibration_metadata.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    return result


class _Stats:
    """Running raw-vs-calibrated statistics of a replay (pure Python, constant memory)."""

    def __init__(self):
        self.n = self.ready = 0
        self.by_status = {}
        self.raw_norm = _Moments()
        self.cal_norm = _Moments()
        self.raw_norm_err2 = 0.0
        self.cal_norm_err2 = 0.0
        self.gyro_raw = [_Moments() for _ in range(3)]
        self.gyro_cal = [_Moments() for _ in range(3)]

    def add(self, s, g):
        self.n += 1
        self.by_status[s.calibration_status] = self.by_status.get(s.calibration_status, 0) + 1
        if not s.ready:
            return
        self.ready += 1
        rn = math.sqrt(sum(v * v for v in s.accel_raw_m_s2))
        cn = math.sqrt(sum(v * v for v in s.accel_m_s2))
        self.raw_norm.add(rn)
        self.cal_norm.add(cn)
        self.raw_norm_err2 += (rn - g) ** 2
        self.cal_norm_err2 += (cn - g) ** 2
        for i in range(3):
            self.gyro_raw[i].add(s.gyro_raw_rad_s[i])
            self.gyro_cal[i].add(s.gyro_rad_s[i])

    def summary(self):
        k = max(self.ready, 1)
        deg = 180 / math.pi
        return {"samples": self.n, "ready_samples": self.ready, "samples_by_status": self.by_status,
                "over": "ready samples only (after a successful startup window for profiles with startup bias)",
                "accel_norm_mean_m_s2": {"raw": self.raw_norm.mean, "calibrated": self.cal_norm.mean},
                "accel_norm_rmse_vs_g_m_s2": {"raw": math.sqrt(self.raw_norm_err2 / k),
                                              "calibrated": math.sqrt(self.cal_norm_err2 / k)},
                "gyro_mean_deg_s": {"raw": [m.mean * deg for m in self.gyro_raw],
                                    "calibrated": [m.mean * deg for m in self.gyro_cal]},
                "gyro_std_deg_s": {"raw": [m.std * deg for m in self.gyro_raw],
                                   "calibrated": [m.std * deg for m in self.gyro_cal]}}


class _Moments:
    def __init__(self):
        self.n, self.mean, self._m2 = 0, 0.0, 0.0

    def add(self, x):
        self.n += 1
        d = x - self.mean
        self.mean += d / self.n
        self._m2 += d * (x - self.mean)

    @property
    def std(self):
        return math.sqrt(self._m2 / (self.n - 1)) if self.n > 1 else 0.0
