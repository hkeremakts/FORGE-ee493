"""Hybrid IMU-only error-state INS (RESEARCH.md stage S6) on the unchanged S3 core.

    RawImuSample --ImuCalibrator (S0)--> CalibratedImuSample --HybridNavigator--> HybridNavOutput (+ FusionState)
        S1 propagation, integrity, initialization, 15-state covariance      (inherited, unchanged)
        S2 combined detector -> ZUPT        behind the S6 stop-consistency guard (and the optional S4 veto)
        S2 window, gyro tests only -> ZARU  (independent gate: zero rate does not need zero translation)
        S3 NHC                              deferred only to ACCEPTED ZUPTs; optional bounded S5 covariance

Every update is the S2 ErrorStateUpdater (Joseph form, chi-square gate, injection, covariance reset). Nothing writes
the state directly and nothing averages two position estimates. With nhc_schedule=defer_to_detector,
zaru_gate=detector, zupt_guard.mode=s3 and both learned components off, the output equals the S3 output column for
column (tests/test_hybrid_ins.py).

Stop-consistency guard (zupt_guard.mode = significance): a due ZUPT is skipped while
    |v| > min_speed  and  ( |v| > absolute_guard  or  |v| > k * sqrt(u^T P_vv u) ),   u = v / |v|
i.e. while the filter's own velocity knowledge contradicts rest. It is released after max_suppression_s of one
continuous STATIONARY interval (lock-out protection when P_vv is overconfident). It does NOT make rest observable:
an IMU-only constant-velocity cruise whose velocity is no longer known (large P_vv) is still indistinguishable
from rest, and a stop whose velocity error exceeds k sigma waits for the release.
"""
import math

import numpy as np

from algorithms.baseline_ins.state import INTEGRATED_STEPS, Step
from algorithms.baseline_ins.covariance import skew
from algorithms.baseline_ins.quaternion import to_matrix
from algorithms.nhc_ins.config import NhcInsConfig
from algorithms.nhc_ins.navigator import NHC_COLUMNS_DOC, NHC_HEADER, NhcNavigationPipeline, NhcNavigator, NhcNavOutput
from algorithms.zupt_zaru_ins.detector import StationaryDetector
from algorithms.zupt_zaru_ins.eskf import Measurement, UpdateResult
from algorithms.zupt_zaru_ins.navigator import AidedNavigator

from algorithms.hybrid_ins.config import HybridInsConfig, load_config
from algorithms.hybrid_ins.interface import fusion_state
from algorithms.hybrid_ins.learned import LearnedNhcCovariance, LearnedStationarityVeto

HYBRID_VERSION = "0.1.0"


class HybridNavOutput(NhcNavOutput):
    __slots__ = ("zupt_guard", "gyro_quiet", "nhc_r_scale", "learned")

    def __init__(self, **kw):
        NhcNavOutput.__init__(self, **kw)
        for name in HybridNavOutput.__slots__:
            setattr(self, name, kw.get(name))

    def as_row(self, decimals=9):
        row = NhcNavOutput.as_row(self, decimals)
        sc = self.nhc_r_scale
        p = (self.learned or {}).get("p_zero_velocity")
        return row + [self.zupt_guard or "", "" if self.gyro_quiet is None else str(int(self.gyro_quiet)),
                      "" if sc is None else f"{sc[0]:.4g}", "" if sc is None else f"{sc[-1]:.4g}",
                      "" if p is None else f"{p:.4g}"]


HYBRID_COLUMNS = ("zupt_guard", "zaru_gyro_quiet", "nhc_r_scale_lat", "nhc_r_scale_vert", "learned_p_zero_velocity")
HYBRID_HEADER = NHC_HEADER + HYBRID_COLUMNS
HYBRID_COLUMNS_DOC = dict(NHC_COLUMNS_DOC, **{
    "zupt_guard": "S6 ZUPT guard decision at a due ZUPT: speed_guard | speed_significant | learned_veto | released "
                  "(skip reasons; released: max_suppression_s reached); empty: no guard action",
    "zaru_gyro_quiet": "1 if the ZARU gate (gyro-only detector, or the combined detector) reports stationary",
    "nhc_r_scale_*": "learned (S5) NHC covariance scale used at this NHC epoch (1 = deterministic R0); empty: none",
    "learned_p_zero_velocity": "S4 IMUNet zero-velocity probability of this sample (advisory veto only)"})


