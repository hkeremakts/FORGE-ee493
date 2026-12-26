# MehmetAliAkinci

Repository update (2026-12-26, maa-20261226-repo-update). Published in this update:
- [fusion/](fusion/README.md): live page, diagnostics, accelerometer range option, experimental S3 and adaptive profiles, and the [IMU-only research benchmark](fusion/imu_research/OVERNIGHT_IMU_RESEARCH.md).
- [Imu_locations/](Imu_locations/README.md): stand-alone IMU heading estimator with replay, live and acceptance tools. Its README still describes the state before the heading part was written. Replay plots exist for three stationary recordings. Heading accuracy in motion is not validated on hardware.
- [T2-A1 range error figures](raptor/UWB/results/figures/range_T2_A1/README.md): one tag-anchor pair, static, one room.
- [Simulation/](Simulation/README.md): Webots R2025a platform with the current RAPTOR model, two arenas, simulated IMU/UWB/encoders/camera, fault injection, recording, replay and a Turkish control page. It runs the existing `fusion/` and `raptor/` estimators through an adapter. Tested on Windows 2026-12-26, not on Linux. Simulation only; the anchor geometry of the test area is provisional. Start: `python scripts/run_sim.py` in `Simulation/`. The earlier baseline is in `Simulation/baseline/`.

Clean-clone check on Windows: imu_odometry, Imu_locations, raptor/UWB, raptor/IMU and tools tests pass. In fusion, 8 of 220 tests error, all in fusion/tests/test_imu_research.py, because they need the local session cp_r1_20261215_031033. That module passes on the PC that has the recordings.

2026-12-17: The uwb_ins page defaults to a stationary WGM display. See fusion/GUI_CONTRACT.md. Filter outputs and raw recordings remain unchanged.

Fusion map → İstatistikler: while stationary, optionally choose a saved point or enter true X/Y in metres and heading in degrees. Start and stop one shared sampling window. Open the RMSE and sample standard deviation tables independently. Results are browser-local, reset on refresh or a new experiment, and use valid published poses per source. The 2D columns combine the two axis values in quadrature.

2026-12-15 turn audit: the map keeps a wrapped direction and shows signed net rotation from the start. Experimental S3 Erken ZUPT limits sustained, low-speed NHC yaw corrections. On IMU navigation failure after a long gap or gyro saturation restart the experiment at rest with a known heading. Tests and validation are offline only.

2026-12-15: Experimental S3 Erken ZUPT now checks for growing reverse velocity at detected rest after braking. It requires a recent opposing speed peak and a rejected zero-speed observation. The default profile is unchanged. Research replays of denemesel2_r1_20261215_131537 stop at session second 94 by operator request. Raw files are intact.

The fusion map's Anchor mesafeleri panel shows raw slant, accepted horizontal range and fixed antenna Z in metres, even before an XY fix. Use RAPTOR yüksekliğini ayarla before recording to set the moving T2 antenna height above the floor in the displayed arena units, then Uygula ve Kaydet. The live IMU and T2 share that height. Leave the fixed A1–A4 heights unchanged when raising the robot.

Overnight IMU-only research (2026-12-15, maa-2026-12-15-overnight-imu-adaptive).
New experimental profiles: IMU > S3 > Adaptive Board (deneysel) / Adaptive Robot (deneysel).
Default unchanged; replay of 5 recordings x 3 modes with the default is identical to the previous code.
Offline replay: SDD slide median Y -0.97 m (S3 +4.80), CP peak 0.63 m (S3 11.07, Erken ZUPT 0.80).
Erken ZUPT stays better on both Demo1 recordings and on synthetic turns. No hardware run yet.
Report: fusion/imu_research/OVERNIGHT_IMU_RESEARCH.md. Morning protocol: fusion/SABAH_IMU_TEST_REHBERI.md.
Committed 2026-12-26 together with the earlier work they depend on (S3_stop_recovery, motion diagnostics).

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

Demo1 offline review (2026-12-15, maa-2026-12-15-demo1-imu-stop-replay in LOG.md).
At six supplied stops, XY RMSE of medians was 0.126 m UWB, 0.081 m fused and 18.43 m IMU-only.
Check delayed ZUPT recovery and gyro saturation before the next run. In the second session
the inertial estimator halted while some fused records still reported VALID. No live changes.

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


