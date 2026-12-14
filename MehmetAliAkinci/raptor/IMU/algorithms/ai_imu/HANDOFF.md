# AI-IMU (stage S5): continuation handoff

Updated 2026-12-14: **S5 complete for the offline scope** (record `maa-2026-12-14-ai-imu-s5`). Only the open items
below remain; they need data, hardware or authorization.

## Done
1. **Upstream** `third_party/ai-imu-dr` (git clone of https://github.com/mbrossar/ai-imu-dr, commit 32967812139a,
   MIT). Git-ignored, unmodified; `upstream.py` imports it with placeholders for absent matplotlib / termcolor / scipy
   / torch and one compat alias (`torch.gesv` -> `torch.linalg.solve`, removed in torch 1.2).
2. **Run time** (numpy): `navigator.py` = S1 front end (calibrator, startup leveling, gap / skip / saturation policy,
   outputs) + upstream `NUMPYIEKF.propagate/update` per sample; `IekfCovariance` maps the 21-state right-invariant P
   to the S1 15-state left error. Model: `model.py` (`CausalMesNet` streaming numpy, `ModelBundle` with SHA-256
   card check). Config: `configs/ins/ai_imu.yaml`, modes `fixed` / `learned`.
3. **S1 hook**: `StrapdownNavigator._propagate` extracted from `process()` (no behavior change; full suite 338 OK).
4. **Dataset**: `analysis/ai_imu_evaluation/dataset.py`, family_v1 = 60 trajectories (40 train / 8 val / 12 test),
   split by whole trajectory before training; stored in `datasets/synthetic/ai_imu/family_v1` (git-ignored).
5. **Training**: `train.py` reuses upstream `mini_batch_step`, `precompute_lost`, `set_optimizer`, criterion,
   max_grad_norm. Pilot 1 (absolute upstream `max_loss` = 20 + 3x grad-norm skip) accepted 0/5 steps -> stopped
   after epoch 1. Pilot 2 (per-window mean loss, batch-mean gradient, clipping only) DONE:
   `python models/ai_imu/run_pilot2.py` (`--resume` continues from checkpoint.pt); early stop after epoch 9, best
   epoch 4, validation loss 0.516 vs 4.314 with fixed covariance (epoch 0 untrained 4.106); 2387 s on 8 workers.
   Bundle `models/ai_imu/aiimu_family_v1_pilot2` (model.npz sha256 d2177d392237..., model.json, training_history.json,
   train.log); `configs/ins/ai_imu.yaml` `model:` points to it.
6. **Tests**: `tests/test_ai_imu.py` 22 pass (incl. Pi run-time without torch/scipy/matplotlib) (causality, numpy == torch filter within 2 mm, bundle checksum,
   gaps, static replay).
7. **Study**: `analysis/ai_imu_evaluation/study.py` + `report.py`; `python -m algorithms.ai_imu evaluate`.

## Results
See `README.md` (Results) and `results/ai_imu/report.md`. Held-out horizontal ATE median: S5 learned 0.63 m, fixed
1.36 m, S3 NHC-only 0.45 m, S3 NHC+ZUPT+ZARU 0.15 m. Learned beats fixed (12/20, x0.57), not S3.

## Reproduce (from `raptor/IMU`)
    python -m algorithms.ai_imu build-dataset        # family_v1 (Git-ignored)
    python models/ai_imu/run_pilot2.py               # pilot-2 bundle (torch, ~40 min, 8 processes)
    python -m algorithms.ai_imu evaluate             # results/ai_imu (~12 min)
    python -m unittest discover -s tests -t .        # 338 tests (4 skipped)

## Open (not feasible offline / needs authorization)
1. Upload `models/ai_imu/aiimu_family_v1_pilot2` to the team Drive; add the link to `models/ai_imu/README.md`.
2. Robot motion sessions with ground truth (S7); retrain split by session; re-evaluate vs S3.
3. Pi deployment: upstream clone at the pinned commit + bundle; `./scripts/ai_imu.sh test|benchmark|live-sim`.
4. Optional KITTI reproduction (pretrained weights link dead; pickle data link alive).
