# HuseyinKeremAktas – Work Log

Newest entry at the top. Format is defined in [RULEBOOK.md](../RULEBOOK.md).

### 2026-11-30 – First detection model trained and evaluated (PLAN.md steps 7–9)
- **What I did:** Trained YOLO11s and YOLO26s overnight on the merged 3-class dataset (person, rc_car, rover) with
  identical settings (100 epochs, patience 20, batch 16, imgsz 640, seed 0, default augmentation) on my RTX 3060 Laptop.
  Neither run stopped early (YOLO11s 4.6 h, YOLO26s 5.4 h). Evaluated both with `scripts/evaluate.py` on the val split
  (PLAN default) and on the test split. Wrote the full report `raptor-detection/results/first_model_report.md` with
  figures in `raptor-detection/results/figures/`. FR4.2, FR4.3, FR4.4.
- **Decisions:**
  - **Decision (provisional, to be confirmed in the step 10 live demo):** use YOLO26s. **Alternatives considered:**
    YOLO11s. **Reason:** higher val mAP50-95 for every class (person 0.655 vs 0.638, rc_car 0.712 vs 0.688, rover
    0.825 vs 0.823) and ahead in all 100 epochs; on the test split equal or better (0.751 vs 0.747); same speed, both
    far above 30 FPS. The margin is small, so the real camera test decides.
  - **Decision:** Also evaluate on the test split. **Alternatives considered:** val only (PLAN default).
    **Reason:** val was used to choose `best.pt`; the test split was never seen during training and contains no COCO
    crowds, so it is a second check.
  - **Decision:** Commit small result figures and per-epoch CSVs (about 1.2 MB) under `results/figures/`.
    **Alternatives considered:** only the comparison tables. **Reason:** the team can read the curves without `runs/`.
    Weights and `runs/` stay out of Git.
- **Results / measurements:**
  - Val (2,208 images), mAP50-95 / mAP50: YOLO11s 0.717 / 0.931, YOLO26s 0.731 / 0.939.
    Per class (mAP50-95), YOLO26s: person 0.655, rc_car 0.712, rover 0.825.
  - Test (899 images), mAP50-95: YOLO11s 0.747, YOLO26s 0.751 (person 0.740, rc_car 0.699, rover 0.816).
  - Speed: 57–78 FPS single-image incl. image loading (about 3.3 ms pure inference) for both models.
  - Curves: both models were within 0.01 of their best by epoch 48–49. Val loss flat from about epoch 60, no rise, so
    no harmful overfitting. Train loss kept falling (growing gap). Mosaic-off (epochs 91–100) dropped the train loss
    but gave no val gain.
  - Confusion matrix (YOLO26s, val): classes almost never mixed up. Missed: person 6 %, rc_car 2 %. Most false alarms
    are `person`, partly real but unlabelled people.
- **Problems / open questions:**
  - Scores are optimistic: val/test come from the same datasets, partly neighbouring video frames (rover is 75 %
    RoboMaster frames, precision ≈ 1.0). No dataset matches our arena or camera height.
  - Person is the weakest class on val because of COCO crowds and small people. It is 0.74 on test (no COCO).
  - My earlier per-class check on the CPU during training was stopped (the PC ran out of RAM: 15.7 GB, training used
    about 12 GB). Training was not affected.
- **Next steps:** Step 10 live demo with YOLO26s (longer BoT-SORT `track_buffer`, about 90 frames, for FR4.4); upload
  both `best.pt` to the team Google Drive and link them in README; own arena images as an independent test set;
  about 60 epochs for future runs.

### 2026-11-29 – Detection dataset built, smoke test passed (PLAN.md steps 1–6)
- **What I did:** Ran `raptor-detection/PLAN.md` steps 1–6 on my Windows PC (RTX 3060 Laptop, 6 GB) with Claude Code.
  Fixed three script bugs first: `merge_datasets.py` ignored `map:` keys that YAML reads as numbers (e.g. `0`) and gave no
  warning for typos; it did not clip boxes outside the image (Ultralytics drops such images); `train.py` printed the wrong
  weights path when a run name already existed. Set up the venv (Python 3.12, torch 2.14.1+cu126, Ultralytics 8.4.220,
  Roboflow 1.7.4), downloaded all 7 datasets, checked every dataset's classes on contact sheets, wrote the class mapping
  explicitly into `config/datasets.yaml`, merged, added person pseudo-labels and ran the smoke test. FR4.2, FR4.3, FR4.4.
