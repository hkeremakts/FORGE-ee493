"""Runs the calibration study: accelerometer, gyroscope rotations, static drift, reproduction of historical values."""
import math

import numpy as np

from analysis.calibration_study import AXES, accel, rotation, static_drift
from analysis.calibration_study.data import Rec
from calibration import profiles

DEG = 180 / math.pi


class Study:
    def __init__(self, reg, cfg, progress=print):
        self.reg = reg
        self.cfg = cfg
        self.progress = progress
        self.validated = profiles.load_profile("validated_default")
        self.experimental = profiles.load_profile("experimental_gyro_scale", allow_experimental=True)
        self.g = self.validated.gravity_m_s2
        self.missing = []        # registered recordings not on this computer
        self._cache = {}

    def rec(self, tag):
        if tag not in self._cache:
            folder = self.reg.folder(tag)
            if folder is None:
                self.missing.append(tag)
                return None
            self._cache[tag] = Rec(folder)
        return self._cache[tag]

    def release(self):
        self._cache.clear()

    # --- accelerometer ---------------------------------------------------------------------------------------------

    def accelerometer(self):
        self.progress("accelerometer: six-position fit (fit sets only) and independent validation")
        reg, g = self.reg, self.g
        hist_b = np.array(self.validated.accel_bias_m_s2)
        hist_k = np.array(self.validated.accel_scale)
        poses, fit_sets = [], {}
        for role in ("fit", "validation"):
            for set_name, mapping in reg.accel_sets(role).items():
                for label, tag in mapping.items():
                    reg.require_role(tag, role, f"accelerometer {role}")
                    rec = self.rec(tag)
                    if rec is None:
                        continue
                    st = accel.pose_statistics(rec)
                    st.update({"tag": tag, "set": set_name, "role": role, "pose": label})
                    poses.append(st)
                    if role == "fit":
                        fit_sets.setdefault(set_name, {})[label] = st["mean_m_s2"]
        complete = {k: v for k, v in fit_sets.items() if len(v) == 6}
        if len(complete) != len(reg.accel_sets("fit")):
            return {"available": False, "reason": "fit recordings missing", "missing": list(self.missing)}
        bias, scale = accel.fit_six_position(complete, g)
        per_set = {name: dict(zip(("bias_m_s2", "scale"), accel.fit_six_position({name: v}, g)))
                   for name, v in complete.items()}
        coefficient_sets = {"configured": (hist_b, hist_k), "reproduced": (bias, scale)}
        for st in poses:
            st["calibrated_mean_m_s2"] = accel.correct(st["mean_m_s2"], hist_b, hist_k)
            st["raw_vector"] = accel.pose_vector_error(st["mean_m_s2"], st["pose"], g)
            st["calibrated_vector"] = accel.pose_vector_error(st["calibrated_mean_m_s2"], st["pose"], g)
        metrics = {}
        for label, (b, k) in coefficient_sets.items():
            m = {}
            for set_name in ("SET01", "SET02", "SET03"):
                means = [st["mean_m_s2"] for st in poses if st["set"] == set_name]
                if not means:
                    continue
                samples = np.vstack([self.rec(st["tag"]).accel for st in poses if st["set"] == set_name])
                m[set_name] = {"role": next(st["role"] for st in poses if st["set"] == set_name),
                               "norm_rmse_of_means_raw": accel.norm_rmse_of_means(means, g),
                               "norm_rmse_of_means_calibrated": accel.norm_rmse_of_means(accel.correct(means, b, k), g),
                               "norm_rmse_of_samples_raw": accel.norm_rmse_of_samples(samples, g)[0],
                               "norm_rmse_of_samples_calibrated":
                                   accel.norm_rmse_of_samples(accel.correct(samples, b, k), g)[0]}
            metrics[label] = m
        tilt, tilt_metrics = [], {}
        for tag, item in reg.tilt_validation().items():
            reg.require_role(tag, "validation", "accelerometer tilt validation")
            rec = self.rec(tag)
            if rec is None:
                continue
            mean = rec.accel.mean(axis=0)
            row = {"tag": tag, "experiment_id": rec.id, "nominal": item["nominal"], "mean_m_s2": mean,
                   "raw": accel.tilt_diagnostics(mean, g),
                   "calibrated": accel.tilt_diagnostics(accel.correct(mean, hist_b, hist_k), g),
                   "csv_sha256": rec.csv_sha256, "_samples": rec.accel}
            tilt.append(row)
        for label, (b, k) in coefficient_sets.items():
            if tilt:
                means = [r["mean_m_s2"] for r in tilt]
                samples = np.vstack([r["_samples"] for r in tilt])
                tilt_metrics[label] = {
                    "norm_rmse_of_means_raw": accel.norm_rmse_of_means(means, g),
                    "norm_rmse_of_means_calibrated": accel.norm_rmse_of_means(accel.correct(means, b, k), g),
                    "norm_rmse_of_samples_raw": accel.norm_rmse_of_samples(samples, g)[0],
                    "norm_rmse_of_samples_calibrated": accel.norm_rmse_of_samples(accel.correct(samples, b, k), g)[0]}
        for r in tilt:
            r.pop("_samples")
        excluded = []
        for tag, reason in (reg.data["accelerometer"]["tilt"].get("excluded") or {}).items():
            rec = self.rec(tag)
            row = {"tag": tag, "reason": reason, "present": rec is not None, "used_in_results": False}
            if rec is not None:
                mean = rec.accel.mean(axis=0)
                row.update({"experiment_id": rec.id, "observed": accel.tilt_diagnostics(
                    accel.correct(mean, hist_b, hist_k), g), "csv_sha256": rec.csv_sha256})
            excluded.append(row)
        static_tag = self.reg.static["experiment"]
        self.reg.require_role(static_tag, "validation", "accelerometer static validation")
        static_rec = self.rec(static_tag)
        static = None
        if static_rec is not None:
            startup = self.reg.static["startup_s"]
            ev = static_rec.accel[static_rec.tn >= startup]
            static = {}
            for label, (b, k) in coefficient_sets.items():
                raw_rmse, raw_mean = accel.norm_rmse_of_samples(ev, g)
                cal_rmse, cal_mean = accel.norm_rmse_of_samples(accel.correct(ev, b, k), g)
                static[label] = {"raw_rmse": raw_rmse, "calibrated_rmse": cal_rmse, "raw_mean_norm": raw_mean,
                                 "calibrated_mean_norm": cal_mean, "samples": int(len(ev)),
                                 "reduction_percent": 100 * (1 - cal_rmse / raw_rmse)}
        return {"available": True, "gravity_m_s2": g,
                "fit": {"sets": sorted(complete), "bias_m_s2": bias, "scale": scale, "per_set": per_set,
                        "method": "bias=(u+d)/2, scale=(u-d)/(2g) per axis; u,d = mean over fit sets of the +/- pose "
                                  "means (raw counts x 9.80665/16384)"},
                "configured": {"bias_m_s2": hist_b, "scale": hist_k},
                "difference_reproduced_minus_configured": {"bias_m_s2": bias - hist_b, "scale": scale - hist_k},
                "poses": poses, "metrics": metrics, "tilt": tilt, "tilt_metrics": tilt_metrics,
                "excluded": excluded, "static": static}

    # --- gyroscope -------------------------------------------------------------------------------------------------

    def gyroscope(self):
        self.progress("gyroscope: rotation experiments (fit, diagnostic, validation)")
        rcfg = self.cfg["rotation"]
        hist = self.experimental.gyro_scale
        out = {"axes": {}, "method": rotation.__doc__.strip()}
        for k, axis in enumerate(AXES):
            per_role = {}
            for role in ("fit", "diagnostic", "validation"):
                rows = []
                for tag, ref in self.reg.gyro(axis, role).items():
                    self.reg.require_role(tag, role, f"gyroscope {axis} {role}")
                    rec = self.rec(tag)
                    if rec is None:
                        continue
                    try:
                        r = rotation.analyse(rec, axis, ref, rcfg, self.validated, self.g)
                    except rotation.WindowError as error:
                        r = {"tag": tag, "experiment_id": rec.id, "error": str(error), "reference_deg": ref}
                    r["role"] = role
                    rows.append(r)
                per_role[role] = rows
            fit_rows = [r for r in per_role["fit"] if "error" not in r]
            axis_out = {"records": per_role, "historical_scale": hist[k]}
            if fit_rows and len(fit_rows) == len(self.reg.gyro(axis, "fit")):
                def agg(key):
                    return rotation.direction_balanced({r["tag"]: (r["reference_deg"], r[key[0]][key[1]])
                                                        for r in fit_rows})
                axis_out["scale"] = {
                    "main_offline": agg(("scale_candidate", "main_offline")),
                    "projected_offline": agg(("scale_candidate", "projected_offline")),
                    "main_causal": agg(("scale_candidate", "main_causal")),
                    "main_offline_effective_dt": agg(("timing", "scale_main_offline_effective"))}
                # Sensitivity of the aggregated scale to the window definition (same grid for every recording).
                combos = len(fit_rows[0]["sensitivity"]["grid"])
                scales = []
                for c in range(combos):
                    entries = {r["tag"]: (r["reference_deg"], (r["sensitivity"]["grid"][c]["angle_deg"] or math.nan)
                                          / r["reference_deg"]) for r in fit_rows}
                    scales.append(rotation.direction_balanced(entries)["scale"])
                scales = np.array(scales)
                axis_out["scale"]["window_sensitivity"] = {
                    "min": float(np.nanmin(scales)), "max": float(np.nanmax(scales)),
                    "range": float(np.nanmax(scales) - np.nanmin(scales)), "combinations": combos,
                    "values": scales.tolist(),
                    "grid": [{k2: g[k2] for k2 in ("threshold", "release", "guard", "window")}
                             for g in fit_rows[0]["sensitivity"]["grid"]]}
                # The single-threshold definition (no hysteresis) used before 2026-12-13, kept as a named variant.
                wcfg = self.cfg["rotation"]["window_detection"]
                legacy = {"threshold": wcfg["motion_threshold_deg_s"], "release": None, "guard": wcfg["guard_s"],
                          "window": wcfg["stationary_window_s"]}
                legacy_index = next((c for c, g in enumerate(fit_rows[0]["sensitivity"]["grid"])
                                     if all(g[k2] == v2 for k2, v2 in legacy.items())), None)
                if legacy_index is not None:
                    axis_out["scale"]["main_offline_single_threshold"] = {
                        **legacy, "scale": float(scales[legacy_index])}
                reproduced = axis_out["scale"]["main_offline"]["scale"]
                diag = [r for r in per_role["diagnostic"] if "error" not in r]
                if diag:   # what including the diagnostic recordings would do (never used as the candidate)
                    entries = {r["tag"]: (r["reference_deg"], r["scale_candidate"]["main_offline"])
                               for r in fit_rows + diag}
                    axis_out["scale"]["diagnostic_including_excluded"] = rotation.direction_balanced(entries)
                val = [r for r in per_role["validation"] if "error" not in r]
                if val:
                    axis_out["validation"] = {
                        "historical_scale": rotation.validation_errors(val, hist[k]),
                        "reproduced_scale": rotation.validation_errors(val, reproduced),
                        "historical_scale_causal_bias": rotation.validation_errors(val, hist[k],
                                                                                   method="startup_causal"),
                        "historical_scale_projected": rotation.validation_errors(val, hist[k], key="projected_deg"),
                    }
                    if legacy_index is not None:
                        legacy_rows = [{"tag": r["tag"], "reference_deg": r["reference_deg"],
                                        "angles": {"offline_interpolated": {
                                            "main_deg": r["sensitivity"]["grid"][legacy_index]["angle_deg"]}}}
                                       for r in val]
                        axis_out["validation"]["historical_scale_single_threshold_windows"] = \
                            rotation.validation_errors(legacy_rows, hist[k])
            out["axes"][axis] = axis_out
        return out

    # --- static drift ----------------------------------------------------------------------------------------------

    def static_drift(self):
        self.progress("static drift: IMUSTATICV1 startup bias and stationary integration")
        tag = self.reg.static["experiment"]
        self.reg.require_role(tag, "validation", "static drift evaluation")
        rec = self.rec(tag)
        if rec is None:
            return {"available": False, "reason": f"{tag} not on this computer"}
        result = static_drift.analyse(rec, self.validated, self.reg.static["startup_s"],
                                      self.reg.static["checkpoints_s"])
        result["available"] = True
        return result


