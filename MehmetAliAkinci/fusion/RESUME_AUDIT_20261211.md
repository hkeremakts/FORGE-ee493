# Resumed IMU investigation - 2026-12-11

## Verified current state

The supplied handover was stale. Local HEAD and the local origin/main reference are
`1a11fd0`; the user ran `git pull --ff-only` and reported `Already up to date`.
The second-pass work is committed: tilt is the default again, strapdown is experimental,
rest confirmation compares against its confirmation reference, and a single clipped
accelerometer sample no longer interrupts strapdown. Existing arena edits were preserved.

Before this change, 106 fusion tests and 68 IMU tests passed locally. This is software
validation, not hardware accuracy validation. No Pi deployment was performed.

## Reproduced recording behaviour

Replayed the locally transferred sessions, without changing their inputs or configuration.
Values below are IMU-only unless stated otherwise. There is no measured trajectory or
endpoint reference in these two sessions; distances are not accuracy measurements.

| Session | Recorded tilt maximum step (m) | Strapdown maximum step (m) | Tilt final distance from start (m) | Strapdown final distance from start (m) |
| --- | ---: | ---: | ---: | ---: |
| imu_test_r1_20261210_234806 (operator: level lift/lower) | 3.399 | 0.044 | 0.770 | 7.036 |
| imu_test2_r1_20261210_234913 (operator: tilt) | 3.926 | 0.161 | 1.910 | 75.493 |

Strapdown now continues after the isolated clipping event, so its tilt trace reaches the
end of the recording. Its 75.493 m final distance must not be compared with an earlier
interrupted run as if the durations were equal. Smoother steps do not establish accuracy.
These replays contain no external rest confirmations or UWB position updates.

## First targeted fix: reject disturbed initialization

The fusion start path accepted a legacy tilt/yaw calibration even when its calibration
flag indicated movement. The legacy flag also checks only gyro Z variance. Consequently,
movement about gyro X/Y could be missed. FusionCore now validates the standard deviations
of all three accelerometer and all three gyro channels against the existing configured
thresholds before constructing either estimator. A failed start leaves raw acquisition
and UWB processing available but publishes no IMU/fused position.

This does not identify constant-velocity motion, nor distinguish constant angular motion
from gyro bias in every case. It is a disturbance check, not proof of physical rest.
It does not change gravity compensation, integration, ZUPT, default algorithms or the
retrospective correction. It therefore does not fix the observed lift/turn drift.

Three regression tests cover nine disturbed starts (three acceleration axes, and three
gyro axes for both legacy algorithms) plus a valid quiet start. All nine disturbed cases
were accepted before the fix and are rejected after it. The quiet start still succeeds.
Replay of the original two sessions after the fix preserves all 2470/1250 non-summary
records, with maximum numeric differences 3.33e-16 / 8.88e-16 against stored outputs.
Historically disturbed starts will intentionally fail when replayed by this revised core;
use the recorded software revision when exact reproduction of such a start is required.

## What remains

- Default tilt still has retrospective stop jumps; strapdown still drifts excessively.
- Independent accelerometer offset/scale calibration is missing from the inspected data.
  The existing six-face tool estimates diagonal scale and offset, not a full gyro/accel
  alignment matrix. Independent tilted poses and turns must validate its result.
- A spin-derived offset is not a substitute for independent calibration: gyro alignment,
  physical tilt, and acceleration bias are not uniquely separated by the available runs.
- New rest controls still need a browser check and a hardware trial.
- Stop/fetch messages remain a separate unfinished issue; they were inspected, not changed.

Next: obtain six stationary face recordings and independent validation poses, estimate
offset/scale, then rerun held-out movement tests before changing the deployed estimator.
Do not claim that longer startup averaging alone solves the problem.
