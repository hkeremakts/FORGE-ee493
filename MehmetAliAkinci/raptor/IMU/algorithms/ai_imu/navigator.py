"""AI-IMU dead reckoning (stage S5): the upstream invariant EKF behind the S1 front end.

    RawImuSample --ImuCalibrator (profile, mounting)--> CalibratedImuSample --AiImuNavigator--> AiImuNavOutput

Reused unchanged from S1 (algorithms.baseline_ins.navigator.StrapdownNavigator): stationary initialization (leveling,
yaw 0, calibrator startup gyro bias), the timestamp / gap / saturation / non-finite policy, segments, outputs and
replay / live plumbing. Only the per-sample propagation is replaced (StrapdownNavigator._propagate):

    upstream NUMPYIEKF.propagate(u, dt) -> pseudo-measurement covariance (fixed, or causal network) ->
    upstream NUMPYIEKF.update (lateral and vertical body velocity of the constraint point = 0) ->
    periodic SVD re-orthonormalization of Rot and Rot_c_i (upstream schedule) -> covariance health check

Frames: the upstream "IMU" frame is the RAPTOR body frame B (the calibrated samples are already rotated by the
mounting transform); the upstream "car" frame is B rotated by the residual mounting rotation Rot_c_i (identity at
start) and shifted by the lever arm, t_c_i = -l with l = constraint point - IMU (body frame). Navigation frame and
gravity as in S1 (z up, g_N = (0, 0, -g)). The output attitude q is that of B (as S1-S3), the output velocity is the
IMU velocity in N.

Error convention: the IEKF covariance P (21 states: rotation, velocity, position, gyro bias, accel bias, mounting
rotation, lever arm) is right-invariant (Rot_true = exp(xi_R) Rot, v_true ~ v + xi_R x v + xi_v, ...). For the S1
output columns and the consistency evaluation it is mapped to the S1 15-state convention (dp, dv true - estimate,
dtheta global, bias errors): dp = xi_p - [p]x xi_R, dv = xi_v - [v]x xi_R.
"""
import math

import numpy as np

from algorithms.baseline_ins import quaternion as quat
from algorithms.baseline_ins.navigator import NavigationPipeline, StrapdownNavigator
from algorithms.baseline_ins.state import OUTPUT_COLUMNS_DOC, OUTPUT_HEADER, NavOutput
from algorithms.ai_imu import upstream
from algorithms.ai_imu.config import AiImuConfig, load_config
from algorithms.ai_imu.model import ModelBundle, ModelError, parameter_class

NAVIGATOR_VERSION = "0.1.0"
DEG = 180.0 / math.pi
AI_COLUMNS = ("meas_var_lat_m2_s2", "meas_var_up_m2_s2", "bgx_ins_rad_s", "bgy_ins_rad_s", "bgz_ins_rad_s",
              "bax_ins_m_s2", "bay_ins_m_s2", "baz_ins_m_s2", "mount_rx_deg", "mount_ry_deg", "mount_rz_deg",
              "lever_x_m", "lever_y_m", "lever_z_m")
AI_HEADER = OUTPUT_HEADER + AI_COLUMNS
AI_COLUMNS_DOC = dict(OUTPUT_COLUMNS_DOC, **{
    "meas_var_*": "pseudo-measurement variance of the lateral / vertical body velocity used at this sample "
                  "((m/s)^2; fixed mode: configuration value; learned mode: causal network output)",
    "b*_ins": "IEKF residual bias estimates (body frame) on top of the calibrator output",
    "mount_r*": "estimated residual mounting rotation Rot_c_i as a rotation vector (deg)",
    "lever_*": "estimated -t_c_i, i.e. constraint point - IMU in the body frame (m)",
    "w, f": "calibrated body rate and specific force of this sample BEFORE the IEKF bias estimates (the IEKF "
            "subtracts its own estimates internally)"})


