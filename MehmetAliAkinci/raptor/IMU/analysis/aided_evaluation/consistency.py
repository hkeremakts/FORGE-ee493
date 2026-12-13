"""Monte Carlo consistency (NEES/NIS), uncertainty-versus-error, update-rate ablation and covariance behaviour of the
unobservable states, all on synthetic data with known truth (stage S2).

Monte Carlo: N runs of the square-with-stops trajectory (scenario 09a: translations, 90 deg turns, stops). Per run
(deterministic seed = monte_carlo_base + run): residual gyro bias ~ N(0, sigma_bg0^2) from the first navigation
epoch, accelerometer bias ~ N(0, sigma_ba0^2) on every sample (the leveling absorbs its horizontal part, as P0
models), bias random walks at the provisional K, white noise at the noise-model densities. That is the filter's own
noise model, so a consistent filter gives mean NEES = state dimension and mean NIS = measurement dimension within the
chi-square bounds of the run count. Two detector variants: the oracle (filter consistency alone) and the runtime
detector (adds false and missed stops).

ZUPT pseudo-measurement noise: the synthetic truth has EXACTLY zero velocity at a stop, while R (sigma 0.01 m/s,
inflated for correlation) models residual real motion. ZUPT NIS and the velocity NEES are therefore expected below
their dimensions here: R is conservative by design, and the test reports by how much.
"""
import math

import numpy as np

from algorithms.zupt_zaru_ins import load_config
from analysis import synthetic_motion as sm
from analysis.aided_evaluation import scenarios as S
from analysis.aided_evaluation.metrics import DEG, TruthComparison, chi2_mean_bounds
from analysis.aided_evaluation.oracle import OracleDetector
from analysis.aided_evaluation.synthetic_eval import gyro_residual_offset, labels_at, navigate

MC_SEED_BASE = 2026121400
BLOCKS = {"position": slice(0, 3), "velocity": slice(3, 6), "attitude": slice(6, 9), "gyro_bias": slice(9, 12),
          "accel_bias": slice(12, 15), "full": slice(0, 15)}
SNAPSHOT_EVERY = 10          # samples between covariance snapshots (0.1 s)


def _p0_sigmas():
    cfg = load_config()
    _, _, nm = S._noise_sigmas()
    return cfg, nm


def mc_scenario(run_index, seed_base=MC_SEED_BASE):
    """One Monte Carlo realization (Scenario) with errors drawn from the filter's own model."""
    cfg, nm = _p0_sigmas()
    rng = np.random.default_rng(seed_base + run_index)
    # P0 of a validated profile (navigator._make_covariance): the noise model's provisional initial sigmas
    sbg = np.asarray(nm.recommended_value("gyro_initial_bias_sigma_rad_s"), dtype=float)
    sba = np.asarray(nm.recommended_value("accel_initial_bias_sigma_m_s2"), dtype=float)
    bg = tuple(float(x) for x in rng.normal(0.0, sbg))
    ba = tuple(float(x) for x in rng.normal(0.0, sba))
    traj, _ = S._square_with_stops()

    def mutate(run):
        sm.add_bias_random_walk(run, nm.recommended_value("gyro_bias_random_walk_K_rad_s_per_sqrt_s"),
                                nm.recommended_value("accel_bias_random_walk_K_m_s2_per_sqrt_s"),
                                seed=seed_base + 1000 + run_index)
    run = sm.sample(traj, prefix_s=S.PREFIX_S)
    labels = sm.stationary_labels(run)
    S._errors(run, seed_base + 2000 + run_index, gyro=bg, accel=ba)
    mutate(run)
    return S.Scenario(f"mc{run_index:02d}", "monte_carlo_square_with_stops", "monte_carlo",
                      "Square with stops; errors drawn from the filter's P0 and Q.", "consistent NEES/NIS",
                      run, labels), {"gyro_bias_rad_s": bg, "accel_bias_m_s2": ba}


