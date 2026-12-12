"""Candidate noise parameters for later Kalman filters (RINS-W, AI-IMU), written to noise_model.yaml.

Conventions, with fs = sample rate, dt = 1/fs:
    N      white noise coefficient, continuous time: two-sided PSD = N^2, unit (rad/s)/sqrt(Hz) = rad/sqrt(s)
    S1     one-sided PSD (Welch, datasheets): S1 = 2 N^2, so the datasheet "noise density" sqrt(S1) = sqrt(2) N
    sigma  discrete white noise per sample: sigma = N / sqrt(dt) = N sqrt(fs), unit rad/s
    K      random walk coefficient of the bias, continuous time: variance(b) grows by K^2 per second, unit
           (rad/s)/sqrt(s)
    step   bias increment per sample: K sqrt(dt), unit rad/s
Both published codes propagate P <- Phi (P + (G dt) Q (G dt)^T) Phi^T, so their Q entries are discrete:
    sigma_omega = N sqrt(fs) [rad/s]         sigma_b_omega = K sqrt(fs) [rad/s^2]
because sigma_omega^2 dt^2 = N^2 dt and sigma_b^2 dt^2 = K^2 dt. Same for the accelerometer.
"""
import math

import numpy as np

from analysis.characterization import AXES

# Read from the authors' repositories on 2026-12-12 (master branch). Standard deviations, discrete as explained above.
PUBLISHED = {
    "RINS-W (iekf.py, init_cov)": {
        "url": "https://github.com/mbrossar/RINS-W/blob/master/iekf.py",
        "sigma_omega_rad_s": 2e-3, "sigma_acc_m_s2": 7e-2, "sigma_b_omega_rad_s2": 5e-5, "sigma_b_acc_m_s3": 4e-5,
        "initial_b_omega_rad_s": 1e-3, "initial_b_acc_m_s2": 2e-2},
    "AI-IMU (main_kitti.py, covariances before learning; square roots)": {
        "url": "https://github.com/mbrossar/ai-imu-dr/blob/master/src/main_kitti.py",
        "sigma_omega_rad_s": math.sqrt(2e-4), "sigma_acc_m_s2": math.sqrt(1e-3),
        "sigma_b_omega_rad_s2": math.sqrt(1e-8), "sigma_b_acc_m_s3": math.sqrt(1e-6),
        "initial_b_omega_rad_s": math.sqrt(1e-8), "initial_b_acc_m_s2": math.sqrt(1e-3)},
}


def _sig(value, digits=4):
    return None if value is None else float(f"{value:.{digits - 1}e}")


def _list(values, digits=4):
    return [_sig(float(v), digits) for v in values]


