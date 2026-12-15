"""Evaluate the photos of 14 Dec 2026 taken with the Pi 3: the team's rover (OD-8 style) and person-free scenes (OD-6).

The rover photos were taken at free positions, not on the 90 marks of Table OD-8, so they are grouped by distance and by
view. Labels: results/module_test/labels_od8_rover.csv (drawn by eye: whole car with wheels and the plates, without the
loose cables). The distance comes from the bottom edge of the box on the flat floor; camera height and horizon row were
fitted on the 12 photos with the wheel end to the camera (wheel width 0.22 m).
Matching and Wilson intervals as in eval_module_test.py. A rover box counts as found for class rc_car (as in OD-8); a box
of class rover on the car is reported separately ("as rover"), and "any class" accepts both.
OD-6: every person box with confidence >= tau is a false positive; exact Poisson interval for false boxes per image.

Usage:
    python scripts/eval_rover_photos.py
"""
import csv
import math
from collections import defaultdict

import cv2

from eval_module_test import MODELS, OUT, PHOTOS, bearing, iou, match, sd, wilson

OD6 = PHOTOS / "OD-6"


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


def main():
    from ultralytics import YOLO
    labels = list(csv.DictReader(open(OUT / "labels_od8_rover.csv", encoding="utf-8")))
    scenes = [r for r in csv.DictReader(open(OD6 / "photos_od6.csv", encoding="utf-8")) if r["usable"] == "yes"]
    car_rows, fp_rows, per_image = [], [], []
    for name, weights in MODELS.items():
        model = YOLO(weights)
        raw = {r["image"]: detect(model, PHOTOS / "OD-8" / r["image"]) for r in labels}
        raw6 = {r["file"]: detect(model, OD6 / r["file"]) for r in scenes}
        for tau in (0.25, 0.40):
            groups = defaultdict(list)
            for r in labels:
                g = [float(r[k]) for k in ("x1", "y1", "x2", "y2")]
                dets = [x for x in raw[r["image"]] if x[4] >= tau]
                hits = {c: match([x for x in dets if x[5] in c], [g], [])[0] for c in (("rc_car",), ("rover",), ("rc_car", "rover"))}
                d = float(r["d_m"])
                item = dict(found=bool(hits[("rc_car",)]), rover=bool(hits[("rover",)]), any=bool(hits[("rc_car", "rover")]),
                            iou=hits[("rc_car", "rover")][0][1] if hits[("rc_car", "rover")] else None,
                            berr=abs(bearing(hits[("rc_car", "rover")][0][0]) - bearing(g)) if hits[("rc_car", "rover")] else None,
                            person=0 if r["person_at_edge"] == "1" else sum(x[5] == "person" for x in dets))
                key_d = "d < 1 m" if d < 1 else "1 <= d < 2 m" if d < 2 else "d >= 2 m"
                for key in ("all", key_d, "view: " + r["view"]):
                    groups[key].append(item)
                if tau == 0.25:
                    best = max((x for x in raw[r["image"]] if x[5] != "person" and iou(x, g) >= 0.5), key=lambda x: x[4], default=None)
                    per_image.append(dict(model=name, image=r["image"], d_m=r["d_m"], view=r["view"],
                                          best_class=best[5] if best else "", best_conf=round(best[4], 3) if best else ""))
            for key, items in groups.items():
                n, k = len(items), sum(i["found"] for i in items)
                lo, hi = wilson(k, n)
                ious, berrs = [i["iou"] for i in items if i["iou"]], [i["berr"] for i in items if i["berr"] is not None]
                car_rows.append(dict(model=name, tau=tau, group=key, n=n, found_rc_car=k, recall=round(100 * k / n, 1),
                                     lo=round(lo, 1), hi=round(hi, 1), found_as_rover=sum(i["rover"] for i in items),
                                     found_any_class=sum(i["any"] for i in items),
                                     iou=round(sum(ious) / len(ious), 3) if ious else "", iou_sd=round(sd(ious), 3) if len(ious) > 1 else "",
                                     bearing_mae=round(sum(berrs) / len(berrs), 2) if berrs else "",
                                     person_boxes=sum(i["person"] for i in items)))
            by = defaultdict(lambda: [0, 0, 0])
            for r in scenes:
                dets = [x for x in raw6[r["file"]] if x[4] >= tau]
                for key in (r["scene"], "all"):
                    by[key][0] += 1
                    by[key][1] += sum(x[5] == "person" for x in dets)
                    by[key][2] += sum(x[5] != "person" for x in dets)
            for key, (n, p, other) in by.items():
                lo, hi = poisson_ci(p, n)
                fp_rows.append(dict(model=name, tau=tau, scene=key, images=n, person_boxes=p, fpi=round(p / n, 3),
                                    lo=round(lo, 3), hi=round(hi, 3), car_or_rover_boxes=other))
    for rows, fname in ((car_rows, "metrics_od8_rover.csv"), (fp_rows, "metrics_od6.csv"), (per_image, "detections_od8_rover.csv")):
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
