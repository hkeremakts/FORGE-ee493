"""Analyse static IMU recordings on the PC (Imu_locations, part A).

    python analyze_static.py datasets/20261215_101500_static_10min
    python analyze_static.py datasets/<...>_dlpf0 datasets/<...>_dlpf4      # adds a side-by-side table

Per recording: timing (rate, dt, gaps, duplicate reads), per-axis mean / std / maximum deviation, temperature
over time, gyro bias against temperature (10 s bins), register-watchdog and I2C events, the 0.5 s window
statistics that part B's stationarity thresholds will be derived from, and the heading drift of a plain
integration with the bias of the first 20 s (no stationarity logic, no bias update).
Samples flagged reinit are excluded from all statistics. Writes <recording>/analysis/summary.json and
timeseries.png, bias_vs_temp.png, windows.png. Needs NumPy and Matplotlib.
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

import dataset
import imu_driver

INIT_S = 20.0           # start window used for bias, gravity direction and threshold statistics (as part B)
WINDOW_S = 0.5          # stationarity window length (as part B)
K_VALUES = (3.0, 5.0)   # threshold = mean + k * std of the start windows
MOTION_WINDOWS = 3      # part B hysteresis: this many consecutive windows above threshold declare motion
BIN_S = 10.0            # bin length for gyro bias against temperature
MIN_TEMP_SPAN_C = 0.5   # below this temperature span no slope is fitted
AXES = ("x", "y", "z")
COLORS = ("#257de0", "#f47230", "#00b894")      # categorical slots 1-3 (dataviz reference palette)
EVENT_STYLE = {"register_changed": ("#ec4647", "-"), "reconfigure_failed": ("#ec4647", ":"),
               "i2c_error": ("#666666", "--"), "reopened": ("#6a4ce2", "--"), "long_gap": ("#f2a600", ":")}


def convert(data):
    raw, t_ns = data["raw"].astype(float), data["t_ns"]
    return {"t_s": (t_ns - t_ns[0]) / 1e9, "acc_g": raw[:, 0:3] / dataset.ACCEL_LSB_PER_G,
            "temp_c": dataset.temp_c(raw[:, 3]), "gyro_dps": raw[:, 4:7] / dataset.GYRO_LSB_PER_DPS,
            "ok": (data["flags"] & imu_driver.FLAG_REINIT) == 0}


def _dist(values):
    if len(values) == 0:
        return None
    return {"mean": float(np.mean(values)), "std": float(np.std(values)), "p50": float(np.percentile(values, 50)),
            "p95": float(np.percentile(values, 95)), "p99": float(np.percentile(values, 99)),
            "max": float(np.max(values)), "min": float(np.min(values))}


def timing(t_ns, raw, flags, rate_hz):
    dt_ms = np.diff(t_ns) / 1e6
    period_ms = 1000.0 / rate_hz
    span = (t_ns[-1] - t_ns[0]) / 1e9 if len(t_ns) > 1 else 0.0

    def repeated(columns):          # same register values as the previous read: the sensor had not updated
        same = np.all(raw[1:, columns] == raw[:-1, columns], axis=1)
        return round(100.0 * float(np.mean(same)), 3) if len(same) else None

    return {"samples": int(len(t_ns)), "duration_s": round(span, 3),
            "mean_rate_hz": round((len(t_ns) - 1) / span, 3) if span else None, "dt_ms": _dist(dt_ms),
            "gaps_over_1p5_periods": int(np.sum(dt_ms > imu_driver.GAP_FACTOR * period_ms)),
            "gaps_over_50ms": int(np.sum(dt_ms >= imu_driver.LONG_GAP_NS / 1e6)),
            "repeated_reads_pct": {"gyro": repeated([4, 5, 6]), "accel": repeated([0, 1, 2]),
                                   "all_six": repeated([0, 1, 2, 4, 5, 6])},
            "flagged": {"gap": int(np.sum(flags & imu_driver.FLAG_GAP > 0)),
                        "reinit": int(np.sum(flags & imu_driver.FLAG_REINIT > 0)),
                        "retry": int(np.sum(flags & imu_driver.FLAG_RETRY > 0))}}


def axis_stats(values, lsb_per_unit, unit):
    mean = values.mean(axis=0)
    return {axis: {f"mean_{unit}": float(mean[i]), f"std_{unit}": float(values[:, i].std()),
                   f"max_abs_dev_{unit}": float(np.max(np.abs(values[:, i] - mean[i]))),
                   "std_lsb": float(values[:, i].std() * lsb_per_unit)} for i, axis in enumerate(AXES)}


def start_reference(t_s, gyro, acc, ok, init_s=INIT_S):
    """Gyro bias (deg/s) and unit 'up' vector (normalised mean accelerometer) of the first init_s seconds."""
    start = ok & (t_s < init_s)
    if np.sum(start) < 10:
        raise ValueError(f"fewer than 10 usable samples in the first {init_s} s")
    up = acc[start].mean(axis=0)
    return gyro[start].mean(axis=0), up / np.linalg.norm(up)


def windows(t_s, gyro, acc, ok, bias, rate_hz, window_s=WINDOW_S):
    """Per complete window without reinit samples: start time, mean |w - bias| (deg/s), var of |a| (g^2)."""
    index = np.floor(t_s / window_s).astype(int)
    ids, inverse = np.unique(index, return_inverse=True)
    count = np.bincount(inverse)
    omega = np.linalg.norm(gyro - bias, axis=1)
    norm = np.linalg.norm(acc, axis=1)
    norm = norm - norm.mean()           # variance from centred values keeps precision
    mean_norm = np.bincount(inverse, norm) / count
    var = np.bincount(inverse, norm ** 2) / count - mean_norm ** 2
    use = (np.bincount(inverse, (~ok).astype(float)) == 0) & (count >= 0.8 * window_s * rate_hz)
    return {"t_s": ids[use] * window_s, "omega_dps": (np.bincount(inverse, omega) / count)[use],
            "acc_norm_var_g2": np.maximum(var, 0.0)[use]}


def _runs(mask, length):
    """Number of runs of at least `length` consecutive True values."""
    runs, current = 0, 0
    for value in mask:
        current = current + 1 if value else 0
        if current == length:
            runs += 1
    return runs


def thresholds(win, init_s=INIT_S, window_s=WINDOW_S, k_values=K_VALUES):
    """Thresholds mean + k*std from the start windows, and how often the rest of the (static) record crosses
    them: fraction of windows and number of motion declarations with the part-B hysteresis."""
    start = win["t_s"] + window_s <= init_s
    later = ~start
    out = {"start_windows": int(np.sum(start)), "later_windows": int(np.sum(later)), "metrics": {}, "combined": {}}
    if np.sum(start) < 2 or not np.any(later):
        out["note"] = "not enough windows"
        return out
    exceed_any = {k: np.zeros(int(np.sum(later)), dtype=bool) for k in k_values}
    for name in ("omega_dps", "acc_norm_var_g2"):
        values = win[name]
        mu, sigma = float(values[start].mean()), float(values[start].std())
        entry = {"start_mean": mu, "start_std": sigma, "all_windows": _dist(values), "k": {}}
        for k in k_values:
            above = values[later] > mu + k * sigma
            exceed_any[k] |= above
            entry["k"][str(k)] = {"threshold": mu + k * sigma, "fraction_later_above": float(np.mean(above))}
        out["metrics"][name] = entry
    for k in k_values:
        out["combined"][str(k)] = {"fraction_later_above_either": float(np.mean(exceed_any[k])),
                                   "false_motion_declarations": _runs(exceed_any[k], MOTION_WINDOWS)}
    return out


def bias_vs_temperature(t_s, temp, gyro, ok, rate_hz, bin_s=BIN_S):
    index = np.floor(t_s / bin_s).astype(int)
    ids, inverse = np.unique(index, return_inverse=True)
    weights = ok.astype(float)
    good = np.bincount(inverse, weights)
    use = good >= 0.5 * bin_s * rate_hz
    bin_temp = (np.bincount(inverse, weights * temp) / np.maximum(good, 1))[use]
    bin_gyro = np.stack([np.bincount(inverse, weights * gyro[:, i]) / np.maximum(good, 1) for i in range(3)],
                        axis=1)[use]
    out = {"bin_s": bin_s, "bins": int(np.sum(use)), "temp_c": _dist(temp[ok]),
           "temp_span_c": float(np.ptp(temp[ok])) if np.any(ok) else None, "fit": None,
           "bin_temp_c": bin_temp.tolist(), "bin_gyro_dps": bin_gyro.tolist()}
    if out["temp_span_c"] is None or out["temp_span_c"] < MIN_TEMP_SPAN_C or out["bins"] < 3:
        out["note"] = f"temperature span below {MIN_TEMP_SPAN_C} C or fewer than 3 bins: no slope fitted"
        return out
    out["fit"] = {}
    for i, axis in enumerate(AXES):
        slope, intercept = np.polyfit(bin_temp, bin_gyro[:, i], 1)
        residual = bin_gyro[:, i] - (slope * bin_temp + intercept)
        total = np.sum((bin_gyro[:, i] - bin_gyro[:, i].mean()) ** 2)
        out["fit"][axis] = {"slope_dps_per_c": float(slope), "intercept_dps": float(intercept),
                            "r2": float(1 - np.sum(residual ** 2) / total) if total > 0 else None}
    return out


def plain_heading(t_s, gyro, ok, bias, up, init_s=INIT_S):
    """Heading (deg) after init_s from yaw rate (w - bias).up with the Pi time steps; reinit samples add 0."""
    rate = (gyro - bias) @ up
    rate[~ok] = 0.0
    after = t_s >= init_s
    heading = np.zeros(len(t_s))
    steps = np.diff(t_s) * rate[1:] * after[1:]
    heading[1:] = np.cumsum(steps)
    out = {"tilt_of_sensor_z_from_up_deg": float(np.degrees(np.arccos(np.clip(abs(up[2]), 0, 1)))),
           "bias_dps": [float(b) for b in bias], "up_unit": [float(u) for u in up]}
    if np.sum(after) > 10:
        minutes = (t_s[after] - init_s) / 60
        out.update(end_deg=float(heading[-1]), max_abs_deg=float(np.max(np.abs(heading[after]))),
                   minutes=float(minutes[-1]), slope_deg_per_min=float(np.polyfit(minutes, heading[after], 1)[0]))
    return heading, out


def analyze(folder):
    data = dataset.load(folder)
    if len(data["t_ns"]) < 100:
        raise ValueError(f"{folder}: fewer than 100 samples")
    meta, c = data["meta"], convert(data)
    rate = float(meta.get("rate_hz_nominal", 100.0))
    t_s, gyro, acc, ok = c["t_s"], c["gyro_dps"], c["acc_g"], c["ok"]
    bias, up = start_reference(t_s, gyro, acc, ok)
    win = windows(t_s, gyro, acc, ok, bias, rate)
    heading, heading_summary = plain_heading(t_s, gyro, ok, bias, up)
    acc_norm = np.linalg.norm(acc[ok], axis=1)
    kinds = {}
    for event in data["events"]:
        kinds[event["kind"]] = kinds.get(event["kind"], 0) + 1
    summary = {
        "recording": Path(folder).name, "label": meta.get("label"), "note": meta.get("note"),
        "status": meta.get("status"), "dlpf": meta.get("dlpf"), "sensor": meta.get("sensor"),
        "pi_status": [meta.get("pi_status_start"), meta.get("pi_status_end")],
        "recorder_stats": meta.get("stats"),
        "timing": timing(data["t_ns"], data["raw"], data["flags"], rate),
        "gyro_dps": axis_stats(gyro[ok], dataset.GYRO_LSB_PER_DPS, "dps"),
        "accel_g": axis_stats(acc[ok], dataset.ACCEL_LSB_PER_G, "g"),
        "accel_norm_g": _dist(acc_norm),
        "events": kinds,
        "event_list": [e for e in data["events"] if e["kind"] not in ("start", "stop")],
        "bias_vs_temperature": bias_vs_temperature(t_s, c["temp_c"], gyro, ok, rate),
        "windows": thresholds(win),
        "plain_heading": heading_summary,
    }
    out = Path(folder) / "analysis"
    out.mkdir(exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    plot(out, data, c, heading, win, summary)
    return summary


# ----------------------------------------------------------------------------------------------- figures
def _mark_events(axes, data, t0_ns, ok, t_s):
    seen = set()
    for event in data["events"]:
        style = EVENT_STYLE.get(event["kind"])
        if not style:
            continue
        x = (event["t_ns"] - t0_ns) / 1e9
        for i, ax in enumerate(axes):
            label = event["kind"] if i == 0 and event["kind"] not in seen else None
            ax.axvline(x, color=style[0], linestyle=style[1], linewidth=1.0, label=label)
        seen.add(event["kind"])
    edges = np.flatnonzero(np.diff(np.concatenate(([0], (~ok).astype(int), [0]))))
    for start, end in zip(edges[::2], edges[1::2]):
        for i, ax in enumerate(axes):
            ax.axvspan(t_s[start], t_s[end - 1], color="#cccccc", alpha=0.5, linewidth=0,
                       label="reinit samples" if i == 0 and start == edges[0] else None)


def plot(out, data, c, heading, win, summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.6,
                         "axes.edgecolor": "#999999", "axes.labelcolor": "#191919", "font.size": 9,
                         "legend.fontsize": 8, "legend.frameon": False})
    t_s, ok = c["t_s"], c["ok"]
    title = f"{summary['recording']}  ({summary['status']})"

    fig, axes = plt.subplots(5, 1, sharex=True, figsize=(12, 12), constrained_layout=True)
    acc_dev_mg = (c["acc_g"] - c["acc_g"][ok].mean(axis=0)) * 1000
    for i, axis in enumerate(AXES):
        axes[0].plot(t_s, c["gyro_dps"][:, i], color=COLORS[i], linewidth=0.6, label=axis)
        axes[1].plot(t_s, acc_dev_mg[:, i], color=COLORS[i], linewidth=0.6, label=axis)
    axes[0].set_ylabel("gyro (deg/s)")
    axes[1].set_ylabel("accel - mean (mg)")
    axes[2].plot(t_s, c["temp_c"], color=COLORS[0], linewidth=1.0)
    axes[2].set_ylabel("IMU temp (C)")
    axes[3].plot(t_s[1:], np.diff(data["t_ns"]) / 1e6, color=COLORS[0], linewidth=0.6)
    axes[3].set_ylabel("dt (ms)")
    axes[4].plot(t_s, heading, color=COLORS[0], linewidth=1.0)
    axes[4].set_ylabel("plain heading (deg)")
    axes[4].set_xlabel("time since first sample (s)")
    _mark_events(axes, data, data["t_ns"][0], ok, t_s)
    axes[0].legend(loc="upper right", ncol=6)
    axes[1].legend(loc="upper right", ncol=3)
    axes[0].set_title(title, loc="left")
    fig.savefig(out / "timeseries.png", dpi=110)
    plt.close(fig)

    bt = summary["bias_vs_temperature"]
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.8), constrained_layout=True)
    temps, gyros = np.array(bt["bin_temp_c"]), np.array(bt["bin_gyro_dps"])
    for i, axis in enumerate(AXES):
        ax = axes[i]
        if len(temps):
            ax.plot(temps, gyros[:, i], "o", color=COLORS[i], markersize=4)
        fit = (bt["fit"] or {}).get(axis)
        if fit:
            xs = np.array([temps.min(), temps.max()])
            ax.plot(xs, fit["slope_dps_per_c"] * xs + fit["intercept_dps"], color="#666666", linewidth=1.0)
            ax.set_title(f"g{axis}: {fit['slope_dps_per_c'] * 1000:.2f} mdps/C, r2 {fit['r2']:.2f}", loc="left")
        else:
            ax.set_title(f"g{axis}: no fit ({bt.get('note', '')[:40]})", loc="left")
        ax.set_xlabel("IMU temp (C), 10 s bins")
        ax.set_ylabel(f"g{axis} bin mean (deg/s)")
    fig.savefig(out / "bias_vs_temp.png", dpi=110)
    plt.close(fig)

    th = summary["windows"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 3.8), constrained_layout=True)
    for ax, name, unit in ((axes[0], "omega_dps", "window mean |w - bias| (deg/s)"),
                           (axes[1], "acc_norm_var_g2", "window variance of |a| (g^2)")):
        values = win[name]
        if len(values):
            ax.hist(values, bins=60, color=COLORS[0])
        for k, style in zip(K_VALUES, ("--", "-")):
            entry = th.get("metrics", {}).get(name, {}).get("k", {}).get(str(k))
            if entry:
                ax.axvline(entry["threshold"], color="#191919", linestyle=style, linewidth=1.0,
                           label=f"start mean + {k:g} std")
        ax.set_xlabel(unit)
        ax.set_ylabel("windows")
        ax.legend(loc="upper right")
    axes[0].set_title(f"{summary['recording']}: {WINDOW_S} s windows", loc="left")
    fig.savefig(out / "windows.png", dpi=110)
    plt.close(fig)


# ----------------------------------------------------------------------------------------------- report
def report(s):
    t, wd = s["timing"], s["windows"]
    lines = [f"== {s['recording']}  status={s['status']}  note={s['note']!r}",
             f"  samples {t['samples']}  {t['duration_s']} s  rate {t['mean_rate_hz']} Hz  dt p99 "
             f"{t['dt_ms']['p99']:.2f} ms max {t['dt_ms']['max']:.2f} ms  gaps>1.5T {t['gaps_over_1p5_periods']}  "
             f"gaps>=50ms {t['gaps_over_50ms']}  repeated reads % {t['repeated_reads_pct']}",
             f"  flagged {t['flagged']}  events {s['events']}"]
    for name, unit, shown, fmt in (("gyro_dps", "dps", "mdps", ".1f"), ("accel_g", "g", "mg", ".2f")):
        cells = [f"{a}: mean {v['mean_' + unit] * 1000:+{fmt}} std {v['std_' + unit] * 1000:{fmt}} "
                 f"maxdev {v['max_abs_dev_' + unit] * 1000:{fmt}}" for a, v in s[name].items()]
        lines.append(f"  {name} ({shown}) " + " | ".join(cells))
    bt = s["bias_vs_temperature"]
    temp = bt["temp_c"] or {}
    fit = bt["fit"]
    lines.append(f"  temp {temp.get('min', float('nan')):.2f}..{temp.get('max', float('nan')):.2f} C; gyro bias "
                 "slope " + (", ".join(f"{a} {f['slope_dps_per_c'] * 1000:+.2f} mdps/C (r2 {f['r2']:.2f})"
                                       for a, f in fit.items()) if fit else bt.get("note", "")))
    for name, m in wd.get("metrics", {}).items():
        ks = ", ".join(f"k={k}: thr {v['threshold']:.3g}, {100 * v['fraction_later_above']:.2f}% above"
                       for k, v in m["k"].items())
        lines.append(f"  {name}: start mean {m['start_mean']:.3g} std {m['start_std']:.3g}; all p99 "
                     f"{m['all_windows']['p99']:.3g} max {m['all_windows']['max']:.3g}; {ks}")
    for k, v in wd.get("combined", {}).items():
        lines.append(f"  k={k}: {100 * v['fraction_later_above_either']:.2f}% windows above either threshold, "
                     f"{v['false_motion_declarations']} false motion declarations ({MOTION_WINDOWS} windows)")
    h = s["plain_heading"]
    if "slope_deg_per_min" in h:
        lines.append(f"  plain heading (bias of first {INIT_S:g} s, no correction): end {h['end_deg']:+.2f} deg "
                     f"after {h['minutes']:.1f} min, slope {h['slope_deg_per_min']:+.3f} deg/min, sensor z tilt "
                     f"{h['tilt_of_sensor_z_from_up_deg']:.2f} deg")
    return "\n".join(lines)


def comparison(summaries):
    lines = ["== comparison (gyro std mdps x/y/z | accel std mg x/y/z | repeated gyro reads %)"]
    for s in summaries:
        d = s["dlpf"] or {}
        g = "/".join(f"{v['std_dps'] * 1000:.1f}" for v in s["gyro_dps"].values())
        a = "/".join(f"{v['std_g'] * 1000:.2f}" for v in s["accel_g"].values())
        lines.append(f"  {s['recording']}: gyro DLPF {d.get('gyro', {}).get('DLPF_CFG')}, accel DLPF "
                     f"{d.get('accel', {}).get('A_DLPF_CFG')} | {g} | {a} | "
                     f"{s['timing']['repeated_reads_pct']['gyro']}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Analyse static Imu_locations recordings.")
    parser.add_argument("folders", nargs="+")
    args = parser.parse_args(argv)
    summaries = []
    for folder in args.folders:
        summary = analyze(folder)
        summaries.append(summary)
        print(report(summary))
        print(f"  -> {Path(folder) / 'analysis'}")
    if len(summaries) > 1:
        print(comparison(summaries))
    return 0


if __name__ == "__main__":
    sys.exit(main())
