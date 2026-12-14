# Imu_locations - work log

Dated entries for the stand-alone IMU heading module, newest first, in English. Records keep measured hardware
results, simulation/synthetic results and expectations separate. This log is local to `Imu_locations/`. Owner decision
2026-12-14: nothing is written to `MehmetAliAkinci/LOG.md` until part B is finished and tested on hardware; then
one append-only entry there points to this file.

## 2026-12-14 - Part A: robust raw MPU6500 reading, recorder and static analysis

- **Record ID:** imuloc-2026-12-14-part-a-raw-reading
- **Source:** Claude Code (local session); work date 2026-12-14; task specification supplied by the owner in chat.
- **Requirement mapping:** Unverified - Proposal Report mapping pending.
- **What I did:** Created `Imu_locations/` with `imu_driver.py` (WHO_AM_I 0x70 check before any write; PWR_MGMT_1
  0x01, SMPLRT_DIV 0x09, CONFIG = gyro DLPF (default 0x04), GYRO_CONFIG 0x00, ACCEL_CONFIG 0x00, ACCEL_CONFIG2 =
  accel DLPF (default 0x04), each written and read back; 14-byte big-endian burst read; 100 Hz monotonic sampler
  with real dt, gap flag/counter, 1 s register watchdog with reconfiguration and a 1 s reinit flag, I2C retry and
  bus re-open without crashing), `i2c_lock.py` (copy of `imu_odometry/i2c_guard.py`), `dataset.py`
  (`imu_raw.csv` / `events.csv` / `meta.json` writer and loader), `record.py` (Pi recorder) and
  `analyze_static.py` (PC analysis: per-axis mean/std/max deviation, temperature over time, gyro bias against
  temperature, events marked on plots, 0.5 s window statistics for the part B thresholds, plain heading drift,
  multi-recording comparison). Tests in `tests/` use a simulated clock and MPU6500 bus.
- **Decisions:**
  - **Decision:** Copy `imu_odometry/i2c_guard.py` to `i2c_lock.py` rather than import it. **Alternatives
    considered:** import from `../imu_odometry`; write a new lock. **Reason:** the Pi folder must run on its own;
    the copy uses the same lock file, so this recorder and the fusion backend still exclude each other.
  - **Decision:** Write a new driver rather than reuse `imu_odometry/live.py` `MPU`. **Alternatives considered:**
    read-only import of `live.MPU`. **Reason:** the specification needs SMPLRT_DIV 0x09, CONFIG 0x04, readback of
    every register, a watchdog and bus re-open; `live.MPU` writes CONFIG 0x03 and has none of these.
  - **Decision:** Record raw int16 counts plus a flag bit field; scale only on the PC. **Alternatives considered:**
    record scaled floats. **Reason:** lossless; the same file can be replayed with later calibrations.
  - **Decision:** Flag reinit samples from the moment a change is detected and log the last good watchdog time.
    **Alternatives considered:** flag retroactively. **Reason:** the start of a register fault is not observable
    with a 1 s watchdog; the logged interval allows a wider exclusion later if the data require it.
  - **Decision:** Skip the 50 ms wake-up wait when PWR_MGMT_1 already reads 0x01. **Alternatives considered:**
    always wait. **Reason:** a watchdog reconfiguration of an awake sensor would otherwise cause a 50 ms gap.
- **Evidence:**
  - **Synthetic (PC, Windows, Python 3.11.4, NumPy 1.24.3, Matplotlib 3.10.1):** `python -m unittest discover -s
    tests -t tests` from `Imu_locations/`: 16 tests OK. Covered: register plan and readback, wrong WHO_AM_I
    refused before any write, register that does not keep its value, big-endian signed decoding, steady 100 Hz
    schedule, watchdog on CONFIG and ACCEL_CONFIG2 reverting to 0x00 (event, reconfiguration, ~1 s reinit flag),
    single I2C error retried, 1.2 s I2C outage (re-open, gap + reinit flags, no exception), failed
    reconfiguration, late wake-up gap, recorder end to end, refusal when another reader runs, and the static
    analysis on a synthetic 120 s recording with known noise (gyro 0.05 deg/s, accel 2 mg) and a known gyro x bias
    slope 0.02 deg/s per degC (recovered 0.0204).
  - **Measured hardware results:** none. Nothing was run on the Pi or the real sensor.
  - **Unverified:** sample rate and CPU use on the Pi, real I2C error behaviour, the watchdog on real register
    faults, DLPF bandwidth/delay values (datasheet tables only), temperature conversion constants on this unit.
- **Existing files used (unchanged):** `imu_odometry/i2c_guard.py` (copied), `imu_odometry/live.py` and
  `imu_odometry/raw_recording.py` (read only: register layout, accel DLPF table, smbus choice, temperature
  constants), `fusion/sensors.py` and `fusion/timebase.py` (read only: read-midpoint timestamp convention).
- **Problems / open questions:** The fusion backend currently runs on the Pi and holds the IMU; it must be stopped
  by the owner before recording.
- **Documentation and Git (owner decision, 2026-12-14):** **Decision:** Keep all records in `Imu_locations/` for
  now; after part B is finished and tested on hardware, add one append-only entry to `MehmetAliAkinci/LOG.md`
  that points to this log; commit only after the owner approves. **Alternatives considered:** a pointer entry in
  the main LOG now; commit and push at session end as `AGENTS.md` prescribes. **Reason:** the owner keeps this
  module isolated until it has hardware evidence. Nothing was committed or pushed in this session.
- **Next steps:** Checkpoint A: the owner records on the Pi (10 min static; 60 s DLPF 0 and 60 s DLPF 4; diagnostic
  commands). Then analyse with `analyze_static.py`, choose window thresholds (k) and the reinit exclusion from the
  data, and start part B (`heading.py`, `config.yaml`, `live_heading.py`, `replay_heading.py`).
