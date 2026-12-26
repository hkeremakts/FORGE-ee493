# Overnight IMU-only localization research (2026-12-15)

Record: LOG `maa-2026-12-15-overnight-imu-adaptive`. Code: `raptor/IMU/algorithms/hybrid_ins/adaptive.py`,
`fusion/imu_research/`. Tests: `fusion/tests/test_imu_research.py`. Morning protocol (Turkish):
[../SABAH_IMU_TEST_REHBERI.md](../SABAH_IMU_TEST_REHBERI.md).

**Evidence status.** Everything below is offline. "Recorded" means a replay of existing raw IMU recordings with no
continuous ground truth (only rest windows, user-reported stops and the reported SDD slide direction). "Synthetic"
means simulation with an MPU6500-like error model (measured noise, simulated biases), not hardware. No new hardware
test was run and nothing was deployed to the Pi. Timing numbers are from a Windows PC, not the Pi.

## 1. Summary

* Two new experimental profiles, **Adaptive Board** (`S3_adaptive_board`) and **Adaptive Robot**
  (`S3_adaptive_robot`), are selectable in the GUI and the CLI. They share one core with S3 (same inputs, outputs,
  15-state ESKF and updates). The default (`S3_nhc_zupt_zaru`) and every existing option are unchanged. Replaying 5
  recordings x 3 modes (fused, UWB-only, IMU-only) with the default configuration gives output identical to the
  previous code.
* Problem A (SDD 033822 lateral slide): the adaptive lateral NHC releases the constraint during the slide. The slide
  window median Y becomes -0.97 m (board), the reported -Y direction, instead of +4.80 m (S3). The Y peak drops
  from 6.98 m to 0.03 m. No 179 s value, slide time or recording name is used by the algorithm.
* Problem B (CP 031033 post-turn stop): a rest-anchored free strapdown (ISS) shows whether the filter speed is real.
  CP peak radius is 0.63 m (board), against 11.07 m (S3) and 0.80 m (Erken ZUPT). The same mechanism holds ZUPT in a
  plausible constant-velocity cruise, which the S3 guard cannot do after its 10 s fallback.
* Problems C/D: heading is a consider state at ZUPT/ZARU. Lateral NHC tilt/bias protection is used on the board.
  Position hold at rest and soft ZUPT were implemented, tested and refuted (default off). A stop does not and cannot
  correct position error built while moving. That needs an absolute reference (UWB, camera, known landmarks).
* Not uniformly better. Erken ZUPT stays better on the two hand-carried Demo1 recordings (peak 3.8 / 2.9 m vs
  4.1 / 4.1 m) and on synthetic turns (Z08, Z14, Z15). The lateral NHC release costs accuracy in turns. Adaptive
  Robot is better than Board in turns and on the holdout recording; Board is the only one that follows the SDD slide.
* Unsolved: a long quiet constant-velocity cruise (Z16) and a vibrating rest (Z20) remain IMU-only ambiguities for
  every variant. Horizontal accelerometer bias stays weakly observable.

## 2. Data, audit and split

`python -m fusion.imu_research audit` -> [results/dataset_audit.md](results/dataset_audit.md). All 13 sessions:
MPU6500, DLPF 3, ~100 Hz, dt p99 <= 14.4 ms. The +-4 g sessions are cp, sdd, sd and Imucodex; the rest are +-2 g.
Clipping: Demo1_002825 gyro 11 samples (250 dps), Demo1_001718 accel 10, sondeneme1 accel 18 (dropout 0.66 %). The
12-10 sessions moved during startup (gyro std 3.5-5 dps). Calibrated startup |f| is 9.83-9.92 m/s^2.

Split, fixed before tuning: dev = Demo1_001718, cp_031033; validation = Demo1_002825, sdd_033822; holdout =
sd_033313, Imucodex_030318; regression = the rest. Contamination, reported honestly:
* the benchmark runs every variant on every session, so sd_033313 values were printed in the first development
  table. No later decision used sd or Imucodex;
* Demo1_002825 (validation) was used to diagnose the Demo1 failure of the first adaptive version (section 6). It is
  therefore no longer an independent validation recording;
* SDD 033822 was used in the earlier sessions that defined problem A, so it is a development case for the lateral NHC.

