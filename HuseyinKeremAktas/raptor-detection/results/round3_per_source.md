# Round 3: mAP50-95 per source dataset (val split of data/merged_v3)

Same val images for both models; each source validated on its own. Columns = runs/<name>/weights/best.pt
(yolo26s_f1tenth_e65 = round 2, yolo26s_round3 = round 3). Person boxes in the rc_car/rover sources are yolo11x
pseudo-labels, except rover_turtlebot_liam (hand-labelled). lowerbody_synth = synthetic lower-body crops of COCO and Liam-lab val images.
Summary and discussion: [round3_report.md](round3_report.md), section 5.

| Source (val) | Class | Boxes | yolo26s_f1tenth_e65 | yolo26s_round3 |
|---|---|---|---|---|
| coco_person | person | 1036 | 0.514 | 0.516 |
| lowerbody_synth | person | 271 | 0.344 | 0.477 |
| lowerbody_synth | rover | 34 | 0.927 | 0.929 |
| person_cctv_indoor | person | 970 | 0.712 | 0.707 |
| person_legs_finder | person | 446 | 0.502 | 0.964 |
| person_lower_limb | person | 220 | 0.321 | 0.413 |
| rc_car_cranfield | person | 41 | 0.668 | 0.610 |
| rc_car_cranfield | rc_car | 211 | 0.548 | 0.574 |
| rc_car_f1tenth | person | 131 | 0.802 | 0.802 |
| rc_car_f1tenth | rc_car | 262 | 0.814 | 0.809 |
| rc_car_hugo | person | 251 | 0.706 | 0.716 |
| rc_car_hugo | rc_car | 682 | 0.758 | 0.759 |
| rover_jackal_asl | person | 65 | 0.621 | 0.952 |
| rover_jackal_asl | rover | 121 | 0.180 | 0.955 |
| rover_robomaster | person | 253 | 0.890 | 0.890 |
| rover_robomaster | rover | 751 | 0.764 | 0.762 |
| rover_turtlebot2 | person | 51 | 0.890 | 0.888 |
| rover_turtlebot2 | rover | 207 | 0.994 | 0.993 |
| rover_turtlebot_liam | person | 56 | 0.847 | 0.817 |
| rover_turtlebot_liam | rover | 46 | 0.926 | 0.932 |
