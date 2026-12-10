"""Six-face accelerometer calibration for the experimental strapdown algorithm. No sensor access.

    python calibrate_faces.py --session ../fusion/data/sessions/SESSION
    python calibrate_faces.py faces.json      # {"+x": [[ax, ay, az], ...], "-x": ..., "+y", "-y", "+z", "-z"}

Faces are named after the BODY axis that points up; values in g. In a fusion session the operator sets the
marker (+x, -x, ...) after putting the box down and keeps it still for 4 s; 0.8-3.8 s after the marker are used.
Prints FusionConfig overrides (imu.accel_bias_g, imu.accel_scale); recordings and configuration are not changed.
Offset and scale per axis only: the axes are assumed to be square to each other and to the faces. Check the
result on tilted poses that were not used here.
"""
import argparse
import json
import math
from pathlib import Path
import sys

from odometry import Params, Sample, mean_std

FACES = ("+x", "-x", "+y", "-y", "+z", "-z")
MAX_RESIDUAL = 0.03    # g


def fit(faces):
    limit = Params().acc_std
    means = {}
    for face in FACES:
        samples = faces[face]
        if len(samples) < 100 or any(len(r) != 3 or not all(math.isfinite(v) for v in r) for r in samples):
            raise ValueError(f"{face}: need at least 100 finite three-axis samples")
        mean, std = zip(*(mean_std(axis) for axis in zip(*samples)))
        if max(std) > limit:
            raise ValueError(f"{face}: acceleration not quiet")
        means[face] = mean
    bias, scale = [], []
    for i, axis in enumerate("xyz"):
        up, down = means["+" + axis][i], means["-" + axis][i]
        bias.append((up + down) / 2)
        scale.append((up - down) / 2)
        if not 0.8 < scale[i] < 1.2 or abs(bias[i]) > 0.2:
            raise ValueError(f"{axis}: implausible scale or offset, or wrong face names")
    for face, mean in means.items():
        expected = [0.0, 0.0, 0.0]
        expected["xyz".index(face[1])] = 1.0 if face[0] == "+" else -1.0
        residual = math.sqrt(sum(((m - b) / s - e) ** 2 for m, b, s, e in zip(mean, bias, scale, expected)))
        if residual > MAX_RESIDUAL:
            raise ValueError(f"{face}: {residual:.3f} g away from the face direction; put the box down square")
    return {"imu": {"accel_bias_g": bias, "accel_scale": scale}}


def session_samples(folder):
    """(samples in the body frame with t in s, {marker label: t}) of a fusion session."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from fusion.frames import body_from_sensor
    from fusion.session import load_session
    data = load_session(folder)
    to_body = body_from_sensor(data.meta["params"]["mount"]["body_from_sensor"])
    imu = [e for e in data.inputs if e["kind"] == "imu"]
    if not imu:
        raise ValueError(f"{folder}: no IMU data")
    t0 = imu[0]["t_ns"]
    samples = [Sample((e["t_ns"] - t0) / 1e9, *to_body(e["acc_g"]), *to_body(e["gyro_dps"])) for e in imu]
    markers = {}
    for e in data.inputs:
        if e["kind"] == "control" and e.get("name") == "marker":
            label = (e.get("value") or {}).get("label")
            if label in FACES and label in markers:
                raise ValueError(f"marker {label} was set twice")
            markers[label] = (e["t_ns"] - t0) / 1e9
    return samples, markers


def from_session(folder):
    samples, markers = session_samples(folder)
    params, faces = Params(), {}
    for face in FACES:
        if face not in markers:
            raise ValueError(f"marker {face} is missing")
        rows = [s for s in samples if 0.8 <= s.t - markers[face] <= 3.8]
        if len(rows) < 250 or max(b.t - a.t for a, b in zip(rows, rows[1:])) > params.max_dt_s:
            raise ValueError(f"{face}: too few samples or a gap; keep still for 4 s after the marker")
        if max(mean_std(axis)[1] for axis in list(zip(*rows))[4:]) > params.gyro_std:
            raise ValueError(f"{face}: gyro not quiet")
        faces[face] = [s[1:4] for s in rows]
    return faces


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("faces", type=Path, nargs="?")
    parser.add_argument("--session", type=Path)
    args = parser.parse_args(argv)
    if bool(args.faces) == bool(args.session):
        parser.error("give faces.json or --session, not both")
    try:
        faces = from_session(args.session) if args.session else json.loads(args.faces.read_text(encoding="utf-8"))
        print(json.dumps(fit(faces), indent=2))
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f"calibration not possible: {error}")


if __name__ == "__main__":
    main()
