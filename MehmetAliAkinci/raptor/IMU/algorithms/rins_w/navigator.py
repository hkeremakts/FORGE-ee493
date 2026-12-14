"""RINS-W pipeline: raw MPU6500 samples -> calibration.ImuCalibrator (profile, startup gyro bias, mounting, timestamps)
-> zero-velocity detector (trained IMUNet or the labelled heuristic fallback) -> upstream invariant EKF (StreamingIEKF).
One object serves offline replay and (simulated) live operation; process() is causal (sample k uses samples <= k).

Sequence per segment:
  1. samples before the calibrator is ready (profile B: 30 s stationary startup window) -> None
  2. the next N_init ready samples are buffered -> upstream init_bias (attitude, gyro/accel bias, P) -> None
  3. every later ready sample -> one upstream propagate + update -> RinsWOutput
Unusable samples (saturated, non-finite, bad timestamp) are skipped and counted; the detector window is reset. A step
longer than timing.max_bridge_s is propagated over the real interval and flagged DEGRADED.
"""
import math

import torch

from algorithms.baseline_ins import quaternion as quat
from algorithms.baseline_ins.navigator import load_default_mounting
from algorithms.rins_w.config import RinsWConfig, load_config
from algorithms.rins_w.detector import (SOURCE_HEURISTIC, HeuristicZuptDetector, ImuNetZuptDetector,
                                        load_trained_detector)
from algorithms.rins_w.filter import StreamingIEKF, p0_from_noise_model, q_from_noise_model
from algorithms.rins_w.upstream.networks import BBBNet
from calibration import ImuCalibrator

RINS_W_VERSION = "0.1.0"
UPSTREAM_COMMIT = "35fa92c14e8e5076ed9f0c9b860b165a260eeb62"


class Status:
    CALIBRATING = "calibrating"    # calibrator startup window
    ALIGNING = "aligning"          # IEKF N_init window
    OK = "ok"
    DEGRADED = "degraded"          # a step bridged missing samples


HEADER = ("sample_id", "t_sensor_ns", "elapsed_s", "status", "px_m", "py_m", "pz_m", "vx_m_s", "vy_m_s", "vz_m_s",
          "qw", "qx", "qy", "qz", "roll_rad", "pitch_rad", "yaw_rad", "bgx_rad_s", "bgy_rad_s", "bgz_rad_s",
          "bax_m_s2", "bay_m_s2", "baz_m_s2", "sigma_px_m", "sigma_py_m", "sigma_pz_m", "zupt_probability",
          "zupt", "zupt_source", "vx_body_m_s", "vy_body_m_s", "vz_body_m_s")


class RinsWOutput:
    __slots__ = ("sample_id", "t_sensor_ns", "elapsed_s", "status", "p", "v", "q", "euler", "b_omega", "b_acc",
                 "sigma_p", "zupt_probability", "zupt", "zupt_source", "v_body")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))

    def as_row(self, decimals=9):
        f = lambda x: round(float(x), decimals)  # noqa: E731
        return (self.sample_id, self.t_sensor_ns, f(self.elapsed_s), self.status, *map(f, self.p), *map(f, self.v),
                *map(f, self.q), *map(f, self.euler), *map(f, self.b_omega), *map(f, self.b_acc),
                *map(f, self.sigma_p), f(self.zupt_probability), int(self.zupt), self.zupt_source,
                *map(f, self.v_body))


def make_detector(cfg: RinsWConfig, gravity_m_s2, period_ns, noise_model=None):
    """(detector, fallback_reason). imunet: trained model required; auto: trained model if configured, else the
    heuristic fallback with the reason recorded; heuristic: always the fallback."""
    d = cfg.detector
    if d.kind in ("imunet", "auto") and d.weights is not None:
        return load_trained_detector(d.resolve("weights"), d.resolve("model_card"), stride=d.stride), None
    if d.kind == "imunet":
        raise ValueError("detector.kind = imunet needs detector.weights and detector.model_card (a RAPTOR-trained "
                         "model); none is configured")
    reason = "configured: heuristic" if d.kind == "heuristic" else "no trained RAPTOR IMUNet configured"
    return HeuristicZuptDetector(gravity_m_s2, period_ns, d.resolve("heuristic_config"), noise_model), reason


