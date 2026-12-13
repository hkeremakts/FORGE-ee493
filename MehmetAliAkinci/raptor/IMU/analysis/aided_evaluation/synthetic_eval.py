"""Runs the labelled synthetic scenarios through the complete runtime path (raw -> ImuCalibrator profile B ->
AidedNavigator) in every mode, plus the separately labelled oracle and ablation runs, and scores the detector and the
navigation against the truth. Detector performance and navigation accuracy are reported separately.
"""
import math

import numpy as np

from algorithms.zupt_zaru_ins import AidedNavigationPipeline, load_config
from algorithms.zupt_zaru_ins.detector import StationaryDetector
from analysis import synthetic_motion as sm
from analysis.aided_evaluation.metrics import DEG, TruthComparison, detector_metrics
from analysis.aided_evaluation.oracle import OracleDetector
from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET

MODES = ("baseline", "zupt", "zaru", "combined")


def _profile():
    from calibration import profiles
    return profiles.load_profile("validated_default")


def navigate(run, cfg, detector=None, profile=None, keep=None, pipeline_cls=None):
    """(outputs, pipeline, update results). keep(out, pipe): optional per-output hook (e.g. P snapshots).
    pipeline_cls: AidedNavigationPipeline (default) or a subclass with the same interface (stage S3)."""
    profile = profile or _profile()
    updates = []
    pipe = (pipeline_cls or AidedNavigationPipeline)(profile, config=cfg, period_ns=run.period_ns, detector=detector,
                                                     update_sink=updates.append)
    outs = []
    for raw in sm.raw_stream(run, profile, GYRO_OFFSET):
        o = pipe.process(raw)
        if o is not None:
            outs.append(o)
            if keep is not None:
                keep(o, pipe)
    pipe.finish()
    return outs, pipe, updates


def gyro_residual_offset(pipe):
    """Raw offset minus the calibrator's startup estimate: part of the true residual gyro bias."""
    est = pipe.calibrator.gyro_bias_rad_s or (0.0, 0.0, 0.0)
    return tuple(o - e for o, e in zip(GYRO_OFFSET, est))


def calibrated_stream(run, profile=None):
    from calibration.calibrator import ImuCalibrator
    from algorithms.baseline_ins import load_default_mounting
    profile = profile or _profile()
    cal = ImuCalibrator(profile, load_default_mounting(), period_ns=run.period_ns)
    return [cal.process(raw) for raw in sm.raw_stream(run, profile, GYRO_OFFSET)]


def run_detector(samples, det_cfg, gravity=9.80665, period_ns=10_000_000):
    """Detector alone on a calibrated stream, with the navigator's feeding rule (usable sample -> update, otherwise
    invalidate), from the first ready sample on. Returns (t_ns array, stationary bool array, outputs)."""
    det = StationaryDetector(det_cfg, gravity, period_ns)
    started = False
    ts, st, outs = [], [], []
    for s in samples:
        if not started:
            if not s.ready:
                continue
            started = True
        o = det.update(s) if s.ready else det.invalidate(s.t_sensor_ns, "unusable")
        if s.t_sensor_ns is None:
            continue
        ts.append(s.t_sensor_ns)
        st.append(o.stationary)
        outs.append(o)
    return np.array(ts, dtype=np.int64), np.array(st, dtype=bool), outs


def labels_at(sc, t_ns):
    period = sc.run.period_ns
    lab = sc.labels
    return np.array([lab[int(round(t / period))] for t in t_ns], dtype=bool)


def detector_scores(sc, samples, det_cfgs):
    out = {}
    for name, cfg in det_cfgs.items():
        t, pred, _ = run_detector(samples, cfg)
        lab = labels_at(sc, t)
        tau = (t - t[0]) / 1e9
        out[name] = detector_metrics(tau, lab, pred)
    return out


def _update_stats(updates, sc, kind):
    rs = [u for u in updates if u.name == kind]
    acc = [u for u in rs if u.accepted]
    period = sc.run.period_ns
    false_acc = [u for u in acc if not sc.labels[int(round(u.t_ns / period))]]
    nis = [u.nis for u in rs if u.nis is not None and math.isfinite(u.nis)]
    return {"attempted": len(rs), "accepted": len(acc), "rejected_gate": sum(u.reason == "gate" for u in rs),
            "rejected_numerical": sum(u.reason.startswith("numerical") for u in rs),
            "accepted_after_recovery": sum(u.reason == "recovered" for u in rs),
            "accepted_while_truly_moving": len(false_acc),
            "rejected_while_truly_moving": sum(1 for u in rs if not u.accepted
                                               and not sc.labels[int(round(u.t_ns / period))]),
            "mean_nis": float(np.mean(nis)) if nis else None, "max_nis": float(np.max(nis)) if nis else None}


