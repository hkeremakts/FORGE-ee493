# RINS-W (stage S4): handoff for S4.2 (training and evaluation)

Status on 2026-12-13: **S4 partially implemented** (S4.1 integration, record `maa-2026-12-13-rins-w-s4-1` in
`MehmetAliAkinci/LOG.md`). Current documentation: [README.md](README.md); upstream origin: [PROVENANCE.md](PROVENANCE.md).

## 1. Done in S4.1

- Upstream RINS-W (commit 35fa92c, MIT) vendored in `upstream/` with a minimal, marked patch.
- `StreamingIEKF`: causal per-sample form of upstream `BaseIEKF.forward` (identical to 1e-12), optional lever arm.
- `ImuNetZuptDetector`: upstream IMUNet run causally sample by sample (streaming == batch), optional stride.
- Model loading with a model card; KAIST weights and untrained networks refused; labelled heuristic fallback (S2
  detector).
- `RinsWPipeline` on the existing calibration (profile B), mounting, timestamps and gap handling; replay and
  simulated-live CLI; output CSV + metadata with the detector provenance on every row.
- 27 focused tests (`tests/test_rins_w.py`); the S0-S3 code is untouched.

## 2. Not done (S4.2 scope)

1. **Labelled RAPTOR data.** Needs robot motion sessions (RESEARCH.md S7) with stationary / moving labels at 100 Hz
   (from wheel encoders, an external reference, or hand labels on clear stops). Split by session: train / validation
   / test before any tuning.
2. **Train IMUNet** with `RAPTOR_NET_PARAMS` (input width 6: gyro rad/s, accel m/s^2, body FLU, calibrated, profile
   B). Reuse upstream `losses.py` (BCE with positive weight) and the upstream normalisation (`set_normalized_factors`
   from training-set mean and std). Write a RAPTOR dataset/training script (upstream `learning.py` and `dataset.py`
   are KAIST-specific and were not vendored). Weights stay out of Git (store with checksums, as the raw data);
   write the model card (`raptor-rins-w-model-card/1`, fields in `detector.py`, `training_record_id` = the LOG id).
   Check: validation precision / recall of stops; then `python -m algorithms.rins_w check-weights W --model-card C`.
3. **Tune the pseudo-measurement std** (`pseudo_measurement_std_m_s`; upstream constant 1, 2, 3 m/s). On synthetic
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

## 3. Known issues and decisions to revisit

- The heuristic fallback inherits the S2 false-stop problem during constant-velocity cruising (curves: 2038 ZUPT
  steps vs 402 truly stationary). S3 solved it with a speed guard; RINS-W relies on the trained detector instead.
  Do not add the guard to the RINS-W path unless the trained detector also needs it (record the decision).
- Upstream `SO3.from_2vectors` returns NaN for exactly parallel vectors (only happens with synthetic, noise-free
  gravity along z). Real data never hits it; tests use a small tilt.
- `N_init` = 200 instead of the upstream 1000: revisit if the bias initialisation is noisy on real data.
- `requirements.txt` does not list torch (the recorder and S1-S3 do not need it); add a separate requirements file
  for S4 when the Pi install is verified.
