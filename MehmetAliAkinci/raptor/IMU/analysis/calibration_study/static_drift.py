"""Independent static drift evaluation (IMUSTATICV1): stationary angular-rate integration, NOT heading or position
validation of a moving robot.

    startup window   t_nominal in [0, startup_s): gyro bias (3 axes) and gravity direction only
    evaluation       t_nominal >= startup_s: never used to estimate anything

The startup bias and gravity direction come from the shared runtime calibrator (profile validated_default), so this
analysis exercises the same code a navigation algorithm will use; a numpy recomputation checks it.
Integration: trapezoidal, nominal dt = 10 ms (historical convention), angles start at 0 at the first evaluation
sample and are not wrapped. Variants: effective-rate dt; quaternion propagation of the bias-corrected 3-axis rate
(general 3D attitude error, which a fixed projection cannot replace during motion).
"""
import math

import numpy as np

from analysis.calibration_study.data import Rec, cumulative_trapezoid
from calibration.calibrator import ImuCalibrator
from calibration.interface import RawImuSample

DEG = 180 / math.pi


def runtime_startup(rec: Rec, profile, startup_s):
    """Startup result of the runtime calibrator fed with the recording's first samples."""
    if abs(profile.startup.duration_s - startup_s) > 1e-9:
        raise ValueError(f"profile startup duration {profile.startup.duration_s} s differs from {startup_s} s")
    cal = ImuCalibrator(profile, period_ns=rec.period_ns)
    for i in range(rec.n):
        raw = RawImuSample.from_counts(int(rec.sample_id[i]), int(rec.t_nominal_ns[i]), rec.counts[i].tolist(),
                                       t_host_ns=int(rec.t_host_ns[i]))
        cal.process(raw)
        if cal.startup.status in ("succeeded", "failed"):
            break
    return cal.finish_startup()


def quaternion_attitude_error(omega, dt):
    """Rotation angle (deg) of the attitude propagated from the identity with body rates omega (N,3) rad/s, using
    the exact quaternion increment of each mean rate (midpoint of consecutive samples)."""
    q = np.array([1.0, 0.0, 0.0, 0.0])
    out = np.zeros(len(omega))
    mid = (omega[1:] + omega[:-1]) * 0.5
    for i, w in enumerate(mid, start=1):
        angle = np.linalg.norm(w) * dt
        if angle > 0:
            axis = w / np.linalg.norm(w)
            dq = np.array([math.cos(angle / 2), *(math.sin(angle / 2) * axis)])
            w0, x0, y0, z0 = q
            w1, x1, y1, z1 = dq
            q = np.array([w0 * w1 - x0 * x1 - y0 * y1 - z0 * z1, w0 * x1 + x0 * w1 + y0 * z1 - z0 * y1,
                          w0 * y1 - x0 * z1 + y0 * w1 + z0 * x1, w0 * z1 + x0 * y1 - y0 * x1 + z0 * w1])
            q /= np.linalg.norm(q)
        out[i] = 2 * math.degrees(math.atan2(np.linalg.norm(q[1:]), abs(q[0])))
    return out


