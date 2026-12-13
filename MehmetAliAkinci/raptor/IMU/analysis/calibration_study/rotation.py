"""Gyroscope rotation experiments: a stationary start, one manual rotation by a reference angle, a stationary end.

Per recording:
  1. Windows. A preliminary bias (median of the first seconds) is removed, the magnitude of the rate is smoothed and
     compared with a motion threshold; the motion extent is widened until the magnitude drops to a lower release
     threshold (hysteresis). The stationary windows are the data before the first and after the last motion
     sample, each separated from the motion by a guard interval (optionally limited to a fixed length next to the
     motion). Uses the whole recording, so the WINDOW SELECTION ITSELF IS OFFLINE.
  2. Bias, two methods kept apart:
       offline_interpolated  b(t) linear in time between the pre-window mean and the post-window mean (uses future
                             samples: an offline reference, never a real-time result)
       startup_causal        b = pre-window mean (available before the motion; what a real-time system can do)
  3. Angle: trapezoidal integral of the corrected rate from the end of the pre window to the start of the post window,
     with the NOMINAL step dt = 10 ms (historical convention); the effective-rate step is a sensitivity variant.
       main axis   rate of the nominal sensor axis (x, y or z)
       projected   rate projected on the measured "up" direction (calibrated accelerometer, pre window)
  4. Diagnostics: transverse rate (perpendicular to "up"), reverse rotation, saturation, temperature, axis alignment,
     inclination change, window noise and bias change, and the integration-window sensitivity.
Scale candidate of one recording: s = angle_main_offline / reference (w_cal = (w_raw - b) / s).
"""
import itertools
import math

import numpy as np

from analysis.calibration_study import AXES
from analysis.calibration_study.data import Rec, cumulative_trapezoid, trapezoid

DEG = 180 / math.pi


class WindowError(ValueError):
    pass


def moving_average(x, n):
    if n <= 1:
        return np.asarray(x, dtype=float)
    kernel = np.ones(n) / n
    return np.convolve(x, kernel, mode="same")


def detect_windows(gyro, dt, preliminary_bias_s, smoothing_s, motion_threshold_deg_s, guard_s,
                   stationary_window_s=None, min_stationary_s=5.0, release_threshold_deg_s=None):
    """Index ranges [pre0, pre1) and [post0, post1) of the stationary windows and the motion extent [m0, m1].

    Hysteresis: motion is DETECTED above motion_threshold_deg_s, and its extent is then widened in both directions
    until the smoothed magnitude falls to release_threshold_deg_s, so a slow start or end of a manual rotation stays
    out of the stationary windows."""
    n = len(gyro)
    p = max(2, int(round(preliminary_bias_s / dt)))
    b0 = np.median(gyro[:p], axis=0)
    magnitude = np.linalg.norm(gyro - b0, axis=1) * DEG
    smooth = moving_average(magnitude, max(1, int(round(smoothing_s / dt))))
    moving = np.flatnonzero(smooth > motion_threshold_deg_s)
    if len(moving) == 0:
        raise WindowError("no motion above the threshold")
    m0, m1 = int(moving[0]), int(moving[-1])
    if release_threshold_deg_s is not None:
        quiet = np.flatnonzero(smooth[:m0] <= release_threshold_deg_s)
        m0 = int(quiet[-1]) + 1 if len(quiet) else 0
        quiet = np.flatnonzero(smooth[m1 + 1:] <= release_threshold_deg_s)
        m1 = m1 + int(quiet[0]) if len(quiet) else n - 1
    guard = int(round(guard_s / dt))
    pre1, post0 = m0 - guard, m1 + guard + 1
    length = None if stationary_window_s is None else int(round(stationary_window_s / dt))
    pre0 = 0 if length is None else max(0, pre1 - length)
    post1 = n if length is None else min(n, post0 + length)
    minimum = int(round(min_stationary_s / dt))
    if pre1 - pre0 < minimum or post1 - post0 < minimum:
        raise WindowError(f"stationary windows too short: {(pre1 - pre0) * dt:.1f} s / {(post1 - post0) * dt:.1f} s "
                          f"(minimum {min_stationary_s} s)")
    return {"pre": (pre0, pre1), "post": (post0, post1), "motion": (m0, m1), "smoothed_magnitude_deg_s": smooth,
            "preliminary_bias_rad_s": b0}


