# NHC-aided error-state INS (IMU stage S3)

Non-holonomic constraint (NHC) aiding for RAPTOR's differential-drive robot, added to the S2 ZUPT/ZARU error-state
Kalman filter. Status: **software-complete on synthetic data and the existing static/hand-rotation recordings;
not validated on a moving robot; not measured on the Raspberry Pi.** Configuration status `candidate`.

Evaluation report: [`results/nhc_ins/report.md`](../../results/nhc_ins/report.md) (numbers in `summary.json`).
Development history: [`HANDOFF.md`](HANDOFF.md) (S3.1 core, S3.2 completion).

## Pipeline

```
RawImuSample -> calibration.ImuCalibrator (profile B) -> NhcNavigator -> NhcNavOutput
                                                         | S1 strapdown propagation + 15-state covariance (inherited)
                                                         | S2 detector -> ZUPT / ZARU (inherited; speed guard in NHC modes)
                                                         | S3 NHC: schedule + validity -> Kalman update -> injection -> P reset
```

`NhcNavigator` subclasses the S2 `AidedNavigator` and extends its `_aid()` hook. The update goes through the S2
`ErrorStateUpdater` (Joseph form, chi-square gate, Schmidt consider states). Injection and covariance reset are
the S2 ones. Profile B is the default calibration; profile C stays experimental.

## Mathematics

Frames: navigation N (z up); body B = vehicle frame, x forward, y left, z up (through the S1 mounting transform).
Error state (S1/S2): `dx = [dp, dv, dtheta, dbg, dba]`, global attitude error `C_true = (I + [dtheta x]) C`.

Constraint-point body velocity, with lever arm `l_B` (constraint point relative to the IMU, body frame):

```
v_c = C^T v_N + w_B x l_B,      w_B = w_cal - bg_ins
H   = [ 0 | C^T | C^T [v_N x] | [l x] | 0 ]          (rows: enabled axes of {y lateral, z vertical})
z = 0,  r = -v_c[A],  R = R_c + ([l x] Sg/dt [l x]^T)[A, A]
```

The forward component x is never measured. Velocity, height, position and yaw are never written directly: every
correction is `dx = K r`. The Jacobian is checked against central finite differences (`tests/test_nhc_ins.py`).

Gate: chi-square quantile of probability 0.9999 for the measurement dimension (1 dof 15.14, 2 dof 18.42).

## Modes

`nhc`, `nhc_zupt`, `nhc_zaru`, `nhc_zupt_zaru` (default). The S2 modes `baseline`, `zupt`, `zaru`, `combined` run
with NHC off; their output equals the S2 output row for row (tested), and `baseline` equals S1.

## Configuration (`configs/ins/nhc_ins.yaml`, v0.4.0)

| key | value | origin |
|---|---|---|
| `nhc.lateral/vertical.sigma_m_s` | 0.02 | tuned, development seeds (beats 0.05 by > 5 %) |
| `nhc.correlation_time_s` | 0.1 (no R inflation at 10 Hz) | tuned (design value kept) |
| `nhc.update_interval_s` | 0.1 | design |
| `nhc.gate_probability` | 0.9999 | design |
| `nhc.lever_arm_m` | [0, 0, 0] | **unverified assumption**; measure on the robot |
| `nhc.schedule` | `defer_to_zupt` | design; `always` is an ablation |
| `nhc.validity.max_yaw_rate_deg_s` | off | tuned (the check only removed valid epochs) |
| `nhc.validity.max_roll_pitch_rate_deg_s` | 20 | not tuned (no tilting data) |
| `nhc.validity.max_accel_norm_deviation_m_s2` | 0.5 | tuned (rejects bumps, scenario V3) |
| `nhc.validity.holdoff_s` | 0 | tuned (0.3 s equal, 1 s worse) |
| `nhc.adaptive.enabled` | false | optional; see below |
| `zupt.speed_guard_m_s` | 0.2 | tuned (constant-velocity ambiguity) |
| `zupt.speed_guard_max_s` | 10 | tuned with a real-data rest constraint |
| `zupt.recovery_after_s` | 1.0 | S2 value kept |

Tuning rule: geometric mean over the 8 development scenarios of horizontal RMSE relative to S2 `combined`, among
candidates not worse than S2 on any scenario; the configured value is kept unless a candidate improves the
criterion by more than 5 %. Evaluation seeds never enter a tuning decision.

## ZUPT policy in the NHC modes

An IMU-only detector cannot tell a constant-velocity cruise from rest. With the S2 policy a false stop either
passes the gate (the forward-velocity variance is large between stops) or is forced by the 1 s divergence
recovery, and a moving robot is frozen. In the NHC modes a due ZUPT is skipped while the filter's own speed
`|v_N| > 0.2 m/s` (NHC keeps the lateral and vertical velocity honest, so this speed is meaningful). The guard
releases after 10 s of continuous STATIONARY, so a true stop with a large velocity error is not locked out.

Evidence: without the release, hand-rotation recordings ended at rest with an estimated speed of 6 - 19 m/s; with
it the development rotation recordings end below 0.007 m/s. Remaining cost: a cruise slower than 0.2 m/s (17c
creep) is still frozen, and a false stop longer than 10 s (17b) is frozen after the release.

## Optional parts (implemented, not enabled by default)

