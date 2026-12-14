# Unified S1-S5 independent evaluation

Evidence date: 2026-12-14. Simulation and PC replay only; no retraining, Git operations or Pi access.

## Reproduce

From `MehmetAliAkinci/raptor/IMU`:

```powershell
python -m analysis.comparative_evaluation --workers 4
```

Requires the existing numpy, torch, matplotlib, PyYAML environment, both pinned upstream sources, the S4 model bundle in `models/rins_w/s42/` and the configured S5 bundle. `--resume` reuses per-case checkpoints only if every computation source, configuration and model hash matches (report rendering excluded). Delete no baselines; a source mismatch deliberately refuses reuse.

## Protocol and scope

- Eight variants: S1 strapdown, S2 ZUPT/ZARU, S3 NHC-only and NHC+ZUPT+ZARU, S4 heuristic and learned detector, S5 fixed and learned covariance. All receive the same materialized raw samples, calibration profile B, mounting, lever arm, nominal initial p/v/q/biases, and exact timestamp sequence. Assertions enforce the initialization and interval invariants.
- Fresh test set: 12 trajectories, seeds 2027011900–2027011911, fixed before scoring. Existing S5 vehicle generator reused; no tuning or training. Four motion templates and randomized slip/bumps/vibration/mounting/lever arm. This tests fresh noise and mission parameters within a known synthetic family, not transfer to unseen real dynamics.
- Development/regression evidence is separate: all eight S3 named scenarios and S2 06/07/11b/17c. These were previously evaluated or used during development; their results are not independent held-out evidence. S4 and S5 training seed ranges overlap despite earlier claims of distinct seed ranges; new seeds are disjoint from both.
- S4 evaluation-only adapter replaces its extra N_init alignment with the common S1 stationary initializer. It keeps native propagation, detector and updates, starts at the identical causal epoch, and performs no fitted yaw/trajectory alignment. Therefore these S4 numbers are controlled-initialization results, not a reproduction of native S4 startup. Native covariance priors and S5 learned process/initial covariance factors remain part of each algorithm.
- Real regression: full IMUSTATICV1 and one registered validation hand rotation per axis: the alphabetically first whose stationary startup window the shared S1 initializer accepts (checked before any method runs, never by error; rejected candidates in manifest.json). Raw file checksums are verified before and after. Static p=0 is supported by acquisition conditions. Hand-turn references support only total rotation, never position/trajectory accuracy. Sensor mounting and lever arm remain unmeasured on the robot.

## Metrics and mathematical review

- ATE is unaligned horizontal position RMSE; 3D RMSE is separate. RTE reuses S5 body-frame relative displacement windows of 1/2/4 m, normalized by window length. No available windows yields null. Endpoint is final position error, also normalized by distance where nonzero.
- Heading is wrapped Euler yaw difference, not the z component of the SO(3) logarithm used in prior reports. Euler yaw is ill-conditioned near vertical pitch; real hand rotations use the existing accumulated navigation-vertical twist metric instead.
- False ZUPT counts accepted zero-velocity updates while true sensor speed exceeds 0.01 m/s. Counts are update events, not falsely claimed elapsed seconds: S2/S3 and S4 have different update rates. In-place rotation alone is not translation; vibration below this speed is tolerated. These labels are used only in scoring.
- Slip tolerance is shown both on slip-tagged missions and within declared violation windows (which can include bumps). No external slip observation exists. Horizontal constant velocity remains unobservable from IMU alone.
- Position NEES uses each estimator's full 3x3 position covariance, sampled every second; exact chi-square(3) 95% limits 0.2157952826–9.3484036045. It is descriptive, not an independent-sample hypothesis test: epochs are correlated, and only 12 independent trajectories exist. Zero/singular startup covariance is excluded. PSD/finite health alone does not establish consistency.
- Confirmed S4 correction: standard_covariance used +[p] and +[v] in the left-multiplicative invariant-to-additive mapping. Since Exp(dtheta)p = p - [p]dtheta, both signs must be negative. A finite-difference test of upstream state_update verifies the correction with cross-covariances. Only exported uncertainty changes; internal P, updates and numerical trajectories are unchanged. Older S4 NEES claims are not valid evidence until recomputed with this mapping.
- Test correction: test_recover_interrupted now fixes file mtimes and the clock, explicitly rejects future/recent writes, then recovers only after the unchanged 30 s guard. No integrity check was disabled.
- S5 covariance mapping uses the correct negative skew sign. S4/S5 native constraints and lever conventions were inspected; S5 estimates residual mounting and lever states whereas S3/S4 use configured values. Thus this is a system comparison, not an ablation isolating only one network.

