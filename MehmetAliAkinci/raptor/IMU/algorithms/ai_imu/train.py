"""Bounded pilot training of the AI-IMU covariance networks on the synthetic S5 family (needs torch; PC only).

Reused from upstream (third_party/ai-imu-dr/src/train_torch_filter.py, unmodified):
    mini_batch_step   set_Q -> forward_nets -> TORCHIEKF.run -> precompute_lost -> criterion (MSE, sum)
    precompute_lost   relative displacements R_0^T (p_end - p_0) over path-length windows at 10 Hz, / distance
    set_optimizer     Adam, parameter groups mes_net.cov_net, mes_net.cov_lin, initprocesscov_net
    max_grad_norm (gradient-norm clipping)
RAPTOR adaptations (recorded in the model card):
    * window lengths 1, 2, 4, 8 m (upstream 100 ... 800 m for cars; compute_delta_p has them hard-coded, so its
      10 Hz / 1 s-start logic is re-expressed in rpe_targets);
    * sequence loss = upstream criterion / number of windows (mean squared relative displacement error), batch
      gradient = mean over the batch; a sequence is skipped only when non-finite or above MAX_LOSS_PER_WINDOW
      (upstream: absolute max_loss = 20 on the window SUM and "skip the step if the gradient norm > 3
      max_grad_norm"; pilot 1 (2026-12-14) applied both and accepted 0 of 5 steps and 18 of 40 sequences in
      epoch 1, because the fixed-covariance filter fails exactly on the constraint-violation trajectories the
      network has to learn; Adam + clipping to max_grad_norm bound the update instead);
    * the causal network variant (model.causal_mesnet_class); learned Q / P0 factors start at 1;
    * the filter starts from the S1 leveling attitude and zero velocity exactly as at run time (upstream starts
      from the ground-truth attitude and velocity at a random sub-sequence start);
    * mini-batches of `workers` complete trajectories (upstream: one step per epoch over all sequences);
    * learning rates = upstream x lr_scale (default 10: upstream's 1e-4 is tuned for ~400 epochs on KITTI; the
      pilot is bounded to <= max_epochs); early stopping on the validation loss (patience epochs);
    * dropout seeds fixed per (epoch, batch, trajectory): runs are reproducible for a fixed worker count.
Validation epoch 0 evaluates the untrained network and the fixed-covariance filter on the same validation split.
"""
import copy
import json
import math
import multiprocessing as mp
import platform
import random
import time
from pathlib import Path

import numpy as np

from algorithms.ai_imu import upstream
from algorithms.ai_imu.config import load_config
from algorithms.ai_imu.model import (RECEPTIVE_FIELD, ModelBundle, arrays_from_state_dict, sha256_file,
                                     torch_filter)
from algorithms.ai_imu.navigator import _jsonable
from analysis.ai_imu_evaluation import dataset as ds

RPE_LENGTHS_M = (1.0, 2.0, 4.0, 8.0)
MAX_LOSS_PER_WINDOW = 100.0   # mean squared relative error per window (RMS 1000 %): only diverged runs are skipped
CHECKPOINT = "checkpoint.pt"
HISTORY = "training_history.json"
_W = {}


def rpe_windows(R, p, lengths=RPE_LENGTHS_M):
    """upstream compute_delta_p for robot path lengths (numpy): (idx_0, idx_end, length_m, R_0^T (p_end - p_0)) at
    10 Hz (indices into R[::10], p[::10]), one window start per second; None if the path is shorter than the
    shortest window. Shared by the training loss and the S5 evaluation (relative translation error)."""
    Rs, ps = R[::10], p[::10]
    dist = np.zeros(len(ps))
    dist[1:] = np.cumsum(np.linalg.norm(np.diff(ps, axis=0), axis=1))
    i0, i1, ls = [], [], []
    for k in range(0, len(ps), 10):
        for L in lengths:
            if dist[k] + L > dist[-1]:
                continue
            i0.append(k)
            i1.append(k + int(np.searchsorted(dist[k:], dist[k] + L)))
            ls.append(L)
    if not i0:
        return None
    return i0, i1, np.array(ls), np.einsum("nji,nj->ni", Rs[i0], ps[i1] - ps[i0])


