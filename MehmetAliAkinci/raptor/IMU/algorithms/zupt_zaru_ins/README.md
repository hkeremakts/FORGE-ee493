# ZUPT/ZARU error-state INS (stage S2)

S2 adds two pseudo-measurements to the S1 strapdown INS ([../baseline_ins/README.md](../baseline_ins/README.md)):

- **ZUPT (zero-velocity update):** when the platform is at rest, its true velocity is zero.
- **ZARU (zero-angular-rate update):** when it is at rest, its true angular rate is zero.

Both are genuine Kalman measurement updates on the S1 15-state error covariance, applied with an error-state
(indirect) filter. A causal rolling-window stationary detector decides when they apply. The S1 propagation is
reused unchanged. With both updates disabled (`--mode baseline`) the S2 pipeline reproduces S1 **bit for bit**
(tests/test_zupt_zaru_pipeline.py).

| Part | Status | Evidence |
|---|---|---|
| Stationary detector (gyro / accel / combined) | implemented | detector unit tests, 21 labelled synthetic scenarios, evaluation recordings |
| ZUPT / ZARU Kalman updates, injection, reset | implemented | finite-difference Jacobians, Joseph form, PSD, Monte Carlo NEES/NIS |
| Modes baseline / zupt / zaru / combined | implemented | mode isolation tests, IMUSTATICV1 |
| Offline replay = simulated live (same pipeline) | implemented | bit-for-bit test with the simulated sensor |
| Live runner on the Raspberry Pi | **implemented, not hardware-validated** | simulated sensor only |
| Pi processing time | **not measured** | PC numbers only |
| Accuracy on a moving robot | **unknown** | no dynamic dataset with ground truth yet (stage S7) |

What it is not:

- No NHC, RINS-W, AI-IMU, hybrid method, or UWB/camera/wheel input. The update interface (`eskf.Measurement`) is
  ready for them.
- No position or yaw information. ZUPT/ZARU cannot make position or heading observable. They bound velocity, tilt
  and the yaw DRIFT rate (through the gyro bias), not the yaw value.
- No position reset. The hard velocity reset exists only as a labelled ablation.

## Quick start

Windows PC (from the repository root):

```powershell
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 validate
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 replay IMUSTATICV1                  # combined mode, profile B
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 replay IMUSTATICV1 -Mode zupt
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 detect GZVALP90R2                   # detector alone
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 thresholds                          # development data only
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 synthetic -Only 05,16,17b
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 consistency -Runs 25
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 observability
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 benchmark
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 evaluate -Open                      # COMPLETE stage 2 evaluation
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 live-sim                            # simulated sensor, 45 s
.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 test
```

Equivalent module commands, run from `raptor/IMU` (any OS): `python -m algorithms.zupt_zaru_ins <command>`
(`--help` lists every option). Bash: `./scripts/zupt.sh <command>` with the same commands.

Raspberry Pi: documented only, **not performed in this stage** (no hardware access):

```bash
./scripts/zupt.sh validate
./scripts/zupt.sh benchmark                        # measure the Pi before any timing claim
./scripts/zupt.sh live-sim                         # simulated sensor
./scripts/stop.sh                                  # the raw recorder must not be running
./scripts/zupt.sh live --duration-s 600            # NOT hardware-validated; Ctrl-C stops cleanly
```

The updates need numpy on the Pi (`python3-numpy`). Without numpy only `--mode baseline` runs. The live runner is
the S1 runner (`algorithms/baseline_ins/live.py`) with the S2 pipeline: it has the same I2C lock, outputs, status
file and UDP stream, and the extra columns are listed below. Keep the robot **stationary** for the 30 s startup
window.

## Files

| File | Content |
|---|---|
| `config.py` | strict loading of `configs/ins/zupt_zaru_ins.yaml` (base: the S1 config, unchanged) |
| `detector.py` | causal stationary detector (pure Python) |
| `eskf.py` | measurement model interface, Joseph update, gating, Schmidt consider states, reset, recovery inflation |
| `navigator.py` | `AidedNavigator` (S1 navigator + detector + updates), `AidedNavigationPipeline`, output columns |
| `cli.py`, `__main__.py` | command line |
| `../../analysis/aided_evaluation/` | partitions, thresholds, scenarios, oracle, metrics, consistency, observability, study, figures, report, benchmark |
| `../../configs/ins/zupt_zaru_partitions.yaml` | development / evaluation partition of the recordings, synthetic seeds |
| `../../results/zupt_zaru_ins/` | evaluation results (report.md, summary.json, CSV tables, figures, manifest) |

