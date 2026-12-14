# S6 hybrid INS - handoff

Updated 2026-12-14, record `maa-2026-12-14-s6-hybrid`, branch `mehmetali/imu-s6-hybrid` (not merged).

Done: module, configuration (`configs/ins/hybrid_ins.yaml` 0.1.0, preset `hybrid_ins_s3_nhc.yaml`), predeclared
acceptance (`analysis/hybrid_evaluation/acceptance.py`), development / validation / previous held-out runs
(`results/hybrid_ins/`), report, 12 unit tests (`tests/test_hybrid_ins.py`).

Outcome: 9 of 10 criteria pass; AC6 covariance consistency fails (5 of 24 validation trajectories with NEES/dof > 10,
all slow motion or mounting error). Decision: S3 stays recommended; fusion core = S3 NHC-only preset behind the S6
interface. No re-tuning after validation; do not re-tune S6 on the same seeds.

Not done (reason): S6 adaptive covariance ablation (S5 `model.npz` local-only), S6 learned stationarity ablation (no
torch here; S4.2 weights on the team drive, not in `models/rins_w/s42/`), real-recording replay regression (raw
recordings local-only), Pi timing (needs authorization).

Next: UWB+IMU fusion using `FusionState` and `apply_measurement()`; then re-run `python -m algorithms.hybrid_ins
evaluate` with UWB-aided variants and with robot sessions. To run the learned ablations locally: install the S5 bundle
under `models/ai_imu/aiimu_family_v1_pilot2/` and the S4.2 bundle under `models/rins_w/s42/` (with torch), then
`python -m analysis.hybrid_evaluation validation --out results/hybrid_ins_learned` (outputs are never overwritten).
