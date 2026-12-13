# MPU6500 calibration report

Sensor: one MPU6500 (fingerprint in each recording's metadata) on forge-pi, I2C bus 1, address 0x68, 100 Hz
nominal, +-2 g, +-250 deg/s, DLPF_CFG 3. Recordings: 2026-12-12 12:42 to 2026-12-13 00:06 local time
(six-position sets from 12:42, rotations from 20:15, IMUSTATICV1 at 21:45), die temperature 25.5-29.6 degC.
Analysis: `analysis/calibration_study/` (2026-12-13); generated report
[`results/calibration_study/report.md`](results/calibration_study/report.md) with JSON/CSV outputs and figures.
How to use the calibration: [`calibration/README.md`](calibration/README.md).

Every number below is **measured** on these recordings unless marked otherwise. Physical sensor-calibration
experiments are concluded with these data (project decision; section 6). Later experiments will address
localization performance.

## 1. Summary

| Parameter | Value | Status |
|---|---|---|
| Accelerometer bias (x, y, z) | 0.416504, 0.080752, 0.277667 m/s^2 | **validated** (independent data), default |
| Accelerometer scale (x, y, z) | 1.00174802, 1.00182631, 1.02279698 | **validated**, default |
| Gyroscope bias | estimated per session from a 30 s stationary window | **validated** method, default |
| Gyroscope scale | unity | default |
| Gyroscope scale candidate (x, y, z) | 0.991975172, 1.004854949, 1.003110198 | **experimental**, profile C only |
| Accelerometer cross-axis / misalignment | none | **not validated**, not modelled |
| Gyroscope cross-axis / full intrinsic matrix | none | **not validated**, not modelled |
| Temperature compensation | none | disabled (worse than re-measuring the bias) |
| Mounting sensor -> body | identity | **assumed**; to verify on the robot |
| Noise model (N, B, K bounds) | `configs/noise/mpu6500_noise_model.yaml` | measured on one 5 h static run; filter values provisional |

## 2. Experiments and why they were performed

| Group | Recordings | Duration | Purpose | Role |
|---|---|---|---|---|
| Six-position set 1, 2 | CALS01*, CALS02* (+-x, +-y, +-z up) | 120 s each | accelerometer bias and scale | fit |
| Six-position set 3 | CALS03* | 120 s each | independent check of the fit | validation |
| Inclined poses | CALTILT01R2, CALTILT02, CALTILT03, CALTILT04 (nominal 45 deg about x / y) | 120 s each | check away from the fit axes | validation |
| Inclined pose | CALTILT01 | 120 s | wrong initial placement (operator), repeated as CALTILT01R2 | **excluded** |
| Static | IMUSTATICV1 | 10 min | startup bias, residual bias, stationary drift, accel norm | validation |
| X rotations | GXCALP01, GXCALP02 (+360), GXCALN01 (-360) | 120 s each | gyro x scale | fit |
| | GXCALN02 (-360) | | one saturated accel sample, 18 deg transverse motion | diagnostic |
| | GXVALP90 (+90), GXVALN90 (-90) | | independent check | validation |
| Y rotations | GYCALP01, GYCALP02, GYCALN01, GYCALN02 (+-360) | | gyro y scale | fit |
| | GYVALP90, GYVALN90 | | independent check | validation |
| Z rotations | GZCALP01-03 (+360), GZCALN01, GZCALN02, GZCALN03R2 (-360) | | gyro z scale | fit |
| | GZ360P01 (+360) | | pilot, excessive transverse motion | diagnostic |
| | GZVALP90R2, GZVALN90, GZVALP180, GZVALN180 | | independent check | validation |
| | GZCALN03, GZVALP90 | | wrong execution, superseded by the R2 repeats; only on the Pi | **excluded** |

The roles are fixed in `configs/calibration/experiments.yaml`. A tag has exactly one role. The study code checks
the role before every use (`DatasetLeakageError`), so validation or excluded data cannot enter a fit. Failed and
excluded recordings are kept and listed, never deleted. The complete inventory (experiment id, role, reason,
sample count, effective rate, gaps, checksum status, CSV SHA-256, mounting note) is generated as
[`results/calibration_study/dataset_inventory.csv`](results/calibration_study/dataset_inventory.csv). All 47
registered recordings on the PC passed checksum verification. Two other recordings in `datasets/raw/static/`
(ALLAN, SMOKE) are not part of this study.

The rotations were made by hand: the Pi, its cables and the sensor on a simple support, turned against marks. The
setup caused axis misalignment, transverse motion, short reverse rotations, inclination changes, one accelerometer
saturation (GXCALN02) and uncertainty in the executed reference angle.

## 3. Methods and results

### 3.1 Accelerometer (validated)

Model `a_cal = (a_raw - b) / s` per axis. Raw counts are converted with 9.80665 / 16384 m/s^2 per count. Fit:
for each axis, `u` and `d` are the pose means with that axis up / down, pooled over SET01 and SET02. Then
`b = (u + d) / 2` and `s = (u - d) / (2 g)`. The fit reproduces the configured coefficients; see section 5.

| Validation data | Metric | Raw | Calibrated |
|---|---|---|---|
| SET03 (6 poses) | RMS over poses of \|mean vector\| - g | 0.323392 | **0.014529** m/s^2 |
| TILT (4 poses) | same | 0.360055 | **0.027571** m/s^2 |
| IMUSTATICV1 (57,056 samples after the startup window) | RMS over samples of \|a\| - g | 0.447845 | **0.018206** m/s^2 (-95.9 %) |
| IMUSTATICV1 | mean \|a\| | 10.254104 | 9.806568 m/s^2 (g = 9.80665) |

The per-sample RMS over SET03 / TILT is 0.0227 / 0.0309 m/s^2 (includes sensor noise of about 0.01 m/s^2 per
axis). Fit consistency: SET01 alone and SET02 alone give biases 0.016 / 0.006 / 0.025 m/s^2 apart and scales
0.0020 / 0.0006 / 0.0032 apart (x / y / z), which is the repeatability limit of hand placement.

**What this validates: the norm.** The six poses of SET03 were 1.3-3.1 deg off the nominal vertical. The inclined
poses measured 45.1-53.4 deg instead of 45 deg. Without a reference for the direction of gravity in the sensor
frame, vector errors (up to 0.54 m/s^2 on SET03) mix placement with calibration, so they are reported only as
upper bounds. Norm accuracy is not vector accuracy, mounting accuracy, dynamic accuracy or attitude accuracy.

### 3.2 Gyroscope startup bias (validated method)

Mean of each axis over the first 30 s (3000 samples by sensor time), accepted only if the stationarity checks
pass (`calibration/README.md`). On IMUSTATICV1 the startup estimate was +1.123247, +0.102651 and -1.144226 deg/s
(window std 0.052 / 0.043 / 0.049 deg/s). The mean residual rate over the remaining 570.55 s was -0.00539,
-0.00031 and +0.00597 deg/s. The estimate is causal: it uses only the startup window, and the evaluation uses only
later samples.

Stationary integration after bias removal (IMUSTATICV1, nominal dt, angles in deg). **Stationary data only;
this does not validate dynamic heading or position.**

| Elapsed after startup | 60 s | 120 s | 300 s | 570 s |
|---|---|---|---|---|
| raw z (no bias removal) | -68.13 | -136.53 | -341.57 | -648.81 |
| bias-corrected z | +0.523 | +0.773 | +1.697 | +3.404 |
| bias-corrected, about measured vertical | +0.538 | +0.807 | +1.876 | +3.806 |
| 3-D attitude error (quaternion) | 0.558 | 0.935 | 2.302 | 4.587 |

At the end of the recording (570.55 s): raw z -649.432443 deg (RMSE 375.099084), bias-corrected z +3.405966 deg
(RMSE 1.825670) and projected +3.807966 deg (RMSE 2.045938); bias-corrected x -3.074 deg and y -0.179 deg. The
board was pitched 8.3 deg (roll 1.7 deg), so rotation about the vertical is not rotation about z.

### 3.3 Gyroscope scale (experimental)

Per recording, the stationary windows before and after the turn are found automatically. Motion is detected
where the 0.2 s average of |w - b0| exceeds 2 deg/s. It is extended until the average falls to 0.3 deg/s, with
a 1 s guard. The angle is the trapezoidal integral between the windows with dt = 10 ms, minus a bias interpolated
linearly between the two window means. That bias uses samples after the turn, so it is an **offline** method.
Per-recording scale = measured angle / reference angle. The axis scale is the direction-balanced mean
`((mean of + turns) + (mean of - turns)) / 2` over the fit recordings only.

| Axis | Scale (reproduced) | Historical (profile C) | + turns | - turns | Window sensitivity (54 definitions) |
|---|---|---|---|---|---|
| x | 0.991779 | 0.991975 | 0.992747 | 0.990810 | 0.988400 .. 0.992469 |
| y | 1.004915 | 1.004855 | 1.005061 | 1.004770 | 1.004778 .. 1.006869 |
| z | 1.003058 | 1.003110 | 1.004044 | 1.002072 | 1.000520 .. 1.003062 |

Variants (same fit recordings): about the measured vertical 0.992465 / 1.005859 / 1.007445; causal
(pre-window) bias 0.991775 / 1.004958 / 1.003559; effective-rate dt 0.990819 / 1.003993 / 1.002139;
single-threshold windows 0.991780 / 1.004860 / 1.003062; with the diagnostic recordings added (never used)
0.993151 (x) and 1.002099 (z).

Independent validation: RMSE of the angle error over the validation recordings, deg. Bias only vs. bias plus the
historical scale:

| Axis | Recordings | Historical report | This analysis | Causal bias | About measured vertical | Single-threshold windows |
|---|---|---|---|---|---|---|
| x | GXVALP90, GXVALN90 | 1.177 -> 0.777 | 1.183 -> 0.780 | 1.188 -> 0.781 | 1.128 -> 0.767 | 1.180 -> 0.775 |
| y | GYVALP90, GYVALN90 | 0.927 -> 1.043 | 0.950 -> 1.074 | 0.938 -> 1.066 | 0.934 -> 1.030 | 0.939 -> 1.061 |
| z | GZVALP90R2, GZVALN90, GZVALP180, GZVALN180 | 1.929 -> 2.154 | 1.951 -> 2.187 | 2.133 -> 2.385 | 1.670 -> 1.879 | 1.932 -> 2.168 |

Mechanical quality. The criteria were fixed in `configs/calibration/analysis.yaml` and not tuned. They are: no
saturation; window std <= 0.15 deg/s; bias change <= 0.05 deg/s; axis misalignment <= 2 deg; inclination change
<= 1 deg; transverse angle <= 3 deg; reverse rotation <= 2 deg; temperature change <= 1 degC. **No X, Y or Z
calibration or validation recording passes all of them.** Typical failures: transverse motion of 4-9 deg (18 deg
on GXCALN02), reverse rotation of 3-18 deg on most fit recordings, Y axis misalignment of 2.8-3.7 deg, Z misalignment of 5.5-5.7 deg
(GZVALP180: 9.2 deg), and bias changes on GZVALP180 and GZVALN180. A failed criterion is reported. It does not
change a recording's role, because the roles were fixed before the analysis.

## 4. Why the default gyroscope scale is unity

1. **Independent validation is mixed.** The candidate scale reduces the X error but increases the Y and Z errors.
   This holds in every variant (causal bias, projected rate, both window definitions, reproduced or historical
   scale).
2. **The estimated deviations are the size of the experimental artefacts.** The deviations are -0.8 %, +0.5 % and
   +0.3 %. The artefacts are of the same order: the window definition moves the scale by 0.21-0.41 %; + and -
   turns differ by 0.03-0.20 %; projected and main-axis angles differ by 0.07-0.44 %; the time base changes it by
   0.09 %.
3. **Scale and misalignment cannot be separated.** A rotation about the true vertical seen by a z axis tilted
   5.5 deg reads cos(5.5 deg) = 0.9954, a 0.46 % effect. That is larger than the z scale itself. Without a
   precisely aligned rotation reference, the intrinsic scale, cross-axis sensitivity and mounting misalignment
   are confounded.
4. The datasheet sensitivity tolerance is +-3 %. Every estimate is within it, so the data give no evidence for a
   correction that generalizes.

So the validated profile B keeps unity scale. Profile C keeps the historical candidate unchanged, so it can be
compared on future motion data. It is opt-in only. No coefficient is promoted automatically.

## 5. Reproduction of the historical results

`python -m analysis.calibration_study all` recomputes everything from the raw counts. It writes
`results/calibration_study/reproduction.json` (historical value, recomputed value, difference, status).

| Result | Status | Largest difference |
|---|---|---|
| Accelerometer bias and scale | reproduced; bias z 0.277666414 vs 0.277667 (rounding of the printed value) | 5.9e-7 m/s^2, 3.1e-8 |
| SET03, TILT, IMUSTATICV1 norm RMSE, mean norms | reproduced to the printed digits | 6e-9 m/s^2 |
| Startup bias, residual means (IMUSTATICV1) | reproduced to the printed digits | < 5e-9 deg/s |
| Static drift final angles and RMSE (raw z, z, projected) | reproduced to the printed digits | 4.1e-7 deg |
| Gyroscope scales | **differ slightly**: -1.96e-4 (x), +6.0e-5 (y), -5.2e-5 (z) | see below |
| Gyroscope validation RMSE | **differ slightly**: up to 0.006 (x), 0.031 (y), 0.033 (z) deg | see below |

The historical gyroscope analysis did not keep its scripts, so its exact window definitions cannot be
recovered. The method was re-implemented from its description. The single-threshold window definition is closer
to the historical numbers: validation RMSE within 0.003 (x), 0.018 (y) and 0.014 (z) deg. The historical x and y
scales lie inside the window-sensitivity range of the 54 definitions. The historical z scale (1.003110) lies
4.8e-5 above its maximum (1.003062). The differences are smaller than the window sensitivity in every case, and
the conclusions do not change (section 4). The historical coefficients in profile C were **not** overwritten.

Window definition change (2026-12-13). The first re-implementation used a single 2 deg/s threshold. A synthetic
test with a smooth (raised-cosine) turn showed that this assigns the slow start and end of the turn to the
stationary windows: 0.05 deg lost on a 180 deg turn, and up to 3.8 deg on a 360 deg turn across the
single-threshold grid definitions (5 deg/s threshold). The hysteresis release
at 0.3 deg/s fixes this. It moves the real-data results slightly *away* from the historical values. Both
definitions stay in the sensitivity grid, and the single-threshold results are reported as a variant.

## 6. Why no further manual calibration experiments are needed now

- The accelerometer calibration is validated on independent data to 0.015-0.03 m/s^2 in the norm. Repeating the
  six-position procedure with the same placement method would mainly repeat the 1-3 deg placement tilt.
- The gyroscope bias, the dominant error (about 1.1 deg/s, or 650 deg in 10 min), is removed in every session
  by the startup estimate. That method is validated (residual below 0.006 deg/s over 570 s on IMUSTATICV1).
- The remaining gyro scale question (<= 0.8 %) is limited by the manual setup, not by the amount of data. New
  hand-made rotations with the same setup would reproduce the same misalignment and transverse motion. A
  meaningful scale or full-matrix calibration would need a rate table or a precisely aligned fixture.
- For localization the effect is observable in motion. A 0.5 % scale error is 1.8 deg of heading per full turn.
  The planned motion experiments with independent ground truth (RESEARCH.md, stage 7) will show whether it
  matters, and filters can estimate it online if needed.

## 7. Noise model

From the 5 h static recording ALLAN_MPU6500_5H_20261212_025715 ([report](results/ALLAN_MPU6500_5H_20261212_025715/characterization/report.md)),
stored with provenance and SI units in `configs/noise/mpu6500_noise_model.yaml`:

| Quantity | x | y | z | Unit |
|---|---|---|---|---|
| Gyro white noise N (= ARW) | 1.0805e-4 (0.372) | 9.0105e-5 (0.310) | 1.0512e-4 (0.361) | rad/s/sqrt(Hz) (deg/sqrt(h)) |
| Gyro bias instability B | 6.16e-5 (12.7) | 4.46e-5 (9.2) | 6.34e-5 (13.1, low confidence) | rad/s (deg/h) |
| Gyro bias random walk K | < 5.5e-6 | < 2.7e-6 | < 2.2e-6 | rad/s^2/sqrt(Hz), upper bounds |
| Accel white noise N (= VRW) | 1.138e-3 (0.068) | 1.115e-3 (0.067) | 1.862e-3 (0.112) | m/s^2/sqrt(Hz) (m/s/sqrt(h)) |
| Accel bias instability B | 1.22e-3 (124) | 1.11e-3 (113) | 1.21e-3 (123) | m/s^2 (ug) |
| Accel bias random walk K | < 8.7e-5 | < 7.5e-5 | < 8.3e-5 | m/s^3/sqrt(Hz), upper bounds |

N is a two-sided density (the one-sided density is sqrt(2) N). The discrete per-sample sigma at 100 Hz is N x 10.
B is a floor of the Allan curve, not a process noise, and is never used as the bias random walk. K was not
identifiable in 5 h and is only bounded. These values come from one sensor, one static run and one power-on.
Filter values derived from them are provisional starting points.

## 8. Known limitations

- **The full intrinsic gyroscope calibration matrix (scale and cross-axis) is not validated.** Only per-axis scale
  candidates exist, and they are experimental. Cross-axis sensitivity and mounting misalignment cannot be
  separated with the current references.
- **Accelerometer cross-axis (non-orthogonality) calibration is not validated.** The model is diagonal. The pose
  placement tilt of 1-3 deg prevents identifying off-diagonal terms. None are invented.
- **The physical mounting alignment needs verification after the final robot installation.** The identity
  mounting is an assumption (`configs/mounting/assumed_identity.yaml`, status `assumed`). The lever arm is
  unknown.
- **Dynamic accuracy has not been validated.** Accelerometer and startup-bias results are static. Vibration,
  accelerations during motion, the gyro g-sensitivity and scale effects in motion are untested. There is no
  dynamic dataset with ground truth yet.
- **IMU-only localization has fundamental observability limits.** Yaw is not observable from gravity. An
  uncorrected attitude error tilts gravity into the horizontal acceleration. Without external aiding or
  motion constraints, position error grows without bound: roughly with t^2 from an accelerometer bias and t^3
  from a gyro bias. Even the validated residual rate of about 0.006 deg/s gave 3.4 deg in 570 s at standstill.
- The startup stationarity checks are heuristics. A slow constant rotation below the bias tolerance cannot be
  detected.
- The bias changes with warm-up and between sessions. In-run bias drift remains after the startup estimate.
  Temperature compensation is not implemented.
- The sensor clock runs about 0.09 % fast relative to the nominal 100 Hz. Historical results use the nominal
  time base. The effective-rate variants are reported separately.
- All results are for one sensor unit on one board. Another sensor needs its own calibration.

## 9. Reproduce

```powershell
python -m pip install -r MehmetAliAkinci\raptor\IMU\requirements-analysis.txt     # numpy, pandas, matplotlib, PyYAML
.\MehmetAliAkinci\raptor\IMU\scripts\download.ps1                                  # raw recordings from the Pi (not in Git)
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 study                         # about 6 s
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 regression                    # compares with the historical values
```

Inputs are verified against `checksums.sha256` before use. `results/calibration_study/analysis_manifest.json`
records the experiment ids, input checksums, configuration and profile SHA-256s, the Git commit, the code digest,
the package versions and the timestamp convention.
