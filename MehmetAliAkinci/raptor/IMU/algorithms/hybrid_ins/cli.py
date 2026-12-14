"""Command line of the hybrid IMU-only INS, stage S6 (identical on Windows and on the Pi).

    python -m algorithms.hybrid_ins show-config [--config FILE]           configuration, conventions, availability
    python -m algorithms.hybrid_ins validate [FILE]                        validate an S6 configuration
    python -m algorithms.hybrid_ins replay RECORDING [--profile B] [--out DIR] [--no-csv]
    python -m algorithms.hybrid_ins benchmark [--samples N] [--json FILE]  THIS machine only (synthetic stream)
    python -m algorithms.hybrid_ins evaluate {development|validation|previous_held_out|all} [--workers N]
    python -m algorithms.hybrid_ins live [--duration-s S] [--simulate] [--udp HOST:PORT]

Configurations: configs/ins/hybrid_ins.yaml (S6 deterministic, default) and configs/ins/hybrid_ins_s3_nhc.yaml
(S3 NHC-only behaviour behind the same fusion interface). RECORDING is a folder, an experiment id or a unique tag.
Exit codes: 0 ok, 1 error, 2 startup window rejected, 3 refused. Only `live` without --simulate talks to the sensor.
"""
import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from algorithms.baseline_ins.config import IMU_ROOT, InsConfigError  # noqa: E402
from algorithms.baseline_ins.navigator import CONVENTIONS, load_mounting, numpy_available  # noqa: E402
from algorithms.hybrid_ins import __version__  # noqa: E402
from algorithms.hybrid_ins.config import DEFAULT_CONFIG, load_config  # noqa: E402
from calibration import profiles  # noqa: E402
from calibration.errors import CalibrationError  # noqa: E402

DEG = 180 / math.pi


def _profile(args):
    return profiles.load_profile(args.profile, allow_experimental=args.allow_experimental)


def _path(name):
    """A configuration path as given, or relative to raptor/IMU when it does not exist from the working directory."""
    p = Path(name)
    return p if p.is_absolute() or p.exists() else IMU_ROOT / p


def _config(args):
    return load_config(_path(args.config))


def _refuse_without_numpy():
    if not numpy_available():
        print("S6 needs numpy (error covariance); install numpy or use algorithms.baseline_ins")
        return True
    return False


def cmd_show_config(args):
    from analysis.hybrid_evaluation.study import availability
    cfg = _config(args)
    print(json.dumps({"version": __version__, "config": cfg.metadata(), "conventions": CONVENTIONS,
                      "numpy_available": numpy_available(), "optional_components": availability()},
                     indent=1, default=str))
    return 0


def cmd_validate(args):
    cfg = load_config(_path(args.file or args.config))
    print(f"ok: {cfg.source} ({cfg.config_id} {cfg.config_version}, status {cfg.status}, S3 mode {cfg.mode}, "
          f"sha256 {cfg.sha256[:10]}...); core {cfg.core_source}; guard {cfg.guard.mode}; "
          f"adaptive {cfg.adaptive.enabled}; learned stationarity {cfg.learned_stationarity.enabled}")
    return 0


def cmd_replay(args):
    from algorithms.baseline_ins import replay as ins_replay
    from algorithms.hybrid_ins import HybridNavigationPipeline
    from calibration import replay as cal_replay
    if _refuse_without_numpy():
        return 3
    cfg = _config(args)
    folder = cal_replay.find_recording(args.recording)
    prof = _profile(args)
    mounting = load_mounting(args.mounting)
    print(f"{folder.name}: profile {prof.profile_id}, S6 {cfg.config_id} {cfg.config_version}")
    last = {}

    def sink(out):
        last["out"] = out
    out_dir = Path(args.out) if args.out else (ins_replay.default_out_dir(folder.name, prof.profile_id, "hybrid_ins")
                                               / cfg.config_id)
    meta = ins_replay.replay(
        folder, prof, mounting, None, out_dir=out_dir, write_csv=not args.no_csv, csv_every=args.csv_every,
        sink=sink, limit=args.limit, progress=print, algorithm="hybrid_ins",
        pipeline_factory=lambda md: HybridNavigationPipeline.for_recording(md, prof, mounting, cfg))
    nav = meta["navigation"]
    init = nav["initialization"] or {}
    if not init.get("succeeded"):
        print(f"startup window rejected: {', '.join(init.get('reasons') or [])}; nothing navigated")
        return 2
    o = last.get("out")
    if o is not None:
        r, p, y = (a * DEG for a in o.euler)
        print(f"final t {o.elapsed_s:.2f} s  p ({o.p[0]:.4f}, {o.p[1]:.4f}, {o.p[2]:.4f}) m  v ({o.v[0]:.4f}, "
              f"{o.v[1]:.4f}, {o.v[2]:.4f}) m/s  roll {r:.3f} pitch {p:.3f} yaw {y:.3f} deg")
    print(f"aiding: {nav.get('counts_aiding')}")
    print(f"written: {out_dir}")
    return 0


