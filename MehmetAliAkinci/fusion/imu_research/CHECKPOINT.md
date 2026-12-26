# Overnight IMU research checkpoint (2026-12-15)

Resume point for another agent. Offline only: no Pi, no deploy, no defaults changed, raw sessions untouched.

## Done
- Baseline snapshot of the pre-existing uncommitted work: `git stash create` object 1343b72 (not applied, not stored).
  Pre-existing changes are NOT ours; never commit them as part of this task.
- Dataset audit: `python -m fusion.imu_research audit` -> results/dataset_audit.md (split recorded before tuning:
  dev = Demo1_001718, cp_031033; val = Demo1_002825, sdd_033822; holdout = sd_033313, Imucodex_030318;
  regression = the rest).
- Replay harness (IMU events only, live engine): fusion/imu_research/replay.py.
- New experimental profiles S3_adaptive_board / S3_adaptive_robot: raptor/IMU/algorithms/hybrid_ins/adaptive.py,
  registered in fusion/uwb_ins/inertial.py (+ inertial.adaptive override string in config.py, filter.py).
  GUI: S3 modes adaptive_board / adaptive_robot (estimator_ui.py, gui_core.py), adaptive row in IMU details
  (web/index.html), motion.adaptive in records (filter.py).
- Synthetic suite Z01-Z30 + R01-R02: fusion/imu_research/synthetic.py (MPU6500 noise measured at rest).
- Benchmark: python -m fusion.imu_research benchmark [--seeds dev|eval|quick].
- Tests: fusion/tests/test_imu_research.py.

## Key findings so far
- ISS (rest-anchored free strapdown) must compensate bias revealed by rotation (quiet-window mean x S/psi);
  without it the cruise guard blocked true post-turn stops (CP peak radius 16 m).
- A_core_off reproduces S3 bit-for-bit on synthetic Z28 (consistency of the shared core).
- Quiet constant-speed cruise (Z16) is unobservable IMU-only: every variant applies false ZUPT. Documented limit.

## Next
Dev benchmark -> tune on dev seeds/sessions only -> eval seeds + val sessions -> holdout once -> figures -> reports.

## 2026-12-15 late update
- Dev benchmark (dev0) showed Demo1 regression (peak 37 m vs Erken 2.9 m): added ISS invalidation on jolt/saturation
  (3 m/s^2) and Erken ZUPT fallback (`s3_recovery_fallback`); A_core_off keeps it off (S3 equivalence still exact).
- rest_position_hold and soft_zupt refuted on Z01/Z29 -> default off in both profiles.
- Default-config regression: 5 recordings x 3 modes identical old vs new (scratchpad regcmp.py).
- raptor/IMU tests 388 OK (4 skipped); fusion tests 206/207 (known pre-existing test_replay_runs_and_reports).
- New: optimize.py, figures.compare, CLI `compare`, SABAH_IMU_TEST_REHBERI.md, test for jolt (13 tests OK).
- Running: eval benchmark + figures + optimize board (task bs2aqaeca). Then: report, LOG final, README/STATE/HANDOFF.
- Git: no commit (new profiles depend on uncommitted pre-existing S3_stop_recovery work) -> report blocker.

## 2026-12-15 final
- Eval benchmark done (results/benchmark_eval.md, benchmark_stats.md); optimizer kept defaults; figures regenerated.
- Docs: OVERNIGHT_IMU_RESEARCH.md, ../SABAH_IMU_TEST_REHBERI.md, uwb_ins/README section, README/CURRENT_STATE/HANDOFF
  paragraph, LOG maa-2026-12-15-overnight-imu-adaptive (final). Guard: only pre-existing >50 MB local files.
- Pending only: final fusion suite rerun result; no commit (dependency on uncommitted earlier work).
