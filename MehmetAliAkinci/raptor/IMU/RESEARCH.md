# RAPTOR IMU research roadmap

Goal: find out how far RAPTOR can localize with its IMU alone, and how an IMU-only estimator can support the
UWB / wheel / visual fusion later. The work follows two published approaches and then combines them:

- **RINS-W** (M. Brossard, A. Barrau, S. Bonnabel, "RINS-W: Robust Inertial Navigation System on Wheels",
  IROS 2019; code https://github.com/mbrossar/RINS-W): an invariant EKF whose pseudo-measurements (zero
  velocity, zero lateral/vertical velocity for a wheeled vehicle) are switched on by a recurrent network that
  detects the motion profile from IMU data.
- **AI-IMU dead reckoning** (M. Brossard, A. Barrau, S. Bonnabel, "AI-IMU Dead-Reckoning", IEEE T-IV 2020;
  code https://github.com/mbrossar/ai-imu-dr): an invariant EKF whose pseudo-measurement noise covariances are
  adapted online by a convolutional network.

Both start from a correct strapdown INS and from well-characterized IMU noise. That is why the first steps
are data, not algorithms.

Status legend: **done** (implemented and tested on hardware), **ready** (tooling exists, data not yet
taken), **not started**.

| # | Step | Status | Output |
|---|---|---|---|
| 1 | Long static characterization | **done** (one 5 h run; repeats open) | `ALLAN_MPU6500_5H_20261212_025715`, `analysis/characterize.py` |
| 2 | Allan deviation analysis | **done** for that run | N and B per axis; K not identifiable, bounded |
| 3 | Accelerometer six-position calibration | not started | bias, scale, misalignment |
| 4 | Gyroscope calibration | not started | bias (and temperature dependence), scale from turntable or known rotations |
| 5 | Dynamic dataset | not started | IMU + reference trajectory (UWB / arena markers / wheel) |
| 6 | Baseline INS | not started | strapdown mechanization, ZUPT, error growth |
| 7 | RINS-W reproduction | not started | invariant EKF + motion-profile detector on RAPTOR data |
| 8 | AI-IMU reproduction | not started | invariant EKF + learned covariance adapter |
| 9 | Comparative evaluation | not started | common metrics on common data |
| 10 | Hybrid | not started | combined detector + adaptive covariance |
| 11 | Optional dual IMU | not started | second sensor, redundancy / averaging study |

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
  unknowns: steps 3 and 4 come next, in one session.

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

## 3. Accelerometer six-position calibration (not started)

Six orientations (each axis up and down) on a level reference, 1-2 min each, recorded as `calibration`
kind. Estimate bias, scale factor and non-orthogonality by least squares on |a| = g. The board on forge-pi
reads |a| = 1.051 g at rest: a large uncalibrated error to remove. The guided six-face procedure in
`imu_odometry/calibrate_faces.py` (LOG maa-2026-12-11-calibration-lis-preparation; no six-face data recorded
yet) is the starting point; it will be ported to this raw format so that calibration data share the same
metadata and validation.

## 4. Gyroscope calibration (not started)

Bias from static data (temperature dependent: fit against the die temperature of steps 1-2); scale factor
and misalignment from known rotations (turntable, or multiple full turns against a fixed mark). The roughly
+-1 deg/s zero-rate offsets seen in the pre-tests are within the MPU6500 datasheet tolerance and must be
removed before any integration.

## 5. Dynamic dataset (not started)

RAPTOR driving in the arena with the IMU mounted on the body (lever arm and axes recorded), reference
position from UWB (and markers / wheel odometry where available), time synchronization documented. Needs:
a defined body frame, a common time base between IMU and reference (the IMU has no hardware timestamp; the
host read time and clock anchors of this recorder are the starting point), and recordings in `dynamic/`.
Sequences: straight lines, turns, stops (zero-velocity periods), slopes if any.

## 6. Baseline INS (not started)

Strapdown mechanization (attitude, velocity, position) with the calibration of steps 3-4, plus zero-velocity
updates at stops. Quantifies how fast IMU-only error grows on RAPTOR and is the reference all other methods
must beat. An experimental, opt-in strapdown estimator exists in `fusion/estimators.py` (LOG
maa-2026-12-11-imu-drift-second-pass); it is not validated against ground truth and is not reused as a result.

## 7. RINS-W (not started)

Reproduce the published pipeline on its own dataset first (check the code runs and the numbers match), then
apply to RAPTOR: invariant EKF with the wheeled-vehicle pseudo-measurements; train or adapt the motion
profile detector on RAPTOR dynamic data. License and dependency check of the reference code before use.

## 8. AI-IMU (not started)

Same approach: reproduce on KITTI as published, then adapt the covariance network to RAPTOR data. The
published method assumes a car; RAPTOR's speed, vibration and turning differ, so retraining is expected.

## 9. Comparative evaluation (not started)

Same sequences, same calibration, same initialization for baseline INS, RINS-W and AI-IMU. Metrics: absolute
and relative trajectory error, final drift per distance travelled, heading error, consistency (NEES) where
covariances exist, run time on the Pi.

## 10. Hybrid (not started)

Combine the motion-profile detector (RINS-W) with adaptive measurement covariance (AI-IMU), and evaluate
under step 9. Then the IMU-only estimator becomes one input of the multi-sensor fusion.

## 11. Optional dual IMU (not started)

A second sensor (for example the LIS2DW12 already in `imu_odometry/`, or a second MPU at 0x69) for
redundancy, fault detection and noise averaging. Requires its own characterization (steps 1-4).

## What is deliberately not here yet

No filter, network, calibration or fusion code exists in this folder. `algorithms/*` and `calibration/` hold
only README placeholders. Nothing in this roadmap past step 2 has results.