class AiImuNavOutput(NavOutput):
    __slots__ = ("meas_var", "bg_ins", "ba_ins", "mount_rotvec", "lever")

    def __init__(self, **kw):
        for name in NavOutput.__slots__ + AiImuNavOutput.__slots__:
            setattr(self, name, kw.get(name))

    def as_row(self, decimals=9):
        row = NavOutput.as_row(self, decimals)

        def f(x, d=9):
            return "" if x is None else (f"{x:.{d}g}" if math.isfinite(x) else "nan")
        for vec, n, scale in ((self.meas_var, 2, 1.0), (self.bg_ins, 3, 1.0), (self.ba_ins, 3, 1.0),
                              (self.mount_rotvec, 3, DEG), (self.lever, 3, 1.0)):
            row += [""] * n if vec is None else [f(x * scale) for x in vec]
        return row


def mapping_15(p, v):
    """T (15 x 21): S1 error state [dp, dv, dtheta, dbg, dba] from the right-invariant IEKF error."""
    from algorithms.baseline_ins.covariance import skew
    T = np.zeros((15, 21))
    T[0:3, 6:9] = np.eye(3)
    T[0:3, 0:3] = -skew(p)
    T[3:6, 3:6] = np.eye(3)
    T[3:6, 0:3] = -skew(v)
    T[6:9, 0:3] = np.eye(3)
    T[9:15, 9:15] = np.eye(6)
    return T


class IekfCovariance:
    """S1 covariance interface (P, sigma_summary, health, metadata) over the IEKF state of an AiImuNavigator."""

    def __init__(self, nav):
        self.nav = nav
        self.max_asymmetry = 0.0
        self.min_eig_relative = math.inf
        self.checks = 0
        self.failures = []

    @property
    def P21(self):
        return self.nav.P

    @property
    def P(self):
        T = mapping_15(self.nav.x[2], self.nav.x[1])
        return T @ self.nav.P @ T.T

    def sigma_summary(self):
        d = np.sqrt(np.clip(np.diag(self.P), 0.0, None))
        d[6:12] *= DEG
        return d.tolist()

    def check(self, max_rel_asym):
        """Periodic numerical check of the 21-state P: finite, symmetric, positive semidefinite."""
        P = self.nav.P
        self.checks += 1
        if not np.all(np.isfinite(P)):
            self.failures.append("non_finite")
            return False
        scale = float(np.max(np.abs(P))) or 1.0
        asym = float(np.max(np.abs(P - P.T))) / scale
        self.max_asymmetry = max(self.max_asymmetry, asym)
        eig = np.linalg.eigvalsh(0.5 * (P + P.T))
        rel = float(eig.min() / max(eig.max(), 1e-300))
        self.min_eig_relative = min(self.min_eig_relative, rel)
        ok = asym <= max_rel_asym and eig.min() >= -1e-12 * eig.max()
        if not ok:
            self.failures.append(f"asym {asym:.2e} min_eig_rel {rel:.2e}")
        return ok

    def health(self):
        P = self.nav.P
        finite = bool(np.all(np.isfinite(P)))
        eig = np.linalg.eigvalsh(0.5 * (P + P.T)) if finite else np.array([np.nan])
        return {"finite": finite, "checks": self.checks, "failures": self.failures[:20],
                "max_relative_asymmetry": self.max_asymmetry,
                "min_eigenvalue_relative_checked": None if math.isinf(self.min_eig_relative)
                else self.min_eig_relative,
                "final_min_eigenvalue": float(eig.min()), "final_max_eigenvalue": float(eig.max())}

    def metadata(self):
        return {"model": "upstream AI-IMU IEKF, 21 states (rotation, velocity, position, gyro bias, accel bias, "
                         "mounting rotation, lever arm); right-invariant error",
                "sigma_columns": "mapped to the S1 15-state convention (dp, dv, dtheta, dbg, dba)",
                "discretization": "upstream: Phi = I + F dt + (F dt)^2/2 + (F dt)^3/6, Qd = (G dt) Q (G dt)^T",
                "measurement_update": "upstream: lateral + vertical body velocity of the constraint point = 0 at every "
                                      "accepted sample; Joseph form; symmetrized"}


