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

## Third search: people seen from ground level (2026-12-12, round 4)

**Goal:** people filmed from a camera near the ground, as on our robot. The camera height is planned at about 0.25 m (not
measured yet). With the Pi camera v2 (vertical FOV 48.8°) and a level camera, a person 1–2 m away (FR3.3) is visible from
the floor up to about 0.7–1.15 m, i.e. legs up to the hips (table in
[`FurkanOnur/dataset_candidates.md`](../../../FurkanOnur/dataset_candidates.md)).

**Method:** web search for robot, person-following, quadruped and low-viewpoint pedestrian datasets and for Roboflow
Universe projects. Roboflow candidates were checked with API metadata and a 16-image preview sheet; the research datasets
on their own pages and sample figures.

| Candidate | Unique images | What it really shows | Verdict |
|---|---|---|---|
| [InOutDoorPeople](https://adaptivefusion.cs.uni-freiburg.de/) (Freiburg, IROS 2016) | 8,305 annotated frames, 4 video sequences | Kinect v2 on a **mobile robot** (about 1 m high) driving from a lab hall through corridors to outdoors among walking people, often seen from behind, midday and dusk. Class `person`. **Not every person is boxed**: yolo11x (conf 0.5) found 878 unboxed people in 541 of the 1,615 frames we kept, mostly far away or close and cut off by the image edge. Research use only (no commercial use; fine for the course). 29 GB zip, but the 960×540 RGB frames (5.2 GB) can be fetched alone | ✅ **Add** (with pseudo-labels for the missing people) |
| [JRDB](https://jrdb.erc.monash.edu/) | 60 k frames, 2.4 M 2D boxes | Robot cameras, all people boxed | ⚠️ Needs an account (registration by the team), CC BY-NC-SA 3.0, very large. Not needed for round 4 |
| [DobotTrack](https://arxiv.org/html/2611.09041v1) (quadruped person following) | 596 k frames | Only the followed person has a mask; no public data release found | ❌ |
| QuadTrack (quadruped, omnidirectional MOT) | – | 360° panoramic annular lens, not a normal camera | ❌ |
| [humans_data](https://universe.roboflow.com/phd-y7rfl/humans_data) (Roboflow) | 8,283 | Ordinary photos at eye height plus thermal images; many people not boxed | ❌ |
| [Vacuum Challenge](https://universe.roboflow.com/mapulder/vacuum-challenge-zmwmy) (Roboflow, two copies) | 755 | Classes porter / robot / vacuum; no person class | ❌ |
| [legdetect](https://universe.roboflow.com/narens/legdetect) (Roboflow) | 50 | Too small | ❌ |
| LowLoc, TRNT, NSV, HRBUST-LLPED | – | Localisation / multispectral / drone / wearable datasets, no low person boxes | ❌ |

**Conclusion:**
- One new real low-viewpoint source: **InOutDoorPeople**. Its camera (about 1 m) is higher than ours, so its frames are
  also cut down to our camera's view (synthetic crops, below).
- The scalable source stays **synthetic crops**, now from **COCO train2017** with a stricter selection
  (`scripts/prepare_coco_legs.py`): of 64,115 train images with people, 4,399 show a large upright person whose ankles and a
  knee are marked *visible* in the COCO keypoints, with no crowd region, at most 4 people and no bicycle, motorcycle,
  horse, skis, snowboard, skateboard or surfboard overlapping the person. 3,000 were downloaded.
- **Low-camera framing** for the new crops: each crop draws its own camera height (0.10–0.40 m) and distance (0.4–1.8 m);
  with the vertical FOV of 48.8° and a 1.7 m person this gives how much of the person a level camera sees. Cuts are
  limited to 20–70 % of the person's height: about 13 % of the crops cut 20–40 %, 49 % cut 40–55 % and 38 % cut 55–70 %
  (legs up to the hips, what the robot sees at the following distance). Deeper cuts (shins and feet only) are left out
  on purpose (decision 2026-12-12). A first try with 0.15–0.45 m / 0.4–2.5 m gave only about 10 % of crops with
  60 % or more cut away.
- Our own Pi-camera recordings at robot height are still the most valuable data, and the only true test set.
- **Round-4 set** (`data/merged_v4`, see [`merge_report_merged_v4.md`](merge_report_merged_v4.md)): InOutDoorPeople
  846 / 267 / 502 images (train / val / test, split by video sequence), 2,500 COCO legs crops, 444 + 150 InOutDoor crops
  (train + val), round-3 sources and crops unchanged. Measured cut depth: 78 % (COCO) and 80 % (InOutDoor) of the new crops
  cut 40–70 % of the person away, none deeper. Notes: InOutDoorPeople frames have a 4–5 px black strip at the top and
  bottom (under 1 %), left in. Its held-out test sequence gives a **robot-view lower-body test** (808 people, 744
  hand-labelled, 64 pseudo-labelled): `eval_lowerbody.py ... --data-dir data/merged_v4 --sources person_inoutdoor --split test`.
