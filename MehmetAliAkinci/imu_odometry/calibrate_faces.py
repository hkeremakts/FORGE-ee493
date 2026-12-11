"""Six-face accelerometer calibration: offset and scale per axis. No sensor access, standard library only.

    python calibrate_faces.py --poses CALIBRATION_FOLDER --profile profiles/MPU-A.json     (from calibrate_record.py)
    python calibrate_faces.py --poses ANOTHER_FOLDER --verify profiles/MPU-A.json          (independent check)
    python calibrate_faces.py --session ../fusion/data/sessions/SESSION
    python calibrate_faces.py faces.json      # {"+x": [[ax, ay, az], ...], "-x": ..., "+y", "-y", "+z", "-z"}

--poses works in the axes of the SENSOR and writes a profile (accel_profile.py). A profile is a file and nothing
more: it is used only where its name is given. --verify uses the tilted poses, which the fit never sees.

--session and faces.json name the BODY axis that points up; values in g. In a fusion session the operator sets the
marker (+x, -x, ...) after putting the box down and keeps it still for 4 s; 0.8-3.8 s after the marker are used.
They print FusionConfig overrides (imu.accel_bias_g, imu.accel_scale); recordings and configuration are not changed.

Offset and scale per axis only: the axes are assumed to be square to each other. Six poses for six unknowns: that
they fit afterwards proves nothing, only other poses do. The angle between the accelerometer's and the gyro's axes
is not seen by any still pose.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time

import accel_profile
from odometry import Params, Sample, mean_std
import raw_recording

FACES = ("+x", "-x", "+y", "-y", "+z", "-z")
MAX_RESIDUAL = 0.03    # g

# Poses of calibrate_record.py. The limits for noise and gaps are those of the odometry (Params).
SCHEMA = "raptor-accel-calibration/1"
HOLD_S = 5.0                # s recorded per pose
MIN_FILL = 0.8              # of the samples that HOLD_S has at the nominal rate
MAX_RAW_TILT_DEG = 10.0     # of a face before calibration: a 60 mg offset alone looks like 3.4 degrees
MAX_TILT_DEG = 5.0          # of a face after calibration; the fit allows for it, see fit()
MIN_TILTED_DEG = 15.0       # of a check pose from every axis and from the other check poses
MIN_CHECK_POSES = 3
NORM_LIMIT_G = 0.010        # assumed, not from a requirement: | |a| - 1 g | of the check poses after calibration


def fit(faces, max_residual=MAX_RESIDUAL):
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
    bias = [(means["+" + a][i] + means["-" + a][i]) / 2 for i, a in enumerate("xyz")]
    scale = [(means["+" + a][i] - means["-" + a][i]) / 2 for i, a in enumerate("xyz")]
    for _ in range(30):      # a face that is not level reads cos(tilt), not 1; the tilt is in the two other axes
        def along(face, i):
            return math.sqrt(max(0.5, 1 - sum(((means[face][j] - bias[j]) / scale[j]) ** 2 for j in range(3) if j != i)))
        if any(not 0.5 < v < 1.5 for v in scale):
            break
        new = []
        for i, axis in enumerate("xyz"):
            up, down = along("+" + axis, i), along("-" + axis, i)
            k = (means["+" + axis][i] - means["-" + axis][i]) / (up + down)
            new.append((means["+" + axis][i] - k * up, k))
        bias, scale = [list(v) for v in zip(*new)]
    for i, axis in enumerate("xyz"):
        if not 0.8 < scale[i] < 1.2 or abs(bias[i]) > 0.2:
            raise ValueError(f"{axis}: implausible scale or offset, or wrong face names")
    for face, mean in means.items():
        expected = [0.0, 0.0, 0.0]
        expected["xyz".index(face[1])] = 1.0 if face[0] == "+" else -1.0
        residual = math.sqrt(sum(((m - b) / s - e) ** 2 for m, b, s, e in zip(mean, bias, scale, expected)))
        if residual > max_residual:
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


# ---- poses of calibrate_record.py
def up_face(acc):
    """(face that points up, its angle from the vertical in degrees) of a mean acceleration at rest."""
    norm = math.sqrt(sum(v * v for v in acc))
    if not norm:
        return None, 180.0
    i = max(range(3), key=lambda k: abs(acc[k]))
    return ("+" if acc[i] > 0 else "-") + "xyz"[i], math.degrees(math.acos(min(1.0, abs(acc[i]) / norm)))


def angle_deg(a, b):
    cos = sum(x * y for x, y in zip(a, b)) / math.sqrt(sum(x * x for x in a) * sum(y * y for y in b))
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))


def evaluate(data, face=None, others=()):
    """(reasons to refuse the pose in Turkish, quality values) of one sensor of a recording.

    data: raw_recording.SensorData or None. face: which axis of this sensor must point up; None for a tilted check
    pose, which must differ from the mean accelerations ``others``.
    """
    if data is None or len(data.rows) < 3:
        return ["bu sensörden veri gelmedi"], {"samples": 0 if data is None else len(data.rows)}
    params, reasons = Params(), []
    mean, std = zip(*(mean_std(axis) for axis in zip(*data.acc_g)))
    third = len(data.acc_g) // 3
    drift = max(abs(mean_std(a)[0] - mean_std(b)[0])
                for a, b in zip(zip(*data.acc_g[:third]), zip(*data.acc_g[-third:])))
    gap_ms = max(b - a for a, b in zip(data.times_ns, data.times_ns[1:])) / 1e6
    norm, (up, tilt) = math.sqrt(sum(v * v for v in mean)), up_face(mean)
    needed = round(MIN_FILL * HOLD_S * data.description["nominal_rate_hz"])
    quality = {"samples": len(data.rows), "needed": needed, "rate_hz": round(data.timing["rate_hz"] or 0, 2),
               "max_gap_ms": round(gap_ms, 1), "mean_g": [round(v, 6) for v in mean], "std_g": [round(v, 6) for v in std],
               "drift_g": round(drift, 6), "norm_g": round(norm, 6), "saturated": len(data.saturated),
               "discontinuities": len(data.breaks), "up": up, "raw_tilt_deg": round(tilt, 2)}
    if len(data.rows) < needed:
        reasons.append(f"örnek az: {len(data.rows)}, en az {needed} gerekli")
    if gap_ms > params.max_dt_s * 1e3 or data.breaks:
        reasons.append(f"veride boşluk var (en uzunu {gap_ms:.0f} ms, kopma {len(data.breaks)})")
    if data.saturated:
        reasons.append(f"{len(data.saturated)} örnek ölçüm sınırına dayandı")
    if max(std) > params.acc_std:
        reasons.append(f"ivme sakin değil: std {max(std) * 1e3:.1f} mg, sınır {params.acc_std * 1e3:.0f} mg")
    if drift > params.acc_std / 2:
        reasons.append(f"poz kayıt sırasında kaydı: {drift * 1e3:.1f} mg")
    if data.gyro_dps:
        gyro_mean, gyro_std = zip(*(mean_std(axis) for axis in zip(*data.gyro_dps)))
        quality.update(gyro_mean_dps=[round(v, 4) for v in gyro_mean], gyro_std_dps=[round(v, 4) for v in gyro_std])
        if max(gyro_std) > params.gyro_std:
            reasons.append(f"jiroskop sakin değil: std {max(gyro_std):.2f} °/s, sınır {params.gyro_std} °/s")
    if abs(norm - 1) > 0.2:
        reasons.append(f"ivme büyüklüğü {norm:.2f} g, yerçekimi olamaz")
    elif face is None:
        if tilt < MIN_TILTED_DEG:
            reasons.append(f"yeterince eğik değil: {up} ekseninden yalnız {tilt:.0f}°, en az {MIN_TILTED_DEG:.0f}° gerekli")
        elif any(angle_deg(mean, other) < MIN_TILTED_DEG for other in others):
            reasons.append("önceki eğik pozlardan birine çok yakın; başka bir yöne eğin")
    elif up != face:
        reasons.append(f"yanlış yön: {face} yukarı bekleniyordu, {up} yukarıda")
    elif tilt > MAX_RAW_TILT_DEG:
        reasons.append(f"{face} dik durmuyor: yaklaşık {tilt:.0f}° eğik, sınır {MAX_RAW_TILT_DEG:.0f}°")
    return reasons, quality


def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_poses(folder, sensor="mpu"):
    """(calibration.json, identity of the sensor, {pose: {"samples", "quality", "source"}}) of the accepted poses.

    Every pose is checked again from its raw file; one that no longer passes raises ValueError.
    """
    folder = Path(folder)
    progress = json.loads((folder / "calibration.json").read_text(encoding="utf-8"))
    if progress.get("schema") != SCHEMA:
        raise ValueError(f"{folder.name}: altı yön kalibrasyon kaydı değil")
    if sensor not in progress["sensors"]:
        raise ValueError(f"{folder.name}: {sensor} bu oturumda kaydedilmemiş")
    entry, poses, means = progress["sensors"][sensor], {}, []
    for name, pose in progress["poses"].items():
        if not pose.get("accepted"):
            continue
        meta, sensors, events = raw_recording.load(folder / pose["accepted"])
        data = sensors.get(sensor)
        if sensor != "mpu" and evaluate(data)[1]["samples"] == 0:
            continue                                    # the second sensor may be absent from a pose
        face = accel_profile.sensor_face(name, entry["axes"]) if name in FACES else None
        reasons, quality = evaluate(data, face, means)
        if not reasons and entry.get("identity"):
            reasons = accel_profile.mismatches({"sensor": entry["identity"]}, data.description, data.id)
        if bool(meta["synthetic"]) != bool(progress["synthetic"]):
            reasons = reasons + ["sentetik ve gerçek kayıt karışmış"]
        if reasons:
            if sensor != "mpu":
                continue
            raise ValueError(f"{name}: " + "; ".join(reasons))
        if face is None:
            means.append(quality["mean_g"])
        temperatures = [e["temp_c"] for e in events if e["sensor"] == sensor and e.get("temp_c") is not None]
        quality["temp_c"] = round(sum(temperatures) / len(temperatures), 1) if temperatures else None
        path = folder / pose["accepted"] / f"{sensor}.csv"
        poses[face or name] = {"samples": data.acc_g, "quality": quality, "face": face, "source": {
            "pose": name, "file": f"{folder.name}/{pose['accepted']}/{sensor}.csv", "sha256": file_sha256(path),
            "recorded_local": meta["started_local"]}}
    return progress, entry["identity"], poses


def verify(profile, poses):
    """How far | |a| - 1 g | is from zero on the tilted poses, before and after the calibration."""
    correct, rows = accel_profile.corrector(profile), {}
    for name, pose in poses.items():
        if pose["face"] is None:
            mean = pose["quality"]["mean_g"]
            rows[name] = {"raw_error_g": round(math.sqrt(sum(v * v for v in mean)) - 1, 6),
                          "calibrated_error_g": round(math.sqrt(sum(v * v for v in correct(mean))) - 1, 6),
                          **pose["source"]}
    def worst(key):
        return max((abs(r[key]) for r in rows.values()), default=None)
    after = worst("calibrated_error_g")
    status = ("yapılmadı" if len(rows) < MIN_CHECK_POSES else "geçti" if after <= NORM_LIMIT_G else "kaldı")
    return {"status": status, "limit_g": NORM_LIMIT_G, "limit_source": "assumed, no requirement behind it",
            "needed_poses": MIN_CHECK_POSES, "max_raw_error_g": worst("raw_error_g"), "max_calibrated_error_g": after,
            "poses": rows}


NOTES = [
    "Not active by itself: name this file where it is to be used.",
    "Offset and scale per axis only. The angle between accelerometer and gyro axes is NOT solved by still poses.",
    "1 g is the local gravity at the place of the calibration. Valid near the temperature of the recording.",
    "The six faces cannot check themselves (six readings, six unknowns); see validation for poses outside the fit.",
]


def build_profile(folder, sensor="mpu"):
    """Profile from the six faces of a calibration folder, checked on its tilted poses."""
    progress, identity, poses = load_poses(folder, sensor)
    missing = [f for f in FACES if f not in poses]
    if missing:
        raise ValueError(f"{sensor}: şu yönler eksik: {', '.join(missing)}")
    faces = {f: poses[f]["samples"] for f in FACES}
    result = fit(faces, max_residual=2 * math.sin(math.radians(MAX_TILT_DEG / 2)))["imu"]
    correct = accel_profile.corrector(result)
    created = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    profile = {
        "schema": accel_profile.SCHEMA, "name": f"{identity['id']}_{time.strftime('%Y%m%d')}",
        "synthetic": bool(progress["synthetic"]), "created_local": created, "sensor": identity,
        "axes": "sensor axes as printed on the board; calibrated = (raw_g - accel_bias_g) / accel_scale",
        "range_g": identity["range_g"], "accel_bias_g": [round(v, 7) for v in result["accel_bias_g"]],
        "accel_scale": [round(v, 7) for v in result["accel_scale"]],
        "sources": [poses[f]["source"] for f in FACES],
        "quality": {f: dict(poses[f]["quality"], tilt_deg=round(up_face(correct(poses[f]["quality"]["mean_g"]))[1], 2))
                    for f in FACES},
        "notes": NOTES}
    temperatures = [q["temp_c"] for q in profile["quality"].values() if q["temp_c"] is not None]
    profile["temperature_c"] = [min(temperatures), max(temperatures)] if temperatures else None
    profile["validation"] = verify(profile, poses)
    return profile


def save_profile(profile, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8", newline="\n") as f:        # never replaces another profile
        f.write(json.dumps(profile, indent=2, ensure_ascii=False) + "\n")


def describe(profile):
    """The profile in a few Turkish lines."""
    lines = ["SENTETİK (benzetim, gerçek sensör değil)"] if profile["synthetic"] else []
    lines.append(f"{profile['name']}: {profile['sensor']['model']} {profile['sensor']['id']}, ±{profile['range_g']} g")
    for i, axis in enumerate("xyz"):
        lines.append(f"  {axis}: ofset {profile['accel_bias_g'][i] * 1e3:+7.2f} mg, ölçek {profile['accel_scale'][i]:.5f}")
    return "\n".join(lines + describe_check(profile["validation"]))


def describe_check(check):
    lines = []
    for name, row in check["poses"].items():
        lines.append(f"  {name}: |a|-1 g ham {row['raw_error_g'] * 1e3:+.1f} mg, kalibreli {row['calibrated_error_g'] * 1e3:+.1f} mg")
    if check["status"] == "yapılmadı":
        return lines + [f"  Bağımsız doğrulama YAPILMADI: en az {check['needed_poses']} eğik poz gerekli, {len(check['poses'])} var."]
    return lines + [f"  Bağımsız doğrulama {check['status'].replace('i', 'İ').upper()}: en büyük hata {check['max_calibrated_error_g'] * 1e3:.1f} mg "
                    f"(varsayılan sınır {check['limit_g'] * 1e3:.0f} mg), kalibrasyonsuz {check['max_raw_error_g'] * 1e3:.1f} mg"]


def verify_file(path, folder, sensor="mpu"):
    """Check a profile on the tilted poses of any calibration folder of the same sensor."""
    profile = accel_profile.load(path)
    progress, identity, poses = load_poses(folder, sensor)
    if bool(progress["synthetic"]) != bool(profile["synthetic"]):
        raise ValueError("sentetik profil ile gerçek kayıt (ya da tersi) karşılaştırılamaz")
    accel_profile.check(profile, dict(identity, readback=identity["registers"]), identity["id"])
    check = verify(profile, poses)
    used = {s["sha256"] for s in profile["sources"]}
    if any(r["sha256"] in used for r in check["poses"].values()):
        raise ValueError("doğrulama pozu kalibrasyonda kullanılmış; bağımsız değil")
    return check


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("faces", type=Path, nargs="?")
    parser.add_argument("--session", type=Path)
    parser.add_argument("--poses", type=Path, help="folder of calibrate_record.py")
    parser.add_argument("--sensor", choices=("mpu", "lis"), default="mpu")
    parser.add_argument("--profile", type=Path, help="with --poses: write the profile to this new file")
    parser.add_argument("--verify", type=Path, help="with --poses: check this profile on the tilted poses")
    args = parser.parse_args(argv)
    if sum(map(bool, (args.faces, args.session, args.poses))) != 1:
        parser.error("give one of faces.json, --session and --poses")
    if (args.profile or args.verify) and not args.poses or args.profile and args.verify:
        parser.error("--poses goes with either --profile or --verify")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if args.verify:
            check = verify_file(args.verify, args.poses, args.sensor)
            print("\n".join(describe_check(check)))
            if check["status"] != "geçti":
                sys.exit(1)
        elif args.poses:
            profile = build_profile(args.poses, args.sensor)
            if args.profile:
                save_profile(profile, args.profile)
            print(describe(profile))
            print(f"Yazıldı: {args.profile}. Hiçbir yerde kendiliğinden kullanılmaz." if args.profile else
                  "Dosya yazılmadı (--profile DOSYA.json ile yazılır).")
        else:
            faces = from_session(args.session) if args.session else json.loads(args.faces.read_text(encoding="utf-8"))
            print(json.dumps(fit(faces), indent=2))
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        sys.exit(f"calibration not possible: {error}")


if __name__ == "__main__":
    main()
