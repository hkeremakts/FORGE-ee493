# Module test: filled tables

Made by `scripts/eval_module_test.py`, `scripts/eval_rover_photos.py` and `scripts/module_test_tables.py`. Model: round4 (used in Test Document v2), τ = 0.25. Round3 is given for comparison. Recall in % with the 95 % Wilson interval; Error = Actual − Expected. ± is the standard deviation of the single values (sample standard deviation, n − 1), for the bearing MAE that of the absolute errors.

Expected person recall from the round-4 lower-body test (217 people; 100 / 60 / 40 / 25 % visible: 92.2 / 85.7 / 78.3 / 59.4 %), interpolated and rounded down: d = 1 m 78, 2 m 86, 3 m 90, ≥ 4 m 92 %. For the camera used in the test (35 / 56 / 78 / 99 % visible at 1–4 m): 72 / 84 / 88 / 92 %.

**Read first:**
- **The person labels are not hand-drawn.** The boxes were drafted by a standard YOLO11x (COCO) and checked by eye (3 of 294 corrected). That is safe for recall, but IoU and the label-based bearing error may be slightly too good. Check V5 (second annotator, 10 %) passed (2026-12-15). The rover boxes of the first OD-2 attempt (Table OD-2a) were drawn by eye.
- **Bearing error:** "label" = against the centre of the labelled box (detector part only). "Floor mark" = full error against the 0° axis, only possible at the centre marks; it contains the camera direction and how exactly the person stood.
- **Light:** no lux meter. The camera estimates about 120–195 lux; the plan asks for 300–600 lux.
- 36 pictures show part of another person at the left edge (x < 60 px). That strip is ignored: 5 detections (round4) and 3 (round3) there are not counted.

## Table OD-1. Distance and bearing

| Row | d (m) | Planned θ (°) | Measured θ (°) | N | Recall exp. | Recall actual | Error (pp) | IoU exp. | IoU actual | Error | Bearing exp. (°) | Floor-mark MAE (°) | Error | Label MAE (°) | Round3: recall / IoU / label MAE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1.1 | 1 | -25 | -20.5 | 9 | 78 | 100 (70–100) | +22 | 0.65 | 0.84 ± 0.07 | +0.19 | 3 | – | – | 1.16 ± 0.76 | 100 / 0.96 / 0.23 |
| 1.2 | 1 | 0 | -3.6 | 9 | 78 | 100 (70–100) | +22 | 0.65 | 0.86 ± 0.07 | +0.21 | 3 | 3.61 ± 0.76 | +0.61 | 0.59 ± 0.48 | 100 / 0.96 / 0.20 |
| 1.3 | 1 | +25 | 18.7 | 9 | 78 | 100 (70–100) | +22 | 0.65 | 0.91 ± 0.06 | +0.26 | 3 | – | – | 0.89 ± 0.64 | 100 / 0.97 / 0.19 |
| 1.4 | 2 | -25 | -20.5 | 9 | 86 | 100 (70–100) | +14 | 0.65 | 0.89 ± 0.08 | +0.24 | 3 | – | – | 0.64 ± 0.58 | 100 / 0.91 / 0.30 |
| 1.5 | 2 | 0 | -1.1 | 9 | 86 | 100 (70–100) | +14 | 0.65 | 0.92 ± 0.07 | +0.27 | 2 | 1.00 ± 0.61 | -1.00 | 0.27 ± 0.21 | 100 / 0.86 / 0.21 |
| 1.6 | 2 | +25 | 15.4 | 9 | 86 | 100 (70–100) | +14 | 0.65 | 0.92 ± 0.08 | +0.27 | 3 | – | – | 0.20 ± 0.13 | 100 / 0.87 / 0.28 |
| 1.7 | 3 | -25 | -19.0 | 9 | 90 | 100 (70–100) | +10 | 0.70 | 0.95 ± 0.05 | +0.25 | 3 | – | – | 0.25 ± 0.27 | 100 / 0.97 / 0.14 |
| 1.8 | 3 | 0 | -0.3 | 9 | 90 | 100 (70–100) | +10 | 0.70 | 0.97 ± 0.03 | +0.27 | 2 | 0.80 ± 0.38 | -1.20 | 0.08 ± 0.07 | 100 / 0.96 / 0.11 |
| 1.9 | 3 | +25 | 13.5 | 9 | 90 | 100 (70–100) | +10 | 0.70 | 0.96 ± 0.03 | +0.26 | 3 | – | – | 0.08 ± 0.06 | 100 / 0.94 / 0.15 |
| 1.10 | 4 | -25 | -16.8 | 9 | 92 | 100 (70–100) | +8 | 0.75 | 0.98 ± 0.01 | +0.23 | 3 | – | – | 0.02 ± 0.02 | 100 / 0.98 / 0.04 |
| 1.11 | 4 | 0 | -2.2 | 9 | 92 | 100 (70–100) | +8 | 0.75 | 0.99 ± 0.01 | +0.24 | 2 | 2.16 ± 1.06 | +0.16 | 0.04 ± 0.03 | 100 / 0.98 / 0.04 |
| 1.12 | 4 | +25 | 12.0 | 9 | 92 | 100 (70–100) | +8 | 0.75 | 0.98 ± 0.01 | +0.23 | 3 | – | – | 0.04 ± 0.04 | 100 / 0.98 / 0.05 |
| 1.13 | 5 | -25 | -15.8 | 9 | 92 | 100 (70–100) | +8 | 0.75 | 0.96 ± 0.02 | +0.21 | 3 | – | – | 0.04 ± 0.05 | 100 / 0.97 / 0.05 |
| 1.14 | 5 | 0 | 0.2 | 9 | 92 | 100 (70–100) | +8 | 0.75 | 0.96 ± 0.02 | +0.21 | 2 | 0.29 ± 0.23 | -1.71 | 0.04 ± 0.04 | 100 / 0.97 / 0.05 |
| 1.15 | 6 | 0 | 0.5 | 9 | 92 | 100 (70–100) | +8 | 0.75 | 0.97 ± 0.02 | +0.22 | 2 | 0.78 ± 0.40 | -1.22 | 0.06 ± 0.06 | 100 / 0.93 / 0.22 |

