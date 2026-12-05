# Trained weights

| File | Model | Classes | Training data | Val / test mAP50-95 | Report |
|---|---|---|---|---|---|
| `raptor_yolo26s_round3.pt` (20 MB) | YOLO26s, round 3, best epoch 55 of 65, imgsz 640 | 0 person, 1 rc_car, 2 rover | `data/merged_v3`: 11 public datasets plus synthetic lower-body crops | 0.754 / 0.772 (round-3 split) | [`../results/round3_report.md`](../results/round3_report.md) |

This is the **current model** (provisional until the live demo, PLAN step 10). It is a copy of
`runs/yolo26s_round3/weights/best.pt`. SHA-256: `0163b59f0aa4ae21b2d39eb24c369dfb00d75f8263baf002e4b963b77cd5d152`.

**Use** (from `raptor-detection/`). To set up another computer, see [`../SETUP.md`](../SETUP.md): Python, PyTorch and
Ultralytics 8.4.220 are enough.
```powershell
python scripts/demo.py --weights weights/raptor_yolo26s_round3.pt              # webcam
python scripts/demo.py --weights weights/raptor_yolo26s_round3.pt --source video.mp4 --save
```
In Python: `YOLO("weights/raptor_yolo26s_round3.pt").predict(frame, conf=0.25)`.

**Why it is in Git:** Hüseyin decided on 2026-12-03 to keep the current best model in the repo, so teammates get it with
`git pull`. This is an exception to RULEBOOK rule 5 (weights go to the team Google Drive). The file is 20 MB, under the
50 MB limit. `*.pt` stays in `.gitignore`. Only this file is force-added (`git add -f`). Older rounds stay out of Git.
