# MehmetAliAkinci

**Owner:** Mehmet Ali Akıncı
**Subsystem:** Localization, State Estimation and Sensor Fusion
**Related requirements:** Unverified - Proposal Report mapping pending.

## Responsibilities

Develop and validate robot pose, velocity, and sensor-state estimation using UWB localization, IMU characterization and calibration, Visual Odometry, Visual-Inertial Odometry, and Wheel Odometry. Investigate EKF and Error-State EKF, multi-sensor fusion, sensor fault detection, and localization simulation and validation. These are assigned work areas, not completed implementations.

## Current status

- The [UWB CLI](raptor/UWB/README.md) provides range calibration, replay/live localization, and synthetic solver evaluation. Raw ranges with nonlinear least squares remain the example baseline; no fitted correction passed both held-out evaluation schemes. Calibration references are nominal and the T2-A1 profile is provisional.
- Four-anchor results are synthetic. The stored physical Raspberry Pi smoke test used one anchor and produced 100 NO_FIX records; physical four-anchor accuracy remains pending. The earlier [session report](raptor/UWB/SESSION_REPORT.md) describes the historical blocked state, not the current implementation.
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
