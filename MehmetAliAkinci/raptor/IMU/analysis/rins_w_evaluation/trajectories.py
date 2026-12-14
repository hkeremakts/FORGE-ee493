"""Labelled synthetic training / validation / test trajectories for the RAPTOR IMUNet zero-velocity detector (S4.2).

Each trajectory is a random differential-drive mission built ONLY from the existing generators:
analysis.nhc_evaluation.scenarios.VehicleTrajectory (planar vehicle: forward speed, heading, optional heave and a
small IMU mounting error) sampled by analysis.synthetic_motion.sample, with the S2 error model applied with randomised
magnitudes (white noise at the measured MPU6500 noise-model densities, residual gyro bias, accelerometer bias, bias
random walks at the provisional K), then quantised and offset by synthetic_motion.raw_stream (calibration profile B,
MPU6500 full scales) and calibrated by the runtime calibration.ImuCalibrator exactly as on the robot. The network
input is that calibrated stream (gyro rad/s, specific force m/s^2, body FLU, 100 Hz) from the first ready sample on.

Labels: synthetic_motion.stationary_labels on the same mission WITHOUT the superimposed heave vibration (a vibrating
robot at rest is labelled stationary, as in S2 scenario 11). Truth never reaches the network input.

Mission segments (random order and parameters): rest (0.3-10 s), drive (forward or reverse, 0.02-0.8 m/s, raised-cosine
ramps 0.3-3 s, 0-15 s constant-velocity cruise, optional heading change while driving), in-place turn (20-360 deg),
creep (0.005-0.03 m/s), and short burst trains. Vibration (8-40 Hz vertical, 0.02-1.5 m/s^2 amplitude) is switched on
in random windows INDEPENDENT of the motion, so it cannot serve as a motion cue.

Split by COMPLETE trajectories: every trajectory belongs to exactly one partition and has its own seed
(SEED_BASE + partition offset + index), so no sample, noise realisation or mission is shared. The S2/S3 named
evaluation scenarios use other seed bases (2026121300+, 2026121500+, 2026121600+) and other missions and are never used
for training, early stopping or any choice.
"""
import math
import random

import numpy as np

from analysis import synthetic_motion as sm
from analysis.aided_evaluation import scenarios as S2

FORMAT = "raptor-rins-w-synthetic-trajectories/1"
SEED_BASE = 2026121700
PARTITION_OFFSET = {"train": 0, "val": 10_000, "test": 20_000}
DEFAULT_COUNTS = {"train": 64, "val": 16, "test": 16}
D = math.radians
ZERO = sm.Scalar()


def seed_of(partition, index):
    return SEED_BASE + PARTITION_OFFSET[partition] + int(index)


def _mission(rng):
    """(speed ramps, heading ramps, duration, segment tags)."""
    speed, heading, tags = [], [], []
    t = rng.uniform(2.5, 5.0)                       # initial rest (covers the 2 s RINS-W alignment window)
    target = rng.uniform(55.0, 85.0)
    while t < target:
        kind = rng.choices(("rest", "drive", "turn", "creep", "bursts"), weights=(3, 5, 2, 1, 1))[0]
        if kind == "rest":
            t += rng.uniform(0.3, 10.0) if rng.random() < 0.8 else rng.uniform(0.3, 1.2)
        elif kind in ("drive", "creep"):
            if kind == "drive":
                v = math.exp(rng.uniform(math.log(0.02), math.log(0.8)))
                ramp, cruise = rng.uniform(0.3, 3.0), rng.uniform(0.0, 15.0)
            else:
                v = rng.uniform(0.005, 0.03)
                ramp, cruise = rng.uniform(1.0, 3.0), rng.uniform(5.0, 20.0)
            v *= -1.0 if rng.random() < 0.2 else 1.0
            speed += [(t, ramp, v), (t + ramp + cruise, ramp, -v)]
            if kind == "drive" and cruise > 2.0 and rng.random() < 0.4:      # arc: heading change while driving
                d = rng.uniform(1.0, cruise)
                heading.append((t + ramp + rng.uniform(0.0, cruise - d), d, D(rng.uniform(-120.0, 120.0))))
            tags.append(f"{kind}:v={v:.3f},cruise={cruise:.1f}")
            t += 2 * ramp + cruise
        elif kind == "turn":
            ang = D(rng.uniform(20.0, 360.0)) * (1 if rng.random() < 0.5 else -1)
            dur = rng.uniform(1.5, 10.0)
            heading.append((t, dur, ang))
            tags.append(f"turn:{math.degrees(ang):.0f}deg/{dur:.1f}s")
            t += dur
        else:
            for _ in range(rng.randint(3, 10)):
                d, dur = rng.uniform(0.03, 0.15), rng.uniform(0.3, 0.8)
                v = d / dur * 2.0                                            # raised-cosine: mean = v / 2
                speed += [(t, dur / 2, v), (t + dur / 2, dur / 2, -v)]
                t += dur + rng.uniform(0.2, 1.5)
            tags.append("bursts")
        if kind != "rest" and rng.random() < 0.6:   # a stop between manoeuvres, as a ground robot does
            t += rng.uniform(0.3, 6.0)
    t += rng.uniform(2.0, 5.0)                      # final rest
    return speed, heading, t, tags


