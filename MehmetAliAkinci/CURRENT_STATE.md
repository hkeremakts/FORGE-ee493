# Current state - MehmetAliAkinci (localization, state estimation, sensor fusion)

Updated 2026-12-14 (simple final_fusion; UWB + IMU fusion; live localization page). Short pointer file; the record of decisions and evidence is [LOG.md](LOG.md).

## Simple IMU + UWB fusion (2026-12-14, `final_fusion/`, branch `mehmetali/final-fusion`, record `maa-2026-12-14-final-fusion`)

[`final_fusion/`](final_fusion/README.md): independent of S1-S6 and `fusion/`; from-scratch IMU dead reckoning (Hampel, rest calibration with measured g0 ~10.41, median/MAD stillness, ZUPT/ZARU, gyro heading, chip-reset handling) on `Imu_locations/imu_driver.py`; UWB from the live-map estimator; 2-D KF x, y, vx, vy with gating, ZUPT gate + UWB veto, coasting (DEGRADED 1 s, NO_FIX 5 s), heading correction from the UWB track; live map page with UWB / IMU / fused; record, replay, SİMÜLE. One command from the PC: `final_fusion\final_fusion.ps1`. Synthetic: fused RMS 0.022-0.024 m vs UWB 0.078-0.090 m; real static recordings: no drift. **Not run on the Pi or a moving robot.** 17 tests OK.

## UWB + IMU error-state fusion (2026-12-14, `fusion/uwb_ins/`, record `maa-2026-12-14-uwb-imu-eskf`)

[`fusion/uwb_ins/`](fusion/uwb_ins/README.md): one ESKF = the S3 NHC-only preset behind the S6 interface (S1-S6 selectable; S4/S5 IMU-only), direct calibrated per-anchor UWB range updates (solver-fix position updates selectable), tag lever arm, anchor XYZ, latency compensation, innovation gating with w-test, solver-residual anchor exclusion, re-initialisation, covariance floor, NIS consistency, VALID / DEGRADED / INVALID status with reasons; UWB-only / IMU-only / fused modes; replay, simulated live, live on the existing reader threads, Pi bundle (`pack`). **Synthetic only** (12 held-out trajectories per scenario): median tag RMSE fused range 0.030-0.061 m vs UWB-only 0.064-0.386 m; NLOS 0.039 vs 0.386 m; NEES/2 0.68-1.30 except anchor mismatch 7.3. No real UWB+IMU data: the 2026-12-10 sessions have no UWB ranges and fail the S0 startup. Pi not accessed. The browser fusion (`fusion/` 0.2.0) is unchanged.

## Live localization page (2026-12-14, branch `mehmetali/localization-gui-update`, merged locally, commit pending; backend: `fusion/uwb_ins` via `gui_core.py`)

The existing fusion page ([fusion/README.md](fusion/README.md)) now shows heading, update rate, validity and calibration / initialization / disconnection / degraded states per source, labels simulated data, and has an S1-S6 IMU estimator selector (recommended S3 NHC-only). Selections are sent only when the backend reports them as supported ([GUI_CONTRACT.md](fusion/GUI_CONTRACT.md)); the current backend does not, so the page names the running `imu.algorithm`. Tests: 129 fusion tests OK (PC, no hardware). Next: backend side of the contract.

## S6 hybrid IMU-only INS (2026-12-14, merged into main at 1ac4da2)

[`algorithms/hybrid_ins/`](raptor/IMU/algorithms/hybrid_ins/README.md) ([report](raptor/IMU/results/hybrid_ins/report.md), [HANDOFF](raptor/IMU/algorithms/hybrid_ins/HANDOFF.md)): S3 core with independently gated ZUPT (stop-consistency guard), ZARU (own gyro gate) and NHC (deferred only to an accepted ZUPT); optional bounded S5 covariance and S4 ZUPT veto (off; not evaluated: weights / torch unavailable here); `FusionState` and `apply_measurement()` for UWB/VIO. S3 gating reproduces S3 bit for bit. Synthetic validation, 24 fresh seeds: median ATE S6 0.255 m, S3 NHC-only 0.501 m, S3 combined 0.682 m; false ZUPT 277 vs 1274; 9 of 10 predeclared criteria pass, **covariance consistency fails** (5 trajectories NEES/dof > 10 vs 0 for S3 NHC-only). Decision: S3 stays recommended; fusion core = S3 NHC-only preset `configs/ins/hybrid_ins_s3_nhc.yaml` behind the S6 interface; S6 deterministic stays opt-in. Next: UWB+IMU fusion.