15 marks, 135 pictures (no photos at 5 m right, 6 m left and 6 m right). The left/right marks were at about 12–20°, not 25° (measured θ = bearing of the label centre), so the floor-mark error exists only for θ = 0. Missed bearing target: 1.2 (3.61° > 3°, detector part 0.59°), 1.11 (2.16° > 2°, detector part 0.04°).

## Table OD-3. Occlusion

| Row | Target o (%) | Measured o (%), mean ± SD (range) | N | Recall exp. | Recall actual | Error (pp) | IoU exp. | IoU actual | Error | Round3: recall / IoU |
|---|---|---|---|---|---|---|---|---|---|---|
| 3.1 | 0 | 0 (reference) | 9 | 92 | 100 (70–100) | +8 | 0.75 | 0.92 ± 0.08 | +0.17 | 100 / 0.94 |
| 3.2 | 25 | 15 ± 8 (1–26) | 9 | 88 | 100 (70–100) | +12 | 0.70 | 0.96 ± 0.02 | +0.26 | 100 / 0.95 |
| 3.3 | 50 | 31 ± 8 (20–43) | 9 | 82 | 100 (70–100) | +18 | 0.65 | 0.90 ± 0.04 | +0.25 | 100 / 0.91 |
| 3.4 | 75 | 53 ± 9 (34–66) | 9 | 59 | 67 (35–88) | +8 | 0.55 | 0.89 ± 0.06 | +0.34 | 67 / 0.88 |

Missed: person 1 at 75 % in all three orientations (measured 52–66 % hidden), by both models. Deviations: less hidden than planned; the distance was about 4.6 m, not 4 m. The expected values belong to the target o, so compare the recall with the measured o.

## Table OD-4. Walking speed