def reproduction(acc, gyro, static, hist):
    """Historical values against this analysis. status: reproduced (equal at the published precision), close
    (|difference| small but above the printed precision) or differs."""
    rows = []

    def add(quantity, historical, value, digits, unit, note=""):
        if value is None:
            rows.append({"quantity": quantity, "historical": historical, "reproduced": None, "difference": None,
                         "unit": unit, "status": "not available", "note": note})
            return
        diff = value - historical
        tol = 0.5 * 10 ** (-digits) * (1 + 1e-9)
        status = "reproduced" if abs(diff) <= tol else ("close" if abs(diff) <= 20 * tol else "differs")
        rows.append({"quantity": quantity, "historical": historical, "reproduced": value, "difference": diff,
                     "unit": unit, "status": status, "note": note})

    ha, hg, hs = hist["accelerometer"], hist["gyroscope"], hist["static_drift"]
    if acc.get("available"):
        for i, a in enumerate(AXES):
            add(f"accel bias {a}", ha["bias_m_s2"][a], float(acc["fit"]["bias_m_s2"][i]), 6, "m/s^2")
        for i, a in enumerate(AXES):
            add(f"accel scale {a}", ha["scale"][a], float(acc["fit"]["scale"][i]), 8, "-")
        m = acc["metrics"]["configured"]
        add("SET03 norm RMSE raw", ha["norm_rmse_m_s2"]["SET03"]["raw"], m["SET03"]["norm_rmse_of_means_raw"], 6, "m/s^2")
        add("SET03 norm RMSE calibrated", ha["norm_rmse_m_s2"]["SET03"]["calibrated"],
            m["SET03"]["norm_rmse_of_means_calibrated"], 6, "m/s^2")
        t = acc["tilt_metrics"].get("configured")
        if t:
            add("TILT norm RMSE raw", ha["norm_rmse_m_s2"]["TILT"]["raw"], t["norm_rmse_of_means_raw"], 6, "m/s^2")
            add("TILT norm RMSE calibrated", ha["norm_rmse_m_s2"]["TILT"]["calibrated"],
                t["norm_rmse_of_means_calibrated"], 6, "m/s^2")
        s = acc["static"]["configured"] if acc.get("static") else None
        if s:
            add("IMUSTATICV1 norm RMSE raw", ha["norm_rmse_m_s2"]["IMUSTATICV1"]["raw"], s["raw_rmse"], 8, "m/s^2")
            add("IMUSTATICV1 norm RMSE calibrated", ha["norm_rmse_m_s2"]["IMUSTATICV1"]["calibrated"],
                s["calibrated_rmse"], 8, "m/s^2")
            add("IMUSTATICV1 mean norm raw", ha["IMUSTATICV1_mean_norm_m_s2"]["raw"], s["raw_mean_norm"], 8, "m/s^2")
            add("IMUSTATICV1 mean norm calibrated", ha["IMUSTATICV1_mean_norm_m_s2"]["calibrated"],
                s["calibrated_mean_norm"], 8, "m/s^2")
    for a in AXES:
        ax = gyro["axes"].get(a, {})
        sc = ax.get("scale", {}).get("main_offline", {}).get("scale")
        add(f"gyro scale {a}", hg["scale"][a], sc, 9, "-",
            "historical window definitions not preserved; method re-implemented (see report)")
        v = ax.get("validation", {}).get("historical_scale")
        add(f"gyro {a} validation RMSE bias only", hg["validation_rmse_deg"][a]["bias_only"],
            v["rmse_bias_only_deg"] if v else None, 3, "deg")
        add(f"gyro {a} validation RMSE bias+scale", hg["validation_rmse_deg"][a]["bias_and_scale"],
            v["rmse_bias_and_scale_deg"] if v else None, 3, "deg")
    if static.get("available"):
        for i, a in enumerate(AXES):
            add(f"startup bias {a}", hs["startup_bias_deg_s"][a], static["startup_bias_deg_s"][i], 8, "deg/s")
        for i, a in enumerate(AXES):
            add(f"residual mean {a}", hs["residual_mean_deg_s"][a], static["residual_mean_deg_s"][i], 8, "deg/s")
        for key in ("raw_z", "bias_corrected_z", "bias_corrected_projected"):
            add(f"final angle {key}", hs["final_angle_deg"][key], static["angles"][key]["final_deg"], 6, "deg")
            add(f"angle RMSE {key}", hs["angle_rmse_deg"][key], static["angles"][key]["rmse_deg"], 6, "deg")
    return rows
