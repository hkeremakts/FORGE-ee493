# RAPTOR – Detection Round 2: F1TENTH RC Cars

> **Update 2026-12-02:** round 3 was trained (section 8). On the same round-3 images it beats round 2 for person
> (val mAP50-95 0.602 → 0.685) and rover (0.766 → 0.840), and is equal for rc_car. It is now the current model. See
> [`round3_report.md`](round3_report.md).

**Owner:** Hüseyin Kerem Aktaş (Target and Obstacle Detection)
**Date:** 2026-12-01 (trained 2026-11-30)
**Related requirements:** FR4.2 (detect the target ≤ 2 s), FR4.3 (keep target in FOV ≥ 90 %), FR4.4 (reacquire ≤ 3 s)
**Builds on:** [`first_model_report.md`](first_model_report.md) (round 1) · plan: [`../PLAN.md`](../PLAN.md), "Training rounds"

---

## 1. Summary

- Round 2 uses the round-1 YOLO26s recipe with **one new dataset**: F1TENTH. It contains 1:10 race cars indoors,
  many of them filmed from floor level, as our robot will see them. Training ran 65 epochs instead of 100.
- **RC car accuracy rose sharply.** Both models were tested on the same images:
  - rc_car mAP50-95 went from **0.630 to 0.733** on val and from **0.630 to 0.729** on test.
  - On the F1TENTH images alone it went from **0.339 to 0.814**.
- **Nothing was lost.** Person and rover stay within ±0.01 on every source dataset.
- **Speed is unchanged** (66–74 FPS for a single image, including loading).
- **No improvement for people seen only from the hips down.** This was expected, because round 2 adds no such data.
  It is the main goal of round 3.
- **Recommendation:** `runs/yolo26s_f1tenth_e65/weights/best.pt` replaces the round-1 YOLO26s as the current best model.
  It stays provisional until the live demo (PLAN step 10).

## 2. What changed

| | Round 1 (YOLO26s) | Round 2 |
|---|---|---|
| Data | 7 public datasets | + `rc_car_f1tenth` (Roboflow, CC BY 4.0, v3 = original images without augmentation) |
| Images train / val / test | 11,784 / 2,208 / 899 | 12,504 / 2,472 / 1,007 |
| Boxes train: person / rc_car / rover | 18,054 / 5,410 / 4,116 | 18,489 / 6,116 / 4,116 |
| Boxes val: person / rc_car / rover | 2,658 / 893 / 1,004 | 2,789 / 1,155 / 1,004 |
| Person pseudo-labels (yolo11x, conf 0.5) | 3,530 boxes in 2,275 images | 4,134 boxes in 2,657 images (F1TENTH: 604 boxes in 382 of its 1,092 images) |
| Epochs | 100 | **65** |

Everything else is identical: COCO-pretrained `yolo26s.pt`, batch 16, imgsz 640, seed 0, patience 20, mosaic off for
the last 10 epochs, default augmentation. Why 65 epochs: in round 1 both models were within 0.01 of their best by
epoch 48–49.

**Why the round-1 numbers look lower here:** the round-1 report evaluated on the round-1 val split (2,208 images). Here
both models run on the round-2 split, which is the round-1 split plus 264 F1TENTH images (val) and 108 (test). The
round-1 model fails on many of the new low-camera cars, so its val mAP50-95 drops from 0.731 to 0.704.

## 3. Training

- **Time:** 65 epochs at about 208 s each (round 1: 195 s; round 2 has 6 % more images). That is about **3.9 h of real
  training**.
- **Sleep pause:** Ultralytics reports 15.6 h. This includes a pause of about **11.7 h**: the PC went to sleep at 10:37
  during epoch 10 and woke at 22:19, so epoch 10 alone took 42,352 s. Training continued normally afterwards and nothing
  was lost.
- **Curve:**
  - Val mAP50-95 was within 0.01 of its best by epoch 36. The best is epoch 53 (0.740) and the last epoch gives 0.737.
  - Switching mosaic off (epochs 56–65) gave no gain.
  - The val classification loss rose slightly after epoch 50 (0.512 → 0.526), so overfitting is just starting. It does
    no harm, because `best.pt` is from epoch 53.
- **Conclusion:** 65 epochs is enough for this data size. Keep 65 for round 3 (about 15 % more images).

## 4. Same images, both models

Files: [`round2_comparison_val.md`](round2_comparison_val.md), [`round2_comparison_test.md`](round2_comparison_test.md)
(made by `scripts/evaluate.py`).

**Val split (2,472 images)**

| Model | mAP50-95 | mAP50 | Precision | Recall | person | rc_car | rover | FPS |
|---|---|---|---|---|---|---|---|---|
| Round 1 YOLO26s | 0.704 | 0.911 | 0.938 | 0.868 | 0.657 | 0.630 | 0.825 | 71.8 |
| **Round 2 YOLO26s** | **0.741** | **0.941** | 0.955 | 0.906 | **0.666** | **0.733** | 0.825 | 73.9 |

**Test split (1,007 images, never used during training)**

| Model | mAP50-95 | mAP50 | Precision | Recall | person | rc_car | rover | FPS |
|---|---|---|---|---|---|---|---|---|
| Round 1 YOLO26s | 0.728 | 0.933 | 0.958 | 0.898 | 0.737 | 0.630 | 0.816 | 66.9 |
| **Round 2 YOLO26s** | **0.762** | **0.968** | 0.970 | 0.944 | **0.745** | **0.729** | 0.813 | 65.6 |

