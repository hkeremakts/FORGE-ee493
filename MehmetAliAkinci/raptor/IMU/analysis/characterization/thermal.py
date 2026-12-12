"""Warm-up, thermal settling and bias-temperature regression of a static recording.

Wording: for the gyroscope the static mean is the zero-rate output (bias; it also contains the Earth rate, at
most 0.0042 deg/s). For the accelerometer the static mean is gravity + bias + scale error + tilt, which one pose
cannot separate: it is called "static output", never bias. Only its changes are discussed.
"""
import math

import numpy as np

from analysis.characterization import AXES
from analysis.characterization.dataset import block_means


def slopes(values, dt, window):
    """Least-squares slope over a centred window of `window` (odd) points; NaN at the ends."""
    x = (np.arange(window) - window // 2) * dt
    out = np.full(len(values), np.nan)
    if len(values) >= window:
        out[window // 2:len(values) - window // 2] = np.convolve(values, x[::-1] / (x @ x), "valid")
    return out


def settling(temp10, dt_min, cfg, threshold):
    """(first settled time, last time above the threshold, slope series) in minutes; None if it never settles."""
    window = int(round(cfg["slope_window_min"] / dt_min)) | 1
    slope = slopes(temp10, dt_min, window)
    t = (np.arange(len(temp10)) + 0.5) * dt_min
    valid = ~np.isnan(slope)
    moving = np.zeros(len(t), bool)
    moving[valid] = np.abs(slope[valid]) > threshold
    hold = int(round(cfg["hold_min"] / dt_min))
    first = None
    index = np.flatnonzero(valid)
    for i in index:
        if i + hold > index[-1] + 1:
            break
        if not moving[i:i + hold].any():
            first = float(t[i])
            break
    last = float(t[np.flatnonzero(moving)[-1]]) if moving.any() else 0.0
    return first, last, slope


def exponential_fit(t, y):
    """y = level + amplitude exp(-t / tau): grid over tau, linear least squares for the rest."""
    best = None
    span = t[-1] - t[0]
    for tau in np.geomspace(max(span / 200, 1e-3), span * 2, 400):
        e = np.exp(-(t - t[0]) / tau)
        a = np.column_stack([np.ones_like(e), e])
        coefficient, *_ = np.linalg.lstsq(a, y, rcond=None)
        cost = float(((a @ coefficient - y) ** 2).sum())
        if best is None or cost < best[0]:
            best = (cost, tau, coefficient)
    cost, tau, (level, amplitude) = best
    total = float(((y - y.mean()) ** 2).sum())
    return {"level": float(level), "amplitude": float(amplitude), "tau": float(tau), "t0": float(t[0]),
            "r_squared": 1 - cost / total if total else None, "residual_rms": math.sqrt(cost / len(y)),
            "tau_at_grid_edge": bool(tau > 1.9 * span or tau < span / 190)}


def exponential(t, fit):
    return fit["level"] + fit["amplitude"] * np.exp(-(t - fit["t0"]) / fit["tau"])


def ols_hac(columns, y, lag):
    """Ordinary least squares with intercept. Returns (coefficients, naive SE, Newey-West SE, residuals)."""
    a = np.column_stack([np.ones(len(y)), *columns])
    inverse = np.linalg.inv(a.T @ a)
    coefficient = inverse @ a.T @ y
    r = y - a @ coefficient
    n, k = a.shape
    naive = np.sqrt(np.diag(inverse) * (r @ r) / (n - k))
    u = a * r[:, None]
    s = u.T @ u
    lag = min(lag, n // 3)
    for j in range(1, lag + 1):
        g = u[j:].T @ u[:-j]
        s += (1 - j / (lag + 1)) * (g + g.T)
    hac = np.sqrt(np.maximum(np.diag(inverse @ s @ inverse) * n / (n - k), 0))
    return coefficient, naive, hac, r


def regress(temp, y, t_min, lag):
    """Output against temperature, and against temperature plus time (how much of the slope is only drift?)."""
    if len(y) < 10 or np.ptp(temp) < 0.1:
        return None
    ref = float(temp.mean())
    c, naive, hac, r = ols_hac([temp - ref], y, lag)
    c2, _, hac2, r2 = ols_hac([temp - ref, (t_min - t_min.mean()) / 60], y, lag)
    return {"blocks": len(y), "temperature_range_c": [float(temp.min()), float(temp.max())],
            "correlation": float(np.corrcoef(temp, y)[0, 1]),
            "correlation_temperature_time": float(np.corrcoef(temp, t_min)[0, 1]),
            "slope_per_c": float(c[1]), "slope_standard_error_hac": float(hac[1]),
            "slope_standard_error_naive": float(naive[1]),
            "slope_ci95": [float(c[1] - 1.96 * hac[1]), float(c[1] + 1.96 * hac[1])],
            "significant_hac_95": bool(abs(c[1]) > 1.96 * hac[1]),
            "reference_temperature_c": ref, "value_at_reference": float(c[0]),
            "residual_rms": float(math.sqrt(np.mean(r ** 2))), "rms_before_fit": float(y.std()),
            "r_squared": float(1 - np.sum(r ** 2) / np.sum((y - y.mean()) ** 2)),
            "with_time_term": {"slope_per_c": float(c2[1]), "slope_standard_error_hac": float(hac2[1]),
                               "drift_per_hour": float(c2[2]), "drift_standard_error_hac": float(hac2[2]),
                               "residual_rms": float(math.sqrt(np.mean(r2 ** 2)))}}


def holdout(temp, y, t_min, fit_mask, test_mask, label):
    """RMS error on blocks that were not used for the fit: constant, temperature line, time line."""
    if fit_mask.sum() < 10 or test_mask.sum() < 10 or np.ptp(temp[fit_mask]) < 0.1:
        return None
    rms = lambda e: float(math.sqrt(np.mean(e ** 2)))                                      # noqa: E731
    by_t = np.polyfit(temp[fit_mask], y[fit_mask], 1)
    by_time = np.polyfit(t_min[fit_mask], y[fit_mask], 1)
    last = y[fit_mask][-5:].mean()
    result = {"split": label, "fit_blocks": int(fit_mask.sum()), "test_blocks": int(test_mask.sum()),
              "fit_temperature_c": [float(temp[fit_mask].min()), float(temp[fit_mask].max())],
              "test_temperature_c": [float(temp[test_mask].min()), float(temp[test_mask].max())],
              "rms_constant_mean": rms(y[test_mask] - y[fit_mask].mean()),
              "rms_constant_last_5_blocks": rms(y[test_mask] - last),
              "rms_temperature_model": rms(y[test_mask] - np.polyval(by_t, temp[test_mask])),
              "rms_time_model": rms(y[test_mask] - np.polyval(by_time, t_min[test_mask])),
              "slope_per_c": float(by_t[0])}
    result["temperature_model_better_than_constant"] = result["rms_temperature_model"] < result["rms_constant_mean"]
    return result


def analyse(rec, cfg):
    """Returns (result, series). series: arrays for figures and for the drift models (not written to JSON)."""
    ten = int(round(10 * rec.fs))
    dt_min = ten / rec.fs / 60
    temp10 = block_means(rec.temp, ten)
    total_min = rec.duration_s / 60
    threshold = cfg["slope_threshold_c_per_min"]
    first, last, slope = settling(temp10, dt_min, cfg, threshold)
    half = cfg["slope_window_min"] / 2
    sensitivity = []
    for value in cfg["sensitivity_thresholds_c_per_min"]:
        f, l, _ = settling(temp10, dt_min, cfg, value)
        sensitivity.append({"threshold_c_per_min": value, "first_settled_min": f, "last_exceedance_min": l})
    warmup_end = first
    if cfg["steady_start_min"] is not None:
        steady, reason = float(cfg["steady_start_min"]), "set in the configuration"
    elif first is None:
        steady, reason = None, "the temperature never settled"
    elif last <= first:
        steady, reason = first, "first settled time"
    elif (last + half) / total_min <= cfg["max_steady_start_fraction"]:
        steady, reason = last + half, "after the last time the temperature slope exceeded the threshold"
    else:
        steady, reason = first, "first settled time (later temperature disturbances exist)"

    size = int(round(cfg["regression_block_s"] * rec.fs))
    t_min = (np.arange(rec.n // size) + 0.5) * size / rec.fs / 60
    y = block_means(rec.x, size)
    temp = block_means(rec.temp, size)
    result = {"total_duration_min": total_min,
              "temperature_c": {"first_10s": float(temp10[0]), "max_10s": float(temp10.max()),
                                "time_of_max_min": float((np.argmax(temp10) + 0.5) * dt_min),
                                "last_10s": float(temp10[-1])},
              "settling": {"criterion": f"|dT/dt| over {cfg['slope_window_min']} min <= {threshold} degC/min for at least "
                                        f"{cfg['hold_min']} min (die temperature)",
                           "first_settled_min": first, "last_exceedance_min": last, "sensitivity": sensitivity},
              "warmup_region_min": [0.0, warmup_end], "steady_region_min": [steady, total_min],
              "steady_region_reason": reason}
    series = {"temp10": temp10, "t10_min": (np.arange(len(temp10)) + 0.5) * dt_min, "temp_slope": slope,
              "t_min": t_min, "y": y, "temp": temp}
    if steady is None:
        return result, series

    warm = t_min <= warmup_end
    stable = t_min >= steady
    fit_end = min(total_min, 2 * warmup_end)
    early10 = series["t10_min"] <= fit_end
    result["temperature_exponential"] = {"fit_range_min": [0.0, fit_end], "unit_tau": "min",
                                         **exponential_fit(series["t10_min"][early10], temp10[early10])}
    result["steady_temperature_c"] = {"mean": float(temp[stable].mean()), "min": float(temp[stable].min()),
                                      "max": float(temp[stable].max())}
    hac_lag = int(round(cfg["hac_lag_min"] * 60 / cfg["regression_block_s"]))
    y10 = block_means(rec.x, ten)
    axes = {}
    for i, axis in enumerate(AXES):
        steady_mean = float(y[stable, i].mean())
        first_hour = (t_min >= steady) & (t_min < steady + 60)
        fit = exponential_fit(series["t10_min"][early10], y10[early10, i])
        fit["unit_tau"] = "min"
        line = np.polyfit(t_min[stable], y[stable, i], 1)
        middle = 0.5 * (steady + total_min)
        entry = {
            "quantity": "gyroscope bias (zero-rate output)" if i >= 3 else
                        "static accelerometer output (gravity + bias + scale error + tilt; NOT a bias)",
            "unit": "rad/s" if i >= 3 else "m/s^2",
            "initial_10s": float(y10[0, i]), "initial_60s": float(y[0, i]),
            "warmup_end_value": float(y[(t_min > warmup_end - 3) & (t_min <= warmup_end + 3), i].mean()),
            "steady_mean": steady_mean,
            "steady_std_of_1min_means": float(y[stable, i].std(ddof=1)),
            "steady_peak_to_peak_of_1min_means": float(np.ptp(y[stable, i])),
            "steady_drift_per_hour": float(line[0] * 60),
            "warmup_change": float(y[(t_min > warmup_end - 3) & (t_min <= warmup_end + 3), i].mean() - y[0, i]),
            "warmup_peak_to_peak": float(np.ptp(y[warm, i])) if warm.any() else None,
            "initial_minus_steady": float(y[0, i] - steady_mean),
            "change_from_warmup_end_to_first_steady_hour": float(
                y[first_hour, i].mean() - y[(t_min > warmup_end - 3) & (t_min <= warmup_end + 3), i].mean())
            if first_hour.any() else None,
            "warmup_exponential": fit,
            "regression": {"warmup": regress(temp[warm], y[warm, i], t_min[warm], hac_lag),
                           "steady": regress(temp[stable], y[stable, i], t_min[stable], hac_lag),
                           "full": regress(temp, y[:, i], t_min, hac_lag)},
            "holdout": [h for h in (
                holdout(temp, y[:, i], t_min, warm, stable, "fit on warm-up, test on steady region"),
                holdout(temp, y[:, i], t_min, stable & (t_min < middle), t_min >= middle,
                        "fit on first half of steady region, test on second half"),
                holdout(temp, y[:, i], t_min, t_min < middle, t_min >= middle,
                        "fit on everything before the middle of the steady region, test on the rest"),
            ) if h],
        }
        axes[axis] = entry
    result["axes"] = axes
    result["causality_note"] = (
        "Temperature, time since power-on, ageing of the offsets and (for the accelerometer) tilt of the mounting "
        "changed together in this single run. The regressions describe this recording; they do not prove that "
        "temperature causes the change, and no temperature calibration is derived for use on the robot.")
    return result, series
