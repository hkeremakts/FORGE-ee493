"""Command line of the AI-IMU dead-reckoning stage S5 (identical on Windows and on the Pi; training needs torch).

    python -m algorithms.ai_imu show-config [--mode M]                configuration, upstream provenance, dependencies
    python -m algorithms.ai_imu validate [FILE]                       check a configuration file
    python -m algorithms.ai_imu model-info [DIR]                      model card, checksum and compatibility check
    python -m algorithms.ai_imu replay RECORDING [--mode M]           offline replay of a raw recording
    python -m algorithms.ai_imu live --simulate [--mode M]            simulated live run (register-level sensor model)
    python -m algorithms.ai_imu benchmark [RECORDING]                 per-sample latency of both modes
    python -m algorithms.ai_imu build-dataset                         synthetic family, split by trajectory
    python -m algorithms.ai_imu train [--max-epochs N]                bounded pilot training (torch)
    python -m algorithms.ai_imu evaluate                              S1/S2/S3/S5 comparison on the held-out split
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from algorithms.ai_imu.config import DEFAULT_CONFIG, MODES, load_config  # noqa: E402
from algorithms.baseline_ins.config import InsConfigError  # noqa: E402
from algorithms.baseline_ins.navigator import CONVENTIONS, load_mounting, numpy_available  # noqa: E402
from calibration import profiles  # noqa: E402

DEG = 57.29577951308232


def _profile(args):
    return profiles.load_profile(args.profile, allow_experimental=args.allow_experimental)


def _config(args):
    cfg = load_config(args.config, mode=getattr(args, "mode", None))
    if getattr(args, "model", None):
        cfg = cfg.with_overrides(model_path=args.model)
    return cfg


def _needs_numpy():
    if not numpy_available():
        print("stage S5 needs numpy (the upstream IEKF is numpy code); install numpy", file=sys.stderr)
        return True
    return False


def cmd_show_config(args):
    from algorithms.ai_imu import upstream
    cfg = _config(args)
    print(json.dumps({"config": cfg.metadata(), "upstream": upstream.provenance(), "conventions": CONVENTIONS,
                      "numpy": numpy_available()}, indent=1, default=str))
    return 0


def cmd_validate(args):
    cfg = load_config(args.file or args.config)
    print(f"ok: {cfg.source} ({cfg.config_id} {cfg.config_version}, status {cfg.status}, mode {cfg.mode}, "
          f"sha256 {cfg.sha256[:10]}...)")
    return 0


def cmd_model_info(args):
    from algorithms.ai_imu.model import ModelBundle, ModelError
    from algorithms.ai_imu.navigator import check_compatibility
    cfg = _config(args)
    folder = Path(args.dir) if args.dir else cfg.model_dir()
    try:
        bundle = ModelBundle.load(folder)
        check_compatibility(bundle, 100.0, cfg.ins.gravity_m_s2)
    except ModelError as error:
        print(f"not usable: {error}", file=sys.stderr)
        return 2
    c = bundle.card
    tr = c.get("training", {})
    print(f"{bundle.model_id}: weights sha256 {c.get('weights_sha256', '')[:16]}... verified; causal {c.get('causal')}; "
          f"rate {c.get('rate_hz')} Hz; input {c.get('input')}")
    print(f"trained on {tr.get('dataset_id')} ({len(tr.get('train', []))} train / {len(tr.get('validation', []))} "
          f"validation trajectories), best epoch {tr.get('best_epoch')} of {tr.get('epochs_run')}, stop "
          f"{tr.get('stop')}")
    return 0


def cmd_replay(args):
    from algorithms.ai_imu import AiImuNavigationPipeline
    from algorithms.baseline_ins import replay as ins_replay
    from calibration import replay as cal_replay
    if _needs_numpy():
        return 3
    cfg = _config(args)
    folder = cal_replay.find_recording(args.recording)
    prof = _profile(args)
    mounting = load_mounting(args.mounting)
    print(f"{folder.name}: profile {prof.profile_id}, mode {cfg.mode}")
    last = {}

    def sink(out):
        last["out"] = out
    out_dir = Path(args.out) if args.out else (ins_replay.default_out_dir(folder.name, prof.profile_id, "ai_imu")
                                               / cfg.mode)
    meta = ins_replay.replay(
        folder, prof, mounting, None, out_dir=out_dir, write_csv=not args.no_csv, csv_every=args.csv_every,
        sink=sink, limit=args.limit, progress=print, algorithm="ai_imu",
        pipeline_factory=lambda md: AiImuNavigationPipeline.for_recording(md, prof, mounting, cfg))
    init = meta["navigation"]["initialization"] or {}
    if not init.get("succeeded"):
        print(f"startup window rejected: {', '.join(init.get('reasons') or [])}; nothing navigated")
        return 2
    o = last.get("out")
    if o is not None:
        r, p, y = (a * DEG for a in o.euler)
        print(f"final t {o.elapsed_s:.2f} s  p ({o.p[0]:.4f}, {o.p[1]:.4f}, {o.p[2]:.4f}) m  v ({o.v[0]:.4f}, "
              f"{o.v[1]:.4f}, {o.v[2]:.4f}) m/s  roll {r:.3f} pitch {p:.3f} yaw {y:.3f} deg")
    print(f"covariance health: {meta['navigation'].get('covariance', {}).get('health')}")
    print(f"written: {out_dir}")
    return 0


def cmd_live(args):
    from algorithms.ai_imu import AiImuNavigationPipeline
    from algorithms.baseline_ins.live import LiveRunner
    if _needs_numpy():
        return 3
    cfg = _config(args)
    runner = LiveRunner(_profile(args), load_mounting(args.mounting), cfg, covariance="on",
                        duration_s=args.duration_s, tag=args.tag, simulate=args.simulate, udp=args.udp,
                        quiet=args.quiet, pipeline_factory=AiImuNavigationPipeline, label="algorithms.ai_imu.live")
    return runner.run()


def cmd_benchmark(args):
    from analysis.ai_imu_evaluation import benchmark
    from calibration import replay as cal_replay
    res = benchmark.run(cal_replay.find_recording(args.recording), samples=args.samples,
                        model_dir=args.model, progress=print)
    for k, v in res["components"].items():
        if v:
            print(f"  {k:28s} mean {v['mean_us']:8.1f} us  p99 {v['p99_us']:8.1f} us  max {v['max_us']:8.1f} us")
    if args.json:
        Path(args.json).write_text(json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8")
        print(f"written: {args.json}")
    return 0


def cmd_build_dataset(args):
    from analysis.ai_imu_evaluation import dataset as ds
    counts = dict(ds.DEFAULT_SPLIT)
    folder, manifest = ds.build(args.dataset_id, counts, progress=print)
    print(f"written: {folder} ({manifest['counts']})")
    return 0


def cmd_train(args):
    from algorithms.ai_imu import train as tr
    from analysis.ai_imu_evaluation import dataset as ds
    folder = ds.DATA_ROOT / args.dataset_id
    out = Path(args.out) if args.out else ROOT / "models" / "ai_imu" / args.model_id
    tr.train(folder, out, max_epochs=args.max_epochs, patience=args.patience, workers=args.workers,
             lr_scale=args.lr_scale, seed=args.seed, time_limit_s=args.time_limit_s, resume=args.resume,
             progress=lambda s: print(s, flush=True))
    return 0


def cmd_evaluate(args):
    from analysis.ai_imu_evaluation import study
    st = study.Study(Path(args.out) if args.out else study.OUT, args.model, args.quick, args.workers,
                     args.parts.split(",") if args.parts else None, progress=print)
    st.run()
    print(f"written: {st.out} (report.md, summary.json, runs.csv)")
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="python -m algorithms.ai_imu", description=__doc__.split("\n")[0])
    p.add_argument("--config", default=str(DEFAULT_CONFIG), help="S5 configuration (YAML)")
    sub = p.add_subparsers(dest="command", required=True)

    def mode_args(sp):
        sp.add_argument("--mode", choices=MODES, default=None, help="fixed or learned (default: the configuration's)")
        sp.add_argument("--model", default=None, help="model bundle directory (learned mode)")

    def profile_args(sp):
        sp.add_argument("--profile", default=None, help="calibration profile id or letter (default: B)")
        sp.add_argument("--allow-experimental", action="store_true", help="allow profile C (experimental)")
        sp.add_argument("--mounting", default=None, help="mounting id or file (default: assumed identity)")

    sp = sub.add_parser("show-config")
    mode_args(sp)
    sp.set_defaults(func=cmd_show_config)
    sp = sub.add_parser("validate")
    sp.add_argument("file", nargs="?")
    sp.set_defaults(func=cmd_validate)
    sp = sub.add_parser("model-info")
    sp.add_argument("dir", nargs="?")
    sp.set_defaults(func=cmd_model_info, mode=None, model=None)
    sp = sub.add_parser("replay")
    sp.add_argument("recording")
    mode_args(sp)
    profile_args(sp)
    sp.add_argument("--out")
    sp.add_argument("--no-csv", action="store_true")
    sp.add_argument("--csv-every", type=int, default=1)
    sp.add_argument("--limit", type=int)
    sp.set_defaults(func=cmd_replay)
    sp = sub.add_parser("live")
    mode_args(sp)
    profile_args(sp)
    sp.add_argument("--duration-s", type=float)
    sp.add_argument("--tag", default="INSAIIMU")
    sp.add_argument("--udp", help="HOST:PORT for JSON datagrams (10 Hz)")
    sp.add_argument("--simulate", action="store_true", help="register-level simulated sensor (no hardware)")
    sp.add_argument("--quiet", action="store_true")
    sp.set_defaults(func=cmd_live)
    sp = sub.add_parser("benchmark")
    sp.add_argument("recording", nargs="?", default="IMUSTATICV1")
    sp.add_argument("--samples", type=int, default=30000)
    sp.add_argument("--model", default=None)
    sp.add_argument("--json")
    sp.set_defaults(func=cmd_benchmark)
    sp = sub.add_parser("build-dataset")
    sp.add_argument("--dataset-id", default="family_v1")
    sp.set_defaults(func=cmd_build_dataset)
    sp = sub.add_parser("train")
    sp.add_argument("--dataset-id", default="family_v1")
    sp.add_argument("--model-id", default="aiimu_family_v1_pilot2")
    sp.add_argument("--out")
    sp.add_argument("--max-epochs", type=int, default=24)
    sp.add_argument("--patience", type=int, default=5)
    sp.add_argument("--workers", type=int, default=8)
    sp.add_argument("--lr-scale", type=float, default=10.0)
    sp.add_argument("--seed", type=int, default=20261214)
    sp.add_argument("--time-limit-s", type=float, default=7200.0)
    sp.add_argument("--resume", action="store_true", help="continue from checkpoint.pt in the output directory")
    sp.set_defaults(func=cmd_train)
    sp = sub.add_parser("evaluate")
    sp.add_argument("--model", default=None, help="model bundle directory (default: the configuration's)")
    sp.add_argument("--quick", action="store_true", help="reduced run (development check, not the S5 result)")
    sp.add_argument("--workers", type=int, default=8)
    sp.add_argument("--parts", help="comma-separated subset of synthetic,causality,real_data,compatibility,benchmark "
                                    "(others are kept from summary.json)")
    sp.add_argument("--out")
    sp.set_defaults(func=cmd_evaluate)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (InsConfigError, FileNotFoundError, ImportError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
