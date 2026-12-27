# HuseyinKeremAktas – Work Log

Newest entry at the top. Format is defined in [RULEBOOK.md](../RULEBOOK.md).

### 2026-12-27 – Conceptual Design Report added to documents/
- **What I did:** (with Claude Code) added the finished team report from the LTX site:
  `documents/RAPTOR_Conceptual_Design_Report.pdf` (42 pages) and its LaTeX source
  `documents/RAPTOR_Conceptual_Design_Report_tex/` (main file `main.tex`, built with Tectonic).
- **Decisions:** none.
- **Results / measurements:** none new.
- **Problems / open questions:** in Figure D3 the legend covers part of the bars; the values in the source are correct.
- **Next steps:** none for the report.

### 2026-12-15 – Test Document v4: word limits
- **What I did:** (with Claude Code) shortened both v4 files to the word limits: every procedure step ≤ 25 words
  (long steps split), every section's explanation ≤ 400 words. Rewritten: Section 3 (654 → 346 words), 7.3 (676 → 398),
  Discussion (926 → 389), notes and captions of the person tables (tables file 8.3: 537 → 395). No number or decision
  removed; repeated explanations cut.
- **Decisions:** **Decision:** word limits as given by the folder owner; captions and notes counted as explanation.
- **Results / measurements:** none new.
- **Next steps:** none for the document.

### 2026-12-15 – Test Document v4: filled tables in a separate file
- **What I did:** (with Claude Code) FR4.2. Split v3 into two files: the report
  `RAPTOR_Test_Document_Object_Detection_v4` (Section 8 tables empty: planned rows and expected values only) and
  `RAPTOR_Test_Tables_Object_Detection_v4` (Section 8 with all results). One source, `build.js`, with `MODE=tables`.
- **Decisions:**
  - **Decision:** the report does not show the filled tables for now. **Reason:** folder owner's request.
    The text outside the tables (8.1 deviations, summary paragraphs, discussion) is kept in the report.
- **Results / measurements:** none new.
- **Next steps:** none for the document; open points as in `test_document/README.md`.

### 2026-12-15 – OD-2 results (printed pictures) in Test Document v3
- **What I did:** (with Claude Code) FR4.2. Filled Table OD-2 from the photos Ömer Furkan Dirier took with me on 15 Dec
  (`data/test_photos/OD-2/attempt2/`, his results in `OmerFurkanDirier/test_results/2026-12-15/`). New script
  `scripts/eval_od2_prints.py` re-runs both models on the 7 prints and on the same pictures in digital form
  (`results/module_test/od2_prints.csv`). Added the RC car paragraph to the discussion.
- **Decisions:**
  - **Decision:** OD-2 = 7 printed pictures (5 RC cars, 2 rovers) at about 1 m, not 30 at 0.6–4 m; found = box of the
    right class on the vehicle, checked by eye (no hand labels, so no IoU). Expected = result on the digital picture.
    **Reason:** these are the photos that were taken; no real RC car available.
- **Results / measurements:** round 4 at τ = 0.25: 5/5 RC car prints, 2/2 rover prints (confidence 0.81–0.93), 0 wrong
  class; same at τ = 0.40 and with round 3. od2a2_01 (our real rover) not found, not part of Table OD-2.
- **Problems / open questions:** real RC cars unlike the training data (our rover) are still missed.
- **Next steps:** improve RC car detection (training photos of real small cars in our rooms); repeat OD-2 with a real RC car.

### 2026-12-15 – Test Document v3: device checks, discussion, OD-2 with printed RC car pictures
- **What I did:** (with Claude Code) FR4.2. Made `test_document/RAPTOR_Test_Document_Object_Detection_v3.docx/.pdf`
  (18 pages): Table OD-V filled in, new Section 11 *Discussion*, summary "mostly passed, with a couple of small
  problems". Pushed 10 RC car and 5 rover test-split images with labels (`raptor-detection/dataset_samples/`).
- **Decisions:**
  - **Decision:** OD-2 uses printed pictures of RC cars from the public test split, 30 photos at free positions and
    distances (10 each at 0.6–1, 1–2, 2–4 m). **Alternatives considered:** our rover (first attempt), the 90-mark plan.
    **Reason:** no real RC car was available (folder owner).
  - **Decision:** device checks V1 a/b, V2, V5, V7 and the 60 s part of V8 entered as passed, "within the limit".
    **Reason:** the folder owner did all checks and found no problem; the single readings are not in this repository.
    The lux meter and stopwatch checks (old V3, V4) were removed, because those devices were not used; the other
    checks are renumbered: V1 camera, V2 tape measure, V3 level, V4 evaluation script, V5 labels, V6 timer.
- **Results / measurements:** none new. Round 4 on the 15 sample images in digital form: 13/13 RC cars and 5/5 rovers
  found (mean IoU 0.83 and 0.85).
- **Problems / open questions:** criterion (d) stays "fail" at τ = 0.25; τ = 0.50 for persons to be confirmed.
- **Next steps:** take and evaluate the 30 OD-2 photos of the prints; fill Table OD-2.

