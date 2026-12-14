# S6 hybrid IMU-only navigation: evaluation report

Date 2026-12-14. Branch `mehmetali/imu-s6-hybrid`. Record `maa-2026-12-14-s6-hybrid` in [LOG.md](../../../../LOG.md).
**All accuracy numbers are synthetic** (the S2/S3 vehicle generator and error model, truth known). No robot motion
session, no Raspberry Pi and no real-recording regression were available in this environment (raw recordings are
local-only). Nothing here is a hardware accuracy claim.

## Result in one paragraph

S6 deterministic (`configs/ins/hybrid_ins.yaml` 0.1.0) passes **9 of 10** predeclared acceptance criteria on 24 fresh
validation trajectories. It cuts false ZUPT updates from 1274 to 277 against S3 combined and has the lowest position
and heading error of the three estimators (median horizontal ATE 0.255 m vs 0.501 m S3 NHC-only and 0.682 m S3
combined; geometric-mean paired ratio 0.35 and 0.42). It **fails AC6 (covariance consistency)**: 5 of 24 trajectories
have position NEES/dof > 10, against 0 for S3 NHC-only (limit 2). All five are slow-motion or mounting-error cases
where the remaining false ZUPTs make the filter overconfident; this is the IMU-only stop / constant-velocity
ambiguity, which S6 reduces but cannot remove. By the predeclared decision rule, **S3 stays the recommended
estimator**. For the UWB+IMU fusion core this report recommends **S3 NHC-only behind the S6 fusion interface**
(`configs/ins/hybrid_ins_s3_nhc.yaml`, bit-identical to `algorithms.nhc_ins` mode `nhc`): it is the only variant with
no inconsistent trajectory in any partition, and a fusion filter weighs the IMU by its covariance. S6 deterministic
is kept as the experimental opt-in candidate to re-test once UWB provides independent velocity / stop evidence.
No re-tuning was done after the validation run.

## What S6 is

`algorithms/hybrid_ins/` reuses, unchanged: S0 calibration and integrity checks, timestamps, frames, mounting and
lever arm; S1 strapdown propagation and initializer; S2 detector, ZUPT, ZARU, gate, Joseph update, injection and
covariance reset; S3 NHC measurement and its validity checks. With the S3 gating options it reproduces S3 combined
bit for bit (`tests/test_hybrid_ins.py`). S6 changes only *when* constraints are applied:

1. **ZUPT stop-consistency guard** (replaces the S3 speed guard): a due ZUPT is refused while the filter's own speed is
   significant, |v| > 0.03 m/s and |v| > 3 sigma_v (sigma_v^2 = u^T P_vv u), or |v| > 0.2 m/s; released after 30 s
   of one continuous detector-stationary interval. This uses only the filter's own state, so it never makes
   stationarity observable; it only refuses ZUPTs that contradict the filter.
2. **ZARU on its own gyro-only detector** (same S2 window and thresholds, angular-rate tests only): zero angular rate
   does not need zero translation, so ZARU also runs while driving straight.
3. **NHC deferred only to an accepted ZUPT** in the current stationary interval (S3 deferred to the detector, so a stop
   whose ZUPT was refused ran unconstrained). A ZUPT and an NHC are never applied in the same interval: no double
   counting of the velocity information.
4. **Optional, off by default:** S5 learned NHC covariance as a bounded advisory scale R = R0 diag(clip(cov_net/cov0,
   1, 25)) (never more confident than R0); S4 learned stationarity as a ZUPT veto only (never creates a ZUPT). Missing
   model, missing torch, non-finite output or an invalid sample fall back to the deterministic behaviour and are
   counted.
5. **Fusion interface** `FusionState` (`interface.py`): sensor and host timestamps, sample id, p, v, q, biases, the
   15x15 error covariance (order dp dv dtheta(global) dbg dba), validity with reasons (only integrated samples with a
   finite, positive semidefinite P are valid), constraint results and detector state. `apply_measurement()` applies an
   external error-state measurement (e.g. UWB) to the **same** filter with the same gate, Joseph update, injection and
   reset: fusion updates one error state, it never averages two IMU-derived positions.

## Acceptance (validation partition only, criteria fixed before any S6 run)

Criteria text: [acceptance.py](../../analysis/hybrid_evaluation/acceptance.py). R1 = S3 NHC-only, R2 = S3 combined.

