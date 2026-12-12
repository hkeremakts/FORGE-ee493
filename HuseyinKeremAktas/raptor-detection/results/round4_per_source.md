# Per-source validation, round 3 vs round 4 (2026-12-12)

mAP50-95 per class on each source dataset of the **round-4 val split** (`data/merged_v4`). Columns: yolo26s_round3 = round 3,
yolo26s_round4 = round 4. Person boxes of the RC car / rover sets and of person_inoutdoor are partly yolo11x pseudo-labels,
so there the score partly measures agreement with yolo11x. Liam lab people are hand-labelled.

| Source (val) | Class | Boxes | yolo26s_round3 | yolo26s_round4 |
|---|---|---|---|---|
| coco_person | person | 1036 | 0.516 | 0.518 |
| lowerbody_inoutdoor | person | 342 | 0.430 | 0.557 |
| lowerbody_synth | person | 271 | 0.477 | 0.523 |
| lowerbody_synth | rover | 34 | 0.929 | 0.933 |
| person_cctv_indoor | person | 970 | 0.707 | 0.708 |
| person_inoutdoor | person | 911 | 0.455 | 0.572 |
| person_legs_finder | person | 446 | 0.964 | 0.966 |
| person_lower_limb | person | 220 | 0.413 | 0.416 |
| rc_car_cranfield | person | 41 | 0.610 | 0.688 |
| rc_car_cranfield | rc_car | 211 | 0.574 | 0.550 |
| rc_car_f1tenth | person | 131 | 0.802 | 0.830 |
| rc_car_f1tenth | rc_car | 262 | 0.809 | 0.808 |
| rc_car_hugo | person | 251 | 0.716 | 0.706 |
| rc_car_hugo | rc_car | 682 | 0.759 | 0.761 |
| rover_jackal_asl | person | 65 | 0.952 | 0.946 |
| rover_jackal_asl | rover | 121 | 0.955 | 0.953 |
| rover_robomaster | person | 253 | 0.890 | 0.874 |
| rover_robomaster | rover | 751 | 0.762 | 0.763 |
| rover_turtlebot2 | person | 51 | 0.888 | 0.793 |
| rover_turtlebot2 | rover | 207 | 0.993 | 0.983 |
| rover_turtlebot_liam | person | 56 | 0.817 | 0.856 |
| rover_turtlebot_liam | rover | 46 | 0.932 | 0.928 |
