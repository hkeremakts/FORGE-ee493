"""ZUPT/ZARU error-state INS: the S1 strapdown navigator plus a causal stationary detector and Kalman measurement
updates on the S1 15-state covariance. The same pipeline object serves replay and live operation.

    RawImuSample --ImuCalibrator--> CalibratedImuSample --AidedNavigator--> AidedNavOutput
                                                            |  S1 propagation (unchanged code path)
                                                            |  _after_propagation(): detector -> ZUPT / ZARU
                                                            |  (ErrorStateUpdater) -> injection -> P reset

Propagation is the S1 StrapdownNavigator.update() itself: the nominal state, the integrity policy, the midpoint
mechanization and the covariance propagation are inherited, not copied. The residual biases bg_ins, ba_ins of
NavState are subtracted from the calibrated samples there (w = w_cal - bg_ins, f = f_cal - ba_ins); the calibrator's
startup gyro bias and accelerometer calibration are applied once, upstream, and never again here.

Modes (configs/ins/zupt_zaru_ins.yaml, mode): baseline (no update; the detector still runs and is reported),
zupt, zaru, combined. With both updates disabled the navigation output equals the S1 output bit for bit.
"""
import math

from algorithms.baseline_ins import quaternion as quat
from algorithms.baseline_ins.navigator import NavigationPipeline, StrapdownNavigator
from algorithms.baseline_ins.state import (INTEGRATED_STEPS, OUTPUT_COLUMNS_DOC, OUTPUT_HEADER, NavOutput, Step)

from algorithms.zupt_zaru_ins.config import AidedConfig, load_config
from algorithms.zupt_zaru_ins.detector import STAT_NAMES, StationaryDetector

AIDED_VERSION = "1.0.0"
RAD = 180.0 / math.pi


class AidedNavOutput(NavOutput):
    __slots__ = ("det_state", "det_transition", "det_score", "det_flags", "det_reason", "det_stats",
                 "stationary_s", "zupt", "zaru", "bg_ins", "ba_ins")

    def __init__(self, **kw):
        for name in NavOutput.__slots__ + AidedNavOutput.__slots__:
            setattr(self, name, kw.get(name))

    @property
    def stationary(self):
        return self.det_state == "stationary"

    def as_row(self, decimals=9):
        row = NavOutput.as_row(self, decimals)

        def f(x, d=9):
            return "" if x is None else (f"{x:.{d}g}" if math.isfinite(x) else "nan")
        st = self.det_stats
        row += [self.det_state or "", self.det_transition or "", f(self.det_score, 6), str(self.det_flags or 0),
                self.det_reason or ""]
        if st is None:
            row += [""] * 6
        else:
            row += [f(st[0] * RAD, 6), f(st[1] * RAD, 6), f(st[2], 6), f(st[3], 6), f(st[4], 6), f(st[5], 6)]
        row.append(f(self.stationary_s, 6))
        for res in (self.zupt, self.zaru):
            if res is None:
                row += [""] * 5
            else:
                r = res.residual if res.residual is not None else (math.nan,) * 3
                row += [res.reason, f(res.nis, 6), f(r[0]), f(r[1]), f(r[2])]
        row += [f(x, 9) for x in self.bg_ins] + [f(x, 9) for x in self.ba_ins]
        return row


AIDED_COLUMNS = ("det_state", "det_transition", "det_score", "det_flags", "det_reason",
                 "det_gyro_rms_deg_s", "det_gyro_axis_std_deg_s", "det_accel_norm_dev_m_s2", "det_accel_axis_std_m_s2",
                 "det_motion_energy", "det_accel_change_m_s2", "stationary_duration_s",
                 "zupt_result", "zupt_nis", "zupt_rx_m_s", "zupt_ry_m_s", "zupt_rz_m_s",
                 "zaru_result", "zaru_nis", "zaru_rx_rad_s", "zaru_ry_rad_s", "zaru_rz_rad_s",
                 "bgx_ins_rad_s", "bgy_ins_rad_s", "bgz_ins_rad_s", "bax_ins_m_s2", "bay_ins_m_s2", "baz_ins_m_s2")