## Fresh held-out results

| Method | ATE median m | 3D RMSE median m | RTE median % | Heading RMSE median deg | Endpoint median m | Position NEES/dof median | False ZUPT events |
|---|---:|---:|---:|---:|---:|---:|---:|
| S1_strapdown | 4.658 | 10.31 | 138.3 | 0.1191 | 12.26 | 0.284 | 0 |
| S2_zupt_zaru | 4.05 | 4.056 | 81.89 | 0.03151 | 8.476 | 251.8 | 1103 |
| S3_nhc | 0.7053 | 0.7057 | 25.97 | 0.1125 | 0.248 | 0.2407 | 0 |
| S3_nhc_zupt_zaru | 1.132 | 1.132 | 38.17 | 0.03333 | 1.477 | 2.8 | 564 |
| S4_heuristic | 1.553 | 1.554 | 84.7 | 0.1215 | 1.853 | 18.83 | 12897 |
| S4_learned | 5.051 | 5.055 | 168.1 | 0.1356 | 0.8701 | 0.1764 | 219 |
| S5_fixed | 1.009 | 1.009 | 47.29 | 0.1492 | 0.7366 | 0.411 | 0 |
| S5_learned | 0.9029 | 0.903 | 50.49 | 0.1336 | 0.7118 | 0.2806 | 0 |

![Held-out comparison](held_out_comparison.png)

![Slip, consistency and latency](slip_consistency_latency.png)

## PC CPU latency

Serial, one torch thread, 1,000 navigation outputs per variant after discarding the first second; raw calibration and processing included, model construction excluded. Pool timings in JSON are not deployment latency. This is one run on Intel64 Family 6 Model 140 Stepping 1, GenuineIntel; no hard real-time or Pi claim.

| Method | Mean us | p95 us | p99 us |
|---|---:|---:|---:|
| S1_strapdown | 246.1 | 281.0 | 334.8 |
| S2_zupt_zaru | 262.2 | 423.8 | 525.8 |
| S3_nhc | 288.0 | 557.3 | 587.8 |
| S3_nhc_zupt_zaru | 257.1 | 384.5 | 495.7 |
| S4_heuristic | 2930.0 | 4118.8 | 4576.8 |
| S4_learned | 7033.4 | 8721.3 | 10071.3 |
| S5_fixed | 320.6 | 349.4 | 497.4 |
| S5_learned | 364.7 | 414.5 | 606.3 |

## Real recordings (regression only)

| Recording | Method | Final horizontal displacement m | Rotation error deg |
|---|---|---:|---:|
| GXVALP90 | S1_strapdown | 44.46 | -1.6681448005723496 |
| GXVALP90 | S2_zupt_zaru | 0.09689 | -1.6021708904414425 |
| GXVALP90 | S3_nhc | 1.296 | -1.6941028490723937 |
| GXVALP90 | S3_nhc_zupt_zaru | 0.08459 | -1.6039663896212915 |
| GXVALP90 | S4_heuristic | 0.08572 | -1.5999410938664482 |
| GXVALP90 | S4_learned | 0.6807 | -1.7124446529862354 |
| GXVALP90 | S5_fixed | 1.394 | -1.7431941920366967 |
| GXVALP90 | S5_learned | 1.386 | -1.7252649550405579 |
| GYVALN90 | S1_strapdown | 507 | 0.6060708236710042 |
| GYVALN90 | S2_zupt_zaru | 0.08512 | 0.9458468710847114 |
| GYVALN90 | S3_nhc | 568.5 | 0.024760100545080377 |
| GYVALN90 | S3_nhc_zupt_zaru | 0.06994 | 0.9463017323140122 |
| GYVALN90 | S4_heuristic | 0.2376 | 0.9365816362830088 |
| GYVALN90 | S4_learned | 220.3 | 0.6956154814472768 |
| GYVALN90 | S5_fixed | 307.9 | 0.6159085796799246 |
| GYVALN90 | S5_learned | 259.2 | 0.7535149219348654 |
| GZVALN180 | S1_strapdown | 517.9 | 8.090092256431689 |
| GZVALN180 | S2_zupt_zaru | 0.3218 | 8.76106822537406 |
| GZVALN180 | S3_nhc | 641.5 | 7.926251020248088 |
| GZVALN180 | S3_nhc_zupt_zaru | 2.883 | 8.590221417882532 |
| GZVALN180 | S4_heuristic | 0.5422 | 3.301427695097942 |
| GZVALN180 | S4_learned | 97.19 | 8.365731409990673 |
| GZVALN180 | S5_fixed | 90.68 | 9.360267854537824 |
| GZVALN180 | S5_learned | 40.19 | 8.699619617417369 |
| IMUSTATICV1 | S1_strapdown | 2.079e+04 | n/a |
| IMUSTATICV1 | S2_zupt_zaru | 0.007166 | n/a |
| IMUSTATICV1 | S3_nhc | 3978 | n/a |
| IMUSTATICV1 | S3_nhc_zupt_zaru | 0.005583 | n/a |
| IMUSTATICV1 | S4_heuristic | 0.004208 | n/a |
| IMUSTATICV1 | S4_learned | 1.25e+04 | n/a |
| IMUSTATICV1 | S5_fixed | 3058 | n/a |
| IMUSTATICV1 | S5_learned | 3408 | n/a |

