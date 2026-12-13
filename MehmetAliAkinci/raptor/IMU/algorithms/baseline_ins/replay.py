"""Offline INS replay of a raw recording (standard library only; runs on the Pi and the PC).

The replay feeds the raw counts of datasets/raw/<kind>/<id>/imu_raw.csv, row by row, through the SAME
NavigationPipeline (calibrator + navigator) that the live runner uses. The raw folder is never written: its
checksums are verified before and after, and an output path inside it is refused.

Outputs (default datasets/processed/<id>/baseline_ins/<profile_id>/, ignored by Git):
    navigation.csv              one row per input sample after the start of navigation (state.OUTPUT_HEADER)
    navigation_metadata.json    calibration + navigation metadata, input checksums, configuration hashes, counters
"""
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import sys
import time

from calibration import replay as cal_replay
from calibration.errors import RawDataProtectionError

from algorithms.baseline_ins.config import display_path
from algorithms.baseline_ins.navigator import NavigationPipeline
from algorithms.baseline_ins.state import OUTPUT_COLUMNS_DOC, OUTPUT_HEADER

IMU_ROOT = cal_replay.IMU_ROOT
PROCESSED_ROOT = cal_replay.PROCESSED_ROOT
RAW_ROOT = cal_replay.RAW_ROOT
REPLAY_FORMAT = "raptor-imu-ins-replay/1"


def default_out_dir(experiment_id, profile_id, algorithm="baseline_ins"):
    return PROCESSED_ROOT / experiment_id / algorithm / profile_id


def iter_navigation(folder, pipeline, metadata=None, limit=None):
    """Yield NavOutput for every raw row of a recording (None-free: samples before navigation are not yielded)."""
    metadata = metadata or cal_replay.load_metadata(folder)
    for raw in cal_replay.iter_raw_samples(folder, metadata, limit=limit):
        out = pipeline.process(raw)
        if out is not None:
            yield out
    pipeline.finish()


def replay(folder, profile, mounting=None, config=None, *, covariance=None, out_dir=None, write_csv=True,
           csv_every=1, verify=True, sink=None, limit=None, progress=None, pipeline_factory=None,
           algorithm="baseline_ins"):
    """Navigate a whole recording. Returns the metadata dict (also written as navigation_metadata.json).

    sink: optional callable receiving every NavOutput (used by the evaluation to keep arrays in memory).
    csv_every: write every n-th navigation row (the first epoch and every non-propagated row are always written).
    pipeline_factory: optional callable(metadata) -> pipeline replacing NavigationPipeline.for_recording (a later
    stage's pipeline with the same process()/finish()/metadata() interface); algorithm names the default output
    folder datasets/processed/<id>/<algorithm>/<profile>/."""
    folder = Path(folder).resolve()
    metadata = cal_replay.load_metadata(folder)
    out_dir = Path(out_dir) if out_dir else default_out_dir(folder.name, profile.profile_id, algorithm)
    if cal_replay._inside(out_dir, folder) or (write_csv and cal_replay._inside(out_dir, RAW_ROOT)):
        raise RawDataProtectionError(f"{out_dir}: output inside a raw recording folder is not allowed")
    before = cal_replay.verify_checksums(folder) if verify else None
    if before is not None and not all(before.values()):
        raise RawDataProtectionError(f"{folder}: checksum mismatch before replay: {before}")

    if pipeline_factory is None:
        pipeline = NavigationPipeline.for_recording(metadata, profile, mounting, config, covariance=covariance)
    else:
        pipeline = pipeline_factory(metadata)
    header = getattr(pipeline, "output_header", OUTPUT_HEADER)
    handle = writer = None
    if write_csv:
        out_dir.mkdir(parents=True, exist_ok=True)
        handle = open(out_dir / "navigation.csv", "w", newline="", encoding="utf-8")
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
    rows = n = 0
    t_start = time.perf_counter()
    try:
        for out in iter_navigation(folder, pipeline, metadata, limit=limit):
            if sink is not None:
                sink(out)
            if writer and (n % csv_every == 0 or out.step != "propagated"):
                writer.writerow(out.as_row())
                rows += 1
            n += 1
            if progress and n % 500000 == 0:
                progress(f"  {n} navigation epochs")
    finally:
        if handle:
            handle.close()
    elapsed = time.perf_counter() - t_start
    after = cal_replay.verify_checksums(folder) if verify else None
    if after is not None and after != before:
        raise RawDataProtectionError(f"{folder}: raw files changed during replay: {before} -> {after}")
    result = {
        "format": REPLAY_FORMAT,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "experiment_id": folder.name,
        "input": {"folder": folder.name, "csv_sha256": cal_replay.sha256_file(folder / "imu_raw.csv"),
                  "checksums_verified_before_and_after": bool(verify), "source_columns": "raw counts",
                  "row_limit": limit},
        "output": {"folder": display_path(out_dir) if write_csv else None, "csv": "navigation.csv" if write_csv else None,
                   "rows_written": rows, "navigation_epochs": n, "csv_every": csv_every,
                   "columns": list(header),
                   "column_notes": getattr(pipeline, "output_columns_doc", OUTPUT_COLUMNS_DOC)},
        "run": {"wall_time_s": elapsed, "python": sys.version.split()[0], "platform": platform.platform(),
                "machine": platform.machine(), "note": "offline replay timing; not a real-time measurement"},
        **pipeline.metadata(),
    }
    if write_csv:
        (out_dir / "navigation_metadata.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    return result
