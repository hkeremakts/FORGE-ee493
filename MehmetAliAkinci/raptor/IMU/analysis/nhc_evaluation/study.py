"""Complete stage S3 evaluation (NHC-aided error-state INS); writes results/nhc_ins/ (PC only: numpy, matplotlib).

    python -m algorithms.nhc_ins evaluate [--parts P,...] [--mc-runs N] [--skip-benchmark] [--include-long] [--quick]

Parts (evidence class in brackets; ground truth is EVALUATION ONLY, it never reaches an estimator):
  nees_diagnosis  cause of the S3.1 early velocity-NEES spike: bias step after alignment vs bias present during the
                  alignment (the P0 model) [simulation]
  tuning          NHC sigmas / correlation time, then validity thresholds, on the DEVELOPMENT seeds of the vehicle
                  scenarios (DEV_SEED_BASE) [simulation, development]
  detector        S3.2 detector refinements (startup norm reference, bounded f_ref adaptation): decided on development
                  seeds of the S2 scenarios + a thermal-drift rest, reported on the S2 evaluation seeds [simulation]
  recovery        S2 covariance-inflation recovery and the constant-velocity ambiguity (S2 scenarios 16, 17a-c) with
                  and without NHC [simulation]
  scenarios       vehicle scenarios (compliant + constraint violations), EVALUATION seeds, every mode and ablation
                  [simulation]
  monte_carlo     NEES/NIS on the S2 Monte Carlo seeds (25 runs), NHC modes; S2 numbers read from
                  results/zupt_zaru_ins/summary.json (same seeds; NHC-off output is bit-identical) [simulation]
  observability   numerical rank / per-state unobservability with NHC rows [theory, numerical]
  real_data       IMUSTATICV1 (regression) and the evaluation hand-rotation recordings, NHC vs S2; S2 numerical
                  preservation against the stored S2 summary; raw-input checksums before/after [measured recordings]
  benchmark       PC per-sample time against the 100 Hz budget [PC only, not the Pi]
  long            5 h ALLAN replay (optional, --include-long) [measured, noise-model source: not independent]
"""
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import time

import numpy as np

from algorithms.baseline_ins.covariance import BG_, ErrorStateCovariance, V_
from algorithms.nhc_ins import NhcNavigationPipeline, load_config
from algorithms.nhc_ins.config import DEFAULT_CONFIG
from algorithms.nhc_ins.measurement import jacobian as nhc_jacobian
from algorithms.zupt_zaru_ins.config import load_config as load_aided_config
from algorithms.zupt_zaru_ins.eskf import selection
from analysis.aided_evaluation import scenarios as S2
from analysis.aided_evaluation.metrics import DEG, TruthComparison, chi2_mean_bounds, detector_metrics, quat_matrix
from analysis.aided_evaluation.study import Study as S2Study, _jsonable
from analysis.aided_evaluation.synthetic_eval import gyro_residual_offset, labels_at, navigate
from analysis.navigation_evaluation.metrics import stationary_metrics
from analysis import synthetic_motion as sm
from analysis.nhc_evaluation import scenarios as NS

IMU_ROOT = Path(__file__).resolve().parents[2]
OUT = IMU_ROOT / "results" / "nhc_ins"
S2_SUMMARY = IMU_ROOT / "results" / "zupt_zaru_ins" / "summary.json"
FORMAT = "raptor-imu-s3-evaluation/1"
PARTS = ("nees_diagnosis", "tuning", "detector", "recovery", "scenarios", "monte_carlo", "observability", "real_data",
         "benchmark", "long")
INTEGRATED = ("initial", "propagated", "propagated_gap")
CHANGE_TOLERANCE = 0.05     # a grid value replaces the design value only if it improves the criterion by > 5 %
GUARD_GRID = (0.05, 0.1, 0.2, 0.3)
HOLDOFF_GRID = (0.0, 0.3, 1.0)
GUARD_MAX_GRID = (None, 3.0, 5.0, 10.0, 20.0)         # s, guard release after continuous STATIONARY (None: never)
REST_SPEED_LIMIT = 0.05      # m/s, max final speed allowed on the development rotation recordings (IMU at rest)                        # s, validity hysteresis (hold-off after a failed check)                    # m/s, ZUPT speed guard (NHC modes)
SIGMA_GRID = (0.01, 0.02, 0.05, 0.1, 0.2)            # m/s, lateral = vertical
TAU_GRID = (0.1, 0.5)                                # s, correlation time (0.1 = update interval: no inflation)
YAW_GRID = (45.0, 60.0, 90.0, None)                  # deg/s
NORM_GRID = (0.5, 1.0, 2.0, None)                    # m/s^2
REFINED_DETECTOR = {"norm_reference": "startup", "reference_tau_s": 30.0, "reference_max_drift_m_s2": 0.022}
DETECTOR_VARIANTS = {"s2": {}, "startup_norm": {"norm_reference": "startup"},
                     "adaptive_reference": {"reference_tau_s": 30.0, "reference_max_drift_m_s2": 0.022},
                     "both": REFINED_DETECTOR}


# --- running and scoring ---------------------------------------------------------------------------------------------

def simulate(run, cfg, P_every=None):
    """(outputs, pipeline, update results, {k: P}) through the complete runtime path (raw -> calibrator -> NHC INS)."""
    snaps = {}

    def keep(o, pipe):
        if o.step in ("propagated", "initial"):
            k = int(round(o.t_sensor_ns / run.period_ns))
            if k % P_every == 0:
                snaps[k] = pipe.navigator.covariance.P.copy()
    outs, pipe, updates = navigate(run, cfg, keep=keep if P_every else None, pipeline_cls=NhcNavigationPipeline)
    return outs, pipe, updates, snaps


def body_velocity_errors(run, outs):
    """(t, e) with e = truth minus estimate of the body-frame velocity (frame-independent: R_true^T v_true and
    C_est^T v_est), per integrated epoch."""
    t, e = [], []
    for o in outs:
        if o.step not in INTEGRATED:
            continue
        k = int(round(o.t_sensor_ns / run.period_ns))
        vt = np.array(run.truth_R[k]).T @ np.array(run.truth_v[k])
        ve = quat_matrix(o.q).T @ np.array(o.v)
        t.append(o.elapsed_s)
        e.append(vt - ve)
    return np.array(t), np.array(e)


