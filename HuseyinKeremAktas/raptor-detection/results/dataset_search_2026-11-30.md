# Dataset search – lower-body persons and more rover types (2026-11-30)

**Goal:** find public data for the two biggest gaps of the first model: (1) people seen from a low camera at 1–2 m, so
only the legs/hips are visible, and (2) rover types other than RoboMaster/TurtleBot.
**Method:**
- Web search (Roboflow Universe and research datasets).
- Roboflow API metadata for the unique image count, i.e. source images without augmented copies.
- Download and look at a sample sheet of 16 images for every promising candidate.

Builds on Furkan Onur's [`dataset_candidates.md`](../../../FurkanOnur/dataset_candidates.md).

## Why lower-body data matters (measured)
Test with YOLO26s (first model): we took 310 large, fully visible people from the val split, cut the image so only the lower
part remains, and checked whether the model still finds the person (conf ≥ 0.25, IoU ≥ 0.5).

| Visible part | Whole person | Torso + legs | Hips + legs | Legs only |
|---|---|---|---|---|
| Found | 94 % | 84 % | 65 % | **51 %** |

This was a quick first test. The reference from now on is `scripts/eval_lowerbody.py` (217 people, stricter selection):
54 % with legs only for the same model. Results of every round: [`lowerbody_test.md`](lowerbody_test.md).

## Rovers / mobile robots

