# FurkanOnur – Work Log

Newest entry at the top. Format is defined in [RULEBOOK.md](../RULEBOOK.md).

### 2026-12-30 – Time plan slide simplified
- **What I did:** Removed the open module work (T3, T4, T5, 15–28 February), the word "done" and the reserve label (24–30 May, now part of the system tests bar) from the time plan slide, and the matching sentences from the speech.
- **Decisions:**
  - **Decision:** Leave the three open module points off the slide and out of the speech. **Alternatives considered:** keeping the orange bar and naming the three points. **Reason:** my choice for a simpler slide; the points are still open and stay in the Conceptual Design Report (Section 6.4), so I answer them if asked.
- **Results / measurements:** No new measurements.
- **Problems / open questions:** The team plan asks us to name unmet limits openly; the other speakers should cover these three points in their parts.
- **Next steps:** Practise the shorter speech with a timer.

### 2026-12-30 – Interface and integration slides separated
- **What I did:** Split the first slide of my oral presentation part into two: the operator interface, and the eight integration stages. My part now has 4 slides; the speech and its timing are unchanged (11:40–14:00).
- **Decisions:**
  - **Decision:** Use separate slides for the interface and the integration stages. **Alternatives considered:** one shared slide with a new title and a picture label. **Reason:** on one slide, the eight stages looked like stages of the GUI; the team plan also asks for one main idea per slide.
- **Results / measurements:** No new measurements.
- **Problems / open questions:** The team plan gives my part 3 slides; the team must agree to 4.
- **Next steps:** Tell the team about the extra slide and replace the interface picture with one that shows live video.

### 2026-12-29 – Subsystem test documents (new test-sheet template)
- **What I did:** Moved the FORGE RAPTOR subsystem test document (Vehicle Motion, 2D Localization, Object Detection) into the new Test-Sheet template, shortened it to the template limits and checked it against the assessment rubric. Rewrote the Vehicle Motion tests (T-VM1 ground speed over 3 m, T-VM2 straight line, T-VM3 turn in place, T-VM4 safe stop), filled in the measured results, added a formula table, a Results and Discussion section, and a column showing which RAPTOR requirement each test supports.
- **Decisions:**
  - **Decision:** One test sheet per subsystem in a single .docx. **Alternatives considered:** One sheet per test; three separate files. **Reason:** The template is a module-level sheet; one file is easier to submit.
  - **Decision:** T-VM1 measures ground speed over 3 m with a hand stopwatch and compares v = 3 m / t with v_exp = n·C/60. **Alternatives considered:** Wheels-lifted rpm check; video timing. **Reason:** Tests the real driving speed including slip; stopwatch timing chosen by the team, its ≈ 0.2 s uncertainty is stated in the document.
  - **Decision:** 5 trials per row and parameter sweeps (60/90/120 rpm, 1–3 m, 180°/360°, stop at three speeds). **Alternatives considered:** 3 trials, fixed parameters. **Reason:** The rubric marks too few trials and missing sensitivity parameters as weaknesses.
  - **Decision:** Every measuring device is verified against an independent reference (Table 1, with measured value and Passed column). **Alternatives considered:** Using the robot's own encoder values as the measurement. **Reason:** The rubric requires ground truth and verification; the encoders are part of the system under test.
  - **Decision:** Bold = requirement or limit from the RAPTOR project document, plain = requirement or limit set by our team (VM-R1–R4, LOC-1–6, OD criteria). **Alternatives considered:** No visual distinction. **Reason:** Makes clear which limits are imposed and which are our own.
  - **Decision:** VM-R3 heading limit set to ±10°. **Alternatives considered:** ±5°. **Reason:** Encoder heading is not used alone; the localization heading comes from the gyroscope corrected by UWB.
  - **Decision:** Results column states the RAPTOR requirement each test "supports", not "satisfies". **Alternatives considered:** "Satisfies". **Reason:** A module test cannot prove a system-level requirement such as FR1.1 alone.