class RinsWPipeline:
    output_header = HEADER

    def __init__(self, profile, mounting=None, config=None, *, detector=None, noise_model=None,
                 period_ns=10_000_000, accel_full_scale_g=2.0, gyro_full_scale_dps=250.0, calibrator=None,
                 allow_untrained_detector=False, **_ignored):
        self.config = config or load_config()
        self.mounting = mounting or load_default_mounting()
        self.calibrator = calibrator or ImuCalibrator(profile, self.mounting, period_ns=period_ns,
                                                      accel_full_scale_g=accel_full_scale_g,
                                                      gyro_full_scale_dps=gyro_full_scale_dps)
        if self.calibrator.mounting is None:
            raise ValueError("RINS-W needs a sensor-to-body mounting transform (use the assumed identity explicitly)")
        self.period_ns = self.calibrator.period_ns
        g = self.calibrator.profile.gravity_m_s2
        if abs(g - 9.80665) > 1e-9:
            raise ValueError("upstream BaseIEKF uses g = 9.80665 m/s^2; the profile differs")
        from calibration.noise import NoiseModel
        self.noise_model = noise_model or NoiseModel.load()
        self.fallback_reason = None
        if detector is None:
            detector, self.fallback_reason = make_detector(self.config, g, self.period_ns, self.noise_model)
        if isinstance(detector, ImuNetZuptDetector) and not detector.trained and not allow_untrained_detector:
            raise ValueError("refusing an untrained IMUNet outside tests (allow_untrained_detector=True)")
        self.detector = detector
        ps = self.config.pseudo_std_m_s
        self.cov_net = BBBNet(ps[0], ps[1], ps[2]).double().eval()   # upstream covariance model at initialization
        self.counts = {"raw": 0, "not_ready": 0, "unusable": 0, "aligned_samples": 0, "steps": 0, "zupt_steps": 0,
                       "bridged_steps": 0, "segments": 0}
        self._new_segment()

    # --- segment -----------------------------------------------------------------------------------------------------

    def _new_segment(self):
        cfg = self.config
        dt = self.period_ns / 1e9
        if cfg.process_noise == "mpu6500_noise_model":
            Q = q_from_noise_model(self.noise_model, dt)
            kf = StreamingIEKF(cfg.iekf, Q=Q, lever_arm_m=cfg.lever_arm_m)
            kf.P0 = p0_from_noise_model(kf.P0, self.noise_model)
        else:
            kf = StreamingIEKF(cfg.iekf, lever_arm_m=cfg.lever_arm_m)
        self.kf = kf
        self.init_buf = []
        self.last_t_ns = None
        self.t0_ns = None
        self.status = Status.CALIBRATING
        self.counts["segments"] += 1

    def restart(self):
        self.calibrator.reset_session()
        self.detector.reset()
        self._new_segment()

    # --- processing --------------------------------------------------------------------------------------------------

    def process(self, raw):
        self.counts["raw"] += 1
        return self.process_calibrated(self.calibrator.process(raw))

    def process_calibrated(self, s):
        if not s.valid:
            self.counts["unusable"] += 1
            self.detector.invalidate(s)
            return None
        if not s.ready:
            self.counts["not_ready"] += 1
            self.detector.invalidate(None)
            return None
        prob = self.detector.probability(s)
        u = torch.tensor(tuple(s.gyro_rad_s) + tuple(s.accel_m_s2), dtype=torch.float64)
        if not self.kf.started:
            self.status = Status.ALIGNING
            self.init_buf.append(u)
            if len(self.init_buf) >= self.config.iekf["N_init"]:
                self.kf.start(torch.stack(self.init_buf))
                self.counts["aligned_samples"] = len(self.init_buf)
                self.init_buf = []
                self.last_t_ns = s.t_sensor_ns
                self.t0_ns = s.t_sensor_ns
                self.status = Status.OK
            return None
        dt = (s.t_sensor_ns - self.last_t_ns) / 1e9
        self.last_t_ns = s.t_sensor_ns
        if dt <= 0:
            self.counts["unusable"] += 1
            return None
        if dt > self.config.max_bridge_s:
            self.counts["bridged_steps"] += 1
            self.status = Status.DEGRADED
        zupt = 1 if prob > self.kf.th_max_zupt else 0            # upstream init_zupt thresholding, causal
        with torch.no_grad():
            cov = self.cov_net(u.view(1, 1, 6))[0, 0]
        self.kf.step(dt, u, zupt, cov)
        self.counts["steps"] += 1
        self.counts["zupt_steps"] += zupt
        return self._output(s, prob, zupt)

    def _output(self, s, prob, zupt):
        kf = self.kf
        R = kf.Rot
        q = quat.from_matrix(R.tolist())
        P = kf.standard_covariance()
        sig = [math.sqrt(max(0.0, float(P[i, i]))) for i in (6, 7, 8)]
        return RinsWOutput(sample_id=s.sample_id, t_sensor_ns=s.t_sensor_ns, elapsed_s=(s.t_sensor_ns - self.t0_ns) / 1e9,
                           status=self.status, p=kf.p.tolist(), v=kf.v.tolist(), q=tuple(q), euler=quat.to_euler(q),
                           b_omega=kf.b_omega.tolist(), b_acc=kf.b_acc.tolist(), sigma_p=sig, zupt_probability=prob,
                           zupt=zupt, zupt_source=self.detector.source, v_body=R.t().mv(kf.v).tolist())

    def finish(self):
        """End of a finite stream: close a calibrator startup window that is still open."""
        if self.status == Status.CALIBRATING:
            self.calibrator.finish_startup()

    def metadata(self):
        cfg = self.config
        det = self.detector.metadata()
        md = {"pipeline": "raw -> calibration.ImuCalibrator -> rins_w detector -> rins_w.StreamingIEKF (upstream "
                          "RINS-W BaseIEKF)",
              "rins_w_version": RINS_W_VERSION, "upstream": {"repository": "https://github.com/mbrossar/RINS-W",
                                                             "commit": UPSTREAM_COMMIT, "license": "MIT"},
              "config": cfg.as_dict(), "calibration": self.calibrator.metadata(), "detector": det,
              "detector_is_trained_model": bool(getattr(self.detector, "trained", False)),
              "covariance_model": "upstream BBBNet at initialization (constant pseudo-measurement std "
                                  f"{list(cfg.pseudo_std_m_s)} m/s); not trained",
              "counts": dict(self.counts), "status": self.status,
              "frames": "navigation: local level, z up, yaw relative to the start; body: x forward, y left, z up",
              "validation": "S4.1 integration: synthetic tests only; no robot data; not hardware validated"}
        if self.detector.source == SOURCE_HEURISTIC:
            md["detector_fallback_reason"] = self.fallback_reason
            md["WARNING"] = ("zero-velocity decisions come from the HEURISTIC fallback (S2 rule), not from a trained "
                             "RINS-W network")
        return md
