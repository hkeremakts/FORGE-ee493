# RINS-W S4.2: pilot detector training and S1-S4 comparison (SYNTHETIC ONLY)

Generated 2026-12-13T22:11:19+00:00 by `python -m analysis.rins_w_evaluation evaluate` (record `maa-2026-12-13-rins-w-s4-2`). **SYNTHETIC ONLY (generated trajectories and scenarios); no robot data; PC CPU timing, not the Raspberry Pi; no physical validation.** Numbers below are simulation results; they say nothing about the robot until robot recordings with ground truth exist.

## Training (pilot, CPU, bounded)

- Data: SYNTHETIC ONLY: analysis.rins_w_evaluation.trajectories (VehicleTrajectory missions, measured MPU6500 noise model, calibration profile B); no real robot data.
- Partitions (complete trajectories, disjoint seeds): train 64 trajectories / 1.464 h / stationary 0.3499; val 16 trajectories / 0.357 h / stationary 0.3539; test 16 trajectories / 0.361 h / stationary 0.3517.
- Upstream IMUNet (76785 parameters, 6 inputs), VLoss pos_weight 1.8581, 12 epochs x 100 steps, best epoch 6 (val loss 81.76956), early_stopping, 256.1 s, torch 2.15.0+cu132.
- Weights sha256 `e170233fe146f65f53acbe739450758467f63ebcecb539faeed16a3dd2b51b76` (not in Git).

## Detectors on the held-out TEST trajectories (pooled, threshold 0.98 for the learned model)

| detector | precision | recall | F1 | false-stop s | false-stop rate in motion | constant-velocity declared stationary | slow motion declared stationary | vibrating rest detected | missed stops / stops |
|---|---|---|---|---|---|---|---|---|---|
| imunet_learned | 0.938 | 0.071 | 0.131 | 2.1 | 0.003 | 0.000 | 0.004 | 0.296 | 88 / 155 |
| heuristic_fallback | 0.386 | 0.307 | 0.342 | 223.1 | 0.265 | 0.399 | 0.280 | 0.018 | 101 / 155 |
| oracle | 1.000 | 1.000 | 1.000 | 0.0 | 0.000 | 0.000 | 0.000 | 1.000 | 0 / 155 |

Learned model, both thresholds (validation selects the epoch only):

| partition | threshold | precision | recall | F1 | false-stop s |
|---|---|---|---|---|---|
| val | 0.5 | 0.551 | 0.224 | 0.318 | 83.2 |
| val | 0.98 | 0.865 | 0.044 | 0.083 | 3.1 |
| test | 0.5 | 0.727 | 0.262 | 0.385 | 44.9 |
| test | 0.98 | 0.938 | 0.071 | 0.131 | 2.1 |

## Navigation on identical synthetic inputs: horizontal position RMSE (m), common epochs

| scenario | S1 | S2 | S3 | S4 heuristic | S4 learned | S4 oracle |
|---|---|---|---|---|---|---|
| 03 | 16.823 | 16.823 | 1.291 | 2.223 | 2.223 | 0.095 |
| 05 | 46.676 | 0.022 | 0.019 | 0.489 | 9.348 | 0.081 |
| 06 | 20.885 | 0.319 | 0.319 | 0.317 | 19.311 | 0.384 |
| 07 | 27.323 | 14.765 | 12.616 | 14.531 | 5.409 | 1.273 |
| 08 | 292.761 | 1.366 | 0.375 | 0.305 | 33.319 | 5.216 |
| 09a | 16.445 | 0.028 | 0.019 | 0.160 | 0.659 | 0.094 |
| 09b | 7.846 | 1.858 | 0.083 | 1.453 | 0.216 | 0.229 |
| 10 | 4.171 | 0.161 | 0.040 | 0.149 | 0.679 | 0.032 |
| 11a | 20.490 | 0.457 | 0.252 | 1.486 | 9.684 | 0.062 |
| 11b | 19.911 | 15.480 | 11.292 | 1.540 | 1.550 | 0.044 |
| 16 | 16.637 | 0.942 | 0.942 | 0.842 | 0.535 | 0.137 |
| 17a | 23.066 | 0.005 | 0.005 | 0.000 | 14.874 | 0.000 |
| 17b | 23.061 | 16.923 | 12.981 | 17.303 | 14.975 | 12.904 |
| 17c | 23.065 | 0.714 | 0.714 | 0.716 | 14.878 | 12.831 |
| c1_square | 5.139 | 3.274 | 0.044 | 3.097 | 1.076 | 0.311 |
| c2_curves | 4.320 | 3.880 | 0.095 | 2.362 | 0.351 | 0.321 |