- **Results / measurements:** Measured wheel circumference C = 200 mm (effective diameter 63.7 mm). T-VM1 passed (−1.6 / +1.9 / 0.0 %), T-VM2 failed at 1 m (+4.5 %) and passed at 2–3 m, T-VM3 passed, T-VM4 passed (0.32–0.38 s button, 0.19 s Wi-Fi loss). Encoder over-counting is explained by two firmware constants: C 200 mm instead of 204 mm and 831 instead of 825 counts per revolution.
- **Problems / open questions:** Results do not yet include the planned figures, 95 % confidence intervals and the full sensitivity results; the Date row must state the retest date if some tests were repeated after a firmware change; raw trial values are not in the document.
- **Next steps:** Set C = 200 mm and 831 counts per revolution in the firmware, repeat T-VM2 and T-VM3; add figures and confidence intervals to the results; team review before submission.

### 2026-12-28 – Slides for my part of the EE493 oral presentation
- **What I did:** Prepared 3 slides and a speech of about 280 words for my slot (11:40–14:00): user interface and integration stages, time plan, deliverables, team and ending. Slides: https://claude.ai/artifact/6kT7K3gPwgzDAM3yaborm2 (private until shared). Covers rubric criteria 3 and 5; content follows the Conceptual Design Report (Tables 14–16, Figures 8 and 11) and links to FR5.1, FR5.2 and FR2.5.
- **Decisions:**
  - **Decision:** Show the eight integration stages in three groups, each with its reason. **Alternatives considered:** the full Table 16; eight separate boxes. **Reason:** criterion 3 asks why each step is needed, and the full table is not readable at 20 pt.
  - **Decision:** Merge the 15 work packages into five rows in the Gantt chart. **Alternatives considered:** Figure 11 of the report as it is. **Reason:** its text is too small for a slide; bar dates are the same as in the report.
  - **Decision:** Say openly that the robot data arrives 2 times per second (FR5.1 needs 5) and that the stop was tested only without motors. **Alternatives considered:** leaving it for the questions. **Reason:** the team plan asks us to name unmet limits.
- **Results / measurements:** No new measurements.
- **Problems / open questions:** The interface picture shows the window before a connection; a picture with live video would be stronger.
- **Next steps:** Practise with a timer, replace the interface picture if possible, and merge the slides into the team file.

### 2026-12-26 – Conceptual Design Report: my sections and final check
- **What I did:** Work of 25–26 December on the team report in the shared LTX project.
  - Wrote or revised my parts: system architecture (4.1), drive and control parts of 4.6, GUI (4.10), Vehicle Motion test results (5.2), 6.1, 6.2, 6.4, the GUI test plan in 6.8, the Conclusion (7), the drive appendix (C) and the user scenarios (G).
  - Reran the wheel-speed simulation at 10 V, the battery warning limit, and redrew Figure C1 in LaTeX.
  - Updated the Gantt chart, the interface tables (F1, F2) and the appendix links.
  - Checked the full report against the rubric, both in the PDF and in the LaTeX source. Links to FR2.5, FR3.1–FR3.3, FR5.1 and FR5.2.
- **Decisions:**
  - **Decision:** Desktop program for the ground station GUI. **Alternatives considered:** Web page. **Reason:** It combines the GPU detector, video and driving commands in one window, and can stop the robot in manual driving when the window loses focus.
  - **Decision:** PI control with feed-forward for the wheel speed. **Alternatives considered:** Open loop, P, PID. **Reason:** Open loop and P leave a speed error; PI removes it.
  - **Decision:** Active braking for the stop, if needed. **Alternatives considered:** Only switching off the motor drive. **Reason:** Backup for a shorter stop.
  - **Decision:** Simulate at 10 V instead of a higher battery voltage. **Alternatives considered:** 11.1 V. **Reason:** 10 V is the battery warning limit, so it is the worst case in normal operation.
  - **Decision:** State the 18.8 cm localization result as "RMS position error". **Alternatives considered:** "Position error". **Reason:** The value is the largest RMS value, not the largest single error.
