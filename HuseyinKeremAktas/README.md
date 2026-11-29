# HuseyinKeremAktas

**Owner:** Hüseyin Kerem Aktaş
**Subsystem:** Target and Obstacle Detection (lead; detection task group with Ömer Furkan Dirier and Furkan Onur)
**Related requirements:** FR4.1 (search), FR4.2 (detect ≤ 2 s), FR4.3 (keep in FOV ≥ 90 %), FR4.4 (reacquire ≤ 3 s), FR3.2 (avoid obstacles)

## What this part does
Detects the designated target (a human, a mobile rover or an RC car, according to the project description) and the obstacles
in the camera image, and tracks the target across frames so the robot can follow it. Detection runs on the PC
(allowed by the instructor).

## How to run it
- First detection model: see [raptor-detection/PLAN.md](raptor-detection/PLAN.md). It covers environment setup, dataset
  download, merging, training (YOLO11s / YOLO26s), evaluation and a live tracking demo.

## Current status
- First test trainings on a first dataset done; YOLO fine-tuning researched.
- First 3-class model (person, rc_car, rover): PLAN.md steps 1–9 done. YOLO11s and YOLO26s trained and evaluated.
  **YOLO26s recommended** (val mAP50-95 0.731 vs 0.717, better for every class, both > 30 FPS). Full report:
  [raptor-detection/results/first_model_report.md](raptor-detection/results/first_model_report.md).
  Next: live detection + tracking demo (step 10) to confirm the choice; upload weights to Google Drive.

## Open problems
- Which target will actually be used (human, rover or RC car)? Ask the instructor.
- What the obstacles look like is not specified. This decides between a generic `obstacle` class and class-agnostic detection.
- Public datasets don't match our camera height or the real rover/RC car. Our own arena images are needed.
  The current scores are optimistic because val/test come from the same datasets (partly neighbouring video frames).

## Large files (Google Drive links)
- _Trained weights: link to be added after the first training._
