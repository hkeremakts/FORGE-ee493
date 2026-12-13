# Baseline strapdown INS (stage S1)

Classical, unaided quaternion strapdown inertial navigation for RAPTOR's MPU6500. It takes the calibrated IMU stream
of `calibration/` and produces position, velocity and attitude at 100 Hz, plus an optional 15-state error
covariance. It is the reference every later stage (S2-S6 in [../../RESEARCH.md](../../RESEARCH.md)) must beat, and
it measures how fast IMU-only error grows on this sensor.

| Part | Status | Evidence |
|---|---|---|
| Mechanization, initialization, integrity policy | implemented | 20 synthetic scenarios, unit tests |
| 15-state error covariance (propagation only) | implemented | closed form vs. Riccati integration, analytic variance, Monte Carlo NEES |
| Offline replay of recordings | implemented | IMUSTATICV1, the 23 rotation recordings, live sessions |
| Live runner on the Raspberry Pi | **implemented but not hardware-validated** | simulated sensor only (`tests/test_ins_live.py`) |
| Pi processing time | **not measured** | PC numbers only (below); they do not describe the Pi |

What it is not: no ZUPT, ZARU, non-holonomic constraint, UWB/camera/wheel input, filter update, or any other aiding.
Nothing suppresses the drift: velocity is never reset at stops, z is never clamped, and the trajectory is never
clipped or bounded. On a consumer MEMS IMU, the drift of an unaided INS grows to kilometres within minutes. That
is the expected result, not a defect (see [Why the drift grows](#why-the-drift-grows)).

## Quick start

Windows PC (from the repository root):

```powershell
.\MehmetAliAkinci\raptor\IMU\scripts\ins.ps1 validate
.\MehmetAliAkinci\raptor\IMU\scripts\ins.ps1 replay IMUSTATICV1                 # profile B, covariance on
.\MehmetAliAkinci\raptor\IMU\scripts\ins.ps1 replay IMUSTATICV1 -Profile A -Covariance off
.\MehmetAliAkinci\raptor\IMU\scripts\ins.ps1 replay GZVALP90R2 -Profile C -AllowExperimental
.\MehmetAliAkinci\raptor\IMU\scripts\ins.ps1 synthetic                          # 20 scenarios, about 25 s
.\MehmetAliAkinci\raptor\IMU\scripts\ins.ps1 evaluate -AllowExperimental -Open  # full evaluation, about 2 min
.\MehmetAliAkinci\raptor\IMU\scripts\ins.ps1 benchmark                          # processing time on THIS PC
.\MehmetAliAkinci\raptor\IMU\scripts\ins.ps1 live-sim                           # live runner, simulated sensor
.\MehmetAliAkinci\raptor\IMU\scripts\ins.ps1 test
```

Equivalent module commands, run from `raptor/IMU` (any OS): `python -m algorithms.baseline_ins <command>`.
`python -m algorithms.baseline_ins --help` lists every option.

Raspberry Pi (from `~/raptor_imu`, after `scripts/deploy.ps1` from the PC):

```bash
./scripts/ins.sh validate
./scripts/ins.sh replay IMUSTATICV1 --covariance off        # needs the recording on the Pi
./scripts/ins.sh benchmark --no-covariance                   # Pi processing time (not yet measured)
./scripts/ins.sh live-sim --covariance off                   # simulated sensor, 45 s
./scripts/stop.sh                                            # the raw recorder must not be running
./scripts/ins.sh live --duration-s 600 --covariance off      # NOT hardware-validated; Ctrl-C stops cleanly
```

Before `live`: warm the sensor up for about 20 minutes and keep the robot **stationary** for the 30 s startup
window. The runner refuses to start while the raw recorder, `hw_check` or another reader holds the IMU (shared I2C
lock), and exits with code 2 if the startup window is rejected. Its output is `datasets/live_ins/<TAG>_<MODEL>_<time>/`
(not in Git): the raw samples in recorder format (replayable), `navigation.csv`, `metadata.json`, `events.log`,
`summary.json` (latency, output rate, health) and `checksums.sha256`. The live state is written once per second to
`run/ins_live.json` and, with `--udp HOST:PORT`, sent as 10 Hz JSON datagrams. To replay a session offline:
`python -m algorithms.baseline_ins replay datasets/live_ins/<session>`.

## Files

| File | Role | Dependencies |
|---|---|---|
| `quaternion.py` | Hamilton quaternions, exact exponential map, Euler ZYX, angle unwrapping | standard library |
| `mechanization.py` | attitude, velocity and position update of one step | standard library |
| `initialization.py` | stationary startup window: roll and pitch from gravity, yaw = 0 | standard library |
| `navigator.py` | `StrapdownNavigator` (integrity policy, status, outputs) and `NavigationPipeline` (raw -> calibrator -> navigator) | standard library |
| `covariance.py` | 15-state error covariance, exact discrete propagation | numpy |
| `state.py` | `NavStatus`, `Step`, `InsFlag`, `NavOutput`, CSV columns | standard library |
| `config.py` | strict loader of `configs/ins/baseline_ins.yaml` | PyYAML |
| `replay.py` | offline replay of a recording (raw folder protected, checksums verified before and after) | standard library |
| `live.py` | live runner on the Pi on top of `acquisition/` (no new driver) | standard library |
| `cli.py`, `__main__.py` | command line | standard library |

The evaluation is in `analysis/navigation_evaluation/`: synthetic suite (pure Python), metrics, figures, study,
benchmark. The trajectory generators are in `analysis/synthetic_motion.py`. Neither is imported by the runtime.

Runtime dependencies: navigation needs Python 3 and PyYAML only (the Pi has no numpy). Covariance needs numpy; the
pipeline refuses to start with `covariance=on` and no numpy. Navigation-only mode is the Pi default when numpy is
missing (`--covariance auto`). The live runner never imports matplotlib, pandas or scipy, and a test enforces this.

## Frames and conventions

| Item | Convention |
|---|---|
| Sensor frame S | MPU6500 axes as printed on the board (`sensor_raw` before calibration, `sensor_cal` after) |
| Body frame B | RAPTOR body, x forward, y left, z up (FLU, ROS REP 103) |
| Sensor to body | `v_B = R_body_sensor v_S`, from `calibration.frames.MountingTransform` (`configs/mounting/`). The default `assumed_identity` is an **assumption, not verified on the robot**. The calibrator applies it, so the navigator only sees body-frame data. |
| Navigation frame N | local level, right-handed, z **up**. The x/y heading is arbitrary, fixed at initialization (yaw = 0). The origin is the body position at the first navigation epoch. |
| Quaternion | Hamilton product, scalar first `(w, x, y, z)`, **active** rotation; `q = q_nav_body`, `v_N = R(q) v_B` |
| Attitude update | body-frame increment `q <- q (x) exp(theta)`, normalized every step |
| Gravity | `g_N = (0, 0, -9.80665) m/s^2`. The accelerometer measures specific force `f = a - g`, about `(0, 0, +9.81)` in N at rest. `a_N = R f_B + g_N` (one subtraction of gravity, never two). |
| Euler angles | Z-Y-X: `R = Rz(yaw) Ry(pitch) Rx(roll)`, the same convention as `calibration.frames.roll_pitch_from_gravity`. Roll and yaw are in (-180, 180] deg, pitch in [-90, 90] deg, and `yaw_unwrapped` is continuous. **For display, logging and evaluation only**: the navigation never uses them. They are singular at pitch = +-90 deg; the rotation-recording evaluation therefore uses a quaternion-based vertical rotation. |
| Time | `t_sensor_ns`: nominal sensor time base, 10 ms per sample, gaps estimated by the acquisition. `t_host_ns` is a FIFO read time and is never used as dt. |

Heading is **relative**: yaw = 0 at initialization by convention. The IMU cannot observe absolute heading (no
magnetometer, and the Earth rate is far below the gyro noise and bias).

## Mathematical model

Per integrated step k, with `dt = (t_sensor_ns[k] - t_sensor_ns[k-1]) / 1e9` and the calibrated body-frame rate `w`
and specific force `f`:

```
attitude   theta = (w[k-1] + w[k]) / 2 * dt                 midpoint (trapezoidal) rotation vector
           [+ (w[k-1] x w[k]) * dt^2 / 12]                  optional two-sample coning term (midpoint_coning)
           q[k]  = normalize(q[k-1] (x) exp(theta))         exp: exact; Taylor series below 1e-3 rad
gravity    a[k]  = R(q[k]) f[k] + g_N
velocity   v[k]  = v[k-1] + (a[k-1] + a[k]) / 2 * dt        trapezoidal
position   p[k]  = p[k-1] + (v[k-1] + v[k]) / 2 * dt        trapezoidal
```

- The exponential map is exact for any angle (no small-angle approximation in the update). The integration is
  exact for a constant rate and a constant acceleration, and second order for time-varying motion. The synthetic
  suite shows that halving dt divides the error by 4.00.
- Neglected and documented: Earth rotation (0.0042 deg/s, below the residual bias after the startup estimate),
  transport rate and Coriolis (local level frame, about 5 m operating radius, speeds below 1 m/s), lever arm, and
  the variation of g with position.
- Full 3D state: z, vertical velocity, roll and pitch are propagated exactly like the horizontal states.
- Gravity leakage: a tilt error `dtheta` projects gravity into the horizontal acceleration as `g * dtheta`. That is
  0.171 m/s^2 per degree, giving `g dtheta t^2 / 2` of position error (about 0.31 km after 60 s for a 1 deg tilt).
  A horizontal gyro bias `b` grows the tilt as `b t` and the position as `g b t^3 / 6`.

## Initialization

1. **Startup window** (30 s, robot stationary, before any navigation):
   - **Profiles B and C**: the window is the calibrator's own startup window (`calibration.startup`). It estimates
     the gyro bias (removed from every later sample) and checks stationarity: gyro and accelerometer spread,
     deviation, accelerometer norm, and gravity direction change.
   - **Profile A** (raw baseline): applies no correction. It runs the same estimator over its own 30 s window, with
     profile B's thresholds except a wider accelerometer-norm limit (1.2 m/s^2, because the raw accelerometer is
     uncalibrated). The window's gyro mean is **not** applied.
2. **Leveling.** The mean specific force of the window is rotated into the body frame and mapped onto +z of N, which
   gives roll and pitch (`calibration.frames.gravity_up_direction` and `roll_pitch_from_gravity`). Yaw is the
   configured value (0).
3. **First epoch.** The window-closing sample, if it is calibration-ready, is the first navigation epoch:
   `t = 0`, `p = 0`, `v = 0` (configurable for the synthetic constant-velocity case). Window samples are never
   integrated.
4. **Rejection.** If the window is rejected, the status is `init_failed`, there is no output, and the live runner
   exits with code 2. The robot must be kept still and the run started again. Of the 23 rotation recordings, 9
   are rejected this way because they were already moving in their first 30 s (see the report).

## Timestamps, integrity and status

| Event | Action | Status |
|---|---|---|
| Regular sample (dt = 10 ms) | integrated | `ok` |
| Duplicate, backward or irregular timestamp | skipped (state unchanged) | unchanged |
| Non-finite value, sample not calibration-ready | skipped | unchanged |
| Accelerometer saturated (`accel_saturation: skip_and_degrade`) | skipped; the next step is bridged | `degraded` |
| Step longer than one period and not over `max_integration_gap_s` (default 50 ms) | integrated with the true dt (linear interpolation across the gap) | `degraded` (latched) |
| Step over `max_integration_gap_s` | **not integrated**; the state is frozen | `invalid` |
| Gyroscope saturated (`gyro_saturation: invalidate`) | navigation stops: the rotation during saturation is unknowable | `invalid` |
| Every sample after `invalid` | output `step = halted` with the frozen state | `invalid` |

Recovery policy: `degraded` never returns to `ok`, and `invalid` never resumes. Later valid samples do **not**
restore the accuracy lost in a gap. The only way back is `NavigationPipeline.restart()`: a new stationary startup
window, a new calibrator session, a new segment and a new origin. Every output row carries `step`, `status`,
`segment`, the calibrator's quality flags and the INS flags (`InsFlag`: gap bridged, sample skipped, accelerometer
or gyroscope saturated, non-finite, timestamp invalid, gap too large, not ready, dt mismatch).

