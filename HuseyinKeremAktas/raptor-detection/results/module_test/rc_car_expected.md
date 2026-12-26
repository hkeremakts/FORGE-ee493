# RC car: recall against size (expected values of Table OD-2)

Model round4, τ = 0.25, IoU ≥ 0.5, 443 public test pictures with 556 RC cars (`merged_v3`, test split).

| Size (px) | Found | Recall (%) | 95 % interval | Mean IoU |
|---|---|---|---|---|
| 0–20 | 85/103 | 82.5 | 74–89 | 0.80 |
| 20–30 | 61/68 | 89.7 | 80–95 | 0.87 |
| 30–40 | 32/37 | 86.5 | 72–94 | 0.88 |
| 40–55 | 49/49 | 100.0 | 93–100 | 0.84 |
| 55–80 | 69/71 | 97.2 | 90–99 | 0.87 |
| 80–120 | 62/63 | 98.4 | 92–100 | 0.85 |
| 120–200 | 103/107 | 96.3 | 91–99 | 0.91 |
| 200–641 | 54/58 | 93.1 | 84–97 | 0.94 |

Size = √(box area) in a 640 px wide picture. Public pictures, other cars and cameras: the recall with our own camera and car can be lower.
