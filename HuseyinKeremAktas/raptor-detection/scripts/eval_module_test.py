"""Evaluate the object detection module test (Tables OD-1, OD-3, OD-4, OD-5 of the Test Document).

Matching, metrics and equations follow Section 9 of the document: person boxes with confidence >= tau are matched
greedily to the labels, IoU >= 0.5 is a hit; recall with 95 % Wilson interval; bearing from the box centre (Eq. 5).
Two changes, because the test was done differently from the plan:
- The bearing reference is the centre of the labelled box (detector part of the error) in every table. The left/right
  marks were not at +-25 deg, so the floor marks can only be used at theta = 0 (column "from floor mark").
- Other people at the left edge are an ignore region: neither hits, misses nor false detections.

Labels: results/module_test/labels.csv. OD-4 frames: results/module_test/od4_frames.csv; the pictures are cut out of the
.h264 clips on the first run (data/module_test_frames/, not in Git).

Usage:
    python scripts/eval_module_test.py                    # both models, all tables
    python scripts/eval_module_test.py --car              # Table OD-8 (RC car), labels in results/module_test/labels_car.csv
    python scripts/eval_module_test.py --timing           # Table OD-7 for this computer (GPU: --device 0, CPU: --device cpu)
"""
import argparse
import csv
import math
import random
import re
import statistics as st
import time
from collections import defaultdict
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
PHOTOS, FRAMES, OUT = ROOT / "data/test_photos", ROOT / "data/module_test_frames", ROOT / "results/module_test"
MODELS = {"round3": ROOT / "weights/raptor_yolo26s_round3.pt", "round4": ROOT / "weights/raptor_yolo26s_round4.pt"}
HFOV = 53.5                                             # OV5647
FX = 320 / math.tan(math.radians(HFOV / 2))             # px, Eq. 5
OD5 = ["one", "two_apart", "two_overlap", "three_apart", "three_overlap"]


def read(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def iou(a, b):
    i = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i + 1e-9)


def bearing(b):
    return math.degrees(math.atan(((b[0] + b[2]) / 2 - 320) / FX))


def wilson(k, n, z=1.96):                               # Eq. 8
    p, d = k / n, 1 + z * z / n
    m, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return 100 * max(0, m - h), 100 * min(1, m + h)


def match(dets, gts, ignore):
    """Greedy matching by confidence (Eq. 2). Returns {gt index: (det, iou)} and the false detections."""
    hits, false = {}, []
    for d in sorted(dets, key=lambda d: -d[4]):
        v, j = max(((iou(d, g), j) for j, g in enumerate(gts) if j not in hits), default=(0, None))
        if v >= 0.5:
            hits[j] = (d, v)
        elif not any(r[0] <= (d[0] + d[2]) / 2 <= r[2] and r[1] <= (d[1] + d[3]) / 2 <= r[3] for r in ignore):
            false.append(d)
    return hits, false


def picture(name):
    return FRAMES / name[7:] if name.startswith("frames/") else PHOTOS / name


def extract_frames(rows):
    FRAMES.mkdir(parents=True, exist_ok=True)
    want = defaultdict(set)
    for r in rows:
        if not picture(r["image"]).exists():
            want[r["clip"]].add(int(r["frame"]))
    for clip, idx in want.items():
        cap, n = cv2.VideoCapture(str(PHOTOS / clip[:2] / "OD-4" / f"{clip}.h264")), 0
        while True:
            ok, img = cap.read()
            if not ok:
                break
            if n in idx:
                cv2.imwrite(str(FRAMES / f"{clip}_f{n:03d}.png"), cv2.rotate(img, cv2.ROTATE_180))
            n += 1


def condition(name):
    """(test, row key, person, orientation) from the file name."""
    if m := re.search(r"/(p\d)_(\d)m_(\w+)_(\w+)\.jpg", name):
        return "OD-1", (int(m[2]), m[3]), m[1], m[4]
    if m := re.search(r"/(p\d)_od3_(\d+)pct_(\w+)\.jpg", name):
        return "OD-3", int(m[2]), m[1], m[3]
    if m := re.search(r"/(p\d)_od4_([\d.]+)mps_(\w+)_f\d+", name):
        return "OD-4", float(m[2]), m[1], m[3]
    m = re.search(r"OD-5/(\w+)/.*_(\w+)\.jpg", name)
    return "OD-5", m[1], "", m[2]


def sd(values):
    """Sample standard deviation (n - 1), None for fewer than two values."""
    values = list(values)
    return st.stdev(values) if len(values) > 1 else None