class TurnStop:
    """One early guard release after a turn from rest and growing speed at apparent rest.

    A quiet constant-speed cruise alone is ambiguous. Require signed gyro rotation
    and horizontal speed growth during the first continuous quiet second.
    """
    MIN_TURN = math.radians(45)
    TURN_RATE = math.radians(5)
    MAX_LEG_NS = 12_000_000_000
    FRESH_NS = 4_000_000_000
    QUIET_NS = 1_000_000_000
    MIN_GROWTH = .02  # m/s

    def __init__(self):
        self.reset()

    def reset(self):
        self.rest = self.previous = self.turn = self.quiet = None
        self.angle = self.initial_speed = 0.
        self.active = False

    def update(self, now, rate, stationary, settled, speed, gap):
        if gap or (self.previous is not None and now <= self.previous):
            self.reset()
            return
        if settled:
            self.reset()
            self.rest = self.previous = now
            return
        if self.rest is None:
            return
        dt = (now - self.previous) * 1e-9
        self.previous = now
        if not stationary:
            if self.quiet is not None or now - self.rest > self.MAX_LEG_NS:
                self.reset()
                return
            self.angle += rate * dt
            if abs(rate) >= self.TURN_RATE:
                self.turn = now
            return
        if self.quiet is None:
            if (self.turn is None or now - self.turn > self.FRESH_NS
                    or abs(self.angle) < self.MIN_TURN or now - self.rest > self.MAX_LEG_NS):
                self.reset()
                return
            self.quiet, self.initial_speed = now, speed
        if not self.active and now - self.quiet >= self.QUIET_NS:
            if speed - self.initial_speed >= self.MIN_GROWTH:
                self.active = True  # allow normal innovation-gate retries until movement resumes
            else:
                self.reset()


class BrakeStop:
    """Detect reverse drift after braking, not merely a quiet cruise.

    A sustained opposite velocity after a substantial peak, rejected ZUPT
    and growing speed at detector rest are required together. A real smooth
    reversal can still be ambiguous without an external speed measurement.
    """
    def __init__(self):
        self.reset()

    def reset(self):
        self.peak = self.quiet = None
        self.active = False

    def update(self, now, velocity, stationary, settled, rejected, gap):
        if settled or gap > 1:
            self.reset()
            return
        if gap:
            # One missed sample restarts the entire quiet window. Keep
            # the time-bounded braking history, never an active release.
            self.quiet = None
            self.active = False
            return
        vx, vy = velocity[:2]
        speed = math.hypot(vx, vy)
        if not stationary:
            self.quiet = None
            self.active = False
            if self.peak is not None and now - self.peak[0] > 6_000_000_000:
                self.peak = None
            if speed >= .25 and (self.peak is None or speed > self.peak[3]):
                self.peak = now, vx, vy, speed, rejected
            return
        if self.active or self.peak is None:
            return
        when, px, py, maximum, previous_rejections = self.peak
        if self.quiet is None:
            if not (0 < now - when <= 6_000_000_000 and .1 <= speed < maximum
                    and px*vx + py*vy < -.9*maximum*speed):
                self.reset()
                return
            self.quiet = now, speed
        if now - self.quiet[0] >= 1_000_000_000:
            if rejected > previous_rejections and speed - self.quiet[1] >= .02:
                self.active = True
            else:
                self.reset()