## Conventions (identical to S1)

- **Frames:** the navigation frame N is local level with z up and yaw 0 at the start (yaw is not observable at
  rest). The body frame is the FLU sensor frame, with an assumed identity mounting.
- **Quaternions:** Hamilton, scalar first; v_N = R(q) v_B. Gravity g_N = (0, 0, -9.80665).
- **Error state** (`algorithms/baseline_ins/covariance.py`): dx = [dp, dv, dθ, dbg, dba]. dθ is a GLOBAL (left,
  navigation-frame) attitude error, C_true = (I + [dθ×]) C_est, i.e. q_true = Exp(dθ) ⊗ q_est. The other states
  are true minus estimate.
- **Bias convention:** w_cal = w_true + bg + n_g and f_cal = f_true + ba + n_a, with bg and ba the residual biases
  of the CALIBRATED stream. The navigator integrates w_cal − bg_ins and f_cal − ba_ins.
- **Neglected terms:** Earth rotation, Coriolis and transport rate, as in S1. ZARU therefore assumes a true rate of
  0 at rest. Earth rate (0.004 deg/s) is below the residual bias uncertainty, and it is documented as a bias that
  ZARU absorbs.

## Mathematics

**Propagation (S1, unchanged).** The continuous error model is:

    dp' = dv
    dv' = −[f_N×] dθ − C dba + noise
    dθ' = −C dbg + noise
    dbg' = w_bg,  dba' = w_ba      (random walks)

The discrete transition is Φ = Σ_{i≤3} (F dt)^i / i!, which is exact because F is nilpotent. Qd is the
closed-form Van Loan integral. The noise densities N come from the noise model, and the bias random-walk K values
are provisional. Bias instability B is NOT used as process noise.

**ZUPT.** z = 0, h(x) = v_N, r = −v_N and H = [0 I 0 0 0]. The derivation is v_true = v_est + dv.

R = σ_zupt² · max(1, τ/Δt) · I, where:

- σ_zupt = 0.01 m/s models residual real motion and detector uncertainty, not sensor noise;
- τ = 0.1 s is the correlation time of repeated ZUPTs during one stop;
- Δt is the update interval.

The inflation keeps the information per second independent of the update rate: repeated ZUPTs at one stop are not
independent measurements.

**ZARU.** z = the mean CALIBRATED rate over a non-overlapping 1 s window, taken BEFORE the residual correction;
h = bg_ins, r = z − bg_ins and H = [0 0 0 I 0]. The derivation is w_cal = bg + n = bg_ins + dbg + n at rest.

R = S_g / T + σ_floor² · I, where:

- S_g is the gyro white-noise PSD;
- T is the window length;
- σ_floor = 7.3e-5 rad/s is the Earth rate, absorbed as bias.

Because the measurement is the calibrated rate and the prediction is the bias estimate, the residual bias is never
subtracted twice. ZARU measures the gyro bias. It never measures or forces the attitude.

**Update (eskf.py):**

    S = H P Hᵀ + R  (symmetrized)        NIS = rᵀ S⁻¹ r via a Cholesky factor
    K = P Hᵀ S⁻¹    via a linear solve;  rows of Schmidt consider states set to 0
    dx = K r
    P⁺ = (I − K H) P (I − K H)ᵀ + K R Kᵀ  (Joseph form, valid for any gain), symmetrized

- **Gating:** if NIS exceeds χ²(dim, 99.99 %) = 21.108 for 3 dof, the update is rejected and nothing changes. A
  non-positive-definite S or a non-finite result is rejected as "numerical".
- **Injection:** p += dp, v += dv, q ← Exp(dθ) ⊗ q, bg_ins += dbg, ba_ins += dba.
- **Reset:** the error mean is reset to 0, and P ← G P Gᵀ with G = blockdiag(I, I, I + ½[dθ×], I, I) (verified by
  finite differences).
