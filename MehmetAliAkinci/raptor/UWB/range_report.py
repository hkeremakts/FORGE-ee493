"""Convert a static UWB serial capture into a reference-labelled JSON report."""
import argparse
import json
import math
from pathlib import Path
import statistics

from communication.protocol import parse, SequenceTracker


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reference-m", type=float, required=True)
    parser.add_argument("--tag", type=int, default=2)
    parser.add_argument("--anchor", type=int, default=1)
    args = parser.parse_args()
    if not math.isfinite(args.reference_m) or args.reference_m <= 0:
        parser.error("--reference-m must be positive and finite")

    packets = []
    errors = []
    invalid_lines = 0
    unavailable = 0
    tracker = SequenceTracker()
    with args.capture.open("rb") as source:
        for line in source:
            try:
                packet = parse(line)
            except (ValueError, UnicodeError):
                invalid_lines += 1
                continue
            if "ranges" not in packet or packet["tag_id"] != args.tag:
                continue
            if not tracker.update(packet["sequence"], packet["timestamp_ms"]):
                continue
            packets.append(packet)
            for result in packet["ranges"]:
                if result["anchor_id"] != args.anchor:
                    continue
                if result["status"] == "OK":
                    errors.append(round(result["distance_mm"] - args.reference_m * 1000, 6))
                else:
                    unavailable += 1

    metrics = None
    if errors:
        minimum_absolute = min(map(abs, errors))
        maximum_absolute = max(map(abs, errors))
        metrics = {
            "bias_mm": round(statistics.mean(errors), 6),
            "min_error_mm": min(errors),
            "max_error_mm": max(errors),
            "min_absolute_error_mm": minimum_absolute,
            "max_absolute_error_mm": maximum_absolute,
            "mae_mm": round(statistics.mean(map(abs, errors)), 6),
            "rmse_mm": round(math.sqrt(statistics.mean(error ** 2 for error in errors)), 6),
            "sample_std_mm": round(statistics.stdev(errors), 6) if len(errors) > 1 else None,
        }
    report = {
        "source": args.capture.name,
        "reference_m": args.reference_m,
        "tag_id": args.tag,
        "anchor_id": args.anchor,
        "valid_samples": len(errors),
        "unavailable_samples": unavailable,
        "invalid_lines": invalid_lines,
        "missing_sequences": tracker.missing,
        "duplicate_sequences": tracker.duplicates,
        "sequence_resets": tracker.resets,
        "metrics": metrics,
        "packets": packets,
    }
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2)
        output.write("\n")
    print(json.dumps({key: value for key, value in report.items() if key != "packets"}, indent=2))
    return 0 if errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
