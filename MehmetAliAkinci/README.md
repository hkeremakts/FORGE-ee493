# MehmetAliAkinci

**Owner:** Mehmet Ali Akıncı
**Subsystem:** Localization, State Estimation and Sensor Fusion
**Related requirements:** Unverified - Proposal Report mapping pending.

## Responsibilities

The T2-A1 field campaign has completed the 12 Stage A and 18 scheduled Stage B runs. From `raptor/UWB`, start the first height comparison with `.\record_stage_a.ps1 -RunId C_031`. Set both antennas at tag height, 50 cm apart horizontally, and enter the measured separation and antenna heights in cm. The recorder saves the 90-second capture, setup and report under `tests/uwb_single_distance`.

Develop and validate robot pose, velocity, and sensor-state estimation using UWB localization, IMU characterization and calibration, Visual Odometry, Visual-Inertial Odometry, and Wheel Odometry. Investigate EKF and Error-State EKF, multi-sensor fusion, sensor fault detection, and localization simulation and validation. These are assigned work areas, not completed implementations.

## Current status

- [IMU-only odometry tests](imu_odometry/README.md) (guide in Turkish): live recording on the Pi, replay, plots and a results table. The default algorithm now estimates roll, pitch and yaw and removes gravity in the world frame; the yaw-only algorithm stays selectable. Replaying the first real straight push offline cut its position error from 148.8 m to 1.17 m, which is still large. `live.py` now sets the MPU6500 accelerometer filter (ACCEL_CONFIG2, 41 Hz) and stores the register readback and the sensor name read from WHO_AM_I. Recordings made before this are not comparable: all 12 tests must be re-recorded with a rigidly mounted IMU. The user's evening recordings of 2026-12-09 (static, straight r1-r3) were made with the new `live.py` (ACCEL_CONFIG2 0x03 read back). A retrospective stop correction (default: rewind to the start of the quiet interval) lowered the mean straight-push error of the four measured runs from 0.193 to 0.123 m offline. The evidence is thin (four runs, one test type), and the correction has **not been run live on the Pi**. lturn and rotate360 recordings are still missing.
- [Test document v3](Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Document_v3.docx) (test board, hand-pushed wheeled vehicle for the motion test, MPU6050, four tests, no anchor-fault test) is the current submission draft; it supersedes v2.
- [Test document v2](Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Document_v2.docx) with native equations and the provisional module-test limits is the current full draft for section-by-section review.
- A complete draft of the [2D localization test document](Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Document.docx) (UWB-only and UWB–IMU, T-LOC1 to T-LOC7) awaits review; no physical results yet. It supersedes the pending Sections 5–8 of the earlier working plan.
- The [updated test-plan copy](Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Plan_Updated.docx) contains the approved Aim, preliminary arena description and Section 2 development limits. These provisional module-test thresholds are separate from the original proposal targets and are not demonstrated performance.
- Course deliverables are collected in [Ders_Gereklilikleri](Ders_Gereklilikleri/). The [2D localization test plan](Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Plan.docx) is an edited working draft with blank setup fields; Sections 5–8 and acceptance limits remain pending. Page rendering was unavailable in the authoring environment.
- **To try the UWB map on your own computer, follow the [live map guide](raptor/UWB/livemap/README.md).** Anchor positions can be entered on its page.
- The [live UWB map](raptor/UWB/livemap/README.md) shows the tag on an x-y map in the PC browser. It runs on the Pi with T2 and A1; a real position awaits measured positions for A2-A4.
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

- Verify FR mappings against the Proposal Report.
- Confirm sensor hardware, interfaces, coordinate frames, timestamp synchronization, calibration procedures, and available datasets with the team.
- Define accuracy, latency, robustness, and fault-detection acceptance criteria.
- Validate four-anchor localization at measured reference positions; retain the synthetic benchmark as a separate implementation check.

## Large files (Google Drive links)

No verified artifact links have been supplied. Raw UWB captures, packet-bearing JSON reports, and per-packet fix records remain local and are excluded from Git. Stored evaluation summaries, calibration metadata and the compact physical smoke summary are published. Upload datasets to the team Google Drive and add verified links before claiming that capture-based evaluations are reproducible from a fresh clone.