**Owner:** Mehmet Ali Akıncı
**Subsystem:** Localization, State Estimation and Sensor Fusion
**Related requirements:** Unverified - Proposal Report mapping pending.

## Responsibilities

The T2-A1 field campaign has completed the 12 Stage A and 18 scheduled Stage B runs. From `raptor/UWB`, start the first height comparison with `.\record_stage_a.ps1 -RunId C_031`. Set both antennas at tag height, 50 cm apart horizontally, and enter the measured separation and antenna heights in cm. The recorder saves the 90-second capture, setup and report under `tests/uwb_single_distance`.

Develop and validate robot pose, velocity, and sensor-state estimation using UWB localization, IMU characterization and calibration, Visual Odometry, Visual-Inertial Odometry, and Wheel Odometry. Investigate EKF and Error-State EKF, multi-sensor fusion, sensor fault detection, and localization simulation and validation. These are assigned work areas, not completed implementations.

## Current status

- **Live GUI diagnostic fix (2026-12-14):** fresh finite INVALID estimates now appear in red, separate from navigation poses/trails; stale data are labelled separately, with sigma, heading and reasons consistent across readouts and details. Startup text is 30 s; Pi requires `python3-numpy`. Restart instructions: [fusion/README.md](fusion/README.md). Targeted local regression only; no Pi access or Git writes for this fix.
- **[UWB + IMU error-state fusion](fusion/uwb_ins/README.md)** (2026-12-14, `fusion/uwb_ins/`; [synthetic table](fusion/uwb_ins/results/table.md), [real replays](fusion/uwb_ins/results/real_replay.md)): one ESKF (S3 NHC-only preset behind the S6 interface; S1-S6 selectable) with direct calibrated UWB range updates through the existing `LocalizationEngine`, anchor XYZ, tag lever arm, latency compensation, gating, anchor exclusion, re-initialisation and VALID / DEGRADED / INVALID status; UWB-only, IMU-only and fused modes; replay, simulated live, live on the existing reader threads, Pi bundle. Run: `python -m fusion.uwb_ins evaluate --workers 4` and `python -m unittest discover -s fusion/tests -t .` (137 tests OK).
  - **Evidence (simulation only, 12 held-out trajectories per scenario):** median tag RMSE fused 0.030-0.061 m, UWB-only 0.064-0.386 m, IMU-only 0.85-45 m; NLOS fused 0.039 m vs UWB-only 0.386 m; position-level fusion 0.155 m under NLOS. NEES/2 0.68-1.30, except a permanently mis-surveyed anchor (7.3).
  - **Live page (2026-12-14):** `cd fusion; .\fusion_live.ps1` now runs this engine (UWB-only, IMU-only and fused shown together; estimator selection per `fusion/GUI_CONTRACT.md`; S3 NHC-only default). Old engine: `-Set 'ekf.engine=planar'`.
  - **Not done:** no recording with UWB and IMU together (the 2026-12-10 sessions have no UWB ranges and fail the 30 s IMU startup), no Pi access, no physical tests (instructions in the README), lever arms and range sigma not measured.
