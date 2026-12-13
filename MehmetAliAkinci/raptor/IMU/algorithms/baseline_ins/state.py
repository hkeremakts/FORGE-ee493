"""Navigation state, status values, integrity flags and the per-sample output record (standard library only).

State convention: position p and velocity v of the BODY origin in the local navigation frame N (z up, metres and
m/s), attitude q_nav_body (Hamilton, scalar first, active: v_N = R(q) v_B). The residual bias corrections
bg_ins / ba_ins are corrections ON TOP of the calibrator output; they are zero and constant in the unconstrained
baseline (no measurement can change them) and exist so that later stages (ZARU, ZUPT, filters) can estimate
residual biases without subtracting the calibrator's nominal biases a second time.
"""
import math

from algorithms.baseline_ins import quaternion as quat


class NavStatus:
    INITIALIZING = "initializing"     # stationary startup window still collecting; no navigation output
    INIT_FAILED = "init_failed"       # startup window rejected (motion or bad data); no navigation
    OK = "ok"                         # navigating; every step had one nominal sample period and valid data
    DEGRADED = "degraded"             # navigating; at least one step bridged missing/rejected samples (latched)
    INVALID = "invalid"               # stopped: unbridgeable gap or gyro saturation (latched until a restart)


NAVIGATING = (NavStatus.OK, NavStatus.DEGRADED)


class Step:
    """What the navigator did with one input sample after the start of navigation."""
    INITIAL = "initial"               # first navigation epoch: initial state, no propagation
    PROPAGATED = "propagated"         # one nominal sample period integrated
    PROPAGATED_GAP = "propagated_gap"  # integrated across missing or rejected samples (dt > one period)
    SKIPPED = "skipped"               # sample not usable (invalid, saturated accel, ...): state unchanged
    REJECTED_GAP = "rejected_gap"     # step longer than max_integration_gap_s: NOT integrated, navigation stops
    HALTED = "halted"                 # navigation already INVALID: sample ignored


INTEGRATED_STEPS = (Step.INITIAL, Step.PROPAGATED, Step.PROPAGATED_GAP)


class InsFlag:
    """Bit mask of INS integrity events of one sample (column ins_flags). Calibration flags are separate."""
    GAP_BRIDGED = 1 << 0          # this step spans more than one nominal period
    SAMPLE_SKIPPED = 1 << 1       # this sample was not used
    ACCEL_SATURATED = 1 << 2
    GYRO_SATURATED = 1 << 3
    NON_FINITE = 1 << 4
    TIMESTAMP_INVALID = 1 << 5    # duplicate, backwards, irregular or missing sensor timestamp
    GAP_TOO_LARGE = 1 << 6        # step longer than max_integration_gap_s (not integrated)
    NOT_READY = 1 << 7            # calibration not ready although navigation had started
    DT_MISMATCH = 1 << 8          # calibrator dt_s differs from the INS's own timestamp difference (diagnostic)

    NAMES = {GAP_BRIDGED: "gap_bridged", SAMPLE_SKIPPED: "sample_skipped", ACCEL_SATURATED: "accel_saturated",
             GYRO_SATURATED: "gyro_saturated", NON_FINITE: "non_finite", TIMESTAMP_INVALID: "timestamp_invalid",
             GAP_TOO_LARGE: "gap_too_large", NOT_READY: "not_ready", DT_MISMATCH: "dt_mismatch"}

    @classmethod
    def describe(cls, mask):
        return [name for bit, name in cls.NAMES.items() if mask & bit]


class NavState:
    """Mutable navigation state (slots for speed on the Raspberry Pi)."""
    __slots__ = ("t_ns", "p", "v", "q", "bg_ins", "ba_ins")

    def __init__(self, t_ns, p, v, q, bg_ins=(0.0, 0.0, 0.0), ba_ins=(0.0, 0.0, 0.0)):
        self.t_ns = t_ns
        self.p = tuple(p)
        self.v = tuple(v)
        self.q = tuple(q)
        self.bg_ins = tuple(bg_ins)
        self.ba_ins = tuple(ba_ins)

    def copy(self):
        return NavState(self.t_ns, self.p, self.v, self.q, self.bg_ins, self.ba_ins)

    def euler(self):
        return quat.to_euler(self.q)

    def as_dict(self):
        r, p, y = self.euler()
        return {"t_ns": self.t_ns, "position_m": list(self.p), "velocity_m_s": list(self.v),
                "quaternion_wxyz": list(self.q),
                "roll_pitch_yaw_deg": [math.degrees(r), math.degrees(p), math.degrees(y)],
                "residual_gyro_bias_rad_s": list(self.bg_ins), "residual_accel_bias_m_s2": list(self.ba_ins)}