### 2026-12-15 – Test Document v2: round-4 model, RC car test is OD-2, plan = photos taken
- **What I did:** (with Claude Code) FR4.2. Made `test_document/RAPTOR_Test_Document_Object_Detection_v2.docx/.pdf`
  (18 pages). Renamed the RC car test OD-8 to OD-2 (photos `data/test_photos/OD-2/od2_NN.jpg`, `labels_od2.csv`,
  `metrics_od2.csv`). `rc_car_expected.py` now measures the recall-against-size curve for round 4
  (`rc_car_size_recall.csv`); `eval_rover_photos.py` gives each OD-2 photo the expected recall for its car size, uses the
  OD-2 photos without a person as the OD-6 robot scene and adds τ = 0.50. `module_test_tables.py` uses round 4.
- **Decisions:**
  - **Decision:** round 4 is the model of the test. **Alternatives considered:** keep round 3 (frozen in v1).
    **Reason:** choice of the folder owner. Expected person values recomputed from the round-4 lower-body test
    (217 people): 78 / 86 / 90 / 92 % at 1 / 2 / 3 / ≥ 4 m (round 3: 76 / 86 / 89 / 90 %).
  - **Decision:** no CPU laptop (criterion (e) for the GPU laptop only), no lighting test. **Reason:** choice of the folder owner.
  - **Decision:** the plan gives the photos that were taken (OD-1 15 marks / 135, OD-5 3 per row, OD-6 28 + 28 rover
    photos = 56). **Alternatives considered:** keep the plan and list the gaps. **Reason:** choice of the folder owner.
  - **Decision:** OD-2 photos without a person count as the OD-6 robot scene. **Alternatives considered:** no robot scene.
    **Reason:** the original plan already said to report them next to row 6.3; the result of (d) is "fail" either way.
- **Results / measurements:** round 4, τ = 0.25: (a) 27/27, (b) 27/27 and 27/27, (c) 1.01°, (e) 19.3 ms → pass;
  (d) 8/56 = 0.143 → **fail** (round 3: 7/56). τ = 0.40: 2/56; τ = 0.50: 1/56 with 288/294 persons found (chosen after
  the test, must be confirmed). OD-2: 2/30 found (expected 96 %), 0 as rover.
- **Problems / open questions:** device checks V1 a/b, V2, V5, V7 still open.
- **Update (same day):** the folder owner repeats the RC car test. The 30 photos of 14 Dec moved to
  `data/test_photos/OD-2/attempt1` (labels/metrics `*_od2_attempt1.csv`, Table OD-2a in `tables.md`); they stay the
  OD-6 robot scene. Table OD-2 in the document is empty again, with a balanced plan (Table OD-P): 10 photos each at
  0.6–1, 1–2 and 2–4 m, half front/rear and half side/corner.
- **Next steps:** take, label and evaluate the new OD-2 photos; new person-free photos (other room) for τ = 0.50;
  training photos of our rover.

### 2026-12-15 – Own rover (OD-8 style) and person-free scenes (OD-6): first results
- **What I did:** (with Claude Code) FR4.2. Took 30 photos of the team's rover at free positions and 30 person-free photos
  with the Pi 3 (`data/test_photos/OD-8`, `OD-6`, with lists). Labelled the rover by eye (whole car with wheels and plates,
  without the loose cables): `results/module_test/labels_od8_rover.csv`. New `scripts/eval_rover_photos.py`; results in
  `results/module_test/metrics_od8_rover.csv`, `metrics_od6.csv`, `detections_od8_rover.csv`.
- **Decisions:**
  - **Decision:** group the rover photos by distance (< 1, 1-2, >= 2 m) and view instead of the 90 marks of Table OD-8.
    **Alternatives considered:** take the 90 planned photos. **Reason:** choice of the folder owner, no more photos.
  - **Decision:** distance from the bottom edge of the box on the flat floor. **Alternatives considered:** tape measure.
    **Reason:** no floor marks were used. Fitted on the 12 photos with the wheel end to the camera (wheel width 0.22 m):
    camera height 0.22 m (mounted at about 0.23 m), 4 px error. Distances 0.6-3.7 m.
- **Results / measurements:** rover found as rc_car (tau = 0.25): round 3 1 of 30, round 4 2 of 30; as rover: 0. In 26-28
  photos no box touches the car. OD-6 (28 usable photos, 3 with a person at the edge left out): false person boxes per
  image at tau = 0.25: round 3 0.25 (7 boxes), round 4 0.18 (5); at 0.40: 0.21 and 0.07. Criterion (d) (<= 0.05) fails.
  Most false persons are a plastic bag and a box on the far desk, once the coat on a chair.
- **Problems / open questions:**
  - Only 28 instead of 40 OD-6 photos; no "robots" scene, only 3 "empty".
  - The rover photos are free positions, so they do not fill Table OD-8 as planned.
- **Next steps:** decide whether to train with photos of our own rover and of this room.

### 2026-12-14 – Photo tools also work with the Pi 3
- **What I did:** (with Claude Code) FR4.2. Connected the OV5647 to the second Raspberry Pi (Pi 3 Model B, `navio`, Raspbian
  10) by Ethernet. `quick_photos.py` and `od_capture.py` have a new option `--pi pi3` (SSH name in `~/.ssh/config`).
