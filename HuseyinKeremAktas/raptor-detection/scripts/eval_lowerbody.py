"""Lower-body test: does a model still find a person whose upper body is cut off by the top image edge?

A low robot camera at 1–2 m sees only the legs/hips of a person. This test takes large, fully visible people
from the val split of datasets where every person is labelled by hand, cuts the image so that only the part
below a given fraction of the person's height remains, and counts how often the model finds a person box with
IoU >= 0.5 on the remaining part (conf >= 0.25). The same people and cuts are used for every model, so rounds
can be compared.

Usage:
    python scripts/eval_lowerbody.py runs/yolo26s_baseline/weights/best.pt runs/<other>/weights/best.pt
Robot-view variant (round 4): people of the held-out InOutDoorPeople sequence, seen by a robot camera:
    python scripts/eval_lowerbody.py <weights...> --data-dir data/merged_v4 --sources person_inoutdoor --split test
Appends a table to results/lowerbody_test.md.
"""
import argparse
from datetime import date
from pathlib import Path

import cv2

from common import MERGED_DIR, RESULTS_DIR, load_config

CUTS = {"whole person": 0.0, "torso + legs (top 40 % cut)": 0.4, "hips + legs (top 60 % cut)": 0.6,
        "legs only (top 75 % cut)": 0.75}


def iou(a, b):
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter + 1e-9)


def collect(data_dir: Path, sources, person_id: int, min_height: float, split: str = "val"):
    samples = []
    for lb in sorted((data_dir / "labels" / split).glob("*.txt")):
        if lb.stem.split("__")[0] not in sources:
            continue
        for line in lb.read_text(encoding="utf-8").splitlines():
            p = line.split()
            if len(p) != 5 or int(p[0]) != person_id:
                continue
            x, y, w, h = map(float, p[1:])
            if h >= min_height and y - h / 2 > 0.02 and y + h / 2 < 0.98:
                img = next((data_dir / "images" / split).glob(lb.stem + ".*"))
                samples.append((img, (x - w / 2, y - h / 2, x + w / 2, y + h / 2)))
    return samples


def main():
    p = argparse.ArgumentParser()
    p.add_argument("weights", nargs="+")
    p.add_argument("--data-dir", default=str(MERGED_DIR))
    p.add_argument("--sources", nargs="+", default=["coco_person", "rover_turtlebot_liam"],
                   help="datasets whose people are labelled by hand (no pseudo-labels)")
    p.add_argument("--min-height", type=float, default=0.4, help="only people at least this tall (fraction of image)")
    p.add_argument("--split", default="val", help="val (default) or test")
    p.add_argument("--device", default="0")
    args = p.parse_args()

    from ultralytics import YOLO

    person_id = load_config()["classes"].index("person")
    samples = collect(Path(args.data_dir), set(args.sources), person_id, args.min_height, args.split)
    print(f"{len(samples)} people from {args.sources}")
    cache = {}
    rows = []
    for w in args.weights:
        model = YOLO(w)
        hits = dict.fromkeys(CUTS, 0)
        for img_path, (x0, y0, x1, y1) in samples:
            img = cache.setdefault(img_path, cv2.imread(str(img_path)))
            H, W = img.shape[:2]
            for name, f in CUTS.items():
                cut = int((y0 + f * (y1 - y0)) * H) if f > 0 else 0
                gt = (x0 * W, max(0.0, y0 * H - cut), x1 * W, y1 * H - cut)
                res = model.predict(img[cut:], imgsz=640, conf=0.25, device=args.device, verbose=False)[0]
                found = any(int(c) == person_id and iou(b, gt) >= 0.5
                            for b, c in zip(res.boxes.xyxy.tolist(), res.boxes.cls.tolist()))
                hits[name] += found
        rows.append((w, {k: v / max(1, len(samples)) for k, v in hits.items()}))
        print(w, "  ".join(f"{k}: {v / max(1, len(samples)):.1%}" for k, v in hits.items()))

    lines = [f"\n## {date.today()} – {len(samples)} people from {', '.join(args.sources)} ({args.split} split)\n",
             "| Model | " + " | ".join(CUTS) + " |", "|---|" + "---|" * len(CUTS)]
    lines += [f"| {w} | " + " | ".join(f"{r[k]:.1%}" for k in CUTS) + " |" for w, r in rows]
    out = RESULTS_DIR / "lowerbody_test.md"
    if not out.exists():
        out.write_text("# Lower-body test\n\nShare of people found (conf >= 0.25, IoU >= 0.5) when the top of the "
                       "image is cut away. Made by `scripts/eval_lowerbody.py`.\n", encoding="utf-8")
    with open(out, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("Appended to", out)


if __name__ == "__main__":
    main()