- **Results / measurements:**
  - Simulation only (120 rpm, 10 V, loaded): steady-state speed error −51.4 % for open loop and −72.9 % for P. PI and PID reach the set speed in 0.75 s and 0.61 s.
  - No new hardware measurements. The Vehicle Motion results are in the entry of 2026-12-29.
  - The report was built without errors: 42 pages, 20 of them body text.
- **Problems / open questions:**
  - Six values do not meet their limits yet: heading error (7.4°, target 5°), wheel distance error at 1 m (4.5 %, limit 3 %), false persons (0.143 per image, limit 0.05), GUI data rate (2 per second, at least 5 required), UWB range bias (−30 cm in one session, limit 10 cm) and the ESP32 backup stop if the Pi fails (5 s, limit 1 s).
  - Does the present firmware already brake actively on a stop command? To be confirmed by Şevval.
  - The complete GUI has not been tested; the stop command was tested only without motors.
- **Next steps:** Raise the ESP32 data rate to at least 5 per second (FR5.1), shorten the ESP32 command timeout, and test the GUI and the stop with motors (FR5.2).

### 2026-12-03 – ESP32 toolchain setup and Test 5 bench test (ESP32 + BTS7960 + JGB37-520)
- **What I did:** Supporting Motion Control (FR3.1–FR3.3).
  - Set up the ESP32 toolchain on my PC: Arduino IDE 2.x, the Espressif ESP32 board package and the Silicon Labs CP210x USB–UART driver (our ESP32 DevKit V1 uses a CP2102). Board: "ESP32 Dev Module", port COM5.
  - Uploaded the test sketch `test5_motor_encoder.ino`. It drives two JGB37-520 motors through BTS7960 drivers from Serial commands (`L/R/B <percent>`, `S`, `Z`), limits PWM to 60 %, stops 5 s after the last command, and reads the quadrature encoders with interrupts.
  - Wired everything following the team's Test 5 wiring sheet: encoder powered from the ESP32 3V3, left motor RPWM/LPWM = GPIO23/19, encoder A/B = GPIO32/33; right motor RPWM/LPWM = GPIO18/27, encoder A/B = GPIO25/26.
  - Tested the left motor in both directions and debugged the reverse direction and the encoder readings.
- **Decisions:**
  - **Decision:** Use Arduino IDE for ESP32 bring-up and bench tests. **Alternatives considered:** VS Code + PlatformIO, ESP-IDF. **Reason:** Fastest way to verify the board, wiring and drivers. We can move to PlatformIO or ESP-IDF later when the firmware grows (PID, Pi–ESP32 link).
  - **Decision:** Find the reverse-direction fault by swapping the RPWM and LPWM wires at the driver. **Alternatives considered:** Replacing the BTS7960; changing the code. **Reason:** One swap separates a driver fault from a fault in the ESP32 signal path, without new parts or code changes.
- **Results / measurements:**
  - Serial link works at 115200 baud, line ending "New Line".
  - Left motor forward works: `L 20`, `L 40`, `L 80` all turn it. `L 80` is limited to 60 % by `MAKS_YUZDE`.
  - Left motor reverse does not work: `L -20` does not turn it.
  - Swap test (RPWM ↔ LPWM wires swapped at the driver): `L 20` turned the motor in the opposite direction, and `L -20` still did not turn it. So both half-bridges of the BTS7960 work, and L_EN is fine. The GPIO19 signal does not reach the driver. The fault is in the GPIO19 → LPWM path (jumper, breadboard contact or the pin itself).
  - Encoders: both motors show `A B 11` and a count of 0 all the time, even when the shaft is turned by hand. The pins stay at the pull-up level, so the encoders give no signal. Cause not found yet.
  - Right motor: not tested yet.