- **Decisions:**
  - **Decision:** use the camera programs that are already on the Pi 3 (`raspivid`, `raspistill`). **Alternatives
    considered:** install a new system. **Reason:** the card holds IMU data, and nothing has to be installed.
- **Results / measurements:** tested with the real camera: 640 x 480 px, about 4.4 pictures per second, photo, undo and jump
  work. The commands sent to the Pi 4 did not change. The old camera cable was the reason why no camera was found.
- **Problems / open questions:**
  - The old program gives no exposure, gain and lux value, so these columns stay empty in `photos.csv`.
  - The Pi 3 processes the picture with other software than the Pi 4 (colours can differ). The Test Document names the Pi 4:
    if the RC car photos are taken with the Pi 3, write this in Section 8.1. `od4_video.py` still needs the Pi 4.
- **Next steps:** check V1 with the Pi 3, then the 90 RC car photos.

### 2026-12-13 – Test Document: RC car test added, lighting test removed, results filled in
- **What I did:** (with Claude Code) FR4.2. New version of our part of the Test Document, based on the team version:
  [test_document/RAPTOR_Test_Document_Object_Detection_v1.docx](test_document/RAPTOR_Test_Document_Object_Detection_v1.docx)
  (and `.pdf`). Added the guided mode `quick_photos.py --car`, `eval_module_test.py --car` and `rc_car_expected.py`.
- **Decisions:**
  - **Decision:** take the lighting test OD-2 out for now. **Alternatives considered:** keep the empty table.
    **Reason:** choice of the folder owner. The number OD-2 stays free.
  - **Decision:** RC car test OD-8 with 90 photos: 1–6 m × left / centre / right (±15°) × 5 headings (0–180°).
    **Alternatives considered:** vary one parameter at a time; ±25° as in OD-1. **Reason:** one set of photos answers all
    three questions; ±25° is at the edge of the picture and did not fit in the room.
  - **Decision:** expected RC car recall from its size in the picture. **Alternatives considered:** design targets.
    **Reason:** it can be measured on the public test split (556 cars, round 3: 82 % below 20 px, 96–98 % above 40 px).
- **Results / measurements:** checks V6 (mAP50-95 0.772 again) and V8 (100.5 ms for a 100 ms delay) passed. The bearing
  error in Table OD-1 is now against the floor mark, as the document defines it: rows 1.2 (3.42°, limit 3°) and 1.11
  (2.18°, limit 2°) miss their target. Criterion (c) still holds (1.11° pooled).
  Standard deviations added to all averages in the tables. For that the speed test was run again and is now saved in
  `results/module_test/timing.csv`: GPU laptop, round 3: 13.7 ± 1.6 ms per image, at most 20.4 ms (first run: 18.0 ms).
- **Problems / open questions:**
  - The expected RC car values assume a car of 0.40 × 0.20 × 0.15 m. Measure the real car before the evaluation.
  - Open: checks V1 a/b, V2, V5, V7; OD-6 (criterion d); CPU laptop (criterion e).
- **Next steps:** take the 90 RC car photos, label them, fill Table OD-8; give the new version to the team.

### 2026-12-13 – Object detection module test: Tables OD-1, OD-3, OD-4 and OD-5 filled
- **What I did:** (with Claude Code) FR4.2. Cut 90 frames out of the OD-4 clips, labelled 276 images (294 persons), wrote
  `scripts/eval_module_test.py` (matching and metrics of Section 9) and `scripts/module_test_tables.py`, and filled the
  tables: [raptor-detection/results/module_test/tables.md](raptor-detection/results/module_test/tables.md).
- **Decisions:**
  - **Decision:** no more person recordings; only OD-2 (light) and a new RC car test will be added.
    **Alternatives considered:** repeat the OD-4 walks, second set of OD-5, OD-6. **Reason:** choice of the folder owner.
  - **Decision:** fill the tables with the round-3 model and show round 4 next to it.
    **Alternatives considered:** round 4 only. **Reason:** the Test Document froze round 3 before the test.
  - **Decision:** take the OD-4 frames between x = −0.8 and +0.8 m. **Alternatives considered:** ±1.0 m as planned.
    **Reason:** most walks did not reach ±1.0 m on both sides.
- **Results / measurements:** (τ = 0.25) recall 100 % in every recorded row except OD-3 at the 75 % level: 6 of 9 (measured
  53 % hidden on average), the same for both models. No false person box in the 276 images. Bearing MAE at θ = 0°, d ≥ 2 m:
  1.1°. GPU laptop: at most 18 ms per image. Round 4 draws its boxes too wide at 1 m (mean IoU 0.87, round 3: 0.97).
- **Problems / open questions:**
  - The labels were drafted by YOLO11x and checked by eye, not drawn by hand: IoU is probably too good. Second annotator
    (check V7) is missing.
  - Pass criterion (d) needs OD-6 (person-free images), criterion (e) needs the CPU laptop.
  - Correction: 5 of 12 walking clips are within ±10 % of the target speed, not 1 of 12 as written on 12 December.
