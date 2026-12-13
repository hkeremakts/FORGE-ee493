# Stage S2 - ZUPT/ZARU error-state INS: evaluation report

Generated 2026-12-13T14:12:04+00:00 by `python -m algorithms.zupt_zaru_ins evaluate` (analysis/aided_evaluation). Configuration `zupt_zaru_ins_stage2` 1.0.0 (status `candidate`), calibration profile `validated_default`, partition version 1.0.0. Checksums: analysis_manifest.json.

Evidence classes: **synthetic, consistency**: simulation; **observability**: theory, numerical; **static**: measured hardware recording (IMUSTATICV1, regression dataset, not unseen validation); **detector_real, rotations**: measured hardware recordings, offline replay; no dynamic position truth; **benchmark**: measured on this PC only; not a Raspberry Pi measurement.

No result here is a dynamic position accuracy: the recordings are static or hand rotations without position truth. Synthetic results are simulation. The benchmark is a PC measurement, not a Raspberry Pi one.

## IMUSTATICV1 (regression dataset, at rest; truth p = 0, v = 0)

IMUSTATICV1 was already used during S1 and is not unseen validation. 30 s startup window, then 570.55 s evaluated. All modes read the identical calibrated stream.

| mode | final horiz. (m) | final vert. (m) | RMSE 3D (m) | final speed (m/s) | yaw (deg) | 3D att. change (deg) | stationary frac. | ZUPT acc./att. | ZUPT mean NIS | ZARU acc./att. | ZARU mean NIS |
|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline | 20785.535 | 273.311 | 7465.689 | 122.154 | 3.422 | 4.588 | 0.997 | 0/0 | - | 0/0 | - |
| zupt | 0.007 | 0.002 | 0.008 | 0.020 | -0.957 | 0.948 | 0.997 | 5690/5690 | 0.197 | 0/0 | - |
| zaru | 725.072 | 9.866 | 352.328 | 2.131 | 0.035 | 0.037 | 0.997 | 0/0 | - | 567/568 | 2.774 |
| combined | 0.007 | 0.002 | 0.008 | 0.020 | 0.016 | 0.043 | 0.997 | 5690/5690 | 0.179 | 567/568 | 2.798 |
| hard_reset_ablation | 0.110 | 0.005 | 0.073 | 0.019 | 0.035 | 0.037 | 0.997 | 5690 hard resets (no Kalman update) | - | 567/568 | 2.774 |
| combined_no_recovery_ablation | 0.007 | 0.002 | 0.008 | 0.020 | 0.016 | 0.043 | 0.997 | 5690/5690 | 0.179 | 567/568 | 2.798 |

Horizontal position error at the checkpoints (m):

| mode | 10 s | 60 s | 120 s | 300 s | 570.55 s (end) |
|---|---|---|---|---|---|
| baseline | 0.216 | 6.557 | 99.912 | 2390.095 | 20785.535 |
| zupt | 0.00098 | 0.001 | 0.001 | 0.002 | 0.007 |
| zaru | 0.070 | 13.087 | 50.403 | 240.756 | 725.072 |
| combined | 0.000954 | 0.001 | 0.001 | 0.002 | 0.007 |
| hard_reset_ablation | 0.001 | 0.018 | 0.040 | 0.098 | 0.110 |
| combined_no_recovery_ablation | 0.000954 | 0.001 | 0.001 | 0.002 | 0.007 |

Improvement against the baseline (percent; 100 = error removed, negative = worse):

| mode | final_horizontal_drift_m | final_vertical_drift_m | final_drift_3d_m | position_rmse_3d_m | position_rmse_horizontal_m | final_speed_m_s | velocity_rmse_m_s | abs_yaw_relative_final_deg |
|---|---|---|---|---|---|---|---|---|
| zupt | 100.000 | 99.999 | 100.000 | 100.000 | 100.000 | 99.984 | 99.991 | 72.031 |
| zaru | 96.512 | 96.390 | 96.512 | 95.281 | 95.285 | 98.256 | 97.179 | 98.965 |
| combined | 100.000 | 99.999 | 100.000 | 100.000 | 100.000 | 99.984 | 99.992 | 99.520 |
| hard_reset_ablation | 99.999 | 99.998 | 99.999 | 99.999 | 99.999 | 99.985 | 99.998 | 98.965 |
| combined_no_recovery_ablation | 100.000 | 99.999 | 100.000 | 100.000 | 100.000 | 99.984 | 99.992 | 99.520 |

Baseline mode against the published S1 profile-B result: identical within 1e-9 relative = **yes** (final position difference 0.000 m).

Combined mode final bias estimates: gyro -0.00055, 0.00110, 0.00864 deg/s; accelerometer 0.0021, 0.0023, -0.0003 m/s^2. Final velocity 0.0069, 0.0102, 0.0154 m/s, |v|/sigma 1.83, 2.59, 5.25.
The detector left STATIONARY at 569.94 s, before the end of the recording (a disturbance in the last samples, see the detector table); the velocity at the last stationary sample was 2.238e-05, 0.0021, -0.0006 m/s.

## Detector on the evaluation partition (measured recordings)

