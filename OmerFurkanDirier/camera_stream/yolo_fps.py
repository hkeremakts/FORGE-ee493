"""Live YOLO on the Pi camera stream, with the frame rate shown on the video (Test D5).

Same detection + tracking as Kerem's scripts/demo.py (model.track, BoT-SORT, conf 0.4), plus:
  * FPS (frames processed per second, averaged over 1 s) drawn on the picture and printed once per second
  * the YOLO inference time per frame in ms
  * a summary (mean / min FPS) when you quit, to copy into the test record

Usage (laptop, in HuseyinKeremAktas/raptor-detection or with full paths):
    python yolo_fps.py --weights weights/raptor_yolo26s_round3.pt --source tcp://144.122.247.148:8888 --device cpu
Press q in the window to quit.
"""
import argparse
import time


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--weights", required=True)
    p.add_argument("--source", default="tcp://144.122.247.148:8888")
    p.add_argument("--conf", type=float, default=0.4)
    p.add_argument("--tracker", default="botsort.yaml")
    p.add_argument("--device", default="cpu", help="cpu, 0 (NVIDIA GPU) or mps")
    args = p.parse_args()

    import cv2
    from ultralytics import YOLO

    model = YOLO(args.weights)
    window = "RAPTOR YOLO (q quits)"
    fps_samples, n, t_start, fps = [], 0, time.time(), 0.0
    for r in model.track(source=args.source, tracker=args.tracker, conf=args.conf, device=args.device,
                         stream=True, persist=True, verbose=False):
        n += 1
        now = time.time()
        if now - t_start >= 1.0:
            fps = n / (now - t_start)
            fps_samples.append(fps)
            print("%s  FPS %.1f  inference %.0f ms  objects %d"
                  % (time.strftime("%H:%M:%S"), fps, r.speed["inference"], len(r.boxes)), flush=True)
            n, t_start = 0, now
        img = r.plot()
        cv2.putText(img, "FPS %.1f  inf %.0f ms" % (fps, r.speed["inference"]), (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2)
        cv2.imshow(window, img)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cv2.destroyAllWindows()
    if fps_samples:
        s = fps_samples[1:] or fps_samples   # first second includes model warm-up
        print("summary: mean FPS %.1f, min %.1f, max %.1f over %d s" % (sum(s) / len(s), min(s), max(s), len(s)))


if __name__ == "__main__":
    main()