AIDED_HEADER = OUTPUT_HEADER + AIDED_COLUMNS
AIDED_COLUMNS_DOC = dict(OUTPUT_COLUMNS_DOC, **{
    "det_*": "stationary detector of this sample (causal window ending here): state stationary|moving, transition "
             "enter|exit, heuristic score (max statistic / entry threshold; NOT a probability), flags "
             "(detector.DetectorFlag), reason (why not or no longer stationary), the five window statistics and the "
             "specific-force change since the stationary entry",
    "zupt_* / zaru_*": "measurement update at this sample: result accepted|recovered|gate|numerical|hard_reset (empty: no "
                       "update), NIS, residual r = z - h (ZUPT: -v_N in m/s; ZARU: mean w_cal - bg_ins in rad/s)",
    "b*_ins": "residual bias estimates subtracted from the calibrated stream AFTER the calibrator (body frame)",
    "w, f": "calibrated body rate and specific force used for this step, after the residual bias estimates of the "
            "previous update"})


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b):
    return (a[0] + float(b[0]), a[1] + float(b[1]), a[2] + float(b[2]))


class AidedNavigator(StrapdownNavigator):
    output_type = AidedNavOutput
    stationary_tilt_only = False
    limit_stop_xy = False
    limit_accel_bias = False

    def __init__(self, config, calibrator, covariance_factory=None, *, aided: AidedConfig, detector=None,
                 noise_model=None, update_sink=None):
        self.aided = aided
        self._detector_injected = detector
        self.noise_model = noise_model
        self.update_sink = update_sink
        self.updater = None
        super().__init__(config, calibrator, covariance_factory)
        if aided.aided and covariance_factory is None:
            raise ValueError("ZUPT/ZARU updates need the error covariance (numpy)")
        period = self.period_ns / 1e9
        self._zupt_every = max(1, int(round(aided.zupt.update_interval_s / period)))
        self._zupt_interval_s = self._zupt_every * period
        self._zaru_n = max(1, int(round(aided.zaru.window_s / period)))
        rec = aided.zupt.recovery_after_s
        self._zupt_recover_n = None if rec is None else max(1, int(math.ceil(rec / self._zupt_interval_s - 1e-9)))

    # --- segment state --------------------------------------------------------------------------------------------

    def _reset_segment(self):
        super()._reset_segment()
        if self._detector_injected is not None:
            self.detector = self._detector_injected
            if hasattr(self.detector, "reset_all"):
                self.detector.reset_all()
        else:
            self.detector = StationaryDetector(self.aided.detector, self.config.gravity_m_s2, self.period_ns,
                                               self.noise_model)
        self.updater = None
        self._det = self._zupt_res = self._zaru_res = None
        self._zupt_count = 0
        self._zupt_gated_run = 0
        self._zaru_sum = [0.0, 0.0, 0.0]
        self._zaru_k = 0
        self.aid_counts = {"zupt_due": 0, "zaru_due": 0, "zupt_accepted": 0, "zaru_accepted": 0,
                           "zupt_rejected": 0, "zaru_rejected": 0, "hard_resets": 0, "psd_violations": 0,
                           "injections": 0, "zupt_recoveries": 0}

    def _start(self, sample):
        out = super()._start(sample)
        if self.covariance is not None:
            from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater
            import numpy as np
            mask = np.ones(15, dtype=bool)
            if self.aided.gyro_bias == "consider":
                mask[9:12] = False
            if self.aided.accel_bias == "consider":
                mask[12:15] = False
            self.updater = ErrorStateUpdater(self.covariance, mask, limit_stop_xy=self.limit_stop_xy,
                                             limit_accel_bias=self.limit_accel_bias)
        init = self.initializer.result
        if (self.aided.detector.norm_reference == "startup" and init is not None and init.succeeded
                and hasattr(self.detector, "set_norm_reference")):
            m = init.accel_mean_body
            self.detector.set_norm_reference(math.sqrt(m[0] * m[0] + m[1] * m[1] + m[2] * m[2]))
        return out

    # --- aiding -----------------------------------------------------------------------------------------------------

    def _after_propagation(self, sample):
        if self._aid(sample):
            s = self.state
            w = _sub(sample.gyro_rad_s, s.bg_ins)
            f = _sub(sample.accel_m_s2, s.ba_ins)
            f_nav, a_nav = self.mech.initial_acceleration(s.q, f)
            self._w_prev, self._a_prev, self._f_nav_prev = w, a_nav, f_nav

    def _aid(self, sample):
        """Detector and the ZUPT / ZARU updates of this sample. Returns True if an error correction was injected
        (the caller then refreshes the propagation memory). Stage S3 (algorithms/nhc_ins) extends this hook."""
        det = self.detector.update(sample)
        self._det = det
        a = self.aided
        injected = False
        if det.stationary:
            if a.zupt_enabled:
                self._zupt_count += 1
                if self._zupt_count >= self._zupt_every:
                    self._zupt_count = 0
                    injected |= self._zupt(sample.t_sensor_ns)
            if a.zaru_enabled:
                w = sample.gyro_rad_s
                self._zaru_sum[0] += w[0]
                self._zaru_sum[1] += w[1]
                self._zaru_sum[2] += w[2]
                self._zaru_k += 1
                if self._zaru_k >= self._zaru_n:
                    injected |= self._zaru(sample.t_sensor_ns)
        else:
            self._zupt_count = self._zupt_every - 1        # first stationary sample triggers a ZUPT
            self._zupt_gated_run = 0
            self._zaru_sum = [0.0, 0.0, 0.0]
            self._zaru_k = 0
        return injected

    def _zupt(self, t_ns):
        import numpy as np
        from algorithms.zupt_zaru_ins.eskf import UpdateResult, zupt_measurement
        z = self.aided.zupt
        self.aid_counts["zupt_due"] += 1
        var = z.sigma_m_s ** 2 * z.inflation(self._zupt_interval_s)
        if z.method == "hard_reset_ablation":
            r = tuple(-x for x in self.state.v)
            self.state.v = (0.0, 0.0, 0.0)
            self.updater.hard_velocity_reset(math.sqrt(var))
            self.aid_counts["hard_resets"] += 1
            res = UpdateResult("zupt", t_ns, True, "hard_reset", r, None, math.nan, None, 3)
            self._record(res, "zupt")
            return True
        meas = zupt_measurement(self.state.v, np.eye(3) * var)
        res, dx = self.updater.update(meas, t_ns, z.gate_chi2, tilt_only=self.stationary_tilt_only)
        if res.reason == "gate":
            self._zupt_gated_run += 1
            if self._zupt_recover_n is not None and self._zupt_gated_run >= self._zupt_recover_n:
                # Divergence recovery (eskf.ErrorStateUpdater.inflate_velocity): the rejected attempt is recorded,
                # the velocity covariance inflated by the residual, and the same measurement retried once.
                self._record(res, "zupt")
                self.updater.inflate_velocity(res.residual)
                self.aid_counts["zupt_recoveries"] += 1
                self._zupt_gated_run = 0
                res, dx = self.updater.update(meas, t_ns, z.gate_chi2, tilt_only=self.stationary_tilt_only)
                res.reason = "recovered" if res.accepted else res.reason
        else:
            self._zupt_gated_run = 0
        self._record(res, "zupt")
        if dx is None:
            return False
        self._inject(dx)
        return True

    def _zaru(self, t_ns):
        import numpy as np
        from algorithms.zupt_zaru_ins.eskf import zaru_measurement
        n = self._zaru_k
        mean = [x / n for x in self._zaru_sum]
        self._zaru_sum = [0.0, 0.0, 0.0]
        self._zaru_k = 0
        self.aid_counts["zaru_due"] += 1
        T = n * self.period_ns / 1e9
        R = self.covariance.Sg / T + np.eye(3) * self.aided.zaru.sigma_floor_rad_s ** 2
        meas = zaru_measurement(mean, self.state.bg_ins, R)
        res, dx = self.updater.update(meas, t_ns, self.aided.zaru.gate_chi2, tilt_only=self.stationary_tilt_only)
        self._record(res, "zaru")
        if dx is None:
            return False
        self._inject(dx)
        return True

    def _record(self, res, kind):
        if kind == "zupt":
            self._zupt_res = res
        else:
            self._zaru_res = res
        self.aid_counts[f"{kind}_{'accepted' if res.accepted else 'rejected'}"] += 1
        if self.update_sink is not None:
            self.update_sink(res)

    def _inject(self, dx):
        s = self.state
        s.p = _add(s.p, dx[0:3])
        s.v = _add(s.v, dx[3:6])
        dth = (float(dx[6]), float(dx[7]), float(dx[8]))
        s.q = quat.normalize(quat.multiply(quat.exp_rotation_vector(dth), s.q))
        s.bg_ins = _add(s.bg_ins, dx[9:12])
        s.ba_ins = _add(s.ba_ins, dx[12:15])
        self.updater.reset(dth)
        self.aid_counts["injections"] += 1
        if not self.updater.check_psd():
            self.aid_counts["psd_violations"] += 1

    # --- output -----------------------------------------------------------------------------------------------------

    def _output(self, sample, step, flags, dt, f_nav, a_nav, w=None, f=None):
        if step == Step.INITIAL:
            self._det = self.detector.update(sample)
        elif step not in INTEGRATED_STEPS:
            self._det = self.detector.invalidate(sample.t_sensor_ns, step)
            self._zupt_count = self._zupt_every - 1
            self._zupt_gated_run = 0
            self._zaru_sum = [0.0, 0.0, 0.0]
            self._zaru_k = 0
        out = super()._output(sample, step, flags, dt, f_nav, a_nav, w, f)
        d = self._det
        if d is not None:
            out.det_state, out.det_transition, out.det_score = d.state, d.transition, d.score
            out.det_flags, out.det_reason, out.det_stats = d.flags, d.reason, d.stats
            out.stationary_s = d.stationary_duration_s
        out.zupt, out.zaru = self._zupt_res, self._zaru_res
        out.bg_ins, out.ba_ins = self.state.bg_ins, self.state.ba_ins
        self._det = self._zupt_res = self._zaru_res = None
        return out

    # --- export -----------------------------------------------------------------------------------------------------

    def metadata(self):
        md = super().metadata()
        a = self.aided
        md.update({
            "aided_navigator_version": AIDED_VERSION,
            "algorithm": "ZUPT/ZARU error-state INS (RESEARCH.md stage S2) on the S1 strapdown propagation",
            "aiding": {"mode": a.mode, "zupt": a.zupt_enabled, "zaru": a.zaru_enabled,
                         "stationary_tilt_only": self.stationary_tilt_only,
                       "zupt_method": a.zupt.method if a.zupt_enabled else None,
                       "zupt_every_samples": self._zupt_every, "zupt_interval_s": self._zupt_interval_s,
                       "zupt_R_inflation": a.zupt.inflation(self._zupt_interval_s),
                       "zaru_window_samples": self._zaru_n,
                       "detector_injected": self._detector_injected is not None,
                       "not_used": "NHC, RINS-W, AI-IMU, external position/heading/velocity: not implemented"},
            "counts_aiding": dict(self.aid_counts),
            "detector": self.detector.metadata(),
            "updates": self.updater.summary() if self.updater is not None else None,
            "aided_config": a.metadata(),
        })
        return md


