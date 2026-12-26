"""Take the still photos of the object detection module test (OD-1, OD-2, OD-3, OD-5, OD-6) with the robot camera.

Follows documents/RAPTOR_Subsystem_Test_Documents.pdf, pages 26-39. Runs on the laptop. A window says which photo comes
next; the Pi takes it (rpicam-still, full-view mode, 640x480, JPEG 93) and the photo, its metadata and one line in
test_log.csv are saved in data/module_test/<session>/ (not in Git: the photos show people). Photos that already exist
are skipped, so a run can be stopped and continued. The detector is NOT run here on purpose: repeating a photo because
the model missed the person would falsify the recall. OD-4 (walking) needs video and is not covered.

Usage (SSH name `pi`, see scripts/pi_address.py; the live stream must be stopped):
    python scripts/od_capture.py check                                  # one photo + centre line, device check V1
    python scripts/od_capture.py OD-1 --d 4 --lux 450                   # 3 persons, 3 bearings, 3 orientations at 4 m
    python scripts/od_capture.py OD-1 --persons p1 --delay 10           # alone: 10 s to walk to the mark
    python scripts/od_capture.py OD-2 --levels 100 --lux 104
    python scripts/od_capture.py OD-3 | OD-5 | OD-6
    python scripts/od_capture.py check --pi pi3                         # the Pi 3 with the old camera programs
Keys in the window: SPACE = take / keep, r = repeat the photo, s = skip, q = quit.
"""
import argparse
import csv
import io
import json
import subprocess
import sys
import tarfile
import time
from datetime import date, datetime

import cv2
import numpy as np
from PIL import Image

from common import ROOT

MODES = {"imx219": "1640:1232:10:P", "ov5647": "1296:972:10:P"}      # full-view modes, Table OD-A
OLD_MODES = {"imx219": 4, "ov5647": 4, "imx477": 3}    # full-view modes of raspistill / raspivid (Pi 3, Raspbian 10)
HFOV = {"imx219": 62.2, "ov5647": 53.5}
ORIENTATIONS = ["front", "side", "back"]
COLUMNS = ["file", "test", "d_m", "theta_deg", "E_lux", "o_pct", "v_mps", "k", "person", "orientation",
           "exposure_ms", "gain", "notes", "time", "camera_lux_estimate"]
OD5 = {"one": (1, "one person at 4 m"), "two_apart": (2, "two persons, 0.5 m apart, at 4 m"),
       "two_overlap": (2, "two persons, second 1 m behind, 30-50 % hidden"),
       "three_apart": (3, "three persons at x = -0.8, 0, +0.8 m"),
       "three_overlap": (3, "three persons, staggered and overlapping")}
OD6 = {"empty": "empty room", "obstacles": "arena with boxes, chairs, cones", "robots": "TurtleBot, RC car or rover",
       "clutter": "coats on chairs, backpacks"}
WINDOW = "OD module test"


def plan(a):
    """List of (file name without extension, log fields, instruction)."""
    out = []
    if a.test == "OD-1":
        for d in a.d:
            for t in a.theta:
                for p in a.persons:
                    for o in ORIENTATIONS:
                        out.append((f"OD1_d{d}_t{t:+d}_{p}_{o}", dict(d_m=d, theta_deg=t, o_pct=0, v_mps=0, k=1, person=p,
                                    orientation=o), f"{p}: mark {d} m, {t:+d} deg, {o.upper()} to the camera"))
    elif a.test == "OD-2":
        for e in a.levels or [100, 300, 600, 1000]:
            for p in a.persons:
                for o in ORIENTATIONS:
                    out.append((f"OD2_E{e}_{p}_{o}", dict(d_m=4, theta_deg=0, o_pct=0, v_mps=0, k=1, person=p, orientation=o,
                                notes=f"target {e} lux"), f"{p}: {e} lux, mark 4 m, 0 deg, {o.upper()}"))
    elif a.test == "OD-3":
        for p in a.persons:
            for o in ORIENTATIONS:
                for h in a.levels or [0, 25, 50, 75]:
                    out.append((f"OD3_o{h}_{p}_{o}", dict(d_m=4, theta_deg=0, o_pct=h, v_mps=0, k=1, person=p,
                                orientation=o), f"{p}: 4 m, {h} % of the width behind the board, {o.upper()}"))
    elif a.test == "OD-5":
        for name, (k, text) in OD5.items():
            for s in (1, 2):
                for o in ORIENTATIONS:
                    out.append((f"OD5_{name}_s{s}_{o}", dict(d_m=4, theta_deg=0, o_pct="", v_mps=0, k=k, person="",
                                orientation=o, notes=f"{name}, position set {s}"), f"{text}; position set {s}; {o.upper()}"))
    elif a.test == "OD-6":
        for name, text in OD6.items():
            for i in range(1, 11):
                out.append((f"OD6_{name}_{i:02d}", dict(k=0, notes=text),
                            f"{text}, view {i} of 10. Turn the robot. NO person in view"))
    return out


