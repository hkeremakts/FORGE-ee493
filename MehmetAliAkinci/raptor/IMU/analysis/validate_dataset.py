"""Checks one recording folder end to end and writes a report OUTSIDE the raw folder.

    python -m analysis.validate_dataset datasets/raw/static/ALLAN_MPU6500_5H_20261212_213000
    python -m analysis.validate_dataset <dir> --static-checks --update-manifest
    python -m analysis.validate_dataset <dir> --recover-interrupted     # after a power cut, see below

Checks: files present, checksums, metadata/summary readable, exact CSV header, every row complete with 17
fields, raw values int16, SI columns equal to raw x scale, sample_id 0..N-1 without holes, t_nominal_ns
increasing in whole nominal periods (jumps = gaps, compared with summary.json), t_host_read_ns never
decreasing, last line complete, row count equal to summary.samples_written, effective rate from host times.
--static-checks adds the physical checks of a still sensor (accelerometer norm, gyro mean and spread,
temperature range); they need a recording made without motion.

--recover-interrupted is for a folder WITHOUT summary.json (power cut, kill -9). It adds summary.json marked
complete=false / recovered=true and checksums.sha256 for the files as found. It never changes imu_raw.csv,
also not a cut last line (that line is reported and must be skipped by readers).

Exit code: 0 pass, 1 fail, 2 incomplete recording (valid as far as it goes), 3 usage error.
"""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from acquisition import schema, system_info  # noqa: E402

VALIDATOR_VERSION = "1.0"
INT16 = (-32768, 32767)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_checksums(path):
    out = {}
    for line in Path(path).read_text(encoding="ascii").splitlines():
        if line.strip():
            digest, name = line.split(None, 1)
            out[name.lstrip("*").strip()] = digest.lower()
    return out


class Check:
    def __init__(self):
        self.items = []

    def add(self, name, ok, detail="", level="error"):
        """ok: True / False / None (not applicable). level of a failure: error or warning."""
        self.items.append({"check": name, "result": "pass" if ok else ("n/a" if ok is None else
                                                                       ("fail" if level == "error" else "warn")),
                           "detail": detail})
        return ok

    @property
    def failed(self):
        return [i for i in self.items if i["result"] == "fail"]

    @property
    def warnings(self):
        return [i for i in self.items if i["result"] == "warn"]


