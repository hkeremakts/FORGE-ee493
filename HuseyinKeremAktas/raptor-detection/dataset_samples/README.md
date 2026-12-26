# Dataset samples: RC car and rover (test split)

10 RC car and 5 rover images from the **test split** of the round-4 training data (`data/merged_v4`, never used for
training). Fixed random pick (seed 493), spread over all sources. Made on 2026-12-15.

- `images/` – original images, `labels/` – YOLO labels (class x y w h, normalised; 0 = person, 1 = rc_car, 2 = rover)
- `with_boxes/` – the same images with the label boxes drawn (orange = rc_car, blue = rover, green = person)
- `overview.jpg` – all 15 on one sheet; `samples.csv` – source and original file name of each image

| Files | Source (Roboflow Universe: workspace / project, version) | Scene |
|---|---|---|
| rc_car_01–03 | hugo-miquel / rc-car-detection-rpaw4, v7 | outdoor RC buggies (forest, tracks) |
| rc_car_04–06 | yo-lo / rc-car-dataset-gdp-avdc-2023-cranfield, v10 | 1:10 RC trucks, indoor hall |
| rc_car_07–10 | curc-autonomous-vehicle-project / f1tenth-car-detection, v3 (CC BY 4.0) | F1TENTH cars, floor level |
| rover_01 | charm-lqi9x / turtlebot2, v3 | TurtleBot 2, low camera, office |
| rover_02 | liam-q39pj / turtlebot-y5xg8, v5 | TurtleBot, lab |
| rover_03–04 | godwyll-aikins / robomaster-i5ydd, v1 | DJI RoboMaster, low camera |
| rover_05 | autonomous-systems-lab-jackal-dataset / jackal-dataset, v2 | Clearpath Jackal, large lab |

Licences: see each project page on universe.roboflow.com (F1TENTH: CC BY 4.0). Details of all sources:
`config/datasets.yaml`.