Rest recordings: protocol label 'at rest' (recall = stationary fraction). Rotation recordings: the only reference is |w| > 5 deg/s from the same gyro (NOT independent truth), so no confusion matrix is claimed; the count of stationary samples while |w| > 5 deg/s must be 0.

| tag | group | ready samples | stationary fraction | entries | exits | stationary while |w|>5 deg/s | exit reasons |
|---|---|---|---|---|---|---|---|
| IMUSTATICV1 | regression | 57056 | 0.997 | 2 | 2 | - | accel_change:1;instant_accel:1;instant_accel_change:1 |
| CALS03XPOS | evaluation_stationary | 9011 | 0.991 | 1 | 0 | - | - |
| CALS03XNEG | evaluation_stationary | 9011 | 0.991 | 1 | 0 | - | - |
| CALS03YPOS | evaluation_stationary | 9011 | 0.991 | 1 | 0 | - | - |
| CALS03YNEG | evaluation_stationary | 9012 | 0.965 | 2 | 1 | - | instant_gyro:1 |
| CALS03ZPOS | evaluation_stationary | 9011 | 0.991 | 1 | 0 | - | - |
| CALS03ZNEG | evaluation_stationary | 9011 | 0.969 | 3 | 2 | - | instant_accel:1;instant_accel_change:1;motion_energy:1 |
| CALTILT01R2 | evaluation_stationary | 9011 | 0.980 | 1 | 0 | - | - |
| CALTILT02 | evaluation_stationary | 9013 | 0.991 | 1 | 0 | - | - |
| CALTILT03 | evaluation_stationary | 9012 | 0.991 | 1 | 0 | - | - |
| CALTILT04 | evaluation_stationary | 9012 | 0.991 | 1 | 0 | - | - |
| GXVALP90 | evaluation_motion | 9012 | 0.917 | 3 | 2 | 0 | accel_axis_std:1;gyro_axis_std:1;gyro_rms:1;motion_energy:2 |
| GXVALN90 | evaluation_motion | 0 | startup rejected: accel_std_exceeded, accel_deviation_exceeded | - | - | - | - |
| GYVALP90 | evaluation_motion | 9011 | 0.882 | 5 | 4 | 0 | gyro_axis_std:1;gyro_rms:1;motion_energy:4 |
| GYVALN90 | evaluation_motion | 9011 | 0.916 | 3 | 2 | 0 | accel_axis_std:2;gyro_axis_std:1;gyro_rms:1;motion_energy:2 |
| GZVALP90R2 | evaluation_motion | 9011 | 0.861 | 2 | 1 | 0 | gyro_axis_std:1;gyro_rms:1;motion_energy:1 |
| GZVALN90 | evaluation_motion | 9011 | 0.897 | 5 | 4 | 0 | instant_accel:3;instant_accel_change:4;instant_gyro:1 |
| GZVALP180 | evaluation_motion | 0 | startup rejected: gyro_std_exceeded, gyro_deviation_exceeded, accel_std_exceeded, accel_deviation_exceeded, gravity_direction_changed | - | - | - | - |
| GZVALN180 | evaluation_motion | 9012 | 0.837 | 4 | 3 | 0 | accel_change:1;instant_accel_change:1;instant_gyro:1;motion_energy:1 |
| GXCALN02 | diagnostic | 9011 | 0.720 | 8 | 7 | 0 | accel_axis_std:1;accel_change:1;instant_accel_change:2;instant_gyro:1;motion_energy:3 |
| GZ360P01 | diagnostic | 0 | startup rejected: gyro_std_exceeded, gyro_deviation_exceeded, accel_std_exceeded, accel_deviation_exceeded | - | - | - | - |

## Rotation recordings (baseline vs combined)

23 recordings, 9 fail the startup window (no navigation): GXCALP02, GXVALN90, GYCALN01, GZ360P01, GZCALN02, GZCALN03R2, GZCALP01, GZCALP02, GZVALP180.

