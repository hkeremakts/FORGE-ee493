"""Live detection + tracking demo (webcam or video file). Press q in the window to quit.

Usage:
    python scripts/demo.py --weights runs/yolo11s_baseline/weights/best.pt              # webcam 0
    python scripts/demo.py --weights runs/yolo11s_baseline/weights/best.pt --source test.mp4 --save
"""
import argparse


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--weights", required=True)
    p.add_argument("--source", default="0", help="0 = webcam, or a video path")
    p.add_argument("--conf", type=float, default=0.4)
    p.add_argument("--tracker", default="botsort.yaml", help="botsort.yaml or bytetrack.yaml")
    p.add_argument("--device", default="0")
    p.add_argument("--save", action="store_true", help="save the annotated video under runs/")
    args = p.parse_args()

    from ultralytics import YOLO

    source = int(args.source) if args.source.isdigit() else args.source
    model = YOLO(args.weights)
    for _ in model.track(source=source, tracker=args.tracker, conf=args.conf, device=args.device,
                         show=True, save=args.save, stream=True, persist=True, verbose=False):
        pass


if __name__ == "__main__":
    main()
