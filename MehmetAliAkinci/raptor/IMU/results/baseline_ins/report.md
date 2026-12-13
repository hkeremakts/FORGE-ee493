# Baseline strapdown INS (S1) - evaluation report

Generated 2026-12-13T10:29:52+00:00 by `python -m algorithms.baseline_ins evaluate` from `summary.json`. Every number below is computed; nothing is hand-edited.

Evidence classes: synthetic scenarios = **simulation**; IMUSTATICV1 and rotation recordings = **measured hardware recordings replayed offline on the PC**; benchmark = **measured on this PC only** (the Raspberry Pi was not measured). The live runner is **implemented but not hardware-validated**.

The INS is unaided: no ZUPT, ZARU, NHC or external correction is applied, and no drift limit is used as an acceptance criterion. Large drift of a stationary IMU is the expected behaviour of an unaided INS built on a consumer MEMS sensor; the purpose of these numbers is to quantify it as the reference for later stages.

## 1. Synthetic scenarios (simulation)

20 passed, 0 failed, 0 skipped (wall time 23.3 s). Full pipeline: raw samples inverting profile B plus a raw gyro offset that the 30 s startup window must remove -> ImuCalibrator -> StrapdownNavigator. Tolerances are numerical tolerances of the integration scheme (see synthetic_suite.py).

| # | scenario | result | max position error (m) | max velocity error (m/s) | max attitude error (deg) |
|---|---|---|---|---|---|
| 1 | stationary_level | PASS | 4.71e-10 | 2.36e-11 | 5.07e-12 |
| 2 | stationary_inclined | PASS | 5.23e-10 | 1.74e-11 | 3.13e-12 |
| 3 | constant_accel_x | PASS | 2.16e-12 | 6.48e-13 | 8.45e-13 |
| 4 | constant_accel_y | PASS | 2.17e-12 | 6.52e-13 | 8.45e-13 |
| 5 | constant_velocity | PASS | 1.74e-11 | 2.62e-12 | 1.69e-12 |
| 6 | accel_decel | PASS | 1.14e-05 | 2.57e-06 | 6.76e-13 |
| 7 | yaw_positive_90 | PASS | 4.02e-13 | 1.92e-13 | 2.95e-04 |
| 8 | yaw_negative_90 | PASS | 4.02e-13 | 1.92e-13 | 2.95e-04 |
| 9 | yaw_720_fast | PASS | 4.83e-13 | 1.68e-13 | 0.00105 |
| 10 | roll_rotation | PASS | 8.56e-05 | 5.71e-05 | 3.49e-04 |
| 11 | pitch_rotation | PASS | 6.42e-05 | 4.28e-05 | 2.62e-04 |
| 12 | combined_three_axis | PASS | 5.35e-04 | 1.34e-04 | 2.40e-04 |
| 13 | coning | PASS | - | - | - |
| 14 | forward_then_turn | PASS | 9.62e-06 | 4.91e-06 | 5.24e-04 |
| 15 | square | PASS | 6.67e-06 | 5.24e-06 | 5.24e-04 |
| 16 | accelerometer_bias | PASS | - | - | - |
| 17 | gyroscope_bias | PASS | - | - | - |
| 18 | measurement_noise | PASS | - | - | - |
| 19 | timestamp_faults | PASS | - | - | - |
| 20 | saturation | PASS | - | - | - |

Second-order convergence (error ratio 100 Hz / 200 Hz, expected 4):

- accel_decel: position_m 4.000; velocity_m_s 4.000
- yaw_positive_90: attitude_deg 4.000
- yaw_negative_90: attitude_deg 4.000
- yaw_720_fast: attitude_deg 4.000
- roll_rotation: position_m 4.000; attitude_deg 4.000
- pitch_rotation: position_m 4.000; attitude_deg 4.000
- combined_three_axis: position_m 4.000; attitude_deg 4.000
- coning: attitude 3.999
- forward_then_turn: position_m 4.000; attitude_deg 4.000
- square: position_m 4.000
- coning: midpoint 0.0714 deg, with the two-sample coning term 0.0357 deg max attitude error at 100 Hz.
- noise consistency: mean NEES 6.51 over 30 Monte Carlo runs (6 dof, 99 % interval 4.50-7.75).

