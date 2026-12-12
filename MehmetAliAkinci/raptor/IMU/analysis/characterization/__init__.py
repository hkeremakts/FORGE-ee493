"""Scientific characterization of one static IMU recording (PC only: numpy, pandas, matplotlib, PyYAML).

Entry point: `python -m analysis.characterize <folder>`. Modules: dataset (loading, integrity, time base),
descriptive (statistics, rolling windows, step events), spectral (Welch PSD, autocorrelation, lines), allan,
thermal, drift (static integration error), noise_model (filter parameters), figures, report.
Nothing here writes into a raw data folder.
"""
VERSION = "1.0"
AXES = ("ax", "ay", "az", "gx", "gy", "gz")
ACCEL_AXES, GYRO_AXES = AXES[:3], AXES[3:]
