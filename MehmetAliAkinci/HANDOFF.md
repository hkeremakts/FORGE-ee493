# Live localization page checkpoint

Updated 2026-12-14. **Complete** on branch `mehmetali/localization-gui-update` (from main 1ac4da2; not merged); record `maa-2026-12-14-localization-gui-update`.

- Code: `fusion/estimator_ui.py`, `fusion/web.py`, `fusion/station.py`, `fusion/web/index.html`; contract `fusion/GUI_CONTRACT.md`; tests `fusion/tests/test_estimator_ui.py`.
- Run: `.\fusion_live.ps1` (unchanged, PC, `http://127.0.0.1:8090/`); review `python fusion_cli.py review`; demo (synthetic) `python fusion_cli.py demo`. Tests: `python -m unittest discover -s fusion/tests -t .` from `MehmetAliAkinci` (129 OK).
- Outcome: readouts show heading, update rate, validity and calibration / initialization / disconnection / degraded states; SİMÜLE always labelled; S1-S6 selector (recommended S3 NHC-only) sends only selections the backend reports as supported.
- Open: the backend must implement GUI_CONTRACT.md section 5 (status block, `imu_estimator` control, session record); browser click test against a fake Pi; nothing run on the Pi.

Previous checkpoint: S6 hybrid IMU-only INS (record `maa-2026-12-14-s6-hybrid`), merged into main at 1ac4da2; details in `raptor/IMU/algorithms/hybrid_ins/HANDOFF.md`.
