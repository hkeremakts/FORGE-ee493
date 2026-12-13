# IMU datasets

Raw recordings of the RAPTOR IMU research (see ../RESEARCH.md). This file defines the format so that a
recording can be used years later without the code that made it.

## Where the data are

| Place | Path | In Git |
|---|---|---|
| Raspberry Pi (`forge-pi`) | `~/raptor/IMU/datasets/raw/<kind>/<experiment_id>/` | no |
| PC copy (after `scripts/download.ps1`) | `MehmetAliAkinci/raptor/IMU/datasets/raw/<kind>/<experiment_id>/` | no |
| Catalog | `datasets/manifest.json` | **yes** |

Raw folders are ignored by Git (`../.gitignore`); a 5 h recording is about 250 MB (139 bytes per row measured). The manifest records,
for every recording: experiment id, kind, path, start/end, duration, sample count, completeness, sensor model,
WHO_AM_I, label and factory-register fingerprint, thermal start label, effective rate, software commit, every
file with its size and SHA-256, and the validation result. Long-term storage (team Google Drive, Git LFS or
other) is not set up yet; until then the PC and the Pi copies are the only copies.

`kind`: `static` (sensor at rest: noise characterization), `calibration` (six-position and other calibration
poses), `dynamic` (motion with reference). Only `static` exists so far: the calibration recordings of
2026-12-12 were also recorded as `static` (the sensor rests in every pose; each rotation recording is rest, one
manual turn, rest). Their fit/validation/diagnostic/excluded roles are fixed in
`../configs/calibration/experiments.yaml`, not in the folder name. `processed/` is for derived data, for
example `processed/<experiment_id>/<profile_id>/calibrated.csv` from `python -m calibration replay`, and
`processed/<experiment_id>/baseline_ins/<profile_id>/navigation.csv` from `python -m algorithms.baseline_ins replay`.
Nothing derived is ever written into a raw folder. Analysis outputs go to `../results/<experiment_id>/`,
`../results/calibration_study/` and `../results/baseline_ins/`. Sessions of the live INS runner
(`python -m algorithms.baseline_ins live`) go to `live_ins/<TAG>_<MODEL>_<YYYYMMDD_HHMMSS>/`: raw samples in this
format plus `navigation.csv`, so a session can be replayed offline. Like the raw recordings they are not in Git.

## Experiment id

`<TAG>_<MODEL>_<DURATION>_<YYYYMMDD>_<HHMMSS>`, for example `ALLAN_MPU6500_5H_20261212_221500`.

- `TAG`: `ALLAN` for long static characterization runs, `SMOKE` for software/hardware pre-tests, and for the
  calibration campaign of 2026-12-12 (`../CALIBRATION.md`):
  `CALS<set><axis><POS|NEG>` six-position poses (for example `CALS03YNEG`: set 3, y axis pointing down),
  `CALTILT<nn>` inclined poses, `G<axis>CAL<P|N><nn>` +-360 deg calibration turns,
  `G<axis>VAL<P|N><deg>` validation turns (90 / 180 deg), `GZ360P01` pilot turn, `IMUSTATICV1` 10 min static
  validation. A suffix `R<n>` marks a repeat of a recording that was executed wrongly. The original is kept
  and marked excluded.
- `MODEL`: the model **detected** by WHO_AM_I (`MPU6050` = 0x68, `MPU6500` = 0x70), not the name on the board.
- `DURATION`: requested duration (`5H`, `5M`, `45S`).
- Date and time: start, local time of the Pi (Europe/Istanbul); the UTC start is in metadata.json.
The folder is created exclusively: an existing folder is never reused or overwritten (a second start in the
same second gets `_2`).

## Files

| File | Written | Content |
|---|---|---|
| `imu_raw.csv` | continuously (flushed every 1 s, fsync every 10 s) | one row per sample, see below |
| `metadata.json` | at the start, rewritten once at the end | sensor identity, configuration and register read-back, filters, units, clocks, host, software, thermal start, mounting |
| `summary.json` | at the end | completeness, stop reason, counters, gaps, effective rate, statistics |
| `events.log` | continuously | JSON Lines: start, configuration, FIFO resets, overflows, I2C errors, stalls, progress every 60 s, clock anchors every 60 s, end |
| `recorder.log` | continuously | human-readable log |
| `checksums.sha256` | last | SHA-256 of the five files above (`sha256sum -c checksums.sha256`) |

**A recording is complete only if `summary.json` says `"complete": true`** (requested duration reached and
files closed). A folder without `summary.json` and `checksums.sha256` was not closed: power cut, `kill -9` or
crash. Such a folder is never presented as complete; `analysis.validate_dataset --recover-interrupted` adds a
`summary.json` with `"complete": false, "recovered": true` and checksums of the files as found.

`summary.verdict`: `clean` (complete, no sample lost), `complete_with_data_loss` (complete, but gaps:
see `timing.gaps`), `incomplete`.

## imu_raw.csv (format `raptor-imu-raw-csv/1.0`)

```
sample_id,t_nominal_ns,t_host_read_ns,raw_ax,raw_ay,raw_az,raw_gx,raw_gy,raw_gz,raw_temp,ax_m_s2,ay_m_s2,az_m_s2,gx_rad_s,gy_rad_s,gz_rad_s,temperature_c
```