def evaluate_scenario(sc, base_cfg=None, det_modes=("gyro", "accel", "combined"), extra_ablations=True):
    from dataclasses import replace
    base_cfg = base_cfg or load_config()
    res = {"number": sc.number, "name": sc.name, "category": sc.category, "description": sc.description,
           "expectation": sc.expectation, "duration_s": sc.duration_s, "events": sc.events}
    samples = calibrated_stream(sc.run)
    det_cfgs = {m: replace(base_cfg.detector, mode=m) for m in det_modes}
    res["detector"] = detector_scores(sc, samples, det_cfgs)
    nav, series = {}, {}
    runs = [(m, base_cfg.with_mode(m), None) for m in MODES]
    oracle_labels = {sc.run.t_ns[k]: lab for k, lab in enumerate(sc.labels)}
    runs.append(("oracle_combined", base_cfg.with_mode("combined"), OracleDetector(oracle_labels)))
    if extra_ablations and sc.category == "ambiguity":
        runs.append(("combined_no_gate_ablation", base_cfg.with_mode("combined").with_overrides(
            zupt=replace(base_cfg.zupt, gate_chi2=None), zaru=replace(base_cfg.zaru, gate_chi2=None)), None))
    if extra_ablations and sc.number in ("05", "16"):
        runs.append(("hard_reset_ablation", base_cfg.with_mode("combined").with_overrides(
            zupt=replace(base_cfg.zupt, method="hard_reset_ablation")), None))
    if extra_ablations and (sc.number in ("05", "07", "16") or sc.category == "ambiguity"):
        runs.append(("combined_no_recovery_ablation", base_cfg.with_mode("combined").with_overrides(
            zupt=replace(base_cfg.zupt, recovery_after_s=None)), None))
    for name, cfg, det in runs:
        outs, pipe, updates = navigate(sc.run, cfg, detector=det)
        nav_md = pipe.navigator
        if not outs:
            nav[name] = {"status": pipe.status, "navigated": False}
            continue
        cmp = TruthComparison(sc.run, outs, gyro_residual_offset(pipe))
        m = cmp.summary()
        m.update({"status": pipe.status, "invalid_reason": nav_md.invalid_reason, "navigated": True,
                  "counts": dict(nav_md.counts), "aiding_counts": dict(nav_md.aid_counts),
                  "zupt": _update_stats(updates, sc, "zupt"), "zaru": _update_stats(updates, sc, "zaru"),
                  "oracle": det is not None, "ablation": "ablation" in name})
        if nav_md.updater is not None:
            m["min_eig_relative"] = nav_md.updater.summary()["min_eigenvalue_relative_after_updates"]
        nav[name] = m
        series[name] = (cmp, outs)
    res["navigation"] = nav
    res["findings"] = findings(sc, res)
    return res, series, samples


def findings(sc, res):
    """Automatic, documented checks; each finding says whether the scenario's expectation anticipated it."""
    out = []
    nav = res["navigation"]
    b, c = nav.get("baseline", {}), nav.get("combined", {})
    det = res["detector"].get("combined", {})
    if det.get("FP"):
        out.append({"kind": "detector_false_stationary", "detail":
                    f"{det['FP']} moving samples classified stationary ({det['false_stationary_duration_s']:.2f} s, "
                    f"longest {det['longest_false_stationary_s']:.2f} s)"})
    if c.get("navigated"):
        z = c["zupt"]
        if z["accepted_while_truly_moving"]:
            out.append({"kind": "false_zupt_accepted", "detail":
                        f"{z['accepted_while_truly_moving']} ZUPTs accepted while truly moving "
                        f"({z['rejected_while_truly_moving']} rejected by the gate)"})
        r = c["zaru"]
        if r["accepted_while_truly_moving"]:
            out.append({"kind": "false_zaru_accepted", "detail":
                        f"{r['accepted_while_truly_moving']} ZARUs accepted while truly moving"})
        if b.get("navigated") and c["final_horizontal_error_m"] > b["final_horizontal_error_m"] + 0.05:
            out.append({"kind": "aided_worse_than_baseline", "detail":
                        f"combined {c['final_horizontal_error_m']:.3f} m vs baseline "
                        f"{b['final_horizontal_error_m']:.3f} m final horizontal error"})
        for kind in ("zupt", "zaru"):
            mn = c[kind]["mean_nis"]
            if mn is not None and mn > 6.0:
                out.append({"kind": f"{kind}_nis_high", "detail": f"mean NIS {mn:.1f} (3 expected if consistent)"})
        if c["status"] == "invalid":
            out.append({"kind": "navigation_invalid", "detail": c["invalid_reason"]})
    elif c:
        out.append({"kind": "not_navigated", "detail": c.get("status")})
    return out
