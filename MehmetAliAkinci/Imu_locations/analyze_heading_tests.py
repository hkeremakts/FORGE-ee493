"""Evaluate the part-B acceptance tests T1-T5 and the Pi sample rate (Imu_locations; PC side).

    python analyze_heading_tests.py datasets/<...>_T1_static
    python analyze_heading_tests.py datasets/<...>_T2_turns --expected +90,-90,+90,-90,+90,-90,+90,-90,+90,-90
    python analyze_heading_tests.py datasets/<...>_T5_lift --test T5

The test is taken from --test or from the recording label (T1..T5 at its start). Heading source: the live
heading.csv written by live_heading.py; a recording without one (record.py) is replayed with config.yaml (the same
HeadingEstimator). Every recording also reports rate, gaps, I2C errors, register changes and CPU from meta.json.
Procedures and targets: README.md, "Acceptance tests". Writes <recording>/acceptance/summary.json and
acceptance.png. Needs NumPy and Matplotlib.

Method: stationary segments are runs of samples with stationary = 1 and valid = 1 that last at least
--min-still-s. The estimator declares motion only at the end of motion_windows non-quiet windows and integrates
those windows, so a run that ends in motion already contains the start of that motion: its last
motion_windows x window_s seconds are cut off. The heading of a segment is its value at the segment start (frozen
while stationary). A "turn" is the heading change between two consecutive segments.
"""
import argparse
import csv
import json
from pathlib import Path
import re
import sys

import numpy as np

import dataset
import replay_heading

MIN_STILL_S = 2.0                       # shorter stationary runs (e.g. a pause inside a turn) are not segments
T1_TARGET_DEG_PER_MIN = 1.0             # request: heading drift < 1 deg/min over 5 min static
RATE_TARGET_HZ = 95.0                   # request: sample rate >= 95 Hz on the Pi
T4_WAIT_S = 30.0                        # request: 30 s wait after motion
TURN_MIN_DEG = 45.0                     # T2: a segment-to-segment change below this is not counted as a turn
CLEAR_MOTION_DPS = 2.0                  # T4: |yaw rate| above this marks the motion that the wait follows
COLORS = ("#257de0", "#f47230", "#00b894")      # dataviz reference palette, categorical slots 1-3
TESTS = ("T1", "T2", "T3", "T4", "T5")


