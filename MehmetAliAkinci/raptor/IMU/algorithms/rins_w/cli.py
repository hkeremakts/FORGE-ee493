"""RINS-W stage S4 command line (run from raptor/IMU). Needs torch (CPU) and numpy-free calibration.

    python -m algorithms.rins_w show-config
    python -m algorithms.rins_w check-weights WEIGHTS [--model-card CARD]   # compatibility of a model file
    python -m algorithms.rins_w replay RECORDING [--out DIR] [--limit N]     # offline, causal, one sample at a time
    python -m algorithms.rins_w live --simulate [--duration-s S] [--fast]    # paced synthetic stream, no hardware

Hardware live operation (I2C, Pi) is NOT implemented in S4.1 (needs authorization; see HANDOFF.md).
"""
import argparse
import csv
import json
from pathlib import Path
import sys
import time

from algorithms.rins_w.config import DEFAULT_CONFIG, load_config


def _profile(name):
    from calibration import load_profile
    return load_profile(name) if name else load_profile()


def _mounting(name):
    from algorithms.baseline_ins.navigator import load_mounting
    return load_mounting(name)


def cmd_show_config(args):
    print(json.dumps(load_config(args.config).as_dict(), indent=2))
    return 0


def cmd_check_weights(args):
    from algorithms.rins_w.detector import (IncompatibleModelError, KNOWN_UPSTREAM_WEIGHTS, load_trained_detector,
                                            sha256_file)
    digest = sha256_file(args.weights)
    if digest in KNOWN_UPSTREAM_WEIGHTS:
        info = KNOWN_UPSTREAM_WEIGHTS[digest]
        print(f"known upstream weights: {info['name']}\n  inputs: {info['channels']}\n  trained on: {info['trained_on']}"
              f"\n  RAPTOR: INCOMPATIBLE ({info['reason']})")
        return 2
    if not args.model_card:
        print(f"sha256 {digest}: unknown weights and no model card: refused (a trained model needs a model card)")
        return 2
    try:
        det = load_trained_detector(args.weights, args.model_card)
    except IncompatibleModelError as error:
        print(f"INCOMPATIBLE: {error}")
        return 2
    print(f"compatible trained IMUNet, receptive field {det.rf} samples")
    return 0


def replay(folder, profile, mounting, config, out_dir=None, limit=None):
    """Run the pipeline over a raw recording; write navigation.csv and metadata.json when out_dir is given."""
    from calibration import replay as cal_replay
    from algorithms.rins_w.navigator import RinsWPipeline
    md = cal_replay.load_metadata(folder)
    cal = cal_replay.make_calibrator(profile, md, mounting)
    pipe = RinsWPipeline(profile, mounting, config, calibrator=cal)
    rows = []
    for raw in cal_replay.iter_raw_samples(folder, md, limit=limit):
        out = pipe.process(raw)
        if out is not None:
            rows.append(out.as_row())
    pipe.finish()
    if out_dir:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        with open(out / "navigation.csv", "w", newline="", encoding="utf-8") as handle:
            w = csv.writer(handle)
            w.writerow(pipe.output_header)
            w.writerows(rows)
        meta = pipe.metadata()
        meta["recording"] = Path(folder).name
        (out / "metadata.json").write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
    return rows, pipe


def cmd_replay(args):
    from calibration import replay as cal_replay
    folder = cal_replay.find_recording(args.recording)
    rows, pipe = replay(folder, _profile(args.profile), _mounting(args.mounting), load_config(args.config),
                        args.out, args.limit)
    c = pipe.counts
    print(f"outputs {len(rows)}; steps {c['steps']}, zupt {c['zupt_steps']}, unusable {c['unusable']}, "
          f"bridged {c['bridged_steps']}; detector {pipe.detector.source}")
    if rows:
        print("final position (m):", rows[-1][4:7])
    return 0


def simulated_live(pipe, raw_samples, period_ns, duration_s=None, realtime=True, clock=time.monotonic_ns,
                   sleep=time.sleep):
    """Feed samples one at a time at the sensor rate (sample k is released at t0 + k * period) and measure the
    per-sample processing time. Returns (outputs, latency_ns list, overruns: samples processed after their deadline)."""
    outs, lat, overruns = [], [], 0
    t0 = clock()
    limit = None if duration_s is None else int(duration_s * 1e9 / period_ns)
    for k, raw in enumerate(raw_samples):
        if limit is not None and k >= limit:
            break
        if realtime:
            wait = t0 + k * period_ns - clock()
            if wait > 0:
                sleep(wait / 1e9)
        a = time.perf_counter_ns()
        out = pipe.process(raw)
        lat.append(time.perf_counter_ns() - a)
        if realtime and clock() > t0 + (k + 1) * period_ns:
            overruns += 1
        if out is not None:
            outs.append(out)
    pipe.finish()
    return outs, lat, overruns


def cmd_live(args):
    if not args.simulate:
        print("hardware live operation is not implemented in S4.1 (no Pi access authorized); use --simulate")
        return 3
    from analysis import synthetic_motion as sm
    from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
    from analysis.nhc_evaluation import scenarios
    from algorithms.rins_w.navigator import RinsWPipeline
    profile = _profile(args.profile)
    sc = scenarios.c1_square()
    pipe = RinsWPipeline(profile, _mounting(args.mounting), load_config(args.config), period_ns=sc.run.period_ns)
    raws = sm.raw_stream(sc.run, profile, GYRO_OFFSET)
    outs, lat, over = simulated_live(pipe, raws, sc.run.period_ns, args.duration_s, realtime=not args.fast)
    lat_us = sorted(x / 1e3 for x in lat)
    p99 = lat_us[int(0.99 * (len(lat_us) - 1))] if lat_us else float("nan")
    print(f"simulated live ({sc.name}, synthetic): samples {len(lat)}, outputs {len(outs)}, detector "
          f"{pipe.detector.source}; processing mean {sum(lat_us) / max(1, len(lat_us)):.0f} us, p99 {p99:.0f} us, "
          f"max {lat_us[-1] if lat_us else float('nan'):.0f} us; deadline overruns {over}")
    if outs:
        print("final position (m):", [round(x, 3) for x in outs[-1].p], " status", outs[-1].status)
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="python -m algorithms.rins_w", description=__doc__.split("\n")[0])
    p.add_argument("--config", default=str(DEFAULT_CONFIG), help="S4 configuration (YAML)")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("show-config")
    sp = sub.add_parser("check-weights")
    sp.add_argument("weights")
    sp.add_argument("--model-card", default=None)
    for name in ("replay", "live"):
        sp = sub.add_parser(name)
        sp.add_argument("--profile", default=None, help="calibration profile id or letter (default: B)")
        sp.add_argument("--mounting", default=None, help="mounting id or file (default: assumed identity)")
        if name == "replay":
            sp.add_argument("recording")
            sp.add_argument("--out", default=None)
            sp.add_argument("--limit", type=int, default=None)
        else:
            sp.add_argument("--simulate", action="store_true")
            sp.add_argument("--duration-s", type=float, default=None)
            sp.add_argument("--fast", action="store_true", help="no real-time pacing")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return {"show-config": cmd_show_config, "check-weights": cmd_check_weights, "replay": cmd_replay,
            "live": cmd_live}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
