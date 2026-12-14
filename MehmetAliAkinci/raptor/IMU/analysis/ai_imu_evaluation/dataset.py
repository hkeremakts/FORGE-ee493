"""Synthetic training / evaluation data of stage S5 (AI-IMU): a randomized family of complete vehicle trajectories,
split by WHOLE trajectory into train / validation / test before any training, and the prepared network input.

Trajectories reuse the S3 vehicle model (analysis.nhc_evaluation.scenarios.VehicleTrajectory: differential-drive
vehicle, optional lateral slip, heave, lever arm and mounting error) and the S2 error model (analysis.aided_evaluation.
scenarios._errors: accelerometer bias on every sample, residual gyro bias from the first navigation epoch, white noise
at the MEASURED MPU6500 densities of configs/noise/mpu6500_noise_model.yaml). Only the bias values are randomized here
(within the ranges of the S2/S3 scenarios); every trajectory has the 30 s stationary startup prefix of S2/S3.

Templates (one per trajectory, cycled by index so that every split contains each template):
    stop_turn   straight legs with stops and in-place turns          (S3 C1 family)
    arcs        continuous driving with curved segments             (S3 C2 family)
    slow        slow driving 0.05-0.15 m/s with stops                (S2 s06 family)
    cruise      long constant-velocity leg (no stop for 15-30 s)     (S2 s07 family)
Perturbations, independently per trajectory: lateral slip pulses, vertical bumps, 15-30 Hz vertical vibration,
lever arm up to 0.15 m, mounting yaw error up to 3 deg.

Preparation runs the RUN-TIME front end (raw counts -> calibration.ImuCalibrator profile B -> the S1 stationary
initializer) and keeps, from the first navigation epoch on, the calibrated body-frame samples the S5 network and
filter receive at run time, the initial attitude of the leveling, and the truth in the navigation frame of the
estimator (origin at the first epoch, rotated by the true initial yaw, as analysis.aided_evaluation.metrics.
TruthComparison). Truth is used for the training loss and for evaluation only.

Seeds: FAMILY_SEED_BASE + index (disjoint from the S2 2026121300+, S3 2026121500+/2026121600+ seed ranges).
"""
from dataclasses import dataclass, field
import hashlib
import json
import math
from pathlib import Path
import random
from typing import List, Tuple

import numpy as np

from analysis import synthetic_motion as sm
from analysis.aided_evaluation import scenarios as S2
from analysis.nhc_evaluation import scenarios as S3

D = math.radians
IMU_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = IMU_ROOT / "datasets" / "synthetic" / "ai_imu"
FAMILY_SEED_BASE = 2026121700
TEMPLATES = ("stop_turn", "arcs", "slow", "cruise")
DATASET_FORMAT = "raptor-ai-imu-dataset/1"
DEFAULT_SPLIT = {"train": 40, "validation": 8, "test": 12}
INTEGRATED = ("initial", "propagated", "propagated_gap")


@dataclass
class Trajectory:
    """One complete synthetic trajectory (VehicleScenario-compatible fields plus its tags)."""
    key: str
    name: str
    template: str
    tags: List[str]
    run: object
    lever: Tuple[float, float, float]
    seed: int
    description: str = ""
    violation_s: List[Tuple[float, float]] = field(default_factory=list)


def _legs(rng, n, cruise, turns):
    return [(rng.uniform(*cruise), rng.choice((-1, 1)) * D(rng.uniform(*turns))) for _ in range(n)]


