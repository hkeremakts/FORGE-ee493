"""NHC-aided error-state INS (RESEARCH.md stage S3): the S2 AidedNavigator (S1 propagation, stationary detector,
ZUPT / ZARU) plus a non-holonomic constraint update on the same 15-state covariance and the same ErrorStateUpdater.

    RawImuSample --ImuCalibrator--> CalibratedImuSample --NhcNavigator--> NhcNavOutput
                                                           |  S1 propagation (inherited, unchanged)
                                                           |  S2 _aid(): detector -> ZUPT / ZARU (unchanged)
                                                           |  S3 NHC: schedule + validity -> Kalman update ->
                                                           |  injection -> P reset (S2 _inject)

The NHC update never writes the velocity, the height, the position or the yaw directly: every correction is the
Kalman correction dx = K r of measurement.nhc_measurement, injected like the ZUPT / ZARU corrections. The forward
body velocity is not measured. With NHC disabled (modes baseline, zupt, zaru, combined) the output equals the S2
output column for column (plus empty NHC columns).
"""
from collections import deque
import math

import numpy as np

from algorithms.baseline_ins import quaternion as quat
from algorithms.baseline_ins.state import INTEGRATED_STEPS, Step
from algorithms.zupt_zaru_ins.eskf import UpdateResult
from algorithms.zupt_zaru_ins.navigator import (AIDED_COLUMNS_DOC, AIDED_HEADER, AidedNavigationPipeline,
                                                AidedNavigator, AidedNavOutput, _sub)

from algorithms.nhc_ins.config import NhcConfig, NhcInsConfig, load_config
from algorithms.nhc_ins.measurement import AXIS_NAMES, constraint_velocity, nhc_measurement

NHC_VERSION = "0.1.0"


def constant_covariance(cfg: NhcConfig, interval_s, v_c=None, w_B=None, f_B=None):
    """Default constraint-violation covariance: diag(sigma^2) of the enabled axes, inflated for correlated repeats.

    Extension point for adaptive covariance (S3.2): NhcNavigator accepts any callable with this signature
    (v_c: constraint-point body velocity, w_B / f_B: current corrected rate and specific force) returning the
    len(cfg.axes) square covariance in m^2/s^2."""
    return np.diag(np.square(cfg.sigmas())) * cfg.inflation(interval_s)


class InnovationAdaptiveCovariance:
    """Causal, bounded innovation-based covariance matching for the NHC constraint violation (optional).

    For every NHC epoch that produced an innovation (accepted or gated; skipped epochs carry none) the per-axis sample
    e_i = r_i^2 - (H P H^T)_ii is stored, with (H P H^T)_ii = S_ii - R_ii of that epoch. Over the last N epochs

        R_i = clip(mean(e_i), R0_i, max_scale R0_i)        R0 = constant_covariance (sigmas + correlation inflation)

    and R = diag(R_i) is used for the NEXT epoch only (no epoch sees its own innovation). Until N innovations are
    available R = R0. Bounded below by the configured R0 (never more confident than the design value) and above by
    max_scale R0 (a long violation cannot switch the constraint off completely; the gate still applies). Known bias:
    the lower clip makes the mean R slightly larger than R0 when the constraint holds (sampling spread of the
    window mean, about sqrt(2/N)). Reference: Mehra (1970) covariance matching; Mohamed and Schwarz (1999)
    adaptive Kalman filtering for INS/GPS."""
    __name__ = "innovation_adaptive_covariance"

    def __init__(self, cfg: NhcConfig):
        self.cfg = cfg
        self.reset()

    def reset(self):
        self.samples = deque(maxlen=self.cfg.adaptive_window_epochs)
        self.scale_max_seen = 1.0
        self.adapted_epochs = 0

    def __call__(self, cfg, interval_s, v_c=None, w_B=None, f_B=None):
        R0 = constant_covariance(cfg, interval_s)
        if len(self.samples) < self.samples.maxlen:
            return R0
        r0 = np.diag(R0)
        est = np.mean(np.array(self.samples), axis=0)
        R = np.clip(est, r0, cfg.adaptive_max_scale * r0)
        scale = float(np.max(R / r0))
        self.scale_max_seen = max(self.scale_max_seen, scale)
        if scale > 1.0:
            self.adapted_epochs += 1
        return np.diag(R)

    def observe(self, res, R_used):
        if res.residual is None or res.S_diag is None:
            return
        r = np.asarray(res.residual, dtype=float)
        hph = np.asarray(res.S_diag, dtype=float) - np.diag(R_used)
        self.samples.append(r * r - hph)

    def summary(self):
        return {"window_epochs": self.samples.maxlen, "max_scale_bound": self.cfg.adaptive_max_scale,
                "max_scale_used": self.scale_max_seen, "epochs_with_R_above_R0": self.adapted_epochs}


