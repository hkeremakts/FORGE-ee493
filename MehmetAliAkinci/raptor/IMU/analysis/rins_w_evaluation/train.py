"""Bounded pilot training of the upstream RINS-W IMUNet on RAPTOR synthetic trajectories (S4.2).

Reused upstream components (algorithms/rins_w/upstream, commit 35fa92c): the IMUNet architecture with the RAPTOR
6-channel input (detector.RAPTOR_NET_PARAMS), IMUNet.set_normalized_factors with the training-set mean and std
(upstream dataset.init_normalize_factors), the VLoss detector loss (BCE with logits, positive-class weight, loss from
sample n0 = 448 on, weight w = 100), Adam with weight decay 1e-2, and the upstream add_noise augmentation (white noise
plus a constant bias per sequence) with MPU6500 values instead of the KAIST Xsens values.

RAPTOR deviations (bounded CPU pilot, LOG record maa-2026-12-13-rins-w-s4-2): mini-batches of random crops instead of
one full-batch step per epoch, a cosine learning-rate decay over at most MAX_EPOCHS instead of 3600 epochs of warm
restarts, early stopping on the validation loss, positive-class weight = negative/positive ratio of the training set
(upstream 7 matches the KAIST class balance, not RAPTOR's), learning rate 3e-3 (upstream 1e-2 is for one full-batch
step per epoch). No hyper-parameter search. Validation selects the epoch only; the test partition is touched once,
after training.
"""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import time

import numpy as np
import torch

from algorithms.rins_w.detector import (MODEL_CARD_FORMAT, RAPTOR_CHANNELS, RAPTOR_FRAME, RAPTOR_NET_PARAMS,
                                        RAPTOR_RATE_HZ, receptive_field)
from algorithms.rins_w.upstream.losses import VLoss
from algorithms.rins_w.upstream.networks import IMUNet

RECORD_ID = "maa-2026-12-13-rins-w-s4-2"


@dataclass
class TrainSettings:
    seed: int = 4932
    lr: float = 3e-3
    weight_decay: float = 1e-2            # upstream
    loss_w: float = 1e2                   # upstream
    n0: int = 448                         # upstream (largest dilation offset)
    crop: int = 1500                      # scored samples per crop (plus n0 context)
    batch: int = 16
    steps_per_epoch: int = 100            # one 'epoch' = 100 mini-batches (about 3 passes over the training samples)
    max_epochs: int = 40
    patience: int = 6                     # epochs without a validation-loss improvement
    min_delta: float = 1e-4
    aug_noise_scale: float = 0.5          # x the measured MPU6500 per-sample sigma (data already carry 0.8-1.5 x)
    aug_bias: tuple = (1e-4, 0.02)        # uniform +- bias per crop: gyro rad/s, accel m/s^2 (calibration residuals)
    threads: int = 4


def normalisation(train):
    """Upstream init_normalize_factors: mean and (biased) std over every training sample."""
    u = np.concatenate([t["us"] for t in train]).astype(np.float64)
    return torch.tensor(u.mean(0), dtype=torch.float32), torch.tensor(u.std(0), dtype=torch.float32)


def _sigmas():
    from analysis.aided_evaluation.scenarios import _noise_sigmas
    sa, sg, _ = _noise_sigmas()
    return torch.tensor(list(sg) + list(sa), dtype=torch.float32)


class Augment:
    """Upstream ZUPTDataset.add_noise with RAPTOR values: u + N(0, sigma) + uniform(-b0, b0) per sequence."""

    def __init__(self, settings, gen):
        self.sigma = _sigmas() * settings.aug_noise_scale
        bg, ba = settings.aug_bias
        self.b0 = torch.tensor([bg] * 3 + [ba] * 3, dtype=torch.float32)
        self.gen = gen

    def __call__(self, u):
        noise = torch.randn(u.shape, generator=self.gen) * self.sigma
        b = (torch.rand((u.shape[0], 1, 6), generator=self.gen) * 2 - 1) * self.b0
        return u + noise + b


def _crops(train, settings, gen):
    """Random crops (batch x (n0 + crop) x 6) and labels, start drawn uniformly over all training samples."""
    L = settings.n0 + settings.crop
    lens = np.array([len(t["labels"]) for t in train])
    w = torch.tensor(np.maximum(lens - L, 1), dtype=torch.float64)
    us, xs = [], []
    for _ in range(settings.batch):
        i = int(torch.multinomial(w, 1, generator=gen))
        t = train[i]
        a = int(torch.randint(0, max(1, lens[i] - L), (1,), generator=gen))
        us.append(torch.from_numpy(t["us"][a:a + L]))
        xs.append(torch.from_numpy(t["labels"][a:a + L].astype(np.float32)))
    return torch.stack(us), torch.stack(xs).unsqueeze(-1)


def sequence_logits(net, us):
    """Whole-sequence logits (N,) in eval mode: equal to the causal streaming detector (tested in S4.1)."""
    net.eval()
    with torch.no_grad():
        return net(torch.from_numpy(us).unsqueeze(0))[0, :, 0]


