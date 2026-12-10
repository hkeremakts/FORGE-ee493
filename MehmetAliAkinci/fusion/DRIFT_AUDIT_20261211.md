# Lift / tilt drift audit — 2026-12-11

## Second pass (Claude Code, same day) — read this first

The text below the line is the first pass (Codex). Where they differ, this section is valid.

- **`tilt` is the default again; `strapdown` is experimental.** The stop jumps of 3-4 m therefore remain in the default mode.
- **Rest confirmation.** The first version dropped a confirmed rest at once after each recorded 90 deg turn (0 of 100 samples held), because the attitude error there shows 69-79 mg of horizontal acceleration. A confirmed rest now ends when the readings change from those at the confirmation. At the end of lturn r1/r2 it now holds 149/149 and 131/131 samples; lturn r3 and rotate360 r1 end it, and the old detector also sees motion there.
- **Clipping.** One clipped accelerometer sample no longer stops the estimate: the reading is used and the EKF velocity uncertainty grows by `ekf.clipped_accel_sigma` (20 m/s^2, an initial assumption) times dt. Clipping for more than 50 ms, a clipped gyro, a gap or an invalid sample still needs a restart. `live.py` keeps recording after such a fault. With `tilt` the clipped reading is integrated as before, but the page now warns.
- **Why strapdown drifts in turns.** In all six turn runs the gyro's turn axis and the accelerometer's "up" differ in the same direction, by about 2.2-3.6 deg. Automatic rest updates and a level-start offset did not remove the error (lturn still 27-37 m). Taking the difference as accelerometer offset from the **other** rotate360 runs (held out) did reduce it:

| Run | tilt causal (m) | tilt stop-corrected (m) | strapdown, no offset (m) | strapdown, held-out spin offset (m) |
|---|---:|---:|---:|---:|
| straight r1 / r2 / r3 | 0.358 / 0.159 / 0.224 | 0.122 / 0.072 / 0.194 | 0.457 / 0.240 / 1.957 | 0.435 / 0.270 / 2.463 |
| lturn r1 / r2 / r3 | 0.332 / 0.823 / 1.044 | 0.132 / 0.171 / 0.258 | 44.5 / 62.3 / 82.4 | 9.3 / 6.3 / 8.7 |
| rotate360 r1 / r2 / r3 | 19.279 / 0.685 / 0.432 | 2.229 / 0.065 / 0.637 | 85.6 / 15.7 / 37.2 | 12.0 / 4.1 / 4.4 |

  Replay of hardware recordings against the measured end positions; strapdown ran without any rest confirmation. `tilt` stays better in every run.
- **Still a hypothesis:** whether that difference is an accelerometer offset or a skewed gyro axis. A gyro-free check (change of the acceleration norm between rest poses) was inconclusive (b_x estimates of 3 to 63 mg). The three spins differ by 23 mg, so floor slope matters too. Six faces (`calibrate_faces.py`) would decide it.
- **The spin offset does not help the lift and tilt sessions:** end distance 7.04 -> 7.05 m (lift) and 75.5 -> 106.7 m (tilt, now computed to the end at 58.18 s). No position truth exists there.
- Not done: the new page controls were not tried in a real browser; no Pi run; no six-face data.

Reproduce: `python -m fusion.diagnose_drift --out fusion/analysis/NEW --campaign imu_odometry/data` (variants `new_spin_offset`, `strapdown_spin_offset`).

---


This is a correctness and fault-reporting revision, **not a demonstrated position-accuracy upgrade**.
The new uncalibrated causal solution drifts substantially more on the supplied recordings and on the
older turn campaign. It preserves observable motion instead of silently declaring a quiet IMU stationary.
Independent accelerometer calibration and new physical validation are still required. No Pi access,
deployment, sensor reconfiguration or new hardware experiment was performed in this work.

## Evidence and reproduction

Existing hardware recordings, preserved byte-for-byte:

- `data/sessions/imu_test_r1_20261210_234806`: operator-described approximately level lift/lower.
- `data/sessions/imu_test2_r1_20261210_234913`: operator-described tilt test.