## 2. IMUSTATICV1 (measured, sensor at rest, 600 s)

First 30 s: startup window (gyro bias for B/C, leveling for all). Navigation starts at the window-closing sample and runs about 570 s. Truth: zero position and velocity, constant attitude (absolute attitude unknown, so attitude metrics are changes; yaw is relative).

| metric | A: raw_baseline | B: validated_default | C: experimental_gyro_scale |
|---|---|---|---|
| navigation status / epochs | ok / 57056 | ok / 57056 | ok / 57056 |
| initial roll, pitch (deg) | 2.034, 5.617 | 1.659, 8.312 | 1.659, 8.312 |
| final position x, y, z (m) | (-7.74e+05, -2.46e+05, -5.82e+05) | (-9853, 18302, -273) | (-9810, 18500, -278) |
| final 3D drift (m) | 9.99e+05 | 20787 | 20942 |
| final horizontal drift (m) | 8.12e+05 | 20786 | 20940 |
| final vertical drift (m) | 5.82e+05 | 273 | 278 |
| position RMSE 3D (m) | 4.51e+05 | 7466 | 7516 |
| position max 3D (m) | 9.99e+05 | 20787 | 20942 |
| final speed (m/s) | 3592 | 122 | 123 |
| velocity RMSE (m/s) | 2037 | 51.8 | 52.2 |
| roll change final (deg) | -64.9 | -2.6 | -2.63 |
| pitch change final (deg) | 67.4 | -0.2 | -0.198 |
| relative yaw final (deg) | -967 | 3.42 | 3.41 |
| 3D orientation change final (deg) | 167.9 | 4.588 | 4.597 |
| gravity residual at first epoch (m/s^2) | (-0.0087, 0.011, 0.43) | (-0.0093, 0.011, -0.013) | (-0.0093, 0.011, -0.013) |
| gravity residual mean, first 10 s (m/s^2) | (0.063, -0.91, 0.39) | (8.0e-04, -0.006, -0.0052) | (8.0e-04, -0.006, -0.0052) |
| predicted final sigma horizontal x, y (m) | (1.56e+06, 3.91e+06) | (62567, 62563) | (62567, 62563) |
| predicted final sigma roll, pitch, yaw (deg) | (1794, 436, 2233) | (7, 6.99, 6.99) | (7, 6.99, 6.99) |
| drift: attitude-term share of horizontal | 100.1 % | 100.4 % | 100.4 % |
| mean residual rate, body (deg/s) | (1.1, 0.1, -1.1) | (-0.0054, -3.1e-04, 0.006) | (-0.0054, -3.1e-04, 0.006) |

Independent check (profile B): navigator orientation change 4.587688 deg, independent numpy integration 4.587688 deg (max |difference| 1.70e-12 deg); calibration study published 4.5876875 deg.

Checkpoints, profile B:

| t (s) | horizontal (m) | vertical (m) | speed (m/s) | roll chg (deg) | pitch chg (deg) | yaw rel (deg) | sigma_h (m) | horizontal error / sigma_h |
|---|---|---|---|---|---|---|---|---|
| 10.0 | 0.216 | 0.307 | 0.0797 | 0.0869 | 0.00441 | 0.0537 | 0.474 | 0.456 |
| 30.0 | 3.15 | 2.05 | 0.2 | -0.0259 | -0.0723 | 0.298 | 12.6 | 0.25 |
| 60.0 | 6.56 | 5.93 | 0.416 | -0.0907 | -0.119 | 0.525 | 101 | 0.0652 |
| 120.0 | 99.9 | 14 | 3.42 | -0.259 | -0.396 | 0.771 | 805 | 0.124 |
| 300.0 | 2390 | 37.2 | 25.1 | -1.23 | -0.542 | 1.7 | 12692 | 0.188 |
| 570.5 | 20786 | 273 | 122 | -2.6 | -0.2 | 3.42 | 88481 | 0.235 |

