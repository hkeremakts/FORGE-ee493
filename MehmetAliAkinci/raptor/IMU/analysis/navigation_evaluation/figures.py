"""Figures of the baseline INS evaluation (matplotlib, Agg). Small PNGs; one y-axis per panel.

Colour roles follow the calibration-study figures and the validated reference palette (categorical slots 1-3 pass
the all-pairs colour-vision checks): sensor/navigation axes x / y / z = blue, orange, aqua; profiles B (validated
default) / A (raw baseline) / C (experimental) = blue, orange, aqua in that fixed order. Predicted uncertainty is
drawn dashed in the colour of its series. Every multi-series panel has a legend; text stays in neutral inks.
"""
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from analysis.navigation_evaluation.metrics import DEG, orientation_change_deg  # noqa: E402

AXIS_COLORS = ("#257de0", "#f47230", "#00b894")
PROFILE_COLORS = {"B": "#257de0", "A": "#f47230", "C": "#00b894"}
INK, INK2, GRID, NEUTRAL = "#191919", "#666666", "#e6e6e6", "#8c8c8c"
DPI = 110
STEP = 10        # plot every 10th sample (10 Hz) of 100 Hz series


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


def _label(letter, profile_id):
    return f"{letter}: {profile_id}"


def static_trajectory(series, out, written):
    """XY path of every profile in its own panel (scales differ by orders of magnitude)."""
    letters = list(series)
    fig, axes = plt.subplots(1, len(letters), figsize=(4.2 * len(letters), 4.0))
    axes = np.atleast_1d(axes)
    for ax, letter in zip(axes, letters):
        s, pid = series[letter]
        ax.plot(s.p[::STEP, 0] / 1e3, s.p[::STEP, 1] / 1e3, color=PROFILE_COLORS[letter], label="INS estimate")
        ax.plot([0], [0], marker="o", ms=9, color=INK, ls="none", label="stationary truth (origin)")
        ax.plot([s.p[-1, 0] / 1e3], [s.p[-1, 1] / 1e3], marker="s", ms=8, color=PROFILE_COLORS[letter], ls="none",
                mec="white", mew=1.5, label=f"end, t = {s.t[-1]:.0f} s")
        ax.set_title(_label(letter, pid))
        ax.set_xlabel("x (km)")
        ax.set_ylabel("y (km)")
        ax.set_aspect("equal", adjustable="datalim")
        ax.legend(loc="best")
    fig.suptitle("IMUSTATICV1 (sensor at rest): unaided INS horizontal trajectory - every metre is error",
                 fontsize=10, color=INK)
    fig.tight_layout()
    _save(fig, out, "ins_static_trajectory_xy.png", written)


def static_states(s, letter, pid, out, written):
    fig, axes = plt.subplots(3, 1, figsize=(8.5, 8.0), sharex=True)
    t = s.t[::STEP]
    for i, name in enumerate("xyz"):
        axes[0].plot(t, s.p[::STEP, i] / 1e3, color=AXIS_COLORS[i], label=name)
        axes[1].plot(t, s.v[::STEP, i], color=AXIS_COLORS[i], label=f"v{name}")
    axes[0].set_ylabel("position (km)")
    axes[1].set_ylabel("velocity (m/s)")
    roll = (s.euler[::STEP, 0] - s.euler[0, 0]) * DEG
    pitch = (s.euler[::STEP, 1] - s.euler[0, 1]) * DEG
    yaw = (s.yaw_u[::STEP] - s.yaw_u[0]) * DEG
    for i, (name, y) in enumerate((("roll change", roll), ("pitch change", pitch), ("relative yaw", yaw))):
        axes[2].plot(t, y, color=AXIS_COLORS[i], label=name)
    axes[2].set_ylabel("angle (deg)")
    axes[2].set_xlabel("navigation time (s)")
    for ax in axes:
        ax.axhline(0, color=INK2, lw=0.8)
        ax.legend(loc="upper left", ncol=3)
    axes[0].set_title(f"IMUSTATICV1, profile {_label(letter, pid)}: truth is zero position and velocity, constant "
                      "attitude", fontsize=10)
    fig.tight_layout()
    _save(fig, out, f"ins_static_states_{letter}.png", written)


def _draw_order(series):
    """A, C, B: the default profile B is drawn last, on top of the nearly identical experimental profile C."""
    return [(k, series[k]) for k in ("A", "C", "B") if k in series]