def _run_with_snapshots(sc, cfg, oracle, pipeline_cls=None):
    snaps = {}

    def keep(o, pipe):
        nav = pipe.navigator
        if nav.covariance is not None and nav.covariance.P is not None and o.step in ("propagated", "initial"):
            k = int(round(o.t_sensor_ns / sc.run.period_ns))
            if k % SNAPSHOT_EVERY == 0:
                snaps[k] = nav.covariance.P.copy()
    det = OracleDetector({sc.run.t_ns[k]: lab for k, lab in enumerate(sc.labels)}) if oracle else None
    outs, pipe, updates = navigate(sc.run, cfg, detector=det, keep=keep, pipeline_cls=pipeline_cls)
    cmp = TruthComparison(sc.run, outs, gyro_residual_offset(pipe))
    # from 1 s on: P0 is singular by construction (position and yaw define the reference frame)
    rows = [i for i, k in enumerate(cmp.k) if k in snaps and cmp.t[i] >= 1.0]
    P = np.array([snaps[cmp.k[i]] for i in rows])
    dx = cmp.dx[rows]
    return cmp.t[rows], dx, P, updates, pipe, _run_diagnostics(sc, outs, updates, dx, P)


def _run_diagnostics(sc, outs, updates, dx, P):
    """Per-run evidence for the Monte Carlo summary: how well the detector found the stops, what the ZUPTs did, and
    the final error against the filter's own sigma."""
    lab = labels_at(sc, [o.t_sensor_ns for o in outs])
    pred = np.array([o.det_state == "stationary" for o in outs], dtype=bool)
    dt = sc.run.period_ns / 1e9
    z = [u for u in updates if u.name == "zupt"]
    sig_h = math.sqrt(P[-1, 0, 0] + P[-1, 1, 1])
    err_h = math.hypot(dx[-1, 0], dx[-1, 1])
    return {"stops_detected_fraction": float(pred[lab].mean()) if lab.any() else None,
            "false_stationary_s": float((pred & ~lab).sum() * dt),
            "zupt_accepted": int(sum(bool(u.accepted) for u in z)),
            "zupt_gated": int(sum(u.reason == "gate" for u in z)),
            "zupt_recovered": int(sum(u.reason == "recovered" for u in z)),
            "final_horizontal_error_m": float(err_h), "final_sigma_horizontal_m": float(sig_h),
            "final_error_over_sigma": float(err_h / sig_h) if sig_h > 0 else None}