class StopRecovery:
    """Experimental S3 release after a disturbed move on a level floor.

    Require two large force deviations close together, a fresh uninterrupted
    detector stop and a kinematic inconsistency. A smooth cruise or one bad
    sample alone must not shorten the normal guard. This is a heuristic:
    a rough ride followed by smooth travel can still look like a stop.
    """
    FORCE_DELTA_M_S2 = 1.0
    PAIR_NS = 100_000_000
    RECENT_NS = 3_000_000_000
    QUIET_S = 0.30
    RESIDUAL_M_S2 = 0.03
    VERTICAL_M_S = 0.10

    def __init__(self):
        self.reset()

    def reset(self):
        self.last_peak_ns = self.disturbed_ns = None
        self._clear_stop()

    def _clear_stop(self):
        self.active = False
        self.ax = self.ay = 0.0
        self.n = 0

    def update(self, sample, det, a_nav, g_ref, vz):
        now = sample.t_sensor_ns
        if sample.quality.missing_before:
            self.reset()
            return
        if not det.stationary:
            if self.n:  # a new motion interval must earn its own evidence
                self.reset()
            if abs(math.hypot(*sample.accel_m_s2) - g_ref) >= self.FORCE_DELTA_M_S2:
                if self.last_peak_ns is not None and 0 < now - self.last_peak_ns <= self.PAIR_NS:
                    self.disturbed_ns = now
                self.last_peak_ns = now
            return
        # Consume the event once. Latch through normal innovation rejections
        # so the existing covariance recovery can finish without a hard reset.
        if self.active or self.disturbed_ns is None:
            return
        if now - self.disturbed_ns > self.RECENT_NS:
            self.disturbed_ns = None
            return
        self.ax += a_nav[0]
        self.ay += a_nav[1]
        self.n += 1
        if det.stationary_duration_s >= self.QUIET_S and (
                math.hypot(self.ax, self.ay) >= self.RESIDUAL_M_S2 * self.n or abs(vz) > self.VERTICAL_M_S):
            self.active = True
            self.disturbed_ns = self.last_peak_ns = None


def stop_gravity_model(state, mean_force, duration):
    """Horizontal force at rest and extra uncertainty accumulated since the last stop.

    An experimental linear ramp of tilt error over T gives velocity error
    a_end*T/2 and position error a_end*T**2/6. An independent velocity error
    ramp gives position error dv_end*T/2. Columns are one-sigma disturbances,
    not measured sensor noise. The added covariance is PSD by construction.
    """
    C = np.asarray(to_matrix(state.q))
    force = C @ (np.asarray(mean_force) - state.ba_ins)
    H = np.zeros((2, 15))
    H[:, 6:9] = -skew(force)[:2]
    H[:, 12:15] = -C[:2]
    meas = Measurement("stop_gravity", np.zeros(2), force[:2], H, np.eye(2) * .02**2)
    B = np.zeros((15, 5))
    tilt_sigma = math.radians(1.0)
    B[6:8, :2] = np.eye(2) * tilt_sigma
    B[3:5, :2] = H[:, 6:8] * tilt_sigma * duration / 2
    B[:2, :2] = B[3:5, :2] * duration / 3
    B[3:5, 2:4] = np.eye(2)  # 1 m/s horizontal, 0.3 m/s vertical
    B[:2, 2:4] = B[3:5, 2:4] * duration / 2
    B[5, 4] = .3
    return meas, B @ B.T


