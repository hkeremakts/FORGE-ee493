# final_fusion - simple IMU dead reckoning + UWB, 2-D Kalman filter

Updated 2026-12-14. Record `maa-2026-12-14-final-fusion`. **Not run on hardware yet**: tested offline with
SIMULATED sensors and with the real static IMU recordings in `Imu_locations/datasets/`.

A small, self-contained alternative to the S1-S6 / `fusion/uwb_ins` stack, for getting a working fused position fast.
It does not import anything from `raptor/IMU` or `fusion/`.

- **UWB**: the existing live map's estimator (`raptor/UWB/livemap`: packet parsing, range calibration, solver,
  anchor checks), imported unchanged.
- **IMU** (`imu_estimator.py`, written from scratch, pure Python): MPU6500 through the existing
  `Imu_locations/imu_driver.py` (100 Hz, +-2 g, +-250 deg/s, DLPF 3, register watchdog) and its I2C lock.
  - 5-sample Hampel filter on the raw counts (single-sample spikes are replaced by the median; 20 ms delay).
  - 3 s start calibration at rest: median gyro bias, median gravity vector, **measured** gravity norm g0
    (the real board reads about 10.41 m/s^2, not 9.81), robust (median/MAD) stillness thresholds; restarts if it
    sees motion.
  - Stillness: 0.25 s window, |a| compared with g0 (not 9.81) and gyro rate vs the calibrated thresholds, held 0.3 s.
  - While still: ZUPT (velocity = 0), ZARU (gyro bias tracks), gravity vector tracks.
  - Heading = integrated gyro rate about the measured "up" axis. Robot forward axis = `imu.forward_axis`
    (default `+x` of the chip), projected on the horizontal plane.
  - Velocity / position from horizontal acceleration (gravity removed), small dead band, speed limit.
  - Chip reset: samples with |a| far from g0 (e.g. all zeros) are dropped; the driver's `register_changed` /
    `reconfigured` events are shown as warnings and samples in its re-initialisation window are skipped.
- **Fusion** (`kf2d.py`, `engine.py`): state x, y, vx, vy. IMU acceleration (rotated with the fused heading) is the
  control input; UWB FIX / DEGRADED positions are updates with a chi^2 gate (re-initialise after 5 rejects in a row);
  ZUPT is a gated zero-velocity update, vetoed when the UWB track is moving. Heading is corrected slowly from the
  UWB track while driving straight. Without UWB the filter coasts on the IMU: status DEGRADED after 1 s,
  NO_FIX after 5 s, velocity decays.
- **Map**: the existing live map page, same address style. UWB **orange**, IMU-only **blue**, fused **green**.
  Warnings (calibration, IMU link, coasting, chip reset, SİMÜLE) are shown in the page's warning list.

## Run on the Pi (one command, from the PC)

Stop the old live map first if it is running (`raptor\UWB\live_map.ps1 -Stop`). Then, from
`MehmetAliAkinci\final_fusion` in PowerShell:

```powershell
.\final_fusion.ps1
```

It copies final_fusion, the UWB code, the calibration and `raptor/UWB/config/arena_live.yaml` to
`~/raptor/final_fusion` on the Pi (Tailscale address 100.67.246.121, key `~\.ssh\raptor_logger`), starts it and
prints the page address (`http://100.67.246.121:8095/`). **Keep the robot still for the first 3 seconds.**
Ctrl+C stops it. Options: `-Yaw0 90` (start heading, below), `-Config arena_calibrated.yaml`, `-NoImu`,
`-Set 'imu.forward_axis=-y'`, `-Doctor` (check only), `-Stop`.

Directly on the Pi (same folder layout):

```bash
cd ~/raptor/final_fusion
python3 -m final_fusion doctor                       # pyserial, smbus, serial port, /dev/i2c-1, arena, other readers
python3 -m final_fusion live --host 0.0.0.0 --yaw0 0  # page on http://<pi>:8095/
```

Pi packages: `python3-yaml`, `python3-serial`, `python3-smbus` (the same ones the live map and the IMU recorder use).
If one is missing, live mode still starts with the other sensor and says so.

Start heading `--yaw0`: degrees, 0 = the robot's forward axis along the arena +x, counter-clockwise positive.
If it is wrong, the fused heading is corrected from the UWB track after some straight driving (about 30 deg
recovered in simulation); the IMU-only (blue) track keeps the wrong heading.

Each live run is recorded in `final_fusion/data/sessions/<time>_<label>/` (`meta.json`, `arena.yaml`, `inputs.jsonl`
with raw IMU counts, raw UWB packets and IMU events, `uwb_serial_raw.log`); `--no-record` turns it off.

## Replay and simulation (PC or Pi, no hardware)

From `MehmetAliAkinci/`:

```bash
python -m final_fusion replay final_fusion/data/sessions/<session>          # page at http://127.0.0.1:8095/
python -m final_fusion replay final_fusion/data/sessions/<session> --fast   # summary as JSON
python -m final_fusion replay Imu_locations/datasets/20261214_191649_static_10min --fast   # IMU-only recording
python -m final_fusion sim                     # SİMÜLE: synthetic robot, labelled on the page
python -m final_fusion sim --fast --seed 2     # errors against the true path
python -m final_fusion sim --fast --dropout 30 34 --reset-at 50 --yaw0 30
```

Every setting is in `config.py` and can be changed with `--set section.name=value` (e.g. `--set kf.accel_sigma=0.8`).

## Tests

```bash
python -m unittest discover -s final_fusion/tests -t .    # from MehmetAliAkinci/, 17 tests, ~6 s
```

## Results (2026-12-14, offline)

SIMULATED (square path in `arena_demo.yaml`, 2 laps, real UWB solver on synthetic packets with 5 cm noise and 2 %
NLOS outliers, synthetic MPU6500 counts with bias, tilt, scale error, vibration and spikes), position RMS, seeds 1-3:

| case | UWB only | IMU only | fused |
|---|---|---|---|
| nominal | 0.078-0.090 m | about 1.2 m | 0.022-0.024 m |
| start heading 30 deg wrong | same | large | about 0.025 m |
| UWB dropout 30-34 s + chip reset at 50 s | same | large | 0.046-0.056 m (max 0.45-0.6 m in the dropout) |
| no vibration while driving (worst case) | 0.078-0.090 m | - | 0.113-0.118 m |

REAL static recordings (Pi, MPU6500, desk, 600 s and 2 x 60 s, IMU only): position drift 0.0 m, heading drift 0.0 deg,
measured g0 10.40-10.41 m/s^2, 1144 spikes replaced in 600 s. There is no real recording with motion or with UWB.

## Known limits

- Not run on the Pi or on a moving robot. The real data are static only.
- `arena_live.yaml` in the repo has only A1 measured (A2-A4 TODO), so UWB gives NO FIX until the anchors are filled in
  (on the page or in the file).
- No lever arm between the UWB tag and the IMU; UWB latency is ignored (fixes are used at arrival time).
- IMU-only position drifts quickly once the robot moves (no wheel odometry, no NHC); it is a coasting aid for short
  UWB gaps, not a navigation solution on its own.
- Smooth constant-speed motion without vibration looks "still" to the IMU; the UWB veto and the ZUPT gate stop most
  harm, but fused accuracy is then worse than UWB alone in simulation (last table row).
- Heading needs a correct `--yaw0` or some straight driving with UWB; turning in place is not corrected by UWB.
- The 2-D filter assumes a flat floor.
