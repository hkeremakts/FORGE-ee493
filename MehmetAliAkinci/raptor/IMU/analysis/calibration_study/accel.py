"""Accelerometer six-position calibration (diagonal model) and its independent validation.

Six-position estimate per axis i, from the mean specific force of the +i-up pose (u_i) and the -i-up pose (d_i):
    bias_i  = (u_i + d_i) / 2
    scale_i = (u_i - d_i) / (2 g)
With several fit sets, u_i and d_i are the means over the sets (each pose recording weighted equally).

The model a_cal = (a_raw - bias) / scale corrects offset and sensitivity per axis. It does not estimate cross-axis
sensitivity or the placement tilt of each pose: a pose that is not exactly vertical moves part of g into the other
axes, which is why only the NORM of the specific force has a reference (g) that does not depend on placement.
"""
import math

import numpy as np

from analysis.calibration_study import AXES
from analysis.calibration_study.data import Rec

POSES = ("+x", "-x", "+y", "-y", "+z", "-z")


def pose_axis(label):
    return AXES.index(label[1]), (1.0 if label[0] == "+" else -1.0)


def pose_statistics(rec: Rec):
    return {"experiment_id": rec.id, "samples": rec.n, "mean_m_s2": rec.accel.mean(axis=0),
            "std_m_s2": rec.accel.std(axis=0, ddof=1), "temperature_c": float(rec.temp.mean()),
            "saturated": int(rec.saturated["accel"].sum()), "csv_sha256": rec.csv_sha256}


def fit_six_position(sets, gravity):
    """sets: {set_name: {pose_label: mean vector (3,)}}. Returns bias (3,), scale (3,) and the pose means used."""
    bias, scale = np.zeros(3), np.zeros(3)
    for i, axis in enumerate(AXES):
        up = np.mean([poses[f"+{axis}"][i] for poses in sets.values()])
        down = np.mean([poses[f"-{axis}"][i] for poses in sets.values()])
        bias[i] = (up + down) / 2
        scale[i] = (up - down) / (2 * gravity)
    return bias, scale


def correct(vectors, bias, scale):
    return (np.asarray(vectors) - bias) / scale


def norm_rmse_of_means(means, gravity):
    """RMS over recordings of (|mean vector| - g): the metric of the historical SET03 / TILT results."""
    norms = np.linalg.norm(np.asarray(means), axis=1)
    return float(np.sqrt(np.mean((norms - gravity) ** 2)))


def norm_rmse_of_samples(samples, gravity):
    norms = np.linalg.norm(np.asarray(samples), axis=1)
    return float(np.sqrt(np.mean((norms - gravity) ** 2))), float(norms.mean())


def pose_vector_error(mean_cal, label, gravity):
    """Error of a calibrated six-position mean against the nominal vector g * (+/-e_i).

    The nominal vector assumes a perfectly vertical axis; the tilt of the placement is included in the error, so the
    vector error is an upper bound on the calibration error along that pose, and off_axis_deg is the placement tilt
    plus any misalignment."""
    i, sign = pose_axis(label)
    reference = np.zeros(3)
    reference[i] = sign * gravity
    error = np.asarray(mean_cal) - reference
    off = math.degrees(math.atan2(np.linalg.norm(np.delete(mean_cal, i)), abs(mean_cal[i])))
    return {"reference_m_s2": reference, "vector_error_m_s2": error, "vector_error_norm_m_s2": float(np.linalg.norm(error)),
            "along_axis_error_m_s2": float(sign * mean_cal[i] - gravity), "off_axis_tilt_deg": off,
            "norm_error_m_s2": float(np.linalg.norm(mean_cal) - gravity)}


def tilt_diagnostics(mean_cal, gravity):
    """Inclination of the measured 'up' from the sensor z axis, and its direction (diagnostic only: the nominal
    45 deg poses were set by hand, so no vector reference is justified)."""
    up = np.asarray(mean_cal) / np.linalg.norm(mean_cal)
    return {"inclination_from_z_deg": math.degrees(math.acos(max(-1.0, min(1.0, up[2])))),
            "up_unit": up, "norm_error_m_s2": float(np.linalg.norm(mean_cal) - gravity)}
