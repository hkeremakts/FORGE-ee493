"""Run the heading estimator offline on a recording and plot it (Imu_locations, part B; PC side).

    python replay_heading.py datasets/20261214_191649_static_10min
    python replay_heading.py datasets/<...> --config config.yaml --set stationarity.k=3

The configuration is the one stored in meta.json by live_heading.py when present, else config.yaml; --config and
--set replace it. Uses heading.HeadingEstimator, the same code as live_heading.py. Writes
<recording>/heading_replay/: heading.csv, events.csv, summary.json, heading.png. If the recording has a live
heading.csv, the replay is compared with it sample by sample (same code and configuration: expected identical).
Needs NumPy and Matplotlib.
"""
import argparse
import csv
import json
from pathlib import Path
import sys

import numpy as np

import config
import dataset
import heading
import live_heading

COLORS = ("#257de0", "#f47230", "#00b894")      # dataviz reference palette, categorical slots 1-3


def replay(folder, cfg):
    data = dataset.load(folder)
    events = []
    estimator = heading.HeadingEstimator(cfg, on_event=lambda t, kind, detail: events.append((t, kind, detail)))
    rows = [estimator.update(t, r, f)
            for t, r, f in zip(data["t_ns"].tolist(), data["raw"].tolist(), data["flags"].tolist())]
    return data, estimator, rows, events


def segments(mask):
    """[(start, end_exclusive)] of runs of True."""
    edges = np.flatnonzero(np.diff(np.concatenate(([0], mask.astype(int), [0]))))
    return list(zip(edges[::2], edges[1::2]))


def compare_live(folder, rows):
    path = Path(folder) / "heading.csv"
    if not path.exists():
        return None
    with open(path, newline="", encoding="utf-8") as handle:
        live = list(csv.DictReader(handle))
    n = min(len(live), len(rows))
    d_heading = max((abs(heading.wrap(float(live[i]["heading_rad"]) - rows[i].heading_rad)) for i in range(n)),
                    default=0.0)
    flag_mismatch = sum(1 for i in range(n) if int(live[i]["stationary"]) != int(rows[i].stationary)
                        or int(live[i]["valid"]) != int(rows[i].valid))
    return {"live_rows": len(live), "replay_rows": len(rows), "compared": n,
            "max_abs_heading_diff_rad": d_heading, "stationary_or_valid_mismatches": flag_mismatch,
            "identical": len(live) == len(rows) and d_heading < 1e-8 and flag_mismatch == 0}


def summarize(folder, data, estimator, rows, events, cfg):
    t_ns = np.array([r.t_ns for r in rows], dtype=np.int64)
    t_s = (t_ns - t_ns[0]) / 1e9
    h = np.unwrap(np.array([r.heading_rad for r in rows]))
    still = np.array([r.stationary for r in rows]) & np.array([r.valid for r in rows])
    running = np.array([r.valid for r in rows])
    stationary_segments = []
    for a, b in segments(still):
        if b - a > 1:
            stationary_segments.append({"t0_s": round(float(t_s[a]), 2), "t1_s": round(float(t_s[b - 1]), 2),
                                        "heading_change_deg": round(float(np.degrees(h[b - 1] - h[a])), 4)})
    out = {"recording": Path(folder).name, "config_source": cfg.get("_source"), "estimator": estimator.summary(),
           "events": [{"t_s": round((t - t_ns[0]) / 1e9, 3), "kind": k, "detail": d} for t, k, d in events],
           "first_valid_s": round(float(t_s[np.argmax(running)]), 3) if running.any() else None,
           "end_heading_deg": round(float(np.degrees(h[-1])), 4),
           "stationary_fraction": round(float(np.mean(still[running])), 4) if running.any() else None,
           "stationary_segments": stationary_segments,
           "max_abs_heading_change_in_stationary_segment_deg": max(
               (abs(s["heading_change_deg"]) for s in stationary_segments), default=None),
           "live_vs_replay": compare_live(folder, rows)}
    return out, t_s, h


