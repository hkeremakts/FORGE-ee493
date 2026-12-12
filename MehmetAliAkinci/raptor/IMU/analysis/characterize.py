"""Full characterization of one static IMU recording: one command, all outputs in results/<id>/characterization/.

    python -m analysis.characterize datasets/raw/static/<experiment_id>
    python -m analysis.characterize                       # newest complete ALLAN_* recording in datasets/raw/static
    python -m analysis.characterize <folder> --config configs/characterization.yaml --out <folder> --no-figures

Runs on the PC (pip install -r requirements-analysis.txt). Reads the raw folder, never writes into it: checksums are
verified before and after. Two optional hand-written files beside the output folder are copied into the report:
results/<id>/operator_notes.yaml (what the operator did) and results/<id>/interpretation.md (discussion).
"""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402

from acquisition import schema  # noqa: E402
from analysis.characterization import (ACCEL_AXES, AXES, GYRO_AXES, VERSION, allan, dataset, descriptive,  # noqa: E402
                                       drift, noise_model, report, spectral, thermal)
from analysis.validate_dataset import display_path, sha256_file  # noqa: E402

DEG = 180 / math.pi


def clean(value):
    """JSON-ready copy: numpy to Python, floats to 8 significant digits, NaN to null."""
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, np.ndarray):
        return clean(value.tolist())
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return float(f"{value:.8g}") if math.isfinite(value) else None
    return value


