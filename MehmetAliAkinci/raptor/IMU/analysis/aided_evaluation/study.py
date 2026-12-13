"""Complete stage S2 evaluation (ZUPT/ZARU error-state INS); writes results/zupt_zaru_ins/ (PC only: numpy, matplotlib).

    python -m algorithms.zupt_zaru_ins evaluate [--include-long] [--skip-benchmark] [--mc-runs N] [--quick]

Parts (evidence class in brackets):
  thresholds     detector thresholds re-derived from the DEVELOPMENT partition and compared with the YAML [measured
                 recordings, development only]
  synthetic      21 labelled scenarios x 4 modes + oracle and ablations; detector confusion metrics [simulation]
  consistency    Monte Carlo NEES/NIS, uncertainty vs error, update-rate ablation, unobservable-state covariance
                 [simulation]
  observability  numerical rank / null space of the stacked H Phi [theory, numerical]
  static         IMUSTATICV1 (regression dataset, NOT unseen validation) in the four modes + hard-reset ablation
                 [measured hardware recording, offline replay]
  detector_real  detector diagnostics on the EVALUATION partition (static protocol label; rotation recordings with a
                 gyro-magnitude motion reference that is NOT independent truth) [measured recordings]
  rotations      registered rotation recordings, baseline vs combined [measured recordings]
  sensitivity    threshold scale, window, minimum duration and exit hysteresis, one at a time [simulation + measured]
  long           ALLAN 5 h, only with --include-long (it is the noise-model source: not independent) [measured]
  benchmark      PC timing of the parts and the pipelines [measured on this PC only]

Per-sample navigation CSVs: datasets/processed/<recording>/zupt_zaru_ins/<profile>/<mode>/ (ignored by Git).
"""
from array import array
from dataclasses import replace
from datetime import datetime, timezone
import csv
import hashlib
import json
import math
from pathlib import Path
import platform
import sys
import time
from types import SimpleNamespace

import numpy as np

from algorithms.baseline_ins import load_default_mounting
from algorithms.baseline_ins import replay as ins_replay
from algorithms.zupt_zaru_ins import AidedNavigationPipeline, load_config
from algorithms.zupt_zaru_ins.config import DEFAULT_CONFIG, STATISTICS
from algorithms.zupt_zaru_ins.detector import StationaryDetector
from analysis.aided_evaluation.partitions import DEFAULT_PARTITIONS, Partitions
from analysis.navigation_evaluation.metrics import (DEG, NavSeries, orientation_change_deg, stationary_metrics,
                                                    vertical_rotation_deg)
from calibration import profiles
from calibration import replay as cal_replay

IMU_ROOT = Path(__file__).resolve().parents[2]
OUT = IMU_ROOT / "results" / "zupt_zaru_ins"
PROCESSED = IMU_ROOT / "datasets" / "processed"
FORMAT = "raptor-imu-s2-evaluation/1"
STATIC_TAG = "IMUSTATICV1"
LONG_TAG = "ALLAN"
LONG_DECIMATION = 50                      # 5 h replay: keep every 50th epoch (0.5 s) for the metrics (memory)
CHECKPOINTS = (10, 60, 120, 300)          # + the end of the recording (570.55 s for IMUSTATICV1)
MOTION_RATE_DEG_S = 5.0                   # gyro-magnitude motion reference of the rotation recordings (S1 study)
STATIC_MODES = ("baseline", "zupt", "zaru", "combined")


def _jsonable(x):
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if isinstance(x, np.ndarray):
        return _jsonable(x.tolist())
    if isinstance(x, (np.floating, float)):
        v = float(x)
        return v if math.isfinite(v) else None
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class AidedSeries(NavSeries):
    """NavSeries plus the S2 columns: detector state and statistics, ZUPT/ZARU results, bias estimates."""

    def __init__(self):
        super().__init__()
        self._aid = []
        self.updates = []

    def __call__(self, out):
        self._keep(out)
        for res in (out.zupt, out.zaru):
            if res is not None:
                self.updates.append((out.elapsed_s, res.name, res.reason, bool(res.accepted),
                                     res.nis if res.nis is not None else math.nan, *res.residual))

    def _keep(self, out):
        NavSeries.__call__(self, out)
        st = out.det_stats if out.det_stats is not None else (math.nan,) * 6
        self._aid.append((1.0 if out.det_state == "stationary" else 0.0, *st, *(out.bg_ins or (0.0,) * 3),
                          *(out.ba_ins or (0.0,) * 3)))

    def finalize(self):
        super().finalize()
        a = np.array(self._aid, dtype=float)
        self.stationary = a[:, 0].astype(bool)
        self.det_stats = a[:, 1:7]
        self.bg_ins, self.ba_ins = a[:, 7:10], a[:, 10:13]
        self._aid = None
        return self

    def update_arrays(self, kind):
        rows = [u for u in self.updates if u[1] == kind]
        if not rows:
            return None
        return {"t": np.array([u[0] for u in rows]), "reason": [u[2] for u in rows],
                "accepted": np.array([u[3] for u in rows]), "nis": np.array([u[4] for u in rows]),
                "residual": np.array([u[5:8] for u in rows])}