No RMSE is reported for recordings without a reference. The recorded metrics are: peak radius, position change over
raw-IMU rest windows (rest drift), rest speed, the Demo1_001718 user-reported stop RMSE (targets from
`fusion/uwb_ins/demo1_motion.py`), the SDD slide window median and Y peak, and the CP final rest position.

## 3. Methods: the two experimental profiles

Both profiles are `AdaptiveNavigator` (`raptor/IMU/algorithms/hybrid_ins/adaptive.py`), a subclass of the S3/S6
`HybridNavigator`. They share one core and differ only by an `AdaptiveConfig` preset (`PROFILES['board']`,
`PROFILES['robot']`). Inputs, outputs, the 15-state error covariance, the S0 calibration, the S1 startup, the S2
stationary detector and every Kalman update (Joseph form, chi-square gate, injection, reset) are the existing ones.
With every adaptive component switched off (`A_core_off`), the navigator reproduces S3 `nhc_zupt_zaru` to 1e-9
(`EquivalenceTests`). Every component is causal: it uses only the current sample and fixed-length windows.

| component | board | robot | what it does |
|---|---|---|---|
| lateral NHC mode | combined | combined | release on force or NIS evidence, re-engage at rest or after a quiet dwell |
| lateral NHC protects tilt and accel bias | yes | no | Schmidt consider rows for the lateral row only |
| force / 1 s sum thresholds | 0.08 m/s^2 / 0.05 m/s | 0.15 m/s^2 / 0.08 m/s | plus noise, lever-arm slack and turn guard |
| turn guard | 15 deg/s, 1 s | same | inside it only strong evidence (0.35 m/s^2) releases the NHC |
| leak baseline | tau 4 s | same | slow mean of the lateral residual while engaged |
| restore on release | yes | yes | re-inject the lateral velocity removed during the detection delay |
| ISS release / cruise guard | yes / yes | yes / yes | rest-anchored free strapdown decides ZUPT releases |
| ISS invalidation on jolt / saturation | 3 m/s^2 / any | same | the ISS error model no longer holds |
| Erken ZUPT fallback when the ISS cannot decide | yes | yes | inherited S3_stop_recovery release + stop gravity update |
| vertical NHC | fixed | fixed | unchanged (independent switch `vertical_mode`) |
| rest yaw consider | yes | yes | ZUPT/ZARU never correct heading |
| position hold, soft ZUPT | off | off | implemented, tested, refuted (section 6) |

### 3.1 Adaptive lateral NHC (problem A)

With body velocity `v_B = C^T v_N` the INS integrates `d(v_B,y)/dt = a_B,y - (w x v_B)_y`, with the
gravity-compensated body acceleration `a_B = f - b_a - C^T g_N`. While the lateral NHC holds, this rate is zero. The
residual `e_lat = a_B,y - (w_z v_B,x - w_x v_B,z)` is the lateral force the constraint cannot explain. The turn's
centripetal term `w_z v_x` is removed. Its epoch mean (0.1 s) and its 1 s sum are the slide evidence. The 1 s sum is
the lateral velocity the INS would have built without the constraint.

* Unknown IMU-to-axle lever arm: `w x l` is a real lateral velocity at the IMU. Admitted as slack
  `l_max(|dw_z/dt| + w_z^2)` in the force test and as noise `(l_max w_z)^2` in the NHC covariance (`l_max` 0.15 m).
* Turn guard: on real data, gyro cross-axis coupling and bias revealed by rotation leak gravity sideways during
  turns. Inside |w_z| > 15 deg/s (and 1 s after) only strong evidence (0.35 m/s^2) releases the constraint.
* Leak baseline: while engaged and without evidence, a slow mean (tau 4 s) of `e_lat` is tracked and subtracted. A
  persistent sideways force while the constraint holds is leakage (tilt, bias), not a slide. It restarts at rest.
* NIS evidence (mode `nis` / `combined`): mean lateral NIS of the last three epochs above 6 (board) / 9 (robot).
* State machine: ENGAGED -> RELEASED on evidence. RELEASED -> ENGAGED at a detector rest, or after a quiet
  dwell (board 1.0 s, robot 0.5 s) with |v_B,y| below 0.03 / 0.05 m/s and a minimum off time. A constant-velocity
  sideways slide therefore keeps the constraint released.
* Restore on release: the lateral body velocity removed by the last second of accepted lateral NHC updates is put back
  with a Kalman update on `v_B,y` (sigma 0.01 m/s + 25 % of the restored value). Tilt and bias are consider states.