- **Problems / open questions:**
  - GPIO19 → LPWM path is not fixed yet.
  - Encoders give no signal. Still to check: the 3V3 rail and the voltage at the encoder's own VCC/GND, encoder A with a multimeter while turning the shaft, and the wire colours on the motor's label.
  - The 836 counts per output-shaft revolution (`SAYIM_PER_TUR`) were measured in Test 4, so the encoders worked before. What was different in Test 4 (encoder supply 3V3 or 5V, pins)?
  - Some JGB37-520 Hall encoders may need 5 V. If one gets 5 V, its outputs must stay safe for the 3.3 V ESP32 inputs (open-collector with ESP32 pull-ups).
  - The BTS7960 logic header on our board may not match the drawing on the wiring sheet (handwritten note on the sheet). To be checked against the labels on the board.
- **Next steps:**
  - Replace the GPIO19 jumper, use another breadboard hole and measure GPIO19 during `L -20` (about 0.6–0.7 V average expected). If the pin gives no signal, move LPWM to GPIO21 (`SOL_LPWM = 21`) and update the wiring sheet.
  - Test the right motor with `R 20` and `R -20`.
  - Debug the encoders with the motor supply off, following the checks above. Then confirm `SAYIM_PER_TUR` and the rpm readings.
  - Tell Şevval (Motion Control lead) the results, and ask how the encoders were wired in Test 4.

