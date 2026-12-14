# Imu_locations - IMU heading module (stand-alone)

Owner: Mehmet Ali Akinci. Purpose: produce only a reliable heading (yaw) from the MPU6500 on the Raspberry Pi 4.
No position (no ZUPT, NHC or acceleration integration) and no UWB code. Connecting the heading to other systems
is a later step. This folder is isolated: no existing file of the repository is changed by this work.

Requirement mapping: Unverified - Proposal Report mapping pending.

## Status (2026-12-14)

| Part | State |
| --- | --- |
| A - robust raw data reading | Implemented; 16 unit tests pass on Windows with a simulated sensor. **Not run on the Pi; no hardware data yet.** |
| Checkpoint A | Waiting for the owner's Pi recordings (10 min static, DLPF 0 vs 4, diagnostics). Thresholds of part B will be set from that data. |
| B - heading (`heading.py`, `config.yaml`, `live_heading.py`, `replay_heading.py`) | Not started (by design, after checkpoint A). |
| Acceptance tests T1-T5, rate >= 95 Hz, CPU use | Not performed. All performance is **unverified**. |

## Records and Git (owner decision, 2026-12-14)

All records stay in this folder (`LOG.md`, this README). No existing repository file is changed. When part B is
finished and tested on hardware, one append-only entry is added to `MehmetAliAkinci/LOG.md` pointing to
`Imu_locations/LOG.md`. Commits are made only after the owner approves; no pull, commit or push before that.

## Files (part A)

| File | Runs on | Role |
| --- | --- | --- |
| `imu_driver.py` | Pi | MPU6500 set-up (WHO_AM_I 0x70 check before any write; every write read back), 14-byte big-endian burst read, `Sampler` loop: monotonic time, real dt, gap counter, register watchdog, I2C retry/re-open. Standard library + `python3-smbus`. |
| `i2c_lock.py` | Pi | Copy of `imu_odometry/i2c_guard.py` (see "Existing files used"). One program per sensor. |
| `dataset.py` | Pi + PC | Dataset folder format: writer (Pi, standard library) and loader (PC). |
| `record.py` | Pi | Records `datasets/<YYYYmmdd_HHMMSS>_<label>/` with `imu_raw.csv`, `events.csv`, `meta.json`. 1 Hz terminal status. |
| `analyze_static.py` | PC | Static statistics and plots; comparison of several recordings (NumPy + Matplotlib). |
| `tests/` | PC | `fakes.py` (simulated clock and MPU6500 bus), `test_driver_record.py`, `test_analyze_static.py`. |
| `datasets/` | - | Recordings. Copy them here from the Pi. Do not commit recordings; files over 50 MB go to the team Google Drive. |

### Sensor set-up written by `imu_driver.py`

| Register | Value | Meaning |
| --- | --- | --- |
| PWR_MGMT_1 0x6B | 0x01 | awake, gyro PLL clock (50 ms settle only if the sensor was not already awake) |
| SMPLRT_DIV 0x19 | 0x09 | 1 kHz / (1 + 9) = 100 Hz (effective only when 0 < DLPF_CFG < 7) |
| CONFIG 0x1A | `--gyro-dlpf`, default 0x04 | gyro DLPF 20 Hz, 9.9 ms delay (datasheet table, not measured) |
| GYRO_CONFIG 0x1B | 0x00 | +-250 deg/s, 131 LSB/(deg/s) |
| ACCEL_CONFIG 0x1C | 0x00 | +-2 g, 16384 LSB/g |
| ACCEL_CONFIG2 0x1D | `--accel-dlpf`, default 0x04 | accel DLPF 20 Hz, 19.8 ms delay (datasheet table, not measured) |

WHO_AM_I must be 0x70; otherwise nothing is written and nothing is recorded. A register that does not read back
its value after 3 attempts stops the set-up with an error.

### Robustness behaviour (part A)

- Timing: `time.monotonic_ns()`, fixed 100 Hz schedule; a late cycle is not caught up. Sample time = midpoint of the
  burst read. Flags (bit field in `imu_raw.csv`): 1 = gap (dt > 1.5 nominal periods), 2 = reinit, 4 = read needed
  an I2C retry. Gaps >= 50 ms are also written to `events.csv` (`long_gap`).
- Register watchdog: every 1 s all six configured registers are read back. A change is written to `events.csv` as
  `register_changed` with old/new values, the time of the last good check, and the time of detection; the sensor is
  re-configured (`reconfigured` / `reconfigure_failed`), and the samples of the next 1 s carry the reinit flag.
  The fault can have started at any time between the last good check and the detection (at most about 1 s).
- I2C errors never stop the program: a failed read is retried twice at once; failed cycles are counted; after
  0.5 s of failures the bus is re-opened and the sensor re-configured every 0.5 s until it answers
  (`i2c_error`, `reopen_failed` once per distinct error text, `reopened`, `i2c_recovered`). Samples after recovery
  carry gap + reinit flags.
- Another program reading the IMU (fusion backend, `live.py`, ...) blocks the start: same lock file as the existing
  programs (`/tmp/raptor-i2c-1-0x68.lock`) plus a process-name check.
- Ctrl+C, SIGTERM and SIGHUP end the recording cleanly; `meta.json` then says `stopped`. Data are flushed every second.

### Dataset format (`imu_locations.raw/1`)

- `imu_raw.csv`: `t_mono_ns,ax,ay,az,temp,gx,gy,gz,flags` - raw int16 register counts, sensor axes. Scale: accel
  16384 LSB/g, gyro 131 LSB/(deg/s), temperature degC = counts / 333.87 + 21 (constants of the Linux inv_mpu6050
  driver, as in `imu_odometry/raw_recording.py`; not verified on this unit).