Final horizontal error (m) / mean position NEES (3 dof, consistent = 3) / ZUPT steps while truly moving:

| scenario | S1 | S2 | S3 | S4_heuristic | S4_learned | S4_oracle |
|---|---|---|---|---|---|---|
| 03 | 31.04 / 37.8 / - | 31.04 / 37.8 / 0 | 0.69 / 174.1 / 0 | 0.14 / 1.6 / 0 | 0.14 / 1.6 / 0 | 0.06 / 0.9 / 0 |
| 05 | 120.80 / 1.4 / - | 0.03 / 0.4 / 14 | 0.02 / 0.4 / 14 | 0.73 / 59.6 / 157 | 23.22 / 0.7 / 0 | 0.10 / 0.6 / 0 |
| 06 | 52.74 / 1.1 / - | 0.00 / 429.2 / 462 | 0.00 / 429.2 / 462 | 0.01 / 1549694.9 / 4586 | 48.42 / 4.6 / 0 | 0.33 / 1.2 / 0 |
| 07 | 70.49 / 1.2 / - | 21.00 / 275247.5 / 391 | 21.25 / 4310.5 / 291 | 20.00 / 7783538.2 / 4004 | 15.46 / 0.5 / 0 | 0.59 / 0.5 / 0 |
| 08 | 749.89 / 1.0 / - | 0.23 / 1.0 / 836 | 0.14 / 0.2 / 836 | 0.21 / 0.4 / 8361 | 35.96 / 1.8 / 0 | 1.01 / 0.6 / 0 |
| 09a | 40.86 / 1.1 / - | 0.04 / 0.5 / 9 | 0.02 / 0.3 / 9 | 0.09 / 72.9 / 99 | 0.34 / 0.6 / 0 | 0.11 / 0.4 / 0 |
| 09b | 18.00 / 1.1 / - | 0.86 / 813.1 / 94 | 0.02 / 0.4 / 3 | 0.77 / 1383.5 / 1371 | 0.15 / 0.8 / 0 | 0.30 / 1.3 / 0 |
| 10 | 11.24 / 1.0 / - | 0.12 / 1.6 / 0 | 0.02 / 0.2 / 0 | 0.30 / 6.9 / 7 | 0.54 / 16.7 / 44 | 0.02 / 6.9 / 0 |
| 11a | 53.75 / 0.9 / - | 0.66 / 1.4 / 5 | 0.59 / 0.6 / 5 | 0.77 / 563.1 / 56 | 24.91 / 1.0 / 0 | 0.06 / 2.1 / 0 |
| 11b | 53.36 / 0.9 / - | 2.70 / 0.6 / 0 | 32.59 / 0.3 / 0 | 0.70 / 0.6 / 0 | 4.21 / 0.4 / 0 | 0.05 / 1.0 / 0 |
| 16 | 41.46 / 1.2 / - | 1.66 / 1668.3 / 187 | 1.66 / 1668.3 / 187 | 1.48 / 3516.8 / 2114 | 0.29 / 1.0 / 0 | 0.22 / 45.6 / 0 |
| 17a | 61.10 / 1.0 / - | 0.01 / 0.2 / 0 | 0.01 / 0.2 / 0 | 0.00 / - / 0 | 37.18 / 2.6 / 0 | 0.00 / - / 0 |
| 17b | 61.09 / 1.0 / - | 30.79 / 403302.0 / 593 | 25.80 / 6898.5 / 493 | 30.08 / 27390399.4 / 6013 | 37.49 / 2.7 / 0 | 3.38 / 2.8 / 0 |
| 17c | 61.10 / 1.0 / - | 1.24 / 1062.0 / 637 | 1.24 / 1062.0 / 637 | 1.24 / 1138661663.8 / 6369 | 37.19 / 2.6 / 0 | 3.38 / 2.8 / 0 |
| c1_square | 13.94 / 0.9 / - | 0.00 / 12314.0 / 188 | 0.04 / 0.8 / 4 | 1.68 / 109625.1 / 2244 | 0.61 / 1.8 / 0 | 0.48 / 1.6 / 0 |
| c2_curves | 10.85 / 1.1 / - | 4.46 / 5463.2 / 136 | 0.04 / 0.2 / 2 | 3.00 / 63055.5 / 1696 | 0.87 / 1.2 / 0 | 0.47 / 2.0 / 0 |