def build(rec, allan_steady, density, covariance, thermal, hold, compare, region, noise_std):
    """allan_steady: {axis: parameters}; density: one-sided densities per axis; covariance: 6x6 short-term noise
    covariance; hold: rms change of 1 min means over 30 min per axis; compare: gyro means of other recordings."""
    fs = rec.fs
    out = {
        "format": "raptor-imu-noise-model/1.0",
        "status": "CANDIDATE from one static recording; not validated in any filter; not used by any running program",
        "experiment_id": rec.id, "sensor": {"model": rec.metadata["sensor"]["model_detected"],
                                            "label": rec.metadata["sensor"]["label"],
                                            "fingerprint": (rec.metadata["sensor"].get("fingerprint") or {}).get("hex")},
        "sample_rate_hz": round(fs, 4), "dt_s": _sig(1 / fs, 6), "source_region_min": region,
        "axes_order": ["x", "y", "z"], "frame": "sensor axes as printed on the board",
        "conventions": {
            "continuous_white_N": "two-sided PSD = N^2; discrete sigma = N*sqrt(fs)",
            "datasheet_density": "one-sided: sqrt(S1) = sqrt(2)*N",
            "bias_random_walk_K": "var(b) grows by K^2 per second; increment per sample = K*sqrt(dt)",
            "published_code_Q": "RINS-W and AI-IMU use P + (G*dt) Q (G*dt)': sigma_omega = N*sqrt(fs), sigma_b = K*sqrt(fs)"},
    }
    sensors = {}
    for name, offset, unit, scale in (("gyroscope", 3, "rad/s", 180 / math.pi), ("accelerometer", 0, "m/s^2", 1.0)):
        axes = AXES[offset:offset + 3]
        white = [allan_steady[a]["white"].get("value") for a in axes]
        fallback = [density[a] / math.sqrt(2) for a in axes]
        n = np.array([w if w is not None else f for w, f in zip(white, fallback)])
        walk = [allan_steady[a]["random_walk"] for a in axes]
        identified = [bool(w["identifiable"]) for w in walk]
        k = np.array([w["value"] if w["identifiable"] else w["upper_bound"] for w in walk])
        sensor = {
            "measurement_noise_density_continuous": {
                "symbol": "N", "value": _list(n), "unit": f"({unit})/sqrt(Hz)", "time_base": "continuous",
                "source": ["Allan slope -1/2" if w is not None else "PSD plateau / sqrt(2)" for w in white],
                "cross_check_psd_over_sqrt2": _list(fallback)},
            "measurement_noise_sigma_discrete": {
                "value": _list(n * math.sqrt(fs)), "unit": unit, "time_base": f"discrete, per sample at {fs:.4f} Hz",
                "formula": "N*sqrt(fs)"},
            "measured_sample_std": {
                "value": _list([noise_std[a] for a in axes]), "unit": unit,
                "note": "standard deviation of single samples (60 s block means removed, vibration intervals excluded if "
                        "any were found); contains the filter roll-off and flicker noise, so it is not N*sqrt(fs)"},
            "bias_process_noise_continuous": {
                "symbol": "K", "value": _list(k), "unit": f"({unit})/sqrt(s)", "time_base": "continuous",
                "identified_as_random_walk": identified,
                "meaning": "upper bound where not identified: the largest random walk that the Allan curve allows "
                           "(tau in tau_of_bound_s). A conservative start value, not a measured sensor property",
                "tau_of_bound_s": _list([w["tau_of_bound_s"] for w in walk], 3)},
            "bias_process_noise_step_discrete": {
                "value": _list(k / math.sqrt(fs)), "unit": unit, "time_base": "discrete, bias change per sample",
                "formula": "K*sqrt(dt)"},
            "bias_instability": {
                "value": [_sig(allan_steady[a]["flicker"].get("value")) for a in axes], "unit": unit,
                "confidence": [allan_steady[a]["flicker"].get("confidence", "not identifiable") for a in axes],
                "note": "flicker floor B (Allan plateau / 0.664). Do not use it as process noise: it is not K"},
            "allan_minimum": {"sigma": _list([allan_steady[a]["minimum"]["sigma"] for a in axes]), "unit": unit,
                              "tau_s": _list([allan_steady[a]["minimum"]["tau_s"] for a in axes], 3)},
            "published_code_convention": {
                "sigma_white": _list(n * math.sqrt(fs)), "sigma_white_unit": unit,
                "sigma_bias_walk": _list(k * math.sqrt(fs)), "sigma_bias_walk_unit": f"({unit})/s"},
        }
        t_axes = [thermal["axes"][a] for a in axes] if "axes" in thermal else None
        if offset == 3:
            spread = None
            if compare:
                means = np.array([c["gyro_mean_rad_s"] for c in compare])
                spread = np.abs(means - np.array([t["steady_mean"] for t in t_axes])).max(axis=0) if t_axes else None
            if t_axes:
                sensor["initial_bias_estimate"] = {
                    "after_power_on_first_60s": _list([t["initial_60s"] for t in t_axes], 5),
                    "thermally_steady_mean": _list([t["steady_mean"] for t in t_axes], 5), "unit": unit,
                    "use": "fallback only: measure the bias again at standstill before every run"}
            sensor["initial_bias_uncertainty"] = {
                "unit": unit, "time_base": "standard deviation of the initial state",
                "after_60s_standstill_average": _list([allan_steady[a]["tau_60s"] * math.sqrt(2) for a in axes], 3),
                "after_60s_standstill_average_meaning": "sqrt(2) x Allan deviation at 60 s: rms difference between one "
                                                        "minute's mean and the next minute's",
                "held_for_30_min": _list([hold[a] for a in axes], 3) if hold else None,
                "held_for_30_min_meaning": "rms change of the 1 min mean over 30 min in this recording",
                "other_recordings_largest_difference": _list(spread, 3) if spread is not None else None,
                "without_any_standstill": "datasheet initial tolerance +-5 deg/s (0.087 rad/s); turn-on repeatability "
                                          "was not measured"}
        else:
            sensor["initial_bias_estimate"] = {
                "value": None, "unit": unit,
                "reason": "not identifiable from one pose: the static output is gravity + bias + scale error + tilt",
                "static_output_for_information": _list([t["steady_mean"] for t in t_axes], 5) if t_axes else None}
            norm = float(np.linalg.norm([t["steady_mean"] for t in t_axes])) if t_axes else None
            sensor["initial_bias_uncertainty"] = {
                "unit": unit, "uncalibrated": 0.6,
                "uncalibrated_meaning": "datasheet initial zero-g tolerance 60 mg = 0.59 m/s^2 per axis; "
                                        "replace it after the six-face calibration",
                "static_norm_minus_standard_gravity": _sig(norm - 9.80665) if norm else None,
                "change_of_static_output_over_30_min": _list([hold[a] for a in axes], 3) if hold else None}
        sensors[name] = sensor
    out.update(sensors)
    out["measurement_noise_covariance_discrete"] = {
        "order": ["ax", "ay", "az", "gx", "gy", "gz"], "units": "(m/s^2)^2, (m/s^2)(rad/s), (rad/s)^2",
        "time_base": f"discrete, single samples at {fs:.4f} Hz", "matrix": [_list(r) for r in covariance["matrix"]],
        "source": covariance["source"]}
    out["published_values_for_comparison"] = {
        k: {a: (b if isinstance(b, str) else _sig(b, 3)) for a, b in v.items()} for k, v in PUBLISHED.items()}
    out["limits_of_use"] = [
        "Noise floor of a resting sensor. On a moving robot vibration, scale factor, misalignment and timing errors are "
        "larger: start from these values and inflate them on dynamic data (consistency test), never below them.",
        "The accelerometer is uncalibrated: calibrate bias and scale (six faces) before using any accelerometer value.",
        "One sensor, one power-on, one pose, one night.",
        "No running RAPTOR program reads this file."]
    return out
