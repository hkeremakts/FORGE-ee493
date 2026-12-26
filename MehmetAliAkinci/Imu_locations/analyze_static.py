"""Analyse static IMU recordings on the PC (Imu_locations, part A).

    python analyze_static.py datasets/20261214_191649_static_10min
    python analyze_static.py datasets/<...>_dlpf4 datasets/<...>_dlpf0      # adds a table; ratios vs the first

Per recording: timing (rate, dt, gaps), repeated reads (consecutive identical register values), per-axis mean /
std / maximum deviation / outliers, temperature over time, gyro bias against temperature and against time,
register-watchdog and I2C events, the 0.5 s window statistics part B's stationarity thresholds are derived from,
the heading drift of a plain integration with the bias of the first 20 s (no stationarity logic, no bias update),
and, for recordings of at least ALLAN_MIN_S, the gyro Allan deviation.
Samples flagged reinit are excluded from all statistics. Writes <recording>/analysis/summary.json and
timeseries.png, bias_vs_temp.png, windows.png (and allan.png). Needs NumPy and Matplotlib.

Allan deviation: read-only import of raptor/IMU/analysis/characterization/allan.py (the validated module of the
5 h characterisation); the settings below are copied from raptor/IMU/configs/characterization.yaml (allan:).
"""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import sys

import numpy as np

import dataset
import imu_driver

HERE = Path(__file__).resolve().parent
INIT_S = 20.0           # start window used for bias, gravity direction and threshold statistics (as part B)
WINDOW_S = 0.5          # stationarity window length (as part B)
K_VALUES = (3.0, 5.0)   # threshold = mean + k * std of the start windows
MOTION_WINDOWS = 3      # part B hysteresis: this many consecutive windows above threshold declare motion
BIN_S = 10.0            # bin length for gyro bias against temperature / time
DRIFT_BLOCK_S = 60.0    # block length of the bias-against-time table
MIN_TEMP_SPAN_C = 0.5   # below this temperature span no slope is fitted
OUTLIER_SIGMA = 5.0     # outlier: |sample - its 10 s bin median| > 5 robust std (1.4826 MAD)
DRIFT_SPAN_S = 300.0    # sliding drift check: heading over this span after a 20 s bias window (as test T1)
DRIFT_STEP_S = 60.0
ALLAN_MIN_S = 300.0
ALLAN_FILE = HERE.parent / "raptor" / "IMU" / "analysis" / "characterization" / "allan.py"
ALLAN_CFG = {   # copied from raptor/IMU/configs/characterization.yaml, section allan (2026-12-14)
    "points_per_decade": 12, "max_tau_fraction": 0.333, "reliable_tau_fraction": 0.1, "min_tau_fit_s": 0.1,
    "slope_half_window_decades": 0.2, "confidence": 0.683, "bound_confidence": 0.99,
    "slope_tolerance": {"white": 0.10, "flicker": 0.10, "random_walk": 0.15, "ramp": 0.15, "quantization": 0.10},
    "min_region_decades": {"white": 0.5, "flicker": 0.25, "random_walk": 0.4, "ramp": 0.3, "quantization": 0.4}}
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


def timing(t_ns, flags, rate_hz):
    dt_ms = np.diff(t_ns) / 1e6
    period_ms = 1000.0 / rate_hz
    span = (t_ns[-1] - t_ns[0]) / 1e9 if len(t_ns) > 1 else 0.0
    return {"samples": int(len(t_ns)), "duration_s": round(span, 3),
            "mean_rate_hz": round((len(t_ns) - 1) / span, 3) if span else None, "dt_ms": _dist(dt_ms),
            "gaps_over_1p5_periods": int(np.sum(dt_ms > imu_driver.GAP_FACTOR * period_ms)),
            "gaps_over_50ms": int(np.sum(dt_ms >= imu_driver.LONG_GAP_NS / 1e6)),
            "flagged": {"gap": int(np.sum(flags & imu_driver.FLAG_GAP > 0)),
                        "reinit": int(np.sum(flags & imu_driver.FLAG_REINIT > 0)),
                        "retry": int(np.sum(flags & imu_driver.FLAG_RETRY > 0))}}