def scan_csv(path, scales, period_ns, check):
    """Streams the CSV once. Returns facts; adds failures to `check`."""
    facts = {"rows": 0, "bad_rows": 0, "first_bad_rows": [], "id_breaks": [], "nominal_jumps": [],
             "nominal_bad_steps": 0, "host_decreases": 0, "si_mismatches": 0, "raw_out_of_range": 0,
             "truncated_last_line": False, "saturated": {c: 0 for c in schema.RAW_COLUMNS[:6]}}
    sums = [0.0] * 7
    sq = [0.0] * 7
    mins = [None] * 7
    maxs = [None] * 7
    accel_norm_sum = 0.0
    prev_id = prev_nominal = prev_host = None
    first_host = last_host = first_tick = last_tick = None
    fit = [0, 0, 0, 0, 0]    # n, sum k, sum t, sum kk, sum kt (exact integers; t relative to first host time)
    with open(path, "rb") as fb:
        fb.seek(0, os.SEEK_END)
        size = fb.tell()
        if size:
            fb.seek(size - 1)
            facts["truncated_last_line"] = fb.read(1) != b"\n"
    with open(path, encoding="ascii", errors="replace", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        check.add("csv_header", tuple(header or ()) == schema.CSV_HEADER,
                  "" if tuple(header or ()) == schema.CSV_HEADER else f"found {header}")
        line_no = 1
        for row in reader:
            line_no += 1
            if len(row) != len(schema.CSV_HEADER):
                facts["bad_rows"] += 1
                if len(facts["first_bad_rows"]) < 10:
                    facts["first_bad_rows"].append({"line": line_no, "fields": len(row)})
                continue
            try:
                sid, tn, th = int(row[0]), int(row[1]), int(row[2])
                raw = [int(x) for x in row[3:10]]
                si = [float(x) for x in row[10:17]]
            except ValueError:
                facts["bad_rows"] += 1
                if len(facts["first_bad_rows"]) < 10:
                    facts["first_bad_rows"].append({"line": line_no, "error": "not a number"})
                continue
            facts["rows"] += 1
            if prev_id is None:
                if sid != 0:
                    facts["id_breaks"].append({"line": line_no, "expected": 0, "found": sid})
            elif sid != prev_id + 1 and len(facts["id_breaks"]) < 1000:
                facts["id_breaks"].append({"line": line_no, "expected": prev_id + 1, "found": sid})
            if tn % period_ns:
                facts["nominal_bad_steps"] += 1
            if prev_nominal is not None:
                step = tn - prev_nominal
                if step <= 0:
                    facts["nominal_bad_steps"] += 1
                elif step != period_ns and len(facts["nominal_jumps"]) < 100000:
                    facts["nominal_jumps"].append({"after_sample_id": prev_id, "missing": step // period_ns - 1})
            if prev_host is not None and th < prev_host:
                facts["host_decreases"] += 1
            prev_id, prev_nominal, prev_host = sid, tn, th
            tick = tn // period_ns
            if first_host is None:
                first_host, first_tick = th, tick
            last_host, last_tick = th, tick
            t = th - first_host
            fit[0] += 1
            fit[1] += tick
            fit[2] += t
            fit[3] += tick * tick
            fit[4] += tick * t
            for i, v in enumerate(raw):
                if v < INT16[0] or v > INT16[1]:
                    facts["raw_out_of_range"] += 1
                sums[i] += v
                sq[i] += v * v
                mins[i] = v if mins[i] is None or v < mins[i] else mins[i]
                maxs[i] = v if maxs[i] is None or v > maxs[i] else maxs[i]
                if i < 6 and v in INT16:
                    facts["saturated"][schema.RAW_COLUMNS[i]] += 1
            # SI columns must be the raw values times the recorded scales, to the printed precision.
            expected = [raw[0] * scales.accel, raw[1] * scales.accel, raw[2] * scales.accel,
                        raw[3] * scales.gyro, raw[4] * scales.gyro, raw[5] * scales.gyro,
                        scales.temperature_c(raw[6])]
            tol = (1e-7, 1e-7, 1e-7, 1e-9, 1e-9, 1e-9, 1e-4)       # half a printed digit, with margin
            if any(abs(a - b) > tol[i] for i, (a, b) in enumerate(zip(si, expected))):
                facts["si_mismatches"] += 1
            accel_norm_sum += math.sqrt(si[0] ** 2 + si[1] ** 2 + si[2] ** 2)
    n = facts["rows"]
    facts["last_sample_id"] = prev_id
    if n:
        facts["mean_raw"] = {c: sums[i] / n for i, c in enumerate(schema.RAW_COLUMNS)}
        facts["std_raw"] = {c: math.sqrt(max(0.0, sq[i] / n - (sums[i] / n) ** 2)) * math.sqrt(n / max(1, n - 1))
                            for i, c in enumerate(schema.RAW_COLUMNS)}
        facts["min_raw"] = dict(zip(schema.RAW_COLUMNS, mins))
        facts["max_raw"] = dict(zip(schema.RAW_COLUMNS, maxs))
        facts["mean_accel_norm_m_s2"] = accel_norm_sum / n
        facts["host_span_s"] = (last_host - first_host) / 1e9
        facts["tick_span"] = last_tick - first_tick
        k_n, sk, st, skk, skt = fit
        den = k_n * skk - sk * sk
        if den > 0 and k_n > 1000:
            period = (k_n * skt - sk * st) / den
            facts["effective_rate_hz_from_read_times"] = 1e9 / period
        elif facts["host_span_s"] > 0:
            facts["effective_rate_hz_from_read_times"] = facts["tick_span"] / facts["host_span_s"]
    return facts


def display_path(path):
    """Path relative to the IMU folder when inside it (reports are kept in Git: no user-specific paths)."""
    try:
        return Path(path).resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(path)


def validate(folder, static_checks=False, zro_dps=None):
    folder = Path(folder)
    check = Check()
    report = {"validator": f"analysis.validate_dataset {VALIDATOR_VERSION}", "folder": display_path(folder),
              "experiment_id": folder.name, "validated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    present = {name: (folder / name).exists() for name in schema.DATASET_FILES + (schema.CHECKSUMS_NAME,)}
    report["files"] = {name: {"present": p, "bytes": (folder / name).stat().st_size if p else None}
                       for name, p in present.items()}
    for name in (schema.CSV_NAME, schema.METADATA_NAME):
        check.add(f"file_{name}", present[name], "" if present[name] else "missing")
    if not present[schema.CSV_NAME] or not present[schema.METADATA_NAME]:
        report["checks"] = check.items
        report["status"] = "fail"
        return report
    metadata = json.loads((folder / schema.METADATA_NAME).read_text(encoding="utf-8"))
    summary = None
    if present[schema.SUMMARY_NAME]:
        summary = json.loads((folder / schema.SUMMARY_NAME).read_text(encoding="utf-8"))
    complete = bool(summary and summary.get("complete"))
    report["complete"] = complete
    in_progress = summary is None and system_info.same_path(system_info.active_recording_dir(), folder)
    report["in_progress"] = in_progress
    if summary:
        report["verdict_recorded"] = summary.get("verdict")
    elif in_progress:
        report["verdict_recorded"] = "recording in progress: not finished yet"
    else:
        report["verdict_recorded"] = "no summary.json: not closed cleanly"
    report["stop_reason"] = summary.get("stop_reason") if summary else None
    check.add("summary_present", present[schema.SUMMARY_NAME],
              "" if present[schema.SUMMARY_NAME] else
              ("recording in progress (the recorder is writing this folder now)" if in_progress
               else "recording was not closed (power cut / kill)"), level="warning")
    check.add("data_format", metadata.get("data_format") == schema.DATA_FORMAT_VERSION,
              str(metadata.get("data_format")))

    # checksums
    if present[schema.CHECKSUMS_NAME]:
        listed = read_checksums(folder / schema.CHECKSUMS_NAME)
        results = {}
        for name, digest in listed.items():
            path = folder / name
            results[name] = path.exists() and sha256_file(path) == digest
        report["checksums"] = results
        check.add("checksums", all(results.values()) and schema.CSV_NAME in listed,
                  "" if all(results.values()) else "mismatch: " + ", ".join(k for k, v in results.items() if not v))
    else:
        report["checksums"] = None
        check.add("checksums", False, "checksums.sha256 missing", level="warning")

    scales = schema.Scales.from_metadata(metadata)
    period_ns = int(metadata["sampling"]["nominal_period_ns"])
    facts = scan_csv(folder / schema.CSV_NAME, scales, period_ns, check)
    report["csv"] = {k: v for k, v in facts.items() if k not in ("nominal_jumps",)}
    report["csv"]["gaps_found"] = len(facts["nominal_jumps"])
    report["csv"]["missing_by_nominal_jumps"] = sum(j["missing"] for j in facts["nominal_jumps"])
    check.add("rows_complete", facts["bad_rows"] == 0, f"{facts['bad_rows']} malformed rows")
    check.add("last_line_complete", not facts["truncated_last_line"],
              "last line cut (power cut while writing): skip it", level="error" if complete else "warning")
    check.add("sample_id_continuous", not facts["id_breaks"],
              f"{len(facts['id_breaks'])} breaks, first {facts['id_breaks'][:3]}")
    check.add("t_nominal_whole_periods_increasing", facts["nominal_bad_steps"] == 0,
              f"{facts['nominal_bad_steps']} bad steps")
    check.add("t_host_read_monotonic", facts["host_decreases"] == 0, f"{facts['host_decreases']} decreases")
    check.add("raw_int16", facts["raw_out_of_range"] == 0, f"{facts['raw_out_of_range']} values")
    check.add("si_equals_raw_times_scale", facts["si_mismatches"] == 0, f"{facts['si_mismatches']} rows")
    if summary and "samples_written" in summary:
        check.add("rows_match_summary", facts["rows"] == summary["samples_written"],
                  f"csv {facts['rows']}, summary {summary['samples_written']}")
        timing = summary.get("timing") or {}
        if timing.get("gap_count") is not None and timing.get("gap_count") == len(timing.get("gaps", [])):
            recorded = sum(g["estimated_missing_samples"] for g in timing["gaps"])
            gaps_with_loss = sum(1 for g in timing["gaps"] if g["estimated_missing_samples"])
            check.add("gaps_match_summary", recorded == report["csv"]["missing_by_nominal_jumps"]
                      and gaps_with_loss == report["csv"]["gaps_found"],
                      f"csv: {report['csv']['gaps_found']} jumps / {report['csv']['missing_by_nominal_jumps']} missing; "
                      f"summary: {gaps_with_loss} / {recorded}")
    rate = facts.get("effective_rate_hz_from_read_times")
    nominal = 1e9 / period_ns
    if rate:
        check.add("effective_rate_within_3_percent", abs(rate / nominal - 1) <= 0.03,
                  f"{rate:.4f} Hz against nominal {nominal:.1f} Hz")
    report["effective_rate_hz_from_read_times"] = rate

    if static_checks and facts["rows"]:
        report["static"] = static_report(facts, scales, metadata, check, zro_dps)
    report["checks"] = check.items
    if check.failed:
        report["status"] = "fail"
    elif in_progress:
        report["status"] = "in_progress"
    elif not complete:
        report["status"] = "incomplete"
    else:
        report["status"] = "pass_with_warnings" if check.warnings else "pass"
    return report


def static_report(facts, scales, metadata, check, zro_dps=None):
    """Plausibility of a still, uncalibrated sensor. Limits are deliberately wide: they catch motion, a dead
    axis or a wrong scale, not calibration quality."""
    mean, std = facts["mean_raw"], facts["std_raw"]
    a = [mean[c] * scales.accel for c in ("raw_ax", "raw_ay", "raw_az")]
    norm = math.sqrt(sum(x * x for x in a))
    model = metadata["sensor"]["model_detected"]
    zro = zro_dps or (20.0 if model == "MPU6050" else 5.0)      # datasheet initial ZRO tolerance, deg/s
    g_mean_dps = {c: mean[c] / scales.gyro_lsb_per_dps for c in ("raw_gx", "raw_gy", "raw_gz")}
    g_std_dps = {c: std[c] / scales.gyro_lsb_per_dps for c in ("raw_gx", "raw_gy", "raw_gz")}
    a_std_mg = {c: std[c] / scales.accel_lsb_per_g * 1000 for c in ("raw_ax", "raw_ay", "raw_az")}
    temps = [scales.temperature_c(facts["min_raw"]["raw_temp"]), scales.temperature_c(facts["max_raw"]["raw_temp"])]
    err = norm - schema.STANDARD_GRAVITY
    check.add("static_accel_norm_within_0.5", abs(err) <= 0.5,
              f"|mean a| = {norm:.4f} m/s^2 ({err:+.4f}); uncalibrated offsets allow up to about 0.1 g", level="warning")
    check.add("static_accel_norm_within_1.0", abs(err) <= 1.0, f"|mean a| = {norm:.4f} m/s^2")
    check.add("static_gyro_mean_within_zro", all(abs(v) <= zro for v in g_mean_dps.values()),
              ", ".join(f"{k} {v:+.3f} deg/s" for k, v in g_mean_dps.items()) + f" (limit {zro} deg/s)")
    check.add("static_gyro_std_below_0.5_dps", all(v <= 0.5 for v in g_std_dps.values()),
              ", ".join(f"{k} {v:.4f}" for k, v in g_std_dps.items()), level="warning")
    check.add("static_accel_std_below_10_mg", all(v <= 10 for v in a_std_mg.values()),
              ", ".join(f"{k} {v:.3f} mg" for k, v in a_std_mg.items()), level="warning")
    check.add("static_temperature_0_to_60_c", 0 <= temps[0] and temps[1] <= 60,
              f"{temps[0]:.2f} .. {temps[1]:.2f} degC")
    check.add("no_saturation", not any(facts["saturated"].values()), str(facts["saturated"]))
    return {"mean_accel_m_s2": a, "mean_accel_norm_m_s2": norm, "accel_norm_error_m_s2": err,
            "mean_gyro_dps": g_mean_dps, "std_gyro_dps": g_std_dps, "std_accel_mg": a_std_mg,
            "temperature_range_c": temps, "zro_limit_dps": zro,
            "note": "uncalibrated sensor; limits detect motion or a broken axis, not calibration quality"}


RECOVER_QUIET_S = 30


def recover_interrupted(folder):
    """Adds summary.json (complete=false, recovered=true) and checksums to a folder that was never closed."""
    folder = Path(folder)
    if system_info.same_path(system_info.active_recording_dir(), folder):
        raise SystemExit(f"{folder} is being recorded right now: nothing to recover (scripts/stop.sh ends it cleanly)")
    if (folder / schema.SUMMARY_NAME).exists():
        raise SystemExit(f"{folder} already has summary.json: nothing to recover")
    # Second guard, independent of run/current.json: a live recording flushes its CSV every second.
    import time
    changed_s = min(time.time() - (folder / n).stat().st_mtime
                    for n in (schema.CSV_NAME, schema.EVENTS_NAME) if (folder / n).exists())
    if changed_s < RECOVER_QUIET_S:
        raise SystemExit(f"{folder}: files changed {changed_s:.0f} s ago; it may still be recording. Check "
                         f"scripts/status.sh and run this again when nothing has changed for {RECOVER_QUIET_S} s.")
    if (folder / schema.CHECKSUMS_NAME).exists():
        raise SystemExit(f"{folder} already has checksums.sha256: not touching it")
    metadata = json.loads((folder / schema.METADATA_NAME).read_text(encoding="utf-8"))
    report = validate(folder)
    csv_facts = report["csv"]
    summary = {
        "format": schema.SUMMARY_FORMAT_VERSION, "experiment_id": folder.name,
        "complete": False, "verdict": "incomplete", "recovered": True,
        "stop_reason": "interrupted_unclean (no clean shutdown: power cut, kill -9 or crash)",
        "recovered_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "recovered_by": f"analysis.validate_dataset {VALIDATOR_VERSION} --recover-interrupted",
        "requested_duration_s": metadata["experiment"]["requested_duration_s"],
        "start_utc": metadata["time"]["start_utc"],
        "samples_written": csv_facts["rows"],
        "last_sample_id": csv_facts.get("last_sample_id"),
        "truncated_last_line": csv_facts["truncated_last_line"],
        "host_span_s": csv_facts.get("host_span_s"),
        "estimated_missing_samples_from_t_nominal": report["csv"]["missing_by_nominal_jumps"],
        "integrity": {"limitations": [
            "Recovered after an unclean end: no reader counters (overflows, I2C errors) are available beyond the "
            "events.log lines written before the end.",
            "Data after the last fsync (up to fsync_interval_s) were lost; a cut last line must be skipped."]},
    }
    from acquisition.recorder import write_json_atomic
    write_json_atomic(folder / schema.SUMMARY_NAME, summary)
    lines = [f"{sha256_file(folder / n)}  {n}\n" for n in schema.DATASET_FILES if (folder / n).exists()]
    with open(folder / schema.CHECKSUMS_NAME, "x", encoding="ascii", newline="\n") as f:
        f.writelines(lines)
    return summary


def default_report_path(folder):
    return ROOT / "results" / Path(folder).name / "validation.json"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder")
    p.add_argument("--static-checks", action="store_true")
    p.add_argument("--zro-dps", type=float, help="override the gyro mean limit")
    p.add_argument("--report", help="report path (default results/<experiment>/validation.json)")
    p.add_argument("--no-report", action="store_true")
    p.add_argument("--update-manifest", action="store_true", help="record the result in datasets/manifest.json")
    p.add_argument("--recover-interrupted", action="store_true")
    p.add_argument("--json", action="store_true", help="print the whole report as JSON")
    args = p.parse_args(argv)
    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"not a folder: {folder}", file=sys.stderr)
        return 3
    if args.recover_interrupted:
        summary = recover_interrupted(folder)
        print(f"recovered {folder.name}: {summary['samples_written']} rows, complete=false")
    report = validate(folder, static_checks=args.static_checks, zro_dps=args.zro_dps)
    if not args.no_report:
        out = Path(args.report) if args.report else default_report_path(folder)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
        report["report_path"] = str(out)
    if args.update_manifest:
        from analysis import manifest
        manifest.upsert_from_folder(folder, report)
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    else:
        print(f"{folder.name}: {report['status'].upper()}  (recorded verdict: {report.get('verdict_recorded')})")
        csvf = report.get("csv", {})
        if csvf:
            rate = report.get("effective_rate_hz_from_read_times")
            print(f"  rows {csvf.get('rows')}, gaps {csvf.get('gaps_found')}, missing by t_nominal "
                  f"{csvf.get('missing_by_nominal_jumps')}, rate {rate:.4f} Hz" if rate else
                  f"  rows {csvf.get('rows')}")
        for item in report["checks"]:
            if item["result"] != "pass":
                print(f"  [{item['result'].upper()}] {item['check']}: {item['detail']}")
        st = report.get("static")
        if st:
            print(f"  static: |a| {st['mean_accel_norm_m_s2']:.4f} m/s^2, gyro mean "
                  + ", ".join(f"{v:+.3f}" for v in st["mean_gyro_dps"].values()) + " deg/s, std "
                  + ", ".join(f"{v:.4f}" for v in st["std_gyro_dps"].values()) + " deg/s, T "
                  + f"{st['temperature_range_c'][0]:.2f}-{st['temperature_range_c'][1]:.2f} C")
        if "report_path" in report:
            print(f"  report: {report['report_path']}")
    return {"pass": 0, "pass_with_warnings": 0, "incomplete": 2, "in_progress": 2}.get(report["status"], 1)


if __name__ == "__main__":
    sys.exit(main())
