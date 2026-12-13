# RINS-W (stage S4) - partially implemented (S4.1 integration)

M. Brossard, A. Barrau, S. Bonnabel, "RINS-W: Robust Inertial Navigation System on Wheels", IROS 2019
(arXiv:1903.02210); code https://github.com/mbrossar/RINS-W. Roadmap: [../../RESEARCH.md](../../RESEARCH.md).
Origin of every vendored file and every change: [PROVENANCE.md](PROVENANCE.md). Next steps: [HANDOFF.md](HANDOFF.md).

**Status:** the upstream invariant EKF and the upstream IMUNet zero-velocity detector run on the RAPTOR calibrated
MPU6500 stream, causally, in replay and in simulated live operation. **There is no trained RAPTOR detector.** By
default the pipeline uses the S2 rule-based stationary detector as an explicitly labelled *heuristic fallback*.
Outputs from that configuration are NOT RINS-W results. Not validated on a moving robot, not run on the Pi.

## What is reused and what is RAPTOR code

| part | source |
|---|---|
| invariant EKF (state, propagation, Jacobians, pseudo-measurement update, retraction, initial bias/attitude) | upstream `iekf.py`, unchanged except API fixes |
| zero-velocity CNN (dilated causal convolutions, receptive field 511 samples = 5.1 s at 100 Hz) | upstream `networks.IMUNet`, unchanged; RAPTOR input width 6 (no magnetometer) |
| covariance network | upstream `BBBNet`, untrained as in the upstream release: constant (1, 2, 3) m/s |
| streaming wrapper (one sample at a time, same math as upstream `forward`) | `filter.py` (tested identical to upstream to 1e-12) |
| lever-arm extension of the pseudo-measurement | `filter.py` (`update_lever`; identical to upstream for l = 0) |
| calibration, mounting, timestamps, gaps | existing `calibration.ImuCalibrator`, `MountingTransform`, as in S1-S3 |
| model loading, model card checks, heuristic fallback | `detector.py` |
| pipeline, CLI | `navigator.py`, `cli.py`, `configs/ins/rins_w.yaml` |

## Frames, units, timing

Input: the calibrated sample of `calibration/` (profile B by default: 30 s startup gyro bias window), rotated by the
mounting transform into the vehicle body frame x forward, y left, z up. That is the upstream RINS-W body
convention, and the navigation frame is z up with g = (0, 0, -9.80665), so no axis remapping is needed.
`dt` comes from the sensor timestamps; a gap above `timing.max_bridge_s` (0.05 s) is bridged in one step and the
status becomes `degraded`. The filter starts after `N_init` (200 = 2 s) calibrated stationary samples (upstream
uses 1000 at 100 Hz on KAIST; RAPTOR already has the 30 s startup bias, see LOG). Process noise Q comes from the
MPU6500 noise model (`configs/noise/mpu6500_noise_model.yaml`) as per-sample variances.

Lever arm: `lever_arm_m` (constraint point - IMU, body frame, default 0) constrains the velocity of the wheel-axle
point, `R^T v + w x l`, instead of the IMU velocity (upstream assumes the IMU sits on the constraint point).
The mounting and the lever arm are NOT measured yet (assumed identity / zero, same as S3).

## Detector modes (`detector.kind`)

- `auto` (default): trained IMUNet if `detector.weights` and `detector.model_card` are set, else the heuristic
  fallback.
- `imunet`: trained IMUNet required; fails if no model is configured.
- `heuristic`: S2 `StationaryDetector`, probability 1 or 0. Every output row has `zupt_source=heuristic_fallback`
  and `metadata.json` has `detector_is_trained_model: false` and a WARNING.

A trained model is loaded only with a model card (`raptor-rins-w-model-card/1`) whose sha256 matches the weights
file, `training_status: trained`, the RAPTOR input channels, frame `body_flu`, 100 Hz, and the training record id.
Random-weight networks are refused by the pipeline unless `allow_untrained_detector=True` (tests only).
The upstream KAIST weights are recognised and refused (they need a magnetometer).

## Use (from `raptor/IMU`; needs torch, PC only so far)

```bash
pip install torch                                            # CPU wheel; not in requirements.txt (see HANDOFF)
python -m algorithms.rins_w show-config
python -m algorithms.rins_w replay RECORDING --out OUT_DIR   # raw recording; writes navigation.csv, metadata.json
python -m algorithms.rins_w live --simulate --fast            # synthetic square path, paced or --fast
python -m algorithms.rins_w check-weights FILE [--model-card CARD]
python -m unittest tests.test_rins_w -v                      # 27 focused tests, about 20 s
```

## Evidence so far (synthetic; PC)

- Streaming wrapper reproduces upstream `BaseIEKF.forward` to 1e-12 (rotation, velocity, position, covariance).
- Lever-arm Jacobian matches finite differences (1e-7); the lever update equals upstream for l = 0.
- IMUNet streaming equals the batch network (1e-5) and is causal (future samples do not change past outputs).
- Oracle (truth) zero-velocity labels, tight pseudo-measurement std 0.05 m/s: square path horizontal RMSE < 0.1 m;
  pivot with lever arm < 0.05 m and more than 5x better than with the lever ignored. The oracle is a TEST-ONLY
  detector and shows only that the filter integration is correct.
- Heuristic fallback, upstream std (1, 2, 3) m/s: square 3.2 m, curves 2.4 m horizontal RMSE (scratch run, eval
  seeds), comparable to S2 combined (3.22 m on the square). The S2 rule marks constant-velocity cruising as
  stationary (2038 ZUPT steps vs 402 truly stationary on the curves), which is the known S2 limitation.
- Simulated live (PC): mean 0.56 ms, p99 1.4 ms per sample, 0 overruns against the 10 ms budget.

## Limitations

No trained detector (no labelled RAPTOR data yet); pseudo-measurement std not tuned; torch on the Pi not installed
or timed; no hardware live runner (`live` without `--simulate` exits 3); no moving-robot ground truth.
