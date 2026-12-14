# raptor/IMU - technical log

Newest first. Short technical notes for this folder; the authoritative project record (decisions, evidence,
Git outcome) is `MehmetAliAkinci/LOG.md`, Record ID given per entry.

## 2026-12-14 - Unified S1-S5 evaluation completed

Main record: `maa-2026-12-14-unified-s1-s5-complete`.

Real-data crash fixed (GXVALN90 startup window rejected by the shared S1 initializer -> GXVALP90, selection recorded
in the manifest). Final run complete: `python -m analysis.comparative_evaluation --workers 4`. Fresh median horizontal
ATE: S3 NHC-only 0.71 m, S5 learned 0.90 m, S5 fixed 1.01 m, S3 combined 1.13 m, S4 heuristic 1.55 m. No learned
variant robustly better than S3. Full suite 375 OK (4 skipped). S6 proposed in `results/comparative_evaluation/review.md`.

## 2026-12-14 - Unified S1-S5 independent review

Main record: `maa-2026-12-14-unified-s1-s5-review`.

Downloaded S4 bundle verified and loaded. Timestamp regression now controls mtime/clock while retaining the 30 s recovery guard. S4 additive covariance mapping corrected by finite-difference evidence (negative skew signs); internal trajectories unchanged. Unified evaluator and independent-seed checkpoints are under `analysis/comparative_evaluation/` and `results/comparative_evaluation/`; full suite and bounded comparison running. No Git, retraining, Pi, or raw-data changes.

## 2026-12-14 - Merge of S4 (RINS-W) and S5 (AI-IMU)

Main record: `maa-2026-12-14-merge-s4-s5`.

**Resolved:** LOG (both sides kept), README, RESEARCH, `tests/test_nhc_ins.py` (`status == "candidate"`, as in
`configs/ins/nhc_ins.yaml`). S3 stays the preferred IMU-only estimator; S4 and S5 are independent research baselines.

**Verified:** combined suite 372 tests: 367 passed, 4 skipped (allantools missing; 3 POSIX-signal tests), 1 error in
`test_validate.test_recover_interrupted` (pre-existing Windows mtime race, unrelated to the merge). S4 and S5 replay
independently. S4.2 pilot weights are not on this PC.

## 2026-12-14 - AI-IMU dead reckoning (stage S5; done offline)

Main record: `maa-2026-12-14-ai-imu-s5`.

**Built:** `algorithms/ai_imu/` (upstream `third_party/ai-imu-dr` IEKF + networks reused unmodified through
`upstream.py`; S1 front end; causal covariance network; numpy run time; modes fixed / learned; model bundles with
SHA-256; CLI; train), `configs/ins/ai_imu.yaml` (candidate), `analysis/ai_imu_evaluation/` (synthetic family split by
whole trajectory, study, report), `tests/test_ai_imu.py` (22), `scripts/ai_imu.sh`, `models/ai_imu/` (card, checksums;
weights Git-ignored), `results/ai_imu/`. S1 `navigator.py` gained the `_propagate()` hook (same code and order).

**Verified:** full suite 338 tests OK (4 skipped); numpy run time = torch training filter within 0.66 mm; causal
network output = upstream output delayed by 8 samples; raw perturbation from sample K changes no earlier output;
simulated live 1500 outputs (profile A); Pi run-time imports with numpy only.

**Result (simulation, 20 held-out trajectories, horizontal ATE median):** S5 learned 0.63 m, fixed 1.36 m, S3
NHC-only 0.45 m, S3 NHC+ZUPT+ZARU 0.15 m. Learned beats fixed (12/20, x0.57), not S3. Static 10 min: 3.1-3.4 km.

**Limits:** synthetic training only; upstream KITTI weights unavailable (dead Dropbox link); weights not on the Drive;
Pi not measured; no moving-robot truth.

## 2026-12-13 - RINS-W pilot training and synthetic S1-S4 comparison (stage S4.2)

Main record: `maa-2026-12-13-rins-w-s4-2`.

**Built:** `analysis/rins_w_evaluation/` (synthetic labelled trajectories, bounded IMUNet training with upstream
loss/normalisation/augmentation, detector metrics, development tuning, S1-S4 study, report), `tests/test_rins_w_evaluation.py`,
`results/rins_w/`; stable `SO3.from_2vectors` (marked patch + tests); `configs/ins/rins_w.yaml` 0.2.0 (pseudo std
1, 1, 1 m/s from the validation set); two test fixes (S3.2 status assertion; read-only check skipped as root).

**Verified (synthetic, PC):** 29 + 5 focused tests; full suite 350 OK (44 skipped); streaming == batch and causal;
model card loading; replay metadata. Pilot detector failed the acceptance rule (test F1 0.13 vs heuristic 0.34; no
ZUPT on 14 of 16 named scenarios); heuristic stays default. Median RMSE: S2 1.37 m, S3 0.32 m, S4 heuristic 1.45 m,
S4 oracle 0.23 m.

**Not available:** robot data, Pi timing, consistent RINS-W covariance under false ZUPTs.

## 2026-12-13 - RINS-W integration (stage S4.1; S4 partially implemented)

Main record: `maa-2026-12-13-rins-w-s4-1`.

**Built:** `algorithms/rins_w/` (vendored upstream RINS-W 35fa92c with a marked patch; streaming IEKF with optional
lever arm; streaming IMUNet; model-card loader; labelled heuristic fallback; pipeline; CLI),
`configs/ins/rins_w.yaml` (experimental), `tests/test_rins_w.py` (27 tests), README / PROVENANCE / HANDOFF.

