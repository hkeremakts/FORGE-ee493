# MehmetAliAkinci

**Owner:** Mehmet Ali Akıncı
**Subsystem:** Localization, State Estimation and Sensor Fusion
**Related requirements:** Unverified - Proposal Report mapping pending.

## Responsibilities

The T2-A1 field campaign has completed the 12 Stage A and 18 scheduled Stage B runs. From `raptor/UWB`, start the first height comparison with `.\record_stage_a.ps1 -RunId C_031`. Set both antennas at tag height, 50 cm apart horizontally, and enter the measured separation and antenna heights in cm. The recorder saves the 90-second capture, setup and report under `tests/uwb_single_distance`.

Develop and validate robot pose, velocity, and sensor-state estimation using UWB localization, IMU characterization and calibration, Visual Odometry, Visual-Inertial Odometry, and Wheel Odometry. Investigate EKF and Error-State EKF, multi-sensor fusion, sensor fault detection, and localization simulation and validation. These are assigned work areas, not completed implementations.

## Current status

- [IMU-only odometry tests](imu_odometry/README.md) (guide in Turkish): live recording on the Pi, replay, plots and a results table. All 12 tests (static, straight, lturn, rotate360; 3 runs each, hand-pushed) are recorded with the MPU6500 accelerometer filter set (ACCEL_CONFIG2 0x03 read back) and replayed offline; the filled results table, with mean, median and min-max per test, is in section 5 of that README. Defaults: the tilt algorithm (roll, pitch and yaw, gravity removed in the world frame) and the `both` stop correction; the yaw-only algorithm stays selectable. With the default correction, the median end-position error over the 9 measured runs is 0.171 m (new) and 0.132 m (old); the two algorithms are not statistically distinguishable there (sign test p = 0.18). rotate360 r1 (a slow 14 s turn) is an outlier: 2.2 m with the default correction, 19.3 m without (new algorithm). The `both` default has **not been copied to or run on the Pi**.
- [Test document v3](Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Document_v3.docx) (test board, hand-pushed wheeled vehicle for the motion test, MPU6050, four tests, no anchor-fault test) is the current submission draft; it supersedes v2.
- [Test document v2](Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Document_v2.docx) with native equations and the provisional module-test limits is the current full draft for section-by-section review.
- A complete draft of the [2D localization test document](Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Document.docx) (UWB-only and UWB–IMU, T-LOC1 to T-LOC7) awaits review; no physical results yet. It supersedes the pending Sections 5–8 of the earlier working plan.
- The [updated test-plan copy](Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Plan_Updated.docx) contains the approved Aim, preliminary arena description and Section 2 development limits. These provisional module-test thresholds are separate from the original proposal targets and are not demonstrated performance.
- Course deliverables are collected in [Ders_Gereklilikleri](Ders_Gereklilikleri/). The [2D localization test plan](Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Plan.docx) is an edited working draft with blank setup fields; Sections 5–8 and acceptance limits remain pending. Page rendering was unavailable in the authoring environment.
- **To try the UWB map on your own computer, follow the [live map guide](raptor/UWB/livemap/README.md).** Anchor positions can be entered on its page.
- The [live UWB map](raptor/UWB/livemap/README.md) shows the tag on an x-y map in the PC browser. On 2026-12-07 it produced four-anchor positions on the Pi (12,341 FIX records; anchor values typed on the page, accuracy not checked against an independent reference). `config/arena_live.yaml` on the PC still lists A2-A4 as TODO.
- [UWB + IMU fusion](fusion/README.md) (Turkish; design in [fusion/DESIGN.md](fusion/DESIGN.md)): one Pi monotonic clock for IMU and UWB, raw session recording, hardware-free replay, IMU-only, a loosely coupled EKF and one map page with all three estimates. The normal start (`fusion/fusion_live.ps1`) opens the real system on the PC (`http://127.0.0.1:8090/`) and shows the Pi, UWB, IMU and fusion states separately; since the night of 2026-12-10 it has the old live map's simple layout: three X/Y readouts at the top (UWB orange, IMU blue, fusion green; "—" without a valid position), a full-width map with a "Görünüm" box (drawing only, kept in the browser, never sent to the Pi) and a short status summary, with panels and explanations opened on demand; arena and anchors are set in its "Alan ve Anchor Ayarları" panel; recordings are reviewed with `fusion_cli.py review`, the synthetic demo only with `fusion_cli.py demo`. Field plan for 2026-12-11 in [fusion/YARIN_TEST_PLANI.md](fusion/YARIN_TEST_PLANI.md). Tested on the PC with synthetic data, fake sensors and a fake SSH transport only; **not yet run on the Pi**, and its noise values are initial assumptions.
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