Drift decomposition, profile B (diagnostic split of the measured run, not a fitted model): final position from the attitude-change term (-10368, 18106, -263) m, from the specific-force term (514, 195, -9.82) m; constant-bias first-order estimate g b t^3/6 from the mean residual rate (-2579, 23675, 0) m; initial gravity residual alone a0 t^2/2 (-1511, 1719, -2177) m.

## 3. Rotation recordings (measured, hand rotations, offline replay)

Only recordings whose first 30 s were stationary can be navigated: the others are rejected by the startup checks (listed with the reason). Rotation = accumulated rotation about the navigation z axis from the quaternion (valid with the sensor x axis up, where the ZYX yaw is singular), taken 1 s after the last sample above 5 deg/s (end of the hand rotation); 'after' is the further change until the end of the recording (slow handling and residual bias). The hand references have an unquantified execution uncertainty. 'study' is the calibration study's independent projected-rate angle of the same recording. Positions are pure drift (truth: back at the start within hand placement). Profile B has no gyro scale correction; profile C (experimental) has one.

| recording | role | ref (deg) | study (deg) | profile | INS at motion end (deg) | error (deg) | error (%) | after (deg) | tilt change (deg) | horizontal (m) | status / startup |
|---|---|---|---|---|---|---|---|---|---|---|---|
| GXCALN01 | fit | -360 | -356.94 | B | -356.918 | +3.082 | -0.856 | +0.114 | 0.440 | 109 | ok |
| GXCALN01 | fit | -360 | -356.94 | C | -359.800 | +0.200 | -0.055 | +0.115 | 0.415 | 80.1 | ok |
| GXCALN02 | diagnostic | -360 | -358.97 | B | -354.646 | +5.354 | -1.487 | -0.705 | 0.522 | 246 | degraded |
| GXCALN02 | diagnostic | -360 | -358.97 | C | -357.573 | +2.427 | -0.674 | -0.710 | 0.559 | 233 | degraded |
| GXCALP01 | fit | +360 | +357.31 | B | +357.497 | -2.503 | -0.695 | +0.268 | 0.651 | 74.9 | ok |
| GXCALP01 | fit | +360 | +357.31 | C | +360.383 | +0.383 | +0.106 | +0.270 | 0.622 | 61 | ok |
| GXCALP02 | fit | +360 | +357.96 | B | - | - | - | - | - | - | startup rejected: gyro_std_exceeded;gyro_deviation_exceeded;gyro_mean_out_of_bias_range;accel_std_exceeded;accel_deviation_exceeded |
| GXCALP02 | fit | +360 | +357.96 | C | - | - | - | - | - | - | startup rejected: gyro_std_exceeded;gyro_deviation_exceeded;gyro_mean_out_of_bias_range;accel_std_exceeded;accel_deviation_exceeded |
| GXVALN90 | validation | -90 | -89.91 | B | - | - | - | - | - | - | startup rejected: accel_std_exceeded;accel_deviation_exceeded |
| GXVALN90 | validation | -90 | -89.91 | C | - | - | - | - | - | - | startup rejected: accel_std_exceeded;accel_deviation_exceeded |
| GXVALP90 | validation | +90 | +88.41 | B | +88.420 | -1.580 | -1.756 | -0.088 | 1.569 | 44.5 | ok |
| GXVALP90 | validation | +90 | +88.41 | C | +89.134 | -0.866 | -0.962 | -0.089 | 1.537 | 37 | ok |
| GYCALN01 | fit | -360 | -361.25 | B | - | - | - | - | - | - | startup rejected: gyro_std_exceeded;gyro_deviation_exceeded;accel_std_exceeded;accel_deviation_exceeded |
| GYCALN01 | fit | -360 | -361.25 | C | - | - | - | - | - | - | startup rejected: gyro_std_exceeded;gyro_deviation_exceeded;accel_std_exceeded;accel_deviation_exceeded |
| GYCALN02 | fit | -360 | -363.00 | B | -362.896 | -2.896 | +0.804 | +0.031 | 1.421 | 254 | ok |
| GYCALN02 | fit | -360 | -363.00 | C | -361.144 | -1.144 | +0.318 | +0.030 | 1.498 | 297 | ok |
| GYCALP01 | fit | +360 | +362.29 | B | +362.300 | +2.300 | +0.639 | -0.022 | 1.489 | 267 | ok |
| GYCALP01 | fit | +360 | +362.29 | C | +360.552 | +0.552 | +0.153 | -0.022 | 1.448 | 254 | ok |
| GYCALP02 | fit | +360 | +361.90 | B | +361.871 | +1.871 | +0.520 | +0.230 | 2.663 | 448 | ok |
| GYCALP02 | fit | +360 | +361.90 | C | +360.125 | +0.125 | +0.035 | +0.228 | 2.606 | 423 | ok |
| GYVALN90 | validation | -90 | -89.06 | B | -89.080 | +0.920 | -1.023 | -0.314 | 1.273 | 507 | ok |
| GYVALN90 | validation | -90 | -89.06 | C | -88.650 | +1.350 | -1.500 | -0.313 | 1.275 | 506 | ok |
| GYVALP90 | validation | +90 | +90.92 | B | +90.908 | +0.908 | +1.008 | -0.959 | 2.012 | 494 | ok |
| GYVALP90 | validation | +90 | +90.92 | C | +90.469 | +0.469 | +0.522 | -0.955 | 2.000 | 488 | ok |
| GZ360P01 | diagnostic | +360 | +359.16 | B | - | - | - | - | - | - | startup rejected: gyro_std_exceeded;gyro_deviation_exceeded;accel_std_exceeded;accel_deviation_exceeded |
| GZ360P01 | diagnostic | +360 | +359.16 | C | - | - | - | - | - | - | startup rejected: gyro_std_exceeded;gyro_deviation_exceeded;accel_std_exceeded;accel_deviation_exceeded |
| GZCALN01 | fit | -360 | -362.18 | B | -362.295 | -2.295 | +0.637 | -0.884 | 0.797 | 50.8 | ok |
| GZCALN01 | fit | -360 | -362.18 | C | -361.203 | -1.203 | +0.334 | -0.881 | 0.809 | 72.1 | ok |
| GZCALN02 | fit | -360 | -362.85 | B | - | - | - | - | - | - | startup rejected: gyro_std_exceeded;gyro_deviation_exceeded;gyro_mean_out_of_bias_range;accel_std_exceeded;accel_deviation_exceeded;gravity_direction_changed |
| GZCALN02 | fit | -360 | -362.85 | C | - | - | - | - | - | - | startup rejected: gyro_std_exceeded;gyro_deviation_exceeded;gyro_mean_out_of_bias_range;accel_std_exceeded;accel_deviation_exceeded;gravity_direction_changed |
| GZCALN03R2 | fit | -360 | -361.93 | B | - | - | - | - | - | - | startup rejected: gyro_std_exceeded;gyro_deviation_exceeded;accel_std_exceeded;accel_deviation_exceeded |
| GZCALN03R2 | fit | -360 | -361.93 | C | - | - | - | - | - | - | startup rejected: gyro_std_exceeded;gyro_deviation_exceeded;accel_std_exceeded;accel_deviation_exceeded |
| GZCALP01 | fit | +360 | +363.16 | B | - | - | - | - | - | - | startup rejected: accel_std_exceeded;accel_deviation_exceeded |
| GZCALP01 | fit | +360 | +363.16 | C | - | - | - | - | - | - | startup rejected: accel_std_exceeded;accel_deviation_exceeded |
| GZCALP02 | fit | +360 | +362.79 | B | - | - | - | - | - | - | startup rejected: gyro_std_exceeded;gyro_deviation_exceeded;accel_std_exceeded;accel_deviation_exceeded |
| GZCALP02 | fit | +360 | +362.79 | C | - | - | - | - | - | - | startup rejected: gyro_std_exceeded;gyro_deviation_exceeded;accel_std_exceeded;accel_deviation_exceeded |
| GZCALP03 | fit | +360 | +363.17 | B | +363.170 | +3.170 | +0.881 | -0.089 | 0.712 | 105 | ok |
| GZCALP03 | fit | +360 | +363.17 | C | +362.078 | +2.078 | +0.577 | -0.089 | 0.727 | 103 | ok |
| GZVALN180 | validation | -180 | -177.00 | B | -176.695 | +3.305 | -1.836 | +4.786 | 4.225 | 518 | ok |
| GZVALN180 | validation | -180 | -177.00 | C | -176.156 | +3.844 | -2.135 | +4.775 | 4.331 | 476 | ok |
| GZVALN90 | validation | -90 | -90.86 | B | -90.861 | -0.861 | +0.957 | -1.763 | 3.334 | 82.2 | ok |
| GZVALN90 | validation | -90 | -90.86 | C | -90.586 | -0.586 | +0.651 | -1.760 | 3.406 | 45.3 | ok |
| GZVALP180 | validation | +180 | +179.94 | B | - | - | - | - | - | - | startup rejected: gyro_std_exceeded;gyro_deviation_exceeded;accel_std_exceeded;accel_deviation_exceeded;gravity_direction_changed |
| GZVALP180 | validation | +180 | +179.94 | C | - | - | - | - | - | - | startup rejected: gyro_std_exceeded;gyro_deviation_exceeded;accel_std_exceeded;accel_deviation_exceeded;gravity_direction_changed |
| GZVALP90R2 | validation | +90 | +91.19 | B | +91.298 | +1.298 | +1.442 | +2.081 | 4.642 | 406 | ok |
| GZVALP90R2 | validation | +90 | +91.19 | C | +91.022 | +1.022 | +1.135 | +2.075 | 4.698 | 438 | ok |