def biases(rec: Rec, win):
    (a0, a1), (b0, b1) = win["pre"], win["post"]
    pre, post = rec.gyro[a0:a1].mean(axis=0), rec.gyro[b0:b1].mean(axis=0)
    t_pre, t_post = rec.tn[a0:a1].mean(), rec.tn[b0:b1].mean()
    frac = ((rec.tn - t_pre) / (t_post - t_pre))[:, None]
    return {"pre": pre, "post": post, "offline_interpolated": pre + frac * (post - pre),
            "startup_causal": np.tile(pre, (rec.n, 1)), "t_pre_s": float(t_pre), "t_post_s": float(t_post)}


def integration_range(win):
    return win["pre"][1] - 1, win["post"][0] + 1        # last pre-window sample .. first post-window sample


def angles(rec: Rec, win, up, dt, bias_series):
    """Main-axis and projected angles (deg) of one bias method over the integration range."""
    i0, i1 = integration_range(win)
    corrected = rec.gyro[i0:i1] - bias_series[i0:i1]
    return corrected, {"main": [trapezoid(corrected[:, k], dt) * DEG for k in range(3)],
                       "projected": trapezoid(corrected @ up, dt) * DEG}


def analyse(rec: Rec, axis, reference_deg, cfg, accel_profile, gravity):
    """All metrics of one rotation recording. accel_profile: calibration.profiles.CalibrationProfile (accel part)."""
    wcfg, qcfg = cfg["window_detection"], cfg["quality"]
    k = AXES.index(axis)
    dt = rec.dt_nominal
    win = detect_windows(rec.gyro, dt, wcfg["preliminary_bias_s"], wcfg["smoothing_s"],
                         wcfg["motion_threshold_deg_s"], wcfg["guard_s"], wcfg["stationary_window_s"],
                         wcfg["min_stationary_s"], wcfg.get("release_threshold_deg_s"))
    (a0, a1), (b0, b1) = win["pre"], win["post"]
    accel_cal = np.array([accel_profile.correct_accel(v) for v in (rec.accel[a0:a1].mean(axis=0),
                                                                    rec.accel[b0:b1].mean(axis=0))])
    up_pre, up_post = (v / np.linalg.norm(v) for v in accel_cal)
    nominal = np.zeros(3)
    nominal[k] = 1.0
    b = biases(rec, win)
    out = {"experiment_id": rec.id, "tag": rec.tag, "axis": axis, "reference_deg": reference_deg,
           "provenance": rec.provenance(),
           "windows_s": {"pre": [rec.tn[a0], rec.tn[a1 - 1]], "post": [rec.tn[b0], rec.tn[b1 - 1]],
                         "motion": [rec.tn[win["motion"][0]], rec.tn[win["motion"][1]]]},
           "bias_deg_s": {"pre": b["pre"] * DEG, "post": b["post"] * DEG, "change": (b["post"] - b["pre"]) * DEG},
           "window_gyro_std_deg_s": {"pre": rec.gyro[a0:a1].std(axis=0, ddof=1) * DEG,
                                     "post": rec.gyro[b0:b1].std(axis=0, ddof=1) * DEG},
           "up_pre": up_pre, "up_post": up_post,
           "axis_misalignment_deg": math.degrees(math.acos(min(1.0, abs(float(up_pre @ nominal))))),
           "up_axis_sign": float(np.sign(up_pre[k])),
           "inclination_change_deg": math.degrees(math.atan2(np.linalg.norm(np.cross(up_pre, up_post)),
                                                             float(up_pre @ up_post))),
           "accel_norm_pre_m_s2": float(np.linalg.norm(accel_cal[0])),
           "temperature_c": {"min": float(rec.temp.min()), "max": float(rec.temp.max()),
                             "pre": float(rec.temp[a0:a1].mean()), "post": float(rec.temp[b0:b1].mean())},
           "saturated_samples": {"accel": rec.saturated["accel"].tolist(), "gyro": rec.saturated["gyro"].tolist()}}
    results = {}
    for method in ("offline_interpolated", "startup_causal"):
        corrected, ang = angles(rec, win, up_pre, dt, b[method])
        results[method] = {"main_deg": ang["main"][k], "projected_deg": ang["projected"],
                           "other_axes_deg": [ang["main"][j] for j in range(3) if j != k]}
        if method == "offline_interpolated":
            main_rate = corrected[:, k]
            perp = corrected - np.outer(corrected @ up_pre, up_pre)
            theta_perp = cumulative_trapezoid(perp, dt)
            smooth_main = moving_average(main_rate * DEG, max(1, int(round(wcfg["smoothing_s"] / dt))))
            sign = math.copysign(1.0, reference_deg)
            reverse_rate = np.where(-sign * smooth_main > wcfg["motion_threshold_deg_s"], -sign * smooth_main, 0.0)
            out["transverse"] = {
                "peak_rate_deg_s": float(np.linalg.norm(perp, axis=1).max() * DEG),
                "peak_main_rate_deg_s": float(np.abs(main_rate).max() * DEG),
                "peak_angle_deg": float(np.linalg.norm(theta_perp, axis=1).max() * DEG),
                "final_angle_deg": float(np.linalg.norm(theta_perp[-1]) * DEG)}
            out["transverse"]["peak_rate_ratio"] = (out["transverse"]["peak_rate_deg_s"]
                                                    / out["transverse"]["peak_main_rate_deg_s"])
            out["reverse_angle_deg"] = trapezoid(reverse_rate, dt)
    out["angles"] = results
    i0, i1 = integration_range(win)
    out["integration_s"] = [float(rec.tn[i0]), float(rec.tn[i1 - 1])]
    off = results["offline_interpolated"]
    out["scale_candidate"] = {"main_offline": off["main_deg"] / reference_deg,
                              "projected_offline": off["projected_deg"] / reference_deg,
                              "main_causal": results["startup_causal"]["main_deg"] / reference_deg}
    # Timing sensitivity: integrating with dt = 1/effective rate scales every angle by nominal / effective rate.
    ratio = (1e9 / rec.period_ns) / rec.effective_rate_hz
    out["timing"] = {"effective_rate_hz": rec.effective_rate_hz, "angle_ratio_effective_over_nominal": ratio,
                     "main_offline_deg_effective": off["main_deg"] * ratio,
                     "scale_main_offline_effective": off["main_deg"] * ratio / reference_deg}
    out["quality"] = quality(out, qcfg)
    out["sensitivity"] = sensitivity(rec, axis, cfg)
    return out