* Board protection: while the lateral NHC is engaged, it may correct velocity, position and heading. It does not
  correct tilt or accelerometer bias, which are Schmidt consider states for that row. On a hand-moved board the
  lateral constraint is the least trusted model. Letting it rotate tilt or teach bias turns a model error into a
  persistent gravity leak. Tilt and bias are corrected by ZUPT/ZARU at rest and by the vertical NHC.
* Switching: the constraint is never switched by deleting covariance. Releasing only stops future updates; P keeps
  growing under the process noise. Re-engaging applies normal gated updates. Joseph form keeps P symmetric PSD with
  any gain, including the Schmidt gain (zeroed rows).

### 3.2 Rest-anchored free strapdown and ZUPT recovery (problem B)

At every confident rest (detector rest, GLRT confidence > 0.5, |v_h| < 0.04 m/s, full 1 s window), a gyro-only
strapdown (ISS) is anchored. Its reference is the measured rest specific force over 1 s, so tilt and bias errors
cancel at the anchor. It integrates the force difference from the anchor without any pseudo-measurement. At a later
detector rest, its horizontal speed is an independent IMU-only estimate of the true speed.

Bias revealed by rotation: a horizontal accelerometer bias cancels at the anchor only while the heading is unchanged.
After a rotation by psi it appears as `b (R(psi) - I)`. True acceleration is zero both at rest and in a constant-velocity
cruise. Therefore the mean ISS acceleration over the current quiet stretch is the ISS's own error in both cases. Its
velocity effect is `eps * S / psi`, with `S = int psi dt` (time since the mid-rotation for one turn). Without rotation,
a gyro-bias tilt ramp `eps * T/2` is assumed. The correction carries a model-error margin of 30 %.
Without this term, the cruise guard blocked the true CP post-turn stop (peak radius 16 m in the first version).

Decision at a due ZUPT (detector rest):
* ISS valid and corrected ISS speed > max(guard, 2 x threshold): plausible constant-velocity cruise. Hold the ZUPT
  (`cruise_hold`). This is false-ZUPT protection the S3 speed guard does not have once its 10 s fallback expires.
* filter speed > 0.2 m/s guard but ISS speed < threshold after 0.3 s of detector rest: the filter's velocity came
  from its own corrections. Release the guard (`released_iss`) and apply a normal gated ZUPT with the existing
  divergence recovery. Threshold = max(0.08 m/s, 3 sigma_ISS + 0.3 x correction). sigma_ISS combines anchor and
  window mean noise, a gyro-bias tilt ramp and 0.01 m/s.
* otherwise the S3 guard and its 10 s fallback apply unchanged.
* ISS invalid (expired, gap, jolt, saturation) and the inherited Erken ZUPT heuristics (disturbance / turn-stop
  release of `S3_stop_recovery`) are active: release the guard (`released_s3`). The one-time stop gravity update of
  Erken ZUPT is also inherited. This fallback was added after the first development benchmark: without it the two
  Demo1 recordings (hand-carried, +-2 g, jolts up to 11 m/s^2 off gravity and accelerometer clipping) reached a peak
  radius of 37 m, against 2.9 m for Erken ZUPT, because the ISS released nothing and the S3 guard held for 10 s.
The ISS is valid for 15 s after its anchor. A gap, an invalid or saturated sample, or a specific-force norm more than
3 m/s^2 away from gravity invalidates it. It does not use the recording end, the route, UWB or any timing specific to
a recording.

### 3.3 Rest observability (problems C, D)

* ZUPT and ZARU never correct heading: vertical rotation is a consider state at rest, because heading is not
  observable from zero velocity.
* Position hold (implemented, OFF by default): after 1 s of converged rest (three accepted ZUPTs with |v| < 0.02 m/s), ZUPT may no longer move
  position. A resting platform cannot move. Once velocity has converged, the remaining small residuals come from
  unmodelled bias. The position error built during motion is NOT corrected by stopping (problem D). This only
  prevents the stop from adding a new one. Refuted: on synthetic static scenes it froze the startup transient and
  raised the 60 s static error from 0.004 m to 0.026 m (Z01, seeds 0-1). Off in both profiles.