def _vibration(rng, duration):
    """Heave vibration windows independent of the motion: (Scalar sum or ZERO, description)."""
    if rng.random() >= 0.35:
        return ZERO, None
    parts, desc = [], []
    for _ in range(rng.randint(1, 3)):
        f = rng.uniform(8.0, 40.0)
        acc = math.exp(rng.uniform(math.log(0.02), math.log(1.5)))
        on = rng.uniform(0.0, duration - 5.0)
        off = min(duration - 1.0, on + rng.uniform(3.0, 25.0))
        parts.append(sm.SineScalar(acc / (2 * math.pi * f) ** 2, f, on, off))
        desc.append(f"{f:.0f}Hz {acc:.2f}m/s2 {on:.0f}-{off:.0f}s")
    return sm.SumScalar(*parts), "; ".join(desc)


def build(partition, index):
    """One labelled trajectory: dict with the calibrated network input (N x 6 float32), labels (N,) bool, t_ns, the
    SyntheticRun (truth, evaluation only) and its description. Deterministic for (partition, index)."""
    from analysis.aided_evaluation.synthetic_eval import calibrated_stream
    from analysis.nhc_evaluation.scenarios import VehicleTrajectory
    seed = seed_of(partition, index)
    rng = random.Random(seed)
    speed, heading, duration, tags = _mission(rng)
    heave, vib = _vibration(rng, duration)
    mount = (D(rng.uniform(-3, 3)), D(rng.uniform(-3, 3)), D(rng.uniform(-3, 3)))
    kw = dict(speed=sm.Scalar(ramps=tuple(speed)), heading=sm.Scalar(ramps=tuple(heading)), mounting_rpy=mount)
    traj = VehicleTrajectory(duration, heave=heave, name=f"s42_{partition}_{index}", **kw)
    run = sm.sample(traj, prefix_s=S2.PREFIX_S)
    ref = sm.sample(VehicleTrajectory(duration, name="ref", **kw), prefix_s=S2.PREFIX_S) if vib else None
    labels = sm.stationary_labels(run, ref)
    sa, sg, nm = S2._noise_sigmas()
    scale = rng.uniform(0.8, 1.5)
    sm.add_bias(run, accel=tuple(rng.uniform(-0.05, 0.05) for _ in range(3)))
    sm.add_bias(run, gyro=tuple(rng.uniform(-2e-4, 2e-4) for _ in range(3)), from_tau=0.0)
    sm.add_white_noise(run, tuple(x * scale for x in sa), tuple(x * scale for x in sg), seed=seed)
    rw = None
    if rng.random() < 0.5:
        m = rng.uniform(1.0, 10.0)
        kg = tuple(m * x for x in nm.recommended_value("gyro_bias_random_walk_K_rad_s_per_sqrt_s"))
        ka = tuple(m * x for x in nm.recommended_value("accel_bias_random_walk_K_m_s2_per_sqrt_s"))
        sm.add_bias_random_walk(run, kg, ka, seed=seed + 7)
        rw = round(m, 2)
    samples = calibrated_stream(run)
    us, lab, ts = [], [], []
    for k, s in enumerate(samples):
        if not s.ready or not s.valid:
            continue
        us.append(tuple(s.gyro_rad_s) + tuple(s.accel_m_s2))
        lab.append(labels[k])
        ts.append(s.t_sensor_ns)
    return {"partition": partition, "index": index, "seed": seed, "us": np.asarray(us, dtype=np.float32),
            "labels": np.asarray(lab, dtype=bool), "t_ns": np.asarray(ts, dtype=np.int64), "run": run,
            "full_labels": labels, "reference": ref, "samples": samples,
            "description": {"duration_s": round(duration, 2), "segments": tags, "vibration": vib,
                            "mounting_rpy_deg": [round(math.degrees(a), 2) for a in mount],
                            "noise_scale": round(scale, 3), "bias_random_walk_K_multiplier": rw}}


def _build_arrays(args):
    tr = build(*args)
    for k in ("run", "full_labels", "reference", "samples"):
        tr.pop(k)
    return tr


def build_set(counts=None, processes=4):
    """{partition: [trajectory dict without the SyntheticRun]} for all partitions (parallel, deterministic)."""
    counts = counts or DEFAULT_COUNTS
    jobs = [(p, i) for p, n in counts.items() for i in range(n)]
    if processes and processes > 1:
        from multiprocessing import Pool
        with Pool(processes) as pool:
            done = pool.map(_build_arrays, jobs)
    else:
        done = [_build_arrays(j) for j in jobs]
    out = {p: [] for p in counts}
    for tr in done:
        out[tr["partition"]].append(tr)
    return out


def summary(sets):
    """Counts per partition (for the model card and the report)."""
    out = {}
    for p, trs in sets.items():
        n = sum(len(t["labels"]) for t in trs)
        st = sum(int(t["labels"].sum()) for t in trs)
        out[p] = {"trajectories": len(trs), "seeds": [trs[0]["seed"], trs[-1]["seed"]] if trs else [],
                  "samples": n, "hours": round(n / 100.0 / 3600.0, 3),
                  "stationary_fraction": round(st / n, 4) if n else None,
                  "with_vibration": sum(1 for t in trs if t["description"]["vibration"])}
    return out
