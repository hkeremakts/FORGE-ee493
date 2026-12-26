# Current state - MehmetAliAkinci (localization, state estimation, sensor fusion)

2026-12-26: Simulation/ is a working Webots platform (current robot model, real estimators through an adapter, faults, replay, Turkish page). All its tests PASS on Windows; Linux untested. The earlier baseline is in Simulation/baseline/. Open: anchor survey, IMU position, mass and friction, camera calibration. One fusion test fails on this computer because of an old local recording. See Simulation/README.md and maa-20261226-webots-platform.

2026-12-17: Stationary WGM tag display added to uwb_ins. Offline checks only. Live Pi validation pending.

2026-12-15: Fusion browser has independent RMSE and sample SD tables under İstatistikler. Refresh to load. No changes to the estimator or recording format.

2026-12-15 turn audit: S3 Erken ZUPT now limits repeated indirect heading corrections below 0.15 m/s and 10 deg/s. Added continuous signed turn display and surfaced latched IMU failures. No Pi deployment. No physical heading reference. See maa-2026-12-15-turn-integrity.

2026-12-15: Experimental S3 stop recovery after braking tested offline. On denemesel, peak radius after 186 s fell from 3.877 to 0.644 m. Final radius remained 0.620 m. No release on the valid denemesel2 prefix (through session second 94). Heading and sideways error remain open. No deployment.

2026-12-15: Fusion map now shows each link and the active T2/IMU height. Set tag_z for the raised platform before recording. No physical height was assumed or written to the arena file.

Overnight IMU-only research (2026-12-15, maa-2026-12-15-overnight-imu-adaptive).
New experimental profiles: IMU > S3 > Adaptive Board (deneysel) / Adaptive Robot (deneysel).
Default unchanged; replay of 5 recordings x 3 modes with the default is identical to the previous code.
Offline replay: SDD slide median Y -0.97 m (S3 +4.80), CP peak 0.63 m (S3 11.07, Erken ZUPT 0.80).
Erken ZUPT stays better on both Demo1 recordings and on synthetic turns. No hardware run yet.
Report: fusion/imu_research/OVERNIGHT_IMU_RESEARCH.md. Morning protocol: fusion/SABAH_IMU_TEST_REHBERI.md.
Not committed: the profiles depend on uncommitted earlier work (S3_stop_recovery, motion diagnostics).

SDD 033822 sideways-motion audit (2026-12-15, maa-2026-12-15-sdd-033822).
Standard S3 assumes negligible sideways body velocity. During a reported -Y
slide the IMU still faced roughly +X. Disabling lateral NHC at 179 s in offline
replay recovered the Y displacement but left 25 cm of X drift. Disabling it
throughout worsened early cross-track error. Test a separate board profile
before changing robot defaults. No live changes.

Adaptive post-turn stop recovery (2026-12-15, maa-2026-12-15-turn-stop).
Select IMU > S3 > Erken ZUPT (deneysel) before starting the experiment.
A recent turn followed by growing estimated speed at detector rest can release
the speed guard early. The default mode is unchanged. See fusion/uwb_ins/README.md.
Offline CP replay only. No Pi deployment.

CP 031033 turn audit (2026-12-15, maa-2026-12-15-cp-031033).
The first post-turn stop crossed the 0.2 m/s speed guard. A one-second hold in
offline replay reduced peak radius from 11.35 to 0.80 m. No live change.
Validate against constant-speed travel before adopting a shorter hold.

Selectable MPU accelerometer range (2026-12-15, maa-2026-12-15-mpu-range).
From MehmetAliAkinci run `.\fusion\fusion_live.ps1 -AccelRangeG 4` to request ±4 g.
The default remains ±2 g. Finish any active recording before changing range.
If the Pi program is already running, stop it first with `.\fusion\fusion_live.ps1 -Stop`.
Verify imu_sensor.range_g and imu_sensor.accel_lsb_per_g in session.json.
Hardware accuracy and the built-in S3 calibration at ±4 g remain unverified.

Accelerometer bias experiment (2026-12-15, maa-2026-12-15-bias-step).
The optional --limit-accel-bias flag bounds each internal ESKF bias correction.
Default off. Demo1 comparison commands are in fusion/uwb_ins/README.md.
Validate on an independent measured route before deployment.

NHC tilt experiment (2026-12-15, maa-2026-12-15-nhc-tilt).
IMU-only S3_stop_recovery now accepts --set inertial.protect_nhc_tilt=true.
Demo1 commands are in fusion/uwb_ins/README.md. Keep off by default until independent
runs confirm the observed stop errors and check transient motion.

