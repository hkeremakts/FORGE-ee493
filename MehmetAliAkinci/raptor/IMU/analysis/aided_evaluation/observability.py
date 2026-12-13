"""Numerical observability of the 15-state error model under ZUPT/ZARU aiding (stage S2).

The observability matrix O = [H_k Phi(t_k, t_0)] is stacked over the update instants of a piecewise-constant
attitude profile, with the RUNTIME transition matrix (ErrorStateCovariance.transition) and the RUNTIME measurement
Jacobians (eskf.zupt_measurement, eskf.zaru_measurement). Columns are normalized to unit norm before the SVD (state
units differ); rank = number of singular values above 1e-9 x the largest. The null space (unobservable directions)
is reported with the state names.

Theoretical expectation (README "Observability"):
  static level, ZUPT only        rank 8: v (3), z accel bias, x/y gyro bias, and the two tilt / horizontal accel
                                 bias combinations g dth_y - dba_x, g dth_x + dba_y. Unobservable: position (3), yaw,
                                 the two tilt / horizontal accel bias combinations along the leveling ambiguity, z gyro
                                 bias (it only drives yaw).
  static level, ZARU only        rank 3: the gyro biases.
  static level, ZUPT + ZARU      rank 9.
  ZUPT + ZARU, two stops 90 deg  rank 11: the yaw change separates the horizontal accel bias from tilt.
  apart in yaw
  Never observable: position (3) and yaw (1); no amount of ZUPT/ZARU makes them observable.
"""
import math

import numpy as np

from algorithms.baseline_ins.covariance import STATE_NAMES, ErrorStateCovariance
from algorithms.zupt_zaru_ins.eskf import zaru_measurement, zupt_measurement

G = 9.80665
TOL = 1e-9


def _rz(yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def _rot(roll, pitch, yaw):
    cr, sr, cp, sp = math.cos(roll), math.sin(roll), math.cos(pitch), math.sin(pitch)
    Rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    Ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
    return _rz(yaw) @ Ry @ Rx


def observability(phases, zupt=True, zaru=True, dt=0.1):
    """phases: list of (C body->nav, seconds, stationary). Updates at every dt of a stationary phase.
    Returns (singular values (normalized columns), rank, null-space basis (15 x k))."""
    cov = ErrorStateCovariance((1e-4,) * 3, (1e-3,) * 3, (1e-6,) * 3, (1e-5,) * 3)
    g_n = np.array([0.0, 0.0, G])          # specific force at rest, navigation frame
    Phi = np.eye(15)
    rows = []
    for C, seconds, stationary in phases:
        for _ in range(max(1, int(round(seconds / dt)))):
            P1, _ = cov.transition(C, g_n, dt)
            Phi = P1 @ Phi
            if stationary:
                if zupt:
                    rows.append(zupt_measurement((0.0, 0.0, 0.0), np.eye(3)).H @ Phi)
                if zaru:
                    rows.append(zaru_measurement((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), np.eye(3)).H @ Phi)
    O = np.vstack(rows)
    norms = np.linalg.norm(O, axis=0)
    On = O / np.where(norms > 0, norms, 1.0)
    _, s, Vt = np.linalg.svd(On)
    rank = int(np.sum(s > TOL * s[0]))
    # back to physical units: x = x_normalized / column norm (columns that never appear are unobservable as they are)
    scale = np.where(norms > 0, norms, 1.0)
    null = Vt[rank:].T / scale[:, None]
    null = null / np.linalg.norm(null, axis=0, keepdims=True) if null.size else null
    return s, rank, null


def theory_directions(C, zaru):
    """Directions expected to be unobservable at rest with attitude C (body -> nav), in physical units:
    position (3); yaw; the leveling ambiguity (dtheta = J b, dba = b, J = M C / g as in
    ErrorStateCovariance.initial_covariance) for the two body vectors b that map onto the horizontal; and, without
    ZARU, the gyro bias along the body vector that maps onto the vertical (it only drives yaw)."""
    C = np.asarray(C, dtype=float)
    M = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 0.0]])
    J = M @ C / G
    out = {}
    for i, n in enumerate(("position_x", "position_y", "position_z")):
        e = np.zeros(15)
        e[i] = 1.0
        out[n] = e
    e = np.zeros(15)
    e[8] = 1.0
    out["yaw"] = e
    for axis, n in ((0, "tilt_accel_bias_x"), (1, "tilt_accel_bias_y")):
        b = C.T[:, axis]                       # body vector that the attitude maps onto the nav x / y axis
        d = np.zeros(15)
        d[6:9] = J @ b
        d[12:15] = b
        out[n] = d
    if not zaru:
        d = np.zeros(15)
        d[9:12] = C.T[:, 2]
        out["vertical_gyro_bias"] = d
    return out


def _in_null(null, d):
    if null.shape[1] == 0:
        return False
    Q, _ = np.linalg.qr(null)
    d = d / np.linalg.norm(d)
    return float(np.linalg.norm(d - Q @ (Q.T @ d))) < 1e-6


CASES = {
    "static_level_zupt": ([(np.eye(3), 5.0, True)], True, False, 8),
    "static_level_zaru": ([(np.eye(3), 5.0, True)], False, True, 3),
    "static_level_zupt_zaru": ([(np.eye(3), 5.0, True)], True, True, 9),
    "static_tilted_zupt_zaru": ([(_rot(math.radians(25), math.radians(-15), 0.0), 5.0, True)], True, True, 9),
    "two_stops_90deg_yaw_zupt_zaru": ([(np.eye(3), 5.0, True), (_rz(math.radians(45)), 3.0, False),
                                       (_rz(math.radians(90)), 5.0, True)], True, True, 11),
    "two_stops_90deg_yaw_zupt": ([(np.eye(3), 5.0, True), (_rz(math.radians(45)), 3.0, False),
                                  (_rz(math.radians(90)), 5.0, True)], True, False, 10),
}


def study():
    out = {}
    for name, (phases, zupt, zaru, expected) in CASES.items():
        s, rank, null = observability(phases, zupt, zaru)
        C_last = phases[-1][0]
        rec = {"rank": rank, "expected_rank": expected, "matches_theory": rank == expected,
               "unobservable_dimension": 15 - rank, "singular_values_normalized": [float(x) for x in s]}
        if zupt:
            theory = theory_directions(C_last, zaru)
            if len(phases) > 1:                # the yaw change between stops separates tilt and accel bias
                theory = {k: v for k, v in theory.items() if not k.startswith("tilt_accel_bias")}
            inside = {k: _in_null(null, v) for k, v in theory.items()}
            rec.update({"theoretical_unobservable_directions": inside,
                        "theory_spans_null_space": all(inside.values()) and len(inside) == 15 - rank})
        else:
            # ZARU alone observes only the gyro biases: every other unit direction must be unobservable
            inside = {STATE_NAMES[i]: _in_null(null, np.eye(15)[i]) for i in range(15) if not 9 <= i < 12}
            rec.update({"theoretical_unobservable_directions": inside,
                        "theory_spans_null_space": all(inside.values()) and len(inside) == 15 - rank})
        out[name] = rec
    return {"method": "rank of the stacked H Phi (runtime transition and Jacobians), unit-norm columns, tolerance "
                      f"{TOL} x largest singular value; update every 0.1 s while stationary; theoretical directions "
                      "checked for membership of the numerical null space",
            "cases": out}