- **[Live localization page update](fusion/README.md)** (2026-12-14, branch `mehmetali/localization-gui-update`; contract [fusion/GUI_CONTRACT.md](fusion/GUI_CONTRACT.md)): the existing UWB / IMU / fusion map page shows heading, update rate, validity and calibration, initialization, disconnection and degraded states; simulated data always labelled; S1-S6 IMU estimator selector (recommended S3 NHC-only) that sends a selection only when the backend reports it as supported. The backend side is not implemented yet. Run: `.\fusion\fusion_live.ps1` (unchanged).
- **[Hybrid IMU-only INS (IMU stage S6)](raptor/IMU/algorithms/hybrid_ins/README.md)** (2026-12-14, branch `mehmetali/imu-s6-hybrid`; [evaluation report](raptor/IMU/results/hybrid_ins/report.md)): S3 core with independently gated ZUPT / ZARU / NHC, optional bounded learned components (off), and a fusion interface (`FusionState`, `apply_measurement()`) for UWB/VIO. Synthetic validation on 24 fresh seeds: median horizontal ATE S6 0.26 m vs S3 NHC-only 0.50 m and S3 combined 0.68 m, false ZUPT updates 277 vs 1274; 9 of 10 predeclared criteria pass, covariance consistency fails. S3 stays the recommended estimator; the UWB fusion core is the S3 NHC-only preset behind the S6 interface. Run: `python -m algorithms.hybrid_ins evaluate all --workers 4` in `raptor/IMU`.
- **[Unified S1-S5 comparison](raptor/IMU/results/comparative_evaluation/report.md)** (2026-12-14; [review and S6 proposal](raptor/IMU/results/comparative_evaluation/review.md)): eight variants on identical raw inputs, calibration, initialization, truth and intervals; 12 fresh synthetic seeds, development scenarios reported separately, 4 real recordings, PC latency. Simulation, fresh median horizontal ATE: S3 NHC-only 0.71 m, S5 learned 0.90 m, S5 fixed 1.01 m, S3 combined 1.13 m, S4 heuristic 1.55 m, S2 4.05 m, S1 4.66 m, S4 learned 5.05 m; no learned variant is robustly better than S3 in paired comparisons. Run: `python -m analysis.comparative_evaluation --workers 4` in `raptor/IMU`. S6 was implemented afterwards (entry above).
- **[AI-IMU dead reckoning (IMU stage S5)](raptor/IMU/algorithms/ai_imu/README.md)** (2026-12-14; [evaluation report](raptor/IMU/results/ai_imu/report.md), [model card](raptor/IMU/models/ai_imu/README.md)): the unmodified upstream AI-IMU invariant EKF, Lie-group helpers and covariance networks (`third_party/ai-imu-dr`, MIT, pinned commit, Git-ignored) behind the S1 front end (calibration, mounting, leveling, timestamps, gaps); MPU6500 noise model as Q / P0; causal variant of the covariance network (upstream looks 80 ms ahead); modes `fixed` / `learned`; numpy-only run time; model bundles with SHA-256 checks; bounded pilot training on synthetic trajectories split by whole trajectory.
  - **Evidence (simulation, 20 held-out trajectories):** horizontal ATE median S5 learned 0.63 m, S5 fixed 1.36 m, S3 NHC-only 0.45 m, S3 NHC+ZUPT+ZARU 0.15 m, S1 4.63 m. Learned beats fixed on 12 of 20 (slip, slow motion, constant velocity), but not S3. No covariance-health failure; causality verified.
  - **Evidence (measured, no motion truth):** IMUSTATICV1 10 min: 3.1-3.4 km drift (no ZUPT in AI-IMU; S3 0.006 m). Simulated live run verified. PC 0.8-1.0 ms per sample.
  - **Not done:** no moving-robot data, Pi not measured, KITTI not reproduced (pretrained weights unavailable), weights not yet on the team Drive. Run: `python -m algorithms.ai_imu evaluate` in `raptor/IMU`.
- **[NHC-aided error-state INS (IMU stage S3)](raptor/IMU/algorithms/nhc_ins/README.md)** (2026-12-13; [evaluation report](raptor/IMU/results/nhc_ins/report.md)): Kalman non-holonomic constraint update on the S2 ESKF (body lateral/vertical velocity of the constraint point about 0, forward free; analytical Jacobian, optional lever arm, chi-square gate, scheduling, causal validity checks), a ZUPT speed guard against the constant-velocity ambiguity, optional adaptive NHC covariance and optional S2 detector refinements. Modes `nhc`, `nhc_zupt`, `nhc_zaru`, `nhc_zupt_zaru`; with NHC off the output equals S2/S1 bit for bit.
  - **Evidence (simulation):** horizontal RMSE square-with-stops S2 3.22 m -> 0.04 m, continuous curves 3.78 m -> 0.09 m; under a sustained sideways push worse than the unaided S1 (1.53 vs 0.88 m). Monte Carlo (25 runs, S2 seeds, runtime detector): ANEES/dof 0.67 (S2 8.4). Tuned on synthetic development seeds only.
  - **Evidence (measured, no motion truth):** IMUSTATICV1 drift 0.006 m; S2 reproduced bit for bit; raw checksums unchanged. Simulated live run verified. PC about 0.23 ms per sample.
  - **Not done:** no moving-robot validation, mounting and lever arm unmeasured, Pi timing not measured. Run: `python -m algorithms.nhc_ins evaluate` in `raptor/IMU`.