- The class columns are mAP50-95.
- FPS is for one image at a time, including image loading. Differences under about 5 FPS are measurement noise.
- On test, rc_car recall went from 0.79 to 0.93: the round-1 model missed about one RC car in five, round 2 misses one in
  fourteen.

## 5. Per source dataset (val)

File: [`round2_per_source.md`](round2_per_source.md). mAP50-95 per source and class, same val images for both models.

| Source | Class | Boxes | Round 1 | Round 2 | Change |
|---|---|---|---|---|---|
| rc_car_f1tenth | rc_car | 262 | 0.339 | **0.814** | **+0.475** |
| rc_car_f1tenth | person | 131 | 0.680 | 0.802 | +0.122 |
| rc_car_cranfield | rc_car | 211 | 0.549 | 0.548 | 0.000 |
| rc_car_cranfield | person | 41 | 0.601 | 0.668 | +0.067 |
| rc_car_hugo | rc_car | 682 | 0.764 | 0.758 | −0.006 |
| rc_car_hugo | person | 251 | 0.718 | 0.706 | −0.012 |
| rover_robomaster | rover | 751 | 0.769 | 0.764 | −0.005 |
| rover_robomaster | person | 253 | 0.882 | 0.890 | +0.008 |
| rover_turtlebot2 | rover | 207 | 0.987 | 0.994 | +0.007 |
| rover_turtlebot2 | person | 51 | 0.895 | 0.890 | −0.005 |
| rover_turtlebot_liam | rover | 46 | 0.930 | 0.926 | −0.004 |
| rover_turtlebot_liam | person | 56 | 0.856 | 0.847 | −0.009 |
| person_cctv_indoor | person | 970 | 0.715 | 0.712 | −0.003 |
| coco_person | person | 1,036 | 0.504 | 0.514 | +0.010 |

- The whole gain comes from the new kind of image. The other sources change by 0.012 or less, which is noise on these
  sample sizes. The one exception is Cranfield person (+0.067), which has only 41 boxes.
- Cranfield (1:10 trucks in a large hall, often small and far away) is now the weakest RC car source at 0.55.
- Person boxes in the RC car and rover datasets are yolo11x pseudo-labels, except the Liam lab (hand-labelled). Small sets (41–56 boxes) are noisy, and the
  person score there partly measures agreement with yolo11x.
- COCO person (crowds, very small people) stays the hardest person source. Our scenes will have one or two people.

## 6. Lower-body test

File: [`lowerbody_test.md`](lowerbody_test.md) (made by `scripts/eval_lowerbody.py`).

- **Test set:** 217 large, fully visible people (at least 40 % of the image height) from the val images of COCO and the
  Liam TurtleBot lab.
- **Method:** the top of each image is cut away to mimic a low camera at 1–2 m. A person counts as found at confidence
  ≥ 0.25 and IoU ≥ 0.5.

| Model | Whole person | Torso + legs (top 40 % cut) | Hips + legs (top 60 % cut) | Legs only (top 75 % cut) |
|---|---|---|---|---|
| Round 1 YOLO26s | 91.2 % | 83.4 % | 71.4 % | 53.9 % |
| Round 2 YOLO26s | 89.9 % | 81.1 % | 71.4 % | 52.5 % |

Both models are equal; the differences are 0–5 of 217 people. **When only the legs are visible, about half the people are
missed.** This is the biggest weakness for following a person with a low camera.

An earlier quick test in `dataset_search_2026-11-30.md` gave 51 % for legs only. It used a looser selection (310 people).
From now on `scripts/eval_lowerbody.py` with its default settings is the reference, so every round is measured the same way.

## 7. Conclusion

- **Keep F1TENTH.** It gives a large gain on low-camera RC cars and no loss anywhere else.
- **Round 2 is the current best model** (provisional, until the live demo).
- **Open gaps:**
  - people seen from the hips down (about 53 % found with legs only);
  - rover variety (RoboMaster and TurtleBot only).
- **Caveat:** val and test still come from the same public datasets, partly neighbouring video frames, so all scores are
  optimistic. Our own arena images are needed as an independent test set.

## 8. Next step: round 3

The round-3 data is built in `data/merged_v3`. It adds ASL Jackal (a second rover type), legs-finder and human-lower-limb
(legs from a low camera) and synthetic lower-body crops. Numbers and checks: [`merge_report_merged_v3.md`](merge_report_merged_v3.md).

- **Size:** 15,869 train images (round 2: 12,504). Boxes: person 22,382, rc_car 6,116, rover 4,854.
- **Sample-sheet check (2026-12-01):**
  - legs-only boxes now reach the top edge;
  - the human-lower-limb toolbar and black side bars are cropped away;
  - Jackal is boxed correctly.
- **Bug fixed before the final build:** 9 % of the synthetic crops had lost the person's box although the legs were still
  visible.

**Training waits for Hüseyin's OK.** It should take about 5 h, given 27 % more images than round 2. Command:

```powershell
python scripts/train.py --model yolo26s.pt --name yolo26s_round3 --epochs 65 --data data/merged_v3/raptor.yaml
```

Then:
- compare round 2 and round 3 on the round-3 val/test split (`evaluate.py --data data/merged_v3/raptor.yaml`);
- run `scripts/eval_lowerbody.py` again;
- check that the RC car and rover scores per source do not drop.