- **Next steps:** OD-2 and RC car data; choose the model version; rewrite the Test Document.

### 2026-12-12 – Object detection module test: OD-1, OD-3, OD-4 and OD-5 recorded (first part)
- **What I did:** (with Claude Code) FR4.2. Recorded test photos and videos with the Pi camera at robot height (640×480),
  sorted them by test, distance and arrangement in `raptor-detection/data/test_photos/`, and wrote a CSV list for each set.
  New scripts in `raptor-detection/scripts/`: `quick_photos.py` (photos), `od4_video.py` (walking clips),
  `od_capture.py` (guided photos, cannot rotate the picture yet), `pi_address.py` (finds the Pi's current address).
- **Decisions:**
  - **Decision:** keep the OD-3 photos and report the measured hidden share.
    **Alternatives considered:** take them again with a larger board. **Reason:** the recall can be given against the
    measured share instead of the planned one.
  - **Decision:** commit the test photos and videos (63 MB) to Git, an exception to RULEBOOK rule 5.
    **Alternatives considered:** team Google Drive with a link in the README. **Reason:** choice of the folder owner.
- **Results / measurements:** no recall yet, the model has not been run on these images.
  - OD-1: 135 of 162 photos. OD-3: 36 photos. OD-4: 18 clips, 30 fps, no missing frames. OD-5: 15 of 30 photos.
  - Light about 120–195 lux (estimate of the camera), the plan asks for 300–600 lux.
- **Problems / open questions:**
  - OD-1: 5 m right, 6 m left and 6 m right are missing. Left/right are at about 11–22°, not 25°. Exposure data of
    person 1 are missing.
  - OD-3: hidden share about 16 / 33 / 54 % (by eye) instead of 25 / 50 / 75 %, distance about 4.6 m instead of 4 m.
  - OD-4: only 5 of 12 walking clips are within ±10 % of the planned speed (`od4_speed_check.csv`; corrected on
    13 December, first value was 1 of 12). No timing marks are visible.
  - OD-5: only the first set of positions. In "three overlapping" the rear persons are hidden too little (0–20 %).
    A fourth person took the place of person 3.
  - The Test Document names the round-3 model, the current model is round 4.
- **Next steps:** repeat the OD-4 walking clips of persons 1 and 2; second set of OD-5; OD-6 (no persons) and OD-2 (light);
  label the images by hand; write the evaluation script.

### 2026-12-12 – Team Test Document added to `documents/`
- **What I did:** (with Claude Code) FR4.2. Added the merged team document `documents/RAPTOR_Subsystem_Test_Documents.pdf`
  (39 pages: vehicle motion, 2D localization, object detection on pages 26–39). Updated the notes in `README.md` and
  `test_document/README.md` that pointed to the first version of our section.
- **Decisions:**
  - **Decision:** keep the first version (`RAPTOR_Test_Document_Object_Detection.docx` / `.pdf`) next to it.
    **Alternatives considered:** delete it. **Reason:** there is no .docx of the team document in the repository.
- **Results / measurements:** no new measurements. Compared with our first version, the object detection part now has the
  expected recall values (from the round-3 lower-body test) and five pass criteria: recall ≥ 90 % at 4–6 m; recall ≥ 70 %
  at 1 m and at 2 m; bearing error ≤ 2°; ≤ 0.05 false detections per person-free image; ≤ 500 ms per image.
- **Problems / open questions:** the document freezes the round-3 model; the current model is round 4. The generator in
  `test_document/source/` still builds the first version.
- **Next steps:** decide whether the module test stays with round 3; measure `h_cam`; write the evaluation script.

### 2026-12-12 – Round 4: people seen from ground level (lower half), trained and evaluated
- **What I did:** (with Claude Code) FR4.2, FR4.3. Third dataset search, aimed at people filmed from a camera near the
  ground, and built the round-4 training set `data/merged_v4` (not in Git):
  - New source **InOutDoorPeople** (Freiburg): Kinect on a mobile robot (about 1 m), people walking, often from behind,
    indoors and outdoors. Only the 960×540 frames (5.2 GB of the 29 GB zip) were fetched. `scripts/prepare_inoutdoor.py`
    splits it by video sequence (train seq0 + seq2, val seq3, test seq1), keeps every 4th–6th frame and cuts the frames
    to 4:3 like our camera stream: 846 / 267 / 502 images.
  - **COCO train2017 legs set** (`scripts/prepare_coco_legs.py`): 4,399 of 64,115 images show a large upright person
    whose ankles and a knee are marked visible in the COCO keypoints (no crowd, at most 4 people, no riders/sports gear).
  - **Low-camera crops** (`scripts/make_lowerbody_crops.py`, now several crop sets): each crop draws a camera height
    (0.10–0.40 m) and a distance (0.4–1.8 m) and cuts the image as a level camera with the Pi camera's vertical FOV
    (48.8°) would see the person. 2,500 COCO crops and 444 + 150 InOutDoor crops (train + val); the round-3 crops are
    kept and identical.
  - Small script changes: `merge_datasets.py` and `add_person_labels.py` read a new `local` dataset list;
    `eval_lowerbody.py` has `--split` for a robot-view lower-body test on the held-out InOutDoor sequence.
- **Decisions:**
  - **Decision:** add InOutDoorPeople with yolo11x pseudo-labels. **Alternatives considered:** use only its hand labels;
    leave it out. **Reason:** it is the only public RGB set from a robot camera, but yolo11x found 878 unboxed people in
    541 of 1,615 frames (far away or cut off by the image edge); unlabelled people would teach "person = background".
    Measured on hand-labelled val sets, 89–98 % of yolo11x's conf-0.5 boxes are real people (78 % in the Liam lab).
  - **Decision:** cut depth from the camera geometry, limited to 20–70 % of the person's height (measured: 78–80 % of
    the new crops cut 40–70 %). **Alternatives considered:** uniform random cut (round 3); camera 0.15–0.45 m and
    distance 0.4–2.5 m (first try: only about 10 % of crops cut 60 % or more); deeper cuts up to 85 %.
    **Reason:** at the following distance (1–2 m) a 0.25 m camera sees the legs up to the hips; shins/feet-only views
    are not needed (my decision).
  - **Decision:** no JRDB. **Alternatives considered:** register for it. **Reason:** account needed, CC BY-NC-SA, very
    large; InOutDoorPeople covers the robot viewpoint for this round.
