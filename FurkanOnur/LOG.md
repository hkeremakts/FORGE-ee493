# FurkanOnur – Work Log

Newest entry at the top. Format is defined in [RULEBOOK.md](../RULEBOOK.md).

### 2026-11-29 – Dataset search for Kerem's detection model (obstacles and low camera angle)
- **What I did:** Searched public datasets to fill two gaps in Kerem's merged detection set (see `HuseyinKeremAktas/README.md`):
  (A) no obstacle data (FR3.2), (B) no data from a low, robot-height camera (FR4.2, FR4.3). Checked class lists, size,
  license and viewpoint for each candidate. Results and links are in [dataset_candidates.md](dataset_candidates.md).
- **Decisions:**
  - **Decision:** Propose CURC F1Tenth Car Detection (3,034 images, CC BY 4.0) as the first addition for `rc_car`.
    **Alternatives considered:** keep only the current RC car sets (Hugo, Cranfield); other small F1/F1TENTH sets on Roboflow.
    **Reason:** 1:10 RC cars, the same scale as an RC target; largest set found with an open license. Viewpoint must still be checked on a contact sheet.
  - **Decision:** Propose a generic `obstacle` class built from inovive obstacles-detection + extra COCO classes (+ Duckietown cones), only if Kerem adds an obstacle class.
    **Alternatives considered:** project-wcqez indoor-obstacles (size unknown); many small cone/box sets (20–300 images, outdoor or top-down).
    **Reason:** Real arena obstacles are not defined yet; a generic class from the largest indoor CC BY 4.0 sources costs least until the instructor answers.
  - **Decision:** Propose JRDB as the robot-egocentric `person` source; TPT-Bench as lower priority.
    **Alternatives considered:** TPT-Bench first.
    **Reason:** JRDB labels all people; TPT-Bench labels only the target person, so other people would need pseudo-labels.
  - **Decision:** Rank datasets by match to our camera (Raspberry Pi Camera Module v2, rectilinear lens, 62.2° H / 48.8° V FOV); Duckietown moved to lower priority.
    **Alternatives considered:** rank only by size and class match.
    **Reason:** YOLO resizes to 640 px, so resolution hardly matters, but lens distortion and viewpoint do. Duckiebots likely use a wide/fisheye lens (to verify).
  - **Decision:** Final proposal to Kerem: add F1Tenth (rc_car) and truncated-person crops generated from the existing COCO/CCTV person images now; JRDB only if its license allows; obstacle sets wait for the obstacle-class decision; Duckietown, TPT-Bench and small sets not used now.
    **Alternatives considered:** adding every candidate at once.
    **Reason:** These cover the two largest gaps (low-angle RC cars, close truncated people) with the least risk. The others have open license, lens or labelling problems.
  - All of the above are proposals. The final choice is Kerem's (his folder and config).
- **Results / measurements:** No public dataset found with people seen from ~20–40 cm camera height. Duckietown is the only
  floor-level obstacle/rover source (~1,956 images, small robots). Own arena recordings remain necessary for `person`.
  - Geometry check (calculation, not measured): with a level Pi Cam v2 at 0.2–0.4 m height, the top of the visible area at 1.0 m is
    0.65–0.85 m and at 2.0 m is 1.11–1.31 m; a whole 1.75 m person fits only beyond ~3.0–3.4 m. At the FR3.3 following
    distance (1.0–2.0 m) only legs/hips are visible, so truncated-person examples are needed and the camera tilt is critical.
- **Problems / open questions:** Duckietown original license page and the F1Tenth capture setup could not be read (rate limit / empty description).
  JRDB license and download terms not checked yet. Obstacle type in the arena still unknown. Camera height and tilt still open (Ömer).
- **Next steps:** Discuss camera tilt with Ömer, Kerem and Şevval (truncated-person problem). Send dataset_candidates.md to Kerem.
  Record test frames with the Pi Cam v2 at 2–3 candidate heights/tilts. Kerem checks contact sheets (viewpoint, class names) before adding to `datasets.yaml`.
  Record own arena images once the camera height is fixed. Datasets go to the team Google Drive, not Git.

### 2026-11-24 – Repository setup, UWB research and ground station planning
- **What I did:** Set up repository access and my AI workspace. Filled in README with subsystem, related FR codes (FR5.1, FR5.2, FR2.5, FR2.3) and work package T11. Researched how the UWB anchors and tag communicate and work, as support for Mehmet Ali (Localization). Started thinking about the ground station platform.
  - Researched how UWB works, how the anchors communicate with the tag, and the possible communication methods. Prepared a pros/cons comparison of these methods, to be discussed with Mehmet Ali (Localization) and Şevval.
  - Researched camera options for the robot.
- **Decisions:** None yet.
- **Results / measurements:**
  - Camera: identified 3 risks with the provided camera (Raspberry Pi Camera Module v2):
    - (1) At distances below 1 m, a person may not fit in the field of view. This is relevant to FR3.3: the following distance is 1.0–2.0 m, but the minimum allowed distance is 0.7 m, so the risk can occur when the robot is between 0.7 m and 1 m from the target.
    - (2) Rolling shutter: the image may skew and distort while the robot rotates 360°. This is relevant to FR4.1 (360° scan ≤ 10 s). Choosing the rotation speed within this limit may reduce the distortion; to be discussed with the team.
    - (3) Noise increases in low light.
  - A stereo camera only adds depth perception; it carries the same 3 risks as the provided camera.
  - Alternative mono camera: Raspberry Pi Camera Module 3 Wide. It eliminates risks (1) and (3) without extra hardware; risk (2) remains, as it is also rolling shutter.
  - Preliminary recommendation (not yet discussed with the team): continue with the provided Camera Module v2, and switch to the Camera Module 3 Wide if one of these risks causes a problem in testing.
- **Problems / open questions:** (1) Web-based interface or desktop application for the ground station? (2) The communication method with the robot is not defined yet (with Ömer); camera choice depends on the link bandwidth (to be agreed with Ömer and Kerem).
- **Next steps:** Agree on the communication method and its bandwidth with Ömer. Select the camera together with Ömer and Kerem. Compare web-based and desktop options against FR5.1 and FR5.2, then decide.
  - Discuss the UWB communication options with Mehmet Ali and Şevval.
  - Discuss the camera recommendation with the team (Kerem, Ömer), including the rotation speed for the 360° scan.

### 2026-11-14 – Folder created
- **What I did:** Folder, README.md and LOG.md created from the team template.
- **Decisions:** –
- **Results / measurements:** –
- **Problems / open questions:** –
- **Next steps:** Fill in README.md (subsystem, related FR codes) and start logging work.
