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

  In Git as `raptor-detection/weights/raptor_yolo26s_round3.pt` (kept for the Test Document). Report:
  [raptor-detection/results/round3_report.md](raptor-detection/results/round3_report.md).
- **Round 4 (2026-12-12):** focus on the lower half of people seen from ground level. Added InOutDoorPeople (people
  filmed from a mobile robot), 2,500 crops of COCO people with visible legs and 444 crops of InOutDoorPeople, cut as our
  low camera would see a person 0.4–1.8 m away (mostly legs up to the hips). Same images for both models:
  - person mAP50-95 0.614 → 0.658 (val), rc_car and rover unchanged; same speed;
  - lower-body test (unseen scenes): legs only 54.4 % → 59.4 %, hips + legs 76.0 % → 78.3 %;
  - new robot-view test: legs only 70.5 % → 88.0 %, hips + legs 87.6 % → 95.0 % (same dataset as part of the training).

  **Current model: `runs/yolo26s_round4`, in Git as `raptor-detection/weights/raptor_yolo26s_round4.pt`.** Report:
  [raptor-detection/results/round4_report.md](raptor-detection/results/round4_report.md).
- **Speed:** the model is fast enough, but Ultralytics' default BoT-SORT tracker gives only about 19 FPS on 1080p frames. Use
  720p frames (about 30 FPS); 20–25 FPS is enough.
  [raptor-detection/results/fps_benchmark.md](raptor-detection/results/fps_benchmark.md).
- **Test Document (2026-12-04):** object detection part written: procedure, device verification, empty test tables
  OD-1 to OD-7, analysis methods. Generator of this first version in [test_document/](test_document/).
  **Team version (plan):** [RAPTOR_Subsystem_Test_Documents.pdf](../documents/RAPTOR_Subsystem_Test_Documents.pdf)
  (all three subsystems; object detection on pages 26–39). It has the expected values and newer pass criteria, and names
  the round-3 model.
- **Our document v1 (2026-12-13), with results:**
  [test_document/RAPTOR_Test_Document_Object_Detection_v1.docx](test_document/RAPTOR_Test_Document_Object_Detection_v1.docx).
  Lighting test OD-2 removed for now, RC car test OD-8 added (90 photos, not recorded yet). Not in the team document yet.
- **Our document v4 (2026-12-15), current:**
  [report with empty result tables](test_document/RAPTOR_Test_Document_Object_Detection_v4.pdf) and, separately,
  [the filled tables](test_document/RAPTOR_Test_Tables_Object_Detection_v4.pdf).
- **Our document v3 (2026-12-15):**
  [test_document/RAPTOR_Test_Document_Object_Detection_v3.pdf](test_document/RAPTOR_Test_Document_Object_Detection_v3.pdf).
  Device checks done, discussion added, "mostly passed"; OD-2 done with 7 printed pictures (all found, 15 Dec).
- **Our document v2 (2026-12-15):**
  [test_document/RAPTOR_Test_Document_Object_Detection_v2.pdf](test_document/RAPTOR_Test_Document_Object_Detection_v2.pdf).
  All person tests for the round-4 model; RC car test is now OD-2 and is being repeated (empty table, plan: 30 photos at
  free positions); no CPU laptop; plan = photos taken. Criterion (d) fails (8 false persons in 56 person-free images).
  First OD-2 attempt in `data/test_photos/OD-2/attempt1`: rover found in 2 of 30 photos.
- **Module test (2026-12-12), in progress:** OD-1, OD-3 and OD-4 recorded, OD-5 half done. Photos, videos and lists:
  [raptor-detection/data/test_photos/](raptor-detection/data/test_photos/). The deviations from the plan are in
  [LOG.md](LOG.md). **Filled tables:**
  [raptor-detection/results/module_test/tables.md](raptor-detection/results/module_test/tables.md) (recall 100 % except at
  about half hidden: 67 %; labels still need the second annotator).
  - Evaluate again: `python scripts/eval_module_test.py`, then `python scripts/module_test_tables.py`.
  - RC car (OD-2) and person-free scenes (OD-6): `python scripts/eval_rover_photos.py` (photos in `data/test_photos/OD-2`,
    `OD-6`). With the camera on the Pi 3 (Ethernet cable): add `--pi pi3` to the photo tools. The guided 90-photo plan
    (`quick_photos.py --car`, `eval_module_test.py --car`) belongs to the old OD-8 plan and is not used.
  - Photos: `python scripts/quick_photos.py --rotate`. Walking clips: `python scripts/od4_video.py --rotate`.
  - The `.h264` clips are stored upside down, rotate them by 180° when reading.
- **Next:**
  - criterion (d): new person-free photos to check τ = 0.50 for persons; train with photos of our rover;
  - give the new Test Document version to the team;
  - live detection + tracking demo (step 10) with the round-4 model;
  - our own Pi-camera recordings at robot height (independent test set), see the rounds table in
    [raptor-detection/PLAN.md](raptor-detection/PLAN.md);
  - tell the team that the current weights are now in Git (exception to RULEBOOK rule 5).

## Open problems
- Which target will actually be used (human, rover or RC car)? Ask the instructor.
- What the obstacles look like is not specified. This decides between a generic `obstacle` class and class-agnostic detection.
- **People seen only from the knees down:** with only the shins and feet visible, the model still finds only about half of
  the people in unseen scenes (`raptor-detection/scripts/eval_lowerbody.py`). Round 3 helped for hips + legs, hardly for
  legs only. Round 4: legs only 59 % on unseen eye-height scenes, 88 % on the robot-view test.
- **Rover variety:** RoboMaster, TurtleBot and Jackal so far. Photos of the real rover are needed.
- **Datasets vs our setup:** public datasets don't match our camera height or the real rover/RC car, so our own arena images
  are needed. The current scores are optimistic because val/test come from the same datasets (partly neighbouring video frames).
- **Roboflow limit:** the free account may download only 20 datasets per week from other workspaces until it is 30 days old.

## Large files (Google Drive links)
- **Current model (round 4) and the round-3 model are in Git:** [raptor-detection/weights/](raptor-detection/weights/)
  (20 MB, exception to RULEBOOK rule 5; see [raptor-detection/weights/README.md](raptor-detection/weights/README.md)).
- **Module test photos and videos are in Git** (63 MB, exception to RULEBOOK rule 5). The rest of `raptor-detection/data/` is
  ignored, so new test photos must be added with `git add -f raptor-detection/data/test_photos`.
- _Older weights (round 1 YOLO11s/YOLO26s, round 2): only on my laptop; Google Drive link to be added here if needed._