* Soft ZUPT (implemented, OFF by default): R_zupt is divided by the multi-window stationary confidence (bounded to
  x25). Refuted: final error on repeated short moves (Z29) 0.024 m with it, 0.010 m without. Off in both profiles.
* Multi-window GLRT (SHOE form, Skog et al. 2010) over 0.25 s and 1 s gives the stationary confidence. The confidence
  is reported (GUI, outputs.jsonl) and gates ISS anchoring. ZUPT itself still requires the validated S2 detector.

## 4. Mathematical ESKF audit (problem C)

Re-derived by hand against `raptor/IMU/algorithms/zupt_zaru_ins/eskf.py` and the hybrid navigator:
* error state `[dp, dv, dtheta, dbg, dba]`, global left attitude error, `C_true = (I + [dtheta x]) C_est`;
* `F`: `dv_dot = -[f_N x] dtheta - C dba`, `dtheta_dot = -C dbg`; exact `Phi` and `Qd` (F^4 = 0);
* NHC Jacobian `H = [0 | C^T | C^T [v x] | [l x] | 0]` for `v_B = C^T v_N`; stop gravity Jacobian; injection and
  covariance reset `G`; Joseph update.
All signs are consistent. An ideal-sensor synthetic run (no noise, no bias) reproduces the truth to the millimetre,
which checks the generator and the mechanisation conventions end to end. No ESKF defect was found. The drifts come from
the models: a wrong lateral constraint, a speed guard that cannot tell filter speed from true speed, and weak bias
observability. They do not come from the filter algebra. With every adaptive component off, the adaptive navigator
reproduces S3 to 1e-9 (`EquivalenceTests`). A Schmidt consider update (zeroed gain rows) stays symmetric PSD through
the Joseph form; `psd_violations` is 0 in every benchmark run.

## 5. Literature checked

* RINS-W (Brossard, Barrau, Bonnabel, IROS 2019, github mbrossar/RINS-W) and AI-IMU dead reckoning (IEEE T-IV 2020,
  github mbrossar/ai-imu-dr) were already reviewed in `raptor/IMU/RESEARCH.md` and implemented as S4/S5. They need a
  trained network and car-like data. Not repeated here.
* Zero-velocity detection: Skog, Nilsson, Handel, Rantakokko, "Zero-Velocity Detection - An Algorithm Evaluation",
  IEEE TBME 57(11), 2010, doi 10.1109/TBME.2010.2060723 (SHOE / GLRT detector), and the IPIN 2010 SHOE paper. The
  multi-window GLRT here follows the SHOE statistic.
* Adaptive NHC by innovation (NIS) monitoring and Schmidt consider states are standard Kalman-filter techniques. No
  specific paper is claimed for the exact combination used here.

## 6. Experiments, including failures

| experiment | result | decision |
|---|---|---|
| adaptive v1 cruise hold (raw ISS speed) | blocked the true CP post-turn stop: CP peak radius 16.2 m (board) / 18.7 m (robot); SDD Y max 39 m | rotation-compensated ISS (`eps S/psi`, 30 % model margin, hold only above 2 x threshold) |
| synthetic noise 0.11 deg/s, 0.02 m/s^2 | 1.5 m errors on a 0.6 m move | replaced by measured per-axis rest noise |
| lateral NHC without turn guard | Z07 (90 deg turn) took the turn for a slide | turn guard and leak baseline |
| first full dev benchmark | Demo1_001718 peak 8.7 m, Demo1_002825 37 m, against Erken ZUPT 3.8 / 2.9 m | diagnosed: hand-carried +-2 g recordings with jolts up to 11 m/s^2 off gravity and clipping; the ISS could not be trusted and the S3 guard held for 10 s. Added ISS invalidation (jolt > 3 m/s^2, saturation) and the Erken ZUPT fallback. Threshold sweep (dev + regression, before position hold / soft ZUPT were turned off): 2, 3 and 5 m/s^2 give identical results (Demo1_001718 peak 3.98 m, rest drift 1.53 m, stop RMSE 0.53 m; CP 0.66 m; sondeneme1 peak 9.07 m). Without invalidation (50 m/s^2) Demo1_001718 rest drift rises to 5.61 m but sondeneme1 improves to 3.51 m: a trade-off, not a free gain. 3 m/s^2 kept |
| rest position hold | static 60 s error 0.026 m vs 0.004 m without (Z01) | off |
| soft ZUPT | repeated short moves final 0.024 m vs 0.010 m (Z29) | off |
| recovery bias consider | synthetic max/final/bias error 0.276/0.031/0.067 vs 0.276/0.044/0.057; CP < 5 cm change | neutral, off |
| `S3ez+protect_nhc_tilt` (existing flag) | SDD Y peak 13.8 m, CP peak 7.5 m | harmful on these recordings |
| `S3ez+limit_accel_bias` (existing flag) | Demo1_002825 peak 4.2 m vs 2.9 m, sondeneme1 13.0 m vs 8.1 m | harmful |
| `S3ez+limit_nhc_xy`, `S3ez+limit_stop_xy` | within a few cm of Erken ZUPT except limit_stop_xy Demo1_001718 rest drift 2.16 m vs 0.35 m | no gain |
| lateral NHC fully off (`A_lat_off`) | solves SDD (Y -0.92) but synthetic P95 max error 16.9 m and Z12 square 58.7 m | not usable alone |
| lateral NHC by NIS only (`A_lat_nis`) | identical to S3 on SDD (Y +5.5): the NIS stays small because the filter absorbs the slide into tilt/bias | force evidence needed |