- `events.csv`: `t_mono_ns,kind,detail` (detail is JSON).
- `meta.json`: label, note, written and read-back register values, DLPF settings with datasheet bandwidth/delay,
  host, Python version, Pi throttling state and SoC temperature at start and end, sampler statistics, status.

### What `analyze_static.py` reports (static recordings only)

Per recording, written to `<recording>/analysis/` (`summary.json`, `timeseries.png`, `bias_vs_temp.png`,
`windows.png`) and printed:

- timing: rate, dt percentiles, gaps, flagged samples, events by kind, and repeated identical reads (a sign that the
  sensor registers did not update between two polls);
- per axis: mean, std, maximum absolute deviation from the mean (gyro deg/s, accel g); samples with the gap or
  reinit flag are excluded;
- IMU temperature over time and the gyro mean per 10 s bin against temperature with a linear fit (deg/s per degC);
- events marked on all time plots (red lines; grey bands = reinit samples);
- the part B stationarity statistics on this data: 0.5 s windows of mean |omega - bias| and the variance of |a|,
  start statistics of the first 20 s, thresholds mean + k * std for k = 3 and 5, and how many windows of the static
  recording would exceed them (false motion declarations with the 3-window hysteresis);
- a plain heading: bias of the first 20 s, yaw rate projected on the measured gravity direction, integrated with no
  correction; end value and slope in deg/min (a first estimate of T1-type drift, not the T1 test).

With several folders it also prints a side-by-side comparison (DLPF settings, gyro/accel std, repeated reads).

## Running

### PC (Windows, from `MehmetAliAkinci/Imu_locations`)

```
python -m unittest discover -s tests -t tests
python analyze_static.py datasets\<recording>
python analyze_static.py datasets\<dlpf0 recording> datasets\<dlpf4 recording>
```

### Raspberry Pi (separate folder; the existing fusion folder is not touched)

Copy the four Pi files (from `MehmetAliAkinci/Imu_locations` on the PC):

```
ssh raptor@100.67.246.121 "mkdir -p /home/raptor/raptor/Imu_locations"
scp imu_driver.py i2c_lock.py dataset.py record.py raptor@100.67.246.121:/home/raptor/raptor/Imu_locations/
```

Record (on the Pi):

```
cd /home/raptor/raptor/Imu_locations
python3 record.py --label static_10min --duration 600 --note "flat desk, robot powered, no motion"
python3 record.py --label dlpf0 --duration 60 --gyro-dlpf 0 --accel-dlpf 0 --note "..."
python3 record.py --label dlpf4 --duration 60 --gyro-dlpf 4 --accel-dlpf 4 --note "..."
```

Copy back (on the PC, from `MehmetAliAkinci/Imu_locations`):

```
scp -r raptor@100.67.246.121:/home/raptor/raptor/Imu_locations/datasets/<folder> datasets/
```

Pi requirements: Python 3 and `python3-smbus` (already used by the existing IMU programs). `record.py` needs no
NumPy. The fusion backend reads the same IMU and must be stopped by the owner before recording; `record.py` refuses
to start while it holds the sensor.

## Existing files used (none modified)

| Existing file | Use |
| --- | --- |
| `imu_odometry/i2c_guard.py` | Copied to `i2c_lock.py` (header names source and the one change: two program names added). |
| `imu_odometry/live.py` (`MPU` class) | Read only: register addresses, ACCEL_CONFIG2 layout, accel DLPF table, `python3-smbus` (not smbus2) choice. Not imported. |
| `imu_odometry/raw_recording.py` | Read only: temperature conversion constants. Not imported. |
| `fusion/sensors.py`, `fusion/timebase.py` | Read only: read-midpoint timestamp convention. Not imported. |

## Decisions

- **Decision:** Copy `imu_odometry/i2c_guard.py` instead of importing it. **Alternatives considered:** import from
  `../imu_odometry`; write a new lock. **Reason:** the Pi folder `/home/raptor/raptor/Imu_locations/` must run on its
  own; the copy keeps the same lock file, so this module and the fusion backend still exclude each other.
- **Decision:** New driver instead of importing `live.MPU`. **Alternatives considered:** reuse `live.MPU` read-only.
  **Reason:** part A needs PWR_MGMT_1 0x01, SMPLRT_DIV 0x09, CONFIG 0x04, readback of every register, a watchdog and
  re-open on I2C errors; `live.MPU` writes CONFIG 0x03, has no watchdog, and depends on the `imu_odometry` package.
- **Decision:** Record raw int16 counts and flags; convert only on the PC. **Alternatives considered:** record
  scaled values. **Reason:** raw counts are lossless and let the same file be replayed with later calibrations.
- **Decision:** Mark the reinit window from the moment of detection, and log the last good check time.
  **Alternatives considered:** also flag the samples before detection. **Reason:** the start of the fault is not
  observable with a 1 s watchdog; the analysis can widen the exclusion using the logged interval if the data show it
  is needed.

## Limitations

- Nothing here has run on the Pi or on the real sensor. Sample rate, CPU use, I2C error behaviour and the watchdog
  on real faults are unverified.
- The watchdog sees a register change up to about 1 s late; samples in that interval are not flagged.
- DLPF bandwidth/delay values in `meta.json` are datasheet values, not measurements.
- The static analysis assumes the sensor did not move; it does not detect motion in the recording.