## Limits and S6 decision

S6 recommendations and the observed test-suite outcome are recorded in `review.md` alongside this generated report. Full machine-readable results include separate development partitions and per-case hashes. The 12 fresh seeds are a bounded comparative test, not a population-level superiority claim. No fabricated dynamic truth, no hardware accuracy claim, no new S6 implementation.

Artifacts: `results.csv`, `results.json`, `summary.json`, `latency.csv`, `manifest.json`, per-case continuation JSON, and the two comparison plots. Existing S1-S5 reports and numerical baselines are preserved.

---

# Independent review and S6 recommendation

Date: 2026-12-14. This supplements the generated [technical report](report.md). No S6 implementation or retraining was performed.

## What the new evidence changes

On 12 fresh trajectories, S5 learned has lower median horizontal ATE than fixed (0.903 vs 1.009 m), but wins only 5/12 paired cases and has a geometric mean error ratio of 1.067 (worse). Its earlier overall improvement is not reproduced on this seed set. Compared with S3 NHC-only, S5 learned wins 3/12 and has a geometric mean error ratio of 1.989. Do not promote the learned covariance model based on the median alone.

S3 combined vs NHC-only is also mixed: combined wins 6/12 and has a geometric mean error ratio of 0.863, but a worse median (1.132 vs 0.705 m). On three slow-motion cases, medians are 1.678 vs 0.446 m. Combined accumulates 564 false zero-velocity update events; its median per-trajectory position NEES/dof is 2.800, compared with 0.241 for NHC-only. Thus a fixed unconditional preference for S3 combined is not justified. Existing runtime defaults were preserved, not retuned on this test set.

S4 learned (controlled common initialization) has median ATE 5.051 m vs 1.553 m for its heuristic. It remains a research detector. S4 heuristic accumulates 12,897 false ZUPT events and median position NEES/dof 18.829. Update counts are not directly comparable to S2/S3 elapsed false-stop duration because update schedules differ. S2 also becomes strongly overconfident (median NEES/dof 251.781), despite having better median ATE than unaided S1. Numerical covariance health is not accuracy or statistical consistency.

On five slip-tagged held-out missions, median ATE is S3 NHC-only 1.057 m, S3 combined 1.182 m, S5 fixed 2.992 m, S5 learned 3.389 m. On three constant-velocity missions, S5 learned is 6.595 m vs fixed 2.992 m. Tags overlap (slip/vibration/bumps), so these are stress-case descriptions, not causal estimates of a single perturbation's effect. Per-violation-window errors are available in JSON/CSV. Synthetic raw streams invert the same calibration profile used at runtime and draw noise from the measured-model family used by the estimators; this is optimistic relative to unmodeled real sensor errors. Twelve independent trajectories are insufficient to claim general dominance; no search or rerun was used to improve these results.

## Corrections and review findings

