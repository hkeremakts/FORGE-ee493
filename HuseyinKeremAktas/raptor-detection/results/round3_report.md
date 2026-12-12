# RAPTOR – Detection Round 3: Second Rover Type and Low-Camera Legs

**Owner:** Hüseyin Kerem Aktaş (Target and Obstacle Detection)
**Date:** 2026-12-02
**Related requirements:** FR4.2 (detect the target ≤ 2 s), FR4.3 (keep target in FOV ≥ 90 %), FR4.4 (reacquire ≤ 3 s)
**Builds on:** [`round2_report.md`](round2_report.md) (round 2) · plan: [`../PLAN.md`](../PLAN.md), "Training rounds"
**Update 2026-12-12:** round 4 is better for partly visible people, see [`round4_report.md`](round4_report.md).

---

## 1. Summary

- Round 3 uses the round-2 recipe (YOLO26s, 65 epochs) with four new sources:
  - **ASL Jackal:** a second rover type, filmed from a floor-level camera;
  - **legs-finder** and **human-lower-limb:** people's legs filmed from a low camera;
  - **synthetic lower-body crops** of fully labelled COCO and Liam-lab people.
- **Better overall.** Both models were tested on the same round-3 images:
  - mAP50-95 rose from 0.700 to **0.754** on val and from 0.709 to **0.772** on test.
  - **Person:** 0.602 → 0.685 (val), 0.657 → 0.758 (test).
  - **Rover:** 0.766 → 0.840 (val), 0.741 → 0.834 (test). Jackal alone went from 0.180 to 0.955.
  - **RC car:** unchanged (0.732 → 0.739 val, 0.728 → 0.725 test).
- **The new kinds of image are learned:**
  - legs-finder person: 0.502 → 0.964;
  - human-lower-limb person: 0.321 → 0.413;
  - synthetic crops: 0.344 → 0.477.
  - All old sources stay within ±0.03, except Cranfield person (41 boxes, −0.058; section 5).
- **Lower-body test (independent scenes):** hips + legs 71.4 % → **76.0 %**, torso + legs 81.1 % → **86.2 %**, but legs
  only only 52.5 % → **54.4 %**. People seen from the knees down are still missed about half the time.
- **Speed unchanged** (69–71 FPS for one image including loading; the difference to round 2 is measurement noise).
- **Recommendation:** `runs/yolo26s_round3/weights/best.pt` replaces round 2 as the current model. It stays provisional
  until the live demo (PLAN step 10).

## 2. What changed

| | Round 2 | Round 3 |
|---|---|---|
| Data | 8 public datasets (`data/merged`) | + `rover_jackal_asl`, `person_legs_finder`, `person_lower_limb`, `lowerbody_synth` (`data/merged_v3`) |
| Images train / val / test | 12,504 / 2,472 / 1,007 | 15,869 / 3,412 / 1,404 |
| Boxes train: person / rc_car / rover | 18,489 / 6,116 / 4,116 | 22,382 / 6,116 / 4,854 |
| Boxes val: person / rc_car / rover | 2,789 / 1,155 / 1,004 | 3,791 / 1,155 / 1,159 |
| New train images | – | Jackal 481, legs-finder 1,000, human-lower-limb 800, synthetic crops 1,084 (742 COCO + 342 Liam lab) |
| Epochs | 65 | 65 |

Everything else is identical: COCO-pretrained `yolo26s.pt`, batch 16, imgsz 640, seed 0, patience 20, mosaic off for the
last 10 epochs, default augmentation. How the new sources were prepared (legs boxes extended to the top edge, toolbars and
black bars cropped, crop rules): [`merge_report_merged_v3.md`](merge_report_merged_v3.md) and
[`dataset_search_2026-11-30.md`](dataset_search_2026-11-30.md).

**Why the round-2 numbers look lower here:** the round-2 report evaluated on the round-2 val split (2,472 images). Here both
models run on the round-3 split, which adds 940 val images of the new sources. The round-2 model does badly on them (Jackal,
low-camera legs), so its val mAP50-95 drops from 0.741 to 0.700.

## 3. Training

- **Time:** 65 epochs at about 266 s each (round 2: 208 s; 27 % more images). That is **4.8 h**. The PC did not sleep this
  time.
