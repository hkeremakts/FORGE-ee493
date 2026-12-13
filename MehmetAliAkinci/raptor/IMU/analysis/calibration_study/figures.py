"""Figures of the calibration study (matplotlib, Agg). Small PNGs; one y-axis per panel.

Colour roles are fixed across every figure: sensor axes x / y / z = categorical slots 1-3 of the validated reference
palette (blue, orange, aqua; these three pass the all-pairs colour-vision checks); raw = neutral grey, calibrated =
blue. Text stays in neutral inks; every multi-series panel has a legend.
"""
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from analysis.calibration_study import AXES  # noqa: E402

AXIS_COLORS = {"x": "#257de0", "y": "#f47230", "z": "#00b894"}
RAW, CAL, ALT = "#8c8c8c", "#257de0", "#6a4ce2"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
DPI = 110


def style():
    plt.rcParams.update({
        "figure.facecolor": "white", "axes.facecolor": "white", "axes.edgecolor": INK2, "axes.labelcolor": INK,
        "axes.titlesize": 10, "axes.labelsize": 9, "xtick.color": INK2, "ytick.color": INK2, "xtick.labelsize": 8,
        "ytick.labelsize": 8, "legend.fontsize": 8, "legend.frameon": False, "axes.grid": True, "grid.color": GRID,
        "grid.linewidth": 0.8, "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 1.6,
        "font.size": 9})


def _save(fig, out, name, written):
    path = Path(out) / name
    fig.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close(fig)
    written.append(path.name)


def accel_norm(acc, out, written):
    g = acc["gravity_m_s2"]
    rows = [(f"{p['set']} {p['pose']}", p["mean_m_s2"], p["calibrated_mean_m_s2"], p["role"]) for p in acc["poses"]]
    rows += [(f"{t['tag']}", t["mean_m_s2"], None, "validation") for t in acc["tilt"]]
    labels = [r[0] for r in rows]
    raw = [np.linalg.norm(r[1]) - g for r in rows]
    b, k = np.array(acc["configured"]["bias_m_s2"]), np.array(acc["configured"]["scale"])
    cal = [np.linalg.norm((np.asarray(r[1]) - b) / k) - g for r in rows]
    fig, ax = plt.subplots(figsize=(9, 3.6))
    x = np.arange(len(rows))
    ax.scatter(x, raw, s=36, color=RAW, label="raw", zorder=3)
    ax.scatter(x, cal, s=36, color=CAL, label="calibrated (profile B)", zorder=3)
    ax.axhline(0, color=INK2, linewidth=0.8)
    fit_end = sum(1 for r in rows if r[3] == "fit")
    ax.axvspan(-0.5, fit_end - 0.5, color="#f2f2f2", zorder=0)
    ax.text(fit_end / 2 - 0.5, max(raw) * 0.95, "fit (SET01, SET02)", ha="center", color=INK2, fontsize=8)
    ax.text((fit_end + len(rows)) / 2 - 0.5, max(raw) * 0.95, "independent validation (SET03, TILT)", ha="center",
            color=INK2, fontsize=8)
    ax.set_xticks(x, labels, rotation=70, ha="right")
    ax.set_ylabel("|mean specific force| - g  (m/s²)")
    ax.set_title("Accelerometer norm error per pose: raw vs calibrated")
    ax.legend(loc="center right")
    _save(fig, out, "accel_norm_raw_vs_calibrated.png", written)


def accel_comparison(acc, out, written):
    poses = [p for p in acc["poses"] if p["role"] == "validation"]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.2), sharey=False)
    labels = [p["pose"] for p in poses]
    x = np.arange(len(poses))
    for ax, key, title in ((axes[0], "along_axis_error_m_s2", "Along-axis error  (m/s²)"),
                           (axes[1], "off_axis_tilt_deg", "Off-axis angle of the pose  (deg)")):
        ax.bar(x - 0.18, [p["raw_vector"][key] for p in poses], width=0.34, color=RAW, label="raw")
        ax.bar(x + 0.18, [p["calibrated_vector"][key] for p in poses], width=0.34, color=CAL, label="calibrated")
        ax.axhline(0, color=INK2, linewidth=0.8)
        ax.set_xticks(x, labels)
        ax.set_title(title)
    axes[0].legend()
    fig.suptitle("SET03 (validation): component error against the nominal vertical axis; the off-axis angle is the "
                 "placement tilt, not removed by a diagonal model", fontsize=9, color=INK)
    _save(fig, out, "accel_calibration_comparison.png", written)