Profile B: 14 recordings navigated; mean |error| vs hand reference 1.04 %, max 1.84 %; |INS - calibration study| median 0.029 deg, max 4.322 deg (GXCALN02; the study integrates over its own motion window, the INS rotation is about the navigation vertical).

Profile C: 14 recordings navigated; mean |error| vs hand reference 0.65 %, max 2.14 %.

## 4. Processing time (measured on this PC only)

Platform: Windows 10, AMD64, Python 3.11.4, numpy 1.24.3 (class: pc). Input: first 60000 samples of IMUSTATICV1_MPU6500_10M_20261212_214555, profile validated_default. pipeline.process(raw) per sample: calibration + navigation (+ covariance), single thread, no I/O. **These numbers do not describe the Raspberry Pi.**

| mode | samples | mean (us) | median (us) | p95 (us) | p99 (us) | max (us) | rate from mean (Hz) | peak Python memory (KiB) |
|---|---|---|---|---|---|---|---|---|
| navigation_only | 57000 | 28.3 | 30.0 | 33.0 | 38.3 | 4677.3 | 35311 | 936.0 |
| with_covariance | 57000 | 151.4 | 151.4 | 162.5 | 211.4 | 7923.6 | 6605 | 971.7 |

## 5. Long recording

The 5 h ALLAN recording was not replayed: only on explicit request (--include-long).

## 6. Figures

- `figures/ins_static_trajectory_xy.png`
- `figures/ins_static_states_B.png`
- `figures/ins_static_uncertainty_B.png`
- `figures/ins_static_drift.png`
- `figures/ins_static_gravity_residual.png`
- `figures/ins_static_attitude_profiles.png`
- `figures/ins_rotation_recordings.png`
- `figures/ins_synthetic_errors.png`