def load_heading(folder):
    """(columns as arrays, source text, configuration). Live heading.csv if present, else a replay with the
    configuration of the live run or config.yaml."""
    cfg = replay_heading.load_config(folder)
    path = Path(folder) / "heading.csv"
    if path.exists():
        with open(path, newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        cols = {name: np.array([float(r[name]) for r in rows]) for name in
                ("t_ns", "heading_rad", "yaw_rate_rad_s", "stationary", "sigma_rad", "valid")}
        cols["t_ns"] = np.array([int(r["t_ns"]) for r in rows], dtype=np.int64)
        source = "live heading.csv"
    else:
        _, _, rows, _ = replay_heading.replay(folder, {k: v for k, v in cfg.items() if k != "_source"})
        cols = {"t_ns": np.array([r.t_ns for r in rows], dtype=np.int64),
                "heading_rad": np.array([r.heading_rad for r in rows]),
                "yaw_rate_rad_s": np.array([r.yaw_rate_rad_s for r in rows]),
                "stationary": np.array([float(r.stationary) for r in rows]),
                "sigma_rad": np.array([r.sigma_rad for r in rows]), "valid": np.array([float(r.valid) for r in rows])}
        source = f"replay with {cfg['_source']}"
    cols["t_s"] = (cols["t_ns"] - cols["t_ns"][0]) / 1e9
    cols["heading_deg"] = np.degrees(np.unwrap(cols["heading_rad"]))
    cols["still"] = (cols["stationary"] > 0.5) & (cols["valid"] > 0.5)
    return cols, source, cfg


def motion_lead_s(cfg):
    """Time from the start of a motion to its declaration, at most (motion_windows windows)."""
    return cfg["stationarity"]["motion_windows"] * cfg["stationarity"]["window_s"]


def still_segments(c, min_still_s=MIN_STILL_S, lead_s=0.0):
    """[{'t0_s', 't1_s', 'heading_deg', 'i0', 'i1'}] of stationary runs lasting at least min_still_s; a run that
    ends before the end of the recording loses its last lead_s seconds (see the module docstring)."""
    edges = np.flatnonzero(np.diff(np.concatenate(([0], c["still"].astype(int), [0]))))
    n, out = len(c["t_s"]), []
    for i0, i1 in zip(edges[::2], edges[1::2]):
        if i1 < n:
            i1 = int(np.searchsorted(c["t_s"], c["t_s"][i1] - lead_s))
        if i1 <= i0:
            continue
        t0, t1 = c["t_s"][i0], c["t_s"][i1 - 1]
        if t1 - t0 >= min_still_s:
            out.append({"t0_s": round(float(t0), 2), "t1_s": round(float(t1), 2),
                        "heading_deg": float(c["heading_deg"][i0]), "i0": int(i0), "i1": int(i1)})
    return out


def _stats(values):
    v = np.asarray(values, dtype=float)
    if not len(v):
        return {"n": 0}
    return {"n": int(len(v)), "mean": round(float(v.mean()), 3), "std": round(float(v.std(ddof=1)), 3) if len(v) > 1
            else None, "max_abs": round(float(np.max(np.abs(v))), 3)}


def t1(c, segs):
    valid = c["valid"] > 0.5
    if not valid.any():
        return {"result": "no valid heading (start not accepted)"}
    t, h = c["t_s"][valid], c["heading_deg"][valid]
    minutes = float(t[-1] - t[0]) / 60
    drift = float(h[-1] - h[0]) / minutes if minutes > 0 else None
    out = {"valid_minutes": round(minutes, 2), "heading_change_deg": round(float(h[-1] - h[0]), 4),
           "drift_deg_per_min": None if drift is None else round(drift, 4),
           "max_abs_excursion_deg": round(float(np.max(np.abs(h - h[0]))), 4),
           "stationary_fraction": round(float(np.mean(c["still"][valid])), 4),
           "motion_declarations": int(np.sum(np.diff(c["still"][valid].astype(int)) == -1)),
           "target_deg_per_min": T1_TARGET_DEG_PER_MIN}
    if minutes < 4.5:
        out["warning"] = f"only {minutes:.1f} min valid; the procedure asks for 5 min"
    out["pass"] = bool(drift is not None and abs(drift) < T1_TARGET_DEG_PER_MIN and minutes >= 4.5)
    return out


def turns(segs):
    return [{"from_t_s": a["t1_s"], "to_t_s": b["t0_s"], "turn_deg": round(b["heading_deg"] - a["heading_deg"], 3)}
            for a, b in zip(segs, segs[1:])]


def t2(c, segs, expected=None):
    found = turns(segs)
    counted = [x for x in found if abs(x["turn_deg"]) >= TURN_MIN_DEG]
    out = {"segments": len(segs), "turns_found": len(found), "turns_counted": len(counted),
           "ignored_small_changes_deg": [x["turn_deg"] for x in found if abs(x["turn_deg"]) < TURN_MIN_DEG]}
    if expected is not None:
        if len(expected) != len(counted):
            out["error"] = f"{len(counted)} turns found, {len(expected)} expected; check the segments"
            out["turns"] = counted
            return out
        targets = expected
    else:
        targets = [90.0 if x["turn_deg"] > 0 else -90.0 for x in counted]
    for x, target in zip(counted, targets):
        x["expected_deg"], x["error_deg"] = target, round(x["turn_deg"] - target, 3)
    out["turns"] = counted
    out["ccw_plus90"] = _stats([x["error_deg"] for x in counted if x["expected_deg"] > 0])
    out["cw_minus90"] = _stats([x["error_deg"] for x in counted if x["expected_deg"] < 0])
    out["all"] = _stats([x["error_deg"] for x in counted])
    out["note"] = "error = measured - expected; positive = counter-clockwise excess. No pass target was specified."
    if len(counted) != 10:
        out["warning"] = f"{len(counted)} turns; the procedure has 10 (5 per direction)"
    return out


def t3(c, segs):
    if len(segs) < 2:
        return {"error": "fewer than two stationary segments (need before and after the 360 deg turn)"}
    total = segs[-1]["heading_deg"] - segs[0]["heading_deg"]
    full = 360.0 * round(total / 360.0)
    out = {"segments": len(segs), "total_rotation_deg": round(total, 3), "expected_deg": full,
           "closure_error_deg": round(total - full, 3),
           "note": "closure error = total rotation - nearest multiple of 360 deg. No pass target was specified."}
    if full == 0:
        out["warning"] = "no full turn found (total rotation below 180 deg)"
    return out


def t4(c, segs):
    rate_dps = np.degrees(c["yaw_rate_rad_s"])
    moving = (np.abs(rate_dps) > CLEAR_MOTION_DPS) & (c["valid"] > 0.5)
    waits = []
    for s in segs:
        before = np.flatnonzero(moving[:s["i0"]])
        if not len(before):
            continue                    # first segment after the start: no motion before it
        last_motion = c["t_s"][before[-1]]
        h = c["heading_deg"][s["i0"]:s["i1"]]
        waits.append({"motion_end_s": round(float(last_motion), 2), "stationary_from_s": s["t0_s"],
                      "delay_s": round(s["t0_s"] - float(last_motion), 2),
                      "stationary_duration_s": round(s["t1_s"] - s["t0_s"], 2),
                      "heading_change_while_stationary_deg": round(float(h[-1] - h[0]), 4),
                      "max_abs_heading_change_while_stationary_deg": round(float(np.max(np.abs(h - h[0]))), 4)})
    out = {"waits": waits, "note": f"motion end = last valid sample with |yaw rate| > {CLEAR_MOTION_DPS} deg/s; "
                                   "the heading should not change while stationary (frozen). No pass target "
                                   "for the delay was specified."}
    if not waits:
        out["error"] = "no stationary segment after motion found"
    elif any(w["stationary_duration_s"] < T4_WAIT_S - 5 for w in waits):
        out["warning"] = f"a wait is shorter than {T4_WAIT_S - 5:g} s (procedure: {T4_WAIT_S:g} s)"
    return out


def t5(c, segs):
    found = turns(segs)
    rate_dps = np.degrees(c["yaw_rate_rad_s"])
    for x, a, b in zip(found, segs, segs[1:]):
        between = c["heading_deg"][a["i1"]:b["i0"]]
        x["max_abs_excursion_during_handling_deg"] = round(float(np.max(np.abs(between - a["heading_deg"]))), 3) \
            if len(between) else 0.0
        x["max_abs_yaw_rate_dps"] = round(float(np.max(np.abs(rate_dps[a["i1"]:b["i0"]]))), 2) if b["i0"] > a["i1"] \
            else 0.0
    return {"lifts": found, "spurious_rotation": _stats([x["turn_deg"] for x in found]),
            "note": "spurious rotation = heading after - heading before each lift (expected 0 deg). No pass target "
                    "was specified."}


def rate_check(meta):
    s = meta.get("stats") or {}
    out = {k: s.get(k) for k in ("samples", "duration_s", "mean_rate_hz", "gaps", "long_gaps", "read_errors",
                                 "outages", "register_changes", "cpu_percent_one_core", "late_cycles")}
    out["target_hz"] = RATE_TARGET_HZ
    out["pass"] = bool(s.get("mean_rate_hz") is not None and s["mean_rate_hz"] >= RATE_TARGET_HZ)
    out["status"] = meta.get("status")
    return out


def infer_test(label):
    m = re.match(r"(?i)t([1-5])(?![0-9])", label or "")
    return f"T{m.group(1)}" if m else None


def analyze(folder, test=None, expected=None, min_still_s=MIN_STILL_S):
    meta = json.loads((Path(folder) / "meta.json").read_text(encoding="utf-8"))
    test = test or infer_test(meta.get("label"))
    c, source, cfg = load_heading(folder)
    lead_s = motion_lead_s(cfg)
    segs = still_segments(c, min_still_s, lead_s)
    summary = {"recording": Path(folder).name, "label": meta.get("label"), "note": meta.get("note"), "test": test,
               "heading_source": source, "rate": rate_check(meta), "min_still_s": min_still_s,
               "segment_tail_cut_s": lead_s,
               "segments": [{k: v for k, v in s.items() if k not in ("i0", "i1")} for s in segs]}
    if test == "T1":
        summary["result"] = t1(c, segs)
    elif test == "T2":
        summary["result"] = t2(c, segs, expected)
    elif test == "T3":
        summary["result"] = t3(c, segs)
    elif test == "T4":
        summary["result"] = t4(c, segs)
    elif test == "T5":
        summary["result"] = t5(c, segs)
    else:
        summary["result"] = {"error": "test unknown: give --test T1..T5 or start the label with T1..T5"}
    out = Path(folder) / "acceptance"
    out.mkdir(exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary, c, segs


def plot(folder, c, segs, summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.6,
                         "axes.edgecolor": "#999999", "font.size": 9, "legend.frameon": False})
    fig, axes = plt.subplots(2, 1, sharex=True, figsize=(12, 6), constrained_layout=True)
    axes[0].plot(c["t_s"], c["heading_deg"], color=COLORS[0], linewidth=1.0)
    for s in segs:
        for ax in axes:
            ax.axvspan(s["t0_s"], s["t1_s"], color="#cccccc", alpha=0.4, linewidth=0)
    for x in summary["result"].get("turns", summary["result"].get("lifts", [])):
        axes[0].annotate(f"{x['turn_deg']:+.1f}", (x["to_t_s"], 0), xycoords=("data", "axes fraction"),
                         xytext=(0, 4), textcoords="offset points", fontsize=8, color="#191919")
    axes[0].set_ylabel("heading, unwrapped (deg)")
    axes[1].plot(c["t_s"], np.degrees(c["yaw_rate_rad_s"]), color=COLORS[0], linewidth=0.6)
    axes[1].set_ylabel("yaw rate (deg/s)")
    axes[1].set_xlabel("time since first sample (s); grey = stationary segments")
    axes[0].set_title(f"{summary['recording']}  {summary['test'] or ''}  ({summary['heading_source']})", loc="left")
    fig.savefig(Path(folder) / "acceptance" / "acceptance.png", dpi=110)
    plt.close(fig)


def report(s):
    r, rate = s["result"], s["rate"]
    lines = [f"== {s['recording']}  test {s['test']}  heading from {s['heading_source']}",
             f"  rate {rate['mean_rate_hz']} Hz (target >= {RATE_TARGET_HZ:g}: {'PASS' if rate['pass'] else 'FAIL'}), "
             f"gaps {rate['gaps']} (long {rate['long_gaps']}), I2C errors {rate['read_errors']}, register changes "
             f"{rate['register_changes']}, CPU {rate['cpu_percent_one_core']} % of one core, status {rate['status']}",
             f"  stationary segments >= {s['min_still_s']:g} s: {len(s['segments'])}"]
    for key in ("error", "warning"):
        if key in r:
            lines.append(f"  {key.upper()}: {r[key]}")
    if s["test"] == "T1" and "drift_deg_per_min" in r:
        lines.append(f"  T1 drift {r['drift_deg_per_min']:+.4f} deg/min over {r['valid_minutes']} min (target < "
                     f"{T1_TARGET_DEG_PER_MIN:g}: {'PASS' if r['pass'] else 'FAIL'}), max excursion "
                     f"{r['max_abs_excursion_deg']} deg, stationary {100 * r['stationary_fraction']:.1f} %, "
                     f"motion declarations {r['motion_declarations']}")
    elif s["test"] == "T2" and "all" in r:
        for name in ("ccw_plus90", "cw_minus90", "all"):
            lines.append(f"  T2 {name}: {r[name]}")
        lines.append("  turns (deg): " + ", ".join(f"{x['turn_deg']:+.2f}" for x in r["turns"]))
    elif s["test"] == "T3" and "closure_error_deg" in r:
        lines.append(f"  T3 total {r['total_rotation_deg']:+.2f} deg, closure error {r['closure_error_deg']:+.3f} deg")
    elif s["test"] == "T4":
        for w in r.get("waits", []):
            lines.append(f"  T4 wait from {w['stationary_from_s']} s: stationary {w['delay_s']} s after motion, for "
                         f"{w['stationary_duration_s']} s, heading change while stationary "
                         f"{w['heading_change_while_stationary_deg']:+.4f} deg")
    elif s["test"] == "T5":
        lines.append(f"  T5 spurious rotation: {r['spurious_rotation']}")
        lines.append("  per lift (deg): " + ", ".join(f"{x['turn_deg']:+.2f}" for x in r["lifts"]))
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folders", nargs="+")
    parser.add_argument("--test", choices=TESTS, help="default: from the label prefix")
    parser.add_argument("--expected", help="T2: comma-separated expected turns in deg, in order (default: +-90 by "
                                           "the sign of each measured turn)")
    parser.add_argument("--min-still-s", type=float, default=MIN_STILL_S)
    parser.add_argument("--no-plot", action="store_true")
    args = parser.parse_args(argv)
    expected = [float(v) for v in args.expected.split(",")] if args.expected else None
    for folder in args.folders:
        summary, c, segs = analyze(folder, args.test, expected, args.min_still_s)
        if not args.no_plot:
            plot(folder, c, segs, summary)
        print(report(summary))
        print(f"  -> {Path(folder) / 'acceptance'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
