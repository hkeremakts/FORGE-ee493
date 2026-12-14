# UWB + IMU fusion checkpoint

Updated 2026-12-14. **Complete offline** (not committed; record `maa-2026-12-14-uwb-imu-eskf`). Details: [fusion/uwb_ins/README.md](fusion/uwb_ins/README.md).

- Code: `fusion/uwb_ins/` (config, inertial selector, filter, engine, scenarios, evaluate, CLI, live_smoke); tests `fusion/tests/test_uwb_ins.py`.
- Commands (from `MehmetAliAkinci/`): `python -m fusion.uwb_ins replay SESSION`, `simulate SCENARIO`, `live` (Pi), `evaluate --workers 4`, `params`, `pack OUT.tar.gz`.
- Results: `fusion/uwb_ins/results/` (synthetic `table.md`, `summary.json`, `runs.csv`; real replays `real_replay.md`).
- Validation: `python -m unittest discover -s fusion/tests -t .` 137 OK; live -> replay identical with fake sensors.
- Not done: Pi access, physical tests (plan in the README), lever-arm / range-sigma measurement, browser page for `fusion.uwb_ins`, review of new live folders in `fusion_cli.py review`.

Next (owner priority, 2026-12-14): GUI integration, then physical deployment. Integration points: `UwbInsEngine(cfg, arena, start, emit=...)` emits JSON records (`estimate`, `uwb`, `event`; schema in `fusion/uwb_ins/engine.py` docstring); `__main__.cmd_live` already wires the existing reader threads into it. The browser runtime (`fusion/runtime.py`, `fusion/web/`) is still bound to the planar EKF; adding `fusion.uwb_ins` there is open work.

Previous checkpoint (S6 hybrid IMU-only INS, complete): record `maa-2026-12-14-s6-hybrid`; `raptor/IMU/algorithms/hybrid_ins/`.
