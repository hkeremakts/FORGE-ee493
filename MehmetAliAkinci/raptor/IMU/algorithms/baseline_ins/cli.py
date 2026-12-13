"""Command line of the S1 baseline strapdown INS (identical on Windows and on the Pi).

    python -m algorithms.baseline_ins show-config                 configuration, conventions, dependencies
    python -m algorithms.baseline_ins validate [FILE]             validate the INS configuration file
    python -m algorithms.baseline_ins replay RECORDING [--profile B] [--covariance auto|on|off] [--out DIR]
                                                      [--no-csv] [--csv-every N] [--limit N] [--allow-experimental]
    python -m algorithms.baseline_ins synthetic [--only N ...] [--json FILE]      synthetic suite (simulation)
    python -m algorithms.baseline_ins benchmark [RECORDING] [--samples N]         processing time on THIS machine
    python -m algorithms.baseline_ins evaluate [--allow-experimental] [--include-long] [--skip-benchmark]   (PC)
    python -m algorithms.baseline_ins live [--profile B] [--duration-s S] [--covariance auto|on|off] [--udp H:P]
                                           [--simulate] [--tag T]                 (Pi; NOT hardware-validated)

RECORDING is a folder, an experiment id or a unique tag (IMUSTATICV1). PROFILE is an id or a letter (A, B, C);
C needs --allow-experimental. Exit codes: 0 ok, 1 error, 2 startup window rejected / synthetic failure, 3 refused.
Only `live` talks to the sensor; it takes the same I2C lock as the raw recorder.
"""
import argparse
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from algorithms.baseline_ins import __version__  # noqa: E402
from algorithms.baseline_ins.config import DEFAULT_CONFIG, InsConfigError, load_config  # noqa: E402
from algorithms.baseline_ins.navigator import CONVENTIONS, load_mounting, numpy_available  # noqa: E402
from calibration import profiles  # noqa: E402
from calibration.errors import CalibrationError  # noqa: E402

DEG = 180 / math.pi


def _profile(args):
    return profiles.load_profile(args.profile, allow_experimental=args.allow_experimental)


def _covariance(value, config):
    if value == "auto":
        return config.covariance_enabled and numpy_available()
    return value == "on"


def cmd_show_config(args):
    cfg = load_config(args.config)
    print(json.dumps({"version": __version__, "config": cfg.metadata(), "conventions": CONVENTIONS,
                      "numpy_available": numpy_available(),
                      "covariance_default": "on" if cfg.covariance_enabled and numpy_available() else
                      "off (numpy missing)" if cfg.covariance_enabled else "off"}, indent=1, default=str))
    return 0


def cmd_validate(args):
    try:
        cfg = load_config(args.file or DEFAULT_CONFIG)
    except InsConfigError as error:
        print(f"INVALID: {error}")
        return 1
    print(f"ok: {cfg.config_id} {cfg.config_version} sha256 {cfg.sha256}")
    return 0


def cmd_replay(args):
    from algorithms.baseline_ins import replay as ins_replay
    from calibration import replay as cal_replay
    cfg = load_config(args.config)
    folder = cal_replay.find_recording(args.recording)
    prof = _profile(args)
    cov = _covariance(args.covariance, cfg)
    if cov and not numpy_available():
        print("covariance requested but numpy is not installed; use --covariance off")
        return 3
    print(f"{folder.name}: profile {prof.profile_id}, covariance {'on' if cov else 'off'}")
    last = {}

    def sink(out):
        last["out"] = out
    meta = ins_replay.replay(folder, prof, load_mounting(args.mounting), cfg, covariance=cov,
                             out_dir=Path(args.out) if args.out else None, write_csv=not args.no_csv,
                             csv_every=args.csv_every, sink=sink, limit=args.limit, progress=print)
    nav = meta["navigation"]
    init = nav["initialization"] or {}
    if not init.get("succeeded"):
        print(f"startup window rejected: {', '.join(init.get('reasons') or [])}; nothing navigated")
        return 2
    o = last.get("out")
    print(f"status {nav['status']}; {meta['output']['navigation_epochs']} epochs; initial roll "
          f"{init['roll_deg']:.3f} deg pitch {init['pitch_deg']:.3f} deg")
    if o is not None:
        r, p, y = (a * DEG for a in o.euler)
        print(f"final t {o.elapsed_s:.2f} s  p ({o.p[0]:.3f}, {o.p[1]:.3f}, {o.p[2]:.3f}) m  v ({o.v[0]:.3f}, "
              f"{o.v[1]:.3f}, {o.v[2]:.3f}) m/s  roll {r:.3f} pitch {p:.3f} yaw {y:.3f} deg (yaw unwrapped "
              f"{o.yaw_unwrapped * DEG:.3f})")
        if o.sigma:
            print(f"predicted 1-sigma: position ({o.sigma[0]:.3g}, {o.sigma[1]:.3g}, {o.sigma[2]:.3g}) m, attitude "
                  f"({o.sigma[6]:.3g}, {o.sigma[7]:.3g}, {o.sigma[8]:.3g}) deg")
    print(f"counts {nav['counts']}")
    if meta["output"]["folder"]:
        print(f"written: {meta['output']['folder']}")
    return 0