class HybridNavigator(NhcNavigator):
    output_type = HybridNavOutput

    def __init__(self, config, calibrator, covariance_factory=None, *, hybrid: HybridInsConfig, detector=None,
                 noise_model=None, update_sink=None, nhc_covariance=None, learned_veto=None):
        self.hybrid = hybrid
        core = hybrid.core
        if nhc_covariance is None and hybrid.adaptive.enabled:
            nhc_covariance = LearnedNhcCovariance(hybrid.adaptive)
        self.learned_cov = nhc_covariance if isinstance(nhc_covariance, LearnedNhcCovariance) else None
        if learned_veto is None and hybrid.learned_stationarity.enabled:
            learned_veto = LearnedStationarityVeto(hybrid.learned_stationarity)
        elif learned_veto is not None and not isinstance(learned_veto, LearnedStationarityVeto):
            learned_veto = LearnedStationarityVeto(hybrid.learned_stationarity, detector=learned_veto)
        self.veto = learned_veto
        s3_guard = hybrid.guard.mode in ("s3", "s3_recovery")
        self._last_scale = None
        super().__init__(config, calibrator, covariance_factory, aided=core.aided, nhc=core.nhc,
                         nhc_enabled=core.nhc_enabled, detector=detector, noise_model=noise_model,
                         update_sink=update_sink, nhc_covariance=nhc_covariance,
                         zupt_speed_guard_m_s=core.zupt_speed_guard_m_s if s3_guard else None,
                         zupt_speed_guard_max_s=core.zupt_speed_guard_max_s if s3_guard else None)
        if covariance_factory is None:
            raise ValueError("S6 needs the error covariance (numpy)")

    # --- segment state --------------------------------------------------------------------------------------------

    def _reset_segment(self):
        super()._reset_segment()
        h = self.hybrid
        self.stop_recovery = StopRecovery() if h.guard.mode == "s3_recovery" and h.zupt and h.nhc else None
        self.turn_stop = TurnStop() if self.stop_recovery is not None else None
        # Large velocity/bias innovations at rest can rotate the heading via
        # cross-covariance. Limit only stationary updates in this opt-in mode.
        self.stationary_tilt_only = self.stop_recovery is not None
        self._last_rest_ns = None
        if self.stop_recovery is not None:
            self.brake_stop = BrakeStop()
            self.aid_counts.update(stop_gravity_accepted=0, stop_gravity_rejected=0, turn_stop_released=0,
                                   brake_released=0)
        self.gyro_detector = None
        if h.zaru and h.zaru_gate == "gyro_quiet":
            from dataclasses import replace
            self.gyro_detector = StationaryDetector(replace(self.aided.detector, mode="gyro"),
                                                    self.config.gravity_m_s2, self.period_ns, self.noise_model)
        self._gdet = None
        self._zupt_accepted_in_interval = False
        self._guard = None
        self._released_interval = False
        self.aid_counts.update({"zupt_guard_speed": 0, "zupt_guard_significant": 0, "zupt_guard_released": 0,
                                "zupt_learned_veto": 0, "nhc_deferred_to_accepted_zupt": 0,
                                "zaru_while_detector_moving": 0})
        if self.learned_cov is not None:
            self.learned_cov.reset()
        if self.veto is not None:
            self.veto.invalidate()

    # --- aiding -----------------------------------------------------------------------------------------------------

    def _stop_gravity(self, sample, det, *, braking=False):
        """One causal update on entry to recovery, before the scheduled ZUPT."""
        now = sample.t_sensor_ns
        was_active = self.stop_recovery.active
        self.stop_recovery.update(sample, det, self._a_prev, self.detector.g_ref, self.state.v[2])
        settled = det.stationary and det.stationary_duration_s > .5 and math.hypot(*self.state.v) < .04
        if braking and not self.stop_recovery.active:
            self.stop_recovery.active = True
            self.aid_counts["brake_released"] += 1
        self.turn_stop.update(now, sample.gyro_rad_s[2] - self.state.bg_ins[2], det.stationary,
                              settled, math.hypot(*self.state.v[:2]), sample.quality.missing_before)
        if settled:
            self._last_rest_ns = now
        if was_active or not self.stop_recovery.active or self._last_rest_ns is None:
            return False
        duration = min(10., (now - self._last_rest_ns) * 1e-9)
        if duration <= 0 or not self.detector.buf:
            return False
        mean = np.asarray(self.detector.sf) / len(self.detector.buf)
        meas, extra = stop_gravity_model(self.state, mean, duration)
        prior = self.covariance.P
        self.covariance.P = prior + extra
        result, dx = self.updater.update(meas, now, 13.82, tilt_only=True)
        if dx is None:
            self.covariance.P = prior
            self.aid_counts["stop_gravity_rejected"] += 1
            return False
        self.aid_counts["stop_gravity_accepted"] += 1
        self._inject(dx)
        return True

    def _aid(self, sample):
        """Independent gates: ZUPT on the combined detector (+ guard), ZARU on its own gate, NHC on its schedule."""
        det = self.detector.update(sample)
        self._det = det
        injected = False
        if self.stop_recovery is not None:
            speed = math.hypot(*self.state.v)
            settled = det.stationary and det.stationary_duration_s > .5 and speed < .04
            self.brake_stop.update(sample.t_sensor_ns, self.state.v, det.stationary, settled,
                                   self.aid_counts["zupt_rejected"], sample.quality.missing_before)
            braking = (self.brake_stop.active and self.zupt_speed_guard is not None
                       and speed > self.zupt_speed_guard)
            injected = self._stop_gravity(sample, det, braking=braking)
        gdet = self.gyro_detector.update(sample) if self.gyro_detector is not None else det
        self._gdet = gdet
        if self.learned_cov is not None:
            self.learned_cov.step(sample.gyro_rad_s, sample.accel_m_s2)
        if self.veto is not None:
            self.veto.step(sample)
        a = self.aided
        t_ns = sample.t_sensor_ns
        if det.stationary:
            if a.zupt_enabled:
                self._zupt_count += 1
                if self._zupt_count >= self._zupt_every:
                    self._zupt_count = 0
                    injected |= self._zupt(t_ns)
        else:
            self._zupt_count = self._zupt_every - 1        # first stationary sample triggers a ZUPT (S2)
            self._zupt_gated_run = 0
            self._zupt_accepted_in_interval = False
            self._released_interval = False
        if a.zaru_enabled:
            if gdet.stationary:
                w = sample.gyro_rad_s
                self._zaru_sum[0] += w[0]
                self._zaru_sum[1] += w[1]
                self._zaru_sum[2] += w[2]
                self._zaru_k += 1
                if self._zaru_k >= self._zaru_n:
                    if not det.stationary:
                        self.aid_counts["zaru_while_detector_moving"] += 1
                    injected |= self._zaru(t_ns)
            else:
                self._zaru_sum = [0.0, 0.0, 0.0]
                self._zaru_k = 0
        if self.nhc_enabled:
            injected |= self._nhc_epoch(sample)
        return injected

    def _skip_zupt(self, t_ns, reason, counter):
        self.aid_counts["zupt_due"] += 1
        self.aid_counts[counter] += 1
        self._guard = reason
        self._zupt_res = UpdateResult("zupt", t_ns, False, f"skip:{reason}", tuple(-x for x in self.state.v), None,
                                      math.nan, None, 3)
        return False

    def _guard_reason(self):
        """Skip reason of the stop-consistency guard, or None (ZUPT goes to the S2 update, gate and recovery)."""
        g = self.hybrid.guard
        v = self.state.v
        speed = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
        if speed <= g.min_speed_m_s:
            return None
        dur = (self._det.stationary_duration_s or 0.0) if self._det is not None else 0.0
        if g.max_suppression_s is not None and dur >= g.max_suppression_s:
            if not self._released_interval:
                self._released_interval = True
                self.aid_counts["zupt_guard_released"] += 1
                self._guard = "released"
            return None
        if g.absolute_guard_m_s is not None and speed > g.absolute_guard_m_s:
            return "speed_guard"
        u = np.asarray(v, dtype=float) / speed
        var = float(u @ self.covariance.P[3:6, 3:6] @ u)
        if speed > g.significance_k * math.sqrt(max(var, 0.0)):
            return "speed_significant"
        return None

    def _zupt(self, t_ns):
        if self.veto is not None and self.veto.vetoes():
            return self._skip_zupt(t_ns, "learned_veto", "zupt_learned_veto")
        if (self.stop_recovery is not None and (self.stop_recovery.active or self.turn_stop.active)
                and self.zupt_speed_guard is not None and math.hypot(*self.state.v) > self.zupt_speed_guard):
            if not self._released_interval:
                if self.turn_stop.active and not self.stop_recovery.active:
                    self.aid_counts["turn_stop_released"] += 1
                self._released_interval = True
                self.aid_counts["zupt_guard_released"] += 1
            self._guard = "released"
            injected = AidedNavigator._zupt(self, t_ns)
        elif self.hybrid.guard.mode == "significance":
            reason = self._guard_reason()
            if reason is not None:
                return self._skip_zupt(t_ns, reason, "zupt_guard_speed" if reason == "speed_guard"
                                       else "zupt_guard_significant")
            injected = AidedNavigator._zupt(self, t_ns)
        else:                                          # s3: the S3 speed guard (or none: off)
            injected = super()._zupt(t_ns)
        if self._zupt_res is not None and self._zupt_res.accepted:
            self._zupt_accepted_in_interval = True
        return injected

    def _check(self, w, f):
        if self.hybrid.nhc_schedule == "defer_to_detector":
            return super()._check(w, f)
        c = self.nhc
        if self._zupt_accepted_in_interval and self._det is not None and self._det.stationary:
            self.aid_counts["nhc_deferred_to_accepted_zupt"] += 1
            return "schedule_stationary"
        if c.max_yaw_rate_rad_s is not None and abs(w[2]) > c.max_yaw_rate_rad_s:
            return "yaw_rate"
        if c.max_roll_pitch_rate_rad_s is not None and math.hypot(w[0], w[1]) > c.max_roll_pitch_rate_rad_s:
            return "roll_pitch_rate"
        if (c.max_accel_norm_deviation_m_s2 is not None and
                abs(math.sqrt(f[0] ** 2 + f[1] ** 2 + f[2] ** 2) - self.config.gravity_m_s2)
                > c.max_accel_norm_deviation_m_s2):
            return "accel_norm"
        return None

    def _nhc_epoch(self, sample):
        lc = self.learned_cov
        before = None if lc is None else lc.status.counts.get("epochs_learned", 0)
        injected = super()._nhc_epoch(sample)
        if lc is not None and lc.status.counts.get("epochs_learned", 0) != before:
            self._last_scale = tuple(float(x) for x in lc._scale)
        return injected

    # --- external measurements (interface for the later UWB / VIO stage; not used by S6 itself) --------------------

    def apply_measurement(self, meas, gate=None):
        """Apply an error-state Measurement (algorithms.zupt_zaru_ins.eskf.Measurement, H over the 15 states) at the
        CURRENT sample time: same gate, Joseph update, injection and covariance reset as the internal updates.
        Returns the UpdateResult. The caller is responsible for time alignment (observation time = last output
        t_sensor_ns) and for the independence of the observation from this IMU."""
        if self.updater is None:
            raise RuntimeError("navigation has not started")
        res, dx = self.updater.update(meas, getattr(self, "_last_t_ns", None), gate)
        if dx is not None:
            # An externally corrected segment no longer follows the free drift model.
            self._last_rest_ns = None
            if self.turn_stop is not None:
                self.turn_stop.reset()
            self._inject(dx)
            self._after_external()
        return res

    def _after_external(self):
        """Refresh the propagation memory after an injected correction (as S2 does after an internal update)."""
        from algorithms.zupt_zaru_ins.navigator import _sub
        last = getattr(self, "_w_last", None)
        if last is None:
            return
        s = self.state
        w = _sub(last[0], s.bg_ins)
        f = _sub(last[1], s.ba_ins)
        f_nav, a_nav = self.mech.initial_acceleration(s.q, f)
        self._w_prev, self._a_prev, self._f_nav_prev = w, a_nav, f_nav

    # --- output -----------------------------------------------------------------------------------------------------

    def _output(self, sample, step, flags, dt, f_nav, a_nav, w=None, f=None):
        gd = self.gyro_detector
        if step == Step.INITIAL:
            if gd is not None:
                self._gdet = gd.update(sample)
            if self.learned_cov is not None:
                self.learned_cov.step(sample.gyro_rad_s, sample.accel_m_s2)
            if self.veto is not None:
                self.veto.step(sample)
        elif step not in INTEGRATED_STEPS:
            if self.stop_recovery is not None:
                self.stop_recovery.reset()
                self.brake_stop.reset()
            if gd is not None:
                self._gdet = gd.invalidate(sample.t_sensor_ns, step)
            if self.learned_cov is not None:
                self.learned_cov.invalidate()
                self.learned_cov.status.count("invalid_sample_resets")
            if self.veto is not None:
                self.veto.invalidate(sample)
            self._zupt_accepted_in_interval = False
            self._released_interval = False
        gdet = self._gdet
        out = super()._output(sample, step, flags, dt, f_nav, a_nav, w, f)
        out.zupt_guard, self._guard = self._guard, None
        out.gyro_quiet = None if gdet is None else bool(gdet.stationary)
        if out.nhc is not None and self.learned_cov is not None:
            out.nhc_r_scale = self._last_scale if (out.nhc.reason or "").startswith(("accepted", "gate")) else None
        out.learned = {"p_zero_velocity": None if self.veto is None else self.veto.p}
        self._gdet = None
        self._last_t_ns = sample.t_sensor_ns
        if step in INTEGRATED_STEPS:
            self._w_last = (sample.gyro_rad_s, sample.accel_m_s2)
        return out

    def metadata(self):
        md = super().metadata()
        md.update({
            "hybrid_navigator_version": HYBRID_VERSION,
            "algorithm": ("S6 hybrid IMU-only error-state INS: S3 core (S1 propagation, S2 ZUPT/ZARU, S3 NHC) with "
                          "independently gated constraints and optional bounded learned components"),
            "hybrid": self.hybrid.metadata(),
            "learned_components": {
                "adaptive_nhc_covariance": (self.learned_cov.status.as_dict() if self.learned_cov is not None
                                            else {"enabled": False, "reason": "disabled"}),
                "learned_stationarity": (self.veto.status.as_dict() if self.veto is not None
                                         else {"enabled": False, "reason": "disabled"})},
            "gyro_detector": None if self.gyro_detector is None else self.gyro_detector.metadata()})
        md["aiding"]["not_used"] = "external position/heading/velocity (UWB, VIO, wheels): interface only"
        return md


