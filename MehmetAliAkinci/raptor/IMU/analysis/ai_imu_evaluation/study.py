"""Stage S5 evaluation: S1-S3 and S5 (fixed / learned covariance) on identical held-out synthetic trajectories,
causality, covariance consistency, real-recording replay (regression and stability only: no dynamic ground truth
exists), pretrained-model compatibility and run-time latency.

    python -m algorithms.ai_imu evaluate [--quick] [--model DIR] [--parts a,b]

Held-out set: the 12 TEST trajectories of the synthetic family (dataset.split_indices, never used for training or
model selection) and the 8 named S3 vehicle scenarios C1-C3, V1-V4 (analysis.nhc_evaluation.scenarios; generated
independently of the family). Every method sees the same raw stream (sm.raw_stream with the same GYRO_OFFSET, same
calibration profile B, same S1 startup) and is scored against the same truth.

Methods: S1 = mode baseline, S2 = combined (ZUPT + ZARU), S3_nhc = NHC only (the same aiding information as S5),
S3 = nhc_zupt_zaru (the S3 design), S5_fixed, S5_learned. The S3 configuration receives the true lever arm when the
trajectory has one; S5 receives the same lever arm as its initial t_c_i.

Metrics (dx = truth - estimate in the navigation frame of the S1 startup, TruthComparison convention):
    ATE      RMSE of the 3-D / horizontal position error over every navigation epoch (no re-alignment: all methods
             start from the same pose; yaw = 0 by convention)
    RTE      mean over path-length windows (1, 2, 4 m; one start per second) of |R_e0^T dp_e - R_t0^T dp_t| / L (%)
    heading  RMS / final / max |yaw error| (deg)
    NEES     position (3 dof) and navigation (p, v, attitude: 9 dof) every 1 s from the 15-state covariance
             (S5: right-invariant 21-state P mapped to the S1 error convention, navigator.mapping_15); mean NEES/dof
             and the fraction of epochs inside the two-sided 95 % chi-square interval of one epoch
"""
import argparse
import hashlib
import json
import math
import multiprocessing as mp
import time
from pathlib import Path

import numpy as np

from analysis.ai_imu_evaluation import dataset as ds

IMU_ROOT = Path(__file__).resolve().parents[2]
OUT = IMU_ROOT / "results" / "ai_imu"
FORMAT = "raptor-imu-s5-evaluation/1"
METHODS = {"S1_strapdown": ("s3", "baseline"), "S2_zupt_zaru": ("s3", "combined"), "S3_nhc": ("s3", "nhc"),
           "S3_nhc_zupt_zaru": ("s3", "nhc_zupt_zaru"), "S5_fixed": ("s5", "fixed"), "S5_learned": ("s5", "learned")}
S3_KEYS = ("C1", "C2", "C3", "V1", "V2", "V3", "V4_2", "V4_5")
RTE_LENGTHS_M = (1.0, 2.0, 4.0)
NEES_EVERY = 100
GROUPS = ("slip", "vibration", "slow_motion", "constant_velocity", "bumps", "lever_arm", "mounting_error")
PARTS = ("synthetic", "causality", "real_data", "compatibility", "benchmark")


def _rms(x):
    x = np.asarray(x, dtype=float)
    return float(np.sqrt(np.mean(x ** 2))) if x.size else float("nan")


def _jsonable(x):
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if isinstance(x, np.ndarray):
        return _jsonable(x.tolist())
    if isinstance(x, (np.floating, float)):
        return float(x) if math.isfinite(float(x)) else None
    if isinstance(x, np.integer):
        return int(x)
    return x


# --- held-out trajectories ------------------------------------------------------------------------------------------

def held_out_specs(quick=False):
    test = sorted(ds.split_indices()["test"])
    specs = [("family", i) for i in test] + [("s3", k) for k in S3_KEYS]
    return specs[::4] if quick else specs


def trajectory(spec):
    """(key, run, lever, tags, violation_s, description) of a held-out trajectory."""
    kind, ident = spec
    if kind == "family":
        tr = ds.make_trajectory(ident)
        return tr.key, tr.run, tuple(tr.lever), list(tr.tags), list(tr.violation_s), tr.description
    from analysis.nhc_evaluation import scenarios as NS
    sc = NS.build_all(only=(ident,))[0]
    tags = ["s3_" + sc.category]
    if sc.category == "violation":
        tags.append({"V1": "slip", "V2": "slip", "V3": "bumps"}.get(ident[:2], "mounting_error"))
    if any(sc.lever):
        tags.append("lever_arm")
    return f"S3{ident}", sc.run, tuple(sc.lever), tags, list(sc.violation_s), sc.description