| tag | partition | mode | ref (deg) | rot. error (deg) | final horiz. (m) | final speed | stationary frac. | ZUPT acc./att. | recoveries |
|---|---|---|---|---|---|---|---|---|---|
| GXCALN01 | development_motion | baseline | -360.000 | 3.082 | 109.097 | 2.108 | 0.759 | 0/0 | 0 |
| GXCALN01 | development_motion | combined | -360.000 | 3.034 | 3.273 | 0.001 | 0.759 | 678/688 | 1 |
| GXCALN02 | evaluation_diagnostic | baseline | -360.000 | 5.354 | 245.651 | 6.777 | 0.719 | 0/0 | 0 |
| GXCALN02 | evaluation_diagnostic | combined | -360.000 | 5.342 | 18.123 | 0.007 | 0.719 | 634/653 | 1 |
| GXCALP01 | development_motion | baseline | 360.000 | -2.503 | 74.870 | 3.522 | 0.795 | 0/0 | 0 |
| GXCALP01 | development_motion | combined | 360.000 | -2.700 | 0.116 | 0.004 | 0.795 | 718/718 | 0 |
| GXVALP90 | evaluation_motion | baseline | 90.000 | -1.580 | 44.461 | 2.086 | 0.917 | 0/0 | 0 |
| GXVALP90 | evaluation_motion | combined | 90.000 | -1.604 | 0.097 | 0.004 | 0.917 | 827/827 | 0 |
| GYCALN02 | development_motion | baseline | -360.000 | -2.896 | 254.353 | 9.770 | 0.754 | 0/0 | 0 |
| GYCALN02 | development_motion | combined | -360.000 | -2.937 | 1.457 | 0.006 | 0.754 | 680/680 | 0 |
| GYCALP01 | development_motion | baseline | 360.000 | 2.300 | 266.919 | 11.124 | 0.814 | 0/0 | 0 |
| GYCALP01 | development_motion | combined | 360.000 | 2.242 | 0.591 | 0.003 | 0.814 | 735/735 | 0 |
| GYCALP02 | development_motion | baseline | 360.000 | 1.871 | 447.523 | 19.378 | 0.669 | 0/0 | 0 |
| GYCALP02 | development_motion | combined | 360.000 | 1.932 | 0.941 | 0.005 | 0.669 | 579/609 | 3 |
| GYVALN90 | evaluation_motion | baseline | -90.000 | 0.920 | 507.042 | 16.144 | 0.916 | 0/0 | 0 |
| GYVALN90 | evaluation_motion | combined | -90.000 | 0.951 | 0.085 | 0.005 | 0.916 | 827/827 | 0 |
| GYVALP90 | evaluation_motion | baseline | 90.000 | 0.908 | 493.611 | 13.252 | 0.882 | 0/0 | 0 |
| GYVALP90 | evaluation_motion | combined | 90.000 | 0.882 | 0.087 | 0.004 | 0.882 | 797/797 | 0 |
| GZCALN01 | development_motion | baseline | -360.000 | -2.295 | 50.768 | 3.683 | 0.749 | 0/0 | 0 |
| GZCALN01 | development_motion | combined | -360.000 | -2.350 | 0.289 | 0.003 | 0.749 | 676/676 | 0 |
| GZCALP03 | development_motion | baseline | 360.000 | 3.170 | 104.655 | 3.837 | 0.742 | 0/0 | 0 |
| GZCALP03 | development_motion | combined | 360.000 | 3.128 | 0.394 | 0.007 | 0.742 | 670/670 | 0 |
| GZVALN180 | evaluation_motion | baseline | -180.000 | 3.305 | 517.921 | 15.868 | 0.837 | 0/0 | 0 |
| GZVALN180 | evaluation_motion | combined | -180.000 | 3.451 | 0.322 | 0.004 | 0.837 | 756/756 | 0 |
| GZVALN90 | evaluation_motion | baseline | -90.000 | -0.861 | 82.205 | 3.265 | 0.897 | 0/0 | 0 |
| GZVALN90 | evaluation_motion | combined | -90.000 | -0.936 | 1.030 | 0.007 | 0.897 | 802/812 | 1 |
| GZVALP90R2 | evaluation_motion | baseline | 90.000 | 1.298 | 405.564 | 13.574 | 0.861 | 0/0 | 0 |
| GZVALP90R2 | evaluation_motion | combined | 90.000 | 1.299 | 1.173 | 0.001 | 0.861 | 768/778 | 1 |

## Synthetic scenarios (simulation)

Runtime detector (combined tests) against the labels:

