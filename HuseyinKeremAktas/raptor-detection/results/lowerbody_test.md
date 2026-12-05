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
