# UWB + IMU fusion checkpoint

2026-12-26: Simulation platform done on Windows (`python scripts\run_sim.py`, `python scripts\test_all.py` in Simulation/). Next: survey the anchors (one diagonal, all heights) and update configs/arenas/real_test.yaml; measure robot mass and IMU position; run the tests on Linux.

2026-12-17: Redeploy fusion and reload the page. Compare filter and screen statistics with a surveyed tag reference. Check slow starts, turns, anchor blockage and recovery. Disable Duruşta sabitle (WGM) for the original display.

2026-12-15: Verify İstatistikler with a stationary reference and note the values before reload. Use the coordinate of the reported point and a fixed heading. Measurements continue with the side panel closed.

2026-12-15: Validate signed net rotation with a marked +90, -90, full circle and return. Measure IMU offset from axle centre before attributing a turning arc to drift. Demo1_002825 and deneme21 terminate early from gyro saturation and a gap respectively. Exclude incomplete trajectories from final-error comparisons.

2026-12-15: Use fusion.imu_research.sessions.load for denemesel2 (94 s cutoff, two forward legs only). Do not score the remainder. Validate Erken ZUPT braking on hardware with a marked straight line, measured end heading, steady cruise and actual reverse travel. Watch brake_released. The global NHC heading restriction was rejected after worse Demo1_002825 replay.

2026-12-15: Validate the new range table on hardware. Measure floor to T2 antenna, confirm IMU shares its height, enter tag_z via RAPTOR yüksekliğini ayarla and check the saved height in metres on the map.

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


Latest (2026-12-14, main `7fe7260`): GUI INVALID diagnostic fix is local and uncommitted by explicit request. Red finite diagnostic positions remain outside navigation/trails; original timestamps distinguish unreliable estimates from stale data. Sigma/heading/reasons agree across the page; startup text is 30 s; document Pi `python3-numpy`. Restart after finishing recording: Ctrl+C on the station, then `cd fusion` and `.\fusion_live.ps1`; reload browser. No Pi access or Git writes. Record `maa-2026-12-14-gui-invalid-diagnostics`; previous checkpoints below are historical.

Updated 2026-12-14. **Complete offline** (not committed; record `maa-2026-12-14-uwb-imu-eskf`). Details: [fusion/uwb_ins/README.md](fusion/uwb_ins/README.md).

- Code: `fusion/uwb_ins/` (config, inertial selector, filter, engine, scenarios, evaluate, CLI, live_smoke); tests `fusion/tests/test_uwb_ins.py`.
- Commands (from `MehmetAliAkinci/`): `python -m fusion.uwb_ins replay SESSION`, `simulate SCENARIO`, `live` (Pi), `evaluate --workers 4`, `params`, `pack OUT.tar.gz`.
- Results: `fusion/uwb_ins/results/` (synthetic `table.md`, `summary.json`, `runs.csv`; real replays `real_replay.md`).
- Validation: `python -m unittest discover -s fusion/tests -t .` 137 OK; live -> replay identical with fake sensors.
- Not done: Pi access, physical tests (plan in the README), lever-arm / range-sigma measurement, browser page for `fusion.uwb_ins`, review of new live folders in `fusion_cli.py review`.

GUI integration done (2026-12-14, record `maa-2026-12-14-gui-uwb-ins-integration`): `fusion/uwb_ins/gui_core.py`, `ekf.engine=uwb_ins`; 151 fusion tests OK. Merge of the GUI branch resolved but NOT committed. Launch: `cd fusion; .\fusion_live.ps1` -> http://127.0.0.1:8090/. Next: commit, then physical deployment (P1-P7). Integration points: `UwbInsEngine(cfg, arena, start, emit=...)` emits JSON records (`estimate`, `uwb`, `event`; schema in `fusion/uwb_ins/engine.py` docstring); `__main__.cmd_live` already wires the existing reader threads into it. The browser runtime (`fusion/runtime.py`, `fusion/web/`) is still bound to the planar EKF; adding `fusion.uwb_ins` there is open work.

Previous checkpoint (S6 hybrid IMU-only INS, complete): record `maa-2026-12-14-s6-hybrid`; `raptor/IMU/algorithms/hybrid_ins/`.

## Live localization page checkpoint (GUI branch, merged)

Updated 2026-12-14. **Complete** on branch `mehmetali/localization-gui-update` (from main 1ac4da2; not merged); record `maa-2026-12-14-localization-gui-update`.

- Code: `fusion/estimator_ui.py`, `fusion/web.py`, `fusion/station.py`, `fusion/web/index.html`; contract `fusion/GUI_CONTRACT.md`; tests `fusion/tests/test_estimator_ui.py`.
- Run: `.\fusion_live.ps1` (unchanged, PC, `http://127.0.0.1:8090/`); review `python fusion_cli.py review`; demo (synthetic) `python fusion_cli.py demo`. Tests: `python -m unittest discover -s fusion/tests -t .` from `MehmetAliAkinci` (129 OK).
- Outcome: readouts show heading, update rate, validity and calibration / initialization / disconnection / degraded states; SİMÜLE always labelled; S1-S6 selector (recommended S3 NHC-only) sends only selections the backend reports as supported.
- Open: the backend must implement GUI_CONTRACT.md section 5 (status block, `imu_estimator` control, session record); browser click test against a fake Pi; nothing run on the Pi.

Previous checkpoint: S6 hybrid IMU-only INS (record `maa-2026-12-14-s6-hybrid`), merged into main at 1ac4da2; details in `raptor/IMU/algorithms/hybrid_ins/HANDOFF.md`.