| criterion | result | key numbers |
|---|---|---|
| AC1_false_stops | pass | {"S6_total": 277, "R2_total": 1274, "S6_trajectories": 4, "R2_trajectories": 7} |
| AC2_vs_combined | pass | {"geometric_mean_ratio": 0.42484537675512485, "wins": 21, "n": 24} |
| AC3_vs_nhc | pass | {"geometric_mean_ratio": 0.34965616732876714, "median_S6": 0.25455436344218374, "median_R1": 0.5006865508678737, "wins": 22, "n": 24} |
| AC4_worst_case | pass | {"violations": [], "max_ratio_to_worse_baseline": 1.038450980211975} |
| AC5_heading | pass | {"S6_deterministic": 0.01098523155430823, "S3_nhc_zupt_zaru": 0.036522788632568706} |
| AC6_consistency | **FAIL** | {"median_S6": 0.2721731729710545, "over_10": {"S6_deterministic": 5, "S3_nhc": 0}} |
| AC7_static_drift | pass | {"median_m_s": {"S6_deterministic": 0.003246602926087862, "S3_nhc_zupt_zaru": 0.002857159271432616}, "intervals": 53} |
| AC8_slip | pass | {"n": 6, "median_S6": 0.3830873189541731, "median_R1": 0.40520515071217844} |
| AC9_latency | pass | {"S6_deterministic": {"mean_us": 188.25396666666668, "p99_us": 510.2646099999996}, "S3_nhc_zupt_zaru": {"mean_us": 174.46140100000002, "p99_us": 502.36483999999393}} |
| AC10_faults | pass | {"S2_12": {"S6": 0.00697295180642406, "R2": 0.0071674821702192104, "pass": true}, "S2_13": {"S6": 0.0041289208550354325, "R2": 0.004414090550240341, "pass": true}} |

latency

## Ablation, validation partition (24 fresh seeds 2027031900-2027031923, run once)

| method | median ATE m | geo-mean ratio vs S3 NHC (wins) | vs S3 combined (wins) | heading RMSE median deg | false ZUPT updates (trajectories) | NEES/dof median | NEES/dof > 10 | static drift median mm/s |
|---|---|---|---|---|---|---|---|---|
| S3_nhc | 0.501 | - | 1.215 (8/24) | 0.1174 | 0 (0) | 0.29 | 0 | 20.05 |
| S3_nhc_zupt_zaru | 0.682 | 0.823 (16/24) | - | 0.0365 | 1274 (7) | 0.39 | 6 | 2.86 |
| S6_deterministic | 0.255 | 0.350 (22/24) | 0.425 (21/24) | 0.0110 | 277 (4) | 0.27 | 5 | 3.25 |

development (31 trajectories)

Optional ablations were **not run**: S6 adaptive covariance (S5 weights `model.npz` are local-only and not in this
repository; no retraining allowed) and S6 learned stationarity (PyTorch not installed here; the S4.2 pilot weights
exist on the team drive but the S4 detector needs torch). Both components are implemented and unit-tested with an
in-memory model and a fake detector, including the fallbacks.

## Development partition (used once to choose the S6 gating policy)

12 new family seeds 2027021900-2027021911, the eight S3 named trajectories and S2 scenarios 01, 04, 05, 06, 07, 10,
11b, 12, 13, 17b, 17c. Rule declared with the variants: fewest false ZUPT updates, then geometric-mean ATE ratio to S3
combined. Result: 30 s guard release (row `S6_deterministic`) over the S3 value 10 s (`S6_release10`). Trade-off seen
here and kept: on S2_06 (slow forward / backward) the 30 s release is worse than S3 combined (4.61 vs 0.32 m); it stays
below S3 NHC-only (31.7 m).

| method | median ATE m | geo-mean ratio vs S3 NHC (wins) | vs S3 combined (wins) | heading RMSE median deg | false ZUPT updates (trajectories) | NEES/dof median | NEES/dof > 10 | static drift median mm/s |
|---|---|---|---|---|---|---|---|---|
| S3_nhc | 0.798 | - | 5.764 (11/31) | 0.1370 | 0 (0) | 0.23 | 3 | 35.46 |
| S3_nhc_zupt_zaru | 0.413 | 0.173 (20/31) | - | 0.0226 | 2526 (10) | 0.27 | 12 | 1.53 |
| S6_deterministic | 0.105 | 0.083 (28/31) | 0.477 (22/31) | 0.0105 | 1206 (7) | 0.18 | 9 | 1.58 |
| S6_release10 | 0.204 | 0.100 (26/31) | 0.575 (22/31) | 0.0105 | 1809 (10) | 0.20 | 11 | 1.58 |
| S6_zaru_detector_gate | 0.150 | 0.114 (25/31) | 0.656 (15/31) | 0.0226 | 1276 (7) | 0.17 | 9 | 1.82 |
| S6_s3_guard | 0.204 | 0.104 (25/31) | 0.600 (22/31) | 0.0104 | 2526 (10) | 0.20 | 11 | 1.46 |

previous_held_out (12 trajectories)

## Previous held-out set (unified S1-S5 seeds 2027011900-2027011911; continuity only, not used for decisions)

| method | median ATE m | geo-mean ratio vs S3 NHC (wins) | vs S3 combined (wins) | heading RMSE median deg | false ZUPT updates (trajectories) | NEES/dof median | NEES/dof > 10 | static drift median mm/s |
|---|---|---|---|---|---|---|---|---|
| S3_nhc | 0.705 | - | 1.158 (6/12) | 0.1125 | 0 (0) | 0.24 | 0 | 19.87 |
| S3_nhc_zupt_zaru | 1.132 | 0.863 (6/12) | - | 0.0333 | 564 (4) | 2.80 | 4 | 6.39 |
| S6_deterministic | 0.260 | 0.405 (8/12) | 0.469 (10/12) | 0.0114 | 65 (2) | 0.39 | 2 | 3.98 |

