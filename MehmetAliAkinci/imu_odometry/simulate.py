"""Synthetic MPU6050 recordings, to check the software without hardware.

    python simulate.py            # 4 tests x 3 runs into data/synthetic

The error sizes below are assumptions. The results say nothing about the real sensor.
"""
import argparse
import csv
from dataclasses import dataclass
import math
from pathlib import Path
import random
from typing import NamedTuple

from odometry import G, Sample
from recording import COLUMNS, TESTS, make_truth, write_meta


@dataclass(frozen=True)
class Errors:
    acc_noise: float = 0.004       # g, per sample
    gyro_noise: float = 0.05       # deg/s, per sample
    vibration: float = 0.015       # g, extra accelerometer noise while moving
    acc_bias: float = 0.02         # g
    gyro_bias: float = 1.5         # deg/s
    acc_shift: float = 0.003       # g, bias change after calibration, reached at the end of the run
    gyro_shift: float = 0.05       # deg/s, the same for the gyro
    jitter: float = 0.0003         # s


PERFECT = Errors(0, 0, 0, 0, 0, 0, 0, 0)

# ("wait", s), ("move", m, s), ("turn", deg, s), ("shake", s). Every motion starts and ends at rest.
# "move" and "turn" may end with a tilt change (roll deg, pitch deg) made during the segment.
# "shake": standing still but vibrating, like the wobble after a hand push; the detector sees motion.
MOTIONS = {
    "static": [("wait", 60)],
    "straight": [("wait", 2), ("move", 1, 2.5), ("wait", 3)],
    "lturn": [("wait", 2), ("move", 1, 2.5), ("wait", 1), ("turn", 90, 2.5), ("wait", 1), ("move", 1, 2.5), ("wait", 3)],
    "rotate360": [("wait", 2), ("turn", 360, 8), ("wait", 3)],
}


class Motion(NamedTuple):
    forward: float      # m/s^2, along the heading in the horizontal plane
    roll: float         # deg
    pitch: float        # deg, positive nose down
    roll_rate: float    # deg/s
    pitch_rate: float   # deg/s
    yaw_rate: float     # deg/s, about the vertical
    moving: bool


def duration_of(segment):
    return segment[1] if segment[0] in ("wait", "shake") else segment[2]


def motion_at(segments, t, start_tilt=(0.0, 0.0)):
    """The motion at run time t."""
    roll, pitch = start_tilt
    for kind, *rest in segments:
        duration = duration_of((kind, *rest))
        tilt = (0.0, 0.0) if kind in ("wait", "shake") else (tuple(rest[2:]) + (0.0, 0.0))[:2]
        if t < duration:
            if kind in ("wait", "shake"):
                return Motion(0.0, roll, pitch, 0.0, 0.0, 0.0, kind == "shake")
            size = rest[0]
            u = t / duration     # minimum-jerk profile: 10u^3 - 15u^4 + 6u^5
            share, rate = 10 * u ** 3 - 15 * u ** 4 + 6 * u ** 5, 30 * u ** 2 * (1 - u) ** 2 / duration
            roll, pitch = roll + tilt[0] * share, pitch + tilt[1] * share
            if kind == "move":
                forward, yaw_rate = size / duration ** 2 * (60 * u - 180 * u ** 2 + 120 * u ** 3), 0.0
            else:
                forward, yaw_rate = 0.0, size / duration * 30 * u ** 2 * (1 - u) ** 2
            return Motion(forward, roll, pitch, tilt[0] * rate, tilt[1] * rate, yaw_rate, True)
        roll, pitch = roll + tilt[0], pitch + tilt[1]
        t -= duration
    return Motion(0.0, roll, pitch, 0.0, 0.0, 0.0, False)


def sensor_frame(motion):
    """Specific force (g) and rate (deg/s) in the sensor frame; level motion gives (a/G, 0, 1) and (0, 0, yaw rate)."""
    sr, cr = math.sin(math.radians(motion.roll)), math.cos(math.radians(motion.roll))
    sp, cp = math.sin(math.radians(motion.pitch)), math.cos(math.radians(motion.pitch))
    forward = motion.forward / G
    acc = (cp * forward - sp * 1.0, sr * (sp * forward + cp * 1.0), cr * (sp * forward + cp * 1.0))
    # Euler rates (z, y, x order) to body rates.
    dr, dp, dy = motion.roll_rate, motion.pitch_rate, motion.yaw_rate
    gyro = (dr - dy * sp, dp * cr + dy * cp * sr, dy * cp * cr - dp * sr)
    return acc, gyro


def generate(segments, errors=Errors(), seed=0, calibration_s=5.0, start_tilt=(0.0, 0.0), tilt_rates=True):
    """Returns (calibration samples, run samples). start_tilt: (roll, pitch) in deg from the beginning.

    tilt_rates=False: the gyro does not see the tilt changes, only the accelerometer does. The tilt
    estimate then lags the true tilt by the whole change until a stop levels it.
    """
    rng = random.Random(seed)
    total = sum(duration_of(s) for s in segments)
    still = Motion(0.0, *start_tilt, 0.0, 0.0, 0.0, False)
    samples = []
    for i in range(round((calibration_s + total) * 100)):
        t = i * 0.01 + rng.uniform(0, errors.jitter)
        run_t = t - calibration_s
        motion = motion_at(segments, run_t, start_tilt) if run_t >= 0 else still
        (fx, fy, fz), (wx, wy, wz) = sensor_frame(motion)
        if not tilt_rates:
            _, (wx, wy, wz) = sensor_frame(motion._replace(roll_rate=0.0, pitch_rate=0.0))
        late = max(run_t, 0.0) / total
        acc_noise = math.hypot(errors.acc_noise, errors.vibration if motion.moving else 0.0)
        acc_bias = errors.acc_bias + late * errors.acc_shift
        acc = [value + rng.gauss(0, acc_noise) for value in (fx + acc_bias, fy + acc_bias, fz)]
        gyro = [value + rng.gauss(0, errors.gyro_noise)
                for value in (wx, wy, wz + errors.gyro_bias + late * errors.gyro_shift)]
        samples.append(Sample(round(t, 6), *(quantize(v, 16384) for v in acc), *(quantize(v, 131) for v in gyro)))
    split = sum(s.t < calibration_s for s in samples)
    return samples[:split], samples[split:]


def quantize(value, scale):
    return max(-32768, min(32767, round(value * scale))) / scale


def write_recording(path, test, run, calibration, samples):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        writer.writerows(("cal", *s) for s in calibration)
        writer.writerows(("run", *s) for s in samples)
    write_meta(path, {"test": test, "run": run, "synthetic": True,
                      "truth": make_truth(TESTS[test][0], ("x_m", "y_m", "yaw_deg"))})


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sentetik kayıt üretir (gerçek sensör verisi değildir).")
    parser.add_argument("--out", default="data/synthetic")
    args = parser.parse_args(argv)
    for test, segments in MOTIONS.items():
        for run in (1, 2, 3):
            path = Path(args.out) / f"{test}_r{run}_synthetic.csv"
            write_recording(path, test, run, *generate(segments, seed=f"{test}{run}"))
            print(path)


if __name__ == "__main__":
    main()
