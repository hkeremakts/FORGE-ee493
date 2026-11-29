"""Compare trained models on the same split: accuracy (mAP) and single-image speed (FPS).

Usage:
    python scripts/evaluate.py runs/yolo11s_baseline/weights/best.pt runs/yolo26s_baseline/weights/best.pt
Writes results/comparison.md.
"""
import argparse
import time
from pathlib import Path

import yaml

from common import IMAGE_EXTS, MERGED_DIR, RESULTS_DIR


def measure_fps(model, img_dir: Path, imgsz: int, device, n: int = 200) -> float:
    imgs = sorted(f for f in img_dir.iterdir() if f.suffix.lower() in IMAGE_EXTS)[:n]
    for f in imgs[:10]:  # warm-up
        model.predict(str(f), imgsz=imgsz, device=device, verbose=False)
    t0 = time.perf_counter()
    for f in imgs:
        model.predict(str(f), imgsz=imgsz, device=device, verbose=False)
    return len(imgs) / (time.perf_counter() - t0)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("weights", nargs="+")
    p.add_argument("--data", default=str(MERGED_DIR / "raptor.yaml"))
    p.add_argument("--imgsz", type=int, default=640)
    p.add_argument("--device", default="0")
    p.add_argument("--split", default="val",
                   help="val (default: every dataset has one) or test (only some datasets have it)")
    args = p.parse_args()

    from ultralytics import YOLO

    with open(args.data, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    split = args.split if args.split in data else "val"
    names = data["names"]
    names = [names[k] for k in sorted(names)] if isinstance(names, dict) else names
    img_dir = Path(data["path"]) / data[split]

    rows = []
    for w in args.weights:
        model = YOLO(w)
        m = model.val(data=args.data, split=split, imgsz=args.imgsz, device=args.device, plots=False)
        per_class = {names[i]: float(m.box.maps[i]) for i in range(len(names))}
        fps = measure_fps(model, img_dir, args.imgsz, args.device)
        rows.append((w, float(m.box.map), float(m.box.map50), float(m.box.mp), float(m.box.mr), per_class, fps))

    head = ["Model", "mAP50-95", "mAP50", "Precision", "Recall"] + [f"mAP50-95 {n}" for n in names] + ["FPS (1 img)"]
    lines = [f"# Model comparison ({split} split, imgsz {args.imgsz})", "",
             "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for w, mp, m50, pr, rc, pc, fps in rows:
        cells = [w, f"{mp:.3f}", f"{m50:.3f}", f"{pr:.3f}", f"{rc:.3f}"] + [f"{pc[n]:.3f}" for n in names] + [f"{fps:.1f}"]
        lines.append("| " + " | ".join(cells) + " |")
    text = "\n".join(lines) + "\n"
    print("\n" + text)
    RESULTS_DIR.mkdir(exist_ok=True)
    (RESULTS_DIR / "comparison.md").write_text(text, encoding="utf-8")
    print(f"Wrote {RESULTS_DIR / 'comparison.md'}")


if __name__ == "__main__":
    main()
