"""Take test photos quickly with the robot camera: live picture, SPACE saves a photo at once.

The Pi sends every picture as a JPEG (quality 93, full-view mode, 640x480) over SSH, so a photo costs no waiting time.
Photos go to data/test_photos/ (not in Git: they show people), numbered in the order they were taken, with one line each in
photos.csv. Sort and rename them for the test tables afterwards. The detector is not run here on purpose: repeating a
photo because the model missed the person would falsify the recall.

Usage (SSH name `pi`, see scripts/pi_address.py; the live stream must be stopped):
    python scripts/quick_photos.py              # add --rotate if the camera is mounted upside down
Keys in the window:
    SPACE  photo            a  automatic: one photo every 3 s (on/off, --every)       u  delete the last photo
    1-6    distance in m    j / k / l  person left / centre / right                   q  quit
Distance and side are optional notes; they stay set until changed and go into the file name.
"""
import argparse
import csv
import json
import subprocess
import sys
import threading
import time
from datetime import datetime

import cv2
import numpy as np

from common import ROOT
from od_capture import MODES, beep, sensor

WINDOW = "Quick photos"
FOLDER = ROOT / "data" / "test_photos"
COLUMNS = ["file", "time", "d_m", "side", "exposure_ms", "gain", "camera_lux_estimate"]
SIDES = {"j": "left", "k": "centre", "l": "right"}
META = "/tmp/quick_photos_meta.json"


class Camera(threading.Thread):
    """Reads the JPEG stream of the Pi. `latest` = (picture number, JPEG bytes)."""

    def __init__(self, mode, fps):
        super().__init__(daemon=True)
        self.latest, self.count, self.ended = None, 0, False
        cmd = (f"exec rpicam-vid -t 0 -n --codec mjpeg -q 93 --flush --mode {mode} --width 640 --height 480 --framerate {fps} "
               f"--metadata {META} --metadata-format json -o -")
        self.p = subprocess.Popen(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "pi", cmd],
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def run(self):
        buf = b""
        while True:
            data = self.p.stdout.read1(65536)
            if not data:
                break
            buf += data
            while True:
                start = buf.find(b"\xff\xd8")
                end = buf.find(b"\xff\xd9", start + 2)      # cannot appear inside the picture data of a JPEG
                if start < 0 or end < 0:
                    break
                self.latest = (self.count, buf[start:end + 2])
                self.count += 1
                buf = buf[end + 2:]
        self.ended = True

    def stop(self):
        """Stop the Pi's camera program and return the metadata of all pictures."""
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "pi",
                            f"pkill -INT -f '^rpicam-vid.*{META}'; sleep 1; cat {META}; rm -f {META}"],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.p.kill()
        text = r.stdout.strip().rstrip(",")
        for t in (text, text + "]"):
            try:
                return json.loads(t)
            except ValueError:
                pass
        return []


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--rotate", action="store_true", help="turn the photos by 180 degrees (camera upside down)")
    p.add_argument("--every", type=float, default=3, help="seconds between photos in automatic mode")
    p.add_argument("--fps", type=int, default=5, help="pictures per second from the Pi (meturoam allows about 8 Mbit/s)")
    a = p.parse_args()

    FOLDER.mkdir(parents=True, exist_ok=True)
    number = max([int(f.name[:4]) for f in FOLDER.glob("[0-9][0-9][0-9][0-9]*.jpg")], default=0)
    cam = Camera(MODES[sensor()], a.fps)
    cam.start()
    print("Starting the camera ...")
    taken, d, side, auto, next_auto, flash = [], "", "", False, 0.0, 0.0
    began = time.time()
    while True:
        if cam.ended or (cam.latest is None and time.time() - began > 20):
            print("The Pi stopped sending pictures. Check that the stream is stopped and the camera is connected.")
            break
        if cam.latest is None:
            time.sleep(0.05)
            continue
        index, jpeg = cam.latest
        img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), 1)
        if img is None:
            continue
        if a.rotate:
            img = cv2.rotate(img, cv2.ROTATE_180)
        now = time.time()
        view = np.zeros((560, 640, 3), np.uint8)
        view[:480] = 255 if now < flash else img
        status = f"{len(taken)} photos   distance: {d or '-'}   side: {side or '-'}   {'AUTO' if auto else ''}"
        cv2.putText(view, status, (8, 508), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2, cv2.LINE_AA)
        cv2.putText(view, "SPACE photo  a auto  u undo  1-6 m  j/k/l side  q quit", (8, 542), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                    (255, 255, 255), 1, cv2.LINE_AA)
        cv2.imshow(WINDOW, view)
        code = cv2.waitKey(30) & 0xFF
        key = chr(code).lower() if code != 255 else ""
        if key == "q" or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
            break
        if key and key in "123456":
            d = key
        elif key in SIDES:
            side = SIDES[key]
        elif key == "a":
            auto, next_auto = not auto, now + a.every
        elif key == "u" and taken:
            (FOLDER / taken.pop()["file"]).unlink()
        if key == " " or (auto and now >= next_auto):
            next_auto, flash = now + a.every, now + 0.12
            number += 1
            name = f"{number:04d}" + (f"_d{d}" if d else "") + (f"_{side}" if side else "") + ".jpg"
            if a.rotate:
                cv2.imwrite(str(FOLDER / name), img, [cv2.IMWRITE_JPEG_QUALITY, 98])
            else:
                (FOLDER / name).write_bytes(jpeg)
            taken.append({"file": name, "time": datetime.now().isoformat(timespec="milliseconds"), "d_m": d, "side": side,
                          "index": index})
            threading.Thread(target=beep, args=(1500, 120), daemon=True).start()
    cv2.destroyAllWindows()

    meta = cam.stop()
    path = FOLDER / "photos.csv"
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNS)
        if new:
            w.writeheader()
        for row in taken:
            i = row.pop("index")
            if i < len(meta):
                m = meta[i]
                row.update(exposure_ms=round(m.get("ExposureTime", 0) / 1000, 2), gain=round(m.get("AnalogueGain", 0), 2),
                           camera_lux_estimate=round(m.get("Lux", 0)))
            w.writerow(row)
    print(f"{len(taken)} photos saved in {FOLDER}")


if __name__ == "__main__":
    main()
