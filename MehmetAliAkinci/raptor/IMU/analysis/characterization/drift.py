"""Error growth of pure inertial integration while the sensor does not move (true motion = zero).

Bias handling (parameters from calibration data only, or from the stationary interval before each window):
    raw       no correction
    constant  mean gyro output of the calibration data
    recent    mean gyro output of the `alignment_s` seconds directly before the window (re-zero at standstill)
    warmup    offset model in time since the first sample: level + amplitude exp(-t / tau), per axis
    temperature   offset model linear in die temperature, per axis
Attitude and gravity:
    level     initial attitude = identity (board assumed exactly level), gravity = 9.80665 m/s^2
    aligned   roll/pitch and the gravity magnitude from the mean accelerometer output before the window
The methods of the task: A = raw/level, B = constant/level, C = warmup/level, D = temperature/level,
E = recent/aligned (strapdown INS after a standstill alignment). B2 = recent/level is an addition, and all
bias options are also run aligned so that the effect of the bias can be seen without the tilt error.

Mechanization per sample: R <- R Exp(w dt), a = R f - g, v <- v + a dt, p <- p + v dt + a dt^2 / 2.
"""
import math

import numpy as np

from analysis.characterization.dataset import block_means
from analysis.characterization.thermal import exponential, exponential_fit

METHODS = (("A", "raw", "level"), ("B", "constant", "level"), ("B2", "recent", "level"), ("C", "warmup", "level"),
           ("D", "temperature", "level"), ("E", "recent", "aligned"), ("E_raw", "raw", "aligned"),
           ("E_constant", "constant", "aligned"), ("E_warmup", "warmup", "aligned"),
           ("E_temperature", "temperature", "aligned"))
BIASES = ("raw", "constant", "recent", "warmup", "temperature")
G = 9.80665


def exp_so3(phi):
    """Rotation matrices of rotation vectors, shape (..., 3) -> (..., 3, 3)."""
    angle = np.sqrt((phi * phi).sum(axis=-1))
    a = np.sinc(angle / np.pi)
    b = 0.5 * np.sinc(angle / (2 * np.pi)) ** 2
    x, y, z = phi[..., 0], phi[..., 1], phi[..., 2]
    out = np.empty(phi.shape + (3,))
    out[..., 0, 0] = 1 - b * (y * y + z * z)
    out[..., 1, 1] = 1 - b * (x * x + z * z)
    out[..., 2, 2] = 1 - b * (x * x + y * y)
    out[..., 0, 1] = b * x * y - a * z
    out[..., 1, 0] = b * x * y + a * z
    out[..., 0, 2] = b * x * z + a * y
    out[..., 2, 0] = b * x * z - a * y
    out[..., 1, 2] = b * y * z - a * x
    out[..., 2, 1] = b * y * z + a * x
    return out


def level_attitude(f):
    """Roll/pitch (yaw = 0) that turns the mean specific force f (..., 3) into (0, 0, |f|)."""
    roll = np.arctan2(f[..., 1], f[..., 2])
    pitch = np.arctan2(-f[..., 0], np.hypot(f[..., 1], f[..., 2]))
    cr, sr, cp, sp = np.cos(roll), np.sin(roll), np.cos(pitch), np.sin(pitch)
    out = np.empty(f.shape + (3,))
    out[..., 0, 0], out[..., 0, 1], out[..., 0, 2] = cp, sp * sr, sp * cr
    out[..., 1, 0], out[..., 1, 1], out[..., 1, 2] = 0.0, cr, -sr
    out[..., 2, 0], out[..., 2, 1], out[..., 2, 2] = -sp, cp * sr, cp * cr
    return out


def integrate(gyro, accel, dt, rotation, gravity):
    """Strapdown over axis 0 = time. gyro/accel: callables k -> (..., 3). Returns (R, v, p)."""
    v = np.zeros(rotation.shape[:-1])
    p = np.zeros_like(v)
    down = np.zeros_like(v)
    down[..., 2] = gravity
    for k in range(gyro.steps):
        a = (rotation @ accel(k)[..., None])[..., 0] - down
        p += v * dt + 0.5 * dt * dt * a
        v += a * dt
        rotation = rotation @ exp_so3(gyro(k) * dt)
    return rotation, v, p


class _Corrected:
    """Samples start + k minus the offset of each bias option, shape (methods, windows, 3)."""

    def __init__(self, data, starts, offsets, steps):
        self.data, self.starts, self.offsets, self.steps = data, starts, offsets, steps

    def __call__(self, k):
        i = self.starts + k
        return self.data[i][None] - self.offsets(i)


def fit_models(rec, masks10, t10, temp10, y10):
    """Offset models from the 10 s means selected by masks10 only."""
    t, temp, y = t10[masks10], temp10[masks10], y10[masks10]
    warm = [exponential_fit(t, y[:, i]) for i in range(6)]
    ref = float(temp.mean())
    line = [np.polyfit(temp - ref, y[:, i], 1) if np.ptp(temp) > 0.1 else np.array([0.0, y[:, i].mean()])
            for i in range(6)]
    return {"warmup": warm, "reference_temperature_c": ref, "temperature": line, "blocks": int(masks10.sum())}


