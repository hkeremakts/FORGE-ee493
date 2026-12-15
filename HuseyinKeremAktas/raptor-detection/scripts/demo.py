"""Live detection + tracking demo (webcam or video file). Press q in the window to quit.

Usage:
    python scripts/demo.py --weights runs/yolo11s_baseline/weights/best.pt              # webcam 0
    python scripts/demo.py --weights runs/yolo11s_baseline/weights/best.pt --source test.mp4 --save
    python scripts/demo.py --weights weights/raptor_yolo26s_round4.pt --source tcp://<pi>:8888 --rotate    # Pi stream
--rotate turns the picture by 180 degrees before detection, for a camera mounted upside down. Do it here and not with
rpicam-vid --rotation 180: with the OV5647 the Pi then sends no video (kernel error "media pipeline: -22", 2026-12-12).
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
    p.add_argument("--rotate", action="store_true", help="turn the picture by 180 degrees (camera upside down)")
    args = p.parse_args()

    import cv2
    from ultralytics import YOLO

    source = int(args.source) if args.source.isdigit() else args.source
    model = YOLO(args.weights)
    if args.rotate:
        def rotate(predictor):
            images = predictor.batch[1]
            images[:] = [cv2.rotate(im, cv2.ROTATE_180) for im in images]
        model.add_callback("on_predict_batch_start", rotate)
    for _ in model.track(source=source, tracker=args.tracker, conf=args.conf, device=args.device,
                         show=True, save=args.save, stream=True, persist=True, verbose=False):
        pass


if __name__ == "__main__":
    main()
