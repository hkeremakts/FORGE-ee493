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
| person_cctv_indoor | 1149 | 112 | 56 |

## Boxes per class

| Split | person | rc_car | rover |
|---|---|---|---|
| train | 15461 | 6116 | 4116 |
| val | 2062 | 1155 | 1004 |
| test | 560 | 556 | 465 |

## Warnings

- rover_turtlebot_liam: class 'b-chair-' is dropped – check this is intended

## Person pseudo-labels

Pseudo-labelled persons with yolo11x.pt (conf 0.5) on ['rc_car_hugo', 'rc_car_cranfield', 'rc_car_f1tenth', 'rover_turtlebot2', 'rover_robomaster']: scanned 11646 images, added 4134 person boxes to 2657 images.
