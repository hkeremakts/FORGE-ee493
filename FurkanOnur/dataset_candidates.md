# Dataset candidates for Kerem's detection model (2026-11-29)

Support work for Hüseyin Kerem Aktaş (Target and Obstacle Detection).
Related requirements: FR3.2 (avoid obstacles), FR4.2 (detect ≤ 2 s), FR4.3 (keep in FOV ≥ 90 %).
These are **proposals only**. Kerem decides what goes into `HuseyinKeremAktas/raptor-detection/config/datasets.yaml`.

Gaps in Kerem's current merged set (from his README):
- **A.** No obstacle data at all.
- **B.** No data from a low, robot-height camera. Most RC car data is outdoor.

## A – Obstacle datasets

| # | Dataset | Classes | Size | License | Notes |
|---|---|---|---|---|---|
| A1 | [inovive / obstacles-detection](https://universe.roboflow.com/inovive/obstacles-detection-cmobh) | chair, table, door, garbage bin, stairs | 1,553 images (v1); 3,229 (v3) | CC BY 4.0 | Largest indoor obstacle set found. Viewpoint not stated: check a contact sheet. |
| A2 | [project-wcqez / indoor-obstacles](https://universe.roboflow.com/project-wcqez/indoor-obstacles) | Chair, Desk, Door, Elevator, Low Obstacle, Wall, Person, Stairs, Unknown obstacle | not stated | CC BY 4.0 | Has `Low Obstacle` and `Wall` classes, useful for arena boundaries. Size unknown, probably small. |
| A3 | Duckietown Object Detection ([Roboflow mirror](https://universe.roboflow.com/duckietown-phrqi/duckietown-object-detection)) | cone, duckie, duckiebot | ~1,956 images, 372 cone instances | CC BY 4.0 (Roboflow mirror) | Taken with the Duckiebot's own camera (~10 cm high), so it is the only true low-angle cone source. Original GitHub page could not be read (rate limit): check the license there. |
| A4 | COCO 2017 (already used by Kerem for `person`) | chair, couch, dining table, suitcase, potted plant, bench… | large | CC BY 4.0 (annotations) | Already downloaded by his scripts. Extra classes can be taken from the same files at no cost. |

Small cone/box sets on Roboflow (20–300 images each, mostly outdoor or top-down) were skipped: too small and wrong viewpoint.

**Main point for A:** what the arena obstacles look like is still unknown (Kerem's open problem). Until the instructor answers,
the cheapest option is a generic `obstacle` class built from A1 + A4 (+ A3 for cones), mapped to one class in the merge config.

## B – Low-angle (robot-height) datasets

| # | Dataset | Our class | Size | License | Notes |
|---|---|---|---|---|---|
| B1 | [CURC F1Tenth Car Detection](https://universe.roboflow.com/curc-autonomous-vehicle-project/f1tenth-car-detection) | rc_car | 3,034 images (v4: 2,604 / 309 / 122) | CC BY 4.0 | 1:10 RC race cars, the same scale as an RC target. Messy class names (`cars`, `racecar`, `f1tenth`, `kiwi-cart`, …): map by hand. Capture camera not stated, so check a contact sheet for viewpoint. |
| B2 | Duckietown (same as A3) | rover | ~1,956 images | CC BY 4.0 (mirror) | Small rovers (Duckiebots) seen from another robot's camera at floor level. Very small robots, so use with a cap. |
| B3 | [JRDB (JackRabbot)](https://jrdb.erc.monash.edu/) | person | 2.4 M 2D boxes, 54 sequences | registration required; license to check | Robot-egocentric, indoor + outdoor, **all** people labelled. Camera is higher than ours (on a social robot), but closer than COCO. Big download: sample a few thousand frames. |
| B4 | [TPT-Bench](https://medlartea.github.io/tpt-bench/) | person | 48 sequences | dataset license not stated | Robot-person-following view, but **only the target person is labelled**. Others would need pseudo-labels (Kerem already has `add_person_labels.py`). Lower priority. |

**Main point for B:** no public dataset gives people from ~20–40 cm height. B1 and B2 help for RC car and rover.
For `person`, our own arena recordings from the real camera height are still needed (confirms Kerem's README).
Camera height and tilt are still open (Ömer). Test recordings at 2–3 candidate heights/tilts can start now (see camera section).

## Camera match: Raspberry Pi Camera Module v2

Our camera is the Pi Camera Module v2 (Sony IMX219, 3.04 mm lens, 62.2° horizontal FOV, rectilinear lens).

1. **Lens type matters, megapixels do not.** YOLO resizes every image to 640 px, so sensor resolution hardly matters.
   Pi Cam v2 has a normal, low-distortion lens, so ordinary-photo datasets (COCO, Roboflow sets, F1Tenth) match it
   geometrically. Duckiebots usually use a wide-angle/fisheye lens (to check on a contact sheet). If so,
   Duckietown images are strongly distorted. Keep it low priority and use it only with a cap.
2. **Close targets do not fit in the image.** Vertical FOV is 48.8°. With a level camera, the top of the visible
   area at distance d is h + d·tan(24.4°):

   | Camera height h | d = 0.7 m | d = 1.0 m | d = 1.5 m | d = 2.0 m | Whole 1.75 m person from |
   |---|---|---|---|---|---|
   | 0.2 m | 0.52 m | 0.65 m | 0.88 m | 1.11 m | 3.4 m |
   | 0.3 m | 0.62 m | 0.75 m | 0.98 m | 1.21 m | 3.2 m |
   | 0.4 m | 0.72 m | 0.85 m | 1.08 m | 1.31 m | 3.0 m |

   At the following distance of FR3.3 (1.0–2.0 m), a level low camera sees **only the legs and hips** of a person.
   Consequences: (a) the training set needs many **truncated persons** (legs / lower body cut at the top edge).
   COCO and CCTV sets contain few of these. (b) The camera tilt (Ömer's open item) has a big effect.
   Upward tilt shows more of the body but less of the floor obstacles. This must be agreed by Ömer, Kerem and Şevval (mast).
   RC car and rover targets are low, so they are not affected.
3. **Image quality.** Rolling shutter skew during the 360° scan (FR4.1), noise in low light (C7: 100–1000 lux),
   motion blur, and compression from the Wi-Fi stream. Training augmentations should imitate these
   (blur, noise, JPEG compression, brightness). Ultralytics can use albumentations for this.
4. **Best data is our own.** A few hundred frames recorded with our Pi Cam v2 at the planned height and tilt,
   streamed the same way as in operation, are worth more than any public set. Recording can start before the mast is final:
   record at 2–3 candidate heights/tilts, which also helps decide the tilt.

## Final proposal (2026-11-29)

| Use | Dataset | Class | Condition |
|---|---|---|---|
| ✅ Add now | CURC F1Tenth Car Detection | rc_car | Pin version, map class names by hand, cap ~2,000 train |
| ✅ Add now | Truncated-person crops made from the existing COCO + CCTV person images | person | No download. Crop so boxes are cut at the top edge (legs/hips only) |
| ✅ Add if license OK | JRDB (sample, close-range frames) | person | Check license/registration first |
| ⏸ Wait for obstacle decision | inovive obstacles-detection + COCO furniture classes | obstacle | Only if Kerem adds an `obstacle` class |
| ❌ Not now | Duckietown | — | Probably fisheye and very small robots |
| ❌ Not now | TPT-Bench | — | Only the target person is labelled |
| ❌ Not now | project-wcqez indoor-obstacles, small cone/box sets | — | Unknown size or too small |
| ⭐ Most important | Own Pi Cam v2 recordings | all | 2–3 candidate heights/tilts |

The existing 7 datasets in Kerem's merge stay as they are.

## Suggested order for Kerem
1. B1 (F1Tenth) → `rc_car`. Easy, CC BY 4.0, same scale as the target.
2. A1 + A4 → generic `obstacle`, only if he decides to add an obstacle class.
3. JRDB sample → `person`, if the license allows it. Prefer frames with close, truncated people.
4. A3/B2 (Duckietown) → `obstacle` (cones) and `rover`, with a training cap. Lower priority if the images are fisheye.
5. Own Pi Cam v2 recordings at candidate heights/tilts. Highest value, can start now.

Large files (datasets) go to the team Google Drive, never into Git.
