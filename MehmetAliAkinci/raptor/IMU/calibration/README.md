# IMU calibration module - guide

The shared calibration stage between raw acquisition and every RAPTOR IMU algorithm (strapdown INS, ZUPT/ZARU,
NHC, RINS-W, AI-IMU, UWB-IMU and visual-inertial fusion). It turns a raw MPU6500 sample into a standardized
calibrated sample and keeps no navigation state. Standard library + PyYAML only: the same code runs on the
Raspberry Pi (no numpy there) and on the PC.

How the parameters were obtained, what was validated and what was not: [`../CALIBRATION.md`](../CALIBRATION.md).
Numerical results: [`../results/calibration_study/report.md`](../results/calibration_study/report.md).

```text
MPU6500 -> raw recorder (acquisition/, unchanged) -> imu_raw.csv + checksums     (never modified)
                                    |
              calibration/  RawImuSample -> ImuCalibrator -> CalibratedImuSample
                 profile (configs/calibration/profiles/*.yaml): accel bias/scale, gyro bias method, gyro scale
                 startup bias estimator (first 30 s, stationarity checks)
                 timestamp checker (sensor time base, gaps, duplicates, FIFO batches)
                 mounting transform (configs/mounting/*.yaml): sensor -> body frame
                                    |
              algorithms/ (future): INS, ZUPT/ZARU, NHC, RINS-W, AI-IMU, hybrid, fusion
```

The raw recorder does not import this module, and this module never opens the sensor: calibration is applied
to a stream or replayed on a recording, never written back into raw data.

## Calibration profiles

| Letter | Profile id | Status | Default | Accelerometer | Gyroscope |
|---|---|---|---|---|---|
| A | `raw_baseline` | baseline | no | none | none (raw rate) |
| B | `validated_default` | validated | **yes** | diagonal bias + scale | 3-axis startup bias, scale 1 |
| C | `experimental_gyro_scale` | experimental | no | as B | as B, then per-axis scale |

Models (per axis, SI units, sensor frame):

```text
a_cal = (a_raw - b_a) / s_a          b_a = (0.416504, 0.080752, 0.277667) m/s^2
                                      s_a = (1.00174802, 1.00182631, 1.02279698)
w_cal = (w_raw - b_w) / s_w          b_w = mean of the startup window (rad/s), estimated every session
                                      s_w = 1 (B);  (0.991975172, 1.004854949, 1.003110198) (C, experimental)
```

- **A** is the comparison baseline. It is never a navigation input.
- **B** is the default. Accelerometer bias/scale were fitted on SET01+SET02 and validated on SET03, four
  inclined poses and a 10 min static recording. The gyroscope gets only the startup bias. Unity scale, no
  temperature model, no cross-axis terms.
- **C** is loaded only with `allow_experimental=True` (`--allow-experimental` / `-AllowExperimental`). Its gyro
  scales come from manual rotations of limited mechanical quality. On independent validation they reduced the
  X error but increased the Y and Z errors (`../CALIBRATION.md`, section 3). Every output carries its profile id.

Profile rules are enforced on load (`profiles.parse_profile`): exactly one validated default; only validated
profiles may be the default; validated profiles may not enable gyro scale or temperature compensation; no
cross-axis terms (`cross_axis: none` only); `profile_id` must equal the file name; unknown keys,
non-finite values and implausible magnitudes (|bias| > 2 m/s^2, scale outside 0.9..1.1) are rejected.
Configuration hashes are SHA-256 of the text with LF line endings (identical on Windows and Linux checkouts).
No result is promoted automatically: a new or changed profile needs a reviewed edit of its YAML file.

## Using it in an algorithm

```python
from calibration import ImuCalibrator, MountingTransform, RawImuSample, load_profile

cal = ImuCalibrator(load_profile(),                                    # profile B
                    MountingTransform.load("configs/mounting/assumed_identity.yaml"))
for counts, temp_count, sample_id, t_sensor_ns, t_host_ns in stream:  # from the recorder's CSV or FIFO reader
    raw = RawImuSample.from_counts(sample_id, t_sensor_ns, counts, temp_count, t_host_ns)
    out = cal.process(raw)                                             # CalibratedImuSample
    if not out.ready:            # startup window still running, startup rejected, or invalid sample
        continue
    algorithm.step(out.gyro_rad_s, out.accel_m_s2, out.dt_s)           # body frame, SI units
record_metadata(cal.metadata())                                        # store with every result
```

`CalibratedImuSample` fields: `sample_id`, `t_sensor_ns`, `t_host_ns`, `dt_s`, `accel_raw_m_s2`,
`gyro_raw_rad_s` (sensor frame, never altered), `accel_m_s2`, `gyro_rad_s` (calibrated, output frame),
`temperature_c`, `profile_id`, `calibration_status`, `sensor_frame`, `output_frame`, `quality`
(`finite`, `accel_saturated`, `gyro_saturated`, `timestamp`, `missing_before`, `host_time`; `flags()` bit
mask: 0-2 accel x/y/z saturated, 3-5 gyro x/y/z, 6 non-finite), and the properties `valid` and `ready`.