class NhcNavOutput(AidedNavOutput):
    __slots__ = ("nhc", "nhc_v_body")

    def __init__(self, **kw):
        AidedNavOutput.__init__(self, **kw)
        self.nhc = kw.get("nhc")
        self.nhc_v_body = kw.get("nhc_v_body")

    def as_row(self, decimals=9):
        row = AidedNavOutput.as_row(self, decimals)
        res = self.nhc
        if res is None:
            return row + [""] * 5
        nis = "" if res.nis is None or not math.isfinite(res.nis) else f"{res.nis:.6g}"
        v = self.nhc_v_body
        return row + [res.reason, nis] + [f"{x:.{decimals}g}" for x in v]


NHC_COLUMNS = ("nhc_result", "nhc_nis", "nhc_vx_body_m_s", "nhc_vy_body_m_s", "nhc_vz_body_m_s")
NHC_HEADER = AIDED_HEADER + NHC_COLUMNS
NHC_COLUMNS_DOC = dict(AIDED_COLUMNS_DOC, **{
    "nhc_result": "NHC epoch result: accepted | gate | numerical | skip:<reason> (schedule or validity check); empty: "
                  "not an NHC epoch",
    "nhc_nis": "normalized innovation squared of the NHC update (1 or 2 dof)",
    "nhc_v*_body_m_s": "constraint-point velocity in the body frame BEFORE the update (C^T v_N + w x l); the NHC "
                       "residual is minus its lateral (y) / vertical (z) components; x (forward) is never constrained",
})