- **[ZUPT/ZARU error-state INS (IMU stage S2)](raptor/IMU/algorithms/zupt_zaru_ins/README.md)** (2026-12-13; [evaluation report](raptor/IMU/results/zupt_zaru_ins/report.md)):
  - **What it is:** a causal stationary detector (gyro / accelerometer / combined tests with hysteresis; thresholds derived only from development recordings). ZUPT and ZARU run as Joseph-form Kalman updates with gating, injection and reset on the S1 15-state error covariance. Modes are baseline / zupt / zaru / combined; the baseline mode reproduces S1 bit for bit.
  - **IMUSTATICV1** (measured, offline, regression dataset): 0.007 m horizontal drift and +0.016 deg yaw after 570.55 s, against 20.8 km and +3.42 deg for S1.
  - **Synthetic stop-and-go** (simulation): drift removed wherever the stops are detected. Documented failures: constant velocity and slow rotation look like rest; an accelerometer bias or vibration beyond the quiet-table statistics hides the stops.
  - **Monte Carlo:** the filter is conservative with the oracle detector. With the runtime detector, 7 of 25 runs lose most stops: the drawn vertical accelerometer bias reaches the norm threshold.
  - **Not validated:** live runner implemented but not hardware-validated; Pi timing not measured; no moving-robot accuracy claimed.
  - **Commands:** `.\MehmetAliAkinci\raptor\IMU\scripts\zupt.ps1 replay IMUSTATICV1`, `... zupt.ps1 evaluate`.
  - **Tests:** 285 IMU tests passed on the PC (4 skipped).
