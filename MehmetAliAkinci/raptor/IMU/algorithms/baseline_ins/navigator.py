"""The strapdown INS navigator and the raw -> calibrated -> navigation pipeline shared by replay and live operation.

    RawImuSample --ImuCalibrator (profile A/B/C, mounting)--> CalibratedImuSample --StrapdownNavigator--> NavOutput

The navigator consumes only the standardized calibrated stream. It never applies a calibration constant itself.
Navigation runs on the CPU of the Raspberry Pi without numpy; the optional covariance propagation needs numpy.

Timestamp and integrity policy (configs/ins/baseline_ins.yaml, integrity):
  * dt is the difference of the INTEGER sensor timestamps (t_sensor_ns, nominal time base) of the two samples
    actually used, never a FIFO host-read time.
  * A sample is used only if it is valid (finite, unsaturated, usable timestamp) and its calibration is ready.
    Duplicates, backward or irregular timestamps and non-finite values are skipped (state unchanged).
  * A saturated accelerometer sample is skipped; the step across it is bridged like a missing sample.
    A saturated gyroscope sample stops the navigation (INVALID): the rotation during saturation is unknowable.
  * A step longer than one period but not longer than max_integration_gap_s is integrated with the true dt (the
    midpoint/trapezoid rule then interpolates linearly across the missing samples) and the status is latched
    DEGRADED. A longer step is never integrated: the status becomes INVALID and stays so. Later valid samples do
    not restore the lost accuracy; only a new stationary initialization (restart(): a new segment with a new
    origin) resumes navigation.
"""
import math

from calibration.calibrator import READY_STATUSES, ImuCalibrator
from calibration.frames import MountingTransform
from calibration.interface import TS_USABLE

from algorithms.baseline_ins import quaternion as quat
from algorithms.baseline_ins.config import InsConfig
from algorithms.baseline_ins.initialization import COLLECTING, FAILED_INIT, READY, StationaryInitializer
from algorithms.baseline_ins.mechanization import Mechanization
from algorithms.baseline_ins.state import (OUTPUT_COLUMNS_DOC, OUTPUT_HEADER, InsFlag, NavOutput, NavState,
                                           NavStatus, Step)

NAVIGATOR_VERSION = "1.0.0"
NAN3 = (math.nan, math.nan, math.nan)


def numpy_available():
    try:
        import numpy  # noqa: F401
        return True
    except ImportError:
        return False


