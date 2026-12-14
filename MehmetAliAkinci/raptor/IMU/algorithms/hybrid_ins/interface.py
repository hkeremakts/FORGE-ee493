"""Navigation-state interface of S6 for the later UWB / VIO fusion stage (no fusion is implemented here).

FusionState is an immutable snapshot of ONE estimator after one input sample: nominal state, the full 15 x 15
error-state covariance, validity, constraint status and timestamps. A fusion stage must treat S6 as one estimator:

* apply UWB / VIO observations as measurement updates of THIS error state (HybridNavigator.apply_measurement, same
  Joseph-form update, chi-square gate, injection and covariance reset as ZUPT / ZARU / NHC), at the sample whose
  t_sensor_ns matches the observation time (or after propagating to it);
* never average this position with another IMU-derived position (S1-S5 share the same IMU errors: their errors are
  correlated, so an average double counts the IMU and reports a falsely small covariance);
* an external sensor that is itself fused with this IMU (e.g. a VIO using the same IMU) is NOT independent: use its
  camera-only part or model the cross-correlation.

Conventions (identical to S1-S3, algorithms/baseline_ins CONVENTIONS):
    N   local-level navigation frame, z up, origin and yaw at the INS start (first navigation epoch)
    B   body (vehicle) frame x forward, y left, z up, through the configured sensor-to-body mounting
    q   unit quaternion (w, x, y, z) rotating B vectors into N (R_NB)
    error state dx = [dp(3) dv(3) dtheta(3) dbg(3) dba(3)], dtheta a GLOBAL (N-frame) small rotation:
        R_true = (I + [dtheta x]) R_est ;  p_true = p + dp ; v_true = v + dv ; bg_true = bg + dbg ; ba likewise
    P   covariance of dx (SI units: m, m/s, rad, rad/s, m/s^2)
    t_sensor_ns  sensor (MPU FIFO) time base of the sample; t_host_ns host receive time (live only, else None)
"""
from dataclasses import dataclass, field
from typing import Optional, Tuple

import numpy as np

STATE_ORDER = ("dp_x", "dp_y", "dp_z", "dv_x", "dv_y", "dv_z", "dth_x", "dth_y", "dth_z",
               "dbg_x", "dbg_y", "dbg_z", "dba_x", "dba_y", "dba_z")
INTERFACE_VERSION = "raptor-imu-fusion-state/1"


@dataclass(frozen=True)
class FusionState:
    t_sensor_ns: int
    t_host_ns: Optional[int]
    sample_id: Optional[int]
    elapsed_s: float
    step: str
    status: str
    valid: bool                          # navigating (ok/degraded), sample integrated, P finite and positive semidefinite
    invalid_reasons: Tuple[str, ...]
    p_N: Tuple[float, float, float]
    v_N: Tuple[float, float, float]
    q_NB: Tuple[float, float, float, float]
    bg: Tuple[float, float, float]
    ba: Tuple[float, float, float]
    P: Optional[np.ndarray] = field(repr=False, compare=False, default=None)
    constraints: dict = field(default_factory=dict)   # per-constraint result of this sample (None: not due)
    stationary: Optional[bool] = None    # S2 combined detector decision (heuristic; NOT an observation of rest)
    gyro_quiet: Optional[bool] = None    # ZARU gate decision
    stationary_s: Optional[float] = None
    learned: dict = field(default_factory=dict)
    version: str = INTERFACE_VERSION

    def block(self, start):
        return None if self.P is None else self.P[start:start + 3, start:start + 3].copy()

    def position_covariance(self):
        return self.block(0)

    def velocity_covariance(self):
        return self.block(3)

    def attitude_covariance(self):
        return self.block(6)

    def as_dict(self, include_covariance=True):
        d = {k: getattr(self, k) for k in ("t_sensor_ns", "t_host_ns", "sample_id", "elapsed_s", "step", "status",
                                           "valid", "invalid_reasons", "p_N", "v_N", "q_NB", "bg", "ba",
                                           "constraints", "stationary", "gyro_quiet", "stationary_s", "learned",
                                           "version")}
        d["invalid_reasons"] = list(self.invalid_reasons)
        if include_covariance:
            d["P"] = None if self.P is None else self.P.tolist()
            d["state_order"] = list(STATE_ORDER)
        return d


def _res(r):
    if r is None:
        return None
    return {"accepted": bool(r.accepted), "reason": r.reason,
            "nis": None if r.nis is None or not np.isfinite(r.nis) else float(r.nis)}


def fusion_state(out, navigator):
    """FusionState of the output `out` that `navigator` (HybridNavigator) just produced."""
    from algorithms.baseline_ins.state import INTEGRATED_STEPS, NAVIGATING
    reasons = []
    if out.step not in INTEGRATED_STEPS:
        reasons.append(f"step:{out.step}")
    if out.status not in NAVIGATING:      # "degraded" (a bridged gap, latched) stays valid; status tells
        reasons.append(f"status:{out.status}")
    cov = getattr(navigator, "covariance", None)
    P = None if cov is None else np.array(cov.P, dtype=float)
    if P is None:
        reasons.append("no_covariance")
    elif not np.all(np.isfinite(P)):
        reasons.append("covariance_not_finite")
    elif np.any(np.diag(P) < 0.0) or np.linalg.eigvalsh(0.5 * (P + P.T)).min() < -1e-9 * max(1.0, np.trace(P)):
        # Zero variance is legitimate (the initial position defines the navigation origin); negative is not.
        reasons.append("covariance_not_positive_semidefinite")
    zero = (0.0, 0.0, 0.0)
    return FusionState(
        t_sensor_ns=out.t_sensor_ns, t_host_ns=out.t_host_ns, sample_id=out.sample_id, elapsed_s=out.elapsed_s,
        step=out.step, status=out.status, valid=not reasons, invalid_reasons=tuple(reasons),
        p_N=tuple(out.p), v_N=tuple(out.v), q_NB=tuple(out.q), bg=tuple(out.bg_ins or zero),
        ba=tuple(out.ba_ins or zero), P=P,
        constraints={"zupt": _res(out.zupt), "zaru": _res(out.zaru), "nhc": _res(out.nhc),
                     "zupt_guard": out.zupt_guard},
        stationary=None if out.det_state is None else out.det_state == "stationary",
        gyro_quiet=out.gyro_quiet, stationary_s=out.stationary_s, learned=dict(out.learned or {}))
