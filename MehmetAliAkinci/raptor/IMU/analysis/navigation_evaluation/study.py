"""Evaluation of the S1 strapdown INS baseline: synthetic suite, IMUSTATICV1 profile comparison, rotation recordings,
PC processing benchmark; writes results/baseline_ins/ (PC only: numpy, matplotlib).

    python -m algorithms.baseline_ins evaluate [--allow-experimental] [--include-long] [--skip-benchmark]

Outputs (small, tracked): summary.json, report.md, static_checkpoints.csv, rotation_recordings.csv,
synthetic_scenarios.csv, benchmark_pc.json, analysis_manifest.json, figures/*.png.
Per-sample navigation CSVs go to datasets/processed/<recording>/baseline_ins/<profile>/ (ignored by Git).
"""
from datetime import datetime, timezone
import csv
import json
import math
from pathlib import Path
import platform
import sys
import time

import numpy as np

from algorithms.baseline_ins import load_config, load_default_mounting
from algorithms.baseline_ins import replay as ins_replay
from analysis.navigation_evaluation import benchmark, figures, synthetic_suite
from analysis.navigation_evaluation.metrics import (DEG, G, NavSeries, orientation_change_deg, stationary_metrics,
                                                    vertical_rotation_deg)
from calibration import profiles
from calibration import replay as cal_replay

IMU_ROOT = Path(__file__).resolve().parents[2]
OUT = IMU_ROOT / "results" / "baseline_ins"
STATIC_TAG = "IMUSTATICV1"
LONG_TAG = "ALLAN"
FORMAT = "raptor-imu-ins-evaluation/1"
PROFILES = {"A": "raw_baseline", "B": "validated_default", "C": "experimental_gyro_scale"}


def _profile(letter):
    return profiles.load_profile(PROFILES[letter], allow_experimental=(letter == "C"))


def _jsonable(x):
    if isinstance(x, dict):
        return {k: _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return None if not math.isfinite(float(x)) else float(x)
    if isinstance(x, np.integer):
        return int(x)
    return x


def rotation_matrices(q):
    w, x, y, z = q[:, 0], q[:, 1], q[:, 2], q[:, 3]
    return np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], -1),
                     np.stack([2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], -1),
                     np.stack([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], -1)], 1)


def _double_integrate(a, dt):
    v = np.concatenate([np.zeros((1, 3)), np.cumsum(0.5 * (a[1:] + a[:-1]) * dt[1:, None], axis=0)])
    p = np.concatenate([np.zeros((1, 3)), np.cumsum(0.5 * (v[1:] + v[:-1]) * dt[1:, None], axis=0)])
    return v, p


def drift_decomposition(s):
    """Exact split of a_nav = R(t) f(t) + g_N into
        attitude term      [R(t) - R(0)] f(t)       gravity (and specific force) leaking through the orientation change
        specific-force term R(0) f(t) + g_N          initial leveling residual + accelerometer noise/bias change
    each integrated twice with the navigator's trapezoidal rule (the sum reproduces the navigator's position to
    the difference between its midpoint attitude and this per-sample split). Plus the first-order textbook
    prediction from the MEAN residual angular rate: x = g b_Ny t^3/6, y = -g b_Nx t^3/6 (diagnostic only)."""
    R = rotation_matrices(s.q)
    f = s.accel
    att = np.einsum("nij,nj->ni", R - R[0], f)
    sf = np.einsum("ij,nj->ni", R[0], f) + np.array([0.0, 0.0, -G])
    _, p_att = _double_integrate(att, s.dt)
    _, p_sf = _double_integrate(sf, s.dt)
    T = s.t[-1]
    b_nav = R[0] @ s.gyro.mean(axis=0)
    first_order = np.array([G * b_nav[1] * T ** 3 / 6, -G * b_nav[0] * T ** 3 / 6, 0.0])
    a0 = s.a_nav[0]
    return {
        "final_position_attitude_term_m": p_att[-1].tolist(),
        "final_position_specific_force_term_m": p_sf[-1].tolist(),
        "sum_of_terms_m": (p_att[-1] + p_sf[-1]).tolist(),
        "navigator_final_position_m": s.p[-1].tolist(),
        "attitude_term_share_of_horizontal": float(np.hypot(*p_att[-1, :2]) /
                                                   max(np.hypot(*(p_att[-1, :2] + p_sf[-1, :2])), 1e-12)),
        "mean_residual_rate_body_deg_s": (s.gyro.mean(axis=0) * DEG).tolist(),
        "mean_residual_rate_nav_deg_s": (b_nav * DEG).tolist(),
        "first_order_constant_bias_prediction_m": first_order.tolist(),
        "initial_residual_only_prediction_m": (0.5 * a0 * T ** 2).tolist(),
        "notes": "Diagnostic decomposition of the measured run, not a fitted model. The residual rate is the mean "
                 "calibrated rate of a sensor at rest (truth 0) over the same window; it is not constant in time, so "
                 "the constant-bias t^3 prediction is only an order-of-magnitude check.",
    }


