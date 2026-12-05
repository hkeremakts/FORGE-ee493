# RAPTOR – First Detection Model: Results Report

> **Update 2026-12-01:** round 2 (+ F1TENTH RC cars) is better for rc_car (val mAP50-95 0.630 → 0.733 on the same images)
> and equal for person and rover. It is now the current model. See [`round2_report.md`](round2_report.md).

**Owner:** Hüseyin Kerem Aktaş (Target and Obstacle Detection)
**Date:** 2026-11-30
**Related requirements:** FR4.2 (detect the target ≤ 2 s), FR4.3 (keep target in FOV ≥ 90 %), FR4.4 (reacquire ≤ 3 s)
**Plan followed:** [`../PLAN.md`](../PLAN.md), steps 1–9 (step 10, the live demo, is still open)

---

## 1. Summary

- We fine-tuned two COCO-pretrained YOLO models to detect the three possible RAPTOR targets: **person**,
  **rc_car** and **rover**. The models are **YOLO11s** and **YOLO26s**, trained with identical settings on
  the same merged dataset of 11,784 training images.
- **Both models work for all three classes.** On the validation split, every class reaches mAP50 ≥ 0.87,
  and both models run far above the 30 FPS real-time requirement.
- **Recommendation: YOLO26s.** It has the higher mAP50-95 for **every class** on the validation split
  (person +0.017, rc_car +0.024, rover +0.002) and is equal or better on the separate test split, at the
  same speed. The margin is small (1–2 points), so the final choice should be confirmed in the live demo
  with our own camera (PLAN step 10).
- **The scores are optimistic.** The validation and test images come from the same public datasets as the
  training images. Some of them are video frames that are almost identical to training frames. None of the
  datasets show our arena, our camera height or the real target. Expect lower numbers on our own images.

| Model | mAP50-95 (val) | person | rc_car | rover | mAP50-95 (test) | FPS |
|---|---|---|---|---|---|---|
| YOLO11s | 0.717 | 0.638 | 0.688 | 0.823 | 0.747 | 57–78 |
| **YOLO26s** | **0.731** | **0.655** | **0.712** | **0.825** | **0.751** | 61–75 |

---

## 2. What was trained

| Item | Value |
|---|---|
| Task | Object detection, 3 classes: `person` (0), `rc_car` (1), `rover` (2) |
| Method | Fine-tuning COCO-pretrained weights (`yolo11s.pt`, `yolo26s.pt`) |
| Models | YOLO11s: 9.41 M parameters, 21.4 GFLOPs. YOLO26s: 9.47 M parameters, 20.8 GFLOPs |
| Settings (identical for both) | 100 epochs, early stopping patience 20, batch 16, image size 640, optimizer `auto` (lr0 0.01), seed 0, mixed precision |
| Augmentation | Ultralytics defaults: mosaic (switched off for the last 10 epochs), colour jitter (HSV), shift ±10 %, scale ±50 %, horizontal flip |
| Hardware | Windows 10, NVIDIA RTX 3060 Laptop GPU (6 GB), Python 3.12, PyTorch 2.14.1 + CUDA 12.6, Ultralytics 8.4.220 |
| Training time | YOLO11s 4.6 h, YOLO26s 5.4 h. Neither run stopped early. |

### Dataset
Seven public datasets were merged into one 3-class dataset (details in [`merge_report.md`](merge_report.md)):

| Class | Sources |
|---|---|
| person | COCO val2017 person subset, CCTV indoor person (Roboflow), plus the labelled people in the TurtleBot "Liam" set |
| rc_car | RC car detection (Hugo), RC car dataset (Cranfield) |
| rover | TurtleBot2, TurtleBot (Liam), RoboMaster |

| Split | Images | person boxes | rc_car boxes | rover boxes |
|---|---|---|---|---|
| train | 11,784 | 18,054 | 5,410 | 4,116 |
| val | 2,208 | 2,658 | 893 | 1,004 |
| test | 899 | 901 | 448 | 465 |

**Pseudo-labels for people.** The RC car and rover images sometimes show people who were never labelled. To
stop the model from learning that people are background, a large COCO model (`yolo11x`, confidence ≥ 0.5)
added 3,530 person boxes to these images.

---

## 3. How to read the metrics

| Metric | Meaning |
|---|---|
| **IoU** (Intersection over Union) | How well a predicted box overlaps the true box: overlap area ÷ combined area. 1 = perfect match. A prediction counts as correct only if its IoU is above a threshold. |
| **Precision (P)** | Of all the boxes the model drew, the share that were correct. Low precision means false alarms. |
| **Recall (R)** | Of all the real objects, the share the model found. Low recall means missed objects. |
| **AP / mAP** | AP summarises precision and recall over all confidence thresholds into one number per class. mAP is the mean over our 3 classes. |
| **mAP50** | mAP at IoU 0.5: "did it find the object?" A roughly placed box is enough. |
| **mAP50-95** | mAP averaged over IoU 0.50, 0.55 … 0.95: "is the box also tight?" Always lower than mAP50. |