def duplicates(raw, t_s):
    """Consecutive reads with identical register values. All seven words equal (accelerometer noise is ~30 LSB,
    so a chance match of all three accelerometer axes is rare) means the sensor had not produced a new sample
    since the previous read. The chance expectation multiplies the per-column equality rates (independence
    assumed; approximate because the 20 Hz filter correlates neighbouring samples)."""
    pairs = len(raw) - 1
    if pairs < 1:
        return None
    equal = raw[1:] == raw[:-1]
    rate = equal.mean(axis=0)
    all7 = np.all(equal, axis=1)
    out = {"pairs": int(pairs), "all_seven": int(all7.sum()), "all_seven_pct": round(100 * float(all7.mean()), 4),
           "gyro_xyz": int(np.all(equal[:, 4:7], axis=1).sum()),
           "accel_xyz": int(np.all(equal[:, 0:3], axis=1).sum()),
           "column_equal_pct": {name: round(100 * float(r), 2)
                                for name, r in zip(("ax", "ay", "az", "temp", "gx", "gy", "gz"), rate)},
           "chance_expected": {"gyro_xyz": round(float(np.prod(rate[4:7])) * pairs, 2),
                               "accel_xyz": round(float(np.prod(rate[0:3])) * pairs, 3)}}
    times = t_s[1:][all7]
    if len(times) > 1:
        breaks = np.flatnonzero(np.diff(times) > 1.0) + 1
        starts = np.array([c[0] for c in np.split(times, breaks)])
        spacing = np.diff(starts)
        out["clusters"] = {"count": int(len(starts)), "start_s": [round(float(s), 2) for s in starts],
                           "spacing_s": _dist(spacing) if len(spacing) else None}
        if len(spacing):
            # Spacing of neighbouring clusters: one extra read per beat period of the two clocks.
            short = spacing[spacing <= 1.5 * np.min(spacing)]
            beat = float(np.median(short))
            out["clusters"]["beat_period_s"] = round(beat, 2)
            out["clusters"]["sensor_slower_than_poll_pct"] = round(100.0 / (beat * 100.0), 3)
    return out


def axis_stats(values, t_s, lsb_per_unit, unit):
    mean = values.mean(axis=0)
    index = np.floor(t_s / BIN_S).astype(int)
    out = {}
    for i, axis in enumerate(AXES):
        column = values[:, i]
        detrended = np.empty_like(column)
        for b in np.unique(index):
            sel = index == b
            detrended[sel] = column[sel] - np.median(column[sel])
        robust = 1.4826 * float(np.median(np.abs(detrended)))
        count = int(np.sum(np.abs(detrended) > OUTLIER_SIGMA * robust)) if robust > 0 else None
        out[axis] = {f"mean_{unit}": float(mean[i]), f"std_{unit}": float(column.std()),
                     f"max_abs_dev_{unit}": float(np.max(np.abs(column - mean[i]))),
                     "std_lsb": float(column.std() * lsb_per_unit),
                     f"robust_std_{unit}": robust, "outliers": count,
                     "outliers_gaussian_expected": round(len(column) * math.erfc(OUTLIER_SIGMA / math.sqrt(2)), 3),
                     "max_dev_over_robust_std": float(np.max(np.abs(detrended)) / robust) if robust > 0 else None}
    return out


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


def _bins(t_s, values, ok, rate_hz, bin_s):
    """(bin centre times, per-bin means of the ok samples) for bins at least half full."""
    index = np.floor(t_s / bin_s).astype(int)
    ids, inverse = np.unique(index, return_inverse=True)
    weights = ok.astype(float)
    good = np.bincount(inverse, weights)
    use = good >= 0.5 * bin_s * rate_hz
    columns = values if values.ndim == 2 else values[:, None]
    means = np.stack([np.bincount(inverse, weights * columns[:, i]) / np.maximum(good, 1)
                      for i in range(columns.shape[1])], axis=1)[use]
    return (ids[use] + 0.5) * bin_s, means


