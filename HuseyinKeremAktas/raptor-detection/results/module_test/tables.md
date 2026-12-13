# Module test: filled tables

Made by `scripts/eval_module_test.py` and `scripts/module_test_tables.py`. Model: round 3 (the one frozen in the Test Document), τ = 0.25. Round 4 is given for comparison. Recall in % with the 95 % Wilson interval; Error = Actual − Expected. ± is the standard deviation of the single values (sample standard deviation, n − 1), for the bearing MAE that of the absolute errors.

**Read first:**
- **The labels are not hand-drawn yet.** The boxes were drafted by a standard YOLO11x (COCO) and checked by eye (3 of 294 corrected). That is safe for recall, but IoU and the label-based bearing error are probably too good, because YOLO11x draws boxes in a similar way to our model. Check V7 (second annotator, 10 %) is open.
- **Bearing error:** "label" = against the centre of the labelled box (detector part only). "Floor mark" = full error against the 0° axis, only possible at the centre marks; it contains the camera direction and how exactly the person stood.
- **Light:** no lux meter. The camera estimates about 120–195 lux; the plan asks for 300–600 lux.
- 36 pictures show part of another person at the left edge (x < 60 px). That strip is ignored: 3 detections (round 3) and 5 (round 4) there are not counted.

## Table OD-1. Distance and bearing

| Row | d (m) | Planned θ (°) | Measured θ (°) | N | Recall exp. | Recall actual | Error (pp) | IoU exp. | IoU actual | Error | Bearing exp. (°) | Floor-mark MAE (°) | Error | Label MAE (°) | Round 4: recall / IoU / label MAE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1.1 | 1 | -25 | -20.5 | 9 | 76 | 100 (70–100) | +24 | 0.65 | 0.96 ± 0.03 | +0.31 | 3 | – | – | 0.23 ± 0.21 | 100 / 0.84 / 1.16 |
| 1.2 | 1 | 0 | -3.6 | 9 | 76 | 100 (70–100) | +24 | 0.65 | 0.96 ± 0.03 | +0.31 | 3 | 3.42 ± 0.38 | +0.42 | 0.20 ± 0.28 | 100 / 0.86 / 0.59 |
| 1.3 | 1 | +25 | 18.7 | 9 | 76 | 100 (70–100) | +24 | 0.65 | 0.97 ± 0.01 | +0.32 | 3 | – | – | 0.19 ± 0.11 | 100 / 0.91 / 0.89 |
| 1.4 | 2 | -25 | -20.5 | 9 | 86 | 100 (70–100) | +14 | 0.65 | 0.91 ± 0.09 | +0.26 | 3 | – | – | 0.30 ± 0.34 | 100 / 0.89 / 0.64 |
| 1.5 | 2 | 0 | -1.1 | 9 | 86 | 100 (70–100) | +14 | 0.65 | 0.86 ± 0.12 | +0.21 | 2 | 1.28 ± 0.64 | -0.72 | 0.21 ± 0.23 | 100 / 0.92 / 0.27 |
| 1.6 | 2 | +25 | 15.4 | 9 | 86 | 100 (70–100) | +14 | 0.65 | 0.87 ± 0.09 | +0.22 | 3 | – | – | 0.28 ± 0.25 | 100 / 0.92 / 0.20 |
| 1.7 | 3 | -25 | -19.0 | 9 | 89 | 100 (70–100) | +11 | 0.70 | 0.97 ± 0.02 | +0.27 | 3 | – | – | 0.14 ± 0.13 | 100 / 0.95 / 0.25 |
| 1.8 | 3 | 0 | -0.3 | 9 | 89 | 100 (70–100) | +11 | 0.70 | 0.96 ± 0.03 | +0.26 | 2 | 0.83 ± 0.42 | -1.17 | 0.11 ± 0.12 | 100 / 0.97 / 0.08 |
| 1.9 | 3 | +25 | 13.5 | 9 | 89 | 100 (70–100) | +11 | 0.70 | 0.94 ± 0.06 | +0.24 | 3 | – | – | 0.15 ± 0.18 | 100 / 0.96 / 0.08 |
| 1.10 | 4 | -25 | -16.8 | 9 | 90 | 100 (70–100) | +10 | 0.75 | 0.98 ± 0.01 | +0.23 | 3 | – | – | 0.04 ± 0.03 | 100 / 0.98 / 0.02 |
| 1.11 | 4 | 0 | -2.2 | 9 | 90 | 100 (70–100) | +10 | 0.75 | 0.98 ± 0.01 | +0.23 | 2 | 2.18 ± 1.07 | +0.18 | 0.04 ± 0.03 | 100 / 0.99 / 0.04 |
| 1.12 | 4 | +25 | 12.0 | 9 | 90 | 100 (70–100) | +10 | 0.75 | 0.98 ± 0.01 | +0.23 | 3 | – | – | 0.05 ± 0.03 | 100 / 0.98 / 0.04 |
| 1.13 | 5 | -25 | -15.8 | 9 | 90 | 100 (70–100) | +10 | 0.75 | 0.97 ± 0.02 | +0.22 | 3 | – | – | 0.05 ± 0.04 | 100 / 0.96 / 0.04 |
| 1.14 | 5 | 0 | 0.2 | 9 | 90 | 100 (70–100) | +10 | 0.75 | 0.97 ± 0.02 | +0.22 | 2 | 0.28 ± 0.20 | -1.72 | 0.05 ± 0.04 | 100 / 0.96 / 0.04 |
| 1.15 | 5 | +25 | – | 0 | 90 | not measured | – | 0.75 | – | – | 3 | – | – | – | – |
| 1.16 | 6 | -25 | – | 0 | 90 | not measured | – | 0.75 | – | – | 3 | – | – | – | – |
| 1.17 | 6 | 0 | 0.5 | 9 | 90 | 100 (70–100) | +10 | 0.75 | 0.93 ± 0.09 | +0.18 | 2 | 0.96 ± 0.51 | -1.04 | 0.22 ± 0.50 | 100 / 0.97 / 0.06 |
| 1.18 | 6 | +25 | – | 0 | 90 | not measured | – | 0.75 | – | – | 3 | – | – | – | – |