| scenario | TP | TN | FP | FN | precision | recall | F1 | false stat. (s) | entry lat. (s) | exit lat. (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| 01 long_stationary | 29923 | 0 | 0 | 78 | 1.000 | 0.997 | 0.999 | 0.000 | 0.780 | - |
| 02 stationary_gyro_bias_drift | 29923 | 0 | 0 | 78 | 1.000 | 0.997 | 0.999 | 0.000 | 0.780 | - |
| 03 accelerometer_bias | 0 | 3192 | 0 | 3109 | - | 0.000 | - | 0.000 | - | - |
| 04 inclined_stationary | 11923 | 0 | 0 | 78 | 1.000 | 0.994 | 0.997 | 0.000 | 0.780 | - |
| 05 stop_and_go | 3923 | 3035 | 157 | 586 | 0.962 | 0.870 | 0.913 | 1.570 | 0.651 | 0.167 |
| 06 slow_forward_backward | 1897 | 210 | 4586 | 108 | 0.293 | 0.946 | 0.447 | 45.860 | 0.156 | 4.855 |
| 07 constant_velocity | 2474 | 395 | 4004 | 128 | 0.382 | 0.951 | 0.545 | 40.040 | 0.640 | 0.270 |
| 08 slow_and_in_place_rotation | 3874 | 4836 | 8361 | 130 | 0.317 | 0.968 | 0.477 | 83.610 | 0.325 | 24.587 |
| 09a square_with_stops | 2496 | 3093 | 99 | 613 | 0.962 | 0.803 | 0.875 | 0.990 | 0.681 | 0.124 |
| 09b square_without_stops | 1178 | 1828 | 1371 | 124 | 0.462 | 0.905 | 0.612 | 13.710 | 0.620 | 0.300 |
| 10 short_bursts_and_stops | 1153 | 1218 | 7 | 1473 | 0.994 | 0.439 | 0.609 | 0.070 | 0.780 | 0.007 |
| 11a vibration_mild | 3059 | 943 | 56 | 2943 | 0.982 | 0.510 | 0.671 | 0.560 | 14.715 | 0.560 |
| 11b vibration_strong | 238 | 999 | 0 | 5764 | 1.000 | 0.040 | 0.076 | 0.000 | 14.930 | - |
| 12 saturation | 2175 | 1517 | 79 | 330 | 0.965 | 0.868 | 0.914 | 0.790 | 0.660 | 0.167 |
| 13 timestamp_gaps_invalid | 1998 | 1497 | 69 | 505 | 0.967 | 0.798 | 0.874 | 0.690 | 0.694 | 0.172 |
| 14 temperature_like_bias | 1876 | 7114 | 68 | 9443 | 0.965 | 0.166 | 0.283 | 0.680 | 1.070 | 0.170 |
| 15 combined_mems_errors | 285 | 7168 | 14 | 11034 | 0.953 | 0.025 | 0.049 | 0.140 | 4.585 | 0.140 |
| 16 transitions | 3118 | 460 | 2114 | 389 | 0.596 | 0.889 | 0.714 | 21.140 | 0.556 | 0.440 |
| 17a ambiguity_rest | 6923 | 0 | 0 | 78 | 1.000 | 0.989 | 0.994 | 0.000 | 0.780 | - |
| 17b ambiguity_cruise | 473 | 386 | 6013 | 129 | 0.073 | 0.786 | 0.133 | 60.130 | 0.645 | 0.300 |
| 17c ambiguity_creep | 524 | 30 | 6369 | 78 | 0.076 | 0.870 | 0.140 | 63.690 | 0.390 | 62.950 |

Final horizontal position error (m) per mode (oracle = offline upper bound, ablations labelled):

| scenario | baseline | zupt | zaru | combined | oracle_combined |
|---|---|---|---|---|---|
| 01 long_stationary | 5270.319 | 0.006 | 180.983 | 0.006 | 0.006 |
| 02 stationary_gyro_bias_drift | 5213.964 | 0.003 | 284.284 | 0.003 | 0.004 |
| 03 accelerometer_bias | 31.038 | 31.038 | 31.038 | 31.038 | 0.137 |
| 04 inclined_stationary | 383.530 | 0.002 | 15.300 | 0.002 | 0.001 |
| 05 stop_and_go | 120.801 | 0.025 | 16.562 | 0.027 | 0.015 |
| 06 slow_forward_backward | 52.742 | 0.003 | 4.829 | 0.003 | 0.176 |
| 07 constant_velocity | 70.491 | 21.002 | 9.088 | 21.002 | 0.585 |
| 08 slow_and_in_place_rotation | 749.887 | 0.224 | 102.622 | 0.226 | 2.139 |
| 09a square_with_stops | 40.862 | 0.029 | 50.992 | 0.037 | 0.034 |
| 09b square_without_stops | 17.997 | 0.868 | 20.125 | 0.863 | 0.122 |
| 10 short_bursts_and_stops | 11.244 | 0.121 | 3.566 | 0.116 | 0.001 |
| 11a vibration_mild | 53.750 | 0.761 | 3.714 | 0.657 | 0.059 |
| 11b vibration_strong | 53.365 | 2.598 | 46.545 | 2.703 | 0.011 |
| 12 saturation | 3.240 | 0.027 | 1.368 | 0.017 | 0.013 |
| 13 timestamp_gaps_invalid | 9.366 | 0.013 | 2.002 | 0.015 | 0.026 |
| 14 temperature_like_bias | 3233.248 | 1293.054 | 1176.746 | 1223.688 | 0.050 |
| 15 combined_mems_errors | 3768.079 | 544.920 | 3838.115 | 541.965 | 0.150 |
| 16 transitions | 41.459 | 1.653 | 15.212 | 1.658 | 0.018 |
| 17a ambiguity_rest | 61.099 | 0.005 | 1.137 | 0.005 | 0.006 |
| 17b ambiguity_cruise | 61.092 | 30.788 | 1.964 | 30.789 | 2.722 |
| 17c ambiguity_creep | 61.099 | 1.238 | 1.777 | 1.238 | 2.705 |

Findings (automatic checks; see synthetic_findings.csv):

- 05 stop_and_go: detector_false_stationary - 157 moving samples classified stationary (1.57 s, longest 0.18 s)
- 05 stop_and_go: false_zupt_accepted - 14 ZUPTs accepted while truly moving (4 rejected by the gate)
- 05 stop_and_go: zupt_nis_high - mean NIS 6.5 (3 expected if consistent)
- 06 slow_forward_backward: detector_false_stationary - 4586 moving samples classified stationary (45.86 s, longest 7.63 s)
- 06 slow_forward_backward: false_zupt_accepted - 462 ZUPTs accepted while truly moving (0 rejected by the gate)
- 06 slow_forward_backward: false_zaru_accepted - 42 ZARUs accepted while truly moving
- 07 constant_velocity: detector_false_stationary - 4004 moving samples classified stationary (40.04 s, longest 39.77 s)
- 07 constant_velocity: false_zupt_accepted - 391 ZUPTs accepted while truly moving (10 rejected by the gate)
- 07 constant_velocity: false_zaru_accepted - 39 ZARUs accepted while truly moving
- 07 constant_velocity: zupt_nis_high - mean NIS 44.3 (3 expected if consistent)
- 08 slow_and_in_place_rotation: detector_false_stationary - 8361 moving samples classified stationary (83.61 s, longest 59.99 s)
- 08 slow_and_in_place_rotation: false_zupt_accepted - 836 ZUPTs accepted while truly moving (0 rejected by the gate)
- 08 slow_and_in_place_rotation: false_zaru_accepted - 41 ZARUs accepted while truly moving
- 08 slow_and_in_place_rotation: zaru_nis_high - mean NIS 39.7 (3 expected if consistent)
- 09a square_with_stops: detector_false_stationary - 99 moving samples classified stationary (0.99 s, longest 0.18 s)
- 09a square_with_stops: false_zupt_accepted - 9 ZUPTs accepted while truly moving (0 rejected by the gate)
- 09b square_without_stops: detector_false_stationary - 1371 moving samples classified stationary (13.71 s, longest 3.39 s)
- 09b square_without_stops: false_zupt_accepted - 94 ZUPTs accepted while truly moving (50 rejected by the gate)
- 09b square_without_stops: false_zaru_accepted - 11 ZARUs accepted while truly moving
- 09b square_without_stops: zupt_nis_high - mean NIS 141.8 (3 expected if consistent)
- 10 short_bursts_and_stops: detector_false_stationary - 7 moving samples classified stationary (0.07 s, longest 0.01 s)
- 11a vibration_mild: detector_false_stationary - 56 moving samples classified stationary (0.56 s, longest 0.56 s)
- 11a vibration_mild: false_zupt_accepted - 5 ZUPTs accepted while truly moving (0 rejected by the gate)
- 12 saturation: detector_false_stationary - 79 moving samples classified stationary (0.79 s, longest 0.18 s)
- 12 saturation: false_zupt_accepted - 5 ZUPTs accepted while truly moving (2 rejected by the gate)
- 12 saturation: navigation_invalid - gyro_saturation
- 13 timestamp_gaps_invalid: detector_false_stationary - 69 moving samples classified stationary (0.69 s, longest 0.18 s)
- 13 timestamp_gaps_invalid: false_zupt_accepted - 5 ZUPTs accepted while truly moving (0 rejected by the gate)
- 13 timestamp_gaps_invalid: navigation_invalid - gap_too_large (310.0 ms > 50.0 ms)
- 14 temperature_like_bias: detector_false_stationary - 68 moving samples classified stationary (0.68 s, longest 0.18 s)
- 14 temperature_like_bias: false_zupt_accepted - 7 ZUPTs accepted while truly moving (0 rejected by the gate)
- 14 temperature_like_bias: false_zaru_accepted - 1 ZARUs accepted while truly moving
- 15 combined_mems_errors: detector_false_stationary - 14 moving samples classified stationary (0.14 s, longest 0.14 s)
- 15 combined_mems_errors: false_zupt_accepted - 2 ZUPTs accepted while truly moving (0 rejected by the gate)
- 15 combined_mems_errors: zupt_nis_high - mean NIS 194.9 (3 expected if consistent)
- 15 combined_mems_errors: zaru_nis_high - mean NIS 9.2 (3 expected if consistent)
- 16 transitions: detector_false_stationary - 2114 moving samples classified stationary (21.14 s, longest 2.94 s)
- 16 transitions: false_zupt_accepted - 187 ZUPTs accepted while truly moving (30 rejected by the gate)
- 16 transitions: false_zaru_accepted - 15 ZARUs accepted while truly moving
- 17b ambiguity_cruise: detector_false_stationary - 6013 moving samples classified stationary (60.13 s, longest 59.83 s)
- 17b ambiguity_cruise: false_zupt_accepted - 593 ZUPTs accepted while truly moving (10 rejected by the gate)
- 17b ambiguity_cruise: false_zaru_accepted - 59 ZARUs accepted while truly moving
- 17b ambiguity_cruise: zupt_nis_high - mean NIS 33.6 (3 expected if consistent)
- 17c ambiguity_creep: detector_false_stationary - 6369 moving samples classified stationary (63.69 s, longest 62.95 s)
- 17c ambiguity_creep: false_zupt_accepted - 637 ZUPTs accepted while truly moving (0 rejected by the gate)
- 17c ambiguity_creep: false_zaru_accepted - 63 ZARUs accepted while truly moving

## Consistency (simulation)

Monte Carlo: N runs of the square-with-stops trajectory (scenario 09a: translations, 90 deg turns, stops). Per run (deterministic seed = monte_carlo_base + run): residual gyro bias ~ N(0, sigma_bg0^2) from the first navigation epoch, accelerometer bias ~ N(0, sigma_ba0^2) on every sample (the leveling absorbs its horizontal part, as P0 models), bias random walks at the provisional K, white noise at the noise-model densities. That is the filter's own noise model, so a consistent filter gives mean NEES = state dimension and mean NIS = measurement dimension within the chi-square bounds of the run count. Two detector variants: the oracle (filter consistency alone) and the runtime detector (adds false and missed stops).

| detector | block | dof | ANEES | ANEES/dof | 99 % bounds | epochs inside | epochs above |
|---|---|---|---|---|---|---|---|
| oracle_detector | position | 3 | 0.574 | 0.191 | 1.887-4.413 | 0.000 | 0.000 |
| oracle_detector | velocity | 3 | 1.221 | 0.407 | 1.887-4.413 | 0.216 | 0.000 |
| oracle_detector | attitude | 3 | 1.933 | 0.644 | 1.887-4.413 | 0.620 | 0.000 |
| oracle_detector | gyro_bias | 3 | 3.020 | 1.007 | 1.887-4.413 | 1.000 | 0.000 |
| oracle_detector | accel_bias | 3 | 2.651 | 0.884 | 1.887-4.413 | 0.987 | 0.000 |
| oracle_detector | full | 15 | 10.494 | 0.700 | 12.328-17.972 | 0.031 | 0.000 |
| runtime_detector | position | 3 | 34.276 | 11.425 | 1.887-4.413 | 0.262 | 0.618 |
| runtime_detector | velocity | 3 | 11.507 | 3.836 | 1.887-4.413 | 0.651 | 0.179 |
| runtime_detector | attitude | 3 | 3.275 | 1.092 | 1.887-4.413 | 0.696 | 0.195 |
| runtime_detector | gyro_bias | 3 | 3.121 | 1.040 | 1.887-4.413 | 1.000 | 0.000 |
| runtime_detector | accel_bias | 3 | 3.349 | 1.116 | 1.887-4.413 | 1.000 | 0.000 |
| runtime_detector | full | 15 | 125.969 | 8.398 | 12.328-17.972 | 0.222 | 0.684 |

- oracle_detector zupt_nis: mean 0.104, median 0.054 (consistent: mean 3, median 2.37), fraction above chi2(3) 99 %: 0.000
- oracle_detector zaru_nis: mean 2.031, median 1.601 (consistent: mean 3, median 2.37), fraction above chi2(3) 99 %: 0.003
- runtime_detector zupt_nis: mean 89.707, median 0.063 (consistent: mean 3, median 2.37), fraction above chi2(3) 99 %: 0.068
- runtime_detector zaru_nis: mean 1.951, median 1.538 (consistent: mean 3, median 2.37), fraction above chi2(3) 99 %: 0.000

Runtime detector, per run (the mean NEES above is an average over runs, so a few runs can dominate it): 7 of 25 runs detected fewer than half of the stops (runs 6, 7, 9, 15, 16, 19, 23); the largest final error / sigma among the other runs is 0.69. The drawn vertical accelerometer bias is listed because the detector's norm test compares |f| with g: a vertical bias above its threshold (accel_norm_deviation) hides every stop.

| run | drawn ba_z (m/s^2) | stops detected | false stat. (s) | ZUPT acc./gated/recovered | final horiz. err. (m) | sigma horiz. (m) | err/sigma |
|---|---|---|---|---|---|---|---|
| 0 | 0.018 | 0.805 | 2.260 | 264/16/0 | 0.015 | 0.062 | 0.241 |
| 1 | 0.013 | 0.805 | 2.580 | 264/18/0 | 0.037 | 0.062 | 0.589 |
| 2 | 0.023 | 0.803 | 1.060 | 263/2/0 | 0.014 | 0.063 | 0.226 |
| 3 | 0.009 | 0.805 | 2.760 | 263/23/0 | 0.036 | 0.063 | 0.570 |
| 4 | -0.032 | 0.768 | 2.650 | 252/20/0 | 0.044 | 0.063 | 0.693 |
| 5 | -0.014 | 0.805 | 2.840 | 264/24/0 | 0.015 | 0.062 | 0.241 |
| 6 | -0.041 | 0.276 | 1.430 | 83/21/1 | 12.673 | 0.667 | 18.998 |
| 7 | -0.065 | 0.000 | 0.000 | 0/0/0 | 66.396 | 88.618 | 0.749 |
| 8 | -0.020 | 0.805 | 2.810 | 262/24/0 | 0.031 | 0.063 | 0.496 |
| 9 | 0.047 | 0.000 | 0.000 | 0/0/0 | 24.091 | 89.721 | 0.269 |
| 10 | -0.023 | 0.804 | 2.810 | 263/22/0 | 0.039 | 0.063 | 0.625 |
| 11 | -0.032 | 0.792 | 2.690 | 261/21/0 | 0.000737 | 0.063 | 0.012 |
| 12 | -0.020 | 0.805 | 2.850 | 264/23/0 | 0.020 | 0.062 | 0.315 |
| 13 | 0.012 | 0.805 | 2.470 | 263/18/0 | 0.016 | 0.063 | 0.259 |
| 14 | -0.006 | 0.806 | 2.870 | 263/24/0 | 0.015 | 0.063 | 0.235 |
| 15 | 0.048 | 0.000 | 0.000 | 0/0/0 | 45.796 | 89.794 | 0.510 |
| 16 | 0.076 | 0.000 | 0.000 | 0/0/0 | 131.379 | 90.032 | 1.459 |
| 17 | 0.034 | 0.750 | 1.030 | 248/0/0 | 0.031 | 0.065 | 0.473 |
| 18 | 0.022 | 0.804 | 1.270 | 263/4/0 | 0.010 | 0.063 | 0.159 |
| 19 | 0.044 | 0.000 | 0.000 | 0/0/0 | 88.952 | 89.761 | 0.991 |
| 20 | -0.030 | 0.798 | 2.790 | 262/22/0 | 0.020 | 0.063 | 0.322 |
| 21 | -0.020 | 0.805 | 2.930 | 263/23/0 | 0.011 | 0.063 | 0.171 |
| 22 | 0.005 | 0.806 | 2.980 | 264/24/0 | 0.036 | 0.062 | 0.580 |
| 23 | 0.047 | 0.000 | 0.000 | 0/0/0 | 131.038 | 89.778 | 1.460 |
| 24 | -0.024 | 0.803 | 2.800 | 263/23/0 | 0.005 | 0.063 | 0.072 |

Update-rate ablation (oracle detector):

| scenario | variant | ZUPTs | final horiz. (m) | mean vel. NEES | mean ZUPT NIS | final sigma v (m/s) |
|---|---|---|---|---|---|---|
| stop_and_go | zupt_0.01s_inflated | 4508 | 0.015 | 0.724 | 0.007 | 0.003 |
| stop_and_go | zupt_0.01s_not_inflated | 4508 | 0.010 | 1.135 | 0.021 | 0.001 |
| stop_and_go | zupt_0.1s_inflated | 458 | 0.015 | 0.705 | 0.072 | 0.003 |
| stop_and_go | zupt_0.1s_not_inflated | 458 | 0.015 | 0.705 | 0.072 | 0.003 |
| stop_and_go | zupt_1.0s_inflated | 53 | 0.005 | 0.447 | 0.213 | 0.006 |
| stop_and_go | zupt_1.0s_not_inflated | 53 | 0.005 | 0.447 | 0.213 | 0.006 |
| stop_and_go | zaru_window_0.01s | 458 | 0.014 | 0.702 | 0.071 | 0.003 |
| stop_and_go | zaru_window_1.0s | 458 | 0.015 | 0.705 | 0.072 | 0.003 |
| vibration_mild | zupt_0.01s_inflated | 6001 | 0.059 | 1.193 | 0.007 | 0.003 |
| vibration_mild | zupt_0.01s_not_inflated | 6001 | 0.054 | 1.228 | 0.019 | 0.001 |
| vibration_mild | zupt_0.1s_inflated | 601 | 0.059 | 1.162 | 0.072 | 0.003 |
| vibration_mild | zupt_0.1s_not_inflated | 601 | 0.059 | 1.162 | 0.072 | 0.003 |
| vibration_mild | zupt_1.0s_inflated | 61 | 0.045 | 0.893 | 0.260 | 0.006 |
| vibration_mild | zupt_1.0s_not_inflated | 61 | 0.045 | 0.893 | 0.260 | 0.006 |

Unobservable states during 300 s at rest (scenario 01, runtime detector):

| mode (at t = 10, 60, 120, 300 s) | sigma horiz. (m) | sigma yaw (deg) | sigma bg_z (deg/s) | sigma_p non-decreasing | final horiz. error (m) | final yaw error (deg) |
|---|---|---|---|---|---|---|
| zupt | 0.013, 0.034, 0.049, 0.077 | 0.116, 0.694, 1.393, 3.329 | 0.0115, 0.0117, 0.0119, 0.0119 | yes | 0.006 | -1.580 |
| zaru | 0.142, 12.730, 75.342, 765.398 | 0.031, 0.074, 0.104, 0.164 | 0.0024, 0.0015, 0.0015, 0.0015 | yes | 180.983 | -0.004 |
| combined | 0.013, 0.034, 0.049, 0.077 | 0.031, 0.074, 0.104, 0.164 | 0.0024, 0.0015, 0.0015, 0.0015 | yes | 0.006 | -0.005 |

## Observability (numerical)

| case | rank | expected | theory spans the null space |
|---|---|---|---|
| static_level_zupt | 8 | 8 | yes |
| static_level_zaru | 3 | 3 | yes |
| static_level_zupt_zaru | 9 | 9 | yes |
| static_tilted_zupt_zaru | 9 | 9 | yes |
| two_stops_90deg_yaw_zupt_zaru | 11 | 11 | yes |
| two_stops_90deg_yaw_zupt | 10 | 10 | yes |

## Detector sensitivity (one design value at a time)

| setting | F1 (syn.) | false stat. (s) | exit lat. (s) | rest frac. mean | rest frac. min | stat. while |w|>5 | nav 05 (m) | nav 16 (m) | nav 17b (m) |
|---|---|---|---|---|---|---|---|---|---|
| nominal | 0.661 | 84.460 | 0.266 | 0.986 | 0.965 | 0 | 0.027 | 1.658 | 30.789 |
| threshold_x0.5 | 0.000 | 0.000 | - | 0.138 | 0.000 | 0 | 120.801 | 41.459 | 61.092 |
| threshold_x0.75 | 0.532 | 75.420 | 0.173 | 0.894 | 0.000 | 0 | 0.023 | 2.000 | 30.748 |
| threshold_x1.5 | 0.725 | 98.680 | 0.323 | 0.988 | 0.969 | 0 | 0.045 | 1.689 | 30.827 |
| threshold_x2.0 | 0.720 | 104.080 | 0.384 | 0.989 | 0.973 | 0 | 0.047 | 1.712 | 30.856 |
| threshold_x3.0 | 0.717 | 109.370 | 0.961 | 0.989 | 0.973 | 0 | 0.080 | 1.661 | 30.889 |
| window_0.25s | 0.602 | 84.160 | 0.164 | 0.988 | 0.959 | 0 | - | - | - |
| window_1.0s | 0.612 | 84.220 | 0.332 | 0.979 | 0.941 | 0 | - | - | - |
| min_stationary_0.1s | 0.678 | 89.310 | 0.262 | 0.990 | 0.969 | 0 | - | - | - |
| min_stationary_1.0s | 0.601 | 75.850 | 0.261 | 0.972 | 0.926 | 0 | - | - | - |
| exit_factor_1.0 | 0.571 | 83.370 | 0.193 | 0.921 | 0.300 | 0 | - | - | - |
| exit_factor_2.0 | 0.661 | 84.490 | 0.267 | 0.987 | 0.965 | 0 | - | - | - |
| no_accel_change_test | 0.651 | 92.790 | 1.648 | 0.986 | 0.965 | 0 | - | - | - |

## Thresholds: configuration vs re-derivation (development partition)

| statistic | derived (SI) | config (SI) | relative difference |
|---|---|---|---|
| gyro_rms | 0.003 | 0.003 | 0.009 |
| gyro_axis_std | 0.002 | 0.002 | 0.085 |
| accel_norm_dev | 0.041 | 0.042 | 0.014 |
| accel_axis_std | 0.034 | 0.034 | 0.009 |
| motion_energy | 12.267 | 13.000 | 0.060 |
| accel_change | 0.021 | 0.022 | 0.041 |

## Benchmark (this PC only)

| part | calls | mean (us) | median | p95 | p99 | max |
|---|---|---|---|---|---|---|
| component calibration | 60000 | 13.058 | 12.900 | 19.200 | 21.200 | 7231.900 |
| component detector | 57000 | 18.314 | 18.100 | 22.100 | 74.600 | 227.500 |
| component zupt_update | 5690 | 366.938 | 358.200 | 459.800 | 550.700 | 1198.000 |
| component zaru_update | 568 | 370.918 | 363.900 | 476.800 | 542.700 | 631.800 |
| component covariance_propagation | 56999 | 108.017 | 104.000 | 124.900 | 169.400 | 511.600 |
| pipeline baseline | 57000 | 181.601 | 182.400 | 197.400 | 256.700 | 5332.100 |
| pipeline zupt | 57000 | 226.950 | 185.300 | 570.800 | 655.000 | 7628.500 |
| pipeline zaru | 57000 | 179.280 | 165.300 | 201.100 | 483.500 | 7773.400 |
| pipeline combined | 57000 | 233.925 | 187.200 | 585.800 | 673.600 | 7684.500 |

Peak Python allocation (tracemalloc): baseline 1022.6 KiB, zupt 1022.5 KiB, zaru 1022.6 KiB, combined 1022.6 KiB. PC measurement only. The Raspberry Pi has not been measured (no hardware access in this stage): run `python -m algorithms.zupt_zaru_ins benchmark` on the Pi before any claim.

## Long recording (ALLAN 5 h)

noise-model source (development): NOT independent evidence; long-duration behaviour only. Combined mode, 5.00 h: final horizontal 0.556 m, vertical 0.289 m, yaw -0.048 deg, stationary fraction 0.996 (12 entries, first at 33.74 s). Updates: zaru:accepted 17900, zaru:gate 14, zupt:accepted 179197. Sampling: every 50th epoch and the last one (RMS / max over these); detector statistics and update counts over every epoch.

| t (s) | horiz. (m) | vert. (m) | yaw (deg) | sigma yaw (deg) | 3D att. change (deg) |
|---|---|---|---|---|---|
| 60.000 | 0.294 | 0.326 | -0.283 | 0.245 | 0.284 |
| 600.000 | 0.548 | 0.295 | -0.158 | 0.265 | 1.397 |
| 1800.000 | 0.548 | 0.296 | -0.081 | 0.416 | 1.504 |
| 3600.000 | 0.551 | 0.296 | 0.107 | 0.555 | 1.530 |
| 7200.000 | 0.558 | 0.294 | 0.587 | 0.691 | 1.643 |
| 14400.000 | 0.558 | 0.292 | 0.289 | 0.750 | 1.632 |
| 17986.460 | 0.556 | 0.289 | -0.048 | 0.766 | 1.560 |

## Figures

- figures/static_drift_modes.png
- figures/static_velocity_attitude_modes.png
- figures/static_bias_estimates.png
- figures/static_detector_innovations.png
- figures/static_uncertainty_vs_error.png
- figures/synthetic_detector.png
- figures/synthetic_navigation.png
- figures/synthetic_timeline_05.png
- figures/synthetic_timeline_16.png
- figures/synthetic_timeline_09a.png
- figures/ambiguity_stationary_vs_constant_velocity.png
- figures/consistency_nees.png
- figures/uncertainty_vs_error_mc.png
- figures/update_rate_ablation.png
- figures/observability_singular_values.png
- figures/threshold_sensitivity.png
- figures/rotation_recordings.png
- figures/benchmark_pc.png
