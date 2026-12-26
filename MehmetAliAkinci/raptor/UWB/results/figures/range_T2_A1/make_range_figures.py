"""Report figures for the T2-A1 single-anchor ranging campaign.

Run from anywhere:  python make_range_figures.py [UWB_DIR] [OUT_DIR]
Defaults: UWB_DIR = three levels up (results/figures/<this folder>), OUT_DIR = this script's folder.
Needs numpy and matplotlib.
"""
import csv
import json
import math
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
UWB = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parents[2]
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE
DATA = Path(sys.argv[3]) if len(sys.argv) > 3 else UWB / "tests" / "uwb_single_distance"

# Offset (m) used to score each round, fitted on the OTHER two rounds
# (results/calibration/S1-T2-A1-deployment_evaluation.md).
HELD_OUT_BIAS_M = {1: 0.04442, 2: 0.05364, 3: 0.04884}

BLUE, ORANGE, INK, MUTED, GRID = "#2a78d6", "#eb6834", "#0b0b0b", "#52514e", "#e4e3df"
plt.rcParams.update({
    "font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "axes.grid.axis": "y",
    "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True, "legend.frameon": False,
    "savefig.dpi": 300, "savefig.bbox": "tight", "pdf.fonttype": 42,
})


def load():
    manifest = UWB / "config" / "calibration" / "field_T2_A1.csv"
    rows = csv.DictReader(l for l in manifest.read_text(encoding="utf-8").splitlines() if not l.startswith("#"))
    runs = []
    for r in rows:
        if r["use"] == "exclude":
            continue
        d, ha, ht = (float(r[k]) for k in ("horizontal_cm", "anchor_height_cm", "tag_height_cm"))
        ref_mm = 10 * math.hypot(d, ha - ht)
        report = json.loads((DATA / (Path(r["file"]).stem + ".json")).read_text(encoding="utf-8"))
        err, lost = [], 0
        for packet in report["packets"]:
            for x in packet["ranges"]:
                if x["anchor_id"] == 1:
                    if x["status"] == "OK":
                        err.append(x["distance_mm"] - ref_mm)
                    else:
                        lost += 1
        runs.append(dict(id=r["run_id"], stage=r["stage"], round=int(r["round"]), d=int(d),
                         ref_mm=ref_mm, err=np.array(err), lost=lost))
    return runs


def pool(runs, stage, d=None, calibrated=False):
    return np.concatenate([
        x["err"] - (1000 * HELD_OUT_BIAS_M[x["round"]] if calibrated else 0)
        for x in runs if x["stage"] == stage and (d is None or x["d"] == d)])


def stats(e):
    a = np.abs(e)
    return dict(n=len(e), bias=e.mean(), std=e.std(ddof=1), mae=a.mean(),
                rmse=math.sqrt(np.mean(e ** 2)), p95=np.percentile(a, 95), max=a.max())


def save(fig, name):
    fig.savefig(OUT / f"{name}.png")
    fig.savefig(OUT / f"{name}.pdf")
    plt.close(fig)


def fig_error_vs_distance(runs):
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.5), sharey=True, gridspec_kw={"width_ratios": [4, 6]})
    titles = {"A": "(a) Equal heights (50 / 50 cm)", "B": "(b) Deployment (anchor 110, tag 0 cm)"}
    for ax, stage in zip(axes, "AB"):
        ds = sorted({x["d"] for x in runs if x["stage"] == stage})
        s = [stats(pool(runs, stage, d)) for d in ds]
        pos = np.arange(len(ds))
        ax.axhline(0, color=INK, lw=0.9)
        ax.errorbar(pos, [v["bias"] for v in s], yerr=[v["std"] for v in s], color=BLUE, lw=2,
                    marker="o", ms=7, capsize=4, label="Mean error ± 1 std (3 runs pooled)")
        for i, d in enumerate(ds):
            m = [x["err"].mean() for x in runs if x["stage"] == stage and x["d"] == d]
            ax.plot(i + 0.13 + 0.09 * np.arange(len(m)), m, ls="", marker="D", ms=4, mfc="white", mec=MUTED,
                    label="Single-run mean" if i == 0 else None)
        ax.set_xticks(pos, ds)
        ax.set_title(titles[stage], fontsize=9.5)
        ax.set_xlabel("Horizontal distance (cm)")
    axes[0].set_ylabel("Range error: measured − true (mm)")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="lower center", ncol=2, bbox_to_anchor=(0.5, -0.07))
    fig.tight_layout()
    save(fig, "fig1_error_vs_distance")


