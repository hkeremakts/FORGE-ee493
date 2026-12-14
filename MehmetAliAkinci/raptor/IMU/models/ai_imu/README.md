# AI-IMU (stage S5) model bundles

Weights (`*.npz`), training checkpoints (`*.pt`) and the synthetic training data are Git-ignored and stay local.
Tracked: the model cards (`model.json`), `SHA256SUMS`, training histories and logs, and the exact training scripts.
Run-time loading: `algorithms.ai_imu.model.ModelBundle.load(dir)` verifies `weights_sha256` of the card and refuses
non-causal bundles or a rate / gravity mismatch (`python -m algorithms.ai_imu model-info [--model DIR]`).

## aiimu_family_v1_pilot2 (configured in `configs/ins/ai_imu.yaml`)

| item | value |
|---|---|
| status | research candidate, synthetic data only; NOT validated on a moving robot or on the Raspberry Pi |
| architecture | upstream AI-IMU `MesNet` (Conv1d 6-32 k 5, ReLU, Dropout 0.5, Conv1d 32-32 k 5 dilation 3, ReLU, Dropout 0.5, Linear 32-2, Tanh) with causal left padding (receptive field 17 samples = 170 ms, no future input) + upstream `InitProcessCovNet` (6 learned Q and 6 learned P0 factors) |
| input | calibrated body-frame gyro (rad/s) and accelerometer (m/s^2) at 100 Hz, normalized by `normalization.u_loc / u_std` of the card (mean / std over the training split) |
| output | lateral and vertical pseudo-measurement variances = base (4e-3 (m/s)^2) x 10^(3 tanh(z)) |
| training data | `family_v1`: 60 synthetic trajectories (seed base in `analysis/ai_imu_evaluation/dataset.py`), split by whole trajectory before training: 40 train / 8 validation / 12 test; manifest SHA-256 in the card and in SHA256SUMS |
| noise | measured MPU6500 noise model (`configs/noise/mpu6500_noise_model.yaml`) through the S1 synthetic error model; profile B calibration front end |
| loss | upstream `precompute_lost` relative displacement over 1 / 2 / 4 / 8 m windows, per-window mean |
| optimisation | upstream `set_optimizer` groups (Adam) with learning rates x 10 (1e-3), clipping to upstream `max_grad_norm` = 1, batch of 8 trajectories, seed 20261214 |
| stopping | early stopping, patience 5, max 24 epochs, time limit 2 h: stopped after epoch 9, best epoch 4 |
| validation loss | 0.516 (best) vs 4.106 untrained and 4.314 fixed covariance |
| wall time | 2388 s on 8 CPU worker processes (AMD64, Windows, Python 3.11.4, torch 2.7, numpy 1.24.3) |
| held-out result | [results/ai_imu/report.md](../../results/ai_imu/report.md): horizontal ATE geometric mean x0.57 vs fixed covariance on 20 held-out trajectories; still worse than S3 |
| weights SHA-256 | `d2177d392237b8fb...` (full value in `model.json` and `SHA256SUMS`) |

Pilot 1 (`aiimu_family_v1_pilot1/train.log`, stopped by hand after epoch 1) used the upstream absolute `max_loss`
= 20 and the "skip if gradient norm > 3 max_grad_norm" rule: 0 of 5 optimizer steps were accepted, because the
fixed-covariance filter fails exactly on the constraint-violation trajectories the network has to learn. Pilot 2
normalizes the loss per window and keeps only the clipping (documented in `algorithms/ai_imu/train.py`).

## Reproduce (from `raptor/IMU`, PC with torch)

    python -m algorithms.ai_imu build-dataset            # datasets/synthetic/ai_imu/family_v1 (deterministic, ~1 min)
    python models/ai_imu/run_pilot2.py                   # pilot 2 training (~40 min, 8 workers); --resume continues
    python -m algorithms.ai_imu model-info               # verify the card and the checksum
    python -m algorithms.ai_imu evaluate                 # results/ai_imu (report.md, summary.json, runs.csv)
    sha256sum -c models/ai_imu/aiimu_family_v1_pilot2/SHA256SUMS   # run from raptor/IMU/models/ai_imu/aiimu_family_v1_pilot2
                                                         # (the manifest line is relative to raptor/IMU)

Bit-identical weights are not guaranteed across torch versions or CPU types (floating-point reduction order in the
8 worker processes); the dataset, the split and the training schedule are deterministic.
