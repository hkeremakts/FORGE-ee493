# Stage S5 (AI-IMU) evaluation

Generated 2026-12-14T03:37:38 by `python -m algorithms.ai_imu evaluate`; data: summary.json, runs.csv (one row per trajectory and method). Simulation results unless stated otherwise; no moving-robot recording and no Raspberry Pi measurement exist.

Upstream: https://github.com/mbrossar/ai-imu-dr at 32967812139a (pinned 32967812139a, tree modified: no), MIT (third_party/ai-imu-dr/LICENSE, Copyright (c) 2019 Martin Brossard).
Learned model: `models\ai_imu\aiimu_family_v1_pilot2` (aiimu_family_v1_pilot2, weights SHA-256 d2177d392237b8fb...), dataset family_v1, best epoch 4 of 9 (early_stopping); validation loss best 0.5155, untrained 4.1056, fixed covariance 4.3140.

## Held-out synthetic trajectories (20)

Identical raw streams for every method: the 12 TEST trajectories of the synthetic family (never used for training or model selection) and the S3 vehicle scenarios C1-C3, V1-V4. ATE = RMSE of the position error over all epochs (no re-alignment), RTE = mean relative translation error over 1/2/4 m path windows, NEES every 1 s (ideal mean/dof = 1; 95 % interval fraction ideal 0.95).

| method | runs | ATE horiz. median (m) | ATE horiz. mean (m) | final horiz. median (m) | max horiz. median (m) | RTE median (%) | heading RMS median (deg) | vel. RMS median (m/s) | NEES pos./dof median | NEES pos. in 95 % | cov. failures |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 strapdown | 20 | 4.630 | 5.598 | 12.398 | 12.398 | 120.1 | 0.11 | 0.677 | 0.32 | 1.00 | 0 |
| S2 ZUPT+ZARU | 20 | 3.513 | 4.251 | 6.799 | 6.917 | 78.1 | 0.03 | 0.424 | 2382.30 | 0.17 | 0 |
| S3 NHC only | 20 | 0.453 | 1.831 | 0.194 | 1.120 | 8.3 | 0.11 | 0.074 | 0.21 | 0.72 | 0 |
| S3 NHC+ZUPT+ZARU | 20 | 0.149 | 0.735 | 0.109 | 0.478 | 6.0 | 0.03 | 0.034 | 0.27 | 0.64 | 0 |
| S5 fixed cov. | 20 | 1.361 | 7.080 | 0.273 | 3.251 | 34.8 | 0.19 | 0.161 | 0.38 | 0.52 | 0 |
| S5 learned cov. | 20 | 0.630 | 2.845 | 0.397 | 2.104 | 22.6 | 0.19 | 0.109 | 0.21 | 0.60 | 0 |

### Horizontal ATE by condition (median, m)

| condition (trajectories) | S1 strapdown | S2 ZUPT+ZARU | S3 NHC only | S3 NHC+ZUPT+ZARU | S5 fixed cov. | S5 learned cov. |
|---|---|---|---|---|---|---|
| slip (8) | 3.389 | 4.451 | 0.414 | 1.000 | 5.920 | 1.355 |
| vibration (5) | 5.779 | 6.041 | 0.323 | 0.360 | 1.011 | 0.538 |
| slow_motion (3) | 13.065 | 6.141 | 0.727 | 0.698 | 6.746 | 1.012 |
| constant_velocity (3) | 1.046 | 6.596 | 0.413 | 0.432 | 5.093 | 1.878 |
| bumps (8) | 4.287 | 4.863 | 0.368 | 0.137 | 1.819 | 0.600 |
| lever_arm (5) | 6.611 | 3.246 | 0.285 | 0.088 | 0.219 | 0.528 |
| mounting_error (4) | 8.527 | 3.207 | 0.895 | 0.412 | 0.836 | 0.780 |
| s3_compliant (3) | 4.207 | 3.220 | 0.285 | 0.044 | 0.219 | 0.528 |
| s3_violation (5) | 4.157 | 4.065 | 0.513 | 0.149 | 1.711 | 1.042 |

### Paired comparison (horizontal ATE, same trajectories)