class DecimatedAidedSeries(AidedSeries):
    """For multi-hour replays (1.8 M samples would need several GB as Python rows): keeps every n-th output and the
    last one for the metrics, the detector state and time of EVERY output (exact detector statistics), and counts the
    update results instead of storing them."""

    def __init__(self, every):
        super().__init__()
        self.every = int(every)
        self._i = 0
        self._last = None
        self._full_t = array("d")
        self._full_st = bytearray()
        self.update_counts = {}

    def __call__(self, out):
        self._full_t.append(out.elapsed_s)
        self._full_st.append(1 if out.det_state == "stationary" else 0)
        for res in (out.zupt, out.zaru):
            if res is not None:
                key = f"{res.name}:{res.reason}"
                self.update_counts[key] = self.update_counts.get(key, 0) + 1
        if self._i % self.every == 0:
            self._keep(out)
            self._last = None
        else:
            self._last = out
        self._i += 1

    def finalize(self):
        if self._last is not None:
            self._keep(self._last)
            self._last = None
        super().finalize()
        self.full = SimpleNamespace(t=np.frombuffer(self._full_t, dtype=float).copy(),
                                    stationary=np.frombuffer(bytes(self._full_st), dtype=np.uint8).astype(bool),
                                    n=len(self._full_t))
        self._full_t = self._full_st = None
        return self


