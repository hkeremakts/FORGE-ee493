# RC car: expected values for Table OD-8

Round-3 model, τ = 0.25, IoU ≥ 0.5, 443 public test pictures with 556 RC cars (`merged_v3`, test split).

| Size (px) | Found | Recall (%) | 95 % interval | Mean IoU |
|---|---|---|---|---|
| 0–20 | 84/103 | 81.6 | 73–88 | 0.80 |
| 20–30 | 60/68 | 88.2 | 78–94 | 0.86 |
| 30–40 | 34/37 | 91.9 | 79–97 | 0.87 |
| 40–55 | 48/49 | 98.0 | 89–100 | 0.84 |
| 55–80 | 68/71 | 95.8 | 88–99 | 0.87 |
| 80–120 | 62/63 | 98.4 | 92–100 | 0.86 |
| 120–200 | 105/107 | 98.1 | 93–99 | 0.90 |
| 200–641 | 56/58 | 96.6 | 88–99 | 0.94 |

Car size used: 0.40 × 0.20 × 0.15 m (length × width × height). Size in the picture = 635 px / d · √(visible width · height).

| d (m) | Size front/rear (px) | Size side (px) | Expected recall: front/rear | side | mean of the 5 headings |
|---|---|---|---|---|---|
| 1 | 110 | 156 | 98.4 | 98.1 | 98.2 |
| 2 | 55 | 78 | 98.0 | 95.8 | 97.7 |
| 3 | 37 | 52 | 91.9 | 98.0 | 95.5 |
| 4 | 27 | 39 | 88.2 | 91.9 | 92.9 |
| 5 | 22 | 31 | 88.2 | 91.9 | 90.4 |
| 6 | 18 | 26 | 81.6 | 88.2 | 85.6 |

| Heading (°) | Mean expected recall over 1–6 m |
|---|---|
| 0 | 91.0 |
| 45 | 95.4 |
| 90 | 94.0 |
| 135 | 95.4 |
| 180 | 91.0 |

All photos: 93.4 %

Public pictures, other cars and cameras: the recall with our own camera and car can be lower.