- **How it was run:** in a separate PowerShell window. A first start from Claude Code was stopped by Claude Code itself
  while the PC was low on RAM. Training needs about 10 GB of RAM during validation: the main process plus 4 training and
  8 validation data loaders. Free RAM fell to about 0.3 GB at times, but the run finished normally.
- **Curve:**
  - Val mAP50-95 was within 0.01 of its best by epoch 33. The best is epoch 55 (0.754); the last epoch gives 0.752.
  - Switching mosaic off (epochs 56–65) gave no gain.
  - The val classification loss rose after epoch 51 (0.501 → 0.542), the same slight overfitting as in round 2. It does
    no harm, because `best.pt` is from epoch 55.
- **Conclusion:** 65 epochs is still enough. 50–55 would give the same result about 1 h faster.

## 4. Same images, both models

Files: [`round3_comparison_val.md`](round3_comparison_val.md), [`round3_comparison_test.md`](round3_comparison_test.md)
(made by `scripts/evaluate.py --data data/merged_v3/raptor.yaml`).

**Val split (3,412 images)**

| Model | mAP50-95 | mAP50 | Precision | Recall | person | rc_car | rover | FPS |
|---|---|---|---|---|---|---|---|---|
| Round 2 YOLO26s | 0.700 | 0.915 | 0.941 | 0.870 | 0.602 | 0.732 | 0.766 | 74.7 |
| **Round 3 YOLO26s** | **0.754** | **0.945** | 0.952 | 0.912 | **0.685** | 0.739 | **0.840** | 69.3 |

**Test split (1,404 images, never used during training)**

| Model | mAP50-95 | mAP50 | Precision | Recall | person | rc_car | rover | FPS |
|---|---|---|---|---|---|---|---|---|
| Round 2 YOLO26s | 0.709 | 0.933 | 0.967 | 0.889 | 0.657 | 0.728 | 0.741 | 72.6 |
| **Round 3 YOLO26s** | **0.772** | **0.966** | 0.967 | 0.943 | **0.758** | 0.725 | **0.834** | 71.3 |

- The class columns are mAP50-95.
- FPS is for one image at a time, including image loading. Differences under about 5 FPS are measurement noise.
- The test split has no COCO and no synthetic crops. Its people come from the CCTV set, legs-finder, human-lower-limb and
  the pseudo-labels. CCTV and the pseudo-labelled sources are unchanged on val (section 5), so the test person gain comes
  from the legs sets.

## 5. Per source dataset (val)

File: [`round3_per_source.md`](round3_per_source.md). mAP50-95 per source and class, same val images for both models.

| Source | Class | Boxes | Round 2 | Round 3 | Change |
|---|---|---|---|---|---|
| **rover_jackal_asl** (new) | rover | 121 | 0.180 | **0.955** | **+0.775** |
| rover_jackal_asl (new) | person | 65 | 0.621 | 0.952 | +0.331 |
| **person_legs_finder** (new) | person | 446 | 0.502 | **0.964** | **+0.462** |
| **person_lower_limb** (new) | person | 220 | 0.321 | **0.413** | +0.092 |
| **lowerbody_synth** (new) | person | 271 | 0.344 | **0.477** | +0.133 |
| lowerbody_synth (new) | rover | 34 | 0.927 | 0.929 | +0.002 |
| coco_person | person | 1,036 | 0.514 | 0.516 | +0.002 |
| person_cctv_indoor | person | 970 | 0.712 | 0.707 | −0.005 |
| rc_car_f1tenth | rc_car | 262 | 0.814 | 0.809 | −0.005 |
| rc_car_f1tenth | person | 131 | 0.802 | 0.802 | 0.000 |
| rc_car_hugo | rc_car | 682 | 0.758 | 0.759 | +0.001 |
| rc_car_hugo | person | 251 | 0.706 | 0.716 | +0.010 |
| rc_car_cranfield | rc_car | 211 | 0.548 | 0.574 | +0.026 |
| rc_car_cranfield | person | 41 | 0.668 | 0.610 | −0.058 |
| rover_robomaster | rover | 751 | 0.764 | 0.762 | −0.002 |
| rover_robomaster | person | 253 | 0.890 | 0.890 | 0.000 |
| rover_turtlebot2 | rover | 207 | 0.994 | 0.993 | −0.001 |
| rover_turtlebot2 | person | 51 | 0.890 | 0.888 | −0.002 |
| rover_turtlebot_liam | rover | 46 | 0.926 | 0.932 | +0.006 |
| rover_turtlebot_liam | person | 56 | 0.847 | 0.817 | −0.030 |