## Error covariance (15 states)

The error state is `dx = (dp, dv, dtheta, dbg, dba)`:
- `dtheta` is a nav-frame attitude error with `C_true = (I + [dtheta x]) C_est`;
- `dbg` and `dba` are the residual body-frame bias errors **after** calibration. The calibrator has already
  removed the startup gyro bias and the accelerometer bias; nothing is subtracted twice.

```
d(dp)/dt  = dv
d(dv)/dt  = -[f_N x] dtheta - C dba - C n_a          f_N = C f_B, C = R(q)
d(dth)/dt = -C dbg - C n_g
d(dbg)/dt = n_bg ,  d(dba)/dt = n_ba                  random walks
```

- **Discretization.** `F` is nilpotent (`F^4 = 0`), so `Phi = I + F dt + (F dt)^2/2 + (F dt)^3/6` is the exact
  matrix exponential. `Qd = sum_ij (F dt)^i Q (F dt)^jT dt / (i! j! (i+j+1))` is the exact Van Loan integral for
  `F` and `Q` constant over the step. Each step evaluates them at the mid-step attitude and the mean `f_N`.
  Tests check both against a fine Riccati integration.
- **Noise.** The values come from `calibration.NoiseModel` (`configs/noise/`):
  - white measurement noise: the Allan N of each axis (angle random walk and velocity random walk), as power
    spectral densities;
  - bias random walk: the provisional K upper bounds (`recommended`), **labelled provisional**, since K was not
    identifiable in the 5 h run;
  - the Allan bias instability B is **not** turned into a random-walk noise.

  The sensor-axis densities are rotated into the body frame by the mounting.
