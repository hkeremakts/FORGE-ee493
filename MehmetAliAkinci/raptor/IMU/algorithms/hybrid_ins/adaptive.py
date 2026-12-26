"""Adaptive constraint scheduling on the S3/S6 error-state INS (experimental profiles Adaptive Board / Adaptive Robot).

Same filter, same 15-state error covariance, same S1 propagation and S2/S3 measurement models as S3. This module
only decides HOW MUCH each pseudo-measurement is trusted and WHICH error states it may correct, from causal IMU
evidence. It never uses UWB, truth, the route, the recording name or the elapsed time of a test.

Root cause it addresses (offline replays sdd_r1_20261215_033822 and cp_r1_20261215_031033, record
maa-2026-12-15-overnight-imu): a lateral NHC violation (a sideways slide of the test board; the IMU point moving
sideways while the platform turns about an axis that is not under the IMU) is absorbed by the accelerometer-bias and
tilt states through the velocity cross-covariance. After the motion the corrupted bias/tilt leaks gravity into
horizontal velocity at rest; the 0.2 m/s S3 speed guard then blocks ZUPT for up to 10 s while position runs away.

Components (each switchable for ablation, AdaptiveConfig):

1. Lateral kinematic residual. With the body-frame velocity v_B = C^T v_N, the INS integrates
       d(v_B,y)/dt = a_B,y - (w x v_B)_y,      a_B = f - b_a - C^T g_N  (gravity-compensated, body frame).
   If the lateral NHC holds, this rate is zero; e_lat = a_B,y - (w_z v_B,x - w_x v_B,z) is the lateral force that
   the constraint cannot explain (a turn's centripetal term w_z v_x is removed). Its epoch mean and its 1 s sum
   (the lateral velocity the INS would build without the NHC) are the slide evidence. An unknown IMU-to-axle lever
   arm l makes w x l a real lateral velocity at the IMU; it is admitted as slack l_max (|dw_z/dt| + w_z^2) in the
   force test and as velocity noise (l_max w_z)^2 in the NHC covariance.
2. Lateral NHC state machine ENGAGED <-> RELEASED with hysteresis: release on evidence; re-engage at a detected rest
   or after a quiet dwell with small lateral body velocity (a constant-velocity sideways slide keeps it released).
   On release, the lateral velocity removed by the last second of accepted lateral NHC updates is restored with a
   Kalman update on the body lateral velocity (tilt and bias as consider states).
3. Lateral NHC protection (board): the lateral NHC may correct velocity, position and heading but not tilt or
   accelerometer bias (Schmidt consider states). Tilt and bias are then corrected at rest (ZUPT, ZARU) and by the
   vertical NHC, where the platform model is not in question.
4. Rest-anchored free inertial check (ISS): at every confident rest a gyro-only strapdown is anchored on the
   measured rest specific force (so tilt and bias errors of the filter cancel at the anchor) and integrated without
   any pseudo-measurement. At a later detector rest its horizontal speed is an independent IMU-only estimate:
   - filter speed above the S3 guard but ISS speed small -> the filter velocity was produced by its own
     corrections, release the guard (ZUPT with the normal gate and recovery);
   - ISS speed above the guard -> a constant-velocity cruise is plausible, keep the ZUPT blocked (false-ZUPT
     protection). The S3 fallback release after speed_guard_max_s of rest remains.
   The ISS is valid only for iss_max_s after its anchor (its error grows with gyro bias and time).
5. Rest handling: ZUPT/ZARU never correct heading (vertical rotation is a consider state at rest; heading is not
   observable at rest); after hold_after_s of converged rest, ZUPT may no longer move position (position consider
   state) because a resting platform cannot move and the repeated small residuals then come from unmodelled bias.
   Soft ZUPT: R_zupt is divided by the multi-window stationary confidence (bounded).
6. Multi-window GLRT (SHOE form, Skog et al. 2010) over 0.25 s and 1 s gives the stationary confidence that is
   reported and used for the soft ZUPT. ZUPT itself still requires the validated S2 detector.

Bounded memory: fixed-length deques only. Per-sample work is O(1).
"""
import math
from collections import deque
from dataclasses import dataclass, replace, asdict

import numpy as np

from algorithms.baseline_ins import quaternion as quat
from algorithms.baseline_ins.covariance import BA_, P_, TH_, V_
from algorithms.nhc_ins.measurement import LATERAL, VERTICAL, jacobian
from algorithms.zupt_zaru_ins.eskf import Measurement, UpdateResult, zaru_measurement, zupt_measurement

from algorithms.hybrid_ins.navigator import HybridNavigator, HybridNavigationPipeline

ADAPTIVE_VERSION = "0.1.0"

MOTION_STATES = ("rest", "moving", "turning", "lateral", "disturbed", "recovery")
RECOVERY_STATES = ("none", "guard_hold", "released_iss", "released_timeout", "cruise_hold", "released_s3")