- **New sources:** large gains. Treat the legs-finder (0.964) and Jackal (0.955) scores with care:
  - each was filmed in a few rooms with a few people and robots;
  - val and test come from the same recordings, partly neighbouring frames, so these scores mostly show that the model
    learned these scenes.
  - The independent check is the lower-body test in section 6.
- **human-lower-limb stays hard (0.413):** floor-level camera, walking legs, often dim mall/corridor light.
- **Old sources:** nothing lost. Changes are 0.010 or less, except:
  - Cranfield rc_car +0.026;
  - Cranfield person −0.058 (41 boxes): a small yolo11x pseudo-label set, where the score partly measures agreement with
    yolo11x;
  - Liam person −0.030 (56 hand-labelled boxes).
  - With 41–56 boxes, a few boxes explain these changes. Watch both in the next round.

## 6. Lower-body test

File: [`lowerbody_test.md`](lowerbody_test.md) (made by `scripts/eval_lowerbody.py`, default settings, as in round 2).

- **Test set:** the same 217 large, fully visible people (at least 40 % of the image height) from the val images of COCO
  and the Liam TurtleBot lab. These scenes are different from the legs datasets.
- **Method:** the top of each image is cut away to mimic a low camera. A person counts as found at confidence ≥ 0.25 and
  IoU ≥ 0.5.

| Model | Whole person | Torso + legs (top 40 % cut) | Hips + legs (top 60 % cut) | Legs only (top 75 % cut) |
|---|---|---|---|---|
| Round 1 YOLO26s | 91.2 % | 83.4 % | 71.4 % | 53.9 % |
| Round 2 YOLO26s | 89.9 % | 81.1 % | 71.4 % | 52.5 % |
| **Round 3 YOLO26s** | 90.8 % | **86.2 %** | **76.0 %** | 54.4 % |

- **Torso + legs and hips + legs improved:** 11 and 10 more of the 217 people are found than with round 2.
- **Legs only barely changed:** 4 more people (+1.9 points). With only the shins and feet visible, about half the people are
  still missed.
- **Why the gain is small on unseen scenes** while legs-finder reaches 0.96:
  - the real low-camera legs come from only two datasets with few rooms and people;
  - the synthetic crops come from only 742 COCO images (plus 342 Liam-lab images from one lab).
  - The model has learned those scenes, not legs in general.
- Which cut matches our robot depends on the camera height and the distance to the person. Our own recordings will show it.

## 7. Conclusion

- **Keep all four new sources.** They add a second rover type and help partly visible people, and nothing is lost on the
  old sources.
- **Round 3 is the current best model** (provisional, until the live demo): `runs/yolo26s_round3/weights/best.pt`.
- **Open gaps:**
  - legs only (about 54 % found on unseen scenes);
  - rover variety: RoboMaster, TurtleBot and now Jackal, but not yet the real rover.
- **Caveat:** val and test still come from the same public datasets, partly neighbouring video frames, so all scores are
  optimistic. Our own arena images are needed as an independent test set.

## 8. Next step: round 4 (proposal, not started)

- **More synthetic crops with more variety:** COCO train2017 has 16,685 images with a large, standing, fully labelled
  person; 9,553 of them show at most 3 people. The annotations are cached, and the images can be downloaded one by one
  without the Roboflow limit. Add 2,000–3,000 crops, weighted towards deep cuts (60–80 %). Details:
  [`dataset_search_2026-11-30.md`](dataset_search_2026-11-30.md).
- **Own Pi-camera recordings at robot height:** a teammate walking in front of the camera, from behind and legs only, in
  the arena. Label about 300 frames, use them first as an independent test set, then as training data.
- **Optional:** YOLO26m, as decided after the speed benchmark (26–28 FPS with BoT-SORT at 720p).
- Then compare round 3 and round 4 on the same split and rerun `scripts/eval_lowerbody.py`.
