"""Record the walking videos of the object detection module test OD-4 with the robot camera.

Follows documents/RAPTOR_Subsystem_Test_Documents.pdf, pages 26-39: the live-stream settings (rpicam-vid, 640x480, 30 fps,
H.264, 3 Mbit/s, keyframe every 15 frames, full-view mode); 0, 0.5 and 1.0 m/s at 4 m; two directions per person, so six
clips per person. The window shows the live picture and which clip comes next.

The Pi sends one continuous H.264 stream over SSH. A clip is cut out of it at a keyframe without encoding it again, so it
holds exactly what the live tracker would receive. Saved in data/test_photos/<person>/OD-4/ (not in Git: shows people):
    p1_od4_0.5mps_to_right.h264          the clip as sent by the Pi (NOT rotated; turn the frames by 180 degrees after
                                         decoding if the column "rotate" in the list says 180)
    p1_od4_0.5mps_to_right_frames.csv    time stamp, exposure time, gain of every frame (for the blur, Eq. 9)
    videos_p1_od4.csv                    one line per clip
The detector is not run here on purpose, see quick_photos.py.

Usage (SSH name `pi`, see scripts/pi_address.py; live stream and photo tool must be closed):
    python scripts/od4_video.py --rotate                    # all three persons; --rotate if the camera is upside down
    python scripts/od4_video.py --rotate --persons p2       # only one person
Keys in the window:
    SPACE  start / stop the clip          n / b  next / previous clip          q  quit
Left and right are as seen in the picture. Recording a clip again replaces the old one.
"""
import argparse
import csv
import os
import queue
import re
import socket
import subprocess
import threading
import time
from datetime import datetime

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "fflags;nobuffer|flags;low_delay|probesize;100000|analyzeduration;0")
import cv2  # noqa: E402
import numpy as np  # noqa: E402

from common import ROOT  # noqa: E402
from od_capture import MODES, beep, sensor  # noqa: E402

WINDOW = "OD-4 video"
FOLDER = ROOT / "data" / "test_photos"
META = "/tmp/od4_video_meta.json"
STILL_S = 6             # a 0 m/s clip stops by itself (the test needs 5 s)
MAX_S = 30              # a forgotten recording stops by itself
CLIPS = [(0.0, "facing_left", "stand at x = 0, turned sideways, facing LEFT"),
         (0.0, "facing_right", "stand at x = 0, turned sideways, facing RIGHT"),
         (0.5, "to_right", "walk slowly from LEFT to RIGHT, 4.0 s between the marks (3.6-4.4)"),
         (0.5, "to_left", "walk slowly from RIGHT to LEFT, 4.0 s between the marks (3.6-4.4)"),
         (1.0, "to_right", "walk from LEFT to RIGHT, 2.0 s between the marks (1.8-2.2)"),
         (1.0, "to_left", "walk from RIGHT to LEFT, 2.0 s between the marks (1.8-2.2)")]
LIST_COLUMNS = ["file", "start", "person", "v_target_mps", "direction", "d_m", "frames", "duration_s", "fps", "max_gap_ms",
                "exposure_ms", "gain", "camera_lux_estimate", "rotate"]


class FrameSplitter:
    """Cuts an H.264 byte stream (Annex B) into frames. feed() returns a list of (frame bytes, is keyframe)."""

    def __init__(self):
        self.buf, self.frame, self.has_picture, self.key = b"", b"", False, False

    def feed(self, data):
        self.buf += data
        out = []
        while True:
            start = self.buf.find(b"\x00\x00\x01")
            if start < 0:
                break
            end = self.buf.find(b"\x00\x00\x01", start + 3)
            if end < 0:
                break
            if self.buf[end - 1] == 0:          # the next unit has the 4-byte start code 00 00 00 01
                end -= 1
            unit, self.buf = self.buf[:end], self.buf[end:]
            kind = unit[start + 3] & 31
            picture = kind in (1, 5)
            first_slice = picture and unit[start + 4] & 0x80        # first_mb_in_slice = 0
            if self.has_picture and (first_slice or kind in (6, 7, 8, 9)):
                out.append((self.frame, self.key))
                self.frame, self.has_picture, self.key = b"", False, False
            self.frame += unit
            self.has_picture |= picture
            self.key |= kind == 5
        return out


