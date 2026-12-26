"""Take test photos quickly with the robot camera: live picture, SPACE saves a photo at once.

The Pi sends every picture as a JPEG (quality 93, full-view mode, 640x480) over SSH, so a photo costs no waiting time.
Photos go to data/test_photos/ (not in Git: they show people), numbered in the order they were taken, with one line each in
photos.csv. Sort and rename them for the test tables afterwards. The detector is not run here on purpose: repeating a
photo because the model missed the person would falsify the recall.

Usage (SSH name `pi`, see scripts/pi_address.py; the live stream must be stopped):
    python scripts/quick_photos.py              # add --rotate if the camera is mounted upside down
    python scripts/quick_photos.py --pi pi3     # the Pi 3 (old camera programs; no exposure, gain and lux in photos.csv)
Keys in the window:
    SPACE  photo            a  automatic: one photo every 3 s (on/off, --every)       u  delete the last photo
    1-6    distance in m    j / k / l  person left / centre / right                   q  quit
Distance and side are optional notes; they stay set until changed and go into the file name.

RC car test (OD-8):  python scripts/quick_photos.py --rotate --car
    The window names the next photo: distance, side and direction of the car (0 = front to the camera, then turned by 45
    degrees each time). After SPACE it goes on by itself. 1-6 and j/k/l jump to another mark, u deletes the last photo and
    goes back to it. Photos go to data/test_photos/OD-8/. A later run continues with the first photo that is missing.
"""
import argparse
import csv
import json
import re
import subprocess
import sys
import threading
import time
from datetime import datetime

import cv2
import numpy as np

from common import ROOT
from od_capture import beep, camera

WINDOW = "Quick photos"
FOLDER = ROOT / "data" / "test_photos"
COLUMNS = ["file", "time", "d_m", "side", "exposure_ms", "gain", "camera_lux_estimate"]
HEADINGS = {0: "FRONT to camera", 45: "45 deg, front corner", 90: "SIDE to camera", 135: "135 deg, rear corner", 180: "REAR to camera"}
SIDES = {"j": "left", "k": "centre", "l": "right"}
META = "/tmp/quick_photos_meta.json"


class Camera(threading.Thread):
    """Reads the JPEG stream of the Pi. `latest` = (picture number, JPEG bytes)."""

    def __init__(self, mode, fps, host="pi", old=False):
        super().__init__(daemon=True)
        self.latest, self.count, self.ended, self.host, self.old = None, 0, False, host, old
        if old:     # this program keeps the JPEG quality above 93 at this bit rate
            cmd = f"exec raspivid -t 0 -n -cd MJPEG -b 25000000 -fl -md {mode} -w 640 -h 480 -fps {fps} -o -"
        else:
            cmd = (f"exec rpicam-vid -t 0 -n --codec mjpeg -q 93 --flush --mode {mode} --width 640 --height 480 --framerate {fps} "
                   f"--metadata {META} --metadata-format json -o -")
        self.p = subprocess.Popen(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", host, cmd],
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
        """Stop the Pi's camera program and return the metadata of all pictures (none from the old program)."""
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", self.host,
                            "pkill -INT -x raspivid; echo []" if self.old else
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


def car_plan():
    """The 90 photos of OD-8 in the order they are taken: (distance, side, heading)."""
    return [(str(d), s, h) for d in range(1, 7) for s in ("left", "centre", "right") for h in HEADINGS]


def car_done(folder):
    return {(m[1], m[2], int(m[3])) for f in folder.glob("*.jpg") if (m := re.fullmatch(r"\d{4}_d(\d)_(\w+)_h(\d{3})", f.stem))}


def next_missing(plan, done, start=0):
    """Position of the next photo that does not exist yet, from `start` on, then from the beginning. None = all done."""
    missing = [i for i, c in enumerate(plan) if c not in done]
    return next((i for i in missing if i >= start), missing[0] if missing else None)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--rotate", action="store_true", help="turn the photos by 180 degrees (camera upside down)")
    p.add_argument("--every", type=float, default=3, help="seconds between photos in automatic mode")
    p.add_argument("--fps", type=int, default=5, help="pictures per second from the Pi (meturoam allows about 8 Mbit/s)")
    p.add_argument("--car", action="store_true", help="RC car test OD-8: guided list of 90 photos")
    p.add_argument("--pi", default="pi", help="SSH name of the Pi with the camera: pi (default) or pi3")
    a = p.parse_args()

    folder, plan = (FOLDER / "OD-8" if a.car else FOLDER), car_plan()
    folder.mkdir(parents=True, exist_ok=True)
    number = max([int(f.name[:4]) for f in folder.glob("[0-9][0-9][0-9][0-9]*.jpg")], default=0)
    name, mode, old = camera(a.pi)
    print(f"Camera {name} on {a.pi}")
    cam = Camera(mode, a.fps, a.pi, old)
    cam.start()
    print("Starting the camera ...")
    taken, d, side, auto, next_auto, flash = [], "", "", False, 0.0, 0.0
    began = time.time()
    done = car_done(folder) if a.car else set()
    pos = next_missing(plan, done)                     # next photo of the RC car list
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
        if a.car:
            d, side, heading = plan[pos] if pos is not None else ("", "", None)
        status = f"{len(taken)} photos   distance: {d or '-'}   side: {side or '-'}   {'AUTO' if auto else ''}"
        if a.car:
            status = f"{len(done)}/90   NEXT: {d} m  {side.upper()}  {HEADINGS[heading]}" if d else "90/90   all photos taken - press q"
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
            pos = next_missing(plan, done, plan.index((d, side or "left", 0)))
        elif key in SIDES:
            side = SIDES[key]
            pos = next_missing(plan, done, plan.index((d or "1", side, 0)))
        elif key == "a":
            auto, next_auto = not auto, now + a.every
        elif key == "u" and taken:
            last = taken.pop()
            (folder / last["file"]).unlink()
            if a.car:
                pos = plan.index((last["d_m"], last["side"], last["heading_deg"]))
                done.discard(plan[pos])
                continue
        if (key == " " or (auto and now >= next_auto)) and not (a.car and pos is None):
            if a.car:
                d, side, heading = plan[pos]
            next_auto, flash = now + a.every, now + 0.12
            number += 1
            name = f"{number:04d}" + (f"_d{d}" if d else "") + (f"_{side}" if side else "") + (f"_h{heading:03d}" if a.car else "") + ".jpg"
            if a.rotate:
                cv2.imwrite(str(folder / name), img, [cv2.IMWRITE_JPEG_QUALITY, 98])
            else:
                (folder / name).write_bytes(jpeg)
            taken.append({"file": name, "time": datetime.now().isoformat(timespec="milliseconds"), "d_m": d, "side": side,
                          "index": index, **({"heading_deg": heading} if a.car else {})})
            if a.car:
                done.add(plan[pos])
                pos = next_missing(plan, done, pos)
            threading.Thread(target=beep, args=(1500, 120), daemon=True).start()
    cv2.destroyAllWindows()

    meta = cam.stop()
    path = folder / "photos.csv"
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNS + ["heading_deg"] * a.car)
        if new:
            w.writeheader()
        for row in taken:
            i = row.pop("index")
            if i < len(meta):
                m = meta[i]
                row.update(exposure_ms=round(m.get("ExposureTime", 0) / 1000, 2), gain=round(m.get("AnalogueGain", 0), 2),
                           camera_lux_estimate=round(m.get("Lux", 0)))
            w.writerow(row)
    print(f"{len(taken)} photos saved in {folder}")


if __name__ == "__main__":
    main()
