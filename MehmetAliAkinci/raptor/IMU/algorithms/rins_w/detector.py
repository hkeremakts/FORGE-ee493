"""Zero-velocity detectors for the RINS-W filter. Both are causal and read the calibrated body-frame stream only (no
feedback from the filter they gate).

ImuNetZuptDetector   the upstream RINS-W network (upstream/networks.py IMUNet: dilated causal 1-D CNN, left
                     replication padding, sigmoid of the output = zero-velocity probability). A TRAINED model is
                     loaded only through load_trained_detector(), which checks the weights file against a model card
                     (sha256, input channels, rate, frame, training status). Receptive field 511 samples (5.1 s at
                     100 Hz) for the upstream hyper-parameters; streaming evaluation over the last receptive-field
                     samples equals the batch evaluation of the whole sequence (tested).
HeuristicZuptDetector the explicitly labelled FALLBACK when no trained model is available: the S2 rolling-window
                     stationary detector (algorithms/zupt_zaru_ins/detector.py) with the S2 configuration. Its 0/1
                     decision is reported as probability 1/0. It is a hand-tuned rule, NOT a learned model, and every
                     output row and metadata record says so (zupt_source = heuristic_fallback).

Upstream pretrained weights: results/Kaist/2020_08_06_14_17_25/weights.pt (KAIST urban, car, Xsens MTi-300) take 9
inputs (gyro, accelerometer, magnetometer). The MPU6500 has no magnetometer, so they are recognised and refused
(KNOWN_UPSTREAM_WEIGHTS); they are never fed zeros or partial inputs.
"""
from collections import deque
import hashlib
import json
from pathlib import Path

import torch

from algorithms.rins_w.upstream.networks import IMUNet

RAPTOR_CHANNELS = ("gyro_x_rad_s", "gyro_y_rad_s", "gyro_z_rad_s", "accel_x_m_s2", "accel_y_m_s2", "accel_z_m_s2")
RAPTOR_FRAME = "body_flu"           # calibration.MountingTransform target frame: x forward, y left, z up
RAPTOR_RATE_HZ = 100.0
MODEL_CARD_FORMAT = "raptor-rins-w-model-card/1"
SOURCE_IMUNET, SOURCE_HEURISTIC, SOURCE_UNTRAINED = "imunet_trained", "heuristic_fallback", "UNTRAINED_TEST_ONLY"

# Upstream IMUNet hyper-parameters (results/Kaist/2020_08_06_14_17_25/net_params.yaml), in_dim adapted to RAPTOR.
UPSTREAM_NET_PARAMS = {"in_dim": 9, "out_dim": 1, "c0": 16, "dropout": 0.1, "ks": [7, 7, 7, 7], "ds": [4, 4, 4],
                       "momentum": 0.1}
RAPTOR_NET_PARAMS = dict(UPSTREAM_NET_PARAMS, in_dim=6)

KNOWN_UPSTREAM_WEIGHTS = {
    "82b0a16b16f591baa61a1e92f3dac417491f0f0798fb674fbca469d19dbed4ea": {
        "name": "RINS-W upstream KAIST zero-velocity IMUNet (results/Kaist/2020_08_06_14_17_25/weights.pt)",
        "in_dim": 9, "channels": "gyro (3), accelerometer (3), magnetometer (3) of an Xsens MTi-300",
        "trained_on": "KAIST Urban (car)", "reason": "needs magnetometer inputs; the MPU6500 has none"},
}


class IncompatibleModelError(ValueError):
    pass


def receptive_field(net_params):
    k, d = net_params["ks"], net_params["ds"]
    return 1 + (k[0] - 1) + d[0] * (k[1] - 1) + d[0] * d[1] * (k[2] - 1) + d[0] * d[1] * d[2] * (k[3] - 1)


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class ImuNetZuptDetector:
    """Causal streaming IMUNet. Do not construct with untrained weights outside tests: use load_trained_detector()."""

    def __init__(self, net, net_params, *, source, provenance=None, stride=1):
        self.net = net.eval().float()
        self.params = dict(net_params)
        self.rf = receptive_field(self.params)
        self.buf = deque(maxlen=self.rf)
        self.source = source
        self.provenance = provenance or {}
        self.stride = int(stride)
        self.trained = source == SOURCE_IMUNET
        self._n = 0
        self._p = 0.0

    def reset(self):
        self.buf.clear()
        self._n = 0
        self._p = 0.0

    def probability(self, sample):
        """Zero-velocity probability for this sample (calibrated body-frame gyro and specific force)."""
        self.buf.append(tuple(sample.gyro_rad_s) + tuple(sample.accel_m_s2))
        if self._n % self.stride == 0:
            with torch.no_grad():
                x = torch.tensor([list(self.buf)], dtype=torch.float32)
                self._p = float(torch.sigmoid(self.net(x)[0, -1, 0]))
        self._n += 1
        return self._p

    def invalidate(self, sample=None):
        """An unusable sample breaks the input sequence: start a new window (the net sees a fresh sequence)."""
        self.reset()

    def batch(self, us):
        """Upstream-style whole-sequence evaluation (N x 6 tensor) -> N probabilities (for tests and S4.2)."""
        with torch.no_grad():
            return torch.sigmoid(self.net(us.float().unsqueeze(0))[0, :, 0])

    def metadata(self):
        return {"source": self.source, "trained": self.trained, "receptive_field_samples": self.rf,
                "stride": self.stride, "net_params": self.params, "provenance": self.provenance}