class StrapdownNavigator:
    """Classical unaided strapdown INS on a CalibratedImuSample stream.

    Extension points for later stages (not used here): residual bias corrections in NavState (bg_ins, ba_ins), the
    error covariance object (self.covariance) and _after_propagation(), where a stage-2 filter can add a
    measurement update. In this baseline _after_propagation() does nothing. output_type is the per-sample record
    class (a subclass may extend NavOutput with more columns)."""

    output_type = NavOutput

    def __init__(self, config: InsConfig, calibrator: ImuCalibrator, covariance_factory=None):
        if abs(config.gravity_m_s2 - calibrator.profile.gravity_m_s2) > 1e-9:
            raise ValueError(f"INS gravity {config.gravity_m_s2} differs from the calibration profile's "
                             f"{calibrator.profile.gravity_m_s2}")
        self.config = config
        self.calibrator = calibrator
        self.period_ns = calibrator.period_ns
        self.max_gap_ns = int(round(config.max_integration_gap_s * 1e9))
        self.mech = Mechanization(config.gravity_m_s2, coning=config.coning_correction)
        self.covariance_factory = covariance_factory
        self.segment = 0
        self._reset_segment()

    # --- segment state --------------------------------------------------------------------------------------------

    def _reset_segment(self):
        self.status = NavStatus.INITIALIZING
        self.initializer = StationaryInitializer(self.calibrator, self.config)
        self.state = None
        self.t0_ns = None
        self.covariance = None
        self._w_prev = self._a_prev = self._f_nav_prev = None
        self._last_input_used = False
        self._yaw = quat.AngleUnwrapper()
        self.invalid_reason = None
        self.counts = {"inputs_before_navigation": 0, "inputs_navigation": 0, "integrated_steps": 0,
                       "bridged_steps": 0, "bridged_missing_periods": 0, "skipped": 0, "rejected_gap": 0,
                       "halted": 0, "accel_saturated": 0, "gyro_saturated": 0, "non_finite": 0,
                       "timestamp_invalid": 0, "not_ready": 0, "dt_mismatch": 0}
        self.max_dt_ns = 0

    def restart(self):
        """Start a new navigation segment. The caller must also restart the calibrator session
        (NavigationPipeline.restart() does both): the robot must be stationary for a new startup window."""
        self.segment += 1
        self._reset_segment()

    @property
    def navigating(self):
        return self.status in (NavStatus.OK, NavStatus.DEGRADED)

    # --- processing -----------------------------------------------------------------------------------------------

    def update(self, sample):
        """Process one calibrated sample. Returns a NavOutput once navigation has started, else None."""
        if self.status in (NavStatus.INITIALIZING, NavStatus.INIT_FAILED):
            self.counts["inputs_before_navigation"] += 1
            if self.status == NavStatus.INIT_FAILED:
                return None
            if self.initializer.result is None:
                decision = self.initializer.add(sample)
                if decision == COLLECTING:
                    return None
                if decision == FAILED_INIT:
                    self.status = NavStatus.INIT_FAILED
                    return None
            # Initialized: the first READY sample is the first navigation epoch.
            if not sample.ready:
                return None
            self.counts["inputs_before_navigation"] -= 1
            return self._start(sample)
        self.counts["inputs_navigation"] += 1
        if self.status == NavStatus.INVALID:
            self.counts["halted"] += 1
            return self._output(sample, Step.HALTED, 0, None, NAN3, NAN3)

        flags = self._sample_flags(sample)
        if flags & InsFlag.GYRO_SATURATED:
            self._invalidate("gyro_saturation")
            self.counts["skipped"] += 1
            self._last_input_used = False
            return self._output(sample, Step.SKIPPED, flags | InsFlag.SAMPLE_SKIPPED, None, NAN3, NAN3)
        if flags:
            self.counts["skipped"] += 1
            self._last_input_used = False
            return self._output(sample, Step.SKIPPED, flags | InsFlag.SAMPLE_SKIPPED, None, NAN3, NAN3)

        dt_ns = sample.t_sensor_ns - self.state.t_ns
        if dt_ns <= 0:
            self.counts["skipped"] += 1
            self.counts["timestamp_invalid"] += 1
            self._last_input_used = False
            return self._output(sample, Step.SKIPPED, InsFlag.SAMPLE_SKIPPED | InsFlag.TIMESTAMP_INVALID, None,
                                NAN3, NAN3)
        if dt_ns > self.max_gap_ns:
            self._invalidate(f"gap_too_large ({dt_ns / 1e6:.1f} ms > {self.max_gap_ns / 1e6:.1f} ms)")
            self.counts["rejected_gap"] += 1
            self._last_input_used = False
            return self._output(sample, Step.REJECTED_GAP, InsFlag.GAP_TOO_LARGE, dt_ns / 1e9, NAN3, NAN3)
        step = Step.PROPAGATED
        if dt_ns != self.period_ns:
            flags |= InsFlag.GAP_BRIDGED
            step = Step.PROPAGATED_GAP
            self.counts["bridged_steps"] += 1
            self.counts["bridged_missing_periods"] += max(0, round(dt_ns / self.period_ns) - 1)
            if self.status == NavStatus.OK:
                self.status = NavStatus.DEGRADED
        dt = dt_ns / 1e9
        if self._last_input_used and sample.dt_s is not None and abs(sample.dt_s - dt) > 1e-9:
            flags |= InsFlag.DT_MISMATCH
            self.counts["dt_mismatch"] += 1
        self.max_dt_ns = max(self.max_dt_ns, dt_ns)

        f_nav, a_nav, w, f = self._propagate(sample, dt)
        self._last_input_used = True
        self.counts["integrated_steps"] += 1
        self._after_propagation(sample)
        return self._output(sample, step, flags, dt, f_nav, a_nav, w, f)

    def _propagate(self, sample, dt):
        """Strapdown mechanization (and error covariance) over one accepted sample; updates self.state.
        Returns (f_nav, a_nav, w, f). The integrity, gap and initialization policy above is shared; the IMU stage
        S5 (algorithms.ai_imu) replaces only this step with the upstream invariant EKF."""
        s = self.state
        w = _sub(sample.gyro_rad_s, s.bg_ins)
        f = _sub(sample.accel_m_s2, s.ba_ins)
        q_prev = s.q
        p, v, q, f_nav, a_nav = self.mech.propagate(s.p, s.v, s.q, self._a_prev, self._w_prev, w, f, dt)
        if self.covariance is not None:
            q_mid = quat.normalize((q_prev[0] + q[0], q_prev[1] + q[1], q_prev[2] + q[2], q_prev[3] + q[3]))
            f_mid = tuple(0.5 * (a + b) for a, b in zip(self._f_nav_prev, f_nav))
            self.covariance.propagate(quat.to_matrix(q_mid), f_mid, dt)
        s.t_ns, s.p, s.v, s.q = sample.t_sensor_ns, p, v, q
        self._w_prev, self._a_prev, self._f_nav_prev = w, a_nav, f_nav
        return f_nav, a_nav, w, f

    def _after_propagation(self, sample):
        """Hook for later stages (stationary detection, ZUPT, ZARU, NHC). Intentionally empty in the baseline."""

    def _sample_flags(self, sample):
        q = sample.quality
        flags = 0
        if not q.finite:
            flags |= InsFlag.NON_FINITE
            self.counts["non_finite"] += 1
        if any(q.accel_saturated):
            flags |= InsFlag.ACCEL_SATURATED
            self.counts["accel_saturated"] += 1
        if any(q.gyro_saturated):
            flags |= InsFlag.GYRO_SATURATED
            self.counts["gyro_saturated"] += 1
        if q.timestamp not in TS_USABLE or sample.t_sensor_ns is None:
            flags |= InsFlag.TIMESTAMP_INVALID
            self.counts["timestamp_invalid"] += 1
        if sample.calibration_status not in READY_STATUSES:
            flags |= InsFlag.NOT_READY
            self.counts["not_ready"] += 1
        return flags

    def _invalidate(self, reason):
        if self.status != NavStatus.INVALID:
            self.status = NavStatus.INVALID
            self.invalid_reason = reason

    def _start(self, sample):
        init = self.initializer.result
        cfg = self.config
        self.state = NavState(sample.t_sensor_ns, cfg.initial_position_m, cfg.initial_velocity_m_s, init.q0)
        self.t0_ns = sample.t_sensor_ns
        self.status = NavStatus.OK
        w, f = tuple(sample.gyro_rad_s), tuple(sample.accel_m_s2)
        f_nav, a_nav = self.mech.initial_acceleration(init.q0, f)
        self._w_prev, self._a_prev, self._f_nav_prev = w, a_nav, f_nav
        self._last_input_used = True
        if self.covariance_factory is not None:
            self.covariance = self.covariance_factory(self, init)
        self.counts["inputs_navigation"] += 1
        return self._output(sample, Step.INITIAL, 0, None, f_nav, a_nav, w, f)

    def _output(self, sample, step, flags, dt, f_nav, a_nav, w=None, f=None):
        s = self.state
        euler = quat.to_euler(s.q)
        if step in (Step.INITIAL, Step.PROPAGATED, Step.PROPAGATED_GAP):
            yaw_u = self._yaw.update(euler[2])
        else:
            yaw_u = self._yaw.value if self._yaw.value is not None else euler[2]
        t = sample.t_sensor_ns
        return self.output_type(sample_id=sample.sample_id, t_sensor_ns=t, t_host_ns=sample.t_host_ns,
                         elapsed_s=(t - self.t0_ns) / 1e9 if t is not None else math.nan, dt_s=dt, step=step,
                         status=self.status, segment=self.segment, p=s.p, v=s.v, q=s.q, euler=euler,
                         yaw_unwrapped=yaw_u, gyro=w if w is not None else tuple(sample.gyro_rad_s),
                         accel=f if f is not None else tuple(sample.accel_m_s2), f_nav=f_nav, a_nav=a_nav,
                         calib_flags=sample.quality.flags(), ins_flags=flags,
                         calibration_status=sample.calibration_status,
                         sigma=self.covariance.sigma_summary() if self.covariance is not None else None)

    # --- export ---------------------------------------------------------------------------------------------------

    def metadata(self):
        init = self.initializer.result
        return {
            "navigator_version": NAVIGATOR_VERSION,
            "algorithm": "classical unaided quaternion strapdown INS (RESEARCH.md stage S1)",
            "aiding": "none: no ZUPT, ZARU, NHC, external position, heading or velocity measurement",
            "segment": self.segment, "status": self.status, "invalid_reason": self.invalid_reason,
            "initialization": init.as_dict() if init else None,
            "t0_sensor_ns": self.t0_ns,
            "final_state": self.state.as_dict() if self.state else None,
            "counts": dict(self.counts),
            "max_integration_step_s": self.max_dt_ns / 1e9,
            "covariance": (dict(self.covariance.metadata(), health=self.covariance.health())
                           if self.covariance is not None else {"enabled": False}),
            "config": self.config.metadata(),
            "conventions": CONVENTIONS,
        }


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