| pair (a vs b) | trajectories | a better | median ratio a/b | geometric mean a/b |
|---|---|---|---|---|
| S5_learned vs S5_fixed | 20 | 12 | 0.780 | 0.569 |
| S5_fixed vs S3_nhc | 20 | 5 | 1.733 | 3.288 |
| S5_learned vs S3_nhc | 20 | 5 | 1.444 | 1.870 |
| S5_learned vs S3_nhc_zupt_zaru | 20 | 2 | 2.535 | 3.256 |
| S5_fixed vs S1_strapdown | 20 | 13 | 0.217 | 0.349 |

### Per trajectory (horizontal ATE, m)

| trajectory | tags | path (m) | S1 strapdown | S2 ZUPT+ZARU | S3 NHC only | S3 NHC+ZUPT+ZARU | S5 fixed cov. | S5 learned cov. |
|---|---|---|---|---|---|---|---|---|
| F048 | stop_turn,bumps,lever_arm | 15.3 | 14.816 | 4.884 | 0.530 | 0.088 | 0.492 | 0.662 |
| F049 | arcs,slip,bumps,mounting_error | 11.3 | 6.074 | 2.428 | 1.337 | 4.449 | 1.927 | 1.034 |
| F050 | slow,slow_motion,vibration,lever_arm,mounting_error | 3.1 | 13.065 | 9.938 | 0.727 | 0.698 | 1.011 | 1.012 |
| F051 | cruise,constant_velocity,slip,bumps | 11.6 | 2.100 | 6.596 | 0.413 | 0.213 | 5.093 | 1.878 |
| F052 | stop_turn,bumps,vibration,lever_arm | 6.4 | 2.795 | 2.848 | 0.083 | 0.082 | 0.168 | 0.169 |
| F053 | arcs,bumps,vibration | 16.5 | 6.012 | 6.041 | 0.122 | 0.124 | 0.146 | 0.152 |
| F054 | slow,slow_motion,slip | 2.1 | 15.158 | 0.857 | 1.518 | 0.876 | 6.746 | 1.667 |
| F055 | cruise,constant_velocity,vibration | 8.2 | 1.046 | 1.004 | 0.491 | 0.432 | 1.770 | 0.864 |
| F056 | stop_turn,slip,bumps | 7.4 | 2.620 | 3.095 | 0.210 | 0.037 | 4.061 | 0.122 |
| F057 | arcs,lever_arm | 14.9 | 6.611 | 3.246 | 0.157 | 0.148 | 0.148 | 0.235 |
| F058 | slow,slow_motion,slip,bumps,vibration | 2.0 | 5.779 | 6.141 | 0.323 | 0.360 | 9.337 | 0.538 |
| F059 | cruise,constant_velocity,slip | 16.3 | 1.024 | 9.285 | 0.063 | 4.026 | 48.673 | 8.626 |
| S3C1 | s3_compliant | 14.0 | 5.054 | 3.220 | 0.496 | 0.044 | 0.589 | 0.598 |
| S3C2 | s3_compliant | 18.9 | 4.207 | 3.779 | 0.053 | 0.093 | 0.163 | 0.272 |
| S3C3 | s3_compliant,lever_arm | 6.6 | 2.693 | 1.498 | 0.285 | 0.027 | 0.219 | 0.528 |
| S3V1 | s3_violation,slip | 19.0 | 4.157 | 4.065 | 27.319 | 1.124 | 2.022 | 1.042 |
| S3V2 | s3_violation,slip | 8.5 | 0.883 | 4.837 | 0.414 | 1.535 | 56.134 | 35.208 |
| S3V3 | s3_violation,bumps | 8.5 | 0.812 | 4.841 | 0.512 | 0.149 | 1.711 | 1.251 |
| S3V4_2 | s3_violation,mounting_error | 14.0 | 6.371 | 3.215 | 0.513 | 0.063 | 0.528 | 0.500 |
| S3V4_5 | s3_violation,mounting_error | 14.0 | 10.683 | 3.198 | 1.064 | 0.126 | 0.662 | 0.548 |

## Causal inference

S3V1: raw accel x + 3 m/s^2, gyro z - 0.5 rad/s from sample K on (sample index 4500). Outputs before the perturbation must be bit-identical.

| method | outputs before | max |dp| before (m) | max |d meas. var.| before | max |dp| after (m) | causal |
|---|---|---|---|---|---|
| S5 fixed cov. | 1500 | 0.000 | 0.000 | 513.946 | yes |
| S5 learned cov. | 1500 | 0.000 | 0.000 | 98.641 | yes |