def summary(items):
    """items: one dict per image. Recall, mean IoU and bearing errors over all labelled persons. *_sd = standard deviation
    of the IoU and of the absolute bearing errors."""
    n, hits = sum(len(i["gts"]) for i in items), [(g, *i["hits"][j]) for i in items for j, g in enumerate(i["gts"]) if j in i["hits"]]
    lo, hi = wilson(len(hits), n)
    return dict(images=len(items), n=n, tp=len(hits), recall=100 * len(hits) / n, lo=lo, hi=hi,
                iou=st.mean(v for _, _, v in hits) if hits else None,
                mae=st.mean(abs(bearing(d) - bearing(g)) for g, d, _ in hits) if hits else None,
                mae_floor=st.mean(abs(bearing(d)) for _, d, _ in hits) if hits else None,
                iou_sd=sd(v for _, _, v in hits), mae_sd=sd(abs(bearing(d) - bearing(g)) for g, d, _ in hits),
                mae_floor_sd=sd(abs(bearing(d)) for _, d, _ in hits),
                theta=st.mean(bearing(g) for i in items for g in i["gts"]),
                fp=sum(len(i["false"]) for i in items),
                count=sum(len(i["hits"]) == len(i["gts"]) and not i["false"] for i in items))


def evaluate(device):
    from ultralytics import YOLO
    frames = read(OUT / "od4_frames.csv")
    extract_frames(frames)
    labels = defaultdict(lambda: ([], []))
    for r in read(OUT / "labels.csv"):
        labels[r["image"]][int(r["ignore"])].append([float(r[k]) for k in ("x1", "y1", "x2", "y2")])
    rows, dets_out = [], []
    for name, w in MODELS.items():
        model = YOLO(w)
        pid = next(k for k, v in model.names.items() if v == "person")
        raw = {}
        for im in labels:
            b = model.predict(cv2.imread(str(picture(im))), imgsz=640, conf=0.05, device=device, verbose=False)[0].boxes
            raw[im] = [(*x, c) for x, c, k in zip(b.xyxy.tolist(), b.conf.tolist(), b.cls.tolist()) if int(k) == pid]
        for tau in (0.25, 0.40):
            groups = defaultdict(list)
            for im, (gts, ign) in labels.items():
                h, f = match([d for d in raw[im] if d[4] >= tau], gts, ign)
                t, key, person, ori = condition(im)
                item = dict(image=im, gts=gts, hits=h, false=f)
                groups[t, "row", key].append(item)
                groups[t, "person", person].append(item)
                groups[t, "orientation", ori].append(item)
                if t == "OD-1":
                    groups[t, "distance", key[0]].append(item)
                    if key[1] == "centre" and key[0] >= 4:
                        groups["OD-S", "pass", "a: d=4-6 m, centre"].append(item)
                    if key[0] <= 2:
                        groups["OD-S", "pass", f"b: d={key[0]} m"].append(item)
                    if key[1] == "centre" and key[0] >= 2:
                        groups["OD-S", "pass", "c: centre, d>=2 m"].append(item)
                for j, g in enumerate(gts):
                    d, v = h.get(j, (None, 0))
                    dets_out.append([name, tau, im, "hit" if d else "missed", j, *g, *([round(x, 3) for x in d] if d else [""] * 5), round(v, 3)])
                for d in f:
                    dets_out.append([name, tau, im, "false", "", "", "", "", "", *[round(x, 3) for x in d], ""])
            for (t, kind, key), items in groups.items():
                rows.append(dict(model=name, tau=tau, test=t, group=kind, key=key if not isinstance(key, tuple) else f"{key[0]} m {key[1]}",
                                 **{k: round(v, 3) if isinstance(v, float) else v for k, v in summary(items).items()}))
    with open(OUT / "metrics.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    with open(OUT / "detections.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow("model tau image result person gt_x1 gt_y1 gt_x2 gt_y2 x1 y1 x2 y2 confidence iou".split())
        w.writerows(dets_out)
    for r in rows:
        if r["group"] in ("row", "pass"):
            print(*[r[k] for k in ("model", "tau", "test", "key", "tp", "n", "recall", "lo", "hi", "iou", "mae", "mae_floor", "theta", "fp", "count")], sep="\t")


def evaluate_car(device, labels="labels_car.csv", photos=PHOTOS / "OD-8", out="metrics_car.csv"):
    """Table OD-8. labels: image,x1,y1,x2,y2 with one RC car per photo (NNNN_d3_left_h045.jpg). Also counts cars that only
    got a box of another class, and false person boxes (the photos show no person)."""
    from ultralytics import YOLO
    gts, rows = {}, []
    for r in read(OUT / labels):
        if r["image"] in gts:
            raise SystemExit(f"two labels for {r['image']}")
        gts[r["image"]] = [float(r[k]) for k in ("x1", "y1", "x2", "y2")]
    cells = {im: re.fullmatch(r"\d{4}_d(\d)_(left|centre|right)_h(\d{3})\.jpg", im).groups() for im in gts}
    if len(set(cells.values())) < len(cells):
        raise SystemExit("two photos of the same distance, side and heading")
    for name, w in MODELS.items():
        model = YOLO(w)
        raw = {}
        for im in gts:
            b = model.predict(cv2.imread(str(photos / im)), imgsz=640, conf=0.05, device=device, verbose=False)[0].boxes
            raw[im] = [(*x, c, model.names[int(k)]) for x, c, k in zip(b.xyxy.tolist(), b.conf.tolist(), b.cls.tolist())]
        for tau in (0.25, 0.40):
            groups = defaultdict(list)
            for im, g in gts.items():
                dets = [x for x in raw[im] if x[4] >= tau]
                hits, false = match([x for x in dets if x[5] == "rc_car"], [g], [])
                item = dict(gts=[g], hits=hits, false=false, mark={"left": -15, "centre": 0, "right": 15}[cells[im][1]], wrong=not hits and any(x[5] != "rc_car" and iou(x, g) >= 0.5 for x in dets),
                            person=sum(x[5] == "person" for x in dets))
                for kind, key in zip(("distance", "side", "heading"), cells[im]):
                    groups[kind, key].append(item)
                groups["all", "all"].append(item)
            for (kind, key), items in sorted(groups.items()):
                s = {k: round(v, 3) if isinstance(v, float) else v for k, v in summary(items).items() if k not in ("mae_floor", "mae_floor_sd", "count")}
                floor = [abs(bearing(i["hits"][0][0]) - i["mark"]) for i in items if i["hits"]]
                rows.append(dict(model=name, tau=tau, group=kind, key=key, **s, mae_floor=round(st.mean(floor), 3) if floor else None,
                                 mae_floor_sd=round(sd(floor), 3) if len(floor) > 1 else None,
                                 wrong_class=sum(i["wrong"] for i in items), person_boxes=sum(i["person"] for i in items)))
    with open(OUT / out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    return rows


def timing(device, weights):
    """Table OD-7: 10 warm-up images, then 3 runs over 100 OD-1 images, one at a time."""
    from ultralytics import YOLO
    by_d, pick = defaultdict(list), []
    for r in read(OUT / "labels.csv"):
        if r["ignore"] == "0" and condition(r["image"])[0] == "OD-1":
            by_d[condition(r["image"])[1][0]].append(str(PHOTOS / r["image"]))
    rng = random.Random(0)
    for v in by_d.values():
        rng.shuffle(v)
    while len(pick) < 100:                              # about equal per distance; only 9 photos exist at 6 m
        for v in by_d.values():
            if v and len(pick) < 100:
                pick.append(v.pop())
    model, inf, tot = YOLO(weights), [], []
    for run in range(4):
        for p in pick[:10] if run == 0 else pick:
            t0 = time.perf_counter()
            img = cv2.imread(p)
            t1 = time.perf_counter()
            res = model.predict(img, imgsz=640, conf=0.25, device=device, verbose=False)[0]
            t2 = time.perf_counter()
            res.boxes.data.tolist()
            t3 = time.perf_counter()
            if run:
                inf.append(1000 * (t2 - t1))
                tot.append(1000 * (t3 - t0))
    p95 = sorted(inf)[math.ceil(0.95 * len(inf)) - 1]
    row = dict(model=next(k for k, v in MODELS.items() if v == weights), device=device, n=len(inf), inf_mean=st.mean(inf), inf_sd=sd(inf),
               inf_p95=p95, total_mean=st.mean(tot), total_sd=sd(tot), total_max=max(tot))
    row = {k: f"{v:.2f}" if isinstance(v, float) else str(v) for k, v in row.items()}
    print(row)
    path = OUT / "timing.csv"                           # one line per model and device, a new run replaces the old line
    rows = [r for r in read(path) if (r["model"], r["device"]) != (row["model"], row["device"])] if path.exists() else []
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, row)
        w.writeheader()
        w.writerows(rows + [row])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--device", default="0")
    p.add_argument("--timing", action="store_true")
    p.add_argument("--car", action="store_true")
    a = p.parse_args()
    if a.car:
        for r in evaluate_car(a.device):
            print(*r.values(), sep="\t")
    elif a.timing:
        for path in MODELS.values():
            timing(a.device, path)
    else:
        evaluate(a.device)
