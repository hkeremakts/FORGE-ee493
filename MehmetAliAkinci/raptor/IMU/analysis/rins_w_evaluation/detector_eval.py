"""Detector scoring for S4.2: learned IMUNet (whole-sequence evaluation, equal to the causal streaming detector),
the labelled heuristic fallback (S2 rule) and the truth oracle, on held-out synthetic trajectories and on the named
S2/S3 scenarios. Per-sample truth conditions attribute false stops to constant velocity, slow motion and vibration.
"""
import math

import numpy as np
import torch

from analysis.aided_evaluation.metrics import detector_metrics

THRESHOLDS = (0.5, 0.98)          # 0.98 = configured iekf.th_max_zupt (upstream); 0.5 for reference only
SLOW_M_S = 0.05


def learned_probabilities(net, us):
    from analysis.rins_w_evaluation.train import sequence_logits
    return torch.sigmoid(sequence_logits(net, np.asarray(us, dtype=np.float32))).numpy()


def heuristic_predictions(samples, g=9.80665, period_ns=10_000_000):
    """S2 heuristic fallback fed like RinsWPipeline: ready samples update it, others invalidate. -> (t_ns, pred)."""
    from algorithms.rins_w.detector import HeuristicZuptDetector
    det = HeuristicZuptDetector(g, period_ns)
    ts, pr = [], []
    for s in samples:
        if not s.valid:
            det.invalidate(s)
            continue
        if not s.ready:
            det.invalidate(None)
            continue
        pr.append(det.probability(s) > 0.5)
        ts.append(s.t_sensor_ns)
    return np.array(ts, dtype=np.int64), np.array(pr, dtype=bool)


def pooled(results):
    """Pool confusion counts and durations over trajectories (a trajectory = one detector_metrics result)."""
    keys = ("TP", "TN", "FP", "FN")
    c = {k: sum(r[k] for r in results) for k in keys}
    tp, tn, fp, fn = (c[k] for k in keys)
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    f1 = 2 * prec * rec / (prec + rec) if prec and rec else 0.0
    return {**c, "precision": prec, "recall": rec, "f1": f1, "accuracy": (tp + tn) / max(1, tp + tn + fp + fn),
            "false_stationary_rate_during_motion": fp / (fp + tn) if fp + tn else None,
            "false_stationary_duration_s": round(sum(r["false_stationary_duration_s"] for r in results), 2),
            "longest_false_stationary_s": max(r["longest_false_stationary_s"] for r in results),
            "missed_stationary_intervals": sum(r["missed_stationary_intervals"] for r in results),
            "stationary_intervals": sum(r["stationary_intervals"] for r in results),
            "motion_duration_s": round(sum(r["motion_duration_s"] for r in results), 1),
            "stationary_duration_s": round(sum(r["stationary_duration_s"] for r in results), 1)}


def _score(t_ns, labels, pred):
    tau = (np.asarray(t_ns) - t_ns[0]) / 1e9
    return detector_metrics(tau, labels, pred, dt=0.01)


def partition_metrics(net, sets, partitions=("val", "test")):
    """Learned detector, pooled per partition, at each threshold."""
    out = {}
    for p in partitions:
        res = {th: [] for th in THRESHOLDS}
        for t in sets[p]:
            prob = learned_probabilities(net, t["us"])
            for th in THRESHOLDS:
                res[th].append(_score(t["t_ns"], t["labels"], prob > th))
        out[p] = {f"threshold_{th}": pooled(r) for th, r in res.items()}
    return out


