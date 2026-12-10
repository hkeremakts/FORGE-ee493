"""Accelerometer offset for the experimental strapdown algorithm from slow turns in place. No sensor access.

    python calibrate_spin.py data/rotate360_r*.csv          # recordings of live.py, one turn each
    python calibrate_spin.py --session ../fusion/data/sessions/SESSION

Each recording: at least 3 s at rest, then one slow full turn in place on a level floor, all in one direction.
Prints FusionConfig overrides (imu.accel_bias_g); recordings and configuration are not changed.

On a level floor the axis of a turn in place is vertical. The gyro gives this axis in the body frame, the
accelerometer at rest gives the measured "up"; their difference is returned as accelerometer offset (scale 1).
What this can and cannot do: a skewed gyro axis gives the same difference as an accelerometer offset, so the
result removes the gravity leak of turns whichever it is, but it is not proof of an accelerometer offset and may
be wrong for large roll and pitch. A floor slope enters directly (1 deg = 17 mg). calibrate_faces.py measures
the accelerometer alone. Use several turns and look at the spread.
"""
import argparse
import glob
import json
import math
from pathlib import Path
import sys

from odometry import Params, calibrate, clipped

MIN_RATE = 5.0        # deg/s about body z: slower samples do not count as turning
MIN_TURN = 300.0      # deg
REST_S = 3.0          # s of rest read from a fusion session
MAX_OFFSET = 0.2      # g
WARN_SPREAD = 0.010   # g between turns


def fit(rest, samples):
    """(offset in g, turned angle in deg). rest: samples at rest; samples: those that follow, with the turn."""
    params = Params()
    calibration = calibrate(rest, params)
    if not calibration.still or max(calibration.std[4:]) >= params.gyro_std:
        raise ValueError("the IMU moved during the rest before the turn")
    if any(any(clipped(s)) for s in samples):
        raise ValueError("a sample is at the end of the measuring range; turn more slowly")
    mean = calibration.mean
    turned = {1: [0.0] * 3, -1: [0.0] * 3}       # left, right: integral of the rate vector, deg
    t = rest[-1].t
    for s in samples:
        dt, t = s.t - t, s.t
        rate = [r - b for r, b in zip(s[4:], mean[4:])]
        if abs(rate[2]) >= MIN_RATE:
            side = 1 if rate[2] > 0 else -1
            turned[side] = [a + r * dt for a, r in zip(turned[side], rate)]
    left, right = turned[1], turned[-1]
    side = 1 if left[2] >= -right[2] else -1
    angle = math.sqrt(sum(a * a for a in turned[side]))
    if angle < MIN_TURN:
        raise ValueError(f"turned only {angle:.0f} deg in one direction, at least {MIN_TURN:.0f} needed")
    if abs(turned[-side][2]) > 0.1 * abs(turned[side][2]):
        raise ValueError("turns in both directions; use one direction")
    up = [side * a / angle for a in turned[side]]
    offset = [a - u for a, u in zip(mean[1:4], up)]
    if max(abs(o) for o in offset) > MAX_OFFSET:
        raise ValueError(f"implausible offset {offset}; is the IMU flat with z up?")
    return offset, angle


def combine(offsets):
    """(mean offset, largest difference between two turns on one axis)."""
    axes = list(zip(*offsets))
    return [sum(a) / len(a) for a in axes], max(max(a) - min(a) for a in axes)


def split_session(folder):
    from calibrate_faces import session_samples
    samples = session_samples(folder)[0]
    start = samples[0].t
    return [s for s in samples if s.t < start + REST_S], [s for s in samples if s.t >= start + REST_S]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", help="recordings of live.py, for example data/rotate360_r*.csv")
    parser.add_argument("--session", type=Path, action="append", default=[], help="fusion session folder; repeatable")
    args = parser.parse_args(argv)
    from recording import load
    sources = [(f, None) for pattern in args.files for f in (sorted(glob.glob(pattern)) or [pattern])]
    sources += [(str(folder), split_session) for folder in args.session]
    if not sources:
        parser.error("give at least one recording or --session")
    offsets = []
    for source, reader in sources:
        try:
            rest, samples = reader(source) if reader else load(source)[1:3]
            offset, angle = fit(rest, samples)
        except (OSError, ValueError) as error:
            sys.exit(f"{Path(source).name}: {error}")
        offsets.append(offset)
        print(f"{Path(source).name}: {angle:.0f} deg, offset "
              + " ".join(f"{o * 1000:+.1f}" for o in offset) + " mg", file=sys.stderr)
    offset, spread = combine(offsets)
    if len(offsets) == 1:
        print("WARNING: one turn only; its floor slope cannot be told apart from an offset", file=sys.stderr)
    elif spread > WARN_SPREAD:
        print(f"WARNING: the turns differ by up to {spread * 1000:.1f} mg ({math.degrees(spread):.1f} deg): uneven "
              "floor, a tilting turn or too fast", file=sys.stderr)
    print(json.dumps({"imu": {"accel_bias_g": [round(o, 5) for o in offset]}}, indent=2))


if __name__ == "__main__":
    main()
