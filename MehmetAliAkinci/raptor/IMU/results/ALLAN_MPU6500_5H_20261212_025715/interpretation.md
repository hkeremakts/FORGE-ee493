Written by hand after the analysis (2026-12-12). Numbers come from the sections above. Statements marked *hypothesis* are not
proven by this recording.

### 10.1 What is the error characteristic of this MPU-6500?

- **The constant gyro offset dominates everything else**: |b| = 1.48 deg/s (x +0.989, y −0.050, z −1.099 deg/s). It is inside the
  ±5 deg/s datasheet tolerance. Uncorrected it turns the attitude by 89° in one minute.
- **White noise is at or below the datasheet's typical value**: gyro 7.4–8.8 mdeg/s/√Hz (datasheet 10), accelerometer 167–270 µg/√Hz
  (datasheet 300). Two independent estimators (Allan, PSD) agree within 4 %.
- **Slow bias motion limits averaging after 1–2 min**: gyro flicker floor B ≈ 9–13 deg/h, accelerometer ≈ 110–125 µg.
- **The accelerometer reads |f| = 10.293 m/s², 0.49 m/s² (50 mg) too much.** Local gravity differs from 9.80665 m/s² by less than
  0.03 m/s² anywhere on Earth, so this is sensor error. Offset and scale error cannot be separated here; the size is compatible with
  the datasheet tolerances (60 mg offset, 3 % scale).
- Noise of single samples is Gaussian and uncorrelated between axes (|r| ≤ 0.03). The only clear deviation is the vibration on accel X.

### 10.2 How long is the warm-up?

About **16 min** after the first sample until the temperature slope stays below 0.05 °C/min (13–19 min for thresholds of 0.1–0.02 °C/min); time
constant 6 min. The outputs do not all follow it: accel X and Z settle with 7–8 min, gyro Y with 10 min, gyro X keeps drifting for the
whole five hours. Because the power-on time is unknown, the warm-up since power-on is longer by an unknown amount. A temperature drop of
about 0.5 °C at 45–50 min (*hypothesis*: a change in the room) is the reason why the steady region starts at 53 min.

### 10.3 How stable is the gyro bias?

| | gyro X | gyro Y | gyro Z |
|---|---|---|---|
| Change during the first 16 min | −0.041 | −0.067 | +0.005 deg/s |
| Peak to peak of 1 min means, 53–300 min | ≈ 0.08 | ≈ 0.025 | ≈ 0.025 deg/s |
| Trend, 53–300 min | +0.0165 | +0.0026 | −0.0025 deg/s per h |
| RMS change within 30 min, steady | 0.0109 | 0.0049 | 0.0056 deg/s |

**A stored bias is much less reliable than these numbers suggest.** Two pre-tests of the same sensor about two hours earlier differ from the
steady means: the 5 min recording by up to 0.07 deg/s, and the 60 s recording by 0.17 deg/s on gyro Z (−0.93 deg/s; value from the main LOG, its
raw data are on the Pi and were not analysed again). Sensor resets, handling and temperature differed between them, so this is a warning and not a
repeatability measurement. Gyro Y also shows four offsets of about −0.03 deg/s that last
8–14 s. The accelerometer excludes a real rotation, so they come from the sensor.

### 10.4 Does temperature correction help?

**Not as a gyro correction; not proven for the accelerometer.**

- Gyro X has a slope of −11 mdeg/s/°C during warm-up and −88 mdeg/s/°C afterwards. With a time term the second value falls to −22: most of it is
  drift in time that happens to run against a slowly falling temperature (r = −0.93 between temperature and time). Gyro Z even changes sign.
- Fitted on the warm-up and tested on the steady region, the temperature line is worse than a constant for gyro X and Z.
- In the drift test on held-out steady data it is worse than a constant bias (2.97° against 2.20° after 60 s). Inside the warm-up it halves
  the error of the constant (0.62° against 1.20°), but measuring the bias again at standstill is better than both (0.26°).
- Accel X is the exception: the same −11 to −13 mm/s²/°C in every region, and the held-out error falls from 11 to 2.3 mm/s². Gyro Y is similar
  in all regions (−15 to −18 mdeg/s/°C) but the last five minutes of the warm-up predict the steady bias better than its temperature line. Both
  are candidates for a controlled temperature test, not for use.

