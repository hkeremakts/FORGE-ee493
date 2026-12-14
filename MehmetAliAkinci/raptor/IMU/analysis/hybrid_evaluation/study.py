"""S6 hybrid IMU evaluation on the unified S1-S5 infrastructure (synthetic only).

Reuses analysis.comparative_evaluation (raw streams, S1 nominal start, metrics) so that S3 numbers reproduce the
committed unified evaluation. Partitions, kept apart:
  development        new family seeds DEVELOPMENT_SEED_BASE+0..11, the eight S3 named trajectories and S2 named
                     scenarios; used once to choose among a few predeclared S6 policy variants;
  validation         fresh seeds VALIDATION_SEED_BASE+0..23, run once with the frozen configuration; the only
                     partition the acceptance criteria (acceptance.py) are applied to;
  previous_held_out  the unified study's held-out seeds, reported separately for continuity, not for decisions.
No truth reaches a pipeline. Results go to results/hybrid_ins/ and never overwrite earlier study outputs.
"""
import argparse
import hashlib
import json
import os
import platform
import time
from pathlib import Path

import numpy as np

from analysis.ai_imu_evaluation import dataset as ds
from analysis.ai_imu_evaluation import study as s5
from analysis.aided_evaluation.synthetic_eval import _profile
from analysis.comparative_evaluation import study as cmp
from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
from analysis import synthetic_motion as sm
from analysis.hybrid_evaluation import acceptance as acc

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/hybrid_ins"
VERSION = "raptor-hybrid-evaluation/1"
BASELINES = ("S3_nhc", "S3_nhc_zupt_zaru")
S2_DEVELOPMENT = ("01", "04", "05", "06", "07", "10", "11b", "12", "13", "17b", "17c")
FAULTS = ("12", "13")
STATIC_MIN_S = 3.0

# Predeclared development variants (no search): default policy and three single-change alternatives.
# Selection rule on development: fewest false ZUPT updates, then the geometric-mean ATE ratio to S3 combined.
# S6_deterministic is the committed configuration (release 30 s, chosen by that rule over S6_release10).
VARIANTS = {
    "S6_deterministic": {},
    "S6_release10": {"guard": {"max_suppression_s": 10.0}},
    "S6_zaru_detector_gate": {"zaru_gate": "detector"},
    "S6_s3_guard": {"guard": {"mode": "s3"}},
}
OPTIONAL = {
    "S6_adaptive_covariance": "adaptive_nhc_covariance",
    "S6_learned_stationarity": "learned_stationarity",
}


def hybrid_config(variant, lever):
    from algorithms.hybrid_ins import load_config
    cfg = load_config()
    change = dict(VARIANTS.get(variant, {}))
    guard = change.pop("guard", None)
    if guard:
        cfg = cfg.with_guard(**guard)
    if change:
        cfg = cfg.with_changes(**change)
    if variant == "S6_adaptive_covariance":
        from dataclasses import replace
        cfg = cfg.with_changes(adaptive=replace(cfg.adaptive, enabled=True))
    if variant == "S6_learned_stationarity":
        from dataclasses import replace
        cfg = cfg.with_changes(learned_stationarity=replace(cfg.learned_stationarity, enabled=True))
    return cfg.with_lever(lever) if any(lever) else cfg


def availability():
    """{optional variant: None if runnable else the reason it is skipped}."""
    from algorithms.hybrid_ins import load_config
    cfg = load_config()
    out = {}
    model = cfg.adaptive.path() / "model.npz"
    out["S6_adaptive_covariance"] = None if model.exists() else \
        f"S5 weights not in the repository ({cfg.adaptive.model_dir}/model.npz is local-only); no retraining allowed"
    try:
        import torch  # noqa: F401
        has_torch = True
    except ImportError:
        has_torch = False
    weights = cfg.learned_stationarity.path()
    if not has_torch:
        out["S6_learned_stationarity"] = "PyTorch is not installed in this environment (S4 detector needs it)"
    elif not weights.exists():
        out["S6_learned_stationarity"] = f"S4 weights not installed at {cfg.learned_stationarity.model_dir}"
    else:
        out["S6_learned_stationarity"] = None
    return out


def make(method, period_ns, lever):
    if method in BASELINES:
        return cmp.make(method, period_ns, lever)
    from algorithms.hybrid_ins import HybridNavigationPipeline
    return HybridNavigationPipeline(_profile(), config=hybrid_config(method, lever), period_ns=period_ns)


