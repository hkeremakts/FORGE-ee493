"""datasets/manifest.json: where each recording is, what it is, its checksums and its validation state.

The manifest is small and tracked by Git; the recordings themselves are not. One entry per experiment id and
location. Entries are only added or updated, never removed automatically.

    python -m analysis.manifest list
    python -m analysis.manifest add <folder> [--source-host forge-pi --source-path /home/raptor/...]
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from acquisition import schema  # noqa: E402

MANIFEST = ROOT / "datasets" / "manifest.json"
FORMAT = "raptor-imu-dataset-manifest/1"


def load(path=MANIFEST):
    path = Path(path)
    if not path.exists():
        return {"format": FORMAT, "description": "Raw IMU recordings: location, identity, checksums, validation. "
                                                 "Raw data are not in Git (see datasets/README.md).",
                "datasets": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("format") != FORMAT:
        raise ValueError(f"{path}: unexpected manifest format {data.get('format')}")
    return data


def save(data, path=MANIFEST):
    path = Path(path)
    data["datasets"].sort(key=lambda e: (e.get("start_utc") or "", e["experiment_id"]))
    data["updated_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def entry_from_folder(folder, report=None, source=None):
    folder = Path(folder).resolve()
    metadata = json.loads((folder / schema.METADATA_NAME).read_text(encoding="utf-8"))
    summary_path = folder / schema.SUMMARY_NAME
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
    checksums = {}
    if (folder / schema.CHECKSUMS_NAME).exists():
        for line in (folder / schema.CHECKSUMS_NAME).read_text(encoding="ascii").splitlines():
            if line.strip():
                digest, name = line.split(None, 1)
                checksums[name.strip()] = digest
    files = []
    for name in schema.DATASET_FILES + (schema.CHECKSUMS_NAME,):
        p = folder / name
        if p.exists():
            files.append({"name": name, "bytes": p.stat().st_size, "sha256": checksums.get(name)})
    try:
        rel = folder.relative_to(ROOT).as_posix()
    except ValueError:
        rel = str(folder)
    sensor = metadata["sensor"]
    entry = {
        "experiment_id": metadata["experiment"]["id"],
        "kind": metadata["experiment"]["kind"],
        "tag": metadata["experiment"]["tag"],
        "location": "local",
        "path": rel,
        "start_utc": metadata["time"]["start_utc"],
        "end_utc": metadata["time"].get("end_utc"),
        "requested_duration_s": metadata["experiment"]["requested_duration_s"],
        "recorded_duration_s": summary.get("recorded_duration_s"),
        "samples": summary.get("samples_written"),
        "complete": bool(summary.get("complete")),
        "verdict": summary.get("verdict", "no summary: not closed cleanly"),
        "stop_reason": summary.get("stop_reason"),
        "sensor": {"model": sensor["model_detected"], "who_am_i": sensor["who_am_i"], "label": sensor["label"],
                   "fingerprint": (sensor.get("fingerprint") or {}).get("hex")},
        "thermal_start": metadata.get("thermal_start", {}).get("label"),
        "effective_rate_hz": metadata["sampling"].get("effective_rate_hz"),
        "data_format": metadata.get("data_format"),
        "software": {"version": metadata["software"]["version"],
                     "commit": metadata["software"]["git"].get("commit"),
                     "dirty": metadata["software"]["git"].get("dirty")},
        "files": files,
        "total_bytes": sum(f["bytes"] for f in files),
        "simulated": metadata["experiment"].get("simulated_sensor", False),
    }
    if report is not None:
        entry["validation"] = {"status": report.get("status"), "validated_utc": report.get("validated_utc"),
                               "validator": report.get("validator"),
                               "report": _rel(report.get("report_path")),
                               "failed_checks": [c["check"] for c in report.get("checks", []) if c["result"] == "fail"],
                               "warnings": [c["check"] for c in report.get("checks", []) if c["result"] == "warn"]}
    if source:
        entry["source"] = source
    return entry


def _rel(path):
    if not path:
        return None
    try:
        return Path(path).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def upsert_from_folder(folder, report=None, source=None, path=MANIFEST):
    data = load(path)
    entry = entry_from_folder(folder, report, source)
    for i, old in enumerate(data["datasets"]):
        if old["experiment_id"] == entry["experiment_id"] and old.get("location") == entry["location"]:
            if "source" not in entry and "source" in old:
                entry["source"] = old["source"]
            if "validation" not in entry and "validation" in old:
                entry["validation"] = old["validation"]
            data["datasets"][i] = entry
            break
    else:
        data["datasets"].append(entry)
    save(data, path)
    return entry


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    add = sub.add_parser("add")
    add.add_argument("folder")
    add.add_argument("--source-host")
    add.add_argument("--source-path")
    add.add_argument("--report", help="validation.json to attach")
    args = p.parse_args(argv)
    if args.command == "list":
        for e in load()["datasets"]:
            v = (e.get("validation") or {}).get("status", "not validated")
            print(f"{e['experiment_id']:45s} {e['verdict']:24s} {e.get('samples') or 0:>9} samples  {v}  {e['path']}")
        return 0
    report = json.loads(Path(args.report).read_text(encoding="utf-8")) if args.report else None
    if report is not None:
        report["report_path"] = args.report
    source = None
    if args.source_host:
        source = {"host": args.source_host, "path": args.source_path,
                  "downloaded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    entry = upsert_from_folder(args.folder, report, source)
    print(f"manifest: {entry['experiment_id']} -> {entry['path']} ({entry['verdict']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