- **Initial covariance.** `p` = 0 (it defines the origin), yaw = 0 (it defines the heading reference) and
  `v` = 1 mm/s. Initial residual biases:
  - profiles B and C: the noise model's recommendations (2e-4 rad/s, 0.03 m/s^2);
  - profile A: datasheet tolerances (5 deg/s, 60 mg), because nothing is corrected.

  Leveling with a biased accelerometer tilts the estimate by `dtheta_h = (1/g) M C0 dba` (`M = [[0,-1,0],[1,0,0],
  [0,0,0]]`). P0 contains that correlation, so a stationary IMU is not predicted to drift from a bias that leveling
  has already absorbed. Leveling noise adds `max(std(f))/sqrt(n)/g` per tilt axis.
- **No measurement update** (S1 is unaided). P is symmetrized after every step; the largest asymmetry, the minimum
  eigenvalue and a positive-semidefinite check are reported (`health()`).
- **Validity.** The model is linear in the attitude error and is meaningful only while the attitude sigma stays
  within a few degrees. With profile B it reaches 7 deg after 570 s at rest. With profile A (5 deg/s bias sigma) it
  exceeds that within seconds, and the profile-A sigma values are then only an order-of-magnitude statement.
- **Cost.** About 120 us per step on the PC. It is optional (`covariance.enabled`, `--covariance off`) and
  separate from the mechanization: the navigation result is bit-identical with or without it.