class NavOutput:
    """Navigation result for one input sample (after the start of navigation)."""
    __slots__ = ("sample_id", "t_sensor_ns", "t_host_ns", "elapsed_s", "dt_s", "step", "status", "segment",
                 "p", "v", "q", "euler", "yaw_unwrapped", "gyro", "accel", "f_nav", "a_nav", "calib_flags",
                 "ins_flags", "calibration_status", "sigma")

    def __init__(self, **kw):
        for name in self.__slots__:
            setattr(self, name, kw.get(name))

    @property
    def integrated(self):
        return self.step in INTEGRATED_STEPS

    def as_row(self, decimals=9):
        """Values in OUTPUT_HEADER order as strings."""
        def f(x, d=decimals):
            return "" if x is None else (f"{x:.{d}f}" if math.isfinite(x) else "nan")
        r, p, y = self.euler
        sig = self.sigma
        row = [str(self.sample_id), str(self.t_sensor_ns), "" if self.t_host_ns is None else str(self.t_host_ns),
               f(self.elapsed_s, 6), f(self.dt_s, 6), self.step, self.status, str(self.segment),
               *(f(x) for x in self.p), *(f(x) for x in self.v), *(f(x, 12) for x in self.q),
               f(math.degrees(r), 7), f(math.degrees(p), 7), f(math.degrees(y), 7),
               f(math.degrees(self.yaw_unwrapped), 7),
               *(f(x) for x in self.gyro), *(f(x, 7) for x in self.accel),
               *(f(x, 7) for x in self.f_nav), *(f(x, 7) for x in self.a_nav),
               str(self.calib_flags), str(self.ins_flags), self.calibration_status]
        row += [f(x, 9) for x in sig] if sig is not None else [""] * len(SIGMA_COLUMNS)
        return row


SIGMA_COLUMNS = ("sigma_px_m", "sigma_py_m", "sigma_pz_m", "sigma_vx_m_s", "sigma_vy_m_s", "sigma_vz_m_s",
                 "sigma_att_x_deg", "sigma_att_y_deg", "sigma_att_z_deg",
                 "sigma_bgx_deg_s", "sigma_bgy_deg_s", "sigma_bgz_deg_s",
                 "sigma_bax_m_s2", "sigma_bay_m_s2", "sigma_baz_m_s2")

OUTPUT_HEADER = ("sample_id", "t_sensor_ns", "t_host_ns", "elapsed_s", "dt_s", "step", "nav_status", "segment",
                 "px_m", "py_m", "pz_m", "vx_m_s", "vy_m_s", "vz_m_s", "qw", "qx", "qy", "qz",
                 "roll_deg", "pitch_deg", "yaw_deg", "yaw_unwrapped_deg",
                 "wx_rad_s", "wy_rad_s", "wz_rad_s", "fx_m_s2", "fy_m_s2", "fz_m_s2",
                 "fnx_m_s2", "fny_m_s2", "fnz_m_s2", "anx_m_s2", "any_m_s2", "anz_m_s2",
                 "calib_quality_flags", "ins_flags", "calibration_status") + SIGMA_COLUMNS

OUTPUT_COLUMNS_DOC = {
    "elapsed_s": "sensor time since the first navigation epoch (nominal time base)",
    "dt_s": "integration interval of this step (empty for the first epoch and for unused samples)",
    "step": "initial | propagated | propagated_gap | skipped | rejected_gap | halted",
    "nav_status": "ok | degraded | invalid (latched)",
    "segment": "navigation segment; a new segment starts with a new stationary initialization and a new origin",
    "p/v": "position (m) and velocity (m/s) in the navigation frame N (x, y horizontal, z up)",
    "q": "q_nav_body, Hamilton, scalar first, active (v_N = R(q) v_B)",
    "roll/pitch/yaw": "ZYX Euler angles of R(q), degrees; yaw wrapped to (-180, 180], yaw_unwrapped continuous",
    "w, f": "calibrated body angular rate (rad/s) and specific force (m/s^2) actually used, after the residual "
            "INS bias corrections (zero in this baseline)",
    "fn": "specific force in N, R(q) f",
    "an": "gravity-compensated acceleration in N, R(q) f + (0, 0, -g)",
    "calib_quality_flags": "calibration.SampleQuality.flags(): bits 0-2 accel sat, 3-5 gyro sat, 6 non-finite",
    "ins_flags": "InsFlag bit mask, see state.py",
    "sigma_*": "1-sigma of the propagated 15-state error covariance (empty when covariance is disabled); "
               "attitude about the nav axes, biases in the body frame",
}
