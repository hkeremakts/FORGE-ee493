"""First-look statistics of one recording, streamed (no numpy, bounded memory). Writes to results/<id>/.

    python -m analysis.basic_statistics datasets/raw/static/<experiment_id>

Per channel (SI units): mean, standard deviation, min, max over the whole file; the same per block of
`--block-s` seconds (default 60 s) as a CSV for a quick look at drift and warm-up; Pearson correlation
between the six inertial channels; temperature range. Gaps are respected: blocks are cut on t_nominal_ns.

This is NOT the Allan deviation / PSD analysis of RESEARCH.md; it is a sanity overview.
"""
import argparse
import csv
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from acquisition import schema  # noqa: E402

CHANNELS = schema.SI_COLUMNS


def statistics(folder, block_s=60.0, skip_last_line_if_cut=True):
    folder = Path(folder)
    metadata = json.loads((folder / schema.METADATA_NAME).read_text(encoding="utf-8"))
    period_ns = int(metadata["sampling"]["nominal_period_ns"])
    block_ns = int(block_s * 1e9)
    n = 0
    s = [0.0] * 7
    mins = [math.inf] * 7
    maxs = [-math.inf] * 7
    cross = [[0.0] * 6 for _ in range(6)]
    first = None
    blocks = []
    cur = None
    with open(folder / schema.CSV_NAME, encoding="ascii", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        if tuple(header) != schema.CSV_HEADER:
            raise ValueError("unexpected CSV header")
        idx = [header.index(c) for c in CHANNELS]
        t_idx = header.index("t_nominal_ns")
        for row in reader:
            if len(row) != len(schema.CSV_HEADER):
                continue                      # a cut last line after a power loss
            v = [float(row[i]) for i in idx]
            t = int(row[t_idx])
            if first is None:
                first = v[:]
            n += 1
            for i in range(7):
                d = v[i] - first[i]           # shifted sums: numerically safe over millions of samples
                s[i] += d
                if v[i] < mins[i]:
                    mins[i] = v[i]
                if v[i] > maxs[i]:
                    maxs[i] = v[i]
            for i in range(6):
                di = v[i] - first[i]
                row_i = cross[i]
                for j in range(i, 6):
                    row_i[j] += di * (v[j] - first[j])
            b = t // block_ns
            if cur is None or cur["block"] != b:
                if cur:
                    blocks.append(close_block(cur))
                cur = {"block": b, "t_start_s": b * block_s, "n": 0, "s": [0.0] * 7, "ss": [0.0] * 7, "ref": v[:]}
            cur["n"] += 1
            for i in range(7):
                d = v[i] - cur["ref"][i]
                cur["s"][i] += d
                cur["ss"][i] += d * d
    if cur:
        blocks.append(close_block(cur))
    if not n:
        raise ValueError("no samples")
    mean = [first[i] + s[i] / n for i in range(7)]
    cov = [[0.0] * 6 for _ in range(6)]
    for i in range(6):
        for j in range(i, 6):
            c = (cross[i][j] - s[i] * s[j] / n) / max(1, n - 1)
            cov[i][j] = cov[j][i] = c
    var_all = []
    # variance of the temperature too (diagonal only)
    for i in range(6):
        var_all.append(cov[i][i])
    corr = [[cov[i][j] / math.sqrt(cov[i][i] * cov[j][j]) if cov[i][i] > 0 and cov[j][j] > 0 else None
             for j in range(6)] for i in range(6)]
    result = {
        "experiment_id": folder.name,
        "samples": n,
        "block_s": block_s,
        "channels": {c: {"mean": mean[i], "std": math.sqrt(max(0.0, var_all[i])) if i < 6 else None,
                         "min": mins[i], "max": maxs[i]} for i, c in enumerate(CHANNELS)},
        "covariance_inertial": {"order": list(CHANNELS[:6]), "matrix": cov},
        "correlation_inertial": {"order": list(CHANNELS[:6]), "matrix": corr},
        "accel_norm_of_mean_m_s2": math.sqrt(sum(m * m for m in mean[:3])),
        "temperature_span_c": maxs[6] - mins[6],
        "note": "Uncalibrated sensor output. Whole-record std includes drift and temperature effects; use the "
                "Allan deviation (RESEARCH.md) for noise parameters.",
    }
    temp = [b["mean"][6] for b in blocks]
    result["channels"]["temperature_c"]["std"] = None
    if len(temp) > 1:
        result["temperature_block_means_first_last"] = [temp[0], temp[-1]]
    return result, blocks


def close_block(b):
    n = b["n"]
    mean = [b["ref"][i] + b["s"][i] / n for i in range(7)]
    std = [math.sqrt(max(0.0, (b["ss"][i] - b["s"][i] ** 2 / n) / max(1, n - 1))) for i in range(7)]
    return {"t_start_s": b["t_start_s"], "n": n, "mean": mean, "std": std}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder")
    p.add_argument("--block-s", type=float, default=60.0)
    p.add_argument("--out", help="output folder (default results/<experiment_id>)")
    args = p.parse_args(argv)
    folder = Path(args.folder)
    result, blocks = statistics(folder, args.block_s)
    out = Path(args.out) if args.out else ROOT / "results" / folder.name
    out.mkdir(parents=True, exist_ok=True)
    (out / "basic_statistics.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    with open(out / "block_means.csv", "w", encoding="ascii", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_start_s", "n"] + [f"mean_{c}" for c in CHANNELS] + [f"std_{c}" for c in CHANNELS])
        for b in blocks:
            w.writerow([b["t_start_s"], b["n"]] + [f"{x:.9g}" for x in b["mean"]] + [f"{x:.9g}" for x in b["std"]])
    ch = result["channels"]
    print(f"{folder.name}: {result['samples']} samples")
    for c in CHANNELS:
        std = ch[c]["std"]
        print(f"  {c:14s} mean {ch[c]['mean']:+.6f}  std {std:.6f}  min {ch[c]['min']:+.6f}  max {ch[c]['max']:+.6f}"
              if std is not None else f"  {c:14s} mean {ch[c]['mean']:+.4f}  min {ch[c]['min']:+.4f}  "
                                      f"max {ch[c]['max']:+.4f}")
    print(f"  |mean a| {result['accel_norm_of_mean_m_s2']:.5f} m/s^2; outputs in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