## Configuration

`configs/ins/baseline_ins.yaml` (format `raptor-imu-ins-config/1`; unknown keys and invalid values are rejected):
`mechanization` (midpoint or midpoint_coning, gravity), `integrity` (maximum gap, saturation policy),
`initialization` (initial position, velocity and yaw; profile-A window settings), `covariance` (enable, noise model,
initial sigmas per profile status) and `output`. The configuration, the calibration profile with its SHA-256, the
mounting, the startup result, the noise model and the conventions are stored with every replay
(`navigation_metadata.json`) and every live session (`metadata.json`, `summary.json`).

## Outputs

`navigation.csv` (one row per sample once navigation has started):
- identity and time: `sample_id`, `t_sensor_ns`, `t_host_ns`, `elapsed_s`, `dt_s`;
- state: `step`, `status`, `segment`, position `px..pz` (m), velocity `vx..vz` (m/s), quaternion `qw..qz`,
  `roll/pitch/yaw_deg`, `yaw_unwrapped_deg`;
- inputs as used: calibrated rate `gx..gz` (rad/s) and specific force `fx..fz` (body, m/s^2);
- derived: specific force in N `fnx..fnz`, gravity-compensated acceleration `anx..anz`;
- flags: calibration flags, INS flags, calibration status;
- 15 one-sigma columns (empty without covariance).