CONVENTIONS = {
    "navigation_frame": "N: local level, right-handed, z up (against gravity); x/y horizontal with an arbitrary yaw "
                        "fixed at initialization (yaw = 0 by default); origin = body position at the first epoch",
    "body_frame": "B: RAPTOR body, x forward, y left, z up (FLU, ROS REP 103), reached from the sensor frame through "
                  "the mounting transform of the calibration module",
    "sensor_frame": "S: MPU6500 axes as printed on the board (sensor_raw / sensor_cal)",
    "sensor_to_body": "v_B = R_body_sensor v_S (calibration.frames.MountingTransform); default assumed identity, "
                      "NOT verified on the robot",
    "body_to_navigation": "v_N = R(q_nav_body) v_B",
    "quaternion": "Hamilton product, scalar first (w, x, y, z), active rotation; q_nav_body(t+dt) = q (x) exp(theta), "
                  "theta = body-frame rotation vector",
    "gravity": "g_N = (0, 0, -g), g = 9.80665 m/s^2; the accelerometer measures specific force f = a - g, which "
               "points UP at rest (about (0, 0, +g) in N); a_N = R f_B + g_N",
    "euler": "Z-Y-X: R = Rz(yaw) Ry(pitch) Rx(roll); for display and evaluation only; roll, yaw in (-180, 180] deg, "
             "pitch in [-90, 90] deg, yaw_unwrapped continuous",
    "time": "integration on t_sensor_ns (nominal sensor time base, 10 ms per sample); t_host_ns is a FIFO read time "
            "and is never used as dt",
}


