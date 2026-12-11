"""Select COCO train2017 images of standing people whose legs are clearly visible, as a source for lower-body crops.

Why: the round-3 crops came from only 742 COCO val2017 images (plus one lab), and the model learned those scenes
rather than legs in general (results/round3_report.md). COCO train2017 has far more variety.

Selection (all must hold), using the person keypoint annotations of COCO:
- no crowd region in the image (crowds are not labelled person by person), at most `max_people` people;
- a target person: at least `min_height` of the image tall, box height >= 1.8 x width, not touching the top or
  bottom edge; if several qualify, the tallest one;
- the target's legs are visible: both ankles and at least one knee marked visible, both hips labelled;
  ankles in the lowest 20 % of the box and hips in the middle (35–65 %) of it (upright, not sitting or jumping);
- the target does not overlap a bicycle, motorcycle, horse, elephant, skis, snowboard, skateboard or surfboard
  (riders and sports poses look different from a walking person).

Every person in the image is written to the label file (as in prepare_coco_person.py), the target person FIRST,
so scripts/make_lowerbody_crops.py (`target: first`) cuts exactly around that person. The images are only used
for crops; they are NOT merged as whole images.

Output: data/raw/coco_legs_train/train/{images,labels} + data.yaml (names: [person])

Usage:
    python scripts/prepare_coco_legs.py --max-images 3000
"""
import argparse
import json
import random
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import yaml
from tqdm import tqdm

from common import RAW_DIR, load_config
from prepare_coco_person import ANN_URL, MIN_BOX_AREA, PERSON_ID, download, fetch_image

IMG_URL = "http://images.cocodataset.org/train2017/{}"
EXCLUDE_OVERLAP = {2, 4, 19, 22, 35, 36, 41, 42}  # bicycle, motorcycle, horse, elephant, skis, snowboard, skateboard, surfboard
L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANK, R_ANK = 11, 12, 13, 14, 15, 16


def kp(a, i):
    """(x, y, v) of keypoint i; v: 0 = not labelled, 1 = labelled but hidden, 2 = visible."""
    k = a.get("keypoints") or [0] * 51
    return k[3 * i], k[3 * i + 1], k[3 * i + 2]


def legs_visible(a) -> bool:
    x, y, w, h = a["bbox"]
    ank = [kp(a, L_ANK), kp(a, R_ANK)]
    knee = [kp(a, L_KNEE), kp(a, R_KNEE)]
    hip = [kp(a, L_HIP), kp(a, R_HIP)]
    if not (all(v == 2 for _, _, v in ank) and any(v == 2 for _, _, v in knee) and all(v >= 1 for _, _, v in hip)):
        return False
    if any((ay - y) / h < 0.8 for _, ay, _ in ank):
        return False
    return all(0.35 <= (hy - y) / h <= 0.65 for _, hy, _ in hip)


def overlap_frac(a, b):
    """Share of box a covered by box b (COCO xywh)."""
    ix = max(0.0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    return ix * iy / (a[2] * a[3] + 1e-9)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--max-images", type=int, default=3000)
    p.add_argument("--min-height", type=float, default=0.4)
    p.add_argument("--max-people", type=int, default=4)
    p.add_argument("--name", default="coco_legs_train")
    args = p.parse_args()

    rng = random.Random(load_config().get("seed", 0))
    cache = RAW_DIR / "_coco_cache"
    zip_path = cache / "annotations_trainval2017.zip"
    if not zip_path.exists():
        download(ANN_URL, zip_path)
    gear = defaultdict(list)
    with zipfile.ZipFile(zip_path) as z:  # load the two big files one after the other (RAM)
        inst = json.loads(z.read("annotations/instances_train2017.json"))
        for a in inst["annotations"]:
            if a["category_id"] in EXCLUDE_OVERLAP:
                gear[a["image_id"]].append(a["bbox"])
        del inst
        kps = json.loads(z.read("annotations/person_keypoints_train2017.json"))
    images = {im["id"]: im for im in kps["images"]}
    people, crowd = defaultdict(list), set()
    for a in kps["annotations"]:
        if a["iscrowd"]:
            crowd.add(a["image_id"])
        else:
            people[a["image_id"]].append(a)

    chosen = []  # (image id, target annotation)
    stats = defaultdict(int)
    for iid, anns in people.items():
        if iid in crowd or len(anns) > args.max_people:
            stats["crowd or too many people"] += 1
            continue
        H = images[iid]["height"]
        cands = [a for a in anns if a["bbox"][3] / H >= args.min_height and a["bbox"][1] / H > 0.01
                 and (a["bbox"][1] + a["bbox"][3]) / H < 0.99 and a["bbox"][3] >= 1.8 * a["bbox"][2]]
        if not cands:
            stats["no large standing person"] += 1
            continue
        t = max(cands, key=lambda a: a["bbox"][3])
        if not legs_visible(t):
            stats["legs not visible / not upright"] += 1
            continue
        if any(overlap_frac(t["bbox"], g) > 0.1 for g in gear[iid]):
            stats["rider / sports gear"] += 1
            continue
        chosen.append((iid, t))
    print(f"{len(people)} train2017 images with people; usable {len(chosen)}; rejected: {dict(stats)}")

    chosen.sort(key=lambda c: c[0])
    rng.shuffle(chosen)
    chosen = chosen[: args.max_images]
    out = RAW_DIR / args.name / "train"
    (out / "images").mkdir(parents=True, exist_ok=True)
    (out / "labels").mkdir(parents=True, exist_ok=True)
    jobs = []
    for iid, t in chosen:
        im = images[iid]
        W, H = im["width"], im["height"]
        lines = []
        for a in [t] + [a for a in people[iid] if a is not t]:
            x, y, bw, bh = a["bbox"]
            if a is not t and (bw * bh) / (W * H) < MIN_BOX_AREA:
                continue
            lines.append(f"0 {(x + bw / 2) / W:.6f} {(y + bh / 2) / H:.6f} {bw / W:.6f} {bh / H:.6f}")
        stem = im["file_name"].rsplit(".", 1)[0]
        (out / "labels" / f"{stem}.txt").write_text("\n".join(lines), encoding="utf-8")
        jobs.append((IMG_URL.format(im["file_name"]), out / "images" / im["file_name"]))

    with ThreadPoolExecutor(max_workers=16) as ex:
        ok = list(tqdm(ex.map(fetch_image, jobs), total=len(jobs), desc="images"))
    failed = [d for (u, d), good in zip(jobs, ok) if not good]
    for d in failed:
        (out / "labels" / (d.stem + ".txt")).unlink(missing_ok=True)
    with open(RAW_DIR / args.name / "data.yaml", "w", encoding="utf-8") as f:
        yaml.safe_dump({"names": ["person"], "nc": 1}, f)
    print(f"Done: {len(jobs) - len(failed)} images, {len(failed)} failed -> {out}")


if __name__ == "__main__":
    main()
