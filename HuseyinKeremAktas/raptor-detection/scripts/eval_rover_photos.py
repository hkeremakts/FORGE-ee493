"""Evaluate Table OD-2 (RC car: our rover) and Table OD-6 (person-free scenes), photos of 14 Dec 2026 taken with the Pi 3.

OD-2: 30 photos of the team's rover at free positions, grouped by distance and by view. Labels:
results/module_test/labels_od2_attempt1.csv (drawn by eye: whole car with wheels and plates, without the loose cables). The
distance comes from the bottom edge of the box on the flat floor; camera height and horizon row were fitted on the 12
photos with the front or rear to the camera (distance between the wheels 0.22 m). A box of class rc_car with IoU >= 0.5
is a hit; a box of class rover on the car is counted as "wrong class". Expected recall of a photo: recall of the model on
public RC cars of the same size (results/module_test/rc_car_size_recall.csv, from rc_car_expected.py); a row gets the
mean over its photos, rounded down.
OD-6: every person box with confidence >= tau is a false positive. Scenes: the OD-6 photos marked usable, plus the OD-2
photos without a person at the edge as the scene "robots". Exact Poisson interval for false boxes per image.
Matching and Wilson intervals as in eval_module_test.py.

Usage:
    python scripts/eval_rover_photos.py
"""
import csv
import math
from collections import defaultdict

import cv2

from eval_module_test import MODELS, OUT, PHOTOS, bearing, iou, match, sd, wilson

OD2, OD6 = PHOTOS / "OD-2" / "attempt1", PHOTOS / "OD-6"   # OD-2 first attempt (14 Dec); repeated later
TAUS = (0.25, 0.40, 0.50)
VIEW = {"wheel_end": "front or rear to the camera", "side_diagonal": "side or corner to the camera"}


def poisson_ci(x, n, z=0.025):
    """Exact 95 % interval for the rate per image (x events in n images), by bisection on the Poisson CDF."""
    def cdf(k, lam):
        return sum(math.exp(-lam) * lam ** i / math.factorial(i) for i in range(k + 1))

    def solve(f):
        lo, hi = 0.0, 50.0 + 10 * x
        for _ in range(100):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if f(mid) > 0 else (lo, mid)
        return lo
    low = 0.0 if x == 0 else solve(lambda lam: z - (1 - cdf(x - 1, lam)))
    return low / n, solve(lambda lam: cdf(x, lam) - z) / n


def detect(model, path):
    b = model.predict(cv2.imread(str(path)), imgsz=640, conf=0.05, device=0, verbose=False)[0].boxes
    return [(*x, c, model.names[int(k)]) for x, c, k in zip(b.xyxy.tolist(), b.conf.tolist(), b.cls.tolist())]


def expected(box):
    """Recall (%) of the model on public RC cars of the same size as this labelled box."""
    s = math.sqrt((box[2] - box[0]) * (box[3] - box[1]))
    for r in csv.DictReader(open(OUT / "rc_car_size_recall.csv", encoding="utf-8")):
        if float(r["size_from_px"]) <= s < float(r["size_to_px"]):
            return float(r["recall"])


def groups_of(r):
    d = float(r["d_m"])
    return ["all", "d < 1 m" if d < 1 else "1 m ≤ d < 2 m" if d < 2 else "d ≥ 2 m", VIEW[r["view"]]]


def main():
    from ultralytics import YOLO
    labels = list(csv.DictReader(open(OUT / "labels_od2_attempt1.csv", encoding="utf-8")))
    scenes = [(r["scene"], OD6 / r["file"]) for r in csv.DictReader(open(OD6 / "photos_od6.csv", encoding="utf-8")) if r["usable"] == "yes"]
    scenes += [("robots", OD2 / r["image"]) for r in labels if r["person_at_edge"] == "0"]
    car_rows, fp_rows, per_image = [], [], []
    for name, weights in MODELS.items():
        model = YOLO(weights)
        raw = {r["image"]: detect(model, OD2 / r["image"]) for r in labels}
        raw6 = {p: raw[p.name] if p.parent == OD2 else detect(model, p) for _, p in scenes}
        for tau in TAUS:
            groups = defaultdict(list)
            for r in labels:
                g = [float(r[k]) for k in ("x1", "y1", "x2", "y2")]
                dets = [x for x in raw[r["image"]] if x[4] >= tau]
                car = match([x for x in dets if x[5] == "rc_car"], [g], [])[0]
                rover = match([x for x in dets if x[5] == "rover"], [g], [])[0]
                item = dict(found=bool(car), wrong=not car and bool(rover), exp=expected(g),
                            iou=car[0][1] if car else None, berr=abs(bearing(car[0][0]) - bearing(g)) if car else None)
                for key in groups_of(r):
                    groups[key].append(item)
                if tau == 0.25:
                    best = max((x for x in raw[r["image"]] if x[5] != "person" and iou(x, g) >= 0.5), key=lambda x: x[4], default=None)
                    per_image.append(dict(model=name, image=r["image"], d_m=r["d_m"], view=r["view"], expected_recall=item["exp"],
                                          best_class=best[5] if best else "", best_conf=round(best[4], 3) if best else ""))
            for key, items in groups.items():
                n, k = len(items), sum(i["found"] for i in items)
                lo, hi = wilson(k, n)
                ious, berrs = [i["iou"] for i in items if i["iou"]], [i["berr"] for i in items if i["berr"] is not None]
                car_rows.append(dict(model=name, tau=tau, group=key, n=n, expected=math.floor(sum(i["exp"] for i in items) / n),
                                     found=k, recall=round(100 * k / n, 1), lo=round(lo, 1), hi=round(hi, 1),
                                     wrong_class=sum(i["wrong"] for i in items),
                                     iou=round(sum(ious) / len(ious), 3) if ious else "", iou_sd=round(sd(ious), 3) if len(ious) > 1 else "",
                                     bearing_mae=round(sum(berrs) / len(berrs), 2) if berrs else ""))
            by = defaultdict(lambda: [0, 0, 0])
            for scene, p in scenes:
                dets = [x for x in raw6[p] if x[4] >= tau]
                for key in (scene, "all"):
                    by[key][0] += 1
                    by[key][1] += sum(x[5] == "person" for x in dets)
                    by[key][2] += sum(x[5] != "person" for x in dets) if scene != "robots" else 0
            for key, (n, fp, other) in by.items():
                lo, hi = poisson_ci(fp, n)
                fp_rows.append(dict(model=name, tau=tau, scene=key, images=n, person_boxes=fp, fpi=round(fp / n, 3),
                                    lo=round(lo, 3), hi=round(hi, 3), car_or_rover_boxes=other))
    for rows, fname in ((car_rows, "metrics_od2_attempt1.csv"), (fp_rows, "metrics_od6.csv"), (per_image, "detections_od2_attempt1.csv")):
        with open(OUT / fname, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, rows[0])
            w.writeheader()
            w.writerows(rows)
    for rows in (car_rows, fp_rows):
        print(*rows[0], sep="\t")
        for r in rows:
            print(*r.values(), sep="\t")


if __name__ == "__main__":
    main()
