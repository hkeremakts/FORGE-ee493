# RAPTOR – Detection Round 4: People Seen from Ground Level

**Date:** 2026-12-12 · **Author:** Hüseyin Kerem Aktaş (with Claude Code) · **Requirements:** FR4.2, FR4.3
**Builds on:** [`round3_report.md`](round3_report.md) (round 3) · data: [`dataset_search_2026-11-30.md`](dataset_search_2026-11-30.md)
(third search), [`merge_report_merged_v4.md`](merge_report_merged_v4.md) · plan: [`../PLAN.md`](../PLAN.md), "Training rounds"

## 1. Summary

Round 4 targets the lower half of people seen from a camera near the ground, as on our robot (camera planned at about
0.25 m; at the 1–2 m following distance it sees the legs up to the hips).

- **Better for people seen only from the hips or knees down; nothing lost elsewhere.**
  - Lower-body test on unseen scenes (217 people): legs only 54.4 → **59.4 %**, hips + legs 76.0 → **78.3 %**.
  - Robot-view test (808 people, held-out InOutDoorPeople sequence): legs only 70.5 → **88.0 %**, hips + legs
    87.6 → **95.0 %** (not fully independent for round 4, see section 6).
  - Person mAP50-95 on the same images: val 0.614 → **0.658**, test 0.581 → **0.712**.
  - rc_car and rover unchanged; same speed. On the old round-3 test split both models score 0.772.
- **Recommendation:** round 4 becomes the current model (provisional until the live demo):
  `runs/yolo26s_round4/weights/best.pt`.

## 2. What changed

Same model (YOLO26s from COCO weights), same settings (imgsz 640, batch 16, seed 0, 65 epochs, patience 20). Only the
training data changed: `data/merged_v4` = everything from round 3, unchanged, plus three new parts.

| New part | train | val | test | What it shows |
|---|---|---|---|---|
| InOutDoorPeople frames (`person_inoutdoor`) | 846 | 267 | 502 | Kinect on a mobile robot (about 1 m), people walking, often from behind, lab hall / corridors / outdoors, midday and dusk. Split by video sequence. Missing people filled in with yolo11x pseudo-labels |
| COCO legs crops (`lowerbody_coco_legs`) | 2,500 | – | – | COCO train2017 people whose ankles and a knee are marked visible, cut as our camera would see them |
| InOutDoorPeople crops (`lowerbody_inoutdoor`) | 444 | 150 | – | The robot frames cut further down to our camera's view |
| **Total images** | **19,659** (round 3: 15,869) | **3,829** (3,412) | **1,906** (1,404) | |

**Low-camera crops:** each crop draws a camera height (0.10–0.40 m) and a distance (0.4–1.8 m). A level camera with the Pi
camera's vertical FOV (48.8°) then sees a 1.7 m person up to h + d·tan(24.4°); everything above is cut away, and the crop
bottom is where the camera's lower image edge would be. Cuts are limited to 20–70 % of the person's height (no
shins/feet-only views, decision 2026-12-12). Measured: 78 % of the COCO crops and 80 % of the InOutDoor crops cut 40–70 %.

**Same old images:** all round-3 val/test images (and the round-3 crops) are in the round-4 split unchanged, so both
models are compared on the same images below.

## 3. Training

- 65 epochs in 5.9 h (327 s per epoch; round 3: 267 s, 24 % more images). Run in a separate PowerShell window.
- Best epoch 54: val mAP50-95 0.744 (round-4 val set). Within 0.01 of the best from epoch 30 on.
- Val classification loss lowest 0.528, last 0.558: slight overfitting late in training, as in round 3; `best.pt` is
  taken from the best epoch, so this does not affect the result.

## 4. Same images, both models

Files: [`round4_comparison_val.md`](round4_comparison_val.md), [`round4_comparison_test.md`](round4_comparison_test.md)
(`scripts/evaluate.py --data data/merged_v4/raptor.yaml [--split test]`).

| Split | Model | mAP50-95 | mAP50 | P | R | person | rc_car | rover | FPS |
|---|---|---|---|---|---|---|---|---|---|
| val (round 4) | Round 3 | 0.731 | 0.948 | 0.954 | 0.915 | 0.614 | 0.739 | 0.840 | 70.2 |
| val (round 4) | **Round 4** | **0.744** | 0.948 | 0.956 | 0.914 | **0.658** | 0.735 | 0.838 | 74.0 |
| test (round 4) | Round 3 | 0.713 | 0.962 | 0.973 | 0.938 | 0.581 | 0.724 | 0.834 | 69.4 |
| test (round 4) | **Round 4** | **0.754** | 0.967 | 0.967 | 0.940 | **0.712** | 0.720 | 0.830 | 72.7 |
| test (round 3) | Round 3 | 0.772 | 0.966 | 0.967 | 0.943 | 0.758 | 0.725 | 0.834 | 87.0 |
| test (round 3) | Round 4 | 0.772 | 0.965 | 0.961 | 0.942 | 0.765 | 0.720 | 0.830 | 85.6 |

