# RAPTOR UWB research workspace

**Current status: PARTIAL / physical ranging BLOCKED.** No valid UWB measurement was obtained. Pi flash capture contains only 0xFF; protection/read reliability still needs independent read-only confirmation. Windows flash state is unknown. A 2026-12-03 read-only attempt stopped before target access: J-Link listed no probe, and the BULK interface has no driver (ProblemCode 28). See [hardware/evidence/host_readonly_20261203T144730Z.md](hardware/evidence/host_readonly_20261203T144730Z.md). No firmware was written or erased by this work.

Read [SESSION_REPORT.md](SESSION_REPORT.md) for evidence, all 14 hardware answers, limitations and commands. [hardware/closeout_audit.json](hardware/closeout_audit.json) contains hashes, captured FICR values and 32 verified package image configurations.

Only the serial collector ran on Pi. Localization modules are untested drafts, host-only; no synthetic validation or benchmark results exist. No GUI or localization CLI exists. Hardware changes and new development are paused at user request.

From this directory, `python run_ranging.py --port COM3 --seconds 30 --reference 0.80 --name host_check` records a unique run (requires pyserial). Pi: `cd ~/raptor/uwb` then `python3 run_ranging.py --seconds 30 --reference 0.80 --live`. These commands currently produce empty acquisitions and exit 2. Do not run multiple readers on a port.

Raw logs and flash/FICR dumps are preserved locally under `logs/`, with Pi originals retained and a separate closeout copy. They and downloaded installers are ignored by Git. Summary evidence is tracked under `hardware/`. No verified Drive artifact link is available. The pre-existing vendor package remains unmodified and untracked.