acceptance

S3 rows reproduce the committed unified evaluation: 48 case/method pairs, max |ATE difference| 4e-12 m, false ZUPT
counts identical ([baseline_preservation.json](baseline_preservation.json)).

## Faults and diagnostics

- S2_12 saturation and S2_13 timestamp gaps / invalid sample: S6 finishes, all outputs finite, ATE 0.0070 / 0.0041 m
  (S3 combined 0.0072 / 0.0044 m). On S2_13 the FusionState is invalid exactly on the 573 non-integrated samples.
- Extra diagnostic (not in a partition): S2_08 slow in-place rotation, S6 equals S3 combined (0.373 m; 2 ZARU updates
  while the combined detector said moving). S2_03 accelerometer bias: S6 1.34 m vs 1.27 m, both inconsistent
  (NEES/dof 88 vs 60); a ZARU while moving improves heading (0.007 vs 0.28 deg) but does not fix an accelerometer bias.
- Validation counters (S6): 3046 ZUPTs refused by the guard (2157 speed, 889 significance), guard never released,
  1699 NHC epochs deferred to an accepted ZUPT, 440 of 881 ZARUs while the combined detector said moving.

## Latency (PC, serial, one process, 3000 navigation outputs, best of 3; not a Pi measurement)

| method | mean us | p50 us | p95 us | p99 us |
|---|---|---|---|---|
| S3 NHC-only | 157 | 127 | 348 | 384 |
| S3 combined | 174 | 141 | 350 | 502 |
| S6 deterministic | 188 | 148 | 375 | 510 |

At 100 Hz the budget is 10 ms per sample. The S5 adaptive option adds one small numpy network step per sample (the
unified study measured S5 at about 0.32-0.36 ms per sample); the S4 option needs torch (about 7 ms per sample on the
PC in the unified study), which is not acceptable at 100 Hz on the Pi without measurement.

## Targeted mathematical review of the reused components

- **NHC Jacobian** (`nhc_ins/measurement.py`): v_c^B = C^T v + w x l; H_v = C^T, H_theta = C^T [v]x, H_bg = [l]x.
  Central finite differences under the filter's convention (true C = Exp(dtheta) C_hat, w = w_m - bg) agree to
  2.7e-10 over 50 random states.
- **Injection and reset** (`zupt_zaru_ins/navigator.py`, `eskf.py`): q <- Exp(dtheta) (x) q composes as
  C(Exp(dtheta) (x) q) = Exp(dtheta) C(q) (checked to 7e-16), i.e. a global (navigation-frame) error; the reset
  G = I + 1/2 [dtheta]x is the matching global-error reset (Sola 2017, section 7). Updates use the symmetric Joseph
  form with a Cholesky innovation solve and a chi-square gate; P is symmetrized and PSD-checked after every reset.
- **ZUPT / ZARU models:** ZUPT observes the IMU velocity (valid only at rest: every body point is at rest); ZARU
  observes the gyro bias from the mean rate (valid when the true rate is zero, also while translating). The new gyro
  gate makes ZARU's assumption "rate below the S2 gyro thresholds (0.15 deg/s RMS)"; a slower steady turn would be
  read as bias. No scenario showed a regression, but this is a modelling assumption, not a proof.
- **Information use:** ZUPT and NHC never in the same interval; the guard and the learned veto only remove updates;
  the learned covariance only inflates R. The NHC uses the measured gyro in w x l, so its noise is correlated with
  propagation; S3 already adds the gyro contribution to R (unchanged).
- **Not fixed by S6:** a ZUPT accepted at constant velocity is still wrong; the guard can only refuse it when the
  filter's velocity is already significant. That residual is exactly what fails AC6.

## Verification

Full suite once, after all S6 changes (`python -m unittest discover -s tests -t .`, this environment: Python 3.13, numpy 2.5.3, no torch, no matplotlib): 387 tests in 110 s, 95 skipped (optional dependencies), 1 error: `test_rins_w_evaluation.DetectorMetrics.test_false_stop_breakdown_counts_conditions` imports torch through `analysis/rins_w_evaluation/detector_eval.py` without a skip guard (existing S4 test, not touched by S6). The 12 S6 tests pass. Log: [full_tests.log](full_tests.log).

## Limitations

Synthetic only; one vehicle generator family (development and validation differ by seeds, not by generator). 24
validation trajectories are a bounded test. No real-recording regression (raw data not present here), no Pi timing,
no measured mounting or lever arm. Optional learned ablations not run. S6 was not tuned on robot data.

## Commands (from `raptor/IMU`)

```bash
python -m algorithms.hybrid_ins validate
python -m algorithms.hybrid_ins show-config
python -m algorithms.hybrid_ins replay RECORDING [--config configs/ins/hybrid_ins_s3_nhc.yaml]
python -m algorithms.hybrid_ins live --simulate --duration-s 60
python -m algorithms.hybrid_ins benchmark
python -m algorithms.hybrid_ins evaluate all --workers 4    # about 3 min on 4 cores; refuses to overwrite results
python -m unittest tests.test_hybrid_ins -v
```