| Row | Target v (m/s) | Measured v (m/s), mean ± SD (range) | Exposure (ms) / blur (px) | N | Recall exp. | Recall actual | Error (pp) | IoU exp. | IoU actual | Error | Bearing exp. (°) | Label MAE (°) | Error | Round3: recall / IoU / label MAE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4.1 | 0 | 0 | 33.2 / 0.0 | 30 | 92 | 100 (89–100) | +8 | 0.75 | 0.95 ± 0.03 | +0.20 | 2 | 0.09 ± 0.09 | -1.91 | 100 / 0.97 / 0.06 |
| 4.2 | 0.5 | 0.51 ± 0.17 (0.27–0.68) | 33.2 / 2.7 | 30 | 92 | 100 (89–100) | +8 | 0.75 | 0.96 ± 0.06 | +0.21 | 2 | 0.15 ± 0.26 | -1.85 | 100 / 0.96 / 0.12 |
| 4.3 | 1 | 0.95 ± 0.13 (0.76–1.07) | 33.2 / 5.0 | 30 | 70 | 100 (89–100) | +30 | 0.70 | 0.93 ± 0.09 | +0.23 | 2.5 | 0.28 ± 0.44 | -2.21 | 100 / 0.94 / 0.27 |

Deviations: no timing marks are visible and most walks did not reach ±1.0 m on both sides, so the speed and the 5 frames come from x = −0.8 to +0.8 m, with x computed from the picture (4 m assumed). 5 of 12 passes are within ±10 % of the target speed. The 30 frames of a row come from 6 clips, so they are not independent and the interval is too narrow.

## Table OD-5. Several persons

| Row | Configuration | k | Images | GT boxes | Recall exp. | Recall actual | Error (pp) | Count accuracy exp. | Count accuracy actual | Error (pp) | Round3: recall / count |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 5.1 | One person (reference) | 1 | 3 | 3 | 92 | 100 (44–100) | +8 | 92 | 100 | +8 | 100 / 100 |
| 5.2 | Two, 0.5 m apart | 2 | 3 | 6 | 92 | 100 (61–100) | +8 | 85 | 100 | +15 | 100 / 100 |
| 5.3 | Two, overlapping | 2 | 3 | 6 | 81 | 100 (61–100) | +19 | 64 | 100 | +36 | 100 / 100 |
| 5.4 | Three, side by side | 3 | 3 | 9 | 92 | 100 (70–100) | +8 | 78 | 100 | +22 | 100 / 100 |
| 5.5 | Three, staggered, overlapping | 3 | 3 | 9 | 77 | 100 (70–100) | +23 | 45 | 100 | +55 | 100 / 100 |

3 images per row (one set of positions × front, side, back), so every row is only a first indication. Rear persons were hidden about 20–40 % (5.3) and 0–20 % (5.5), less than the planned 30–50 %. A fourth person took the place of person 3. Round 4 gives the same result at τ = 0.40 in every person table; round 3 misses the rear person in one picture of row 5.3 there.

## Table OD-2a. RC car (our rover), first attempt (14 Dec 2026, data/test_photos/OD-2/attempt1)

| Row | Condition | N | Recall exp. | Recall actual | Error (pp) | IoU exp. | IoU actual | Wrong class (rover box) | τ = 0.40: recall | Round3: recall |
|---|---|---|---|---|---|---|---|---|---|---|
| 2.1 | d < 1 m | 12 | 97 | 8 (2–35) | -89 | 0.75 | 0.60 | 0 | 0 | 8 |
| 2.2 | 1 m ≤ d < 2 m | 11 | 97 | 9 (2–38) | -88 | 0.75 | 0.62 | 0 | 9 | 0 |
| 2.3 | d ≥ 2 m | 7 | 91 | 0 (0–35) | -91 | 0.75 | – | 0 | 0 | 0 |
| 2.4 | front or rear to the camera | 15 | 94 | 13 (4–38) | -81 | 0.75 | 0.61 ± 0.01 | 0 | 7 | 7 |
| 2.5 | side or corner to the camera | 15 | 97 | 0 (0–20) | -97 | 0.75 | – | 0 | 0 | 0 |
| 2.6 | all | 30 | 96 | 7 (2–21) | -89 | 0.75 | 0.61 ± 0.01 | 0 | 3 | 3 |

Distances 0.6–3.7 m, estimated from the bottom edge of the labelled box (camera height and horizon fitted on the 12 photos with the front or rear to the camera, distance between the wheels 0.22 m). Expected recall: recall of the model on public RC cars of the same size in the picture (`rc_car_expected.md`), mean over the photos of a row.

## Table OD-6. Person-free scenes