class HybridNavigationPipeline(NhcNavigationPipeline):
    """Raw samples in, S6 outputs out. Same interface as the S1-S3 pipelines (replay, live runner, evaluation)."""
    output_header = HYBRID_HEADER
    output_columns_doc = HYBRID_COLUMNS_DOC

    def __init__(self, profile, mounting=None, config=None, *, covariance=None, noise_model=None, detector=None,
                 update_sink=None, nhc_covariance=None, learned_veto=None, period_ns=10_000_000,
                 accel_full_scale_g=2.0, gyro_full_scale_dps=250.0, calibrator=None):
        self.hybrid_config = config if config is not None else load_config()
        if not isinstance(self.hybrid_config, HybridInsConfig):
            raise TypeError("HybridNavigationPipeline needs a HybridInsConfig (algorithms.hybrid_ins.load_config)")
        if covariance is False:
            raise ValueError("S6 needs the error covariance")
        self._learned_veto = learned_veto
        core: NhcInsConfig = self.hybrid_config.core
        super().__init__(profile, mounting, core, covariance=True, noise_model=noise_model, detector=detector,
                         update_sink=update_sink, nhc_covariance=nhc_covariance, period_ns=period_ns,
                         accel_full_scale_g=accel_full_scale_g, gyro_full_scale_dps=gyro_full_scale_dps,
                         calibrator=calibrator)

    def _make_navigator(self, covariance_factory):
        return HybridNavigator(self.config, self.calibrator, covariance_factory, hybrid=self.hybrid_config,
                               detector=self._detector, noise_model=self.noise_model, update_sink=self._update_sink,
                               nhc_covariance=self._nhc_covariance, learned_veto=self._learned_veto)

    def fusion_state(self, out):
        """FusionState snapshot (interface.py) of the output just returned by process()."""
        return fusion_state(out, self.navigator)

    def metadata(self):
        md = super().metadata()
        md["pipeline"] = ("raw -> calibration.ImuCalibrator -> hybrid_ins.HybridNavigator (S1 propagation + S2 "
                          "ZUPT/ZARU + S3 NHC, S6 independent gating)")
        md["hybrid_config"] = self.hybrid_config.metadata()
        return md