class NavigationPipeline:
    """Raw samples in, navigation outputs out. The same object serves offline replay and live operation."""

    def __init__(self, profile, mounting=None, config=None, *, covariance=None, noise_model=None,
                 period_ns=10_000_000, accel_full_scale_g=2.0, gyro_full_scale_dps=250.0, calibrator=None):
        from algorithms.baseline_ins.config import load_config
        self.config = config or load_config()
        if mounting is None:
            mounting = load_default_mounting()
        self.mounting = mounting
        self.calibrator = calibrator or ImuCalibrator(profile, mounting, period_ns=period_ns,
                                                      accel_full_scale_g=accel_full_scale_g,
                                                      gyro_full_scale_dps=gyro_full_scale_dps)
        if self.calibrator.mounting is None:
            raise ValueError("the INS needs a sensor-to-body mounting transform (use the assumed identity explicitly)")
        use_cov = self.config.covariance_enabled if covariance is None else bool(covariance)
        self.covariance_requested = use_cov
        self.noise_model = None
        factory = None
        if use_cov:
            if not numpy_available():
                raise RuntimeError("covariance propagation needs numpy; disable it (navigation-only mode) on the Pi")
            from calibration.noise import NoiseModel
            self.noise_model = noise_model or NoiseModel.load(self.config.noise_model_file())
            factory = self._make_covariance
        self.navigator = self._make_navigator(factory)

    output_header = OUTPUT_HEADER
    output_columns_doc = OUTPUT_COLUMNS_DOC

    def _make_navigator(self, covariance_factory):
        """The navigator of this pipeline (a later stage overrides this to insert its own navigator)."""
        return StrapdownNavigator(self.config, self.calibrator, covariance_factory)

    @classmethod
    def for_recording(cls, metadata, profile, mounting=None, config=None, **kw):
        """Pipeline with the sensor ranges and period of a recording (calibration.replay.make_calibrator)."""
        from calibration.replay import make_calibrator
        mounting = mounting or load_default_mounting()
        cal = make_calibrator(profile, metadata, mounting)
        return cls(profile, mounting, config, calibrator=cal, **kw)

    def _make_covariance(self, navigator, init):
        from algorithms.baseline_ins.covariance import ErrorStateCovariance
        nm = self.noise_model
        status = self.calibrator.profile.status
        sig = self.config.initial_bias_sigmas[status]
        bg0 = (nm.recommended_value("gyro_initial_bias_sigma_rad_s") if sig.gyro_bias_sigma_rad_s is None
               else (sig.gyro_bias_sigma_rad_s,) * 3)
        ba0 = (nm.recommended_value("accel_initial_bias_sigma_m_s2") if sig.accel_bias_sigma_m_s2 is None
               else (sig.accel_bias_sigma_m_s2,) * 3)
        kg = nm.recommended_value("gyro_bias_random_walk_K_rad_s_per_sqrt_s")
        ka = nm.recommended_value("accel_bias_random_walk_K_m_s2_per_sqrt_s")
        cov = ErrorStateCovariance(nm.gyro_N, nm.accel_N, kg, ka, R_body_sensor=self.mounting.R)
        g = self.config.gravity_m_s2
        P0 = cov.initial_covariance(quat.to_matrix(init.q0), g, self.config.initial_velocity_sigma_m_s, bg0, ba0,
                                    init.leveling_noise_sigma_rad(g))
        cov.initialize(P0)
        cov.initial_sigmas = {"gyro_bias_rad_s": list(bg0), "accel_bias_m_s2": list(ba0),
                              "velocity_m_s": self.config.initial_velocity_sigma_m_s,
                              "leveling_noise_rad": init.leveling_noise_sigma_rad(g),
                              "profile_status": status}
        return cov

    def process(self, raw):
        return self.navigator.update(self.calibrator.process(raw))

    def process_calibrated(self, sample):
        return self.navigator.update(sample)

    def finish(self):
        """End of a finite stream: close a startup window that is still open."""
        if self.navigator.status == NavStatus.INITIALIZING:
            if self.calibrator.profile.requires_startup_bias:
                self.calibrator.finish_startup()
                if self.navigator.initializer.result is None:
                    from algorithms.baseline_ins.initialization import InitializationResult, SOURCE_CALIBRATOR
                    startup = self.calibrator.startup_result
                    self.navigator.initializer.result = InitializationResult(
                        False, SOURCE_CALIBRATOR, ["stream_ended_before_first_navigation_epoch"] +
                        (list(startup.reasons) if startup and not startup.succeeded else []), startup=startup)
                    self.navigator.status = NavStatus.INIT_FAILED
            else:
                if self.navigator.initializer.finish() is not None and not self.navigator.initializer.result.succeeded:
                    self.navigator.status = NavStatus.INIT_FAILED

    def restart(self):
        """New stationary initialization: new calibrator session (new startup bias) and a new navigation segment."""
        self.calibrator.reset_session()
        self.navigator.restart()

    @property
    def status(self):
        return self.navigator.status

    def metadata(self):
        md = {"pipeline": "raw -> calibration.ImuCalibrator -> baseline_ins.StrapdownNavigator",
              "calibration": self.calibrator.metadata(), "navigation": self.navigator.metadata(),
              "covariance_enabled": self.covariance_requested}
        if self.navigator.covariance is not None:
            md["navigation"]["covariance"]["initial_sigmas"] = getattr(self.navigator.covariance, "initial_sigmas", None)
            md["noise_model"] = self.noise_model.summary()
        if self.calibrator.profile.status == "baseline":
            md["profile_note"] = ("Profile A (raw baseline): uncorrected measurements, for comparison only; not a "
                                  "navigation configuration.")
        elif self.calibrator.profile.status == "experimental":
            md["profile_note"] = "Profile C (experimental gyro scale): loaded with explicit experimental authorization."
        return md


def load_default_mounting():
    """The ASSUMED identity sensor-to-body mounting (configs/mounting/assumed_identity.yaml, status assumed)."""
    return load_mounting(None)


def load_mounting(name=None):
    """Mounting by id (file in configs/mounting) or path; None = the assumed identity. The recorded source path is
    made relative to the IMU folder (no machine-specific absolute paths in session metadata)."""
    from pathlib import Path
    from algorithms.baseline_ins.config import IMU_ROOT, display_path
    path = Path(name or "assumed_identity")
    if not path.suffix:
        path = IMU_ROOT / "configs" / "mounting" / f"{path.name}.yaml"
    mounting = MountingTransform.load(path)
    mounting.source = display_path(path)
    return mounting