def write_json(path, value):
    path.write_text(json.dumps(clean(value), indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def allan_units(axis, p):
    """The same parameters in the units used in the literature."""
    gyro = axis in GYRO_AXES
    out = {}
    if p["white"]["identifiable"]:
        n = p["white"]["value"]
        out["white"] = {"name": "angle random walk", "deg_per_sqrt_h": n * DEG * 60, "deg_per_s_per_sqrt_hz": n * DEG,
                        "rad_per_sqrt_s": n} if gyro else \
                       {"name": "velocity random walk", "m_per_s_per_sqrt_h": n * 60, "m_per_s2_per_sqrt_hz": n,
                        "ug_per_sqrt_hz_two_sided": n / schema.STANDARD_GRAVITY * 1e6}
    for key in ("value", "upper_bound"):
        if key in p["flicker"]:
            b = p["flicker"][key]
            out.setdefault("flicker", {"name": "bias instability"})[key] = \
                {"deg_per_h": b * DEG * 3600, "deg_per_s": b * DEG} if gyro else \
                {"m_per_s2": b, "ug": b / schema.STANDARD_GRAVITY * 1e6}
        if key in p["random_walk"]:
            k = p["random_walk"][key]
            out.setdefault("random_walk", {"name": "rate random walk" if gyro else "acceleration random walk"})[key] = \
                {"deg_per_h_per_sqrt_h": k * DEG * 216000, "deg_per_s_per_sqrt_s": k * DEG} if gyro else \
                {"m_per_s2_per_sqrt_s": k, "m_per_s2_per_sqrt_h": k * 60}
    return out


def allan_analysis(rec, regions, cfg):
    curves, params = {}, {}
    for name, (i0, i1) in regions.items():
        curves[name], params[name] = {}, {}
        for i, a in enumerate(AXES):
            c = allan.curve([rec.x[p:q, i] for p, q in rec.segments_in(i0, i1)], rec.fs, cfg)
            curves[name][a] = c
            p = allan.parameters(c, cfg)
            p["tau_60s"] = float(np.exp(np.interp(math.log(60), np.log(c["tau"]), np.log(c["sigma"]))))
            params[name][a] = p
    return curves, params


def other_recordings(rec, minutes=5):
    """Mean output of the first minutes of other local recordings of the same sensor (turn-on spread, informative)."""
    fingerprint = (rec.metadata["sensor"].get("fingerprint") or {}).get("hex")
    out = []
    for folder in sorted(rec.folder.parent.iterdir()):
        meta = folder / schema.METADATA_NAME
        if folder == rec.folder or not meta.exists() or not (folder / schema.CSV_NAME).exists():
            continue
        m = json.loads(meta.read_text(encoding="utf-8"))
        if not fingerprint or (m["sensor"].get("fingerprint") or {}).get("hex") != fingerprint:
            continue
        scales = schema.Scales.from_metadata(m)
        rows = int(minutes * 60 * 1e9 / m["sampling"]["nominal_period_ns"])
        raw = pd.read_csv(folder / schema.CSV_NAME, usecols=list(schema.RAW_COLUMNS), nrows=rows).to_numpy(float)
        out.append({"experiment_id": folder.name, "samples_used": len(raw),
                    "gyro_mean_rad_s": (raw[:, 3:6].mean(axis=0) * scales.gyro).tolist(),
                    "accel_mean_m_s2": (raw[:, :3].mean(axis=0) * scales.accel).tolist(),
                    "temperature_mean_c": float(scales.temperature_c(raw[:, 6].mean())),
                    "registers_at_power_on_values": m.get("thermal_start", {}).get("registers_at_power_on_values")})
    return out


def analyse(rec, cfg, progress=print):
    """All numbers of one recording. Returns a dict of results and a dict of arrays for the figures."""
    out, arrays = {}, {}
    progress("thermal behaviour ...")
    out["thermal"], series = thermal.analyse(rec, cfg["thermal"])
    out["thermal"]["settling"]["criterion_threshold_c_per_min"] = cfg["thermal"]["slope_threshold_c_per_min"]
    arrays["thermal"] = series
    warm_end, steady = out["thermal"]["warmup_region_min"][1], out["thermal"]["steady_region_min"][0]
    regions = {"full": (0, rec.n)}
    if warm_end:
        regions["warmup"] = rec.slice(0, warm_end * 60)
    if steady is not None:
        regions["steady"] = rec.slice(steady * 60)
    main = "steady" if "steady" in regions else "full"
    out["regions"] = {k: {"samples": [int(a), int(b)], "minutes": [float(rec.t[a] / 60), float(rec.t[b - 1] / 60)]}
                      for k, (a, b) in regions.items()}
    out["main_region"] = main
    m0, m1 = regions[main]

    progress("statistics ...")
    ncfg = cfg["noise"]
    detrend = int(round(ncfg["detrend_block_s"] * rec.fs))
    norms = {"accel_norm": np.linalg.norm(rec.x[:, :3], axis=1), "gyro_norm": np.linalg.norm(rec.x[:, 3:], axis=1)}
    out["statistics"], out["short_term_noise"] = {}, {}
    for name, (a, b) in regions.items():
        out["statistics"][name] = {
            **{axis: descriptive.describe(rec.x[a:b, i], ncfg["percentiles"]) for i, axis in enumerate(AXES)},
            **{k: descriptive.describe(v[a:b], ncfg["percentiles"]) for k, v in norms.items()},
            "temperature_c": descriptive.describe(rec.temp[a:b], ncfg["percentiles"])}
        if b - a >= 2 * detrend:
            r = descriptive.remove_block_means(rec.x[a:b], detrend)
            out["short_term_noise"][name] = {axis: descriptive.describe(r[:, i], ncfg["percentiles"])
                                             for i, axis in enumerate(AXES)}
    step = int(round(10 * rec.fs))
    out["window_variation"] = {}
    arrays["rolling"] = {a: {} for a in AXES}
    for w in cfg["windows_s"]:
        size = int(round(w * rec.fs))
        for i, a in enumerate(AXES):
            centre, mean, std = descriptive.rolling(rec.x[:, i], size, step)
            arrays["rolling"][a][w] = (rec.t[centre] / 60 if len(centre) else centre, mean, std)
            for name, (p, q) in regions.items():
                variation = descriptive.window_variation(rec.x[p:q, i], size)
                if variation:
                    out["window_variation"].setdefault(name, {}).setdefault(a, {})[f"{w}s"] = variation
    residual = descriptive.remove_block_means(rec.x[m0:m1], min(detrend, (m1 - m0) // 2))
    arrays["residual"] = residual

    progress("spectra and vibration ...")
    scfg = cfg["spectral"]
    pieces = [rec.x[a:b] for a, b in rec.segments_in(m0, m1)]
    fine = spectral.welch(pieces, rec.fs, scfg["nperseg_fine"])
    long = spectral.welch(pieces, rec.fs, min(scfg["nperseg_long"], max(len(p) for p in pieces) // 2))
    arrays["psd_fine"], arrays["psd_long"] = fine, long
    band = (fine[0] >= scfg["density_band_hz"][0]) & (fine[0] <= scfg["density_band_hz"][1])
    out["density_one_sided"] = {a: float(np.sqrt(np.median(fine[1][i][band]))) for i, a in enumerate(AXES)}
    whole = spectral.welch([rec.x[a:b] for a, b in rec.segments], rec.fs, scfg["nperseg_fine"])
    out["lines"] = {a: spectral.find_lines(whole[0], whole[1][i], scfg["line_threshold_db"]) for i, a in enumerate(AXES)}
    out["vibration"] = vibration(rec, out["lines"], scfg, arrays)
    out["welch"] = {"fine": {"window_samples": min(scfg["nperseg_fine"], rec.n), "windows_averaged": fine[2]},
                    "long": {"window_samples": 2 * (len(long[0]) - 1), "windows_averaged": long[2]}}

    progress("correlations ...")
    on = np.zeros(len(residual), bool)
    for a, b in out["vibration"].get("on_intervals_min", []):
        t = rec.t[m0:m0 + len(residual)] / 60
        on |= (t >= a - 0.5) & (t <= b + 0.5)
    quiet = residual[~on] if (~on).sum() > 10000 else residual
    covariance = np.cov(quiet.T)
    out["covariance"] = {"order": list(AXES), "matrix": covariance.tolist(),
                         "source": f"{main} region, 60 s block means removed"
                                   + (", vibration intervals excluded" if on.any() and quiet is not residual else ""),
                         "samples": len(quiet)}
    out["quiet_sample_std"] = {a: float(math.sqrt(covariance[i][i])) for i, a in enumerate(AXES)}
    out["covariance_including_vibration"] = np.cov(residual.T).tolist()
    minute = int(round(60 * rec.fs))
    means = dataset.block_means(rec.x[m0:m1], minute)
    out["correlation"] = {"order": list(AXES), "short_term_noise": np.corrcoef(quiet.T).tolist(),
                          "one_minute_means": np.corrcoef(means.T).tolist() if len(means) > 10 else None,
                          "one_minute_blocks": len(means)}
    short = int(ncfg["autocorrelation_short_s"] * rec.fs)
    ten = dataset.block_means(rec.x[m0:m1], step)
    lags = min(int(ncfg["autocorrelation_long_s"] / 10), len(ten) // 3)
    acf_short = {a: spectral.autocorrelation(quiet[:, i], short) for i, a in enumerate(AXES)}
    acf_long = {a: spectral.autocorrelation(ten[:, i], lags) for i, a in enumerate(AXES)} if lags > 2 else \
        {a: np.array([1.0]) for a in AXES}
    arrays["acf_short"] = (np.arange(short + 1) / rec.fs, acf_short)
    arrays["acf_long"] = (np.arange(max(lags, 0) + 1) * step / rec.fs if lags > 2 else np.array([0.0]), acf_long)
    out["autocorrelation"] = {a: {
        "lag_1_to_10_samples": acf_short[a][1:11].tolist(),
        "first_lag_below_0.05_ms": float(np.argmax(np.abs(acf_short[a]) < 0.05) / rec.fs * 1000),
        "ten_s_means_first_lag_below_1_over_e_min":
            float(np.argmax(acf_long[a] < 1 / math.e) * step / rec.fs / 60) if (acf_long[a] < 1 / math.e).any() else None,
    } for a in AXES}

    out["step_events"] = {}
    for i, a in enumerate(AXES):
        events, sigma = descriptive.step_events(rec.x[:, i], rec.t, rec.fs, cfg["events"])
        for e in events:
            e["rotation_check"] = descriptive.check_rotation(e, a, rec)
        out["step_events"][a] = {"robust_sigma": sigma, "events": events}

    progress("Allan deviation ...")
    curves, params = allan_analysis(rec, {k: v for k, v in regions.items() if k != "warmup"}, cfg["allan"])
    for name in params:
        for a in AXES:
            params[name][a]["psd_cross_check"] = {
                "N_from_psd": out["density_one_sided"][a] / math.sqrt(2),
                "ratio_allan_over_psd": params[name][a]["white"]["value"] * math.sqrt(2) / out["density_one_sided"][a]
                if params[name][a]["white"]["identifiable"] else None}
            params[name][a]["converted_units"] = allan_units(a, params[name][a])
            params[name][a]["rate_lsb_over_sqrt12"] = float(rec.scale[AXES.index(a)] / math.sqrt(12))
    arrays["allan"] = curves
    out["allan"] = params

    half_hour = series["t_min"] >= (steady or 0)
    y = series["y"][half_hour]
    lag = int(round(1800 / cfg["thermal"]["regression_block_s"]))
    out["rms_change_over_30_min"] = {a: float(np.sqrt(np.mean((y[lag:, i] - y[:-lag, i]) ** 2))) for i, a in enumerate(AXES)} \
        if len(y) > lag + 5 else None
    out["other_recordings"] = other_recordings(rec)

    progress("static drift ...")
    rows, info = drift.analyse(rec, cfg["drift"], steady, warm_end, progress)
    out["drift_rows"], out["drift_setup"] = rows, info
    out["noise_model"] = noise_model.build(rec, params.get("steady", params["full"]), out["density_one_sided"],
                                           out["covariance"], out["thermal"], out["rms_change_over_30_min"],
                                           out["other_recordings"], out["regions"][main]["minutes"], out["quiet_sample_std"])
    return out, arrays


def vibration(rec, lines, scfg, arrays):
    """Is there a narrowband vibration, and is it there all the time?"""
    found = [(line["rms"] / rec.scale[AXES.index(a)], a, line) for a in ACCEL_AXES for line in lines[a]]
    if not found or rec.timing["segments"] > 1:
        return {"line_found": bool(found)}
    _, axis, line = max(found, key=lambda f: f[0])
    block = int(round(scfg["vibration_block_s"] * rec.fs))
    nyquist = rec.fs / 2
    band = [max(0.5, line["frequency_hz"] - 0.5), min(nyquist, line["frequency_hz"] + 0.5)]
    levels = {a: spectral.band_rms(rec.x[:, i], rec.fs, block, band) for i, a in enumerate(AXES)}
    t = (np.arange(len(levels[axis])) + 0.5) * block / rec.fs / 60
    mask, threshold, intervals = spectral.on_intervals(levels[axis], t)
    arrays["vibration"] = (t, levels, intervals, band)
    out = {"line_found": True, "strongest_axis": axis, "frequency_hz": line["frequency_hz"],
           "possible_alias_of_hz": rec.fs - line["frequency_hz"], "band_hz": band, "two_state": mask is not None,
           "on_intervals_min": intervals, "threshold": threshold}
    if mask is not None and mask.any() and not mask.all():
        out["fraction_of_time_on"] = float(mask.mean())
        out["band_rms_on"] = {a: float(np.sqrt(np.mean(levels[a][mask] ** 2))) for a in AXES}
        out["band_rms_off"] = {a: float(np.sqrt(np.mean(levels[a][~mask] ** 2))) for a in AXES}
        starts = [a for a, b in intervals if a > 0.5]
        out["start_to_start_min"] = np.diff(starts).tolist()
    return out


def make_figures(rec, cfg, out, arrays, folder):
    from analysis.characterization.figures import Figures
    for old in folder.glob("*.png"):
        old.unlink()
    region = (out["thermal"]["warmup_region_min"][1], out["thermal"]["steady_region_min"][0])
    f = Figures(folder, rec, region)
    f.raw_axes()
    f.magnitudes()
    f.temperature(out["thermal"], arrays["thermal"])
    usable = [w for w in cfg["windows_s"] if len(arrays["rolling"]["ax"][w][0])]
    f.rolling(arrays["rolling"], usable)
    if "axes" in out["thermal"]:
        f.bias_variation(arrays["thermal"], out["thermal"])
        f.output_temperature(arrays["thermal"], out["thermal"])
    f.allan(arrays["allan"], out["allan"], cfg["allan"]["reliable_tau_fraction"])
    f.allan_slopes(arrays["allan"])
    f.psd(arrays["psd_fine"], arrays["psd_long"], out["density_one_sided"], out["lines"])
    f.autocorrelation(arrays["acf_short"], arrays["acf_long"])
    matrices = [("short-term noise (single samples)", out["correlation"]["short_term_noise"])]
    if out["correlation"]["one_minute_means"]:
        matrices.append((f"1 min means ({out['correlation']['one_minute_blocks']} blocks)",
                         out["correlation"]["one_minute_means"]))
    f.correlation(matrices)
    f.histograms(arrays["residual"])
    if "vibration" in arrays:
        f.vibration(*arrays["vibration"])
    f.step_events({a: v["events"] for a, v in out["step_events"].items()}, rec.fs)
    f.timing(rec)
    regimes = {r["regime"] for r in out["drift_rows"]}
    if "steady_holdout" in regimes:
        f.drift(out["drift_rows"], "steady_holdout", "drift_steady", "Static integration error, held-out steady data")
    if "warmup_interleaved" in regimes:
        f.drift(out["drift_rows"], "warmup_interleaved", "drift_warmup", "Static integration error during warm-up")
    return f.saved


def newest_recording():
    folders = [p for p in (ROOT / "datasets" / "raw" / "static").glob("ALLAN_*") if (p / schema.SUMMARY_NAME).exists()]
    if not folders:
        raise SystemExit("no complete ALLAN_* recording in datasets/raw/static: name a folder")
    return max(folders, key=lambda p: json.loads((p / schema.SUMMARY_NAME).read_text(encoding="utf-8"))["start_utc"])


def git_state():
    def run(*args):
        try:
            return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, timeout=20).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return None
    return {"commit": run("rev-parse", "HEAD") or None,
            "analysis_code_modified": bool(run("status", "--porcelain", "--", "analysis", "configs", "acquisition"))}


def code_digest():
    """SHA-256 over the analysis sources (line endings normalized), so that a result names the code that made it."""
    digest = hashlib.sha256()
    files = [HERE / "characterize.py", *sorted((HERE / "characterization").glob("*.py"))]
    for path in files:
        digest.update(path.name.encode() + b"\0" + path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return {"sha256": digest.hexdigest(), "files": len(files)}


def run(folder, config_path, out_dir=None, figures=True, progress=print):
    started = time.time()
    folder = Path(folder).resolve()
    cfg = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    if cfg.get("format") != "raptor-imu-characterization-config/1":
        raise SystemExit(f"{config_path}: not a characterization configuration")
    results = ROOT / "results" / folder.name
    out_dir = Path(out_dir).resolve() if out_dir else results / "characterization"
    if out_dir == folder or folder in out_dir.parents:
        raise SystemExit("the output folder must not be inside the raw data folder")
    progress(f"{folder.name}: verifying checksums ...")
    before = dataset.checksum_report(folder)
    if not before["all_ok"]:
        bad = [n for n, f in before["files"].items() if not f["ok"]]
        raise SystemExit(f"checksum mismatch: {', '.join(bad) or 'imu_raw.csv not listed'}. Not analysed.")
    progress("loading and checking every row ...")
    rec = dataset.Recording(folder)
    if not rec.integrity["ok"]:
        raise SystemExit(f"integrity check failed: {rec.integrity}. Run analysis.validate_dataset for details.")
    out, arrays = analyse(rec, cfg, progress)
    out_dir.mkdir(parents=True, exist_ok=True)
    saved = []
    if figures:
        progress("figures ...")
        saved = make_figures(rec, cfg, out, arrays, out_dir / "figures")

    common = {"experiment_id": rec.id, "analysis": f"analysis.characterize {VERSION}"}
    write_json(out_dir / "statistics.json", {
        **common, "units": "accelerometer m/s^2, gyroscope rad/s, temperature degC, unless a key says otherwise",
        "accelerometer_note": "The mean contains gravity, bias, scale error and tilt. It is not a bias.",
        **{k: out[k] for k in ("main_region", "regions", "statistics", "short_term_noise", "window_variation",
                               "density_one_sided", "welch", "lines", "vibration", "quiet_sample_std", "covariance",
                               "covariance_including_vibration", "correlation", "autocorrelation", "step_events",
                               "rms_change_over_30_min", "other_recordings")},
        "integrity": rec.integrity, "timing": rec.timing})
    write_json(out_dir / "allan_parameters.json", {
        **common, "estimator": "overlapping Allan deviation; chi-squared limits with NIST SP 1065 Table 5 edf",
        "input_units": "gyroscope rad/s, accelerometer m/s^2; converted_units repeats the values in common units",
        "effective_rate_hz": rec.fs, "regions": {k: out["regions"][k] for k in out["allan"]}, "parameters": out["allan"],
        "curves": {r: {a: {k: [float(f"{v:.5g}") for v in c[k]] for k in ("tau", "sigma", "low", "high", "slope", "edf")}
                       for a, c in axes.items()} for r, axes in arrays["allan"].items()}})
    write_json(out_dir / "temperature_analysis.json", {**common, **out["thermal"]})
    write_json(out_dir / "drift_setup.json", {**common, **out["drift_setup"]})
    with open(out_dir / "drift_comparison.csv", "w", encoding="ascii", newline="\n") as f:
        if out["drift_rows"]:
            writer = csv.DictWriter(f, list(out["drift_rows"][0]), lineterminator="\n")
            writer.writeheader()
            for row in out["drift_rows"]:
                writer.writerow({k: f"{v:.6g}" if isinstance(v, float) else v for k, v in row.items()})
    (out_dir / "noise_model.yaml").write_text(
        "# Candidate noise parameters from one static recording. NOT applied anywhere. See report.md, section 8.\n"
        + yaml.safe_dump(clean(out["noise_model"]), sort_keys=False, allow_unicode=True, width=110),
        encoding="utf-8", newline="\n")

    notes_path, text_path = results / "operator_notes.yaml", results / "interpretation.md"
    notes = yaml.safe_load(notes_path.read_text(encoding="utf-8")) if notes_path.exists() else None
    text = text_path.read_text(encoding="utf-8") if text_path.exists() else None
    (out_dir / "report.md").write_text(report.build(rec, cfg, out, saved, before, notes, text), encoding="utf-8",
                                       newline="\n")
    progress("verifying that the raw data did not change ...")
    after = dataset.checksum_report(folder)
    unchanged = after["files"] == before["files"]
    names = ["report.md", "statistics.json", "allan_parameters.json", "temperature_analysis.json", "noise_model.yaml",
             "drift_comparison.csv", "drift_setup.json"] + [s["file"] for s in saved]
    import matplotlib
    write_json(out_dir / "analysis_manifest.json", {
        **common, "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "run_time_s": round(time.time() - started, 1),
        "command": f"python -m analysis.characterize {display_path(folder)}",
        "input": {"folder": display_path(folder), "checksums_before": before["files"], "read_only": before["all_read_only"],
                  "unchanged_after_analysis": unchanged},
        "hand_written_inputs": {display_path(p): sha256_file(p) for p in (notes_path, text_path) if p.exists()},
        "code": {**git_state(), "source_digest": code_digest()},
        "environment": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
                        "matplotlib": matplotlib.__version__, "platform": platform.platform()},
        "configuration": cfg,
        "outputs": {n: {"sha256": sha256_file(out_dir / n), "bytes": (out_dir / n).stat().st_size} for n in names}})
    if not unchanged:
        raise SystemExit("RAW DATA CHANGED DURING THE ANALYSIS: do not use these results")
    progress(f"done in {time.time() - started:.0f} s: {display_path(out_dir)}/report.md")
    return out_dir, out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder", nargs="?", help="recording folder, or an experiment id (default: newest ALLAN recording)")
    p.add_argument("--config", default=str(ROOT / "configs" / "characterization.yaml"))
    p.add_argument("--out", help="output folder (default results/<id>/characterization)")
    p.add_argument("--no-figures", action="store_true")
    args = p.parse_args(argv)
    folder = Path(args.folder) if args.folder else newest_recording()
    if not folder.is_dir() and (ROOT / "datasets" / "raw" / "static" / folder.name).is_dir():
        folder = ROOT / "datasets" / "raw" / "static" / folder.name
    if not folder.is_dir():
        print(f"not a folder: {folder}", file=sys.stderr)
        return 3
    run(folder, args.config, args.out, not args.no_figures)
    return 0


if __name__ == "__main__":
    sys.exit(main())
