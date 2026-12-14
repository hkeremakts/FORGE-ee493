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

Final run (2026-12-14, Claude Code, continuing the interrupted Codex run): `python -m analysis.comparative_evaluation
--workers 4` from a fresh output, all 28 cases (12 held-out, 8 S3 development, 4 S2 development, 4 real recordings)
plus the latency benchmark, exit 0, log `run.log`. The earlier run had stopped in the real-data part:
`RuntimeError: S1_strapdown: no navigation outputs` on GXVALN90, whose stationary startup window the S1 initializer
rejects (`accel_std_exceeded`, `accel_deviation_exceeded`). Real-recording selection now takes, per axis, the first
registered validation rotation whose startup window the shared S1 initializer accepts (decided before any method runs;
GXVALN90 -> GXVALP90; rejection recorded in `manifest.json`). The resume fingerprint now covers computation sources
only (path-normalized; report rendering and the entry point excluded). The 12 held-out numbers are identical to the
interrupted run's checkpoints.

`python -m unittest discover -s tests -t . -v` ran once after all fixes: **375 tests, OK (4 skipped)**, log
`full_tests.log`. Skipped: `test_characterization.Allan.test_against_allantools` (allantools not installed),
`test_recorder.GracefulStop` hard-kill / SIGINT / SIGTERM (POSIX signals; Windows PC). `test_recover_interrupted`
passed 15 of 15 isolated reruns after the fixture fix (`analysis/validate_dataset.py` unchanged). No Git operations
or Pi access.