def monte_carlo(runs=25, cfg=None, progress=print, pipeline_cls=None, variants=(("oracle_detector", True),
                                                                                ("runtime_detector", False))):
    """pipeline_cls / variants: reused by stage S3 (NHC pipelines); the defaults are the S2 study."""
    cfg = cfg or load_config(mode="combined")
    out = {}
    series = {}
    for variant, oracle in variants:
        nees = {b: [] for b in BLOCKS}
        nis = {"zupt": [], "zaru": [], "nhc": []}
        nis_dof = {"zupt": 3, "zaru": 3}
        err2, var = [], []
        t_ref = None
        drawn, per_run = [], []
        for r in range(runs):
            sc, truth = mc_scenario(r)
            drawn.append(truth)
            t, dx, P, updates, pipe, diag = _run_with_snapshots(sc, cfg, oracle, pipeline_cls)
            ba = truth["accel_bias_m_s2"]
            diag.update({"run": r, "seed": MC_SEED_BASE + r,
                         "drawn_accel_bias_norm_m_s2": float(math.sqrt(sum(x * x for x in ba))),
                         "drawn_accel_bias_vertical_m_s2": float(ba[2])})
            per_run.append(diag)
            if t_ref is None:
                t_ref = t
            n = min(len(t_ref), len(t))
            for b, sl in BLOCKS.items():
                d = dx[:n, sl]
                Pi = np.linalg.inv(P[:n, sl, sl])
                nees[b].append(np.einsum("ni,nij,nj->n", d, Pi, d))
            err2.append(dx[:n] ** 2)
            var.append(np.diagonal(P[:n], axis1=1, axis2=2))
            for u in updates:
                if u.name in nis and u.nis is not None and math.isfinite(u.nis):
                    nis[u.name].append(u.nis)
                    nis_dof.setdefault(u.name, u.dim)
            if progress:
                progress(f"  MC {variant} run {r + 1}/{runs}")
        n = min(len(x) for x in nees["full"])
        res = {"runs": runs, "epochs_per_run": int(n), "blocks": {}}
        ser = {"t": t_ref[:n]}
        for b, sl in BLOCKS.items():
            A = np.array([x[:n] for x in nees[b]])
            mean_t = A.mean(axis=0)
            dof = sl.stop - sl.start
            lo, hi = chi2_mean_bounds(dof, runs)
            res["blocks"][b] = {"dof": dof, "anees": float(mean_t.mean()), "anees_over_dof": float(mean_t.mean() / dof),
                                "bounds_99": [lo, hi],
                                "fraction_of_epochs_inside": float(np.mean((mean_t >= lo) & (mean_t <= hi))),
                                "fraction_above": float(np.mean(mean_t > hi)),
                                "fraction_below": float(np.mean(mean_t < lo))}
            ser[f"nees_{b}"] = mean_t
        E = np.array([e[:n] for e in err2])
        V = np.array([v[:n] for v in var])
        rms = np.sqrt(E.mean(axis=0))
        sig = np.sqrt(V.mean(axis=0))
        names = ["px", "py", "pz", "vx", "vy", "vz", "roll", "pitch", "yaw", "bgx", "bgy", "bgz", "bax", "bay", "baz"]
        scale = [1.0] * 6 + [DEG] * 6 + [1.0] * 3
        res["final_rms_error_vs_sigma"] = {nm: {"rms_error": float(rms[-1, i] * scale[i]),
                                                "mean_sigma": float(sig[-1, i] * scale[i]),
                                                "ratio": float(rms[-1, i] / sig[-1, i]) if sig[-1, i] > 0 else None}
                                           for i, nm in enumerate(names)}
        res["units"] = "m, m/s, deg, deg/s, m/s^2"
        for kind, vals in nis.items():
            if vals:
                dof = nis_dof[kind]
                lo, hi = chi2_mean_bounds(dof, len(vals))
                med, q99 = {1: (0.455, 6.635), 2: (1.386, 9.210), 3: (2.366, 11.345)}[dof]
                res[f"{kind}_nis"] = {"updates": len(vals), "mean": float(np.mean(vals)),
                                      "median": float(np.median(vals)), "median_expected_if_consistent": med,
                                      "dof": dof, "bounds_99_of_mean": [lo, hi], "fraction_above_chi2_99": float(
                                          np.mean(np.array(vals) > q99))}
        ser["rms"] = rms
        ser["sigma"] = sig
        res["drawn_errors_first_runs"] = drawn[:3]
        res["per_run"] = per_run
        missed = [d for d in per_run if (d["stops_detected_fraction"] or 0.0) < 0.5]
        res["runs_with_most_stops_missed"] = {
            "definition": "fewer than half of the truly stationary samples detected",
            "count": len(missed), "runs": [d["run"] for d in missed],
            "max_final_error_over_sigma_others": max((d["final_error_over_sigma"] for d in per_run
                                                      if d not in missed), default=None)}
        out[variant] = res
        series[variant] = ser
    return {"design": __doc__.split("\n\n")[1].replace("\n", " "), "seed_base": MC_SEED_BASE,
            "variants": out}, series