def bias_vs_temperature(t_s, temp, gyro, ok, rate_hz, bin_s=BIN_S):
    _, bin_temp = _bins(t_s, temp, ok, rate_hz, bin_s)
    _, bin_gyro = _bins(t_s, gyro, ok, rate_hz, bin_s)
    bin_temp = bin_temp[:, 0]
    out = {"bin_s": bin_s, "bins": int(len(bin_temp)), "temp_c": _dist(temp[ok]),
           "temp_span_c": float(np.ptp(bin_temp)) if len(bin_temp) else None, "fit": None,
           "bin_temp_c": bin_temp.tolist(), "bin_gyro_dps": bin_gyro.tolist()}
    if out["temp_span_c"] is None or out["temp_span_c"] < MIN_TEMP_SPAN_C or out["bins"] < 3:
        out["note"] = f"span of the {bin_s:g} s bin temperatures below {MIN_TEMP_SPAN_C} C or fewer than 3 bins: " \
                      "no slope fitted"
        return out
    out["fit"] = {}
    for i, axis in enumerate(AXES):
        slope, intercept = np.polyfit(bin_temp, bin_gyro[:, i], 1)
        residual = bin_gyro[:, i] - (slope * bin_temp + intercept)
        total = np.sum((bin_gyro[:, i] - bin_gyro[:, i].mean()) ** 2)
        out["fit"][axis] = {"slope_dps_per_c": float(slope), "intercept_dps": float(intercept),
                            "r2": float(1 - np.sum(residual ** 2) / total) if total > 0 else None}
    return out


def bias_over_time(t_s, gyro, temp, ok, bias, up, rate_hz, block_s=DRIFT_BLOCK_S):
    """Block means of gyro - start bias (mdps) per axis and about 'up', with the block temperature."""
    centre, means = _bins(t_s, np.column_stack([gyro - bias, (gyro - bias) @ up, temp]), ok, rate_hz, block_s)
    if not len(centre):
        return None
    return {"block_s": block_s, "t_mid_s": centre.tolist(),
            "minus_start_bias_mdps": {name: (means[:, i] * 1000).round(2).tolist()
                                      for i, name in enumerate(("x", "y", "z", "yaw"))},
            "temp_c": means[:, 4].round(3).tolist()}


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
                   minutes=float(minutes[-1]), end_over_minutes_deg_per_min=float(heading[-1] / minutes[-1]),
                   slope_deg_per_min=float(np.polyfit(minutes, heading[after], 1)[0]))
    return heading, out


def sliding_drift(t_s, gyro, ok, up, init_s=INIT_S, span_s=DRIFT_SPAN_S, step_s=DRIFT_STEP_S):
    """Bias from [s, s + init_s), then the plain heading at s + init_s + span_s, for s = 0, step_s, ..."""
    rate_all = gyro @ up
    out = []
    s = 0.0
    while s + init_s + span_s <= t_s[-1] + 1e-9:
        start = ok & (t_s >= s) & (t_s < s + init_s)
        run = ok & (t_s >= s + init_s) & (t_s < s + init_s + span_s)
        bias = rate_all[start].mean()
        index = np.flatnonzero(run)
        heading = float(np.sum((rate_all[index] - bias) * (t_s[index] - t_s[index - 1])))
        out.append({"start_s": s, "bias_yaw_mdps": round(1000 * float(bias), 2),
                    "heading_after_span_deg": round(heading, 3),
                    "deg_per_min": round(heading / (span_s / 60), 3)})
        s += step_s
    return {"init_s": init_s, "span_s": span_s, "runs": out}


def _segments(t_s, ok, flags):
    """Index ranges without reinit samples and without gaps (Allan second differences never cross them)."""
    bad = ~ok | ((flags & imu_driver.FLAG_GAP) > 0)
    edges = np.flatnonzero(np.diff(np.concatenate(([1], bad.astype(int), [1]))))
    return [(a, b) for a, b in zip(edges[::2], edges[1::2]) if b - a > 1]


