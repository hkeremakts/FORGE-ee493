"""Error-state Kalman filter measurement updates on the S1 15-state covariance (numpy).

Error state (identical to algorithms/baseline_ins/covariance.py; true minus estimate except the attitude):

    dx = [dp (N), dv (N), dtheta (N), dbg (B), dba (B)]          15 states
    C_true = (I + [dtheta x]) C_est   <=>   q_true = Exp(dtheta) (x) q_est      GLOBAL (navigation-frame, left)
                                                                                 attitude perturbation
    w_cal = w_true + bg + n_g,  f_cal = f_true + ba + n_a        bg, ba: residual biases of the CALIBRATED stream
    nominal residual corrections bg_ins, ba_ins (NavState):   dbg = bg - bg_ins,  dba = ba - ba_ins

Measurement model of an update (any aiding source implements `Measurement`):

    z = h(x_true) + n,  n ~ N(0, R);   residual r = z - h(x_est) ~ H dx + n

Update (Joseph form, valid for ANY gain, including the Schmidt gain with zeroed rows of consider states):

    S = H P H^T + R                     symmetrized; Cholesky factor -> NIS = r^T S^-1 r (no explicit inverse)
    K = P H^T S^-1                      via a linear solve; rows of consider states set to 0
    dx = K r
    P+ = (I - K H) P (I - K H)^T + K R K^T,  symmetrized

Gating: NIS > gate (chi-square quantile of dim degrees of freedom) -> rejected, nothing changes.
A non-positive-definite S or non-finite results -> rejected ("numerical"), nothing changes.

Injection and reset (navigator.AidedNavigator): p += dp, v += dv, q <- Exp(dtheta) (x) q, bg_ins += dbg,
ba_ins += dba; the error mean is reset to zero and P <- G P G^T with the reset Jacobian
    G = blockdiag(I3, I3, I3 + 1/2 [dtheta x], I3, I3)
(first-order left Jacobian of the global attitude error: the new error is Exp(eps + dtheta) Exp(-dtheta) ~
Exp(J_l(dtheta) eps); verified by finite differences in tests/test_zupt_zaru_eskf.py).
"""
import math

import numpy as np

from algorithms.baseline_ins.covariance import BA_, BG_, P_, STATE_NAMES, TH_, V_, skew

N_STATES = 15


class Measurement:
    """One measurement: z (m), predicted h (m), Jacobian H (m x 15) w.r.t. the error state, covariance R (m x m)."""
    __slots__ = ("name", "z", "h", "H", "R", "labels")

    def __init__(self, name, z, h, H, R, labels=None):
        self.name = name
        self.z = np.asarray(z, dtype=float).reshape(-1)
        self.h = np.asarray(h, dtype=float).reshape(-1)
        self.H = np.asarray(H, dtype=float)
        self.R = np.asarray(R, dtype=float)
        self.labels = labels
        m = self.z.size
        if self.h.size != m or self.H.shape != (m, N_STATES) or self.R.shape != (m, m):
            raise ValueError(f"{name}: inconsistent measurement dimensions")

    @property
    def residual(self):
        return self.z - self.h


class UpdateResult:
    __slots__ = ("name", "t_ns", "accepted", "reason", "residual", "S_diag", "nis", "dx", "dim")

    def __init__(self, name, t_ns, accepted, reason, residual, S_diag, nis, dx, dim):
        self.name, self.t_ns, self.accepted, self.reason = name, t_ns, accepted, reason
        self.residual, self.S_diag, self.nis, self.dx, self.dim = residual, S_diag, nis, dx, dim

    def as_dict(self):
        return {"name": self.name, "t_sensor_ns": self.t_ns, "accepted": self.accepted, "reason": self.reason,
                "residual": None if self.residual is None else [float(x) for x in self.residual],
                "S_diag": None if self.S_diag is None else [float(x) for x in self.S_diag],
                "nis": self.nis, "dim": self.dim}


