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

# ("wait", s), ("move", m, s), ("turn", deg, s). Every motion starts and ends at rest.
MOTIONS = {
    "static": [("wait", 60)],
    "straight": [("wait", 2), ("move", 1, 2.5), ("wait", 3)],
    "lturn": [("wait", 2), ("move", 1, 2.5), ("wait", 1), ("turn", 90, 2.5), ("wait", 1), ("move", 1, 2.5), ("wait", 3)],
    "rotate360": [("wait", 2), ("turn", 360, 8), ("wait", 3)],
}


def motion_at(segments, t):
    """Forward acceleration (m/s^2), yaw rate (deg/s) and whether it moves, at run time t."""
    for kind, *size, duration in segments:
        if t < duration:
            if kind == "wait":
                return 0.0, 0.0, False
            u = t / duration     # minimum-jerk profile: 10u^3 - 15u^4 + 6u^5
            if kind == "move":
                return size[0] / duration ** 2 * (60 * u - 180 * u ** 2 + 120 * u ** 3), 0.0, True
            return 0.0, size[0] / duration * 30 * u ** 2 * (1 - u) ** 2, True
        t -= duration
    return 0.0, 0.0, False


def generate(segments, errors=Errors(), seed=0, calibration_s=5.0):
    """Returns (calibration samples, run samples)."""
    rng = random.Random(seed)
    total = sum(s[-1] for s in segments)
    samples = []
    for i in range(round((calibration_s + total) * 100)):
        t = i * 0.01 + rng.uniform(0, errors.jitter)
        run_t = t - calibration_s
        forward, rate, moving = motion_at(segments, run_t) if run_t >= 0 else (0.0, 0.0, False)
        late = max(run_t, 0.0) / total
        acc_noise = math.hypot(errors.acc_noise, errors.vibration if moving else 0.0)
        acc_bias = errors.acc_bias + late * errors.acc_shift
        acc = [value + rng.gauss(0, acc_noise) for value in (forward / G + acc_bias, acc_bias, 1.0)]
        gyro = [value + rng.gauss(0, errors.gyro_noise)
                for value in (0.0, 0.0, rate + errors.gyro_bias + late * errors.gyro_shift)]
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