For RAPTOR, mAP50-95 is the more important number. The robot steers using the box centre and could estimate
distance from the box size, so a loose box makes following noisy. Per PLAN.md we compare **per class**,
because a good average can hide one weak class.

---

## 4. Results

### 4.1 Validation split (2,208 images; PLAN step 9 default)
Source: [`comparison.md`](comparison.md)

| Model | mAP50-95 | mAP50 | Precision | Recall | mAP50-95 person | mAP50-95 rc_car | mAP50-95 rover | FPS |
|---|---|---|---|---|---|---|---|---|
| YOLO11s | 0.717 | 0.931 | 0.932 | 0.906 | 0.638 | 0.688 | 0.823 | 78.2 |
| YOLO26s | **0.731** | **0.939** | **0.950** | 0.905 | **0.655** | **0.712** | **0.825** | 74.5 |

### 4.2 Test split (899 images, never used during training)
Source: [`comparison_test.md`](comparison_test.md)

| Model | mAP50-95 | mAP50 | Precision | Recall | mAP50-95 person | mAP50-95 rc_car | mAP50-95 rover | FPS |
|---|---|---|---|---|---|---|---|---|
| YOLO11s | 0.747 | 0.958 | **0.969** | 0.930 | 0.738 | 0.685 | **0.817** | 56.6 |
| YOLO26s | **0.751** | **0.961** | 0.960 | **0.938** | **0.740** | **0.699** | 0.816 | 60.6 |

Why the test split matters as well:
- The validation split was used to pick the best epoch (`best.pt`), so it is slightly favoured. The test
  split was never seen during training.
- Not every dataset has a test split. In particular there is **no COCO** in it, so the test split has
  fewer crowded scenes.

### 4.3 Speed
- **FPS** is measured as single-image prediction on the training laptop's GPU, including loading the image
  and pre- and post-processing. It ranged from 57 to 78 FPS depending on the split, because image sizes
  and disk reads differ.
- The speed differences between the two models are within measurement noise.
- The pure network time is about 3.3 ms per image for both models (from the training logs).
- Both models are **well above the 30 FPS requirement**, so speed doesn't decide between them.

### 4.4 Per-class discussion
- **person (weakest class, 0.64–0.66 on val).** Most person validation images are from COCO, which contains
  crowds, very small people in the background and half-hidden people. These are hard to box precisely. On
  the test split, which has no COCO images, person reaches 0.74. For RAPTOR, with one person a few metres
  in front of the robot, the person class is therefore better than the validation number suggests.
  Caveat: some test "ground-truth" person boxes are the `yolo11x` pseudo-labels, so that part partly
  measures agreement with `yolo11x`.
- **rc_car (0.69–0.71).** This looks realistic. Most of the gain from YOLO26s is in this class (+0.024 val,
  +0.014 test).
- **rover (0.82, precision ≈ 1.0).** This is too good to fully trust:
  - 751 of the 1,004 rover validation images (and 376 of 459 test images) are RoboMaster video frames, so
    the rover score mostly measures RoboMaster.
  - Neighbouring frames of the same videos are very likely spread over train, val and test.
  - Every rover image contains exactly one rover.
  
  Real rover performance on new scenes is likely lower.

### 4.5 Confusion matrices (validation)
![YOLO26s confusion matrix](figures/yolo26s/confusion_matrix_normalized.png)

The matrix is normalised per column (true class). The values are for YOLO26s; YOLO11s figures follow in
brackets.
- **Correctly found:** person 0.94 (0.95), rc_car 0.97 (0.96), rover 1.00 (1.00).
- **Classes are almost never mixed up.** rc_car was predicted as person in 1 % of cases. rover and rc_car
  were never confused.
- **Missed objects** (background row): person 6 % (5 %), rc_car 2 % (3 %).
- **The "background" column** shows which class the false alarms were predicted as: 84 % person (80 %),
  12 % rc_car (17 %), 4 % rover (2 %). Most false alarms are people. Some of them are probably real but
  unlabelled people, for example in COCO crowds or in images where the pseudo-labeller wasn't confident
  enough, so not all of them are real errors.

YOLO11s matrix: [`figures/yolo11s/confusion_matrix_normalized.png`](figures/yolo11s/confusion_matrix_normalized.png).
Precision-recall curves: [YOLO11s](figures/yolo11s/BoxPR_curve.png), [YOLO26s](figures/yolo26s/BoxPR_curve.png).

---

## 5. Training curves – did it overfit?

![Validation mAP50-95 per epoch](figures/map_per_epoch.png)

