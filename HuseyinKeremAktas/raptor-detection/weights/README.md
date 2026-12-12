# Trained weights

| File | Model | Classes | Training data | mAP50-95 (same images, round-4 val) | Report |
|---|---|---|---|---|---|
| **`raptor_yolo26s_round4.pt`** (20 MB), **current model** | YOLO26s, round 4, best epoch 54 of 65, imgsz 640 | 0 person, 1 rc_car, 2 rover | `data/merged_v4`: round-3 data plus InOutDoorPeople (robot camera) and low-camera lower-body crops | 0.744 (person 0.658) | [`../results/round4_report.md`](../results/round4_report.md) |
| `raptor_yolo26s_round3.pt` (20 MB) | YOLO26s, round 3, best epoch 55 of 65, imgsz 640 | same | `data/merged_v3`: 11 public datasets plus synthetic lower-body crops | 0.731 (person 0.614) | [`../results/round3_report.md`](../results/round3_report.md) |

- **Use round 4** (provisional until the live demo, PLAN step 10). It finds people seen only from the hips or knees down
  more often (lower-body test, legs only: 59 % vs 54 %), and is equal for rc_car and rover.
- **Round 3 stays** because the Test Document and Ömer's first hardware test (2026-12-03) name this exact file and its
  SHA-256.

| File | Copy of | SHA-256 |
|---|---|---|
| `raptor_yolo26s_round4.pt` | `runs/yolo26s_round4/weights/best.pt` | `e4deb8790cc0efea1db914aedf883d23a30a3023791a78c17aa142d0096f449f` |
| `raptor_yolo26s_round3.pt` | `runs/yolo26s_round3/weights/best.pt` | `0163b59f0aa4ae21b2d39eb24c369dfb00d75f8263baf002e4b963b77cd5d152` |

**Use** (from `raptor-detection/`). To set up another computer, see [`../SETUP.md`](../SETUP.md): Python, PyTorch and
Ultralytics 8.4.220 are enough.
```powershell
python scripts/demo.py --weights weights/raptor_yolo26s_round4.pt              # webcam
python scripts/demo.py --weights weights/raptor_yolo26s_round4.pt --source video.mp4 --save
```
In Python: `YOLO("weights/raptor_yolo26s_round4.pt").predict(frame, conf=0.25)`.

**Why weights are in Git:** Hüseyin decided on 2026-12-03 to keep the current best model in the repo, so teammates get it
with `git pull`, and on 2026-12-12 to keep the round-3 file next to round 4 for the Test Document. This is an exception to
RULEBOOK rule 5 (weights go to the team Google Drive). Each file is 20 MB, under the 50 MB limit. `*.pt` stays in
`.gitignore`. Only these files are force-added (`git add -f`, one file at a time). Older rounds stay out of Git.