class AiImuNavigator(StrapdownNavigator):
    output_type = AiImuNavOutput

    def __init__(self, config, calibrator, *, ai: AiImuConfig, values, network=None, model_info=None):
        super().__init__(config, calibrator, None)
        self.ai = ai
        self.values = dict(values)
        self.filter = upstream.numpy_iekf()(parameter_class=parameter_class(values))
        self.network = network
        self.model_info = model_info
        self.x = None
        self.P = None
        self.meas_var = None
        self.i = 0
        self.health_failures = 0

    def _start(self, sample):
        out = super()._start(sample)
        s = self.state
        f = self.filter
        self.x = (quat.to_matrix(s.q), np.array(s.v, dtype=float), np.array(s.p, dtype=float), np.zeros(3),
                  np.zeros(3), np.eye(3), -np.array(self.ai.lever_arm_m, dtype=float))
        self.x = (np.array(self.x[0], dtype=float),) + self.x[1:]
        self.P = f.init_covariance()
        self.covariance = IekfCovariance(self)
        self.i = 0
        if self.network is not None:
            self.network.reset()
        self.meas_var = self._measurement_variance(sample)
        out.sigma = self.covariance.sigma_summary()
        self._fill(out)
        return out

    def _measurement_variance(self, sample):
        if self.network is None:
            return np.array([self.values["cov_lat"], self.values["cov_up"]])
        return self.network.step(np.asarray(sample.gyro_rad_s, dtype=float), np.asarray(sample.accel_m_s2, dtype=float))

    def _propagate(self, sample, dt):
        f = self.filter
        u = np.array(tuple(sample.gyro_rad_s) + tuple(sample.accel_m_s2), dtype=float)
        Rot, v, p, bw, ba, Rci, tci = self.x
        Rot, v, p, bw, ba, Rci, tci, P = f.propagate(Rot, v, p, bw, ba, Rci, tci, self.P, u, dt)
        self.meas_var = self._measurement_variance(sample)
        Rot, v, p, bw, ba, Rci, tci, P = f.update(Rot, v, p, bw, ba, Rci, tci, P, u, self.i, self.meas_var)
        self.i += 1
        if self.i % self.ai.numerics.normalize_rotation_every == 0:
            Rot = f.normalize_rot(Rot)
        if self.i % self.ai.numerics.normalize_mounting_every == 0:
            Rci = f.normalize_rot(Rci)
        self.x, self.P = (Rot, v, p, bw, ba, Rci, tci), P
        if self.i % self.ai.numerics.health_check_every == 0:
            if not self.covariance.check(self.ai.numerics.max_relative_asymmetry):
                self.health_failures += 1
            if not (np.all(np.isfinite(Rot)) and np.all(np.isfinite(v)) and np.all(np.isfinite(p))):
                self._invalidate("ai_imu_state_not_finite")
        s = self.state
        s.t_ns = sample.t_sensor_ns
        s.p, s.v = tuple(p.tolist()), tuple(v.tolist())
        s.q = quat.normalize(quat.from_matrix(Rot.tolist()))
        s.bg_ins, s.ba_ins = tuple(bw.tolist()), tuple(ba.tolist())
        f_nav = tuple((Rot @ (u[3:6] - ba)).tolist())
        g = self.values["g"]
        a_nav = tuple(fn + gn for fn, gn in zip(f_nav, g))
        return f_nav, a_nav, tuple(sample.gyro_rad_s), tuple(sample.accel_m_s2)

    def _output(self, sample, step, flags, dt, f_nav, a_nav, w=None, f=None):
        out = super()._output(sample, step, flags, dt, f_nav, a_nav, w, f)
        self._fill(out)
        return out

    def _fill(self, out):
        if self.x is None:
            return
        _, _, _, bw, ba, Rci, tci = self.x
        out.meas_var = tuple(float(x) for x in self.meas_var) if self.meas_var is not None else None
        out.bg_ins, out.ba_ins = tuple(bw.tolist()), tuple(ba.tolist())
        out.mount_rotvec = tuple(quat.log_rotation_vector(quat.from_matrix(Rci.tolist())))
        out.lever = tuple((-tci).tolist())

    def metadata(self):
        md = super().metadata()
        md.update({
            "navigator_version": NAVIGATOR_VERSION,
            "algorithm": "AI-IMU dead reckoning (RESEARCH.md stage S5): upstream invariant EKF (Brossard et al. 2020) "
                         "with lateral / vertical body-velocity pseudo-measurements",
            "aiding": "pseudo-measurements only (no external position, heading or velocity measurement)",
            "mode": self.ai.mode, "model": self.model_info,
            "upstream": upstream.provenance(), "upstream_parameters": _jsonable(self.values),
            "ai_imu_steps": self.i, "covariance_health_failures": self.health_failures,
            "final_iekf_state": None if self.x is None else {
                "gyro_bias_rad_s": self.x[3].tolist(), "accel_bias_m_s2": self.x[4].tolist(),
                "mounting_rotvec_deg": [a * DEG for a in quat.log_rotation_vector(quat.from_matrix(
                    self.x[5].tolist()))],
                "lever_arm_m": (-self.x[6]).tolist()},
            "ai_config": self.ai.metadata()})
        return md