- **Warm-up dip (epochs 1–3).** During the first 3 epochs the learning rate is ramped up, which shakes up
  the pretrained weights. The models were back above their epoch-1 score by epoch 9 (YOLO11s) and epoch 11
  (YOLO26s).
- **YOLO26s leads from the start.** It was ahead of YOLO11s in all 100 epochs, so the difference is
  consistent and not one lucky epoch.
- **Plateau from about epoch 50–60.** Both models were within 0.01 of their final best by epoch 48–49 and
  within 0.005 by epoch 53–58. The last 40 epochs added almost nothing. The best epochs were 89 (YOLO11s)
  and 87 (YOLO26s).

![Box loss, training vs validation](figures/loss_train_val.png)

- **No harmful overfitting.** Overfitting would show as a validation loss that rises again while the
  training loss keeps falling, together with a falling mAP. That didn't happen. The validation loss
  flattened at about epoch 60 and stayed flat, and validation mAP stayed at its best level until the end.
  In addition, `best.pt` is always the epoch with the best validation score.
- **Growing train/val gap at the end.** The training loss kept falling after epoch 60 while the validation
  loss didn't. The model was still getting better on its training images but no longer on new ones. This
  is the beginning of memorisation, and it's why more epochs wouldn't help.
- **Mosaic-off effect (epoch 91).** When mosaic augmentation is switched off for the last 10 epochs, the
  training loss drops sharply (YOLO11s 0.82 → 0.73, YOLO26s 0.91 → 0.78). The training images simply
  become easier; the model isn't learning more. Validation mAP didn't improve in these 10 epochs.
- **Conclusion.** About 60 epochs would have given the same result and saved about 2 hours per model.

Ultralytics' full training plots: [YOLO11s](figures/yolo11s/results.png), [YOLO26s](figures/yolo26s/results.png).
Raw per-epoch numbers: `figures/<model>/results.csv`.

---

## 6. Limitations

1. **Same-source evaluation.** Validation and test images come from the same datasets (and partly the same
   videos) as the training images. The scores measure how well the model knows these datasets, not our
   arena. This is the most important caveat.
2. **Domain gap.** No dataset matches our robot's low camera height, our arena, the lighting or the actual
   rover or RC car that will be used.
3. **Rover is mostly RoboMaster.** A TurtleBot-like or custom rover may be detected much worse.
4. **Unlabelled objects.** Other robots in the TurtleBot "Liam" lab are unlabelled and were learned as
   background. Some unlabelled or uncertain people remain in the RC car and rover images.
5. **Tracking isn't evaluated yet.** FR4.3 and FR4.4 depend on the tracker as well as the detector.
   BoT-SORT's default `track_buffer` is 30 frames (about 1 s at 30 FPS), but FR4.4 allows up to 3 s to
   reacquire, so the buffer has to be longer.

---

## 7. Next steps

1. **PLAN step 10 – live demo (needs Hüseyin at the PC).** Run `scripts/demo.py` with
   `runs/yolo26s_baseline/weights/best.pt` on the webcam. Test a person walking in and out of view
   (reacquisition, FR4.4) and, if available, an RC car. Try a longer BoT-SORT `track_buffer`
   (about 90 frames ≈ 3 s).
2. **Confirm the model choice** after the demo. If YOLO26s doesn't behave better than YOLO11s on our camera,
   either model is acceptable; the measured difference is small.
3. **Upload the weights** (`best.pt` of both runs, about 20 MB each) to the team Google Drive and link them in
   `../../README.md`. Weights are not committed to Git.
4. **Own arena data.** Photograph the real target and obstacles from the robot's camera height, label a few
   hundred images, and use them first as an **independent test set** (the only honest score), then as
   training data. Retrain from the best weights.
5. **Training budget.** Future runs need about 60 epochs (or patience about 10–15) instead of 100.
6. **After the first real-data test:** tune augmentation (motion blur, stronger scaling for distant
   targets), decide on obstacle handling (generic `obstacle` class vs. class-agnostic detection), and ask
   the instructor which target and obstacles will be used.

---

### Reproducing the numbers
```powershell
python scripts/train.py --model yolo11s.pt --name yolo11s_baseline
python scripts/train.py --model yolo26s.pt --name yolo26s_baseline
python scripts/evaluate.py runs/yolo11s_baseline/weights/best.pt runs/yolo26s_baseline/weights/best.pt --split test   # → comparison_test.md
python scripts/evaluate.py runs/yolo11s_baseline/weights/best.pt runs/yolo26s_baseline/weights/best.pt                # → comparison.md
```
Note: the precision and recall printed at the end of the training logs differ slightly from `evaluate.py`
(e.g. YOLO11s P 0.947 vs 0.932) because the two validations run with slightly different settings. mAP is
identical; this report uses the `evaluate.py` numbers.
