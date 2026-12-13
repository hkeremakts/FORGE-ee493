# Results

Analysis outputs, one folder per experiment id: `results/<experiment_id>/validation.json`
(`analysis.validate_dataset`), `basic_statistics.json` and `block_means.csv` (`analysis.basic_statistics`),
`characterization/` (`analysis.characterize`: report, figures, parameters; rewritten by every run).
`hardware_checks/` holds `scripts/hw_check.sh` reports.

`calibration_study/` (`python -m analysis.calibration_study all`, rewritten by every run) contains the
accelerometer six-position fit and validation, the gyroscope rotation analysis, and the IMUSTATICV1 startup-bias
and stationary-drift analysis. Files: `report.md`, `accelerometer.json`, `gyroscope.json`, `static_drift.json`,
`reproduction.json` (historical vs recomputed), `analysis_manifest.json` (inputs, checksums, configuration
hashes, Git commit, code digest), `dataset_inventory.csv`, `gyroscope_recordings.csv`,
`static_drift_checkpoints.csv` and `figures/`. The interpretation is in `../CALIBRATION.md`.

Written by hand, not generated: `operator_notes.yaml` (what was done in the experiment) and `interpretation.md`
(discussion). `analysis.characterize` copies both into the report.

Nothing here is raw data; everything else can be regenerated from `datasets/raw/`. Small reports and figures are
kept in Git. CSV outputs are ignored except `characterization/drift_comparison.csv` and the small summary tables
in `calibration_study/` (see ../.gitignore). Calibrated sample files from `python -m calibration replay` go to
`datasets/processed/`, which is not in Git.