def cmd_synthetic(args):
    from analysis.navigation_evaluation import synthetic_suite
    results = synthetic_suite.run_all(set(args.only) if args.only else None, progress=print)
    for r in results:
        for c in r.checks:
            if not c.ok:
                print(f"  FAIL {r.name}: {c.name} = {c.value!r} (limit {c.limit!r})")
        if r.skipped:
            print(f"  SKIP {r.name}: {r.skipped}")
    if args.json:
        Path(args.json).write_text(json.dumps([r.as_dict() for r in results], indent=1, default=str) + "\n",
                                   encoding="utf-8")
    failed = sum(not r.passed and not r.skipped for r in results)
    print(f"{len(results) - failed} of {len(results)} scenarios without failure "
          f"({sum(bool(r.skipped) for r in results)} skipped)")
    return 0 if failed == 0 else 2


def cmd_benchmark(args):
    from analysis.navigation_evaluation import benchmark
    from calibration import replay as cal_replay
    folder = cal_replay.find_recording(args.recording)
    modes = ("navigation_only",) if args.no_covariance else ("navigation_only", "with_covariance")
    result = benchmark.run(folder, samples=args.samples, modes=modes, progress=print)
    print(json.dumps(result, indent=1, default=str))
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=1, default=str) + "\n", encoding="utf-8")
    return 0


def cmd_evaluate(args):
    from analysis.navigation_evaluation.study import OUT, Study
    study = Study(out=Path(args.out) if args.out else OUT, allow_experimental=args.allow_experimental,
                  include_long=args.include_long, skip_benchmark=args.skip_benchmark)
    summary = study.run()
    syn = summary["synthetic"]
    print(f"synthetic: {syn['passed']} passed, {syn['failed']} failed, {syn['skipped']} skipped")
    print(f"written to {study.out}")
    return 0 if syn["failed"] == 0 else 2


def cmd_live(args):
    from algorithms.baseline_ins.live import LiveRunner
    runner = LiveRunner(_profile(args), load_mounting(args.mounting), load_config(args.config),
                        covariance=args.covariance, duration_s=args.duration_s, tag=args.tag, simulate=args.simulate,
                        udp=args.udp, quiet=args.quiet)
    return runner.run()


def build_parser():
    p = argparse.ArgumentParser(prog="python -m algorithms.baseline_ins", description=__doc__.split("\n")[0])
    p.add_argument("--config", default=str(DEFAULT_CONFIG), help="INS configuration (YAML)")
    sub = p.add_subparsers(dest="command", required=True)

    def profile_args(sp):
        sp.add_argument("--profile", default=None, help="calibration profile id or letter (default: B)")
        sp.add_argument("--allow-experimental", action="store_true", help="allow profile C (experimental)")
        sp.add_argument("--mounting", default=None, help="mounting id or file (default: assumed identity)")

    sub.add_parser("show-config").set_defaults(func=cmd_show_config)
    sp = sub.add_parser("validate")
    sp.add_argument("file", nargs="?")
    sp.set_defaults(func=cmd_validate)
    sp = sub.add_parser("replay")
    sp.add_argument("recording")
    profile_args(sp)
    sp.add_argument("--covariance", choices=("auto", "on", "off"), default="auto")
    sp.add_argument("--out")
    sp.add_argument("--no-csv", action="store_true")
    sp.add_argument("--csv-every", type=int, default=1)
    sp.add_argument("--limit", type=int)
    sp.set_defaults(func=cmd_replay)
    sp = sub.add_parser("synthetic")
    sp.add_argument("--only", type=int, nargs="*")
    sp.add_argument("--json")
    sp.set_defaults(func=cmd_synthetic)
    sp = sub.add_parser("benchmark")
    sp.add_argument("recording", nargs="?", default="IMUSTATICV1")
    sp.add_argument("--samples", type=int, default=60000)
    sp.add_argument("--no-covariance", action="store_true")
    sp.add_argument("--json")
    sp.set_defaults(func=cmd_benchmark)
    sp = sub.add_parser("evaluate")
    sp.add_argument("--allow-experimental", action="store_true")
    sp.add_argument("--include-long", action="store_true", help="also replay the 5 h ALLAN recording")
    sp.add_argument("--skip-benchmark", action="store_true")
    sp.add_argument("--out")
    sp.set_defaults(func=cmd_evaluate)
    sp = sub.add_parser("live")
    profile_args(sp)
    sp.add_argument("--covariance", choices=("auto", "on", "off"), default="auto")
    sp.add_argument("--duration-s", type=float)
    sp.add_argument("--tag", default="INSLIVE")
    sp.add_argument("--udp", help="HOST:PORT for JSON datagrams (10 Hz)")
    sp.add_argument("--simulate", action="store_true", help="register-level simulated sensor (no hardware)")
    sp.add_argument("--quiet", action="store_true")
    sp.set_defaults(func=cmd_live)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (InsConfigError, CalibrationError, FileNotFoundError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