def _jsonable(values):
    return {k: (list(v) if isinstance(v, (tuple, list, np.ndarray)) else v) for k, v in values.items()}


class AiImuNavigationPipeline(NavigationPipeline):
    """Raw samples in, AI-IMU navigation out; same interface as the S1-S3 pipelines (replay, live, benchmarks).

    config: AiImuConfig (default configs/ins/ai_imu.yaml). model: a ModelBundle for the learned mode (default: the
    bundle at config.model). covariance: accepted for interface compatibility; the IEKF always carries P."""
    output_header = AI_HEADER
    output_columns_doc = AI_COLUMNS_DOC

    def __init__(self, profile, mounting=None, config=None, *, model=None, covariance=None, noise_model=None,
                 **kw):
        self.ai = config if config is not None else load_config()
        if not isinstance(self.ai, AiImuConfig):
            raise TypeError("AiImuNavigationPipeline needs an AiImuConfig (algorithms.ai_imu.load_config)")
        self._model = model
        self._noise_model_arg = noise_model
        super().__init__(profile, mounting, self.ai.ins, covariance=False, **kw)
        self.covariance_requested = True

    def _make_navigator(self, covariance_factory):
        from calibration.noise import NoiseModel
        self.noise_model = self._noise_model_arg or NoiseModel.load(self.ai.ins.noise_model_file())
        rate = 1e9 / self.calibrator.period_ns
        values = self.ai.upstream_values(self.noise_model, self.calibrator.profile.status, rate)
        network = model_info = None
        if self.ai.learned:
            bundle = self._model or ModelBundle.load(self.ai.model_dir())
            check_compatibility(bundle, rate, self.ai.ins.gravity_m_s2)
            values = bundle.upstream_values(values)
            network = bundle.network()
            model_info = {"model_id": bundle.model_id, "path": str(bundle.path) if bundle.path else None,
                          "weights_sha256": bundle.card.get("weights_sha256"), "causal": bundle.card.get("causal")}
        self.model = self._model
        return AiImuNavigator(self.config, self.calibrator, ai=self.ai, values=values, network=network,
                              model_info=model_info)

    def metadata(self):
        md = super().metadata()
        md["pipeline"] = "raw -> calibration.ImuCalibrator -> ai_imu.AiImuNavigator (upstream NUMPYIEKF)"
        return md


def check_compatibility(bundle, rate_hz, gravity):
    card = bundle.card
    if abs(float(card.get("rate_hz", rate_hz)) - rate_hz) > 1e-6:
        raise ModelError(f"model {bundle.model_id} trained at {card.get('rate_hz')} Hz, stream is {rate_hz} Hz")
    g = card.get("base_parameters", {}).get("g")
    if g is not None and abs(abs(g[2]) - gravity) > 1e-6:
        raise ModelError(f"model {bundle.model_id} gravity {g} differs from {gravity}")
    if card.get("input") not in (None, "calibrated_body_gyro_accel_si"):
        raise ModelError(f"model {bundle.model_id} input {card.get('input')!r} is not the calibrated body stream")
