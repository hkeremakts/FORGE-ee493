"""Measurement-covariance network of AI-IMU: causal inference (numpy, streaming), model bundles and the torch training
variant.

Upstream MesNet (third_party/ai-imu-dr/src/utils_torch_filter.py) is

    Conv1d(6, 32, 5) -> ReplicationPad1d(4) -> ReLU -> Dropout -> Conv1d(32, 32, 5, dilation=3) -> ReplicationPad1d(4)
    -> ReLU -> Dropout -> Linear(32, 2) -> Tanh;   cov_n = cov0 * 10^(3 z)

The symmetric padding makes output n depend on inputs n-8 ... n+8: 80 ms of FUTURE samples at 100 Hz, so the upstream
network is not causal. The causal variant used here applies the SAME layers and weights with left-only replication
padding before each convolution:

    c1[n] = ReLU(W1 * u[n-4 .. n] + b1),   c2[n] = ReLU(W2 * c1[n-12, n-9, n-6, n-3, n] + b2)

so output n depends on u[n-16 .. n] only. In the interior it equals the upstream output delayed by 8 samples
(upstream_out[n] == causal_out[n + 8]); pretrained upstream weights load unchanged (identical shapes). Dropout is
inactive at inference. Inputs are the calibrated body-frame rates and specific forces (rad/s, m/s^2), normalized by
the training mean u_loc and standard deviation u_std.
"""
import hashlib
import json
from pathlib import Path

import numpy as np

BUNDLE_FORMAT = "raptor-ai-imu-model/1"
WEIGHTS_FILE = "model.npz"
CARD_FILE = "model.json"
CHECKPOINT_FILE = "checkpoint.pt"
RECEPTIVE_FIELD = 17          # samples (u[n-16 .. n])
UPSTREAM_LOOKAHEAD = 8        # samples of future input used by the upstream (symmetric padding) network
ARRAYS = ("conv1_w", "conv1_b", "conv2_w", "conv2_b", "lin_w", "lin_b", "beta_measurement", "u_loc", "u_std",
          "q_factors", "p0_factors")


class ModelError(ValueError):
    pass


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class CausalMesNet:
    """Streaming numpy inference of the causal network: one call per accepted sample, no future input."""

    def __init__(self, arrays, cov0):
        self.W1, self.b1 = arrays["conv1_w"], arrays["conv1_b"]
        self.W2, self.b2 = arrays["conv2_w"], arrays["conv2_b"]
        self.Wl, self.bl = arrays["lin_w"], arrays["lin_b"]
        self.beta = arrays["beta_measurement"]
        self.u_loc, self.u_std = arrays["u_loc"], arrays["u_std"]
        self.cov0 = np.asarray(cov0, dtype=float)
        if self.W1.shape != (32, 6, 5) or self.W2.shape != (32, 32, 5) or self.Wl.shape != (2, 32):
            raise ModelError(f"unexpected network shapes {self.W1.shape} {self.W2.shape} {self.Wl.shape}")
        self.reset()

    def reset(self):
        self._u = None             # (6, 5) normalized inputs u[n-4 .. n], oldest first
        self._c1 = None            # (32, 13) first-layer outputs c1[n-12 .. n]

    def step(self, gyro, accel):
        """(lateral variance, vertical variance) for the current sample."""
        x = (np.concatenate([gyro, accel]) - self.u_loc) / self.u_std
        if self._u is None:
            self._u = np.repeat(x[:, None], 5, axis=1)
        else:
            self._u[:, :-1] = self._u[:, 1:]
            self._u[:, -1] = x
        c1 = np.maximum(np.einsum("oik,ik->o", self.W1, self._u) + self.b1, 0.0)
        if self._c1 is None:
            self._c1 = np.repeat(c1[:, None], 13, axis=1)
        else:
            self._c1[:, :-1] = self._c1[:, 1:]
            self._c1[:, -1] = c1
        c2 = np.maximum(np.einsum("oik,ik->o", self.W2, self._c1[:, ::3]) + self.b2, 0.0)
        z = np.tanh(self.Wl @ c2 + self.bl)
        return self.cov0 * 10.0 ** (self.beta * z)

    def batch(self, u):
        """Causal outputs for a whole (n, 6) input sequence (same values as repeated step())."""
        self.reset()
        return np.array([self.step(row[:3], row[3:]) for row in np.asarray(u, dtype=float)])