def load_trained_detector(weights_path, card_path, stride=1):
    """IMUNet from a RAPTOR-trained state_dict and its model card. Refuses anything that is not a trained model for
    the RAPTOR input (6 channels, body FLU, 100 Hz), and the upstream KAIST weights (magnetometer inputs)."""
    weights_path, card_path = Path(weights_path), Path(card_path)
    digest = sha256_file(weights_path)
    if digest in KNOWN_UPSTREAM_WEIGHTS:
        info = KNOWN_UPSTREAM_WEIGHTS[digest]
        raise IncompatibleModelError(f"{info['name']}: {info['reason']} (inputs: {info['channels']})")
    card = json.loads(card_path.read_text(encoding="utf-8"))
    problems = []
    if card.get("format") != MODEL_CARD_FORMAT:
        problems.append(f"model card format must be {MODEL_CARD_FORMAT}")
    if card.get("weights_sha256") != digest:
        problems.append("weights sha256 does not match the model card")
    if card.get("training_status") != "trained":
        problems.append(f"training_status is {card.get('training_status')!r}, not 'trained'")
    if tuple(card.get("input_channels", ())) != RAPTOR_CHANNELS:
        problems.append(f"input_channels must be {list(RAPTOR_CHANNELS)}")
    if card.get("input_frame") != RAPTOR_FRAME:
        problems.append(f"input_frame must be {RAPTOR_FRAME}")
    if abs(float(card.get("sample_rate_hz", 0)) - RAPTOR_RATE_HZ) > 1e-6:
        problems.append(f"sample_rate_hz must be {RAPTOR_RATE_HZ}")
    for key in ("trained_on", "calibration_profile", "training_record_id"):
        if not card.get(key):
            problems.append(f"model card needs {key}")
    if problems:
        raise IncompatibleModelError(f"{weights_path.name}: " + "; ".join(problems))
    params = dict(RAPTOR_NET_PARAMS, **card.get("net_params", {}))
    net = IMUNet(**params)
    state = torch.load(weights_path, map_location="cpu", weights_only=True)
    net.load_state_dict(state)
    prov = {"weights_sha256": digest, "model_card": card}
    return ImuNetZuptDetector(net, params, source=SOURCE_IMUNET, provenance=prov, stride=stride)


class HeuristicZuptDetector:
    """LABELLED FALLBACK: the S2 rule-based stationary detector, reported as probability 1 (stationary) / 0."""

    def __init__(self, gravity_m_s2, period_ns, config_path=None, noise_model=None):
        from algorithms.zupt_zaru_ins.config import DEFAULT_CONFIG, load_config
        from algorithms.zupt_zaru_ins.detector import StationaryDetector
        cfg = load_config(config_path or DEFAULT_CONFIG)
        self.config_path, self.config_sha256 = cfg.source, cfg.sha256
        self.det = StationaryDetector(cfg.detector, gravity_m_s2, period_ns, noise_model=noise_model)
        self.source = SOURCE_HEURISTIC
        self.trained = False
        self.last = None

    def probability(self, sample):
        self.last = self.det.update(sample)
        return 1.0 if self.last.stationary else 0.0

    def invalidate(self, sample=None):
        """The S2 detector clears its own window on an unusable sample: let it see the sample."""
        if sample is not None:
            self.last = self.det.update(sample)

    def reset(self):
        self.det.reset_all()

    def metadata(self):
        return {"source": self.source, "trained": False,
                "warning": "heuristic fallback (S2 rule-based stationary detector), not a learned RINS-W detector",
                "s2_config": self.config_path, "s2_config_sha256": self.config_sha256,
                "detector": self.det.metadata()}