def make_pipeline(method, run, lever, model_dir=None, profile=None):
    from analysis.aided_evaluation.synthetic_eval import _profile
    profile = profile or _profile()
    kind, mode = METHODS[method]
    if kind == "s3":
        from algorithms.nhc_ins import NhcNavigationPipeline, load_config
        cfg = load_config(mode=mode)
        if cfg.nhc_enabled and any(lever):
            cfg = cfg.with_nhc(lever_arm_m=tuple(lever))
        return NhcNavigationPipeline(profile, config=cfg, covariance=True, period_ns=run.period_ns)
    from algorithms.ai_imu import AiImuNavigationPipeline, load_config
    cfg = load_config(mode=mode, model=model_dir).with_overrides(lever_arm_m=tuple(lever))
    return AiImuNavigationPipeline(profile, config=cfg, period_ns=run.period_ns)


def navigate(run, pipe, raws=None, nees_every=NEES_EVERY):
    """(outputs, {k: 15x15 P}) of one run through the complete runtime path."""
    from analysis import synthetic_motion as sm
    from analysis.aided_evaluation.synthetic_eval import _profile
    from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
    outs, snaps = [], {}
    for raw in (raws if raws is not None else sm.raw_stream(run, _profile(), GYRO_OFFSET)):
        o = pipe.process(raw)
        if o is None:
            continue
        outs.append(o)
        if nees_every and o.step in ds.INTEGRATED and pipe.navigator.covariance is not None:
            k = int(round(o.t_sensor_ns / run.period_ns))
            if k % nees_every == 0:
                snaps[k] = np.array(pipe.navigator.covariance.P, dtype=float)
    pipe.finish()
    return outs, snaps


def _chi2_interval(dof, z=1.959963984540054):
    from analysis.aided_evaluation.metrics import chi2_mean_bounds
    return chi2_mean_bounds(dof, 1, z)


def score(run, outs, pipe, snaps):
    from algorithms.ai_imu.train import rpe_windows
    from analysis.aided_evaluation.metrics import DEG, TruthComparison, quat_matrix
    from analysis.aided_evaluation.synthetic_eval import gyro_residual_offset
    cmp = TruthComparison(run, outs, gyro_residual_offset(pipe))
    dx = cmp.dx
    h = np.hypot(dx[:, 0], dx[:, 1])
    yaw = dx[:, 8] * DEG
    nav = [o for o in outs if o.step in ds.INTEGRATED]
    t_ns = np.array([o.t_sensor_ns for o in nav], dtype=np.int64)
    p_t, _, R_t, _ = ds.truth_in_nav(run, t_ns)
    path = float(np.sum(np.linalg.norm(np.diff(p_t[:, :2], axis=0), axis=1)))
    m = {"epochs": int(len(h)), "duration_s": float(cmp.t[-1]), "path_length_m": path,
         "ate_rmse_3d_m": _rms(np.linalg.norm(dx[:, 0:3], axis=1)), "ate_rmse_horizontal_m": _rms(h),
         "final_horizontal_m": float(h[-1]), "max_horizontal_m": float(h.max()),
         "final_horizontal_pct_of_path": 100.0 * float(h[-1]) / path if path > 0 else None,
         "final_vertical_m": float(abs(dx[-1, 2])), "velocity_rmse_m_s": _rms(np.linalg.norm(dx[:, 3:6], axis=1)),
         "heading_rmse_deg": _rms(yaw), "final_heading_error_deg": float(yaw[-1]),
         "max_abs_heading_error_deg": float(np.abs(yaw).max()),
         "final_tilt_error_deg": float(np.hypot(dx[-1, 6], dx[-1, 7]) * DEG)}
    w = rpe_windows(R_t, p_t, RTE_LENGTHS_M)
    if w is not None:
        i0, i1, ls, dp_t = w
        p_e = np.array([o.p for o in nav])[::10]
        R_e = np.array([quat_matrix(o.q) for o in nav])[::10]
        dp_e = np.einsum("nji,nj->ni", R_e[i0], p_e[i1] - p_e[i0])
        rel = 100.0 * np.linalg.norm(dp_e - dp_t, axis=1) / ls
        m["rte_mean_pct"] = float(rel.mean())
        for L in RTE_LENGTHS_M:
            sel = ls == L
            m[f"rte_{L:g}m_pct"] = float(rel[sel].mean()) if sel.any() else None
    if snaps:
        idx = {int(k): j for j, k in enumerate(cmp.k)}
        nees_p, nees_9 = [], []
        for k, P in sorted(snaps.items()):
            j = idx.get(int(k))
            if j is None or not np.all(np.isfinite(P)):
                continue
            e = dx[j]
            try:
                nees_p.append(float(e[:3] @ np.linalg.solve(P[:3, :3], e[:3])))
                nees_9.append(float(e[:9] @ np.linalg.solve(P[:9, :9], e[:9])))
            except np.linalg.LinAlgError:
                continue
        for name, vals, dof in (("position", nees_p, 3), ("navigation9", nees_9, 9)):
            lo, hi = _chi2_interval(dof)
            v = np.array(vals)
            m[f"nees_{name}_mean_per_dof"] = float(v.mean() / dof) if v.size else None
            m[f"nees_{name}_inside_95_fraction"] = float(np.mean((v >= lo) & (v <= hi))) if v.size else None
    cov = pipe.navigator.covariance
    if cov is not None:
        hl = cov.health()
        m["covariance_finite"] = bool(hl.get("finite"))
        m["covariance_check_failures"] = len(hl.get("failures", [])) if "failures" in hl else (
            0 if hl.get("positive_semidefinite") else 1)
    meta = pipe.navigator.metadata()
    m["status"] = meta.get("status")
    return m


