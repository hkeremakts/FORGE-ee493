# Lower-body test

Share of people found (conf >= 0.25, IoU >= 0.5) when the top of the image is cut away. Made by `scripts/eval_lowerbody.py`.

## 2026-12-01 – 217 people from coco_person, rover_turtlebot_liam (val split)

| Model | whole person | torso + legs (top 40 % cut) | hips + legs (top 60 % cut) | legs only (top 75 % cut) |
|---|---|---|---|---|
| runs/yolo26s_baseline/weights/best.pt | 91.2% | 83.4% | 71.4% | 53.9% |
| runs/yolo26s_f1tenth_e65/weights/best.pt | 89.9% | 81.1% | 71.4% | 52.5% |

## 2026-12-02 – 217 people from coco_person, rover_turtlebot_liam (val split)

| Model | whole person | torso + legs (top 40 % cut) | hips + legs (top 60 % cut) | legs only (top 75 % cut) |
|---|---|---|---|---|
| runs/yolo26s_baseline/weights/best.pt | 91.2% | 83.4% | 71.4% | 53.9% |
| runs/yolo26s_f1tenth_e65/weights/best.pt | 89.9% | 81.1% | 71.4% | 52.5% |
| runs/yolo26s_round3/weights/best.pt | 90.8% | 86.2% | 76.0% | 54.4% |

## 2026-12-12 – 217 people from coco_person, rover_turtlebot_liam (val split)

| Model | whole person | torso + legs (top 40 % cut) | hips + legs (top 60 % cut) | legs only (top 75 % cut) |
|---|---|---|---|---|
| runs/yolo26s_round3/weights/best.pt | 90.8% | 86.2% | 76.0% | 54.4% |
| runs/yolo26s_round4/weights/best.pt | 92.2% | 85.7% | 78.3% | 59.4% |

## 2026-12-12 – 808 people from person_inoutdoor (test split)

| Model | whole person | torso + legs (top 40 % cut) | hips + legs (top 60 % cut) | legs only (top 75 % cut) |
|---|---|---|---|---|
| runs/yolo26s_f1tenth_e65/weights/best.pt | 98.3% | 94.6% | 78.7% | 57.7% |
| runs/yolo26s_round3/weights/best.pt | 98.4% | 95.7% | 87.6% | 70.5% |
| runs/yolo26s_round4/weights/best.pt | 98.5% | 95.9% | 95.0% | 88.0% |

The 808-person table is the **robot-view test** (new in round 4, `--data-dir data/merged_v4 --sources person_inoutdoor
--split test`): people in the held-out InOutDoorPeople sequence, filmed from a mobile robot (744 hand-labelled, 64
pseudo-labelled). Round 4 trained on the other sequences of the same dataset (same buildings, probably the same people), so
for round 4 this test is not fully independent; the 217-person test above is.