Calibration status (`CalibrationStatus`):

| Status | Meaning | `ready` |
|---|---|---|
| `raw_baseline` | profile A | yes (if valid) |
| `awaiting_startup_bias` | inside the startup window; gyro passed through **uncorrected** | no |
| `startup_failed` | startup window rejected; gyro stays uncorrected | no |
| `calibrated` | startup bias applied | yes (if valid) |
| `calibrated_external_bias` | bias set with `set_gyro_bias(b, source=...)`, e.g. from a later standstill | yes (if valid) |

`ImuCalibrator(profile, mounting=None, require_ready=False)`: `process(raw)`, `process_many(iterable)`,
`finish_startup()` (end the window early, e.g. at the end of a short recording), `reset_session()` (new power-on
or new standstill: forgets the bias and restarts the startup window), `set_gyro_bias(bias, source)`, `status`,
`gyro_bias_rad_s`, `startup_result`, `metadata()` (profile id, version, SHA-256 and coefficients; session bias
and its source; startup diagnostics; mounting; frames; timestamp convention; sample counters). With
`require_ready=True`, a failed startup raises `CalibrationNotReadyError` instead of passing raw rates on.

Algorithms must not keep their own copy of calibration constants. A filter that estimates the gyro bias
online starts from `cal.gyro_bias_rad_s` and the noise model below. Calibration does not depend on any
algorithm state, so the same instance type serves INS, UWB-IMU and visual-inertial fusion.

## Startup gyro bias and warm-up procedure

A stored bias differed by up to 0.17 deg/s between power-ons (static characterization). Across the 23 rotation
recordings of 2026-12-12 (die temperature 26.9-29.1 degC), the stationary bias before the turn spread by
0.15 / 0.17 / 0.58 deg/s (x / y / z); within one axis series it still spread by up to 0.24 deg/s
(`temperature_vs_bias.png`). Some of that spread may come from the board orientation (g-sensitivity), and these
data cannot separate the two causes. Temperature does not explain the spread, so no stored bias is used and every
session estimates its own.

1. Power the sensor and wait at least **20 min** for warm-up. The die temperature settles after about 16 min,
   time constant about 6 min (`../results/ALLAN_MPU6500_5H_20261212_025715/characterization/report.md`). Without
   warm-up the bias keeps drifting by up to 0.07 deg/s during the first 16 min.
2. Keep the robot **stationary for the startup window**: 30 s by default
   (`gyroscope.bias.startup.duration_s`, configurable). Nothing may touch or vibrate it.
3. The estimator averages the three gyro axes over the window by **sensor time** (first sample
   `t < t0 + duration`), and only then checks the window:

| Check (profile B limits) | Rejects |
|---|---|
| valid samples >= 95 % of the nominal count (gaps count as missing) | data loss |
| rejected samples (non-finite, saturated, bad timestamp) <= 1 %; any saturation rejects | bad data |
| gyro std per axis <= 0.15 deg/s (sensor noise about 0.05) | rotation, handling, vibration |
| any gyro sample within 1.0 deg/s of the mean | short bumps |
| \|gyro mean\| <= 5 deg/s per axis (datasheet zero-rate tolerance) | constant fast rotation |
| accel std <= 0.05 m/s^2, any sample within 0.5 m/s^2 of the mean | knocks, translation |
| \|calibrated \|a\| - g\| <= 0.15 m/s^2 | wrong profile or strong motion |
| gravity direction change (first vs second half) <= 0.5 deg | slow tilting |

4. On success the bias is applied from the next sample on (`calibrated`). On failure nothing is applied
   (`startup_failed`) and the reasons are reported. Restart with `reset_session()` after a new standstill.

These checks are **heuristics**. A slow, constant rotation smaller than the bias tolerance (for example
2 deg/s about the vertical) cannot be told apart from a stationary sensor. That is a test case, and it is
documented. The operator must guarantee standstill. `startup-check` runs the same estimator on a recording.

## Frames and mounting

| Frame | Definition | Where |
|---|---|---|
| `sensor_raw` | MPU6500 axes as printed on the board; raw SI values | `*_raw_*` fields |
| `sensor_cal` | same axes after bias/scale correction | output when no mounting is given |
| `body` | robot body: x forward, y left, z up (FLU) | output with a mounting transform |
| `nav` | local level: z up (against gravity); yaw reference arbitrary (IMU-only) | algorithms |

`MountingTransform` holds `R_body_sensor` (`v_body = R v_sensor`), given as a 3x3 `rotation_matrix` or a
`quaternion_wxyz` (exactly one). It is validated: orthonormal within 1e-6, determinant +1, finite, unit
quaternion. Status is `assumed`, `measured` or `validated`. `configs/mounting/assumed_identity.yaml` is
**assumed**: the final installation on RAPTOR has not been verified, and the body frame equals the sensor
frame until it is measured on the robot. The lever arm is not modelled (`null`).