### 2026-12-05 – Review of the Object Detection test document against the assessment rubric
- **What I did:** Checked Kerem's test document section (`RAPTOR_Test_Document_Object_Detection.docx`, generated by
  `HuseyinKeremAktas/test_document/source/build.js`) against the "Test Document Assessment Guidelines" rubric (test scenario
  and procedure, test tables, analysis methods, format). Filled the empty expected values from Kerem's measured results and
  fixed the gaps found. An independent reviewer with no context then checked the corrected version (bands 9 / 9 / 9–10 / 8–9);
  most of its findings were fixed as well. The corrected .docx and patched `build.js` are in
  [test_document_review/](test_document_review/) for Kerem to apply in his folder.
  - Expected recall from `raptor-detection/results/lowerbody_test.md` (round-3 model, 217 people; recall at 100 / 60 / 40 / 25 %
    of the person's height visible: 90.8 / 86.2 / 76.0 / 54.4 %). With Eq. 1 (h_cam = 0.25 m, 1.75 m person) the visible share
    is 40 / 66 / 92 / 100 % at d = 1 / 2 / 3 / ≥ 4 m, giving expected recall ≥ 76 / 86 / 89 / 90 % (linear interpolation, rounded down).
  - Other fixes: numeric pass criteria in Section 1 and Table OD-S with named, pooled OD-1 rows; FR4.2 scope paragraph
    (capture + Wi-Fi transfer measured in a separate video-transfer test); OD-4 bearing ground truth; mAP 0.758 (person) vs
    0.772 (all classes) clarified; basis for every expected value in Table OD-B (IoU marked as design target); Wilson formula
    corrected (z²/(4n²)); orientation and test person as indicator terms in the logistic regression; `t_total max` column in
    OD-7; OD-6 made consistent with an exact Poisson interval for FPI; assumed exposure time for the blur equation; OD-7 images
    drawn at random, stratified by distance; count accuracy defined as TP = k and FP = 0; validation split described as
    "held out from training, used for checkpoint selection".
- **Decisions:**
  - **Decision:** Expected recall in OD-1 from the lower-body test, mapped by the visible share of the body height (Eq. 1).
    **Alternatives considered:** leaving recall cells empty; design targets without a measurement; mapping by test-case name.
    **Reason:** the rubric needs an expected value in every test table; a measurement of the same frozen model is the strongest
    basis. `eval_lowerbody.py` cuts at a fraction of the person's height, so the visible share is the correct key.
  - **Decision:** Minimum recall 70 % from FR4.2: (1 − R)⁴ ≤ 1 % with 4 independent chances in 2 s. Used where no measurement
    exists (100 lux, 1.0 m/s, overlapped rear person) and as the pass limit at both ends of the following range.
    **Alternatives considered:** independent frames (much lower limit); a fixed 90 % everywhere.
    **Reason:** consecutive frames are correlated, so 4 chances is conservative; 90 % has no basis for degraded conditions.
  - **Decision:** Pass criteria at d = 1 m and d = 2 m (recall ≥ 70 %, 27 images pooled each) in addition to d = 4–6 m.
    **Alternatives considered:** criterion only at d = 4–6 m (original).
    **Reason:** the robot follows at 1.0–2.0 m (FR3.3); the original criterion did not cover the operating range.
  - **Decision:** Pool 27 images for the recall pass criteria (45 for bearing).
    **Alternatives considered:** more images per row; 9 images per row.
    **Reason:** with 9 images, 8/9 = 89 % already misses a 90 % expectation; pooling keeps the capture time unchanged.
  - **Decision:** Processing pass criterion t_total max ≤ 500 ms on both laptops; 2 s remains the end-to-end check at integration.
    **Alternatives considered:** t_total max ≤ 2 s; ≤ 350 ms.
    **Reason:** 2 s spends the whole FR4.2 budget on processing; 350 ms conflicts with the CPU t_inf p95 ≤ 400 ms.
    500 ms leaves ≥ 1.5 s for capture and Wi-Fi transfer.
  - **Decision:** OD-4 bearing reference = centre of the labelled box; interpolated path position only as a plausibility check.
    **Alternatives considered:** interpolated position from the timing marks as the reference.
    **Reason:** with the ±10 % speed tolerance the interpolated position is only good to about ±1.5°, too coarse for a 2° limit.
  - **Decision:** OD-6 scene rows use the pooled rate (≤ 0.05 at τ = 0.25, 0 at τ = 0.40); pass criterion ≤ 2 false boxes in 40 images;
    exact Poisson interval for FPI. **Alternatives considered:** ≤ 0.10 per scene with ≤ 0.05 overall (original); Wilson interval.
    **Reason:** the original per-scene limits allowed 0.10 overall; FPI is a count rate, not a share.
  - **Decision:** Occlusion expectations (≥ 87 / 81 / 54 %) read off the lower-body curve by visible width share; count
    accuracy as the product of per-person recalls. **Alternatives considered:** FR4.2 minimum for all levels.
    **Reason:** graded, explainable expectations; marked as approximate in the document.
  - **Decision:** Leave the 90 % threshold at d = 4–6 m and the sample sizes unchanged.
    **Alternatives considered:** lower the threshold to 85 %; state criteria as counts with an "inconclusive" outcome.
    **Reason:** team decision; the threshold sits close to the measured 90.8 %, so failing is possible and is accepted as a known risk.
- **Results / measurements:** No new measurements. Rebuilt document validated (14 pages); numbers rechecked against the
  result files (Eq. 1, f_x, interpolation, Poisson bound, blur range).
- **Problems / open questions:**
  - The CPU time basis "≈ 160 ms" in Table OD-B has no source in Kerem's results (`fps_benchmark.md`: ≈ 62 ms on the
    i7-11370H CPU incl. ByteTrack). Left unchanged; to ask Kerem.
  - The video-transfer (capture + Wi-Fi latency) test referenced for the FR4.2 end-to-end time is not written yet (my part: camera/communication).
  - Margin at d = 1 m is small (expected 76 % vs 70 % minimum); our camera images may be harder than the public ones.
  - Minor items not changed: PyTorch version mismatch (2.15.0 vs 2.14.1 in the benchmark), live-stream 640 × 480 vs the
    benchmark's 720p recommendation, P and F1 defined but not tabulated.
- **Next steps:** Give `test_document_review/` to Kerem to apply and rebuild. Ask Kerem about the 160 ms basis. Write the
  video-transfer latency test. Discuss camera tilt with Ömer and Kerem using the 1 m expectation.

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
