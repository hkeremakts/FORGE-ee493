"""Navigation error metrics (numpy). The same definitions serve every stage S1-S7 (RESEARCH.md).

NavSeries collects the per-sample outputs of a navigation run (it is a `sink` of algorithms.baseline_ins.replay).
Stationary reference (IMUSTATICV1): the sensor did not move, so the true position and velocity are zero and the
true attitude is constant. The true initial attitude is NOT known (only its estimate from leveling), therefore
attitude metrics are CHANGES relative to the first navigation epoch, and the yaw is relative by construction.
"""
import math

import numpy as np

DEG = 180.0 / math.pi
G = 9.80665


class NavSeries:
    """Arrays of a navigation run, filled by calling the instance with each NavOutput."""

    def __init__(self):
        self._rows = []
        self._sigma = []
        self._steps = []
        self.has_sigma = False

    def __call__(self, out):
        self._rows.append((out.elapsed_s, out.dt_s, *out.p, *out.v, *out.q, *out.euler, out.yaw_unwrapped,
                           *out.gyro, *out.accel, *out.f_nav, *out.a_nav, out.t_sensor_ns, out.ins_flags))
        self._sigma.append(out.sigma)
        self._steps.append((out.step, out.status))

    def finalize(self):
        a = np.array(self._rows, dtype=float)
        self.t = a[:, 0]
        self.dt = a[:, 1]
        self.p, self.v, self.q = a[:, 2:5], a[:, 5:8], a[:, 8:12]
        self.euler, self.yaw_u = a[:, 12:15], a[:, 15]
        self.gyro, self.accel = a[:, 16:19], a[:, 19:22]
        self.f_nav, self.a_nav = a[:, 22:25], a[:, 25:28]
        self.t_sensor_ns = a[:, 28].astype(np.int64)
        self.flags = a[:, 29].astype(np.int64)
        self.step = np.array([s for s, _ in self._steps])
        self.status = np.array([s for _, s in self._steps])
        self.has_sigma = all(s is not None for s in self._sigma) and bool(self._sigma)
        self.sigma = np.array(self._sigma, dtype=float) if self.has_sigma else None
        self._rows = self._sigma = self._steps = None
        return self

    @property
    def n(self):
        return len(self.t) if hasattr(self, "t") else len(self._rows)


def q_multiply(a, b):
    aw, ax, ay, az = np.moveaxis(a, -1, 0)
    bw, bx, by, bz = np.moveaxis(b, -1, 0)
    return np.stack([aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw], axis=-1)


def q_conjugate(q):
    return q * np.array([1.0, -1.0, -1.0, -1.0])


def rotation_angle_deg(q):
    """Rotation angle (deg, 0..180) of unit quaternions (N,4)."""
    return 2.0 * np.degrees(np.arctan2(np.linalg.norm(q[..., 1:], axis=-1), np.abs(q[..., 0])))


def orientation_change_deg(q):
    """Angle of the rotation from the first attitude to every attitude (deg)."""
    return rotation_angle_deg(q_multiply(q_conjugate(q[0]), q))


def vertical_rotation_deg(q):
    """Accumulated rotation about the navigation z axis (deg, unwrapped), from the nav-frame increments
    q_k * conj(q_{k-1}) (twist about z). Independent of Euler angles, so valid at pitch +-90 deg where the ZYX yaw
    is singular (recordings with the sensor x axis up)."""
    d = q_multiply(q[1:], q_conjugate(q[:-1]))
    d = np.where(d[:, :1] < 0, -d, d)
    inc = 2.0 * np.arctan2(d[:, 3], d[:, 0])
    return np.degrees(np.concatenate([[0.0], np.cumsum(inc)]))


def angle_change_deg(series_rad):
    return (series_rad - series_rad[0]) * DEG


def _rms(x):
    return float(np.sqrt(np.mean(np.square(x)))) if len(x) else None


def _index_at(t, t_c):
    i = int(np.searchsorted(t, t_c - 1e-9))
    return min(i, len(t) - 1)


