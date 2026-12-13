"""Command line of the calibration study (PC; needs requirements-analysis.txt).

    python -m analysis.calibration_study all [--no-figures] [--out DIR]     everything + report.md
    python -m analysis.calibration_study accel | gyro | static              one part (JSON + console summary)
    python -m analysis.calibration_study experiment TAG                     one recording, by its registry role
    python -m analysis.calibration_study inventory                          registry roles and files on disk

Reads raw recordings (checksums verified), never writes into them. Output: results/calibration_study/.
"""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import platform
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import yaml  # noqa: E402

from analysis.calibration_study import VERSION, AXES, figures, registry, report, rotation, study  # noqa: E402
from analysis.calibration_study.data import Rec  # noqa: E402
from analysis.characterize import clean, git_state, write_json  # noqa: E402
from calibration import profiles  # noqa: E402

CONFIG = ROOT / "configs" / "calibration" / "analysis.yaml"
OUT = ROOT / "results" / "calibration_study"
ALLAN = ROOT / "results" / "ALLAN_MPU6500_5H_20261212_025715" / "characterization" / "allan_parameters.json"


def load_config(path=CONFIG):
    cfg = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if cfg.get("format") != "raptor-imu-calibration-analysis-config/1":
        raise SystemExit(f"{path}: not a calibration analysis configuration")
    return cfg