def gyro_bias_time(static, gyro, out, written):
    s = static["_series"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4), gridspec_kw={"width_ratios": [3, 2]})
    ax = axes[0]
    bias = np.array(static["startup_bias_deg_s"])
    for i, a in enumerate(AXES):
        ax.plot(s["block_t_s"], s["block_gyro_deg_s"][:, i] - bias[i], color=AXIS_COLORS[a], label=a)
    ax.axvspan(0, s["startup_s"], color="#f2f2f2", zorder=0)
    ax.text(s["startup_s"] / 2, ax.get_ylim()[1] * 0.85, "startup", ha="center", color=INK2, fontsize=8)
    ax.set_xlabel("time since first sample (s, nominal)")
    ax.set_ylabel("10 s mean - startup bias  (deg/s)")
    ax.set_title("IMUSTATICV1: gyro bias after the startup window")
    ax.legend(ncol=3)
    ax = axes[1]
    rows = []
    for a in AXES:
        for role in ("fit", "diagnostic", "validation"):
            rows += [r for r in gyro["axes"][a]["records"].get(role, []) if "error" not in r]
    rows.sort(key=lambda r: r["experiment_id"].split("_", 3)[3])
    x = np.arange(len(rows))
    for i, a in enumerate(AXES):
        ax.scatter(x, [r["bias_deg_s"]["pre"][i] - np.mean([q["bias_deg_s"]["pre"][i] for q in rows]) for r in rows],
                   s=14, color=AXIS_COLORS[a], label=a)
    ax.set_xticks(x, [r["tag"] for r in rows], rotation=90, fontsize=6)
    ax.set_ylabel("pre-window bias - mean  (deg/s)")
    ax.set_title("Turn-on/session bias spread (rotation runs)")
    ax.legend(ncol=3)
    _save(fig, out, "gyro_bias_over_time.png", written)


def angular_drift(static, out, written):
    s = static["_series"]
    t = s["t_eval_s"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4))
    ax = axes[0]
    ax.plot(t, s["angles"]["raw_z"], color=RAW, label="raw z")
    ax.set_xlabel("time after startup window (s, nominal)")
    ax.set_ylabel("integrated angle (deg)")
    ax.set_title("Raw z rate integrated (no bias removed)")
    ax.legend()
    ax = axes[1]
    for name, color, label in (("bias_corrected_x", AXIS_COLORS["x"], "x"), ("bias_corrected_y", AXIS_COLORS["y"], "y"),
                               ("bias_corrected_z", AXIS_COLORS["z"], "z"),
                               ("bias_corrected_projected", ALT, "projected on gravity")):
        ax.plot(t, s["angles"][name], color=color, label=label)
    ax.plot(t, s["attitude"], color=INK, linewidth=1.0, linestyle="--", label="3D attitude error")
    ax.axhline(0, color=INK2, linewidth=0.8)
    ax.set_xlabel("time after startup window (s, nominal)")
    ax.set_ylabel("angle (deg)")
    ax.set_title("After 30 s startup bias removal (stationary sensor)")
    ax.legend(ncol=2)
    _save(fig, out, "static_angular_drift.png", written)


def rotation_errors(gyro, out, written):
    fig, axes = plt.subplots(1, 3, figsize=(10, 3.2), sharey=True)
    for ax, a in zip(axes, AXES):
        v = gyro["axes"][a].get("validation")
        if not v:
            continue
        rows = v["historical_scale"]["rows"]
        x = np.arange(len(rows))
        ax.bar(x - 0.27, [r["error_bias_only_deg"] for r in rows], width=0.26, color=RAW, label="bias only")
        ax.bar(x, [r["error_bias_and_scale_deg"] for r in rows], width=0.26, color=CAL, label="+ historical scale")
        ax.bar(x + 0.27, [r["error_bias_and_scale_deg"] for r in v["reproduced_scale"]["rows"]], width=0.26,
               color=ALT, label="+ reproduced scale")
        ax.axhline(0, color=INK2, linewidth=0.8)
        ax.set_xticks(x, [r["tag"].replace("VAL", "\n") for r in rows], fontsize=7)
        ax.set_title(f"{a}: RMSE {v['historical_scale']['rmse_bias_only_deg']:.2f} -> "
                     f"{v['historical_scale']['rmse_bias_and_scale_deg']:.2f} deg")
    axes[0].set_ylabel("angle error (deg)")
    axes[0].legend(fontsize=7)
    fig.suptitle("Independent validation rotations (offline interpolated bias, main axis)", fontsize=9)
    _save(fig, out, "rotation_validation_errors.png", written)