def quality(r, q):
    checks = {
        "no_saturation": sum(r["saturated_samples"]["accel"]) + sum(r["saturated_samples"]["gyro"])
        <= q["max_saturated_samples"],
        "quiet_windows": max(max(r["window_gyro_std_deg_s"]["pre"]), max(r["window_gyro_std_deg_s"]["post"]))
        <= q["max_window_gyro_std_deg_s"],
        "stable_bias": max(abs(x) for x in r["bias_deg_s"]["change"]) <= q["max_bias_change_deg_s"],
        "axis_aligned": r["axis_misalignment_deg"] <= q["max_axis_misalignment_deg"] and r["up_axis_sign"] > 0,
        "inclination_kept": r["inclination_change_deg"] <= q["max_inclination_change_deg"],
        "low_transverse_motion": r["transverse"]["peak_angle_deg"] <= q["max_transverse_angle_deg"],
        "no_reverse_rotation": r["reverse_angle_deg"] <= q["max_reverse_angle_deg"],
        "stable_temperature": r["temperature_c"]["max"] - r["temperature_c"]["min"] <= q["max_temperature_change_c"],
    }
    return {"checks": checks, "passed_all": all(checks.values()), "failed": [k for k, v in checks.items() if not v]}


def sensitivity(rec: Rec, axis, cfg):
    """Main-axis offline angle for every combination of the sensitivity grid
    (motion threshold, release threshold (null = no hysteresis), guard, window length)."""
    wcfg, grid = cfg["window_detection"], cfg["sensitivity"]
    k = AXES.index(axis)
    releases = grid.get("release_threshold_deg_s", [wcfg.get("release_threshold_deg_s")])
    rows = []
    for thr, release, guard, length in itertools.product(grid["motion_threshold_deg_s"], releases, grid["guard_s"],
                                                         grid["stationary_window_s"]):
        key = {"threshold": thr, "release": release, "guard": guard, "window": length}
        try:
            win = detect_windows(rec.gyro, rec.dt_nominal, wcfg["preliminary_bias_s"], wcfg["smoothing_s"], thr,
                                 guard, length, wcfg["min_stationary_s"], release)
        except WindowError as error:
            rows.append({**key, "angle_deg": None, "error": str(error)})
            continue
        b = biases(rec, win)
        i0, i1 = integration_range(win)
        main = trapezoid(rec.gyro[i0:i1, k] - b["offline_interpolated"][i0:i1, k], rec.dt_nominal) * DEG
        causal = trapezoid(rec.gyro[i0:i1, k] - b["startup_causal"][i0:i1, k], rec.dt_nominal) * DEG
        rows.append({**key, "angle_deg": main, "causal_angle_deg": causal})
    good = [r["angle_deg"] for r in rows if r["angle_deg"] is not None]
    return {"grid": rows, "angle_min_deg": min(good) if good else None, "angle_max_deg": max(good) if good else None,
            "angle_range_deg": (max(good) - min(good)) if good else None, "combinations": len(rows),
            "failed_combinations": len(rows) - len(good)}