@dataclass(frozen=True)
class AdaptiveConfig:
    profile: str = "board"
    # --- lateral NHC ---------------------------------------------------------------------------------------------
    lateral_mode: str = "combined"        # fixed | off | nis | force | combined
    vertical_mode: str = "fixed"          # fixed | off | adaptive (DISTURBED -> vertical NHC skipped)
    protect_lateral_states: bool = True   # lateral NHC never corrects tilt (x, y) or accelerometer bias
    restore_on_release: bool = True
    lat_force_on_m_s2: float = 0.08       # |epoch mean e_lat| above floor + slack -> violation
    lat_sum_on_m_s: float = 0.05          # |1 s sum of e_lat dt| -> violation
    lat_nis_on: float = 6.0               # mean lateral NIS of the last 3 epochs (nis / combined)
    lat_quiet_s: float = 1.0              # dwell without evidence before re-engaging away from rest
    lat_release_speed_m_s: float = 0.03   # |v_B,y| must be below this to re-engage away from rest
    lat_min_off_s: float = 0.5
    lever_max_m: float = 0.15             # unknown IMU-to-constraint-point distance admitted as slack
    turn_guard_deg_s: float = 15.0        # |w_z| above this (and turn_guard_s after) needs strong evidence: gyro
    turn_guard_s: float = 1.0             # cross-coupling and bias revealed by rotation leak gravity sideways
    lat_force_strong_m_s2: float = 0.35   # evidence threshold inside the turn guard (hand slides: 0.3-9 m/s^2)
    leak_tau_s: float = 4.0               # slow baseline of e_lat while engaged (persistent leak, not a slide); 0 off
    turn_slack: bool = True               # (l_max w_z)^2 added to the lateral NHC covariance
    # --- stationary / ZUPT ---------------------------------------------------------------------------------------
    iss_release: bool = True
    cruise_guard: bool = True
    iss_max_s: float = 15.0
    iss_release_speed_m_s: float = 0.08   # ISS horizontal speed below max(this, 3 sigma_iss) -> rest consistent
    iss_model_frac: float = 0.3           # model-error margin: fraction of the rotation/tilt compensation
    s3_recovery_fallback: bool = True     # ISS undecided -> Erken ZUPT disturbance / turn-stop release (inherited)
    iss_max_force_dev_m_s2: float = 3.0   # | |f| - g | above this (jolt, drop) or any saturated sample invalidates
                                          # the ISS: its linear error model no longer bounds the speed error
    release_quiet_s: float = 0.3          # detector rest needed before an ISS release
    rest_yaw_consider: bool = True
    recovery_bias_consider: bool = False  # recovery ZUPTs (after a guard release) do not teach accelerometer bias
    rest_position_hold: bool = False     # tested, refuted (synthetic static 0.026 vs 0.004 m): off
    hold_after_s: float = 1.0
    soft_zupt: bool = False              # tested, worse on short repeated moves (Z29): off
    soft_zupt_max_scale: float = 25.0
    glrt_short_s: float = 0.25
    glrt_long_s: float = 1.0
    glrt_mid: float = 12.0                # GLRT value of 50 % confidence (rest ~6 for white noise, 3+3 dof)
    glrt_width: float = 3.0
    disturbed_force_m_s2: float = 1.5     # | |f| - g | above this marks a bump / lift / drop (diagnostic, vertical)

    def with_changes(self, **kw):
        return replace(self, **kw)

    def as_dict(self):
        return asdict(self)


BOARD = AdaptiveConfig(profile="board")
# Robot: the differential-drive model holds in normal driving, so the lateral NHC keeps full authority (tilt and
# bias may be corrected while engaged); motor vibration is averaged by the epoch mean, so the force threshold is
# higher; the vertical NHC is fixed; slip releases the lateral constraint exactly as on the board.
ROBOT = AdaptiveConfig(profile="robot", protect_lateral_states=False, lat_force_on_m_s2=0.15, lat_sum_on_m_s=0.08,
                       lat_nis_on=9.0, lat_quiet_s=0.5, lat_release_speed_m_s=0.05, lat_min_off_s=0.3,
                       vertical_mode="fixed")
PROFILES = {"board": BOARD, "robot": ROBOT}


class _Window:
    """Running sums of |f|^2, f and |w|^2 over the last n samples (O(1) per sample, periodic exact recompute)."""
    __slots__ = ("n", "buf", "sf", "sff", "sww", "k")

    def __init__(self, n):
        self.n = max(2, int(n))
        self.buf = deque()
        self.sf = [0.0, 0.0, 0.0]
        self.sff = self.sww = 0.0
        self.k = 0

    def clear(self):
        self.buf.clear()
        self.sf = [0.0, 0.0, 0.0]
        self.sff = self.sww = 0.0

    def push(self, f, ww):
        ff = f[0] * f[0] + f[1] * f[1] + f[2] * f[2]
        self.buf.append((f, ff, ww))
        self.sf[0] += f[0]
        self.sf[1] += f[1]
        self.sf[2] += f[2]
        self.sff += ff
        self.sww += ww
        if len(self.buf) > self.n:
            of, off, oww = self.buf.popleft()
            self.sf[0] -= of[0]
            self.sf[1] -= of[1]
            self.sf[2] -= of[2]
            self.sff -= off
            self.sww -= oww
        self.k += 1
        if self.k >= 4096:            # bound floating-point drift of the running sums
            self.k = 0
            self.sf = [sum(b[0][i] for b in self.buf) for i in range(3)]
            self.sff = sum(b[1] for b in self.buf)
            self.sww = sum(b[2] for b in self.buf)

    @property
    def full(self):
        return len(self.buf) >= self.n

    def glrt(self, g, var_a, var_w):
        """SHOE statistic: mean over the window of |f - g f_bar/|f_bar||^2 / var_a + |w|^2 / var_w."""
        n = len(self.buf)
        if n == 0:
            return math.inf
        nf = math.sqrt(self.sf[0] ** 2 + self.sf[1] ** 2 + self.sf[2] ** 2)
        acc = max(self.sff - 2.0 * g * nf + n * g * g, 0.0)
        return (acc / var_a + self.sww / var_w) / n

    def mean_f(self):
        n = len(self.buf)
        return (self.sf[0] / n, self.sf[1] / n, self.sf[2] / n)