def cmd_benchmark(args):
    from analysis.hybrid_evaluation.study import BASELINES, benchmark
    rows = benchmark(BASELINES + ("S6_deterministic",), samples=args.samples)
    for r in rows:
        print(f"  {r['method']:20s} mean {r['mean_us']:8.1f} us  p99 {r['p99_us']:8.1f} us  max {r['max_us']:8.1f} us")
    print("PC serial latency per navigation output on a synthetic stream; not a Raspberry Pi measurement.")
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
        print(f"written: {args.json}")
    return 0


def cmd_evaluate(args):
    from analysis.hybrid_evaluation.study import main as study_main
    argv = [args.stage, "--workers", str(args.workers)] + (["--out", args.out] if args.out else [])
    study_main(argv)
    return 0


def cmd_live(args):
    from algorithms.baseline_ins.live import LiveRunner
    from algorithms.hybrid_ins import HybridNavigationPipeline
    if _refuse_without_numpy():
        return 3
    runner = LiveRunner(_profile(args), load_mounting(args.mounting), _config(args), covariance="on",
                        duration_s=args.duration_s, tag=args.tag, simulate=args.simulate, udp=args.udp,
                        quiet=args.quiet, pipeline_factory=HybridNavigationPipeline, label="algorithms.hybrid_ins.live")
    return runner.run()


def build_parser():
    p = argparse.ArgumentParser(prog="python -m algorithms.hybrid_ins", description=__doc__.splitlines()[0])
    p.add_argument("--config", default=str(DEFAULT_CONFIG), help="S6 configuration (YAML)")
    sub = p.add_subparsers(dest="command", required=True)

    def profile_args(sp):
        sp.add_argument("--profile", default=None, help="calibration profile id or letter (default: B)")
        sp.add_argument("--allow-experimental", action="store_true", help="allow profile C (experimental)")
        sp.add_argument("--mounting", default=None, help="mounting id or file (default: assumed identity)")

    sp = sub.add_parser("show-config")
    sp.set_defaults(func=cmd_show_config)
    sp = sub.add_parser("validate")
    sp.add_argument("file", nargs="?")
    sp.set_defaults(func=cmd_validate)
    sp = sub.add_parser("replay")
    sp.add_argument("recording")
    profile_args(sp)
    sp.add_argument("--out")
    sp.add_argument("--no-csv", action="store_true")
    sp.add_argument("--csv-every", type=int, default=1)
    sp.add_argument("--limit", type=int)
    sp.set_defaults(func=cmd_replay)
    sp = sub.add_parser("benchmark")
    sp.add_argument("--samples", type=int, default=3000)
    sp.add_argument("--json")
    sp.set_defaults(func=cmd_benchmark)
    sp = sub.add_parser("evaluate")
    sp.add_argument("stage", choices=("development", "validation", "previous_held_out", "all"))
    sp.add_argument("--workers", type=int, default=4)
    sp.add_argument("--out")
    sp.set_defaults(func=cmd_evaluate)
    sp = sub.add_parser("live")
    profile_args(sp)
    sp.add_argument("--duration-s", type=float)
    sp.add_argument("--tag", default="INSHYB")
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


if __name__ == "__main__":
    sys.exit(main())
