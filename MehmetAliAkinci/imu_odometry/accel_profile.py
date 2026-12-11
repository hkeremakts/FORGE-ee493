"""Accelerometer calibration profiles: one file per sensor, used only where the user names it. Standard library only.

    calibrated_g = (raw_g - bias_g) / scale        per axis, in the SENSOR's own axes as printed on the board

A profile is never active by itself. Whoever applies one must call check() first: it refuses a profile of another
sensor, range or filter setting. WHO_AM_I names the model only, so the very part is recognised by its factory offset
registers (MPU6500; see live.FACTORY_OFFSETS) or by the label the user gave to it.

Three offsets and three scales only. Not in a profile: the angle between the accelerometer's and the gyro's axes,
axes that are not square to each other, and changes with temperature or time.
"""
import hashlib
import json
import math
from pathlib import Path

SCHEMA = "raptor-accel-profile/1"
AXES = {"+x": (0, 1), "-x": (0, -1), "+y": (1, 1), "-y": (1, -1), "+z": (2, 1), "-z": (2, -1)}
IDENTITY = ("+x", "+y", "+z")


class ProfileMismatch(RuntimeError):
    pass


# ---- axes
def axis_map(spec):
    """Function taking a sensor vector to another right-handed frame. spec: which signed sensor axis is x, y, z there
    (the same meaning as mount.body_from_sensor of fusion)."""
    spec = parse_axes(spec)
    picks = [AXES[s] for s in spec]
    return lambda v: tuple(sign * v[axis] for axis, sign in picks)


def parse_axes(spec):
    if isinstance(spec, str):
        spec = spec.strip("[]").split(",")
    spec = tuple(str(s).strip().lower() for s in spec)
    if len(spec) != 3 or any(s not in AXES for s in spec) or len({s[1] for s in spec}) != 3:
        raise ValueError(f"eksen dönüşümü üç farklı eksen olmalı, ör. +x,+y,+z; verilen: {','.join(spec)}")
    rows = [[sign if c == axis else 0 for c in range(3)] for axis, sign in (AXES[s] for s in spec)]
    (a, b, c), (d, e, f), (g, h, i) = rows
    if a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g) != 1:
        raise ValueError(f"{','.join(spec)} bir dönme değil, ayna görüntüsü; işaretleri kontrol et")
    return spec


def inverse_axes(spec):
    """The spec of the opposite transformation."""
    out = [None] * 3
    for i, (axis, sign) in enumerate(AXES[s] for s in parse_axes(spec)):
        out[axis] = ("+" if sign > 0 else "-") + "xyz"[i]
    return tuple(out)


def sensor_face(face, spec):
    """The sensor axis that points up when ``face`` (for example "+x") of the other frame points up."""
    axis, sign = AXES[face]
    mapped, mapped_sign = AXES[parse_axes(spec)[axis]]
    return ("+" if sign * mapped_sign > 0 else "-") + "xyz"[mapped]


# ---- files
def identity(description, label=None):
    """What a profile remembers about its sensor, from the description() of a driver."""
    return {"id": label, "model": description.get("model"), "who_am_i": description.get("who_am_i"),
            "range_g": description.get("range_g", 2), "registers": dict(description.get("readback") or {}),
            "factory_offsets": description.get("factory_offsets")}


def load(path):
    path = Path(path)
    data = path.read_bytes()
    try:
        profile = json.loads(data.decode("utf-8"))
    except ValueError as error:
        raise ValueError(f"{path.name}: okunamadı ({error})") from None
    if not isinstance(profile, dict) or profile.get("schema") != SCHEMA:
        raise ValueError(f"{path.name}: ivmeölçer kalibrasyon profili değil")
    for name, limit in (("accel_bias_g", lambda v: abs(v) <= 0.2), ("accel_scale", lambda v: 0.8 < v < 1.2)):
        values = profile.get(name)
        if not (isinstance(values, list) and len(values) == 3
                and all(isinstance(v, (int, float)) and math.isfinite(v) and limit(v) for v in values)):
            raise ValueError(f"{path.name}: {name} geçersiz: {values}")
    profile["file"], profile["sha256"] = path.name, hashlib.sha256(data).hexdigest()
    return profile


def mismatches(profile, description, label=None):
    """Reasons (Turkish) why the profile must not be used with this sensor; empty if it may."""
    own, other, found = profile["sensor"], identity(description, label), []
    for key, name in (("model", "model"), ("who_am_i", "WHO_AM_I"), ("range_g", "ölçüm aralığı")):
        if own.get(key) != other[key]:
            found.append(f"{name}: profil {own.get(key)}, sensör {other[key]}")
    for register in sorted(set(own["registers"]) | set(other["registers"])):
        a, b = own["registers"].get(register), other["registers"].get(register)
        if a != b:
            found.append(f"{register} ayarı: profil {a}, sensör {b}")
    factory = own.get("factory_offsets"), other["factory_offsets"]
    labels = own.get("id"), other["id"]
    if all(factory) and factory[0] != factory[1]:
        found.append(f"aynı modelden başka bir parça (fabrika ofset yazmaçları {factory[0]} / {factory[1]})")
    if all(labels) and labels[0] != labels[1]:
        found.append(f"sensör etiketi: profil {labels[0]}, sensör {labels[1]}")
    if not found and not all(factory) and not all(labels):
        found.append("sensörün aynı parça olduğu doğrulanamadı (fabrika yazmacı ya da etiket yok)")
    return found


def check(profile, description, label=None):
    found = mismatches(profile, description, label)
    if found:
        raise ProfileMismatch(f"kalibrasyon profili ({profile.get('file', profile.get('name'))}) bu sensöre ait değil: "
                              + "; ".join(found))


def corrector(profile):
    bias, scale = profile["accel_bias_g"], profile["accel_scale"]
    return lambda acc: tuple((a - b) / s for a, b, s in zip(acc, bias, scale))


def body_values(profile, body_from_sensor=IDENTITY):
    """(bias in g, scale) in the body frame of fusion, for imu.accel_bias_g and imu.accel_scale."""
    picks = [AXES[s] for s in parse_axes(body_from_sensor)]
    return (tuple(sign * profile["accel_bias_g"][axis] for axis, sign in picks),
            tuple(profile["accel_scale"][axis] for axis, _ in picks))
