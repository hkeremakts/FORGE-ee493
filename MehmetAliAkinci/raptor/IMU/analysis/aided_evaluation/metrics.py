"""Detector classification metrics and navigation errors against synthetic truth (numpy).

Positive class = STATIONARY. Detector metrics need ground-truth labels and are computed ONLY for synthetic scenarios;
for unlabelled recordings the study reports diagnostics (fractions, transitions, coincidence with high rates) and
never a confusion matrix.
"""
import math

import numpy as np

DEG = 180.0 / math.pi


def _runs(mask):
    """(start, end) index pairs (end exclusive) of True runs."""
    m = np.concatenate([[False], np.asarray(mask, dtype=bool), [False]])
    d = np.diff(m.astype(int))
    return list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]))


def detector_metrics(t, label, pred, dt=None):
    """Confusion counts, rates, latencies. t (s), label/pred bool arrays of the same samples; dt (s) = duration of
    one sample (default: the median spacing of t)."""
    t, label, pred = np.asarray(t, float), np.asarray(label, bool), np.asarray(pred, bool)
    if dt is None:
        dt = float(np.median(np.diff(t))) if len(t) > 1 else 0.01
    tp = int(np.sum(label & pred))
    tn = int(np.sum(~label & ~pred))
    fp = int(np.sum(~label & pred))
    fn = int(np.sum(label & ~pred))
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    f1 = 2 * prec * rec / (prec + rec) if prec and rec else (0.0 if prec is not None and rec is not None else None)
    entry, missed = [], []
    for a, b in _runs(label):
        hit = np.nonzero(pred[a:b])[0]
        if len(hit):
            entry.append(float(t[a + hit[0]] - t[a]))
        else:
            missed.append(float(t[b - 1] - t[a] + dt))
    exit_lat, exit_na = [], 0
    for a, b in _runs(~label):
        if a == 0:
            continue
        if not pred[a - 1]:
            exit_na += 1          # detector was not stationary when the motion started
            continue
        off = np.nonzero(~pred[a:b])[0]
        exit_lat.append(float(t[a + off[0]] - t[a]) if len(off) else float(t[b - 1] - t[a] + dt))
    fp_runs = [(b - a) * dt for a, b in _runs(~label & pred)]

    def summ(x):
        return {"n": len(x), "mean_s": float(np.mean(x)) if x else None, "median_s": float(np.median(x)) if x else None,
                "max_s": float(np.max(x)) if x else None}
    return {"TP": tp, "TN": tn, "FP": fp, "FN": fn, "precision": prec, "recall": rec, "f1": f1,
            "false_stationary_rate_during_motion": fp / (fp + tn) if fp + tn else None,
            "missed_stationary_rate": fn / (fn + tp) if fn + tp else None,
            "stationary_intervals": len(_runs(label)), "entry_latency": summ(entry),
            "missed_stationary_intervals": len(missed), "missed_interval_durations_s": missed[:20],
            "exit_latency": summ(exit_lat), "motion_onsets_not_preceded_by_detection": exit_na,
            "false_stationary_duration_s": fp * dt, "longest_false_stationary_s": max(fp_runs) if fp_runs else 0.0,
            "motion_duration_s": (fp + tn) * dt, "stationary_duration_s": (tp + fn) * dt}


def so3_log(R):
    """Rotation vector of a rotation matrix (rad), stable near 0 and pi."""
    c = max(-1.0, min(1.0, 0.5 * (np.trace(R) - 1.0)))
    ang = math.acos(c)
    v = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
    if ang < 1e-7:
        return 0.5 * v
    if math.pi - ang < 1e-6:
        w, V = np.linalg.eigh(0.5 * (R + R.T))
        axis = V[:, np.argmax(w)]
        return axis * ang
    return v * (ang / (2.0 * math.sin(ang)))