def navigate(raws, method, period_ns, lever):
    """cmp.navigate for S3 and S6; S6 also checks the fusion interface on every output."""
    pipe = make(method, period_ns, lever)
    outs, snaps, latency, zupt = [], {}, [], []
    fusion = {"valid_integrated": 0, "invalid_integrated": 0, "valid_not_integrated": 0, "invalid_not_integrated": 0}
    hybrid = not method.startswith("S3")
    initial = None
    for raw in raws:
        a = time.perf_counter_ns()
        o = pipe.process(raw)
        dt = time.perf_counter_ns() - a
        if o is None:
            continue
        integrated = getattr(o, "step", None) in ds.INTEGRATED
        if hybrid:
            fs = pipe.fusion_state(o)
            fusion[("valid_" if fs.valid else "invalid_") + ("integrated" if integrated else "not_integrated")] += 1
        if not integrated:
            continue
        latency.append(dt)
        if initial is None:
            initial = {"t_ns": o.t_sensor_ns, "p": list(o.p), "v": list(o.v), "q": list(o.q),
                       "bg": list(o.bg_ins or (0.,) * 3), "ba": list(o.ba_ins or (0.,) * 3)}
        z = getattr(o, "zupt", None)
        zupt.append(bool(z is not None and z.accepted))
        if len(outs) % 100 == 0:
            snaps[o.t_sensor_ns] = np.array(pipe.navigator.covariance.P)[:3, :3].copy()
        outs.append(o)
    pipe.finish()
    if not outs:
        raise RuntimeError(f"{method}: no navigation outputs")
    counts = dict(getattr(pipe.navigator, "aid_counts", {}) or {})
    return outs, snaps, np.asarray(zupt), np.asarray(latency), initial, (fusion if hybrid else None), counts