- **Results / measurements:** `data/merged_v4`: 19,659 train / 3,829 val / 1,906 test images (round 3: 15,869 / 3,412 /
  1,404). Val/test contain all round-3 val/test images unchanged, so rounds 3 and 4 can be compared directly. All 25,394
  label files checked (0 problems); 1-epoch smoke test ran without errors. Robot-view test: 808 people (744 hand-labelled,
  64 pseudo-labelled). Reports: `results/dataset_search_2026-11-30.md` (third search), `results/merge_report_merged_v4.md`.
  - Trained `yolo26s_round4` (65 epochs, 5.9 h, best epoch 54) in a separate PowerShell window overnight.
  - Same images for both models: val person mAP50-95 0.614 → 0.658, test person 0.581 → 0.712 (from the new robot-view
    test sequence; on the old round-3 test split both models score 0.772); rc_car/rover equal; same speed.
  - Lower-body test (217 people, unseen scenes): legs only 54.4 → 59.4 %, hips + legs 76.0 → 78.3 %. Robot-view test
    (808 people): legs only 70.5 → 88.0 %, hips + legs 87.6 → 95.0 % (not fully independent: same dataset as training).
  - Per source: TurtleBot2 person −0.095 checked by hand: one seated person, both models find all 51 boxes; yolo11x
    pseudo boxes include the chair. Cranfield rc_car −0.024. Report: `results/round4_report.md`.
  - Added the PowerShell "running scripts is disabled" workaround to `SETUP.md` (hit when starting the training).
- **Problems / open questions:**
  - InOutDoorPeople frames have a 4–5 px black strip at the top and bottom (under 1 %), left in.
  - InOutDoorPeople's camera (about 1 m) is higher than ours; the crops imitate our view only by cutting.
  - The camera height on our robot is still not measured (0.25 m assumed).
  - Training will take about 6 h (about 24 % more images than round 3).
  - **Decision:** add the round-4 weights to Git as `weights/raptor_yolo26s_round4.pt` (current model) and keep the
    round-3 file. **Alternatives considered:** replace round 3; keep round 4 only on the laptop until the demo.
    **Reason:** my decision; the Test Document and Ömer's 2026-12-03 test name the round-3 file and its SHA-256.
    `SETUP.md` now uses round 4 (quick test: 3 people on `bus.jpg`; round 3 also finds the man cut off at the edge).
- **Next steps:** tell the team that `raptor_yolo26s_round4.pt` is the new current model (the Test Document keeps round
  3 unless we change it); live demo (step 10) with round 4; own Pi-camera recordings at robot height.

### 2026-12-04 – Test Document: object detection part
- **What I did:** (with Claude) FR4.2. Wrote our part of the Test Document for the critical subsystem "object detection
  using the camera only, saved images allowed". Target: a person. It follows the Test Document assessment guidelines:
  - aim and pass criteria; fixed settings (camera, model `raptor_yolo26s_round3.pt` with its SHA-256, thresholds);
  - parameters with range and step: distance, bearing, illuminance, occlusion, walking speed, number of persons,
    person-free scenes, platform;
  - eight measurement devices (V1–V8), each with ground truth, a verification check and an acceptance limit;
  - test environment with top-view and side-view figures; a step-by-step procedure;
  - test tables OD-1 to OD-7, a device verification table and a summary table, with Actual and Error left empty;
  - analysis methods: IoU matching, recall/precision, bearing from the box centre, Wilson intervals,
    one-at-a-time slopes and logistic regression for sensitivity; planned plots.

  Files: `documents/RAPTOR_Test_Document_Object_Detection.docx` / `.pdf` in the root folder (new `documents/` folder
  for report documents); generator in `test_document/source/`.