- **[Classical strapdown INS baseline (IMU stage S1)](raptor/IMU/algorithms/baseline_ins/README.md)** (2026-12-13; [evaluation report](raptor/IMU/results/baseline_ins/report.md)): unaided quaternion strapdown INS on the calibrated MPU6500 stream (profile B), with stationary initialization (roll and pitch from gravity, relative yaw 0), an explicit timestamp and integrity policy, an optional 15-state error covariance, offline replay and a live runner for the Pi. Synthetic suite (simulation): 20/20 scenarios pass, second-order convergence confirmed. IMUSTATICV1 at rest (measured, offline replay): 20.8 km horizontal and 273 m vertical drift after 570.55 s, 3D orientation change 4.587688 deg (equal to the independent integration). The drift is caused by the sensor, not the integration. It is not suppressed, and it is the reference later stages must beat. The live runner is **implemented but not hardware-validated**; Pi processing time is not measured. Commands: `.\MehmetAliAkinci\raptor\IMU\scripts\ins.ps1 replay IMUSTATICV1`, `... ins.ps1 evaluate`. 238 IMU tests passed on the PC (4 skipped).
- **[MPU6500 calibration and shared calibration module](raptor/IMU/CALIBRATION.md)** (2026-12-13; guide [raptor/IMU/calibration/README.md](raptor/IMU/calibration/README.md)): the 2026-12-12 calibration campaign (3 six-position sets, 5 inclined poses, 25 manual rotations, a 10 min static recording) is analysed reproducibly with `.\MehmetAliAkinci\raptor\IMU\scripts\calibration.ps1 study`. Validated and default (profile B): diagonal accelerometer bias/scale (norm error on independent data 0.323 -> 0.0145 m/s^2 for SET03 and 0.448 -> 0.0182 m/s^2 for IMUSTATICV1), plus a 3-axis gyro bias estimated in every session from 30 s at standstill (residual below 0.006 deg/s; stationary z drift 3.41 deg after 570 s instead of -649 deg). The gyro scale candidates are experimental (profile C, opt-in): they reduced the x validation error but increased y and z, so the default scale is 1. Not validated: the full gyro matrix, accelerometer cross-axis terms, the robot mounting (identity assumed) and dynamic accuracy. The pure-Python module `raptor/IMU/calibration/` gives every future algorithm the same calibrated sample stream. 172 tests passed on the PC (4 skipped).
- **[MPU6500 static error characterization](raptor/IMU/results/ALLAN_MPU6500_5H_20261212_025715/characterization/report.md)** (2026-12-12): the 5 h static recording is done (1,801,647 samples, none lost) and analysed with one command, `.\MehmetAliAkinci\raptor\IMU\scripts\characterize.ps1`. Measured: warm-up about 16 min; gyro bias +0.989 / -0.050 / -1.099 deg/s; angle random walk 0.31-0.37 deg/sqrt(h); gyro bias instability about 9-13 deg/h; bias random walk not identifiable. Re-measuring the gyro bias at standstill cut the static attitude error after 60 s from 88.9 to 0.27 deg; a temperature model did not help the gyro. Candidate filter parameters are in `noise_model.yaml`; no running estimator uses them. Static results of one sensor and one power-on: they say nothing about accuracy while driving.
- **[IMU research: long-duration raw acquisition](raptor/IMU/README.md)** (guide in Turkish; roadmap in [RESEARCH.md](raptor/IMU/RESEARCH.md)): a FIFO-based 100 Hz raw recorder for the MPU (the board answers WHO_AM_I 0x70, an MPU6500 die). It is installed on the Pi in `~/raptor/IMU`, runs in tmux independently of SSH, and adds checksums, validation and a dataset manifest. Measured on 2026-12-12: 60 s and 5 min recordings had 0 lost samples at 100.09 Hz, and the 5 min run continued with no SSH session open. Record: `cd ~/raptor/IMU && ./scripts/record.sh --hours 5` on the Pi, then `.\MehmetAliAkinci\raptor\IMU\scripts\download.ps1` on the PC. RINS-W (S4) is partially implemented: the upstream filter and detector network are integrated in `raptor/IMU/algorithms/rins_w/`, but no RAPTOR-trained detector exists yet (the S4.2 synthetic pilot failed its acceptance rule; the heuristic detector stays the default). AI-IMU (S5) is done offline (entry above). S3 remains the preferred IMU-only estimator.
- [IMU-only odometry tests](imu_odometry/README.md) (guide in Turkish): recording on the Pi, replay, plots and results of the 12 hand-pushed runs (MPU6500). Default: the `tilt` algorithm with the `both` stop correction; median end-position error over the 9 measured runs 0.171 m, with one 2.2 m outlier (a slow turn). `yaw` (old) and `strapdown` (experimental, worse on these runs) are selectable.
- **Prepared, not yet run on hardware:** guided six-face accelerometer calibration of the MPU6500 in `imu_odometry/` ([evening guide](imu_odometry/AKSAM_REHBERI.md), Turkish; the MPU6500 six-position calibration has since been done with the `raptor/IMU` recorder, see above), a raw-data driver for the LIS2DW12 accelerometer, a common MPU + LIS recording and an offline comparison ([LIS2DW12 notes](imu_odometry/LIS2DW12.md)). Tested with simulated registers only. LIS data does not enter localization. State of the work and next command: [DEVAM_NOTU.md](DEVAM_NOTU.md).
- [Test document v3](Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Document_v3.docx) (test board, hand-pushed wheeled vehicle for the motion test, MPU6050, four tests, no anchor-fault test) is the current submission draft; it supersedes v2.
- [Test document v2](Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Document_v2.docx) with native equations and the provisional module-test limits is the current full draft for section-by-section review.
- A complete draft of the [2D localization test document](Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Document.docx) (UWB-only and UWB–IMU, T-LOC1 to T-LOC7) awaits review; no physical results yet. It supersedes the pending Sections 5–8 of the earlier working plan.
- The [updated test-plan copy](Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Plan_Updated.docx) contains the approved Aim, preliminary arena description and Section 2 development limits. These provisional module-test thresholds are separate from the original proposal targets and are not demonstrated performance.
- Course deliverables are collected in [Ders_Gereklilikleri](Ders_Gereklilikleri/). The [2D localization test plan](Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Plan.docx) is an edited working draft with blank setup fields; Sections 5–8 and acceptance limits remain pending. Page rendering was unavailable in the authoring environment.
- **To try the UWB map on your own computer, follow the [live map guide](raptor/UWB/livemap/README.md).** Anchor positions can be entered on its page.
- The [live UWB map](raptor/UWB/livemap/README.md) shows the tag on an x-y map in the PC browser. On 2026-12-07 it produced four-anchor positions on the Pi (12,341 FIX records; anchor values typed on the page, accuracy not checked against an independent reference). `config/arena_live.yaml` on the PC still lists A2-A4 as TODO.
- [UWB + IMU fusion](fusion/README.md) (Turkish; design in [fusion/DESIGN.md](fusion/DESIGN.md), field plan in [fusion/YARIN_TEST_PLANI.md](fusion/YARIN_TEST_PLANI.md)): one Pi clock for IMU and UWB, session recording, replay, IMU-only, a loosely coupled EKF and one map page, started with `fusion/fusion_live.ps1`. 0.1.0 recorded three IMU sessions on the Pi (2026-12-10). **Open problem:** with the default algorithm the IMU and fused positions still jump by 3-4 m when a stop is confirmed after lifting or tilting; causes, the experimental alternative and the calibration procedure are in the [drift audit](fusion/DRIFT_AUDIT_20261211.md). 0.2.0 has **not been run on the Pi**.
- [T2-A1 range error figures](raptor/UWB/results/figures/range_T2_A1/README.md) for the report: error vs distance, raw vs calibrated, error distribution.
- [UWB range calibration](raptor/UWB/ranging/README.md) corrects the T2-A1 range with a 49 mm offset, alone or inside localization. On held-out recorded runs at the deployment heights, RMSE fell from 59.3 to 34.5 mm (one day, one room, static). A2-A4 have no model yet and use raw ranges.
- The [UWB CLI](raptor/UWB/README.md) provides range calibration, replay/live localization, and synthetic solver evaluation. Raw ranges with nonlinear least squares remain the example baseline. The earlier profile from 3 December, fitted to nominal references, passed only one of its two held-out schemes and is superseded for T2-A1.
- Four-anchor results are synthetic. The stored physical Raspberry Pi smoke test used one anchor and produced 100 NO_FIX records; physical four-anchor accuracy remains pending. The earlier [session report](raptor/UWB/SESSION_REPORT.md) describes the historical blocked state, not the current implementation.
- A local-only study folder `mehmetaliakinci_private/` (personal learning curriculum and progress tracker) exists in this directory. It is excluded from Git by `/mehmetaliakinci_private/` in `.gitignore`; its contents are never published and are not project evidence.
- Shared AI instructions, an English log template, and optional Codex/Claude lifecycle hooks are available. See [WORKFLOW.md](WORKFLOW.md) for activation, checks, and limits.
- [LOG.md](LOG.md) holds history; [AGENTS.md](AGENTS.md) holds common rules; [CLAUDE.md](CLAUDE.md) imports them for Claude Code.

