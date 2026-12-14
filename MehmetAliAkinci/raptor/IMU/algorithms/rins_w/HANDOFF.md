# RINS-W (stage S4): handoff after S4.2 (pilot training and synthetic evaluation)

Status on 2026-12-13: **S4 partially implemented**. S4.1 integration (record `maa-2026-12-13-rins-w-s4-1`) and S4.2
pilot training + synthetic evaluation (record `maa-2026-12-13-rins-w-s4-2`) in `MehmetAliAkinci/LOG.md`. Current
documentation: [README.md](README.md); upstream origin: [PROVENANCE.md](PROVENANCE.md); S4.2 results:
`results/rins_w/report.md` (all numbers SYNTHETIC).

## 1. Done in S4.1

- Upstream RINS-W (commit 35fa92c, MIT) vendored in `upstream/` with a minimal, marked patch.
- `StreamingIEKF`: causal per-sample form of upstream `BaseIEKF.forward` (identical to 1e-12), optional lever arm.
- `ImuNetZuptDetector`: upstream IMUNet run causally sample by sample (streaming == batch), optional stride.
- Model loading with a model card; KAIST weights and untrained networks refused; labelled heuristic fallback (S2
  detector).
- `RinsWPipeline` on the existing calibration (profile B), mounting, timestamps and gap handling; replay and
  simulated-live CLI; output CSV + metadata with the detector provenance on every row.
- 27 focused tests (`tests/test_rins_w.py`); the S0-S3 code is untouched.

## 2. Done in S4.2 (synthetic only)

- Training tooling `analysis/rins_w_evaluation/` (reuses upstream IMUNet, VLoss, normalisation and add_noise):
  labelled synthetic trajectories from the existing VehicleTrajectory generator with the measured MPU6500 noise model
  and calibration profile B; train / val / test split by whole trajectories (64 / 16 / 16, disjoint seeds); bounded
  pilot training with early stopping (12 epochs, 256 s CPU); model card + normalisation + SHA-256 in
  `results/rins_w/` (weights outside Git, project file storage `raptor-s4-rins-w/model/`).
- Result: the pilot network is **not** an improvement (acceptance rule fixed before the evaluation failed on both
  parts). Held-out test, threshold 0.98: precision 0.94, recall 0.07, F1 0.13 (heuristic 0.34). It almost never
  exceeds 0.98: no ZUPT on 14 of 16 named scenarios and on the stationary replay. **The heuristic fallback stays the
  runtime default.**
- `SO3.from_2vectors` fixed for parallel / nearly parallel / antiparallel vectors (marked patch, regression tests).
- `N_init` = 200 checked on the validation trajectories against 50 and 100: best gyro-bias error and RMSE; tilt error
  <= 0.31 deg; window at rest on 16/16 trajectories (initial rest after the 30 s startup is 2.5-5 s there).
- Pseudo-measurement std tuned on the validation trajectories only (`dev_tuning.py`): 1, 1, 1 m/s (config 0.2.0).
  Marginal (mean RMSE 2.19 m vs 2.26 m upstream); tighter values help the median trajectory but hurt the worst ones
  because of the heuristic's false ZUPTs at constant velocity.
- The two failures of the full suite were test problems, fixed in the tests (LOG S4.2).

## 3. Not done (next)

1. **Labelled RAPTOR data.** Needs robot motion sessions (RESEARCH.md S7) with stationary / moving labels at 100 Hz
   (from wheel encoders, an external reference, or hand labels on clear stops). Split by session: train / validation
   / test before any tuning.
2. **Retrain IMUNet on robot data** (tooling exists: `python -m analysis.rins_w_evaluation train`; replace the
   synthetic trajectory source with labelled sessions, keep the split by session). Original S4.1 plan: train with `RAPTOR_NET_PARAMS` (input width 6: gyro rad/s, accel m/s^2, body FLU, calibrated, profile
   B). Reuse upstream `losses.py` (BCE with positive weight) and the upstream normalisation (`set_normalized_factors`
   from training-set mean and std). Write a RAPTOR dataset/training script (upstream `learning.py` and `dataset.py`
   are KAIST-specific and were not vendored). Weights stay out of Git (store with checksums, as the raw data);
   write the model card (`raptor-rins-w-model-card/1`, fields in `detector.py`, `training_record_id` = the LOG id).
   Check: validation precision / recall of stops; then `python -m algorithms.rins_w check-weights W --model-card C`.
3. **Re-tune the pseudo-measurement std on robot development sessions** (S4.2 synthetic choice 1, 1, 1 m/s;
   upstream constant 1, 2, 3 m/s). On synthetic
   data 0.05 m/s with oracle stops gave < 0.1 m RMSE; S3 uses 0.02 m/s. Tune on development sessions only.
   BBBNet training is optional and needs the same data; the paper used it, the public release did not.
4. **Mounting and lever arm** must be measured (same blocker as S3) and set in `configs/mounting/` and
   `lever_arm_m`.
5. **Raspberry Pi ARM64.** torch has official aarch64 CPU wheels on PyPI for CPython 3.9-3.13; the Pi's Python
   version and a wheel for it are unverified. Steps (need authorization): install `torch` (CPU) in the venv, run
   `python -m unittest tests.test_rins_w`, then time `live --simulate` (PC: 0.56 ms mean, 1.4 ms p99 per sample,
   the CNN dominates; `detector.stride` > 1 is the knob if the Pi is too slow). Fallback if torch cannot be
   installed: export the trained IMUNet weights to numpy and re-implement only the forward pass, keeping the
   streaming == batch test as the acceptance check.
6. **Hardware live runner** (`live` without `--simulate` exits 3): reuse the S1-S3 live reader.
7. **Evaluation** in the common S7 module: ATE / RTE, drift per distance, heading, NEES, Pi timing; compare to
   S1-S3 on the same sessions, same calibration profile.

## 4. Known issues and decisions to revisit

- The heuristic fallback inherits the S2 false-stop problem during constant-velocity cruising (curves: 2038 ZUPT
  steps vs 402 truly stationary). S3 solved it with a speed guard; RINS-W relies on the trained detector instead.
  Do not add the guard to the RINS-W path unless the trained detector also needs it (record the decision).
- The alignment window (first `N_init` = 200 ready samples, 2 s) is not checked for rest: the robot must stay still
  for 32 s at power-up (30 s calibrator window + 2 s). A check with the stationary detector is a cheap next step.
- RINS-W position covariance is not consistent when false ZUPTs occur (NEES far above 3); no pseudo std fixes that.
- Retraining ideas (not tried, bounded pilot only): calibrate the probability (threshold from validation instead of
  the upstream 0.98), longer training, real robot data with wheel/motor vibration, which may separate cruise from
  rest; synthetic data cannot.
- Simulated live with the learned detector on the PC: 4 ms mean per sample, 99 overruns of 2000 at 100 Hz (the
  heuristic path: 1.5 ms). On the Pi use `detector.stride` > 1 or a numpy forward pass.
- `requirements.txt` does not list torch (the recorder and S1-S3 do not need it); add a separate requirements file
  for S4 when the Pi install is verified.
