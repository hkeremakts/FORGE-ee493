"""Add missing person boxes to images from datasets that never labelled people.

Why: the RC car and rover datasets may show people who are not labelled. Training on
them would teach the model that people are background, which hurts the person class.
This script runs a large COCO-pretrained YOLO on those images and adds a person box
for every confident detection that does not overlap an existing person box.

Run AFTER merge_datasets.py. Running it twice is safe (existing person boxes are kept
and duplicates are skipped by the overlap check).

Usage:
    python scripts/add_person_labels.py                 # default: yolo11x.pt, conf 0.5, data/merged
    python scripts/add_person_labels.py --conf 0.6
    python scripts/add_person_labels.py --data-dir data/merged_v3
"""
import argparse
from pathlib import Path

from tqdm import tqdm

from common import IMAGE_EXTS, MERGED_DIR, load_config, merge_report_path


def iou(a, b):
    ax0, ay0, ax1, ay1 = a[0] - a[2] / 2, a[1] - a[3] / 2, a[0] + a[2] / 2, a[1] + a[3] / 2
    bx0, by0, bx1, by1 = b[0] - b[2] / 2, b[1] - b[3] / 2, b[0] + b[2] / 2, b[1] + b[3] / 2
    iw, ih = max(0, min(ax1, bx1) - max(ax0, bx0)), max(0, min(ay1, by1) - max(ay0, by0))
    inter = iw * ih
    union = a[2] * a[3] + b[2] * b[3] - inter
    return inter / union if union > 0 else 0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="yolo11x.pt")
    p.add_argument("--conf", type=float, default=0.5)
    p.add_argument("--device", default=None, help="e.g. 0 for the first GPU")
    p.add_argument("--data-dir", default=str(MERGED_DIR), help="merged dataset folder (default data/merged)")
    args = p.parse_args()
    data_dir = Path(args.data_dir).resolve()

    from ultralytics import YOLO

    cfg = load_config()
    person_id = cfg["classes"].index("person")
    targets = [d["name"] for d in cfg.get("roboflow", []) + (cfg.get("local") or [])
               if not d.get("has_person_labels", False)]
    model = YOLO(args.model)  # COCO class 0 = person

    added, touched, scanned = 0, 0, 0
    for split in ("train", "val", "test"):
        img_dir = data_dir / "images" / split
        if not img_dir.exists():
            continue
        imgs = [f for f in img_dir.iterdir()
                if f.suffix.lower() in IMAGE_EXTS and f.name.split("__")[0] in targets]
        for img in tqdm(imgs, desc=split):
            scanned += 1
            lbl = data_dir / "labels" / split / (img.stem + ".txt")
            lines = lbl.read_text(encoding="utf-8").splitlines() if lbl.exists() else []
            existing = [list(map(float, l.split()[1:5])) for l in lines if l.split() and int(l.split()[0]) == person_id]
            res = model.predict(str(img), classes=[0], conf=args.conf, verbose=False, device=args.device)[0]
            new = []
            for box in res.boxes.xywhn.tolist():
                if all(iou(box, e) < 0.5 for e in existing + new):
                    new.append(box)
            if new:
                lines += [f"{person_id} {x:.6f} {y:.6f} {w:.6f} {h:.6f}" for x, y, w, h in new]
                lbl.write_text("\n".join(lines), encoding="utf-8")
                added += len(new)
                touched += 1

    msg = (f"Pseudo-labelled persons with {args.model} (conf {args.conf}) on {targets}: "
           f"scanned {scanned} images, added {added} person boxes to {touched} images.")
    print(msg)
    report_file = merge_report_path(data_dir)
    report_file.parent.mkdir(exist_ok=True)
    with open(report_file, "a", encoding="utf-8") as f:
        f.write(f"\n## Person pseudo-labels\n\n{msg}\n")


if __name__ == "__main__":
    main()