class RestAnchoredStrapdown:
    """Free horizontal velocity since the last confident rest (gyro attitude, no pseudo-measurements)."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.valid = False
        self.C0 = None
        self.q_rel = (1.0, 0.0, 0.0, 0.0)
        self.f_rest = None
        self.ba0 = None
        self.u = [0.0, 0.0, 0.0]
        self.t_anchor = None
        self.t_last = None
        self._clear_track()

    def _clear_track(self):
        self.psi = 0.0                  # cumulative rotation angle since the anchor (rad)
        self.S = 0.0                    # integral of psi dt (rad s)
        self.q_sum = [0.0, 0.0]         # nav-frame horizontal ISS acceleration summed over the current quiet stretch
        self.q_n = 0
        self.d_n = (0.0, 0.0)

    def anchor(self, t_ns, C, f_rest_body, ba):
        self.valid = True
        self.C0 = C
        self.q_rel = (1.0, 0.0, 0.0, 0.0)
        self.f_rest = f_rest_body
        self.ba0 = ba
        self.u = [0.0, 0.0, 0.0]
        self.t_anchor = self.t_last = t_ns
        self._clear_track()

    def step(self, t_ns, w, f_raw, max_s, quiet=False):
        if not self.valid:
            return
        dt = (t_ns - self.t_last) * 1e-9
        self.t_last = t_ns
        if dt <= 0.0 or dt > 0.1 or (t_ns - self.t_anchor) * 1e-9 > max_s:
            self.valid = False
            return
        self.q_rel = quat.normalize(quat.multiply(self.q_rel, quat.exp_rotation_vector((w[0] * dt, w[1] * dt,
                                                                                        w[2] * dt))))
        fb = (f_raw[0] - self.ba0[0], f_raw[1] - self.ba0[1], f_raw[2] - self.ba0[2])
        r = quat.rotate(self.q_rel, fb)
        d = (r[0] - (self.f_rest[0] - self.ba0[0]), r[1] - (self.f_rest[1] - self.ba0[1]),
             r[2] - (self.f_rest[2] - self.ba0[2]))
        C0 = self.C0
        dn = [C0[i][0] * d[0] + C0[i][1] * d[1] + C0[i][2] * d[2] for i in range(3)]
        for i in range(3):
            self.u[i] += dn[i] * dt
        self.psi += math.sqrt(w[0] * w[0] + w[1] * w[1] + w[2] * w[2]) * dt
        self.S += self.psi * dt
        if quiet:
            # True acceleration is zero both at rest and in a constant-velocity cruise, so the mean ISS
            # acceleration of a quiet stretch is its own error (bias revealed by rotation, tilt) in either case.
            self.q_sum[0] += dn[0]
            self.q_sum[1] += dn[1]
            self.q_n += 1
        else:
            self.q_sum = [0.0, 0.0]
            self.q_n = 0

    def age_s(self, t_ns):
        return math.inf if self.t_anchor is None else (t_ns - self.t_anchor) * 1e-9

    @property
    def speed_h(self):
        return math.hypot(self.u[0], self.u[1])

    PSI_MIN = math.radians(10.0)

    def corrected(self, t_ns, min_quiet):
        """(corrected horizontal speed, correction magnitude) or None without enough quiet samples.

        Error model: the residual acceleration eps (quiet-window mean) appeared with rotation (bias revealed by a
        heading change, gyro cross-coupling tilt), so its velocity error is eps * S / psi with S = int psi dt
        (= eps * time since the mid-rotation for one turn). Without rotation a gyro-bias tilt ramp is assumed
        (eps * T / 2). Both are approximations; the caller adds a model-error margin proportional to the correction.
        """
        if not self.valid or self.q_n < min_quiet:
            return None
        ex, ey = self.q_sum[0] / self.q_n, self.q_sum[1] / self.q_n
        T = self.age_s(t_ns)
        k = self.S / self.psi if self.psi >= self.PSI_MIN else 0.5 * T
        cx, cy = ex * k, ey * k
        return math.hypot(self.u[0] - cx, self.u[1] - cy), math.hypot(cx, cy)


class AdaptiveNavigator(HybridNavigator):
    """S3 core with adaptive lateral NHC, ISS-based stop recovery and rest-observability-aware updates."""

    def __init__(self, *args, adaptive: AdaptiveConfig, **kw):
        self.acfg = adaptive
        super().__init__(*args, **kw)
        dt = self.period_ns / 1e9
        Sa = np.diag(self.covariance.Sa) if self.covariance is not None and hasattr(self.covariance, "Sa") else None
        Sg = np.diag(self.covariance.Sg) if self.covariance is not None else None
        # per-sample white-noise variances (PSD / dt), floored at the measured quiet-table level (dataset audit:
        # 0.010-0.015 m/s^2 and 0.11 deg/s per axis at rest)
        self._var_a = max(float(np.mean(Sa)) / dt if Sa is not None else 0.0, 0.012 ** 2)
        self._var_w = max(float(np.mean(Sg)) / dt if Sg is not None else 0.0, math.radians(0.11) ** 2)

    # --- segment state --------------------------------------------------------------------------------------------

    def _reset_segment(self):
        super()._reset_segment()
        a = self.acfg
        n_short = int(round(a.glrt_short_s * 1e9 / self.period_ns))
        n_long = int(round(a.glrt_long_s * 1e9 / self.period_ns))
        self.win_s, self.win_l = _Window(n_short), _Window(n_long)
        self.iss = RestAnchoredStrapdown()
        self.lat_engaged = True
        self.lat_changed_ns = None
        self.lat_quiet_since = None
        self.lat_epoch = [0.0, 0.0, 0]              # sum e_lat, sum e_vert, samples in the current NHC epoch
        self.lat_sums = deque(maxlen=10)            # per-epoch e_lat dt sums (1 s)
        self.lat_corr = deque(maxlen=10)            # lateral body-velocity increments of accepted lateral NHC
        self.lat_nis = deque(maxlen=3)
        self.lat_ev = 0.0
        self.leak_base = 0.0                        # slow lateral-force baseline while engaged (m/s^2)
        self.turn_guard_until = None
        self.disturbed_until = None
        self.alpha_prev = None
        self.w_prev_z = None
        self.p_stat = 0.0
        self.recovery = "none"
        self.motion = "rest"
        self.rest_converged_since = None
        self.rest_accepted = 0
        self._last_zupt_ok = False
        self._last_zaru_ok = False
        self.aid_counts.update(lateral_released=0, lateral_engaged=0, lateral_restored=0, lateral_skipped=0,
                               zupt_released_iss=0, zupt_released_timeout=0, zupt_cruise_hold=0, iss_invalidated=0, zupt_released_s3=0,
                               zupt_position_held=0, vertical_skipped=0)

    # --- consider-state updates (Schmidt: gain rows of consider states zeroed; Joseph form keeps P valid) ---------

    def _update(self, meas, t_ns, gate, consider=()):
        upd = self.updater
        if not consider:
            return upd.update(meas, t_ns, gate)
        keep = upd.mask
        mask = keep.copy()
        for idx in consider:
            mask[idx] = False
        upd.mask = mask
        try:
            return upd.update(meas, t_ns, gate)
        finally:
            upd.mask = keep

    # --- per-sample evidence --------------------------------------------------------------------------------------

    def _evidence(self, sample, det):
        a = self.acfg
        s = self.state
        t_ns = sample.t_sensor_ns
        bg, ba = s.bg_ins, s.ba_ins
        gy, ac = sample.gyro_rad_s, sample.accel_m_s2
        w = (gy[0] - bg[0], gy[1] - bg[1], gy[2] - bg[2])
        f = (ac[0] - ba[0], ac[1] - ba[1], ac[2] - ba[2])
        gap = bool(getattr(sample.quality, "missing_before", False))
        if gap:
            self.win_s.clear()
            self.win_l.clear()
            self.iss.reset()
        ww = w[0] * w[0] + w[1] * w[1] + w[2] * w[2]
        # calibrated force (not bias-corrected): the detector's norm reference g_ref is |mean f| of the same stream
        self.win_s.push(ac, ww)
        self.win_l.push(ac, ww)
        g = self.detector.g_ref if getattr(self.detector, "g_ref", None) else self.config.gravity_m_s2
        if self.win_s.full and self.win_l.full:
            T = max(self.win_s.glrt(g, self._var_a, self._var_w), self.win_l.glrt(g, self._var_a, self._var_w))
            x = (T - a.glrt_mid) / a.glrt_width
            self.p_stat = 1.0 / (1.0 + math.exp(min(60.0, max(-60.0, x))))
        else:
            self.p_stat = 0.0
        C = quat.to_matrix(s.q)
        gn = self.config.gravity_m_s2
        aB = (f[0] - gn * C[2][0], f[1] - gn * C[2][1], f[2] - gn * C[2][2])
        v = s.v
        vB = tuple(C[0][i] * v[0] + C[1][i] * v[1] + C[2][i] * v[2] for i in range(3))
        e_lat = aB[1] - (w[2] * vB[0] - w[0] * vB[2])
        e_vert = aB[2] - (w[0] * vB[1] - w[1] * vB[0])
        ep = self.lat_epoch
        ep[0] += e_lat
        ep[1] += e_vert
        ep[2] += 1
        dt = self.period_ns / 1e9
        if self.w_prev_z is not None and not gap:
            self.alpha_prev = (w[2] - self.w_prev_z) / dt
        self.w_prev_z = w[2]
        if abs(math.sqrt(ac[0] ** 2 + ac[1] ** 2 + ac[2] ** 2) - g) > a.disturbed_force_m_s2:
            self.disturbed_until = t_ns + 500_000_000
        # rest-anchored free strapdown
        settled = det.stationary and self.p_stat > 0.5 and math.hypot(v[0], v[1]) < 0.04 and self.win_l.full
        q = getattr(sample, "quality", None)
        if (q is not None and q.saturated) or abs(math.sqrt(ac[0] ** 2 + ac[1] ** 2 + ac[2] ** 2) - g) \
                > a.iss_max_force_dev_m_s2:
            self.iss.reset()
            self.aid_counts["iss_invalidated"] += 1
        if settled:
            self.iss.anchor(t_ns, C, self.win_l.mean_f(), tuple(ba))   # raw rest force; step() removes ba0
        else:
            self.iss.step(t_ns, w, ac, a.iss_max_s, quiet=det.stationary)
        return w, f, C, vB

    # --- aiding ---------------------------------------------------------------------------------------------------

    def _aid(self, sample):
        det = self.detector.update(sample)
        self._det = det
        w, f, C, vB = self._evidence(sample, det)
        a = self.aided
        t_ns = sample.t_sensor_ns
        # Erken ZUPT evidence (S3_stop_recovery, inherited unchanged): disturbance / turn-stop release and the one-time
        # stop gravity update. Used when the ISS cannot decide (e.g. invalidated by a jolt).
        injected = self.stop_recovery is not None and self.acfg.s3_recovery_fallback and self._stop_gravity(sample, det)
        self._last_zupt_ok = self._last_zaru_ok = False
        if det.stationary:
            if a.zupt_enabled:
                self._zupt_count += 1
                if self._zupt_count >= self._zupt_every:
                    self._zupt_count = 0
                    injected |= self._zupt(t_ns)
        else:
            self._zupt_count = self._zupt_every - 1
            self._zupt_gated_run = 0
            self._zupt_accepted_in_interval = False
            self._released_interval = False
            self.rest_converged_since = None
            self.rest_accepted = 0
            if self.recovery != "none":
                self.recovery = "none"
        if a.zaru_enabled:
            if det.stationary:
                gy = sample.gyro_rad_s
                self._zaru_sum[0] += gy[0]
                self._zaru_sum[1] += gy[1]
                self._zaru_sum[2] += gy[2]
                self._zaru_k += 1
                if self._zaru_k >= self._zaru_n:
                    injected |= self._zaru_adaptive(t_ns)
            else:
                self._zaru_sum = [0.0, 0.0, 0.0]
                self._zaru_k = 0
        if self.nhc_enabled:
            injected |= self._nhc_adaptive(sample, det, w, f)
        self._classify(det, w, t_ns)
        return injected

    def _classify(self, det, w, t_ns):
        if det.stationary:
            self.motion = "recovery" if self.recovery in ("released_iss", "released_timeout", "released_s3") else "rest"
        elif self.disturbed_until is not None and t_ns < self.disturbed_until:
            self.motion = "disturbed"
        elif not self.lat_engaged:
            self.motion = "lateral"
        elif abs(w[2]) > math.radians(15.0):
            self.motion = "turning"
        else:
            self.motion = "moving"

    # --- ZUPT with ISS-based release and cruise protection -----------------------------------------------------------

    def _zupt(self, t_ns):
        acfg = self.acfg
        v = self.state.v
        speed = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
        guard = self.zupt_speed_guard
        gmax = self.zupt_speed_guard_max_s
        rest_s = getattr(self.detector, "rest_duration_s", None)
        if rest_s is None:
            rest_s = self._det.stationary_duration_s or 0.0
        timed_out = gmax is not None and rest_s >= gmax
        iss_age = self.iss.age_s(t_ns)
        iss_ok = self.iss.valid and iss_age <= acfg.iss_max_s
        corr = None
        if iss_ok:
            corr = self.iss.corrected(t_ns, max(1, int(round(acfg.release_quiet_s * 1e9 / self.period_ns))))
        if corr is not None:
            # ISS error after compensation: anchor force mean (sigma_a / sqrt(N)), quiet-window mean, gyro-bias tilt
            # ramp (1e-4 rad/s residual) and a model error of iss_model_frac x the applied correction.
            n_q = max(1, self.iss.q_n)
            sig = math.sqrt((self._var_a / max(1, self.win_l.n) + self._var_a / n_q) * iss_age ** 2
                            + (0.5 * 9.81 * 1e-4 * iss_age ** 2) ** 2 + 0.01 ** 2)
            iss_thr = max(acfg.iss_release_speed_m_s, 3.0 * sig + acfg.iss_model_frac * corr[1])
            iss_speed = corr[0]
        if guard is not None and acfg.cruise_guard and corr is not None and iss_speed > max(guard, 2.0 * iss_thr) \
                and not timed_out:
            self.recovery = "cruise_hold"
            self.aid_counts["zupt_cruise_hold"] += 1
            return self._skip_zupt(t_ns, "cruise_iss", "zupt_speed_guard")
        if guard is not None and speed > guard:
            if acfg.iss_release and corr is not None and iss_speed < iss_thr and rest_s >= acfg.release_quiet_s:
                if self.recovery != "released_iss":
                    self.aid_counts["zupt_released_iss"] += 1
                self.recovery = "released_iss"
            elif timed_out:
                if self.recovery != "released_timeout":
                    self.aid_counts["zupt_released_timeout"] += 1
                self.recovery = "released_timeout"
            elif (corr is None and acfg.s3_recovery_fallback and self.stop_recovery is not None
                  and (self.stop_recovery.active or self.turn_stop.active)):
                if self.recovery != "released_s3":
                    self.aid_counts["zupt_released_s3"] += 1
                self.recovery = "released_s3"
            else:
                self.recovery = "guard_hold"
                return self._skip_zupt(t_ns, "speed_guard", "zupt_speed_guard")
        return self._zupt_update(t_ns, speed)

    def _zupt_update(self, t_ns, speed):
        acfg = self.acfg
        z = self.aided.zupt
        self.aid_counts["zupt_due"] += 1
        var = z.sigma_m_s ** 2 * z.inflation(self._zupt_interval_s)
        if acfg.soft_zupt:
            var *= min(acfg.soft_zupt_max_scale, 1.0 / max(self.p_stat, 1.0 / acfg.soft_zupt_max_scale))
        consider = []
        if acfg.rest_yaw_consider:
            consider.append(TH_.start + 2)
        held = (acfg.rest_position_hold and self.rest_converged_since is not None
                and (t_ns - self.rest_converged_since) * 1e-9 >= acfg.hold_after_s)
        if held:
            consider.extend(range(P_.start, P_.stop))
        if acfg.recovery_bias_consider and self.recovery in ("released_iss", "released_timeout"):
            consider.extend(range(BA_.start, BA_.stop))
            self.aid_counts["zupt_position_held"] += 1
        meas = zupt_measurement(self.state.v, np.eye(3) * var)
        res, dx = self._update(meas, t_ns, z.gate_chi2, consider)
        if res.reason == "gate":
            self._zupt_gated_run += 1
            if self._zupt_recover_n is not None and self._zupt_gated_run >= self._zupt_recover_n:
                self._record(res, "zupt")
                self.updater.inflate_velocity(res.residual)
                self.aid_counts["zupt_recoveries"] += 1
                self._zupt_gated_run = 0
                res, dx = self._update(meas, t_ns, z.gate_chi2, consider)
                res.reason = "recovered" if res.accepted else res.reason
        else:
            self._zupt_gated_run = 0
        self._record(res, "zupt")
        if dx is None:
            return False
        self._zupt_accepted_in_interval = True
        self._last_zupt_ok = True
        self._inject(dx)
        v = self.state.v
        if math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) < 0.02:
            self.rest_accepted += 1
            if self.rest_converged_since is None and self.rest_accepted >= 3:
                self.rest_converged_since = t_ns
        return True

    def _zaru_adaptive(self, t_ns):
        n = self._zaru_k
        mean = [x / n for x in self._zaru_sum]
        self._zaru_sum = [0.0, 0.0, 0.0]
        self._zaru_k = 0
        self.aid_counts["zaru_due"] += 1
        T = n * self.period_ns / 1e9
        R = self.covariance.Sg / T + np.eye(3) * self.aided.zaru.sigma_floor_rad_s ** 2
        meas = zaru_measurement(mean, self.state.bg_ins, R)
        consider = [TH_.start + 2] if self.acfg.rest_yaw_consider else []
        res, dx = self._update(meas, t_ns, self.aided.zaru.gate_chi2, consider)
        self._record(res, "zaru")
        if dx is None:
            return False
        self._last_zaru_ok = True
        self._inject(dx)
        return True

    # --- adaptive NHC ----------------------------------------------------------------------------------------------

    def _lateral_evidence(self, ev_force, ev_sum, t_ns, w_z):
        """Update the lateral state machine at an NHC epoch. Returns True while the lateral NHC is engaged."""
        a = self.acfg
        mode = a.lateral_mode
        if mode == "fixed":
            return True
        if mode == "off":
            return False
        evid = False
        if abs(w_z) > math.radians(a.turn_guard_deg_s):
            self.turn_guard_until = t_ns + int(a.turn_guard_s * 1e9)
        guarded = self.turn_guard_until is not None and t_ns < self.turn_guard_until
        base = self.leak_base
        n_sum = len(self.lat_sums)
        dte = self._nhc_interval_s
        if mode in ("force", "combined"):
            alpha = abs(self.alpha_prev or 0.0)
            slack = a.lever_max_m * (alpha + w_z * w_z)
            sig = math.sqrt(self._var_a / max(1, self._nhc_every))
            thr = a.lat_force_on_m_s2 + slack + 4.0 * sig
            thr_sum = a.lat_sum_on_m_s + a.lever_max_m * abs(w_z)
            if guarded:
                thr = max(thr, a.lat_force_strong_m_s2 + slack)
                thr_sum = max(thr_sum, a.lat_force_strong_m_s2 * dte * max(1, n_sum))
            if abs(ev_force - base) > thr:
                evid = True
            if abs(ev_sum - base * dte * n_sum) > thr_sum:
                evid = True
        if mode in ("nis", "combined") and not guarded and len(self.lat_nis) == self.lat_nis.maxlen:
            if sum(self.lat_nis) / len(self.lat_nis) > a.lat_nis_on:
                evid = True
        if self.lat_engaged and not evid and a.leak_tau_s > 0.0:
            # a persistent sideways force while the constraint holds is leakage (tilt, bias), not a slide
            self.leak_base = base + (ev_force - base) * min(1.0, dte / a.leak_tau_s)
        self.lat_ev = 1.0 if evid else 0.0
        if self.lat_engaged:
            if evid:
                self.lat_engaged = False
                self.lat_changed_ns = t_ns
                self.lat_quiet_since = None
                self.aid_counts["lateral_released"] += 1
                if a.restore_on_release and mode != "nis":
                    self._restore_lateral(t_ns)
                self.lat_corr.clear()
                self.lat_nis.clear()
            return self.lat_engaged
        # released: re-engage at a rest (handled in _nhc_adaptive) or after a quiet dwell with small v_B,y
        if evid:
            self.lat_quiet_since = None
            return False
        if self.lat_quiet_since is None:
            self.lat_quiet_since = t_ns
        off_s = (t_ns - self.lat_changed_ns) * 1e-9
        quiet_s = (t_ns - self.lat_quiet_since) * 1e-9
        s = self.state
        C = quat.to_matrix(s.q)
        vy = C[0][1] * s.v[0] + C[1][1] * s.v[1] + C[2][1] * s.v[2]
        if off_s >= a.lat_min_off_s and quiet_s >= a.lat_quiet_s and abs(vy) < a.lat_release_speed_m_s:
            self._engage(t_ns)
        return self.lat_engaged

    def _engage(self, t_ns, at_rest=False):
        if at_rest:
            self.leak_base = 0.0            # rest: ZUPT / gravity re-level the filter; the leak restarts from zero
        if not self.lat_engaged:
            self.lat_engaged = True
            self.lat_changed_ns = t_ns
            self.aid_counts["lateral_engaged"] += 1
            self.lat_sums.clear()
            self.lat_corr.clear()
            self.lat_nis.clear()

    def _restore_lateral(self, t_ns):
        """Undo the lateral body velocity removed by the lateral NHC during the detection delay (Kalman update)."""
        removed = sum(self.lat_corr)
        if abs(removed) < 1e-4:
            return
        s = self.state
        C = np.asarray(quat.to_matrix(s.q))
        H = jacobian(s.v, C, np.zeros(3))[[LATERAL], :]
        h = float((C.T @ np.asarray(s.v))[1])
        sig = 0.01 + 0.25 * abs(removed)
        meas = Measurement("lateral_restore", np.array([h - removed]), np.array([h]), H, np.eye(1) * sig ** 2)
        consider = list(range(TH_.start, TH_.start + 2)) + list(range(BA_.start, BA_.stop))
        res, dx = self._update(meas, t_ns, None, consider)
        if dx is not None:
            self._inject(dx)
            self.aid_counts["lateral_restored"] += 1

    def _nhc_adaptive(self, sample, det, w, f):
        self._nhc_due_in -= 1
        if self._nhc_due_in > 0:
            return False
        self._nhc_due_in = self._nhc_every
        a = self.acfg
        ep = self.lat_epoch
        n = max(1, ep[2])
        ev_force, ev_vert = ep[0] / n, ep[1] / n
        self.lat_sums.append(ep[0] * self.period_ns / 1e9)
        self.lat_epoch = [0.0, 0.0, 0]
        t_ns = sample.t_sensor_ns
        self.aid_counts["nhc_due"] += 1
        if det.stationary and self.aided.zupt_enabled and self.nhc.schedule == "defer_to_zupt":
            # at rest the ZUPT owns velocity; a rest also re-engages the lateral constraint
            if a.lateral_mode not in ("off",):
                self._engage(t_ns, at_rest=True)
            self.aid_counts["nhc_skipped"] += 1
            self.nhc_skips["schedule_stationary"] = self.nhc_skips.get("schedule_stationary", 0) + 1
            self._nhc_res = UpdateResult("nhc", t_ns, False, "skip:schedule_stationary", None, None, math.nan,
                                         None, 0)
            return False
        lateral = self._lateral_evidence(ev_force, sum(self.lat_sums), t_ns, w[2])
        vertical = VERTICAL in self.nhc.axes
        if vertical and a.vertical_mode == "off":
            vertical = False
        if vertical and a.vertical_mode == "adaptive" and self.disturbed_until is not None \
                and t_ns < self.disturbed_until:
            vertical = False
            self.aid_counts["vertical_skipped"] += 1
        lateral = lateral and LATERAL in self.nhc.axes
        if not lateral:
            self.aid_counts["lateral_skipped"] += 1
        axes = tuple(x for x, on in ((LATERAL, lateral), (VERTICAL, vertical)) if on)
        s = self.state
        C = quat.to_matrix(s.q)
        from algorithms.nhc_ins.measurement import constraint_velocity, nhc_measurement
        v_c = constraint_velocity(s.v, C, w, self._lever)
        self._nhc_v = tuple(float(x) for x in v_c)
        reason = self._skip_reason(w, f, t_ns) if axes else "adaptive_released"
        if reason is not None:
            self.aid_counts["nhc_skipped"] += 1
            self.nhc_skips[reason] = self.nhc_skips.get(reason, 0) + 1
            self._nhc_res = UpdateResult("nhc", t_ns, False, f"skip:{reason}", tuple(-x for x in v_c[1:]), None,
                                         math.nan, None, 0)
            return False
        sig = dict(zip(self.nhc.axes, self.nhc.sigmas()))
        infl = self.nhc.inflation(self._nhc_interval_s)
        diag = []
        for ax in axes:
            r = sig[ax] ** 2 * infl
            if ax == LATERAL and a.turn_slack and a.lateral_mode != "fixed":
                r += (a.lever_max_m * w[2]) ** 2
            diag.append(r)
        gyro_cov = self.covariance.Sg / (self.period_ns / 1e9) if self._lever_active else None
        meas, _ = nhc_measurement(s.v, C, w, self._lever, axes, np.diag(diag), gyro_cov)
        consider = []
        if lateral and a.protect_lateral_states and a.lateral_mode != "fixed":
            # Schmidt consider for the lateral row only: split the epoch into a vertical update (full) and a
            # lateral update (tilt x/y and accelerometer bias as consider states)
            if vertical:
                mv, _ = nhc_measurement(s.v, C, w, self._lever, (VERTICAL,), np.diag(diag[1:]), gyro_cov)
                rv, dxv = self._update(mv, t_ns, self.nhc.gate(1))
                self._record(rv, "nhc")
                if dxv is not None:
                    self._inject(dxv)
                    s = self.state
                    C = quat.to_matrix(s.q)
                meas, _ = nhc_measurement(s.v, C, w, self._lever, (LATERAL,), np.diag(diag[:1]), gyro_cov)
            consider = list(range(TH_.start, TH_.start + 2)) + list(range(BA_.start, BA_.stop))
        res, dx = self._update(meas, t_ns, self.nhc.gate(meas.z.size), consider)
        if lateral and res.nis is not None and math.isfinite(res.nis):
            # lateral NIS of this epoch (1 dof if the lateral row was alone, else the joint NIS / dof)
            self.lat_nis.append(res.nis / meas.z.size)
        self._record(res, "nhc")
        if dx is None:
            return False
        if lateral:
            Cn = np.asarray(C)
            self.lat_corr.append(float((Cn.T @ np.asarray(dx[3:6]))[1]))
        self._inject(dx)
        return True

    # --- external corrections ----------------------------------------------------------------------------------------

    def apply_measurement(self, meas, gate=None):
        res = super().apply_measurement(meas, gate)
        if res is not None and res.accepted:
            self.iss.reset()            # an externally corrected segment no longer follows the free model
        return res

    # --- output / diagnostics ----------------------------------------------------------------------------------------

    def _output(self, sample, step, flags, dt, f_nav, a_nav, w=None, f=None):
        from algorithms.baseline_ins.state import INTEGRATED_STEPS, Step
        if step != Step.INITIAL and step not in INTEGRATED_STEPS:
            self.iss.reset()
            self.win_s.clear()
            self.win_l.clear()
        return super()._output(sample, step, flags, dt, f_nav, a_nav, w, f)

    def adaptive_diag(self):
        """Read-only diagnostics for the page and the recordings (codes index MOTION_STATES / RECOVERY_STATES)."""
        return {"profile": self.acfg.profile, "motion_state": self.motion,
                "state_code": MOTION_STATES.index(self.motion),
                "p_stationary": round(float(self.p_stat), 4),
                "lateral_confidence": 1.0 if self.lat_engaged else 0.0,
                "lateral_nhc": "engaged" if self.lat_engaged else "released",
                "zupt_active": bool(self._last_zupt_ok), "zaru_active": bool(self._last_zaru_ok),
                "speed_mps": float(math.sqrt(sum(x * x for x in self.state.v))),
                "iss_speed_mps": float(self.iss.speed_h) if self.iss.valid else None,
                "iss_rotation_deg": float(math.degrees(self.iss.psi)) if self.iss.valid else None,
                "recovery_state": self.recovery, "recovery_code": RECOVERY_STATES.index(self.recovery)}

    def metadata(self):
        md = super().metadata()
        md["adaptive"] = {"version": ADAPTIVE_VERSION, "config": self.acfg.as_dict()}
        return md


class AdaptiveNavigationPipeline(HybridNavigationPipeline):
    """HybridNavigationPipeline whose navigator is the AdaptiveNavigator (same inputs and outputs as S3)."""

    def __init__(self, profile, mounting=None, config=None, *, adaptive: AdaptiveConfig, **kw):
        self.adaptive_config = adaptive
        super().__init__(profile, mounting, config, **kw)

    def _make_navigator(self, covariance_factory):
        return AdaptiveNavigator(self.config, self.calibrator, covariance_factory, hybrid=self.hybrid_config,
                                 detector=self._detector, noise_model=self.noise_model,
                                 update_sink=self._update_sink, nhc_covariance=self._nhc_covariance,
                                 learned_veto=self._learned_veto, adaptive=self.adaptive_config)

    def metadata(self):
        md = super().metadata()
        md["pipeline"] = md["pipeline"].replace("HybridNavigator", "AdaptiveNavigator")
        md["adaptive_config"] = self.adaptive_config.as_dict()
        return md


__all__ = ["AdaptiveConfig", "AdaptiveNavigator", "AdaptiveNavigationPipeline", "BOARD", "ROBOT", "PROFILES",
           "MOTION_STATES", "RECOVERY_STATES", "RestAnchoredStrapdown", "ADAPTIVE_VERSION"]
