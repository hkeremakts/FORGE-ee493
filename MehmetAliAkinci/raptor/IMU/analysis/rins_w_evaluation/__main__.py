"""python -m analysis.rins_w_evaluation {train,evaluate} (run from raptor/IMU; needs torch and numpy). SYNTHETIC ONLY.

  train     build the labelled synthetic trajectories (cached outside Git), run the bounded pilot training with early
            stopping, write the weights (outside Git) and results/rins_w/model_card.json
  evaluate  detector comparison (learned / heuristic / oracle), S1-S4 navigation comparison on identical synthetic
            inputs, consistency, CPU latency, model loading, replay and simulated live; writes results/rins_w/
"""
import argparse
import json
from pathlib import Path
import pickle
import sys

IMU_ROOT = Path(__file__).resolve().parents[2]
OUT = IMU_ROOT / "results" / "rins_w"
DEFAULT_CACHE = Path("/tmp/raptor_rins_w_s42")


def load_sets(cache, processes=4, progress=print):
    from analysis.rins_w_evaluation import trajectories as T
    path = Path(cache) / "trajectories.pkl"
    if path.exists():
        sets = pickle.loads(path.read_bytes())
        if sets.get("format") == T.FORMAT and sets.get("seed_base") == T.SEED_BASE:
            return sets["sets"]
    progress("building synthetic trajectories ...")
    sets = T.build_set(processes=processes)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pickle.dumps({"format": T.FORMAT, "seed_base": T.SEED_BASE, "sets": sets}))
    return sets


def cmd_train(args):
    from analysis.rins_w_evaluation import detector_eval, train, trajectories as T
    sets = load_sets(args.cache)
    data = T.summary(sets)
    print(json.dumps(data))
    net, record = train.train(sets, args.cache, train.TrainSettings(max_epochs=args.max_epochs))
    metrics = detector_eval.partition_metrics(net, sets)
    OUT.mkdir(parents=True, exist_ok=True)
    train.write_model_card(Path(args.cache) / "model_card.json", record, data, metrics)
    train.write_model_card(OUT / "model_card.json", record, data, metrics)
    (OUT / "training_history.json").write_text(json.dumps(record["history"], indent=1), encoding="utf-8")
    print(json.dumps(metrics, indent=1))
    return 0


def cmd_evaluate(args):
    from analysis.rins_w_evaluation import study
    return study.run(args.cache, OUT, only=args.only)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m analysis.rins_w_evaluation", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train")
    t.add_argument("--cache", default=str(DEFAULT_CACHE), help="data and weights folder (outside Git)")
    t.add_argument("--max-epochs", type=int, default=40)
    t.set_defaults(func=cmd_train)
    e = sub.add_parser("evaluate")
    e.add_argument("--cache", default=str(DEFAULT_CACHE), help="folder with the weights and model card")
    e.add_argument("--only", nargs="*", default=None, help="scenario keys (default: all)")
    e.set_defaults(func=cmd_evaluate)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