Replay output goes to `datasets/processed/<recording>/baseline_ins/<profile>/`. It is never written inside a raw
folder, and the raw checksums are verified before and after.

## Evaluation results (2026-12-13)

Full report: [../../results/baseline_ins/report.md](../../results/baseline_ins/report.md) (generated, with figures).
Evidence classes are kept apart below.

**Synthetic (simulation), 20/20 scenarios pass.**
- Exact cases stay at round-off level: rest, constant acceleration or velocity, constant biases (at most 5e-10 m).
- Smooth motion is second order, with error ratio 100 Hz / 200 Hz = 4.00. At 100 Hz the worst case is the combined
  three-axis rotation with translation: 5.4e-4 m and 2.4e-4 deg.
- A 720 deg turn at 240 deg/s ends 1e-3 deg off at worst during the turn and unwraps to 720.0000 deg.
- Coning (10 deg half-angle, 1 rev/s): 0.071 deg after 10 s with the midpoint rule, and 0.036 deg with the coning
  term.
- Accelerometer bias: `b t^2 / 2` exactly. With the bias already present at leveling, the horizontal part is
  absorbed and only `|f| - g` integrates vertically.
- Gyro bias: the analytic `g (t/b - sin(bt)/b^2)` to 5e-5 relative.
- Noise: the Monte Carlo NEES is consistent.
- Gap, duplicate, backward-timestamp, non-finite and saturation cases follow the policy above.

**IMUSTATICV1 (measured, sensor at rest, 570.55 s of navigation after the 30 s window), profile B:**
- 57,056 epochs, status ok, no gap.
- Final position (-9.85, 18.30, -0.27) km: horizontal drift 20.8 km, vertical 273 m, final speed 122 m/s.
- Roll change -2.60 deg, pitch change -0.20 deg, relative yaw +3.42 deg.
- 3D orientation change 4.587688 deg. It equals the calibration study's independent numpy integration to 2e-12
  deg; the value is recomputed, not hard-coded.
- Gravity residual at the first epoch 0.019 m/s^2.
- The attitude-change term carries 100 % of the horizontal drift: a residual x-gyro rate of -0.0054 deg/s tilts
  gravity into y.
- Predicted 1-sigma horizontal 88 km, so the actual error is 0.06-0.46 sigma (the covariance is conservative).
- Profile C differs from B by below 1 %: its scale correction matters only in rotation.
- Profile A (raw) drifts 812 km horizontally, with 168 deg of orientation change: the uncorrected gyro bias is
  about 1.1 deg/s.

**Rotation recordings (measured, hand rotations):** 14 of 23 recordings start stationary and are navigated.
- At the end of the hand rotation the INS vertical rotation (profile B) agrees with the calibration study's
  independent projected-rate angle: median difference 0.03 deg, 12 of 14 recordings within 0.2 deg. The largest
  difference, 4.3 deg, is GXCALN02, a diagnostic recording with a saturated accelerometer sample and large
  transverse motion; the INS marks it degraded.
- Against the hand references (unquantified execution uncertainty) the error is mean 1.04 % and max 1.84 % with
  profile B. Profile C (experimental gyro scale) lowers the mean to 0.65 % (max 2.14 %).
- After the rotation, slow handling and residual bias add further rotation until the end of the recording. The
  report lists both values.