def make_trajectory(index, seed_base=FAMILY_SEED_BASE):
    """Trajectory `index` of the family (deterministic in seed_base + index)."""
    seed = seed_base + index
    rng = random.Random(seed)
    template = TEMPLATES[index % len(TEMPLATES)]
    tags = [template]
    if template == "stop_turn":
        v = rng.uniform(0.3, 0.8)
        sp, hd, T = S3._drive_profile(_legs(rng, rng.randint(2, 4), (3.0, 8.0), (45.0, 180.0)), v=v,
                                      turn_s=rng.uniform(1.5, 3.0), stop_s=rng.uniform(1.0, 3.0))
        desc = f"{v:.2f} m/s legs with stops and in-place turns"
    elif template == "arcs":
        v = rng.uniform(0.3, 0.8)
        cruise = rng.uniform(25.0, 40.0)
        k = rng.randint(2, 4)
        starts = sorted(rng.uniform(2.0, cruise - 6.0) for _ in range(k))
        turns, last = [], -10.0
        for a in starts:
            a = max(a, last + 5.0)
            if a > cruise - 4.0:
                break
            d = rng.uniform(2.0, 4.0)
            turns.append((a, d, rng.choice((-1, 1)) * D(rng.uniform(60.0, 200.0))))
            last = a + d
        sp, hd, T = S3._arc_profile(v=v, cruise=cruise, turns=tuple(turns))
        desc = f"{v:.2f} m/s continuous driving with {len(turns)} curves"
    elif template == "slow":
        v = rng.uniform(0.05, 0.15)
        sp, hd, T = S3._drive_profile(_legs(rng, rng.randint(2, 3), (6.0, 12.0), (30.0, 120.0)), v=v, ramp=2.0)
        desc = f"slow {v:.2f} m/s legs with stops and turns"
        tags.append("slow_motion")
    else:
        v = rng.uniform(0.3, 0.8)
        sp, hd, T = S3._drive_profile([(rng.uniform(15.0, 30.0), 0.0)], v=v)
        desc = f"{v:.2f} m/s constant-velocity cruise"
        tags.append("constant_velocity")
    slip = heave = S3.ZERO
    violations = []
    t_lo, t_hi = 4.0, max(5.0, T - 6.0)
    if rng.random() < 0.35:
        parts = []
        for _ in range(rng.randint(1, 2)):
            t0, hold, amp = rng.uniform(t_lo, t_hi), rng.uniform(0.3, 1.5), rng.choice((-1, 1)) * rng.uniform(0.05, 0.2)
            parts.append(S3._pulse(t0, 0.3, hold, amp))
            violations.append((t0, t0 + 0.6 + hold))
        slip = sm.SumScalar(*parts)
        tags.append("slip")
        desc += ", lateral slip"
    heave_parts = []
    if rng.random() < 0.3:
        times = sorted(rng.uniform(t_lo, t_hi) for _ in range(rng.randint(2, 4)))
        heave_parts += [S3._pulse(t, 0.15, 0.0, rng.uniform(0.01, 0.025)) for t in times]
        violations += [(t, t + 0.3) for t in times]
        tags.append("bumps")
        desc += ", bumps"
    if rng.random() < 0.3:
        freq, amp = rng.uniform(15.0, 30.0), rng.uniform(2.0e-5, 1.5e-4)
        heave_parts.append(sm.SineScalar(amp, freq, 1.0, T - 1.0))
        tags.append("vibration")
        desc += f", {freq:.0f} Hz vibration {(2 * math.pi * freq) ** 2 * amp:.2f} m/s^2"
    if heave_parts:
        heave = sm.SumScalar(*heave_parts)
    lever = (0.0, 0.0, 0.0)
    if rng.random() < 0.3:
        lever = (rng.uniform(-0.15, 0.15), rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05))
        tags.append("lever_arm")
    mounting = (0.0, 0.0, 0.0)
    if rng.random() < 0.2:
        mounting = (0.0, 0.0, D(rng.choice((-1, 1)) * rng.uniform(0.5, 3.0)))
        tags.append("mounting_error")
    traj = S3.VehicleTrajectory(T, sp, hd, slip=slip, heave=heave, lever=lever, mounting_rpy=mounting,
                                name=f"family_{index:03d}")
    run = sm.sample(traj, prefix_s=S2.PREFIX_S)
    gyro = tuple(rng.uniform(-1.5e-4, 1.5e-4) for _ in range(3))
    accel = tuple(rng.uniform(-0.03, 0.03) for _ in range(3))
    S2._errors(run, seed, gyro=gyro, accel=accel)
    return Trajectory(f"F{index:03d}", traj.name, template, tags, run, lever, seed, desc, violations)


def split_indices(counts=None, seed_base=FAMILY_SEED_BASE):
    """Trajectory indices per split, fixed BEFORE training: contiguous index blocks, so every split cycles through
    all templates and no trajectory (no sample of it) appears in two splits."""
    counts = dict(counts or DEFAULT_SPLIT)
    out, start = {}, 0
    for name in ("train", "validation", "test"):
        out[name] = list(range(start, start + counts[name]))
        start += counts[name]
    return out