## 7. Results

### 7.1 Recorded sessions (IMU-only replay, final configuration)

`python -m fusion.imu_research benchmark --seeds eval` -> [results/benchmark_eval.md](results/benchmark_eval.md),
[results/benchmark_real.json](results/benchmark_real.json). Peak radius = largest distance from the start; rest drift
sum = position change summed over raw-IMU rest windows (should be ~0); all in metres. No continuous truth.

| session (role) | metric | S3 | Erken ZUPT | lateral NHC off | ISS only | Adaptive Board | Adaptive Robot |
|---|---|---|---|---|---|---|---|
| Demo1 001718 (dev) | peak radius | 28.48 | **3.76** | 29.92 | 28.48 | 4.11 | 4.04 |
| | rest drift sum | 25.33 | **0.90** | 23.73 | 25.33 | 1.88 | 1.77 |
| | user stop RMSE | 18.43 | **0.53** | 17.96 | 18.43 | 0.55 | 0.55 |
| Demo1 002825 (val*) | peak radius | 47.51 | **2.93** | 96.99 | 47.51 | 4.13 | 4.61 |
| | rest drift sum | 66.22 | **0.59** | 85.11 | 66.22 | 0.66 | 0.65 |
| CP 031033 (dev) | peak radius | 11.07 | 0.80 | 16.64 | 0.70 | **0.63** | 0.76 |
| | rest drift sum | 10.28 | **0.08** | 14.51 | 0.12 | 0.17 | 0.14 |
| SDD 033822 (val*) | slide window median Y (reported -Y) | +4.80 | +4.77 | -0.92 | +4.80 | **-0.97** | -0.03 |
| | Y peak | 6.98 | 6.96 | 0.20 | 6.98 | **0.03** | 0.99 |
| | rest drift sum | 4.50 | 4.50 | 0.24 | 4.50 | **0.20** | 0.24 |
| sd 033313 (holdout*) | peak radius | 16.84 | 2.19 | 21.12 | 1.65 | 1.28 | **0.66** |
| | rest drift sum | 15.55 | 2.04 | 9.01 | 1.05 | 1.13 | **0.17** |
| sondeneme1 (regression) | peak radius | 97.48 | 8.11 | 84.87 | 97.48 | **6.89** | 9.80 |
| | rest drift sum | 52.73 | 9.77 | 54.37 | 52.73 | **6.59** | 10.48 |

\* see section 2 for contamination. "ISS only" = `A_zupt_iss` (ISS guard release and cruise hold, nothing else).
The other 7 sessions (Imucodex holdout, Raw_test1 x2, sondeneme, the three 12-10 sessions) produce no estimate in any
variant: the 35 s startup never completes (too short, or moved during startup). No result is claimed for them.

### 7.2 Synthetic (eval seeds 100-109, 32 scenarios, 320 runs per variant)

Full statistics (mean / median / P95 / worst of 20 metrics): [results/benchmark_stats.md](results/benchmark_stats.md).
Per-scenario tables: [results/benchmark_eval.md](results/benchmark_eval.md). No run failed, produced non-finite values
or violated covariance PSD (all 9 variants x 320 runs).