- **Decisions:**
  - **Decision:** Explicit class mapping for every dataset, checked on images. **Alternatives considered:** the keyword guess
    in `merge_datasets.py`. **Reason:** names are not self-explanatory: RoboMaster's only class is `0`, and
    `rover_turtlebot_liam` also contains labelled `person` and `chair` classes.
  - **Decision:** `rover_turtlebot_liam`: `a-person-` → person, `b-chair-` dropped, `has_person_labels: true`.
    **Alternatives considered:** dropping its person class; keeping chair. **Reason:** its people are labelled correctly
    (more person data, no duplicate pseudo-labels); chair is not one of our classes yet (maybe an obstacle class later).
  - **Decision:** Cap `rover_robomaster` at 3,000 training images. **Alternatives considered:** no cap (16,368 images).
    **Reason:** the 16,368 are 3× augmented video frames; uncapped, rover would have ~17k boxes vs ~5.4k rc_car.
  - **Decision:** Pin the Roboflow versions that "latest" resolved to (Cranfield v10, TurtleBot2 v3, Liam v5).
    **Alternatives considered:** keep "latest". **Reason:** reproducible re-downloads.
  - **Decision:** Keep pseudo-label confidence at 0.5. **Alternatives considered:** 0.6. **Reason:** about 2–3 doubtful boxes
    out of ~25 on a check sheet; a higher threshold would also drop real people.
  - **Decision:** Ultralytics default augmentation for both baseline runs. **Alternatives considered:** adding motion blur,
    small rotation, stronger scaling now. **Reason:** YOLO11s vs YOLO26s needs identical settings and a reference;
    augmentation tuning comes after the first evaluation.
- **Results / measurements:**
  - Downloads: all 7 datasets OK; 1 of 2,466 COCO images failed (its label was removed).
  - Merged training set (`results/merge_report.md`): 11,784 train / 2,208 val / 899 test images.
    Boxes incl. pseudo-labels: train person 18,054, rc_car 5,410, rover 4,116; val 2,658 / 893 / 1,004.
    Train images containing each class: person 5,362, rc_car 3,856, rover 4,115 (437 background-only).
  - Pseudo-labels (yolo11x, conf 0.5): 3,530 person boxes added to 2,275 of 10,554 images
    (rc_car_hugo 1,648, rc_car_cranfield 265, rover_turtlebot2 75, rover_robomaster 1,542).
  - Smoke test (yolo11s, 1 epoch, 5 %): no errors at batch 16; 3.3 ms inference per image. Ultralytics label scan:
    11,784/11,784 train and 2,208/2,208 val images read, 0 corrupt, 0 missing.
- **Problems / open questions:**
  - `--fraction` takes the first N % of the sorted file list, so the smoke test contained only `coco_person` images.
    rc_car/rover labels were checked separately through the Ultralytics training loader (correct). Note added to PLAN.md step 6.
  - Four datasets contain 3× augmented copies in train, so fewer unique scenes than image counts suggest.
  - 751 of 1,004 rover val boxes are RoboMaster, so rover mAP mostly measures RoboMaster.
  - Other robots in the Liam lab are unlabelled and will be learned as background.
  - FR4.4 (reacquire ≤ 3 s): BoT-SORT's default `track_buffer` is 30 frames (~1 s); the demo needs a longer buffer.
- **Next steps:** Steps 7–8 overnight (YOLO11s and YOLO26s, identical settings; disable PC sleep on AC first), then step 9
  evaluation checkpoint.

### 2026-11-29 – Training pipeline for the first detection model
- **What I did:** Defined the detection classes from the project description: the target can be a human, a mobile rover or an RC car
  (static obstacles are a separate topic). Selected public datasets (COCO person subset, CCTV indoor person, two RC car and three
  TurtleBot/RoboMaster sets on Roboflow Universe). Prepared `raptor-detection/` with a step-by-step plan and scripts for download,
  class mapping/merging, person pseudo-labelling, training, evaluation and a live tracking demo. The merge script was tested on
  synthetic data only. Real training will run on my Windows PC.
- **Decisions:**
  - **Decision:** Fine-tune COCO-pretrained YOLO weights. **Alternatives considered:** training from scratch, RF-DETR.
    **Reason:** our classes are ordinary camera images that COCO covers; much less data and time, higher accuracy.
  - **Decision:** YOLO11s baseline, then YOLO26s with identical settings. **Alternatives considered:** nano, medium/large sizes.
    **Reason:** detection runs on the PC (nano not needed) but must be real-time (large too slow); same API makes comparison cheap.
  - **Decision:** One merged dataset that includes person images. **Alternatives considered:** training only on RC car / rover data.
    **Reason:** fine-tuning replaces the COCO classes, so the model would otherwise forget `person`.
  - **Decision:** Pseudo-label unlabelled people in RC car / rover images with yolo11x. **Alternatives considered:** leaving them unlabelled.
    **Reason:** unlabelled people would be learned as background.
- **Results / measurements:** – (training not run yet)
- **Problems / open questions:** Which target the instructor will use; what the obstacles look like; public datasets don't match
  our camera height. Dataset class names must be checked by hand (e.g. RoboMaster "car" = robot → rover).
- **Next steps:** Run PLAN.md on the Windows PC, compare YOLO11s vs YOLO26s, prepare the live detection demo, ask the instructor about target and obstacles.

### 2026-11-14 – Folder created
- **What I did:** Folder, README.md and LOG.md created from the team template.
- **Decisions:** –
- **Results / measurements:** –
- **Problems / open questions:** –
- **Next steps:** Fill in README.md (subsystem, related FR codes) and start logging work.