- **Decisions:**
  - **Decision:** Test on saved still images from the robot camera, scored against hand-made labels. **Alternatives
    considered:** live-stream test. **Reason:** the critical-subsystem definition allows saved images, and labelled
    stills give exact ground truth for every image. The same model and settings are used live.
  - **Decision:** Use the floor-mark bearing as physical ground truth, in addition to the label-based bearing.
    **Alternatives considered:** labels only. **Reason:** this splits the bearing error into a detector part and a
    camera-geometry part.
  - **Decision:** Leave the expected recall and count-accuracy values empty for now. **Alternatives considered:** targets
    taken from the lower-body test. **Reason:** to be agreed in the team. IoU, bearing, false-positive and timing
    expectations stay.
- **Results / measurements:** – (procedure only; no test run yet)
- **Problems / open questions:**
  - The camera height on the robot is not measured yet; 0.25 m is assumed in Eq. 1 and the expected distance–visibility
    mapping.
  - The evaluation script for the test images still has to be written and verified (check V6).
  - The rubric asks for an expected outcome, so the empty recall cells should be filled in before submission.
- **Next steps:** fill in the expected recall values; measure `h_cam`; write the evaluation script; run the tests for the
  Module Test Demo (7–11 December).

### 2026-12-03 – Round-3 weights pushed to GitHub, setup guide for other computers
- **What I did:** (with Claude Code) FR4.2.
  - Added the current best model to the repo: `raptor-detection/weights/raptor_yolo26s_round3.pt` (20 MB). It is a copy of
    `runs/yolo26s_round3/weights/best.pt` with the same SHA-256, and it loads with the classes person / rc_car / rover.
  - Added `raptor-detection/weights/README.md` (model, data, scores, usage, checksum).
  - Added `raptor-detection/SETUP.md`: how to run the model on another computer (environment, quick test, live demo, own
    code, problems).
    - Tested it in a fresh Windows environment with CPU-only PyTorch 2.15.0 and Ultralytics 8.4.220.
    - The quick test found 4 persons on `bus.jpg`.
    - Tracking kept the same ID for one person across 5 frames.
    - The tracker installed `lap` by itself on the first run.
  - Updated the PLAN.md rules and README.md.
- **Decisions:**
  - **Decision:** Keep the current best weights in Git, not only on my laptop. **Alternatives considered:** the team Google
    Drive (RULEBOOK rule 5); a GitHub Release asset (keeps the file out of the Git history). **Reason:** my decision, so
    teammates get the model with `git pull`. The file is 20 MB, under the 50 MB limit.
    - This is an exception to RULEBOOK rule 5, which names model weights.
    - `*.pt` stays in `.gitignore`; only this one file is force-added.
    - Older rounds stay out of Git.
    - A committed file stays in the history for good, so commit only weights the team will really use.
- **Results / measurements:** none (no training).
- **Problems / open questions:**
  - The team has to know about the rule-5 exception.
  - Every new current model adds about 20 MB to the history. Replace the file only when a new round really is better.
- **Next steps:**
  - Tell the team the weights are in `HuseyinKeremAktas/raptor-detection/weights/`.
  - Step 10 live demo with `weights/raptor_yolo26s_round3.pt`.
  - Round 4 (proposal): COCO train2017 crops with stricter filters, own Pi-camera recordings.

### 2026-12-02 – Second search for lower-body data, round 3 trained and evaluated
- **What I did:** (with Claude Code; the dataset search was on 2026-12-01) FR4.2, FR4.3, FR4.4.
  - **Second search for people seen from a low camera:**
    - checked about 20 more candidates: Roboflow sets, robot, gait and person-following datasets;
    - the Roboflow export limit was still active, so each Roboflow candidate was judged on a preview sheet of 16 labelled
      images fetched through the API;
    - none is usable. Results: `raptor-detection/results/dataset_search_2026-11-30.md`, section "Second search".
  - **Round 3:** trained YOLO26s for 65 epochs on `data/merged_v3` (`runs/yolo26s_round3`) in my own PowerShell window.
  - **Round 3 evaluation:**
    - compared it with round 2 on the same round-3 val/test images and per source dataset;
    - reran the lower-body test.
    - Report: `raptor-detection/results/round3_report.md`.
- **Decisions:**
  - **Decision:** Train round 3 with the data as it is. **Alternatives considered:** first adding 2,000–3,000 synthetic crops
    from COCO train2017 (about 45 min extra). **Reason:** test whether the crops and the legs datasets help at all before
    scaling them up.
  - **Decision:** Run long trainings in my own PowerShell window. **Alternatives considered:** starting them from Claude
    Code; restarting Claude Code with its memory reaper turned off; fewer data loaders (`--workers 2`).
    **Reason:** training needs about 10 GB of RAM during validation. Claude Code stopped the first start while RAM was low.
    A separate window is independent of the Claude Code session.
  - **Decision:** Round 3 replaces round 2 as the current model (provisional until the live demo). **Alternatives
    considered:** keeping round 2. **Reason:** better person and rover scores on the same images, rc_car equal, nothing
    lost on the old sources, same speed.
  - **Decision:** Propose round 4 with more varied lower-body data: COCO train2017 crops weighted towards deep cuts, and own
    recordings. **Alternatives considered:** more epochs or a bigger model on the same data. **Reason:** the model learns
    the legs datasets almost perfectly (legs-finder 0.96), but on unseen scenes legs only improved by just 1.9 points. The
    data has too few rooms and people.
