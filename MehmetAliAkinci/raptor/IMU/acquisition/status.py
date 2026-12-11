"""State of the recorder and of the last recordings (scripts/status.sh) and a clean stop (scripts/stop.sh).

    python -m acquisition.status            # running recording, or the last result
    python -m acquisition.status --stop     # SIGTERM to the recorder, wait for its clean end
Read-only except --stop, which only sends a signal; the recorder closes its own files.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import sys
import time

from acquisition import system_info
from acquisition.preflight import recorder_running

ROOT = system_info.ROOT
RUN = ROOT / "run"


def hms(seconds):
    seconds = int(max(0, seconds))
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def age_s(utc_text):
    from datetime import datetime, timezone
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(utc_text)).total_seconds()
    except (TypeError, ValueError):
        return None


def show_running(data):
    elapsed, duration = data["elapsed_s"], data["duration_s"]
    stale = age_s(data.get("updated_utc"))
    print(f"RECORDING  {data['experiment_id']}  (pid {data['pid']})")
    print(f"  folder        {data['dir']}")
    print(f"  started (UTC) {data['started_utc']}")
    print(f"  elapsed       {hms(elapsed)} of {hms(duration)}  ({100 * elapsed / duration:.1f} %), "
          f"about {hms(duration - elapsed)} left")
    rate = data.get("rate_recent_hz")
    print(f"  samples       {data['samples']}  (written {data['rows_written']}), rate last minute "
          f"{rate if rate is not None else '-'} Hz")
    print(f"  data loss     estimated missing {data['estimated_missing_samples']}, gaps {data['gaps']}, "
          f"FIFO overflows {data['fifo_overflows']}, FIFO resets {data['fifo_resets']}, "
          f"I2C errors {data['i2c_errors']}, writer drops {data['writer_dropped_rows']}")
    print(f"  FIFO          max {data['fifo_max_bytes']} of {data['fifo_capacity_bytes']} bytes; writer queue "
          f"{data['writer_queue_depth']}; saturated samples {data['saturated_samples']}")
    print(f"  temperature   sensor {data['temperature_c']} C, Pi CPU {data['cpu_temperature_c']} C; disk free "
          f"{data['disk_free_bytes'] / 1e9:.1f} GB")
    if stale is not None and stale > 15:
        print(f"  WARNING: status not updated for {stale:.0f} s: the recorder may be stuck "
              f"(see {data['dir']}/recorder.log)")
    print(f"  last update   {data.get('updated_utc')} UTC")


def last_recordings(n=3):
    base = ROOT / "datasets" / "raw"
    folders = sorted((p.parent for p in base.glob("*/*/metadata.json")), key=lambda p: p.stat().st_mtime)
    out = []
    for folder in folders[-n:]:
        summary = folder / "summary.json"
        if summary.exists():
            try:
                s = json.loads(summary.read_text(encoding="utf-8"))
                state = f"{s.get('verdict')}, {s.get('stop_reason')}, {s.get('samples_written')} samples"
            except ValueError:
                state = "summary.json unreadable"
        else:
            state = "NOT CLOSED (no summary.json): interrupted by power loss or kill, see README"
        out.append((folder, state))
    return out


def status():
    running, data = recorder_running()
    if running:
        show_running(data)
        tmux = os.popen("tmux has-session -t raptor-imu 2>/dev/null && echo yes || echo no").read().strip()
        print(f"  tmux session  raptor-imu: {tmux}  (watch: tmux attach -t raptor-imu, leave with Ctrl-b d)")
        return 0
    print("NOT RECORDING")
    if data and data.get("pid"):
        print(f"  run/current.json names pid {data['pid']} ({data.get('experiment_id')}), which is not running: "
              "the recorder ended without closing (power loss or kill)")
    last = RUN / "last.json"
    if last.exists():
        try:
            info = json.loads(last.read_text(encoding="utf-8"))
            print(f"  last run      {info.get('experiment_id')}: {info.get('verdict')}, {info.get('stop_reason')}"
                  + (f", error: {info['error']}" if info.get("error") else "") + f" (ended {info.get('end_utc')})")
        except ValueError:
            pass
    for folder, state in last_recordings():
        print(f"  {folder.parent.name}/{folder.name}: {state}")
    return 0


def stop(timeout_s=60):
    running, data = recorder_running()
    if not running:
        print("No recording is running.")
        return 0
    pid = int(data["pid"])
    print(f"Stopping {data['experiment_id']} (pid {pid}) cleanly: SIGTERM ...", flush=True)
    os.kill(pid, signal.SIGTERM)
    t0 = time.monotonic()
    while Path(f"/proc/{pid}").exists() and time.monotonic() - t0 < timeout_s:
        time.sleep(0.5)
    if Path(f"/proc/{pid}").exists():
        print(f"The recorder is still running after {timeout_s} s; it is closing its files. Run this again or "
              "check scripts/status.sh. Do not kill -9 (the summary and checksums would be missing).")
        return 1
    last = RUN / "last.json"
    if last.exists():
        info = json.loads(last.read_text(encoding="utf-8"))
        samples = info.get("samples")
        print(f"Stopped: {info.get('experiment_id')}: {info.get('verdict')}, {info.get('stop_reason')}"
              + (f", {samples} samples" if samples is not None else "")
              + (f", error: {info['error']}" if info.get("error") else "")
              + f". Data kept in {info.get('dir')}")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stop", action="store_true")
    p.add_argument("--json", action="store_true", help="print run/current.json (or {}) and exit")
    args = p.parse_args(argv)
    if args.json:
        running, data = recorder_running()
        print(json.dumps({"running": running, "status": data or {}}, indent=1))
        return 0
    return stop() if args.stop else status()


if __name__ == "__main__":
    sys.exit(main())