class NhcNavigator(AidedNavigator):
    output_type = NhcNavOutput

    def __init__(self, config, calibrator, covariance_factory=None, *, aided, nhc: NhcConfig, nhc_enabled,
                 detector=None, noise_model=None, update_sink=None, nhc_covariance=None, zupt_speed_guard_m_s=None,
                 zupt_speed_guard_max_s=None):
        self.nhc = nhc
        self.zupt_speed_guard = zupt_speed_guard_m_s if nhc_enabled else None
        self.zupt_speed_guard_max_s = zupt_speed_guard_max_s
        self.nhc_enabled = bool(nhc_enabled)
        self.nhc_xy_limit_m = None
        self.protect_nhc_tilt = False
        self.limit_slow_nhc_yaw = False
        if nhc_covariance is None:
            nhc_covariance = InnovationAdaptiveCovariance(nhc) if nhc.adaptive else constant_covariance
        self.nhc_covariance = nhc_covariance
        super().__init__(config, calibrator, covariance_factory, aided=aided, detector=detector,
                         noise_model=noise_model, update_sink=update_sink)
        if self.nhc_enabled and covariance_factory is None:
            raise ValueError("NHC updates need the error covariance (numpy)")
        period = self.period_ns / 1e9
        self._nhc_every = max(1, int(round(nhc.update_interval_s / period)))
        self._nhc_interval_s = self._nhc_every * period
        self._lever = np.asarray(nhc.lever_arm_m, dtype=float)
        self._lever_active = bool(np.any(self._lever != 0.0))

    def _reset_segment(self):
        super()._reset_segment()
        self._nhc_due_in = 0
        self._nhc_res = self._nhc_v = None
        self.aid_counts.update({"nhc_due": 0, "nhc_accepted": 0, "nhc_rejected": 0, "nhc_skipped": 0})
        if self.zupt_speed_guard is not None:
            self.aid_counts["zupt_speed_guard"] = 0
        self.nhc_skips = {}
        self._nhc_hold_until_ns = None
        if hasattr(self.nhc_covariance, "reset"):
            self.nhc_covariance.reset()

    # --- aiding -----------------------------------------------------------------------------------------------------

    def _aid(self, sample):
        injected = super()._aid(sample)
        if self.nhc_enabled:
            injected |= self._nhc_epoch(sample)
        return injected

    def _zupt(self, t_ns):
        """S2 ZUPT, preceded in the NHC modes by the optional speed guard (constant-velocity ambiguity, S3.2): the
        IMU-only detector cannot tell a constant-velocity cruise from rest; a ZUPT then claims v = 0 while the
        filter's own speed estimate says otherwise. With the guard, a due ZUPT is skipped while |v_N| > guard (no
        update, no recovery counting); the S2 behaviour is unchanged when the guard is off. speed_guard_max_s bounds the
        guard to the first seconds of a stationary interval: after that the S2 policy applies again, so a TRUE stop
        whose velocity error exceeds the guard is not locked out forever (measured on hand-rotation recordings:
        without the bound the velocity error grew to 19 m/s at rest)."""
        g = self.zupt_speed_guard
        gmax = self.zupt_speed_guard_max_s
        rest_s = getattr(getattr(self, "detector", None), "rest_duration_s", None) if self._det is not None else None
        if rest_s is None and self._det is not None:
            rest_s = self._det.stationary_duration_s or 0.0
        if g is not None and gmax is not None and self._det is not None and rest_s >= gmax:
            g = None                                     # long stop: the guard releases (no lock-out)
            # rest_duration_s: a timestamp-gap reset does not restart the stop (live Pi: one missed sample every few
            # seconds kept the stop below gmax, so a velocity error above the guard was never corrected)
        if g is not None:
            v = self.state.v
            speed = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
            if speed > g:
                self.aid_counts["zupt_due"] += 1
                self.aid_counts["zupt_speed_guard"] += 1
                self._zupt_res = UpdateResult("zupt", t_ns, False, "skip:speed_guard", tuple(-x for x in v), None,
                                              math.nan, None, 3)
                return False
        return super()._zupt(t_ns)

    def _skip_reason(self, w, f, t_ns=None):
        """Causal checks on the current sample, plus the optional hold-off after a failed check (hysteresis).
        Returns None when the constraint is applied."""
        reason = self._check(w, f)
        hold = self.nhc.validity_holdoff_s
        if reason is not None and reason != "schedule_stationary" and hold > 0.0 and t_ns is not None:
            self._nhc_hold_until_ns = t_ns + int(round(hold * 1e9))
        if (reason is None and self._nhc_hold_until_ns is not None and t_ns is not None
                and t_ns < self._nhc_hold_until_ns):
            return "holdoff"
        return reason

    def _check(self, w, f):
        c = self.nhc
        if c.schedule == "defer_to_zupt" and self.aided.zupt_enabled and self._det is not None and self._det.stationary:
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
        self._nhc_due_in -= 1
        if self._nhc_due_in > 0:
            return False
        self._nhc_due_in = self._nhc_every
        self.aid_counts["nhc_due"] += 1
        s = self.state
        w = _sub(sample.gyro_rad_s, s.bg_ins)
        f = _sub(sample.accel_m_s2, s.ba_ins)
        t_ns = sample.t_sensor_ns
        axes = self.nhc.axes
        C = quat.to_matrix(s.q)
        v_c = constraint_velocity(s.v, C, w, self._lever)
        self._nhc_v = tuple(float(x) for x in v_c)
        reason = self._skip_reason(w, f, t_ns)
        if reason is not None:
            self.aid_counts["nhc_skipped"] += 1
            self.nhc_skips[reason] = self.nhc_skips.get(reason, 0) + 1
            self._nhc_res = UpdateResult("nhc", t_ns, False, f"skip:{reason}", -v_c[list(axes)], None, math.nan,
                                         None, len(axes))
            return False
        gyro_cov = self.covariance.Sg / (self.period_ns / 1e9) if self._lever_active else None
        R_c = self.nhc_covariance(self.nhc, self._nhc_interval_s, v_c, w, f)
        meas, _ = nhc_measurement(s.v, C, w, self._lever, axes, R_c, gyro_cov)
        options = {} if self.nhc_xy_limit_m is None else {"nhc_xy_limit_m": self.nhc_xy_limit_m}
        if self.protect_nhc_tilt:
            options["protect_nhc_tilt"] = True
        # At low speed the lateral velocity Jacobian provides little heading
        # information. Limit only the indirect correction, never the gyro.
        if (self.limit_slow_nhc_yaw and math.hypot(*v_c[:2]) < .15
                and abs(w[2]) < math.radians(10)):
            options["nhc_yaw_limit_rad"] = math.radians(.5) * self._nhc_interval_s
        res, dx = self.updater.update(meas, t_ns, self.nhc.gate(len(axes)), **options)
        if hasattr(self.nhc_covariance, "observe"):
            self.nhc_covariance.observe(res, meas.R)
        self._record(res, "nhc")
        if dx is None:
            return False
        self._inject(dx)
        return True

    def _record(self, res, kind):
        if kind != "nhc":
            return super()._record(res, kind)
        self._nhc_res = res
        self.aid_counts[f"nhc_{'accepted' if res.accepted else 'rejected'}"] += 1
        if self.update_sink is not None:
            self.update_sink(res)

    # --- output -----------------------------------------------------------------------------------------------------

    def _output(self, sample, step, flags, dt, f_nav, a_nav, w=None, f=None):
        if step != Step.INITIAL and step not in INTEGRATED_STEPS:
            self._nhc_due_in = 0
        out = super()._output(sample, step, flags, dt, f_nav, a_nav, w, f)
        out.nhc, out.nhc_v_body = self._nhc_res, self._nhc_v
        self._nhc_res = self._nhc_v = None
        return out

    def metadata(self):
        md = super().metadata()
        md.update({
            "nhc_navigator_version": NHC_VERSION,
            "algorithm": ("NHC + ZUPT/ZARU error-state INS (RESEARCH.md stage S3, PARTIAL: S3.1 core) on the S1 "
                          "strapdown propagation"),
            "zupt_speed_guard_m_s": self.zupt_speed_guard,
            "zupt_speed_guard_max_s": self.zupt_speed_guard_max_s,
            "nhc": {"enabled": self.nhc_enabled, "axes": [AXIS_NAMES[a] for a in self.nhc.axes],
                    "every_samples": self._nhc_every, "interval_s": self._nhc_interval_s,
                    "R_inflation": self.nhc.inflation(self._nhc_interval_s),
                    "covariance_model": getattr(self.nhc_covariance, "__name__", repr(self.nhc_covariance)),
                    "skips": dict(self.nhc_skips), "config": self.nhc.as_dict(),
                    "adaptive": (self.nhc_covariance.summary() if hasattr(self.nhc_covariance, "summary")
                                 else None)},
        })
        md["aiding"]["not_used"] = "RINS-W, AI-IMU, external position/heading/velocity: not implemented"
        return md


