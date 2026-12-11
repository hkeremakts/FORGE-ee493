# Calibration - not started

Placeholder for roadmap steps 3-4 (../RESEARCH.md): accelerometer six-position calibration (bias, scale,
misalignment) and gyroscope bias/temperature/scale calibration. No calibration is applied anywhere in this
folder: every recording is raw (metadata `calibration.status = "uncalibrated"`).

Calibration recordings will be stored as `datasets/raw/calibration/<experiment_id>/` in the same format as
the static recordings, and the estimated parameters in `results/`, never written back into raw data. The
existing guided procedure `imu_odometry/calibrate_faces.py` is the starting point.