Both session metadata identify MPU6500, WHO_AM_I `0x70`, accelerometer +/-2 g, gyro +/-250 deg/s,
CONFIG/ACCEL_CONFIG2 readback `0x03`, 100 Hz, 5 s / 500 calibration samples, calibration_still=true.
They identify clean deployed Git commit `f97e5896490f26f8b96bc1e3c463e8c12028fac2`, software 0.1.0,
source digest `25d830f1c0b473e8`, Python 3.14.4 on Linux. Although initial params say use_uwb=true,
the recorded time-zero control disables it. There are no UWB fixes or accepted fusion position updates.
The current PC is Python 3.11.4. There is no endpoint or trajectory ground truth in either session.

Before changes, original replay reproduced all output structures and numerical results. Maximum absolute
numeric differences over **all** fields are 2.58e-14 and 3.56e-13, respectively; exact text comparison
first differs at calibration standard deviations. The different Python/platform floating arithmetic is
consistent with these differences. This is numerical equivalence, not byte-identical output.

Reproduction from `MehmetAliAkinci/` (choose a fresh output directory):

```powershell
python -m fusion.diagnose_drift --out fusion/analysis/my_audit --plot --campaign imu_odometry/data
python -m unittest discover -s imu_odometry -p "test_*.py" -q
python -m unittest discover -s fusion/tests -t . -q
python -m unittest discover -s tools -p "test_*.py" -q
```

The audit uses each session's recorded configuration for `old`, changes only turn_rate for
`old_no_turn_hold`, and changes only algorithm to `strapdown` for `new`. New bias/scale defaults
are zero/unit, **not measured calibration**. It creates per-sample recomputed JSONL, output JSONL,
SHA-256 manifests, compact summaries and optional time plots. It refuses to reuse an output directory.
Raw readings in these traces come from the recording; attitude, acceleration after gravity removal,
velocity, calm/still, covariance, gains and innovations are **recomputed**, not separately measured.
Per-sample datasets remain local in ignored `fusion/analysis/`; compact results are in this document.
The inspected final local artifacts are in `analysis/20261211_release/`.

## Confirmed findings

1. **Two separate position corrections.** IMU map/output x/y used retrospective cx/cy. `both`
   applies rewind plus `-v*T/2` to the long preceding motion interval. Lift stop at 27.857035 s:
   dx=+1.5130, dy=-3.0755 m, pre-reset speed 0.71774 m/s. Tilt stop at 39.904349 s:
   dx=+2.0772, dy=-3.3471 m. This exactly explains the IMU jumps, without a timestamp gap.
   IMU position is never fed to the EKF as a measurement.
2. **The EKF jump is a velocity update through cross covariance.** At those events its zero-velocity
   innovations are (+0.32065,-0.64452) and (+0.23817,-0.36638) m/s. Position-gain diagonal values
   are (4.94308,4.94439) and (9.15849,9.15940) s. NIS is 0.58170 and 0.11576. Thus even a 99.9%
   two-dimensional NIS gate (13.82) accepts them. Zeroing cross covariance would conceal a legitimate
   conditional Kalman update. The unsupported assumption is the **zero-velocity measurement**;
   calm accelerometer/gyro data do not prove it. The noise model also treats residual acceleration as
   white, while persistent bias and attitude error are absent from the state and its uncertainty.
3. **A real clipped accelerometer sample.** At 39.074356 s in the tilt recording, az is exactly
   `32767/16384 = 1.99993896484375 g`; simultaneous ax=-0.318909 g and gx=-62.9771 deg/s.
   At least one component has reached its ADC rail. The missing acceleration cannot be recovered
   by integrating this clipped value. Old processing continued; new processing requires restart.
   This precedes the largest stop correction, but does not explain all earlier drift.
4. **No evidence for large timing gaps or duplicated reads here.** Lift has 3160 samples, dt
   3.165..16.810 ms; tilt 5819, dt 5.868..11.545 ms. Neither has nonpositive dt or repeated complete
   six-axis readings. Peak absolute gyro components: 26.183 / 65.527 deg/s, below gyro rails.
   Acceleration-norm ranges: 0.8966..1.2475 / 0.9475..2.0255 g. A low-frequency alias or unequal
   internal filter delays cannot be ruled out from 100 Hz logs.
