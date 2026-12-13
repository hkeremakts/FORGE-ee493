# Stage S3 evaluation: NHC-aided error-state INS

Generated 2026-12-13T20:15:44+00:00 by `python -m algorithms.nhc_ins evaluate` (parts run now: nees_diagnosis, tuning, detector, recovery, scenarios, monte_carlo, observability, real_data, benchmark). Configuration `configs/ins/nhc_ins.yaml` (sha256 b2a33cb51e...), mode `nhc_zupt_zaru`. Every number is in `summary.json`; tables in the CSV files.

Evidence classes: **simulation** (synthetic truth, the filter's own noise model), **measured** (real recordings, no motion ground truth), **PC only** (benchmark). No result here validates dynamic accuracy on the robot or Raspberry Pi performance.

## 1. Early velocity-NEES spike (simulation)

| case | max velocity NEES | at (s) | NEES at 2 s | mean 0-5 s |
|---|---|---|---|---|
| bias_step_at_navigation_start | 246.3 | 1.1 | 121.9 | 78.84 |
| bias_present_during_alignment | 0.6 | 7.3 | 4e-08 | 8.9e-07 |

**Cause.** The S3.1 probe injected the accelerometer bias as a STEP at the first navigation epoch (from_tau=0), after the stationary alignment. P0 (ErrorStateCovariance.initial_covariance) models a bias that is present DURING the alignment: the leveling then tilts the attitude so that tilt and horizontal bias cancel, and P0 correlates them exactly. A post-alignment step is not cancelled: the horizontal velocity error grows as b t while the predicted velocity covariance grows only with the cancelling combination, so the velocity NEES peaks (S3.1: 69 at 2 s with this probe's settings) until the NHC updates have estimated the bias. With the bias present during the alignment (the P0 model and the S2 Monte Carlo design) the same run stays consistent. Not a filter defect: a truth/prior mismatch of the probe. A real post-alignment accelerometer bias change (warm-up) is covered only by the provisional bias random walk K; the Monte Carlo part checks the early NEES under the filter's own error model.

**Fix.** No covariance change. The probe and the S3.2 tests use the P0-consistent bias model; the early-window NEES is checked in the Monte Carlo part (25 runs, S2 seeds).

## 2. NHC covariance and validity thresholds (simulation, development seeds)

grid search on the DEVELOPMENT seeds only; criterion: minimum geometric mean over the scenarios of horizontal-RMSE(NHC+ZUPT+ZARU) / horizontal-RMSE(S2 ZUPT+ZARU), among the candidates that are not worse than S2 on any scenario (worst ratio <= 1); the configured value is kept unless a candidate improves the criterion by more than 5 %. Stage 0: ZUPT policy (speed guard, S2 recovery on/off); stage 0b: guard release time, also constrained by the final speed at rest (<= 0.05 m/s) of the DEVELOPMENT rotation recordings; stage 1: sigma (lateral = vertical) x correlation time; stage 2: yaw-rate x specific-force-norm validity thresholds at the stage-1 choice; stage 3: validity hold-off (hysteresis).

| candidate | gmean RMSE ratio vs S2 | worst ratio | gmean lateral-v ratio | gated |
|---|---|---|---|---|
| guard=None,recovery=s2 | 0.936 | 1.004 | 0.705 | 149 |
| guard=None,recovery=off | 0.078 | 3.461 | 1.788 | 152 |
| guard=0.05,recovery=s2 | 0.100 | 0.276 | 0.819 | 17 |
| guard=0.1,recovery=s2 | 0.033 | 0.276 | 0.793 | 17 |
| guard=0.2,recovery=s2 | 0.033 | 0.276 | 0.793 | 17 |
| guard=0.3,recovery=s2 | 0.033 | 0.276 | 0.793 | 17 |
| guard_max=None | 0.033 | 0.313 | 0.795 | 17 |
| guard_max=3.0 | 0.495 | 1.685 | 4.550 | 500 |
| guard_max=5.0 | 0.049 | 1.106 | 0.890 | 40 |
| guard_max=10.0 | 0.033 | 0.276 | 0.793 | 17 |
| guard_max=20.0 | 0.033 | 0.313 | 0.795 | 17 |
| sigma=0.01,tau=0.1 | 0.052 | 2.395 | 1.055 | 67 |
| sigma=0.01,tau=0.5 | 0.041 | 0.344 | 1.032 | 36 |
| sigma=0.02,tau=0.1 | 0.033 | 0.276 | 0.793 | 17 |
| sigma=0.02,tau=0.5 | 0.035 | 0.357 | 1.018 | 0 |
| sigma=0.05,tau=0.1 | 0.035 | 0.357 | 1.013 | 0 |
| sigma=0.05,tau=0.5 | 0.034 | 0.354 | 0.949 | 0 |
| sigma=0.1,tau=0.1 | 0.034 | 0.353 | 0.960 | 0 |
| sigma=0.1,tau=0.5 | 0.033 | 0.356 | 0.886 | 0 |
| sigma=0.2,tau=0.1 | 0.033 | 0.357 | 0.888 | 0 |
| sigma=0.2,tau=0.5 | 0.038 | 1.059 | 1.003 | 0 |
| yaw=45.0,norm=0.5 | 0.039 | 0.591 | 0.994 | 10 |
| yaw=45.0,norm=1.0 | 0.039 | 0.591 | 0.994 | 10 |
| yaw=45.0,norm=2.0 | 0.039 | 0.591 | 0.994 | 10 |
| yaw=45.0,norm=None | 0.039 | 0.591 | 0.991 | 18 |
| yaw=60.0,norm=0.5 | 0.038 | 0.574 | 0.902 | 11 |
| yaw=60.0,norm=1.0 | 0.038 | 0.574 | 0.902 | 11 |
| yaw=60.0,norm=2.0 | 0.038 | 0.574 | 0.902 | 11 |
| yaw=60.0,norm=None | 0.038 | 0.574 | 0.900 | 19 |
| yaw=90.0,norm=0.5 | 0.036 | 0.525 | 0.808 | 12 |
| yaw=90.0,norm=1.0 | 0.036 | 0.525 | 0.808 | 12 |
| yaw=90.0,norm=2.0 | 0.036 | 0.525 | 0.808 | 12 |
| yaw=90.0,norm=None | 0.036 | 0.525 | 0.806 | 20 |
| yaw=None,norm=0.5 | 0.033 | 0.276 | 0.793 | 17 |
| yaw=None,norm=1.0 | 0.033 | 0.276 | 0.793 | 17 |
| yaw=None,norm=2.0 | 0.033 | 0.276 | 0.793 | 17 |
| yaw=None,norm=None | 0.033 | 0.276 | 0.790 | 25 |
| holdoff=0 | 0.033 | 0.276 | 0.793 | 17 |
| holdoff=0.3 | 0.033 | 0.276 | 0.799 | 17 |
| holdoff=1 | 0.033 | 0.276 | 0.886 | 17 |

Chosen: `{"zupt_speed_guard_m_s": 0.2, "zupt_speed_guard_max_s": 10.0, "zupt_recovery_after_s": 1.0, "sigma_m_s": 0.02, "correlation_time_s": 0.1, "max_yaw_rate_deg_s": null, "max_accel_norm_deviation_m_s2": 0.5, "validity_holdoff_s": 0.0}`; YAML: `{"zupt_speed_guard_m_s": 0.2, "zupt_speed_guard_max_s": 10.0, "zupt_recovery_after_s": 1.0, "sigma_m_s": 0.02, "correlation_time_s": 0.1, "max_yaw_rate_deg_s": null, "max_accel_norm_deviation_m_s2": 0.5, "validity_holdoff_s": 0.0}`; match: **True**.

Limitation: synthetic scenarios with the filter's own noise model and scenario structures shared with the evaluation seeds; the real robot's slip and vibration are unknown: the values remain provisional until robot development recordings exist.

Stage 0b, real development rotation recordings, max final speed at rest (m/s): guard_max=None 5.854, guard_max=3.0 0.007, guard_max=5.0 0.007, guard_max=10.0 0.007, guard_max=20.0 0.007.

## 3. Stationary-detector refinements (simulation)

adopt 'both' for the NHC configuration if, on the development seeds, it lowers the geometric-mean horizontal RMSE against the S2 detector, is never more than 5 % worse on a scenario and adds at most 1 s of false stationary time.

| seeds | variant | mean F1 | gmean RMSE ratio vs S2 | worst ratio | false stationary (s) | drift-rest exits |
|---|---|---|---|---|---|---|
| development | s2 | 0.695 | 1.000 | 1.000 | 82.2 | 2 |
| development | startup_norm | 0.721 | 0.210 | 1.001 | 86.5 | 2 |
| development | adaptive_reference | 0.695 | 0.981 | 1.001 | 82.3 | 1 |
| development | both | 0.721 | 0.216 | 1.001 | 86.6 | 1 |
| evaluation | s2 | 0.607 | 1.000 | 1.000 | 333.5 | 2 |
| evaluation | both | 0.655 | 0.410 | 1.009 | 348.1 | 1 |

Adopt refined detector for the NHC configuration: **False**. NHC configuration detector: `{"norm_reference": "gravity", "reference_tau_s": null, "reference_max_drift_m_s2": null}`. configs/ins/zupt_zaru_ins.yaml keeps norm_reference gravity and a fixed f_ref (S2 results unchanged).

## 4. Divergence recovery and constant-velocity ambiguity (simulation)

| scenario | variant | final horizontal (m) | forward v RMSE (m/s) | false stationary (s) | recoveries | speed-guard skips |
|---|---|---|---|---|---|---|
| 16 | combined | 1.658 | 0.055 | -0.3 | 3 | 0 |
| 16 | combined_no_recovery | 28.365 | 0.611 | -0.3 | 0 | 0 |
| 16 | nhc_zupt_zaru_s2_policy | 1.658 | 0.055 | -0.3 | 3 | 0 |
| 16 | nhc_zupt_zaru_no_recovery | 9.175 | 0.432 | -0.3 | 0 | 0 |
| 16 | nhc_zupt_zaru | 1.658 | 0.055 | -0.3 | 3 | 0 |
| 16 | nhc | 44.612 | 0.727 | -0.3 | 0 | 0 |
| 17a | combined | 0.005 | 0.001 | 0.0 | 0 | 0 |
| 17a | combined_no_recovery | 0.005 | 0.001 | 0.0 | 0 | 0 |
| 17a | nhc_zupt_zaru_s2_policy | 0.005 | 0.001 | 0.0 | 0 | 0 |
| 17a | nhc_zupt_zaru_no_recovery | 0.005 | 0.001 | 0.0 | 0 | 0 |
| 17a | nhc_zupt_zaru | 0.005 | 0.001 | 0.0 | 0 | 0 |
| 17a | nhc | 33.810 | 0.693 | 0.0 | 0 | 0 |
| 17b | combined | 30.789 | 0.469 | 0.0005 | 1 | 0 |
| 17b | combined_no_recovery | 26.951 | 0.394 | 0.0005 | 0 | 0 |
| 17b | nhc_zupt_zaru_s2_policy | 30.789 | 0.469 | 0.0005 | 1 | 0 |
| 17b | nhc_zupt_zaru_no_recovery | 26.951 | 0.394 | 0.0005 | 0 | 0 |
| 17b | nhc_zupt_zaru | 25.797 | 0.429 | 0.0005 | 1 | 105 |
| 17b | nhc | 36.566 | 0.746 | 0.0005 | 0 | 0 |
| 17c | combined | 1.238 | 0.019 | -0.7 | 0 | 0 |
| 17c | combined_no_recovery | 1.238 | 0.019 | -0.7 | 0 | 0 |
| 17c | nhc_zupt_zaru_s2_policy | 1.238 | 0.019 | -0.7 | 0 | 0 |
| 17c | nhc_zupt_zaru_no_recovery | 1.238 | 0.019 | -0.7 | 0 | 0 |
| 17c | nhc_zupt_zaru | 1.238 | 0.019 | -0.7 | 0 | 0 |
| 17c | nhc | 33.929 | 0.696 | -0.7 | 0 | 0 |

The IMU-only detector cannot separate a constant-velocity cruise from rest (17a/17b: identical IMU samples). NHC constrains the lateral and vertical velocity only, so the ambiguity is a FORWARD-velocity ambiguity that NHC itself does not observe. With the S2 ZUPT policy a false stop either passes the gate (the forward velocity variance is large between stops) or is forced by the divergence recovery after 1 s; both set a moving robot's velocity to zero. The speed guard uses the filter's own speed estimate (bounded laterally and vertically by NHC) to refuse such ZUPTs. Cost: a true stop whose velocity error exceeds the guard is not corrected by ZUPT (scenario 16-like divergence); a cruise slower than the guard (17c creep) is still frozen. Wheel odometry or external aiding resolves both.

Decision: S2 modes and the S2 configuration keep the S2 policy unchanged (recovery after 1 s, no guard). The NHC modes use the ZUPT policy chosen in part 2 stage 0 on development seeds.

## 5. Vehicle scenarios and ablations (simulation, evaluation seeds)

- **C1 square_stops** (compliant): Four 4 m legs at 0.5 m/s, stops and 90 deg turns in place (NHC holds exactly). Expected: NHC bounds lateral/vertical velocity error between stops; position and yaw stay unobservable.
- **C2 continuous_curves** (compliant): 33 s of continuous driving at 0.6 m/s with three turns while moving (up to 67 deg/s); no stop between start and end. Expected: Without stops ZUPT cannot help; NHC alone bounds the lateral/vertical velocity error.
- **C3 pivot_with_lever_arm** (compliant): Drive, 180 deg turn in place, drive back; the IMU sits 0.25 m ahead and 0.05 m right of the constraint point (l = c - IMU = (-0.25, 0.05, 0) m). Expected: The configured lever arm makes the constraint exact; a zero lever arm sees omega x l as a violation during the turns.
- **V1 skid_in_fast_turns** (violation): Two fast turns while moving (75 deg/s peak) with an outward lateral skid of 0.2 m/s for 1.2 s each. Expected: The skid violates the lateral constraint; the yaw-rate validity check should skip most of it; the gate rejects the rest or the error is absorbed.
- **V2 sideways_push** (violation): Straight drive at 0.5 m/s; the robot is pushed sideways at 0.15 m/s for 2.5 s (low yaw rate: no validity check fires). Expected: A violation that no causal check can see: NHC pulls the lateral velocity to zero (position error about the pushed distance); the gate / adaptive R limit the damage.
- **V3 bumps** (violation): Straight drive over four 2 cm bumps (0.3 s each, vertical speed up to 0.27 m/s, vertical acceleration up to 5.5 m/s^2). Expected: Short vertical violations; the specific-force validity check skips the bump epochs.
- **V4_2 mounting_yaw_2deg** (violation): Square drive; the IMU is yawed by 2 deg against the vehicle (identity assumed). Expected: Forward speed leaks into the IMU lateral axis (0.5 m/s x sin(err)): a persistent bias in the constraint; the mounting must be measured.
- **V4_5 mounting_yaw_5deg** (violation): Square drive; the IMU is yawed by 5 deg against the vehicle (identity assumed). Expected: Forward speed leaks into the IMU lateral axis (0.5 m/s x sin(err)): a persistent bias in the constraint; the mounting must be measured.

| scenario | run | horizontal RMSE (m) | final horizontal (m) | lateral v RMSE (m/s) | vertical v RMSE (m/s) | NHC accepted / gated | final yaw err (deg) |
|---|---|---|---|---|---|---|---|
| C1 | baseline | 5.054 | 13.945 | 0.253 | 0.885 | 0 / 0 | -0.36 |
| C1 | combined | 3.220 | 0.002 | 0.003 | 0.002 | 0 / 0 | 0.01 |
| C1 | nhc | 0.496 | 0.049 | 0.002 | 0.002 | 610 / 0 | -0.25 |
| C1 | nhc_zupt | 0.055 | 0.049 | 0.006 | 0.002 | 237 / 0 | -0.29 |
| C1 | nhc_zaru | 0.488 | 0.045 | 0.002 | 0.002 | 610 / 0 | 0.01 |
| C1 | nhc_zupt_zaru | 0.044 | 0.045 | 0.006 | 0.002 | 237 / 0 | 0.01 |
| C1 | lateral_only_ablation | 0.044 | 0.045 | 0.006 | 0.003 | 237 / 0 | 0.01 |
| C1 | vertical_only_ablation | 0.056 | 0.051 | 0.011 | 0.002 | 237 / 0 | 0.01 |
| C1 | schedule_always_ablation | 0.033 | 0.033 | 0.002 | 0.002 | 610 / 0 | 0.01 |
| C1 | no_validity_ablation | 0.044 | 0.045 | 0.006 | 0.002 | 237 / 0 | 0.01 |
| C1 | no_gate_ablation | 0.044 | 0.045 | 0.006 | 0.002 | 237 / 0 | 0.01 |
| C1 | adaptive_R | 0.044 | 0.045 | 0.006 | 0.002 | 237 / 0 | 0.01 |
| C1 | s2_zupt_policy_ablation | 3.221 | 0.005 | 0.002 | 0.002 | 237 / 0 | 0.01 |
| C1 | no_speed_guard_no_recovery_ablation | 0.044 | 0.045 | 0.006 | 0.002 | 237 / 0 | 0.01 |
| C1 | refined_detector | 0.044 | 0.045 | 0.006 | 0.002 | 237 / 0 | 0.01 |
| C2 | baseline | 4.207 | 10.851 | 0.352 | 0.566 | 0 / 0 | -0.17 |
| C2 | combined | 3.779 | 4.460 | 0.220 | 0.004 | 0 / 0 | -0.08 |
| C2 | nhc | 0.053 | 0.178 | 0.003 | 0.002 | 390 / 0 | -0.15 |
| C2 | nhc_zupt | 0.085 | 0.039 | 0.009 | 0.004 | 174 / 0 | -0.15 |
| C2 | nhc_zaru | 0.048 | 0.175 | 0.003 | 0.002 | 390 / 0 | -0.07 |
| C2 | nhc_zupt_zaru | 0.093 | 0.040 | 0.010 | 0.004 | 174 / 0 | -0.07 |
| C2 | lateral_only_ablation | 0.094 | 0.040 | 0.010 | 0.027 | 174 / 0 | -0.07 |
| C2 | vertical_only_ablation | 4.143 | 10.316 | 0.266 | 0.004 | 174 / 0 | -0.07 |
| C2 | schedule_always_ablation | 0.036 | 0.034 | 0.003 | 0.002 | 390 / 0 | -0.07 |
| C2 | no_validity_ablation | 0.093 | 0.040 | 0.010 | 0.004 | 174 / 0 | -0.07 |
| C2 | no_gate_ablation | 0.093 | 0.040 | 0.010 | 0.004 | 174 / 0 | -0.07 |
| C2 | adaptive_R | 0.093 | 0.040 | 0.010 | 0.004 | 174 / 0 | -0.07 |
| C2 | s2_zupt_policy_ablation | 2.612 | 1.563 | 0.239 | 0.003 | 65 / 109 | -0.08 |
| C2 | no_speed_guard_no_recovery_ablation | 8.664 | 21.713 | 0.425 | 0.004 | 81 / 93 | -0.08 |
| C2 | refined_detector | 0.092 | 0.040 | 0.010 | 0.004 | 174 / 0 | -0.07 |
| C3 | baseline | 2.693 | 7.192 | 0.202 | 0.448 | 0 / 0 | -0.14 |
| C3 | combined | 1.498 | 0.015 | 0.013 | 0.003 | 0 / 0 | -0.05 |
| C3 | nhc | 0.285 | 0.015 | 0.003 | 0.002 | 310 / 0 | -0.16 |
| C3 | nhc_zupt | 0.028 | 0.020 | 0.006 | 0.003 | 142 / 0 | -0.15 |
| C3 | nhc_zaru | 0.260 | 0.012 | 0.002 | 0.002 | 310 / 0 | -0.05 |
| C3 | nhc_zupt_zaru | 0.027 | 0.020 | 0.003 | 0.003 | 142 / 0 | -0.05 |
| C3 | lateral_only_ablation | 0.027 | 0.020 | 0.003 | 0.005 | 142 / 0 | -0.05 |
| C3 | vertical_only_ablation | 0.040 | 0.027 | 0.014 | 0.003 | 142 / 0 | -0.05 |
| C3 | schedule_always_ablation | 0.024 | 0.016 | 0.002 | 0.002 | 310 / 0 | -0.05 |
| C3 | no_validity_ablation | 0.027 | 0.020 | 0.003 | 0.003 | 142 / 0 | -0.05 |
| C3 | no_gate_ablation | 0.027 | 0.020 | 0.003 | 0.003 | 142 / 0 | -0.05 |
| C3 | adaptive_R | 0.027 | 0.020 | 0.003 | 0.003 | 142 / 0 | -0.05 |
| C3 | s2_zupt_policy_ablation | 1.505 | 0.014 | 0.002 | 0.002 | 142 / 0 | -0.05 |
| C3 | no_speed_guard_no_recovery_ablation | 0.027 | 0.020 | 0.003 | 0.003 | 142 / 0 | -0.05 |
| C3 | refined_detector | 0.027 | 0.020 | 0.003 | 0.003 | 142 / 0 | -0.05 |
| C3 | no_lever_arm_ablation | 14.381 | 41.007 | 0.996 | 0.013 | 46 / 96 | -0.05 |
| V1 | baseline | 4.157 | 9.315 | 0.144 | 0.566 | 0 / 0 | -0.28 |
| V1 | combined | 4.065 | 8.255 | 0.144 | 0.002 | 0 / 0 | 0.04 |
| V1 | nhc | 27.319 | 62.908 | 0.890 | 0.008 | 198 / 192 | -0.42 |
| V1 | nhc_zupt | 1.533 | 4.182 | 0.093 | 0.005 | 91 / 9 | 0.47 |
| V1 | nhc_zaru | 2.083 | 4.456 | 0.059 | 0.003 | 336 / 54 | 0.06 |
| V1 | nhc_zupt_zaru | 1.124 | 1.324 | 0.056 | 0.005 | 89 / 11 | 0.05 |
| V1 | lateral_only_ablation | 1.321 | 0.300 | 0.046 | 0.034 | 87 / 13 | 0.05 |
| V1 | vertical_only_ablation | 5.323 | 13.351 | 0.184 | 0.005 | 100 / 0 | 0.04 |
| V1 | schedule_always_ablation | 1.727 | 0.735 | 0.059 | 0.003 | 335 / 55 | 0.06 |
| V1 | no_validity_ablation | 1.124 | 1.324 | 0.056 | 0.005 | 89 / 11 | 0.05 |
| V1 | no_gate_ablation | 1.473 | 3.588 | 0.128 | 0.006 | 100 / 0 | 0.08 |
| V1 | adaptive_R | 1.296 | 1.576 | 0.070 | 0.005 | 98 / 2 | 0.04 |
| V1 | s2_zupt_policy_ablation | 3.384 | 7.407 | 0.119 | 0.002 | 73 / 27 | 0.04 |
| V1 | no_speed_guard_no_recovery_ablation | 13.006 | 29.300 | 0.467 | 0.006 | 48 / 52 | 0.04 |
| V1 | refined_detector | 1.123 | 1.326 | 0.056 | 0.005 | 89 / 11 | 0.04 |
| V2 | baseline | 0.883 | 2.392 | 0.113 | 0.352 | 0 / 0 | -0.18 |
| V2 | combined | 4.837 | 8.499 | 0.003 | 0.003 | 0 / 0 | -0.03 |
| V2 | nhc | 0.414 | 0.853 | 0.008 | 0.003 | 231 / 19 | -0.18 |
| V2 | nhc_zupt | 2.967 | 7.929 | 0.429 | 0.008 | 36 / 24 | -0.19 |
| V2 | nhc_zaru | 0.122 | 0.211 | 0.007 | 0.003 | 231 / 19 | -0.03 |
| V2 | nhc_zupt_zaru | 1.535 | 3.798 | 0.202 | 0.008 | 31 / 29 | -0.03 |
| V2 | lateral_only_ablation | 0.232 | 0.254 | 0.027 | 0.014 | 52 / 8 | -0.03 |
| V2 | vertical_only_ablation | 0.187 | 0.116 | 0.021 | 0.003 | 60 / 0 | -0.03 |
| V2 | schedule_always_ablation | 0.130 | 0.056 | 0.006 | 0.003 | 231 / 19 | -0.03 |
| V2 | no_validity_ablation | 1.535 | 3.798 | 0.202 | 0.008 | 31 / 29 | -0.03 |
| V2 | no_gate_ablation | 0.510 | 0.621 | 0.059 | 0.003 | 60 / 0 | -0.03 |
| V2 | adaptive_R | 0.707 | 0.516 | 0.105 | 0.003 | 59 / 1 | -0.03 |
| V2 | s2_zupt_policy_ablation | 4.837 | 8.499 | 0.005 | 0.002 | 50 / 10 | -0.03 |
| V2 | no_speed_guard_no_recovery_ablation | 1.535 | 3.798 | 0.202 | 0.008 | 31 / 29 | -0.03 |
| V2 | refined_detector | 1.535 | 3.796 | 0.202 | 0.008 | 31 / 29 | -0.03 |
| V3 | baseline | 0.812 | 2.147 | 0.091 | 0.358 | 0 / 0 | -0.09 |
| V3 | combined | 4.841 | 8.507 | 0.001 | 0.003 | 0 / 0 | -0.02 |
| V3 | nhc | 0.512 | 2.078 | 0.002 | 0.003 | 238 / 0 | -0.10 |
| V3 | nhc_zupt | 0.214 | 0.086 | 0.003 | 0.003 | 71 / 0 | -0.10 |
| V3 | nhc_zaru | 0.240 | 0.007 | 0.002 | 0.003 | 238 / 0 | -0.03 |
| V3 | nhc_zupt_zaru | 0.149 | 0.087 | 0.002 | 0.003 | 71 / 0 | -0.03 |
| V3 | lateral_only_ablation | 0.150 | 0.087 | 0.002 | 0.008 | 71 / 0 | -0.03 |
| V3 | vertical_only_ablation | 0.162 | 0.108 | 0.011 | 0.003 | 71 / 0 | -0.03 |
| V3 | schedule_always_ablation | 0.150 | 0.087 | 0.001 | 0.002 | 238 / 0 | -0.03 |
| V3 | no_validity_ablation | 0.149 | 0.087 | 0.002 | 0.003 | 75 / 8 | -0.03 |
| V3 | no_gate_ablation | 0.149 | 0.087 | 0.002 | 0.003 | 71 / 0 | -0.03 |
| V3 | adaptive_R | 0.149 | 0.087 | 0.002 | 0.003 | 71 / 0 | -0.03 |
| V3 | s2_zupt_policy_ablation | 4.841 | 8.507 | 0.001 | 0.002 | 71 / 0 | -0.02 |
| V3 | no_speed_guard_no_recovery_ablation | 0.149 | 0.087 | 0.002 | 0.003 | 71 / 0 | -0.03 |
| V3 | refined_detector | 0.154 | 0.086 | 0.002 | 0.003 | 71 / 0 | -0.03 |
| V4_2 | baseline | 6.371 | 18.000 | 0.328 | 0.898 | 0 / 0 | -0.51 |
| V4_2 | combined | 3.215 | 0.020 | 0.013 | 0.003 | 0 / 0 | 0.00 |
| V4_2 | nhc | 0.513 | 0.092 | 0.014 | 0.002 | 610 / 0 | -0.59 |
| V4_2 | nhc_zupt | 0.081 | 0.056 | 0.017 | 0.002 | 237 / 0 | -0.46 |
| V4_2 | nhc_zaru | 0.372 | 0.149 | 0.014 | 0.002 | 610 / 0 | 0.01 |
| V4_2 | nhc_zupt_zaru | 0.063 | 0.041 | 0.015 | 0.002 | 237 / 0 | 0.01 |
| V4_2 | lateral_only_ablation | 0.063 | 0.041 | 0.015 | 0.003 | 237 / 0 | 0.01 |
| V4_2 | vertical_only_ablation | 0.056 | 0.050 | 0.007 | 0.002 | 237 / 0 | 0.01 |
| V4_2 | schedule_always_ablation | 0.088 | 0.029 | 0.014 | 0.002 | 610 / 0 | 0.02 |
| V4_2 | no_validity_ablation | 0.063 | 0.041 | 0.015 | 0.002 | 237 / 0 | 0.01 |
| V4_2 | no_gate_ablation | 0.063 | 0.041 | 0.015 | 0.002 | 237 / 0 | 0.01 |
| V4_2 | adaptive_R | 0.063 | 0.041 | 0.015 | 0.002 | 237 / 0 | 0.01 |
| V4_2 | s2_zupt_policy_ablation | 3.210 | 0.027 | 0.013 | 0.002 | 237 / 0 | -0.01 |
| V4_2 | no_speed_guard_no_recovery_ablation | 0.063 | 0.041 | 0.015 | 0.002 | 237 / 0 | 0.01 |
| V4_2 | refined_detector | 0.063 | 0.042 | 0.015 | 0.002 | 237 / 0 | 0.02 |
| V4_5 | baseline | 10.683 | 26.485 | 0.425 | 0.903 | 0 / 0 | -0.52 |
| V4_5 | combined | 3.198 | 0.038 | 0.030 | 0.003 | 0 / 0 | 0.06 |
| V4_5 | nhc | 1.064 | 0.173 | 0.032 | 0.002 | 610 / 0 | -0.85 |
| V4_5 | nhc_zupt | 0.149 | 0.044 | 0.032 | 0.003 | 237 / 0 | -0.44 |
| V4_5 | nhc_zaru | 0.887 | 0.124 | 0.032 | 0.002 | 610 / 0 | 0.06 |
| V4_5 | nhc_zupt_zaru | 0.126 | 0.033 | 0.025 | 0.003 | 237 / 0 | 0.06 |
| V4_5 | lateral_only_ablation | 0.126 | 0.033 | 0.025 | 0.004 | 237 / 0 | 0.06 |
| V4_5 | vertical_only_ablation | 0.033 | 0.019 | 0.007 | 0.003 | 237 / 0 | 0.06 |
| V4_5 | schedule_always_ablation | 0.246 | 0.037 | 0.031 | 0.002 | 610 / 0 | 0.07 |
| V4_5 | no_validity_ablation | 0.126 | 0.033 | 0.025 | 0.003 | 237 / 0 | 0.06 |
| V4_5 | no_gate_ablation | 0.126 | 0.033 | 0.025 | 0.003 | 237 / 0 | 0.06 |
| V4_5 | adaptive_R | 0.121 | 0.037 | 0.024 | 0.003 | 237 / 0 | 0.06 |
| V4_5 | s2_zupt_policy_ablation | 3.210 | 0.017 | 0.029 | 0.002 | 237 / 0 | 0.05 |
| V4_5 | no_speed_guard_no_recovery_ablation | 0.126 | 0.033 | 0.025 | 0.003 | 237 / 0 | 0.06 |
| V4_5 | refined_detector | 0.126 | 0.033 | 0.025 | 0.003 | 237 / 0 | 0.07 |

Covariance PSD violations over every run: **0**.

## 6. Monte Carlo consistency (simulation, 25 runs, S2 seeds 2026121400)

ANEES / dof per block (1 = consistent).

| configuration | detector | position | velocity | attitude | gyro bias | accel bias | full | velocity 1-5 s | NHC NIS mean (dof) |
|---|---|---|---|---|---|---|---|---|---|
| nhc_zupt_zaru | oracle_detector | 0.123 | 0.347 | 0.615 | 1.000 | 0.841 | 0.666 | 0.210 | 0.036 (2) |
| nhc_zupt_zaru | runtime_detector | 0.192 | 0.388 | 0.645 | 0.874 | 0.831 | 0.673 | 0.352 | 0.039 (2) |
| nhc_zupt_zaru_adaptive | oracle_detector | 0.123 | 0.347 | 0.615 | 1.000 | 0.841 | 0.666 | 0.210 | 0.036 (2) |
| nhc | no_detector_updates | 0.466 | 0.490 | 0.794 | 0.847 | 0.856 | 0.739 | 0.672 | 0.039 (2) |
| S2 combined (stored) | oracle_detector | 0.191 | 0.407 | 0.644 | 1.007 | 0.884 | 0.700 | - | - |
| S2 combined (stored) | runtime_detector | 11.425 | 3.836 | 1.092 | 1.040 | 1.116 | 8.398 | - | - |

same seeds and trajectory as S2 (square with stops; motion along the body x axis, so NHC holds exactly in the truth). R_nhc (sigma) models real-robot violations that the synthetic truth does not contain: NHC NIS below its dof is expected (conservative R).

## 7. Observability (theory, numerical)

rank of the stacked H_k Phi(t_k, 0) (runtime transition ErrorStateCovariance.transition, runtime NHC Jacobian), columns normalized; per-state unobservability = norm of the state's row in the null-space basis (1: fully unobservable, 0: fully observable).

| case | rank | fully unobservable | fully observable |
|---|---|---|---|
| straight_nhc_only | 7 | px, py, pz, vx, dth_y, dth_z, bax | vy, vz, bgx, bgy, bgz, baz |
| curves_nhc_only | 11 | px, py, pz, dth_z | vx, vy, vz, dth_x, dth_y, bgx, bgy, bgz, bax, bay, baz |
| square_stops_zupt_zaru_only | 11 | px, py, pz, dth_z | vx, vy, vz, dth_x, dth_y, bgx, bgy, bgz, bax, bay, baz |
| square_stops_nhc_zupt_zaru | 11 | px, py, pz, dth_z | vx, vy, vz, dth_x, dth_y, bgx, bgy, bgz, bax, bay, baz |

Expectation: position (3) never observable; global yaw never; NHC on a straight line leaves the forward velocity / forward accel-bias combination unobservable; turns while moving rotate the body axes and make more of the accel-bias / heading-relative states observable.

## 8. Real recordings (measured; no motion ground truth)

| IMUSTATICV1 (regression) | final horizontal (m) | final vertical (m) | 3-D RMSE (m) |
|---|---|---|---|
| combined | 0.0072 | 0.0017 | 0.0084 |
| nhc | 3977.5932 | 593.9641 | 2024.7586 |
| nhc_zupt_zaru | 0.0056 | 0.0017 | 0.0085 |

S2 numerical preservation (combined through the S3 pipeline vs the stored S2 summary): **identical**.
Raw input unchanged by the replays: **True**.

| rotation recording | role | mode | rotation error (deg) | final horizontal (m) | final vertical (m) |
|---|---|---|---|---|---|
| GXCALN01 | development_motion | combined | 3.03 | 3.273 | 2.037 |
| GXCALN01 | development_motion | nhc_zupt_zaru | 3.05 | 7.128 | 2.553 |
| GXCALN02 | evaluation_diagnostic | combined | 5.34 | 18.123 | -1.520 |
| GXCALN02 | evaluation_diagnostic | nhc_zupt_zaru | 5.45 | 1.190 | -4.075 |
| GXCALP01 | development_motion | combined | -2.70 | 0.116 | -0.098 |
| GXCALP01 | development_motion | nhc_zupt_zaru | -2.70 | 0.049 | -0.098 |
| GXVALP90 | evaluation_motion | combined | -1.60 | 0.097 | -0.014 |
| GXVALP90 | evaluation_motion | nhc_zupt_zaru | -1.60 | 0.085 | -0.014 |
| GYCALN02 | development_motion | combined | -2.94 | 1.457 | -0.316 |
| GYCALN02 | development_motion | nhc_zupt_zaru | -2.97 | 5.723 | 3.322 |
| GYCALP01 | development_motion | combined | 2.24 | 0.591 | 0.042 |
| GYCALP01 | development_motion | nhc_zupt_zaru | 2.27 | 0.290 | 0.014 |
| GYCALP02 | development_motion | combined | 1.93 | 0.941 | 0.088 |
| GYCALP02 | development_motion | nhc_zupt_zaru | 1.96 | 8.468 | 0.169 |
| GYVALN90 | evaluation_motion | combined | 0.95 | 0.085 | -0.004 |
| GYVALN90 | evaluation_motion | nhc_zupt_zaru | 0.95 | 0.070 | -0.005 |
| GYVALP90 | evaluation_motion | combined | 0.88 | 0.087 | 0.024 |
| GYVALP90 | evaluation_motion | nhc_zupt_zaru | 0.88 | 0.545 | 0.310 |
| GZCALN01 | development_motion | combined | -2.35 | 0.289 | -0.255 |
| GZCALN01 | development_motion | nhc_zupt_zaru | -2.37 | 0.249 | -0.030 |
| GZCALP03 | development_motion | combined | 3.13 | 0.394 | 0.073 |
| GZCALP03 | development_motion | nhc_zupt_zaru | 3.15 | 0.195 | 0.034 |
| GZVALN180 | evaluation_motion | combined | 3.45 | 0.322 | -0.003 |
| GZVALN180 | evaluation_motion | nhc_zupt_zaru | 3.44 | 2.883 | 0.133 |
| GZVALN90 | evaluation_motion | combined | -0.94 | 1.030 | 1.098 |
| GZVALN90 | evaluation_motion | nhc_zupt_zaru | -0.93 | 4.236 | 2.029 |
| GZVALP90R2 | evaluation_motion | combined | 1.30 | 1.173 | -1.290 |
| GZVALP90R2 | evaluation_motion | nhc_zupt_zaru | 1.30 | 1.491 | -2.700 |

No moving-robot recording with ground truth exists: real data checks regression, stability and the stationary drift only. The hand rotations are NOT vehicle motion (roll/pitch rotations of a hand-held IMU); NHC is applied as configured and its validity checks are exercised.

## 10. Benchmark (PC only)

Intel64 Family 6 Model 140 Stepping 1, GenuineIntel 3.11.4; 60000 samples of IMUSTATICV1_MPU6500_10M_20261212_214555.

| pipeline | mean (us) | p99 (us) | max (us) | CPU at 100 Hz |
|---|---|---|---|---|
| combined | 238.0 | 880.5 | 32218.6 | 2.4 % |
| nhc | 225.0 | 822.6 | 30928.7 | 2.3 % |
| nhc_zupt_zaru | 227.6 | 738.6 | 5581.2 | 2.3 % |
| nhc_zupt_zaru_adaptive | 242.7 | 879.6 | 24880.9 | 2.4 % |

PC only (this machine). Worst p99 880 us per sample against the 100 Hz budget of 10000 us. Not a Raspberry Pi measurement.

## Figures

![nees_diagnosis.png](figures/nees_diagnosis.png)
![scenario_lateral_velocity_error.png](figures/scenario_lateral_velocity_error.png)
![monte_carlo_anees.png](figures/monte_carlo_anees.png)