class Camera:
    """The running stream: numbered frames for recording, decoded pictures for the window."""

    def __init__(self, mode):
        self.lock = threading.Lock()
        self.count, self.gop, self.clip, self.picture, self.ended = 0, [], None, None, False
        self.preview = queue.Queue()
        self.meta, self.meta_text, self.meta_bytes = [], "", 0
        server = socket.create_server(("127.0.0.1", 0))
        self.port = server.getsockname()[1]
        cmd = (f"rm -f {META}; exec rpicam-vid -t 0 -n --inline --flush --mode {mode} --width 640 --height 480 "
               f"--framerate 30 --intra 15 --bitrate 3000000 --metadata {META} --metadata-format json -o -")
        self.p = subprocess.Popen(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "pi", cmd],
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        for target, args in ((self._read, ()), (self._serve, (server,)), (self._decode, ())):
            threading.Thread(target=target, args=args, daemon=True).start()

    def _read(self):
        splitter = FrameSplitter()
        while True:
            data = self.p.stdout.read1(65536)
            if not data:
                break
            self.preview.put(data)
            for frame, key in splitter.feed(data):
                with self.lock:
                    if key:
                        self.gop = []
                    self.gop.append((self.count, frame))
                    if self.clip is not None:
                        self.clip.append((self.count, frame))
                    self.count += 1
        self.ended = True
        self.preview.put(None)

    def _serve(self, server):
        """Hands the stream to OpenCV, which can only open files and addresses."""
        conn, _ = server.accept()
        try:
            while (data := self.preview.get()) is not None:
                conn.sendall(data)
        except OSError:
            pass
        conn.close()

    def _decode(self):
        cap = cv2.VideoCapture(f"tcp://127.0.0.1:{self.port}", cv2.CAP_FFMPEG)
        while True:
            ok, img = cap.read()
            if not ok:
                break
            self.picture = img

    def start_clip(self):
        with self.lock:
            self.clip = list(self.gop)          # from the last keyframe (up to 0.5 s earlier)

    def stop_clip(self):
        with self.lock:
            clip, self.clip = self.clip, None
        return clip

    def metadata(self, last):
        """Metadata of all frames up to number `last`. The Pi writes the file in blocks, so it can lag behind."""
        for _ in range(8):
            r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "pi",
                                f"tail -c +{self.meta_bytes + 1} {META}"], capture_output=True, stdin=subprocess.DEVNULL)
            self.meta_bytes += len(r.stdout)
            self.meta_text += r.stdout.decode("ascii", "replace")
            done = 0
            for m in re.finditer(r"\{.*?\n\}", self.meta_text, re.S):
                def get(key, text=m.group()):
                    return float(re.search(rf'"{key}": ([\d.]+)', text)[1])
                self.meta.append(dict(t=get("SensorTimestamp") / 1e9, wall=get("FrameWallClock") / 1e9,
                                      exposure_ms=get("ExposureTime") / 1000, gain=get("AnalogueGain"), lux=get("Lux")))
                done = m.end()
            self.meta_text = self.meta_text[done:]
            if len(self.meta) > last:
                break
            time.sleep(0.5)
        return self.meta

    def stop(self):
        subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "pi",
                        f"pkill -INT -f '^rpicam-vid.*{META}'; sleep 1; rm -f {META}"],
                       capture_output=True, stdin=subprocess.DEVNULL)
        self.p.kill()