def _name(letter, pid, series):
    if letter == "C" and "B" in series:
        return f"{_label(letter, pid)} (under B)"
    return _label(letter, pid)


def static_drift(series, out, written):
    """Horizontal and vertical position error vs time (log), with the predicted 1-sigma where available."""
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.2))
    for letter, (s, pid) in _draw_order(series):
        c = PROFILE_COLORS[letter]
        t = s.t[::STEP]
        h = np.hypot(s.p[::STEP, 0], s.p[::STEP, 1])
        v = np.abs(s.p[::STEP, 2])
        lw = 2.6 if letter == "C" else 1.6
        axes[0].plot(t[1:], h[1:], color=c, lw=lw, label=f"{_name(letter, pid, series)} error")
        axes[1].plot(t[1:], v[1:], color=c, lw=lw, label=f"{_name(letter, pid, series)} error")
        if s.has_sigma and not (letter == "C" and "B" in series):
            sh = np.hypot(s.sigma[::STEP, 0], s.sigma[::STEP, 1])
            axes[0].plot(t[1:], sh[1:], color=c, ls="--", lw=1.2, label=f"{letter} predicted 1-sigma")
            axes[1].plot(t[1:], s.sigma[::STEP, 2][1:], color=c, ls="--", lw=1.2, label=f"{letter} predicted 1-sigma")
    for ax, title in zip(axes, ("horizontal position error (m)", "vertical position error (m)")):
        ax.set_yscale("log")
        ax.set_xscale("log")
        ax.set_xlabel("navigation time (s)")
        ax.set_ylabel(title)
        ax.legend(loc="lower right")
    axes[0].set_title("IMUSTATICV1: drift of the unaided INS (no constraint applied)")
    fig.tight_layout()
    _save(fig, out, "ins_static_drift.png", written)


def gravity_residual(series, out, written):
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.0))
    s, pid = series.get("B", next(iter(series.values())))
    t = s.t[::STEP]
    for i, name in enumerate("xyz"):
        axes[0].plot(t, s.a_nav[::STEP, i], color=AXIS_COLORS[i], label=f"a_nav {name}")
    axes[0].axhline(0, color=INK2, lw=0.8)
    axes[0].set_title(f"gravity-compensated acceleration, profile {pid}")
    axes[0].set_ylabel("a_nav = R f + g_N (m/s^2)")
    axes[0].set_xlabel("navigation time (s)")
    axes[0].legend(loc="best")
    for letter, (s, pid) in _draw_order(series):
        ah = np.hypot(s.a_nav[::STEP, 0], s.a_nav[::STEP, 1])
        axes[1].plot(s.t[::STEP], ah, color=PROFILE_COLORS[letter], lw=2.6 if letter == "C" else 1.0,
                     label=_name(letter, pid, series))
    axes[1].set_yscale("log")
    axes[1].set_title("horizontal residual |a_nav,h| (tilt error x g leaks in)")
    axes[1].set_ylabel("m/s^2")
    axes[1].set_xlabel("navigation time (s)")
    axes[1].legend(loc="lower right")
    fig.tight_layout()
    _save(fig, out, "ins_static_gravity_residual.png", written)


def attitude_comparison(series, out, written):
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 3.8))
    for letter, (s, pid) in _draw_order(series):
        c = PROFILE_COLORS[letter]
        t = s.t[::STEP]
        lw = 2.6 if letter == "C" else 1.6
        name = _name(letter, pid, series)
        axes[0].plot(t, (s.euler[::STEP, 0] - s.euler[0, 0]) * DEG, color=c, lw=lw, label=name)
        axes[1].plot(t, (s.euler[::STEP, 1] - s.euler[0, 1]) * DEG, color=c, lw=lw, label=name)
        axes[2].plot(t, orientation_change_deg(s.q)[::STEP], color=c, lw=lw, label=name)
    for ax, title in zip(axes, ("roll change (deg)", "pitch change (deg)", "3D orientation change (deg)")):
        ax.set_title(title)
        ax.set_xlabel("navigation time (s)")
        ax.legend(loc="best")
        ax.axhline(0, color=INK2, lw=0.8)
    fig.tight_layout()
    _save(fig, out, "ins_static_attitude_profiles.png", written)