1. **Recovery test race:** zeroing RECOVER_QUIET_S did not guarantee a nonnegative age when filesystem mtime was ahead of time.time. The temporary fixture now fixes both file mtimes and the host clock. It tests future timestamp rejection, rejection before 30 s, and recovery after 30 s. Production validation/checksum/recovery code is unchanged.
2. **S4 covariance Jacobian:** for the implemented left retraction, additive displacement has Jacobian -[p] with respect to rotation error. standard_covariance used the opposite sign for both p and v. The wrapper is corrected and tested by finite differences of upstream state_update with dense cross-covariances. Only exported uncertainty changes; internal P and nominal trajectories are unchanged. Historical S4 covariance claims require recomputation and are retained as historical artifacts.
3. **Heading definition:** prior metrics use the z component of log(R_true R_est^T), which equals heading error only approximately in suitable small-error conditions. The unified metric uses wrapped Euler yaw difference; a large-tilt regression distinguishes the two. Hand-rotation references are evaluated with accumulated vertical twist to avoid Euler singularities.
4. **Splits and old claims:** S4 and S5 use overlapping numeric training seed ranges, but different generator families; this alone does not prove identical-data leakage. Named S3 scenarios already influenced development and cannot be treated as fresh held-out evidence for a unified comparison. New seed IDs are disjoint from both training/validation/test seed sets; generator-family overlap remains an explicitly acknowledged limitation.
5. **Initialization:** S4 native initialization consumes an extra N_init window and estimates its own biases/attitude. The evaluation-only adapter supplies the same causal S1 nominal state and epoch to S4. All eight pipelines assert matching p/v/q/biases and output timestamps. Native uncertainty priors, S5 learned Q/P0 factors and estimator-specific states remain algorithm differences; this is not identical full covariance initialization. No truth is used to initialize any estimator, and no fitted trajectory alignment hides error.
6. **Prior tests reviewed:** baseline-mode tests compare S1/S2/S3 rows bit for bit; S4 tests compare zero-lever updates to upstream and cover the parallel-gravity rotation fix; S5 tests cover numpy/torch agreement and causality. These are useful implementation checks, not evidence of real robot accuracy or out-of-distribution detector performance. Existing absolute numerical baseline artifacts were not regenerated. A read-only comparison of all 48 matching named-case/method ATE values for S1/S2/S3/S5 gives a maximum absolute difference of **0.0 m** from the existing S5 summary (`baseline_preservation.json`).
7. **RINS-W description:** RESEARCH.md incorrectly called the integrated detector recurrent; it is a causal convolutional IMUNet. Description corrected; no architecture changed.

## Recommended S6 architecture (proposal only)

**Decision:** use the existing S3 error-state INS and calibration/integrity front end as the core, with separately gated NHC and stationary updates. **Alternatives considered:** replace it with S4, make S5 learned the default, or always enable S3 combined. **Reason:** S3 NHC-only has the best fresh median, but combined wins half the paired cases and helps at rest; no learned method establishes robust superiority.

- Keep the deterministic NHC-only path and the current combined path as explicit baselines. Gate ZUPT and ZARU independently: zero translation does not imply zero angular rate. Treat learned stationarity as advisory until robot-session precision/false-stop evidence supports it. IMU-only constant-velocity ambiguity cannot be solved by classifier confidence or by reusing filter velocity as independent evidence.
- Add independent wheel/UWB (later visual) observations at the existing fusion boundary to distinguish stops, forward motion and slip. Validate timestamps, sensor frames, measured lever arm and observation age. Wheel observations also need slip checks; no single wheel-speed cue is an oracle.
- Consider bounded causal learned NHC variance only as a later opt-in module, with deterministic fallback, physical variance bounds and innovation checks. Do not copy synthetic Q/P0 factors into production or equate a large learned variance with detected slip. This study does not justify immediately implementing that module.
- Preserve existing propagation and integrity behavior, covariance reset/Joseph-form updates and causal processing. Evaluate any S6 candidate with paired held-out **robot sessions**, external position/heading truth, slip episodes, slow/constant motion, sustained rest, and sensor faults. Predeclare false-ZUPT and covariance-consistency acceptance limits before tuning.
- Measure CPU p95/p99 and deadline misses on the target Pi before deployment. This evaluation provides PC evidence only. S6 remains unimplemented.

## Verification outcome

`python -m unittest discover -s tests -t .` ran once after the fixes: **375 tests in 338.680 s, OK (4 skipped)**. PowerShell wrapped unittest stderr as NativeCommandError and returned status 1; the captured unittest result itself reports no errors or failures. No full-suite rerun was performed. Focused timestamp regression and three new regression proofs passed before this run. See `../comparative_full_tests.log`. Final artifact checks follow completion of the real replays. No Git operations or Pi access occurred; the Git-backed worklog guard is deliberately not invoked under the user's prohibition. Direct checks cover duplicate record IDs, source/model identities, per-case coverage and raw checksums. After the full run, the new test class received optional-dependency skip guards for torch-free installations; its three tests were rerun and passed. No estimator code changed after the full-suite run.