class Study:
    def __init__(self, out=OUT, allow_experimental=False, include_long=False, benchmark_samples=60000,
                 skip_benchmark=False, progress=print):
        self.out = Path(out)
        self.letters = ["A", "B"] + (["C"] if allow_experimental else [])
        self.include_long = include_long
        self.benchmark_samples = benchmark_samples
        self.skip_benchmark = skip_benchmark
        self.progress = progress
        self.config = load_config()
        self.mounting = load_default_mounting()
        self.inputs = {}
        self.written = []

    def folder(self, tag):
        try:
            return cal_replay.find_recording(tag)
        except FileNotFoundError:
            return None

    def _input(self, folder):
        meta = cal_replay.load_metadata(folder)
        self.inputs[folder.name] = {"csv_sha256": cal_replay.sha256_file(folder / "imu_raw.csv"),
                                    "nominal_rate_hz": meta["sampling"]["nominal_rate_hz"]}

    # --- parts ------------------------------------------------------------------------------------------------------

    def synthetic(self):
        self.progress("synthetic scenarios (simulation)")
        t0 = time.perf_counter()
        res = synthetic_suite.run_all(progress=self.progress)
        return res, time.perf_counter() - t0

    def static(self):
        folder = self.folder(STATIC_TAG)
        if folder is None:
            return None, {}
        self._input(folder)
        series, metas, metrics = {}, {}, {}
        for letter in self.letters:
            prof = _profile(letter)
            self.progress(f"{folder.name}: profile {letter} ({prof.profile_id}), covariance on")
            sink = NavSeries()
            meta = ins_replay.replay(folder, prof, self.mounting, self.config, covariance=True, sink=sink)
            sink.finalize()
            series[letter] = (sink, prof.profile_id)
            metas[letter] = meta
            m = stationary_metrics(sink)
            m["profile_id"] = prof.profile_id
            m["profile_status"] = prof.status
            nav = meta["navigation"]
            m["navigation_status"] = nav["status"]
            m["counts"] = nav["counts"]
            m["initialization"] = nav["initialization"]
            m["covariance_health"] = nav["covariance"].get("health")
            m["replay_wall_time_s"] = meta["run"]["wall_time_s"]
            m["navigation_csv"] = meta["output"]["folder"] + "/navigation.csv"
            m["drift_decomposition"] = drift_decomposition(sink)
            metrics[letter] = m
        if "B" in series:
            metrics["B"]["independent_attitude_check"] = self._attitude_check(series["B"][0])
        return (folder, series, metas), metrics

    def _attitude_check(self, s):
        """The navigator's orientation change against the calibration study's independent numpy integration of the
        same calibrated body rates, and against its published value (results/calibration_study/static_drift.json)."""
        from analysis.calibration_study.static_drift import quaternion_attitude_error
        ind = quaternion_attitude_error(s.gyro, 0.01)
        nav = orientation_change_deg(s.q)
        d = {"navigator_final_deg": float(nav[-1]), "independent_numpy_final_deg": float(ind[-1]),
             "max_abs_difference_deg": float(np.abs(nav - ind).max()),
             "method": "analysis.calibration_study.static_drift.quaternion_attitude_error on the navigator's calibrated "
                       "body rates (dt 10 ms, midpoint rate, exact increment)"}
        p = IMU_ROOT / "results" / "calibration_study" / "static_drift.json"
        if p.exists():
            pub = json.loads(p.read_text(encoding="utf-8"))["attitude_error_3d_deg"]["final"]
            d["calibration_study_published_final_deg"] = pub
            d["difference_to_published_deg"] = float(nav[-1] - pub)
        return d

    MOTION_THRESHOLD_DEG_S = 5.0

    def rotations(self):
        """Replays of the registered rotation recordings. The INS rotation about the navigation vertical is reported
        at the end of the hand rotation (1 s after the last sample with |w| > 5 deg/s) and at the end of the
        recording; the reference is the executed hand rotation, so the first is the comparable quantity, the
        second also contains slow handling afterwards and residual-bias drift. The calibration study's
        independent projected-rate angle of the same recording is listed alongside."""
        from analysis.calibration_study.registry import Registry
        reg = Registry()
        study = self._calibration_study_angles()
        rows = []
        letters = [x for x in ("B", "C") if x in self.letters]
        for tag in sorted(reg.references):
            folder = self.folder(tag)
            role = reg.role(tag)
            if folder is None:
                rows.append({"tag": tag, "available": False, "role": role})
                continue
            self._input(folder)
            for letter in letters:
                prof = _profile(letter)
                sink = NavSeries()
                meta = ins_replay.replay(folder, prof, self.mounting, self.config, covariance=False, write_csv=False,
                                         sink=sink)
                nav = meta["navigation"]
                init = nav["initialization"] or {}
                ref = reg.references[tag]
                row = {"tag": tag, "experiment_id": folder.name, "available": True, "role": role,
                       "axis": reg.axis_of[tag], "reference_deg": ref, "profile_letter": letter,
                       "profile_id": prof.profile_id, "initialized": bool(init.get("succeeded")),
                       "startup_reasons": ";".join(init.get("reasons") or []),
                       "calibration_study_projected_deg": study.get(tag)}
                if row["initialized"] and sink.n > 1:
                    sink.finalize()
                    vr = vertical_rotation_deg(sink.q)
                    rate = np.linalg.norm(sink.gyro, axis=1) * DEG
                    moving = np.nonzero(rate > self.MOTION_THRESHOLD_DEG_S)[0]
                    end = (min(int(np.searchsorted(sink.t, sink.t[moving[-1]] + 1.0)), sink.n - 1)
                           if len(moving) else sink.n - 1)
                    row.update({
                        "navigation_s": float(sink.t[-1]), "status": nav["status"],
                        "motion_start_s": float(sink.t[moving[0]]) if len(moving) else None,
                        "motion_end_s": float(sink.t[end]),
                        "vertical_rotation_deg": float(vr[end]),
                        "vertical_rotation_error_deg": float(vr[end] - ref),
                        "vertical_rotation_error_pct": float(100 * (vr[end] - ref) / ref),
                        "vertical_rotation_end_of_recording_deg": float(vr[-1]),
                        "rotation_after_motion_deg": float(vr[-1] - vr[end]),
                        "tilt_change_final_deg": float(self._tilt_change(sink.q)),
                        "final_horizontal_m": float(np.hypot(*sink.p[-1, :2])), "final_vertical_m": float(sink.p[-1, 2]),
                        "max_speed_m_s": float(np.linalg.norm(sink.v, axis=1).max()),
                        "accel_saturated": nav["counts"].get("accel_saturated", 0),
                        "gyro_saturated": nav["counts"].get("gyro_saturated", 0),
                        "skipped": nav["counts"].get("skipped", 0), "bridged_steps": nav["counts"].get("bridged_steps", 0),
                        "initial_roll_deg": init.get("roll_deg"), "initial_pitch_deg": init.get("pitch_deg")})
                rows.append(row)
            self.progress(f"  {tag}: " + ", ".join(
                f"{r['profile_letter']} " + (f"{r['vertical_rotation_deg']:+.2f} deg at motion end, "
                                             f"{r['vertical_rotation_end_of_recording_deg']:+.2f} at the end "
                                             f"(ref {r['reference_deg']:+.0f})"
                                             if r.get("vertical_rotation_deg") is not None else
                                             f"not initialized ({r['startup_reasons']})")
                for r in rows if r["tag"] == tag and r.get("available")))
        return rows

    @staticmethod
    def _calibration_study_angles():
        path = IMU_ROOT / "results" / "calibration_study" / "gyroscope_recordings.csv"
        if not path.exists():
            return {}
        with open(path, newline="", encoding="utf-8") as f:
            return {r["tag"]: float(r["projected_offline_deg"]) for r in csv.DictReader(f)
                    if r.get("projected_offline_deg")}

    @staticmethod
    def _tilt_change(q):
        """Angle between the initial and final navigation z axis seen in the body (deg): tilt drift, yaw excluded."""
        R = rotation_matrices(q[[0, -1]])
        up0, up1 = R[0][2], R[1][2]
        return math.degrees(math.acos(max(-1.0, min(1.0, float(up0 @ up1)))))

    def long_replay(self):
        folder = self.folder(LONG_TAG)
        if folder is None:
            return {"available": False}
        self._input(folder)
        prof = _profile("B")
        self.progress(f"{folder.name}: 5 h replay, profile B, navigation only (explicitly requested)")
        sink = NavSeries()
        meta = ins_replay.replay(folder, prof, self.mounting, self.config, covariance=False, csv_every=100, sink=sink)
        sink.finalize()
        m = stationary_metrics(sink, checkpoints_s=(60, 600, 1800, 3600, 7200, 14400))
        m["navigation_status"] = meta["navigation"]["status"]
        m["counts"] = meta["navigation"]["counts"]
        return m

    # --- main -------------------------------------------------------------------------------------------------------

    def run(self):
        started = datetime.now(timezone.utc)
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / "figures").mkdir(exist_ok=True)
        figures.style()
        syn, syn_time = self.synthetic()
        static_data, static = self.static()
        self.progress("rotation recordings (initialization required: a 30 s stationary start)")
        rot = self.rotations()
        long = self.long_replay() if self.include_long else {"not_run": "only on explicit request (--include-long)"}
        bench = None
        if not self.skip_benchmark and static_data:
            self.progress("benchmark (this computer)")
            bench = benchmark.run(static_data[0], samples=self.benchmark_samples, progress=self.progress)
            (self.out / "benchmark_pc.json").write_text(json.dumps(_jsonable(bench), indent=1) + "\n",
                                                        encoding="utf-8")
            self.written.append("benchmark_pc.json")
        fig_dir = self.out / "figures"
        figs = []
        if static_data:
            _, series, _ = static_data
            figures.static_trajectory(series, fig_dir, figs)
            for letter in series:
                if letter == "B":
                    figures.static_states(series[letter][0], letter, series[letter][1], fig_dir, figs)
                    figures.uncertainty(series[letter][0], letter, series[letter][1], fig_dir, figs)
            figures.static_drift(series, fig_dir, figs)
            figures.gravity_residual(series, fig_dir, figs)
            figures.attitude_comparison(series, fig_dir, figs)
        figures.rotation_recordings(rot, fig_dir, figs)
        figures.synthetic(syn, fig_dir, figs)
        summary = {
            "format": FORMAT, "created_utc": started.isoformat(timespec="seconds"),
            "stage": "S1 classical unaided strapdown INS (RESEARCH.md)",
            "evidence_classes": {"synthetic": "simulation", "static": "measured hardware recording, offline replay",
                                 "rotations": "measured hardware recordings, offline replay",
                                 "benchmark": "measured on this PC only; not a Raspberry Pi measurement"},
            "config": self.config.metadata(), "mounting": self.mounting.metadata(),
            "profiles_evaluated": {k: PROFILES[k] for k in self.letters},
            "experimental_profile": ("evaluated offline for comparison with explicit --allow-experimental"
                                     if "C" in self.letters else "not evaluated (requires --allow-experimental)"),
            "synthetic": {"scenarios": [r.as_dict() for r in syn], "passed": sum(r.passed for r in syn),
                          "failed": sum(not r.passed and not r.skipped for r in syn),
                          "skipped": sum(bool(r.skipped) for r in syn), "wall_time_s": syn_time},
            "static": static, "rotation_recordings": rot, "long_recording": long,
            "benchmark": bench, "figures": figs,
        }
        (self.out / "summary.json").write_text(json.dumps(_jsonable(summary), indent=1) + "\n", encoding="utf-8")
        self.written += ["summary.json"] + [f"figures/{f}" for f in figs]
        self._csvs(syn, static, rot)
        from analysis.navigation_evaluation.report import write_report
        write_report(self.out / "report.md", summary)
        self.written.append("report.md")
        self._manifest(started)
        return summary

    def _csvs(self, syn, static, rot):
        rows = []
        for r in syn:
            for c in r.checks:
                rows.append({"number": r.number, "scenario": r.name, "check": c.name, "value": c.value,
                             "limit": c.limit, "lower": c.lo, "kind": c.kind, "ok": c.ok, "skipped": r.skipped})
        self._write_csv("synthetic_scenarios.csv", rows)
        rows = []
        for letter, m in (static or {}).items():
            for cp in m["checkpoints"]:
                rows.append({"profile": letter, "profile_id": m["profile_id"], **cp})
        self._write_csv("static_checkpoints.csv", rows)
        self._write_csv("rotation_recordings.csv", rot)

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
        try:
            import pandas
            pv = pandas.__version__
        except ImportError:
            pv = None
        manifest = {
            "format": "raptor-imu-analysis-manifest/1", "analysis": "baseline_ins_evaluation",
            "created_utc": started.isoformat(timespec="seconds"),
            "command": "python -m algorithms.baseline_ins evaluate" + (" --allow-experimental" if "C" in self.letters
                                                                        else "")
                       + (" --include-long" if self.include_long else ""),
            "inputs": self.inputs, "config_sha256": self.config.sha256,
            "profiles": {k: _profile(k).sha256 for k in self.letters},
            "software": {"python": sys.version.split()[0], "numpy": np.__version__, "matplotlib": matplotlib.__version__,
                         "pyyaml": yaml.__version__, "pandas": pv, "platform": platform.platform()},
            "outputs": sorted(self.written),
        }
        (self.out / "analysis_manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
