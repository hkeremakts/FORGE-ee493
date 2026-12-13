# raptor/IMU - technical log

Newest first. Short technical notes for this folder; the authoritative project record (decisions, evidence,
Git outcome) is `MehmetAliAkinci/LOG.md`, Record ID given per entry.

## 2026-12-13 - Classical strapdown INS baseline (stage S1)

Main record: `maa-2026-12-13-baseline-strapdown-ins`.

**Built:** `algorithms/baseline_ins/` (pure-Python navigation: quaternion, mechanization, initialization, navigator and
pipeline, replay, live runner, CLI; numpy covariance), `configs/ins/baseline_ins.yaml`, `analysis/synthetic_motion.py`,
`analysis/navigation_evaluation/` (synthetic suite, metrics, figures, study, report, benchmark), `scripts/ins.ps1`,
`scripts/ins.sh`, 66 tests (`tests/test_ins_*.py`), `results/baseline_ins/`.

**Result:**
- Synthetic suite: 20/20 scenarios pass, second-order convergence confirmed.
- IMUSTATICV1, profile B: 20.8 km horizontal and 273 m vertical drift after 570.55 s; orientation change 4.587688
  deg, equal to the independent integration.
- Rotation recordings: 14 of 23 navigated; profile B agrees with the calibration study's angles (median 0.03 deg).

The full report is `results/baseline_ins/report.md`.

**Found while evaluating:** the end-of-recording rotation of GZVALN180 and GZVALP90R2 differed from the calibration
study by 5 deg and 2 deg. At the end of the hand rotation they agree (0.3 and 0.1 deg); the rest is slow handling
after the turn. The table therefore reports both values.

**Open:** the live runner is implemented but not hardware-validated; Pi processing time is not measured; no dynamic
data with ground truth exist.

## 2026-12-13 - Calibration module, profiles and reproducible calibration study

Main record: `maa-2026-12-13-imu-calibration-infrastructure`.

**Built:** `calibration/` (pure Python + PyYAML: profiles A/B/C, `ImuCalibrator`, startup gyro bias with
stationarity checks, timestamp checker, frames and mounting, noise model, temperature interface (disabled),
offline replay, CLI), `configs/calibration/` (profiles, experiment registry, study configuration),
`configs/mounting/assumed_identity.yaml`, `configs/noise/mpu6500_noise_model.yaml`,
`analysis/calibration_study/` (accelerometer fit and validation, rotation analysis, static drift, figures,
report), `scripts/calibration.ps1`, `scripts/calibration.sh`, 73 tests (`tests/test_calibration_*.py`),
`CALIBRATION.md`.

**Result:** `results/calibration_study/report.md`; interpretation in `CALIBRATION.md`. The accelerometer and
static-drift results were reproduced to the printed digits. The gyro scales differ from the historical values
by at most 2e-4, inside the window sensitivity except z (4.8e-5 above the range). Validation conclusions are
unchanged.

**Bug found while testing:** the first rotation-window detector (one 2 deg/s threshold) put the slow start and
end of a smooth synthetic turn into the stationary windows (0.05 deg lost on 180 deg). Fixed with a 0.3 deg/s
release threshold. The old definition stays in the sensitivity grid and is reported as a variant.

**Open:** not run on the Pi in this session; the mounting is only assumed; no dynamic data.

## 2026-12-12 - First 5 h recording characterized

Main record: `maa-2026-12-12-mpu6500-characterization`.

**Built:** `analysis/characterize.py` (one command) and `analysis/characterization/` (data access and integrity, Allan deviation,
spectra, thermal analysis, descriptive statistics, static drift, noise model, figures, report), `configs/characterization.yaml`,
`scripts/characterize.ps1`, `requirements-analysis.txt` (PC only), `tests/test_characterization.py` (30 tests, skipped without numpy).

**Result:** `results/ALLAN_MPU6500_5H_20261212_025715/characterization/report.md`. Summary in RESEARCH.md, step 1.

**Bugs found while testing:**
1. The upper bound of the random walk K was the minimum over many 68 % limits. On 40 synthetic signals with known K it fell below the
   true value in 28 % of them, and a real random walk was then rejected as a transient. Now a one-sided 99 % limit
   (`allan.bound_confidence`): true K inside the bound in 40 of 40 and identified in 40 of 40.