def truth_conditions(run, t_ns, vib_reference=None):
    """Per-sample truth conditions (evaluation only) at the given sensor times: moving, constant velocity (moving with
    zero true acceleration and rate), slow (moving, |v| < 5 cm/s), vibrating (the run's specific force differs from the
    vibration-free reference)."""
    period = run.period_ns
    k = np.array([int(round(t / period)) for t in t_ns])
    v = np.linalg.norm(np.array(run.truth_v)[k], axis=1)
    a = np.linalg.norm(np.array(run.truth_a)[k], axis=1)
    w = np.linalg.norm(np.array(run.truth_w)[k], axis=1)
    ref = vib_reference or run
    va = np.linalg.norm(np.array(ref.truth_v)[k], axis=1)
    aa = np.linalg.norm(np.array(ref.truth_a)[k], axis=1)
    wa = np.linalg.norm(np.array(ref.truth_w)[k], axis=1)
    moving = (va > 1e-12) | (aa > 1e-12) | (wa > 1e-12)
    vib = np.abs(a - aa) > 1e-9 if vib_reference is not None else np.zeros(len(k), dtype=bool)
    return {"moving": moving, "constant_velocity": moving & (aa <= 1e-12) & (wa <= 1e-12) & (va > 1e-12),
            "slow": moving & (va < SLOW_M_S), "vibrating": vib, "_v": v, "_w": w}


def false_stop_breakdown(cond, pred):
    """Seconds of false stationary decisions (pred True while truly moving), by truth condition, and the fraction of
    each condition's duration that was declared stationary."""
    out = {}
    fs = pred & cond["moving"]
    out["false_stop_s"] = round(float(fs.sum()) * 0.01, 2)
    for name in ("constant_velocity", "slow"):
        m = cond[name]
        out[f"{name}_s"] = round(float(m.sum()) * 0.01, 2)
        out[f"{name}_declared_stationary_fraction"] = round(float((pred & m).sum() / m.sum()), 4) if m.any() else None
    rest_vib = cond["vibrating"] & ~cond["moving"]
    out["vibrating_rest_s"] = round(float(rest_vib.sum()) * 0.01, 2)
    out["vibrating_rest_detected_fraction"] = (round(float((pred & rest_vib).sum() / rest_vib.sum()), 4)
                                               if rest_vib.any() else None)
    other = cond["moving"] & ~cond["constant_velocity"] & ~cond["slow"]
    out["other_motion_false_stop_s"] = round(float((pred & other).sum()) * 0.01, 2)
    return out


def sum_breakdowns(items):
    keys = [k for k in items[0] if k.endswith("_s")]
    out = {k: round(sum(i[k] for i in items), 2) for k in keys}
    for name, dur in (("constant_velocity", "constant_velocity_s"), ("slow", "slow_s")):
        num = sum((i[f"{name}_declared_stationary_fraction"] or 0.0) * i[dur] for i in items)
        out[f"{name}_declared_stationary_fraction"] = round(num / out[dur], 4) if out[dur] else None
    num = sum((i["vibrating_rest_detected_fraction"] or 0.0) * i["vibrating_rest_s"] for i in items)
    out["vibrating_rest_detected_fraction"] = round(num / out["vibrating_rest_s"], 4) if out["vibrating_rest_s"] else None
    return out


def compare_on_trajectory(net, run, labels_full, samples, vib_reference=None, threshold=0.98):
    """Learned / heuristic / oracle on one stream of calibrated samples: (metrics per detector, breakdown per
    detector). Ready samples only, as the pipeline feeds the detector."""
    period = run.period_ns
    t_h, pred_h = heuristic_predictions(samples)
    ready = [s for s in samples if s.valid and s.ready]
    us = np.array([tuple(s.gyro_rad_s) + tuple(s.accel_m_s2) for s in ready], dtype=np.float32)
    t = np.array([s.t_sensor_ns for s in ready], dtype=np.int64)
    assert np.array_equal(t, t_h)
    lab = np.array([labels_full[int(round(x / period))] for x in t], dtype=bool)
    preds = {"heuristic_fallback": pred_h, "oracle": lab.copy()}
    if net is not None:
        preds["imunet_learned"] = learned_probabilities(net, us) > threshold
    cond = truth_conditions(run, t, vib_reference)
    metrics = {k: _score(t, lab, p) for k, p in preds.items()}
    breakdown = {k: false_stop_breakdown(cond, p) for k, p in preds.items()}
    return metrics, breakdown


def safe(x):
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x