- The person gain on the round-4 test split comes from the new robot-view test sequence (502 images); on the old round-3
  test split both models are equal. rc_car and rover differ by 0.005 or less.
- FPS is a single-image timing on the laptop GPU and varies between runs by about ±15 %.

## 5. Per source dataset (val)

File: [`round4_per_source.md`](round4_per_source.md). mAP50-95 per class on each source's val images.

| Source | Class (boxes) | Round 3 | Round 4 |
|---|---|---|---|
| InOutDoorPeople frames | person (911) | 0.455 | **0.572** |
| InOutDoorPeople crops | person (342) | 0.430 | **0.557** |
| Round-3 crops of COCO val / Liam lab (never trained on) | person (271) | 0.477 | **0.523** |
| Liam lab (hand-labelled) | person (56) | 0.817 | 0.856 |
| Cranfield | person (41, pseudo) / rc_car (211) | 0.610 / 0.574 | 0.688 / 0.550 |
| F1TENTH | person (131, pseudo) | 0.802 | 0.830 |
| TurtleBot2 | person (51, pseudo) | 0.888 | 0.793 |
| legs-finder / human-lower-limb | person (446 / 220) | 0.964 / 0.413 | 0.966 / 0.416 |
| all other sources and classes | | | within ±0.016 |

- **TurtleBot2 person −0.095 is not a loss:** the 51 boxes are one seated person (in a chair) in neighbouring frames.
  Both models find all 51 (IoU ≥ 0.5). The yolo11x pseudo-label boxes include the chair; round 4 boxes only the person,
  so it agrees less with yolo11x (mean IoU 0.90 vs 0.94).
- **Cranfield rc_car −0.024** (211 boxes): the only class drop beyond ±0.016; watch it in the next round.
- **human-lower-limb stays hard (0.416):** floor-level camera, walking legs, dim mall/corridor light.

## 6. Lower-body tests

File: [`lowerbody_test.md`](lowerbody_test.md) (`scripts/eval_lowerbody.py`). The top of each image is cut away to mimic a
low camera; a person counts as found at confidence ≥ 0.25 and IoU ≥ 0.5.

**Unseen scenes** (same 217 people as in rounds 1–3: COCO val2017 and the Liam lab; round 3 reproduced its earlier
numbers exactly):

| Model | Whole person | Torso + legs (40 % cut) | Hips + legs (60 % cut) | Legs only (75 % cut) |
|---|---|---|---|---|
| Round 3 | 90.8 % | 86.2 % | 76.0 % | 54.4 % |
| **Round 4** | **92.2 %** | 85.7 % | **78.3 %** | **59.4 %** |

**Robot view** (new: 808 people in the held-out InOutDoorPeople test sequence, 744 hand-labelled, 64 pseudo-labelled):

| Model | Whole person | Torso + legs | Hips + legs | Legs only |
|---|---|---|---|---|
| Round 2 | 98.3 % | 94.6 % | 78.7 % | 57.7 % |
| Round 3 | 98.4 % | 95.7 % | 87.6 % | 70.5 % |
| **Round 4** | 98.5 % | 95.9 % | **95.0 %** | **88.0 %** |

- **Unseen scenes:** 11 more of the 217 people are found with legs only (+5.0 points), 5 more with hips + legs; torso +
  legs is one person fewer. A real but moderate gain: COCO-style scenes seen from eye height stay hard when cut to the legs.
- **Robot view:** the largest gain of any round (legs only +17.5 points). Caveat: round 4 trained on the other sequences
  of InOutDoorPeople, i.e. the same buildings and probably the same people (different time of day and route). For round
  4 this test is therefore not fully independent; it shows that the model can now handle this viewpoint, not that it
  generalises to any building.
- With our camera at about 0.25 m and the target 1–2 m away, the relevant columns are "hips + legs" and "torso + legs".

## 7. Conclusion

- **Round 4 is the new best model** (provisional until the live demo): `runs/yolo26s_round4/weights/best.pt`. Better for
  partly visible people on every test that includes them, equal on everything else, same speed.
- **Still open:**
  - legs only on unseen eye-height scenes: 59 %;
  - the true test is our own camera at robot height in the arena; all public test sets are approximations;
  - val/test still come from the same public datasets (partly neighbouring video frames), so the mAP scores are
    optimistic.

## 8. Next steps

- Replace the model in the repository and in the demo with round 4 (`weights/`, `SETUP.md`); note that the Test Document
  names `raptor_yolo26s_round3.pt` with its SHA-256.
- Live detection + tracking demo (PLAN step 10) with round 4.
- Own Pi-camera recordings at robot height (person from behind, legs up to the hips): first as an independent test set,
  then as training data.
- Optional: YOLO26m with the same data (speed headroom: [`fps_benchmark.md`](fps_benchmark.md)).