| metric (mean / median / P95 / worst) | S3 | Erken ZUPT | Adaptive Board | Adaptive Robot |
|---|---|---|---|---|
| max position error (m) | 1.86 / 0.087 / 7.35 / 68.8 | 1.05 / 0.084 / 4.92 / 39.8 | 0.93 / 0.121 / 4.85 / 17.8 | 0.84 / 0.106 / 4.82 / 18.1 |
| cross-track RMSE (m) | 0.59 / 0.011 / 2.20 / 51.0 | 0.28 / 0.011 / 1.00 / 28.5 | 0.19 / 0.013 / 0.77 / 7.58 | 0.17 / 0.012 / 0.81 / 6.29 |
| heading RMSE (deg) | 5.53 / 0.41 / 59.2 / 94.2 | 5.23 / 0.23 / 59.2 / 94.2 | 5.09 / 0.20 / 59.2 / 94.2 | 5.10 / 0.22 / 59.2 / 94.2 |
| stop latency (s) | 1.14 / 0.71 / 1.33 / 11.65 | 0.80 / 0.71 / 1.68 / 2.95 | 0.73 / 0.71 / 1.18 / 2.95 | 0.71 / 0.71 / 1.04 / 2.95 |
| false ZUPT time (s) | 0.48 / 0 / 4.55 / 10.25 | 0.48 / 0 / 4.55 / 10.25 | 0.50 / 0 / 4.65 / 10.25 | 0.49 / 0 / 4.65 / 10.25 |

Median max error per scenario (m), selected (all scenarios in benchmark_eval.md):

| scenario | S3 | Erken ZUPT | Adaptive Board | Adaptive Robot |
|---|---|---|---|---|
| Z05 slide right 1 m | 0.074 | 0.074 | **0.030** | 0.036 |
| Z06 slide left 1 m | 0.077 | 0.077 | **0.028** | 0.034 |
| Z19 slow stop | 0.389 | 0.389 | **0.083** | **0.083** |
| Z28 turn then long stop | 21.07 | 2.49 | **0.43** | 0.46 |
| Z23 accel bias step | 0.103 | 0.074 | 0.078 | 0.074 |
| Z07 turn 90 | **0.081** | **0.081** | 0.168 | 0.101 |
| Z08 turn 180 | **0.060** | **0.060** | 0.402 | 0.204 |
| Z14 circle r 0.5 m | **0.108** | 0.107 | 0.447 | 0.172 |
| Z15 figure eight | 0.144 | **0.141** | 0.530 | 0.224 |
| Z30 combined | 2.83 | 2.85 | 4.42 | **2.19** |
| Z16 quiet cruise 0.3 m/s | **4.71** | **4.71** | 4.86 | 4.86 |
| Z20 vibrating rest | 7.10 | 7.07 | 8.07 | 7.07 |

Z30 final error: board 0.07 m, robot 0.06 m, S3 0.36 m. The board's larger Z30 maximum is a transient during the
turns. The heading RMSE P95 and worst (59 / 94 deg) are the same for every variant. They come from Z26 (a 0.2 s sample gap during a 90 deg turn: the rotation is lost) and Z27 (a 180 deg turn in 0.9 s that saturates the 250 deg/s gyro). No filter can recover missing rotation without a heading reference.

### 7.3 Optimization and overfitting

`python -m fusion.imu_research optimize --profile board --trials 20` (seed 20261215, dev seeds 0-1, 14 scenarios plus
the two dev recordings; eval seeds, validation and holdout never used) ->
[results/optimization_board.md](results/optimization_board.md). Profile default objective -0.022; best trial -0.054.
The acceptance rule (better by > 0.05 and no scenario family worse by > 20 %) was not met, so the **profile defaults
were kept**. Every trial had its worst family in Z30 (+1.1 to +1.3 log ratio vs S3). The thresholds are not the
limiting factor; the structure of the lateral release during turns is. Parameters were set by hand on dev data
before the search. The eval-seed medians are close to the dev-seed medians (e.g. board max error median 0.121 m
eval vs 0.160 m on dev seeds before the final changes), so there is no sign of synthetic seed overfitting. The
recording-level evidence is small: two dev recordings and one uncontaminated holdout with output (sd_033313).

## 8. Real-time behaviour

* Causal: every component uses the current sample and fixed windows (0.25 s, 1 s), O(1) running sums, no look-ahead,
  no end-of-recording information. `test_prefix_causality` checks that the output for a prefix equals the output of
  the full run up to that time.