def camera(host="pi"):
    """Find the camera of a Pi. Returns (sensor name, full-view mode, old): old = the Pi has raspistill, not rpicam."""
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", host,
                        "if command -v rpicam-hello >/dev/null; then pgrep -x rpicam-vid >/dev/null && echo BUSY; "
                        "rpicam-hello --list-cameras 2>&1; else echo OLD; pgrep -x raspivid >/dev/null && echo BUSY; "
                        "raspistill -n -t 300 -w 640 -h 480 -o - 2>/dev/null | grep -a -o -m1 'RP_[a-z0-9]*'; fi"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if "BUSY" in r.stdout:
        sys.exit("The live stream is using the camera. Stop it first (Ctrl+C in the stream window).")
    old = r.stdout.startswith("OLD")
    modes = OLD_MODES if old else MODES
    found = [s for s in modes if s in r.stdout]
    if not found:
        sys.exit(f"No known camera on {host} (or no connection; for `pi` try scripts/pi_address.py). A camera is only found "
                 "if it was connected before the Pi was turned on.\n" + r.stdout + r.stderr)
    return found[0], modes[found[0]], old


def sensor():
    return camera()[0]


def shoot_old(mode, host):
    """shoot() for a Pi with raspistill. The exposure time comes from the JPEG header; the gain is not known."""
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", host,
                        f"raspistill -n -t 1500 -md {mode} -w 640 -h 480 -q 93 -o -"],
                       capture_output=True, stdin=subprocess.DEVNULL)
    if not r.stdout:
        raise RuntimeError("no photo: " + r.stderr.decode(errors="replace").strip()[-300:])
    exif = Image.open(io.BytesIO(r.stdout)).getexif().get_ifd(0x8769)
    return r.stdout, {"ExposureTime": float(exif.get(33434, 0)) * 1e6, "ISO": exif.get(34855)}


def shoot(mode, host="pi", old=False):
    """Take one photo on the Pi. Returns (jpeg bytes, metadata dict)."""
    if old:
        return shoot_old(mode, host)
    cmd = (f"d=$(mktemp -d) && cd $d && rpicam-still -n -t 1000 --mode {mode} --width 640 --height 480 -q 93 "
           "--metadata m.json -o i.jpg >log 2>&1 && tar c i.jpg m.json || tail -3 log >&2; rm -rf $d")
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", host, cmd], capture_output=True,
                       stdin=subprocess.DEVNULL)
    if not r.stdout:
        raise RuntimeError("no photo: " + r.stderr.decode(errors="replace").strip()[-300:])
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as t:
        return t.extractfile("i.jpg").read(), json.load(t.extractfile("m.json"))


def beep(f, ms):
    try:
        import winsound
        winsound.Beep(f, ms)
    except Exception:
        pass


def show(img, lines, wait=0):
    """Photo (or black) with text lines below it. Returns the pressed key."""
    view = np.zeros((480 + 34 * len(lines) + 12, 960, 3), np.uint8)
    view[:480, 160:800] = img if img is not None else 30
    for i, t in enumerate(lines):
        cv2.putText(view, t, (12, 480 + 30 + 34 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.72, (255, 255, 255) if i else (0, 255, 255),
                    2, cv2.LINE_AA)
    cv2.imshow(WINDOW, view)
    return cv2.waitKey(wait) & 0xFF


def ask(img, lines, keys):
    while True:
        k = show(img, lines, 200)
        if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
            return "q"
        if k != 255 and chr(k).lower() in keys:
            return chr(k).lower()


def log(folder, row):
    path = folder / "test_log.csv"
    rows = []
    if path.exists():
        with open(path, newline="", encoding="utf-8") as f:
            rows = [r for r in csv.DictReader(f) if r["file"] != row["file"]]       # a repeated photo replaces its line
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNS)
        w.writeheader()
        w.writerows(rows + [row])


