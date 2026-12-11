"""Make synthetic lower-body person images by cutting fully labelled person images below the head/torso.

Why: a low robot camera at 1–2 m sees only the legs/hips of the target person. The first model found such
people only about half the time (scripts/eval_lowerbody.py). These crops show the model people who are cut
off by the top image edge. The source images have every person labelled, so the crops stay fully labelled.

How: for each image of a crop set's sources, take a target person (the largest fully visible standing person:
tall, narrow box, height >= min_aspect x width; or the first box of the label file with `target: first`),
remove the top of the image so that a fraction of that person's height is cut away, and keep a 4:3 window
around the person. All boxes are moved into the crop; other boxes with less than min_visible of their height or
width left inside the crop are dropped (the target person is always kept). Train crops come only from train
images and val crops only from val images, so nothing leaks between the splits.

How deep the cut is (`framing`):
- `uniform` (round 3): cut a random fraction (cut_range) of the person's height; the crop reaches down to the
  bottom of the source image.
- `low_camera` (round 4): imitate our robot camera. Draw a camera height h (camera_height range, metres) and a
  distance d to the person (distance range); a level camera with vertical field of view vfov then sees the person
  from the floor up to h + d * tan(vfov / 2), and its image centre is at height h. The person is assumed to be
  person_height tall, which turns these heights into rows of the source image. Draws where the feet would leave
  the image (d * tan(vfov / 2) < h) or the cut is outside cut_range are drawn again. The crop bottom is where the
  camera's lower image edge would be (or the bottom of the source image, if that comes first). A random
  horizontal shift (x_jitter, fraction of the crop width) keeps the person from always being in the centre.

Crop sets (`lowerbody_synth` in config/datasets.yaml, a list):
- `sources`: names of datasets inside the merged folder (crops of their train/val images), or
- `raw_source`: a folder in data/raw/ in the Roboflow layout whose images are used ONLY for crops (train only).

Run AFTER merge_datasets.py and add_person_labels.py. Running it again replaces the previous crops of every set.

Usage:
    python scripts/make_lowerbody_crops.py                          # data/merged
    python scripts/make_lowerbody_crops.py --data-dir data/merged_v4
"""
import argparse
import math
import random
from pathlib import Path

import cv2

from common import IMAGE_EXTS, MERGED_DIR, RAW_DIR, find_split_dirs, load_config, merge_report_path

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


def low_camera_window(person, H, rng, cfg):
    """(top, bottom) rows of the crop for a random camera height and distance, or None if no draw fits."""
    _, _, y0, _, y1 = person
    ppm = (y1 - y0) * H / cfg["person_height"]  # source-image pixels per metre at the person
    t = math.tan(math.radians(cfg["vfov"] / 2))
    for _ in range(50):
        h, d = rng.uniform(*cfg["camera_height"]), rng.uniform(*cfg["distance"])
        if d * t < h:  # the floor at the person's feet is below the camera's field of view
            continue
        visible = h + d * t  # highest point of the person still in view (m)
        f = 1 - visible / cfg["person_height"]
        if not cfg["cut_range"][0] <= f <= cfg["cut_range"][1]:
            continue
        feet = y1 * H
        top = int(feet - visible * ppm)
        bottom = min(H, int(feet + (d * t - h) * ppm))
        return top, bottom
    return None


def crop_one(img, boxes, person, rng, cfg):
    """Crop below the target person's torso. Returns (crop, label lines) or None."""
    H, W = img.shape[:2]
    _, x0, y0, x1, y1 = person
    if cfg.get("framing", "uniform") == "low_camera":
        win = low_camera_window(person, H, rng, cfg)
        if win is None:
            return None
        top, bottom = win
    else:
        f = rng.uniform(*cfg["cut_range"])
        top, bottom = int((y0 + f * (y1 - y0)) * H), H
    hn = bottom - top
    if hn < cfg.get("min_crop_height", 32):
        return None
    wn = min(W, round(hn * 4 / 3))
    cx = (x0 + x1) / 2 * W
    if cfg.get("x_jitter"):  # (no random draw without jitter, so the round-3 crops stay reproducible)
        cx += rng.uniform(-1, 1) * cfg["x_jitter"] * wn
    left = int(min(max(cx - wn / 2, 0), W - wn))
    crop = img[top:bottom, left:left + wn]
    lines = []
    for box in boxes:
        c, bx0, by0, bx1, by1 = box
        px0, py0, px1, py1 = bx0 * W - left, by0 * H - top, bx1 * W - left, by1 * H - top
        cx0, cy0, cx1, cy1 = max(px0, 0), max(py0, 0), min(px1, wn), min(py1, hn)
        if cx1 - cx0 < MIN_PIXELS or cy1 - cy0 < MIN_PIXELS:
            continue
        # The target person is always kept: their legs are the point of the crop, even after a deep cut.
        if box is not person and (cy1 - cy0 < cfg["min_visible"] * (py1 - py0)
                                  or cx1 - cx0 < cfg["min_visible"] * (px1 - px0)):
            continue
        lines.append(f"{c} {(cx0 + cx1) / 2 / wn:.6f} {(cy0 + cy1) / 2 / hn:.6f} "
                     f"{(cx1 - cx0) / wn:.6f} {(cy1 - cy0) / hn:.6f}")
    return crop, lines


