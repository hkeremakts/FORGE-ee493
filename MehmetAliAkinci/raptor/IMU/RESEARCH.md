# RAPTOR IMU research roadmap

Goal: find out how far RAPTOR can localize with its IMU alone, and how an IMU-only estimator can support the
UWB / wheel / visual fusion later. The work follows two published approaches and then combines them:

- **RINS-W** (M. Brossard, A. Barrau, S. Bonnabel, "RINS-W: Robust Inertial Navigation System on Wheels",
  IROS 2019; code https://github.com/mbrossar/RINS-W): an invariant EKF whose pseudo-measurements (zero
  velocity, zero lateral/vertical velocity for a wheeled vehicle) are switched on by a causal convolutional network that
  detects the motion profile from IMU data.
- **AI-IMU dead reckoning** (M. Brossard, A. Barrau, S. Bonnabel, "AI-IMU Dead-Reckoning", IEEE T-IV 2020;
  code https://github.com/mbrossar/ai-imu-dr): an invariant EKF whose pseudo-measurement noise covariances are
  adapted online by a convolutional network.

Both start from a correct strapdown INS and from well-characterized IMU noise. That is why the first steps
are data, not algorithms.

Status legend: **done** (implemented and tested on hardware data), **ready** (tooling exists, data not yet
taken), **not started**.

| # | Step | Status | Output |
|---|---|---|---|
| 1 | Long static characterization | **done** (one 5 h run; repeats open) | `ALLAN_MPU6500_5H_20261212_025715`, `analysis/characterize.py` |
| 2 | Allan deviation analysis | **done** for that run | N and B per axis; K not identifiable, bounded; `configs/noise/` |
| 3 | Accelerometer six-position calibration | **done** (validated) | diagonal bias + scale; [CALIBRATION.md](CALIBRATION.md) |
| 4 | Gyroscope calibration | **done** (bias method validated; scale experimental) | startup bias; scale candidate in profile C only |
| - | Shared calibration module | **done** (offline replay; not yet run in a live stream) | `calibration/`, profiles A/B/C, tests |
| S1 | Quaternion strapdown INS baseline | **done** (offline; live runner implemented, not hardware-validated) | `algorithms/baseline_ins/`, `results/baseline_ins/` |
| S2 | Stationary detection, ZUPT, ZARU | **done** (offline + synthetic; live runner implemented, not hardware-validated; no moving-robot validation) | `algorithms/zupt_zaru_ins/`, `results/zupt_zaru_ins/` |
| S3 | Non-holonomic constraints (differential drive) | **done** (offline + synthetic; simulated live; not validated on a moving robot; Pi not measured) | `algorithms/nhc_ins/`, `results/nhc_ins/` |
| S4 | RINS-W implementation or adaptation | partially implemented (S4.1 integrated; S4.2 synthetic pilot detector failed acceptance, heuristic default) | `algorithms/rins_w/` |
| S5 | AI-IMU dead-reckoning implementation or adaptation | **done offline** (upstream IEKF reused, causal network, synthetic training and held-out evaluation, static / hand-rotation replay, simulated live; not validated on a moving robot; Pi not measured; not reproduced on KITTI) | `algorithms/ai_imu/`, `results/ai_imu/`, `models/ai_imu/` |
| S6 | Hybrid physics- and learning-based localization | experimental (synthetic; consistency criterion failed, S3 stays recommended) | `algorithms/hybrid_ins/` |
| S7 | Comparative motion experiments with independent ground truth | not started | dynamic datasets, common evaluation |
| - | Optional dual IMU | not started | second sensor, redundancy study |

## 1. Long static characterization (one run done)

**Result of the first run** (2026-12-12, 5 h, 1,801,647 samples, none lost;
[report](results/ALLAN_MPU6500_5H_20261212_025715/characterization/report.md)). Static data of one sensor, one pose, one power-on:

| Quantity | x | y | z | Unit |
|---|---|---|---|---|
| Gyro bias, steady mean | +0.989 | -0.050 | -1.099 | deg/s |
| Gyro bias change in the first 16 min | -0.041 | -0.067 | +0.005 | deg/s |
| Gyro trend after 53 min | +0.0165 | +0.0026 | -0.0025 | deg/s per h |
| Angle random walk N | 0.371 | 0.310 | 0.361 | deg/sqrt(h) |
| Gyro bias instability B | 12.7 | 9.2 | 13.1 (low confidence) | deg/h |
| Velocity random walk N | 0.068 | 0.067 | 0.112 | m/s/sqrt(h) |
| Accelerometer bias instability B | 124 | 113 | 123 | ug |

What it changes for the next steps:
- Warm up for 20 min before calibrations and runs (die temperature settles after 16 min, time constant 6 min).
- Initialize the gyro bias at standstill directly before each run. A stored bias differed by up to 0.17 deg/s between sessions.
- No temperature compensation of the gyro: on held-out data it was worse than re-measuring the bias.
- Filter process noise: candidates with units and conventions in `noise_model.yaml`. The bias random walk K is an upper bound, not a
  measurement. Values for a moving robot will be larger.
- The accelerometer offset/scale error (0.49 m/s^2 in |f|) and the unknown gyro scale factor (datasheet +-3 %) are now the largest
  unknowns: steps 3 and 4 come next, in one session. (Done on 2026-12-12; see steps 3-4 below.)

Still open in this step: a cold-start run with a known power-on time, repeated power-ons (turn-on repeatability), a quieter table (a 49.4 Hz
vibration was present 23 % of the time).


Sensor fixed, untouched, at constant ambient temperature, for 5 h at 100 Hz (`./scripts/record.sh --hours 5`).
Raw counts and SI values with no processing; the format supports every analysis below (datasets/README.md).
Repeat: at least one cold-start run (sensor unpowered for an hour before, `--start-condition cold`) for the
warm-up transient and one warm run. Record ambient temperature and mounting. A 5 h run gives Allan deviation
up to about tau = 30 min with useful confidence (about 9 independent clusters at tau = T/10); bias
instability of MEMS gyros typically shows at tau = 10-1000 s, rate random walk beyond that, so longer runs
(10-24 h) may follow if the 5 h curve has not turned up.

## 2. Allan deviation (done for the first run)

Implemented in `analysis/characterization/` as described below; run it on any recording with
`python -m analysis.characterize <id>`. The plan was:

Overlapping Allan deviation per axis (IEEE Std 952 / IEEE Std 1293 for accelerometers) from the raw counts,
with tau0 = 1 / effective rate, segments split at gaps (summary.timing.gaps) rather than bridged. Outputs:
angle random walk (gyro, slope -1/2 at tau = 1 s), velocity random walk (accel), bias instability (flat
minimum / 0.664), rate random walk (slope +1/2 at tau = 3 s); confidence intervals from the number of
clusters. Also: power spectral density and noise density (compare with the datasheet), temperature-bias
correlation, 6x6 noise covariance and axis correlation (`analysis/basic_statistics.py` gives a first look),
warm-up transient from the cold-start runs. These parameters are the process-noise inputs of every filter
below; they will be stored in `results/<experiment_id>/` and summarized in a sensor model file.

## 3. Accelerometer six-position calibration (done, validated)

Three six-position sets (each axis up and down, 120 s per pose), four inclined poses and a 10 min static recording.
Diagonal model `a_cal = (a_raw - b) / s`, fitted on SET01 + SET02 only: b = (0.416504, 0.080752, 0.277667) m/s^2,
s = (1.00174802, 1.00182631, 1.02279698). On independent data the norm error falls from 0.323 to 0.0145 m/s^2
(SET03), from 0.360 to 0.0276 m/s^2 (inclined poses) and from 0.448 to 0.0182 m/s^2 (IMUSTATICV1, per sample).
Validated quantity: the norm. Non-orthogonality was not identified (pose placement tilt of 1-3 deg), and no
cross-axis terms are used. Details: [CALIBRATION.md](CALIBRATION.md), section 3.1.

## 4. Gyroscope calibration (done: bias method validated, scale experimental)

- **Bias**: estimated in every session from a 30 s stationary startup window with stationarity checks; never
  stored. On IMUSTATICV1 the residual mean rate over the following 570 s was below 0.006 deg/s per axis. Drift
  of the bias-corrected z angle: 3.41 deg after 570 s (stationary).
- **Scale**: per-axis candidates (0.991975, 1.004855, 1.003110) from manual 360 deg rotations. On independent
  rotations they reduce the x error (1.18 -> 0.78 deg RMSE) but increase the y (0.95 -> 1.07) and z
  (1.95 -> 2.19) errors. No recording passes all mechanical quality criteria. Default: unity scale. The
  candidate is available only in the experimental profile C.
- **Temperature**: no compensation (worse than re-measuring the bias on held-out data, step 1).
- Not validated: the full intrinsic matrix (scale + cross-axis), g-sensitivity, dynamic behaviour. Physical
  calibration experiments are concluded with these data; see [CALIBRATION.md](CALIBRATION.md), sections 4 and 6.

## Localization architecture

```text
MPU6500
  -> raw acquisition (acquisition/, scripts/record.sh)            done, unchanged
  -> data integrity checks (checksums, summary, gaps)             done
  -> calibration module (calibration/, profile B by default)      done (offline replay; live use with S1)
  -> sensor-to-body transformation (configs/mounting/)            done; mounting itself only assumed
  -> standardized calibrated IMU stream (CalibratedImuSample)     done
       +-- classical strapdown INS                                S1 done (offline; live not hardware-validated)
       +-- INS + ZUPT + ZARU                                      S2 done (offline; live not hardware-validated)
       +-- INS + NHC                                              S3
       +-- RINS-W                                                 S4 partial (synthetic pilot; heuristic detector default)
       +-- AI-IMU dead reckoning                                  S5 done (offline + synthetic; not hardware-validated)
       +-- hybrid localization                                    S6
  -> common evaluation infrastructure                             S7
```

Rules for every stage:
- **Input.** The input is the `CalibratedImuSample` stream from `calibration/` (profile B unless a comparison
  needs another one). Algorithms do not copy calibration constants and keep no calibration state of their own.
  Each result stores `ImuCalibrator.metadata()`. UWB-IMU and visual-inertial fusion use the same module.
- **Integration and initialization.** `dt_s` comes from the sensor time base (nominal 10 ms, longer after a gap).
  Use only samples with `ready = True`. Initialization uses the startup window: roll and pitch from gravity,
  the gyro bias from `ImuCalibrator`, and yaw set by convention (unobservable from the IMU).
- **Process noise.** Noise parameters come from `calibration.NoiseModel`. Bias instability is not a process
  noise, and the provisional values must be revisited on motion data.
- **Data separation.** Training, tuning and evaluation data are separate sessions, and the split is fixed in a
  registry like `configs/calibration/experiments.yaml` before any result is computed. Results that use future
  samples (smoothing, offline bias) are labelled offline and are never reported as real-time performance.
- No method is reported without a reproduction or a test. No pretrained network is assumed to fit RAPTOR
  without verification.

## Stage 1. Quaternion strapdown INS baseline (done offline, 2026-12-13)

Goal: the reference that every other method must beat, and a measurement of how fast IMU-only error grows on
RAPTOR. Location `algorithms/baseline_ins/`.

**Status.** Items 1-6 are implemented: see [algorithms/baseline_ins/README.md](algorithms/baseline_ins/README.md)
and the generated [evaluation report](results/baseline_ins/report.md).
- Synthetic suite (simulation): 20/20 scenarios pass, second-order convergence confirmed.
- IMUSTATICV1, profile B (measured, offline replay):
  - 20.8 km horizontal and 273 m vertical drift after 570.55 s at rest, all of it from gravity leaking through the
    attitude change;
  - 3D orientation change 4.587688 deg, recomputed and equal to the independent integration to 2e-12 deg;
  - the propagated covariance is conservative (actual error 0.06-0.46 sigma).
- Rotation recordings: 14 of 23 navigated (the other 9 move during the startup window and are rejected).
- The live runner on the Pi is implemented but not hardware-validated, and the Pi processing time is not
  measured.

The plan as written before the implementation follows; the implementation decisions (gap limit 50 ms, gyro
saturation invalidates, profile A leveling window, leveling correlation in P0) are recorded in LOG.md.

1. Mechanization in the local-level nav frame (z up, `g = 9.80665 m/s^2` unless a local value is measured). The
   attitude quaternion `q_nav_body` is propagated with the exact rotation-vector update
   `q <- q x exp(w dt / 2)` (trapezoidal or two-sample coning correction). Velocity and position use trapezoidal
   integration of `R(q) f + g_nav`. Earth rotation (0.0042 deg/s, the order of the residual bias after the startup
   estimate) is neglected in the first version, and that is documented.
2. Initialization from the startup window. Attitude from `frames.level_rotation` (roll, pitch; yaw = 0),
   velocity 0, position 0. The startup result is stored with the run.
3. Error-state covariance propagation (15 states: attitude, velocity, position, gyro bias, accel bias). Use the
   discrete noise from `NoiseModel` (`gyro_sample_sigma`, `random_walk_step_sigma` with the K upper bounds as
   provisional values), so that later stages can add measurement updates.
4. Gap handling: `dt_s` larger than one period is integrated as one step up to a configurable limit (for
   example 50 ms). Beyond it the run is flagged, never silently bridged.
5. Tests: synthetic zero-rate / zero-acceleration input must give zero drift; constant rate about one axis must
   give the exact angle; a coning-motion benchmark; static replay of IMUSTATICV1 (attitude error must match the
   quaternion error of the calibration study, 4.59 deg after 570 s; position error growth reported); gap and
   duplicate handling.
6. Outputs: trajectory CSV, metadata (calibration, noise model, configuration, Git commit), metrics against a
   reference when one exists (S7).

## Stage 2. Stationary detection, ZUPT and ZARU (done offline, 2026-12-13)

**Status.** Implemented in `algorithms/zupt_zaru_ins/`
([README](algorithms/zupt_zaru_ins/README.md), [evaluation report](results/zupt_zaru_ins/report.md)):

- a causal stationary detector: gyro / accelerometer / combined tests with hysteresis, thresholds from the
  development partition only;
- ZUPT and ZARU as Joseph-form Kalman updates on the S1 15-state error covariance, with gating, injection and
  reset, and divergence recovery;
- modes baseline / zupt / zaru / combined. The baseline mode reproduces S1 bit for bit.

Results:

- **IMUSTATICV1** (measured, offline, regression dataset): 0.007 m horizontal drift after 570.55 s in combined
  mode, against 20.8 km for S1; yaw +0.016 deg, against +3.42 deg.
- **Synthetic stop-and-go scenarios** (simulation): the drift is removed when the detector finds the stops.
- **Documented failures:**
  - constant velocity, creep and slow rotation are classified as rest (inherent to an IMU-only detector);
  - an accelerometer bias or vibration beyond the quiet-table statistics hides the stops;
  - in the Monte Carlo, 7 of 25 runs lose most stops because the drawn vertical accelerometer bias reaches the
    0.042 m/s^2 norm threshold.
- **Not done:** live operation on the Pi and moving-robot accuracy. Both need hardware and ground truth (S7).

Next iteration candidates:

- a startup-referenced accelerometer norm test;
- a slowly updated `accel_change` reference;
- thresholds re-derived on robot development data (vibration);
- NHC in S3, which also resolves part of the constant-velocity ambiguity for a ground robot.

The plan as written before the implementation: a stationary detector (accelerometer variance and gyro magnitude
test, or a generalized likelihood-ratio test such as SHOE). Thresholds come from the noise model and are tuned on
labelled sessions that are not used for evaluation. Zero-velocity updates (ZUPT) and zero-angular-rate updates
(ZARU, which also observe the gyro bias) go into the error-state filter of S1. The startup estimator is a special
case and stays unchanged. Measure false detections, and the drift reduction against S1 on the same data.

## Stage 3. Non-holonomic constraints for differential drive (done, offline)

Status 2026-12-13 (S3.1 + S3.2): `algorithms/nhc_ins/` implements the Kalman NHC update on the S2 ESKF (analytical Jacobian, optional lever arm, chi-square gate, scheduling, causal validity checks), a ZUPT speed guard against the constant-velocity ambiguity, optional adaptive NHC covariance, and optional S2 detector refinements. Tuned on synthetic development seeds only; evaluated on synthetic evaluation seeds (8 scenarios incl. slip, bumps, mounting error), 25 Monte Carlo runs on the S2 seeds, IMUSTATICV1 and the 23 rotation recordings; simulated live verified. Results: `results/nhc_ins/report.md`; documentation `algorithms/nhc_ins/README.md`. NOT validated on a moving robot (no motion ground truth); mounting and lever arm are unverified assumptions; Pi timing not measured. The plan below is unchanged.

Pseudo-measurements: body lateral and vertical velocity are about 0, with a noise that covers wheel slip and
turning. They need the **verified** sensor-to-body rotation and the lever arm, so the mounting must be measured on
the robot first (status `measured`/`validated` in `configs/mounting/`). Evaluate the sensitivity to mounting
errors and to slip during turns. Wheel odometry, when available, enters as a separate measurement, not by
averaging outputs.

## Stage 4. RINS-W (partially implemented)

A faithful implementation or adaptation of Brossard et al. (IROS 2019). First reproduce the published results
on the authors' data with their code (license and dependency check), and only then adapt: an invariant EKF with
the wheeled-vehicle pseudo-measurements, switched by a motion-profile detector. The detector must be trained on
labelled RAPTOR data. No pretrained weights are assumed to transfer. Differences from the paper are documented.

S4.1 (2026-12-13, LOG `maa-2026-12-13-rins-w-s4-1`): the upstream code (commit 35fa92c, MIT) is vendored in
`algorithms/rins_w/upstream/` with a minimal marked patch, and wrapped for causal per-sample use on the calibrated
MPU6500 stream, with an optional lever arm (`algorithms/rins_w/README.md`, `PROVENANCE.md`). License and
dependencies are checked. Findings: the only released weights (KAIST IMUNet) take magnetometer inputs and are
refused; the released code does not train the covariance network (constant pseudo-measurement std 1, 2, 3 m/s).
The published KAIST results were NOT reproduced (the KAIST Urban data is not available here). Until a RAPTOR
detector is trained (S4.2, `algorithms/rins_w/HANDOFF.md`), the pipeline runs with the S2 detector as a labelled
heuristic fallback, which is not a RINS-W result.

S4.2 (2026-12-13, LOG `maa-2026-12-13-rins-w-s4-2`, SYNTHETIC ONLY, `results/rins_w/report.md`): a pilot IMUNet
(6 inputs) was trained with the upstream loss and normalisation on 64 synthetic trajectories (existing motion
generator, measured MPU6500 noise, profile B), split by whole trajectories (64 / 16 / 16), early-stopped, 256 s CPU.
It did not meet the acceptance rule fixed in advance: held-out F1 0.13 vs 0.34 for the heuristic at the upstream
threshold 0.98 (precision 0.94, recall 0.07), and RINS-W with it was worse on 8 of 16 named scenarios. The heuristic
stays the default. On identical raw inputs, median horizontal RMSE over 16 named scenarios: S1 20.5 m, S2 1.37 m,
S3 0.32 m, S4 heuristic 1.45 m, S4 learned 5.4 m, S4 with truth stops 0.23 m. So in simulation the RINS-W filter
is as good as S3 only with perfect stops; the detector is the open problem, and constant-velocity motion is
indistinguishable from rest for any IMU-only detector. Also: numerically safe `SO3.from_2vectors`, `N_init` 200
confirmed, pseudo std 1, 1, 1 m/s chosen on validation data (marginal). A synthetic pilot is not physical evidence;
robot data are required before any claim about RINS-W on RAPTOR.

## Stage 5. AI-IMU dead reckoning (done offline, 2026-12-14)

A faithful implementation or adaptation of Brossard et al. (IEEE T-IV 2020): an invariant EKF whose
pseudo-measurement covariances are adapted by a CNN. Reproduce it on KITTI as published, then retrain on RAPTOR
sessions with ground truth (S7), with the training, validation and test split by session. RAPTOR's speed,
vibration and turning differ from a car's, so a published network is not used without retraining and
verification.

Status: `algorithms/ai_imu/` ([README](algorithms/ai_imu/README.md), [report](results/ai_imu/report.md)). The
unmodified upstream source (`third_party/ai-imu-dr`, MIT, pinned commit) provides the IEKF, the Lie-group helpers,
the networks and the training loss; RAPTOR adds the S1 front end (calibration, mounting, leveling, timestamps, gaps),
the MPU6500 noise model as Q / P0, a causal variant of the covariance network (upstream looks 80 ms ahead), model
bundles with checksums, a numpy-only run time and a bounded pilot training on 40 synthetic trajectories (split by
whole trajectory; 12 test trajectories never used). Held-out horizontal ATE (20 trajectories, median): S5 learned
0.63 m, S5 fixed 1.36 m, S3 NHC-only 0.45 m, S3 NHC+ZUPT+ZARU 0.15 m, S1 4.63 m. The learned covariance beats the
fixed one (12 of 20, geometric mean x0.57; slip, slow motion, constant velocity) but not S3. Without ZUPT S5 drifts
while stationary (10 min static: 3.1-3.4 km). Not done: KITTI reproduction (upstream pretrained weights unavailable:
the Dropbox link returns an error page; the KITTI pickle data link still works, 23 MB), retraining on RAPTOR
sessions with ground truth (S7), Pi measurement.

## Stage 6. Hybrid physics- and learning-based localization (implemented 2026-12-14, experimental)

Investigate learned motion-state detection (stationary, straight, turning, slipping) that switches the physically
justified constraints of S2-S3. Add adaptive measurement covariances for those constraints, in one filter, with
ablations against S1-S5 on the same data. **Never average two IMU-derived position estimates.** They share the
same IMU errors and are strongly correlated, so averaging does not reduce the error and would understate the
uncertainty. Combination happens at the measurement or constraint level inside one estimator, or with explicit
cross-covariance.

### Unified S1-S5 evidence and S6 proposal (2026-12-14; not implemented)

`analysis/comparative_evaluation/` ([report](results/comparative_evaluation/report.md),
[review](results/comparative_evaluation/review.md)) runs all eight variants on identical raw samples, calibration
(profile B), mounting, lever arm, nominal initial state and epochs: 12 fresh synthetic seeds (2027011900-2027011911,
disjoint from all training and tuning seeds), the previously used S3 and S2 development scenarios reported
separately, and four real recordings (static, one hand rotation per axis; no motion truth). Simulation, fresh median
horizontal ATE: S1 4.66 m, S2 4.05 m, S3 NHC-only 0.71 m, S3 combined 1.13 m, S4 heuristic 1.55 m, S4 learned
5.05 m, S5 fixed 1.01 m, S5 learned 0.90 m. Paired against S3 NHC-only: S5 learned wins 3 of 12 (geometric mean
x1.99), S4 heuristic 4 of 12 (x2.44); S5 learned vs fixed 5 of 12 (x1.07); S3 combined vs NHC-only 6 of 12 (x0.86).
S4 heuristic produced 12897 false ZUPT updates on the fresh set; PC latency S4 2.9-7.0 ms per sample vs 0.25-0.36 ms
for S1-S3 and S5. No learned variant is robustly better than S3.

Proposal (from the review): keep the S3 error-state INS and S1 front end as the core; gate NHC, ZUPT and ZARU
separately; treat learned stationarity and learned NHC variance as advisory opt-in modules with deterministic
fallback and physical bounds; resolve stop / constant-velocity / slip ambiguity with independent wheel and UWB
observations at the fusion boundary, not with IMU-only classifiers; predeclare false-ZUPT and consistency acceptance
limits and test on robot sessions with external truth and on the Pi.

### S6 implementation and evaluation (2026-12-14; branch `mehmetali/imu-s6-hybrid`)

`algorithms/hybrid_ins/` ([report](results/hybrid_ins/report.md)) implements the proposal as IMU-only gating on the
unchanged S3 core: ZUPT behind a stop-consistency guard (refuses a ZUPT when the filter's own speed is significant
against its velocity variance), ZARU on its own gyro-only detector, NHC deferred only to an accepted ZUPT; S5 learned
NHC covariance as bounded inflation and S4 learned stationarity as a ZUPT veto, both opt-in with deterministic
fallbacks; a `FusionState` / `apply_measurement()` boundary for UWB and VIO measurements on the same error state. The
guard uses only the filter's own state, so it does not make stationarity observable. Acceptance criteria were fixed
before any S6 run; one development pass chose the guard release (30 s) among four predeclared variants; 24 fresh
seeds (2027031900-2027031923) were run once. Simulation, median horizontal ATE: S6 0.255 m, S3 NHC-only 0.501 m, S3
combined 0.682 m (paired geometric-mean ratio S6/S3 0.35 and 0.42); heading RMSE 0.011 vs 0.117 / 0.037 deg; false
ZUPT updates 277 vs 1274 (S3 combined). 9 of 10 criteria pass; covariance consistency fails (5 of 24 trajectories with
position NEES/dof > 10, S3 NHC-only 0), all from false ZUPTs in slow motion or with mounting error. Decision: S3 stays
the recommended estimator; the UWB fusion core is S3 NHC-only behind the S6 interface
(`configs/ins/hybrid_ins_s3_nhc.yaml`); S6 deterministic is the opt-in candidate to re-test with independent UWB
velocity / stop evidence. Learned ablations were not run (weights / torch unavailable in that environment).

## Stage 7. Comparative motion experiments with independent ground truth (not started)

Dynamic sessions on RAPTOR (straight lines, turns, stops, varying speed), with the IMU in its final mounting and
an independent reference: UWB, arena markers or an external camera, with the accuracy of the reference itself
stated. The time synchronization between the IMU host time and the reference must be documented. Training,
tuning and test sessions are separated before evaluation. One common evaluation module reports absolute and
relative trajectory error, final drift per distance, heading error, consistency (NEES) where covariances exist,
and run time on the Pi. Every method uses the same calibration profile (B), and profile C is evaluated as a
variant. These experiments also answer whether the gyro scale matters in motion (CALIBRATION.md, section 6).

## Optional dual IMU (not started)

A second sensor (for example the LIS2DW12 already in `imu_odometry/`, or a second MPU at 0x69) for redundancy,
fault detection and noise studies. It needs its own characterization and calibration (steps 1-4) and its own
profile. Its fusion follows the S6 rule: no naive averaging of correlated estimates.

## What exists and what does not

Exists: raw acquisition, integrity checks, static characterization, the calibration module (profiles,
startup bias, frames, timestamps, noise model, offline replay), the reproducible calibration study and the tests.
Since 2026-12-13: the S1 strapdown INS (`algorithms/baseline_ins/`) and the S2 ZUPT/ZARU error-state INS
(`algorithms/zupt_zaru_ins/`), and the S3 NHC-aided INS (`algorithms/nhc_ins/`, offline and simulated only). Since S4.1: the RINS-W integration (`algorithms/rins_w/`, upstream filter and detector network, no trained
RAPTOR detector yet). Since 2026-12-14: the S5 AI-IMU adaptation (`algorithms/ai_imu/`, offline, synthetic training
only). S4 and S5 are independent of each other; S3 stays the preferred IMU-only estimator. Since 2026-12-14: the S6 hybrid IMU-only INS (`algorithms/hybrid_ins/`, experimental, synthetic evaluation only;
branch `mehmetali/imu-s6-hybrid`). Not yet: UWB or VIO fusion code. An experimental, opt-in strapdown estimator exists in
`fusion/estimators.py` (LOG maa-2026-12-11-imu-drift-second-pass). It is not validated against ground truth and is
not reused as a result.