**Processing time (measured on the development PC only, Windows, Python 3.11, single thread, per sample including
calibration):**
- navigation only: mean 28 us, p95 33 us;
- with covariance: mean 151 us, p95 163 us.

These numbers do not describe the Raspberry Pi. Measure there with `./scripts/ins.sh benchmark --no-covariance`.

## Why the drift grows

An unaided INS integrates the rate once (attitude) and the specific force twice (position). Every error is
integrated with it:
- residual gyro bias gives attitude error growing as `t`, tilt-induced gravity leakage, and position error growing
  as `t^3`;
- residual accelerometer bias and leveling error grow the position as `t^2`;
- white noise produces random walks in angle, velocity, and integrated velocity.

On IMUSTATICV1 a residual rate of only 0.005 deg/s, 0.3 % of the raw MPU6500 bias, gives about 2.6 deg of tilt and
20 km of position error in 570 s. The covariance predicts growth of the same order.

**Numerical errors versus sensor-induced drift.** The synthetic suite feeds error-free measurements through the
identical pipeline. For the static case the numerical position error over 60 s is below 1e-9 m (scenarios 1 and 2),
against 6.6 m of measured drift on IMUSTATICV1 at 60 s and 20.8 km at 570 s. Even violent synthetic motion (fast
3D rotation with translation) stays at 5e-4 m over 10 s. The drift on real data is therefore sensor-induced
(bias residual, bias change, noise, misalignment), not an artefact of the integration scheme. Making the
integrator more accurate would not change the static result. Only additional information does: stationary updates
(S2), motion constraints (S3), learned or external aiding (S4-S6).

## Limitations

- **Not hardware-validated live.** The live runner has run only against the register-level simulated sensor.
  Pi CPU time, memory and real-time behaviour are not measured.
- **No dynamic dataset with ground truth.** The moving-robot accuracy of S1 is unknown (stage S7). Only a static
  recording and hand rotations were evaluated.
- **Mounting assumed.** The sensor-to-body mounting is assumed (identity), not measured. The lever arm is not
  applied.
- **Provisional noise parameters.** The bias random walk K values are provisional upper bounds; the covariance is
  conservative on IMUSTATICV1 and was not validated on motion data.
- **Linearized covariance.** It is meaningful only while the attitude error is small (a few degrees).
- **Euler angles singular.** The Euler outputs are singular at pitch +-90 deg (recordings with the sensor x axis
  up); the quaternion is not affected.
- **Neglected terms.** Earth rotation, Coriolis and transport rate are neglected (documented above).
- **Gyro saturation is terminal.** A saturated gyroscope stops the navigation, which is conservative. Fast robot
  rotations above 250 deg/s would end the run.

## Extension points for later stages (not active)

- `StrapdownNavigator._after_propagation(sample)` is empty in S1. A subclass can add stationary detection, ZUPT,
  ZARU or NHC measurement updates there.
- `NavState.bg_ins` and `ba_ins` hold residual bias estimates that an error-state filter can feed back. They are
  zero in S1.
- `ErrorStateCovariance` holds `P` and the `F`/`Q` model, so a filter only adds `H`, `R` and the update.
- `NavOutput` and the CSV columns are stable, so later stages produce comparable outputs. The common metrics are in
  `analysis/navigation_evaluation/metrics.py`.

The baseline must stay unchanged so that every later stage is compared against the same reference: later stages
subclass or wrap it, and do not edit it.

Stage S2 ([../zupt_zaru_ins/README.md](../zupt_zaru_ins/README.md)) uses these points, plus three small hooks added
for it on 2026-12-13 without changing any S1 result:

- `StrapdownNavigator.output_type`: the per-sample record class;
- `NavigationPipeline._make_navigator` / `output_header`: the navigator and the CSV header of a pipeline;
- `pipeline_factory` (and `algorithm`, the output folder name): optional arguments of `replay.replay` and
  `live.LiveRunner`, so S2 reuses the S1 replay and live runner.

The tests check that S2 in `--mode baseline` reproduces S1 bit for bit, on a synthetic scenario and on IMUSTATICV1.