def quat_matrix(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


class TruthComparison:
    """Per-epoch errors of one navigation run against a SyntheticRun (dx = true - estimate, attitude global)."""

    def __init__(self, run, outputs, gyro_resid_offset=(0.0, 0.0, 0.0)):
        """gyro_resid_offset: true residual of the calibrator's startup bias (raw offset - startup estimate), so that
        the true residual gyro bias of the calibrated stream = injected bias + offset."""
        start = run.nav_start_index
        p0 = np.array(run.truth_p[start])
        # The INS starts at yaw 0 by convention (yaw is not observable at the startup): the truth is expressed in the
        # INS navigation frame, i.e. rotated by -yaw0 about z, yaw0 = true yaw at the first navigation epoch.
        R0 = np.array(run.truth_R[start])
        self.yaw0_rad = math.atan2(R0[1, 0], R0[0, 0])
        c, s_ = math.cos(-self.yaw0_rad), math.sin(-self.yaw0_rad)
        A = np.array([[c, -s_, 0.0], [s_, c, 0.0], [0.0, 0.0, 1.0]])
        rows, ks = [], []
        for o in outputs:
            if o.step not in ("initial", "propagated", "propagated_gap"):
                continue
            k = int(round(o.t_sensor_ns / run.period_ns))
            Rt = A @ np.array(run.truth_R[k])
            Re = quat_matrix(o.q)
            dth = so3_log(Rt @ Re.T)
            bg_true = np.array(run.gyro_bias[k]) + np.array(gyro_resid_offset)
            ba_true = np.array(run.accel_bias[k])
            bg = np.array(o.bg_ins) if getattr(o, "bg_ins", None) is not None else np.zeros(3)
            ba = np.array(o.ba_ins) if getattr(o, "ba_ins", None) is not None else np.zeros(3)
            dx = np.concatenate([A @ (np.array(run.truth_p[k]) - p0) - np.array(o.p),
                                 A @ np.array(run.truth_v[k]) - np.array(o.v),
                                 dth, bg_true - bg, ba_true - ba])
            rows.append((o.elapsed_s, *dx))
            ks.append(k)
        a = np.array(rows, dtype=float)
        self.t = a[:, 0]
        self.dx = a[:, 1:16]
        self.k = np.array(ks)

    def summary(self):
        dx = self.dx
        horiz = np.hypot(dx[:, 0], dx[:, 1])
        d3 = np.linalg.norm(dx[:, 0:3], axis=1)
        sp = np.linalg.norm(dx[:, 3:6], axis=1)
        att = np.linalg.norm(dx[:, 6:9], axis=1) * DEG
        tilt = np.hypot(dx[:, 6], dx[:, 7]) * DEG
        return {"final_horizontal_error_m": float(horiz[-1]), "max_horizontal_error_m": float(horiz.max()),
                "final_vertical_error_m": float(abs(dx[-1, 2])), "position_rmse_3d_m": float(np.sqrt(np.mean(d3 ** 2))),
                "final_velocity_error_m_s": float(sp[-1]), "velocity_rmse_m_s": float(np.sqrt(np.mean(sp ** 2))),
                "final_attitude_error_deg": float(att[-1]), "max_attitude_error_deg": float(att.max()),
                "final_tilt_error_deg": float(tilt[-1]), "final_yaw_error_deg": float(dx[-1, 8] * DEG),
                "final_gyro_bias_error_deg_s": (dx[-1, 9:12] * DEG).tolist(),
                "final_accel_bias_error_m_s2": dx[-1, 12:15].tolist(), "epochs": int(len(self.t)),
                "duration_s": float(self.t[-1])}

    def nees(self, sigmas_or_P):
        """NEES per epoch from full covariance matrices (n, 15, 15)."""
        P = np.asarray(sigmas_or_P)
        return np.einsum("ni,nij,nj->n", self.dx, np.linalg.inv(P), self.dx)


def chi2_mean_bounds(dof, runs, z=2.5758293035489):
    """Two-sided 99 % bounds of the mean of `runs` independent chi-square(dof) values (Wilson-Hilferty)."""
    k = dof * runs
    lo = k * (1 - 2 / (9 * k) - z * math.sqrt(2 / (9 * k))) ** 3
    hi = k * (1 - 2 / (9 * k) + z * math.sqrt(2 / (9 * k))) ** 3
    return lo / runs, hi / runs
