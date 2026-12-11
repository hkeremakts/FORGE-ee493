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

## person_inoutdoor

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
| person_inoutdoor | 846 | 267 | 502 |

## Boxes per class

| Split | person | rc_car | rover |
|---|---|---|---|
| train | 18819 | 6116 | 4536 |
| val | 3374 | 1155 | 1125 |
| test | 2035 | 556 | 530 |

## Warnings

- rover_turtlebot_liam: class 'b-chair-' is dropped – check this is intended

## Person pseudo-labels

Pseudo-labelled persons with yolo11x.pt (conf 0.5) on ['rc_car_hugo', 'rc_car_cranfield', 'rc_car_f1tenth', 'rover_turtlebot2', 'rover_robomaster', 'rover_jackal_asl', 'person_inoutdoor']: scanned 13948 images, added 5855 person boxes to 3738 images.

## Synthetic lower-body crops

- lowerbody_synth from ['coco_person', 'rover_turtlebot_liam']: 1084 train, 156 val images (cut 30%–80% of the person's height from the top).
- lowerbody_coco_legs from coco_legs_train: 2500 train, 0 val images (low-camera framing: camera height 0.1–0.4 m, distance 0.4–1.8 m, vertical FOV 48.8°, cut 20%–70%).
- lowerbody_inoutdoor from ['person_inoutdoor']: 444 train, 150 val images (low-camera framing: camera height 0.1–0.4 m, distance 0.4–1.8 m, vertical FOV 48.8°, cut 20%–70%).

Cut depth measured on the crops (share of the target person's height cut away): lowerbody_coco_legs 21 % at 20–40 %, 56 % at 40–55 %, 22 % at 55–70 %; lowerbody_inoutdoor 20 % / 52 % / 28 %; none deeper than 70 %.
