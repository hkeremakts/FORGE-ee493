"""Make synthetic lower-body person images by cutting fully labelled person images below the head/torso.

Why: a low robot camera at 1–2 m sees only the legs/hips of the target person. The first model found such
people only about half the time (scripts/eval_lowerbody.py). These crops show the model people who are cut
off by the top image edge. The source images have every person labelled, so the crops stay fully labelled.

How: for each image of the configured sources, take the largest fully visible standing person (tall, narrow
box: height >= min_aspect x width), remove the top of the
image so that a random fraction (cut_range) of that person's height is cut away, and keep a 4:3 window
around the person. All boxes are moved into the crop; other boxes with less than min_visible of their height or
width left inside the crop are dropped (the chosen person is always kept). Train crops come only from train images and val crops only from
val images, so nothing leaks between the splits.

Run AFTER merge_datasets.py and add_person_labels.py. Running it again replaces the previous crops.
Settings: `lowerbody_synth` in config/datasets.yaml.

Usage:
    python scripts/make_lowerbody_crops.py                          # data/merged
    python scripts/make_lowerbody_crops.py --data-dir data/merged_v3
"""
import argparse
import random
from pathlib import Path

import cv2

from common import IMAGE_EXTS, MERGED_DIR, load_config, merge_report_path

MIN_PIXELS = 4  # drop boxes smaller than this (in pixels of the crop)


def read_boxes(lbl: Path):
    """Return [(cls, x0, y0, x1, y1)] in normalised image coordinates."""
    boxes = []
    if lbl.exists():
        for line in lbl.read_text(encoding="utf-8").splitlines():
            p = line.split()
            if len(p) == 5:
                c, x, y, w, h = int(p[0]), *map(float, p[1:])
                boxes.append((c, x - w / 2, y - h / 2, x + w / 2, y + h / 2))
    return boxes


def crop_one(img, boxes, person, rng, cut_range, min_visible):
    """Crop below the chosen person's torso. Returns (crop, label lines) or None."""
    H, W = img.shape[:2]
    _, x0, y0, x1, y1 = person
    f = rng.uniform(*cut_range)
    top = int((y0 + f * (y1 - y0)) * H)
    hn = H - top
    if hn < 32:
        return None
    wn = min(W, round(hn * 4 / 3))
    left = int(min(max((x0 + x1) / 2 * W - wn / 2, 0), W - wn))
    crop = img[top:, left:left + wn]
    lines = []
    for box in boxes:
        c, bx0, by0, bx1, by1 = box
        px0, py0, px1, py1 = bx0 * W - left, by0 * H - top, bx1 * W - left, by1 * H - top
        cx0, cy0, cx1, cy1 = max(px0, 0), max(py0, 0), min(px1, wn), min(py1, hn)
        if cx1 - cx0 < MIN_PIXELS or cy1 - cy0 < MIN_PIXELS:
            continue
        # The chosen person is always kept: their legs are the point of the crop, even after a deep cut.
        if box is not person and (cy1 - cy0 < min_visible * (py1 - py0) or cx1 - cx0 < min_visible * (px1 - px0)):
            continue
        lines.append(f"{c} {(cx0 + cx1) / 2 / wn:.6f} {(cy0 + cy1) / 2 / hn:.6f} "
                     f"{(cx1 - cx0) / wn:.6f} {(cy1 - cy0) / hn:.6f}")
    return crop, lines


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", default=str(MERGED_DIR), help="merged dataset folder (default data/merged)")
    args = p.parse_args()
    data_dir = Path(args.data_dir).resolve()

    full_cfg = load_config()
    cfg = full_cfg["lowerbody_synth"]
    if not cfg.get("enabled", True):
        raise SystemExit("lowerbody_synth is disabled in config/datasets.yaml")
    name, sources = cfg["name"], set(cfg["sources"])
    person_id = full_cfg["classes"].index("person")
    rng = random.Random(full_cfg.get("seed", 0))

    made = {}
    for split, cap in (("train", cfg["max_train"]), ("val", cfg["max_val"])):
        img_dir, lbl_dir = data_dir / "images" / split, data_dir / "labels" / split
        for old in list(img_dir.glob(f"{name}__*")) + list(lbl_dir.glob(f"{name}__*")):
            old.unlink()  # replace crops of an earlier run
        imgs = sorted(f for f in img_dir.iterdir()
                      if f.suffix.lower() in IMAGE_EXTS and f.name.split("__")[0] in sources)
        rng.shuffle(imgs)
        n = 0
        for img_path in imgs:
            if n >= cap:
                break
            boxes = read_boxes(lbl_dir / (img_path.stem + ".txt"))
            if not any(b[0] == person_id for b in boxes):
                continue
            img = cv2.imread(str(img_path))
            H, W = img.shape[:2]
            # Standing/walking people only: tall, narrow boxes. Close-ups and seated people would give
            # crops of hair or clothing labelled "person".
            people = [b for b in boxes if b[0] == person_id and b[4] - b[2] >= cfg["min_person_height"]
                      and b[2] > 0.01 and b[4] < 0.99
                      and (b[4] - b[2]) * H >= cfg["min_aspect"] * (b[3] - b[1]) * W]
            if not people:
                continue
            main_person = max(people, key=lambda b: b[4] - b[2])
            out = crop_one(img, boxes, main_person, rng, cfg["cut_range"], cfg["min_visible"])
            if out is None:
                continue
            crop, lines = out
            stem = f"{name}__{img_path.stem}"
            cv2.imwrite(str(img_dir / (stem + ".jpg")), crop, [cv2.IMWRITE_JPEG_QUALITY, 95])
            (lbl_dir / (stem + ".txt")).write_text("\n".join(lines), encoding="utf-8")
            n += 1
        made[split] = n

    msg = (f"Synthetic lower-body crops ({name}) from {sorted(sources)}: {made['train']} train, {made['val']} val images "
           f"(cut {cfg['cut_range'][0]:.0%}–{cfg['cut_range'][1]:.0%} of the person's height from the top).")
    print(msg)
    report_file = merge_report_path(data_dir)
    with open(report_file, "a", encoding="utf-8") as f:
        f.write(f"\n## Synthetic lower-body crops\n\n{msg}\n")


if __name__ == "__main__":
    main()
