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
- **Round 1:** first 3-class model (person, rc_car, rover), PLAN.md steps 1–9. YOLO11s and YOLO26s trained and evaluated;
  YOLO26s chosen (val mAP50-95 0.731 vs 0.717, better for every class). Report:
  [raptor-detection/results/first_model_report.md](raptor-detection/results/first_model_report.md).
- **Round 2 (2026-12-01):** YOLO26s with F1TENTH RC cars added (low camera). Same images for both models:
  - rc_car mAP50-95 0.630 → 0.733 (val), 0.630 → 0.729 (test);
  - person and rover unchanged; same speed.
  
  **Current model: `runs/yolo26s_f1tenth_e65`.** Report:
  [raptor-detection/results/round2_report.md](raptor-detection/results/round2_report.md).
- **Speed:** the model is fast enough, but Ultralytics' default BoT-SORT tracker gives only about 19 FPS on 1080p frames. Use
  720p frames (about 30 FPS); 20–25 FPS is enough.
  [raptor-detection/results/fps_benchmark.md](raptor-detection/results/fps_benchmark.md).
- **Round 3 data built, not trained:** `data/merged_v3` adds a second rover type (Jackal), legs seen from a low camera and
  synthetic lower-body crops. See the rounds table in [raptor-detection/PLAN.md](raptor-detection/PLAN.md).
- **Next:**
  - round-3 training (waiting for my OK);
  - live detection + tracking demo (step 10);
  - upload the weights to Google Drive.

## Open problems
- Which target will actually be used (human, rover or RC car)? Ask the instructor.
- What the obstacles look like is not specified. This decides between a generic `obstacle` class and class-agnostic detection.
- **People seen only from the hips down:** with only the legs visible, the model finds about half of the people
  (`raptor-detection/scripts/eval_lowerbody.py`). Round 3 targets this.
- **Rover variety:** only RoboMaster and TurtleBot so far (Jackal comes in round 3). Photos of the real rover are needed.
- **Datasets vs our setup:** public datasets don't match our camera height or the real rover/RC car, so our own arena images
  are needed. The current scores are optimistic because val/test come from the same datasets (partly neighbouring video frames).
- **Roboflow limit:** the free account may download only 20 datasets per week from other workspaces until it is 30 days old.

## Large files (Google Drive links)
- _Trained weights (round 1 YOLO26s, round 2): to be uploaded to the team Google Drive; link will be added here._