def check(mode, cam, folder, host, old):
    jpeg, meta = shoot(mode, host, old)
    img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), 1)
    (folder / "check.jpg").write_bytes(jpeg)
    h, w = img.shape[:2]
    cv2.line(img, (w // 2, 0), (w // 2, h), (0, 255, 255), 1)
    cv2.line(img, (0, h // 2), (w, h // 2), (0, 255, 255), 1)
    gain = f", gain {meta['AnalogueGain']:.1f}" if "AnalogueGain" in meta else ""
    board = (f"the picture must be {2 * np.tan(np.radians(HFOV[cam] / 2)):.2f} m wide (+-0.04 m)" if cam in HFOV
             else "measure the width, it depends on the lens")
    lines = [f"V1: {cam}, {w} x {h} px, exposure {meta['ExposureTime'] / 1000:.0f} ms{gain}",
             f"(a) board at 1.00 m: {board}",
             "(b) marker at 3 m on the axis must be on the vertical line (+-5 px)", "any key = close"]
    print("\n".join(lines[:3]))
    show(img, lines)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("test", choices=["check", "OD-1", "OD-2", "OD-3", "OD-5", "OD-6"])
    p.add_argument("--session", default=str(date.today()), help="folder name, default: today")
    p.add_argument("--persons", nargs="+", default=["p1", "p2", "p3"])
    p.add_argument("--d", nargs="+", type=int, default=[1, 2, 3, 4, 5, 6], help="OD-1 distances in m")
    p.add_argument("--theta", nargs="+", type=int, default=[-25, 0, 25], help="OD-1 bearings in degrees")
    p.add_argument("--levels", nargs="+", type=int, help="OD-2 lux levels or OD-3 hidden widths in %%")
    p.add_argument("--lux", default="", help="measured illuminance, written to the log for every photo of this run")
    p.add_argument("--delay", type=int, default=0, help="seconds to walk to the mark after pressing SPACE")
    p.add_argument("--pi", default="pi", help="SSH name of the Pi with the camera: pi (default) or pi3")
    a = p.parse_args()

    folder = ROOT / "data" / "module_test" / a.session
    folder.mkdir(parents=True, exist_ok=True)
    cam, mode, old = camera(a.pi)
    if a.test == "check":
        return check(mode, cam, folder, a.pi, old)

    todo = plan(a)
    done = taken = 0
    for i, (name, fields, text) in enumerate(todo, 1):
        path = folder / f"{name}.jpg"
        if path.exists():
            done += 1
            continue
        head = f"{a.test}  {i}/{len(todo)}  {text}"
        key = ask(None, [head, "SPACE = take photo   s = skip   q = quit"], " sq")
        while key in " r":
            for s in range(a.delay, 0, -1):
                show(None, [head, f"photo in {s} s"], 1)
                beep(900, 80)
                cv2.waitKey(900)
            show(None, [head, "taking the photo, stand still ..."], 50)
            try:
                jpeg, meta = shoot(mode, a.pi, old)
            except Exception as e:
                key = ask(None, [head, str(e)[:80], "r = try again   s = skip   q = quit"], "rsq")
                continue
            beep(1500, 250)
            img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), 1)
            key = ask(img, [head, "Sharp? Person where expected?   SPACE = keep   r = repeat   s = skip   q = quit"], " rsq")
            if key == " ":
                path.write_bytes(jpeg)
                path.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
                log(folder, {"test": a.test, "file": path.name, "E_lux": a.lux, **fields,
                             "exposure_ms": round(meta["ExposureTime"] / 1000, 2), "gain": round(meta["AnalogueGain"], 2) if "AnalogueGain" in meta else "",
                             "time": datetime.now().isoformat(timespec="seconds"),
                             "camera_lux_estimate": round(meta["Lux"]) if "Lux" in meta else ""})
                taken += 1
                break
        if key == "q":
            break
    cv2.destroyAllWindows()
    print(f"{taken} photos taken, {done} were already there, {len(todo)} in this plan. Folder: {folder}")


if __name__ == "__main__":
    main()
