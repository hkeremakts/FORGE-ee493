"""Table OD-2 (RC car, printed pictures): run the model on the photos of the printed test-split pictures.

Photos: data/test_photos/OD-2/attempt2/od2a2_02-08.jpg (taken by Ömer Furkan Dirier and Hüseyin Kerem Aktaş on 15 Dec
2026, Pi 3, about 1 m; od2a2_01 shows our own rover and is not part of OD-2). Each print shows one picture of
dataset_samples/ (public test split, never used for training). There are no hand labels: a picture counts as found
when a box of the right class at confidence >= tau lies on the vehicle, checked by eye (OmerFurkanDirier/test_results/
2026-12-15/od2_attempt2_round4.jpg). Expected: the result of the same model on the same picture in digital form.
Writes results/module_test/od2_prints.csv.
Usage: python scripts/eval_od2_prints.py
"""
import csv

import cv2

from eval_module_test import MODELS, OUT, PHOTOS, match

FOLDER = PHOTOS / "OD-2" / "attempt2"
SAMPLES = OUT.parent.parent / "dataset_samples"
# photo -> printed picture of dataset_samples (matched by eye)
PRINTS = {"od2a2_02": "rc_car_07", "od2a2_03": "rc_car_08", "od2a2_04": "rc_car_09", "od2a2_05": "rc_car_10",
          "od2a2_06": "rover_04", "od2a2_07": "rover_05", "od2a2_08": "rc_car_05"}


def best(model, img, cls):
    b = model.predict(img, imgsz=640, conf=0.05, device=0, verbose=False)[0].boxes
    boxes = [(*x, c) for x, c, k in zip(b.xyxy.tolist(), b.conf.tolist(), b.cls.tolist()) if model.names[int(k)] == cls]
    other = [(*x, c) for x, c, k in zip(b.xyxy.tolist(), b.conf.tolist(), b.cls.tolist()) if model.names[int(k)] in ("rc_car", "rover") and model.names[int(k)] != cls]
    return boxes, other


def main():
    from ultralytics import YOLO
    rows = []
    for name, w in MODELS.items():
        model = YOLO(w)
        for photo, sample in PRINTS.items():
            cls = "rc_car" if sample.startswith("rc_car") else "rover"
            boxes, other = best(model, cv2.imread(str(FOLDER / f"{photo}.jpg")), cls)
            # digital picture: found if a box of the class matches its label (IoU >= 0.5)
            img = cv2.imread(str(SAMPLES / "images" / f"{sample}.jpg"))
            h, wd = img.shape[:2]
            gts = [((x - bw / 2) * wd, (y - bh / 2) * h, (x + bw / 2) * wd, (y + bh / 2) * h)
                   for c, x, y, bw, bh in ([float(v) for v in l.split()] for l in (SAMPLES / "labels" / f"{sample}.txt").read_text().splitlines())
                   if int(c) == (1 if cls == "rc_car" else 2)]
            dig = best(model, img, cls)[0]
            digital = len(match([d for d in dig if d[4] >= 0.25], gts, [])[0]) == len(gts)
            conf = max((x[4] for x in boxes), default=0.0)
            rows.append(dict(model=name, photo=f"{photo}.jpg", printed_picture=sample, cls=cls, found_digital=int(digital),
                             best_conf=round(conf, 3), found_025=int(conf >= 0.25), found_040=int(conf >= 0.40),
                             wrong_class_025=int(conf < 0.25 and any(x[4] >= 0.25 for x in other))))
    with open(OUT / "od2_prints.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, rows[0])
        wr.writeheader()
        wr.writerows(rows)
    for r in rows:
        print(*r.values())


if __name__ == "__main__":
    main()
