# Simple final_fusion checkpoint

Updated 2026-12-14. **Complete offline**, branch `mehmetali/final-fusion` (from main dc63e2f), record `maa-2026-12-14-final-fusion`. Details: [final_fusion/README.md](final_fusion/README.md).

- Code: `final_fusion/` (`imu_estimator.py`, `kf2d.py`, `engine.py`, `app.py`, `offline.py`, `sim.py`, `config.py`, `__main__.py`, `final_fusion.ps1`); tests `final_fusion/tests/` (17 OK).
- Run: PC `final_fusion\final_fusion.ps1` (Pi `python3 -m final_fusion live`); `replay`, `sim`, `doctor` from `MehmetAliAkinci/`.
- Next: fill A2-A4 in `arena_live.yaml`, first Pi run (`-Doctor`, then 3 s still, then drive a square), replay the recorded session, check `imu.forward_axis` and `--yaw0`.

# UWB + IMU fusion checkpoint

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