def rate_ablation(progress=print):
    """ZUPT interval 0.01 / 0.1 / 1.0 s with and without the correlation inflation of R, and ZARU window 0.01 vs
    1.0 s, with the ORACLE detector (filter behaviour only) on stop-and-go (exactly zero motion at the stops) and
    on mild vibration (correlated residual motion at the stops)."""
    from dataclasses import replace
    base = load_config(mode="combined")
    scs = {sc.number: sc for sc in S.build_all({"05", "11a"})}
    variants = []
    for interval in (0.01, 0.1, 1.0):
        for corr in (0.1, 0.0):
            variants.append((f"zupt_{interval}s_{'inflated' if corr else 'not_inflated'}",
                             base.with_overrides(zupt=replace(base.zupt, update_interval_s=interval,
                                                              correlation_time_s=corr))))
    for win in (0.01, 1.0):
        variants.append((f"zaru_window_{win}s", base.with_overrides(zaru=replace(base.zaru, window_s=win))))
    out = {}
    for num, sc in scs.items():
        out[sc.name] = {}
        for name, cfg in variants:
            if num == "11a" and name.startswith("zaru"):
                continue
            t, dx, P, updates, pipe, _ = _run_with_snapshots(sc, cfg, oracle=True)
            vn = np.einsum("ni,nij,nj->n", dx[:, 3:6], np.linalg.inv(P[:, 3:6, 3:6]), dx[:, 3:6])
            zn = [u.nis for u in updates if u.name == "zupt" and u.nis is not None and math.isfinite(u.nis)]
            horiz = np.hypot(dx[:, 0], dx[:, 1])
            out[sc.name][name] = {
                "final_horizontal_error_m": float(horiz[-1]), "max_horizontal_error_m": float(horiz.max()),
                "velocity_rms_m_s": float(np.sqrt(np.mean(np.sum(dx[:, 3:6] ** 2, axis=1)))),
                "mean_velocity_nees": float(vn.mean()), "zupt_updates": len(zn),
                "mean_zupt_nis": float(np.mean(zn)) if zn else None,
                "final_sigma_v_m_s": float(np.sqrt(np.trace(P[-1, 3:6, 3:6]) / 3)),
                "final_yaw_error_deg": float(dx[-1, 8] * DEG),
                "final_sigma_yaw_deg": float(math.sqrt(P[-1, 8, 8]) * DEG)}
            if progress:
                progress(f"  rate ablation {sc.name} {name}")
    return {"design": rate_ablation.__doc__.replace("\n", " "), "results": out}


def unobservable_sigma(duration_s=120.0, progress=print):
    """Covariance of the unobservable states during a long rest in every mode (oracle-free: runtime detector):
    position and yaw sigma must keep growing (no artificial collapse); without ZARU the z gyro-bias sigma must not
    shrink below its initial value by updates."""
    sc = S.build_all({"01"})[0]
    out = {}
    for mode in ("zupt", "zaru", "combined"):
        cfg = load_config(mode=mode)
        t, dx, P, _, _, _ = _run_with_snapshots(sc, cfg, oracle=False)
        sp = np.sqrt(P[:, 0, 0] + P[:, 1, 1])
        sy = np.sqrt(P[:, 8, 8]) * DEG
        sbz = np.sqrt(P[:, 11, 11]) * DEG
        idx = [int(np.searchsorted(t, x)) for x in (10.0, 60.0, 120.0, 300.0) if x <= t[-1]]
        out[mode] = {"times_s": [float(t[i]) for i in idx],
                     "sigma_horizontal_position_m": [float(sp[i]) for i in idx],
                     "sigma_yaw_deg": [float(sy[i]) for i in idx],
                     "sigma_gyro_bias_z_deg_s": [float(sbz[i]) for i in idx],
                     "horizontal_position_sigma_nondecreasing_1s": bool(np.all(np.diff(sp[::10]) >= -1e-12)),
                     "yaw_sigma_final_over_initial": float(sy[-1] / max(sy[0], 1e-300)),
                     "actual_final_horizontal_error_m": float(math.hypot(dx[-1, 0], dx[-1, 1])),
                     "actual_final_yaw_error_deg": float(dx[-1, 8] * DEG)}
        if progress:
            progress(f"  unobservable sigma {mode}")
    return out