- **After injection:** the mechanization's previous-step cache (rate, acceleration) is recomputed from the
  corrected state.

**Divergence recovery** (`zupt.recovery_after_s`, default 1.0 s): if every ZUPT of one stationary interval is
gated out for 1 s, P_vv += diag(r²) and the update is retried once. This is equivalent to extra velocity process
noise: P stays PSD and the cross-covariances stay valid. The retried update is logged as `recovered`.

- *Why:* without it, a velocity error above the gate is never corrected, and every later stop is rejected too.
  Synthetic scenario 16 shows this: the final error is 28 m without recovery and 1.7 m with it.
- *Cost:* a constant velocity misread as a stop for longer than 1 s is accepted. Scenario 17b (cruise) is about
  4 m worse with recovery.
- Both variants are reported. `combined_no_recovery_ablation` is the ablation.

**Update scheduling:**

- **ZUPT:** at the stationary entry sample, then every `update_interval_s` (0.1 s).
- **ZARU:** every 1 s window of stationary samples.
- **Detector exit or an invalid sample:** the ZARU accumulator and the ZUPT schedule restart.
- **Per-sample versus windowed updates:** both are configurable, and the rate ablation covers ZUPT every 0.01, 0.1
  and 1 s, with and without the R inflation, and a ZARU window of 0.01 s or 1 s.

## Stationary detector

The detector is causal: it uses the current sample and the W − 1 samples before it, with W = 0.5 s = 50 samples.
Its input is the calibrated stream BEFORE the INS residual-bias correction. It never uses filter estimates, so
there is no feedback loop. Statistics are kept as running sums, recomputed exactly every W samples.

| Statistic | Definition | Entry threshold |
|---|---|---|
| gyro_rms | sqrt(mean \|w\|²) | 0.15 deg/s |
| gyro_axis_std | max over axes of the std of w | 0.11 deg/s |
| accel_norm_dev | \| mean \|f\| − g \| | 0.042 m/s² |
| accel_axis_std | max over axes of the std of f | 0.034 m/s² |
| motion_energy | mean\|f − g ū\|² / σ_a² + mean\|w\|² / σ_g², ū = direction of the window mean of f (SHOE-like; σ from the noise model) | 13 |
| accel_change (exit only) | \| mean f − f_ref \|, f_ref = window mean at the entry | 0.022 m/s² |

- **Modes:** `gyro` uses the two rate tests. `accel` uses the specific-force tests; ZARU is refused with it,
  because it cannot see a rotation in place. `combined` (the default) uses all tests.
- **Entry:** every test passes on a full window, continuously for `min_stationary_s` = 0.3 s (entry hysteresis).
- **Exit:**
  - any statistic exceeds 1.5 × its entry threshold (exit hysteresis);
  - accel_change exceeds its threshold;
  - or, for 2 consecutive samples, the current sample alone exceeds an instantaneous limit: |w| 0.34 deg/s,
    | |f| − g | 0.11 m/s², |f − f_ref| 0.11 m/s².
- **Gaps and invalid samples** clear the window.

Published per sample:

- state and transition;
- the **score** max(statistic / entry threshold). It is a heuristic ratio, **not a probability**;
- the statistics, thresholds, flags, rejection reason, stationary duration and candidate time.

**Threshold derivation** (`analysis/aided_evaluation/thresholds.py`; `python -m algorithms.zupt_zaru_ins
thresholds`):

- **Data:** DEVELOPMENT recordings only (`configs/ins/zupt_zaru_partitions.yaml`): the twelve six-position
  recordings of sets 1 and 2, with the RUNTIME detector's own statistics.
- **Window tests:** 1.5 × the median over recordings of each recording's 99.9 % quantile.
- **Instantaneous tests:** 1.5 × the median of the 99.99 % quantiles.
- **Norm tests:** floored at 1.5 × the profile B norm error on independent data (0.0276 m/s²).
- **accel_change:** a second pass with the derived entry thresholds.
- **Rounding:** each value rounded UP to two significant digits.

The median over recordings is used, not the pooled quantile, because one development recording (CALS01ZNEG)
contains a short disturbance that set the pooled quantile 2.7 times higher. That first version (v0, pooled) was
replaced after the synthetic stop-and-go scenario showed it detected a 1 m translation as rest (LOG.md). No
evaluation recording entered either version. The development motion recordings (hand rotations) are only reported.