def pick_target(boxes, person_id, H, W, cfg):
    if cfg.get("target") == "first":
        return boxes[0] if boxes and boxes[0][0] == person_id else None
    # Standing/walking people only: tall, narrow boxes. Close-ups and seated people would give
    # crops of hair or clothing labelled "person".
    people = [b for b in boxes if b[0] == person_id and b[4] - b[2] >= cfg["min_person_height"]
              and b[2] > 0.01 and b[4] < 0.99
              and (b[4] - b[2]) * H >= cfg["min_aspect"] * (b[3] - b[1]) * W]
    return max(people, key=lambda b: b[4] - b[2]) if people else None


def make_set(cfg, data_dir, person_id, rng):
    name = cfg["name"]
    made = {}
    for split, cap in (("train", cfg.get("max_train", 0)), ("val", cfg.get("max_val", 0))):
        img_dir, lbl_dir = data_dir / "images" / split, data_dir / "labels" / split
        for old in list(img_dir.glob(f"{name}__*")) + list(lbl_dir.glob(f"{name}__*")):
            old.unlink()  # replace crops of an earlier run
        if "raw_source" in cfg:
            src_dir = find_split_dirs(RAW_DIR / cfg["raw_source"]).get(split)
            imgs = sorted(f for f in src_dir.iterdir() if f.suffix.lower() in IMAGE_EXTS) if src_dir else []
            label_of = lambda f: f.parent.parent / "labels" / (f.stem + ".txt")
        else:
            sources = set(cfg["sources"])
            imgs = sorted(f for f in img_dir.iterdir()
                          if f.suffix.lower() in IMAGE_EXTS and f.name.split("__")[0] in sources)
            label_of = lambda f: lbl_dir / (f.stem + ".txt")
        rng.shuffle(imgs)
        n = 0
        for img_path in imgs:
            if n >= cap:
                break
            boxes = read_boxes(label_of(img_path))
            if not any(b[0] == person_id for b in boxes):
                continue
            img = cv2.imread(str(img_path))
            H, W = img.shape[:2]
            target = pick_target(boxes, person_id, H, W, cfg)
            if target is None:
                continue
            out = crop_one(img, boxes, target, rng, cfg)
            if out is None:
                continue
            crop, lines = out
            stem = f"{name}__{img_path.stem}"
            cv2.imwrite(str(img_dir / (stem + ".jpg")), crop, [cv2.IMWRITE_JPEG_QUALITY, 95])
            (lbl_dir / (stem + ".txt")).write_text("\n".join(lines), encoding="utf-8")
            n += 1
        made[split] = n
    src = cfg.get("raw_source") or sorted(cfg["sources"])
    if cfg.get("framing") == "low_camera":
        how = (f"low-camera framing: camera height {cfg['camera_height'][0]}–{cfg['camera_height'][1]} m, "
               f"distance {cfg['distance'][0]}–{cfg['distance'][1]} m, vertical FOV {cfg['vfov']}°, "
               f"cut {cfg['cut_range'][0]:.0%}–{cfg['cut_range'][1]:.0%}")
    else:
        how = f"cut {cfg['cut_range'][0]:.0%}–{cfg['cut_range'][1]:.0%} of the person's height from the top"
    return f"- {name} from {src}: {made['train']} train, {made['val']} val images ({how})."


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", default=str(MERGED_DIR), help="merged dataset folder (default data/merged)")
    args = p.parse_args()
    data_dir = Path(args.data_dir).resolve()

    full_cfg = load_config()
    sets = full_cfg["lowerbody_synth"]
    sets = [sets] if isinstance(sets, dict) else sets
    person_id = full_cfg["classes"].index("person")
    rng = random.Random(full_cfg.get("seed", 0))

    msgs = []
    for cfg in sets:
        if not cfg.get("enabled", True):
            continue
        msgs.append(make_set(cfg, data_dir, person_id, rng))
        print(msgs[-1], flush=True)

    with open(merge_report_path(data_dir), "a", encoding="utf-8") as f:
        f.write("\n## Synthetic lower-body crops\n\n" + "\n".join(msgs) + "\n")


if __name__ == "__main__":
    main()