def front_end(run, profile=None, ai_config=None):
    """Calibrated samples of the run-time front end from the first navigation epoch: (t_ns, u (n,6), Rot0, steps)."""
    from algorithms.ai_imu import load_config
    from algorithms.baseline_ins.navigator import NavigationPipeline
    from analysis.aided_evaluation.synthetic_eval import _profile
    from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
    from algorithms.baseline_ins import quaternion as quat
    profile = profile or _profile()
    cfg = (ai_config or load_config()).ins
    pipe = NavigationPipeline(profile, config=cfg, covariance=False, period_ns=run.period_ns)
    t_ns, u, rot0 = [], [], None
    for raw in sm.raw_stream(run, profile, GYRO_OFFSET):
        cal = pipe.calibrator.process(raw)
        out = pipe.process_calibrated(cal)
        if out is None or out.step not in INTEGRATED:
            continue
        if rot0 is None:
            rot0 = np.array(quat.to_matrix(out.q), dtype=float)
        t_ns.append(cal.t_sensor_ns)
        u.append(tuple(cal.gyro_rad_s) + tuple(cal.accel_m_s2))
    pipe.finish()
    if rot0 is None:
        raise RuntimeError(f"{run.name}: the S1 initializer did not start navigation")
    return np.array(t_ns, dtype=np.int64), np.array(u, dtype=float), rot0


def truth_in_nav(run, t_ns):
    """Truth (p, v, R) at the samples t_ns in the estimator's navigation frame (TruthComparison convention)."""
    start = run.nav_start_index
    R0 = np.array(run.truth_R[start])
    yaw0 = math.atan2(R0[1, 0], R0[0, 0])
    c, s = math.cos(-yaw0), math.sin(-yaw0)
    A = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
    p0 = np.array(run.truth_p[start])
    k = np.rint(t_ns / run.period_ns).astype(int)
    p = np.array([A @ (np.array(run.truth_p[i]) - p0) for i in k])
    v = np.array([A @ np.array(run.truth_v[i]) for i in k])
    R = np.array([A @ np.array(run.truth_R[i]) for i in k])
    return p, v, R, k


def prepare(traj, profile=None, ai_config=None):
    t_ns, u, rot0 = front_end(traj.run, profile, ai_config)
    p, v, R, k = truth_in_nav(traj.run, t_ns)
    if k[0] != traj.run.nav_start_index:
        raise RuntimeError(f"{traj.key}: first navigation sample {k[0]} != nav start {traj.run.nav_start_index}")
    return {"t_s": (t_ns - t_ns[0]) / 1e9, "u": u, "rot0": rot0, "p": p, "v": v, "R": R}


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build(dataset_id="family_v1", counts=None, root=DATA_ROOT, progress=print):
    """Generate, prepare and store the family (npz per trajectory + manifest.json). Existing files are reused only
    if their checksum matches the manifest."""
    folder = Path(root) / dataset_id
    folder.mkdir(parents=True, exist_ok=True)
    splits = split_indices(counts)
    manifest_path = folder / "manifest.json"
    old = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    old_items = {it["key"]: it for it in old.get("trajectories", [])}
    items = []
    for split, idxs in splits.items():
        for i in idxs:
            key = f"F{i:03d}"
            path = folder / f"{key}.npz"
            prev = old_items.get(key)
            if prev and path.exists() and prev.get("sha256") == _sha(path) and prev.get("split") == split:
                items.append(prev)
                continue
            traj = make_trajectory(i)
            data = prepare(traj)
            np.savez(path, **data)
            dist = float(np.sum(np.linalg.norm(np.diff(data["p"][:, :2], axis=0), axis=1)))
            items.append({"key": key, "index": i, "split": split, "template": traj.template, "tags": traj.tags,
                          "seed": traj.seed, "description": traj.description, "lever_m": list(traj.lever),
                          "violation_s": traj.violation_s, "samples": int(len(data["t_s"])),
                          "duration_s": float(data["t_s"][-1]), "path_length_m": dist,
                          "file": path.name, "sha256": _sha(path)})
            progress(f"  {key} {split:10s} {traj.template:9s} {items[-1]['duration_s']:5.1f} s {dist:5.1f} m "
                     f"{','.join(traj.tags[1:])}")
    manifest = {"format": DATASET_FORMAT, "dataset_id": dataset_id, "seed_base": FAMILY_SEED_BASE,
                "split_policy": "by complete trajectory, fixed index blocks before training",
                "counts": {k: len(v) for k, v in splits.items()}, "templates": list(TEMPLATES),
                "noise": "white noise at the measured MPU6500 densities (configs/noise/mpu6500_noise_model.yaml)",
                "front_end": "raw counts -> ImuCalibrator profile B (validated_default) -> S1 stationary initializer",
                "trajectories": items}
    manifest_path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    return folder, manifest


def load(folder, split=None):
    """[(item, arrays)] of a stored dataset, optionally one split; checksums are verified."""
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    out = []
    for it in manifest["trajectories"]:
        if split is not None and it["split"] != split:
            continue
        path = folder / it["file"]
        if _sha(path) != it["sha256"]:
            raise ValueError(f"{path}: checksum mismatch with the manifest")
        with np.load(path) as d:
            out.append((it, {k: d[k] for k in d.files}))
    return out