**Verified:** 27/27 focused tests; streaming == upstream forward (1e-12); lever Jacobian by finite differences;
IMUNet streaming == batch and causal; oracle-stop synthetic RMSE < 0.1 m. S0-S3 files untouched.
Full suite 343 tests: same 2 failures and 15 skips as main da69efd in this container (pre-existing S3.2 status
assertion; root user defeats a read-only check).

**Not available:** trained RAPTOR detector (KAIST weights need a magnetometer, refused); BBBNet not released
trained; Pi/torch untested; no robot motion data.

## 2026-12-13 - NHC-aided INS completed (stage S3.2; Stage 3 done offline)

Main record: `maa-2026-12-13-nhc-s3-2-complete` (continues `maa-2026-12-13-nhc-core-s3-1`).

**Built:** ZUPT speed guard (0.2 m/s, released after 10 s STATIONARY) in the NHC modes; optional adaptive NHC
covariance; optional validity hold-off; optional S2 detector refinements (startup norm reference, bounded `f_ref`
adaptation; S2 keys default off); `algorithms/nhc_ins/cli.py`, `scripts/nhc.{ps1,sh}`; `analysis/nhc_evaluation/`
(scenarios with slip, bumps, mounting error and lever arm; study; report; benchmark); `tests/test_nhc_s32.py`;
`results/nhc_ins/`. Config v0.4.0, status candidate (sigma 0.02 m/s, yaw check off, norm check 0.5 m/s^2).

**Verified:** full suite 316 tests OK (4 skipped); `python -m algorithms.nhc_ins evaluate` (all parts, 24 min,
5 h replay not run), manifest 8/8; S2 output bit for bit; S2 results manifest 33/33; raw checksums unchanged.

**Early NEES spike:** a probe artefact (post-alignment bias step not modelled by P0), not a filter defect.

**Limits:** synthetic tuning only; no moving-robot truth; sideways push worse than S1 (1.53 vs 0.88 m); Pi not
measured.

## 2026-12-13 - NHC core on the S2 ESKF (stage S3.1, partial)

Main record: `maa-2026-12-13-nhc-core-s3-1`.

**Built:** `algorithms/nhc_ins/` (measurement model with an analytical Jacobian and optional lever arm, config,
navigator subclassing the S2 AidedNavigator), `configs/ins/nhc_ins.yaml` (experimental), `tests/test_nhc_ins.py`
(18 tests). S2 `navigator.py` gained the `_aid()` hook (same logic, same order; outputs unchanged).

**Verified:** 18/18 focused NHC tests, 41 S2 unit tests and 6 S2 evaluation tests pass. NHC disabled gives output
identical to S2 (every S2 mode) and to S1 (baseline). Synthetic only; no real-data run, no tuning.

**Pending (S3.2):** see `algorithms/nhc_ins/HANDOFF.md`. Stage 3 is NOT complete.

## 2026-12-13 - ZUPT/ZARU error-state INS (stage S2)

Main record: `maa-2026-12-13-zupt-zaru-eskf`.

**Built:**

- `algorithms/zupt_zaru_ins/`: causal stationary detector, error-state updates (Joseph form, gate, injection,
  reset, divergence recovery), aided navigator and pipeline, CLI;
- `configs/ins/zupt_zaru_ins.yaml` and `zupt_zaru_partitions.yaml`;
- `analysis/aided_evaluation/`: thresholds, scenarios, oracle, metrics, synthetic evaluation, consistency,
  observability, study, figures, report, benchmark;
- additive helpers in `analysis/synthetic_motion.py` (cruise and sine profiles, bias profiles, labels);
- `scripts/zupt.ps1` and `scripts/zupt.sh`;
- 47 tests (`tests/test_zupt_zaru_*.py`);
- `results/zupt_zaru_ins/`.

S1 got three behaviour-preserving hooks (`output_type`, `_make_navigator`, `pipeline_factory`); the S1 results are
reproduced bit for bit.

**Result:**

- **IMUSTATICV1:** combined mode 0.007 m horizontal and +0.016 deg yaw after 570.55 s, against 20.8 km and
  +3.42 deg for S1. ZUPT alone 0.007 m but -0.96 deg yaw; ZARU alone 725 m.
- **Synthetic:** the drift is removed wherever the detector finds the stops. Failures are documented (constant
  velocity, slow rotation, accelerometer bias step, vibration, temperature-like drift).
- **Monte Carlo:** with the oracle detector, conservative (full ANEES/dof 0.70). With the runtime detector, 8.4,
  dominated by runs whose vertical accelerometer bias reaches the norm threshold.
- **ALLAN 5 h:** 0.56 m and -0.05 deg.

**Found while evaluating:**

1. **No exit during smooth translation (synthetic 05).** A smooth horizontal acceleration changes |f| only by
   a^2/2g, so the norm and variance tests do not end STATIONARY. Fix: the exit-only `accel_change` test.
2. **Pooled-quantile thresholds 2.7x too large.** One development recording (CALS01ZNEG) contains a disturbance
   that dominated the pooled quantile. Fix: the median over recordings. This was a design iteration after a
   synthetic result; no evaluation recording was used.
3. **Lock-out after false ZUPTs (synthetic 16).** The gate rejected every later true ZUPT. Fix: divergence recovery
   after 1 s. Cost: 17b +3.8 m.
4. **Fixed `accel_change` reference splits long stops.** The reference is set at entry, so slow specific-force
   drift ends long stops: IMUSTATICV1 at 286.6 s, ALLAN 8 times in 5 h, each a 0.3 s gap. Open.
5. **Norm test compares |f| with g.** A vertical accelerometer bias above 0.042 m/s^2 hides every stop. Candidate:
   a startup-referenced norm. Open.

**Open:**

- the live runner is not hardware-validated, and the Pi timing is not measured;
- no moving-robot ground truth;
- the thresholds come from a quiet table and must be re-derived on robot data.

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