def save(cam, clip, person, v, direction, rotate):
    """Write the clip, its frame table and its line in the list. Returns a short report."""
    folder = FOLDER / person / "OD-4"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{person}_od4_{v:g}mps_{direction}"
    new = folder / (name + ".part")
    new.write_bytes(b"".join(f for _, f in clip))
    numbers = [n for n, _ in clip]
    meta = cam.metadata(numbers[-1])
    known = [meta[n] for n in numbers if n < len(meta)]
    if len(known) < len(clip):
        (folder / (name + "_frames.csv")).unlink(missing_ok=True)
        new.replace(folder / (name + ".h264"))
        row = dict(file=name + ".h264", start=datetime.now().isoformat(timespec="seconds"), frames=len(clip))
        report = "VIDEO SAVED, BUT TIME STAMPS ARE MISSING: record this clip again"
    else:
        t = np.array([m["t"] for m in known])
        gaps = np.diff(t) * 1000
        with open(folder / (name + "_frames.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["frame", "time_s", "wall_clock", "exposure_ms", "gain", "camera_lux_estimate"])
            for i, m in enumerate(known):
                w.writerow([i, f"{m['t'] - t[0]:.4f}", datetime.fromtimestamp(m["wall"]).isoformat(timespec="milliseconds"),
                            round(m["exposure_ms"], 2), round(m["gain"], 2), round(m["lux"])])
        new.replace(folder / (name + ".h264"))
        mean = {k: float(np.mean([m[k] for m in known])) for k in ("exposure_ms", "gain", "lux")}
        row = dict(file=name + ".h264", start=datetime.fromtimestamp(known[0]["wall"]).isoformat(timespec="seconds"),
                   frames=len(clip), duration_s=round(t[-1] - t[0], 2), fps=round((len(t) - 1) / (t[-1] - t[0]), 2),
                   max_gap_ms=round(gaps.max(), 1), exposure_ms=round(mean["exposure_ms"], 2), gain=round(mean["gain"], 2),
                   camera_lux_estimate=round(mean["lux"]))
        report = f"saved: {row['duration_s']:.1f} s, {len(clip)} frames, {row['fps']:.1f} fps"
        if gaps.max() > 70:
            report += f", PICTURES MISSING (gap {gaps.max():.0f} ms): record again"
    row.update(person=person, v_target_mps=v, direction=direction, d_m=4, rotate=180 if rotate else 0)
    path = folder / f"videos_{person}_od4.csv"
    rows = []
    if path.exists():
        with open(path, newline="", encoding="utf-8") as f:
            rows = [r for r in csv.DictReader(f) if r["file"] != row["file"]]       # a repeated clip replaces its line
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, LIST_COLUMNS)
        w.writeheader()
        w.writerows(rows + [row])
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--rotate", action="store_true", help="the camera is mounted upside down (turns the window, not the file)")
    p.add_argument("--persons", nargs="+", default=["p1", "p2", "p3"])
    a = p.parse_args()

    plan = [(person, *c) for person in a.persons for c in CLIPS]
    exists = [(FOLDER / q / "OD-4" / f"{q}_od4_{v:g}mps_{d}.h264").exists() for q, v, d, _ in plan]
    i = exists.index(False) if False in exists else 0
    cam = Camera(MODES[sensor()])
    print("Starting the camera ...")
    began, recording, report = time.time(), None, "Person 1 = p1, person 2 = p2, person 3 = p3 as in OD-3"

    def draw(line=None):
        person, v, direction, text = plan[i]
        view = np.zeros((480 * 3 // 2 + 120, 960, 3), np.uint8)
        img = cam.picture
        img = cv2.rotate(img, cv2.ROTATE_180) if a.rotate else img
        view[:720] = cv2.resize(img, (960, 720))
        lines = [(f"{person}  clip {i % len(CLIPS) + 1}/{len(CLIPS)}  {v:g} m/s: {text}", (0, 255, 255)),
                 (line or report, (255, 255, 255)),
                 ("SPACE start/stop   n next   b back   q quit" +
                  ("   (already recorded, SPACE replaces it)" if exists[i] else ""), (170, 170, 170))]
        for k, (t, colour) in enumerate(lines):
            cv2.putText(view, t, (10, 752 + 36 * k), cv2.FONT_HERSHEY_SIMPLEX, 0.68, colour, 2 if k < 2 else 1, cv2.LINE_AA)
        if recording:
            cv2.circle(view, (30, 32), 14, (0, 0, 255), -1)
            cv2.putText(view, f"REC {time.time() - recording:.1f} s", (54, 42), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2,
                        cv2.LINE_AA)
        cv2.imshow(WINDOW, view)

    try:
        while True:
            if cam.ended or (cam.picture is None and time.time() - began > 25):
                print("The Pi stopped sending video. Check that the stream and the photo tool are closed.")
                break
            if cam.picture is None:
                time.sleep(0.05)
                continue
            draw()
            code = cv2.waitKey(15) & 0xFF
            key = chr(code).lower() if code != 255 else ""
            if key == "q" or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                break
            person, v, direction, _ = plan[i]
            limit = STILL_S if v == 0 else MAX_S
            if recording and (key == " " or time.time() - recording > limit):
                clip, recording = cam.stop_clip(), None
                threading.Thread(target=beep, args=(900, 250), daemon=True).start()
                draw("saving ...")
                cv2.waitKey(1)
                report = f"{person} {v:g} m/s {direction} " + save(cam, clip, person, v, direction, a.rotate)
                print(report)
                exists[i] = True
                if "again" not in report and i + 1 < len(plan):
                    i += 1
            elif key == " ":
                cam.start_clip()
                recording = time.time()
                threading.Thread(target=beep, args=(1500, 150), daemon=True).start()
            elif key in ("n", "b") and not recording:
                i = (i + (1 if key == "n" else -1)) % len(plan)
    finally:
        cv2.destroyAllWindows()
        cam.stop()
    print(f"{sum(exists)} of {len(plan)} clips recorded, in {FOLDER}")


if __name__ == "__main__":
    main()