def selection(rows, dim=3):
    """H selecting a 3-block of the error state (e.g. V_ for ZUPT, BG_ for ZARU)."""
    H = np.zeros((dim, N_STATES))
    H[:, rows] = np.eye(dim)
    return H


# --- built-in pseudo-measurements -------------------------------------------------------------------------------------

def zupt_measurement(v_est, R):
    """Zero-velocity update: z = 0, h = v_N (estimate), r = -v_N, H = [0 I 0 0 0] (v_true = v_est + dv)."""
    return Measurement("zupt", np.zeros(3), v_est, selection(V_), R, ("vx", "vy", "vz"))


def zaru_measurement(w_mean_cal, bg_ins, R):
    """Zero-angular-rate update. At rest (Earth rate neglected, as in the mechanization) the calibrated rate is
    w_cal = bg + n_g = bg_ins + dbg + n_g: z = window mean of w_cal (BEFORE the residual correction), h = bg_ins,
    r = z - bg_ins, H = [0 0 0 I 0]. The attitude is not measured: yaw is never forced or observed."""
    return Measurement("zaru", w_mean_cal, bg_ins, selection(BG_), R, ("wx", "wy", "wz"))


class ErrorStateUpdater:
    """Applies measurements to a covariance object with attribute P (15 x 15). Holds no navigation state."""

    def __init__(self, covariance, estimate_mask=None, psd_tolerance=1e-9, *, limit_stop_xy=False,
                 limit_accel_bias=False):
        self.limit_accel_bias = limit_accel_bias
        self.limit_stop_xy = limit_stop_xy
        self.cov = covariance
        mask = np.ones(N_STATES, dtype=bool) if estimate_mask is None else np.asarray(estimate_mask, dtype=bool)
        if mask.shape != (N_STATES,):
            raise ValueError("estimate_mask must have 15 entries")
        self.mask = mask
        self.psd_tolerance = psd_tolerance
        self.I = np.eye(N_STATES)
        self.stats = {}
        self._yaw_run = (None, 0, 0)
        self.min_eig_relative = math.inf
        self.max_asymmetry = 0.0

    def _stat(self, name):
        return self.stats.setdefault(name, {"attempted": 0, "accepted": 0, "rejected_gate": 0,
                                            "rejected_numerical": 0, "nis_sum": 0.0, "nis_sq_sum": 0.0,
                                            "nis_accepted_sum": 0.0, "max_nis": 0.0, "dim": None,
                                            "max_consecutive_rejections": 0, "_run": 0})

    def update(self, meas, t_ns=None, gate=None, *, tilt_only=False, nhc_xy_limit_m=None,
               protect_nhc_tilt=False, nhc_yaw_limit_rad=None):
        """Returns (UpdateResult, dx or None). P is changed only when accepted.

        tilt_only treats the global vertical rotation error as a Schmidt
        consider state for this measurement. Roll/pitch corrections can still
        change Euler yaw slightly on a tilted platform.
        """
        if nhc_xy_limit_m is not None and (meas.name != "nhc" or not math.isfinite(nhc_xy_limit_m)
                                          or nhc_xy_limit_m <= 0):
            raise ValueError("A positive finite XY limit is supported only for NHC")
        if protect_nhc_tilt and meas.name != "nhc":
            raise ValueError("Tilt protection is specific to NHC")
        if nhc_yaw_limit_rad is not None and (meas.name != "nhc" or not math.isfinite(nhc_yaw_limit_rad)
                                              or nhc_yaw_limit_rad <= 0):
            raise ValueError("Yaw limit requires NHC and a positive finite angle in radians")
        st = self._stat(meas.name)
        st["attempted"] += 1
        st["dim"] = meas.z.size
        P = self.cov.P
        H, R = meas.H, meas.R
        r = meas.residual
        try:
            PHt = P @ H.T
            S = H @ PHt + R
            S = 0.5 * (S + S.T)
            L = np.linalg.cholesky(S)
            y = np.linalg.solve(L, r)
            nis = float(y @ y)
        except np.linalg.LinAlgError:
            return self._reject(st, meas, t_ns, "numerical: innovation covariance not positive definite", r, None,
                                math.nan)
        S_diag = np.diag(S).copy()
        if not math.isfinite(nis) or not np.all(np.isfinite(r)):
            return self._reject(st, meas, t_ns, "numerical: non-finite innovation", r, S_diag, nis)
        st["nis_sum"] += nis
        st["nis_sq_sum"] += nis * nis
        st["max_nis"] = max(st["max_nis"], nis)
        if gate is not None and nis > gate:
            st["rejected_gate"] += 1
            return self._reject(st, meas, t_ns, "gate", r, S_diag, nis, counted=True)
        K = np.linalg.solve(S, PHt.T).T
        K[~self.mask, :] = 0.0
        if protect_nhc_tilt:
            # Keep navigation-frame tilt as consider states during NHC only.
            K[TH_.start:TH_.start + 2, :] = 0.0
        if tilt_only:
            # Use the same gain for the injected correction and Joseph covariance.
            K[TH_.start + 2, :] = 0.0
        if meas.name == 'nhc' and nhc_yaw_limit_rad is None:
            self._yaw_run = (None, 0, 0)
        if nhc_yaw_limit_rad is not None and t_ns is not None:
            yaw_gain = K[TH_.start + 2, :]
            angle = float(yaw_gain @ r)
            # Preserve isolated corrections. Only sustained, same-direction
            # innovations under weak yaw observability activate the limit.
            last, direction, since = self._yaw_run
            sign = 1 if angle > 0 else -1
            if abs(angle) <= nhc_yaw_limit_rad:
                self._yaw_run = (None, 0, 0)
            elif last is None or not 0 < t_ns - last <= 200_000_000 or direction != sign:
                self._yaw_run = (t_ns, sign, t_ns)
            else:
                self._yaw_run = (t_ns, sign, since)
            if self._yaw_run[0] is not None and t_ns - self._yaw_run[2] >= 300_000_000:
                yaw_gain *= nhc_yaw_limit_rad / abs(angle)
                st["yaw_limited"] = st.get("yaw_limited", 0) + 1
        limit = nhc_xy_limit_m
        if self.limit_stop_xy and tilt_only and meas.name in ("stop_gravity", "zupt"):
            # Per observation. Both observations can occur at the same time.
            limit = 0.30
        if limit is not None:
            # Scale the entire update together. Use the same gain in Joseph's
            # formula below. With a residual-dependent gain this P is approximate.
            distance = np.linalg.norm(K[:2] @ r)
            if distance > limit:
                K *= limit / distance
                st["xy_limited"] = st.get("xy_limited", 0) + 1
        # Bound the 3-D body-frame bias increment per internal observation,
        # preserving its direction and using the same gain in the Joseph update.
        bias_limited = False
        if self.limit_accel_bias and meas.name in ("nhc", "zupt", "zaru", "stop_gravity"):
            step = np.linalg.norm(K[BA_] @ r)
            if step > 0.01:  # experimental m/s^2 per update
                K[BA_] *= 0.01 / step
                bias_limited = True
        dx = K @ r
        IKH = self.I - K @ H
        Pn = IKH @ P @ IKH.T + K @ R @ K.T
        asym = float(np.max(np.abs(Pn - Pn.T)))
        Pn = 0.5 * (Pn + Pn.T)
        if not (np.all(np.isfinite(Pn)) and np.all(np.isfinite(dx))):
            return self._reject(st, meas, t_ns, "numerical: non-finite update", r, S_diag, nis)
        self.max_asymmetry = max(self.max_asymmetry, asym)
        self.cov.P = Pn
        if bias_limited:
            st["bias_limited"] = st.get("bias_limited", 0) + 1
        st["accepted"] += 1
        st["nis_accepted_sum"] += nis
        st["_run"] = 0
        return UpdateResult(meas.name, t_ns, True, "accepted", r, S_diag, nis, dx, meas.z.size), dx

    def _reject(self, st, meas, t_ns, reason, r, S_diag, nis, counted=False):
        if not counted:
            st["rejected_numerical"] += 1
        st["_run"] += 1
        st["max_consecutive_rejections"] = max(st["max_consecutive_rejections"], st["_run"])
        return UpdateResult(meas.name, t_ns, False, reason, r, S_diag, nis, None, meas.z.size), None

    def reset(self, dtheta):
        """Covariance reset after injecting the attitude correction dtheta (rad, navigation frame)."""
        G = self.I.copy()
        G[TH_, TH_] += 0.5 * skew(dtheta)
        self.cov.P = G @ self.cov.P @ G.T
        self.cov.P = 0.5 * (self.cov.P + self.cov.P.T)

    def hard_velocity_reset(self, sigma_v):
        """ABLATION ONLY: v := 0 is done by the caller; the velocity error is declared independent with variance
        sigma_v^2 (cross-covariances removed). Not a Kalman update; never the default."""
        P = self.cov.P
        P[V_, :] = 0.0
        P[:, V_] = 0.0
        P[V_, V_] = np.eye(3) * sigma_v ** 2

    def inflate_velocity(self, residual):
        """Divergence recovery: P_vv += diag(r^2), r = the rejected ZUPT residual (m/s).

        Equivalent to an extra velocity process-noise increment, so P stays symmetric PSD and the cross-covariances
        stay valid; it states that the filter's own velocity is less certain than its covariance claimed. Used only
        when the detector has reported STATIONARY for recovery_after_s while every ZUPT was gated out: without it a
        velocity error above the gate is never corrected (every later stop is rejected as well)."""
        r = np.asarray(residual, dtype=float)
        self.cov.P[V_, V_] += np.diag(r * r)
        self.recoveries = getattr(self, "recoveries", 0) + 1

    def check_psd(self):
        """Smallest eigenvalue relative to the largest; records the minimum seen."""
        eig = np.linalg.eigvalsh(self.cov.P)
        scale = max(float(np.max(np.abs(eig))), 1e-300)
        rel = float(eig.min()) / scale
        self.min_eig_relative = min(self.min_eig_relative, rel)
        return rel >= -self.psd_tolerance

    def summary(self):
        out = {}
        for name, st in self.stats.items():
            n_nis = st["accepted"] + st["rejected_gate"]
            mean = st["nis_sum"] / n_nis if n_nis else None
            out[name] = {k: v for k, v in st.items() if not k.startswith("_") and k not in ("nis_sum", "nis_sq_sum",
                                                                                         "nis_accepted_sum")}
            out[name].update({"mean_nis": mean,
                              "mean_nis_accepted": st["nis_accepted_sum"] / st["accepted"] if st["accepted"] else None,
                              "expected_mean_nis_if_consistent": st["dim"],
                              "acceptance_rate": st["accepted"] / st["attempted"] if st["attempted"] else None})
        return {"updates": out, "velocity_recoveries": getattr(self, "recoveries", 0),
                "max_asymmetry_before_symmetrization": self.max_asymmetry,
                "min_eigenvalue_relative_after_updates": (None if self.min_eig_relative == math.inf
                                                          else self.min_eig_relative),
                "estimate_mask": [STATE_NAMES[i] for i in range(N_STATES) if self.mask[i]],
                "consider_states": [STATE_NAMES[i] for i in range(N_STATES) if not self.mask[i]]}


__all__ = ["Measurement", "UpdateResult", "ErrorStateUpdater", "zupt_measurement", "zaru_measurement", "selection",
           "P_", "V_", "TH_", "BG_", "BA_", "N_STATES"]