Stop correction experiment (2026-12-15, maa-2026-12-15-stop-xy).
The IMU-only Demo1 option `--limit-stop-xy` reduces 100 ms jumps but barely changes
one-second displacement and slows zero-velocity convergence. Default off.
See fusion/uwb_ins/README.md for replay. Investigate pre-stop velocity drift next.

Optional IMU-only NHC limit (2026-12-15, maa-2026-12-15-nhc-xy).
Demo1 diagnostic flag `--limit-nhc-xy` scales the full NHC gain when the proposed XY
correction exceeds 0.20 m. Default off. See fusion/uwb_ins/README.md for replay.
Both peak jumps coincide with stop gravity updates. Inspect those next.

Demo1 heading audit (2026-12-15, maa-2026-12-15-leg-heading).
From this folder, set the session to fusion/data/sessions/Demo1_r1_20261215_002825.
Run `python -m fusion.uwb_ins.demo1_legs SESSION` for per-second NHC comparisons and
`python -m fusion.uwb_ins.demo1_motion SESSION --yaw-deg -90` for the candidate initial heading.
Replace SESSION with the session path. Recorded yaw was 0 in both runs. Verify physical +X
at startup before changing live settings. The -90 hypothesis fits only the second recording.

Demo1 IMU motion audit (2026-12-15, maa-2026-12-15-motion-legs).
Run `python -m fusion.uwb_ins.demo1_motion fusion/data/sessions/Demo1_r1_20261215_002825`
or substitute 001718. Optional `--csv new_file.csv` preserves raw positions and statuses beside
retrospective XY. Two legs in 002825 reverse the expected X displacement. Check body axes,
tilt and side motion on measured straight and turning runs. No live changes. See LOG.md.

Experimental stop gravity correction (2026-12-15, maa-2026-12-15-stop-gravity).
S3 / Erken ZUPT stop XY RMSE reached 0.53 / 1.85 m on the two Demo1 development recordings.
IMU estimates can still jump by metres. No continuous truth, deployment or default change.

S3 stop recovery follow-up (2026-12-15, maa-2026-12-15-stationary-yaw). The experimental
mode limits direct heading corrections during ZUPT/ZARU, including recovery retries.
Demo1 IMU heading deviation averaged 2.11 / 5.62 degrees from the nearest right angle.
XY RMSE was 4.03 / 4.83 m. Second-run targets are approximate. No Pi or default change.

Experimental S3 stop recovery (2026-12-15, maa-2026-12-15-s3-early-stop) is selectable in the
local IMU catalog as S3 / Erken ZUPT (deneysel). No Pi deployment or default change.
Demo1 IMU-only stop RMSE improved to 4.70 / 4.71 m, but first-run heading error increased.
Test rough-to-smooth cruising and marked stops before promotion. See fusion/uwb_ins/README.md.

Default IMU core changed in source 2026-12-14 (`maa-2026-12-14-default-zupt-zaru-startup-norm`, not deployed):
`S3_nhc_zupt_zaru` with detector norm reference from the at-rest startup window (profile B |f| ~ 9.90 m/s^2 at rest
failed the 0.042 m/s^2 test against 9.80665). Offline replay only; Pi redeploy and hardware check pending; not committed
(unrelated files already staged).

Deployment completed 2026-12-14: current backend running on Pi; localhost:8090 /state confirms
`raptor.diagnostics/1` and `raptor.motion/1`, session `6fede9e6`. Configuration and recordings
preserved; S3/nhc restored; GUI left running. Deployment record: `maa-2026-12-14-deploy-live-diagnostics`.
This supersedes the deployment-pending note below; no accuracy tests or Git writes.


Latest live diagnostic follow-up (2026-12-14, `maa-2026-12-14-live-api-motion-diagnostics`):
local `/state` confirms fresh INVALID messages omit coordinates; running backend differs from
patched source. Station reattachment does not deploy code. Added explicit API mismatch notice
and IMU detector / velocity / ZUPT / ZARU telemetry with all-sample counters; no thresholds changed.
S3/nhc (also S6/s3_nhc) disables ZUPT/ZARU. Deployment/restart and hardware validation remain pending
approval; no Git writes. This qualifies earlier statements that the diagnostic fix works live.


Updated 2026-12-14 (UWB + IMU fusion; live localization page). Short pointer file; the record of decisions and evidence is [LOG.md](LOG.md).

Current GUI fix on main `7fe7260` (uncommitted by request): fresh finite INVALID estimates display as red diagnostic positions, separate from navigation and trails, with original estimate time, sigma, heading and reason. Status rows use the same estimates. Calibration text: 30 s; Pi dependency: `python3-numpy`. Targeted local tests only; no Pi access. Record: `maa-2026-12-14-gui-invalid-diagnostics`. Older branch/commit-pending notes below are historical.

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
