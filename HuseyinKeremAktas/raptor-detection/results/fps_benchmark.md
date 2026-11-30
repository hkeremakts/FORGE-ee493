# Live-pipeline speed (2026-11-30)

**Question:** how fast can detection + tracking run, and is there room for bigger models or inputs?
**Target:** 20–25 FPS is enough for RAPTOR (Hüseyin, 2026-11-30). The Raspberry Pi Camera v2 delivers at most 30 fps at
1080p (60 fps at 720p).

**Setup:**
- Hardware: laptop with an RTX 3060 Laptop GPU (6 GB) and an i7-11370H. Ultralytics 8.4.220, PyTorch 2.14.1.
- Each frame is already decoded in memory; camera capture and the Wi-Fi stream come on top.
- Steps per frame: letterbox → model → NMS → tracker, one frame per call, results copied to the CPU (as in the live loop).
- 300 frames on the GPU, 60 on the CPU (val images resized to the given frame size).

## 1. The tracker is the bottleneck, not the model

| YOLO26s (first model), 640 input | FPS |
|---|---|
| GPU, detection only | 93–107 |
| GPU + ByteTrack | 82–93 |
| **GPU + BoT-SORT (Ultralytics default), 1080p frames** | **19–20** |
| GPU + BoT-SORT, 720p frames | 30 |
| GPU + BoT-SORT, 360p frames | 41 |
| GPU + BoT-SORT with `gmc_method: none`, 1080p | 88 |

BoT-SORT's default camera-motion compensation (`gmc_method: sparseOptFlow`) estimates how the whole image moved
between two frames, on the CPU and on the full frame. On 1080p frames that costs about 40 ms per frame. The model
shrinks every frame to 640 px anyway, so 1080p input gives no accuracy, only cost.
**Recommendation:** stream 720p from the Pi (≈ 30 FPS with motion compensation, half the Wi-Fi bandwidth). Keep motion
compensation, because the robot turns during the search (FR4.1) and while following.

## 2. Bigger models and larger inputs (720p frames, BoT-SORT with motion compensation, FP16)

| Model | Input | Detection only | With tracker | Training batch on 6 GB* |
|---|---|---|---|---|
| YOLO26s | 640 | 95 | 29 | 16 (used) |
| YOLO26s | 960 | 77 | 27 | ~5 |
| YOLO26m | 640 | 92 | 28 | ~8 |
| YOLO26m | 960 | 58 | 24 | ~3 |
| YOLO26l | 640 | 68 | 26 | ~6 |
| YOLO26l | 960 | 48 | 24 | 1–2 |
| YOLO26l | 1280 | 33 | 20 | – |

\*Estimated from Ultralytics AutoBatch, which is conservative (it suggested 9 for YOLO26s at 640; 16 worked).

Every combination reaches 20–25 FPS. Motion compensation still costs about 23 ms per frame; running it on a
smaller copy of the frame would free more room.

## 3. CPU only (in case the detection PC has no NVIDIA GPU)

| YOLO26s | FPS | Val mAP50-95 (all / person / rc_car / rover) |
|---|---|---|
| 640, detection + ByteTrack | 16 | 0.731 / 0.655 / 0.712 / 0.825 |
| 480, detection + ByteTrack | 23 | 0.712 / 0.642 / 0.673 / 0.823 |
| 320, detection + ByteTrack | 37 | 0.665 / 0.590 / 0.590 / 0.814 |

On a CPU, 480 px is the compromise. OpenVINO export might be faster on Intel CPUs (not tested).

## Conclusions
- Speed is not a limit on a GPU laptop. Spend the headroom on accuracy, not FPS.
- Larger inputs (960) help small, distant RC cars and rovers (about 12 px tall at 5 m with 640, 18 px with 960).
  They do not help in low light; low-light gains come from exposure settings, low-light training data and augmentation.
- YOLO26m at 640 costs almost no FPS. Try it once the data is more diverse (more rover types, lower-body people).