**Fundamental limits (demonstrated, not tuned away):**

- **Constant velocity without rotation is indistinguishable from rest.** An IMU measures specific force and angular
  rate, which are identical in both cases. Scenario 17 shows this with rest, a 0.5 m/s cruise and a 0.02 m/s creep.
  The innovation gate and the detector's exit tests protect only during the accelerations.
- **Slow accelerations** below about 0.05 m/s² (0.005 g) change the specific force by less than the
  tilt / accelerometer-bias uncertainty. They re-enter STATIONARY after 0.3 s (scenario 16, smooth starts).
- **Slow rotations below the gyro thresholds** (scenario 08: 0.1 deg/s) are classified stationary. ZARU then
  absorbs the rotation into the bias estimate; the gate catches part of it.
- **Vibration, noise or bias changes beyond the quiet-table statistics** stop the detection. This applies to an
  accelerometer bias step of > 0.04 m/s² after startup (03, 14), noise × 1.5 (15) and 25 Hz vibration of
  0.05 m/s² (11a). It is a missed opportunity, not a false update. The thresholds come from a quiet table, so they
  must be re-derived on robot data (stage S7).

## Observability

The numerical rank of the stacked H Φ uses the runtime matrices (`analysis/aided_evaluation/observability.py`).
Every theoretical unobservable direction lies in the numerical null space, and together they span it.

| Case | Rank | Unobservable |
|---|---|---|
| at rest, level, ZUPT | 8 | position (3), yaw, 2 tilt / horizontal accel-bias combinations (the leveling ambiguity dθ = M C dba / g), vertical gyro bias |
| at rest, ZARU | 3 | everything but the gyro biases |
| at rest, ZUPT + ZARU (level or tilted) | 9 | position (3), yaw, 2 tilt / accel-bias combinations |
| two stops 90° apart in yaw, ZUPT + ZARU | 11 | position (3), yaw |
| two stops 90° apart in yaw, ZUPT | 10 | position (3), yaw, vertical gyro bias |

Position and yaw are never observable. Their covariance keeps growing: no artificial collapse, which the unit tests
and the consistency study check. ZARU estimates the vertical gyro bias and thereby stops the yaw DRIFT. It does not
give a heading.

## Configuration

`configs/ins/zupt_zaru_ins.yaml` (format `raptor-imu-aided-ins-config/1`, version 1.0.0, status `candidate`). Every
value carries its provenance comment. The base configuration (propagation, integrity, initialization, noise model,
P0) is the S1 file, unchanged.

- **Mode:** `baseline | zupt | zaru | combined`. The CLI overrides it with `--mode`.
- **Estimation:** `estimation.gyro_bias` / `accel_bias` take `estimate | consider`. `consider` is a Schmidt
  consider state: its covariance is kept, and the state is never corrected.
- **Gates:** `gate_chi2: off` disables a gate.
- **Recovery:** `recovery_after_s: off` disables the divergence recovery.

## Outputs

The S1 columns, unchanged and in the same order, are followed by:

| Columns | Content |
|---|---|
| `det_state`, `det_transition`, `det_score`, `det_flags`, `det_reason` | detector state, transition, score, flags and reason |
| `det_*` | the six window statistics |
| `stationary_duration_s` | time since the stationary entry |
| `zupt_result`, `zupt_nis`, `zupt_r*` | ZUPT result (`accepted`, `recovered`, `gate`, `numerical`, `hard_reset`; empty when no update at this sample), NIS and residual |
| `zaru_result`, `zaru_nis`, `zaru_r*` | ZARU result, NIS and residual |
| `bg_ins_*`, `ba_ins_*` | residual bias estimates |

`metadata.json` adds:

- the detector counts and transitions;
- per-update statistics: attempts, acceptances, gate and numerical rejections, mean NIS, maximum consecutive
  rejections, recoveries;
- the minimum relative eigenvalue of P after the updates;
- the estimate and consider states.

## Evaluation

`python -m algorithms.zupt_zaru_ins evaluate` writes `results/zupt_zaru_ins/`:

- `report.md`, `summary.json`;
- the CSV tables;
- `figures/`;
- `analysis_manifest.json` with input, config, partition, profile and output checksums.

The complete run takes about 15 minutes on the PC, and about 22 minutes with `--include-long`. The generated
report is [../../results/zupt_zaru_ins/report.md](../../results/zupt_zaru_ins/report.md).

## Evaluation results (2026-12-13)

**IMUSTATICV1** (measured, offline replay; a regression dataset used during S1, so not unseen validation; at rest,
truth p = 0, v = 0; 570.55 s after the 30 s startup window; profile B):

| mode | final horizontal | final vertical | yaw | 3D attitude change | updates accepted |
|---|---|---|---|---|---|
| baseline (= S1, bit for bit) | 20,786 m | 273 m | +3.42 deg | 4.588 deg | - |
| zupt | 0.007 m | 0.002 m | -0.96 deg | 0.95 deg | ZUPT 5690/5690 |
| zaru | 725 m | 9.9 m | +0.035 deg | 0.037 deg | ZARU 567/568 |
| combined | 0.007 m | 0.002 m | +0.016 deg | 0.043 deg | ZUPT 5690/5690, ZARU 567/568 |
| hard reset (ablation) | 0.110 m | 0.005 m | +0.035 deg | 0.037 deg | 5690 resets |

- **Checkpoints:** horizontal error 0.001 / 0.001 / 0.002 / 0.007 m at 60 / 120 / 300 / 570 s, against S1's
  6.6 / 100 / 2390 / 20786 m.
- **Detector:** STATIONARY for 99.7 % of the run. One exit at 286.6 s came from slow drift of the mean specific
  force against the entry reference (`accel_change` 0.022 m/s^2 after 286 s). The final 0.6 s contain a real
  disturbance (norm deviation -0.22 m/s^2, gyro 0.17 deg/s).
- **What the modes show:**
  - ZUPT alone fixes velocity and tilt. Without ZARU the yaw drifts (-0.96 deg), because the vertical gyro bias is
    unobservable.
  - ZARU alone fixes the gyro biases. Tilt and velocity stay unobserved.
- **Mean NIS:** ZUPT 0.18, below the 3 expected for a consistent filter. That is intended: R models the residual
  motion of a robot, and a table has none. ZARU 2.8.

**Rotation recordings** (hand rotations, no position truth): 14 of 23 navigate; the other 9 move during the startup
window. Combined mode:

- the rotation angle is unchanged against S1 (differences of 0.001-0.20 deg), because the aiding does not observe
  heading;
- after the motion, the speed returns to 1-7 mm/s, against 2-19 m/s for S1;
- divergence recovery fired in 5 of the 14 recordings.

No position accuracy is claimed: the hand moved the sensor.

**Detector on the evaluation partition:**

- **Rest recordings (10, protocol label "at rest"):** stationary fraction 0.965-0.991.
- **Motion recordings:** 0 stationary samples while |w| > 5 deg/s. That reference comes from the same gyro, so it is
  not independent truth.

**Synthetic scenarios** (simulation, 21 labelled scenarios, `results/zupt_zaru_ins/synthetic_*.csv`):

- **Stops are detected and the drift is removed:**
  - 01/02 long rest: 0.006 / 0.003 m against 5.3 km;
  - 04 inclined rest: 0.002 m against 384 m;
  - 05 stop-and-go: 0.027 m against 121 m;
  - 09a square with stops: 0.037 m against 41 m;
  - 16 transitions: 1.7 m against 41 m.
- **Honest failures:**

| case | what happens | result (combined vs baseline) |
|---|---|---|
| 03 accel bias step 0.075 m/s^2 after startup | norm test never passes: no stop detected | 31 m = baseline (oracle 0.14 m) |
| 14 temperature-like bias drift, 15 noise x1.5 + biases | stops mostly missed (recall 0.17 / 0.03) | 1224 m / 542 m (baseline 3233 / 3768 m) |
| 11a / 11b vibration at the stops | entry delayed 14.7 s / stops not detected | 0.66 m / 2.7 m (baseline 54 m) |
| 06 slow forward-backward, 07 constant velocity, 17b 0.5 m/s cruise, 17c 0.02 m/s creep | classified stationary (the IMU cannot tell) | 07: 21 m, 17b: 30.8 m (17c: 1.2 m) |
| 08 rotation at 0.1 deg/s | below the gyro thresholds: ZARU absorbs the rotation as bias (ZARU NIS 39.7) | 0.23 m |

