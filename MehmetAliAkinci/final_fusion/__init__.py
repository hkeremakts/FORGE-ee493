"""final_fusion: the simplest working UWB + IMU localization for RAPTOR.

UWB position: the existing live-map pipeline (raptor/UWB: packets -> LocalizationEngine -> fix), imported.
IMU: a small dead-reckoning estimator written from scratch here (imu_estimator.py).
Fusion: a 2D linear Kalman filter, state x, y, vx, vy (kf2d.py), driven by engine.py.
Entry point: python -m final_fusion (see README.md).
"""
VERSION = '0.1.0'
