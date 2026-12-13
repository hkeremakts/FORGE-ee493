"""Command line of the calibration module (standard library + PyYAML; identical on Windows and on the Pi).

    python -m calibration profiles                         list profiles (A raw, B validated default, C experimental)
    python -m calibration validate [FILE ...]              validate every profile, mounting and noise configuration
    python -m calibration show [PROFILE] [--allow-experimental]
    python -m calibration startup-check RECORDING [--profile P] [--offset-s S] [--json]
    python -m calibration replay RECORDING [--profile P] [--mounting M] [--out DIR] [--no-csv]
    python -m calibration compare RECORDING [--profile P]  raw vs calibrated statistics, nothing written
    python -m calibration noise                            noise model summary

RECORDING is a folder, an experiment id or a unique tag (IMUSTATICV1). PROFILE is an id or a letter (A, B, C).
Experimental profiles need --allow-experimental. Exit codes: 0 ok, 1 error, 2 startup calibration failed.
None of these commands talks to the sensor: they read recordings made by the raw recorder.
"""
import argparse
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from calibration import frames, noise, profiles, replay  # noqa: E402
from calibration.errors import CalibrationError  # noqa: E402

MOUNTING_DIR = ROOT / "configs" / "mounting"
DEG = 180 / math.pi


def load_mounting(name):
    if not name:
        return None
    path = Path(name)
    if not path.suffix:
        path = MOUNTING_DIR / f"{name}.yaml"
    return frames.MountingTransform.load(path)


def _profile(args):
    return profiles.load_profile(args.profile, allow_experimental=args.allow_experimental)


def cmd_profiles(args):
    reg = profiles.registry()
    print(f"{'':2}{'letter':7}{'profile_id':26}{'status':14}{'default':9}description")
    for p in sorted(reg.values(), key=lambda p: p.profile_letter):
        print(f"{'':2}{p.profile_letter:7}{p.profile_id:26}{p.status:14}{'yes' if p.default else 'no':9}{p.description}")
    print("\nExperimental profiles are used only with --allow-experimental.")
    return 0


def cmd_validate(args):
    ok = True
    targets = [Path(t) for t in args.files]
    if not targets:
        try:
            reg = profiles.registry()
            print(f"OK   profile registry: {len(reg)} profiles, default {profiles.default_profile().profile_id}")
        except CalibrationError as error:
            print(f"FAIL profile registry: {error}")
            ok = False
        targets = sorted(MOUNTING_DIR.glob("*.yaml")) + [noise.DEFAULT_NOISE_MODEL]
    for path in targets:
        try:
            text = path.read_text(encoding="utf-8")
            if "raptor-imu-calibration-profile/1" in text:
                profiles.load_profile_file(path)
            elif "raptor-imu-mounting/1" in text:
                frames.MountingTransform.load(path)
            elif "raptor-imu-noise-model-config/1" in text:
                noise.NoiseModel.load(path)
            else:
                raise CalibrationError("unknown configuration format")
            print(f"OK   {path}")
        except (CalibrationError, OSError) as error:
            print(f"FAIL {path}: {error}")
            ok = False
    return 0 if ok else 1


def cmd_show(args):
    p = _profile(args)
    print(json.dumps(p.metadata(), indent=1))
    return 0


def _vec(values, scale=1.0, fmt="{:+.6f}"):
    return " ".join(fmt.format(v * scale) for v in values) if values else "-"


