# Round 2: mAP50-95 per source dataset (val split of data/merged)

Same val images for both models; each source validated on its own. Columns = runs/<name>/weights/best.pt
(yolo26s_baseline = round 1, yolo26s_f1tenth_e65 = round 2). Person boxes in rc_car/rover sources are yolo11x pseudo-labels.
Summary and discussion: [round2_report.md](round2_report.md), section 5.

| Source (val) | Class | Boxes | yolo26s_baseline | yolo26s_f1tenth_e65 |
|---|---|---|---|---|
| coco_person | person | 1036 | 0.504 | 0.514 |
| person_cctv_indoor | person | 970 | 0.715 | 0.712 |
| rc_car_cranfield | person | 41 | 0.601 | 0.668 |
| rc_car_cranfield | rc_car | 211 | 0.549 | 0.548 |
| rc_car_f1tenth | person | 131 | 0.680 | 0.802 |
| rc_car_f1tenth | rc_car | 262 | 0.339 | 0.814 |
| rc_car_hugo | person | 251 | 0.718 | 0.706 |
| rc_car_hugo | rc_car | 682 | 0.764 | 0.758 |
| rover_robomaster | person | 253 | 0.882 | 0.890 |
| rover_robomaster | rover | 751 | 0.769 | 0.764 |
| rover_turtlebot2 | person | 51 | 0.895 | 0.890 |
| rover_turtlebot2 | rover | 207 | 0.987 | 0.994 |
| rover_turtlebot_liam | person | 56 | 0.856 | 0.847 |
| rover_turtlebot_liam | rover | 46 | 0.930 | 0.926 |