## Unified S1-S5 independent review (2026-12-14)

Common-input evaluation: [comparative_evaluation](raptor/IMU/analysis/comparative_evaluation/) ([report](raptor/IMU/results/comparative_evaluation/report.md), [review and S6 proposal](raptor/IMU/results/comparative_evaluation/review.md)); one command `python -m analysis.comparative_evaluation --workers 4` (complete: 12 fresh seeds, 12 development scenarios, 4 real recordings, latency). Simulation, fresh median horizontal ATE: S1 4.658 m, S2 4.050 m, S3 NHC-only 0.705 m, S3 combined 1.132 m, S4 heuristic 1.553 m, S4 learned 5.051 m, S5 fixed 1.009 m, S5 learned 0.903 m. S5 learned beats fixed on only 5/12 paired cases (geometric mean ratio 1.067); a smaller median is not broad superiority. S3 combined beats NHC-only on 6/12 (geometric ratio 0.863), despite its worse median. Paired against S3 NHC-only, S5 learned wins 3/12 (x1.99) and S4 heuristic 4/12 (x2.44). S4 heuristic: 12897 false ZUPT updates on the held-out set. PC latency mean: S1-S3 0.25-0.29 ms, S5 0.32-0.36 ms, S4 2.9 ms (heuristic) and 7.0 ms (learned) per sample. Preferred IMU-only estimator stays S3 (NHC-only or combined, not separable on this evidence); no runtime default changed.

The S4 bundle is verified and installed in ignored `models/rins_w/s42/`. Timestamp recovery regression is deterministic; production integrity guards unchanged. S4 exported covariance signs corrected by finite-difference proof; native state estimates unchanged. The evaluation shares nominal initialization using an S4-only evaluation adapter; native covariance priors remain method-specific. No retraining, Pi or Git access. Full suite after the fixes: 375 tests OK (4 skipped). Continuation: [HANDOFF.md](HANDOFF.md).

## IMU navigation stages (`raptor/IMU/`, roadmap [RESEARCH.md](raptor/IMU/RESEARCH.md))

| stage | status | entry point |
|---|---|---|
| S1 strapdown INS baseline | done (offline; live runner not hardware-validated) | `algorithms/baseline_ins/` |
| S2 ZUPT/ZARU ESKF | done (offline + synthetic; no moving-robot validation) | `algorithms/zupt_zaru_ins/` |
| S3 NHC-aided ESKF | done for the offline scope (synthetic, static and hand-rotation recordings, simulated live); not validated on a moving robot; Pi not measured | `algorithms/nhc_ins/` ([README](raptor/IMU/algorithms/nhc_ins/README.md), [HANDOFF](raptor/IMU/algorithms/nhc_ins/HANDOFF.md), [report](raptor/IMU/results/nhc_ins/report.md)) |
| S4 RINS-W | partially implemented (S4.1 integration; S4.2 synthetic pilot): upstream IEKF and IMUNet integrated, causal replay and simulated live; pilot IMUNet trained on synthetic data only and **failed** the acceptance rule, so the labelled heuristic fallback stays the default; pseudo std tuned on synthetic validation data; needs torch; Pi not measured | `algorithms/rins_w/` ([README](raptor/IMU/algorithms/rins_w/README.md), [HANDOFF](raptor/IMU/algorithms/rins_w/HANDOFF.md), [PROVENANCE](raptor/IMU/algorithms/rins_w/PROVENANCE.md), [S4.2 report](raptor/IMU/results/rins_w/report.md)) |
| S5 AI-IMU dead reckoning | done offline (upstream IEKF reused; causal covariance network trained on synthetic data only; held-out synthetic evaluation, static / hand-rotation replay, simulated live); not validated on a moving robot; Pi not measured; learned beats fixed covariance but not S3 | `algorithms/ai_imu/` ([README](raptor/IMU/algorithms/ai_imu/README.md), [HANDOFF](raptor/IMU/algorithms/ai_imu/HANDOFF.md), [report](raptor/IMU/results/ai_imu/report.md), [model card](raptor/IMU/models/ai_imu/README.md)) |
| S6 hybrid IMU-only INS | experimental (offline, synthetic): 9/10 acceptance criteria, covariance consistency failed, S3 stays recommended; fusion interface ready; learned ablations not run; Pi not measured | `algorithms/hybrid_ins/` ([README](raptor/IMU/algorithms/hybrid_ins/README.md), [HANDOFF](raptor/IMU/algorithms/hybrid_ins/HANDOFF.md), [report](raptor/IMU/results/hybrid_ins/report.md)) |