## How to run

Access guides and private credentials remain local and are excluded from this UWB publication.

From `raptor/UWB`, install `requirements.txt`, then run `python -m unittest discover -s tests` or `python uwb_cli.py simulate solvers`. See the UWB README for live acquisition, replay, and calibration commands. Physical capture-dependent tests require local datasets; they explicitly skip when those files are absent.

Work-record tooling requires Git and Python 3.9+. From this folder:

```text
python tools/worklog_guard.py check
python -m unittest discover -s tools -p "test_*.py" -v
```

Launch Codex or Claude Code from `MehmetAliAkinci/` and follow WORKFLOW.md to review/enable hooks. No global settings are installed.

## Open problems and next steps

- IMU, next:
  - With authorization, deploy and run S1/S2 on the Pi (`./scripts/zupt.sh test`, `./scripts/zupt.sh benchmark`, then a stationary `./scripts/zupt.sh live` session). This is needed before claiming real-time operation.
  - Improve the S2 detector on development data: a startup-referenced accelerometer norm test, a slowly updated `accel_change` reference, and thresholds re-derived on robot recordings with motors running.
  - Then stage 3 of [RESEARCH.md](raptor/IMU/RESEARCH.md): non-holonomic constraints through the same measurement interface.
  - Measure the IMU mounting on the robot and record motion sessions with independent ground truth (stage 7).
  - Repeated cold power-ons with a recorded power-on time remain open.
- Identify the LIS2DW12 board (photo or model) before wiring it.
- Verify FR mappings against the Proposal Report.
- Confirm sensor hardware, interfaces, coordinate frames, timestamp synchronization, calibration procedures, and available datasets with the team.
- Define accuracy, latency, robustness, and fault-detection acceptance criteria.
- Validate four-anchor localization at measured reference positions; retain the synthetic benchmark as a separate implementation check.

## Large files (Google Drive links)

No verified artifact links have been supplied. Raw T2-A1 captures, fusion sessions, IMU recordings, model weights, the J-Link installer, the course DWM3001CDK kit and Word report drafts are kept on the PC only (see `.gitignore`). Raw IMU recordings (about 250 MB per 5 h) are kept on the Pi and the PC only; their ids and SHA-256 checksums are in `raptor/IMU/datasets/manifest.json`. Raw UWB captures, packet-bearing JSON reports, and per-packet fix records remain local and are excluded from Git. Stored evaluation summaries, calibration metadata and the compact physical smoke summary are published. Upload datasets to the team Google Drive and add verified links before claiming that capture-based evaluations are reproducible from a fresh clone.