**Consistency** (Monte Carlo, simulation, 25 runs of the square with stops):

- **Oracle detector:** conservative, ANEES/dof 0.19 (position) to 1.01 (gyro bias), full 0.70.
- **Runtime detector:** full ANEES/dof 8.4.
  - In 6 runs, the drawn vertical accelerometer bias (0.044-0.076 m/s^2) exceeds the 0.042 m/s^2 norm threshold,
    so no stop is detected. These runs navigate unaided but stay consistent (error 0.27-1.46 sigma).
  - In 1 run, a bias of -0.041 m/s^2 sits at the threshold and the detection is intermittent. That run ends at
    12.7 m = 19 sigma and dominates the mean.
  - The other 18 runs stay within 0.69 sigma.
  - The norm test therefore ties S2 to the accelerometer calibration: profile B leaves a 0.028 m/s^2 norm error on
    independent data.

**Observability:** the ranks are as predicted (table above). Over 300 s at rest (scenario 01):

| | ZUPT only | combined |
|---|---|---|
| horizontal sigma | 0.077 m, growing | 0.077 m, growing |
| yaw sigma | 3.3 deg | 0.16 deg |
| vertical gyro-bias sigma | stays 0.0119 deg/s (unobservable) | 0.0015 deg/s |

**ALLAN 5 h** (`--include-long`; the noise-model source, so long-duration behaviour only, not independent
evidence): 0.56 m horizontal, 0.29 m vertical and -0.05 deg yaw after 5.0 h, with yaw sigma 0.77 deg.

- **Start:** after a cold power-on, the accelerometer norm deviation (0.04-0.05 m/s^2) kept the detector out for the
  first 33.7 s (stationary only from 70 s on). Most of the 0.56 m comes from that period: 0.29 m at 60 s, 0.55 m at
  600 s.
- **Long stops:** 8 of the 11 exits were `accel_change` exits caused by slow drift of the mean specific force against
  the entry reference (one per 100-2700 s, each 0.3 s without ZUPT).

**PC benchmark** (this Windows PC only, Python 3.11, per sample including calibration):

| | mean | p99 | max |
|---|---|---|---|
| baseline | 182 us | 257 us | 5.3 ms |
| combined | 234 us | 674 us | 7.7 ms |

- **Components:** detector 18 us; ZUPT update 367 us and ZARU update 371 us (numpy 15x15 overhead); covariance
  propagation 108 us. Every maximum stays below the 10 ms target on this PC, but that says nothing about the Pi.
- **Memory:** peak Python allocation about 1.0 MiB.
- **The Raspberry Pi has not been measured.**

## Limitations

- **No moving-robot validation.** The real recordings are static or hand rotations without position truth. The
  synthetic scenarios are simulations with the filter's own noise model.
- **IMUSTATICV1 is a regression dataset.** It was used during S1, so a ZUPT on a static recording is close to the
  best case: the detector is never wrong there.
- **Quiet-table thresholds.** They were derived from a sensor on a table. Robot vibration, motor noise and
  temperature changes need a re-derivation on development data from the robot.
- **Provisional noise model.** K values are upper bounds. σ_zupt and τ are design values, not measurements.
- **Constant-velocity ambiguity.** It is inherent to an IMU-only detector. Wheel odometry, NHC or external aiding
  (later stages) must resolve it.
- **The norm test needs a good accelerometer calibration.** A vertical accelerometer bias above 0.042 m/s^2 hides
  every stop (scenario 03, Monte Carlo runs above). A startup-referenced norm (|f| against its mean in the startup
  window instead of g) would remove the static part. It is a candidate for the next iteration and is not
  implemented.
- **`accel_change` reference is fixed at entry.** The slow specific-force drift during long stops causes periodic
  0.3 s exits (ALLAN: 8 in 5 h). This is harmless at the measured rate, but it splits long stops.
- **Not hardware-validated live, Pi timing not measured.**