* Replay equals live: the replay calls the same `UwbInsEngine` that `fusion.uwb_ins live` uses; the profile is only
  a different navigator object.
* CPU per IMU sample, whole engine, Windows PC (not the Pi): synthetic mean 255 us (board), 241 us (robot), 246 us
  (S3), 260 us (Erken ZUPT); recorded sessions 390-430 us for the adaptive profiles against 335-390 us for S3. This is
  about +10-15 % over S3. **No Pi timing was measured.** On the Pi, check the "IMU processing" latency in the page.

## 9. UWB fusion regression

* Default configuration, previous code (pre-task working tree) against new code, `fusion.uwb_ins replay` of
  Demo1_001718, Demo1_002825, Raw_test1, sondeneme1 and CP, in fused, UWB-only and IMU-only modes: all 15 outputs are
  identical (max difference 0), except the new `motion.adaptive: null` field.
* Fused mode with Adaptive Board runs without failure (Demo1_001718, sondeneme1). Distance between the fused tag
  position and the raw UWB fixes: Demo1 median 0.018 / P95 0.079 m (default 0.018 / 0.101 m); sondeneme1 0.026 /
  0.350 m (default 0.027 / 0.583 m). This is consistency, not accuracy.
* `fusion/tests`: 207 of 208 pass (final run). The failure `test_replay_runs_and_reports` (11 grid drops) predates this work and is
  recorded in LOG. UWB outage, missing/faulty anchor and latency cases are covered by those tests. `raptor/IMU/tests`:
  388 pass, 4 skipped. New tests `fusion/tests/test_imu_research.py`: 13 pass. They cover: unchanged defaults,
  override validation, S3 equivalence, no UWB in IMU-only (UWB handler mocked to raise), no truth in synthetic
  inputs, prefix causality, ISS and GLRT components, slide, turn-then-stop, jolt before stop, static/straight
  non-regression and numerical health.
* The UWB algorithm, anchors and calibration were not changed.

## 10. Not solved

* Quiet constant-velocity cruise (Z16): every variant applies ZUPT after about 4.6-4.8 s and loses the cruise. The
  ISS holds ZUPT only while its uncertainty (gyro-bias tilt ramp) stays below the cruise speed. IMU-only cannot tell
  a smooth cruise from rest; wheel odometry or UWB is needed.
* Very slow cruise (Z17, 0.05 m/s): the S2 detector reports rest (10.2 s false ZUPT, all variants).
* Vibrating rest (Z20): about 7 m error for every variant.
* Turns with the board profile: the lateral release costs 0.1-0.4 m in synthetic turns.
* Demo1 hand-carried recordings: Erken ZUPT stays better.
* Horizontal accelerometer bias is weakly observable (synthetic final bias error median about 0.06 m/s^2). In CP every
  variant moves |b_a,xy| from about 0.01 to 0.07 m/s^2 at the turn.
* Problem D: no IMU-only method can remove position error built during motion. An absolute reference is needed.
* The holdout evidence is a single recording (sd_033313). The second holdout (Imucodex) produces no output.

## 11. Reproduce (from `MehmetAliAkinci/`)

```powershell
python -m fusion.imu_research audit
python -m fusion.imu_research benchmark --seeds eval        # ~25 min, 6 workers
python -m fusion.imu_research.stats
python -m fusion.imu_research optimize --profile board --trials 20
python -m fusion.imu_research figures
python -m fusion.imu_research compare <session>
python -m unittest fusion.tests.test_imu_research
```

Synthetic scenarios are reproducible from (scenario key, seed): `fusion/imu_research/synthetic.py`. The development
benchmark before the final changes is kept as [results/benchmark_dev0_dev.md](results/benchmark_dev0_dev.md).

## 12. Figures

`results/figures/`: `sdd_r1_20261215_033822.png`, `cp_r1_20261215_031033.png`, `sd_r1_20261215_033313.png`
(recordings) and `synthetic_Z05.png`, `synthetic_Z28.png`, `synthetic_Z30.png` (with truth). Each has XY, X(t), Y(t),
speed, heading, accelerometer bias, gyro bias, ZUPT decisions, lateral NHC confidence and stationary confidence for
S3, Erken ZUPT, Adaptive Board and Adaptive Robot.