- **Results / measurements:**
  - **Training:** 4.8 h, about 266 s per epoch, no sleep pause. Best epoch 55 (val mAP50-95 0.754); within 0.01 of the
    best by epoch 33.
  - **Round 3 vs round 2** (mAP50-95, same round-3 images; round 3 / round 2):

    | Split | All | person | rc_car | rover |
    |---|---|---|---|---|
    | Val | 0.754 / 0.700 | 0.685 / 0.602 | 0.739 / 0.732 | 0.840 / 0.766 |
    | Test | 0.772 / 0.709 | 0.758 / 0.657 | 0.725 / 0.728 | 0.834 / 0.741 |

    - New sources (val): Jackal rover 0.180 → 0.955, legs-finder person 0.502 → 0.964, human-lower-limb person
      0.321 → 0.413, synthetic crops person 0.344 → 0.477.
    - Old sources: within ±0.03, except Cranfield person −0.058 (41 pseudo-label boxes).
    - Same speed (69–71 FPS for one image).
  - **Lower-body test** (217 people, round 3 / round 2): torso + legs 86.2 % / 81.1 %, hips + legs 76.0 % / 71.4 %,
    legs only 54.4 % / 52.5 %.
- **Problems / open questions:**
  - **Legs only still weak:** about half the people seen only from the knees down are missed on unseen scenes.
  - **Optimistic scores:** legs-finder and Jackal val/test come from the same few recordings, so 0.96 mostly means the model
    learned those scenes.
  - **RAM:** training uses about 10 GB of the 16 GB during validation. Close other programs while training.
  - Still open: is the demo stream 640×480 (Ömer's `camera_stream/start_stream.sh`) or 1080p?
- **Next steps:**
  - Step 10 live demo with the round-3 model.
  - Round 4 (proposal): COCO train2017 crops and own Pi-camera recordings at robot height (person from behind, legs only).
  - Upload the weights to Google Drive.
  - Ask the instructor about the target and the obstacles.

### 2026-11-30 – Speed benchmark, dataset search, round 2 (F1TENTH) trained, round 3 data prepared
- **What I did:** (with Claude Code; round 2 trained during the day and was evaluated overnight on 2026-12-01) FR4.2, FR4.3, FR4.4.
  - **Speed:** measured the whole live pipeline (letterbox → model → NMS → tracker) on my laptop. Also measured bigger models,
    larger inputs and CPU only. Results: `raptor-detection/results/fps_benchmark.md`.
  - **Review of Furkan Onur's `FurkanOnur/dataset_candidates.md`:** checked the candidates with the Roboflow API and sample sheets.
    - F1TENTH has only about 1,300 unique images, not 3,034; the rest are augmented copies. The viewpoint is good: many
      floor-level shots of 1:10 cars.
    - The Duckietown copy contains Duckiebots only, no cones.
  - **Lower-body test:** wrote `scripts/eval_lowerbody.py`. It cuts away the top of images of large, fully visible people (as
    our low camera sees a person at 1–2 m) and counts how many are still found.
  - **Dataset search:** searched for lower-body people and other rover types:
    `raptor-detection/results/dataset_search_2026-11-30.md`.
  - **Round 2:** trained YOLO26s with F1TENTH added (65 epochs, `runs/yolo26s_f1tenth_e65`). Compared it with round 1 on the
    same val/test images, per source dataset and with the lower-body test. Report: `raptor-detection/results/round2_report.md`.
  - **Round 3 preparation (not trained):**
    - `merge_datasets.py`: new `--out` (build a round in its own folder) and per-dataset `crop` (removes toolbars and black
      bars) and `box_top_to_edge` (a legs-only box becomes the whole visible person).
    - `add_person_labels.py`: new `--data-dir`.
    - New `make_lowerbody_crops.py` (synthetic lower-body crops).
    - Config entries for ASL Jackal, legs-finder and human-lower-limb.
    - Built `data/merged_v3` and checked it on sample sheets.
- **Decisions:**
  - **Decision:** For the live demo, stream 720p from the Pi, keep BoT-SORT's camera-motion compensation and use a
    `track_buffer` of about 90 frames. **Alternatives considered:** 1080p; motion compensation off; ByteTrack.
    **Reason:**
    - The model shrinks every frame to 640 px, so 1080p adds only cost: motion compensation on the full frame limits the
      pipeline to about 19 FPS.
    - 720p gives about 30 FPS, above the 20–25 FPS I need.
    - The robot turns while searching and following, and motion compensation keeps the IDs stable through those turns.
  - **Decision:** Stay with YOLO26s at 640 px for now. **Alternatives considered:** YOLO26m/l, 960 px input.
    **Reason:** all of them reach 20–25 FPS, but the data is not yet diverse enough to benefit from a bigger model. Larger
    inputs help small, distant targets, not low light. Try YOLO26m after round 3.
  - **Decision:** Add F1TENTH version 3 (original images, no cap). **Alternatives considered:** later versions; not adding it.
    **Reason:** low-camera RC cars match our viewpoint. The later versions are 3–5× augmented copies resized to 416 px.
  - **Decision:** Train round 2 for 65 epochs. **Alternatives considered:** 100 epochs as in round 1.
    **Reason:** round 1 was within 0.01 of its best by epoch 48–49. Confirmed: round 2 peaked at epoch 53.
  - **Decision:** Make synthetic lower-body crops from fully labelled person images (COCO, Liam lab).
    **Alternatives considered:** labelling our own lower-body dataset by hand now; using only public leg datasets.
    **Reason:** no labelling cost, and every person in the crop stays labelled. The public leg sets add the real low
    viewpoint but have few rooms and people. Own Pi-camera recordings remain the most valuable data later.
  - **Decision:** Map legs-only boxes to `person` by extending them to the top image edge. **Alternatives considered:** a
    separate `legs` class; keeping the legs box. **Reason:** our `person` box is the whole visible person, which for a low
    camera runs from the feet to the top edge. A separate class would split the target.
  - **Decision:** Build each round into its own folder (`data/merged_v3`) and compare models on the same split.
    **Alternatives considered:** overwriting `data/merged`. **Reason:** earlier models stay comparable and round 2 stays
    reproducible.
  - **Decision:** Leave out Bezzo Jackal, JetBot, Husky and the other candidates for now. **Alternatives considered:** adding
    them with caps. **Reason:** elevated or top-down viewpoints, simulator images or wrong content (see the dataset search file).
  - **Decision:** In human-lower-limb, also crop the black side bars (19 % on each side). **Alternatives considered:** keeping
    them. **Reason:** they hold no information and make the legs smaller in the frame. They were found on the round-3 sample
    sheet and measured on all 2,253 images.
- **Results / measurements:**
  - **Speed** (YOLO26s, RTX 3060 Laptop):
    - detection only: 93–107 FPS;
    - + ByteTrack: 82–93 FPS;
    - + BoT-SORT on 1080p frames: 19–20 FPS; on 720p frames: 30 FPS.
    - YOLO26m/l at 640 px with BoT-SORT at 720p: still 26–28 FPS.
    - CPU only: 16 FPS at 640 px, 23 FPS at 480 px.
  - **Round 2 vs round 1** (mAP50-95, same images; round 2 / round 1):

    | Split | All | person | rc_car | rover |
    |---|---|---|---|---|
    | Val | 0.741 / 0.704 | 0.666 / 0.657 | 0.733 / 0.630 | 0.825 / 0.825 |
    | Test | 0.762 / 0.728 | 0.745 / 0.737 | 0.729 / 0.630 | 0.813 / 0.816 |

    - F1TENTH rc_car: 0.339 → 0.814. All other sources change by 0.012 or less, apart from Cranfield person (+0.067, only 41 boxes).
    - Same speed.
    - About 3.9 h of real training at 208 s per epoch.
  - **Lower-body test** (217 people, share found with legs only): round 1 53.9 %, round 2 52.5 %. Whole person: about 90 %.
  - Round 3 data (`data/merged_v3`, `raptor-detection/results/merge_report_merged_v3.md`), not trained:
    - Train: 15,869 images (round 2: 12,504) with person 22,382 / rc_car 6,116 / rover 4,854 boxes (round 2: 18,489 / 6,116 / 4,116).
    - New train images: Jackal 481, legs-finder 1,000, human-lower-limb 800, synthetic lower-body crops 1,084
      (742 from COCO, 342 from the Liam lab).
    - Val: 3,412 images; test: 1,404 images.
    - Pseudo-labels: 4,439 person boxes in 2,960 images.
- **Problems / open questions:**
  - **PC sleep:** the PC slept from 10:37 to 22:19 during round-2 training (epoch 10). Training resumed without loss, but
    Ultralytics reports 15.6 h. On AC power, lid and power button must be set to "Do nothing".
  - **Roboflow limit:** accounts younger than 30 days may export only 20 datasets per week from other workspaces. The limit was
    reached on 2026-11-30, so the feet dataset is unchecked.
  - **Bug found in the round-3 data check:**
    - The synthetic crops dropped the chosen person's box when more than 75 % of them was cut away (`cut_range` up to 80 % but
      `min_visible` 25 %). 9 % of the crops had visible legs without a box.
    - Fixed: the chosen person is now always kept and `min_visible` is 0.15. The data was rebuilt.
  - **Other data artefacts:**
    - The human-lower-limb train copies contain Roboflow's box-level rotation artefacts.
    - Some Jackal frames show another, unlabelled robot; the Liam lab also has unlabelled robots.
  - **Scores are optimistic:** val/test come from the same public datasets.
  - **Main gaps:** people seen from the hips down (about half found with legs only) and rover variety.
- **Next steps:**
  - Start round-3 training after my OK (65 epochs on `data/merged_v3`). Then compare it with round 2 on the round-3 split and
    rerun the lower-body test.
  - Step 10 live demo with the round-2 model at 720p, `track_buffer` about 90.
  - Upload the weights to Google Drive.
  - Ask the instructor about the target and the obstacles.
  - Record our own images with the Pi Camera v2 at robot height.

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
