"""Non-holonomic constraint (NHC) pseudo-measurement for a differential-drive robot on the S1/S2 15-state ESKF (numpy).

Frames: navigation N (z up); body B = vehicle frame, x forward, y left, z up. B is the frame the S1 mounting transform
(calibration.frames, sensor -> body) produces. The default mounting (identity) and the default zero lever arm are
UNVERIFIED experimental assumptions until the robot geometry is measured.

Constraint: a wheeled robot that neither slips sideways nor leaves the floor has, at its constraint point c (e.g. the
centre of the driven axle at the floor), a body-frame velocity with zero lateral (y) and vertical (z) components. The
longitudinal component (x) is NOT constrained.

    v_c^B = C^T v_N + w_B x l_B           C = R_NB = R(q_nav_body),  v_B = C^T v_N
    l_B   = position of c relative to the IMU, body frame (m)
    w_B   = w_cal - bg_ins                 (rate used by the propagation, residual bias removed)

Error state (algorithms/zupt_zaru_ins/eskf.py): v_true = v + dv, C_true = (I + [dtheta x]) C (GLOBAL attitude error),
w_true = w_cal - bg - n_g = w_B - dbg - n_g. To first order

    v_c,true^B = C^T (I - [dtheta x]) (v + dv) + (w_B - dbg - n_g) x l
               = v_c^B + C^T dv + C^T [v x] dtheta + [l x] dbg + [l x] n_g

    H_full = [ 0 | C^T | C^T [v_N x] | [l x] | 0 ]      (3 x 15, columns dp dv dtheta dbg dba)

Measurement of the enabled axes A (subset of {y = 1, z = 2}): z = 0, h = v_c^B[A], r = z - h = -v_c^B[A],
H = H_full[A], R = R_c + ([l x] Sg/dt [l x]^T)[A, A] (constraint violation covariance plus the gyro white noise that
enters through the lever arm; Sg = gyro noise PSD of the covariance object, dt = sample period). Verified against
central finite differences in tests/test_nhc_ins.py.
"""
import numpy as np

from algorithms.baseline_ins.covariance import BG_, TH_, V_, skew
from algorithms.zupt_zaru_ins.eskf import N_STATES, Measurement

LATERAL, VERTICAL = 1, 2
AXIS_NAMES = {LATERAL: "lateral", VERTICAL: "vertical"}
AXIS_LABELS = ("vx_body", "vy_body", "vz_body")


def constraint_velocity(v_N, C_NB, w_B, lever_B):
    """Body-frame velocity of the constraint point: C^T v_N + w_B x l_B (m/s)."""
    C = np.asarray(C_NB, dtype=float)
    return C.T @ np.asarray(v_N, dtype=float) + np.cross(np.asarray(w_B, dtype=float), np.asarray(lever_B, dtype=float))


def jacobian(v_N, C_NB, lever_B):
    """d v_c^B / d dx (3 x 15) at the current estimate (see the module docstring)."""
    C = np.asarray(C_NB, dtype=float)
    H = np.zeros((3, N_STATES))
    H[:, V_] = C.T
    H[:, TH_] = C.T @ skew(np.asarray(v_N, dtype=float))
    H[:, BG_] = skew(np.asarray(lever_B, dtype=float))
    return H


def nhc_measurement(v_N, C_NB, w_B, lever_B, axes, R_c, gyro_cov=None):
    """(Measurement, v_c^B). axes: tuple of body indices (1 lateral, 2 vertical); R_c: len(axes) square covariance
    of the constraint violation (m^2/s^2); gyro_cov: per-sample gyro noise covariance (rad^2/s^2) or None."""
    axes = tuple(axes)
    if not axes or any(a not in (LATERAL, VERTICAL) for a in axes):
        raise ValueError("NHC axes must be a non-empty subset of (1 lateral, 2 vertical)")
    v_c = constraint_velocity(v_N, C_NB, w_B, lever_B)
    H = jacobian(v_N, C_NB, lever_B)[list(axes), :]
    R = np.array(R_c, dtype=float).reshape(len(axes), len(axes))
    if gyro_cov is not None:
        L = skew(np.asarray(lever_B, dtype=float))
        R = R + (L @ np.asarray(gyro_cov, dtype=float) @ L.T)[np.ix_(axes, axes)]
    meas = Measurement("nhc", np.zeros(len(axes)), v_c[list(axes)], H, R, tuple(AXIS_LABELS[a] for a in axes))
    return meas, v_c


__all__ = ["LATERAL", "VERTICAL", "AXIS_NAMES", "AXIS_LABELS", "constraint_velocity", "jacobian", "nhc_measurement"]