def cmd_startup_check(args):
    p = _profile(args)
    if not p.requires_startup_bias:
        print(f"profile {p.profile_id} estimates no startup bias; choose B or C")
        return 1
    folder = replay.find_recording(args.recording)
    meta = replay.load_metadata(folder)
    cal = replay.make_calibrator(p, meta)
    offset_ns = int(round(args.offset_s * 1e9))
    t0 = None
    for raw in replay.iter_raw_samples(folder, meta):
        t0 = raw.t_sensor_ns if t0 is None else t0
        if raw.t_sensor_ns - t0 < offset_ns:
            continue
        cal.process(raw)
        if cal.startup.status in ("succeeded", "failed"):
            break
    result = cal.finish_startup()
    if args.json:
        print(json.dumps({"recording": folder.name, "profile": p.profile_id, "offset_s": args.offset_s,
                          "startup": result.as_dict()}, indent=1))
    else:
        print(f"recording  {folder.name}  (window starts at {args.offset_s:g} s, length {p.startup.duration_s:g} s)")
        print(f"profile    {p.profile_id}")
        print(f"STATUS     {result.status.upper()}" + (f"  reasons: {', '.join(result.reasons)}" if result.reasons else ""))
        print(f"samples    expected {result.samples_expected}, accepted {result.samples_accepted}, "
              f"non-finite {result.rejected_non_finite}, saturated {result.rejected_saturated}, "
              f"timestamp {result.rejected_timestamp}, missing {result.missing_by_timestamp}")
        print(f"gyro bias  {_vec(result.gyro_bias_rad_s, DEG)} deg/s" if result.succeeded else
              f"gyro mean  {_vec(result.gyro_mean_rad_s, DEG)} deg/s  (NOT a valid bias)")
        print(f"gyro std   {_vec(result.gyro_std_rad_s, DEG, '{:.4f}')} deg/s")
        print(f"|a| mean   {result.accel_norm_mean_m_s2:.5f} m/s^2 (calibrated), accel std "
              f"{_vec(result.accel_std_m_s2, 1, '{:.4f}')} m/s^2" if result.accel_norm_mean_m_s2 else "|a| mean   -")
        if result.roll_pitch_deg:
            print(f"roll/pitch {result.roll_pitch_deg[0]:+.3f} / {result.roll_pitch_deg[1]:+.3f} deg "
                  "(from gravity; yaw is not observable)")
        if result.temperature_c:
            print(f"temp       {result.temperature_c[0]:.2f} degC ({result.temperature_c[1]:.2f}-{result.temperature_c[2]:.2f})")
        print("note       stationarity checks are heuristics; a slow constant rotation inside the bias range "
              "cannot be told apart from standstill")
    return 0 if result.succeeded else 2


def cmd_replay(args, write=True):
    p = _profile(args)
    folder = replay.find_recording(args.recording)
    result = replay.replay(folder, p, mounting=load_mounting(args.mounting), out_dir=args.out,
                           write_csv=write and not args.no_csv, progress=print)
    st = result["statistics"]
    session = result["calibration"]["session"]
    print(f"recording  {folder.name}\nprofile    {p.profile_id} ({p.status})\nstatus     {result['calibration']['status']}")
    print(f"samples    {st['samples']} ({st['ready_samples']} ready); by status {st['samples_by_status']}")
    if session["gyro_bias_deg_s"]:
        print(f"gyro bias  {_vec(session['gyro_bias_deg_s'])} deg/s ({session['gyro_bias_source']})")
    print(f"|a|-g rms  raw {st['accel_norm_rmse_vs_g_m_s2']['raw']:.6f}  calibrated "
          f"{st['accel_norm_rmse_vs_g_m_s2']['calibrated']:.6f} m/s^2 (ready samples)")
    print(f"gyro mean  raw {_vec(st['gyro_mean_deg_s']['raw'])}  calibrated {_vec(st['gyro_mean_deg_s']['calibrated'])} deg/s")
    if result["output"]["folder"]:
        print(f"written    {result['output']['folder']}")
    print("raw files  checksums verified before and after; unchanged")
    return 0


def cmd_noise(args):
    print(json.dumps(noise.NoiseModel.load(args.file or noise.DEFAULT_NOISE_MODEL).summary(), indent=1))
    return 0


def build_parser():
    ap = argparse.ArgumentParser(prog="python -m calibration", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("profiles", help="list calibration profiles")
    v = sub.add_parser("validate", help="validate configurations")
    v.add_argument("files", nargs="*")

    def profile_args(p):
        p.add_argument("--profile", help="id or letter; default: the validated default profile")
        p.add_argument("--allow-experimental", action="store_true", help="permit an experimental profile")

    s = sub.add_parser("show", help="print a profile's metadata")
    s.add_argument("profile", nargs="?")
    s.add_argument("--allow-experimental", action="store_true")
    c = sub.add_parser("startup-check", help="startup bias estimate and stationarity checks on a recording")
    c.add_argument("recording")
    c.add_argument("--offset-s", type=float, default=0.0, help="start of the window in the recording (s)")
    c.add_argument("--json", action="store_true")
    profile_args(c)
    for name in ("replay", "compare"):
        r = sub.add_parser(name, help="calibrate a recording" if name == "replay" else "raw vs calibrated, no output")
        r.add_argument("recording")
        r.add_argument("--mounting", help="mounting id in configs/mounting or a YAML path (default: none, sensor frame)")
        r.add_argument("--out", help="output folder (default datasets/processed/<id>/<profile>)")
        r.add_argument("--no-csv", action="store_true")
        profile_args(r)
    n = sub.add_parser("noise", help="noise model summary")
    n.add_argument("--file")
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    handlers = {"profiles": cmd_profiles, "validate": cmd_validate, "show": cmd_show,
                "startup-check": cmd_startup_check, "replay": cmd_replay,
                "compare": lambda a: cmd_replay(a, write=False), "noise": cmd_noise}
    try:
        return handlers[args.command](args)
    except (CalibrationError, FileNotFoundError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