2. N was read directly from the slope -1/2 region and was inflated by the flicker floor. Now a fit of sigma^2 = N^2/tau + c0.
3. Warm-up windows of 300 s were lost to rounding at the block edges (1 instead of 4).

**Open:** `datasets/raw/static/` holds the only PC copy of the 5 h run; no Drive copy yet.

## 2026-12-12 - Long-duration raw acquisition built, deployed and pre-tested

Main record: `maa-2026-12-12-imu-long-static-acquisition`.

**Built:** FIFO-based raw recorder (`acquisition/`), register-level driver for MPU6050 and MPU6500 with a
register simulator (`drivers/`), validation, manifest, catalog and basic statistics (`analysis/`), Pi
scripts (`scripts/*.sh`), PC scripts (`scripts/deploy.ps1`, `scripts/download.ps1`), 69 unit tests.

**Pi:** forge-pi, Ubuntu 26.04.1, kernel 7.0.0-1024-raspi, Python 3.14.4, installed in `~/raptor/IMU` with
`.venv --system-site-packages` (python3-smbus, PyYAML from apt; no pip). I2C bus 1 at 100 kHz.

**Hardware facts measured on this sensor (2026-12-12):**
- i2cdetect shows 0x68; WHO_AM_I = 0x70 (MPU6500 die on the board sold as MPU6050).
- Power-on register state: PWR_MGMT_1 = 0x01, all configuration registers 0 (MPU6500 reset values).
- FIFO capacity 512 B: full after 0.55 s at 100 Hz x 14 B; INT_STATUS 0x11 (overflow bit set); after FIFO
  reset INT_STATUS 0x00 and count 0. Reading INT_STATUS once more did not clear the overflow bit while the FIFO
  stayed full (the bit is set again as long as data keep being dropped).
- Effective sample rate 100.09 Hz in Pi CLOCK_MONOTONIC units (+0.09 %; same in 60 s and 5 min runs).
- At rest on the desk, z up: |a| = 10.30-10.31 m/s^2 (1.051 g), gyro mean (+0.92, 0.00, -1.04) deg/s,
  gyro std about 0.05 deg/s per axis at 100 Hz, die temperature 29.4-29.7 C. Uncalibrated.
- Largest FIFO fill seen: 70 of 512 bytes (5 packets) with 20 ms polling: about 290 ms of margin.

**Pre-tests:** see README "Ön test sonuçları". Recordings on the Pi (all tag SMOKE, kept):
`SMOKE_MPU6500_1M_20261212_010026` (60 s, clean), `SMOKE_MPU6500_5M_20261212_010149` (5 min via tmux with SSH
closed, clean; downloaded to the PC), `SMOKE_MPU6500_40S_20261212_010955` (debug, clean),
`SMOKE_MPU6500_10M_20261212_010853` (stop test that exposed the run-file bug: its checksums.sha256 was written
by `--recover-interrupted` while it was recording and does not match; kept as evidence),
`SMOKE_MPU6500_10M_20261212_011433` (stop test after the fix: stopped by SIGTERM after 10 s, incomplete, valid).

**Bugs found on the Pi and fixed the same day:**
1. A refused second recorder removed `run/current.json` of the running one, so for up to 2 s tools saw no
   recording; `--recover-interrupted` then wrote summary and checksums into a live folder. Fix: refusals
   write `run/refused.json` only; `run/last.json`/`current.json` are touched only by the recorder that owns
   them; `--recover-interrupted` also refuses when the CSV or events changed in the last 30 s; the
   recorder never replaces a `summary.json`/`checksums.sha256` someone else created (writes
   `summary.recorder.json` / `checksums.recorder.sha256` beside it and logs an error). Tests added.
2. `validate_dataset` called a live folder "not closed (power cut / kill)"; it now reports `IN_PROGRESS`.
3. `hw_check` re-read INT_STATUS after an overflow and expected the bit to clear while the FIFO was still
   full; it now resets the FIFO and checks that the flag and count are cleared.
4. Under-voltage and I2C clock were "not readable" on Ubuntu: now read from hwmon `rpi_volt` and the device
   tree (`/proc/device-tree/soc/i2c@7e804000/clock-frequency`).
5. `deploy.ps1` picked up Git's GNU tar when started from Git Bash (drive-letter path error); it now calls
   Windows' own `tar.exe`.

**Open:** the 5 h ALLAN recording itself (to be started by the user); cold-start run; MPU6500 register map
not obtained (MPU-9250 map used); no UPS.
