# HuseyinKeremAktas

**Owner:** Hüseyin Kerem Aktaş
**Subsystem:** Target and Obstacle Detection (lead; detection task group with Ömer Furkan Dirier and Furkan Onur)
**Related requirements:** FR4.1 (search), FR4.2 (detect ≤ 2 s), FR4.3 (keep in FOV ≥ 90 %), FR4.4 (reacquire ≤ 3 s), FR3.2 (avoid obstacles)

## What this part does
Detects the designated target (a human, a mobile rover or an RC car, according to the project description) and the obstacles
in the camera image, and tracks the target across frames so the robot can follow it. Detection runs on the PC
(allowed by the instructor).

## How to run it
- **Run the trained model on any computer (detection + tracking):**
  [raptor-detection/SETUP.md](raptor-detection/SETUP.md). You need only Python, PyTorch and Ultralytics. The model file is
  in the repo.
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

  Report: [raptor-detection/results/round2_report.md](raptor-detection/results/round2_report.md).
- **Round 3 (2026-12-02):** YOLO26s with a second rover type (Jackal), legs seen from a low camera and synthetic lower-body
  crops added. Same images for both models (mAP50-95, val):
  - person 0.602 → 0.685, rover 0.766 → 0.840, rc_car unchanged; same speed;
  - lower-body test: hips + legs 71.4 % → 76.0 %, but legs only just 52.5 % → 54.4 %.

  **Current model: `runs/yolo26s_round3`, in Git as `raptor-detection/weights/raptor_yolo26s_round3.pt`.** Report:
  [raptor-detection/results/round3_report.md](raptor-detection/results/round3_report.md).
- **Round 4 data (2026-12-12), training not started:** focus on the lower half of people seen from ground level.
  Added InOutDoorPeople (people filmed from a mobile robot), 2,500 crops of COCO people with visible legs and 444 crops of
  InOutDoorPeople, cut as our low camera would see a person 0.4–1.8 m away (mostly legs up to the hips). 19,659 train
  images (round 3: 15,869). Search and choices: [raptor-detection/results/dataset_search_2026-11-30.md](raptor-detection/results/dataset_search_2026-11-30.md)
  (third search).
- **Speed:** the model is fast enough, but Ultralytics' default BoT-SORT tracker gives only about 19 FPS on 1080p frames. Use
  720p frames (about 30 FPS); 20–25 FPS is enough.
  [raptor-detection/results/fps_benchmark.md](raptor-detection/results/fps_benchmark.md).
- **Test Document (2026-12-04):** object detection part written: procedure, device verification, empty test tables
  OD-1 to OD-7, analysis methods. Document in [../documents/](../documents/); generator in [test_document/](test_document/).
- **Next:**
  - fill in the expected recall values in the Test Document; measure `h_cam`; write the evaluation script for the
    test images;
  - run the object detection tests for the Module Test Demo;
  - train round 4 (about 6 h) and compare it with round 3, including the new robot-view lower-body test;
  - live detection + tracking demo (step 10) with the better model;
  - our own Pi-camera recordings at robot height (independent test set), see the rounds table in
    [raptor-detection/PLAN.md](raptor-detection/PLAN.md);
  - tell the team that the current weights are now in Git (exception to RULEBOOK rule 5).

## Open problems
- Which target will actually be used (human, rover or RC car)? Ask the instructor.
- What the obstacles look like is not specified. This decides between a generic `obstacle` class and class-agnostic detection.
- **People seen only from the knees down:** with only the shins and feet visible, the model still finds only about half of
  the people in unseen scenes (`raptor-detection/scripts/eval_lowerbody.py`). Round 3 helped for hips + legs, hardly for
  legs only. Round 4 adds more varied leg views (training pending).
- **Rover variety:** RoboMaster, TurtleBot and Jackal so far. Photos of the real rover are needed.
- **Datasets vs our setup:** public datasets don't match our camera height or the real rover/RC car, so our own arena images
  are needed. The current scores are optimistic because val/test come from the same datasets (partly neighbouring video frames).
- **Roboflow limit:** the free account may download only 20 datasets per week from other workspaces until it is 30 days old.

## Large files (Google Drive links)
- **Current model (round 3) is in Git:** [raptor-detection/weights/raptor_yolo26s_round3.pt](raptor-detection/weights/)
  (20 MB, exception to RULEBOOK rule 5; see [raptor-detection/weights/README.md](raptor-detection/weights/README.md)).
- _Older weights (round 1 YOLO11s/YOLO26s, round 2): only on my laptop; Google Drive link to be added here if needed._