def score(run, outs, pipe, updates, windows=()):
    cmp = TruthComparison(run, outs, gyro_residual_offset(pipe))
    m = cmp.summary()
    horiz = np.hypot(cmp.dx[:, 0], cmp.dx[:, 1])
    tb, eb = body_velocity_errors(run, outs)
    nav = pipe.navigator
    nhc = [u for u in updates if u.name == "nhc"]
    acc = [u.nis for u in nhc if u.accepted and math.isfinite(u.nis)]
    m.update({"horizontal_rmse_m": float(np.sqrt(np.mean(horiz ** 2))),
              "lateral_velocity_rmse_m_s": float(np.sqrt(np.mean(eb[:, 1] ** 2))),
              "lateral_velocity_max_m_s": float(np.max(np.abs(eb[:, 1]))),
              "vertical_velocity_rmse_m_s": float(np.sqrt(np.mean(eb[:, 2] ** 2))),
              "forward_velocity_rmse_m_s": float(np.sqrt(np.mean(eb[:, 0] ** 2))),
              "nhc_accepted": sum(bool(u.accepted) for u in nhc), "nhc_gated": sum(u.reason == "gate" for u in nhc),
              "nhc_skipped": dict(getattr(nav, "nhc_skips", {}) or {}),
              "nhc_mean_nis_accepted": float(np.mean(acc)) if acc else None,
              "nhc_dim": nhc[0].dim if nhc else None,
              "zupt_accepted": nav.aid_counts.get("zupt_accepted", 0), "zupt_recoveries": nav.aid_counts.get(
                  "zupt_recoveries", 0), "psd_violations": nav.aid_counts.get("psd_violations", 0),
              "min_eig_relative": (nav.updater.summary()["min_eigenvalue_relative_after_updates"]
                                   if nav.updater is not None else None)})
    if windows:
        inside = np.zeros(len(tb), dtype=bool)
        for a, b in windows:
            inside |= (tb >= a) & (tb <= b + 1.0)
        m["lateral_velocity_max_in_violation_m_s"] = float(np.max(np.abs(eb[inside, 1]))) if inside.any() else None
        m["vertical_velocity_max_in_violation_m_s"] = float(np.max(np.abs(eb[inside, 2]))) if inside.any() else None
    return m, (tb, eb, cmp)


def scenario_cfg(cfg, sc, lever=True):
    return cfg.with_nhc(lever_arm_m=sc.lever) if (lever and cfg.nhc_enabled and any(sc.lever)) else cfg


def _gmean(x):
    x = [v for v in x if v is not None and v > 0]
    return float(math.exp(sum(math.log(v) for v in x) / len(x))) if x else None


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _pick(table, design_key):
    """Grid choice: the best candidate by the geometric-mean ratio, unless the design value (the S3.1 value, or the
    S2 policy for the ZUPT stage) is within CHANGE_TOLERANCE of it. A flat criterion then keeps the design value
    instead of following noise to a grid edge."""
    best = min(table, key=lambda k: table[k]["gmean_horizontal_rmse_ratio"])
    if design_key in table and (table[design_key]["gmean_horizontal_rmse_ratio"]
                                <= (1.0 + CHANGE_TOLERANCE) * table[best]["gmean_horizontal_rmse_ratio"]):
        return design_key
    return best


