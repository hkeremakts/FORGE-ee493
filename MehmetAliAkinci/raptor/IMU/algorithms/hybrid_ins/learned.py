"""Optional learned advisory components of S6, each with a deterministic fallback.

LearnedNhcCovariance (stage S5 network, numpy only)
    The AI-IMU causal covariance network (algorithms/ai_imu/model.py CausalMesNet) is stepped on every accepted
    calibrated sample. At an NHC epoch its latest output (cov_lat, cov_up) is turned into a DIMENSIONLESS scale
    relative to the network's own base covariance cov0, and that scale multiplies the deterministic S3 design value:

        R = R0 * diag(clip(cov_net / cov0, 1, max_scale))          R0 = S3 constant_covariance (sigmas, inflation)

    Physical bounds: never more confident than the deterministic design value (lower clip 1), never more than
    max_scale R0 (a slip episode cannot switch the constraint off; the chi-square gate still applies). The absolute
    S5 variances are NOT copied (they were trained for the S5 IEKF, not the S3 ESKF). Fallback to R0 (counted) when
    the model is missing or incompatible, the output is non-finite, or the network has not yet seen a sample.
    The network sees raw calibrated IMU data only, never the filter state (no feedback, no reuse of IMU information
    as an independent measurement: it changes only how much a pseudo-measurement is trusted).

LearnedStationarityVeto (stage S4 network, needs torch)
    The RINS-W IMUNet zero-velocity probability, updated on every accepted sample. It can only REMOVE a ZUPT that the
    deterministic detector requests (p < min_probability), never add one. No probability yet (window filling),
    a non-finite output, or an unavailable model -> no veto (deterministic behaviour), counted.
"""
import json
import math
from pathlib import Path

import numpy as np


class ComponentStatus:
    """Why a learned component is or is not active (exported in the metadata and the fusion state)."""

    def __init__(self, name, enabled):
        self.name = name
        self.enabled = bool(enabled)
        self.active = False
        self.reason = "disabled" if not enabled else "not_loaded"
        self.model_id = None
        self.counts = {}

    def count(self, key):
        self.counts[key] = self.counts.get(key, 0) + 1

    def as_dict(self):
        return {"name": self.name, "enabled": self.enabled, "active": self.active, "reason": self.reason,
                "model_id": self.model_id, "counts": dict(self.counts)}


class LearnedNhcCovariance:
    """Callable with the S3 covariance signature (cfg, interval_s, v_c, w_B, f_B) -> R (len(axes) square)."""
    __name__ = "s5_learned_bounded_covariance"

    def __init__(self, settings, bundle=None):
        from algorithms.nhc_ins.navigator import constant_covariance
        self._r0 = constant_covariance
        self.max_scale = float(settings.max_scale)
        self.status = ComponentStatus("adaptive_nhc_covariance", True)
        self.net = None
        self.cov0 = None
        try:
            if bundle is None:
                from algorithms.ai_imu.model import ModelBundle
                bundle = ModelBundle.load(settings.path())
            card = bundle.card
            if card.get("input", "calibrated_body_gyro_accel_si") != "calibrated_body_gyro_accel_si":
                raise ValueError(f"model input {card.get('input')!r} is not the calibrated body stream")
            if not card.get("causal", False):
                raise ValueError("only causal models are accepted")
            self.net = bundle.network()
            self.cov0 = np.asarray(self.net.cov0, dtype=float)
            if self.cov0.shape != (2,) or not np.all(self.cov0 > 0):
                raise ValueError("model base covariance cov0 must be two positive values")
            self.status.active, self.status.reason = True, "loaded"
            self.status.model_id = bundle.model_id or (str(bundle.path) if bundle.path else "in-memory")
        except Exception as error:          # missing or incompatible model: deterministic R0, reported
            self.status.reason = f"fallback:{type(error).__name__}: {error}"
        self.reset()

    def reset(self):
        self._scale = None
        if self.net is not None:
            self.net.reset()

    def step(self, gyro, accel):
        """One accepted calibrated sample (rad/s, m/s^2)."""
        if self.net is None:
            return
        try:
            cov = self.net.step(np.asarray(gyro, dtype=float), np.asarray(accel, dtype=float))
        except (FloatingPointError, ValueError):
            cov = np.array([math.nan, math.nan])
        s = cov / self.cov0
        if not np.all(np.isfinite(s)):
            self._scale = None
            self.status.count("non_finite_output")
            return
        self._scale = np.clip(s, 1.0, self.max_scale)

    def invalidate(self):
        """Invalid or skipped sample: the causal window restarts (no stale prediction)."""
        self.reset()

    def __call__(self, cfg, interval_s, v_c=None, w_B=None, f_B=None):
        R0 = self._r0(cfg, interval_s)
        if self._scale is None:
            self.status.count("epochs_fallback_R0")
            return R0
        from algorithms.nhc_ins.measurement import LATERAL
        idx = [0 if a == LATERAL else 1 for a in cfg.axes]
        scale = self._scale[idx]
        self.status.count("epochs_learned")
        if np.any(scale > 1.0):
            self.status.count("epochs_inflated")
        if np.any(scale >= self.max_scale):
            self.status.count("epochs_at_upper_bound")
        return R0 * np.diag(scale) if R0.ndim == 2 else R0 * scale


class LearnedStationarityVeto:
    """ZUPT veto from the S4 IMUNet probability. detector: object with probability(sample) -> float | None and
    invalidate(...), or None to load the S4.2 bundle from settings.model_dir."""

    def __init__(self, settings, detector=None):
        self.min_probability = float(settings.min_probability)
        self.status = ComponentStatus("learned_stationarity", True)
        self.detector = detector
        self.p = None
        try:
            if detector is None:
                from algorithms.rins_w.detector import load_trained_detector
                d = settings.path()
                self.detector = load_trained_detector(Path(d) / "raptor_imunet_s42.pt", Path(d) / "model_card.json")
                card = json.loads((Path(d) / "model_card.json").read_text(encoding="utf-8"))
                self.status.model_id = card.get("model_id") or card.get("name") or str(d)
            else:
                self.status.model_id = getattr(detector, "model_id", "injected")
            self.status.active, self.status.reason = True, "loaded"
        except Exception as error:          # torch missing, weights missing or incompatible: no veto, reported
            self.detector = None
            self.status.reason = f"fallback:{type(error).__name__}: {error}"

    def step(self, sample):
        if self.detector is None:
            return
        try:
            p = self.detector.probability(sample)
        except Exception:                   # a failing model must never stop navigation
            p = None
            self.status.count("prediction_errors")
        self.p = float(p) if p is not None and math.isfinite(float(p)) else None

    def invalidate(self, sample=None):
        self.p = None
        if self.detector is not None and hasattr(self.detector, "invalidate"):
            try:
                self.detector.invalidate(sample)
            except Exception:
                self.status.count("prediction_errors")

    def vetoes(self):
        """True if the learned detector says MOVING with enough confidence to refuse this ZUPT."""
        if self.detector is None:
            return False
        if self.p is None:
            self.status.count("zupt_no_prediction_no_veto")
            return False
        if self.p < self.min_probability:
            self.status.count("zupt_vetoed")
            return True
        self.status.count("zupt_confirmed")
        return False