class AidedNavigationPipeline(NavigationPipeline):
    """Raw samples in, aided navigation outputs out. Same interface as the S1 NavigationPipeline."""
    output_header = AIDED_HEADER
    output_columns_doc = AIDED_COLUMNS_DOC

    def __init__(self, profile, mounting=None, config=None, *, covariance=None, noise_model=None, detector=None,
                 update_sink=None, period_ns=10_000_000, accel_full_scale_g=2.0, gyro_full_scale_dps=250.0,
                 calibrator=None):
        self.aided = config if config is not None else load_config()
        if not isinstance(self.aided, AidedConfig):
            raise TypeError("AidedNavigationPipeline needs an AidedConfig (algorithms.zupt_zaru_ins.load_config)")
        self._detector = detector
        self._update_sink = update_sink
        if self.aided.aided:
            if covariance is False:
                raise ValueError(f"mode {self.aided.mode}: measurement updates need the covariance")
            covariance = True
        elif covariance is None:
            covariance = self.aided.base.covariance_enabled
        super().__init__(profile, mounting, self.aided.base, covariance=covariance, noise_model=noise_model,
                         period_ns=period_ns, accel_full_scale_g=accel_full_scale_g,
                         gyro_full_scale_dps=gyro_full_scale_dps, calibrator=calibrator)

    def _make_navigator(self, covariance_factory):
        return AidedNavigator(self.config, self.calibrator, covariance_factory, aided=self.aided,
                              detector=self._detector, noise_model=self.noise_model, update_sink=self._update_sink)

    def metadata(self):
        md = super().metadata()
        md["pipeline"] = ("raw -> calibration.ImuCalibrator -> zupt_zaru_ins.AidedNavigator (S1 propagation + "
                          "stationary detector + ZUPT/ZARU error-state updates)")
        md["mode"] = self.aided.mode
        return md


STAT_COLUMNS = STAT_NAMES
