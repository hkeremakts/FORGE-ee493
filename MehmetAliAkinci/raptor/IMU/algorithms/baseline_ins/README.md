# Baseline INS - not started

Placeholder for roadmap stages 1-3 (../../RESEARCH.md): quaternion strapdown INS, then stationary detection with
ZUPT/ZARU, then non-holonomic constraints for the differential drive. It is the reference every other method must
beat. No code exists here yet.

Available prerequisites:
- the calibrated input stream `calibration.ImuCalibrator` (profile B: validated accelerometer bias/scale,
  per-session gyro startup bias), with `dt_s` on the sensor time base, quality flags and `ready`
  ([../../calibration/README.md](../../calibration/README.md));
- the noise model `calibration.NoiseModel` (provisional filter values, SI units);
- roll and pitch initialization from gravity (`calibration.frames.level_rotation`; yaw is unobservable).

Missing prerequisites: a verified sensor-to-body mounting (needed for NHC; identity is only assumed), and a
dynamic dataset with independent ground truth (stage 7). Stage 1 can start without them, on synthetic data and
on the static IMUSTATICV1 replay.