Gravity alignment (`frames.py`): at rest the accelerometer measures the specific force `f = -g`, which points
up. `gravity_up_direction`, `roll_pitch_from_gravity` (roll = atan2(f_y, f_z), pitch = atan2(-f_x,
sqrt(f_y^2 + f_z^2))) and `level_rotation` give roll and pitch only. **Yaw is not observable from gravity.**
`projected_rate(w, up)` is the rate about the measured vertical. Keep it separate from the z-axis rate: on
IMUSTATICV1 the board was pitched 8.3 deg, and over 570 s the two integrated angles differ by 0.40 deg.

## Timestamps

- **Integration time base: sensor time, nominal period 10 ms.** The recorder writes `t_nominal_ns = tick x 10 ms`.
  `tick` counts samples on the MPU6500 sample clock: it is exact inside a FIFO segment, and across a gap its jump
  is estimated from host time and logged (`acquisition/timestamp_manager.py`). The calibration interface calls
  this value `t_sensor_ns`. `dt_s` is `(missing + 1) x 10 ms`.
- **Host time is not a sample time.** The FIFO is read in batches, so several samples share one `t_host_ns`
  (`host_time = shared_fifo_read`, normal). Host time is kept for synchronization with other sensors only.
- Checks (`interface.TimestampChecker`): `ok`; `gap` (n periods missing, `missing_before = n`, usable;
  algorithms must handle the longer `dt_s`); `duplicate`, `backwards`, `irregular` (not a whole number of
  periods) and `invalid` samples are not usable (`valid = False`).
- **Effective rate.** The sensor clock runs slightly fast: 100.090-100.101 Hz in the calibration recordings
  (`metadata.sampling.effective_rate_hz`, from host anchors). With nominal dt an integrated angle is about
  0.09 % too large. The historical results use nominal dt and are reproduced with it. The study reports
  effective-rate variants next to them, without silently switching the time base.

## Noise model

`configs/noise/mpu6500_noise_model.yaml` (`calibration.NoiseModel`) holds the 5 h static characterization
values in SI units, with provenance (recording, checksum, analysis report). Gyro N (rad/s/sqrt(Hz), two-sided
density = ARW), bias instability B, bias random walk K **upper bounds**, and the accelerometer equivalents. It
also gives the conversions: one-sided density = sqrt(2) N, discrete per-sample sigma = N sqrt(f_s), random-walk
step sigma = K sqrt(dt). Recommended initial filter values are marked **provisional**: they come from one
static run of one sensor, and a moving robot will need larger values. Bias instability is a floor of the Allan
curve, not a process-noise density. It is never used directly as the bias random walk of a filter.

## Temperature

Temperature compensation is **disabled** in every profile. On held-out data, a temperature model was worse
than re-measuring the bias (`../RESEARCH.md`, step 1). `temperature.py` defines the interface
(`gyro_offset_rad_s(T)`) and an experimental `LinearTemperatureModel`. The profile loader refuses
`enabled: true` in validated or baseline profiles. Temperature is recorded in every sample for future models.

## Commands

Windows (PowerShell, from the repository root):

```powershell
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 profiles
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 validate
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 startup-check IMUSTATICV1
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 compare IMUSTATICV1
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 replay IMUSTATICV1                  # -> datasets\processed\
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 replay IMUSTATICV1 -Profile C -AllowExperimental
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 study -Open                         # all results + report
.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 test
```

Raspberry Pi (from `raptor/IMU`; reads recordings only and never opens the sensor, so it is safe next to a
running recorder):

```bash
./scripts/calibration.sh validate
./scripts/record.sh --seconds 60 --tag STARTUPCHK01 --mounting "<mounting>" --notes "stationary startup check"
./scripts/calibration.sh startup-check STARTUPCHK01        # exit code 2 = startup window rejected
./scripts/calibration.sh compare STARTUPCHK01
./scripts/calibration.sh test                              # numpy-based tests are skipped on the Pi
```

Equivalent module calls: `python -m calibration <command>` and `python -m analysis.calibration_study all`.
`replay` verifies the raw checksums before and after, refuses to write inside a raw recording folder, and
writes `calibrated.csv` (columns `replay.CALIBRATED_HEADER`) and `calibration_metadata.json` to
`datasets/processed/<experiment_id>/<profile_id>/` (ignored by Git).

## Files

| File | Content |
|---|---|
| `profiles.py` | profile schema, validation, registry, `load_profile` |
| `calibrator.py` | `ImuCalibrator`, `CalibrationStatus` |
| `startup.py` | `StartupBiasEstimator`, rejection reasons |
| `interface.py` | `RawImuSample`, `CalibratedImuSample`, `SampleQuality`, `TimestampChecker` |
| `frames.py` | rotation/quaternion validation, `MountingTransform`, gravity alignment |
| `noise.py` | `NoiseModel` |
| `temperature.py` | temperature model interface (disabled) |
| `replay.py` | offline calibration of a recording |
| `cli.py`, `__main__.py` | `python -m calibration` |
| `errors.py` | exception types |
| `../configs/calibration/` | profiles, experiment registry, study configuration |
| `../analysis/calibration_study/` | reproducible study (numpy, PC only) |
| `../tests/test_calibration_*.py` | unit, study and real-data regression tests |