Detectors on the named scenarios (F1 / false-stop s):

| scenario | heuristic | learned | oracle |
|---|---|---|---|
| 03 | - / 0.0 | - / 0.0 | 1.00 / 0.0 |
| 05 | 0.91 / 1.6 | - / 0.0 | 1.00 / 0.0 |
| 06 | 0.45 / 45.9 | - / 0.0 | 1.00 / 0.0 |
| 07 | 0.54 / 40.0 | - / 0.0 | 1.00 / 0.0 |
| 08 | 0.48 / 83.6 | - / 0.0 | 1.00 / 0.0 |
| 09a | 0.88 / 1.0 | - / 0.0 | 1.00 / 0.0 |
| 09b | 0.61 / 13.7 | - / 0.0 | 1.00 / 0.0 |
| 10 | 0.61 / 0.1 | 0.68 / 0.4 | 1.00 / 0.0 |
| 11a | 0.67 / 28.6 | - / 0.0 | 1.00 / 56.5 |
| 11b | 0.08 / 0.2 | - / 0.0 | 1.00 / 56.5 |
| 16 | 0.71 / 21.1 | 0.27 / 0.0 | 1.00 / 0.0 |
| 17a | 0.99 / 0.0 | - / 0.0 | 1.00 / 0.0 |
| 17b | 0.13 / 60.1 | - / 0.0 | 1.00 / 0.0 |
| 17c | 0.14 / 63.7 | - / 0.0 | 1.00 / 0.0 |
| c1_square | 0.50 / 22.4 | - / 0.0 | 1.00 / 0.0 |
| c2_curves | 0.34 / 17.0 | - / 0.0 | 1.00 / 0.0 |

## Acceptance rule (fixed before the evaluation)

- (a) held-out F1 learned 0.131 vs heuristic 0.342; false stops 2.1 s vs 223.1 s -> no
- (b) geometric-mean horizontal RMSE learned 3.093 m vs heuristic 1.160 m; much worse on ['05', '06', '08', '09a', '10', '11a', '17a', '17c'] -> no
- Learned model is an improvement: **no**. Runtime default: heuristic_fallback (unchanged: synthetic-only training, weights not in Git).

## Causality, loading, replay, simulated live, CPU latency

- Model loading through the model card: sha256 match yes, source `imunet_trained`.
- Streaming vs batch: max |diff| 1.19e-07 over 1500 samples; a change of later samples changes earlier outputs by 0.00e+00 (causal).
- Replay (generated stationary, 45 s, recorder format (tests.calibration_fixtures)) with the model configured: 1300 outputs, ZUPT fraction 0.0, final horizontal 0.5736 m, metadata source `imunet_trained`.
- CPU `Intel(R) Xeon(R) Processor @ 2.10GHz`, 1 torch thread (PC, NOT the Pi): detector 2.172 ms mean / 3.3563 ms p99; pipeline learned 4.0426 / 8.9272 ms; heuristic 1.4583 / 2.8999 ms; paced 100 Hz for 20.0 s: 99 overruns.

## Limitations

- Synthetic training and testing only (same generator family); real MPU6500 motion, wheel vibration, mounting and robot dynamics are not represented beyond the measured static noise model.
- Constant-velocity motion is physically indistinguishable from rest in IMU data once the acceleration onset leaves the 5.1 s receptive field; no detector, learned or not, can resolve it from the IMU alone.
- RINS-W runs with configs/ins/rins_w.yaml 0.2.0 (pseudo-measurement std 1, 1, 1 m/s, chosen on the synthetic validation trajectories with the heuristic detector, dev_tuning.json); S3 uses its own tuned values. The S1-S4 table compares the stages as configured, not at matched tuning.
- The pilot network's probabilities stay below the upstream ZUPT threshold 0.98 almost everywhere: it produced no ZUPT on 14 of 16 named scenarios and on the stationary replay, so its navigation errors there are those of RINS-W without ZUPT. It is conservative (few false stops), not a usable detector.
- Named scenarios: the detector metrics have no vibration-free reference, so vibrating rest (11a/11b) counts as motion (the oracle's 'false stops' there).
- Position NEES of RINS-W with the heuristic detector is far above 3 whenever false ZUPTs occur: the filter covariance is not consistent under wrong pseudo-measurements.
- Timing is a PC CPU, not the Raspberry Pi.