def _allan_module():
    spec = importlib.util.spec_from_file_location("raptor_imu_allan_readonly", ALLAN_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def allan_gyro(t_s, gyro, ok, flags, up, rate_hz):
    """Overlapping Allan deviation of each gyro axis and of the rate about 'up' (deg/s); noise parameters."""
    allan = _allan_module()
    ranges = _segments(t_s, ok, flags)
    signals = {"x": gyro[:, 0], "y": gyro[:, 1], "z": gyro[:, 2], "yaw": gyro @ up}
    out, curves = {"source": str(ALLAN_FILE.relative_to(HERE.parent)), "segments": len(ranges)}, {}
    for name, x in signals.items():
        c = allan.curve([x[a:b] for a, b in ranges], rate_hz, ALLAN_CFG)
        p = allan.parameters(c, ALLAN_CFG)
        white, flicker, minimum = p["white"], p["flicker"], p["minimum"]
        entry = {"reliable_tau_max_s": p["reliable_tau_max_s"],
                 "N_dps_per_rthz": white.get("value"),
                 "arw_deg_per_rth": white["value"] * 60 if white.get("identifiable") else None,
                 "white_tau_range_s": white.get("tau_range_s"), "white_confidence": white.get("confidence"),
                 "bias_instability_identifiable": bool(flicker.get("identifiable")),
                 "bias_instability_deg_per_h": flicker["value"] * 3600 if flicker.get("identifiable") else None,
                 "flicker_tau_range_s": flicker.get("tau_range_s"), "flicker_confidence": flicker.get("confidence"),
                 "flicker_note": flicker.get("reason"),
                 "min_adev_dps": minimum["sigma"], "min_adev_tau_s": minimum["tau_s"],
                 "min_at_longest_reliable_tau": minimum["at_longest_reliable_tau"],
                 "bias_instability_bound_deg_per_h": minimum["sigma"] / allan.FLICKER * 3600}
        out[name] = entry
        curves[name] = (c["tau"], c["sigma"])
    return out, curves


def noise_expectation(allan_summary, init_s=INIT_S, span_s=DRIFT_SPAN_S):
    """1-sigma heading errors white noise alone would give: bias error of an init_s average, and angle random walk."""
    n = (allan_summary or {}).get("yaw", {}).get("N_dps_per_rthz")
    if not n:
        return None
    bias_sigma = n / math.sqrt(init_s)
    return {"N_yaw_dps_per_rthz": n, "bias_sigma_after_start_mdps": 1000 * bias_sigma,
            "drift_from_start_bias_deg_per_min_1sigma": 60 * bias_sigma,
            f"random_walk_over_{span_s:g}s_deg_1sigma": n * math.sqrt(span_s)}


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
    allan_summary, curves = (allan_gyro(t_s, gyro, ok, data["flags"], up, rate)
                             if t_s[-1] >= ALLAN_MIN_S else (None, None))
    summary = {
        "recording": Path(folder).name, "label": meta.get("label"), "note": meta.get("note"),
        "status": meta.get("status"), "dlpf": meta.get("dlpf"), "sensor": meta.get("sensor"),
        "smplrt_div": meta.get("smplrt_div", 9),
        "pi_status": [meta.get("pi_status_start"), meta.get("pi_status_end")],
        "recorder_stats": meta.get("stats"),
        "timing": timing(data["t_ns"], data["flags"], rate),
        "duplicates": duplicates(data["raw"], t_s),
        "gyro_dps": axis_stats(gyro[ok], t_s[ok], dataset.GYRO_LSB_PER_DPS, "dps"),
        "accel_g": axis_stats(acc[ok], t_s[ok], dataset.ACCEL_LSB_PER_G, "g"),
        "accel_norm_g": _dist(acc_norm),
        "events": kinds,
        "event_list": [e for e in data["events"] if e["kind"] not in ("start", "stop")],
        "bias_vs_temperature": bias_vs_temperature(t_s, c["temp_c"], gyro, ok, rate),
        "bias_over_time": bias_over_time(t_s, gyro, c["temp_c"], ok, bias, up, rate),
        "windows": thresholds(win),
        "plain_heading": heading_summary,
        "sliding_drift": sliding_drift(t_s, gyro, ok, up),
        "allan": allan_summary,
        "noise_expectation": noise_expectation(allan_summary),
    }
    out = Path(folder) / "analysis"
    out.mkdir(exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    plot(out, data, c, heading, win, summary, curves)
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


def plot(out, data, c, heading, win, summary, curves):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.6,
                         "axes.edgecolor": "#999999", "axes.labelcolor": "#191919", "font.size": 9,
                         "legend.fontsize": 8, "legend.frameon": False})
    t_s, ok = c["t_s"], c["ok"]
    title = f"{summary['recording']}  ({summary['status']})"

    fig, axes = plt.subplots(6, 1, sharex=True, figsize=(12, 14), constrained_layout=True)
    acc_dev_mg = (c["acc_g"] - c["acc_g"][ok].mean(axis=0)) * 1000
    for i, axis in enumerate(AXES):
        axes[0].plot(t_s, c["gyro_dps"][:, i], color=COLORS[i], linewidth=0.6, label=axis)
        axes[1].plot(t_s, acc_dev_mg[:, i], color=COLORS[i], linewidth=0.6, label=axis)
    axes[0].set_ylabel("gyro (deg/s)")
    axes[1].set_ylabel("accel - mean (mg)")
    bt = summary["bias_vs_temperature"]
    bias0 = np.array(summary["plain_heading"]["bias_dps"])
    if bt["bins"]:
        centres, _ = _bins(t_s, c["temp_c"], ok, float(data["meta"].get("rate_hz_nominal", 100.0)), BIN_S)
        gyro_bins = (np.array(bt["bin_gyro_dps"]) - bias0) * 1000
        for i, axis in enumerate(AXES):
            axes[2].plot(centres, gyro_bins[:, i], "o-", color=COLORS[i], linewidth=1.0, markersize=3, label=axis)
    axes[2].set_ylabel(f"gyro {BIN_S:g} s mean\n- start bias (mdps)")
    axes[3].plot(t_s, c["temp_c"], color=COLORS[0], linewidth=1.0)
    axes[3].set_ylabel("IMU temp (C)")
    axes[4].plot(t_s[1:], np.diff(data["t_ns"]) / 1e6, color=COLORS[0], linewidth=0.6)
    axes[4].set_ylabel("dt (ms)")
    axes[5].plot(t_s, heading, color=COLORS[0], linewidth=1.0)
    axes[5].set_ylabel("plain heading (deg)")
    axes[5].set_xlabel("time since first sample (s)")
    _mark_events(axes, data, data["t_ns"][0], ok, t_s)
    axes[0].legend(loc="upper right", ncol=6)
    axes[1].legend(loc="upper right", ncol=3)
    axes[2].legend(loc="upper right", ncol=3)
    axes[0].set_title(title, loc="left")
    fig.savefig(out / "timeseries.png", dpi=110)
    plt.close(fig)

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
            ax.set_title(f"g{axis}: no fit (temperature span {bt['temp_span_c'] or 0:.2f} C)", loc="left")
        ax.set_xlabel(f"IMU temp (C), {BIN_S:g} s bins")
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

    if curves:
        fig, ax = plt.subplots(figsize=(7, 5), constrained_layout=True)
        for i, axis in enumerate(AXES):
            tau, sigma = curves[axis]
            a = summary["allan"][axis]
            arw = f"ARW {a['arw_deg_per_rth']:.2f} deg/rt(h)" if a["arw_deg_per_rth"] else "ARW n/a"
            ax.loglog(tau, sigma, color=COLORS[i], linewidth=2.0, label=f"g{axis}: {arw}")
        reliable = summary["allan"]["x"]["reliable_tau_max_s"]
        ax.axvline(reliable, color="#666666", linestyle="--", linewidth=1.0,
                   label=f"longest tau used for parameters ({reliable:.0f} s)")
        ax.set_xlabel("tau (s)")
        ax.set_ylabel("Allan deviation (deg/s)")
        ax.set_title(f"{summary['recording']}: gyro Allan deviation", loc="left")
        ax.legend(loc="lower left")
        fig.savefig(out / "allan.png", dpi=110)
        plt.close(fig)