def rpe_targets(R, p, lengths=RPE_LENGTHS_M):
    """rpe_windows in the upstream precompute_lost layout [idx_0, idx_end, torch dp]."""
    import torch
    w = rpe_windows(R, p, lengths)
    return None if w is None else [w[0], w[1], torch.tensor(w[3], dtype=torch.float64)]


def base_values(ai=None, rate_hz=100.0):
    from calibration.noise import NoiseModel
    ai = ai or load_config()
    return ai.upstream_values(NoiseModel.load(ai.ins.noise_model_file()), "validated", rate_hz)


def normalization(arrays):
    u = np.concatenate([a["u"] for a in arrays])
    return u.mean(axis=0), u.std(axis=0)


# --- worker processes (spawned; one torch thread each) -----------------------------------------------------------

def _worker_init(values, u_loc, u_std, folder):
    import warnings
    import torch
    torch.set_num_threads(1)
    warnings.filterwarnings("ignore", message="indexing with dtype torch.uint8")   # upstream precompute_lost
    _W["iekf"] = torch_filter(values, u_loc, u_std)
    _W["tr"] = upstream.torch_modules()[3]
    _W["to_rpy"] = upstream.numpy_iekf().to_rpy
    _W["data"] = {it["key"]: (it, a) for it, a in ds.load(folder)}
    _W["rpe"] = {}


def _loss_task(args):
    """(state_dict or None for fixed covariance, key, train, seed) -> (key, loss or None, grads or None)."""
    import torch
    state, key, train, seed = args
    iekf, tr = _W["iekf"], _W["tr"]
    _, a = _W["data"][key]
    if key not in _W["rpe"]:
        _W["rpe"][key] = rpe_targets(a["R"], a["p"])
    rpe = _W["rpe"][key]
    if rpe is None:
        return key, None, None
    fixed = state is None
    if not fixed:
        iekf.load_state_dict(state)
    iekf.train(bool(train))
    torch.manual_seed(int(seed))
    n = len(a["t_s"])
    t = torch.tensor(a["t_s"], dtype=torch.float64)
    u = torch.tensor(a["u"], dtype=torch.float64)
    ang = torch.zeros(n, 3, dtype=torch.float64)
    ang[0] = torch.tensor(_W["to_rpy"](a["rot0"]), dtype=torch.float64)
    zeros = torch.zeros(n, 3, dtype=torch.float64)
    with torch.set_grad_enabled(bool(train)):
        if fixed:
            loss = _fixed_loss(iekf, tr, rpe, t, u, ang, zeros)
        else:
            loss = tr.mini_batch_step(None, key, iekf, rpe, t, ang, zeros, zeros, u, 0)
    if not torch.is_tensor(loss):
        return key, None, None
    loss = loss / len(rpe[0])
    value = float(loss.detach())
    if not train or not math.isfinite(value) or value > MAX_LOSS_PER_WINDOW:
        return key, value, None
    iekf.zero_grad()
    loss.backward()
    grads = {k: (p.grad.detach().clone() if p.grad is not None else None) for k, p in iekf.named_parameters()}
    return key, value, grads


def _fixed_loss(iekf, tr, rpe, t, u, ang, zeros):
    """mini_batch_step with constant measurement covariance cov0 and unit Q / P0 factors (fixed mode)."""
    import torch
    keep = copy.deepcopy(iekf.initprocesscov_net.state_dict())
    with torch.no_grad():
        iekf.initprocesscov_net.factor_initial_covariance.weight.zero_()
        iekf.initprocesscov_net.factor_process_covariance.weight.zero_()
    iekf.set_Q()
    covs = iekf.cov0_measurement.unsqueeze(0).repeat(u.shape[0], 1)
    Rot, v, p, *_ = iekf.run(t, u, covs, zeros, zeros, t.shape[0], ang[0])
    iekf.initprocesscov_net.load_state_dict(keep)
    dp, dp_gt = tr.precompute_lost(Rot, p, rpe, 0)
    return -1 if dp is None else tr.criterion(dp, dp_gt)


# --- main process ---------------------------------------------------------------------------------------------------

