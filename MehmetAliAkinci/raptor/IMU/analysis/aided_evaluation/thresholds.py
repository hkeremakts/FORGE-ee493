"""Derivation of the stationary-detector thresholds from DEVELOPMENT recordings only (stage S2).

Statistics are those of the RUNTIME detector (StationaryDetector), so the derivation and the detector cannot
disagree. Rule (development phase; evaluation recordings never enter this module, Partitions.require_development):

  window tests     q_r = 99.9 % quantile of the statistic over the full windows of development recording r;
                   threshold = MARGIN x median_r(q_r).
  instant tests    q_r = 99.99 % quantile of the single-sample value; threshold = MARGIN x median_r(q_r).
  norm deviation   orientation dependent (calibration residual), so also floored:
                   window:  MARGIN x 0.0276 m/s^2 (profile B norm error on INDEPENDENT data, CALIBRATION.md);
                   instant: MARGIN x (0.0276 + median_r(q_r - median sample deviation of r)).
  accel_change     second pass with the derived entry thresholds: |window mean f - f_ref| (and |f - f_ref|) over
                   the samples classified stationary, same quantile/median/margin rule.

Why the median over recordings, not the pooled quantile: the statistics measure sensor noise, whose distribution
does not depend on the orientation, and one development recording (CALS01ZNEG) contains a short disturbance
(window gyro RMS up to 0.42 deg/s against at most 0.13 deg/s in the other eleven) that sets the pooled 99.9 %
quantile. The pooled values are reported alongside. Development motion recordings (hand rotations) are used only to
report how far motion lies above the thresholds; nothing is fitted to them. The noise-model sigmas normalize the
motion energy.

The YAML values (configs/ins/zupt_zaru_ins.yaml) are these results rounded UP to two significant digits.
"""
from dataclasses import replace
import math

import numpy as np

from algorithms.zupt_zaru_ins.config import STATISTICS
from algorithms.zupt_zaru_ins.detector import StationaryDetector
from analysis.aided_evaluation.partitions import Partitions

MARGIN = 1.5
QUANTILE = 0.999
INSTANT_QUANTILE = 0.9999
INDEPENDENT_NORM_RESIDUAL_M_S2 = 0.0276   # CALIBRATION.md: profile B norm error on the CALTILT poses (validation)
DEG = 180.0 / math.pi
ENTRY = tuple(STATISTICS)                 # gyro_rms, gyro_axis_std, accel_norm_dev, accel_axis_std, motion_energy


def calibrated_samples(folder, profile, mounting):
    """Ready calibrated samples of a recording (after the profile's startup window)."""
    from calibration import replay as cal_replay
    meta = cal_replay.load_metadata(folder)
    cal = cal_replay.make_calibrator(profile, meta, mounting)
    out = []
    for raw in cal_replay.iter_raw_samples(folder, meta):
        s = cal.process(raw)
        if s.ready:
            out.append(s)
    return out, cal


def window_statistics(samples, det_cfg, gravity, period_ns=10_000_000):
    """(entry statistics of every full window (n, 5), |w| per sample, | ||f|| - g | per sample)."""
    det = StationaryDetector(det_cfg, gravity, period_ns)
    rows, inst_w, inst_a = [], [], []
    for s in samples:
        o = det.update(s)
        if o.window_n >= det.W:
            rows.append(o.stats[:5])
        w, f = s.gyro_rad_s, s.accel_m_s2
        inst_w.append(math.sqrt(w[0] ** 2 + w[1] ** 2 + w[2] ** 2))
        inst_a.append(abs(math.sqrt(f[0] ** 2 + f[1] ** 2 + f[2] ** 2) - gravity))
    return np.array(rows, dtype=float).reshape(-1, 5), np.array(inst_w), np.array(inst_a)


def change_statistics(samples, det_cfg, gravity, period_ns=10_000_000):
    """(accel_change of every stationary full window, |f - f_ref| of every stationary sample) with the runtime
    detector (entry thresholds of det_cfg; the change tests themselves disabled)."""
    det = StationaryDetector(replace(det_cfg, exit_accel_change_m_s2=None, instant_accel_change_m_s2=None), gravity,
                             period_ns)
    win, inst = [], []
    for s in samples:
        o = det.update(s)
        if o.stationary and det.f_ref is not None and math.isfinite(o.stats[5]):
            win.append(o.stats[5])
            f, r = s.accel_m_s2, det.f_ref
            inst.append(math.sqrt((f[0] - r[0]) ** 2 + (f[1] - r[1]) ** 2 + (f[2] - r[2]) ** 2))
    return np.array(win), np.array(inst)


def _q(a, q):
    return float(np.quantile(a, q)) if len(a) else None


def _robust(values):
    v = [x for x in values if x is not None]
    return float(np.median(v)) if v else None