5. **Unidentifiable initial tilt/bias split.** Old calibration subtracts (mean_ax,mean_ay,mean_az-1)
   and starts with an identity quaternion. Horizontal means are (-39.32,+31.97) and
   (-44.71,+23.14) mg. That assumes a level start, not an independently measured three-axis bias.
   New initialization aligns the bias/scale-corrected gravity vector; without independent calibration
   this is also conditional, not proof of the true attitude. The two choices must not be presented
   as measured bias estimates. Multi-pose data are needed to distinguish the alternatives.
6. **Three-dimensional motion assumptions in the old code.** The turn hold removes roll/pitch gyro
   components during detected yaw turns. Setting turn_rate=0 produces identical results on these
   two records, so it is **not their demonstrated cause**. Independently generated mixed-axis
   rotations test the corrected propagation. Fusion also projected angular rate onto world Z;
   that is not Euler yaw rate during roll/pitch motion. The new path uses the Euler kinematics.

Sensor-to-body mapping is identity in both sessions. Existing mapping code accepts only proper
right-handed rotations. Quaternions rotate body to world; body gyro increments right-multiply;
gravity is removed after the complete 3D rotation, then horizontal components are retained.
Conversions in the driver (16384 counts/g, 131 counts/(deg/s)) and estimators (g to m/s2,
deg/s to rad/s) agree with the configured ranges. No sensor Z component is discarded before rotation.

**Still hypotheses:** actual initial tilt versus bias, temperature drift, mechanical movement of the
mount, accelerometer/gyro filter phase mismatch and aliased vibration. No independent attitude or
trajectory reference exists to assign their individual contributions. The recorded clipping and the
implemented corrections are confirmed; these hypotheses are not.

## New algorithm and quality contract

- Default `strapdown` uses separately supplied body-frame `imu.accel_bias_g` and `imu.accel_scale`.
  It aligns initial gravity without inventing three accelerometer offsets. All three gyro axes propagate
  orientation. Moving accelerometer readings do not pull attitude toward dynamic acceleration; no turn
  hold or one-second horizontal-gate bypass is used. Historical `tilt` and `yaw` remain explicit replay options.
- Calibration validates all three gyro spreads, finite samples, time continuity, sensor rails and a
  gravity-compatible mean norm. Failed calibration refuses initialization. Constant slow rotation or
  constant acceleration during calibration is still ambiguous: the operator must actually hold still.
  Increasing calibration duration does not resolve that ambiguity.
- `calm`/`quiet_candidate` describes the inertial data. It never independently authorizes ZUPT.
  Calibration rest does not imply rest once calibration ends. In the advanced panel the operator can
  confirm physical rest or revoke it; the control is logged and replayed. Quiet-data checks remain
  necessary and revoke the confirmation on detected motion. **Revoke before moving**, since a slow
  launch can stay below detector thresholds. No encoder/camera/UWB data are inserted into IMU-only.
- Live IMU x/y are causal. Retrospective cx/cy remain separately named diagnostics; `both` is still
  available under explicit rest and still assumes a constant world-frame residual over the segment.
  It is not a validated historical trajectory reconstruction. No coordinate clipping, visual smoothing,
  velocity leakage or covariance deletion was added.
- Fusion keeps cross covariance and Joseph updates. Operator-confirmed ZUPT logs its innovation,
  innovation covariance, gain, NIS and position correction. A NIS above 13.82 rejects it and requires
  fusion restart; that threshold assumes a correct Gaussian covariance and is not proof of rest.
- Nonfinite samples, configured integration gaps (>50 ms by default), and rail saturation interrupt
  the new solution until explicit restart. Raw acquisition and UWB-only continue. Post-fault values
  are not valid endpoint estimates. A nonvertical body heading is required for the planar output.
- IMU is `DEGRADED` / unbounded dead reckoning. Fusion without UWB remains `DEGRADED`; even with
  UWB it reports the conditional-attitude limitation. Displayed EKF sigma is explicitly conditional
  on the attitude/bias inputs, not a calibrated total uncertainty. This change does not turn the
  six-state filter into an attitude/bias error-state filter.

