"""Command line of the S2 ZUPT/ZARU error-state INS (identical on Windows and on the Pi).

    python -m algorithms.zupt_zaru_ins show-config [--mode M]            configuration, conventions, dependencies
    python -m algorithms.zupt_zaru_ins validate [FILE]                   validate the S2 config and the partitions
    python -m algorithms.zupt_zaru_ins replay RECORDING [--mode M] [--profile B] [--out DIR] [--no-csv]
                                               [--csv-every N] [--limit N] [--allow-experimental]
    python -m algorithms.zupt_zaru_ins detect RECORDING [--detector-mode gyro|accel|combined] [--csv FILE]
    python -m algorithms.zupt_zaru_ins thresholds [--json FILE]          re-derive thresholds (development data)
    python -m algorithms.zupt_zaru_ins synthetic [--only 05 16 ...] [--json FILE]       (simulation)
    python -m algorithms.zupt_zaru_ins consistency [--runs N] [--json FILE]             Monte Carlo NEES/NIS
    python -m algorithms.zupt_zaru_ins observability [--json FILE]
    python -m algorithms.zupt_zaru_ins benchmark [RECORDING] [--samples N] [--json FILE]   THIS machine only
    python -m algorithms.zupt_zaru_ins evaluate [--include-long] [--skip-benchmark] [--mc-runs N] [--quick]
                                                [--out DIR]                       complete S2 evaluation (PC)
    python -m algorithms.zupt_zaru_ins live [--mode M] [--profile B] [--duration-s S] [--udp H:P] [--simulate]
                                            [--tag T]                             (Pi; NOT hardware-validated)

M = baseline | zupt | zaru | combined (default: the configuration's mode, combined). RECORDING is a folder, an
experiment id or a unique tag. PROFILE is an id or a letter (A, B, C); C needs --allow-experimental. Exit codes:
0 ok, 1 error, 2 startup window rejected, 3 refused. Only `live` talks to the sensor (same I2C lock as the recorder).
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
from algorithms.zupt_zaru_ins import __version__  # noqa: E402
from algorithms.zupt_zaru_ins.config import DEFAULT_CONFIG, MODES, load_config  # noqa: E402
from calibration import profiles  # noqa: E402
from calibration.errors import CalibrationError  # noqa: E402

DEG = 180 / math.pi


def _profile(args):
    return profiles.load_profile(args.profile, allow_experimental=args.allow_experimental)


def _config(args):
    return load_config(args.config, mode=getattr(args, "mode", None))


def _dump(obj, path):
    if path:
        Path(path).write_text(json.dumps(obj, indent=1, default=str) + "\n", encoding="utf-8")
        print(f"written: {path}")


def cmd_show_config(args):
    cfg = _config(args)
    print(json.dumps({"version": __version__, "config": cfg.metadata(), "conventions": CONVENTIONS,
                      "numpy_available": numpy_available(),
                      "note": "ZUPT/ZARU updates need numpy (the error covariance); baseline mode runs without it"},
                     indent=1, default=str))
    return 0


def cmd_validate(args):
    from analysis.aided_evaluation.partitions import Partitions, PartitionError
    try:
        cfg = load_config(args.file or args.config)
        parts = Partitions()
    except (InsConfigError, PartitionError) as error:
        print(f"INVALID: {error}")
        return 1
    print(f"ok: {cfg.config_id} {cfg.config_version} mode {cfg.mode} sha256 {cfg.sha256}")
    print(f"ok: partitions {parts.version}: {len(parts.development)} development, {len(parts.evaluation)} evaluation "
          "tags, no overlap")
    return 0


def cmd_replay(args):
    from algorithms.baseline_ins import replay as ins_replay
    from algorithms.zupt_zaru_ins import AidedNavigationPipeline
    from calibration import replay as cal_replay
    cfg = _config(args)
    if cfg.aided and not numpy_available():
        print(f"mode {cfg.mode} needs numpy (error covariance); install numpy or use --mode baseline")
        return 3
    folder = cal_replay.find_recording(args.recording)
    prof = _profile(args)
    mounting = load_mounting(args.mounting)
    print(f"{folder.name}: profile {prof.profile_id}, mode {cfg.mode}")
    last = {}

    def sink(out):
        last["out"] = out
    out_dir = Path(args.out) if args.out else (ins_replay.default_out_dir(folder.name, prof.profile_id,
                                                                          "zupt_zaru_ins") / cfg.mode)
    meta = ins_replay.replay(
        folder, prof, mounting, None, out_dir=out_dir, write_csv=not args.no_csv, csv_every=args.csv_every,
        sink=sink, limit=args.limit, progress=print, algorithm="zupt_zaru_ins",
        pipeline_factory=lambda md: AidedNavigationPipeline.for_recording(md, prof, mounting, cfg))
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
        if o.sigma:
            print(f"predicted 1-sigma: position ({o.sigma[0]:.3g}, {o.sigma[1]:.3g}, {o.sigma[2]:.3g}) m, yaw "
                  f"{o.sigma[8]:.3g} deg")
    print(f"status {nav['status']}; aiding {nav.get('counts_aiding')}")
    if meta["output"]["folder"]:
        print(f"written: {meta['output']['folder']}")
    return 0


def cmd_detect(args):
    import csv
    from dataclasses import replace
    from algorithms.zupt_zaru_ins.detector import STAT_NAMES, StationaryDetector
    from analysis.aided_evaluation.thresholds import calibrated_samples
    from calibration import replay as cal_replay
    cfg = load_config(args.config)
    det_cfg = replace(cfg.detector, mode=args.detector_mode) if args.detector_mode else cfg.detector
    folder = cal_replay.find_recording(args.recording)
    samples, cal = calibrated_samples(folder, _profile(args), load_mounting(args.mounting))
    if not samples:
        print("startup window rejected: no ready sample")
        return 2
    det = StationaryDetector(det_cfg, cfg.base.gravity_m_s2, 10_000_000)
    rows, n_st, trans = [], 0, []
    for s in samples:
        o = det.update(s)
        n_st += o.stationary
        if o.transition:
            trans.append((o.t_ns, o.transition, o.reason))
        if args.csv:
            rows.append([o.t_ns, o.state, o.transition or "", f"{o.score:.4f}", o.reason or "", o.flags,
                         *[f"{x:.6g}" for x in o.stats]])
    print(f"{folder.name}: detector {det_cfg.mode}; {len(samples)} ready samples, stationary "
          f"{100 * n_st / len(samples):.2f} %, {sum(t[1] == 'enter' for t in trans)} entries, "
          f"{sum(t[1] == 'exit' for t in trans)} exits")
    reasons = {}
    for _, kind, reason in trans:
        if kind == "exit":
            reasons[reason] = reasons.get(reason, 0) + 1
    print(f"exit reasons: {reasons}")
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["t_sensor_ns", "state", "transition", "score", "reason", "flags", *STAT_NAMES])
            w.writerows(rows)
        print(f"written: {args.csv}")
    return 0


def cmd_thresholds(args):
    from analysis.aided_evaluation.thresholds import derive
    cfg = load_config(args.config)
    d = derive(cfg.detector, cfg.base.gravity_m_s2)
    for name, t in d["thresholds"].items():
        used = cfg.detector.exit_accel_change_m_s2 if name == "accel_change" else cfg.detector.entry[name]
        print(f"  {name:16s} derived {t['derived_si']:.6g} SI   config {used:.6g} SI")
    print(f"  instant exit (derived): {d['instant_exit']}")
    _dump(d, args.json)
    return 0


def cmd_synthetic(args):
    from analysis.aided_evaluation import scenarios as S
    from analysis.aided_evaluation.synthetic_eval import evaluate_scenario
    cfg = load_config(args.config)
    out = []
    for sc in S.build_all(set(args.only) if args.only else None):
        res, _, _ = evaluate_scenario(sc, cfg)
        d = res["detector"]["combined"]
        nav = res["navigation"]
        print(f"{sc.number} {sc.name}: detector P {d.get('precision')} R {d.get('recall')} false stationary "
              f"{d['false_stationary_duration_s']:.2f} s | final horizontal error " + ", ".join(
                  f"{m} {nav[m]['final_horizontal_error_m']:.3f} m" for m in ("baseline", "combined", "oracle_combined")
                  if nav.get(m, {}).get("navigated")))
        for f in res["findings"]:
            print(f"   ! {f['kind']}: {f['detail']}")
        out.append(res)
    _dump(out, args.json)
    return 0


def cmd_consistency(args):
    from analysis.aided_evaluation.consistency import monte_carlo
    res, _ = monte_carlo(runs=args.runs, cfg=load_config(args.config, mode="combined"))
    for v, d in res["variants"].items():
        print(v + ": " + ", ".join(f"{b} ANEES/dof {x['anees_over_dof']:.2f}" for b, x in d["blocks"].items()))
    _dump(res, args.json)
    return 0


def cmd_observability(args):
    from analysis.aided_evaluation.observability import study
    res = study()
    for k, v in res["cases"].items():
        print(f"{k}: rank {v['rank']} (expected {v['expected_rank']}), theory spans null space "
              f"{v['theory_spans_null_space']}")
    _dump(res, args.json)
    return 0 if all(v["matches_theory"] for v in res["cases"].values()) else 2


def cmd_benchmark(args):
    from analysis.aided_evaluation import benchmark
    from calibration import replay as cal_replay
    folder = cal_replay.find_recording(args.recording)
    res = benchmark.run(folder, samples=args.samples, progress=print)
    for k, v in res["components"].items():
        if v:
            print(f"  {k:24s} mean {v['mean_us']:8.1f} us  p99 {v['p99_us']:8.1f} us  max {v['max_us']:8.1f} us")
    print(res["note"])
    _dump(res, args.json)
    return 0


def cmd_evaluate(args):
    from analysis.aided_evaluation.study import OUT, Study
    study = Study(out=Path(args.out) if args.out else OUT, include_long=args.include_long,
                  skip_benchmark=args.skip_benchmark, mc_runs=args.mc_runs, quick=args.quick)
    study.run()
    print(f"written to {study.out} (report.md, summary.json, CSV tables, figures/)")
    return 0


def cmd_report(args):
    from analysis.aided_evaluation.study import OUT, refresh_report
    path = refresh_report(Path(args.out) if args.out else OUT)
    print(f"rewritten from summary.json: {path} (manifest checksum updated)")
    return 0


def cmd_live(args):
    from algorithms.baseline_ins.live import LiveRunner
    from algorithms.zupt_zaru_ins import AidedNavigationPipeline
    cfg = _config(args)
    runner = LiveRunner(_profile(args), load_mounting(args.mounting), cfg, covariance="on" if cfg.aided else "auto",
                        duration_s=args.duration_s, tag=args.tag, simulate=args.simulate, udp=args.udp,
                        quiet=args.quiet, pipeline_factory=AidedNavigationPipeline,
                        label="algorithms.zupt_zaru_ins.live")
    return runner.run()


def build_parser():
    p = argparse.ArgumentParser(prog="python -m algorithms.zupt_zaru_ins", description=__doc__.split("\n")[0])
    p.add_argument("--config", default=str(DEFAULT_CONFIG), help="S2 configuration (YAML)")
    sub = p.add_subparsers(dest="command", required=True)

    def profile_args(sp):
        sp.add_argument("--profile", default=None, help="calibration profile id or letter (default: B)")
        sp.add_argument("--allow-experimental", action="store_true", help="allow profile C (experimental)")
        sp.add_argument("--mounting", default=None, help="mounting id or file (default: assumed identity)")

    def mode_arg(sp):
        sp.add_argument("--mode", choices=MODES, default=None, help="update mode (default: the configuration's)")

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
    sp = sub.add_parser("detect")
    sp.add_argument("recording")
    sp.add_argument("--detector-mode", choices=("gyro", "accel", "combined"))
    sp.add_argument("--csv")
    profile_args(sp)
    sp.set_defaults(func=cmd_detect)
    sp = sub.add_parser("thresholds")
    sp.add_argument("--json")
    sp.set_defaults(func=cmd_thresholds)
    sp = sub.add_parser("synthetic")
    sp.add_argument("--only", nargs="*")
    sp.add_argument("--json")
    sp.set_defaults(func=cmd_synthetic)
    sp = sub.add_parser("consistency")
    sp.add_argument("--runs", type=int, default=25)
    sp.add_argument("--json")
    sp.set_defaults(func=cmd_consistency)
    sp = sub.add_parser("observability")
    sp.add_argument("--json")
    sp.set_defaults(func=cmd_observability)
    sp = sub.add_parser("benchmark")
    sp.add_argument("recording", nargs="?", default="IMUSTATICV1")
    sp.add_argument("--samples", type=int, default=60000)
    sp.add_argument("--json")
    sp.set_defaults(func=cmd_benchmark)
    sp = sub.add_parser("evaluate")
    sp.add_argument("--include-long", action="store_true", help="also replay the 5 h ALLAN recording (combined)")
    sp.add_argument("--skip-benchmark", action="store_true")
    sp.add_argument("--mc-runs", type=int, default=25)
    sp.add_argument("--quick", action="store_true", help="5 synthetic scenarios only (development check)")
    sp.add_argument("--out")
    sp.set_defaults(func=cmd_evaluate)
    sp = sub.add_parser("report", help="rewrite report.md from an existing summary.json (no recomputation)")
    sp.add_argument("--out")
    sp.set_defaults(func=cmd_report)
    sp = sub.add_parser("live")
    mode_arg(sp)
    profile_args(sp)
    sp.add_argument("--duration-s", type=float)
    sp.add_argument("--tag", default="INSAIDED")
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