## Real MPU-6500 recordings (no dynamic ground truth)

No moving-robot recording with ground truth exists. Static: the truth is p = 0, v = 0 (drift). Hand rotations: only the vertical rotation angle has a reference; the hand motion violates the vehicle (NHC) assumption of S3 and S5.

Static 10 min recording IMUSTATICV1 (truth: at rest):

| method | final horiz. drift (m) | final vert. drift (m) | final speed (m/s) | status | P finite |
|---|---|---|---|---|---|
| S1 strapdown | 2.08e+04 | 273.311 | 122.154 | ok | yes |
| S2 ZUPT+ZARU | 0.007 | 0.002 | 0.020 | ok | yes |
| S3 NHC+ZUPT+ZARU | 0.006 | 0.002 | 0.018 | ok | yes |
| S5 fixed cov. | 3058.404 | 503.536 | 16.175 | ok | yes |
| S5 learned cov. | 3408.455 | 507.565 | 7.847 | ok | yes |

Raw file unchanged by the replay: yes.

Hand-rotation recordings (reference: the vertical rotation angle only):

| method | recordings | |rot. error| median (deg) | |rot. error| max (deg) | final horiz. median (m) | final horiz. max (m) | non-finite P |
|---|---|---|---|---|---|---|
| S3 NHC+ZUPT+ZARU | 14 | 2.32 | 5.45 | 0.867 | 8.468 | 0 |
| S5 fixed cov. | 14 | 2.28 | 5.42 | 72.922 | 971.587 | 0 |
| S5 learned cov. | 14 | 2.30 | 5.32 | 49.490 | 510.190 | 0 |

## Pretrained-model compatibility

- Source: upstream README: https://www.dropbox.com/s/77kq4s7ziyvsrmi/temp.zip (iekfnets.p + normalize_factors.p, trained on KITTI)
- Download: failed: the link returns a Dropbox 'Error' HTML page (104 kB), no zip archive; no other official mirror is referenced
- State-dict keys / shapes identical to upstream: yes / yes; upstream state dict loads into the causal variant.
- numpy run-time network vs torch causal network: max relative difference 4.75e-08.
- with identical weights the causal network output at sample k equals the upstream (centred, non-causal) output at k - 8: the upstream network looks 8 samples (80 ms) into the future; the causal variant removes that look-ahead (max relative difference at that delay 0.00e+00).
- KITTI weights would load (same keys and shapes) but are not transferable without re-training: trained on a car (OXTS RT3003 navigation-grade IMU, 5-15 m/s, KITTI normalization factors u_loc/u_std), whereas RAPTOR is a 0.05-0.8 m/s ground robot with a consumer MPU-6500; the network input normalization and the base covariances differ. Body axes are compatible (KITTI OXTS x forward, y left, z up = RAPTOR FLU), units are SI in both.

## Run-time latency (PC)

AMD64 / Windows / Python 3.11.4; 30000 samples of IMUSTATICV1_MPU6500_10M_20261212_214555; single process, one thread, no I/O; full pipeline per raw sample (calibration + navigation); components timed inside the full pipeline. Target 10000.0 us per sample.

| pipeline | mean (us) | median (us) | p99 (us) | max (us) |
|---|---|---|---|---|
| S3 NHC+ZUPT+ZARU | 625.5 | 613.2 | 2042.9 | 1.09e+04 |
| S5 fixed cov. | 814.0 | 925.2 | 1681.0 | 2.52e+04 |
| S5 learned cov. | 951.6 | 1078.6 | 1873.8 | 9889.8 |

| pipeline | component | mean (us) | p99 (us) |
|---|---|---|---|
| S5 fixed cov. | iekf_propagate | 156.3 | 349.7 |
| S5 fixed cov. | iekf_update | 364.6 | 742.1 |
| S5 learned cov. | iekf_propagate | 163.4 | 345.4 |
| S5 learned cov. | iekf_update | 387.7 | 747.9 |
| S5 learned cov. | network_step | 84.6 | 178.4 |

PC measurement only. Raspberry Pi (ARM64) not measured: the run-time path needs numpy only (no torch, scipy or matplotlib; upstream imports are satisfied by placeholders), so it is expected to run there, at a latency still to be measured.

Wall time per part (s): synthetic 82, causality 19, real_data 534, compatibility 0, benchmark 66.