| Row | Scene | Images | FPI exp. τ = 0.25 | False boxes τ = 0.25 | FPI τ = 0.25 (95 % interval) | False boxes τ = 0.40 | FPI τ = 0.40 | False boxes τ = 0.50 | Round3: false boxes τ = 0.25 / 0.40 |
|---|---|---|---|---|---|---|---|---|---|
| 6.1 | Empty room | 3 | ≤ 0.05 | 0 | 0.000 (0.000–1.230) | 0 | 0.000 | 0 | 1 / 0 |
| 6.2 | Room with obstacles (chairs) | 12 | ≤ 0.05 | 2 | 0.167 (0.020–0.602) | 0 | 0.000 | 0 | 5 / 5 |
| 6.3 | Robots: our rover (photos of 14 Dec without a person) | 28 | ≤ 0.05 | 3 | 0.107 (0.022–0.313) | 0 | 0.000 | 0 | 0 / 0 |
| 6.4 | Clutter (coats on chairs, bags) | 13 | ≤ 0.05 | 3 | 0.231 (0.048–0.674) | 2 | 0.154 | 1 | 1 / 1 |
| 6.5 | All scenes | 56 | ≤ 0.05 | 8 | 0.143 (0.062–0.281) | 2 | 0.036 | 1 | 7 / 6 |

Most false persons are a white plastic bag next to a box on the far desk; once the coat on a chair. The τ = 0.50 column was added after the test.

## Table OD-7. Processing time (GPU laptop)

| Row | Platform | N | t_inf mean exp. / actual (ms) | t_inf p95 exp. / actual | t_total mean exp. / actual | t_total max limit / actual |
|---|---|---|---|---|---|---|
| 7.1 | GPU laptop (RTX 3060 Laptop), round4 | 3 × 100 | 20 / 11.7 ± 1.4 | 30 / 14.8 | 60 / 13.7 ± 1.4 | 500 / 19.3 |
|  | same, round3 | 3 × 100 | 20 / 11.7 ± 1.5 | 30 / 14.9 | 60 / 13.7 ± 1.6 | 500 / 20.4 |

On mains power; other programs were not closed. Only 9 pictures exist at 6 m, so the distances are not exactly equal in number.

## Table OD-S. Pass criteria

| Criterion | Required | Measured (round4) | Round3 | Result |
|---|---|---|---|---|
| (a) Recall, d = 4–6 m, θ = 0° | ≥ 90 % | 27/27 = 100 (88–100) % | 100 % | pass* |
| (b1) Recall, d = 1 m, all bearings | ≥ 70 % | 27/27 = 100 (88–100) % | 100 % | pass* |
| (b2) Recall, d = 2 m, all bearings | ≥ 70 % | 27/27 = 100 (88–100) % | 100 % | pass* |
| (c) Bearing MAE, θ = 0°, d ≥ 2 m (floor mark) | ≤ 2° | 1.01 ± 0.86° | 1.11 ± 0.88° | pass* |
| (d) False person boxes per person-free image, τ = 0.25 (OD-6, 56 images) | ≤ 0.05 | 8/56 = 0.143 (0.062–0.281) | 7/56 = 0.125 | fail |
| (e) Time from saved image to result, GPU laptop | ≤ 500 ms | max 19.3 ms | 20.4 ms | pass |

\* With the deviations above, mainly less light than planned.

## Table OD-2. RC car (printed pictures)

| Row | Condition | N | Recall exp. | Recall actual | Error (pp) | Mean confidence | Wrong class | τ = 0.40: recall | Round3: recall |
|---|---|---|---|---|---|---|---|---|---|
| 2.1 | Printed RC car pictures | 5 | 100 | 100 (57–100) | +0 | 0.87 (0.81–0.93) | 0 | 100 | 100 |
| 2.2 | Printed rover pictures | 2 | 100 | 100 (34–100) | +0 | 0.85 (0.81–0.88) | 0 | 100 | 100 |
| 2.3 | All printed pictures | 7 | 100 | 100 (65–100) | +0 | 0.87 (0.81–0.93) | 0 | 100 | 100 |

Photos `data/test_photos/OD-2/attempt2/od2a2_02–08.jpg` (15 Dec 2026, Pi 3, about 1 m), each a print of a picture in `dataset_samples/`. Found = a box of the right class at confidence ≥ τ on the vehicle (no hand labels, checked by eye). Expected = result on the same picture in digital form.