def code_digest():
    digest = hashlib.sha256()
    files = sorted(HERE.glob("*.py")) + sorted((ROOT / "calibration").glob("*.py"))
    for path in files:
        digest.update(path.name.encode() + b"\0" + path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return {"sha256": digest.hexdigest(), "files": len(files)}


def strip_private(value):
    """Drop keys starting with '_' (large arrays for figures) before writing JSON."""
    if isinstance(value, dict):
        return {k: strip_private(v) for k, v in value.items() if not str(k).startswith("_")}
    if isinstance(value, list):
        return [strip_private(v) for v in value]
    return value


def manifest(reg, cfg, st, inventory, started):
    git = git_state()
    configs = [CONFIG, registry.REGISTRY_PATH, *sorted(profiles.PROFILES_DIR.glob("*.yaml"))]
    return {
        "analysis": VERSION, "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "runtime_s": round(time.time() - started, 1),
        "software": {"commit": git["commit"], "code_modified": bool(git["analysis_code_modified"]),
                     "code_digest": code_digest(), "python": platform.python_version(), "numpy": np.__version__,
                     "platform": platform.platform()},
        "configs": {Path(p).relative_to(ROOT).as_posix(): profiles.file_sha256(p) for p in configs},
        "config_version": cfg["config_version"], "registry_version": reg.data["registry_version"],
        "profiles_used": {"accelerometer_coefficients": "validated_default", "historical_gyro_scale":
                          "experimental_gyro_scale"},
        "timestamp_convention": "integration dt = t_nominal_ns step (10 ms); effective-rate dt as sensitivity only",
        "quality_thresholds": cfg["rotation"]["quality"], "window_detection": cfg["rotation"]["window_detection"],
        "inventory": inventory, "missing": sorted(set(st.missing)),
        "roles": {"fit": "coefficient estimation", "validation": "independent check, never fitted",
                  "diagnostic": "reported only", "excluded": "failed/superseded, never used"},
    }


def inventory_rows(reg, st):
    rows = []
    for item in reg.inventory():
        rec = st._cache.get(item["tag"])
        if rec is None and item["present"] and item["role"] != "not_registered":
            try:
                rec = Rec(reg.folder(item["tag"]))
            except ValueError as error:
                item["checksum_error"] = str(error)
        if rec is not None:
            item.update({"csv_sha256": rec.csv_sha256, "samples": rec.n, "duration_s": round(rec.duration_s, 2),
                         "effective_rate_hz": rec.effective_rate_hz, "gaps": rec.gaps,
                         "mounting": rec.mounting, "checksums_ok": rec.checksums["all_ok"]})
        rows.append(item)
    return rows


def write_csv(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        w = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for row in rows:
            w.writerow(clean(row))


def gyro_rows(gyro):
    rows = []
    for a in AXES:
        for role, recs in gyro["axes"][a]["records"].items():
            for r in recs:
                if "error" in r:
                    rows.append({"tag": r["tag"], "axis": a, "role": role, "error": r["error"]})
                    continue
                o, c = r["angles"]["offline_interpolated"], r["angles"]["startup_causal"]
                rows.append({"tag": r["tag"], "experiment_id": r["experiment_id"], "axis": a, "role": role,
                             "reference_deg": r["reference_deg"], "main_offline_deg": o["main_deg"],
                             "projected_offline_deg": o["projected_deg"], "main_causal_deg": c["main_deg"],
                             "scale_main_offline": r["scale_candidate"]["main_offline"],
                             "scale_projected_offline": r["scale_candidate"]["projected_offline"],
                             "axis_misalignment_deg": r["axis_misalignment_deg"],
                             "inclination_change_deg": r["inclination_change_deg"],
                             "transverse_peak_deg": r["transverse"]["peak_angle_deg"],
                             "reverse_deg": r["reverse_angle_deg"],
                             "window_angle_range_deg": r["sensitivity"]["angle_range_deg"],
                             "temperature_range_c": r["temperature_c"]["max"] - r["temperature_c"]["min"],
                             "saturated": sum(r["saturated_samples"]["accel"]) + sum(r["saturated_samples"]["gyro"]),
                             "quality_failed": ";".join(r["quality"]["failed"]), "error": ""})
    return rows


def run_all(out=OUT, make_figures=True, progress=print):
    started = time.time()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    reg = registry.Registry()
    st = study.Study(reg, cfg, progress)
    acc, gyro, static = st.accelerometer(), st.gyroscope(), st.static_drift()
    repro = study.reproduction(acc, gyro, static, cfg["historical"])
    inventory = inventory_rows(reg, st)
    man = manifest(reg, cfg, st, inventory, started)
    written = []
    if make_figures:
        progress("figures")
        recs = sorted(st._cache.values(), key=lambda r: r.id.split("_", 3)[3])
        written = figures.make_all(out / "figures", acc, gyro, static, recs, ALLAN)
    write_json(out / "accelerometer.json", strip_private(acc))
    write_json(out / "gyroscope.json", strip_private(gyro))
    write_json(out / "static_drift.json", strip_private(static))
    write_json(out / "reproduction.json", repro)
    man["outputs"] = ["report.md", "analysis_manifest.json", "accelerometer.json", "gyroscope.json", "static_drift.json",
                      "reproduction.json", "gyroscope_recordings.csv", "static_drift_checkpoints.csv",
                      "dataset_inventory.csv", *(f"figures/{n}" for n in written)]
    write_json(out / "analysis_manifest.json", man)
    write_csv(out / "gyroscope_recordings.csv", gyro_rows(gyro),
              ["tag", "experiment_id", "axis", "role", "reference_deg", "main_offline_deg", "projected_offline_deg",
               "main_causal_deg", "scale_main_offline", "scale_projected_offline", "axis_misalignment_deg",
               "inclination_change_deg", "transverse_peak_deg", "reverse_deg", "window_angle_range_deg",
               "temperature_range_c", "saturated", "quality_failed", "error"])
    if static.get("available"):
        write_csv(out / "static_drift_checkpoints.csv", static["checkpoints"], list(static["checkpoints"][0].keys()))
    write_csv(out / "dataset_inventory.csv", inventory,
              ["tag", "experiment_id", "role", "group", "reference_deg", "reason", "present", "samples", "duration_s",
               "effective_rate_hz", "gaps", "checksums_ok", "csv_sha256", "mounting"])
    (out / "report.md").write_text(report.build(man, acc, gyro, static, repro, written, cfg), encoding="utf-8",
                                   newline="\n")
    progress(f"written to {out} in {time.time() - started:.1f} s")
    return {"accelerometer": acc, "gyroscope": gyro, "static": static, "reproduction": repro, "manifest": man}


def print_reproduction(repro):
    for r in repro:
        value = "-" if r["reproduced"] is None else f"{r['reproduced']:.9f}"
        print(f"  {r['quantity']:40s} historical {r['historical']!s:>14}  now {value:>16}  {r['status']}")


def run_experiment(tag, cfg, progress=print):
    reg = registry.Registry()
    role = reg.role(tag)
    folder = reg.folder(tag)
    if folder is None:
        raise SystemExit(f"{tag}: not on this computer")
    st = study.Study(reg, cfg, progress)
    rec = st.rec(tag)
    print(f"{rec.id}: role {role or 'not registered'}; {rec.n} samples, {rec.duration_s:.2f} s nominal, "
          f"{rec.effective_rate_hz:.4f} Hz effective, gaps {rec.gaps}, checksums OK; mounting: {rec.mounting}")
    if tag in reg.references:
        r = rotation.analyse(rec, reg.axis_of[tag], reg.references[tag], cfg["rotation"], st.validated, st.g)
        o = r["angles"]["offline_interpolated"]
        print(f"  reference {r['reference_deg']:+.0f} deg; main offline {o['main_deg']:+.3f}, projected "
              f"{o['projected_deg']:+.3f}, main causal {r['angles']['startup_causal']['main_deg']:+.3f} deg")
        print(f"  angle/ref {r['scale_candidate']['main_offline']:.6f}; misalignment {r['axis_misalignment_deg']:.2f} deg; "
              f"transverse {r['transverse']['peak_angle_deg']:.2f} deg; reverse {r['reverse_angle_deg']:.2f} deg")
        print(f"  quality: {'all criteria passed' if r['quality']['passed_all'] else 'FAILED ' + ', '.join(r['quality']['failed'])}")
        result = r
    else:
        mean = rec.accel.mean(axis=0)
        cal = np.array(st.validated.correct_accel(mean))
        g = st.g
        print(f"  mean specific force raw {np.round(mean, 5)} (|a| {np.linalg.norm(mean):.5f}); calibrated "
              f"{np.round(cal, 5)} (|a| {np.linalg.norm(cal):.5f}) m/s^2; |a|-g {np.linalg.norm(mean) - g:+.5f} -> "
              f"{np.linalg.norm(cal) - g:+.5f}")
        gm = rec.gyro.mean(axis=0) * 180 / np.pi
        print(f"  gyro mean {np.round(gm, 5)} deg/s; temperature {rec.temp.min():.2f}-{rec.temp.max():.2f} degC")
        result = {"experiment_id": rec.id, "role": role, "accel_mean_raw_m_s2": mean, "accel_mean_calibrated_m_s2": cal,
                  "gyro_mean_deg_s": gm, "provenance": rec.provenance()}
    out = ROOT / "results" / rec.id
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "calibration_analysis.json", strip_private(result))
    print(f"  written results/{rec.id}/calibration_analysis.json")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m analysis.calibration_study", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["all", "accel", "gyro", "static", "experiment", "inventory"])
    ap.add_argument("tag", nargs="?")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--no-figures", action="store_true")
    args = ap.parse_args(argv)
    cfg = load_config()
    if args.command == "all":
        result = run_all(args.out, not args.no_figures)
        print_reproduction(result["reproduction"])
        return 0
    if args.command == "experiment":
        if not args.tag:
            ap.error("experiment needs a tag")
        run_experiment(args.tag, cfg)
        return 0
    reg = registry.Registry()
    st = study.Study(reg, cfg)
    if args.command == "inventory":
        for row in reg.inventory():
            print(f"  {row['tag']:12s} {row['role']:15s} {row['group']:28s} "
                  f"{'present' if row['present'] else 'NOT ON THIS COMPUTER':20s} {row['reason'] or ''}")
        return 0
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    part = {"accel": st.accelerometer, "gyro": st.gyroscope, "static": st.static_drift}[args.command]()
    name = {"accel": "accelerometer.json", "gyro": "gyroscope.json", "static": "static_drift.json"}[args.command]
    write_json(out / name, strip_private(part))
    print(f"written {out / name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
