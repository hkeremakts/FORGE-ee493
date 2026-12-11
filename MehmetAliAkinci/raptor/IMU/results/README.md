# Results

Analysis outputs, one folder per experiment id: `results/<experiment_id>/validation.json`
(`analysis.validate_dataset`), `basic_statistics.json` and `block_means.csv` (`analysis.basic_statistics`),
later Allan deviation and calibration results. `hardware_checks/` holds `scripts/hw_check.sh` reports.

Nothing here is raw data; everything can be regenerated from `datasets/raw/`. Small JSON reports are kept in
Git; CSV outputs are ignored (see ../.gitignore).
