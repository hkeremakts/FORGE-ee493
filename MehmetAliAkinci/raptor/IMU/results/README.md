# Results

Analysis outputs, one folder per experiment id: `results/<experiment_id>/validation.json`
(`analysis.validate_dataset`), `basic_statistics.json` and `block_means.csv` (`analysis.basic_statistics`),
`characterization/` (`analysis.characterize`: report, figures, parameters; rewritten by every run), later
calibration results. `hardware_checks/` holds `scripts/hw_check.sh` reports.

Written by hand, not generated: `operator_notes.yaml` (what was done in the experiment) and `interpretation.md`
(discussion). `analysis.characterize` copies both into the report.

Nothing here is raw data; everything else can be regenerated from `datasets/raw/`. Small reports and figures are
kept in Git; CSV outputs are ignored except `characterization/drift_comparison.csv` (see ../.gitignore).