def static_drift(run, outs):
    """Horizontal error growth rate (m/s) over each true rest interval of at least STATIC_MIN_S."""
    ts = np.array([o.t_sensor_ns for o in outs], dtype=np.int64)
    pt, vt, _, _ = ds.truth_in_nav(run, ts)
    err = np.array([o.p for o in outs])[:, :2] - pt[:, :2]
    rest = np.linalg.norm(vt, axis=1) <= 0.01
    rates, i, n = [], 0, len(ts)
    while i < n:
        if not rest[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and rest[j + 1]:
            j += 1
        dur = (ts[j] - ts[i]) * 1e-9
        if dur >= STATIC_MIN_S:
            rates.append(float(np.linalg.norm(err[j] - err[i]) / dur))
        i = j + 1
    return rates


def case(spec):
    group, ident = spec
    if group in ("development", "validation"):
        base = acc.DEVELOPMENT_SEED_BASE if group == "development" else acc.VALIDATION_SEED_BASE
        tr = ds.make_trajectory(ident, seed_base=base)
        return f"{group[0].upper()}{ident:02d}", tr.run, tr.lever, tr.tags, tr.violation_s, tr.seed
    if group == "previous_held_out":
        return cmp.case(("held_out", ident))
    if group == "s3_named":
        return cmp.case(("development", ident))
    return cmp.case(("s2_development", ident))


def specs(partition):
    if partition == "development":
        return ([("development", i) for i in range(acc.DEVELOPMENT_COUNT)] + [("s3_named", k) for k in s5.S3_KEYS] +
                [("s2_named", k) for k in S2_DEVELOPMENT])
    if partition == "validation":
        return [("validation", i) for i in range(acc.VALIDATION_COUNT)]
    if partition == "faults":
        return [("s2_named", k) for k in FAULTS]
    return [("previous_held_out", i) for i in range(cmp.COUNT)]


def task(args):
    spec, methods = args
    key, run, lever, tags, violations, seed = case(spec)
    raws = tuple(sm.raw_stream(run, _profile(), GYRO_OFFSET))
    digest = hashlib.sha256(repr(raws).encode()).hexdigest()
    rows, ref_ts = [], None
    for method in methods:
        try:
            outs, snaps, z, lat, init, fusion, counts = navigate(raws, method, run.period_ns, lever)
        except Exception as exc:  # a fault scenario must not stop the study; it fails AC10 instead
            rows.append({"case": key, "method": method, "finished": False, "error": repr(exc)})
            continue
        ts = [o.t_sensor_ns for o in outs]
        if ref_ts is None:
            ref_ts = ts
        row = cmp.metrics(run, outs, snaps, z, violations)
        p = np.array([o.p for o in outs])
        row.update(case=key, method=method, partition=spec[0], seed=seed, tags=tags, raw_sha256=digest,
                   lever_arm_m=list(lever), same_epochs_as_first_method=ts == ref_ts, finished=True,
                   finite=bool(np.isfinite(p).all() and np.isfinite([o.q for o in outs]).all()),
                   static_drift_rates_m_s=static_drift(run, outs), pooled_latency_us=float(np.mean(lat) / 1000),
                   fusion_interface=fusion,
                   aid_counts={k: v for k, v in counts.items() if isinstance(v, (int, float))})
        rows.append(row)
    return rows


def run_partition(partition, methods, workers):
    from multiprocessing import Pool
    jobs = [(s, methods) for s in specs(partition)]
    with Pool(workers) as pool:
        return [r for rows in pool.map(task, jobs) for r in rows]


def benchmark(methods, samples=3000, repeats=3):
    """Serial PC latency per navigation output (construction excluded, first 1 s dropped, best of repeats)."""
    _, run, lever, *_ = case(("validation", 0))
    raws = tuple(sm.raw_stream(run, _profile(), GYRO_OFFSET))[:run.nav_start_index + samples + 100]
    rows = []
    for method in methods:
        best = None
        for _ in range(repeats):
            lat = navigate(raws, method, run.period_ns, lever)[3][100:] / 1000
            if best is None or lat.mean() < best.mean():
                best = lat
        rows.append({"method": method, "samples": len(best), "mean_us": float(best.mean()),
                     "p50_us": float(np.percentile(best, 50)), "p95_us": float(np.percentile(best, 95)),
                     "p99_us": float(np.percentile(best, 99)), "max_us": float(best.max())})
    return rows


def summary(rows):
    out = {}
    for m in sorted({r["method"] for r in rows}):
        rr = [r for r in rows if r["method"] == m and r.get("finished")]
        if not rr:
            continue
        nees = [r["nees_position_per_dof"] for r in rr if r["nees_position_per_dof"] is not None]
        drift = [x for r in rr for x in r["static_drift_rates_m_s"]]
        out[m] = {"n": len(rr),
                  "ate_median_m": float(np.median([r["ate_horizontal_m"] for r in rr])),
                  "ate_mean_m": float(np.mean([r["ate_horizontal_m"] for r in rr])),
                  "heading_rmse_median_deg": float(np.median([r["heading_rmse_deg"] for r in rr])),
                  "false_zupt_total": int(sum(r["false_zupt_updates"] for r in rr)),
                  "false_zupt_trajectories": int(sum(r["false_zupt_updates"] > 0 for r in rr)),
                  "zupt_total": int(sum(r["zupt_updates"] for r in rr)),
                  "nees_per_dof_median": float(np.median(nees)) if nees else None,
                  "nees_over_10": int(sum(x > 10 for x in nees)),
                  "static_drift_median_m_s": float(np.median(drift)) if drift else None,
                  "static_intervals": len(drift)}
    return out


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(f"{path} exists; results are never overwritten (use --out)")
    path.write_text(json.dumps(value, indent=1, default=float) + "\n")


def fault_table(rows):
    out = {}
    for r in rows:
        out.setdefault(r["case"], {})[r["method"]] = r
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("stage", choices=("development", "validation", "previous_held_out", "all"))
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2)))
    ap.add_argument("--variant", default="S6_deterministic", help="frozen S6 variant for validation")
    a = ap.parse_args(argv)
    avail = availability()
    optional = [m for m, why in avail.items() if why is None]
    env = {"python": platform.python_version(), "numpy": np.__version__, "machine": platform.machine(),
           "cpus": os.cpu_count(), "version": VERSION, "synthetic_only": True}
    stages = ("development", "validation", "previous_held_out") if a.stage == "all" else (a.stage,)
    t0 = time.time()
    for stage in stages:
        if stage == "development":
            methods = BASELINES + tuple(VARIANTS) + tuple(optional)
        else:
            methods = BASELINES + (a.variant,) + tuple(optional)
        rows = run_partition(stage, methods, a.workers)
        res = {"environment": env, "partition": stage, "methods": methods, "skipped_optional": avail,
               "summary": summary(rows), "rows": rows}
        if stage == "validation":
            faults = run_partition("faults", methods, a.workers)
            lat = benchmark(BASELINES + (a.variant,))
            res.update(fault_rows=faults, latency=lat,
                       acceptance=acc.evaluate(rows, lat, fault_table(faults), s6=a.variant),
                       criteria=dict(acc.CRITERIA))
        res["runtime_s"] = time.time() - t0
        dump(a.out / f"{stage}.json", res)
        print(stage, json.dumps(res["summary"], indent=0, default=float)[:4000])
        if "acceptance" in res:
            print({k: v["pass"] for k, v in res["acceptance"].items()})


if __name__ == "__main__":
    main()