- **Adaptive NHC covariance** (`nhc.adaptive`): causal innovation-based covariance matching, per axis
  `R_i = clip(mean(r_i^2 - (H P H^T)_ii), R0_i, max_scale R0_i)` over the last N innovations, applied to the next
  epoch only. Scenario geometric-mean RMSE 0.92 x the constant model, worst 1.15 x; Monte Carlo identical (the
  bound never triggers when NHC holds). Kept off: not a consistent gain.
- **Detector refinements** (S2 detector, keys default off): `norm_reference: startup` compares |f| with its
  startup-window mean instead of g; `reference_tau_s` / `reference_max_drift_m_s2` let the `accel_change`
  reference follow slow drift with a bounded total change. On a static scale error they remove the missed stops
  (synthetic D1: RMSE 10.5 m to 0.001 m) and cut IMUSTATICV1 exits from 2 to 1, but on the development seeds they
  added 4.4 s of false stationary time, so the pre-declared rule (<= 1 s) rejects them as default.
- **Validity hold-off** (`nhc.validity.holdoff_s`): hysteresis after a failed check. No gain on the development
  seeds.

## Results (summary; full tables in the report)

Simulation, 8 evaluation scenarios (seed base 2026121600), horizontal RMSE in m:

| scenario | S1 baseline | S2 combined | NHC only | NHC+ZUPT+ZARU |
|---|---|---|---|---|
| C1 square with stops | 5.05 | 3.22 | 0.50 | 0.04 |
| C2 continuous curves | 4.21 | 3.78 | 0.05 | 0.09 |
| C3 pivot with lever arm | 2.69 | 1.50 | 0.29 | 0.03 |
| V1 skid in fast turns | 4.16 | 4.07 | 27.32 | 1.12 |
| V2 sideways push | 0.88 | 4.84 | 0.41 | 1.53 |
| V3 bumps | 0.81 | 4.84 | 0.51 | 0.15 |
| V4 mounting yaw 2 deg | 6.37 | 3.22 | 0.51 | 0.06 |
| V4 mounting yaw 5 deg | 10.68 | 3.20 | 1.06 | 0.13 |

No PSD violation in any run. Monte Carlo (25 runs, S2 seeds 2026121400+, runtime detector): ANEES/dof full state
0.67 (S2: 8.40, overconfident), final position RMS 0.056 m (S2: 28 m). With the oracle detector S3 and S2 are equal
(0.67 / 0.70). The filter is conservative (ANEES/dof < 1), as in S2: the bias random-walk K values are upper bounds.

Real data (measured, no motion ground truth): IMUSTATICV1 final horizontal drift 0.0056 m (S2 0.0072 m); S2 output
reproduced bit for bit; raw recording checksums unchanged. 14 hand-rotation recordings: median final displacement
1.19 m (S2 0.59 m), max 8.5 m (S2 18.1 m); hand rotations are not vehicle motion and violate NHC.

PC benchmark (this machine only): about 228 us per sample mean, worst p99 880 us against the 10 ms budget at 100 Hz.

## Observability (numerical, stacked H Phi)

| case | rank | unobservable |
|---|---|---|
| straight drive, NHC only | 7 | position, forward velocity, yaw, pitch, x accel bias, roll / y-bias combination |
| curves, NHC only | 11 | position, yaw |
| square with stops, ZUPT + ZARU | 11 | position, yaw |
| square with stops, NHC + ZUPT + ZARU | 11 | position, yaw |

NHC never observes the global yaw or the position. On a straight line it does not observe the forward velocity.

## Limitations

- No moving-robot dataset with ground truth: dynamic accuracy on RAPTOR is unknown.
- Sigma, validity thresholds and the ZUPT guard are tuned on synthetic development seeds. Real slip, floor
  roughness and motor vibration need a re-tune on robot development recordings.
- Mounting (identity) and lever arm (zero) are unverified assumptions.
- When the constraint is truly violated for long (V2 sideways push), NHC+ZUPT+ZARU (1.53 m) is worse than the
  unaided baseline (0.88 m); NHC alone diverges under sustained skid (V1, 27 m). The gate catches part of it.
- NHC NIS is far below its dimension (mean 0.04 for 2 dof) because the synthetic truth satisfies NHC exactly while
  R models slip; it is not evidence of consistency under real slip.
- The S3.1 early NEES spike was a probe artefact (a post-alignment bias step that P0 does not model). A real
  post-alignment accelerometer bias change is covered only by the provisional bias random walk.
- Raspberry Pi timing and live operation on hardware are not measured.

## Commands (from `raptor/IMU`)

```bash
python -m algorithms.nhc_ins validate
python -m algorithms.nhc_ins show-config --mode nhc
python -m algorithms.nhc_ins replay IMUSTATICV1 --mode nhc_zupt_zaru --no-csv
python -m algorithms.nhc_ins live --simulate --profile A --duration-s 45   # simulated sensor, no hardware
python -m algorithms.nhc_ins benchmark IMUSTATICV1                    # PC only
python -m algorithms.nhc_ins evaluate [--parts P,...] [--include-long]   # about 35 min; 5 h replay optional
python -m algorithms.nhc_ins report                                   # rewrite report.md, no recomputation
python -m unittest tests.test_nhc_ins tests.test_nhc_s32 -v
```

Wrappers: `scripts/nhc.ps1` (PC), `scripts/nhc.sh` (Linux / Pi, not run on the Pi).