def scale_consistency(gyro, out, written):
    fig, axes = plt.subplots(1, 3, figsize=(10, 3.4))
    for ax, a in zip(axes, AXES):
        ax_data = gyro["axes"][a]
        rows = [r for role in ("fit", "diagnostic") for r in ax_data["records"].get(role, []) if "error" not in r]
        x = np.arange(len(rows))
        for i, r in enumerate(rows):
            filled = r["role"] == "fit"
            marker = "^" if r["reference_deg"] > 0 else "v"
            ax.scatter(i, r["scale_candidate"]["main_offline"], marker=marker, s=50,
                       color=AXIS_COLORS[a] if filled else "white", edgecolors=AXIS_COLORS[a], zorder=3)
            ax.scatter(i, r["scale_candidate"]["projected_offline"], marker=marker, s=22, color=ALT, zorder=3)
        sc = ax_data.get("scale", {})
        if sc:
            ax.axhline(sc["main_offline"]["scale"], color=AXIS_COLORS[a], linewidth=1.2, label="reproduced (balanced)")
            ax.axhline(ax_data["historical_scale"], color=INK, linewidth=1.0, linestyle="--", label="historical")
            ws = sc["window_sensitivity"]
            ax.axhspan(ws["min"], ws["max"], color=AXIS_COLORS[a], alpha=0.12, label="window sensitivity")
        ax.axhline(1.0, color=INK2, linewidth=0.8, linestyle=":")
        ax.set_xticks(x, [r["tag"] for r in rows], rotation=70, fontsize=7)
        ax.set_title(f"{a} axis")
    axes[0].set_ylabel("angle / reference")
    axes[0].legend(fontsize=7, loc="lower left")
    fig.suptitle("Per-recording scale candidates: large = main axis (open = diagnostic, not fitted), small violet = "
                 "projected on gravity; up/down triangles = positive/negative turns", fontsize=8.5)
    _save(fig, out, "scale_factor_consistency.png", written)


def temperature(recs, out, written):
    fig, ax = plt.subplots(figsize=(9, 3.2))
    for rec in recs:
        group = rec.tag[:2] if rec.tag.startswith("G") else rec.tag[:4]
        color = {"GX": AXIS_COLORS["x"], "GY": AXIS_COLORS["y"], "GZ": AXIS_COLORS["z"]}.get(group, RAW)
        start = rec.metadata["time"].get("start_local")      # Europe/Istanbul
        if not start:
            continue
        hour = int(start[11:13]) + int(start[14:16]) / 60 + float(start[17:19]) / 3600
        hour += 24 * (int(start[8:10]) - 12)                  # hours after midnight of 2026-12-12
        step = max(1, rec.n // 400)
        ax.plot(hour + rec.tn[::step] / 3600, rec.temp[::step], color=color, linewidth=1.2)
    for label, color in (("accelerometer / static", RAW), ("gyro x runs", AXIS_COLORS["x"]),
                         ("gyro y runs", AXIS_COLORS["y"]), ("gyro z runs", AXIS_COLORS["z"])):
        ax.plot([], [], color=color, label=label)
    ax.set_xlabel("local time on 2026-12-12 (h; > 24 = next day)")
    ax.set_ylabel("die temperature (°C)")
    ax.set_title("Temperature of every calibration recording")
    ax.legend(ncol=4)
    _save(fig, out, "temperature_time.png", written)


def temperature_bias(gyro, static, out, written):
    rows = [r for a in AXES for role in ("fit", "diagnostic", "validation")
            for r in gyro["axes"][a]["records"].get(role, []) if "error" not in r]
    fig, axes = plt.subplots(1, 3, figsize=(10, 3.0), sharex=True)
    for i, (ax, a) in enumerate(zip(axes, AXES)):
        ax.scatter([r["temperature_c"]["pre"] for r in rows], [r["bias_deg_s"]["pre"][i] for r in rows], s=18,
                   color=AXIS_COLORS[a], label="rotation runs (pre window)")
        if static.get("available"):
            ax.scatter([static["temperature_c"]["startup_mean"]], [static["startup_bias_deg_s"][i]], s=50,
                       marker="D", color=INK, label="IMUSTATICV1 startup")
        ax.set_title(f"gyro {a}")
        ax.set_xlabel("die temperature (°C)")
    axes[0].set_ylabel("stationary bias (deg/s)")
    axes[0].legend(fontsize=7)
    fig.suptitle("Session bias vs temperature: the spread at equal temperature is why a fresh startup bias is used",
                 fontsize=9)
    _save(fig, out, "temperature_vs_bias.png", written)


def allan_summary(allan_path, out, written):
    path = Path(allan_path)
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    curves = data["curves"]["steady"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4))
    for ax, sensor, scale, unit in ((axes[0], "g", 180 / math.pi * 3600, "deg/h"), (axes[1], "a", 1e6 / 9.80665, "µg")):
        for a in AXES:
            c = curves[sensor + a]
            ax.loglog(c["tau"], np.asarray(c["sigma"]) * scale, color=AXIS_COLORS[a], label=a)
        ax.set_xlabel("averaging time tau (s)")
        ax.set_ylabel(f"Allan deviation ({unit})")
        ax.set_title(("Gyroscope" if sensor == "g" else "Accelerometer") + " (5 h recording, steady region)")
        ax.legend()
    _save(fig, out, "allan_summary.png", written)


def make_all(out, acc, gyro, static, recs, allan_path):
    style()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    if acc.get("available"):
        accel_norm(acc, out, written)
        accel_comparison(acc, out, written)
    if static.get("available"):
        gyro_bias_time(static, gyro, out, written)
        angular_drift(static, out, written)
    rotation_errors(gyro, out, written)
    scale_consistency(gyro, out, written)
    temperature(recs, out, written)
    temperature_bias(gyro, static, out, written)
    allan_summary(allan_path, out, written)
    return written