def direction_balanced(scales):
    """{tag: (reference, scale)} -> mean of (mean of positive-turn scales, mean of negative-turn scales)."""
    pos = [s for ref, s in scales.values() if ref > 0]
    neg = [s for ref, s in scales.values() if ref < 0]
    if not pos or not neg:
        raise ValueError("direction-balanced averaging needs positive and negative turns")
    p, n = float(np.mean(pos)), float(np.mean(neg))
    return {"scale": (p + n) / 2, "positive_mean": p, "negative_mean": n, "positive_minus_negative": p - n,
            "n_positive": len(pos), "n_negative": len(neg), "plain_mean": float(np.mean(pos + neg)),
            "spread": float(np.max(pos + neg) - np.min(pos + neg))}


def validation_errors(results, scale, key="main_deg", method="offline_interpolated"):
    """Angle error (deg) of each validation recording with bias only and with bias + scale; RMSE over recordings."""
    rows = []
    for r in results:
        measured = r["angles"][method][key]
        rows.append({"tag": r["tag"], "reference_deg": r["reference_deg"], "measured_deg": measured,
                     "error_bias_only_deg": measured - r["reference_deg"],
                     "error_bias_and_scale_deg": measured / scale - r["reference_deg"]})
    rmse = (lambda name: float(np.sqrt(np.mean([row[name] ** 2 for row in rows]))))
    return {"rows": rows, "rmse_bias_only_deg": rmse("error_bias_only_deg"),
            "rmse_bias_and_scale_deg": rmse("error_bias_and_scale_deg"), "scale": scale, "angle": key,
            "bias_method": method}
