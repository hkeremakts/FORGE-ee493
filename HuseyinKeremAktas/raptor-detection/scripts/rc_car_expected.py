"""Expected values of Table OD-8 (RC car): how often the frozen round-3 model finds RC cars of a given size in the public
test split, and which size our car has at each distance.

Size = square root of the box area in a 640 px wide picture. Car size from --car (length width height in m): measure the
real car and run this again BEFORE the photos are evaluated. Writes results/module_test/rc_car_expected.md.
Usage: python scripts/rc_car_expected.py --car 0.40 0.20 0.15
"""
import argparse
import math
from collections import defaultdict

import cv2

from eval_module_test import FX, MODELS, OUT, ROOT, match, wilson

BINS = [(0, 20), (20, 30), (30, 40), (40, 55), (55, 80), (80, 120), (120, 200), (200, 641)]
which = lambda s: next(b for b in BINS if b[0] <= s < b[1])


def main():
    from ultralytics import YOLO
    p = argparse.ArgumentParser()
    p.add_argument("--car", nargs=3, type=float, default=[0.40, 0.20, 0.15], help="length, width, height in m")
    p.add_argument("--device", default="0")
    a = p.parse_args()
    data, model = ROOT / "data/merged_v3", YOLO(MODELS["round3"])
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
    L, W, H = a.car
    views = {0: W, 45: (L + W) / math.sqrt(2), 90: L, 135: (L + W) / math.sqrt(2), 180: W}
    size = {(d, v): FX / d * math.sqrt(x * H) for d in range(1, 7) for v, x in views.items()}
    R = {q: 100 * k[q] / n[q] for q in n}
    out = ["# RC car: expected values for Table OD-8", "", f"Round-3 model, τ = 0.25, IoU ≥ 0.5, {images} public test pictures with {sum(n.values())} RC cars (`merged_v3`, test split).", "",
           "| Size (px) | Found | Recall (%) | 95 % interval | Mean IoU |", "|---|---|---|---|---|"]
    out += [f"| {q[0]}–{q[1]} | {k[q]}/{n[q]} | {R[q]:.1f} | {wilson(k[q], n[q])[0]:.0f}–{wilson(k[q], n[q])[1]:.0f} | {sum(ious[q]) / len(ious[q]):.2f} |" for q in BINS if n[q]]
    out += ["", f"Car size used: {L:.2f} × {W:.2f} × {H:.2f} m (length × width × height). Size in the picture = {FX:.0f} px / d · √(visible width · height).", "",
            "| d (m) | Size front/rear (px) | Size side (px) | Expected recall: front/rear | side | mean of the 5 headings |", "|---|---|---|---|---|---|"]
    mean = lambda s: sum(s) / len(s)
    for d in range(1, 7):
        out.append(f"| {d} | {size[d, 0]:.0f} | {size[d, 90]:.0f} | {R[which(size[d, 0])]:.1f} | {R[which(size[d, 90])]:.1f} | {mean([R[which(size[d, v])] for v in views]):.1f} |")
    out += ["", "| Heading (°) | Mean expected recall over 1–6 m |", "|---|---|"]
    out += [f"| {v} | {mean([R[which(size[d, v])] for d in range(1, 7)]):.1f} |" for v in views]
    out += ["", f"All photos: {mean([R[which(s)] for s in size.values()]):.1f} %", "",
            "Public pictures, other cars and cameras: the recall with our own camera and car can be lower.", ""]
    (OUT / "rc_car_expected.md").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