Historical preferred IMU-only estimator (qualified by the fresh comparison above): **S3 NHC+ZUPT+ZARU** (`algorithms/nhc_ins/`). S4 and S5 are research baselines, independent
of each other. Synthetic evidence only: S4 (default heuristic detector) has a lower horizontal RMSE than S3 on 5 of 16
S4.2 scenarios (e.g. 11b vibration 1.54 vs 11.29 m) and a higher one on 11; S4 learned failed its acceptance rule; S5
learned is worse than S3 on 18 of 20 held-out trajectories (median ATE 0.63 vs 0.15 m).

## Blocking evidence gaps

- No robot motion recordings with ground truth; no recording with valid UWB ranges and IMU together.
- The IMU mounting and the NHC lever arm are not measured.
- No Raspberry Pi timing or live hardware run of S2/S3/S4/S5 (needs authorization); torch not installed on the Pi
  (S4 needs it; the S5 run time needs numpy only).
- No labelled stationary/moving RAPTOR data, so no validated RINS-W detector (the S4.2 synthetic pilot did not beat the heuristic).
- S5 weights are local only (`models/ai_imu/`, Git-ignored): upload to the team Google Drive and link them.
- Upstream AI-IMU pretrained KITTI weights are unavailable (dead Dropbox link); KITTI reproduction not done.

## Next actions

0. GUI integration done offline (record `maa-2026-12-14-gui-uwb-ins-integration`; `.\fusion_live.ps1` runs `fusion/uwb_ins`). Next: commit the merge, then Pi deployment and the physical tests P1-P7 in its README (needs an authorized Pi session); measure the tag / NHC lever arms and the range sigma first.
1. Measure the mounting and the lever arm.
2. Record and partition the robot motion sessions.
3. Re-tune the S3 values on robot development data; retrain the S5 network on robot sessions split by session.
4. Pi deployment, then `scripts/nhc.sh test`, `benchmark` and `live-sim`.
5. S4: retrain the IMUNet detector on labelled robot sessions (tooling in `analysis/rins_w_evaluation/`), re-tune the pseudo-measurement std on robot development data, check the alignment window for rest, time torch on the Pi.

## Validate fusion (from `MehmetAliAkinci/`)

```bash
python -m unittest discover -s fusion/tests -t .   # 137 tests, about 1.5 min
python -m fusion.uwb_ins evaluate --workers 4       # synthetic comparison, about 3 min
```

## Validate (from `raptor/IMU`)

```bash
python -m unittest discover -s tests -t .      # full suite (count and skips: latest LOG entry)
python -m algorithms.nhc_ins evaluate          # S3 evaluation, about 25 min
python -m algorithms.hybrid_ins evaluate all --workers 4   # S6 evaluation, about 3 min
python -m unittest tests.test_hybrid_ins -v    # S6, 12 tests
python -m unittest tests.test_rins_w tests.test_rins_w_evaluation -v   # S4, 34 tests (need torch)
python -m analysis.rins_w_evaluation evaluate  # S4.2 synthetic evaluation, about 16 min (needs the pilot weights)
python -m unittest tests.test_ai_imu -v        # S5, 22 tests (torch tests skip without torch)
python -m algorithms.ai_imu evaluate           # S5 evaluation, about 12 min (needs the local model bundle)
```