### 10.5 Allan deviation

See section 6. N is reliable on all six axes. B is medium to high except gyro Z (a local shelf; its curve falls again to 0.0014 deg/s near
1300 s). **K is not identifiable on any axis**, only bounded. The rise of gyro X at long τ is steeper than a random walk and is the slow trend seen
in the time series. Quantization noise does not appear. With the whole recording, the warm-up produces a hump that imitates a random
walk on accel X and Z; it is a transient and is rejected.

### 10.6 Which parameters for RINS-W and AI-IMU?

`noise_model.yaml` holds all values per axis. As one number per sensor (largest axis), in the discrete convention of both codes at 100 Hz:

| Code parameter | Static floor, this sensor | RINS-W uses | AI-IMU starts with | Comment |
|---|---|---|---|---|
| gyro white σ_ω | 1.1e-3 rad/s | 2e-3 | 1.4e-2 | measured |
| accelerometer white σ_a | 1.9e-2 m/s² | 7e-2 | 3.2e-2 | measured |
| gyro bias walk σ_bω | ≤ 5.5e-5 rad/s² | 5e-5 | 1e-4 | upper bound, not a measured random walk |
| accelerometer bias walk σ_ba | ≤ 8.7e-4 m/s³ | 4e-5 | 1e-3 | upper bound, not a measured random walk |
| initial gyro bias 1σ | 6e-5 rad/s after 60 s at rest | 1e-3 | 1e-4 | with a stored bias: at least 3e-3 (largest difference seen between recordings, 10.3) |

- The measured values are **lower limits** for a moving robot. Start with them, or with the larger published ones, and enlarge the white noise
  until the filter innovations on driving data are consistent. That tuning needs a driving recording with ground truth.
- The bias must be initialized from a standstill directly before the run, not from this file.
- During the first 16 min gyro Y moved as much as a random walk of K ≈ 3.8e-5 (rad/s)/√s would (change / √time; about 14 times its steady
  bound). Either warm up for 20 min first or enlarge the bias process noise during that time.
- The accelerometer needs a six-face calibration first. Its bias state would otherwise start with about 0.5 m/s² of error.

### 10.7 How much does a simple bias correction reduce static drift?

Held-out steady data, median after 60 s:

| | Attitude error | Reduction | 3D position error with aligned start | Reduction |
|---|---|---|---|---|
| No correction | 88.9° | – | 6164 m | – |
| Constant bias from the earlier 37 min | 2.20° | 40 × | 238 m | 26 × |
| Bias measured in the 60 s directly before | 0.27° | 325 × | 21 m | 294 × |

The factor for the constant bias is the same from 1 s to 60 s because bias × time dominates. Above about 100 s the uncorrected attitude error
wraps around, so ratios at 5 and 30 min mean nothing. Even the best static case reaches 21 m after one minute: inertial position needs aiding
(wheel speed, UWB, zero-velocity updates). Without the alignment, position is no better than about 870–970 m after 60 s whatever the gyro
correction, because the uncalibrated accelerometer and the tilt dominate.

### 10.8 Vibration

The line near 49.4 Hz is on for about 16 min and off for about 55 min, again and again. *Hypothesis*: a refrigerator compressor (induction motor just
below the 50 Hz mains frequency) felt through the table. It hardly touches N (fitted above 0.1 s), but it raises the standard
deviation of accel X from 0.0107 to 0.015 m/s², and it shows that the "static" table is not free of vibration.

### 10.9 Next physical experiment

**Gyro scale factor and six-face accelerometer calibration, in one session after a 20 min warm-up**, with the existing recorder:

1. Write down the power-on time (`--sensor-power-on`), so that this warm-up can be compared with the present one.
2. Gyro Z scale: turn the board by a known angle (for example 10 full turns against a fixed edge), both directions, three repetitions; then X and Y.
   The datasheet allows ±3 % scale error. That is up to 10.8° per full turn and far more than the 0.13° of heading drift per minute that remains
   after re-zeroing. For a ground robot this is the largest unknown.
3. Accelerometer: six faces, 2–3 min each, with one face repeated at the end. This separates bias and scale, which are 0.49 m/s² together.
4. Afterwards, on separate days: at least five cold power-ons of 20 min each, to measure turn-on repeatability of bias and warm-up.