def write(folder, rows, events, summary):
    out = Path(folder) / "heading_replay"
    out.mkdir(exist_ok=True)
    with open(out / "heading.csv", "w", newline="", encoding="utf-8") as handle:
        handle.write(",".join(live_heading.HEADING_COLUMNS) + "\n")
        handle.writelines(live_heading.estimate_row(r) for r in rows)
    with open(out / "events.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(("t_mono_ns", "kind", "detail"))
        writer.writerows((t, k, json.dumps(d, sort_keys=True)) for t, k, d in events)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return out


def plot(out, rows, t_s, h, summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.6,
                         "axes.edgecolor": "#999999", "axes.labelcolor": "#191919", "font.size": 9,
                         "legend.fontsize": 8, "legend.frameon": False})
    still = np.array([r.stationary and r.valid for r in rows])
    valid = np.array([r.valid for r in rows])
    fig, axes = plt.subplots(4, 1, sharex=True, figsize=(12, 10), constrained_layout=True)
    series = ((np.degrees(h), "heading, unwrapped (deg)"),
              (np.degrees([r.yaw_rate_rad_s for r in rows]), "yaw rate (deg/s)"),
              (np.degrees([r.sigma_rad for r in rows]), "sigma (deg)"),
              (np.degrees([r.bias_rad_s for r in rows]) * 1000, "bias about up (mdeg/s)"))
    for ax, (values, label) in zip(axes, series):
        values = np.where(valid, values, np.nan)
        ax.plot(t_s, values, color=COLORS[0], linewidth=0.9)
        ax.set_ylabel(label)
        for i, (a, b) in enumerate(segments(still)):
            ax.axvspan(t_s[a], t_s[b - 1], color="#cccccc", alpha=0.45, linewidth=0,
                       label="stationary" if i == 0 and ax is axes[0] else None)
    for event in summary["events"]:
        if event["kind"] in ("start_accepted", "start_rejected"):
            style = ("#00b894", "-") if event["kind"] == "start_accepted" else ("#ec4647", ":")
            for ax in axes:
                ax.axvline(event["t_s"], color=style[0], linestyle=style[1], linewidth=1.0)
    if still.any():
        axes[0].legend(loc="upper right")
    axes[0].set_title(f"{summary['recording']}: heading replay (start lines: green accepted, red rejected)",
                      loc="left")
    axes[-1].set_xlabel("time since first sample (s)")
    fig.savefig(out / "heading.png", dpi=110)
    plt.close(fig)


def report(summary):
    e = summary["estimator"]
    lines = [f"== {summary['recording']}  config {summary['config_source']}  phase {e['phase']}  "
             f"start attempts {e['start_attempts']}  first valid at {summary['first_valid_s']} s"]
    for r in e["rejections"]:
        lines.append(f"  start rejected: {'; '.join(r['reasons'])}")
    if e["start"]:
        s = e["start"]
        lines.append(f"  start: bias {s['bias_dps']} deg/s, tilt {s['tilt_deg']} deg, |a| {s['acc_norm_g']} g, "
                     f"thresholds {s['omega_threshold_dps']:.4f} deg/s and {s['acc_var_threshold_g2']:.3g} g^2")
    c = e["counts"]
    lines.append(f"  windows {c['windows']} (quiet {c['quiet_windows']}, frozen {c['frozen_windows']}, incomplete "
                 f"{c['incomplete_windows']}), motion declarations {c['motion_declarations']}, ZARU updates "
                 f"{c['zaru_updates']}, reinit samples skipped {c['skipped_reinit']}, time not integrated "
                 f"{c['skipped_time_s']} s")
    lines.append(f"  end heading {summary['end_heading_deg']} deg (unwrapped), sigma {e['sigma_deg']:.3f} deg, "
                 f"stationary {summary['stationary_fraction']}, max heading change inside a stationary segment "
                 f"{summary['max_abs_heading_change_in_stationary_segment_deg']} deg")
    lv = summary["live_vs_replay"]
    if lv:
        lines.append(f"  live vs replay: identical {lv['identical']}, max |d heading| "
                     f"{lv['max_abs_heading_diff_rad']:.3g} rad, flag mismatches {lv['stationary_or_valid_mismatches']}"
                     f", rows {lv['live_rows']}/{lv['replay_rows']}")
    return "\n".join(lines)


def load_config(folder, path=None, overrides=()):
    meta = json.loads((Path(folder) / "meta.json").read_text(encoding="utf-8"))
    if path is None and "heading_config" in meta:
        cfg = config.apply_overrides(config.validate(meta["heading_config"]), overrides)
        source = "meta.json (live run)"
    else:
        cfg = config.load(path or config.DEFAULT_PATH, overrides)
        source = str(path or config.DEFAULT_PATH)
    imu = cfg["imu"]
    recorded = meta.get("dlpf", {})
    if recorded.get("gyro", {}).get("DLPF_CFG", imu["gyro_dlpf"]) != imu["gyro_dlpf"]:
        source += f" (recording has gyro DLPF {recorded['gyro']['DLPF_CFG']}, config {imu['gyro_dlpf']})"
    return dict(cfg, _source=source)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folders", nargs="+")
    parser.add_argument("--config", default=None, help="default: meta.json of a live run, else config.yaml")
    parser.add_argument("--set", action="append", default=[], metavar="section.key=value")
    parser.add_argument("--no-plot", action="store_true")
    args = parser.parse_args(argv)
    for folder in args.folders:
        cfg = load_config(folder, args.config, args.set)
        data, estimator, rows, events = replay(folder, {k: v for k, v in cfg.items() if k != "_source"})
        summary, t_s, h = summarize(folder, data, estimator, rows, events, cfg)
        out = write(folder, rows, events, summary)
        if not args.no_plot:
            plot(out, rows, t_s, h, summary)
        print(report(summary))
        print(f"  -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