def uncertainty(s, letter, pid, out, written):
    """Actual error against the propagated 1 and 3 sigma (stationary truth)."""
    if not s.has_sigma:
        return
    t = s.t[::STEP]
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 3.9))
    panels = (("x position (km)", s.p[::STEP, 0] / 1e3, s.sigma[::STEP, 0] / 1e3),
              ("y position (km)", s.p[::STEP, 1] / 1e3, s.sigma[::STEP, 1] / 1e3),
              ("roll change (deg)", (s.euler[::STEP, 0] - s.euler[0, 0]) * DEG, s.sigma[::STEP, 6]))
    for ax, (title, err, sg) in zip(axes, panels):
        ax.fill_between(t, -3 * sg, 3 * sg, color=AXIS_COLORS[0], alpha=0.12, lw=0, label="predicted 3-sigma")
        ax.plot(t, sg, color=AXIS_COLORS[0], ls="--", lw=1.2, label="predicted 1-sigma")
        ax.plot(t, -sg, color=AXIS_COLORS[0], ls="--", lw=1.2)
        ax.plot(t, err, color=INK, lw=1.4, label="actual error")
        ax.set_title(title)
        ax.set_xlabel("navigation time (s)")
        ax.legend(loc="upper left")
    axes[2].text(0.02, 0.02, "roll truth is unknown: the change since the first epoch is plotted;\nits sigma also "
                 "contains the initial leveling uncertainty", transform=axes[2].transAxes, fontsize=7, color=INK2)
    fig.suptitle(f"IMUSTATICV1, profile {_label(letter, pid)}: propagated covariance vs actual error", fontsize=10)
    fig.tight_layout()
    _save(fig, out, f"ins_static_uncertainty_{letter}.png", written)


def rotation_recordings(rows, out, written):
    rows = [r for r in rows if r.get("initialized")]
    if not rows:
        return
    letters = sorted({r["profile_letter"] for r in rows}, key="BAC".index)
    tags = sorted({r["tag"] for r in rows})
    fig, ax = plt.subplots(figsize=(max(7.0, 0.55 * len(tags) + 2), 4.2))
    x = np.arange(len(tags))
    width = 0.8 / len(letters)
    for k, letter in enumerate(letters):
        vals = [next((r["vertical_rotation_error_deg"] for r in rows if r["tag"] == t and r["profile_letter"] == letter),
                     np.nan) for t in tags]
        ax.plot(x + (k - (len(letters) - 1) / 2) * width, vals, marker="o", ms=8, ls="none",
                color=PROFILE_COLORS[letter], mec="white", mew=2, label=f"profile {letter}")
    ax.axhline(0, color=INK2, lw=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{t}\n({next(r['reference_deg'] for r in rows if r['tag'] == t):+.0f})" for t in tags],
                       rotation=60, ha="right", fontsize=7)
    ax.set_ylabel("INS vertical rotation - hand reference (deg)")
    ax.set_title("Rotation recordings (initialized ones): accumulated rotation about the navigation z axis")
    ax.legend(loc="best")
    fig.tight_layout()
    _save(fig, out, "ins_rotation_recordings.png", written)


def synthetic(results, out, written):
    rows = []
    for r in results:
        m = r.metrics
        e = m.get("max_errors_100hz") or m.get("max_errors") or m.get("midpoint_100hz")
        if e:
            rows.append((f"{r.number:02d} {r.name}", e["position_m"], e["attitude_deg"]))
    if not rows:
        return
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 0.32 * len(rows) + 1.6), sharey=True)
    y = np.arange(len(rows))
    floor = 1e-14
    for ax, k, title, c in ((axes[0], 1, "max position error (m)", AXIS_COLORS[0]),
                            (axes[1], 2, "max attitude error (deg)", AXIS_COLORS[1])):
        vals = np.array([max(r[k], floor) for r in rows])
        ax.hlines(y, floor, vals, color=GRID, lw=2)
        ax.plot(vals, y, "o", ms=8, color=c, mec="white", mew=2)
        ax.set_xscale("log")
        ax.set_title(title)
        ax.set_xlim(floor / 3, max(vals.max() * 5, 1e-6))
    axes[0].set_yticks(y)
    axes[0].set_yticklabels([r[0] for r in rows], fontsize=8)
    axes[0].invert_yaxis()
    fig.suptitle("Synthetic scenarios at 100 Hz with a full truth comparison: numerical error of the mechanization "
                 "(simulation, not hardware; 13 coning = midpoint scheme)", fontsize=10)
    fig.tight_layout()
    _save(fig, out, "ins_synthetic_errors.png", written)