def offset_tables(models, constant, t10, temp10):
    """Offsets per 10 s block for gyro (full bias) and accelerometer (change only), per bias option."""
    n = len(t10)
    gyro = {b: np.zeros((n, 3)) for b in BIASES}
    accel = {b: np.zeros((n, 3)) for b in BIASES}
    gyro["constant"][:] = constant
    for i in range(3):
        a, g = models["warmup"][i], models["warmup"][i + 3]
        accel["warmup"][:, i] = exponential(t10, a) - a["level"]
        gyro["warmup"][:, i] = exponential(t10, g)
        dt = temp10 - models["reference_temperature_c"]
        accel["temperature"][:, i] = models["temperature"][i][0] * dt
        gyro["temperature"][:, i] = np.polyval(models["temperature"][i + 3], dt)
    return gyro, accel


def run_windows(rec, starts, steps, tables, size10, alignment):
    """End-of-window errors of every method for windows [s, s + steps). Returns dict of arrays (methods, windows)."""
    gyro_table, accel_table = tables
    biases = [m[1] for m in METHODS]
    g_tab = np.stack([gyro_table[b] for b in biases])                      # (methods, blocks, 3)
    a_tab = np.stack([accel_table[b] for b in biases])
    last = g_tab.shape[1] - 1
    before = np.stack([rec.x[s - alignment:s].mean(axis=0) for s in starts])           # (windows, 6)
    centre = np.minimum((starts - alignment // 2) // size10, last)
    recent = np.array([b == "recent" for b in biases])

    def gyro_offset(i):
        out = g_tab[:, np.minimum(i // size10, last)]
        out[recent] = before[:, 3:]
        return out

    def accel_offset(i):
        return a_tab[:, np.minimum(i // size10, last)]

    aligned = np.array([m[2] == "aligned" for m in METHODS])
    force = before[None, :, :3] - a_tab[:, centre]
    start_rotation = np.broadcast_to(np.eye(3), (len(METHODS), len(starts), 3, 3)).copy()
    start_rotation[aligned] = level_attitude(force[aligned])
    gravity = np.full((len(METHODS), len(starts)), G)
    gravity[aligned] = np.linalg.norm(force[aligned], axis=-1)
    rotation, v, p = integrate(_Corrected(rec.x[:, 3:], starts, gyro_offset, steps),
                               _Corrected(rec.x[:, :3], starts, accel_offset, steps),
                               1 / rec.fs, start_rotation, gravity)
    error = rotation @ np.swapaxes(start_rotation, -1, -2)                 # navigation-frame rotation error
    # atan2 form: exact for the tiny angles of short windows, where arccos loses all digits
    axis = np.stack([error[..., 2, 1] - error[..., 1, 2], error[..., 0, 2] - error[..., 2, 0],
                     error[..., 1, 0] - error[..., 0, 1]], axis=-1)
    trace = np.trace(error, axis1=-2, axis2=-1)
    return {"attitude_deg": np.degrees(np.arctan2(np.linalg.norm(axis, axis=-1), trace - 1)),
            "tilt_deg": np.degrees(np.arctan2(np.hypot(error[..., 0, 2], error[..., 1, 2]), error[..., 2, 2])),
            "heading_deg": np.degrees(np.abs(np.arctan2(error[..., 1, 0], error[..., 0, 0]))),
            "velocity_m_s": np.linalg.norm(v, axis=-1), "position_horizontal_m": np.hypot(p[..., 0], p[..., 1]),
            "position_3d_m": np.linalg.norm(p, axis=-1)}


def _rows(regime, duration, errors):
    rows = []
    for j, (name, bias, attitude) in enumerate(METHODS):
        row = {"regime": regime, "method": name, "bias_correction": bias, "initial_attitude": attitude,
               "duration_s": duration, "windows": errors["attitude_deg"].shape[1]}
        for key, values in errors.items():
            v = values[j]
            row[f"{key}_median"] = float(np.median(v))
            row[f"{key}_rms"] = float(math.sqrt(np.mean(v ** 2)))
            row[f"{key}_p95"] = float(np.percentile(v, 95))
            row[f"{key}_max"] = float(v.max())
        rows.append(row)
    return rows


def analyse(rec, cfg, steady_start_min, warmup_end_min, progress=print):
    """Returns (rows for drift_comparison.csv, description of splits and fitted models)."""
    size10 = int(round(10 * rec.fs))
    y10, temp10 = block_means(rec.x, size10), block_means(rec.temp, size10)
    t10 = (np.arange(len(temp10)) + 0.5) * size10 / rec.fs / 60                      # minutes
    total = rec.duration_s / 60
    alignment = int(round(cfg["alignment_s"] * rec.fs))
    rows, info = [], {"methods": [{"name": m, "bias_correction": b, "initial_attitude": a} for m, b, a in METHODS],
                      "alignment_s": cfg["alignment_s"], "regimes": {}}
    if rec.timing["segments"] > 1:
        info["skipped"] = "the recording has gaps; windows would cross them"
        return rows, info

    def describe(models, constant):
        return {"constant_gyro_bias_rad_s": [float(v) for v in constant],
                "warmup_model": {a: models["warmup"][i] for i, a in enumerate(("ax", "ay", "az", "gx", "gy", "gz"))},
                "temperature_slope_per_c": {a: float(models["temperature"][i][0])
                                            for i, a in enumerate(("ax", "ay", "az", "gx", "gy", "gz"))},
                "reference_temperature_c": models["reference_temperature_c"], "calibration_blocks_10s": models["blocks"]}

    # 1. Forward hold-out: the first part gives the parameters, the later part is evaluated.
    split = min(cfg["holdout_calibration_min"], 0.5 * total)
    calibration = t10 < split
    steady = steady_start_min if steady_start_min is not None and steady_start_min < split - 5 else 0.0
    constant = y10[calibration & (t10 >= steady), 3:].mean(axis=0)
    models = fit_models(rec, calibration, t10, temp10, y10)
    tables = offset_tables(models, constant, t10, temp10)
    begin = int(math.ceil(split * 60 * rec.fs))
    counts = {}
    for duration in cfg["durations_s"]:
        steps = int(round(duration * rec.fs))
        starts = np.arange(begin, rec.n - steps + 1, steps)
        if not len(starts):
            continue
        if len(starts) > cfg["max_windows"]:
            starts = starts[np.linspace(0, len(starts) - 1, cfg["max_windows"]).round().astype(int)]
        rows += _rows("steady_holdout", duration, run_windows(rec, starts, steps, tables, size10, alignment))
        counts[str(duration)] = len(starts)
        progress(f"  drift, steady hold-out, {duration} s: {len(starts)} windows")
    info["regimes"]["steady_holdout"] = {
        "calibration_min": [0.0, split], "constant_bias_from_min": [steady, split], "evaluation_min": [split, total],
        "windows": counts, **describe(models, constant),
        "meaning": "parameters from earlier data of the same run, evaluation on later data: independent samples, but "
                   "the same power-on, sensor, pose and room"}

    # 2. Warm-up: alternating blocks. The same warm-up is on both sides, so this tests interpolation only.
    block = cfg["warmup_block_min"]
    region = None if warmup_end_min is None else min(total, max(steady_start_min or 0, 2 * warmup_end_min))
    if region and region >= 4 * block:
        blocks = int(region // block)
        number = (t10 // block).astype(int)
        calibration = (number < blocks) & (number % 2 == 0)
        constant = y10[calibration, 3:].mean(axis=0)
        models = fit_models(rec, calibration, t10, temp10, y10)
        tables = offset_tables(models, constant, t10, temp10)
        counts = {}
        for duration in cfg["durations_s"]:
            if duration + cfg["alignment_s"] > block * 60:
                continue
            steps = int(round(duration * rec.fs))
            starts = []
            for b in range(1, blocks, 2):
                first = int((b * block * 60 + cfg["alignment_s"]) * rec.fs)
                end = min(int(math.ceil((b + 1) * block * 60 * rec.fs)) + 1, rec.n)   # +1: rounding of the edges
                starts += list(range(first, end - steps + 1, steps))
            starts = np.array(starts)
            if len(starts) > cfg["max_windows"]:
                starts = starts[np.linspace(0, len(starts) - 1, cfg["max_windows"]).round().astype(int)]
            rows += _rows("warmup_interleaved", duration, run_windows(rec, starts, steps, tables, size10, alignment))
            counts[str(duration)] = len(starts)
            progress(f"  drift, warm-up interleaved, {duration} s: {len(starts)} windows")
        info["regimes"]["warmup_interleaved"] = {
            "region_min": [0.0, blocks * block], "block_min": block, "calibration_blocks": "even", "evaluation_blocks": "odd",
            "windows": counts, **describe(models, constant),
            "meaning": "calibration and evaluation blocks alternate inside one warm-up: they test how well a model "
                       "interpolates this warm-up, not whether it predicts the next power-on"}
    info["note"] = ("Static error growth only. It says nothing about accuracy while driving: scale factor, "
                    "misalignment, vibration and motion-dependent errors do not act on a sensor at rest.")
    return rows, info


def reduction(rows, regime, duration, better, worse="A", key="attitude_deg_median"):
    """Factor by which `better` reduces the error of `worse`."""
    value = {r["method"]: r[key] for r in rows if r["regime"] == regime and r["duration_s"] == duration}
    if better not in value or worse not in value or not value[better]:
        return None
    return value[worse] / value[better]
