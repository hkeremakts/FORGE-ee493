"""Fine-tune a COCO-pretrained YOLO model on the merged RAPTOR dataset.

Usage (examples):
    python scripts/train.py --model yolo11s.pt --name yolo11s_baseline
    python scripts/train.py --model yolo26s.pt --name yolo26s_baseline
Quick smoke test (a few minutes, checks that everything works):
    python scripts/train.py --model yolo11s.pt --name smoke --epochs 1 --fraction 0.05
"""
import argparse

from common import MERGED_DIR, ROOT


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="yolo11s.pt", help="COCO-pretrained weights (.pt)")
    p.add_argument("--data", default=str(MERGED_DIR / "raptor.yaml"))
    p.add_argument("--name", required=True, help="run name, e.g. yolo11s_baseline")
    p.add_argument("--epochs", type=int, default=100)
    p.add_argument("--imgsz", type=int, default=640)
    p.add_argument("--batch", type=int, default=16, help="-1 = auto batch size for the GPU")
    p.add_argument("--patience", type=int, default=20, help="early stopping patience (epochs)")
    p.add_argument("--fraction", type=float, default=1.0, help="use only part of train set (smoke tests)")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--device", default="0", help="0 = first GPU, cpu = CPU")
    args = p.parse_args()

    from ultralytics import YOLO

    model = YOLO(args.model)
    model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        patience=args.patience,
        fraction=args.fraction,
        workers=args.workers,
        device=args.device,
        seed=0,
        deterministic=True,
        project=str(ROOT / "runs"),
        name=args.name,
        exist_ok=False,
        plots=True,
    )
    print(f"\nBest weights: {ROOT / 'runs' / args.name / 'weights' / 'best.pt'}")


if __name__ == "__main__":  # required on Windows (dataloader workers use multiprocessing)
    main()
