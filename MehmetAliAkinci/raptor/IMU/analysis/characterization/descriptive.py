"""Descriptive statistics, rolling windows and isolated step events."""
import math

import numpy as np

from analysis.characterization.dataset import block_means


def describe(x, percentiles):
    """Statistics of one channel over all samples. Skewness / excess kurtosis: moment estimators, 0 / 0 for normal."""
    n = len(x)
    mean = float(x.mean())
    d = x - mean
    m2 = float(d @ d) / n
    sd = math.sqrt(m2)
    return {"n": n, "mean": mean, "median": float(np.median(x)), "std": math.sqrt(m2 * n / (n - 1)),
            "variance": m2 * n / (n - 1), "rms": math.sqrt(m2 + mean * mean),
            "min": float(x.min()), "max": float(x.max()),
            "percentiles": {f"p{p:g}": float(v) for p, v in zip(percentiles, np.percentile(x, percentiles))},
            "skewness": float(np.mean(d ** 3) / sd ** 3) if sd else None,
            "excess_kurtosis": float(np.mean(d ** 4) / sd ** 4 - 3) if sd else None}


def remove_block_means(x, size):
    """x minus the mean of its block: short-term noise without slow drift. An incomplete last block is dropped."""
    m = len(x) // size
    y = x[:m * size].reshape((m, size) + x.shape[1:])
    return (y - y.mean(axis=1, keepdims=True)).reshape((m * size,) + x.shape[1:])


def rolling(x, size, step):
    """Centred rolling mean and standard deviation of every full window, evaluated every `step` samples; all
    samples enter each window. Returns (index of the window centre, mean, std)."""
    if len(x) < size:
        return np.empty(0, int), np.empty(0), np.empty(0)
    ref = x.mean()
    d = x - ref
    c1 = np.concatenate(([0.0], np.cumsum(d)))
    c2 = np.concatenate(([0.0], np.cumsum(d * d)))
    a = np.arange(0, len(x) - size + 1, step)
    mean = (c1[a + size] - c1[a]) / size
    var = (c2[a + size] - c2[a]) / size - mean ** 2
    return a + size // 2, mean + ref, np.sqrt(np.maximum(var, 0) * size / (size - 1))


def window_variation(x, size):
    """How much the mean of non-overlapping windows moves."""
    b = block_means(x, size)
    if len(b) < 2:
        return None
    return {"windows": len(b), "std_of_window_means": float(b.std(ddof=1)),
            "peak_to_peak_of_window_means": float(np.ptp(b)),
            "std_of_consecutive_differences": float(np.diff(b).std(ddof=1)) if len(b) > 2 else None}


def running_median(x, window):
    half = window // 2
    padded = np.pad(x, half, mode="edge")
    return np.median(np.lib.stride_tricks.sliding_window_view(padded, 2 * half + 1), axis=1)


def step_events(x, t, fs, cfg):
    """Excursions of the block means from their running median (bistable, telegraph-like offsets), one channel.
    Returns (events, robust sigma of the smoothed block means)."""
    size = int(round(cfg["block_s"] * fs))
    b = block_means(x, size)
    tb = t[0] + (np.arange(len(b)) + 0.5) * size / fs
    window = int(round(cfg["median_window_s"] / cfg["block_s"])) | 1
    if len(b) < 2 * window:
        return [], None
    residual = b - running_median(b, window)
    smooth = np.convolve(np.pad(residual, 1, mode="edge"), np.ones(3) / 3, "valid")
    sigma = 1.4826 * float(np.median(np.abs(smooth - np.median(smooth))))
    hot = np.abs(smooth) > cfg["threshold_sigma"] * sigma
    events, i = [], 0
    while i < len(hot):
        if not hot[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(hot) and hot[j + 1:j + 3].any():
            j += 1
        if (j - i + 1) * cfg["block_s"] >= cfg["min_duration_s"]:
            events.append({"start_s": float(tb[i] - size / fs / 2), "duration_s": float((j - i + 1) * size / fs),
                           "mean_offset": float(residual[i:j + 1].mean()),
                           "peak_sigma": float(np.abs(smooth[i:j + 1]).max() / sigma)})
        i = j + 1
    return events, sigma


def check_rotation(event, axis, rec, guard_s=20.0):
    """If the event were a real rotation about x or y, gravity would tilt in the accelerometer. Compares the expected
    with the observed change. Only for gyro x/y with gravity on z; None otherwise."""
    if axis not in ("gx", "gy"):
        return None
    mean = rec.x[:, :3].mean(axis=0)
    if abs(mean[2]) < 0.9 * np.linalg.norm(mean):
        return None
    angle = event["mean_offset"] * event["duration_s"]
    # Rotation of the sensor by theta about its x axis: f_y -> +g sin(theta); about its y axis: f_x -> -g sin(theta).
    other, sign = (1, 1.0) if axis == "gx" else (0, -1.0)
    start, end = event["start_s"], event["start_s"] + event["duration_s"]
    (a0, a1), (b0, b1) = rec.slice(start - guard_s - 2, start - 2), rec.slice(end + 2, end + 2 + guard_s)
    if a1 - a0 < 5 * rec.fs or b1 - b0 < 5 * rec.fs:
        return None
    before, after = block_means(rec.x[a0:a1, other], int(rec.fs)), block_means(rec.x[b0:b1, other], int(rec.fs))
    error = math.hypot(before.std(ddof=1) / math.sqrt(len(before)), after.std(ddof=1) / math.sqrt(len(after)))
    expected = sign * mean[2] * math.sin(angle)
    observed = float(after.mean() - before.mean())
    if abs(expected) < 3 * error:
        verdict = "inconclusive: the rotation would be too small to see"
    elif abs(observed - expected) > 3 * error:
        verdict = "not a rotation: the expected tilt is absent (sensor-internal offset change)"
    else:
        verdict = "consistent with a real rotation"
    return {"implied_angle_deg": math.degrees(angle), "accel_axis": ("ax", "ay")[other],
            "expected_accel_change_m_s2": expected, "observed_accel_change_m_s2": observed,
            "observed_standard_error_m_s2": error, "verdict": verdict}
