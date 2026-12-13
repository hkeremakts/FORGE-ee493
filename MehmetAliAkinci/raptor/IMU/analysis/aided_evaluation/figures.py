"""Figures of the S2 (ZUPT/ZARU) evaluation (matplotlib, Agg). Small PNGs; one y-axis per panel.

Colours: the validated reference palette (analysis.navigation_evaluation.figures), assigned to the ENTITY in a fixed
order and never by rank: combined = blue, baseline = orange, ZUPT only = aqua, ZARU only = yellow, oracle detector =
magenta, ablations = violet. Oracle and ablation runs are also dashed (secondary encoding: they are not runtime
results). Every number behind a figure is in summary.json and the CSV tables (table view); large errors are plotted
on logarithmic axes, never clipped.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FormatStrFormatter, LogLocator, NullFormatter  # noqa: E402
import numpy as np  # noqa: E402

from analysis.navigation_evaluation.figures import GRID, INK, INK2, NEUTRAL, style  # noqa: E402

DEG = 180.0 / np.pi
COLORS = {"combined": "#257de0", "baseline": "#f47230", "zupt": "#00b894", "zaru": "#f2a600",
          "oracle_combined": "#ee7fac", "hard_reset_ablation": "#6a4ce2", "combined_no_recovery_ablation": "#6a4ce2",
          "combined_no_gate_ablation": "#6a4ce2"}
LABELS = {"combined": "ZUPT + ZARU", "baseline": "baseline (S1, no update)", "zupt": "ZUPT only",
          "zaru": "ZARU only", "oracle_combined": "ZUPT + ZARU, ORACLE detector (offline bound)",
          "hard_reset_ablation": "hard velocity reset (ABLATION)",
          "combined_no_recovery_ablation": "no divergence recovery (ABLATION)",
          "combined_no_gate_ablation": "no innovation gate (ABLATION)"}
AXIS_COLORS = ("#257de0", "#f47230", "#00b894")
DPI = 110
STEP = 10


LINESTYLES = {"oracle_combined": "--", "hard_reset_ablation": "--", "combined_no_recovery_ablation": ":",
              "combined_no_gate_ablation": "-."}


def _ls(name):
    """Oracle and ablation runs are dashed / dotted (secondary encoding; the three ablations share violet and differ
    by dash pattern)."""
    return LINESTYLES.get(name, "-")


def _log_ticks(axis):
    """Readable log axis: labels at 1, 2, 5 x 10^k as plain numbers, no minor labels."""
    axis.set_major_locator(LogLocator(base=10.0, subs=(1.0, 2.0, 5.0)))
    axis.set_major_formatter(FormatStrFormatter("%g"))
    axis.set_minor_formatter(NullFormatter())


def _legend_outside(ax, **kw):
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0.0, **kw)


def _save(fig, out, name, written):
    fig.savefig(Path(out) / name, dpi=DPI, bbox_inches="tight")
    plt.close(fig)
    written.append(name)


def _nan(x):
    """None -> NaN (not plotted); a genuine 0 stays 0."""
    return np.nan if x is None else x


def _pos(x, floor=1e-4):
    return np.maximum(np.abs(x), floor)


# --- IMUSTATICV1 -----------------------------------------------------------------------------------------------------

def static_drift(series, out, written):
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8))
    for name, s in series.items():
        if name == "combined_no_recovery_ablation":
            continue
        kw = dict(color=COLORS[name], ls=_ls(name), label=LABELS[name], lw=1.4)
        axes[0].plot(s.t[::STEP], _pos(np.hypot(s.p[::STEP, 0], s.p[::STEP, 1])), **kw)
        axes[1].plot(s.t[::STEP], _pos(s.p[::STEP, 2]), **kw)
    for ax, t in zip(axes, ("horizontal position error (m)", "|vertical position error| (m)")):
        ax.set_yscale("log")
        ax.set_xlabel("time since navigation start (s)")
        ax.set_ylabel(t)
    axes[0].set_title("IMUSTATICV1 (at rest; truth p = 0): horizontal drift")
    axes[1].set_title("vertical drift (ZUPT only lies under ZUPT + ZARU)")
    _legend_outside(axes[1], fontsize=8)
    _save(fig, out, "static_drift_modes.png", written)


def static_velocity_attitude(series, out, written):
    fig, axes = plt.subplots(1, 3, figsize=(14, 3.6))
    for name, s in series.items():
        if name == "combined_no_recovery_ablation":
            continue
        kw = dict(color=COLORS[name], ls=_ls(name), label=LABELS[name], lw=1.3)
        axes[0].plot(s.t[::STEP], _pos(np.linalg.norm(s.v[::STEP], axis=1), 1e-5), **kw)
        axes[1].plot(s.t[::STEP], (s.yaw_u[::STEP] - s.yaw_u[0]) * DEG, **kw)
        tilt = np.hypot(s.euler[::STEP, 0] - s.euler[0, 0], s.euler[::STEP, 1] - s.euler[0, 1]) * DEG
        axes[2].plot(s.t[::STEP], tilt, **kw)
    axes[0].set_yscale("log")
    axes[0].set_ylabel("speed error (m/s)")
    axes[1].set_ylabel("yaw change (deg)")
    axes[2].set_ylabel("roll/pitch change (deg)")
    for ax, t in zip(axes, ("velocity", "yaw relative to start (unobservable)", "tilt change")):
        ax.set_title(t)
        ax.set_xlabel("time (s)")
    axes[0].legend(loc="upper left", fontsize=7)
    _save(fig, out, "static_velocity_attitude_modes.png", written)


def static_biases(s, out, written):
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.6))
    for i, ax_name in enumerate("xyz"):
        c = AXIS_COLORS[i]
        axes[0].plot(s.t[::STEP], s.bg_ins[::STEP, i] * DEG, color=c, label=f"{ax_name}")
        axes[1].plot(s.t[::STEP], s.ba_ins[::STEP, i], color=c, label=f"{ax_name}")
        if s.has_sigma:
            axes[0].plot(s.t[::STEP], s.bg_ins[::STEP, i] * DEG + 3 * s.sigma[::STEP, 9 + i], color=c, ls=":", lw=0.9)
            axes[0].plot(s.t[::STEP], s.bg_ins[::STEP, i] * DEG - 3 * s.sigma[::STEP, 9 + i], color=c, ls=":", lw=0.9)
            axes[1].plot(s.t[::STEP], s.ba_ins[::STEP, i] + 3 * s.sigma[::STEP, 12 + i], color=c, ls=":", lw=0.9)
            axes[1].plot(s.t[::STEP], s.ba_ins[::STEP, i] - 3 * s.sigma[::STEP, 12 + i], color=c, ls=":", lw=0.9)
    axes[0].set_title("residual gyro bias estimate, ZUPT + ZARU (dotted: +-3 sigma)")
    axes[0].set_ylabel("deg/s")
    axes[1].set_title("accelerometer bias estimate (x, y: only the tilt combination is observable)")
    axes[1].set_ylabel("m/s^2")
    for ax in axes:
        ax.set_xlabel("time (s)")
        ax.legend(loc="upper right", title="body axis")
    _save(fig, out, "static_bias_estimates.png", written)


def static_detector(s, thresholds, out, written):
    names = ("gyro_rms", "gyro_axis_std", "accel_norm_dev", "accel_axis_std", "motion_energy")
    fig, axes = plt.subplots(2, 1, figsize=(11, 6.2), sharex=True)
    cols = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac")
    for i, (n, c) in enumerate(zip(names, cols)):
        thr = thresholds[n]
        axes[0].plot(s.t[::STEP], _pos(s.det_stats[::STEP, i] / thr, 1e-3), color=c, lw=1.0, label=n)
    axes[0].axhline(1.0, color=INK, lw=1.0, ls="--", label="entry threshold")
    axes[0].set_yscale("log")
    axes[0].set_ylabel("statistic / entry threshold")
    axes[0].set_title("IMUSTATICV1: detector statistics (combined mode); state "
                      f"stationary {100 * s.stationary.mean():.2f} % of the time")
    axes[0].legend(loc="upper right", ncol=3, fontsize=7)
    for kind, c in (("zupt", "#257de0"), ("zaru", "#f47230")):
        u = s.update_arrays(kind)
        if u is not None:
            axes[1].plot(u["t"], _pos(u["nis"], 1e-4), ".", ms=3, color=c, label=f"{kind.upper()} NIS")
    axes[1].axhline(21.108, color=INK, ls="--", lw=1.0, label="gate (chi2 3 dof, 99.99 %)")
    axes[1].axhline(3.0, color=NEUTRAL, ls=":", lw=1.0, label="expected mean if consistent (3)")
    axes[1].set_yscale("log")
    axes[1].set_ylabel("NIS")
    axes[1].set_xlabel("time (s)")
    axes[1].legend(loc="upper right", fontsize=7, ncol=2)
    _save(fig, out, "static_detector_innovations.png", written)


def static_uncertainty(series, out, written):
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.6))
    for name in ("combined", "zupt"):
        s = series.get(name)
        if s is None or not s.has_sigma:
            continue
        c = COLORS[name]
        h = np.hypot(s.p[::STEP, 0], s.p[::STEP, 1])
        sh = np.hypot(s.sigma[::STEP, 0], s.sigma[::STEP, 1])
        axes[0].plot(s.t[::STEP], _pos(h, 1e-5), color=c, label=f"{LABELS[name]}: |error|")
        axes[0].plot(s.t[::STEP], 3 * sh, color=c, ls=":", label=f"{LABELS[name]}: 3 sigma")
        axes[1].plot(s.t[::STEP], np.abs(s.yaw_u[::STEP] - s.yaw_u[0]) * DEG, color=c, label=f"{LABELS[name]}: |yaw|")
        axes[1].plot(s.t[::STEP], 3 * s.sigma[::STEP, 8], color=c, ls=":", label=f"{LABELS[name]}: 3 sigma")
    axes[0].set_yscale("log")
    axes[0].set_ylabel("horizontal position (m)")
    axes[0].set_title("position: unobservable, sigma keeps growing")
    axes[1].set_ylabel("yaw (deg)")
    axes[1].set_title("yaw: unobservable; ZARU bounds its DRIFT, not its value")
    for ax in axes:
        ax.set_xlabel("time (s)")
        ax.legend(fontsize=7)
    _save(fig, out, "static_uncertainty_vs_error.png", written)


# --- synthetic ------------------------------------------------------------------------------------------------------

def synthetic_detector(syn, out, written):
    rows = [(r["number"], r["name"], r["detector"]["combined"]) for r in syn]
    y = np.arange(len(rows))
    fig, axes = plt.subplots(1, 3, figsize=(14, 0.32 * len(rows) + 1.6), sharey=True)
    for ax, key, title in ((axes[0], "precision", "precision (stationary)"), (axes[1], "recall", "recall")):
        vals = [d.get(key) if d.get(key) is not None else np.nan for _, _, d in rows]
        ax.barh(y, vals, color="#257de0", height=0.6)
        ax.set_xlim(0, 1.05)
        ax.set_title(title)
    axes[2].barh(y, [max(d["false_stationary_duration_s"], 1e-2) for _, _, d in rows], color="#f47230", height=0.6)
    axes[2].set_xscale("log")
    axes[2].set_title("false stationary time (s)")
    axes[0].set_yticks(y)
    axes[0].set_yticklabels([f"{n} {nm}" for n, nm, _ in rows], fontsize=7)
    axes[0].invert_yaxis()
    fig.suptitle("Synthetic scenarios: runtime detector (combined tests) against the ground-truth labels", fontsize=10)
    _save(fig, out, "synthetic_detector.png", written)


def synthetic_navigation(syn, out, written):
    modes = ("baseline", "zupt", "zaru", "combined", "oracle_combined")
    y = np.arange(len(syn))
    fig, ax = plt.subplots(figsize=(9, 0.32 * len(syn) + 1.6))
    for j, m in enumerate(modes):
        vals = [r["navigation"].get(m, {}).get("final_horizontal_error_m", np.nan) for r in syn]
        ax.plot(_pos(np.array(vals, dtype=float), 1e-4), y + (j - 2) * 0.12, "o", ms=5, color=COLORS[m],
                label=LABELS[m], mfc=COLORS[m] if "oracle" not in m else "white")
    ax.set_xscale("log")
    ax.set_yticks(y)
    ax.set_yticklabels([f"{r['number']} {r['name']}" for r in syn], fontsize=7)
    ax.invert_yaxis()
    ax.set_xlabel("final horizontal position error (m, log)")
    ax.set_title("Synthetic scenarios: navigation error at the end, per mode")
    ax.legend(loc="lower right", fontsize=7)
    _save(fig, out, "synthetic_navigation.png", written)


def synthetic_timeline(keep, number, out, written):
    k = keep.get(number)
    if not k:
        return
    sc, series = k["scenario"], k["series"]
    fig, axes = plt.subplots(2, 1, figsize=(11, 5.6), sharex=True)
    outs = series["combined"][1]
    per = sc.run.period_ns
    t0 = outs[0].t_sensor_ns
    t = np.array([(o.t_sensor_ns - t0) / 1e9 for o in outs])
    lab = np.array([sc.labels[int(round(o.t_sensor_ns / per))] for o in outs])
    det = np.array([o.det_state == "stationary" for o in outs])
    axes[0].fill_between(t, 1.1, 1.9, where=lab, color=NEUTRAL, step="post", label="truth: stationary")
    axes[0].fill_between(t, 0.1, 0.9, where=det, color="#257de0", step="post", label="detector: stationary")
    fp = det & ~lab
    axes[0].fill_between(t, 0.1, 0.9, where=fp, color="#ec4647", step="post", label="false stationary")
    axes[0].set_yticks([0.5, 1.5])
    axes[0].set_yticklabels(["detector", "truth"])
    axes[0].grid(False)
    axes[0].set_title(f"Scenario {sc.number} {sc.name}: {sc.description}", fontsize=8)
    for name, (cmp, _) in series.items():
        if name not in COLORS:
            continue
        axes[1].plot(cmp.t, _pos(np.hypot(cmp.dx[:, 0], cmp.dx[:, 1]), 1e-4), color=COLORS[name], ls=_ls(name),
                     label=LABELS[name], lw=1.2)
    axes[1].set_yscale("log")
    axes[1].set_ylabel("horizontal error (m)")
    axes[1].set_xlabel("time since navigation start (s)")
    _legend_outside(axes[1], fontsize=7)
    _legend_outside(axes[0], fontsize=7)
    _save(fig, out, f"synthetic_timeline_{number}.png", written)


def ambiguity(keep, out, written):
    nums = [n for n in ("17a", "17b", "17c") if n in keep]
    if not nums:
        return
    fig, axes = plt.subplots(2, len(nums), figsize=(4.6 * len(nums), 6.0), sharey="row")
    axes = np.atleast_2d(axes)
    if axes.shape[0] != 2:
        axes = axes.T
    for j, n in enumerate(nums):
        sc, series = keep[n]["scenario"], keep[n]["series"]
        outs = series["combined"][1]
        t0 = outs[0].t_sensor_ns
        t = np.array([(o.t_sensor_ns - t0) / 1e9 for o in outs])
        st = np.array([o.det_stats[0] * DEG if o.det_stats else np.nan for o in outs])
        sa = np.array([o.det_stats[3] if o.det_stats else np.nan for o in outs])
        axes[0, j].plot(t[::5], st[::5], color="#257de0", lw=0.9, label="gyro RMS (deg/s)")
        axes[0, j].plot(t[::5], sa[::5] * 10, color="#f47230", lw=0.9, label="accel axis std x10 (m/s^2)")
        axes[0, j].set_title(f"{n}: {sc.name}", fontsize=9)
        for name in ("baseline", "combined", "oracle_combined"):
            if name in series:
                cmp = series[name][0]
                axes[1, j].plot(cmp.t, _pos(np.hypot(cmp.dx[:, 0], cmp.dx[:, 1]), 1e-4), color=COLORS[name],
                                ls=_ls(name), label=LABELS[name], lw=1.2)
        axes[1, j].set_yscale("log")
        axes[1, j].set_xlabel("time (s)")
    axes[0, 0].set_ylabel("detector statistic")
    axes[0, 0].legend(fontsize=7)
    axes[1, 0].set_ylabel("horizontal error (m)")
    axes[1, 0].legend(fontsize=7)
    fig.suptitle("Ambiguity: rest, 0.5 m/s cruise and 0.02 m/s creep give the same IMU statistics", fontsize=10)
    _save(fig, out, "ambiguity_stationary_vs_constant_velocity.png", written)


# --- consistency, observability, sensitivity, recordings, benchmark ---------------------------------------------------

def consistency(cons, mc_series, out, written):
    mc = cons["monte_carlo"]["variants"]
    blocks = ("velocity", "attitude", "gyro_bias", "accel_bias", "position", "full")
    fig, axes = plt.subplots(2, 3, figsize=(13, 6.2), sharex=True)
    for ax, b in zip(axes.flat, blocks):
        for v, c in (("oracle_detector", "#ee7fac"), ("runtime_detector", "#257de0")):
            ser = mc_series.get(v)
            if ser is None:
                continue
            d = mc[v]["blocks"][b]
            ax.plot(ser["t"], _pos(ser[f"nees_{b}"], 1e-4), color=c, lw=1.0,
                    label=f"{v.replace('_', ' ')} (ANEES/dof {d['anees_over_dof']:.2f})")
        lo, hi = mc["oracle_detector"]["blocks"][b]["bounds_99"]
        dof = mc["oracle_detector"]["blocks"][b]["dof"]
        ax.axhspan(lo, hi, color=GRID, label="99 % bounds of the mean")
        ax.axhline(dof, color=INK, lw=0.8, ls="--")
        ax.set_yscale("log")
        _log_ticks(ax.yaxis)
        ax.set_title(f"{b} NEES (dof {dof}; dashed = dof)")
        ax.legend(fontsize=6)
    for ax in axes[1]:
        ax.set_xlabel("time (s)")
    fig.suptitle(f"Monte Carlo NEES, {mc['oracle_detector']['runs']} runs (mean over runs)", fontsize=10)
    _save(fig, out, "consistency_nees.png", written)
    ser = mc_series.get("oracle_detector")
    if ser is None:
        return
    fig, axes = plt.subplots(1, 4, figsize=(15, 3.4))
    for ax, (i, nm, sc_, unit) in zip(axes, ((0, "x position", 1.0, "m"), (3, "x velocity", 1.0, "m/s"),
                                             (8, "yaw", DEG, "deg"), (11, "z gyro bias", DEG, "deg/s"))):
        ax.plot(ser["t"], ser["rms"][:, i] * sc_, color="#257de0", label="RMS error over runs")
        ax.plot(ser["t"], ser["sigma"][:, i] * sc_, color="#257de0", ls=":", label="mean predicted sigma")
        ax.set_title(nm)
        ax.set_ylabel(unit)
        ax.set_xlabel("time (s)")
    axes[0].legend(fontsize=7)
    fig.suptitle("Uncertainty vs actual error (Monte Carlo, oracle detector)", fontsize=10)
    _save(fig, out, "uncertainty_vs_error_mc.png", written)


def rate_ablation(cons, out, written):
    res = cons["rate_ablation"]["results"]
    scen = list(res)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.0))
    for j, s in enumerate(scen):
        names = list(res[s])
        y = np.arange(len(names))
        c = ("#257de0", "#f47230")[j % 2]
        axes[0].plot([max(res[s][n]["final_horizontal_error_m"], 1e-5) for n in names], y + 0.15 * j, "o", color=c,
                     label=s)
        axes[1].plot([max(res[s][n]["mean_velocity_nees"], 1e-5) for n in names], y + 0.15 * j, "o", color=c, label=s)
        if j == 0:
            for ax in axes:
                ax.set_yticks(y)
                ax.set_yticklabels(names, fontsize=7)
    axes[0].set_xscale("log")
    axes[0].set_xlabel("final horizontal error (m)")
    axes[1].set_xscale("log")
    axes[1].axvline(3.0, color=INK, ls="--", lw=0.8)
    axes[1].set_xlabel("mean velocity NEES (3 if consistent)")
    for ax in axes:
        ax.invert_yaxis()
        ax.legend(fontsize=7)
    fig.suptitle("Update-rate ablation (oracle detector): ZUPT interval, R inflation, ZARU window", fontsize=10)
    _save(fig, out, "update_rate_ablation.png", written)


def observability(obs, out, written):
    fig, ax = plt.subplots(figsize=(8, 3.8))
    cols = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#6a4ce2")
    for (name, d), c in zip(obs["cases"].items(), cols):
        s = np.array(d["singular_values_normalized"])
        ax.semilogy(np.arange(1, len(s) + 1), np.maximum(s, 1e-18), "o-", color=c, ms=4, lw=1.0,
                    label=f"{name} (rank {d['rank']})")
    ax.axhline(1e-9 * 1.0, color=INK, ls="--", lw=0.8, label="rank tolerance (relative)")
    ax.set_xlabel("singular value index")
    ax.set_ylabel("singular value (unit-norm columns)")
    ax.set_title("Observability of the 15 error states under ZUPT/ZARU")
    ax.legend(fontsize=6)
    _save(fig, out, "observability_singular_values.png", written)


def sensitivity(sens, out, written):
    rows = [r for r in sens if r["setting"] == "nominal" or r["setting"].startswith("threshold_")]
    k = [1.0 if r["setting"] == "nominal" else float(r["setting"].split("_x")[1]) for r in rows]
    order = np.argsort(k)
    k = np.array(k)[order]
    rows = [rows[i] for i in order]
    fig, axes = plt.subplots(1, 4, figsize=(16, 3.4))
    fig.subplots_adjust(wspace=0.38)
    axes[0].plot(k, [_nan(r["synthetic_f1"]) for r in rows], "o-", color="#257de0")
    axes[0].set_ylabel("F1 (synthetic subset; 0 = nothing detected)")
    axes[1].plot(k, [max(r["synthetic_false_stationary_s"], 1e-2) for r in rows], "o-", color="#f47230")
    axes[1].set_yscale("log")
    axes[1].set_ylabel("false stationary time (s)")
    axes[2].plot(k, [_nan(r["real_rest_mean_stationary_fraction"]) for r in rows], "o-", color="#00b894",
                 label="mean")
    axes[2].plot(k, [_nan(r["real_rest_min_stationary_fraction"]) for r in rows], "s--", color="#00b894",
                 label="worst recording")
    axes[2].set_ylabel("stationary fraction, real rest recordings")
    axes[2].legend(fontsize=7)
    for num, c in (("05", "#257de0"), ("16", "#f47230"), ("17b", "#00b894"), ("11a", "#f2a600")):
        axes[3].plot(k, [max(r.get(f"nav_{num}_final_horizontal_error_m", np.nan), 1e-4) for r in rows], "o-",
                     color=c, label=f"scenario {num}")
    axes[3].set_yscale("log")
    axes[3].set_ylabel("final horizontal error (m), combined")
    axes[3].legend(fontsize=7)
    for ax in axes:
        ax.set_xscale("log")
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.set_xticks([0.5, 0.75, 1, 1.5, 2, 3])
        ax.set_xticklabels(["0.5", "0.75", "1", "1.5", "2", "3"])
        ax.axvline(1.0, color=NEUTRAL, lw=0.8, ls=":")
        ax.set_xlabel("threshold scale (1 = derived)")
    fig.suptitle("Detector threshold sensitivity (one at a time)", fontsize=10)
    _save(fig, out, "threshold_sensitivity.png", written)


def rotations(rot, out, written):
    tags = sorted({r["tag"] for r in rot if r.get("vertical_rotation_deg") is not None})
    if not tags:
        return
    y = np.arange(len(tags))
    fig, axes = plt.subplots(1, 2, figsize=(12, 0.3 * len(tags) + 1.8), sharey=True)
    for j, mode in enumerate(("baseline", "combined")):
        d = {r["tag"]: r for r in rot if r.get("mode") == mode and r.get("vertical_rotation_deg") is not None}
        axes[0].plot([max(d[t]["final_horizontal_m"], 1e-4) if t in d else np.nan for t in tags], y + 0.15 * j, "o",
                     color=COLORS[mode], label=LABELS[mode])
        axes[1].plot([abs(d[t]["vertical_rotation_error_deg"]) if t in d else np.nan for t in tags], y + 0.15 * j,
                     "o", color=COLORS[mode], label=LABELS[mode])
    axes[0].set_xscale("log")
    axes[0].set_xlabel("final horizontal position (m); hand-held, no position truth")
    axes[1].set_xlabel("|vertical rotation error| at motion end (deg)")
    axes[0].set_yticks(y)
    axes[0].set_yticklabels(tags, fontsize=7)
    axes[0].invert_yaxis()
    axes[0].legend(fontsize=7)
    fig.suptitle("Rotation recordings that pass the startup window: baseline vs ZUPT + ZARU", fontsize=10)
    _save(fig, out, "rotation_recordings.png", written)


def benchmark(bench, out, written):
    if not bench:
        return
    items = [(f"component: {k}", v) for k, v in bench["components"].items() if v] + \
            [(f"pipeline: {k}", v["timing"]["navigation_samples"]) for k, v in bench["pipelines"].items()
             if v["timing"]["navigation_samples"]]
    y = np.arange(len(items))
    fig, ax = plt.subplots(figsize=(9, 0.35 * len(items) + 1.5))
    ax.plot([v["mean_us"] for _, v in items], y, "o", color="#257de0", label="mean")
    ax.plot([v["p99_us"] for _, v in items], y, "s", color="#f47230", label="p99")
    ax.plot([v["max_us"] for _, v in items], y, "^", color="#00b894", label="max")
    ax.axvline(10_000, color=INK, ls="--", lw=0.8, label="10 ms target")
    ax.set_xscale("log")
    ax.set_yticks(y)
    ax.set_yticklabels([n for n, _ in items], fontsize=7)
    ax.invert_yaxis()
    ax.set_xlabel("time per call (us, this PC; NOT a Raspberry Pi measurement)")
    ax.legend(fontsize=7)
    _save(fig, out, "benchmark_pc.png", written)


def make_all(out, written, static_data=None, static=None, syn=None, syn_keep=None, cons=None, mc_series=None,
             rot=None, sens=None, bench=None, obs=None, thr=None, config=None):
    style()
    if static_data:
        _, series = static_data
        static_drift(series, out, written)
        static_velocity_attitude(series, out, written)
        if "combined" in series:
            static_biases(series["combined"], out, written)
            static_detector(series["combined"], config.detector.entry, out, written)
        static_uncertainty(series, out, written)
    if syn:
        synthetic_detector(syn, out, written)
        synthetic_navigation(syn, out, written)
    if syn_keep:
        for n in ("05", "16", "09a"):
            synthetic_timeline(syn_keep, n, out, written)
        ambiguity(syn_keep, out, written)
    if cons:
        consistency(cons, mc_series or {}, out, written)
        rate_ablation(cons, out, written)
    if obs:
        observability(obs, out, written)
    if sens:
        sensitivity(sens, out, written)
    if rot:
        rotations(rot, out, written)
    if bench:
        benchmark(bench, out, written)