class Study(S2Study):
    """Reuses the S2 study's replay, folder lookup, input checksums and partitions with the NHC pipeline."""
    pipeline_cls = NhcNavigationPipeline
    algorithm = "nhc_ins"

    def __init__(self, out=OUT, include_long=False, skip_benchmark=False, benchmark_samples=60000, mc_runs=25,
                 quick=False, parts=None, progress=print):
        super().__init__(out=out, include_long=include_long, skip_benchmark=skip_benchmark,
                         benchmark_samples=benchmark_samples, mc_runs=mc_runs, write_csv=False, quick=quick,
                         progress=progress)
        self.config = load_config()
        self.parts = tuple(parts) if parts else tuple(p for p in PARTS if (p != "long" or include_long)
                                                      and (p != "benchmark" or not skip_benchmark))
        self.results = {}
        self.series = {}

    # --- 1. NEES spike --------------------------------------------------------------------------------------------

    def nees_diagnosis(self):
        """S3.1 probe: 20 s planar drive, lateral accelerometer bias 0.03 m/s^2, no noise, mode nhc."""
        traj = sm.PlanarRobotTrajectory(20.0, sm.CruiseScalar(0.5, 1.0, 1.0, 18.0),
                                        sm.Scalar(ramps=((5.0, 4.0, math.pi / 2),)))
        out, ser = {}, {}
        for case, from_tau in (("bias_step_at_navigation_start", 0.0), ("bias_present_during_alignment", None)):
            run = sm.sample(traj, prefix_s=30.0)
            sm.add_bias(run, accel=(0.0, 0.03, 0.0), from_tau=from_tau)
            outs, pipe, upd, snaps = simulate(run, self.config.with_mode("nhc"), P_every=10)
            cmp = TruthComparison(run, outs, gyro_residual_offset(pipe))
            rows = [i for i, k in enumerate(cmp.k) if k in snaps and cmp.t[i] >= 0.1]
            dv = cmp.dx[rows, 3:6]
            Pv = np.array([snaps[cmp.k[i]][V_, V_] for i in rows])
            nees = np.einsum("ni,nij,nj->n", dv, np.linalg.inv(Pv), dv)
            t = cmp.t[rows]
            nhc = [u.nis for u in upd if u.name == "nhc" and math.isfinite(u.nis)]
            out[case] = {"velocity_nees_max": float(nees.max()), "t_of_max_s": float(t[int(np.argmax(nees))]),
                         "velocity_nees_at_2s": float(np.interp(2.0, t, nees)),
                         "velocity_nees_mean_0_5s": float(nees[t <= 5.0].mean()),
                         "nhc_nis_max": float(max(nhc)) if nhc else None,
                         "nhc_nis_mean_first_5s": float(np.mean([u.nis for u in upd if u.name == "nhc" and
                                                                 math.isfinite(u.nis) and
                                                                 u.t_ns / 1e9 - 30.0 <= 5.0]))}
            ser[case] = (t, nees)
        out["cause"] = (
            "The S3.1 probe injected the accelerometer bias as a STEP at the first navigation epoch (from_tau=0), "
            "after the stationary alignment. P0 (ErrorStateCovariance.initial_covariance) models a bias that is "
            "present DURING the alignment: the leveling then tilts the attitude so that tilt and horizontal bias "
            "cancel, and P0 correlates them exactly. A post-alignment step is not cancelled: the horizontal velocity "
            "error grows as b t while the predicted velocity covariance grows only with the cancelling combination, "
            "so the velocity NEES peaks (S3.1: 69 at 2 s with this probe's settings) until the NHC updates have "
            "estimated the bias. With the bias present during the alignment (the P0 model and the S2 Monte Carlo "
            "design) the same run stays consistent. Not a filter defect: a truth/prior mismatch of the probe. A "
            "real post-alignment accelerometer bias change (warm-up) is covered only by the provisional bias random "
            "walk K; the Monte Carlo part checks the early NEES under the filter's own error model.")
        out["fix"] = ("No covariance change. The probe and the S3.2 tests use the P0-consistent bias model; the "
                      "early-window NEES is checked in the Monte Carlo part (25 runs, S2 seeds).")
        self.series["nees"] = ser
        return out

    # --- 2. tuning (development seeds) --------------------------------------------------------------------------

    def _dev_scenarios(self):
        if not hasattr(self, "_dev"):
            only = ("C1", "C2", "V2", "V3") if self.quick else None
            self._dev = NS.build_all(NS.DEV_SEED_BASE, only)
        return self._dev

    def _grid_eval(self, cfgs, scenarios, reference):
        """{name: {scenario: metrics}}; ratios against `reference` runs (horizontal RMSE)."""
        res = {}
        for name, cfg in cfgs.items():
            res[name] = {}
            for sc in scenarios:
                outs, pipe, upd, _ = simulate(sc.run, scenario_cfg(cfg, sc))
                res[name][sc.key], _ = score(sc.run, outs, pipe, upd, sc.violation_s)
        table = {}
        for name, per in res.items():
            ratios = {k: per[k]["horizontal_rmse_m"] / reference[k]["horizontal_rmse_m"] for k in per}
            lat = {k: per[k]["lateral_velocity_rmse_m_s"] / reference[k]["lateral_velocity_rmse_m_s"] for k in per}
            table[name] = {"gmean_horizontal_rmse_ratio": _gmean(ratios.values()),
                           "worst_horizontal_rmse_ratio": max(ratios.values()),
                           "gmean_lateral_velocity_rmse_ratio": _gmean(lat.values()),
                           "per_scenario_horizontal_rmse_ratio": ratios,
                           "nhc_gated": sum(per[k]["nhc_gated"] for k in per),
                           "mean_nis_compliant": _gmean([per[k]["nhc_mean_nis_accepted"] for k in per
                                                        if k.startswith("C")])}
        return res, table

    def tuning(self):
        dev = self._dev_scenarios()
        self.progress(f"tuning on {len(dev)} development scenarios (seed base {NS.DEV_SEED_BASE})")
        s2_rec = load_aided_config().zupt.recovery_after_s
        base = self.config.with_mode("nhc_zupt_zaru")
        ref = {}
        for sc in dev:
            outs, pipe, upd, _ = simulate(sc.run, self.config.with_mode("combined"))
            ref[sc.key], _ = score(sc.run, outs, pipe, upd)
        # stage 0: ZUPT policy (constant-velocity ambiguity; part 4)
        cfgs0 = {"guard=None,recovery=s2": base.with_zupt(speed_guard_m_s=None, recovery_after_s=s2_rec),
                 "guard=None,recovery=off": base.with_zupt(speed_guard_m_s=None, recovery_after_s=None)}
        cfgs0.update({f"guard={g:g},recovery=s2": base.with_zupt(speed_guard_m_s=g, recovery_after_s=s2_rec)
                      for g in GUARD_GRID})
        _, t0 = self._grid_eval(cfgs0, dev, ref)
        safe0 = {k: v for k, v in t0.items() if v["worst_horizontal_rmse_ratio"] <= 1.0} or t0
        g_cfg = self.config.zupt_speed_guard_m_s
        best0 = _pick(safe0, "guard=None,recovery=s2" if g_cfg is None else f"guard={g_cfg:g},recovery=s2")
        g0 = best0.split(",")[0].split("=")[1]
        guard_best = None if g0 == "None" else float(g0)
        rec_best = s2_rec if best0.endswith("recovery=s2") else None
        self.progress(f"  zupt policy: best {best0} (gmean ratio {t0[best0]['gmean_horizontal_rmse_ratio']:.3f})")
        base = base.with_zupt(speed_guard_m_s=guard_best, recovery_after_s=rec_best)
        # stage 0b: guard release time. Synthetic criterion as above, plus a truth-free real-data constraint: the
        # development_motion rotation recordings end at rest, so the final estimated speed must stay small (a guard
        # without release locks out every later ZUPT once a hand rotation has pushed the velocity error above it)
        t0b, gmax_best = {}, self.config.zupt_speed_guard_max_s
        if guard_best is not None:
            cfgs0b = {f"guard_max={m}": base.with_zupt(speed_guard_max_s=m) for m in GUARD_MAX_GRID}
            _, t0b = self._grid_eval(cfgs0b, dev, ref)
            from analysis.calibration_study.registry import Registry
            tags = [t for t in sorted(Registry().references) if self.partitions.role(t) == "development_motion"
                    and self.folder(t) is not None]
            for key, c in cfgs0b.items():
                speeds = {}
                for tag in tags:
                    self.partitions.require_development(tag)
                    sink, _ = self.replay(self.folder(tag), c, "tuning_guard_max", write_csv=False)
                    if sink.n > 1:
                        speeds[tag] = float(np.linalg.norm(sink.v[-1]))
                t0b[key]["real_development_max_final_speed_m_s"] = max(speeds.values()) if speeds else None
                t0b[key]["real_development_recordings"] = len(speeds)
            ok = {k: v for k, v in t0b.items() if v["worst_horizontal_rmse_ratio"] <= 1.0 and
                  (v["real_development_max_final_speed_m_s"] or 0.0) <= REST_SPEED_LIMIT} or t0b
            best0b = _pick(ok, f"guard_max={gmax_best}")
            gm = best0b.split("=")[1]
            gmax_best = None if gm == "None" else float(gm)
            self.progress(f"  guard release: best {best0b} (gmean {t0b[best0b]['gmean_horizontal_rmse_ratio']:.3f}, "
                          f"real max final speed {t0b[best0b]['real_development_max_final_speed_m_s']:.3f} m/s)")
            base = base.with_zupt(speed_guard_max_s=gmax_best)
        cfgs = {f"sigma={s:g},tau={tau:g}": base.with_nhc(sigma_lateral_m_s=s, sigma_vertical_m_s=s,
                                                           correlation_time_s=tau)
                for s in SIGMA_GRID for tau in TAU_GRID}
        _, t1 = self._grid_eval(cfgs, dev, ref)
        safe = {k: v for k, v in t1.items() if v["worst_horizontal_rmse_ratio"] <= 1.0} or t1
        n0 = self.config.nhc
        best1 = _pick(safe, f"sigma={n0.sigma_lateral_m_s:g},tau={n0.correlation_time_s:g}")
        s_best = float(best1.split(",")[0].split("=")[1])
        tau_best = float(best1.split(",")[1].split("=")[1])
        self.progress(f"  covariance: best {best1} (gmean ratio {t1[best1]['gmean_horizontal_rmse_ratio']:.3f})")
        tuned = base.with_nhc(sigma_lateral_m_s=s_best, sigma_vertical_m_s=s_best, correlation_time_s=tau_best)
        D = math.radians
        cfgs2 = {f"yaw={y},norm={n}": tuned.with_nhc(max_yaw_rate_rad_s=None if y is None else D(y),
                                                     max_accel_norm_deviation_m_s2=n)
                 for y in YAW_GRID for n in NORM_GRID}
        _, t2 = self._grid_eval(cfgs2, dev, ref)
        safe2 = {k: v for k, v in t2.items() if v["worst_horizontal_rmse_ratio"] <= 1.0} or t2
        yd = None if n0.max_yaw_rate_rad_s is None else round(math.degrees(n0.max_yaw_rate_rad_s), 6)
        best2 = _pick(safe2, f"yaw={yd},norm={n0.max_accel_norm_deviation_m_s2}")
        self.progress(f"  validity: best {best2} (gmean ratio {t2[best2]['gmean_horizontal_rmse_ratio']:.3f})")
        cur = self.config.nhc
        y, n = best2.split(",")
        yaw = None if y.split("=")[1] == "None" else float(y.split("=")[1])
        norm = None if n.split("=")[1] == "None" else float(n.split("=")[1])
        tuned2 = tuned.with_nhc(max_yaw_rate_rad_s=None if yaw is None else D(yaw), max_accel_norm_deviation_m_s2=norm)
        cfgs3 = {f"holdoff={h:g}": tuned2.with_nhc(validity_holdoff_s=h) for h in HOLDOFF_GRID}
        _, t3 = self._grid_eval(cfgs3, dev, ref)
        safe3 = {k: v for k, v in t3.items() if v["worst_horizontal_rmse_ratio"] <= 1.0} or t3
        best3 = _pick(safe3, f"holdoff={n0.validity_holdoff_s:g}")
        hold = float(best3.split("=")[1])
        self.progress(f"  hold-off: best {best3} (gmean ratio {t3[best3]['gmean_horizontal_rmse_ratio']:.3f})")
        chosen = {"zupt_speed_guard_m_s": guard_best, "zupt_speed_guard_max_s": gmax_best,
                  "zupt_recovery_after_s": rec_best, "sigma_m_s": s_best,
                  "correlation_time_s": tau_best, "max_yaw_rate_deg_s": yaw, "max_accel_norm_deviation_m_s2": norm,
                  "validity_holdoff_s": hold}
        in_yaml = {"zupt_speed_guard_m_s": self.config.zupt_speed_guard_m_s,
                   "zupt_speed_guard_max_s": self.config.zupt_speed_guard_max_s,
                   "zupt_recovery_after_s": self.config.aided.zupt.recovery_after_s,
                   "sigma_m_s": cur.sigma_lateral_m_s if cur.sigma_lateral_m_s == cur.sigma_vertical_m_s else None,
                   "correlation_time_s": cur.correlation_time_s,
                   "max_yaw_rate_deg_s": None if cur.max_yaw_rate_rad_s is None else round(
                       cur.max_yaw_rate_rad_s * DEG, 9),
                   "max_accel_norm_deviation_m_s2": cur.max_accel_norm_deviation_m_s2,
                   "validity_holdoff_s": cur.validity_holdoff_s}
        return {"design": "grid search on the DEVELOPMENT seeds only; criterion: minimum geometric mean over the "
                          "scenarios of horizontal-RMSE(NHC+ZUPT+ZARU) / horizontal-RMSE(S2 ZUPT+ZARU), among the "
                          "candidates that are not worse than S2 on any scenario (worst ratio <= 1); the configured value is "
                          "kept unless a candidate improves the criterion by more than 5 %. Stage 0: ZUPT policy "
                          "(speed guard, S2 recovery on/off); stage 0b: guard release time, also constrained by the final speed "
                          "at rest (<= 0.05 m/s) of the DEVELOPMENT rotation recordings; stage 1: "
                          "sigma (lateral = vertical) x correlation time; stage 2: yaw-rate x specific-force-norm "
                          "validity thresholds at the stage-1 choice; stage 3: validity hold-off (hysteresis).",
                "scenarios": [sc.key for sc in dev], "seed_base": NS.DEV_SEED_BASE,
                "reference_s2_combined": {k: {"horizontal_rmse_m": v["horizontal_rmse_m"],
                                              "lateral_velocity_rmse_m_s": v["lateral_velocity_rmse_m_s"]}
                                          for k, v in ref.items()},
                "stage0_zupt_policy": t0, "stage0b_guard_release": t0b, "stage1_covariance": t1, "stage2_validity": t2, "stage3_holdoff": t3, "chosen": chosen, "config_in_yaml": in_yaml,
                "yaml_matches_choice": all(chosen[k] == in_yaml[k] for k in chosen),
                "limitation": "synthetic scenarios with the filter's own noise model and scenario structures shared "
                              "with the evaluation seeds; the real robot's slip and vibration are unknown: the values "
                              "remain provisional until robot development recordings exist."}

    # --- 3. detector refinements ------------------------------------------------------------------------------------

    @staticmethod
    def _drift_rest(seed):
        """300 s rest with a slow thermal-like accelerometer drift (0.03 m/s^2 over 300 s on x and z)."""
        run = sm.sample(sm.EulerTrajectory(300.0, name="drift_rest"), prefix_s=S2.PREFIX_S)
        labels = sm.stationary_labels(run)
        S2._errors(run, seed)
        sm.add_bias_profile(run, accel=lambda tau: (1e-4 * tau, 0.0, 1e-4 * tau), label="thermal drift")
        return S2.Scenario("D1", "thermal_drift_rest", "stationary", "300 s rest, accel drift 1e-4 m/s^2/s on x, z",
                           "no exit", run, labels)

    def _detector_runs(self, scenarios, variants):
        res = {}
        for sc in scenarios:
            res[sc.number] = {}
            for name, ch in variants.items():
                cfg = self.config.with_mode("combined")
                if ch:
                    cfg = cfg.with_detector(**ch)
                outs, pipe, upd, _ = simulate(sc.run, cfg)
                lab = labels_at(sc, [o.t_sensor_ns for o in outs])
                pred = np.array([o.det_state == "stationary" for o in outs], dtype=bool)
                t = np.array([o.t_sensor_ns / 1e9 for o in outs])
                dm = detector_metrics(t, lab, pred, sc.run.period_ns / 1e9)
                nav, _ = score(sc.run, outs, pipe, upd)
                res[sc.number][name] = {"f1": dm["f1"], "recall": dm["recall"],
                                        "false_stationary_s": dm["false_stationary_duration_s"],
                                        "exits": pipe.navigator.detector.counts.get("exits"),
                                        "final_horizontal_error_m": nav["final_horizontal_error_m"],
                                        "horizontal_rmse_m": nav["horizontal_rmse_m"]}
        return res

    def detector(self):
        dev_only = ("03", "05", "09a", "16", "17b")
        saved = S2.SEED_BASE
        try:
            S2.SEED_BASE = NS.DEV_SEED_BASE + 50          # development realizations of the S2 scenarios
            dev = S2.build_all(dev_only) + [self._drift_rest(NS.DEV_SEED_BASE + 90)]
        finally:
            S2.SEED_BASE = saved
        self.progress(f"detector refinements: {len(dev)} development scenarios x {len(DETECTOR_VARIANTS)} variants")
        dres = self._detector_runs(dev, DETECTOR_VARIANTS)

        def agg(res, name):
            f1 = [r[name]["f1"] for r in res.values() if r[name]["f1"] is not None]
            rm = [r[name]["horizontal_rmse_m"] / r["s2"]["horizontal_rmse_m"] for r in res.values()]
            return {"mean_f1": float(np.mean(f1)) if f1 else None, "gmean_horizontal_rmse_ratio_vs_s2": _gmean(rm),
                    "worst_horizontal_rmse_ratio_vs_s2": max(rm),
                    "false_stationary_s_total": sum(r[name]["false_stationary_s"] for r in res.values()),
                    "drift_rest_exits": res["D1"][name]["exits"] if "D1" in res else None}
        dev_summary = {n: agg(dres, n) for n in DETECTOR_VARIANTS}
        adopt = (dev_summary["both"]["worst_horizontal_rmse_ratio_vs_s2"] <= 1.05 and
                 dev_summary["both"]["false_stationary_s_total"] <= dev_summary["s2"]["false_stationary_s_total"] + 1.0
                 and dev_summary["both"]["gmean_horizontal_rmse_ratio_vs_s2"] < 1.0)
        only = {"03", "05", "09a", "16", "17b"} if self.quick else None
        ev = S2.build_all(only) + [self._drift_rest(S2.SEED_BASE + 90)]
        self.progress(f"  evaluation seeds: {len(ev)} scenarios x 2 variants")
        eres = self._detector_runs(ev, {"s2": {}, "both": REFINED_DETECTOR})
        cur = self.config.aided.detector
        return {"variants": DETECTOR_VARIANTS, "development": {"seed_base": NS.DEV_SEED_BASE + 50,
                                                               "scenarios": list(dres), "per_scenario": dres,
                                                               "summary": dev_summary},
                "decision_rule": "adopt 'both' for the NHC configuration if, on the development seeds, it lowers the "
                                 "geometric-mean horizontal RMSE against the S2 detector, is never more than 5 % worse "
                                 "on a scenario and adds at most 1 s of false stationary time",
                "adopt_refined": bool(adopt),
                "evaluation": {"seed_base": S2.SEED_BASE, "per_scenario": eres, "summary": {n: agg(eres, n)
                                                                                            for n in ("s2", "both")}},
                "nhc_config_detector": {"norm_reference": cur.norm_reference, "reference_tau_s": cur.reference_tau_s,
                                        "reference_max_drift_m_s2": cur.reference_max_drift_m_s2},
                "s2_configuration_unchanged": "configs/ins/zupt_zaru_ins.yaml keeps norm_reference gravity and a "
                                              "fixed f_ref (S2 results unchanged)"}

    # --- 4. recovery and ambiguity ----------------------------------------------------------------------------------

    def recovery(self):
        scen = S2.build_all(("16", "17a", "17b", "17c"))
        no_rec = replace(self.config.aided.zupt, recovery_after_s=None)

        def without_recovery(cfg):
            return replace(cfg, aided=cfg.aided.with_overrides(zupt=no_rec), sha256=None)
        s2_rec = load_aided_config().zupt.recovery_after_s
        c3 = self.config.with_mode("nhc_zupt_zaru")
        variants = {"combined": self.config.with_mode("combined"),
                    "combined_no_recovery": without_recovery(self.config.with_mode("combined")),
                    "nhc_zupt_zaru_s2_policy": c3.with_zupt(speed_guard_m_s=None, recovery_after_s=s2_rec),
                    "nhc_zupt_zaru_no_recovery": c3.with_zupt(speed_guard_m_s=None, recovery_after_s=None),
                    "nhc_zupt_zaru": c3, "nhc": self.config.with_mode("nhc")}
        res = {}
        for sc in scen:
            res[sc.number] = {}
            for name, cfg in variants.items():
                outs, pipe, upd, _ = simulate(sc.run, cfg)
                m, _ = score(sc.run, outs, pipe, upd)
                lab = labels_at(sc, [o.t_sensor_ns for o in outs])
                pred = np.array([o.det_state == "stationary" for o in outs], dtype=bool)
                res[sc.number][name] = {k: m[k] for k in ("final_horizontal_error_m", "horizontal_rmse_m",
                                                          "forward_velocity_rmse_m_s", "lateral_velocity_rmse_m_s",
                                                          "zupt_accepted", "zupt_recoveries", "nhc_accepted")}
                res[sc.number][name]["zupt_speed_guard_skips"] = pipe.navigator.aid_counts.get("zupt_speed_guard", 0)
                res[sc.number][name]["false_stationary_s"] = float((pred & ~lab).sum() * sc.run.period_ns / 1e9)
            self.progress(f"  recovery {sc.number}: " + ", ".join(
                f"{n} {v['final_horizontal_error_m']:.2f} m" for n, v in res[sc.number].items()))
        return {"per_scenario": res,
                "interpretation": "The IMU-only detector cannot separate a constant-velocity cruise from rest "
                                  "(17a/17b: identical IMU samples). NHC constrains the lateral and vertical velocity "
                                  "only, so the ambiguity is a FORWARD-velocity ambiguity that NHC itself does not "
                                  "observe. With the S2 ZUPT policy a false stop either passes the gate (the forward "
                                  "velocity variance is large between stops) or is forced by the divergence recovery "
                                  "after 1 s; both set a moving robot's velocity to zero. The speed guard uses the "
                                  "filter's own speed estimate (bounded laterally and vertically by NHC) to refuse "
                                  "such ZUPTs. Cost: a true stop whose velocity error exceeds the guard is not "
                                  "corrected by ZUPT (scenario 16-like divergence); a cruise slower than the guard "
                                  "(17c creep) is still frozen. Wheel odometry or external aiding resolves both.",
                "decision": "S2 modes and the S2 configuration keep the S2 policy unchanged (recovery after 1 s, no "
                            "guard). The NHC modes use the ZUPT policy chosen in part 2 stage 0 on development "
                            "seeds"}

    # --- 5. scenarios and ablations ---------------------------------------------------------------------------------

    def ablation_configs(self):
        c = self.config.with_mode("nhc_zupt_zaru")
        n = c.nhc
        out = {"baseline": self.config.with_mode("baseline"), "combined": self.config.with_mode("combined"),
               "nhc": self.config.with_mode("nhc"), "nhc_zupt": self.config.with_mode("nhc_zupt"),
               "nhc_zaru": self.config.with_mode("nhc_zaru"), "nhc_zupt_zaru": c,
               "lateral_only_ablation": c.with_nhc(vertical=False), "vertical_only_ablation": c.with_nhc(lateral=False),
               "schedule_always_ablation": c.with_nhc(schedule="always"),
               "no_validity_ablation": c.with_nhc(max_yaw_rate_rad_s=None, max_roll_pitch_rate_rad_s=None,
                                                  max_accel_norm_deviation_m_s2=None),
               "no_gate_ablation": c.with_nhc(gate_probability=None),
               "adaptive_R": c.with_nhc(adaptive=True),
               "s2_zupt_policy_ablation": c.with_zupt(speed_guard_m_s=None,
                                                      recovery_after_s=load_aided_config().zupt.recovery_after_s)}
        if c.zupt_speed_guard_m_s is not None:
            out["no_speed_guard_no_recovery_ablation"] = c.with_zupt(speed_guard_m_s=None, recovery_after_s=None)
        det = c.aided.detector
        if det.norm_reference == "startup" or det.reference_tau_s is not None:
            out["s2_detector_ablation"] = c.with_detector(norm_reference="gravity", reference_tau_s=None,
                                                          reference_max_drift_m_s2=None)
        else:
            out["refined_detector"] = c.with_detector(**REFINED_DETECTOR)
        del n
        return out

    def scenarios(self):
        only = ("C1", "C2", "V2", "V3") if self.quick else None
        scen = NS.build_all(NS.EVAL_SEED_BASE, only)
        cfgs = self.ablation_configs()
        res, keep = {}, {}
        for sc in scen:
            res[sc.key] = {"name": sc.name, "category": sc.category, "description": sc.description,
                           "expectation": sc.expectation, "seed": sc.seed, "lever_arm_m": list(sc.lever),
                           "violation_windows_s": sc.violation_s, "runs": {}}
            for name, cfg in cfgs.items():
                outs, pipe, upd, _ = simulate(sc.run, scenario_cfg(cfg, sc))
                m, (tb, eb, cmp) = score(sc.run, outs, pipe, upd, sc.violation_s)
                res[sc.key]["runs"][name] = m
                if sc.key in ("C2", "V2", "C1") and name in ("combined", "nhc_zupt_zaru", "baseline"):
                    keep[(sc.key, name)] = (tb, eb[:, 1], np.hypot(cmp.dx[:, 0], cmp.dx[:, 1]))
            if sc.key == "C3":
                cfg = cfgs["nhc_zupt_zaru"]
                outs, pipe, upd, _ = simulate(sc.run, cfg)        # lever arm NOT configured
                res[sc.key]["runs"]["no_lever_arm_ablation"], _ = score(sc.run, outs, pipe, upd)
            r = res[sc.key]["runs"]
            self.progress(f"  {sc.key} {sc.name}: horizontal RMSE S2 {r['combined']['horizontal_rmse_m']:.3f} m, "
                          f"NHC+ZUPT+ZARU {r['nhc_zupt_zaru']['horizontal_rmse_m']:.3f} m; lateral v RMSE "
                          f"{r['combined']['lateral_velocity_rmse_m_s']:.3f} -> "
                          f"{r['nhc_zupt_zaru']['lateral_velocity_rmse_m_s']:.3f} m/s")
        self.series["scenarios"] = keep
        psd = sum(r["psd_violations"] for s in res.values() for r in s["runs"].values())
        return {"seed_base": NS.EVAL_SEED_BASE, "per_scenario": res, "psd_violations_total": psd}

    # --- 6. Monte Carlo ---------------------------------------------------------------------------------------------

    def monte_carlo(self):
        from analysis.aided_evaluation import consistency as C
        runs = 5 if self.quick else self.mc_runs
        out, ser = {}, {}
        jobs = [("nhc_zupt_zaru", self.config.with_mode("nhc_zupt_zaru"), (("oracle_detector", True),
                                                                          ("runtime_detector", False))),
                ("nhc_zupt_zaru_adaptive", self.config.with_mode("nhc_zupt_zaru").with_nhc(adaptive=True),
                 (("oracle_detector", True),)),
                ("nhc", self.config.with_mode("nhc"), (("no_detector_updates", True),))]
        det = self.config.aided.detector
        if det.norm_reference == "startup" or det.reference_tau_s is not None:
            jobs.append(("combined_refined_detector", self.config.with_mode("combined"),
                         (("runtime_detector", False),)))
        for name, cfg, variants in jobs:
            self.progress(f"Monte Carlo {name} ({runs} runs x {len(variants)})")
            mc, series = C.monte_carlo(runs=runs, cfg=cfg, progress=None, pipeline_cls=NhcNavigationPipeline,
                                       variants=variants)
            for v, r in mc["variants"].items():
                s = series[v]
                t = s["t"]
                early = (t >= 1.0) & (t <= 5.0)
                r["early_window_1_5s_anees_over_dof"] = {
                    b: float(s[f"nees_{b}"][early].mean() / (sl.stop - sl.start)) for b, sl in C.BLOCKS.items()}
                r.pop("per_run", None)
                ser[(name, v)] = s
            out[name] = mc["variants"]
        s2 = None
        if S2_SUMMARY.exists():
            s2 = json.loads(S2_SUMMARY.read_text(encoding="utf-8"))["consistency"]["monte_carlo"]["variants"]
            s2 = {v: {"blocks": {b: x["anees_over_dof"] for b, x in r["blocks"].items()},
                      "final_rms": {k: r["final_rms_error_vs_sigma"][k]["rms_error"] for k in ("px", "py", "vx", "vy")}}
                  for v, r in s2.items()}
        self.series["mc"] = ser
        return {"runs": runs, "seed_base": C.MC_SEED_BASE, "results": out, "s2_reference_from_summary": s2,
                "note": "same seeds and trajectory as S2 (square with stops; motion along the body x axis, so NHC "
                        "holds exactly in the truth). R_nhc (sigma) models real-robot violations that the synthetic "
                        "truth does not contain: NHC NIS below its dof is expected (conservative R)."}

    # --- 7. observability -------------------------------------------------------------------------------------------

    @staticmethod
    def _obs(traj, duration, nhc=True, zupt=False, zaru=False, dt=0.1):
        cov = ErrorStateCovariance((1e-4,) * 3, (1e-3,) * 3, (1e-6,) * 3, (1e-5,) * 3)
        Phi, rows = np.eye(15), []
        v = np.array(traj.velocity(0.0), dtype=float)
        for i in range(1, int(round(duration / dt)) + 1):
            t = i * dt
            C = np.array(traj.attitude(t))
            # interval-mean acceleration (v(t) - v(t - dt)) / dt: the sum over the intervals then equals the exact
            # velocity change, so Phi and the nominal velocity are consistent. The point value a(t) leaves an O(dt)
            # mismatch (sum a dt != 0 at a stop) that a 1e-9 rank test reads as spurious observability of the yaw.
            v_new = np.array(traj.velocity(t), dtype=float)
            a = (v_new - v) / dt
            f_n = a + np.array([0.0, 0.0, sm.G])
            P1, _ = cov.transition(C, f_n, dt)
            Phi = P1 @ Phi
            v = v_new
            w = np.array(traj.omega_body(t))
            still = (np.linalg.norm(v) < 1e-9 and np.linalg.norm(w) < 1e-9
                     and np.linalg.norm(traj.accel_nav(t)) < 1e-9)
            if nhc and not still:
                rows.append(nhc_jacobian(v, C, (0.0, 0.0, 0.0))[[1, 2], :] @ Phi)
            if still and zupt:
                rows.append(selection(V_) @ Phi)
            if still and zaru:
                rows.append(selection(BG_) @ Phi)
        O = np.vstack(rows)
        norms = np.linalg.norm(O, axis=0)
        # a column at rounding level (e.g. the yaw column: exactly zero in exact arithmetic) must stay zero; scaling
        # it to unit norm would turn rounding noise into a spurious observable direction
        norms = np.where(norms > 1e-12 * norms.max(), norms, 0.0)
        O = np.where(norms > 0, O, 0.0)
        On = O / np.where(norms > 0, norms, 1.0)
        _, s, Vt = np.linalg.svd(On)
        rank = int(np.sum(s > 1e-9 * s[0]))
        null = Vt[rank:].T                                      # normalized coordinates
        unobs = np.linalg.norm(null, axis=1) if null.size else np.zeros(15)
        names = ["px", "py", "pz", "vx", "vy", "vz", "dth_x", "dth_y", "dth_z", "bgx", "bgy", "bgz", "bax", "bay",
                 "baz"]
        return {"rank": rank, "null_dimension": 15 - rank,
                "unobservability_per_state": {n: float(u) for n, u in zip(names, unobs)},
                "fully_unobservable": [n for n, u in zip(names, unobs) if u > 0.999],
                "fully_observable": [n for n, u in zip(names, unobs) if u < 1e-6]}

    def observability(self):
        D = math.radians
        straight = sm.PlanarRobotTrajectory(60.0, sm.CruiseScalar(0.5, 1.0, 2.0, 59.0), sm.Scalar(), "straight")
        curves = sm.PlanarRobotTrajectory(60.0, sm.CruiseScalar(0.5, 1.0, 2.0, 59.0),
                                          sm.Scalar(ramps=((10.0, 5.0, D(90)), (30.0, 5.0, D(-135)))), "curves")
        sp, hd, T = NS._drive_profile([(6.0, D(90))] * 4)
        square = NS.VehicleTrajectory(T, sp, hd, name="square")
        cases = {"straight_nhc_only": self._obs(straight, 60.0),
                 "curves_nhc_only": self._obs(curves, 60.0),
                 "square_stops_zupt_zaru_only": self._obs(square, T, nhc=False, zupt=True, zaru=True),
                 "square_stops_nhc_zupt_zaru": self._obs(square, T, zupt=True, zaru=True)}
        return {"method": "rank of the stacked H_k Phi(t_k, 0) (runtime transition ErrorStateCovariance.transition, "
                          "runtime NHC Jacobian), columns normalized; per-state unobservability = norm of the state's "
                          "row in the null-space basis (1: fully unobservable, 0: fully observable).",
                "cases": cases,
                "expectation": "position (3) never observable; global yaw never; NHC on a straight line leaves the "
                               "forward velocity / forward accel-bias combination unobservable; turns while moving "
                               "rotate the body axes and make more of the accel-bias / heading-relative states "
                               "observable."}

    # --- 8. real data -----------------------------------------------------------------------------------------------

    def real_data(self):
        out = {}
        folder = self.folder("IMUSTATICV1")
        if folder is not None:
            before = _sha(folder / "imu_raw.csv")
            self._input(folder)
            static = {}
            for mode in ("combined", "nhc", "nhc_zupt_zaru"):
                sink, meta = self.replay(folder, self.config.with_mode(mode), mode, write_csv=False)
                m = stationary_metrics(sink, checkpoints_s=(10, 60, 120, 300))
                nav = meta["navigation"]
                m.update({"status": nav["status"], "aiding_counts": nav.get("counts_aiding"),
                          "nhc_skips": (nav.get("nhc") or {}).get("skips")})
                static[mode] = m
                self.progress(f"  IMUSTATICV1 {mode}: final horizontal {m['final_horizontal_drift_m']:.4f} m, "
                              f"vertical {m['final_vertical_drift_m']:.4f} m")
            out["IMUSTATICV1"] = static
            # detector refinements on the real static recording (regression dataset, fully stationary): the refined
            # detector must not lose stationary time; exits count the accel_change splits of the S2 fixed reference
            det_rows = {}
            for name, ch in (("s2", {}), ("refined", REFINED_DETECTOR)):
                c = self.config.with_mode("combined").with_detector(
                    norm_reference="gravity", reference_tau_s=None, reference_max_drift_m_s2=None, **{}) \
                    if not ch else self.config.with_mode("combined").with_detector(**ch)
                sink, meta = self.replay(folder, c, f"detector_{name}", write_csv=False)
                dm = meta["navigation"].get("detector") or {}
                cnt = dm.get("counts") or {}
                det_rows[name] = {"stationary_fraction": float(sink.stationary.mean()), "entries": cnt.get("entries"),
                                  "exits": cnt.get("exits"),
                                  "reference_drift_limited": cnt.get("reference_drift_limited"),
                                  "norm_reference_m_s2": dm.get("norm_reference_m_s2")}
            out["IMUSTATICV1_detector"] = det_rows
            if S2_SUMMARY.exists():
                ref = json.loads(S2_SUMMARY.read_text(encoding="utf-8"))["static"]["combined"]
                keys = ("final_horizontal_drift_m", "final_vertical_drift_m", "position_rmse_3d_m")
                out["s2_preservation"] = {
                    "compared": "S2 mode 'combined' replayed through the S3 pipeline vs results/zupt_zaru_ins/"
                                "summary.json (stored S2 result)",
                    "values": {k: {"now": static["combined"][k], "stored": ref[k]} for k in keys},
                    "identical": all(static["combined"][k] == ref[k] for k in keys)}
            out["raw_integrity"] = {"IMUSTATICV1_sha256_before": before,
                                    "IMUSTATICV1_sha256_after": _sha(folder / "imu_raw.csv")}
            out["raw_integrity"]["unchanged"] = (out["raw_integrity"]["IMUSTATICV1_sha256_before"] ==
                                                 out["raw_integrity"]["IMUSTATICV1_sha256_after"])
        rows = self.rotations(modes=("combined", "nhc_zupt_zaru"))
        for r in rows:
            r["hand_rotation_violates_vehicle_assumptions"] = True
        out["rotation_recordings"] = rows
        out["note"] = ("No moving-robot recording with ground truth exists: real data checks regression, stability "
                       "and the stationary drift only. The hand rotations are NOT vehicle motion (roll/pitch rotations "
                       "of a hand-held IMU); NHC is applied as configured and its validity checks are exercised.")
        return out

    def long(self):
        folder = self.folder("ALLAN")
        if folder is None:
            return {"available": False}
        from analysis.aided_evaluation.study import DecimatedAidedSeries, LONG_DECIMATION
        self._input(folder)
        sink, meta = self.replay(folder, self.config, "nhc_zupt_zaru", write_csv=False,
                                 sink=DecimatedAidedSeries(LONG_DECIMATION))
        m = stationary_metrics(sink, checkpoints_s=(60, 600, 3600, 14400))
        m["aiding_counts"] = meta["navigation"].get("counts_aiding")
        return {"role": "noise-model source (development): long-duration behaviour only", "nhc_zupt_zaru": m}

    def benchmark(self):
        from analysis.nhc_evaluation import benchmark
        folder = self.folder("IMUSTATICV1")
        if folder is None:
            return {"available": False}
        return benchmark.run(folder, samples=self.benchmark_samples, progress=self.progress)

    # --- main -------------------------------------------------------------------------------------------------------

    def run(self):
        started = time.time()
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / "figures").mkdir(exist_ok=True)
        old = {}
        if (self.out / "summary.json").exists() and set(self.parts) != set(PARTS):
            old = json.loads((self.out / "summary.json").read_text(encoding="utf-8")).get("parts", {})
        for part in self.parts:
            t0 = time.perf_counter()
            self.progress(f"== {part}")
            self.results[part] = getattr(self, part)()
            self.timing[part] = time.perf_counter() - t0
        parts = dict(old, **self.results)
        summary = {"format": FORMAT, "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "stage": "S3 (NHC)", "config": self.config.metadata(), "parts": parts,
                   "parts_run_now": list(self.parts), "wall_time_s": dict(self.timing),
                   "evidence_classes": {"simulation": "synthetic truth with the filter's own noise model",
                                        "measured": "real recordings without motion ground truth",
                                        "pc_only": "benchmark on this PC; no Raspberry Pi measurement"}}
        (self.out / "summary.json").write_text(json.dumps(_jsonable(summary), indent=1) + "\n", encoding="utf-8")
        from analysis.nhc_evaluation import report
        written = report.figures(self.series, self.out / "figures")
        report.write(summary, self.out, written)
        self._write_manifest(started)
        return summary

    def _write_manifest(self, started):
        files = sorted(p for p in self.out.rglob("*") if p.is_file() and p.name != "analysis_manifest.json")
        manifest = {"format": "raptor-imu-analysis-manifest/1", "analysis": "nhc_ins_evaluation",
                    "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "config": {"path": "configs/ins/nhc_ins.yaml", "sha256": _sha(DEFAULT_CONFIG)},
                    "inputs": self.inputs, "parts_run_now": list(self.parts),
                    "outputs": {str(p.relative_to(self.out)).replace("\\", "/"): _sha(p) for p in files},
                    "wall_time_s": time.time() - started}
        (self.out / "analysis_manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")


def refresh_report(out=OUT):
    from analysis.nhc_evaluation import report
    summary = json.loads((Path(out) / "summary.json").read_text(encoding="utf-8"))
    figs = sorted(p.name for p in (Path(out) / "figures").glob("*.png"))
    path = report.write(summary, Path(out), figs)
    return path


__all__ = ["Study", "OUT", "PARTS", "refresh_report", "simulate", "score"]