class ModelBundle:
    """A trained model: network arrays, normalization, learned Q / P0 factors, the base parameters it was trained
    with and its card (model.json). Weights are verified against the SHA-256 in the card."""

    def __init__(self, arrays, card, path=None):
        missing = [k for k in ARRAYS if k not in arrays]
        if missing:
            raise ModelError(f"model arrays missing: {missing}")
        self.arrays = {k: np.asarray(arrays[k], dtype=float) for k in ARRAYS}
        self.card = card
        self.path = path
        base = card.get("base_parameters") or {}
        if "cov_lat" not in base or "cov_up" not in base:
            raise ModelError("model card without base_parameters cov_lat / cov_up")
        self.base_parameters = base

    @property
    def model_id(self):
        return self.card.get("model_id")

    def network(self):
        return CausalMesNet(self.arrays, (self.base_parameters["cov_lat"], self.base_parameters["cov_up"]))

    def upstream_values(self, fallback):
        """Upstream Parameters values of this model: the base values it was trained with times the learned process
        (Q) and initial (P0) covariance factors. Keys the card does not record come from `fallback`."""
        from algorithms.ai_imu.config import INITIAL_KEYS, PROCESS_KEYS, UPSTREAM_P0, UPSTREAM_Q
        values = dict(fallback)
        values.update({k: (tuple(v) if isinstance(v, list) else v) for k, v in self.base_parameters.items()})
        for i, key in enumerate(PROCESS_KEYS):
            values[UPSTREAM_Q[key]] = float(values[UPSTREAM_Q[key]] * self.arrays["q_factors"][i])
        for i, key in enumerate(INITIAL_KEYS):
            values[UPSTREAM_P0[key]] = float(values[UPSTREAM_P0[key]] * self.arrays["p0_factors"][i])
        return values

    def save(self, directory):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        weights = directory / WEIGHTS_FILE
        np.savez(weights, **self.arrays)
        card = dict(self.card, format=BUNDLE_FORMAT, weights_file=WEIGHTS_FILE, weights_sha256=sha256_file(weights))
        (directory / CARD_FILE).write_text(json.dumps(card, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        self.card, self.path = card, directory
        return directory

    @classmethod
    def load(cls, directory):
        directory = Path(directory)
        card_path, weights = directory / CARD_FILE, directory / WEIGHTS_FILE
        if not card_path.is_file() or not weights.is_file():
            raise ModelError(f"{directory}: model bundle not found ({CARD_FILE}, {WEIGHTS_FILE}); train it with "
                             f"'python -m algorithms.ai_imu train' (weights are not stored in Git)")
        card = json.loads(card_path.read_text(encoding="utf-8"))
        if card.get("format") != BUNDLE_FORMAT:
            raise ModelError(f"{card_path}: format {card.get('format')!r} is not {BUNDLE_FORMAT}")
        digest = sha256_file(weights)
        if digest != card.get("weights_sha256"):
            raise ModelError(f"{weights}: SHA-256 {digest} does not match the card ({card.get('weights_sha256')})")
        with np.load(weights) as data:
            arrays = {k: data[k] for k in data.files}
        if not card.get("causal", False):
            raise ModelError(f"{directory}: only causal models are accepted at run time")
        return cls(arrays, card, directory)


def arrays_from_state_dict(state, u_loc, u_std):
    """Network arrays from an upstream / RAPTOR TORCHIEKF state_dict (tensors or arrays). The learned factors are
    computed exactly as upstream InitProcessCovNet does: 10^tanh(w)."""
    def a(key):
        v = state[key]
        return np.asarray(v.detach().cpu().numpy() if hasattr(v, "detach") else v, dtype=float)
    q = a("initprocesscov_net.factor_process_covariance.weight").reshape(6)
    p0 = a("initprocesscov_net.factor_initial_covariance.weight").reshape(6)
    return {"conv1_w": a("mes_net.cov_net.0.weight"), "conv1_b": a("mes_net.cov_net.0.bias"),
            "conv2_w": a("mes_net.cov_net.4.weight"), "conv2_b": a("mes_net.cov_net.4.bias"),
            "lin_w": a("mes_net.cov_lin.0.weight"), "lin_b": a("mes_net.cov_lin.0.bias"),
            "beta_measurement": np.array([3.0, 3.0]), "u_loc": np.asarray(u_loc, dtype=float).reshape(6),
            "u_std": np.asarray(u_std, dtype=float).reshape(6),
            "q_factors": 10.0 ** np.tanh(q), "p0_factors": 10.0 ** np.tanh(p0)}


# --- torch (training and reference only) --------------------------------------------------------------------------

def parameter_class(values):
    """Subclass of the upstream NUMPYIEKF.Parameters carrying `values` (g as a numpy array)."""
    from algorithms.ai_imu import upstream
    base = upstream.numpy_iekf().Parameters
    attrs = {k: (np.array(v, dtype=float) if k == "g" else v) for k, v in values.items()}
    return type("RaptorAiImuParameters", (base,), attrs)


def torch_filter(values, u_loc, u_std, causal=True, zero_init_factors=True):
    """Upstream TORCHIEKF configured with `values`, the causal (or the original) MesNet and input normalization.

    zero_init_factors: the learned Q / P0 factors start at exactly 1 (upstream starts at random 10^tanh(w/10)), so an
    untrained learned filter equals the fixed-covariance filter whenever its network output is zero."""
    import torch
    from algorithms.ai_imu import upstream
    TORCHIEKF, MesNet, _, _ = upstream.torch_modules()
    iekf = TORCHIEKF()
    iekf.filter_parameters = parameter_class(values)()
    iekf.set_param_attr()
    iekf.g = torch.tensor(np.asarray(values["g"], dtype=float)).double()
    if causal:
        iekf.mes_net = causal_mesnet_class()()
    if zero_init_factors:
        with torch.no_grad():
            iekf.initprocesscov_net.factor_initial_covariance.weight.zero_()
            iekf.initprocesscov_net.factor_process_covariance.weight.zero_()
    iekf.u_loc = torch.tensor(np.asarray(u_loc, dtype=float)).double()
    iekf.u_std = torch.tensor(np.asarray(u_std, dtype=float)).double()
    return iekf


_CAUSAL_CLASS = None


def causal_mesnet_class():
    """Subclass of the upstream MesNet whose forward pass is causal (same modules and weights, left padding)."""
    global _CAUSAL_CLASS
    if _CAUSAL_CLASS is None:
        import torch
        from algorithms.ai_imu import upstream
        _, MesNet, _, _ = upstream.torch_modules()
        F = torch.nn.functional

        class CausalTorchMesNet(MesNet):
            def forward(self, u, iekf):
                net = self.cov_net
                x = F.pad(u, (4, 0), mode="replicate")
                x = net[3](net[2](net[0](x)))
                x = F.pad(x, (12, 0), mode="replicate")
                x = net[7](net[6](net[4](x)))
                z_cov = self.cov_lin(x.transpose(0, 2).squeeze(-1))
                return iekf.cov0_measurement.unsqueeze(0) * (10 ** (self.beta_measurement.unsqueeze(0) * z_cov))

        _CAUSAL_CLASS = CausalTorchMesNet
    return _CAUSAL_CLASS
