# S6 hybrid IMU-only INS checkpoint

Updated 2026-12-14. **Complete** on branch `mehmetali/imu-s6-hybrid` (not merged into main); record `maa-2026-12-14-s6-hybrid`.

- Code: `raptor/IMU/algorithms/hybrid_ins/`; configs `configs/ins/hybrid_ins.yaml` (S6 deterministic 0.1.0) and `configs/ins/hybrid_ins_s3_nhc.yaml` (S3 NHC-only behind the fusion interface).
- Evaluation: `cd raptor/IMU; python -m algorithms.hybrid_ins evaluate all --workers 4` (about 3 min; outputs `results/hybrid_ins/`, never overwritten). Acceptance criteria fixed before any run: `analysis/hybrid_evaluation/acceptance.py`.
- Replay / live / benchmark: `python -m algorithms.hybrid_ins replay RECORDING`, `python -m algorithms.hybrid_ins live --simulate --duration-s 60`, `python -m algorithms.hybrid_ins benchmark`, `python -m algorithms.hybrid_ins validate`.
- Outcome: 9/10 criteria pass; AC6 covariance consistency fails. S3 stays recommended; use the S3 NHC-only preset as the IMU core for UWB fusion.
- Not done: learned ablations (S5 `model.npz` local-only; torch not installed), real-recording regression (raw data local-only), Pi timing.

Previous checkpoint (unified S1-S5 evaluation, complete): record `maa-2026-12-14-unified-s1-s5-complete`, outputs `raptor/IMU/results/comparative_evaluation/`.

Open: robot sessions with ground truth; measured mounting / lever arm; Pi latency; UWB+IMU fusion (next priority).
