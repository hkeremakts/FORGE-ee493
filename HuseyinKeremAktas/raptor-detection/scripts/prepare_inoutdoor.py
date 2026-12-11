"""Convert the Freiburg InOutDoorPeople dataset into a person dataset in the Roboflow layout.

InOutDoorPeople (Mees, Eitel, Burgard, IROS 2016, https://adaptivefusion.cs.uni-freiburg.de/): a Kinect v2 on a
mobile robot (camera at roughly 1 m) drives from indoors to outdoors among walking people. 8,305 annotated frames
in 4 video sequences, every person boxed (class `person`). Licence: research use only, no commercial use.
It is the only public RGB set we found that shows people from a robot's camera, often from behind.

Download (no account needed). Only two members of the 29 GB zip are needed; the server allows range requests,
so a remote-zip reader can fetch them alone:
    InOutDoorPeopleRGBD/ImagesQhd.tar.gz     5.2 GB, RGB frames at 960x540
    InOutDoorPeopleRGBD/Annotations.tar.gz   0.4 MB, one VOC-style .yml per frame (coordinates at 1920x1080)
    InOutDoorPeopleRGBD/ImageSets.tar.gz     frame lists of the 4 sequences (seq0..seq3)
Unpack Annotations and ImageSets next to ImagesQhd.tar.gz (ImagesQhd.tar.gz stays packed; this script reads it).

What this script does:
- Splits by SEQUENCE, so val/test show other scenes and other people than train (neighbouring video frames would
  otherwise leak): train = seq0 (midday) + seq2 (dusk), val = seq3 (dusk), test = seq1 (midday).
- Keeps every n-th frame (consecutive frames are almost identical).
- Cuts the 16:9 frames to a centred 4:3 window (720x540), the aspect ratio of our Pi camera stream (640x480).
  This also narrows the Kinect's 84 deg field of view to about 68 deg, closer to the Pi camera v2 (62 deg).
  Boxes are clipped to the window; boxes with less than 15 % of their width left inside are dropped.

Output: data/raw/person_inoutdoor/{train,valid,test}/{images,labels} + data.yaml (names: [person])

Usage:
    python scripts/prepare_inoutdoor.py --src data/raw/candidates/inoutdoor_people/InOutDoorPeopleRGBD
"""
import argparse
import re
import tarfile
from pathlib import Path

import cv2
import numpy as np
import yaml

from common import RAW_DIR

SPLITS = {"train": [0, 2], "valid": [3], "test": [1]}
STEP = {"train": 5, "valid": 4, "test": 6}
ANN_W, ANN_H = 1920, 1080  # annotation coordinates
MIN_VISIBLE = 0.15
BOX_RE = re.compile(r"xmax: '(\d+)', xmin: '(\d+)', ymax: '(\d+)', ymin: '(\d+)'")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--src", required=True, help="folder with ImagesQhd.tar.gz, Annotations/ and ImageSets/")
    p.add_argument("--name", default="person_inoutdoor")
    args = p.parse_args()
    src, out = Path(args.src), RAW_DIR / args.name

    split_of = {}
    for split, seqs in SPLITS.items():
        for s in seqs:
            frames = (src / "ImageSets" / f"seq{s}.txt").read_text().split()
            for f in frames[::STEP[split]]:
                split_of[f] = split
    print(f"selected {len(split_of)} frames:",
          {s: sum(v == s for v in split_of.values()) for s in SPLITS})
    for s in SPLITS:
        (out / s / "images").mkdir(parents=True, exist_ok=True)
        (out / s / "labels").mkdir(parents=True, exist_ok=True)

    done = 0
    with tarfile.open(src / "ImagesQhd.tar.gz", "r|gz") as tar:  # stream: no need to unpack 5 GB
        for m in tar:
            stem = Path(m.name).stem
            if not m.isfile() or stem not in split_of:
                continue
            split = split_of[stem]
            img = cv2.imdecode(np.frombuffer(tar.extractfile(m).read(), np.uint8), cv2.IMREAD_COLOR)
            H, W = img.shape[:2]
            wn = round(H * 4 / 3)
            left = (W - wn) // 2
            img = img[:, left:left + wn]
            sx, sy = W / ANN_W, H / ANN_H
            lines = []
            ann = (src / "Annotations" / f"{stem}.yml").read_text(encoding="utf-8")
            for xmax, xmin, ymax, ymin in (map(int, b) for b in BOX_RE.findall(ann)):
                x0, x1 = xmin * sx - left, xmax * sx - left
                y0, y1 = max(0.0, ymin * sy), min(float(H), ymax * sy)
                cx0, cx1 = max(0.0, x0), min(float(wn), x1)
                if cx1 - cx0 < MIN_VISIBLE * (x1 - x0) or cx1 - cx0 < 4 or y1 - y0 < 4:
                    continue
                lines.append(f"0 {(cx0 + cx1) / 2 / wn:.6f} {(y0 + y1) / 2 / H:.6f} "
                             f"{(cx1 - cx0) / wn:.6f} {(y1 - y0) / H:.6f}")
            cv2.imwrite(str(out / split / "images" / f"{stem}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
            (out / split / "labels" / f"{stem}.txt").write_text("\n".join(lines), encoding="utf-8")
            done += 1
            if done % 500 == 0:
                print(done, "frames", flush=True)

    with open(out / "data.yaml", "w", encoding="utf-8") as f:
        yaml.safe_dump({"names": ["person"], "nc": 1}, f)
    missing = len(split_of) - done
    print(f"Done: {done} frames -> {out}" + (f" ({missing} listed frames not found in the archive)" if missing else ""))


if __name__ == "__main__":
    main()