| Column | Type | Meaning |
|---|---|---|
| `sample_id` | int | 0, 1, 2, ... for every row written. A missing value means rows were lost (never expected; reported). |
| `t_nominal_ns` | int | sensor sample index x nominal period (10 000 000 ns at 100 Hz), 0 at the first sample. See timestamps. |
| `t_host_read_ns` | int | Pi `CLOCK_MONOTONIC` at the end of the I2C read that delivered the sample. |
| `raw_ax`..`raw_gz`, `raw_temp` | int16 | sensor registers exactly as read from the FIFO (two's complement, big-endian on the bus). |
| `ax_m_s2`, `ay_m_s2`, `az_m_s2` | float, 7 decimals | `raw / accel_lsb_per_g * 9.80665` (specific force, gravity included) |
| `gx_rad_s`, `gy_rad_s`, `gz_rad_s` | float, 9 decimals | `raw / gyro_lsb_per_dps * pi / 180` |
| `temperature_c` | float, 4 decimals | `raw_temp / temp_lsb_per_c + temp_offset_c` (die temperature) |

The SI columns are rounded conveniences; analyses that need full precision start from the raw columns and
the scales in `metadata.units` (`accel_lsb_per_g` 16384 at +-2 g, `gyro_lsb_per_dps` 131 at +-250 deg/s;
temperature MPU6500 333.87 LSB/degC and 21 degC, MPU6050 340 LSB/degC and 36.53 degC).

**No processing**: no software filter, bias, scale, misalignment, temperature or gravity correction. The sensor
is device-reset before configuration, so its gyro user offset registers are zero (read back and stored).
Its hardware low-pass filters are on (`metadata.sensor.filters`): DLPF_CFG = 3; on the MPU6500 the gyro is
41 Hz / 5.9 ms and the accelerometer (ACCEL_CONFIG2 = 3) 41 Hz / 11.8 ms; on an MPU6050 both are about
42-44 Hz / 4.8-4.9 ms. The filters band-limit the data below the 50 Hz Nyquist frequency of 100 Hz sampling.

## Coordinate frame

Sensor axes as printed on the board (MPU convention, right-handed). Nothing is rotated. The specific force
of a sensor at rest points **up**: a board lying flat with its z axis up reads about +1 g on z.
`metadata.mounting.description` is the operator's description; `metadata.mounting.observed_gravity_axis`
(e.g. `+z`) is computed from the recording itself. The raw data stay in the sensor frame. The robot body frame
(x forward, y left, z up) and the sensor-to-body rotation are applied by the calibration module
(`../configs/mounting/`). The rotation is only assumed (identity) until it is measured on the robot. The lever
arm is not defined yet.

## Timestamps: what they are and what they are not

The MPU has **no hardware timestamp**. Three times exist:

1. **Sensor clock (exact count, nominal unit)**: the FIFO hands over every sample in order, so the sample
   index is exact inside a continuous segment. `t_nominal_ns = index x 10 ms` assumes the nominal 100 Hz. The
   sensor's oscillator is not exactly 100 Hz: `metadata.sampling.effective_rate_hz` (least-squares fit of
   index against Pi time; 100.09 Hz in the 60 s pre-test) is the measured rate in Pi-clock units.
   For Allan deviation use the sample index with tau0 = 1 / effective rate (or 1/100 s and state it).
2. **Pi read time** `t_host_read_ns`: when the sample left the FIFO. A sample waits there up to one poll
   interval (20 ms) plus the I2C transfer; two samples read in one block share the same value. Never
   decreases. Not the sampling instant.
3. **Wall clock**: `metadata.time.clock_anchor_start/end` and the `clock_anchor` events (every 60 s) pair
   `CLOCK_MONOTONIC` with UTC; NTP state is in `metadata.time.clock`.

In addition every output lags the physical input by its filter delay.

**Gaps.** If the FIFO overflows (reader blocked longer than the FIFO holds: 360 ms for the 512-byte MPU6500
FIFO, 730 ms for the 1024-byte MPU6050 FIFO), an I2C error hits a FIFO read, packet alignment is lost, or
the sensor loses its configuration, the FIFO is reset and the next samples start a new segment. Nothing is
filled in or repeated. `t_nominal_ns` then jumps by the number of lost samples **estimated from the Pi
clock** (uncertainty about +-1 sample); `summary.timing.gaps` lists each gap with its inputs and reason, and
`summary.integrity` gives the totals. A jump of `t_nominal_ns` larger than one period is a gap.

## Validation

```
python -m analysis.validate_dataset datasets/raw/static/<experiment_id> --static-checks
```

checks checksums, header, row completeness, int16 range, SI = raw x scale, sample_id continuity, nominal
time steps against the listed gaps, monotonic read times, row count against the summary, effective rate,
and for still recordings the accelerometer norm, gyro mean/spread, saturation and temperature range. The
report goes to `results/<experiment_id>/validation.json`, never into the raw folder.

Physical limits are deliberately wide: they detect motion, a dead axis or a wrong scale, not calibration
quality. The board on forge-pi reads |a| of about 1.051 g at rest (also in the independent polling
recordings of 2026-12-09): an uncalibrated offset/scale error, reported as a warning.

## Known limitations

- Raw data are uncalibrated by design (`metadata.calibration.status = "uncalibrated"`). Calibration is applied
  afterwards by `../calibration/` (profiles A/B/C, `../CALIBRATION.md`) and never written back. No temperature
  model is used.
- Gap sizes are estimates; alignment errors are detected through the FIFO byte count and the continuity of
  the temperature channel; an error that keeps the temperature plausible would not be detected.
- The model's register facts for the MPU6500 were checked against the MPU-9250 register map (same register
  set) and the Linux driver because the MPU-6500 map could not be downloaded; its 512-byte FIFO was measured
  on the actual sensor.
- `t_host_read_ns` is not a sampling time; there is no synchronization with other sensors yet.