Deviations: rows 1.15, 1.16 and 1.18 were not recorded (135 of 162 pictures). The left/right marks were at about 12–20°, not 25° (measured θ = bearing of the label centre), so the floor-mark error exists only for θ = 0. Rows 1.2 and 1.11 miss their bearing target (3.42° > 3°, 2.18° > 2°); the detector part is at most 0.22° there, so the rest is camera direction and foot position.

## Table OD-3. Occlusion

| Row | Target o (%) | Measured o (%), mean ± SD (range) | N | Recall exp. | Recall actual | Error (pp) | IoU exp. | IoU actual | Error | Round 4: recall / IoU |
|---|---|---|---|---|---|---|---|---|---|---|
| 3.1 | 0 | 0 (reference) | 9 | 90 | 100 (70–100) | +10 | 0.75 | 0.94 ± 0.05 | +0.19 | 100 / 0.92 |
| 3.2 | 25 | 15 ± 8 (1–26) | 9 | 87 | 100 (70–100) | +13 | 0.70 | 0.95 ± 0.06 | +0.25 | 100 / 0.96 |
| 3.3 | 50 | 31 ± 8 (20–43) | 9 | 81 | 100 (70–100) | +19 | 0.65 | 0.91 ± 0.04 | +0.26 | 100 / 0.90 |
| 3.4 | 75 | 53 ± 9 (34–66) | 9 | 54 | 67 (35–88) | +13 | 0.55 | 0.88 ± 0.07 | +0.33 | 67 / 0.89 |

Missed: person 1 at 75 % in all three orientations (measured 52–66 % hidden), by both models. Deviations: less hidden than planned; the distance was about 4.6 m, not 4 m. The expected values belong to the target o, so compare the recall with the measured o.

## Table OD-4. Walking speed

