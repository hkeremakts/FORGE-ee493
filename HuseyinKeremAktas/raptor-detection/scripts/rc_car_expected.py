"""Expected recall of Table OD-2 (RC car): how often the model finds RC cars of a given size in the public test split.

Size = square root of the box area in a 640 px wide picture. scripts/eval_rover_photos.py reads the curve and gives each
OD-2 photo the recall of the size bin of its labelled car; the expected value of a table row is the mean over its photos.
Writes results/module_test/rc_car_size_recall.csv and rc_car_expected.md.
Usage: python scripts/rc_car_expected.py [--model round4]
"""
import argparse
import csv
import math
from collections import defaultdict

import cv2

from eval_module_test import MODELS, OUT, ROOT, match, wilson

BINS = [(0, 20), (20, 30), (30, 40), (40, 55), (55, 80), (80, 120), (120, 200), (200, 641)]
which = lambda s: next(b for b in BINS if b[0] <= s < b[1])


def main():
    from ultralytics import YOLO
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="round4", choices=list(MODELS))
    p.add_argument("--device", default="0")
    a = p.parse_args()
    data, model = ROOT / "data/merged_v3", YOLO(MODELS[a.model])
    n, k, ious, images = defaultdict(int), defaultdict(int), defaultdict(list), 0
    for lb in sorted((data / "labels/test").glob("rc_car*.txt")):
        rows = [[float(v) for v in x.split()] for x in lb.read_text().splitlines()]
        rows = [x for x in rows if int(x[0]) == 1]
        if not rows:
            continue
        images += 1
        img = cv2.imread(str(next((data / "images/test").glob(lb.stem + ".*"))))
        h, w = img.shape[:2]
        gts = [((x - bw / 2) * w, (y - bh / 2) * h, (x + bw / 2) * w, (y + bh / 2) * h) for _, x, y, bw, bh in rows]
        b = model.predict(img, imgsz=640, conf=0.25, device=a.device, verbose=False)[0].boxes
        hits, _ = match([(*x, c) for x, c, q in zip(b.xyxy.tolist(), b.conf.tolist(), b.cls.tolist()) if int(q) == 1], gts, [])
        for j, g in enumerate(gts):
            q = which(math.sqrt((g[2] - g[0]) * (g[3] - g[1])) * 640 / max(h, w))
            n[q] += 1
            if j in hits:
                k[q] += 1
                ious[q].append(hits[j][1])
    with open(OUT / "rc_car_size_recall.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["size_from_px", "size_to_px", "cars", "found", "recall", "mean_iou"])
        wr.writerows([q[0], q[1], n[q], k[q], round(100 * k[q] / n[q], 1), round(sum(ious[q]) / len(ious[q]), 3)] for q in BINS if n[q])
    out = ["# RC car: recall against size (expected values of Table OD-2)", "",
           f"Model {a.model}, τ = 0.25, IoU ≥ 0.5, {images} public test pictures with {sum(n.values())} RC cars (`merged_v3`, test split).", "",
           "| Size (px) | Found | Recall (%) | 95 % interval | Mean IoU |", "|---|---|---|---|---|"]
    out += [f"| {q[0]}–{q[1]} | {k[q]}/{n[q]} | {100 * k[q] / n[q]:.1f} | {wilson(k[q], n[q])[0]:.0f}–{wilson(k[q], n[q])[1]:.0f} | {sum(ious[q]) / len(ious[q]):.2f} |"
            for q in BINS if n[q]]
    out += ["", "Size = √(box area) in a 640 px wide picture. Public pictures, other cars and cameras: the recall with our own "
            "camera and car can be lower.", ""]
    (OUT / "rc_car_expected.md").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