class NhcNavigationPipeline(AidedNavigationPipeline):
    """Raw samples in, NHC-aided navigation outputs out. Same interface as the S1/S2 pipelines."""
    output_header = NHC_HEADER
    output_columns_doc = NHC_COLUMNS_DOC

    def __init__(self, profile, mounting=None, config=None, *, covariance=None, noise_model=None, detector=None,
                 update_sink=None, nhc_covariance=None, period_ns=10_000_000, accel_full_scale_g=2.0,
                 gyro_full_scale_dps=250.0, calibrator=None):
        self.nhc_config = config if config is not None else load_config()
        if not isinstance(self.nhc_config, NhcInsConfig):
            raise TypeError("NhcNavigationPipeline needs an NhcInsConfig (algorithms.nhc_ins.load_config)")
        self._nhc_covariance = nhc_covariance
        if self.nhc_config.nhc_enabled:
            if covariance is False:
                raise ValueError(f"mode {self.nhc_config.mode}: NHC updates need the covariance")
            covariance = True
        super().__init__(profile, mounting, self.nhc_config.aided, covariance=covariance, noise_model=noise_model,
                         detector=detector, update_sink=update_sink, period_ns=period_ns,
                         accel_full_scale_g=accel_full_scale_g, gyro_full_scale_dps=gyro_full_scale_dps,
                         calibrator=calibrator)

    def _make_navigator(self, covariance_factory):
        c = self.nhc_config
        return NhcNavigator(self.config, self.calibrator, covariance_factory, aided=self.aided, nhc=c.nhc,
                            nhc_enabled=c.nhc_enabled, detector=self._detector, noise_model=self.noise_model,
                            update_sink=self._update_sink, nhc_covariance=self._nhc_covariance,
                            zupt_speed_guard_m_s=c.zupt_speed_guard_m_s,
                            zupt_speed_guard_max_s=c.zupt_speed_guard_max_s)

    def metadata(self):
        md = super().metadata()
        md["pipeline"] = ("raw -> calibration.ImuCalibrator -> nhc_ins.NhcNavigator (S1 propagation + S2 detector "
                          "ZUPT/ZARU + S3 NHC error-state updates)")
        md["mode"] = self.nhc_config.mode
        md["nhc_config"] = self.nhc_config.metadata()
        return md