These choices fix unsafe inference and frame propagation, but intentionally expose drift that the old
heuristic suppressed. They are not evidence that the new uncalibrated position is better.

## Same-record replay results (not position accuracy)

Maximum step is between recorded output times (approximately 50–60 ms), not between every IMU sample.
Origin distances are displacement estimates, **not RMSE or measured error**. No new operator rest
events were fabricated for either replay.

| Record / estimator | Old max step (m), time (s) | New max step (m), time (s) | Old end XY (m) | New end XY (m) |
|---|---:|---:|---|---|
| Lift / IMU | 3.39894, 27.86699 | 0.04443, 31.58709 | (0.37982,-0.66942) retrospective | (5.83876,3.92594) causal |
| Lift / fused | 3.52392, 27.86699 | 0.04443, 31.58709 | (0.43982,-0.76927) | (5.83896,3.92558) |
| Tilt / IMU | 3.92627, 39.92432 | 0.16045, 38.85435 **before fault** | (0.92621,-1.67062) retrospective | **Unavailable: saturation at 39.07436 s** |
| Tilt / fused | 3.98549, 39.92432 | 0.16046, 38.85435 **before fault** | (1.01316,-1.72828) | **Unavailable: saturation at 39.07436 s** |

Lift old causal endpoint is (-1.13320,+2.40608), distance 2.660 m; old retrospective distance 0.770 m.
New causal distance is 7.036 m, a clear increase. Old speed resets to zero; new final speed is 0.7416 m/s
and continues integration during operator-described rest because rest was not independently confirmed
in the log. Fused end distance increases 0.886 -> 7.036 m; conditional per-axis sigma about 2.698 -> 23.753 m.
Full-rate maximum IMU causal step is 0.007209 -> 0.007490 m: removing a retrospective jump does not remove
integration drift. Maximum recomputed |roll|/|pitch| changes 2.281/3.459 -> 4.207/4.624 deg; neither is
measured attitude truth. Initial attitudes use different bias/tilt assumptions.

Tilt old causal endpoint is (-1.93828,+1.22300), distance 2.292 m; old retrospective distance 1.910 m.
New last recorded **pre-fault** XY is (-11.99995,-26.12704), distance 28.751 m, speed 2.666 m/s;
fused (-12.00286,-26.12629), conditional sigma about 34.46/34.40 m. Last integrated sample is 39.06438 s;
there is no valid new state at the 58.18433 s end. Old maximum |roll|/|pitch| is 30.972/5.266 deg;
new pre-fault maximum 32.029/3.705 deg. The shorter new interval makes its maximum step **not a fair
full-duration improvement claim**. Both old and new positions are unreliable without better calibration.

## Older horizontal campaign (replay; measured endpoint metadata)

All 12 top-level CSV runs were read without modifying them. The three static runs lack measured
endpoints, so no position error is computed. For the nine motion runs below, the errors use their
existing measured x/y metadata, not nominal targets. The full-time causal comparison worsens in all nine.
No thresholds or offsets were tuned to either campaign.

| Run | Old causal error (m) | Old retrospective error (m) | New causal error (m) |
|---|---:|---:|---:|
| straight r1 | 0.358 | 0.122 | 0.457 |
| straight r2 | 0.159 | 0.072 | 0.240 |
| straight r3 | 0.224 | 0.194 | 1.957 |
| lturn r1 | 0.332 | 0.132 | 44.518 |
| lturn r2 | 0.823 | 0.171 | 62.279 |
| lturn r3 | 1.044 | 0.258 | 82.416 |
| rotate360 r1 | 19.279 | 2.229 | 85.639 |
| rotate360 r2 | 0.685 | 0.065 | 15.727 |
| rotate360 r3 | 0.432 | 0.637 | 37.215 |

These regressions prohibit calling this release a general odometry-accuracy improvement. A zero-bias
prior interpreted as gravity direction is inadequate for this uncalibrated device during turns. Removing
unsupported rest updates also exposes continued velocity error. A calibrated repeat is necessary.

## Synthetic and software validation