def analyse(rec: Rec, profile, startup_s, checkpoints_s):
    period = rec.period_ns
    n_start = int(np.searchsorted(rec.t_nominal_ns - rec.t_nominal_ns[0], int(round(startup_s * 1e9)), "left"))
    start, evaluation = slice(0, n_start), slice(n_start, rec.n)
    if n_start <= 0 or n_start >= rec.n or start.stop != evaluation.start:
        raise ValueError("startup and evaluation windows must be adjacent and non-overlapping")
    result = runtime_startup(rec, profile, startup_s)
    if not result.succeeded:
        raise ValueError(f"startup calibration failed: {result.reasons}")
    bias = np.array(result.gyro_bias_rad_s)
    check = rec.gyro[start].mean(axis=0)
    if np.abs(check - bias).max() > 1e-12:
        raise AssertionError("runtime startup bias differs from the numpy mean of the same window")
    up = np.array(result.gravity_up_unit)
    w = rec.gyro[evaluation]
    dt_nom = period / 1e9
    dt_eff = 1.0 / rec.effective_rate_hz
    corrected = w - bias
    series = {"raw_z": w[:, 2], "bias_corrected_x": corrected[:, 0], "bias_corrected_y": corrected[:, 1],
              "bias_corrected_z": corrected[:, 2], "bias_corrected_projected": corrected @ up}
    angles = {name: cumulative_trapezoid(sig, dt_nom) * DEG for name, sig in series.items()}
    angles_eff = {name: cumulative_trapezoid(sig, dt_eff) * DEG for name, sig in series.items()}
    attitude = quaternion_attitude_error(corrected, dt_nom)
    t_eval = (rec.t_nominal_ns[evaluation] - rec.t_nominal_ns[n_start]) / 1e9
    available = float(t_eval[-1])
    rate_ratio = (1e9 / period) / rec.effective_rate_hz     # nominal-to-effective time conversion
    checkpoints = []
    for c in checkpoints_s:
        if c > available + 1e-9:
            checkpoints.append({"checkpoint_s": c, "available": False,
                                "reason": f"evaluation interval is only {available:.2f} s"})
            continue
        i = int(np.searchsorted(t_eval, c - 1e-9))
        row = {"checkpoint_s": c, "available": True, "elapsed_nominal_s": float(t_eval[i]),
               "elapsed_effective_s": float(t_eval[i] * rate_ratio),
               "sample_index": int(n_start + i), "attitude_error_3d_deg": float(attitude[i])}
        row.update({f"{k}_deg": float(v[i]) for k, v in angles.items()})
        checkpoints.append(row)
    summary = {name: {"final_deg": float(a[-1]), "rmse_deg": float(np.sqrt(np.mean(a ** 2))),
                      "max_abs_deg": float(np.abs(a).max()),
                      "final_deg_effective_dt": float(angles_eff[name][-1]),
                      "rmse_deg_effective_dt": float(np.sqrt(np.mean(angles_eff[name] ** 2)))}
               for name, a in angles.items()}
    blocks = 10.0
    size = int(round(blocks / dt_nom))
    m = rec.n // size
    block_gyro = rec.gyro[:m * size].reshape(m, size, 3).mean(axis=1) * DEG
    block_temp = rec.temp[:m * size].reshape(m, size).mean(axis=1)
    accel_cal = np.array([profile.correct_accel(v) for v in rec.accel[evaluation]])
    raw_norm = np.linalg.norm(rec.accel[evaluation], axis=1)
    cal_norm = np.linalg.norm(accel_cal, axis=1)
    g = profile.gravity_m_s2
    return {
        "experiment_id": rec.id, "provenance": rec.provenance(), "label": "stationary angular-rate integration; "
        "not dynamic heading or position validation",
        "windows": {"startup_samples": [0, n_start], "evaluation_samples": [n_start, rec.n],
                    "startup_s_nominal": [0.0, startup_s], "evaluation_duration_nominal_s": available,
                    "evaluation_duration_effective_s": available * rate_ratio,
                    "rule": "t_nominal - t0 < startup_s is startup; the rest is evaluation"},
        "startup": result.as_dict(),
        "startup_bias_deg_s": (bias * DEG).tolist(),
        "gravity_up_unit": up.tolist(),
        "residual_mean_deg_s": (corrected.mean(axis=0) * DEG).tolist(),
        "residual_std_deg_s": (corrected.std(axis=0, ddof=1) * DEG).tolist(),
        "angles": summary,
        "attitude_error_3d_deg": {"final": float(attitude[-1]), "rmse": float(np.sqrt(np.mean(attitude ** 2))),
                                  "method": "quaternion propagation of the bias-corrected 3-axis rate (true attitude "
                                            "constant)"},
        "checkpoints": checkpoints,
        "accel_norm": {"raw_mean_m_s2": float(raw_norm.mean()), "calibrated_mean_m_s2": float(cal_norm.mean()),
                       "raw_rmse_m_s2": float(np.sqrt(np.mean((raw_norm - g) ** 2))),
                       "calibrated_rmse_m_s2": float(np.sqrt(np.mean((cal_norm - g) ** 2))),
                       "samples": int(len(raw_norm)), "over": "evaluation samples (t_nominal >= startup_s)"},
        "temperature_c": {"startup_mean": float(rec.temp[start].mean()), "evaluation_min": float(rec.temp[evaluation].min()),
                          "evaluation_max": float(rec.temp[evaluation].max())},
        "_series": {"t_eval_s": t_eval, "angles": angles, "attitude": attitude, "block_t_s": (np.arange(m) + 0.5) * blocks,
                    "block_gyro_deg_s": block_gyro, "block_temp_c": block_temp, "startup_s": startup_s},
    }