def evaluate_loss(net, trs, criterion):
    """Upstream loop_val: mean over sequences of the loss of each complete sequence."""
    tot = 0.0
    for t in trs:
        z = sequence_logits(net, t["us"]).unsqueeze(0).unsqueeze(-1)
        x = torch.from_numpy(t["labels"].astype(np.float32)).view(1, -1, 1)
        tot += float(criterion(x, z)) / len(trs)
    return tot


def train(sets, out_dir, settings=None, progress=print):
    """Train on sets['train'], early-stop on sets['val']; save the best weights and return (net, record)."""
    settings = settings or TrainSettings()
    torch.manual_seed(settings.seed)
    torch.set_num_threads(settings.threads)
    gen = torch.Generator().manual_seed(settings.seed)
    train_s, val_s = sets["train"], sets["val"]
    n_pos = sum(int(t["labels"].sum()) for t in train_s)
    n_all = sum(len(t["labels"]) for t in train_s)
    pos_weight = (n_all - n_pos) / n_pos
    net = IMUNet(**RAPTOR_NET_PARAMS)
    mean_u, std_u = normalisation(train_s)
    net.set_normalized_factors(mean_u, std_u)
    criterion = VLoss(w=settings.loss_w, pos_weight=pos_weight, n0=settings.n0)
    opt = torch.optim.Adam(net.parameters(), lr=settings.lr, weight_decay=settings.weight_decay)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=settings.max_epochs, eta_min=1e-4)
    aug = Augment(settings, gen)
    steps = settings.steps_per_epoch
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    wpath = out_dir / "raptor_imunet_s42.pt"
    best, best_epoch, history, since = math.inf, 0, [], 0
    t_start = time.time()
    for epoch in range(1, settings.max_epochs + 1):
        net.train()
        tl = 0.0
        for _ in range(steps):
            u, x = _crops(train_s, settings, gen)
            opt.zero_grad()
            loss = criterion(x, net(aug(u)))
            loss.backward()
            opt.step()
            tl += loss.item() / steps
        sched.step()
        vl = evaluate_loss(net, val_s, criterion)
        improved = vl < best - settings.min_delta
        history.append({"epoch": epoch, "train_loss": round(tl, 5), "val_loss": round(vl, 5),
                        "lr": opt.param_groups[0]["lr"], "elapsed_s": round(time.time() - t_start, 1)})
        progress(f"epoch {epoch:3d} train {tl:.4f} val {vl:.4f}{' *' if improved else ''}")
        if improved:
            best, best_epoch, since = vl, epoch, 0
            torch.save(net.eval().state_dict(), wpath)
        else:
            since += 1
            if since >= settings.patience:
                break
    net = IMUNet(**RAPTOR_NET_PARAMS)
    net.load_state_dict(torch.load(wpath, map_location="cpu", weights_only=True))
    net.eval()
    record = {"settings": {k: (list(v) if isinstance(v, tuple) else v) for k, v in asdict(settings).items()},
              "pos_weight": round(pos_weight, 4), "steps_per_epoch": steps, "epochs_run": len(history),
              "best_epoch": best_epoch, "best_val_loss": round(best, 5),
              "stopped": "early_stopping" if len(history) < settings.max_epochs else "max_epochs",
              "train_time_s": round(time.time() - t_start, 1), "history": history,
              "normalisation": {"mean_u": mean_u.tolist(), "std_u": std_u.tolist()},
              "torch": torch.__version__, "weights": str(wpath.name),
              "weights_sha256": hashlib.sha256(wpath.read_bytes()).hexdigest(),
              "parameters": sum(p.numel() for p in net.parameters() if p.requires_grad)}
    return net, record


def write_model_card(path, record, data_summary, metrics):
    """Model card in the format detector.load_trained_detector checks. SYNTHETIC-ONLY pilot model."""
    card = {"format": MODEL_CARD_FORMAT, "weights_sha256": record["weights_sha256"], "training_status": "trained",
            "input_channels": list(RAPTOR_CHANNELS), "input_frame": RAPTOR_FRAME, "sample_rate_hz": RAPTOR_RATE_HZ,
            "net_params": RAPTOR_NET_PARAMS, "receptive_field_samples": receptive_field(RAPTOR_NET_PARAMS),
            "trained_on": "SYNTHETIC ONLY: analysis.rins_w_evaluation.trajectories (VehicleTrajectory missions, "
                          "measured MPU6500 noise model, calibration profile B); no real robot data",
            "calibration_profile": "validated_default (profile B)", "training_record_id": RECORD_ID,
            "model_status": "pilot_synthetic_not_validated",
            "warning": "Trained and tested on synthetic data only. Not a physical validation; not the default "
                       "detector (the labelled heuristic fallback stays the default).",
            "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "data": data_summary, "training": {k: v for k, v in record.items() if k != "history"},
            "metrics": metrics, "weights_storage": "not in Git; reproducible with python -m analysis.rins_w_evaluation "
                                                   "train (same seed; bitwise identity needs the same torch build)"}
    Path(path).write_text(json.dumps(card, indent=2), encoding="utf-8")
    return card