`imu_odometry/test_strapdown.py` builds sensor force as R^T(a_world+g) and body angular rates from
independent analytic rotation matrices/Euler derivatives, without calling the estimator quaternion
functions or the old simulator. Cases cover stationary tilted sensor with independently specified bias,
simultaneous roll/pitch/yaw, vertical lift at an initial tilt, weak 0.05 m/s2 acceleration, 4 s constant
speed, braking/stopping, tilt plus horizontal/vertical acceleration, alternating vibration and an impulse,
nonfinite/duplicate/gapped/clipped samples, all-axis calibration movement, explicit rest and six-face
calibration. A 0.6 m horizontal path must be recovered; suppressing all movement cannot pass.
An initially unknown constant velocity remains explicitly unobservable despite quiet inputs.

Fusion tests cover covariance-preserving ZUPT, inconsistent ZUPT rejection, logged operator controls,
causal versus retrospective output, rail faults stopping both estimators, UWB/IMU-only independence,
and Euler heading-rate kinematics. Existing historical tilt/yaw tests explicitly select those algorithms.
Initial broad runs exposed expected contract changes and one fake-thread timing failure under concurrent
load; the isolated station case passed. Final validation results are recorded in LOG.md. No test here
establishes hardware accuracy or noise calibration.

## Physical next step and startup

Do not run a second sensor reader. Finish any active recording normally first. On the PC, from
`MehmetAliAkinci/`, the new-version diagnostic launch is:

```powershell
.\fusion\fusion_live.ps1 -Set @('imu.algorithm=strapdown','ekf.use_uwb=false')
```

This is the normal launcher which deploys when started; it was **not executed against the Pi here**.
Verify the page/software stamp reports 0.2.0 and the expected Git commit before collecting evidence.
Use the existing logger's “record without starting” mode for six stationary faces, with physical body
+x, -x, +y, -y, +z, -z pointing upward in turn. Set the matching marker (`+x`, etc.) only after setting
each face down, then leave it still for at least 4 s. Keep the mounting/axes consistent. This is a
calibration experiment, not a localization accuracy test; no second IMU program or range change is needed.

After fetching that completed session, fit without touching it:

```powershell
python imu_odometry/calibrate_faces.py --session fusion/data/sessions/YOUR_SIX_FACE_SESSION
```

It uses 0.8–3.8 s after each unique marker, rejects poor spread/gaps/alignment, and prints JSON
`imu.accel_bias_g` / `imu.accel_scale`. Copy these **measured fitted values**, not example constants,
into the launcher's `-Set` array as `imu.accel_bias_g=[...]` and `imu.accel_scale=[...]`.
This diagonal six-face model assumes independently aligned faces; it does not estimate axis
nonorthogonality or certify placement. Verify residuals on additional held-out tilted poses.

Then record, with a rigid mount and measured references: 10 s rest; lift/lower without horizontal
translation; roll/pitch at fixed position; a measured 1 m horizontal move with an extended cruise;
the same move on a small incline; stop and wait 10 s. Repeat at least three times. Record face/position
reference uncertainty and video/timestamps if available. Before motion revoke the advanced-panel rest
confirmation; after the actual stop, mark the instant and confirm rest separately. Compare pre- and
post-confirmation results, causal and retrospective positions, UWB-off and UWB-on modes separately.
If any rail or timing fault occurs, keep the recording, restart the estimator at a known pose and report
the interrupted trial. Do not silently change the sensor range to salvage a result.

Without UWB/encoder, initial position and velocity and absolute yaw are not observable; accelerometer
bias and gravity direction are confounded in a single static pose. Gyro bias drift, gravity leakage and
acceleration integration remain unbounded. External position/velocity information or a validated full
error-state model is needed for reliable long-term navigation. The present revision does not promise it.

Background: [Woodman, Cambridge TR-696](https://www.cl.cam.ac.uk/techreports/UCAM-CL-TR-696.pdf)
describes inertial error propagation; [Kok et al.](https://arxiv.org/abs/1704.06053) discuss inertial
position/orientation estimation and drift. Hardware identity/range context:
[TDK MPU-6500](https://www.invensense.tdk.com/en-us/products/inertial-sensors/mpu-6500).
These sources support the physical context, not measured performance claims for this robot.
