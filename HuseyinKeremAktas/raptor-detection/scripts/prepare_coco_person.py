"""Build a person-only subset from COCO val2017, in the same layout as a Roboflow export.

No API key needed. Downloads the COCO annotation zip (~250 MB) once, then only the
selected images. Images that contain crowd annotations are skipped, because the
people in them are not labelled one by one.

Output: data/raw/coco_person/{train,valid}/{images,labels} + data.yaml (names: [person])

Usage:
    python scripts/prepare_coco_person.py
"""
import json
import random
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
import yaml
from tqdm import tqdm

from common import RAW_DIR, load_config

ANN_URL = "http://images.cocodataset.org/annotations/annotations_trainval2017.zip"
IMG_URL = "http://images.cocodataset.org/val2017/{}"
ANN_MEMBER = "annotations/instances_val2017.json"
PERSON_ID = 1
MIN_BOX_AREA = 0.0005  # drop boxes smaller than 0.05 % of the image (a few pixels)


def download(url: str, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        with open(dest, "wb") as f, tqdm(total=total, unit="B", unit_scale=True, desc=dest.name) as bar:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
                bar.update(len(chunk))


def fetch_image(args):
    url, dest = args
    if dest.exists():
        return True
    try:
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        dest.write_bytes(r.content)
        return True
    except Exception:
        return False


def main():
    cfg = load_config()
    c = cfg["coco_person"]
    if not c.get("enabled", True):
        print("coco_person disabled in config")
        return
    rng = random.Random(cfg.get("seed", 0))
    out = RAW_DIR / c["name"]
    cache = RAW_DIR / "_coco_cache"

    zip_path = cache / "annotations_trainval2017.zip"
    json_path = cache / "instances_val2017.json"
    if not json_path.exists():
        if not zip_path.exists():
            download(ANN_URL, zip_path)
        with zipfile.ZipFile(zip_path) as z:
            json_path.write_bytes(z.read(ANN_MEMBER))

    coco = json.loads(json_path.read_text(encoding="utf-8"))
    images = {im["id"]: im for im in coco["images"]}
    boxes, crowd = {}, set()
    for a in coco["annotations"]:
        if a["category_id"] != PERSON_ID:
            continue
        if a.get("iscrowd", 0):
            crowd.add(a["image_id"])
            continue
        boxes.setdefault(a["image_id"], []).append(a["bbox"])

    ids = sorted(i for i in boxes if i not in crowd)
    rng.shuffle(ids)
    ids = ids[: c["max_images"]]
    n_val = int(len(ids) * c["val_fraction"])
    split_of = {i: ("valid" if k < n_val else "train") for k, i in enumerate(ids)}
    print(f"Selected {len(ids)} person images ({n_val} val)")

    jobs = []
    for i in ids:
        im = images[i]
        split = split_of[i]
        img_dir, lbl_dir = out / split / "images", out / split / "labels"
        img_dir.mkdir(parents=True, exist_ok=True)
        lbl_dir.mkdir(parents=True, exist_ok=True)
        w, h = im["width"], im["height"]
        lines = []
        for x, y, bw, bh in boxes[i]:
            if (bw * bh) / (w * h) < MIN_BOX_AREA:
                continue
            lines.append(f"0 {(x + bw / 2) / w:.6f} {(y + bh / 2) / h:.6f} {bw / w:.6f} {bh / h:.6f}")
        (lbl_dir / (Path(im["file_name"]).stem + ".txt")).write_text("\n".join(lines), encoding="utf-8")
        jobs.append((IMG_URL.format(im["file_name"]), img_dir / im["file_name"]))

    with ThreadPoolExecutor(max_workers=16) as ex:
        ok = list(tqdm(ex.map(fetch_image, jobs), total=len(jobs), desc="images"))
    failed = [d for (u, d), good in zip(jobs, ok) if not good]
    for d in failed:  # remove labels of images that could not be downloaded
        lbl = d.parent.parent / "labels" / (d.stem + ".txt")
        lbl.unlink(missing_ok=True)

    with open(out / "data.yaml", "w", encoding="utf-8") as f:
        yaml.safe_dump({"names": ["person"], "nc": 1}, f)
    print(f"Done: {len(jobs) - len(failed)} images, {len(failed)} failed -> {out}")


if __name__ == "__main__":
    main()