def stationary_metrics(s: NavSeries, checkpoints_s=(10, 30, 60, 120, 300)):
    """Errors against the stationary truth (p = 0, v = 0, constant attitude) at checkpoints and over the run."""
    p, v = s.p, s.v
    horiz = np.hypot(p[:, 0], p[:, 1])
    dist = np.linalg.norm(p, axis=1)
    speed = np.linalg.norm(v, axis=1)
    roll_c, pitch_c = angle_change_deg(s.euler[:, 0]), angle_change_deg(s.euler[:, 1])
    yaw_c = (s.yaw_u - s.yaw_u[0]) * DEG
    orient = orientation_change_deg(s.q)
    T = float(s.t[-1])
    cps = [c for c in checkpoints_s if c < T] + [T]
    rows = []
    for c in cps:
        i = _index_at(s.t, c)
        r = {"t_s": float(s.t[i]), "x_m": float(p[i, 0]), "y_m": float(p[i, 1]), "z_m": float(p[i, 2]),
             "horizontal_m": float(horiz[i]), "vertical_m": float(abs(p[i, 2])), "position_3d_m": float(dist[i]),
             "vx_m_s": float(v[i, 0]), "vy_m_s": float(v[i, 1]), "vz_m_s": float(v[i, 2]),
             "speed_m_s": float(speed[i]), "roll_change_deg": float(roll_c[i]), "pitch_change_deg": float(pitch_c[i]),
             "yaw_relative_deg": float(yaw_c[i]), "orientation_change_deg": float(orient[i])}
        if s.has_sigma:
            sg = s.sigma[i]
            sh = math.hypot(sg[0], sg[1])
            r.update({"sigma_x_m": sg[0], "sigma_y_m": sg[1], "sigma_z_m": sg[2], "sigma_horizontal_m": sh,
                      "sigma_vx_m_s": sg[3], "sigma_vy_m_s": sg[4], "sigma_vz_m_s": sg[5],
                      "sigma_roll_deg": sg[6], "sigma_pitch_deg": sg[7], "sigma_yaw_deg": sg[8],
                      "horizontal_error_over_sigma": float(horiz[i] / sh) if sh > 0 else None,
                      "vertical_error_over_sigma": float(abs(p[i, 2]) / sg[2]) if sg[2] > 0 else None})
        rows.append(r)
    an = s.a_nav
    first10 = s.t <= 10.0
    whole = {
        "duration_s": T, "epochs": s.n,
        "final_position_m": p[-1].tolist(), "final_drift_3d_m": float(dist[-1]),
        "final_horizontal_drift_m": float(horiz[-1]), "final_vertical_drift_m": float(abs(p[-1, 2])),
        "position_rmse_3d_m": _rms(dist), "position_rmse_horizontal_m": _rms(horiz),
        "position_rmse_vertical_m": _rms(p[:, 2]), "position_max_3d_m": float(dist.max()),
        "final_velocity_m_s": v[-1].tolist(), "final_speed_m_s": float(speed[-1]), "velocity_rmse_m_s": _rms(speed),
        "velocity_max_m_s": float(speed.max()),
        "roll_change_final_deg": float(roll_c[-1]), "pitch_change_final_deg": float(pitch_c[-1]),
        "roll_change_max_abs_deg": float(np.abs(roll_c).max()), "pitch_change_max_abs_deg": float(np.abs(pitch_c).max()),
        "yaw_relative_final_deg": float(yaw_c[-1]), "yaw_relative_max_abs_deg": float(np.abs(yaw_c).max()),
        "orientation_change_final_deg": float(orient[-1]), "orientation_change_max_deg": float(orient.max()),
        "gravity_compensation_residual": {
            "definition": "a_nav = R f_body + g_N; zero for a perfectly calibrated, perfectly levelled stationary IMU",
            "first_epoch_m_s2": an[0].tolist(), "first_epoch_norm_m_s2": float(np.linalg.norm(an[0])),
            "mean_first_10s_m_s2": an[first10].mean(axis=0).tolist(),
            "mean_m_s2": an.mean(axis=0).tolist(), "std_m_s2": an.std(axis=0).tolist(),
            "rms_m_s2": np.sqrt(np.mean(an ** 2, axis=0)).tolist(),
            "final_m_s2": an[-1].tolist(),
            "specific_force_norm_mean_minus_g_m_s2": float(np.linalg.norm(s.accel, axis=1).mean() - G)},
        "checkpoints": rows,
    }
    if s.has_sigma:
        sg = s.sigma[-1]
        whole["final_sigma"] = {"position_m": sg[0:3].tolist(), "velocity_m_s": sg[3:6].tolist(),
                                "attitude_deg": sg[6:9].tolist(), "gyro_bias_deg_s": sg[9:12].tolist(),
                                "accel_bias_m_s2": sg[12:15].tolist()}
    return whole


def gravity_leakage_position(theta_rad, t_s, g=G):
    """Horizontal position error of a constant tilt error theta over t: g theta t^2 / 2 (m)."""
    return 0.5 * g * theta_rad * t_s ** 2


def gyro_bias_leakage_position(bias_rad_s, t_s, g=G):
    """Horizontal position error of a constant horizontal gyro bias over t (small angle): g b t^3 / 6 (m)."""
    return g * bias_rad_s * t_s ** 3 / 6.0
