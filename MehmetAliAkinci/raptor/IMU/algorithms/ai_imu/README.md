# AI-IMU dead reckoning (IMU stage S5)

Status 2026-12-14: **offline complete** (integration, causal model, training, synthetic evaluation against S1-S3,
static real replay, simulated live). **Not physically validated**: no moving-robot recording with ground truth
exists, the Raspberry Pi was not used, and the learned model is trained on synthetic data only.

Reference: M. Brossard, A. Barrau, S. Bonnabel, "AI-IMU Dead-Reckoning", IEEE T-IV 2020. Upstream source:
https://github.com/mbrossar/ai-imu-dr (MIT, Copyright (c) 2019 Martin Brossard), cloned unmodified into
`third_party/ai-imu-dr` at commit `32967812139af82cf12654c93438bf9065b7a241` (Git-ignored; `upstream.py`
records URL, pinned commit, checked-out commit and whether the tree is modified in every result's metadata).
Continuation notes: [HANDOFF.md](HANDOFF.md). Evaluation: [report](../../results/ai_imu/report.md).

## Pipeline

    raw MPU6500 sample --calibration.ImuCalibrator (profile, mounting)--> calibrated body-frame sample (100 Hz)
      --S1 front end (StrapdownNavigator: stationary leveling, timestamp / gap / duplicate / saturation policy)-->
      --upstream NUMPYIEKF.propagate + update per accepted sample (this stage)--> AiImuNavOutput

S5 is a subclass of the S1 navigator that replaces only `_propagate` (extracted from `StrapdownNavigator.process`
without behavior change), so calibration, mounting, startup, integrity flags, outputs, replay and live operation are
shared with S1-S3. It does not import or depend on S4 (RINS-W) and S2/S3 code is not used at run time.

Reused from upstream without copying (`upstream.py`):

| upstream | use |
|---|---|
| `utils_numpy_filter.NUMPYIEKF` | IEKF state (Rot, v, p, b_omega, b_acc, Rot_c_i, t_c_i), 21-state right-invariant covariance, `propagate`, `propagate_cov`, `update`, `state_and_cov_update`, `so3exp`, `sen3exp`, `normalize_rot`, `from_rpy` / `to_rpy` |
| `utils_torch_filter.TORCHIEKF`, `MesNet`, `InitProcessCovNet` | differentiable filter and covariance networks (training) |
| `train_torch_filter` | `mini_batch_step`, `precompute_lost`, `set_optimizer` (learning rates, weight decay), `criterion`, `max_grad_norm` |

Compatibility shims, none of which changes the mathematics: placeholders for absent matplotlib / termcolor / scipy /
torch at import time (the numpy run time needs only numpy) and the alias `torch.gesv(B, A) = torch.linalg.solve(A, B)`
(removed from torch in 1.2; used by the upstream torch update).

## Adaptation to RAPTOR

| item | upstream (KITTI car) | RAPTOR S5 |
|---|---|---|
| input | OXTS IMU, 100 Hz, no calibration | MPU6500 6-axis 100 Hz after `ImuCalibrator` (profile A/B/C: bias, scale, misalignment, temperature) and the mounting transform |
| frames | IMU frame, car frame through Rot_c_i | body FLU (S1 conventions); Rot_c_i = residual mounting rotation (P0 (1 deg)^2), t_c_i = -l, l = constraint point - IMU (as in S3) |
| time | t from file | integer sensor timestamps; S1 gap policy (bridged gaps flagged, large gaps reset) |
| initialization | ground-truth roll/pitch/yaw and velocity | S1 stationary leveling (roll, pitch; yaw 0), velocity 0 |
| process noise Q | hand-tuned constants | MPU6500 noise model: N^2 x 100 Hz, K^2 x 100 Hz (largest axis; upstream Q is isotropic) |
| P0 | constants | S1 / noise-model bias sigmas, leveling tilt sigma |
| pseudo-measurement variance | cov_lat 1, cov_up 10 (cars) | 4e-3 (m/s)^2 at 100 Hz = the S3 information rate (0.02 m/s every 0.1 s) |
| network | `MesNet`, symmetric padding: output at k uses u[k-8 .. k+8] | identical weights, **causal** left padding: output at k uses u[k-16 .. k] only (80 ms later than upstream at equal weights) |
| run time | torch, offline batch | numpy streaming (`CausalMesNet.step`, 17-sample state), one IEKF step per sample |

Causality: the upstream network is non-causal (80 ms look-ahead); a live filter cannot use it. The causal variant
keeps the layer shapes, so upstream / RAPTOR state dicts load into either; with identical weights the causal output at
k equals the upstream output at k - 8 exactly (tested). Training and inference both use the causal variant.

## Modes

- `fixed`: constant pseudo-measurement variances (upstream IEKF + RAPTOR Q / P0). Needs numpy.
- `learned`: variances from the causal network of a model bundle; learned Q / P0 factors (`InitProcessCovNet`)
  multiply the base values. Needs numpy and a bundle (`model.json` card + `model.npz`, SHA-256 checked; only causal
  bundles with matching rate and gravity load).

Covariance outputs: `IekfCovariance` maps the right-invariant 21-state P to the S1 15-state left error
(dp, dv, dtheta, dbg, dba; J = [[-[p]x, I], [-[v]x, I], [I], [I], [I]] blocks), so S1-S3 sigma columns and NEES apply.
Health checks every 100 samples: finiteness, relative asymmetry, smallest eigenvalue.

## Results (2026-12-14; full tables in the [report](../../results/ai_imu/report.md))

Simulation unless stated. Held-out set: 12 TEST trajectories of the synthetic family (split by whole trajectory
before training; never used for training or model selection) + the 8 S3 vehicle scenarios C1-C3, V1-V4 (evaluation
seeds); identical raw streams for every method. Horizontal ATE (RMSE of the position error, no re-alignment):

| method | median (m) | mean (m) | RTE median (%) | NEES pos./dof median |
|---|---|---|---|---|
| S1 strapdown | 4.630 | 5.598 | 120.1 | 0.32 |
| S2 ZUPT+ZARU | 3.513 | 4.251 | 78.1 | 2382 |
| S3 NHC only | 0.453 | 1.831 | 8.3 | 0.21 |
| S3 NHC+ZUPT+ZARU | 0.149 | 0.735 | 6.0 | 0.27 |
| S5 fixed covariance | 1.361 | 7.080 | 34.8 | 0.38 |
| S5 learned covariance | 0.630 | 2.845 | 22.6 | 0.21 |

- **Learned vs fixed (S5):** better on 12 of 20 trajectories, geometric-mean ATE ratio 0.57; the gain is on slip
  (median 5.92 -> 1.36 m), slow motion (6.75 -> 1.01 m) and constant velocity (5.09 -> 1.88 m). It is worse on
  some compliant trajectories (S3 C3 0.22 -> 0.53 m). Validation loss 0.516 vs 4.314 (fixed).
- **S5 vs S3:** S5 learned is worse than S3 NHC-only on 15 of 20 (geometric mean x1.87) and than S3 NHC+ZUPT+ZARU
  on 18 of 20 (x3.26). AI-IMU has no ZUPT / ZARU and no constraint gating; S3 has both. Worst S5 cases: S3 V2 slip
  (35.2 m), F059 constant-velocity cruise with slip (8.6 m).
- **Covariance consistency:** no covariance-health failure in any run; position NEES per dof median 0.21 (S5 learned):
  conservative; 60 % of epochs inside the 95 % chi-square bound.
- **Causality:** a raw perturbation from sample K leaves all earlier outputs and variances bit-identical (both modes).
- **Real data (no dynamic ground truth):** 10 min static IMUSTATICV1: S5 fixed 3058 m, learned 3408 m horizontal
  drift vs S1 2.08e4 m and S2/S3 0.006-0.007 m: without a stationary update the forward channel is the unaided INS.
  14 hand-rotation recordings: vertical rotation error median 2.28-2.30 deg (S3 2.32 deg); final horizontal median
  49-73 m (hand motion violates the vehicle constraint; S3 0.87 m with ZUPT).
- **Latency (PC, one thread):** S5 fixed 814 us, learned 952 us mean per sample (S3 626 us); network step 85 us.
  10 ms budget at 100 Hz. Pi not measured.
- **Pretrained KITTI weights:** the upstream Dropbox link returns an error page; structural compatibility verified
  (keys and shapes load into the causal variant); not transferable without retraining (car, 5-15 m/s, other IMU and
  normalization).

**Decision:** keep S5 as a research baseline (mode `fixed` default, `learned` opt-in); do not replace S3.
**Alternatives considered:** more training / hyperparameter search; adding ZUPT or a chi-square gate to S5.
**Reason:** the bounded pilot already beat fixed covariance, the task forbids exhaustive search, and adding
ZUPT / gating would make S5 a variant of S3 rather than AI-IMU; that hybrid belongs to S6.

## Limitations

- Trained and tested on synthetic data generated with the same models (noise model, vehicle kinematics) as the
  filter: an optimistic setting. No real moving-robot data with ground truth exists (S7).
- 40 training trajectories, one bounded pilot (no hyperparameter search); the result is a feasibility check.
- The network sees only the calibrated IMU (as upstream); it cannot detect slip that leaves no IMU signature.
- No ZUPT / ZARU: S5 drifts while stationary (static replay); the S2/S3 detectors are not part of AI-IMU.
- Mounting and lever arm unmeasured (assumed identity / zero), as for S3.

## Commands (from `raptor/IMU`)

    python -m algorithms.ai_imu show-config [--mode fixed|learned]
    python -m algorithms.ai_imu validate [file]
    python -m algorithms.ai_imu build-dataset                   # datasets/synthetic/ai_imu/family_v1 (Git-ignored, ~1 min)
    python -m algorithms.ai_imu train                           # bounded pilot (torch, PC; defaults = pilot 2, ~40 min)
    python models/ai_imu/run_pilot2.py [--resume]               # exact command of the trained model
    python -m algorithms.ai_imu model-info                      # card, SHA-256 and run-time compatibility
    python -m algorithms.ai_imu replay IMUSTATICV1 --mode fixed
    python -m algorithms.ai_imu live --simulate --profile A --duration-s 45   # simulated register-level sensor
    python -m algorithms.ai_imu benchmark
    python -m algorithms.ai_imu evaluate                        # results/ai_imu/report.md (~12 min, 8 workers)
    python -m unittest tests.test_ai_imu

## Raspberry Pi (ARM64) preparation, not executed

The run time needs Python 3.9+, numpy and PyYAML; torch, matplotlib and scipy are not imported by the replay / live
path. The weights are a 53 kB `.npz` (float64), loaded with numpy only. Per-sample cost on the development PC is in
the report (benchmark). The Pi was not accessed: latency, numpy BLAS behavior and thermal throttling on ARM64 are
unmeasured. Training stays on the PC.