def _evaluate(pool, state, keys, seed):
    res = pool.map(_loss_task, [(state, k, False, seed) for k in keys])
    losses = {k: v for k, v, _ in res}
    valid = [v for v in losses.values() if v is not None and math.isfinite(v)]
    return (float(np.mean(valid)) if valid else float("nan")), losses


def train(dataset_folder, out_dir, *, max_epochs=20, patience=4, workers=8, lr_scale=10.0, seed=20261214,
          time_limit_s=3600.0, min_improvement=1e-3, resume=False, progress=print):
    import torch
    torch.set_num_threads(1)
    dataset_folder, out_dir = Path(dataset_folder), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = dataset_folder / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    train_keys = [it["key"] for it in manifest["trajectories"] if it["split"] == "train"]
    val_keys = [it["key"] for it in manifest["trajectories"] if it["split"] == "validation"]
    u_loc, u_std = normalization([a for _, a in ds.load(dataset_folder, "train")])
    ai = load_config()
    values = base_values(ai)
    tr = upstream.torch_modules()[3]
    torch.manual_seed(seed)
    iekf = torch_filter(values, u_loc, u_std)
    opt = tr.set_optimizer(iekf)
    for group in opt.param_groups:
        group["lr"] *= lr_scale
    rng = random.Random(seed)
    history, start_epoch, bad = [], 1, 0
    ckpt_path = out_dir / CHECKPOINT
    ctx = mp.get_context("spawn")
    t_start = time.time()
    with ctx.Pool(workers, initializer=_worker_init, initargs=(values, u_loc, u_std, str(dataset_folder))) as pool:
        if resume and ckpt_path.exists():
            ck = torch.load(ckpt_path, weights_only=False)
            iekf.load_state_dict(ck["state"])
            opt.load_state_dict(ck["optimizer"])
            history, best, bad = ck["history"], ck["best"], ck["bad"]
            rng.setstate(ck["rng"])
            start_epoch = ck["epoch"] + 1
            progress(f"resumed after epoch {ck['epoch']} (best epoch {best['epoch']}, val {best['val_loss']:.4f})")
        else:
            fixed_val, fixed_losses = _evaluate(pool, None, val_keys, seed)
            val0, losses0 = _evaluate(pool, iekf.state_dict(), val_keys, seed)
            history.append({"epoch": 0, "train_loss": None, "val_loss": val0, "val_loss_fixed_covariance": fixed_val,
                            "steps": 0, "skipped_steps": 0, "skipped_sequences": 0, "wall_s": time.time() - t_start,
                            "val_losses": losses0, "val_losses_fixed": fixed_losses})
            best = {"epoch": 0, "val_loss": val0, "state": copy.deepcopy(iekf.state_dict())}
            progress(f"epoch 0: val {val0:.4f} (fixed covariance {fixed_val:.4f})")
        for epoch in range(start_epoch, max_epochs + 1):
            order = list(train_keys)
            rng.shuffle(order)
            losses, steps, skipped, skipped_seq, grad_norms = [], 0, 0, 0, []
            for b in range(0, len(order), workers):
                batch = order[b:b + workers]
                state = iekf.state_dict()
                res = pool.map(_loss_task, [(state, k, True, seed + 1000 * epoch + b + j)
                                            for j, k in enumerate(batch)])
                grads = [g for _, v, g in res if g is not None]
                losses += [v for _, v, g in res if g is not None]
                skipped_seq += sum(1 for _, v, g in res if g is None)
                if not grads:
                    continue
                opt.zero_grad()
                for name, p in iekf.named_parameters():
                    parts = [g[name] for g in grads if g[name] is not None]
                    p.grad = torch.stack(parts).mean(0) if parts else None
                g_norm = float(torch.nn.utils.clip_grad_norm_(iekf.parameters(), tr.max_grad_norm))
                grad_norms.append(g_norm)
                if not math.isfinite(g_norm):
                    opt.zero_grad()
                    skipped += 1
                    continue
                opt.step()
                steps += 1
            val, vlosses = _evaluate(pool, iekf.state_dict(), val_keys, seed)
            rec = {"epoch": epoch, "train_loss": float(np.mean(losses)) if losses else None, "val_loss": val,
                   "steps": steps, "skipped_steps": skipped, "skipped_sequences": skipped_seq,
                   "grad_norm_before_clip_median": float(np.median(grad_norms)) if grad_norms else None,
                   "wall_s": time.time() - t_start, "val_losses": vlosses}
            history.append(rec)
            improved = math.isfinite(val) and val < best["val_loss"] * (1.0 - min_improvement)
            if improved:
                best = {"epoch": epoch, "val_loss": val, "state": copy.deepcopy(iekf.state_dict())}
                bad = 0
            else:
                bad += 1
            progress(f"epoch {epoch}: train {rec['train_loss'] if rec['train_loss'] is None else round(rec['train_loss'], 4)}"
                     f" val {val:.4f} steps {steps} skipped {skipped}/{skipped_seq} "
                     f"{'best' if improved else f'no improvement {bad}/{patience}'} ({rec['wall_s']:.0f} s)")
            torch.save({"state": iekf.state_dict(), "optimizer": opt.state_dict(), "history": history, "best": best,
                        "bad": bad, "rng": rng.getstate(), "epoch": epoch, "seed": seed}, ckpt_path)
            stop = "early_stopping" if bad >= patience else ("time_limit" if time.time() - t_start > time_limit_s
                                                              else None)
            if stop:
                history[-1]["stop"] = stop
                break
        else:
            history[-1]["stop"] = "max_epochs"
    arrays = arrays_from_state_dict(best["state"], u_loc, u_std)
    model_id = out_dir.name
    card = {
        "model_id": model_id, "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "causal": True,
        "network": "upstream MesNet layers and weights, causal left padding (receptive field "
                   f"{RECEPTIVE_FIELD} samples = {RECEPTIVE_FIELD * 10} ms, no future input)",
        "input": "calibrated_body_gyro_accel_si", "rate_hz": 100.0,
        "normalization": {"u_loc": u_loc.tolist(), "u_std": u_std.tolist(),
                          "source": "mean / std over every sample of the training split"},
        "base_parameters": _jsonable(values),
        "learned_factors": {"q_factors": arrays["q_factors"].tolist(), "p0_factors": arrays["p0_factors"].tolist(),
                            "order": "gyro, accel, gyro_bias, accel_bias, mounting_rotation, lever_arm"},
        "training": {"dataset_id": manifest["dataset_id"], "manifest_sha256": sha256_file(manifest_path),
                     "train": train_keys, "validation": val_keys,
                     "test_never_used": [it["key"] for it in manifest["trajectories"] if it["split"] == "test"],
                     "loss": "upstream precompute_lost + criterion (MSE, sum) / number of windows: relative displacement / distance over "
                             f"{list(RPE_LENGTHS_M)} m windows", "max_epochs": max_epochs, "patience": patience,
                     "min_improvement": min_improvement, "max_loss_per_window": MAX_LOSS_PER_WINDOW, "workers": workers, "lr_scale": lr_scale,
                     "learning_rates": [g["lr"] for g in opt.param_groups], "seed": seed,
                     "best_epoch": best["epoch"], "best_val_loss": best["val_loss"],
                     "epoch0_val_loss": history[0]["val_loss"],
                     "fixed_covariance_val_loss": history[0].get("val_loss_fixed_covariance"),
                     "epochs_run": history[-1]["epoch"], "stop": history[-1].get("stop"),
                     "wall_s": time.time() - t_start},
        "environment": {"python": platform.python_version(), "torch": torch.__version__, "numpy": np.__version__,
                        "machine": platform.machine(), "system": platform.system()},
        "upstream": upstream.provenance(),
        "intended_use": "RAPTOR IMU stage S5 research: measurement-covariance adaptation of the AI-IMU IEKF at 100 Hz "
                        "on the calibrated MPU6500 body stream",
        "limitations": ["trained on synthetic trajectories only (measured MPU6500 white-noise densities, randomized "
                        "biases); no real dynamic data", "not validated on the moving robot",
                        "the pseudo-measurements carry no forward-velocity information"],
    }
    bundle = ModelBundle(arrays, card).save(out_dir)
    (out_dir / HISTORY).write_text(json.dumps(history, indent=1) + "\n", encoding="utf-8")
    progress(f"best epoch {best['epoch']} val {best['val_loss']:.4f}; bundle {bundle}")
    return bundle, history