def fig_raw_vs_calibrated(runs):
    ds = sorted({x["d"] for x in runs if x["stage"] == "B"})
    labels = [str(d) for d in ds] + ["All"]
    fig, axes = plt.subplots(2, 1, figsize=(7.0, 5.4), sharex=True)
    for ax, key, title in ((axes[0], "bias", "(a) Bias (mean error)"), (axes[1], "rmse", "(b) RMSE")):
        pos = np.arange(len(labels))
        for off, cal, color, name in ((-0.2, False, ORANGE, "Raw"), (0.2, True, BLUE, "Offset-calibrated (held-out)")):
            v = [stats(pool(runs, "B", d, cal))[key] for d in ds + [None]]
            bars = ax.bar(pos + off, v, 0.37, color=color, label=name)
            ax.bar_label(bars, fmt="%.0f", padding=2, fontsize=8, color=MUTED)
        ax.axhline(0, color=INK, lw=0.9)
        ax.axvline(len(ds) - 0.5, color=MUTED, lw=0.8, ls=":")
        ax.set_title(title)
        ax.set_ylabel("mm")
        ax.margins(y=0.15)
        ax.set_xticks(pos, labels)
    axes[1].set_xlabel("Horizontal distance (cm)")
    axes[0].legend(loc="upper right", ncol=2, bbox_to_anchor=(1, 1.18))
    fig.tight_layout()
    save(fig, "fig2_raw_vs_calibrated")


def fig_distribution(runs):
    raw, cal = pool(runs, "B"), pool(runs, "B", calibrated=True)
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.2))
    bins = np.arange(math.floor(min(raw.min(), cal.min()) / 10) * 10, max(raw.max(), cal.max()) + 10, 10)
    for e, color, name in ((raw, ORANGE, "Raw"), (cal, BLUE, "Calibrated")):
        axes[0].hist(e, bins, histtype="stepfilled", color=color, alpha=0.18)
        axes[0].hist(e, bins, histtype="step", color=color, lw=1.4, label=name)
        a = np.sort(np.abs(e))
        axes[1].plot(a, 100 * np.arange(1, len(a) + 1) / len(a), color=color, lw=2, label=name)
        p95 = np.percentile(a, 95)
        axes[1].plot([p95], [95], "o", color=color, ms=6)
        axes[1].annotate(f"P95 = {p95:.0f} mm", (p95, 95), xytext=(128, 80) if color == ORANGE else (105, 62), fontsize=8, color=INK,
                         arrowprops=dict(arrowstyle="-", color=color))
    axes[0].axvline(0, color=INK, lw=0.9)
    axes[0].set(title="(a) Error histogram", xlabel="Range error (mm)", ylabel="Samples per 10 mm")
    axes[0].set_xlim(-130, 280)
    axes[1].set(title="(b) CDF of absolute error", xlabel="|Range error| (mm)", ylabel="Samples within (%)",
                xlim=(0, 200), ylim=(0, 101))
    axes[0].legend()
    axes[1].legend(loc="lower right")
    fig.tight_layout()
    save(fig, "fig3_distribution")
    return int(((raw < -130) | (raw > 280)).sum()), int(((cal < -130) | (cal > 280)).sum())


def write_table(runs):
    keys = ["n", "bias", "std", "mae", "rmse", "p95", "max"]
    with (OUT / "range_error_table.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["stage", "method", "horizontal_cm", "true_range_mm", "valid", "unavailable"]
                   + [k + "_mm" for k in keys[1:]])
        for stage, cal in (("A", False), ("B", False), ("B", True)):
            for d in sorted({x["d"] for x in runs if x["stage"] == stage}) + [None]:
                sel = [x for x in runs if x["stage"] == stage and (d is None or x["d"] == d)]
                s = stats(pool(runs, stage, d, cal))
                row = [stage, "calibrated_held_out" if cal else "raw", d or "all",
                       "" if d is None else round(sel[0]["ref_mm"], 1), s["n"], sum(x["lost"] for x in sel)]
                w.writerow(row + [round(float(s[k]), 1) for k in keys[1:]])


if __name__ == "__main__":
    runs = load()
    fig_error_vs_distance(runs)
    fig_raw_vs_calibrated(runs)
    print("samples outside histogram axis (raw, calibrated):", fig_distribution(runs))
    write_table(runs)
    print((OUT / "range_error_table.csv").read_text(encoding="utf-8-sig"))
