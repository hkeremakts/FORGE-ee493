"""Reproducible calibration study of the MPU6500 (PC only: numpy, pandas, matplotlib, PyYAML).

    python -m analysis.calibration_study all          accelerometer + gyroscope + static drift + report
    python -m analysis.calibration_study experiment GZCALP01

Modules: registry (dataset roles, leakage guard), data (loading, checksums), accel (six-position fit, validation),
rotation (gyro rotation experiments), static_drift (IMUSTATICV1), figures, report, cli.
The calibration itself is applied with the shared runtime module `calibration` wherever a profile is applied, so the
offline results and the online stream use one implementation.
"""
VERSION = "analysis.calibration_study 1.0"
AXES = ("x", "y", "z")