def derive(det_cfg, gravity, profile=None, mounting=None, partitions=None, progress=print):
    from calibration import profiles
    from calibration import replay as cal_replay
    from algorithms.baseline_ins import load_default_mounting
    parts = partitions or Partitions()
    profile = profile or profiles.load_profile("validated_default")
    mounting = mounting or load_default_mounting()
    per_rec, cache, inputs = [], {}, {}
    pooled = []
    for tag in parts.dev_stationary:
        parts.require_development(tag)
        folder = cal_replay.find_recording(tag)
        inputs[folder.name] = cal_replay.sha256_file(folder / "imu_raw.csv")
        samples, _ = calibrated_samples(folder, profile, mounting)
        cache[tag] = samples
        st, w, a = window_statistics(samples, det_cfg, gravity)
        pooled.append(st)
        rec = {"tag": tag, "experiment_id": folder.name, "ready_samples": len(samples), "windows": len(st)}
        for i, n in enumerate(ENTRY):
            rec[f"{n}_q999"] = _q(st[:, i], QUANTILE)
            rec[f"{n}_max"] = float(st[:, i].max())
        rec.update({"instant_gyro_q9999_rad_s": _q(w, INSTANT_QUANTILE), "instant_gyro_max_rad_s": float(w.max()),
                    "instant_accel_dev_q9999_m_s2": _q(a, INSTANT_QUANTILE),
                    "instant_accel_dev_median_m_s2": _q(a, 0.5), "instant_accel_dev_max_m_s2": float(a.max())})
        per_rec.append(rec)
        progress(f"  {tag}: {len(samples)} ready samples, gyro_rms q99.9 {rec['gyro_rms_q999'] * DEG:.3f} deg/s")
    P = np.vstack(pooled)
    thresholds = {}
    for i, n in enumerate(ENTRY):
        med = _robust([r[f"{n}_q999"] for r in per_rec])
        thr = MARGIN * med
        floor = MARGIN * INDEPENDENT_NORM_RESIDUAL_M_S2 if n == "accel_norm_dev" else None
        if floor is not None:
            thr = max(thr, floor)
        key, factor = STATISTICS[n]
        thresholds[n] = {"yaml_key": f"entry_thresholds.{key}", "median_of_recording_q999_si": med,
                         "pooled_q999_si": _q(P[:, i], QUANTILE), "pooled_max_si": float(P[:, i].max()),
                         "margin": MARGIN, "floor_si": floor, "derived_si": thr, "derived_config_units": thr / factor}
    tail = _robust([r["instant_accel_dev_q9999_m_s2"] - r["instant_accel_dev_median_m_s2"] for r in per_rec])
    inst_a_med = _robust([r["instant_accel_dev_q9999_m_s2"] for r in per_rec])
    instant = {
        "gyro_deg_s": MARGIN * _robust([r["instant_gyro_q9999_rad_s"] for r in per_rec]) * DEG,
        "accel_norm_deviation_m_s2": max(MARGIN * inst_a_med, MARGIN * (INDEPENDENT_NORM_RESIDUAL_M_S2 + tail)),
        "accel_norm_deviation_floor_m_s2": MARGIN * (INDEPENDENT_NORM_RESIDUAL_M_S2 + tail),
        "accel_norm_deviation_median_q9999_m_s2": inst_a_med}
    # Second pass: specific-force change since the stationary entry, with the derived entry thresholds
    det2 = replace(det_cfg, entry={n: t["derived_si"] for n, t in thresholds.items()})
    qw, qi = [], []
    for tag in parts.dev_stationary:
        w, i = change_statistics(cache[tag], det2, gravity)
        qw.append(_q(w, QUANTILE))
        qi.append(_q(i, INSTANT_QUANTILE))
        next(r for r in per_rec if r["tag"] == tag).update({"accel_change_q999_m_s2": qw[-1],
                                                             "instant_accel_change_q9999_m_s2": qi[-1],
                                                             "stationary_windows_second_pass": int(len(w))})
    thresholds["accel_change"] = {"yaml_key": "exit_tests.accel_change_m_s2",
                                  "median_of_recording_q999_si": _robust(qw), "margin": MARGIN,
                                  "derived_si": MARGIN * _robust(qw), "derived_config_units": MARGIN * _robust(qw)}
    instant["accel_change_m_s2"] = MARGIN * _robust(qi)
    # Development motion recordings: how the statistics of hand rotations compare (reported, not fitted)
    motion = []
    for tag in parts.dev_motion:
        parts.require_development(tag)
        try:
            folder = cal_replay.find_recording(tag)
        except FileNotFoundError:
            motion.append({"tag": tag, "available": False})
            continue
        inputs[folder.name] = cal_replay.sha256_file(folder / "imu_raw.csv")
        samples, cal = calibrated_samples(folder, profile, mounting)
        if not samples:
            motion.append({"tag": tag, "available": True, "ready_samples": 0,
                           "startup_rejected": list(cal.startup_result.reasons) if cal.startup_result else None})
            continue
        st, _, _ = window_statistics(samples, det_cfg, gravity)
        above = {n: float(np.mean(st[:, i] > thresholds[n]["derived_si"])) for i, n in enumerate(ENTRY)}
        motion.append({"tag": tag, "available": True, "ready_samples": len(samples),
                       "fraction_of_windows_above_entry": above,
                       "max": {n: float(st[:, i].max()) for i, n in enumerate(ENTRY)}})
    return {"rule": {"margin": MARGIN, "window_quantile": QUANTILE, "instant_quantile": INSTANT_QUANTILE,
                     "aggregation": "median over development recordings of the per-recording quantile",
                     "norm_floor": f"{INDEPENDENT_NORM_RESIDUAL_M_S2} m/s^2 independent-data calibration residual "
                                   "(CALIBRATION.md), times the margin"},
            "detector_window_s": det_cfg.window_s, "profile": profile.profile_id, "partition": parts.metadata(),
            "inputs_sha256": inputs, "pooled_windows": int(len(P)), "thresholds": thresholds, "instant_exit": instant,
            "per_recording": per_rec, "development_motion": motion,
            "note": "Derived from development recordings only; evaluation recordings never enter this function."}
