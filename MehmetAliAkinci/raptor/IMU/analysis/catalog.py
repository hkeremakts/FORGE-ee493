"""Lists the recordings under datasets/raw/<kind>/ as JSON (used by scripts/download.ps1 over SSH).

    python -m analysis.catalog --kind static
Read-only. A recording that is still being written (the running recorder's folder) is marked "recording".
"""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from acquisition import schema, system_info  # noqa: E402


def catalog(kind="static", root=None):
    base = Path(root or ROOT / "datasets" / "raw") / kind
    active = system_info.active_recording_dir()
    out = []
    if not base.is_dir():
        return out
    for folder in sorted(p for p in base.iterdir() if p.is_dir()):
        meta_path = folder / schema.METADATA_NAME
        if not meta_path.exists():
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except ValueError:
            meta = {}
        summary = None
        if (folder / schema.SUMMARY_NAME).exists():
            try:
                summary = json.loads((folder / schema.SUMMARY_NAME).read_text(encoding="utf-8"))
            except ValueError:
                summary = None
        recording = system_info.same_path(active, folder)
        if recording:
            state = "recording"
        elif summary is None:
            state = "interrupted"
        else:
            state = "complete" if summary.get("complete") else "incomplete"
        files = {p.name: p.stat().st_size for p in folder.iterdir() if p.is_file()}
        out.append({
            "experiment_id": folder.name, "path": str(folder.resolve()), "state": state,
            "tag": folder.name.split("_")[0],
            "verdict": summary.get("verdict") if summary else None,
            "stop_reason": summary.get("stop_reason") if summary else None,
            "start_utc": (meta.get("time") or {}).get("start_utc"),
            "requested_duration_s": (meta.get("experiment") or {}).get("requested_duration_s"),
            "samples": summary.get("samples_written") if summary else None,
            "has_checksums": (folder / schema.CHECKSUMS_NAME).exists(),
            "files": files, "total_bytes": sum(files.values()),
        })
    out.sort(key=lambda e: (e["start_utc"] or "", e["experiment_id"]))
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kind", default="static")
    args = p.parse_args(argv)
    print(json.dumps({"root": str(ROOT), "kind": args.kind, "recordings": catalog(args.kind)}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