class Study:
    # Replay seam (stage S3 reuses the study with the NHC pipeline): pipeline class and output folder name
    pipeline_cls = AidedNavigationPipeline
    algorithm = "zupt_zaru_ins"

    def __init__(self, out=OUT, include_long=False, skip_benchmark=False, benchmark_samples=60000, mc_runs=25,
                 write_csv=True, quick=False, progress=print):
        self.out = Path(out)
        self.include_long = include_long
        self.skip_benchmark = skip_benchmark
        self.benchmark_samples = benchmark_samples
        self.mc_runs = mc_runs
        self.write_csv = write_csv
        self.quick = quick
        self.progress = progress
        self.config = load_config()
        self.partitions = Partitions()
        self.profile = profiles.load_profile("validated_default")
        self.mounting = load_default_mounting()
        self.inputs = {}
        self.written = []
        self.timing = {}

    # --- helpers ----------------------------------------------------------------------------------------------------

    def folder(self, tag):
        try:
            return cal_replay.find_recording(tag)
        except FileNotFoundError:
            return None

    def _input(self, folder):
        if folder.name not in self.inputs:
            self.inputs[folder.name] = {"csv_sha256": cal_replay.sha256_file(folder / "imu_raw.csv"),
                                        "role": self.partitions.role(folder.name.split("_")[0])}

    def replay(self, folder, cfg, label, write_csv=None, csv_every=1, sink=None):
        sink = AidedSeries() if sink is None else sink
        out_dir = PROCESSED / folder.name / self.algorithm / self.profile.profile_id / label
        wc = self.write_csv if write_csv is None else write_csv
        meta = ins_replay.replay(
            folder, self.profile, self.mounting, None, out_dir=out_dir, write_csv=wc, csv_every=csv_every, sink=sink,
            pipeline_factory=lambda md: self.pipeline_cls.for_recording(md, self.profile, self.mounting, cfg),
            algorithm=self.algorithm)
        if sink.n:
            sink.finalize()
        return sink, meta

    def _timed(self, name, fn):
        t0 = time.perf_counter()
        r = fn()
        self.timing[name] = time.perf_counter() - t0
        return r

    # --- parts ------------------------------------------------------------------------------------------------------

    def thresholds(self):
        from analysis.aided_evaluation.thresholds import derive
        self.progress("thresholds (development partition only)")
        d = derive(self.config.detector, self.config.base.gravity_m_s2, profile=self.profile, mounting=self.mounting,
                   partitions=self.partitions, progress=self.progress)
        det = self.config.detector
        cmp = {}
        for name, t in d["thresholds"].items():
            used = det.exit_accel_change_m_s2 if name == "accel_change" else det.entry[name]
            cmp[name] = {"derived_si": t["derived_si"], "config_si": used,
                         "config_minus_derived_rel": (used - t["derived_si"]) / t["derived_si"]}
        d["config_comparison"] = cmp
        for k in d["inputs_sha256"]:
            self.inputs.setdefault(k, {"csv_sha256": d["inputs_sha256"][k],
                                       "role": self.partitions.role(k.split("_")[0])})
        return d

    def synthetic(self):
        from analysis.aided_evaluation import scenarios as S
        from analysis.aided_evaluation.synthetic_eval import evaluate_scenario
        only = {"05", "09a", "16", "17a", "17b"} if self.quick else None
        results, keep = [], {}
        for sc in S.build_all(only):
            t0 = time.perf_counter()
            res, series, _ = evaluate_scenario(sc, self.config)
            res["wall_time_s"] = time.perf_counter() - t0
            results.append(res)
            if sc.number in ("05", "16", "17a", "17b", "17c", "09a"):
                keep[sc.number] = {"scenario": sc, "series": series}
            c = res["navigation"].get("combined", {})
            self.progress(f"  {sc.number} {sc.name}: detector F1 "
                          f"{res['detector']['combined'].get('f1')}, final horizontal error baseline "
                          f"{res['navigation']['baseline'].get('final_horizontal_error_m', float('nan')):.3f} m, "
                          f"combined {c.get('final_horizontal_error_m', float('nan')):.3f} m")
        return results, keep

    def consistency(self):
        from analysis.aided_evaluation import consistency as C
        self.progress(f"Monte Carlo consistency ({self.mc_runs} runs x 2 detector variants)")
        mc, series = C.monte_carlo(runs=self.mc_runs, cfg=self.config,
                                   progress=lambda m: None if not m.endswith("/%d" % self.mc_runs) else self.progress(m))
        self.progress("update-rate ablation")
        rate = C.rate_ablation(progress=None)
        self.progress("covariance of the unobservable states")
        unobs = C.unobservable_sigma(progress=None)
        return {"monte_carlo": mc, "rate_ablation": rate, "unobservable_states": unobs}, series

    def observability(self):
        from analysis.aided_evaluation.observability import study
        return study()

    def static(self):
        folder = self.folder(STATIC_TAG)
        if folder is None:
            return None, {}
        self._input(folder)
        runs = [(m, self.config.with_mode(m)) for m in STATIC_MODES]
        runs.append(("hard_reset_ablation", self.config.with_mode("combined").with_overrides(
            zupt=replace(self.config.zupt, method="hard_reset_ablation"))))
        runs.append(("combined_no_recovery_ablation", self.config.with_mode("combined").with_overrides(
            zupt=replace(self.config.zupt, recovery_after_s=None))))
        series, metrics = {}, {}
        for name, cfg in runs:
            self.progress(f"{folder.name}: {name}")
            sink, meta = self.replay(folder, cfg, name, write_csv=self.write_csv and "ablation" not in name)
            nav = meta["navigation"]
            m = stationary_metrics(sink, checkpoints_s=CHECKPOINTS)
            m.update({"mode": name, "ablation": "ablation" in name, "navigation_status": nav["status"],
                      "counts": nav["counts"], "aiding_counts": nav.get("counts_aiding"),
                      "updates": nav.get("updates"), "replay_wall_time_s": meta["run"]["wall_time_s"],
                      "navigation_csv": (meta["output"]["folder"] + "/navigation.csv")
                      if self.write_csv and "ablation" not in name else None})
            m["detector"] = self._detector_activity(sink)
            m["final_bias_estimates"] = {"gyro_deg_s": (sink.bg_ins[-1] * DEG).tolist(),
                                         "accel_m_s2": sink.ba_ins[-1].tolist()}
            m["velocity_final_check"] = self._velocity_check(sink)
            series[name] = sink
            metrics[name] = m
        base = metrics["baseline"]
        keys = ("final_horizontal_drift_m", "final_vertical_drift_m", "final_drift_3d_m", "position_rmse_3d_m",
                "position_rmse_horizontal_m", "final_speed_m_s", "velocity_rmse_m_s")
        for name, m in metrics.items():
            m["improvement_vs_baseline_pct"] = {k: 100.0 * (1.0 - m[k] / base[k]) if base[k] else None for k in keys}
            m["improvement_vs_baseline_pct"]["abs_yaw_relative_final_deg"] = (
                100.0 * (1.0 - abs(m["yaw_relative_final_deg"]) / abs(base["yaw_relative_final_deg"]))
                if base["yaw_relative_final_deg"] else None)
        metrics["baseline"]["s1_reproduction"] = self._s1_reproduction(base)
        return (folder, series), metrics

    @staticmethod
    def _detector_activity(s):
        st = s.stationary
        trans = np.diff(st.astype(int))
        n_entries, n_exits = int(np.sum(trans == 1)), int(np.sum(trans == -1))
        runs_moving, cur = [], 0
        for x in st:
            if not x:
                cur += 1
            elif cur:
                runs_moving.append(cur)
                cur = 0
        if cur:
            runs_moving.append(cur)
        dt = float(np.median(np.diff(s.t))) if s.n > 1 else 0.01
        first = np.nonzero(st)[0]
        return {"stationary_fraction": float(st.mean()), "entries": n_entries, "exits": n_exits,
                "first_stationary_s": float(s.t[first[0]]) if len(first) else None,
                "moving_intervals": len(runs_moving),
                "longest_moving_interval_s": float(max(runs_moving) * dt) if runs_moving else 0.0,
                "moving_time_s": float((~st).sum() * dt)}

    @staticmethod
    def _velocity_check(s):
        """Velocity at the end against the ZUPT measurement noise: is the residual velocity explained by R?"""
        v = s.v[-1]
        sig = s.sigma[-1, 3:6] if s.has_sigma else None
        out = {"final_velocity_m_s": v.tolist(), "final_sigma_v_m_s": sig.tolist() if sig is not None else None,
               "normalized": (np.abs(v) / sig).tolist() if sig is not None else None,
               "mean_speed_last_10s_m_s": float(np.linalg.norm(s.v[s.t >= s.t[-1] - 10.0], axis=1).mean()),
               "detector_state_at_end": "stationary" if s.stationary[-1] else "moving"}
        st = np.nonzero(s.stationary)[0]
        if len(st) and not s.stationary[-1]:
            i = st[-1]
            out.update({"last_stationary_s": float(s.t[i]), "velocity_at_last_stationary_sample_m_s": s.v[i].tolist(),
                        "note": "the detector left STATIONARY before the end of the recording; the final velocity "
                                "includes the motion (or disturbance) after that exit"})
        return out

    @staticmethod
    def _s1_reproduction(m):
        p = IMU_ROOT / "results" / "baseline_ins" / "summary.json"
        if not p.exists():
            return {"available": False}
        s1 = json.loads(p.read_text(encoding="utf-8"))["static"]["B"]
        d = {}
        for k in ("final_position_m", "final_velocity_m_s"):
            a, b = np.array(m[k]), np.array(s1[k])
            d[k] = {"s2_baseline_mode": a.tolist(), "s1_published": b.tolist(),
                    "max_abs_difference": float(np.abs(a - b).max())}
        for k in ("yaw_relative_final_deg", "orientation_change_final_deg"):
            d[k] = {"s2_baseline_mode": m[k], "s1_published": s1[k], "abs_difference": abs(m[k] - s1[k])}
        d["identical_within_1e-9_relative"] = all(
            v.get("max_abs_difference", v.get("abs_difference")) <= 1e-9 * max(1.0, float(np.max(np.abs(
                v.get("s1_published"))))) for v in d.values())
        return d

    def _calibrated(self, folder):
        from analysis.aided_evaluation.thresholds import calibrated_samples
        samples, cal = calibrated_samples(folder, self.profile, self.mounting)
        return samples, cal

    def detector_real(self, cache):
        """Detector diagnostics on the evaluation partition (no fabricated confusion matrices)."""
        rows = []
        p = self.partitions
        groups = [("regression", p.eval_regression), ("evaluation_stationary", p.eval_stationary),
                  ("evaluation_motion", p.eval_motion), ("diagnostic", p.eval_diagnostic)]
        for group, tags in groups:
            for tag in tags:
                folder = self.folder(tag)
                if folder is None:
                    rows.append({"tag": tag, "group": group, "available": False})
                    continue
                self._input(folder)
                samples, cal = cache.get(tag) or self._calibrated(folder)
                cache[tag] = (samples, cal)
                row = {"tag": tag, "group": group, "available": True, "experiment_id": folder.name,
                       "ready_samples": len(samples)}
                if not samples:
                    sr = cal.startup_result
                    row["startup_rejected"] = ";".join(sr.reasons) if sr and sr.reasons else "no ready sample"
                    rows.append(row)
                    continue
                row.update(self._detector_on(samples, self.config.detector, group))
                rows.append(row)
                self.progress(f"  detector {tag} ({group}): stationary {row['stationary_fraction']:.3f}, "
                              f"entries {row['entries']}")
        return rows

    def _detector_on(self, samples, det_cfg, group):
        det = StationaryDetector(det_cfg, self.config.base.gravity_m_s2, 10_000_000)
        st, reasons, rate = [], {}, []
        for s in samples:
            o = det.update(s)
            st.append(o.stationary)
            if o.transition == "exit" and o.reason:
                for r in str(o.reason).replace("exit:", "").split("+"):
                    reasons[r] = reasons.get(r, 0) + 1
            w = s.gyro_rad_s
            rate.append(math.sqrt(w[0] ** 2 + w[1] ** 2 + w[2] ** 2) * DEG)
        st, rate = np.array(st), np.array(rate)
        d = np.diff(st.astype(int))
        out = {"stationary_fraction": float(st.mean()), "entries": int(np.sum(d == 1)), "exits": int(np.sum(d == -1)),
               "exit_reasons": ";".join(f"{k}:{v}" for k, v in sorted(reasons.items()))}
        moving_ref = rate > MOTION_RATE_DEG_S
        if group in ("evaluation_motion", "diagnostic"):
            # gyro-magnitude reference (NOT independent truth): samples with |w| > 5 deg/s are certainly moving
            out.update({"reference": f"|w| > {MOTION_RATE_DEG_S} deg/s (gyro-derived, not independent truth)",
                        "reference_moving_samples": int(moving_ref.sum()),
                        "stationary_while_reference_moving": int(np.sum(st & moving_ref)),
                        "stationary_fraction_outside_reference_motion": float(st[~moving_ref].mean())
                        if np.any(~moving_ref) else None})
        else:
            out.update({"reference": "protocol label: sensor at rest for the whole recording",
                        "recall_at_rest": float(st.mean())})
        return out

    def rotations(self, modes=("baseline", "combined")):
        from analysis.calibration_study.registry import Registry
        reg = Registry()
        rows = []
        for tag in sorted(reg.references):
            folder = self.folder(tag)
            role = self.partitions.role(tag)
            if folder is None:
                rows.append({"tag": tag, "available": False, "partition_role": role})
                continue
            self._input(folder)
            for mode in modes:
                sink, meta = self.replay(folder, self.config.with_mode(mode), mode, write_csv=False)
                nav = meta["navigation"]
                init = nav["initialization"] or {}
                ref = reg.references[tag]
                row = {"tag": tag, "experiment_id": folder.name, "available": True, "partition_role": role,
                       "axis": reg.axis_of[tag], "reference_deg": ref, "mode": mode,
                       "initialized": bool(init.get("succeeded")),
                       "startup_reasons": ";".join(init.get("reasons") or [])}
                if row["initialized"] and sink.n > 1:
                    vr = vertical_rotation_deg(sink.q)
                    rate = np.linalg.norm(sink.gyro, axis=1) * DEG
                    moving = np.nonzero(rate > MOTION_RATE_DEG_S)[0]
                    end = (min(int(np.searchsorted(sink.t, sink.t[moving[-1]] + 1.0)), sink.n - 1)
                           if len(moving) else sink.n - 1)
                    ac = nav.get("counts_aiding") or {}
                    row.update({"navigation_s": float(sink.t[-1]), "status": nav["status"],
                                "vertical_rotation_deg": float(vr[end]),
                                "vertical_rotation_error_deg": float(vr[end] - ref),
                                "rotation_after_motion_deg": float(vr[-1] - vr[end]),
                                "final_horizontal_m": float(np.hypot(*sink.p[-1, :2])),
                                "final_vertical_m": float(sink.p[-1, 2]),
                                "max_speed_m_s": float(np.linalg.norm(sink.v, axis=1).max()),
                                "final_speed_m_s": float(np.linalg.norm(sink.v[-1])),
                                "stationary_fraction": float(sink.stationary.mean()),
                                "zupt_accepted": ac.get("zupt_accepted", 0), "zupt_rejected": ac.get("zupt_rejected", 0),
                                "zaru_accepted": ac.get("zaru_accepted", 0), "zaru_rejected": ac.get("zaru_rejected", 0),
                                "zupt_recoveries": ac.get("zupt_recoveries", 0)})
                rows.append(row)
            r = [x for x in rows if x["tag"] == tag and x.get("vertical_rotation_deg") is not None]
            self.progress(f"  {tag}: " + (", ".join(f"{x['mode']} {x['vertical_rotation_error_deg']:+.2f} deg, "
                                                    f"{x['final_horizontal_m']:.2f} m" for x in r)
                                          if r else "not initialized"))
        return rows

    def sensitivity(self, cache):
        """One-at-a-time variation of the detector design values. Detector metrics on a synthetic subset (labels)
        and on real recordings (protocol label / gyro reference); combined-mode navigation on the synthetic subset
        for the threshold scale."""
        from analysis.aided_evaluation import scenarios as S
        from analysis.aided_evaluation.metrics import detector_metrics
        from analysis.aided_evaluation.synthetic_eval import calibrated_stream, labels_at, navigate, run_detector
        from analysis.aided_evaluation.metrics import TruthComparison
        from analysis.aided_evaluation.synthetic_eval import gyro_residual_offset
        det0 = self.config.detector
        grid = [("nominal", det0)]
        for k in (0.5, 0.75, 1.5, 2.0, 3.0):
            grid.append((f"threshold_x{k}", replace(det0, entry={n: v * k for n, v in det0.entry.items()},
                                                     exit_accel_change_m_s2=det0.exit_accel_change_m_s2 * k)))
        for w in (0.25, 1.0):
            grid.append((f"window_{w}s", replace(det0, window_s=w)))
        for m in (0.1, 1.0):
            grid.append((f"min_stationary_{m}s", replace(det0, min_stationary_s=m)))
        for e in (1.0, 2.0):
            grid.append((f"exit_factor_{e}", replace(det0, exit_factor=e)))
        grid.append(("no_accel_change_test", replace(det0, exit_accel_change_m_s2=None, instant_accel_change_m_s2=None)))
        syn = {sc.number: (sc, calibrated_stream(sc.run)) for sc in S.build_all({"05", "09a", "10", "11a", "16", "17b"})}
        real = [t for t in (STATIC_TAG, *self.partitions.eval_stationary, *self.partitions.eval_motion)
                if t in cache and cache[t][0]]
        rows = []
        for name, det in grid:
            agg = {"TP": 0, "TN": 0, "FP": 0, "FN": 0}
            fsd, lat_e, lat_x = 0.0, [], []
            for num, (sc, samples) in syn.items():
                t, pred, _ = run_detector(samples, det)
                m = detector_metrics((t - t[0]) / 1e9, labels_at(sc, t), pred)
                for k in agg:
                    agg[k] += m[k]
                fsd += m["false_stationary_duration_s"]
                if m["entry_latency"]["mean_s"] is not None:
                    lat_e.append(m["entry_latency"]["mean_s"])
                if m["exit_latency"]["mean_s"] is not None:
                    lat_x.append(m["exit_latency"]["mean_s"])
            P = agg["TP"] / (agg["TP"] + agg["FP"]) if agg["TP"] + agg["FP"] else None
            R = agg["TP"] / (agg["TP"] + agg["FN"]) if agg["TP"] + agg["FN"] else None
            row = {"setting": name, "synthetic_precision": P, "synthetic_recall": R,
                   "synthetic_f1": 2 * P * R / (P + R) if P and R else (0.0 if R == 0 else None),
                   "synthetic_false_stationary_s": fsd,
                   "synthetic_mean_entry_latency_s": float(np.mean(lat_e)) if lat_e else None,
                   "synthetic_mean_exit_latency_s": float(np.mean(lat_x)) if lat_x else None}
            stat_frac, false_moving = [], 0
            for tag in real:
                d = self._detector_on(cache[tag][0], det, "evaluation_motion" if tag in self.partitions.eval_motion
                                      else "evaluation_stationary")
                if tag in self.partitions.eval_motion:
                    false_moving += d["stationary_while_reference_moving"]
                else:
                    stat_frac.append(d["stationary_fraction"])
            row.update({"real_rest_recordings": len(stat_frac),
                        "real_rest_mean_stationary_fraction": float(np.mean(stat_frac)) if stat_frac else None,
                        "real_rest_min_stationary_fraction": float(np.min(stat_frac)) if stat_frac else None,
                        "real_motion_stationary_while_rate_above_5deg_s": false_moving})
            if name == "nominal" or name.startswith("threshold_"):
                cfg = self.config.with_overrides(detector=det).with_mode("combined")
                for num in ("05", "16", "17b", "11a"):
                    sc = syn[num][0]
                    outs, pipe, _ = navigate(sc.run, cfg)
                    cmp = TruthComparison(sc.run, outs, gyro_residual_offset(pipe))
                    row[f"nav_{num}_final_horizontal_error_m"] = cmp.summary()["final_horizontal_error_m"]
            rows.append(row)
            self.progress(f"  sensitivity {name}: F1 {row['synthetic_f1']}, rest fraction "
                          f"{row['real_rest_mean_stationary_fraction']}")
        return rows

    def long_replay(self):
        folder = self.folder(LONG_TAG)
        if folder is None:
            return {"available": False}
        self._input(folder)
        out = {"role": "noise-model source (development): NOT independent evidence; long-duration behaviour only"}
        for mode in ("combined",):
            self.progress(f"{folder.name}: 5 h replay, {mode} (explicitly requested)")
            sink, meta = self.replay(folder, self.config.with_mode(mode), mode, write_csv=False,
                                     sink=DecimatedAidedSeries(LONG_DECIMATION))
            m = stationary_metrics(sink, checkpoints_s=(60, 600, 1800, 3600, 7200, 14400))
            m.update({"navigation_status": meta["navigation"]["status"],
                      "aiding_counts": meta["navigation"].get("counts_aiding"),
                      "update_results": sink.update_counts,
                      "detector": self._detector_activity(sink.full),
                      "metrics_sampling": f"every {LONG_DECIMATION}th epoch and the last one (RMS / max over these); "
                                          "detector statistics and update counts over every epoch",
                      "velocity_final_check": self._velocity_check(sink)})
            out[mode] = m
        return out

    # --- main -------------------------------------------------------------------------------------------------------

    def run(self):
        started = datetime.now(timezone.utc)
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / "figures").mkdir(exist_ok=True)
        thr = self._timed("thresholds", self.thresholds)
        self._write_json("threshold_derivation.json", thr)
        obs = self._timed("observability", self.observability)
        self._write_json("observability.json", obs)
        self.progress("synthetic scenarios (simulation)")
        syn, syn_keep = self._timed("synthetic", self.synthetic)
        cons, mc_series = self._timed("consistency", self.consistency)
        self._write_json("consistency.json", cons)
        static_data, static = self._timed("static", self.static)
        self.progress("detector on the evaluation partition")
        cache = {}
        det_real = self._timed("detector_real", lambda: self.detector_real(cache))
        self.progress("rotation recordings")
        rot = self._timed("rotations", self.rotations)
        self.progress("sensitivity")
        sens = self._timed("sensitivity", lambda: self.sensitivity(cache))
        long = (self._timed("long", self.long_replay) if self.include_long
                else {"not_run": "only on explicit request (--include-long)"})
        bench = None
        if not self.skip_benchmark and static_data:
            from analysis.aided_evaluation import benchmark
            self.progress("benchmark (this PC)")
            bench = self._timed("benchmark", lambda: benchmark.run(static_data[0], samples=self.benchmark_samples,
                                                                    profile=self.profile, progress=self.progress))
            self._write_json("benchmark_pc.json", bench)
        from analysis.aided_evaluation import figures
        figs = []
        self.progress("figures")
        figures.make_all(self.out / "figures", figs, static_data=static_data, static=static, syn=syn,
                         syn_keep=syn_keep, cons=cons, mc_series=mc_series, rot=rot, sens=sens, bench=bench,
                         obs=obs, thr=thr, config=self.config)
        summary = {
            "format": FORMAT, "created_utc": started.isoformat(timespec="seconds"),
            "stage": "S2 ZUPT/ZARU error-state INS (RESEARCH.md)",
            "evidence_classes": {
                "synthetic, consistency": "simulation",
                "observability": "theory, numerical",
                "static": "measured hardware recording (IMUSTATICV1, regression dataset, not unseen validation)",
                "detector_real, rotations": "measured hardware recordings, offline replay; no dynamic position truth",
                "benchmark": "measured on this PC only; not a Raspberry Pi measurement"},
            "config": self.config.metadata(), "profile": self.profile.profile_id, "partition": self.partitions.metadata(),
            "thresholds": {"config_comparison": thr["config_comparison"], "instant_exit_derived": thr["instant_exit"]},
            "observability": {k: {"rank": v["rank"], "expected": v["expected_rank"],
                                  "theory_spans_null_space": v["theory_spans_null_space"]}
                              for k, v in obs["cases"].items()},
            "synthetic": syn, "consistency": cons, "static": static, "detector_real": det_real,
            "rotation_recordings": rot, "sensitivity": sens, "long_recording": long, "benchmark": bench,
            "figures": figs, "wall_time_s": self.timing,
        }
        self._write_json("summary.json", summary)
        self.written += [f"figures/{f}" for f in figs]
        self._csvs(syn, cons, static, det_real, rot, sens)
        from analysis.aided_evaluation.report import write_report
        write_report(self.out / "report.md", summary)
        self.written.append("report.md")
        self._manifest(started)
        return summary

    def _write_json(self, name, data):
        (self.out / name).write_text(json.dumps(_jsonable(data), indent=1) + "\n", encoding="utf-8")
        self.written.append(name)

    def _csvs(self, syn, cons, static, det_real, rot, sens):
        rows = []
        for r in syn:
            for mode, d in r["detector"].items():
                rows.append({"number": r["number"], "scenario": r["name"], "category": r["category"],
                             "detector_mode": mode, **{k: d.get(k) for k in (
                                 "TP", "TN", "FP", "FN", "precision", "recall", "f1", "false_stationary_rate",
                                 "false_stationary_duration_s", "longest_false_stationary_s", "missed_stationary_s")},
                             "entry_latency_mean_s": d["entry_latency"]["mean_s"],
                             "exit_latency_mean_s": d["exit_latency"]["mean_s"]})
        self._write_csv("synthetic_detector.csv", rows)
        rows = []
        for r in syn:
            for mode, m in r["navigation"].items():
                if not m.get("navigated"):
                    rows.append({"number": r["number"], "scenario": r["name"], "mode": mode, "navigated": False})
                    continue
                rows.append({"number": r["number"], "scenario": r["name"], "mode": mode, "oracle": m["oracle"],
                             "ablation": m["ablation"], "status": m["status"],
                             **{k: m[k] for k in ("final_horizontal_error_m", "max_horizontal_error_m",
                                                  "final_vertical_error_m", "position_rmse_3d_m",
                                                  "velocity_rmse_m_s", "final_tilt_error_deg", "final_yaw_error_deg")},
                             "zupt_accepted": m["zupt"]["accepted"], "zupt_attempted": m["zupt"]["attempted"],
                             "zupt_accepted_while_moving": m["zupt"]["accepted_while_truly_moving"],
                             "zupt_mean_nis": m["zupt"]["mean_nis"], "zaru_accepted": m["zaru"]["accepted"],
                             "zaru_accepted_while_moving": m["zaru"]["accepted_while_truly_moving"],
                             "zaru_mean_nis": m["zaru"]["mean_nis"],
                             "zupt_recoveries": m["aiding_counts"].get("zupt_recoveries", 0)})
        self._write_csv("synthetic_navigation.csv", rows)
        rows = [{"number": r["number"], "scenario": r["name"], **f} for r in syn for f in r["findings"]]
        self._write_csv("synthetic_findings.csv", rows)
        rows = []
        for mode, m in (static or {}).items():
            for cp in m["checkpoints"]:
                rows.append({"mode": mode, "ablation": m["ablation"], **cp})
        self._write_csv("static_checkpoints.csv", rows)
        rows = []
        for mode, m in (static or {}).items():
            u = (m.get("updates") or {}).get("updates", {})
            rows.append({"mode": mode, "ablation": m["ablation"], **{k: m[k] for k in (
                "final_horizontal_drift_m", "final_vertical_drift_m", "final_drift_3d_m", "position_rmse_3d_m",
                "final_speed_m_s", "velocity_rmse_m_s", "yaw_relative_final_deg", "orientation_change_final_deg")},
                **{f"improvement_{k}_pct": v for k, v in m["improvement_vs_baseline_pct"].items()},
                "stationary_fraction": m["detector"]["stationary_fraction"],
                "zupt_accepted": (u.get("zupt") or {}).get("accepted"), "zupt_mean_nis": (u.get("zupt") or {}).get(
                    "mean_nis"), "zaru_accepted": (u.get("zaru") or {}).get("accepted"),
                "zaru_mean_nis": (u.get("zaru") or {}).get("mean_nis"),
                "final_gyro_bias_estimate_deg_s": " ".join(f"{x:.5f}" for x in m["final_bias_estimates"]["gyro_deg_s"]),
                "final_accel_bias_estimate_m_s2": " ".join(f"{x:.4f}" for x in m["final_bias_estimates"]["accel_m_s2"])})
        self._write_csv("static_modes.csv", rows)
        self._write_csv("detector_real.csv", det_real)
        self._write_csv("rotation_recordings.csv", rot)
        self._write_csv("sensitivity.csv", sens)
        rows = []
        for scen, d in cons["rate_ablation"]["results"].items():
            for name, v in d.items():
                rows.append({"scenario": scen, "variant": name, **v})
        self._write_csv("rate_ablation.csv", rows)

    def _write_csv(self, name, rows):
        if not rows:
            return
        keys = []
        for r in rows:
            for k in r:
                if k not in keys:
                    keys.append(k)
        with open(self.out / name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys, lineterminator="\n")
            w.writeheader()
            for r in rows:
                w.writerow({k: (f"{v:.9g}" if isinstance(v, float) else v) for k, v in r.items()})
        self.written.append(name)

    def _manifest(self, started):
        import matplotlib
        import yaml
        from algorithms.zupt_zaru_ins import __version__
        manifest = {
            "format": "raptor-imu-analysis-manifest/1", "analysis": "zupt_zaru_ins_evaluation",
            "created_utc": started.isoformat(timespec="seconds"),
            "command": "python -m algorithms.zupt_zaru_ins evaluate" + (" --include-long" if self.include_long else "")
                       + (" --skip-benchmark" if self.skip_benchmark else "")
                       + (f" --mc-runs {self.mc_runs}" if self.mc_runs != 25 else "") + (" --quick" if self.quick else ""),
            "algorithm_version": __version__, "inputs": self.inputs,
            "config": {"path": str(DEFAULT_CONFIG.relative_to(IMU_ROOT)).replace("\\", "/"),
                       "sha256": self.config.sha256, "base_config_sha256": self.config.base.sha256
                       if hasattr(self.config.base, "sha256") else None},
            "partitions": {"path": str(DEFAULT_PARTITIONS.relative_to(IMU_ROOT)).replace("\\", "/"),
                           "sha256": _sha(DEFAULT_PARTITIONS)},
            "profile": {"id": self.profile.profile_id, "sha256": self.profile.sha256},
            "software": {"python": sys.version.split()[0], "numpy": np.__version__,
                         "matplotlib": matplotlib.__version__, "pyyaml": yaml.__version__,
                         "platform": platform.platform()},
            "outputs": {name: _sha(self.out / name) for name in sorted(set(self.written))
                        if (self.out / name).exists()},
        }
        (self.out / "analysis_manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")


def refresh_report(out=OUT):
    """Rewrite report.md from summary.json (after a change of the report layout only; no result is recomputed) and
    update the report checksum in analysis_manifest.json, recording when and why."""
    from analysis.aided_evaluation.report import write_report
    out = Path(out)
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    write_report(out / "report.md", summary)
    path = out / "analysis_manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["outputs"]["report.md"] = _sha(out / "report.md")
    manifest.setdefault("report_refreshes", []).append(
        {"utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
         "command": "python -m algorithms.zupt_zaru_ins report",
         "note": "report.md rewritten from the unchanged summary.json (layout only)"})
    path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    return out / "report.md"
