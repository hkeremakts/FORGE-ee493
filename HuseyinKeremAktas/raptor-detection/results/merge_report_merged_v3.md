# Merge report

Classes: ['person', 'rc_car', 'rover']

## coco_person

| Source class | Target | How |
|---|---|---|
| person | person | config |

## rc_car_hugo

| Source class | Target | How |
|---|---|---|
| rc-car | rc_car | config |

## rc_car_cranfield

| Source class | Target | How |
|---|---|---|
| vehicle | rc_car | config |

## rc_car_f1tenth

| Source class | Target | How |
|---|---|---|
| car | rc_car | config |

## rover_turtlebot2

| Source class | Target | How |
|---|---|---|
| turtlebot | rover | config |

## rover_turtlebot_liam

| Source class | Target | How |
|---|---|---|
| a-person- | person | config |
| b-chair- | dropped | config |
| c-turtlebot- | rover | config |

## rover_robomaster

| Source class | Target | How |
|---|---|---|
| 0 | rover | config |

## rover_jackal_asl

| Source class | Target | How |
|---|---|---|
| Jackal | rover | config |

## person_legs_finder

| Source class | Target | How |
|---|---|---|
| legs | person | config |

Options: boxes extended to the top edge.

## person_lower_limb

| Source class | Target | How |
|---|---|---|
| human-lower-limb | person | config |

Options: crop top 10.0%, bottom 5.5%, left 19.0%, right 19.0%; boxes extended to the top edge.

## person_cctv_indoor

| Source class | Target | How |
|---|---|---|
| person | person | config |

## Images per dataset

| Dataset | train | val | test |
|---|---|---|---|
| coco_person | 2097 | 368 | 0 |
| rc_car_hugo | 3000 | 591 | 312 |
| rc_car_cranfield | 1416 | 133 | 72 |
| rc_car_f1tenth | 720 | 264 | 108 |
| rover_turtlebot2 | 636 | 207 | 60 |
| rover_turtlebot_liam | 486 | 46 | 23 |
| rover_robomaster | 3000 | 751 | 376 |
| rover_jackal_asl | 481 | 137 | 69 |
| person_legs_finder | 1000 | 446 | 222 |
| person_lower_limb | 800 | 201 | 106 |
| person_cctv_indoor | 1149 | 112 | 56 |

## Boxes per class

| Split | person | rc_car | rover |
|---|---|---|---|
| train | 17377 | 6116 | 4536 |
| val | 2728 | 1155 | 1125 |
| test | 894 | 556 | 530 |

## Warnings

- rover_turtlebot_liam: class 'b-chair-' is dropped – check this is intended

## Person pseudo-labels

Pseudo-labelled persons with yolo11x.pt (conf 0.5) on ['rc_car_hugo', 'rc_car_cranfield', 'rc_car_f1tenth', 'rover_turtlebot2', 'rover_robomaster', 'rover_jackal_asl']: scanned 12333 images, added 4439 person boxes to 2960 images.

## Synthetic lower-body crops

Synthetic lower-body crops (lowerbody_synth) from ['coco_person', 'rover_turtlebot_liam']: 1084 train, 156 val images (cut 30%–80% of the person's height from the top).

## Final counts (after pseudo-labels and synthetic crops)

This is the data the round-3 training uses. Synthetic crops: train 742 from coco_person + 342 from rover_turtlebot_liam
(the Liam crops keep their TurtleBot boxes: +318 rover boxes); val 120 + 36. Checked on sample sheets 2026-12-01.

| Split | Images | person boxes | rc_car boxes | rover boxes | Images with person / rc_car / rover | Background only |
|---|---|---|---|---|---|---|
| train | 15,869 | 22,382 | 6,116 | 4,854 | 8,709 / 4,562 / 4,853 | 491 |
| val | 3,412 | 3,791 | 1,155 | 1,159 | 1,874 / 903 / 1,159 | 83 |
| test | 1,404 | 1,308 | 556 | 530 | 688 / 443 / 524 | 40 |
