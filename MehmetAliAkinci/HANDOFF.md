# Unified S1-S5 continuation checkpoint

Updated 2026-12-14 (Claude Code, continuing the interrupted Codex run). **Complete**; record `maa-2026-12-14-unified-s1-s5-complete` (follows `maa-2026-12-14-unified-s1-s5-review`).

- S4 bundle: `raptor/IMU/models/rins_w/s42/` (Git-ignored), `raptor_imunet_s42.pt` SHA-256 e170233f... = committed `results/rins_w/model_card.json`; loads.
- Timestamp race: `tests/test_validate.py` fixture controls file mtimes and `time.time`; `analysis/validate_dataset.py` unchanged (30 s guard kept). 15/15 isolated reruns pass.
- S4 reported covariance sign: `algorithms/rins_w/filter.py` `standard_covariance` (finite-difference test `tests/test_comparative_evaluation.py`); filter state and P unchanged.
- Evaluation: `cd raptor/IMU; python -m analysis.comparative_evaluation --workers 4` (about 15 min; `--resume` reuses per-case JSON only if all computation sources, configs and models match). Outputs `results/comparative_evaluation/` (report.md, review.md with the S6 proposal, results.csv/json, summary.json, latency.csv/json, manifest.json, two PNG plots, run.log, full_tests.log).
- Real-data selection: GXVALN90 rejected by the shared S1 startup check (motion in the startup window; caused the earlier crash) -> GXVALP90.
- Full suite after the fixes: 375 tests OK (4 skipped: allantools; 3 POSIX-signal tests).

Open: robot sessions with ground truth; measured mounting / lever arm; Pi latency; S6 not implemented (proposal only).
