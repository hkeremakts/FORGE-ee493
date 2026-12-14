"""S4.2 development-only checks (SYNTHETIC): N_init alignment window and pseudo-measurement covariance.

Data: the VALIDATION trajectories of trajectories.py (seed partition 'val'). Never the test trajectories or the named
S2/S3 scenarios, which stay untouched for the final comparison (study.py). Detector: the runtime default (labelled
heuristic fallback), so the tuned covariance does not depend on the pilot network.

1. N_init: RINS-W aligns (upstream init_bias: attitude from the mean specific force, gyro/accel bias, P) on the first
   N_init calibrated samples after the 30 s startup window of the calibrator (profile B). For each N_init we report the
   alignment errors against truth (tilt, residual gyro bias, accel bias) and their normalised squared errors against
   upstream P0 (attitude 0.1 rad), and whether the window lies inside the truth rest.
2. Pseudo-measurement std (upstream BBBNet at initialization: zupt_forward, lateral, vertical in m/s): a staged
   coarse grid (lateral = vertical first, then the ZUPT value), scored by the mean horizontal RMSE over the validation
   trajectories; position NEES is reported next to it.

Usage (from raptor/IMU): python -m analysis.rins_w_evaluation.dev_tuning [--out results/rins_w/dev_tuning.json]
"""
import argparse
import json
import math
from multiprocessing import Pool
from pathlib import Path
import time

import numpy as np

from analysis.aided_evaluation.metrics import TruthComparison
from analysis.aided_evaluation.synthetic_eval import gyro_residual_offset
from analysis.rins_w_evaluation import trajectories as T

VAL_COUNT = T.DEFAULT_COUNTS["val"]
N_INIT_OPTIONS = (50, 100, 200)
LATERAL_GRID = (0.02, 0.05, 0.1, 0.3, 1.0)            # lateral = vertical, m/s (plus the upstream 2, 3)
ZUPT_GRID = (0.01, 0.05, 0.2, 1.0)                      # m/s
UPSTREAM = (1.0, 2.0, 3.0)


def _config(n_init=None, pseudo=None):
    from algorithms.rins_w import load_config
    cfg = load_config()
    kw = {}
    if n_init is not None:
        kw["iekf"] = dict(cfg.iekf, N_init=int(n_init))
    if pseudo is not None:
        kw["pseudo_std_m_s"] = tuple(float(x) for x in pseudo)
    from dataclasses import replace
    return replace(cfg, **kw) if kw else cfg


def evaluate(index, n_init=None, pseudo=None):
    """One validation trajectory with one configuration -> metrics dict."""
    import torch
    from analysis.rins_w_evaluation.study import nav_metrics, run_rins_w, _alignment_at_rest
    torch.set_num_threads(1)
    tr = T.build("val", index)
    run, labels = tr["run"], tr["full_labels"]
    cfg = _config(n_init, pseudo)
    align = {}
    outs, Pp, zupts, pipe, _ = run_rins_w(run, None, cfg=cfg)
    t0 = outs[0].t_sensor_ns
    m = nav_metrics(run, outs, Pp, pipe, t0, labels)
    cmp = TruthComparison(run, outs[:1], gyro_residual_offset(pipe))
    d = cmp.dx[0]
    align["tilt_err_deg"] = math.degrees(math.hypot(d[6], d[7]))
    align["gyro_bias_err_rad_s"] = float(np.linalg.norm(d[9:12]))
    align["accel_bias_err_m_s2"] = float(np.linalg.norm(d[12:15]))
    align["window_at_rest"] = _alignment_at_rest(run, t0, labels)
    m["alignment"] = align
    m["zupt_steps"] = int(sum(zupts))
    m["index"] = index
    return m


def _job(args):
    return args, evaluate(*args)


def _summarise(rows):
    rm = [r["horizontal_rmse_m"] for r in rows]
    nees = [r["position_nees_mean"] for r in rows if r["position_nees_mean"] is not None]
    fr = [r["position_nees_frac_above_chi2_99"] for r in rows if r["position_nees_frac_above_chi2_99"] is not None]
    al = [r["alignment"] for r in rows]
    return {"mean_horizontal_rmse_m": float(np.mean(rm)), "median_horizontal_rmse_m": float(np.median(rm)),
            "max_horizontal_rmse_m": float(np.max(rm)),
            "mean_final_horizontal_error_m": float(np.mean([r["final_horizontal_error_m"] for r in rows])),
            "median_position_nees": float(np.median(nees)) if nees else None,
            "mean_frac_nees_above_chi2_99": float(np.mean(fr)) if fr else None,
            "alignment_tilt_err_deg_max": float(max(a["tilt_err_deg"] for a in al)),
            "alignment_gyro_bias_err_rad_s_mean": float(np.mean([a["gyro_bias_err_rad_s"] for a in al])),
            "alignment_accel_bias_err_m_s2_mean": float(np.mean([a["accel_bias_err_m_s2"] for a in al])),
            "alignment_windows_at_rest": int(sum(a["window_at_rest"] for a in al)), "trajectories": len(rows)}


def _grid(pool, configs, progress):
    jobs = [(i, n, p) for (n, p) in configs for i in range(VAL_COUNT)]
    res = {}
    for (i, n, p), m in pool.imap_unordered(_job, jobs):
        res.setdefault((n, p), []).append(m)
    out = []
    for (n, p) in configs:
        s = _summarise(sorted(res[(n, p)], key=lambda r: r["index"]))
        s.update({"N_init": n, "pseudo_std_m_s": list(p) if p else None})
        progress(f"N_init {n} pseudo {p}: RMSE mean {s['mean_horizontal_rmse_m']:.3f} m, "
                 f"NEES median {s['median_position_nees']}")
        out.append(s)
    return out


def run(out_path, processes=4, progress=print):
    t = time.time()
    result = {"format": "raptor-imu-s4-2-dev-tuning/1", "data": "SYNTHETIC validation trajectories only "
              f"(partition val, {VAL_COUNT} trajectories); heuristic fallback detector", "detector": "heuristic_fallback"}
    with Pool(processes) as pool:
        result["n_init"] = _grid(pool, [(n, UPSTREAM) for n in N_INIT_OPTIONS], progress)
        stage1 = _grid(pool, [(200, (UPSTREAM[0], s, s)) for s in LATERAL_GRID], progress)
        best_lat = min(stage1, key=lambda s: s["mean_horizontal_rmse_m"])["pseudo_std_m_s"][1]
        stage2 = _grid(pool, [(200, (z, best_lat, best_lat)) for z in ZUPT_GRID if z != UPSTREAM[0]], progress)
    result["pseudo_stage1_lateral_vertical"] = stage1
    result["pseudo_stage2_zupt"] = stage2
    allc = [s for s in result["n_init"] if s["N_init"] == 200] + stage1 + stage2
    best = min(allc, key=lambda s: s["mean_horizontal_rmse_m"])
    result["selected_pseudo_std_m_s"] = best["pseudo_std_m_s"]
    result["selection_rule"] = "lowest mean horizontal RMSE over the validation trajectories (N_init 200)"
    result["elapsed_s"] = round(time.time() - t, 1)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(json.dumps(result, indent=1), encoding="utf-8")
    progress(f"selected {best['pseudo_std_m_s']} ({result['elapsed_s']} s)")
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="results/rins_w/dev_tuning.json")
    ap.add_argument("--processes", type=int, default=4)
    a = ap.parse_args(argv)
    run(a.out, a.processes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
