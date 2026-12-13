"""Command line of the NHC-aided error-state INS, stage S3 (identical on Windows and on the Pi).

    python -m algorithms.nhc_ins show-config [--mode M]                 configuration, conventions, dependencies
    python -m algorithms.nhc_ins validate [FILE]                        validate the S3 configuration
    python -m algorithms.nhc_ins replay RECORDING [--mode M] [--profile B] [--out DIR] [--no-csv]
    python -m algorithms.nhc_ins benchmark [RECORDING] [--samples N] [--json FILE]   THIS machine only
    python -m algorithms.nhc_ins evaluate [--mc-runs N] [--skip-benchmark] [--quick] [--include-long]
    python -m algorithms.nhc_ins report                                 rewrite report.md from summary.json
    python -m algorithms.nhc_ins live [--mode M] [--duration-s S] [--simulate] [--udp HOST:PORT]

M = nhc | nhc_zupt | nhc_zaru | nhc_zupt_zaru (default) or an S2 mode with NHC off (baseline | zupt | zaru |
combined). RECORDING is a folder, an experiment id or a unique tag. PROFILE is an id or a letter (A, B, C); C needs
--allow-experimental. Exit codes: 0 ok, 1 error, 2 startup window rejected, 3 refused. Only `live` talks to the
sensor (same I2C lock as the recorder).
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

from algorithms.baseline_ins.config import InsConfigError  # noqa: E402
from algorithms.baseline_ins.navigator import CONVENTIONS, load_mounting, numpy_available  # noqa: E402
from algorithms.nhc_ins import __version__  # noqa: E402
from algorithms.nhc_ins.config import DEFAULT_CONFIG, MODES, load_config  # noqa: E402
from calibration import profiles  # noqa: E402
from calibration.errors import CalibrationError  # noqa: E402

DEG = 180 / math.pi


def _profile(args):
    return profiles.load_profile(args.profile, allow_experimental=args.allow_experimental)


def _config(args):
    return load_config(args.config, mode=getattr(args, "mode", None))


def _needs_numpy(cfg):
    if (cfg.nhc_enabled or cfg.aided.aided) and not numpy_available():
        print(f"mode {cfg.mode} needs numpy (error covariance); install numpy or use --mode baseline")
        return True
    return False


def cmd_show_config(args):
    cfg = _config(args)
    print(json.dumps({"version": __version__, "config": cfg.metadata(), "conventions": CONVENTIONS,
                      "numpy_available": numpy_available()}, indent=1, default=str))
    return 0


def cmd_validate(args):
    cfg = load_config(args.file or args.config)
    print(f"ok: {cfg.source} ({cfg.config_id} {cfg.config_version}, status {cfg.status}, mode {cfg.mode}, "
          f"sha256 {cfg.sha256[:10]}...); aided {cfg.aided_source}; NHC axes {list(cfg.nhc.axes)}")
    return 0


def cmd_replay(args):
    from algorithms.baseline_ins import replay as ins_replay
    from algorithms.nhc_ins import NhcNavigationPipeline
    from calibration import replay as cal_replay
    cfg = _config(args)
    if _needs_numpy(cfg):
        return 3
    folder = cal_replay.find_recording(args.recording)
    prof = _profile(args)
    mounting = load_mounting(args.mounting)
    print(f"{folder.name}: profile {prof.profile_id}, mode {cfg.mode}")
    last = {}

    def sink(out):
        last["out"] = out
    out_dir = Path(args.out) if args.out else (ins_replay.default_out_dir(folder.name, prof.profile_id, "nhc_ins")
                                               / cfg.mode)
    meta = ins_replay.replay(
        folder, prof, mounting, None, out_dir=out_dir, write_csv=not args.no_csv, csv_every=args.csv_every,
        sink=sink, limit=args.limit, progress=print, algorithm="nhc_ins",
        pipeline_factory=lambda md: NhcNavigationPipeline.for_recording(md, prof, mounting, cfg))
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
    print(f"nhc skips: {(nav.get('nhc') or {}).get('skips')}")
    print(f"written: {out_dir}")
    return 0


def cmd_benchmark(args):
    from analysis.nhc_evaluation import benchmark
    from calibration import replay as cal_replay
    res = benchmark.run(cal_replay.find_recording(args.recording), samples=args.samples, progress=print)
    for k, v in res["components"].items():
        if v:
            print(f"  {k:24s} mean {v['mean_us']:8.1f} us  p99 {v['p99_us']:8.1f} us  max {v['max_us']:8.1f} us")
    print(res["note"])
    if args.json:
        Path(args.json).write_text(json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8")
        print(f"written: {args.json}")
    return 0


def cmd_evaluate(args):
    from analysis.nhc_evaluation.study import OUT, Study
    study = Study(out=Path(args.out) if args.out else OUT, skip_benchmark=args.skip_benchmark,
                  mc_runs=args.mc_runs, quick=args.quick, include_long=args.include_long,
                  parts=args.parts.split(",") if args.parts else None)
    study.run()
    print(f"written to {study.out} (report.md, summary.json, CSV tables, figures/)")
    return 0


def cmd_report(args):
    from analysis.nhc_evaluation.study import OUT, refresh_report
    print(f"rewritten from summary.json: {refresh_report(Path(args.out) if args.out else OUT)}")
    return 0


def cmd_live(args):
    from algorithms.baseline_ins.live import LiveRunner
    from algorithms.nhc_ins import NhcNavigationPipeline
    cfg = _config(args)
    if _needs_numpy(cfg):
        return 3
    runner = LiveRunner(_profile(args), load_mounting(args.mounting), cfg,
                        covariance="on" if (cfg.nhc_enabled or cfg.aided.aided) else "auto",
                        duration_s=args.duration_s, tag=args.tag, simulate=args.simulate, udp=args.udp,
                        quiet=args.quiet, pipeline_factory=NhcNavigationPipeline, label="algorithms.nhc_ins.live")
    return runner.run()


def build_parser():
    p = argparse.ArgumentParser(prog="python -m algorithms.nhc_ins", description=__doc__.split("\n")[0])
    p.add_argument("--config", default=str(DEFAULT_CONFIG), help="S3 configuration (YAML)")
    sub = p.add_subparsers(dest="command", required=True)

    def profile_args(sp):
        sp.add_argument("--profile", default=None, help="calibration profile id or letter (default: B)")
        sp.add_argument("--allow-experimental", action="store_true", help="allow profile C (experimental)")
        sp.add_argument("--mounting", default=None, help="mounting id or file (default: assumed identity)")

    def mode_arg(sp):
        sp.add_argument("--mode", choices=tuple(MODES), default=None, help="mode (default: the configuration's)")

    sp = sub.add_parser("show-config")
    mode_arg(sp)
    sp.set_defaults(func=cmd_show_config)
    sp = sub.add_parser("validate")
    sp.add_argument("file", nargs="?")
    sp.set_defaults(func=cmd_validate)
    sp = sub.add_parser("replay")
    sp.add_argument("recording")
    mode_arg(sp)
    profile_args(sp)
    sp.add_argument("--out")
    sp.add_argument("--no-csv", action="store_true")
    sp.add_argument("--csv-every", type=int, default=1)
    sp.add_argument("--limit", type=int)
    sp.set_defaults(func=cmd_replay)
    sp = sub.add_parser("benchmark")
    sp.add_argument("recording", nargs="?", default="IMUSTATICV1")
    sp.add_argument("--samples", type=int, default=60000)
    sp.add_argument("--json")
    sp.set_defaults(func=cmd_benchmark)
    sp = sub.add_parser("evaluate")
    sp.add_argument("--mc-runs", type=int, default=25)
    sp.add_argument("--skip-benchmark", action="store_true")
    sp.add_argument("--quick", action="store_true", help="reduced run (development check, not the S3 result)")
    sp.add_argument("--include-long", action="store_true", help="also replay the 5 h ALLAN recording (optional)")
    sp.add_argument("--parts", help="comma-separated subset of the study parts (others are kept from summary.json)")
    sp.add_argument("--out")
    sp.set_defaults(func=cmd_evaluate)
    sp = sub.add_parser("report", help="rewrite report.md from an existing summary.json (no recomputation)")
    sp.add_argument("--out")
    sp.set_defaults(func=cmd_report)
    sp = sub.add_parser("live")
    mode_arg(sp)
    profile_args(sp)
    sp.add_argument("--duration-s", type=float)
    sp.add_argument("--tag", default="INSNHC")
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