| Candidate | Unique images | What it really shows | Verdict |
|---|---|---|---|
| [ASL Jackal](https://universe.roboflow.com/autonomous-systems-lab-jackal-dataset/jackal-dataset) v2 | 687 (no augmentation) | Clearpath Jackal seen from a **floor-level camera** in a large lab, many distances. People unlabelled → pseudo-labels. CC BY 4.0 | ✅ **Add** |
| [Bezzo Robot-Detector](https://universe.roboflow.com/bezzo-robotics/robot-detector-ul0zb) | 869 (v1: 803 incl. rotation aug.; v2/v3 add a `spot` class) | Jackal in one room, camera elevated / almost top-down | ⚠️ Optional, cap ~300, drop `spot` (legged robot) |
| [JetBot detection](https://universe.roboflow.com/naoyaiwamoto-wp01x/jetbot-detection) v4 | 2,230 (no augmentation) | Small JetBot, phone photos from above on track mats | ⚠️ Optional, cap ~300 (other robot type, wrong viewpoint) |
| [RWTH "jackal"](https://universe.roboflow.com/valentino-geuenich-rwth-aachen-de/jackal) | 1,207 | **Jackal animals** (wildlife camera traps), not the robot | ❌ |
| [Husky](https://universe.roboflow.com/husky-top-crppw/husky-j2nd5) v3 | 468 | Mostly top-down **simulator** screenshots, a few product photos | ❌ |
| [Green Warehouse Robot](https://universe.roboflow.com/georgia-southern-university/green-warehouse-robot-detection) | 281 | Overhead fisheye ceiling camera | ❌ |
| [Robotic vacuum cleaner v2](https://universe.roboflow.com/um-eaupe/robotic-vacuum-cleaner-v2) | 303 | Vacuum *parts* (filters, brushes, manual) | ❌ |
| [robotcar](https://universe.roboflow.com/mayu/robotcar) | 112 | Traffic lights / stop signs | ❌ |
| [robot](https://universe.roboflow.com/wzry-bettergebulin/robot-adtrw), [Robot Detector](https://universe.roboflow.com/dottorato/robot-detector), [TurtleBot Detection 2](https://universe.roboflow.com/cp214-for-project/turtlebot-detection-2) | 139 / 90 / 152 | Too small (not downloaded) | ❌ |
| Duckietown (Roboflow copy, from Furkan's list) | 200 | Duckiebots, wide-angle lens, dark; **no cones** | ❌ |
| Planetary "rover" sets (NASA rover, Arena 1, …) | – | Mars-rover pictures / crater objects | ❌ |
| Kobuki, Pioneer 3-DX, AgileX LIMO, Scout Mini, ROSbot | – | Nothing found on Roboflow Universe | – |

**Conclusion:** public data adds only **one good new rover type (Jackal)** plus two optional ones. The rover class will stay
narrow until we know which rover the instructor uses and photograph it ourselves (300–500 images, our camera height).

## Lower-body persons

| Candidate | Unique images | What it really shows | Verdict |
|---|---|---|---|
| [legs-finder](https://universe.roboflow.com/project-whwa9/legs-finder) v1 | 2,226 (no augmentation) | Phone at **knee/hip height**, people standing/walking indoors, upper body cut off by the top edge. Class `legs`. CC BY 4.0 | ✅ **Add**, map `legs` → `person` after extending each box up to the image top (our `person` box = whole visible person). Few rooms/people, so cap ~1,000 |
| [human-lower-limb](https://universe.roboflow.com/dsa3101project/human-lower-limb) | 957 (all versions 2–3× augmented with rotation) | **Floor-level** camera in a corridor/mall, walking legs, often dim light. Screenshots with a video-player toolbar at the top. CC BY 4.0 | ✅ Add, crop away the toolbar and the black side bars (19 % each side), same box rule |
| [leg detection & person](https://universe.roboflow.com/legs-detection-zixkj/leg-detection-person) | 8,167 (v2/v3 augmented, rotated 90°) | People lying on the floor (fall detection) and sports; left/right leg boxes | ❌ wrong scenes |
| [feet (People/Shoe)](https://universe.roboflow.com/mini-project-jetak/feet-fnabi) | 4,008 | Checked 2026-12-01, see below | ❌ |
| [Human Body](https://universe.roboflow.com/dataregenerator/human-body-kcosm) | 579 | Body-part boxes (head/leg/foot), not checked | Low priority |
| [JRDB](https://jrdb.erc.monash.edu/) | 2.4 M boxes | Robot-mounted cameras, all people labelled. Login required; licence reported as **CC BY-NC-SA 3.0** (third-party source) | Later, if licence is OK for the course |
| [SiT dataset](https://proceedings.neurips.cc/paper_files/paper/2023/file/4d6a000c216974f59e597bc878cd6325-Paper-Datasets_and_Benchmarks.pdf) | – | Robot-mounted 360° cameras; 2D boxes derived from 3D cuboids | Later |
| [IDSIA small ground robot](https://people.idsia.ch/~giusti/hri14/) | – | RGB-D from a small ground robot; legs labelled as **points**, not boxes | ❌ for YOLO |

**Synthetic lower-body crops:** cut existing fully labelled person images (COCO, Liam lab; not the overhead CCTV set) below the head/torso, as in the
test above. No labelling cost, and every person in the image stays labelled. Recommended as the main source, with
legs-finder and human-lower-limb adding the real low viewpoint.

## Second search for lower-body people (2026-12-01)

**Method:**
- Web search: Roboflow Universe; robot, gait and following datasets.
- Roboflow API metadata for the unique image count.
- The weekly export limit was still reached, so each Roboflow candidate was checked on a **preview sheet** of 16 random
  labelled images with their boxes, fetched one by one through the API like on the Universe page. No dataset export.

| Candidate | Unique images | What it really shows | Verdict |
|---|---|---|---|
| [LowerBodyDetection](https://universe.roboflow.com/moveup-care/lowerbodydetection) (moveUP care) | 5,172 (2,288 `lower_body` boxes) | People **lying** on sofas/beds with knee bandages (rehab-video frames) | ❌ wrong scenes |
| [feet (People/Shoe)](https://universe.roboflow.com/mini-project-jetak/feet-fnabi) | 4,008 (no augmentation) | Mostly **shoe product photos**. Where legs are visible only the shoes are boxed (would teach legs = background). A few low street/mall views with whole people boxed | ❌ (at most the few `People` images) |
| [Human-Foot-Person](https://universe.roboflow.com/napat-9ca5a/human-foot-person) | 4,236 | Open-Images-style photos; inconsistent labels (statues as Person, crowds as one box, legs with only foot boxes) | ❌ |
| [shoe-walking](https://universe.roboflow.com/keyboards-tjtri/shoe-walking) | 4,029 (versions 2–3× augmented) | Only `shoe` boxes | ❌ (a shoe box is not a person box) |
| [human lower body](https://universe.roboflow.com/priyanshu-kumar-fjezw/human-lower-body), [foot and leg](https://universe.roboflow.com/rohail/foot-and-leg), [walking-gait](https://universe.roboflow.com/meghana-paturu-nemkf/walking-gait), [Walking](https://universe.roboflow.com/huy-nguyn-ngc-quang/walking-l8uer), [walking person](https://universe.roboflow.com/comsats/walking-person) | 192 / 265 / 6 / 5 / 27 | Too small | ❌ |
| footcam leg-bottom-1/2 | – | Listed in search results, but the API says the projects do not exist or are private | – |
| [People Detection](https://universe.roboflow.com/leo-ueno/people-detection-o4rdr) | 7,261 | Mix of many Universe sets with ~60 unrelated classes | ❌ |
| [PhysioNet multi-gait-posture](https://physionet.org/content/multi-gait-posture/1.0.0/) | 166 k frames, 14 people | Cameras on a robotic walker, CC BY 4.0, but **depth images only** (no RGB); skeleton labels from IMUs | ❌ for an RGB detector |
| [HARPER](https://intelligolabs.github.io/HARPER) (Spot robot) | 60 k frames, 17 people, 1 room | Low body cameras see people only partially, but they are **greyscale** fisheye; 3D poses, no 2D boxes | ❌ |
| [RPF-quadruped](https://medlartea.github.io/rpf-quadruped) (Go1, camera 0.5 m) | – | Walking person from a low camera, but ground truth is UWB/motion capture, no boxes | ❌ unless labelled by us |
| [TPT-Bench](https://medlartea.github.io/tpt-bench) | 572 k boxes | Only the **target** person is boxed (other people unlabelled); panoramic cart camera | ❌ |
| [CrowdBot v2](https://zenodo.org/records/17730560) | 266 k frames | Qolo robot RGB-D, faces removed; person boxes are detector outputs, not hand labels | ⚠️ only as extra unlabelled video |
| [FROG](https://robotics.upo.es/datasets/frog/laser2d_people/) | 400 k scans | Knee-high **2D LiDAR** only | ❌ |

**Conclusion:**
- There is no further public RGB dataset of people seen from a low camera with proper person boxes. legs-finder and
  human-lower-limb (already in round 3) remain the only good ones.
- The scalable source is **more synthetic crops**. COCO train2017 (annotations already cached, images downloadable one by
  one from cocodataset.org, no Roboflow limit) has **16,685 images** with a large, standing, fully labelled person and no
  crowd region. 9,553 of them show at most 3 people. The round-3 crops use only 742 COCO val images.
- The real low viewpoint still has to come from **our own Pi-camera recordings** at robot height.

## Limits and next steps
- **Roboflow limit:** workspaces younger than 30 days may download only 20 datasets per week from other workspaces. The limit
  was reached on 2026-11-30. Everything listed as checked is already downloaded locally (`data/raw/candidates/`, not in Git).
- Next training round: ASL Jackal + legs-finder + human-lower-limb + synthetic crops, then repeat the lower-body test.
- Own recordings with the Pi Camera v2 at the planned height remain the most valuable data (person from behind, legs only,
  the real rover).