def _run_task(args):
    spec, method, model_dir = args
    key, run, lever, tags, viol, desc = trajectory(spec)
    t0 = time.perf_counter()
    pipe = make_pipeline(method, run, lever, model_dir)
    outs, snaps = navigate(run, pipe)
    m = score(run, outs, pipe, snaps)
    m.update({"trajectory": key, "method": method, "tags": tags, "lever_arm_m": list(lever),
              "violation_windows_s": viol, "description": desc, "wall_s_in_pool": time.perf_counter() - t0})
    return m


# --- study ------------------------------------------------------------------------------------------------------------

class Study:
    def __init__(self, out=OUT, model_dir=None, quick=False, workers=8, parts=None, progress=print):
        self.out, self.quick, self.workers, self.progress = Path(out), quick, workers, progress
        self.parts = tuple(parts) if parts else PARTS
        from algorithms.ai_imu import load_config
        cfg = load_config(mode="learned", model=model_dir)
        self.model_dir = cfg.model_dir()
        self.has_model = self.model_dir is not None and (Path(self.model_dir) / "model.npz").is_file()
        self.methods = [m for m in METHODS if m != "S5_learned" or self.has_model]
        prev = self.out / "summary.json"
        self.summary = json.loads(prev.read_text(encoding="utf-8")) if prev.exists() and parts else {}

    def run(self):
        self.out.mkdir(parents=True, exist_ok=True)
        from algorithms.ai_imu import upstream
        self.summary.update({"format": FORMAT, "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "quick": self.quick,
                             "methods": self.methods, "upstream": upstream.provenance(),
                             "model": self._model_info()})
        for part in self.parts:
            t0 = time.perf_counter()
            self.progress(f"{part} ...")
            self.summary[part] = getattr(self, part)()
            self.summary.setdefault("timing_s", {})[part] = time.perf_counter() - t0
        (self.out / "summary.json").write_text(json.dumps(_jsonable(self.summary), indent=1) + "\n",
                                               encoding="utf-8")
        from analysis.ai_imu_evaluation import report
        report.write(self.summary, self.out)
        return self.summary

    def _model_info(self):
        if not self.has_model:
            return {"available": False, "path": str(self.model_dir) if self.model_dir else None}
        card = json.loads((Path(self.model_dir) / "model.json").read_text(encoding="utf-8"))
        return {"available": True, "path": str(Path(self.model_dir).relative_to(IMU_ROOT)), "model_id":
                card.get("model_id"), "weights_sha256": card.get("weights_sha256"),
                "training": {k: card.get("training", {}).get(k) for k in
                             ("dataset_id", "best_epoch", "stop", "epochs_run", "best_val_loss",
                              "fixed_covariance_val_loss", "epoch0_val_loss")}}

    # synthetic comparison on identical held-out trajectories
    def synthetic(self):
        specs = held_out_specs(self.quick)
        tasks = [(s, m, str(self.model_dir) if self.model_dir else None) for s in specs for m in self.methods]
        with mp.get_context("spawn").Pool(self.workers) as pool:
            rows = pool.map(_run_task, tasks, chunksize=1)
        rows.sort(key=lambda r: (r["trajectory"], list(METHODS).index(r["method"])))
        _write_csv(self.out / "runs.csv", rows)
        return {"trajectories": sorted({r["trajectory"] for r in rows}), "rows": rows,
                "aggregate": aggregate(rows, self.methods)}

    # causal inference: perturbing samples after K changes nothing before K
    def causality(self):
        from analysis import synthetic_motion as sm
        from analysis.aided_evaluation.synthetic_eval import _profile
        from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
        key, run, lever, *_ = trajectory(("s3", "V1"))
        prof = _profile()
        raws = list(sm.raw_stream(run, prof, GYRO_OFFSET))
        K = run.nav_start_index + 1500
        import dataclasses
        bumped = [r if i < K else dataclasses.replace(r, accel_m_s2=(r.accel_m_s2[0] + 3.0, *r.accel_m_s2[1:]),
                                                        gyro_rad_s=(*r.gyro_rad_s[:2], r.gyro_rad_s[2] - 0.5))
                  for i, r in enumerate(raws)]
        res = {"trajectory": key, "perturbation": "raw accel x + 3 m/s^2, gyro z - 0.5 rad/s from sample K on",
               "K_sample": K}
        sid_K = raws[K].sample_id
        for method in [m for m in ("S5_fixed", "S5_learned") if m in self.methods]:
            a, _ = navigate(run, make_pipeline(method, run, lever, self.model_dir, prof), raws, nees_every=0)
            b, _ = navigate(run, make_pipeline(method, run, lever, self.model_dir, prof), bumped, nees_every=0)
            before = [(x, y) for x, y in zip(a, b) if x.sample_id is not None and x.sample_id < sid_K]
            after = [(x, y) for x, y in zip(a, b) if x.sample_id is not None and x.sample_id >= sid_K]

            def diff(pairs, attr):
                vals = [np.max(np.abs(np.asarray(getattr(x, attr), float) - np.asarray(getattr(y, attr), float)))
                        for x, y in pairs if getattr(x, attr) is not None and getattr(y, attr) is not None]
                return float(max(vals)) if vals else None
            res[method] = {"outputs_before_K": len(before), "outputs_after_K": len(after),
                           "max_abs_diff_before_K": {a_: diff(before, a_) for a_ in ("p", "v", "q", "meas_var")},
                           "max_abs_diff_after_K": {a_: diff(after, a_) for a_ in ("p", "v", "q", "meas_var")}}
            res[method]["causal"] = all(v == 0.0 for v in res[method]["max_abs_diff_before_K"].values()
                                        if v is not None)
        return res

    # real recordings: regression and stability only (no dynamic ground truth)
    def real_data(self):
        from algorithms.baseline_ins import load_default_mounting
        from algorithms.baseline_ins import replay as ins_replay
        from analysis.calibration_study.registry import Registry
        from analysis.navigation_evaluation.metrics import NavSeries, stationary_metrics, vertical_rotation_deg
        from calibration import profiles
        from calibration import replay as cal_replay
        prof, mounting = profiles.load_profile("validated_default"), load_default_mounting()
        processed = IMU_ROOT / "datasets" / "processed"

        def find(tag):
            try:
                return cal_replay.find_recording(tag)
            except (FileNotFoundError, ValueError):
                return None

        def replay(folder, method):
            from algorithms.ai_imu import AiImuNavigationPipeline, load_config
            from algorithms.nhc_ins import NhcNavigationPipeline, load_config as lc3
            kind, mode = METHODS[method]
            if kind == "s3":
                cfg, cls = lc3(mode=mode), NhcNavigationPipeline
            else:
                cfg, cls = load_config(mode=mode, model=self.model_dir), AiImuNavigationPipeline
            sink = NavSeries()
            meta = ins_replay.replay(folder, prof, mounting, None, out_dir=processed / folder.name / "ai_imu" /
                                     prof.profile_id / method, write_csv=False, sink=sink, algorithm="ai_imu",
                                     pipeline_factory=lambda md: cls.for_recording(md, prof, mounting, cfg))
            if sink.n:
                sink.finalize()
            return sink, meta

        out = {"note": "No moving-robot recording with ground truth exists. Static: the truth is p = 0, v = 0 "
                       "(drift). Hand rotations: only the vertical rotation angle has a reference; the hand "
                       "motion violates the vehicle (NHC) assumption of S3 and S5."}
        static_methods = [m for m in self.methods if m != "S3_nhc"]
        folder = find("IMUSTATICV1")
        if folder is not None:
            from analysis.validate_dataset import sha256_file
            sha0 = sha256_file(folder / "imu_raw.csv")
            static = {}
            for method in static_methods:
                sink, meta = replay(folder, method)
                m = stationary_metrics(sink, checkpoints_s=(10, 60, 120, 300))
                nav = meta["navigation"]
                m.update({"status": nav["status"], "covariance": (nav.get("covariance") or {}).get("health")})
                static[method] = m
                self.progress(f"  IMUSTATICV1 {method}: final horizontal {m['final_horizontal_drift_m']:.3f} m")
            out["IMUSTATICV1"] = static
            out["raw_integrity_unchanged"] = sha0 == sha256_file(folder / "imu_raw.csv")
        reg = Registry()
        tags = sorted(reg.references)
        if self.quick:
            tags = tags[:3]
        rows = []
        for tag in tags:
            folder = find(tag)
            if folder is None:
                rows.append({"tag": tag, "available": False})
                continue
            for method in ("S3_nhc_zupt_zaru", "S5_fixed", "S5_learned"):
                if method not in self.methods:
                    continue
                sink, meta = replay(folder, method)
                nav = meta["navigation"]
                init = nav.get("initialization") or {}
                row = {"tag": tag, "experiment_id": folder.name, "available": True, "method": method,
                       "reference_deg": reg.references[tag], "axis": reg.axis_of[tag],
                       "initialized": bool(init.get("succeeded"))}
                if row["initialized"] and sink.n > 1:
                    vr = vertical_rotation_deg(sink.q)
                    rate = np.linalg.norm(sink.gyro, axis=1) * 180.0 / math.pi
                    moving = np.nonzero(rate > 5.0)[0]
                    end = (min(int(np.searchsorted(sink.t, sink.t[moving[-1]] + 1.0)), sink.n - 1)
                           if len(moving) else sink.n - 1)
                    cov = nav.get("covariance") or {}
                    row.update({"status": nav["status"], "vertical_rotation_error_deg": float(vr[end] - row[
                        "reference_deg"]), "final_horizontal_m": float(np.hypot(*sink.p[-1, :2])),
                        "max_speed_m_s": float(np.linalg.norm(sink.v, axis=1).max()),
                        "covariance_finite": (cov.get("health") or {}).get("finite")})
                rows.append(row)
        out["rotation_recordings"] = rows
        out["rotation_summary"] = {}
        for method in ("S3_nhc_zupt_zaru", "S5_fixed", "S5_learned"):
            r = [x for x in rows if x.get("method") == method and x.get("vertical_rotation_error_deg") is not None]
            if r:
                e = np.array([x["vertical_rotation_error_deg"] for x in r])
                fh = np.array([x["final_horizontal_m"] for x in r])
                out["rotation_summary"][method] = {
                    "recordings": len(r), "rotation_error_abs_median_deg": float(np.median(np.abs(e))),
                    "rotation_error_abs_max_deg": float(np.abs(e).max()),
                    "final_horizontal_median_m": float(np.median(fh)), "final_horizontal_max_m": float(fh.max()),
                    "non_finite_covariance": sum(1 for x in r if x.get("covariance_finite") is False)}
        return out

    # pretrained upstream weights (KITTI) and the RAPTOR loader
    def compatibility(self):
        res = {"pretrained_source": "upstream README: https://www.dropbox.com/s/77kq4s7ziyvsrmi/temp.zip "
                                    "(iekfnets.p + normalize_factors.p, trained on KITTI)",
               "pretrained_download_2026_12_14": "failed: the link returns a Dropbox 'Error' HTML page (104 kB), "
                                                 "no zip archive; no other official mirror is referenced",
               "pretrained_files_present": any((IMU_ROOT / "third_party" / "ai-imu-dr" / "temp" / f).is_file()
                                               for f in ("iekfnets.p", "normalize_factors.p"))}
        try:
            import torch
            from algorithms.ai_imu.model import CausalMesNet, arrays_from_state_dict, torch_filter
            from algorithms.ai_imu.train import base_values
        except ImportError as exc:
            res["structural_check"] = f"skipped: {exc}"
            return res
        vals = base_values()
        rng = np.random.default_rng(1)
        u = rng.normal(size=(400, 6))
        loc, std = np.zeros(6), np.ones(6)
        torch.manual_seed(5)
        orig = torch_filter(vals, loc, std, causal=False)
        caus = torch_filter(vals, loc, std, causal=True)
        with torch.no_grad():
            for p in orig.mes_net.parameters():
                p.add_(0.3 * torch.randn_like(p))
        sd = orig.state_dict()
        keys_equal = list(sd) == list(caus.state_dict())
        shapes_equal = all(sd[k].shape == v.shape for k, v in caus.state_dict().items())
        caus.load_state_dict(sd)
        orig.eval(), caus.eval()
        with torch.no_grad():
            yo = orig.forward_nets(torch.tensor(u)).numpy()
            yc = caus.forward_nets(torch.tensor(u)).numpy()
        arr = arrays_from_state_dict(sd, loc, std)
        yn = CausalMesNet(arr, np.array([vals["cov_lat"], vals["cov_up"]])).batch(u)
        shifts = {}
        for s in range(0, 20):
            a, b = yc[40 + s:360 + s], yo[40:360]
            shifts[s] = float(np.max(np.abs(a / b - 1)))
        best = min(shifts, key=shifts.get)
        res["structural_check"] = {
            "state_dict_keys_identical": keys_equal, "state_dict_shapes_identical": shapes_equal,
            "upstream_state_dict_loads_into_causal_variant": True,
            "numpy_runtime_vs_torch_causal_max_rel_diff": float(np.max(np.abs(yn / yc - 1))),
            "causal_output_equals_upstream_output_delayed_by_samples": best,
            "max_rel_diff_at_that_delay": shifts[best],
            "interpretation": f"with identical weights the causal network output at sample k equals the upstream "
                              f"(centred, non-causal) output at k - {best}: the upstream network looks {best} "
                              f"samples ({best * 10} ms) into the future; the causal variant removes that look-ahead"}
        res["semantic_compatibility"] = (
            "KITTI weights would load (same keys and shapes) but are not transferable without re-training: trained on "
            "a car (OXTS RT3003 navigation-grade IMU, 5-15 m/s, KITTI normalization factors u_loc/u_std), whereas "
            "RAPTOR is a 0.05-0.8 m/s ground robot with a consumer MPU-6500; the network input normalization and the "
            "base covariances differ. Body axes are compatible (KITTI OXTS x forward, y left, z up = RAPTOR FLU), "
            "units are SI in both.")
        return res

    # run-time latency (single process, no I/O)
    def benchmark(self):
        import gc
        from analysis.aided_evaluation.benchmark import TARGET_US, _time_calls
        from analysis.navigation_evaluation.benchmark import _stats, load_samples, platform_info
        from algorithms.ai_imu import AiImuNavigationPipeline, load_config
        from algorithms.baseline_ins import load_default_mounting
        from algorithms.nhc_ins import NhcNavigationPipeline, load_config as lc3
        from calibration import profiles
        from calibration import replay as cal_replay
        try:
            folder = cal_replay.find_recording("IMUSTATICV1")
        except (FileNotFoundError, ValueError):
            return {"available": False}
        n = 6000 if self.quick else 30000
        prof, mounting = profiles.load_profile("validated_default"), load_default_mounting()
        metadata, raws = load_samples(folder, n)
        res = {"format": "raptor-imu-s5-benchmark/1", "platform": platform_info(), "target_us_per_sample": TARGET_US,
               "input": {"recording": folder.name, "samples": len(raws)},
               "measured": "single process, one thread, no I/O; full pipeline per raw sample (calibration + "
                           "navigation); components timed inside the full pipeline",
               "pipelines": {}, "components": {}}
        for method in [m for m in ("S3_nhc_zupt_zaru", "S5_fixed", "S5_learned") if m in self.methods]:
            kind, mode = METHODS[method]
            if kind == "s3":
                pipe = NhcNavigationPipeline.for_recording(metadata, prof, mounting, lc3(mode=mode))
            else:
                pipe = AiImuNavigationPipeline.for_recording(metadata, prof, mounting,
                                                             load_config(mode=mode, model=self.model_dir))
            parts = {}
            gc.collect()
            clock = time.perf_counter_ns
            d = []
            for i, raw in enumerate(raws):
                t0 = clock()
                out = pipe.process(raw)
                d.append(clock() - t0)
                if out is not None and kind == "s5" and not parts:
                    nav = pipe.navigator
                    parts["iekf_propagate"] = _time_calls(nav.filter, "propagate")
                    parts["iekf_update"] = _time_calls(nav.filter, "update")
                    if nav.network is not None:
                        parts["network_step"] = _time_calls(nav.network, "step")
            pipe.finish()
            res["pipelines"][method] = _stats(d[len(d) // 10:])
            res["components"][method] = {k: _stats(v) for k, v in parts.items()}
            self.progress(f"  benchmark {method}: mean {res['pipelines'][method]['mean_us']:.0f} us, "
                          f"p99 {res['pipelines'][method]['p99_us']:.0f} us")
        res["note"] = ("PC measurement only. Raspberry Pi (ARM64) not measured: the run-time path needs numpy only "
                       "(no torch, scipy or matplotlib; upstream imports are satisfied by placeholders), so it is "
                       "expected to run there, at a latency still to be measured.")
        return res


def aggregate(rows, methods):
    keys = ("ate_rmse_horizontal_m", "ate_rmse_3d_m", "final_horizontal_m", "max_horizontal_m", "rte_mean_pct",
            "rte_2m_pct", "heading_rmse_deg", "velocity_rmse_m_s", "nees_position_mean_per_dof",
            "nees_navigation9_mean_per_dof", "nees_position_inside_95_fraction")

    def stats(rs):
        out = {"n": len(rs)}
        for k in keys:
            v = np.array([r[k] for r in rs if r.get(k) is not None], dtype=float)
            if v.size:
                out[k] = {"mean": float(v.mean()), "median": float(np.median(v)), "max": float(v.max())}
        out["covariance_failures"] = int(sum(r.get("covariance_check_failures") or 0 for r in rs))
        return out
    agg = {"all": {m: stats([r for r in rows if r["method"] == m]) for m in methods}, "groups": {}}
    for g in GROUPS + ("s3_compliant", "s3_violation"):
        sel = [r for r in rows if g in r["tags"]]
        if sel:
            agg["groups"][g] = {m: stats([r for r in sel if r["method"] == m]) for m in methods}
    by = {}
    for r in rows:
        by.setdefault(r["trajectory"], {})[r["method"]] = r
    paired = {}
    for a, b in (("S5_learned", "S5_fixed"), ("S5_fixed", "S3_nhc"), ("S5_learned", "S3_nhc"),
                 ("S5_learned", "S3_nhc_zupt_zaru"), ("S5_fixed", "S1_strapdown")):
        pairs = [(t[a]["ate_rmse_horizontal_m"], t[b]["ate_rmse_horizontal_m"]) for t in by.values() if a in t and b in t]
        if pairs:
            x = np.array(pairs)
            paired[f"{a}_vs_{b}"] = {"trajectories": len(x), "a_better": int(np.sum(x[:, 0] < x[:, 1])),
                                     "median_ratio_a_over_b": float(np.median(x[:, 0] / x[:, 1])),
                                     "geometric_mean_ratio": float(np.exp(np.mean(np.log(x[:, 0] / x[:, 1]))))}
    agg["paired_ate_horizontal"] = paired
    return agg


def _write_csv(path, rows):
    import csv
    cols = []
    for r in rows:
        for k in r:
            if k not in cols and not isinstance(r[k], (list, dict)):
                cols.append(k)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(cols + ["tags"])
        for r in rows:
            w.writerow([("" if r.get(c) is None else (f"{r[c]:.6g}" if isinstance(r[c], float) else r[c]))
                        for c in cols] + [";".join(r["tags"])])


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m analysis.ai_imu_evaluation.study")
    p.add_argument("--out", default=str(OUT))
    p.add_argument("--model")
    p.add_argument("--quick", action="store_true")
    p.add_argument("--parts")
    p.add_argument("--workers", type=int, default=8)
    a = p.parse_args(argv)
    Study(a.out, a.model, a.quick, a.workers, a.parts.split(",") if a.parts else None).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