# ----------------------------------------------------------------------------------------------- report
def report(s):
    t, wd, dup = s["timing"], s["windows"], s["duplicates"]
    lines = [f"== {s['recording']}  status={s['status']}  note={s['note']!r}",
             f"  samples {t['samples']}  {t['duration_s']} s  rate {t['mean_rate_hz']} Hz  dt p99 "
             f"{t['dt_ms']['p99']:.2f} ms max {t['dt_ms']['max']:.2f} ms  gaps>1.5T {t['gaps_over_1p5_periods']}  "
             f"gaps>=50ms {t['gaps_over_50ms']}  SMPLRT_DIV {s['smplrt_div']}",
             f"  flagged {t['flagged']}  events {s['events']}"]
    if dup:
        line = (f"  repeated reads: all 7 words {dup['all_seven']} of {dup['pairs']} ({dup['all_seven_pct']} %), "
                f"accel xyz {dup['accel_xyz']} (chance ~{dup['chance_expected']['accel_xyz']}), gyro xyz "
                f"{dup['gyro_xyz']} (chance ~{dup['chance_expected']['gyro_xyz']})")
        cl = dup.get("clusters")
        if cl and cl.get("beat_period_s"):
            line += (f"; {cl['count']} clusters, neighbouring clusters {cl['beat_period_s']} s apart -> sensor "
                     f"slower than the poll by ~{cl['sensor_slower_than_poll_pct']} %")
        lines.append(line)
    for name, unit, shown, fmt in (("gyro_dps", "dps", "mdps", ".1f"), ("accel_g", "g", "mg", ".2f")):
        cells = [f"{a}: mean {v['mean_' + unit] * 1000:+{fmt}} std {v['std_' + unit] * 1000:{fmt}} "
                 f"maxdev {v['max_abs_dev_' + unit] * 1000:{fmt}} outliers {v['outliers']}"
                 for a, v in s[name].items()]
        lines.append(f"  {name} ({shown}) " + " | ".join(cells))
    lines.append(f"  |a| mean {s['accel_norm_g']['mean']:.4f} g (uncalibrated accelerometer)")
    bt = s["bias_vs_temperature"]
    temp = bt["temp_c"] or {}
    fit = bt["fit"]
    lines.append(f"  temp samples {temp.get('min', float('nan')):.2f}..{temp.get('max', float('nan')):.2f} C, "
                 f"{bt['bin_s']:g} s bin span {bt['temp_span_c'] or 0:.2f} C; gyro bias slope "
                 + (", ".join(f"{a} {f['slope_dps_per_c'] * 1000:+.2f} mdps/C (r2 {f['r2']:.2f})"
                              for a, f in fit.items()) if fit else bt.get("note", "")))
    bot = s["bias_over_time"]
    if bot:
        yaw = bot["minus_start_bias_mdps"]["yaw"]
        lines.append(f"  bias about up minus start bias, {bot['block_s']:g} s blocks (mdps): "
                     + " ".join(f"{v:+.1f}" for v in yaw))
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
                     f"after {h['minutes']:.2f} min = {h['end_over_minutes_deg_per_min']:+.3f} deg/min (fit "
                     f"{h['slope_deg_per_min']:+.3f}), sensor z tilt {h['tilt_of_sensor_z_from_up_deg']:.2f} deg")
    runs = s["sliding_drift"]["runs"]
    if runs:
        lines.append(f"  sliding: bias from [s, s+{INIT_S:g}) then {DRIFT_SPAN_S:g} s: "
                     + ", ".join(f"s={r['start_s']:g}: {r['deg_per_min']:+.3f}" for r in runs) + " deg/min")
    if s["allan"]:
        for axis in ("x", "y", "z", "yaw"):
            a = s["allan"][axis]
            b = (f"B {a['bias_instability_deg_per_h']:.1f} deg/h (plateau {a['flicker_tau_range_s']} s, "
                 f"{a['flicker_confidence']})" if a["bias_instability_identifiable"] else "B not identifiable")
            lines.append(f"  allan {axis}: ARW {a['arw_deg_per_rth']:.3f} deg/rt(h) ({a['white_confidence']}); {b}; "
                         f"min adev {a['min_adev_dps'] * 1000:.2f} mdps at {a['min_adev_tau_s']:.1f} s -> B <= "
                         f"{a['bias_instability_bound_deg_per_h']:.1f} deg/h"
                         + (" (minimum at the longest reliable tau)" if a["min_at_longest_reliable_tau"] else ""))
        ne = s["noise_expectation"]
        if ne:
            lines.append(f"  white noise alone: start-bias error {ne['bias_sigma_after_start_mdps']:.2f} mdps 1-sigma "
                         f"-> {ne['drift_from_start_bias_deg_per_min_1sigma']:.3f} deg/min")
    return "\n".join(lines)


def comparison(summaries):
    first = summaries[0]
    lines = ["== comparison (gyro std mdps x/y/z | accel std mg x/y/z | repeated 7-word reads | "
             f"std ratio to {first['recording']}: gyro x/y/z, accel x/y/z)"]
    for s in summaries:
        d = s["dlpf"] or {}
        g = "/".join(f"{v['std_dps'] * 1000:.1f}" for v in s["gyro_dps"].values())
        a = "/".join(f"{v['std_g'] * 1000:.2f}" for v in s["accel_g"].values())
        rg = "/".join(f"{s['gyro_dps'][x]['std_dps'] / first['gyro_dps'][x]['std_dps']:.2f}" for x in AXES)
        ra = "/".join(f"{s['accel_g'][x]['std_g'] / first['accel_g'][x]['std_g']:.2f}" for x in AXES)
        lines.append(f"  {s['recording']}: gyro DLPF {d.get('gyro', {}).get('DLPF_CFG')}, accel DLPF "
                     f"{d.get('accel', {}).get('A_DLPF_CFG')} | {g} | {a} | {s['duplicates']['all_seven']} | "
                     f"{rg}, {ra}")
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