| Row | Target v (m/s) | Measured v (m/s), mean ± SD (range) | Exposure (ms) / blur (px) | N | Recall exp. | Recall actual | Error (pp) | IoU exp. | IoU actual | Error | Bearing exp. (°) | Label MAE (°) | Error | Round 4: recall / IoU / label MAE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4.1 | 0 | 0 | 33.2 / 0.0 | 30 | 90 | 100 (89–100) | +10 | 0.75 | 0.97 ± 0.01 | +0.22 | 2 | 0.06 ± 0.04 | -1.95 | 100 / 0.95 / 0.09 |
| 4.2 | 0.5 | 0.51 ± 0.17 (0.27–0.68) | 33.2 / 2.7 | 30 | 90 | 100 (89–100) | +10 | 0.75 | 0.96 ± 0.04 | +0.21 | 2 | 0.12 ± 0.16 | -1.88 | 100 / 0.96 / 0.15 |
| 4.3 | 1 | 0.95 ± 0.13 (0.76–1.07) | 33.2 / 5.0 | 30 | 70 | 100 (89–100) | +30 | 0.70 | 0.94 ± 0.08 | +0.24 | 2.5 | 0.27 ± 0.41 | -2.23 | 100 / 0.93 / 0.28 |

Deviations: no timing marks are visible and most walks did not reach ±1.0 m on both sides, so the speed and the 5 frames come from x = −0.8 to +0.8 m, with x computed from the picture (4 m assumed). 5 of 12 passes are within ±10 % of the target speed. The 30 frames of a row come from 6 clips, so they are not independent and the interval is too narrow.

## Table OD-5. Several persons

| Row | Configuration | k | Images | GT boxes | Recall exp. | Recall actual | Error (pp) | Count accuracy exp. | Count accuracy actual | Error (pp) | Round 4: recall / count |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 5.1 | One person (reference) | 1 | 3 | 3 | 90 | 100 (44–100) | +10 | 90 | 100 | +10 | 100 / 100 |
| 5.2 | Two, 0.5 m apart | 2 | 3 | 6 | 90 | 100 (61–100) | +10 | 81 | 100 | +19 | 100 / 100 |
| 5.3 | Two, overlapping | 2 | 3 | 6 | 80 | 100 (61–100) | +20 | 63 | 100 | +37 | 100 / 100 |
| 5.4 | Three, side by side | 3 | 3 | 9 | 90 | 100 (70–100) | +10 | 73 | 100 | +27 | 100 / 100 |
| 5.5 | Three, staggered, overlapping | 3 | 3 | 9 | 77 | 100 (70–100) | +23 | 44 | 100 | +56 | 100 / 100 |

Deviations: 3 of 6 images per row (one set of positions), so every row is only a first indication. Rear persons were hidden about 20–40 % (5.3) and 0–20 % (5.5), less than the planned 30–50 %. A fourth person took the place of person 3. At τ = 0.40 round 3 misses the rear person in one picture of row 5.3; nothing else changes in any table.

## Table OD-7. Processing time (this laptop only)

| Row | Platform | N | t_inf mean exp. / actual (ms) | t_inf p95 exp. / actual | t_total mean exp. / actual | t_total max limit / actual |
|---|---|---|---|---|---|---|
| 7.1 | GPU laptop (RTX 3060 Laptop), round 3 | 3 × 100 | 20 / 11.7 ± 1.5 | 30 / 14.9 | 60 / 13.7 ± 1.6 | 500 / 20.4 |
|  | same, round 4 | 3 × 100 | 20 / 11.7 ± 1.4 | 30 / 14.8 | 60 / 13.7 ± 1.4 | 500 / 19.3 |
| 7.2 | CPU laptop (Intel Iris Xe) | – | not measured | | | |

On mains power; other programs were not closed. Only 9 pictures exist at 6 m, so the distances are not exactly equal in number.

## Table OD-S. Pass criteria

| Criterion | Required | Measured (round 3) | Round 4 | Result |
|---|---|---|---|---|
| (a) Recall, d = 4–6 m, θ = 0° | ≥ 90 % | 27/27 = 100 (88–100) % | 100 % | pass* |
| (b1) Recall, d = 1 m, all bearings | ≥ 70 % | 27/27 = 100 (88–100) % | 100 % | pass* |
| (b2) Recall, d = 2 m, all bearings | ≥ 70 % | 27/27 = 100 (88–100) % | 100 % | pass* |
| (c) Bearing MAE, θ = 0°, d ≥ 2 m (floor mark) | ≤ 2° | 1.11 ± 0.88° | 1.01 ± 0.86° | pass* |
| (d) False detections per person-free image (OD-6) | ≤ 0.05 | not measured | – | open |
| (e) Time from saved image to result, both laptops | ≤ 500 ms | GPU: max 20.4 ms; CPU: not measured | 19.3 ms | open |

\* With the deviations above: less light than planned and labels without the second annotator.
