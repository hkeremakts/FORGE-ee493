# MehmetAliAkinci – Work Log

Newest entry at the top. Format is defined in [RULEBOOK.md](../RULEBOOK.md).

### 2026-12-30 - Canva prompt for a power path slide
- **Record ID:** maa-2026-12-30-oral-presentation-power-path-prompt
- **Source:** Claude; work date 2026-12-30; Conceptual Design Report section 4.11 and page 6 of the presentation PDF.
- **Requirements:** PWR-1 to PWR-6 as listed in the report.
- **What I did:** Wrote a Canva prompt for an appendix slide showing the power path. The slide itself was not created.
- **Decisions:** Parts the report lists as not yet bought (emergency stop, charger, battery gauge) are marked as such.
- **Results / measurements:**
  - **Observed:** Not tested; the report states the complete circuit is untested.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Report estimates: 20.4 W average, 76.6 W peak, 63 min.
  - **Unverified imported claims:** Purchase status as of the report dated 2026-12-26.
- **Problems / open questions:** Purchase status may have changed since the report.
- **Next steps:** Build the slide and have the power system owner check it.

### 2026-12-30 - Consistency review of the full team presentation
- **Record ID:** maa-2026-12-30-oral-presentation-full-deck-review
- **Source:** Claude; work date 2026-12-30; 25-page presentation PDF and the EE 493 oral presentation rubric, supplied in chat.
- **Requirements:** FR1.1, FR1.2 and FR2.1 as quoted in the Conceptual Design Report.
- **What I did:** Viewed all 25 pages as still images and checked them for contradictions and rubric gaps. No slide file changed.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** Link-loss stop time is 0.19 s on page 17 and 0.73 s on page 19. A 1 m in 1.20 s video is shown while speed is reported met up to 0.4 m/s. The localization table on page 14 is unchanged. No deliverables list, sources or closing slide.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** Team test values on the other members' slides.
- **Problems / open questions:** The items above need confirmation by their slide owners.
- **Next steps:** Fix or explain the contradictions before the presentation.

### 2026-12-30 - Second review of the presentation slides: test table check
- **Record ID:** maa-2026-12-30-oral-presentation-test-table-check
- **Source:** Claude; work date 2026-12-30; owner's updated slide PDF, supplied in chat; follows maa-2026-12-30-oral-presentation-slide-review.
- **Requirements:** FR1.1 as quoted in the Conceptual Design Report.
- **What I did:** Compared the test slide table with section 5.1 of the Conceptual Design Report. Videos were not viewable; only their still frames. No slide file changed.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** Slide shows fused RMSE 28.3 cm at P3, while the report states a maximum of 18.8 cm. RMS of the three listed points is 14.7 cm (UWB) and 17.7 cm (fused); the slide shows 15.0 and 19.0 cm.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** Slide table values; their source run was not identified.
- **Problems / open questions:** Source run and overall-value method of the slide table are unknown.
- **Next steps:** Owner to confirm the source of the table values before presenting.

### 2026-12-30 - Review of the localization slides for the oral presentation
- **Record ID:** maa-2026-12-30-oral-presentation-slide-review
- **Source:** Claude; work date 2026-12-30; owner's draft slide PDF and the EE 493 oral presentation rubric, supplied in chat.
- **Requirements:** FR1.1, FR1.2, FR2.1, FR2.2 as quoted in the Conceptual Design Report.
- **What I did:** Reviewed the five draft pages against the rubric, the Conceptual Design Report, fusion/uwb_ins/config.py, engine.py and Simulation/README.md. No slide file changed.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** Draft has empty video boxes and empty measured values. It labels anchor isolation and recovery as planned, while the code already excludes and readmits anchors.
  - **Simulation:** Not run now; existing values from Simulation/README.md were read (T13, T15).
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Anchor fault handling is not validated on hardware. Simulated anchor relocation (T15) reached 0.64 m, above the 0.40 m limit.
- **Next steps:** Owner to choose one fault slide, fill measured values and add the videos.

### 2026-12-26 - CDR layout: smaller appendix figures and fewer page-end gaps

- **Record ID:** maa-20261226-cdr-appendix-figure-layout
- **Source:** User request in chat (26.12): remaining gaps at page ends, shrink figures if needed. Shared web LaTeX editor, main.tex.
- **Requirements:** Layout only; report text unchanged.
- **What I did:** In main.tex: scaled appendix images and TikZ pictures; reduced five Appendix I/J flowchart widths to 0.74 linewidth; replaced two forced \\newpage commands with \\par; let the Appendix A tree figure and the anchor-fault flowchart float; split the two Webots images into separate minipages; in the Conclusion added a zero paragraph skip and one extra line of page height so the last word no longer spills onto its own page. Rebuilt the PDF.
- **Decisions:**
  - **Decision:** Fix the gaps with layout commands, not by moving or cutting text.
  - **Alternatives considered:** Moving source blocks; shrinking all figures further.
  - **Reason:** The user asked to keep content unchanged and figures readable.
- **Results / measurements:**
  - **Observed:** PDF went from 46 to 43 pages (teammates were editing the same project during this work). Checked page thumbnails of the changed appendix pages and the Conclusion page.
  - **Simulation:** None.
  - **Theoretical expectations:** None.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Small gaps remain where a large table or image cannot be split. Later edits by teammates can move page breaks again.
- **Next steps:** Check the page breaks once more after the final content freeze.

### 2026-12-26 - Appendix layout: page breaks between appendices removed

- **Record ID:** maa-20261226-cdr-appendix-spacing
- **Source:** User request; shared LaTeX project main.tex.
- **Requirements:** Conceptual design report rubric (organization and appearance).
- **What I did:** Made the appendices flow one after another: disabled \clearpage inside the appendix part, placed appendix tables and figures in order with [H], added the float package and restored \clearpage before the document end. No text, table or figure content was changed.
- **Decisions:**
  - **Decision:** Change only layout commands in main.tex.
  - **Alternatives considered:** Resizing figures or splitting large tables to fill the remaining gaps.
  - **Reason:** The user asked not to change the content.
- **Results / measurements:**
  - **Observed:** Build succeeded; the PDF went from 48 to 46 pages. Some partial gaps remain where a large figure or table does not fit on the rest of a page.
  - **Simulation:** None.
  - **Theoretical expectations:** None.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Teammates were editing the same file at the same time.
- **Next steps:** If more space is needed, reduce the size of large appendix figures.

### 2026-12-26 - Full rubric review of the current Conceptual Design Report (no report changes)

- **Record ID:** maa-20261226-cdr-full-rubric-review
- **Source:** User request; Conceptual Design Evaluation Rubric 2023 v1; current PDF of the shared LaTeX project (52 pages).
- **Requirements:** Conceptual design report rubric.
- **What I did:** Read the 52 PDF pages against the rubric and checked the end of main.tex to explain the empty Appendix M. The report was not edited.
- **Decisions:**
  - **Decision:** Report findings only.
  - **Alternatives considered:** Fixing the findings directly in the shared editor.
  - **Reason:** The user asked for a check, and teammates were editing the report.
- **Results / measurements:**
  - **Observed:** Placeholders and red team notes remain; Appendix M has a heading only; Conclusion text overlaps the footer on page 22; wrong cross-references (Appendix K for unit prices, Appendix E for Table D4, Appendix L5 for Webots); report organization missing from the Introduction; test results not evaluated against standards; cost list incomplete; alternative concept has no cost or timeline risk.
  - **Simulation:** None.
  - **Theoretical expectations:** None.
  - **Unverified imported claims:** External reference contents were not checked.
- **Problems / open questions:** Figures and requirement values may change while teammates edit.
- **Next steps:** User decides which findings to fix.

### 2026-12-26 - Webots simulation platform with the current robot and the real estimators
- **Record ID:** maa-20261226-webots-platform
- **Source:** Claude Code, owner request, 2026-12-26. Implements Simulation/WEBOTS_TASK.md; follows maa-20261226-webots-baseline-import.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Built Simulation/ around the supplied RAPTOR model: two arenas, IMU/UWB/encoder/camera synthesis, fault injection, adapter to the existing fusion, IMU and UWB code, Turkish control page, recording, replay, 21 scenarios, tests and report pictures. Moved the earlier simulation to Simulation/baseline/.
- **Decisions:**
  - **Decision:** Reuse the live core (UwbInsCore) through a subclass in Simulation/. **Alternatives considered:** Separate simulation filters; editing fusion/. **Reason:** The simulation must test the code of the robot without changing it.
  - **Decision:** Provisional isosceles trapezoid for the test area. **Alternatives considered:** Coordinates of arena_live.yaml. **Reason:** That file has A2-A3 3.68 m and z 1.10 m, against the reported 3.86 m and 0.90 m. Four sides do not fix the shape.
  - **Decision:** Narrow the wheel contact to the wheel centre plane. **Alternatives considered:** Plain 27 mm cylinder. **Reason:** The cylinder turned 78.4 degrees for a 90 degree command; now 89.75.
  - **Decision:** Compare baseline repeat ranges within 1e-6 m. **Alternatives considered:** Exact equality. **Reason:** The original code failed exact equality in 5 of 6 Windows runs, with differences of about 1e-8 m.
- **Results / measurements:**
  - **Observed (hardware):** None.
  - **Simulation:** Webots R2025a, Windows 11: platform 28, Webots 14 and baseline tests PASS. Camera centre 0.24999 m above the floor. T09, seed 42, position RMSE: UWB 0.039 m, IMU 0.038 m, fused 0.014 m. T15 (anchor moved physically only): fused error up to 0.64 m. T16 (gyro bias after calibration): fused heading MAE 10.9 degrees, not detected.
  - **Existing suites:** raptor/IMU 388 OK (4 skipped), raptor/UWB 124 OK (6 skipped), fusion 219 of 220. RecordedSessionTest fails on the oldest local recording (11 dropped samples, 0 expected); fusion/ was not changed.
  - **Unverified imported claims:** Mass, friction, IMU position and BMI270 values are assumptions or data-sheet values.
- **Problems / open questions:** Linux not tested. UWB noise has no multipath and the IMU no vibration, so results are optimistic. S4/S5 work only as IMU-only; fusion then uses S3 NHC. No estimator uses the encoders.
- **Next steps:** Survey the anchors, measure mass and IMU position, calibrate the camera, compare a recorded hardware run with the simulation.

### 2026-12-26 - CDR: repeated content cut from the main part
- **Record ID:** maa-20261226-cdr-repetition-cuts
- **Source:** Claude, owner request, 2026-12-26. Team web LaTeX editor, project ConceptualDesignReport. Follows maa-20261226-cdr-repetition-review.
- **Requirements:** FR2.3, FR2.5 (justification wording only; no target changed).
- **What I did:** Removed or shortened repeated text, mostly by referring to the section that already explains it: current status, mechanical and power descriptions, link-loss behaviour, Plan B steps, concept trade-off and alternative-concept risks, detection evaluation, tracking and control decisions, and standards. Edited main.tex, gunes/requirements.tex, gunes/power.tex, kerem/system_concept.tex and kerem/risk_detection.tex. The Conclusion was not edited, at the owner's request.
- **Decisions:**
  - **Decision:** Keep one full explanation of each topic and refer to it elsewhere. **Alternatives considered:** Also move the remaining-tasks table to an appendix. **Reason:** Moving that table removes no repeated text.
- **Results / measurements:**
  - **Observed:** The report builds, still 62 pages. The changed places were checked in the built PDF.
  - **Simulation:** None.
  - **Theoretical expectations:** The earlier estimate of a 2 to 3 page saving was not reached.
  - **Unverified imported claims:** None.
- **Problems / open questions:** The cuts did not change the page count. Teammates should be told that sentences in their sections were shortened.
- **Next steps:** For a lower page count, shorten long subsections or move large tables to appendices.

### 2026-12-26 - CDR: review of repeated content in the main part
- **Record ID:** maa-20261226-cdr-repetition-review
- **Source:** Claude, owner request, 2026-12-26. Built PDF of the team's ConceptualDesignReport. Follows maa-20261226-cdr-gui-shortening-layout.
- **Requirements:** None (report wording review only).
- **What I did:** Read printed pages 4-39 and listed repeated content: link-loss behaviour, module test results, robot and power descriptions, detector settings, standards and planning tables. No report text was changed.
- **Decisions:**
  - **Decision:** List the cuts before editing. **Alternatives considered:** Delete the repeats directly. **Reason:** Several repeats are in teammates' sections of a shared document.
- **Results / measurements:**
  - **Observed:** Link-loss timing (0.5 s, 5 s, 10 s) is explained in several places. The mechanical and power descriptions are each given twice.
  - **Simulation:** None.
  - **Theoretical expectations:** A saving of about 2 to 3 pages; a rough estimate, not tested.
  - **Unverified imported claims:** None.
- **Problems / open questions:** The owner has not yet chosen which cuts to apply.
- **Next steps:** Apply the chosen cuts, build and check the page count.

### 2026-12-26 - CDR: shorter GUI section and tighter page layout
- **Record ID:** maa-20261226-cdr-gui-shortening-layout
- **Source:** Claude, owner request, 2026-12-26. Team web LaTeX editor, project ConceptualDesignReport, main.tex. Follows maa-20261226-cdr-consistency-appendix-cover.
- **Requirements:** FR5.1, FR5.2 (report wording and layout only; no threshold changed).
- **What I did:** Shortened the GUI subsection to about 0.7 page: short introduction, one compact requirement table and the screenshot beside short text. Moved the operating steps, fault example, program type choice and next steps to the user-scenario appendix (G). Reduced paragraph, float, heading and equation spacing. Let the appendices follow each other without forced page breaks. Fixed one Conclusion line that fell onto an empty page.
- **Decisions:**
  - **Decision:** Save space by reducing vertical spacing and appendix page breaks only. **Alternatives considered:** Smaller body font or margins. **Reason:** Keeps the 11 pt text and 1 in margins readable.
- **Results / measurements:**
  - **Observed:** The report builds, 62 pages (69 before). The GUI section and selected main and appendix pages were checked visually, not every page.
  - **Simulation:** None.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Some pages still have blank space around large tables and figures. Publication, start and end dates are still placeholders, and teammate notes remain. The complete GUI is not tested. A teammate was editing other files at the same time.
- **Next steps:** Shorten other long subsections of the main part, fill the dates and resolve teammate notes.

### 2026-12-26 - CDR: IMU wording, consistency fixes, sequential appendices and cover
- **Record ID:** maa-20261226-cdr-consistency-appendix-cover
- **Source:** Claude, owner request, 2026-12-26. Team web LaTeX editor, project ConceptualDesignReport. Cover information from FORGE Weekly Progress Report 12 supplied by the owner.
- **Requirements:** FR1.1, FR2.3, FR2.5 (report wording only; no threshold changed).
- **What I did:** Stated that the module tests used an MPU6500 and the final robot will use a BMI270, with calibration, heading and drift tests to be repeated. Changed the Table 6 battery voltage to 10.8 V nominal. Marked VM-R1 as partly met and limited VM-R4 to the tested speed without the Pi. Made Plan B, Figure 2 and Table 4 agree: the Pi detector takes over at 0.5 s without laptop results, the robot slows down after 5 s and returns after 10 s. Fixed the broken table reference in Table 4. Renamed the system concepts from C1-C3 to SC1-SC3 to avoid the clash with constraint IDs. Removed the empty "Test-1" appendix, relabelled the appendices A to K with their cross-references and added A-numbering for Appendix A tables. Filled team name, project title and member names on the cover.
- **Decisions:**
  - **Decision:** Slow-down time of 5 s without laptop results. **Alternatives considered:** Keep the older 0.5 s wording. **Reason:** The owner set 5 s slow-down and 10 s return earlier on 2026-12-26.
- **Results / measurements:**
  - **Observed:** The report builds, 69 pages (70 before). The table of contents lists Appendices A to K. The build log shows only "already defined" warnings, which were present before. Selected pages were checked visually, not the whole document.
  - **Simulation:** None.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** BMI270 is the owner's stated choice; no BMI270 test has been run.
- **Problems / open questions:** The logo file must be uploaded to the editor as logo.png. Publication date, version and project start and end dates are still placeholders. Teammate notes marked for confirmation remain in the report. Normal speed up to 5 s without laptop results needs a system test.
- **Next steps:** Upload logo.png, fill the dates, and shorten the main part.

### 2026-12-26 - Import earlier RAPTOR Webots baseline into Simulation/
- **Record ID:** maa-20261226-webots-baseline-import
- **Source:** Claude Code, owner request, 2026-12-26. Source project `~/RAPTOR` (local git commit e3b3c16 plus working tree) on the owner's Ubuntu PC.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Located the earlier world named in maa-20261226-webots-brief. Copied the baseline into `Simulation/`: world, RaptorRobot PROTO, raptor_controller and evaluator controllers, `uwb.py`, `configs/simulation.json`, the optional ROS bridge, validation, monitor and generator scripts, the UWB unit tests and the original validation result. Replaced `run_sim.sh` and `test_all.sh` with cross-platform Python ports. Added `.gitignore` and `.gitattributes` and wrote `Simulation/README.md`. The source project was not modified.
- **Decisions:**
  - **Decision:** Import only the baseline `raptor_arena` world. **Alternatives considered:** Also import the later modular platform (skid, Ackermann and differential worlds, platform supervisor, ROS 2 workspace, GUI). **Reason:** The owner chose the baseline. It contains the four anchors and the moving target and runs on its own.
  - **Decision:** Make `Simulation/` the Webots project root and change only the controllers' root lookup (`parents[3]` to `parents[2]`) and import paths. **Alternatives considered:** Mirror the source nesting (`simulation/` plus `configs/`) with no code edits. **Reason:** Gives the standard Webots layout. Telemetry stayed byte-identical.
  - **Decision:** Replace the shell launchers with Python scripts and drop the controller symlinks. **Alternatives considered:** Keep the `.sh` files and add `.ps1` copies. **Reason:** One implementation works on Windows and Linux. Symlinks are unreliable on Windows.
- **Results / measurements:**
  - **Observed:** Ubuntu 24.04, Webots R2025a, Python 3.12.3, Xvfb, `--no-rendering`. In a scratch copy, the source baseline validated PASS and matched its stored validation.json exactly. In the imported copy, `python3 scripts/test_all.py --no-rendering` gave PASS: 10/10 unit tests, 5/5 waypoints, arrival errors 0.118-0.121 m, UWB RMSE 0.01975 m over 3600 ranges, repeat delta 0.0 m, obstacle and wall collisions detected. The nominal and repeat raptor.jsonl, evaluation.jsonl and collision summaries are byte-identical to the source run. The generator reproduces the committed world and PROTO byte-for-byte. A rendered 5 s run exported arena.jpg with no controller errors.
  - **Simulation:** As above. This is the baseline odometry controller. UWB ranges are logged but not fused, so no localization accuracy is claimed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Not run on Windows. The ROS 2 bridge was not run. The baseline anchor layout (9.4 x 9.4 m) differs from the surveyed room geometry.
- **Next steps:** Run `python scripts\test_all.py` on the Windows PC. Then continue with WEBOTS_TASK.md: CAD vehicle, surveyed anchors and the fusion simulation adapter.

### 2026-12-26 - Repository update: source, results and ignore rules
- **Record ID:** maa-20261226-repo-update
- **Source:** Claude Code, owner request, 2026-12-26.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Reclassified all staged, modified and untracked files. Committed the fusion, raptor/IMU, imu_odometry and Imu_locations source and tests, the IMU research results, the T2-A1 range figures and the documentation. Extended `.gitignore`. Corrected the outdated "Not committed" note in README.
- **Decisions:**
  - **Decision:** Publish the T2-A1 figures and summary tables, not the raw captures. **Alternatives considered:** Commit the staged JSON and serial logs. **Reason:** Raw recordings belong on the team Drive.
  - **Decision:** Keep the course DWM3001CDK kit, device access guide and Word report drafts local. **Alternatives considered:** Publish them. **Reason:** The repository is public. The kit holds vendor firmware and flash backups, the guide holds network details, and the drafts exist in several versions.
  - **Decision:** Include Imu_locations. **Alternatives considered:** Keep it isolated until hardware tests, as decided on 2026-12-14. **Reason:** The owner asked for it explicitly. Module details stay in `Imu_locations/LOG.md`.
- **Results / measurements:**
  - **Observed:** Unit tests in a clean clone on Windows, Python 3.11.4: imu_odometry 122 passed, Imu_locations 50 passed, raptor/UWB 124 run with 10 skipped, raptor/IMU 388 run with 38 skipped, tools 7 passed. fusion 220 run with 8 errors and 1 skipped. All 8 errors are in `fusion/tests/test_imu_research.py`. The 13 tests of that module pass in the working folder that has the recordings. No hardware test.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** `arena_path()` in `fusion/imu_research/synthetic.py` falls back to an arena file without `coordinate_system.units` when the local session is missing (7 errors). One test reads that session directly (1 error). The status table in `Imu_locations/README.md` predates the heading code.
- **Next steps:** Fix the fallback arena, skip the session test when recordings are absent, update the Imu_locations status, and upload raw data to the team Drive.

### 2026-12-26 - Clarify localization evidence and T13 in LTX
- **Record ID:** maa-20261226-ltx-test2-t13
- **Source:** Codex, user confirmation and live LTX report, 2026-12-26.
- **Requirements:** FR1.1, FR1.2 and T13.
- **What I did:** Replaced two pending notes and linked the test plan to the eight integration stages.
- **Decisions:** **Decision:** Cite Test Sheet 2 as experimental per user confirmation and keep statistics specific to T2-A1. **Alternatives considered:** Repeat the integration plan. **Reason:** Maintain one set of acceptance criteria.
- **Results / measurements:**
  - **Observed:** Verified printed pages 7, 34 and 43, reference [14] and Table 24 in the compiled PDF.
- **Problems / open questions:** A2-A4 calibration reported by user, not independently verified. Original sheet and raw recordings unchanged. Git pull denied, unrelated changes staged.
- **Next steps:** Reconcile the source sheet wording and archive supporting logs.

### 2026-12-26 - Webots vehicle and sensor integration brief
- **Record ID:** maa-20261226-webots-brief
- **Source:** Codex, user request, 2026-12-26.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Prepared Simulation/WEBOTS_TASK.md and an assets/raptor input directory for the upcoming CAD import.
- **Decisions:** **Decision:** Reuse live estimator code through a simulation adapter. **Alternatives considered:** Separate simulation filters. **Reason:** Compare correction settings on identical streams without introducing a second implementation.
- **Results / measurements:**
  - **Observed:** No .wbt found in the current checkout. Inspected fusion module names.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** Prior world location and final sensor mounts remain unknown.
- **Problems / open questions:** Git pull denied on FETCH_HEAD. Unrelated changes already staged. CAD pending.
- **Next steps:** Locate the earlier world, inspect CAD and verify sensor placement before final captures.

### 2026-12-26 - Compact conceptual design report sections
- **Record ID:** maa-20261226-ltx-compact
- **Source:** Codex, shared LTX project and conceptual design rubric, 2026-12-26.
- **Requirements:** FR1.1, FR1.2, FR2.1, FR2.2 and FR2.5 as mapped in the report.
- **What I did:** Consolidated repeated localization evidence, shortened feature and test descriptions, moved the current estimator diagram and recovery table to L.2 and L.3, and split the risk table with repeated headers.
- **Decisions:** **Decision:** Retain requirements, design comparisons, results and risks in the body. **Alternatives considered:** Move whole sections. **Reason:** Preserve rubric evidence and readability.
- **Results / measurements:**
  - **Observed:** Live PDF went from 71 to 70 pages. References moved from PDF page 49 to 46 and appendices from 51 to 48 during concurrent edits. Verified the build and section boundaries.
- **Problems / open questions:** Existing duplicate PDF destinations remain. Git pull denied and unrelated changes staged.
- **Next steps:** Coordinate further reductions across the team to meet the page budget.

### 2026-12-26 - Compare UWB linear initialization and Newton refinement
- **Record ID:** maa-20261226-uwb-lls
- **Source:** Codex, 2026-12-26, UWB lesson continuation.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Ran linear_least_squares.solve and nonlinear_least_squares.solve with iteration limits 1 to 3 on Demo1 001718 packet 1826 and the recorded geometry.
- **Decisions:** **Decision:** Compare residuals on the same packet. **Alternatives considered:** Synthetic inputs. **Reason:** Isolate the solver step.
- **Results / measurements:**
  - **Observed:** Offline LLS (-5.8395, -3.9920) cm to NLS (-5.8329, -4.2227) cm. Range residual RMS fell from 0.70969 to 0.70444 cm.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Aggregate fit can improve while individual residuals grow.
  - **Unverified imported claims:** None.
- **Problems / open questions:** No position truth inferred. Pull denied at FETCH_HEAD.
- **Next steps:** Practice predicting the effect of a small coordinate change.

### 2026-12-26 - Trace a UWB serial packet through standalone localization
- **Record ID:** maa-20261226-uwb-lesson
- **Source:** Codex, 2026-12-26, UWB-only lesson request.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Reviewed the serial reader, JSON parser and NLS solver. Replayed Demo1_r1_20261215_001718 packet 1826 with Python using communication.protocol.parse and LocalizationEngine.process_packet.
- **Decisions:** **Decision:** Use the recorded arena. **Alternatives considered:** Current live settings. **Reason:** The stored tag height is 0 cm versus 12 cm now.
- **Results / measurements:**
  - **Observed:** Recorded inputs 4607, 4765, 4972, 4819 mm yielded FIX at (-5.8329, -4.2227) cm in three iterations with 0.7044 cm range residual RMS. No new hardware test.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Known heights leave two unknown horizontal coordinates.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Residual RMS does not establish position accuracy. Firmware timing protocol unconfirmed. Git pull denied access to FETCH_HEAD.
- **Next steps:** Practice predicting a range from candidate coordinates.

### 2026-12-26 - Test dates and link-loss wording in the shared CDR
- **Record ID:** maa-2026-12-26-cdr-t8-dates-link-loss-edits
- **Source:** Claude; work date 2026-12-26; owner request in chat. Shared LaTeX project ConceptualDesignReport, main.tex.
- **Requirements:** FR2.3, FR2.5.
- **What I did:** Edited the shared report in the web editor. Moved the T8 test dates from 15-26 March and 5-16 April to 15-21 and 22-28 March. Added the 5 s slowdown to the link-loss risk row, the autonomous return paragraph and Table N1. Changed the manual stop criterion in Table N1 from 0.5 s to 1.0 s.
- **Decisions:** Owner: the dates were estimates and may follow the common plan; autonomous link loss slows at 5 s and returns at 10 s. Manual driving keeps the existing stop behaviour; the 5 s and 10 s values were not applied to it (reviewer choice, awaiting owner confirmation).
- **Results / measurements:**
  - **Observed:** The 10 s limit was already present in the report before these edits. The built PDF opens with 71 pages.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** None.
  - **Unverified imported claims:** None.
- **Problems / open questions:** The 5 s slowdown is not implemented or tested. The requirements table was not given the 5 s step.
- **Next steps:** Owner to confirm the manual driving behaviour and inform the team.

### 2026-12-25 - Lesson 1 on IMU and UWB measurements
- **Record ID:** maa-20261225-lesson1
- **Source:** Codex, user scope clarification, 2026-12-25.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Reviewed the T2-A1 raw range summary and fusion/uwb_ins/filter.py for a lesson on measurements, pose and tag offset.
- **Decisions:** **Decision:** Restrict the course to existing personal IMU and UWB work. **Alternatives considered:** Broader course. **Reason:** User scope.
- **Results / measurements:**
  - **Observed:** A/raw/200 cm lists 1798 valid readings and -123.9 mm bias. No new hardware test.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** One ideal horizontal range generally constrains a circle.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Git metadata is read-only. Pull failed at FETCH_HEAD.
- **Next steps:** Check understanding of range, position and heading before IMU propagation.

### 2026-12-25 - Prepare an IMU and UWB oral presentation course
- **Record ID:** maa-20261225-study
- **Source:** Codex, 2026-12-25, user request for presentation preparation.
- **Requirements:** Unverified - Proposal Report mapping pending for independent review. Existing project notes associate localization with FR1.1 and FR1.2.
- **What I did:** Added a private ten-lesson study guide with worked examples, code references and oral rehearsal.
- **Decisions:** **Decision:** Supplement the existing long curriculum locally. **Alternatives considered:** Replace the general course. **Reason:** Preserve the long-term plan and separate configured defaults from proposed extensions.
- **Results / measurements:**
  - **Observed:** Reviewed local fusion settings and the existing T2-A1 stage A raw 2 m row (124.8 mm range RMSE). No new hardware measurements.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** An uncorrected constant acceleration error of 0.02 m/s² produces 1 m position error in 10 s from zero initial error.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Git pull denied write access to FETCH_HEAD. Existing unrelated changes include staged data and work log edits.
- **Next steps:** Rehearse the three estimator paths and distinguish ranging evidence from trajectory validation.

### 2026-12-25 - Specify autonomous return after communication loss
- **Record ID:** maa-20261225-return-wifi
- **Source:** User decision, T08 Table 2 and joint LTX main.tex.
- **Requirements:** FR2.3 through FR2.5, VM-R4 and VM-R10.
- **What I did:** Updated localization, risk analysis, integration and Appendix N.
- **Decisions:** **Decision:** Return after more than 2 s without valid laptop packets when pose, perception and route permit. **Alternatives considered:** Always stop. **Reason:** Preserve autonomous recovery while retaining stop on unsafe conditions.
- **Results / measurements:** Verified four source edits and 65-page build, checked PDF pages 42, 43 and 65. No robot tests.
- **Problems / open questions:** Existing warnings, pull denied and unrelated staged changes.
- **Next steps:** Verify the independent link timer and both recovery paths on hardware.

### 2026-12-25 - Confirm final BMI270 and review Wi-Fi fallback
- **Record ID:** maa-20261225-bmi-final
- **Source:** User clarification and shared LTX report, 2026-12-25.
- **Requirements:** FR1.1, FR2.3 to FR2.5.
- **What I did:** Updated the prototype description and hybrid diagram. Reviewed link-loss timing.
- **Decisions:** **Decision:** Use BMI270 on the final robot. **Alternatives considered:** Keep prototype MPU6500. **Reason:** User confirmed final selection and reported high prototype gyro bias.
- **Results / measurements:** Verified two edits and rebuilt the 65-page PDF. No hardware validation performed.
- **Problems / open questions:** Distinguish total link loss from absent detector output. Pull denied and unrelated changes staged.
- **Next steps:** Calibrate BMI270, repeat heading trials and verify autonomous timeout.

### 2026-12-25 - Reconcile CDR localization evidence, risks and verification
- **Record ID:** maa-20261225-ltx-evidence-review
- **Source:** ChatGPT, shared LTX main.tex, Proposal T08, final test sheets, rubric, Git 705669b6.
- **Requirements:** FR1.1-1.2, FR2.1-2.5, C1, C6.
- **What I did:** Added source links, route, heading and return data, estimator rationale, remaining test dates, risks, L.4 configuration, M thresholds and N test methods. Kept concurrent team cost and ethics files.
- **Decisions:** **Decision:** Separate proposed thresholds and simulation evidence from validation. **Alternatives considered:** Treat median peaks as compliance. **Reason:** No detection delay proof. Hardware substitution rationale is a practical inference.
- **Results / measurements:** Median window maxima from 12 fused_range trajectories per scenario were 0.07995 m for anchor_relocation and 0.0846 m for nlos. Verified 5/10 configuration and held-out bias. Compiled 65 pages, checked results, risks and appendices. No new physical tests.
- **Problems / open questions:** Confirm IMU choice, reference precision, dates, budget and test-sheet status. Existing warnings persist. Pull denied, unrelated staged changes.
- **Next steps:** Run matched camera trials and measure time to alarm with real links.

### 2026-12-25 - Align optional extensions with the proposal
- **Record ID:** maa-20261225-extra-proposal-scope
- **Source:** ChatGPT, shared main.tex and Proposal T08 PDF page 7, 2026-12-25.
- **Requirements:** Proposal scope, related to FR4.3 and FR4.4.
- **What I did:** Restored target re-identification and predictive trajectory estimation in Extra Features and Appendix M.
- **Decisions:** **Decision:** Retain four later ideas as optional candidates. **Alternatives considered:** Remove them. **Reason:** Preserve the original scope and explain subsequent design work.
- **Results / measurements:** Verified two source edits saved. No experiments.
- **Problems / open questions:** Pre-existing missing gunes_ayar.tex at line 73 prevented PDF verification. Pull denied and unrelated changes staged.
- **Next steps:** Rebuild once the missing team input is restored.

### 2026-12-25 - Link system verification to risks and proposal requirements
- **Record ID:** maa-20261225-ltx-system-test-plan
- **Source:** ChatGPT, 2026-12-25, LTX main.tex and T08 Proposal Tables 2-3 pp. 6-7.
- **Requirements:** FR1.1-1.2, FR2.1-2.5, FR3.1-3.3, FR4.1-4.4, FR5.1-5.2 and C10.
- **What I did:** Added T13/T14 Test Plans and Appendix N with eleven procedures and acceptance criteria.
- **Decisions:** **Decision:** Link risk responses to controlled trials. **Alternatives considered:** One mission demonstration. **Reason:** Isolate faults and preserve comparable event timing.
- **Results / measurements:** Verified two insertions, compiled 52 pages and checked PDF pages 34 and 52. No trials performed.
- **Problems / open questions:** Prior build warnings remain. Pull denied and unrelated changes staged.
- **Next steps:** Capture synchronized logs and score each requirement during T14.

### 2026-12-25 - Add system risk analysis to shared report
- **Record ID:** maa-20261225-ltx-risk-analysis
- **Source:** ChatGPT, LTX main.tex, 2026-12-25.
- **Requirements:** FR2.1, FR2.2, FR2.4, FR2.5, FR5.2 and T13/T14.
- **What I did:** Added nine risks with preliminary probability, impact, mitigation and fallback actions.
- **Decisions:** **Decision:** Use qualitative ratings and distinguish manual and autonomous link loss. **Alternatives considered:** Numeric estimates. **Reason:** Failure frequencies are not established.
- **Results / measurements:** Verified only Risk Analysis changed. Built 51 pages and checked Table 22 on PDF page 34. No experiments performed.
- **Problems / open questions:** Existing build warnings remain. Pull denied and unrelated changes staged.
- **Next steps:** Link system test cases to the contingency actions.

### 2026-12-25 - Add localization test results in LTX
- **Record ID:** maa-20261225-ltx-loc-results
- **Source:** ChatGPT, shared main.tex, team clarification and final test sheets pp. 14-17.
- **Requirements:** FR1.1 and FR1.2.
- **What I did:** Added localization results before vehicle motion tests, including error comparisons and a rate chart.
- **Decisions:** **Decision:** Use team-confirmed results and distinguish simulations. **Alternatives considered:** Report prior observations only. **Reason:** User clarified the planning designation. The submitted PDF still differs.
- **Results / measurements:** Verified scoped insertion, 50-page build and PDF pages 27-28. No new experiments.
- **Problems / open questions:** Heading exceeds target. Git pull denied and unrelated changes staged.
- **Next steps:** Reconcile test sheet wording and verify latency and heading with all sensors.

### 2026-12-25 - Document four optional extensions in LTX
- **Record ID:** maa-20261225-ltx-extra-m
- **Source:** ChatGPT, shared ConceptualDesignReport main.tex, 2026-12-25.
- **Requirements:** Optional extensions beyond baseline navigation and FR2.1/FR2.2.
- **What I did:** Added four short feature descriptions and Appendix M with two diagrams and one evaluation table.
- **Decisions:** **Decision:** Keep operator approval for fitted anchor positions and a deterministic fault monitor. **Alternatives considered:** Direct updates. **Reason:** Bias can resemble displacement.
- **Results / measurements:** Checked two scoped insertions and compiled PDF pages 27 and 49. No features implemented or hardware tests run.
- **Problems / open questions:** Existing warnings remain. Git pull denied and unrelated changes staged.
- **Next steps:** Evaluate optional methods against baseline logs and matched routes.

### 2026-12-25 - Standardize localization diagrams in monochrome
- **Record ID:** maa-20261225-ltx-mono
- **Source:** ChatGPT, shared LTX main.tex, 2026-12-25.
- **Requirements:** FR1.1, FR1.2, FR2.1 and FR2.2 documentation.
- **What I did:** Applied solid black strokes and white fills to five figures, shortened captions, tightened spacing and kept L.2 with its table.
- **Decisions:** **Decision:** Use one style. **Alternatives considered:** Colour by status. **Reason:** The text explains design maturity.
- **Results / measurements:** Confirmed scoped source diff and 48-page PDF. No test values changed or new tests performed.
- **Problems / open questions:** Existing warnings, Git pull denied and unrelated staged changes.
- **Next steps:** Recheck pagination after team edits.

### 2026-12-25 - Redraw localization diagrams and add ambiguous fault fallback
- **Record ID:** maa-20261225-ltx-loc-five-diagrams
- **Source:** ChatGPT, 2026-12-25, shared LTX ConceptualDesignReport main.tex.
- **Requirements:** FR2.1 and FR2.2.
- **What I did:** Redrew four TikZ figures and added Figure 5 for per-link decisions. Kept L.3 together.
- **Decisions:** **Decision:** Compare four leave-one-out solutions with short-term odometry. **Alternatives considered:** Exclude the largest residual. **Reason:** Multiple conflicting links may not identify a unique fault.
- **Results / measurements:** Verified scoped edits, compiled 48 pages, inspected five figures and rechecked L.3 and Figure 5 after layout edits. Prior warnings remain. No hardware or simulation tests.
- **Problems / open questions:** Git pull denied and unrelated staged files present. Ambiguity thresholds remain unvalidated.
- **Next steps:** Evaluate subset ambiguity on held-out logs with poor geometry and wheel slip.

### 2026-12-25 - Integrate anchor fault design into shared LTX report
- **Record ID:** maa-20261225-ltx-anchor-integration
- **Source:** ChatGPT, 2026-12-25, joint ConceptualDesignReport main.tex and rendered PDF.
- **Requirements:** FR2.1, FR2.2.
- **What I did:** Added LOC-6/7, common fault management and Appendix L.4 with a diagram and verification protocol.
- **Decisions:** **Decision:** Evaluate three rejections in four readings, an age timeout and gradual recovery. **Alternatives considered:** Immediate exclusion. **Reason:** Separate isolated outliers from persistent faults and missing packets.
- **Results / measurements:** Saved in LTX. Source comparison confirmed only three insertions. Compiled 48 PDF pages and checked pages 13 and 48. No hardware tests.
- **Problems / open questions:** Existing build warnings remain. Git pull denied and unrelated changes staged.
- **Next steps:** Validate per-link timing, false alarms and degraded position error on held-out routes.

### 2026-12-25 - Draft single-anchor fault handling for the conceptual design
- **Record ID:** maa-20261225-cdr-anchor-fault
- **Source:** ChatGPT, 2026-12-25, document.pdf printed pp. 9-12 and T08 Proposal Table 2.
- **Requirements:** FR2.1, FR2.2.
- **What I did:** Drafted inline LaTeX for shared anchor monitoring, recovery, and proposed verification.
- **Decisions:** **Decision:** Isolate a persistently inconsistent range when the other links agree. **Alternatives considered:** Suspend all UWB corrections. **Reason:** Three well-placed anchors can still constrain planar position.
- **Results / measurements:** Verified requirement targets against the proposal. No hardware tests, simulation or compilation performed.
- **Problems / open questions:** Thresholds require calibration. Git pull denied, unrelated staged changes present.
- **Next steps:** Compare injected range offsets and unsynchronized anchor moves against fault-free trials.

### 2026-12-25 - Correction to the revised CDR review entry
- **Record ID:** maa-2026-12-25-cdr-second-draft-review-correction
- **Source:** Claude; work date 2026-12-25; corrects maa-2026-12-25-cdr-second-draft-review.
- **Requirements:** FR2.5.
- **What I did:** Corrected the record of one edit. Commit 0f8d6f5 changed the earlier entry in place and was pushed although the worklog guard reported the change.
- **Decisions:** Keep the history as pushed and record the edit here; no force push.
- **Results / measurements:**
  - **Observed:** Original wording: "the target tracking fallback stops the robot after 2 s while the new autonomous return rule returns it to the safe zone". Current wording: "the target tracking Plan B keeps driving with the Pi detector after laptop loss while the new autonomous return rule suspends the mission after 2 s". The current wording describes the report more accurately.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** None.
  - **Unverified imported claims:** None.
- **Problems / open questions:** The guard failed on the run before commit 0f8d6f5.
- **Next steps:** Add corrections as new entries only.

### 2026-12-25 - Rubric re-review of the revised CDR draft
- **Record ID:** maa-2026-12-25-cdr-second-draft-review
- **Source:** Claude; work date 2026-12-25; owner-attached revised report draft (65 PDF pages). Follows maa-2026-12-25-cdr-full-draft-review.
- **Requirements:** FR1.1, FR1.2, FR2.1, FR2.2, FR2.5.
- **What I did:** Re-checked the localization, extra features, test results, risk, test plan and Appendix L-N parts. The report was not edited.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** Most earlier review points are addressed. Still open: notes addressed to the owner on PDF pages 6, 10, 35 and 59; the target tracking Plan B keeps driving with the Pi detector after laptop loss while the new autonomous return rule suspends the mission after 2 s; the Table M1 caption can read as if the proposal set the thresholds.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Reviewer estimates out of 10, not an official grade: subsystem 9, extra features 8, test results 8, risk 9, test plans 8, Appendix L 9, M 8, N 9.
  - **Unverified imported claims:** None.
- **Problems / open questions:** See observed.
- **Next steps:** Owner to close the remaining points.

### 2026-12-25 - Close the test sheet wording item
- **Record ID:** maa-2026-12-25-testsheet-wording-closed
- **Source:** Claude; work date 2026-12-25; owner statement. Follows maa-2026-12-25-cdr-full-draft-review.
- **Requirements:** FR1.1, FR1.2.
- **What I did:** Recorded the owner's statement on the "planned values" wording in the 2D localization test sheet.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** Not performed.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** Owner states the values are measured, not planned, and that the instructor has been told.
- **Problems / open questions:** None for this item; closed by the owner.
- **Next steps:** Do not raise this item again.

### 2026-12-25 - Rubric review of localization, extra features, risk and test plan parts of the full CDR draft
- **Record ID:** maa-2026-12-25-cdr-full-draft-review
- **Source:** Claude; work date 2026-12-25; owner-attached full report draft (52 PDF pages), rubric (2023 v1), proposal report v1.1 and final test sheets. Follows maa-2026-12-24-cdr-localization-review.
- **Requirements:** FR1.1, FR1.2, FR2.1, FR2.2 (proposal of 30 October 2026).
- **What I did:** Reviewed PDF pages 10-14, 27-28, 34 and 47-52 against the rubric, the proposal, the test sheets and fusion/uwb_ins. The report and test sheets were not edited.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** Report Table 5 values match fusion/uwb_ins/results/table.md. The same table holds simulated anchor-relocation and NLOS fault-window results that the report does not use. Code excludes an anchor after 5 consecutive rejections (fusion/uwb_ins/config.py); report L.4 proposes 3 of 4. Proposal names re-identification and trajectory prediction as the planned extras; the report lists four other extras.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Reviewer estimates out of 10, not an official grade: subsystem 8, extra features 5, test results 7, risk 7, test plans 7, Appendix L 8, M 6, N 8.
  - **Unverified imported claims:** Owner states the 2D localization tests were performed and that the "planned values" wording in the test sheet is wrong. No raw logs for these runs were checked.
- **Problems / open questions:** Test sheet still calls the values planning values and has no localization test date. Report page 4 still holds the note asking for the state of the real tests.
- **Next steps:** Owner to apply the review points and correct the test sheet.

### 2026-12-25 - Insert the localization section into the team Overleaf report
- **Record ID:** maa-2026-12-25-cdr-localization-overleaf
- **Source:** Claude; work dates 2026-12-24 to 2026-12-25; owner request with the team Overleaf project link. Follows maa-2026-12-24-cdr-localization-v3.
- **Requirements:** FR1.1, FR1.2; anchor-fault text (FR2.2) left to the owner.
- **What I did:** Added the v3 localization text to the report's main.tex as Sub-system-1, with its tables, TikZ redraws of the three figures, Appendix L and five new references at the end of the list. Teammates' text and notes were not edited.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** Overleaf compile reported 0 errors and 0 warnings after the insertion; 26 pages. Inserted pages were checked visually; one overlapping label in the Appendix L figure was shortened and the report recompiled.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** Measured status of the 2D localization values, as recorded in maa-2026-12-24-cdr-localization-v3.
- **Problems / open questions:** Teammate notes addressed to the owner (state of real tests; angle sign convention) are still unanswered in the report.
- **Next steps:** Owner to review the section, answer the two notes and add the anchor-fault text.

### 2026-12-24 - Align localization citations with submitted reports
- **Record ID:** maa-20261224-loc-ref-official
- **Source:** ChatGPT, 2026-12-24, FORGE Proposal Report T08 v1.1 and FORGE_RAPTOR_Test_Sheets_final.pdf pp. 10-18.
- **Requirements:** FR1.1 and FR1.2 per T08 Table 2.
- **What I did:** Revised project citations in RAPTOR_Localization_v2.docx and aligned L4 with the prior observations in the official test sheet.
- **Decisions:** **Decision:** Keep IMU trials and simulation results explicitly internal. **Alternatives considered:** Cite repository files. **Reason:** These trials were not submitted.
- **Results / measurements:** Checked six rendered pages, references and four reported values. No new tests or simulations.
- **Problems / open questions:** Pull denied and unrelated changes staged. Camera and latency validation pending.
- **Next steps:** Keep internal benchmarks separate when integrating sections.

### 2026-12-24 - Refine localization Plan B
- **Record ID:** maa-20261224-planb-flow
- **Source:** ChatGPT, 2026-12-24, RAPTOR_Localization_v2.docx and Lucas and Kanade (IJCAI 1981).
- **Requirements:** FR1.1 and FR1.2 per Proposal Report Table 2.
- **What I did:** Wrote a two-frame floor-based optical flow alternative, its rejection conditions and selection test.
- **Decisions:** **Decision:** Retain camera input. **Alternatives considered:** Camera-free fallback. **Reason:** FR1.1 requires camera input. Camera loss remains a degraded mode.
- **Results / measurements:** Reviewed six rendered pages and checked all four tables and three figures. No hardware tests or simulations.
- **Problems / open questions:** Floor visibility, calibration and timing unverified. Pull denied and unrelated changes staged.
- **Next steps:** Validate both options on identical routes with target tracking active.

### 2026-12-24 - Document S6 hybrid IMU constraint logic
- **Record ID:** maa-20261224-hybrid-appendix
- **Source:** ChatGPT, 2026-12-24, RINS-W, AI-IMU Dead-Reckoning, hybrid_ins.yaml, learned.py and S6 report.
- **Requirements:** FR1.1 and FR1.2 per T08 Table 2.
- **What I did:** Added the hybrid overview and Figure L3 to RAPTOR_Localization_v2.docx and corrected bias order in L1.
- **Decisions:** **Decision:** Distinguish deterministic gates from optional learned advice. **Alternatives considered:** Combined performance claim. **Reason:** Learned aids were disabled for the S6 validation.
- **Results / measurements:** Checked six pages and retained Table L2 units. Existing synthetic results: false ZUPTs 1274 to 277, five consistency violations. No new trials.
- **Problems / open questions:** Git pull denied and unrelated changes staged. Learned gains unverified.
- **Next steps:** Compare four model combinations against independent motion truth.

### 2026-12-24 - Clarify localization table units
- **Record ID:** maa-20261224-l2-units
- **Source:** ChatGPT, 2026-12-24, RAPTOR_Localization_v2.docx Table L2.
- **Requirements:** FR1.1 and FR1.2 per proposal Table 2.
- **What I did:** Added RMSE (cm) to all three method headers and explained the camera-free fallback in chat.
- **Decisions:** No engineering decision made.
- **Results / measurements:** Verified unchanged numeric data and inspected five pages. No new tests or simulations.
- **Problems / open questions:** Camera-free fallback cannot fully satisfy FR1.1. Pull denied and unrelated changes staged.
- **Next steps:** Validate onboard performance and camera integration.

### 2026-12-24 - Write complete localization example and technical appendices
- **Record ID:** maa-20261224-localization-doc-v2
- **Source:** ChatGPT, 2026-12-24, localization v1, fusion/uwb_ins/results/runs.csv, range_error_table.csv and static characterization records.
- **Requirements:** FR1.1 and FR1.2 from T08 Table 2 as documented in v1.
- **What I did:** Prepared CDR24/RAPTOR_Localization_v2.docx with two data-flow diagrams, four tables and two technical appendices.
- **Decisions:** **Decision:** Show direct range updates and NLS separately. **Alternatives considered:** Fuse the NLS fix. **Reason:** Existing benchmark supports range updates under NLOS despite slightly higher dynamic and dropout errors.
- **Results / measurements:** **Observed:** Recomputed medians from saved results and inspected five artifact-tool pages. **Simulation:** Existing S3_nhc NLOS medians 3.87 cm vs 15.50 cm across 12 trajectories. No new experiments. **Theoretical expectations:** Visual and wheel updates remain proposed. **Unverified imported claims:** None.
- **Problems / open questions:** No complete hardware validation. Pull denied and unrelated changes staged.
- **Next steps:** Review Plan B and camera mounting before LaTeX transfer.

### 2026-12-24 - Review localization scope and monocular terminology
- **Record ID:** maa-20261224-loc-scope
- **Source:** ChatGPT, 2026-12-24, v2023.1 rubric, 2024 template, RAPTOR_Localization_v1 and VINS-Mono.
- **Requirements:** FR1.1 and FR1.2 from the localization draft.
- **What I did:** Compared the draft with the rubric and proposed a two-page allocation.
- **Decisions:** **Decision:** Describe monocular VIO conditional on using one camera stream. **Alternatives considered:** Stereo. **Reason:** Camera geometry determines the term.
- **Results / measurements:** Document review only. No simulation or hardware tests.
- **Problems / open questions:** Confirm camera mounting and initial yaw. Pull denied and unrelated changes staged.
- **Next steps:** Detail UWB positioning and separate results from design.

### 2026-12-24 - Plan visual-inertial and wheel integration
- **Record ID:** maa-20261224-loc-viwo-design
- **Source:** ChatGPT, 2026-12-24, user-confirmed sensor scope, fusion/uwb_ins, arXiv:1708.03852 and 2509.21563.
- **Requirements:** FR1.1 and FR1.2 from prior proposal review.
- **What I did:** Updated the localization Word draft with the current range-based estimator and proposed visual, encoder and UWB updates.
- **Decisions:** **Decision:** Propagate once using time-stamped IMU samples. **Alternatives considered:** Independently fuse IMU heading and VIO from the same IMU. **Reason:** Avoid counting correlated evidence twice.
- **Results / measurements:** Inspected two pages. No new sensor tests, simulation or timing validation.
- **Problems / open questions:** Initial heading, synchronization, calibration and onboard compute remain to verify. Pull denied, unrelated staged changes.
- **Next steps:** Benchmark encoder updates before introducing visual tracks.

### 2026-12-24 - Create localization Word draft
- **Record ID:** maa-20261224-localization-word-v1
- **Source:** ChatGPT, 2026-12-24. 2024 template, maa-20261224-localization-intro, maa-2026-12-20-loc-verdict-proposal.
- **Requirements:** FR1.1 and FR1.2 targets from prior T08 Table 2 verification.
- **What I did:** Wrote CDR24/RAPTOR_Localization_v1.docx covering range fusion, heading and verification methods.
- **Decisions:** **Decision:** List camera and wheel odometry as candidates. **Alternatives considered:** Assume integrated operation. **Reason:** Integration performance remains unverified.
- **Results / measurements:** One page reviewed with artifact-tool. No hardware tests or simulations.
- **Problems / open questions:** Pull denied. Unrelated staged files. Confirm final sensor scope.
- **Next steps:** Expand UWB and inertial methods before converting to LaTeX.

### 2026-12-24 - Draft the localization subsystem introduction
- **Record ID:** maa-20261224-localization-intro
- **Source:** ChatGPT, 2026-12-24, CDR24 assignment guide and fusion/uwb_ins config.py and engine.py.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Drafted the English subsystem opening in chat.
- **Decisions:** **Decision:** Describe range updates as the default. **Alternatives considered:** UWB position updates. **Reason:** The configuration defaults to per-anchor ranging and supports both paths.
- **Results / measurements:** Inspected configuration and update dispatch. No hardware or simulation tests.
- **Problems / open questions:** Pull denied and unrelated changes staged. Actual run overrides not checked.
- **Next steps:** Map requirements to verification metrics and draft the range measurement model.

### 2026-12-24 - Convert blank 2024 template to standalone LaTeX
- **Record ID:** maa-20261224-empty-tex
- **Source:** ChatGPT, 2026-12-24, ConceptualDesignReportTemplate2024(1).docx.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Converted the template to a standalone .tex with instructions in comments.
- **Decisions:** **Decision:** Avoid fontspec. **Alternatives considered:** XeLaTeX only. **Reason:** Support pdfLaTeX.
- **Results / measurements:** Verified 10 main and 9 subordinate headings. No pdfLaTeX executable available. No simulation or hardware tests.
- **Problems / open questions:** Pull denied. Unrelated staged changes.
- **Next steps:** Fill in report content.

### 2026-12-24 - Adapt team writing assignments to the 2024 template
- **Record ID:** maa-20261224-cdr24-2024-template
- **Source:** ChatGPT, 2026-12-24, ConceptualDesignReportTemplate2024.docx and updated RAPTOR assignments.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Created CDR24/RAPTOR_CDR.docx, RAPTOR_CDR.tex and RAPTOR_Overleaf.zip.
- **Decisions:** **Decision:** Use official report order and separate LaTeX inputs. **Alternatives considered:** Earlier numbering and one shared file. **Reason:** Support concurrent editing within course structure.
- **Results / measurements:**
  - **Observed:** Rendered Word with artifact-tool. Tectonic compiled both variants to 12 pages with identical text. Verified guide-off mode and 17-file ZIP integrity.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Logo and dates pending. Git pull denied access to FETCH_HEAD. Unrelated changes staged and four existing files exceed size limit.
- **Next steps:** Confirm cover metadata and add English report content.

### 2026-12-24 - Revise the CDR localization section (v3)
- **Record ID:** maa-2026-12-24-cdr-localization-v3
- **Source:** Claude; work date 2026-12-24; owner request. Follows maa-2026-12-24-cdr-localization-text.
- **Requirements:** FR1.1, FR1.2; anchor-fault text (FR2.2) left to the owner.
- **What I did:** Produced RAPTOR_Localization_v3.docx (delivered in chat, not committed): subsystem requirement table, results and range-variability text, vehicle odometry evidence, main-design statement, Plan B trigger, reference [2] and internal stage names.
- **Decisions:**
  - **Decision:** Plan B is also evaluated if full VIO misses the position or heading target. **Alternatives considered:** latency and update-rate trigger only. **Reason:** review point, included in the revision requested by the owner.
- **Results / measurements:**
  - **Observed:** LibreOffice render reviewed, 8 pages; equations render blank there and were not checked.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** Owner states the 2D localization test sheet values are measured and that the sheet's "planning values" notes were left in by mistake. No raw logs for these runs were checked.
- **Problems / open questions:** The submitted test sheet still calls these values planning values.
- **Next steps:** Owner to correct the test sheet, supply raw logs for checking and add the anchor-fault text.

### 2026-12-24 - Draft requirement table and result wording for the CDR localization section
- **Record ID:** maa-2026-12-24-cdr-localization-text
- **Source:** Claude; work date 2026-12-24; owner follow-up with FORGE_RAPTOR_Test_Sheets_final.pdf. Follows maa-2026-12-24-cdr-localization-review.
- **Requirements:** FR1.1, FR1.2 (proposal of 30 October 2026); anchor-fault text (FR2.2) left to the owner.
- **What I did:** Drafted, in chat, a subsystem requirement table (LOC-1 to LOC-5), a results paragraph and a range-variability paragraph. The report file was not edited.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** Test sheet pages 14 and 17 state that the 2D localization numbers are planning values or prior observations, except as noted (two A1 spread values and output rates carried over), not formal validation. They were not used as measured position or heading results.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** Vehicle motion values (15 December 2026) as reported in the team test sheet; not re-checked.
- **Problems / open questions:** No measured 2D position or heading accuracy is recorded in the reviewed sources. The cause of the session-to-session range bias is not identified.
- **Next steps:** Owner to place the text in the report.

### 2026-12-24 - Rubric review of the Conceptual Design Report localization section
- **Record ID:** maa-2026-12-24-cdr-localization-review
- **Source:** Claude; work date 2026-12-24; owner-attached RAPTOR_Localization_v2.docx and conceptual design evaluation rubric (2023 v1).
- **Requirements:** FR1.1, FR1.2, FR2.2 as recorded in maa-2026-12-05-approved-aim-requirements (proposal of 30 October 2026).
- **What I did:** Reviewed the section against the rubric, the recorded proposal targets and stored results. The reviewed document was not edited.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** Table L1 omits FR2.2. Table L2 values match fusion/uwb_ins/results/table.md; that file also holds heading and anchor-fault results that the section does not report. The section omits the T2-A1 range bias and calibration results. Equation rendering was not checked (the local renderer showed them blank).
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Reviewer estimate: subsystem criterion about 7/10, test-results criterion about 6/10. Not an official grade.
  - **Unverified imported claims:** None.
- **Problems / open questions:** The section has no explicit subsystem-to-system requirement mapping, interface description or computer/camera identification.
- **Next steps:** Owner to decide which review points to apply.

### 2026-12-23 - Review sensor substitution and adaptation for localization
- **Record ID:** maa-20261223-sensor-literature
- **Source:** Codex, 2026-12-23. Murphy and Hershberger (1999), PMID 11702559, ImageBind (2023), PMLR 270 skand25a, Wu et al. (TMLR 2026, tc7RFcx4hT).
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Reviewed nine concepts spanning virtual sensing, fault diagnosis, estimation, multimodal learning and metamodal organization.
- **Decisions:**
  - **Decision:** Recommend comparing direct yaw-rate estimation against missing encoder reconstruction and a kinematic baseline. **Alternatives considered:** Evaluate reconstructed signals alone. **Reason:** Signal similarity does not establish task recovery.
- **Results / measurements:**
  - **Observed:** Literature review only. Wu et al. examined 315 papers across domains. No robot tests.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Repeated fault trials could distinguish retained adaptation from fixed failover.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Novelty and hardware performance remain open. Git pull could not write FETCH_HEAD. Unrelated changes were already staged.
- **Next steps:** Use independent heading references and compare first and repeated outages with a memory reset control.

### 2026-12-23 - Prepare the conceptual report writing guide
- **Record ID:** maa-20261223-word-guide
- **Source:** ChatGPT, 2026-12-23, EE493-494 assessment guidelines v.2023.1 and maa-20261223-report-allocation.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Created RAPTOR_Conceptual_Design_Yazim_Rehberi.docx with team assignments, rubric notes, supporting exhibits and a submission checklist.
- **Decisions:**
  - **Decision:** Consolidate power under 4.4.1 and renumber the localization fallback 4.1.5. **Alternatives considered:** Repeat power in localization. **Reason:** Keep system-wide power estimates consistent.
- **Results / measurements:**
  - **Observed:** Reviewed all 13 pages rendered with artifact-tool and checked owner labels and six assignment rows.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Git metadata access denied for pull. Unrelated changes staged.
- **Next steps:** Team to review proposed allocation and supply test citations.

### 2026-12-23 - Propose a six-person conceptual report allocation
- **Record ID:** maa-20261223-report-allocation
- **Source:** ChatGPT, 2026-12-23, team assignments and page budget supplied by the user, following maa-20261223-concept-outline.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Proposed chapter ownership, joint reviews and a page budget for three subsystem pairs.
- **Decisions:**
  - **Decision:** Reserve two pages per subsystem and keep key diagrams, test comparisons and Gantt chart in the main report. **Alternatives considered:** Separate full chapters for supporting functions. **Reason:** Fit the 15-20 page limit while preserving evidence for design choices.
- **Results / measurements:**
  - **Observed:** Planned 18 pages plus up to two front matter pages, excluding appendices.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Proposed assignments await team review. Git pull blocked by FETCH_HEAD permissions and unrelated changes are already staged.
- **Next steps:** Confirm owners and identify exact test report table references.

### 2026-12-23 - Review conceptual design report structure
- **Record ID:** maa-20261223-concept-outline
- **Source:** ChatGPT, 2026-12-23, Conceptual Design Report Assessment Guidelines v.2023.1, pp. 1-4.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Mapped rubric criteria to a suggested RAPTOR report outline in chat.
- **Decisions:**
  - **Decision:** Separate existing test evidence from planned integration tests. **Alternatives considered:** A combined test chapter. **Reason:** The rubric evaluates these separately.
- **Results / measurements:**
  - **Observed:** The Excellent band explicitly names a weighted objective tree for the main solution.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Git pull blocked by FETCH_HEAD permissions. Existing unrelated changes are staged.
- **Next steps:** Map system requirements to subsystem requirements before drafting.

### 2026-12-20 - Compare localization table values with verified proposal targets
- **Record ID:** maa-2026-12-20-loc-verdict-proposal
- **Source:** ChatGPT, 2026-12-20; FORGE_Proposal_Report_T08.pdf, Table 2 p. 6 and Table 6 p. 10; FORGE_RAPTOR_2d_Rev.docx.
- **Requirements:** FR1.1 position RMS <20 cm and heading error <5 degrees; FR1.2 update rate >=10 Hz and latency <100 ms, verified against T08 proposal Table 2.
- **What I did:** Created FORGE_RAPTOR_2d_Requirements.docx and populated the Pass/Fail cells in Tables 3–7 by numerical comparison to the proposal limits. Table 7 retains separate module and final targets. LOC-1 is N/A because no calibration bias is tabulated.
- **Decisions:** **Decision:** Compare the planning values numerically and explicitly distinguish these comparisons from measured validation. **Alternatives considered:** Treat illustrative values as formal compliance. **Reason:** Existing sheet identifies most rows as planning examples, and camera integration and latency are not established.
- **Results / measurements:** Reopened DOCX and checked verdict counts: Table 3 15 Pass / 15 Fail, Table 4 3 Pass / 3 Fail, Table 5 13 Pass / 1 Fail, Table 6 6 Pass, Table 7 final 3 Pass / 2 Fail / 1 N/A. These are comparisons, not new hardware results.
- **Problems / open questions:** Full-page rendering unavailable; Git FETCH_HEAD permission denied, no commit or push.
- **Next steps:** Replace planning values with independently referenced measurements and validate latency and integrated camera input.

### 2026-12-20 - Restore localization verdict columns and equation numbering
- **Record ID:** maa-2026-12-20-loc-verdict-equations
- **Source:** ChatGPT, 2026-12-20; user-supplied FORGE_RAPTOR_2d.docx, matching local Downloads copy.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Created FORGE_RAPTOR_2d_Rev.docx. Restored Pass/Fail columns in localization Tables 3–7; Table 1 and Table 2 unchanged. Renumbered retained Table 8 equations 1–10 and corrected in-section references.
- **Decisions:** Leave verdict cells blank until measurements can establish compliance; current scenario data are not completed measurements.
- **Results / measurements:** Reopened DOCX and verified all existing table contents and paragraphs outside the requested edits remain intact. No new tests conducted. Full-page rendering unavailable.
- **Problems / open questions:** Git FETCH_HEAD access denied, no commit or push.
- **Next steps:** Review page layout and populate verdicts following verified tests.

### 2026-12-20 - Localization discussion and literature references
- **Record ID:** maa-2026-12-20-loc-discussion
- **Source:** ChatGPT; 2026-12-20; supplied blank v8 test sheet, assessment rubric, fusion/uwb_ins/README.md and S4/S5 algorithm documentation; IEEE and Sensors publications.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Drafted an English discussion for manual insertion, covering UWB ranging, S3 ZUPT/ZARU/NHC, residual drift, fusion and experimental RINS-W/AI-IMU alternatives. Verified literature references (DOIs 10.3390/s16050707, 10.1109/IROS40897.2019.8968593, 10.1109/TIV.2020.2980758).
- **Decisions:** **Decision:** Distinguish implemented constraints from experimental learning methods and avoid attributing accuracy to unfilled test tables. **Alternatives considered:** Claiming requirement compliance from expected or illustrative values. **Reason:** The supplied localization tables are unfilled and the learning methods lack physical validation.
- **Results / measurements:** Reviewed existing documentation and references; no new hardware tests or simulations. No test document edited.
- **Problems / open questions:** Independent continuous ground truth and validation of the learning approaches remain unavailable. Git pull failed because .git/FETCH_HEAD is read-only; 132 pre-staged paths were present, so no commit or push attempted.
- **Next steps:** Insert the discussion and references manually; replace planning results with independently verified measurements and validate adaptive constraints and sensor fusion on physical routes.

### 2026-12-20 - Remove Pass/Fail columns from full test sheet
- **Record ID:** maa-2026-12-20-test-sheet-all-pass-fail
- **Source:** ChatGPT, 2026-12-20; follow-up user-requested document formatting.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Created FORGE_RAPTOR_Test_Sheets_Final_No_Pass_Fail.docx. Removed the remaining Passed and Pass/Fail columns in Vehicle Motion and Object Detection, and adjusted captions without removing numerical acceptance criteria.
- **Decisions:** No engineering decision made.
- **Results / measurements:** Reopened the DOCX and confirmed all 51 tables remain, no Pass/Fail or Passed table labels remain, and unmodified tables retain their text. No additional physical testing; full-page rendering unavailable.
- **Problems / open questions:** Git pull blocked by FETCH_HEAD permission denied; no commit or push.
- **Next steps:** Review page layout in Word.

### 2026-12-20 - Scoped empty-v8 localization test sheet cleanup
- **Record ID:** maa-2026-12-20-loc-empty-v8-cleanup
- **Source:** ChatGPT, 2026-12-20; user-supplied FORGE_RAPTOR_Test_Sheets_v8_bos (1).docx, local matching filename and byte count, v10 point layout and earlier A1/T2 range table.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Wrote a separate final DOCX based on the newly supplied blank v8. Removed signed mean-error columns, unwanted Table 2 range columns, all localization pass/fail columns, and the corresponding mean-error/pass equations. Preserved RMSE, MAE, SD, reference limits and the five requested coordinate points.
- **Decisions:** **Decision:** Preserve one disclosure for planning values and use prior observed A1 raw range SD (1.93 and 2.38 cm) and pilot output rates where available. **Alternatives considered:** Misrepresent hypothetical entries as measured or leave all rows empty. **Reason:** Preserve evidence integrity while making the tables useful for planning.
- **Results / measurements:** DOCX reopened successfully; 51 tables preserved; localization data tables have 4, 3, 6, 6, 6, 5 and 4 columns. Confirmed the non-localization table text matches the source. No new hardware tests, no formal requirement validation. No full-page rendering available.
- **Problems / open questions:** Library transfer failed (DNS); a matching local Downloads copy was available. Git FETCH_HEAD permission denied, no commit or push. Unrecorded tape verification stays blank with dashes.
- **Next steps:** Confirm rendered page layout in Word, complete independent tests and replace illustrative numbers.

### 2026-12-20 - Localization reference-point and table cleanup
- **Record ID:** maa-2026-12-20-loc-test-sheet-v10
- **Source:** ChatGPT, 2026-12-20; v9 test sheet and user-provided five reference coordinates.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Created FORGE_RAPTOR_Test_Sheets_v10_2D_Localization.docx. Simplified numeric table labels, changed Table 2 to horizontal ranges with slant-domain calibration, updated P1–P5, the schematic, the six-stop route, return poses and HDOP predictions.
- **Decisions:** **Decision:** Preserve a single explicit disclosure distinguishing illustrative planning numbers from completed measurements. **Alternatives considered:** Keep repetitive cell markers or mislabel plausible examples as observed. **Reason:** Clean table presentation without false measurement claims. **Decision:** Revisit P4 to retain six stops using only the supplied five reference points. **Alternatives considered:** Retain outdated G1/G2 stops. **Reason:** Consistency with the revised grid.
- **Results / measurements:** Reopened the DOCX successfully; 50 tables preserved, Table 2 has 5 columns and Table 6 has 7. Visually inspected the regenerated floor-plan image. Nominal route length 9.42 m; geometry-only predictions at P1–P5 are 14, 14, 14, 12, 11 cm assuming 0.10 m independent range noise. The newest maali session has no independently recorded reference point metadata; no new measured accuracy claims. Illustrative table values are not requirement evidence.
- **Problems / open questions:** Full-page rendering is unavailable in the current environment. Git pull failed because .git/FETCH_HEAD is read-only; no commit or push.
- **Next steps:** Confirm the planned route and surveyed antenna heights/coordinates, run the independent trials, replace example numbers and check page layout in Word.

### 2026-12-20 - Localization test sheet metric and evidence revision
- **Record ID:** maa-2026-12-20-loc-test-sheet-v9
- **Source:** ChatGPT, 2026-12-20; local FORGE_RAPTOR_Test_Sheets_v8.docx, earlier Demo1 logs and range_error_table.csv.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Created FORGE_RAPTOR_Test_Sheets_v9_2D_Localization.docx, preserving the other subsystems. Revised heading MAE and return-position RMSE, mean and SD; added explicitly marked illustrative estimates and retained prior-protocol measured summaries.
- **Decisions:** **Decision:** Label unmeasured planned rows E (illustrative estimates), and instrument verification N/M rather than claim measured compliance. **Alternatives considered:** Leave all unsupported cells empty or incorrectly report illustrative values as measured. **Reason:** Prior-protocol geometry and ground-truth recording do not satisfy new-protocol repetitions.
- **Results / measurements:** Observed: DOCX reopened with python-docx; 50 tables retained, Table 6 has seven columns. Earlier Stage B A1/T2 raw and held-out biases are documented separately. No new physical test or formal requirement validation was conducted. Estimates are not measurements. Rendering blocked by missing pdf2image and Word COM access denied.
- **Problems / open questions:** Library source materialization failed; local v8 copy has the same size and matching reviewed text, but byte identity was not independently verified. Git pull failed due to FETCH_HEAD permission denied; pre-existing staged changes preserved. No commit or push.
- **Next steps:** Confirm layout in Word and replace E entries after independent measured trials and device verification.

### 2026-12-17 - Stationary weighted geometric median in the fusion page
- **Record ID:** maa-2026-12-17-uwb-rest-implementation
- **Source:** Codex, follow-up to maa-2026-12-17-uwb-rest.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added rest_display.py, uwb_ins GUI integration, browser toggle and separate filter/display statistics. Documented the experimental thresholds and added test_rest_display.py.
- **Decisions:** **Decision:** Apply the weighted tag median to displayed XY only using the existing IMU stationary flag. **Alternatives considered:** overwrite filter state or add a new detector. **Reason:** preserve independent filter telemetry, heading and raw recordings. Snapshot reads do not change state.
- **Results / measurements:** Full fusion suite: 219/220 passed. RecordedSessionTest.test_replay_runs_and_reports runs UwbInsEngine directly without GUI on cp_r1_20261215_031033; grid.dropped=11 vs expected 0. Worklog guard flagged four existing local files over 50 MB. 19 targeted unittest cases passed (rest_display, gui_diagnostic, point_stats, page). Offline runtime.replay_inputs on Demo1_r1_20261215_001718 yielded 5216 locked fused messages in 14 contiguous equal-lock groups. For 13 groups with >=20 messages, median and maximum underlying filter 2D sample SD were 1.35 and 17.86 cm. Display XY is constant by construction inside each group. No reference RMSE inferred.
- **Problems / open questions:** No live test. False stationary decisions may hide motion. Git pull failed (FETCH_HEAD permission denied); unrelated staged files preserved, no commit or push.
- **Next steps:** Validate slow departures, anchor changes, surveyed reference accuracy and release latency on the Pi.

### 2026-12-17 - Stationary UWB display proposal
- **Record ID:** maa-2026-12-17-uwb-rest
- **Source:** Codex, user-reported 5-10 cm jitter, local fusion review.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Reviewed UWB gating in estimators.py and prior IMU hold results.
- **Decisions:** **Decision:** Propose display-only hold around a quality-weighted geometric median after confirmed rest. **Alternatives considered:** freeze EKF or use exact mode. **Reason:** preserve live corrections and avoid requiring repeated identical coordinates.
- **Results / measurements:** Design only. No implementation or new measurements.
- **Problems / open questions:** Constant speed and anchor changes can confound detection. Git pull blocked by FETCH_HEAD permissions.
- **Next steps:** Replay stops, slow starts and anchor loss. Compare jitter, reference error and release latency.

### 2026-12-15 - Separate static-point RMSE and sample deviation displays
- **Record ID:** maa-2026-12-15-static-point-statistics
- **Source:** Codex, 2026-12-15, request for independent expandable statistics.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added İstatistikler in fusion/web/index.html with separate per-source RMSE and standard deviation tables, optional manual or saved reference, start/stop/reset and signed angular differences. Added fusion/tests/test_point_stats.py.
- **Decisions:**
  - **Decision:** Use one shared stationary window with per-source Welford moments and independent visibility. **Alternatives considered:** Rolling trail statistics or filter covariance. **Reason:** Compare published estimates at a single point without mixing motion, historical trails or uncertainty predictions. Missing references never default to zero.
- **Results / measurements:**
  - **Observed:** 28 tests passed across test_point_stats, test_page, test_gui_diagnostic, test_live_diagnostic_path and test_web with python -m unittest. Node parsed the script.
  - **Simulation:** Opposite 3/4 cm offsets produced 5 cm 2D RMSE and 7.071 cm combined sample deviation. Headings +/-179 deg about 180 deg yielded 1 deg RMSE. Verified duplicate, stale, invalid and no-reference cases.
  - **Theoretical expectations:** Sample deviation uses n-1. Angular spread uses locally unwrapped headings around the running mean for stationary tests.
  - **Unverified imported claims:** None.
- **Problems / open questions:** No live hardware or visual browser validation. Git metadata write blocked, unrelated changes staged.
- **Next steps:** Check with a measured point while stationary.

### 2026-12-15 - Mean error in 2D localization sheets
- **Record ID:** maa-2026-12-15-sheet7-mean-error
- **Source:** User request and local FORGE_RAPTOR_Test_Sheets_v7.docx.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Updated Tables 1-6 and Eq. (7) in the v8 localization section.
- **Decisions:** **Decision:** Average position distances and signed wrapped heading differences. **Alternatives considered:** Keep the RMSE prediction residual. **Reason:** That residual does not measure mean error.
- **Results / measurements:** Verified eight headers, the equation, archive integrity and unchanged unrelated tables and paragraphs. No new measurements or simulations.
- **Problems / open questions:** Git FETCH_HEAD write denied and unrelated files staged. Print layout unverified.
- **Next steps:** Check pagination and confirm the final 10 s return window before testing.

### 2026-12-15 - Revise 2D localization test sheets
- **Record ID:** maa-2026-12-15-sheet6-revision
- **Source:** User-provided FORGE_RAPTOR_Test_Sheets (6).docx, 2026-12-15.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Revised the localization protocol and tables in FORGE_RAPTOR_Test_Sheets_v7.docx. Removed the anchor-loss and IMU-only sheets and separated earlier results from the planned trials.
- **Decisions:** **Decision:** Fit offsets at 1 and 5 m and validate at 3 m. **Alternatives considered:** Fit all three distances. **Reason:** Preserve independent validation.
- **Results / measurements:** Observed ZIP integrity and row counts verified with Python, including 30 static trial rows. No hardware measurements or simulation. Prior numerical claims were not independently verified.
- **Problems / open questions:** Word rendering and Git metadata writes were denied. Existing staged work left unchanged.
- **Next steps:** Check print layout in Word and collect independent trials.

### 2026-12-15 - Turn tracking and inertial integrity audit
- **Record ID:** maa-2026-12-15-turn-integrity
- **Source:** Codex, 2026-12-15, request for offline angular diagnosis with earlier recordings.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Audited gyro range and sample spacing across 18 sessions. Preserved the denemesel2 94 s cutoff. Added yaw_unwrapped_deg and turn_deg to engine estimates and GUI details. Propagated latched INS failures to the GUI. Excluded incomplete runs from research scores. Added fusion/tests/test_turn_integrity.py and generated fusion/analysis/robot_heading.png.
- **Decisions:**
  - **Decision:** Keep map yaw wrapped and compute signed net rotation at engine output frequency. **Alternatives considered:** Subtract wrapped endpoints. **Reason:** Endpoint subtraction loses complete turns.
  - **Decision:** In S3_stop_recovery only, limit the NHC yaw gain after 0.3 s of same-sign large proposals below 0.15 m/s and 10 deg/s. Apply the same gain to the Joseph covariance. **Alternatives considered:** Global yaw clamp, unrestricted NHC. **Reason:** Heading is weakly observable at low speed. A global clamp affected high-rate and mixed motion. Limit is experimental, residual-dependent and does not constrain gyro integration.
- **Results / measurements:**
  - **Observed:** Original denemesel2 yaw at cutoff 12.822 deg, startup bias corrected Z-rate integral about 6.60 deg. Demo1_002825 gyro reached full scale. JS parsed in Node. Three targeted tests passed including bidirectional wrap crossing, covariance and invalidation.
  - **Simulation:** IMU-only replay through fusion.imu_research.replay. Denemesel2 ended at 10.739 deg with XY (1.081, 0.265) m vs (1.064, 0.274) m. CP returned to 0.06 vs -0.365 deg and peak radius remained 0.80 m. Demo1_002825 stopped on gyro saturation and deneme21 on a 60 ms gap. Synthetic Z07/08/09 seed 1 achieved +90.02, +179.17, +356.57 deg. Mirrored seed 2 achieved -90.42, -179.26, -361.66 deg. Z26 correctly failed at a 70 ms gap. Synthetic Z10/11/12/14/15/25 completed.
  - **Theoretical expectations:** Signed increments assume less than 180 deg between estimates. Heading includes filter corrections. The Z-rate integral is not surveyed ground truth.
  - **Unverified imported claims:** Physical heading at the stops was not measured.
- **Problems / open questions:** No hardware run. Lateral drift persists. Git metadata write denied and unrelated changes staged.
- **Next steps:** Test measured forward and reverse turns and measure sensor offset.

### 2026-12-15 - Two forward legs and experimental braking recovery
- **Record ID:** maa-2026-12-15-robot-braking
- **Source:** Codex, 2026-12-15, operator excluded the remainder of denemesel2_r1_20261215_131537.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Limited the research loader to 94 s of session time for this recording. Preserved originals. Exported denemesel2_first100cm.zip and robot_braking.png locally in fusion/analysis. Added BrakeStop in hybrid_ins/navigator.py, updated estimator_ui and added test_brake_stop.py.
- **Decisions:**
  - **Decision:** Require a recent speed peak, opposite velocity, a rejected zero-speed observation and growth over a fresh quiet second in experimental S3 stop recovery. **Alternatives considered:** Shorten all holds or suppress all NHC yaw corrections. **Reason:** Quiet cruise is ambiguous and yaw suppression increased Demo1_002825 peak radius from 2.93 to 5.08 m.
- **Results / measurements:**
  - **Observed:** Median recorded XY at 81–84 and 92–94 s were (0.527, 0.096) and (1.067, 0.265) m. Final window heading 12.82 degrees. Verified archive boundaries and CRC. 23 tests passed with python -m unittest fusion.tests.test_brake_stop fusion.tests.test_stop_recovery.
  - **Simulation:** Offline IMU-only S3_stop_recovery replays of 18 local sessions, 11 yielded positions. Only denemesel triggered the new gate. Speed skips 91 to 10, first accepted ZUPT after 186 s at 187.31 s vs 196.33 s, peak radius after 186 s 3.877 to 0.644 m, final radius 0.795 to 0.620 m. Corrected final XY (-0.618, 0.051) m. No change on denemesel2. No Pi deployment.
  - **Theoretical expectations:** A real smooth reversal may resemble drift. No absolute heading or position reference.
  - **Unverified imported claims:** Two 50 cm forward legs as described by operator. Rest windows inferred.
- **Problems / open questions:** Earlier replay test expects zero dropped samples, observes 11. Git metadata inaccessible and unrelated staged work present.
- **Next steps:** Validate steady travel and reversal on hardware. Measure actual heading at both stops.

### 2026-12-15 - Robot straight travel and final stop audit
- **Record ID:** maa-2026-12-15-denemesel-130336
- **Source:** Codex, 2026-12-15, local denemesel_r1_20261215_130336.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Parsed recorded IMU estimates and detector counters using Python and NumPy, plotted fusion/analysis/denemesel_130336.png.
- **Decisions:**
  - **Decision:** Compare settled estimates with the requested route. **Alternatives considered:** Continuous trajectory scoring. **Reason:** No surveyed time series or markers.
- **Results / measurements:**
  - **Observed:** S3_stop_recovery, identity mount, 4 g, no UWB fixes. Median X at 90–93, 122–130, 151–156, 172–175 and 215–233 s was 0.255, 0.461, 0.936, 0.485 and 0.791 m. Stationary from 186.36 s, 91 speed guard skips, X peak 3.8744 m at 196.28 s, next accepted ZUPT 196.33 s. Last XY (0.7825, -0.1427) m.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** A velocity correction cannot guarantee a return to the origin.
  - **Unverified imported claims:** Planned stops assumed from the user-described test.
- **Problems / open questions:** Initial underestimation unresolved. Git metadata access denied and unrelated changes already staged.
- **Next steps:** Check guard timing on replay and validate against constant speed travel.

### 2026-12-15 - RAPTOR mobile T2 height and per-anchor ranges
- **Record ID:** maa-2026-12-15-mobile-t2-ranges
- **Source:** Codex, 2026-12-15, user request for raised T2 and IMU.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added the per-anchor table and a shortcut to the mobile antenna height at the top of the fusion arena editor. Added fusion/tests/test_mobile_tag.py.
- **Decisions:**
  - **Decision:** Reuse tag_z and the existing raw and floor_radius fields. **Alternatives considered:** Separate height control or browser-side projection. **Reason:** The live IMU-to-tag vertical offset is zero and the solver already accounts for the antenna height difference.
- **Results / measurements:**
  - **Observed:** python -m unittest fusion.tests.test_web fusion.tests.test_mobile_tag passed 10 tests. Node checked the page script and simulated disconnected and partial data rendering.
  - **Simulation:** At T2 heights 35, 110 and 185 cm with A1 at 110 cm, a 1 m floor separation produced 1.25, 1 and 1.25 m raw ranges. A1 remained readable with three timeouts.
  - **Theoretical expectations:** Raising both sensors together changes the slant range for fixed XY.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Hardware untested. Full fusion discovery before adding the new test passed 207/208. RecordedSessionTest.test_replay_runs_and_reports reported 11 dropped samples instead of zero. No replay logic changed. Git metadata write blocked, GitHub DNS unavailable and unrelated files already staged.
- **Next steps:** Measure and save actual T2 height, then check the live table.

### 2026-12-15 - Overnight IMU-only research: adaptive board / robot profiles
- **Record ID:** maa-2026-12-15-overnight-imu-adaptive
- **Source:** Claude Code; work date 2026-12-15; user task brief "RAPTOR - Overnight IMU Localization Research and Optimization". Builds on maa-2026-12-15-sdd-033822, maa-2026-12-15-turn-stop, maa-2026-12-15-cp-031033.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Dataset audit of 13 recordings and a fixed dev/val/holdout split. IMU-only replay harness, 32 synthetic scenarios (measured MPU6500 noise, simulated biases), benchmark, seeded optimizer, figures and `compare` command in `fusion/imu_research/`. Two experimental profiles, `S3_adaptive_board` and `S3_adaptive_robot` (`raptor/IMU/algorithms/hybrid_ins/adaptive.py`, subclass of the S3 navigator): adaptive lateral NHC (kinematic lateral residual, lever-arm slack, turn guard, leak baseline, NIS, Schmidt consider tilt/bias on the board), rest-anchored free strapdown (ISS) deciding ZUPT guard release and cruise hold, ISS invalidation on jolts/saturation, Erken ZUPT fallback, heading consider at rest, multi-window GLRT confidence. GUI modes and diagnostics, `inertial.adaptive` overrides, `motion.adaptive` in outputs.jsonl. Pi bundle excludes `fusion/imu_research`. Report `fusion/imu_research/OVERNIGHT_IMU_RESEARCH.md`; Turkish morning protocol `fusion/SABAH_IMU_TEST_REHBERI.md`; 13 tests `fusion/tests/test_imu_research.py`.
- **Decisions:**
  - **Decision:** New profiles are separate selections; the default stays `S3_nhc_zupt_zaru`. **Alternatives considered:** replace S3 or Erken ZUPT. **Reason:** offline evidence only; Erken ZUPT is still better on the Demo1 recordings and on synthetic turns.
  - **Decision:** Lateral NHC is released on force evidence, not on NIS alone. **Alternatives considered:** NIS only, fixed, off. **Reason:** NIS-only stayed identical to S3 on SDD (Y +5.5 m) because the filter absorbs the slide into tilt/bias; fully off gave synthetic P95 max error 16.9 m.
  - **Decision:** ZUPT guard release by a rest-anchored free strapdown with rotation-revealed bias compensation, plus Erken ZUPT fallback. **Alternatives considered:** fixed hold time (earlier 1 s), raw ISS speed. **Reason:** raw ISS blocked the CP stop (16 m peak); without the fallback Demo1 reached 37 m peak radius.
  - **Decision:** Rest position hold and soft ZUPT implemented but off. **Alternatives considered:** on. **Reason:** worse on synthetic static (0.026 vs 0.004 m) and repeated short moves (0.024 vs 0.010 m).
  - **Decision:** Keep profile defaults after the random search. **Alternatives considered:** best trial. **Reason:** best trial -0.054 vs default -0.022, below the 0.05 acceptance margin; every trial's worst family was Z30.
  - **Decision:** No commit or push. **Alternatives considered:** commit only the new files; commit all touched files. **Reason:** the profiles depend on uncommitted pre-existing work (S3_stop_recovery, motion diagnostics) and the touched files already contained other uncommitted changes; unrelated files were also already staged.
- **Results / measurements:**
  - **Observed:** No hardware test was run. Offline replay of existing recordings (IMU-only, no continuous truth): SDD 033822 slide window median Y -0.97 m and Y peak 0.03 m (board) vs +4.80 / 6.98 m (S3); CP 031033 peak radius 0.63 m (board) vs 11.07 (S3) and 0.80 (Erken ZUPT); sd 033313 (holdout) peak 1.28 / 0.66 m (board / robot) vs 2.19 (Erken ZUPT); sondeneme1 6.89 vs 8.11 m; Demo1 001718 / 002825 peak 4.11 / 4.13 m vs Erken ZUPT 3.76 / 2.93 m; Demo1 001718 user stop RMSE 0.55 vs 0.53 m. Seven short or startup-disturbed recordings produce no estimate in any variant. Default-configuration replay of 5 recordings x 3 modes is identical to the previous code. Tests: fusion 207/208 (pre-existing `test_replay_runs_and_reports` failure, 11 grid drops), raptor/IMU 388 OK (4 skipped), new 13 OK. Windows CPU per IMU sample 390-430 us (adaptive) vs 335-390 us (S3) on recordings; no Pi timing.
  - **Simulation:** Eval seeds 100-109, 32 scenarios: max error mean / median / P95 / worst 0.93 / 0.12 / 4.85 / 17.8 m (board), 0.84 / 0.11 / 4.82 / 18.1 m (robot), 1.86 / 0.09 / 7.35 / 68.8 m (S3), 1.05 / 0.08 / 4.92 / 39.8 m (Erken ZUPT). Better on slides, slow stop and turn-then-long-stop (Z28 0.43 vs 21.1 m S3); worse in turns (Z08 0.40 vs 0.06 m board). No failed, non-finite or non-PSD run.
  - **Theoretical expectations:** ESKF Jacobians, F, injection and reset re-derived; signs consistent; ideal-sensor synthetic matches truth to the millimetre. A stop cannot remove position error built while moving (problem D).
  - **Unverified imported claims:** None.
- **Problems / open questions:** Quiet constant-velocity cruise (Z16) and very slow cruise (Z17) are false-ZUPT cases for every variant; vibrating rest (Z20) about 7 m; board lateral release costs accuracy in turns; horizontal accelerometer bias weakly observable; Demo1_002825 (validation) and sd values were seen during development (contamination recorded in the report); Imucodex holdout has no output. Pre-existing untracked `raptor/UWB/JLink_Windows_V998_x86_64.exe` (> 50 MB) is not ignored by Git.
- **Next steps:** Run the 15-20 min board protocol in `fusion/SABAH_IMU_TEST_REHBERI.md` and compare all four estimators with `python -m fusion.imu_research compare <session>`. If the board profile holds, commit the earlier S3_stop_recovery work first, then this work. Robot profile on the real robot. Wheel odometry or UWB for cruise observability.

### 2026-12-15 - SDD 033822 lateral constraint audit
- **Record ID:** maa-2026-12-15-sdd-033822
- **Source:** User route description and sdd_r1_20261215_033822.zip. Local replay inputs, outputs, session and arena matched the archive byte for byte.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Compared recorded S3 with in-memory lateral NHC ablations on the IMU branch, retaining vertical NHC and the original UWB-disabled control.
- **Decisions:**
  - **Decision:** Preserve robot defaults. **Alternatives considered:** Earlier ZUPT release or globally disabling lateral NHC. **Reason:** No preceding large turn and global removal increased early cross-track error.
- **Results / measurements:**
  - **Observed:** First three X stops near -17.5, -44.4 and -58.8 cm. Yaw stayed within 4.3 degrees of zero at 180-191 s. Estimated Y peaked near +6.98 m before speed recovered. Median Y at 212-245 s was +4.7991 m. No UWB fix.
  - **Simulation:** Offline replay disabling lateral NHC at 179 s changed median XY from (-0.0004, 0.0072) m at 171-179 s to (-0.2495, -0.9833) m at 212-245 s. Speed guard skips fell from 144 to zero. Full-run removal yielded (-0.2673, -0.9175) m and third-stop Y rose from 0.0250 to 0.1209 m.
  - **Theoretical expectations:** Lateral NHC conflicts with sideways translation. Zero velocity alone cannot establish absolute position.
  - **Unverified imported claims:** Interpreted the user's final distance as 99 cm along negative Y. No independent reference trajectory.
- **Problems / open questions:** The replay switch time was chosen retrospectively. Physical return to origin before the slide is inferred.
- **Next steps:** Test a dedicated board profile against forward motion after rotation. Keep the robot profile available. No deployment.

### 2026-12-15 - Adaptive post-turn ZUPT guard release
- **Record ID:** maa-2026-12-15-turn-stop
- **Source:** Codex, 2026-12-15. Follow-up to maa-2026-12-15-cp-031033. Local cp_r1_20261215_031033 recording and both Demo1 runs.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added TurnStop in raptor/IMU/algorithms/hybrid_ins/navigator.py, release counter, synthetic tests in fusion/tests/test_stop_recovery.py and UI explanation. Verified via fusion.runtime.replay_session on CP with the recorded estimator selection and UWB off after 48.485 s.
- **Decisions:**
  - **Decision:** Allow early ZUPT only after recent net rotation from settled rest and growing estimated horizontal speed during the first quiet second. **Alternatives considered:** Always shorten the ten-second timeout or disable NHC. **Reason:** Preserve the existing guard during quiet cruising and keep the innovation gate. A fresh turn needs at least 45 degrees within 12 s, a rate of at least 5 degrees/s within 4 s of rest and at least 0.02 m/s growth over the quiet second. These are development thresholds selected on CP.
- **Results / measurements:**
  - **Observed:** CP IMU and fused replay both released once at about 141.96 s, speed 0.024 m/s in the output. Skips 189 to 10, peak radius 11.353 to 0.800 m, first four stop medians unchanged. Last median 190-198 s (0.0013, 0.0494) m. No accepted UWB fixes. Demo1 replay with all four optional safeguards and 0 / inferred -90 degree headings retained stop RMSE 0.4639 / 0.4204 m.
  - **Simulation:** Stop recovery 20/20, UI 13/13, tools 7/7, hybrid 12/12. NHC 31/31. Fusion 194/195. test_replay_runs_and_reports selected CP as first session and observed 11 grid drops instead of zero with the default engine, outside experimental mode.
  - **Theoretical expectations:** Signed body Z rotation approximates yaw on a level platform. Constant velocity with residual acceleration can still appear stationary.
  - **Unverified imported claims:** No independently surveyed position after turning. Peak radius is not an accuracy metric.
- **Problems / open questions:** No Pi deployment. Pull blocked by FETCH_HEAD access. Preserved 132 unrelated staged files. No commit or push.
- **Next steps:** Validate both turn directions with surveyed stops and constant-speed departures using the experimental mode.

### 2026-12-15 - CP post-turn stop lockout
- **Record ID:** maa-2026-12-15-cp-031033
- **Source:** Codex, 2026-12-15. User cp_r1_20261215_031033.zip. Local inputs and outputs match archive bytes. User supplied 8, 8, 7.6 inches along X then return and left turn.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Inspected session controls, raw samples and IMU estimates. Replayed IMU events from experiment_start at 22.954 s with S3_stop_recovery, manual origin/yaw zero and 0.011 s reorder hold. Changed nav.zupt_speed_guard_max_s only in memory.
- **Decisions:**
  - **Decision:** Compare a one-second guard hold against the recorded ten seconds without changing production settings. **Alternatives considered:** Also disable NHC. **Reason:** Isolate delayed zero-velocity correction from lateral constraint effects. Smooth cruise can resemble rest.
- **Results / measurements:**
  - **Observed:** MPU6500 ±4 g confirmed, maximum absolute acceleration component 1.0845 g. All 988 UWB outputs NO_FIX. Startup completed 52.970 s. Stop medians in 77-83, 88-94, 104-108 and 121-132 s had XY errors 1.80, 1.90, 2.42 and 10.10 cm. At 140.938 s yaw 91.92 degrees and speed 0.20043 m/s triggered the first guard skip. Total 189 skips, zero stop gravity acceptances. Y fell from -1.95 to -8.30 m during detector rest 144.41-154.53 s. At 154.469 s ZUPT failed innovation gating.
  - **Simulation:** Baseline replay matched 11.353 m peak radius and 189 skips. Short hold gave 0.800 m and 10 skips, same early stop medians. With short hold and NHC off peak radius was 1.891 m.
  - **Theoretical expectations:** Peak radius is not position error. A turn changes the mapping of body forward to world axes.
  - **Unverified imported claims:** No surveyed post-turn path.
- **Problems / open questions:** Pull denied on FETCH_HEAD. Preserved 132 unrelated staged files. No commit, push, deployment or algorithm edits.
- **Next steps:** Evaluate post-turn stop recovery against true stops and constant-speed motion before live use.

### 2026-12-15 - Add selectable MPU accelerometer range
- **Record ID:** maa-2026-12-15-mpu-range
- **Source:** Codex, 2026-12-15. Follow-up to maa-2026-12-15-bias-step and maa-2026-12-15-leg-heading. MPU-6500 Register Map RM-MPU-6500A-00 rev 2.1 section 4.7, https://www.components-store.eu/datasheets/5b/MPU-6500.pdf
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Implemented -AccelRangeG 4 from the PC launcher through station, live/record, and imu_odometry/live.py. Added --accel-range-g to the standalone UWB INS live command. Record the range and sensitivity in the sensor description, propagate range through IMU events and report range mismatch on station reconnect.
- **Decisions:**
  - **Decision:** Keep ±2 g as the default with ±4 g opt-in. Abort sensor setup on range bit mismatch. **Alternatives considered:** Always force ±4 g or accept a register warning. **Reason:** A scale mismatch changes all acceleration estimates. Legacy recordings must keep their existing interpretation.
  - **Decision:** Reconstruct ADC counts for range-tagged MPU events and use existing exact saturation checks. **Alternatives considered:** Raise the global saturation threshold. **Reason:** The sensor scale belongs to each recording and old SI-only events retain their prior path.
- **Results / measurements:**
  - **Observed:** No physical MPU or Pi deployment. PowerShell argument dry run forwarded --accel-range-g 4. Live CLI help includes both ranges.
  - **Simulation:** Six MPU range tests passed with mocked I2C, including scale, readback mismatch, profile mismatch, station warning, and saturation. IMU odometry 122/122 and tools 7/7 passed. Fusion discovery during development 188/189. Existing test_replay_runs_and_reports expected zero grid drops but saw three.
  - **Theoretical expectations:** ACCEL_CONFIG 0x00 and 0x08 yield 16384 and 8192 counts/g. Greater headroom halves count resolution. Old clipped readings cannot be recovered.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Verify profile B and noise at ±4 g. Pull denied at FETCH_HEAD. Preserved 132 unrelated staged files. No commit or push.
- **Next steps:** Compare a stationary interval and the same marked route at both settings. Check readback, clipping, startup acceptance and stop RMSE.

### 2026-12-15 - Bound dynamic accelerometer bias increments in IMU-only S3 replay
- **Record ID:** maa-2026-12-15-bias-step
- **Source:** Codex, 2026-12-15. Local Demo1 sessions with both XY limits and NHC tilt protection as in maa-2026-12-15-nhc-tilt. Additional sondeneme1 replay.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Traced per-observation residual accelerometer bias changes. Added inertial.limit_accel_bias to the IMU-only S3_stop_recovery path, replay counters and regression tests. Commands in fusion/uwb_ins/README.md.
- **Decisions:**
  - **Decision:** Keep dynamic estimation and optionally bound the three-axis increment norm at 0.01 m/s^2 per internal update. **Alternatives considered:** Freezing all accelerometer bias updates increased second stop RMSE to 0.5991 m. A 0.002 m/s^2 cap reduced second stop RMSE to 0.4085 m but increased moving UWB disagreement to 0.6052 m. A separate gravity norm update at rest had negligible benefit. **Reason:** The chosen trial threshold improved both metrics on run two with little change on run one. Keep off by default until validated.
- **Results / measurements:**
  - **Observed:** 001718 yaw 0 and 002825 inferred yaw -90. Stop RMSE 0.4627 / 0.4691 to 0.4639 / 0.4204 m. Moving UWB RMS 0.6951 / 0.5407 to 0.6959 / 0.5235 m. NHC caused all 8 / 12 limited updates. Second return radius 0.755 to 0.714 m. Second peak one-second displacement increased 1.7300 to 1.7996 m. Separate sondeneme1 peak radius 10.716 to 11.159 m with no reference truth.
  - **Simulation:** 22 targeted tests passed. ZUPT/ZARU tests passed 48/48. Fusion discovery 184/185. Existing test_replay_runs_and_reports expected zero grid drops but saw three.
  - **Theoretical expectations:** Residual-dependent scaling uses the same gain in the Joseph update. This covariance is approximate and repeated updates can accumulate beyond the single-step limit.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Includes INVALID diagnostics, inferred second targets and same-session threshold selection. No Pi deployment. Pull blocked by FETCH_HEAD permissions. Preserved 132 staged files unrelated to the task. No commit or push.
- **Next steps:** Repeat fixed-heading, surveyed out-and-back runs to evaluate bias stability and one-second transients.

### 2026-12-15 - Measure tilt sensitivity and isolate NHC tilt corrections
- **Record ID:** maa-2026-12-15-nhc-tilt
- **Source:** Codex, 2026-12-15. Same local Demo1 recordings, initial headings and score windows as maa-2026-12-15-stop-xy.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added fusion/uwb_ins/demo1_tilt.py, ESKF NHC gain row protection, configuration validation and replay comparison. See fusion/uwb_ins/README.md for commands.
- **Decisions:**
  - **Decision:** Preserve horizontal attitude error states during NHC updates only. Use the modified gain for state and Joseph covariance. **Alternatives considered:** Disable NHC or impose a linear tilt history. **Reason:** Other velocity constraints remain useful. The ramp reduced hypothetical terminal speed on only 14 of 17 complete baseline segments and uses future information.
  - **Decision:** Default off, IMU-only S3_stop_recovery. **Alternatives considered:** Enable for all modes. **Reason:** No independent hardware validation or attitude truth. Position errors improved while the equivalent residual tilt median increased on one run.
- **Results / measurements:**
  - **Observed:** 001718 yaw 0 and 002825 inferred yaw -90. With NHC XY limit and no stop limit, adding tilt protection changed stop RMSE 0.5328 / 0.6267 to 0.4622 / 0.4761 m. Moving UWB disagreement 0.7214 / 0.6573 to 0.6947 / 0.5432 m. Peak steps still 2.827 / 1.6821 m. Median equivalent tilt 0.356 / 0.490 to 0.451 / 0.490 degrees. Complete segments 6/6 and 11/12.
  - **Observed:** With both XY limits enabled, adding tilt protection changed stop RMSE 0.5494 / 0.6213 to 0.4627 / 0.4691 m. Adjacent peaks 0.5764 / 0.5768 m. One-second peak displacement 2.8495 / 1.7300 m. Speed convergence delay up to 1.03 s.
  - **Simulation:** Targeted tests 20/20. NHC 31/31, ZUPT/ZARU 48/48. Fusion discovery 182/183. Existing test_replay_runs_and_reports expected zero grid drops and observed three.
  - **Theoretical expectations:** Residual force can include bias, tilt and translation. Equivalent tilt assumes gravity alignment at rest. Linear ramp integration is a sensitivity estimate.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Diagnostic outputs include INVALID estimates. Second route inferred from UWB. No Pi deployment. Pull blocked by FETCH_HEAD permissions. Preserved 132 unrelated staged files. No commit or push.
- **Next steps:** Compare on independent runs with surveyed heading, fixed orientation and controlled turns.

### 2026-12-15 - Isolate gravity and ZUPT steps and test a per-observation limit
- **Record ID:** maa-2026-12-15-stop-xy
- **Source:** Codex, 2026-12-15. Demo1 001718 and 002825, same headings (0 and inferred -90 degrees), windows and NHC limit as maa-2026-12-15-nhc-xy.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Traced individual ESKF corrections at peak samples. Added inertial.limit_stop_xy, counters, velocity delay and peak displacement diagnostics, tests and replay instructions in fusion/uwb_ins/README.md.
- **Decisions:**
  - **Decision:** Test a 0.30 m XY limit separately on gravity and ZUPT by scaling each full gain after gating, including the Joseph update. **Alternatives considered:** ZUPT alone still produced 1.812 / 1.154 m peak steps. Repeated gravity updates reuse overlapping observations. **Reason:** Both corrections can contribute significantly at the same timestamp. Keep off by default because speed convergence slows and one-second peaks remain high.
- **Results / measurements:**
  - **Observed:** Baseline gravity and ZUPT XY increments at 98.856 s were (-1.402,-0.710) and (-1.325,-0.323) m. At 182.736 s they were (0.417,0.125) and (-0.786,1.543) m. Adjacent peak steps changed from 2.8624 / 1.6860 to 0.5916 / 0.5851 m. Whole-run peak displacement over 100 ms changed from 2.8624 / 1.6860 to 0.6053 / 0.5789 m. At one second 2.8823 / 1.6787 became 2.8389 / 1.6593 m. Includes real movement.
  - **Observed:** Stop RMSE 0.5328 / 0.6267 to 0.5494 / 0.6213 m. Moving UWB disagreement 0.7214 / 0.6573 to 0.7284 / 0.6560 m. Maximum time from gravity acceptance to first estimated speed below 0.04 m/s increased from zero to 1.03 / 0.52 s. All 18 reached that threshold within two seconds.
  - **Simulation:** Targeted 18/18, ZUPT/ZARU 48/48 and tools 7/7 passed. Fusion discovery during development passed 179/180. Existing test_replay_runs_and_reports saw 3 grid drops instead of 0.
  - **Theoretical expectations:** Residual-dependent gain gives approximate covariance. Per-observation limits are not trajectory error bounds.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Includes INVALID diagnostics and UWB-derived second route. No Pi deployment. FETCH_HEAD access denied on pull, preserved 132 unrelated staged files, no commit or push.
- **Next steps:** Trace pre-stop velocity and tilt error during motion before retuning recovery. Check independent short stops and immediate restarts.

### 2026-12-15 - Limit NHC correction magnitude in experimental IMU-only replay
- **Record ID:** maa-2026-12-15-nhc-xy
- **Source:** Codex, 2026-12-15. Demo1 001718 and 002825 with initial yaw 0 and -90 degrees as in maa-2026-12-15-leg-heading.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added optional inertial.limit_nhc_xy for IMU-only S3_stop_recovery, CLI diagnostics, synthetic regression tests and reproduction commands in fusion/uwb_ins/README.md. Added full gain scaling to the ESKF after gating and before Joseph covariance propagation.
- **Decisions:**
  - **Decision:** Scale the entire NHC gain when a direct XY correction exceeds 0.20 m. **Alternatives considered:** Limit only XY rows, or limit predicted correction RMS at 0.10 m. **Reason:** These alternatives increased 002825 moving UWB disagreement to 0.8448 and 0.8014 m. Separate replays confirmed the variant labels after a mix-up in initial parallel trials. Keep off by default given the small dataset and peak regression.
- **Results / measurements:**
  - **Observed:** IMU diagnostic replay including INVALID estimates. 001718 limited 2/146 accepted updates, unchanged at displayed precision (stop RMSE 0.5328 m, moving UWB RMS 0.7214 m, peak step 2.8624 m). 002825 limited 8/115. Stop RMSE 0.6699 to 0.6267 m, moving UWB RMS 0.6968 to 0.6573 m, return radius 0.980 to 0.895 m, peak step 1.6686 to 1.6860 m. Both peaks coincided with stop gravity counter increments at 98.856 and 182.736 s.
  - **Simulation:** Fusion discovery during development passed 177/178. Existing test_replay_runs_and_reports saw 3 grid drops instead of 0. Final gain tests and Demo1 tests passed 15/15, NHC 31/31, hybrid 12/12 and tools 7/7.
  - **Theoretical expectations:** Residual-dependent gain makes covariance approximate. No bound on accumulated displacement or other measurement updates.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Second heading and grid inferred using these recordings. No independent ground truth or Pi test. Pull blocked by FETCH_HEAD permissions, preserved 132 unrelated staged files. No commit or push.
- **Next steps:** Separate direct stop gravity and ZUPT contributions at the peak samples. Validate on new runs with measured heading before promotion.

### 2026-12-15 - Test initial heading and NHC on two Demo1 legs
- **Record ID:** maa-2026-12-15-leg-heading
- **Source:** Codex, 2026-12-15. Local Demo1 inputs.jsonl, outputs.jsonl and session.json. Follow-up to maa-2026-12-15-motion-legs.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added fusion/uwb_ins/demo1_legs.py for per-second IMU projections, raw gyro and full-scale counts, cloned pre-leg state and NHC comparison. Added --yaw-deg and four XY rotation scores to demo1_motion.py. Commands in README.
- **Decisions:**
  - **Decision:** Test a different initial yaw offline only. **Alternatives considered:** Change the global sensor transform or disable NHC. **Reason:** Both recordings start with manual zero yaw but the best quarter turns differ. Physical mounting and initial orientation were not independently recorded. UWB is used only to evaluate and select hypotheses.
- **Results / measurements:**
  - **Observed:** For 001718, 0 degrees gives 0.5328 m stop RMSE and rotating XY -90 gives 2.594 m. For 002825, rerunning S3_stop_recovery with -90 degrees instead of 0 gives 1.8547 -> 0.6699 m stop RMSE and 1.8790 -> 0.6968 m moving UWB RMS. Return radius unchanged at 0.980 m. X displacement on legs 5-6 and 7-8 changes from -2.390 to +0.299 m and +0.971 to -2.933 m against inferred +1.2 and -3 m. Retrospective smoothing worsens the second moving score to 0.7076 m.
  - **Observed:** At recorded yaw, 100-114 s displacement X with/without NHC -2.392/-2.047 m, 174-184 s +0.979/+0.979 m. NHC direct X increments summed to -1.063 m during 108-109 s. Wrong sign already visible by 177 s before four positive Z full-scale samples at 177.36-179.29 s. Z projection alone does not measure gravity leakage.
  - **Simulation:** Fusion discovery during development passed 173/174. Existing test_replay_runs_and_reports expected 0 grid drops and got 3. Final targeted demo1_motion and stop_recovery tests passed 13/13 including two new cases. Worklog tool tests passed 7/7.
  - **Theoretical expectations:** A rotation about the start preserves radial closure and cannot reduce accumulated error magnitude at the origin. Nearest 90-degree heading error cannot distinguish quarter turns.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Diagnostic outputs include INVALID estimates. Grid targets inferred from UWB for 002825. No independent validation, live change or Pi deployment. Pull blocked by FETCH_HEAD permissions. Preserved 132 unrelated staged files. No commit or push.
- **Next steps:** Record physical forward axis and arena heading before each run. Repeat measured straight legs with two different initial headings and investigate the remaining turning error.

### 2026-12-15 - IMU leg errors and retrospective Demo1 motion reconstruction
- **Record ID:** maa-2026-12-15-motion-legs
- **Source:** Codex, 2026-12-15. Local 001718 and 002825 recordings, follow-up to maa-2026-12-15-stop-gravity.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added fusion/uwb_ins/demo1_motion.py and fusion/tests/test_demo1_motion.py. Replay sorted IMU events with S3_stop_recovery, zero initial XY and yaw. Compare sensor-time positions with logged UWB tag outputs only after estimation. Run python -m fusion.uwb_ins.demo1_motion fusion/data/sessions/Demo1_r1_20261215_002825 and repeat with 001718.
- **Decisions:**
  - **Decision:** Difference consecutive stop errors to isolate leg displacement errors. **Alternatives considered:** Score only return to origin. **Reason:** Opposite X errors cancel.
  - **Decision:** Keep quadratic redistribution of the recovery step offline only. **Alternatives considered:** Disable NHC or increase acceleration uncertainty during disturbances. **Reason:** These trials did not improve both runs. Redistribution needs a future recovery and cannot correct a wrong endpoint.
- **Results / measurements:**
  - **Observed:** Six supplied and ten inferred stop medians give XY RMSE 0.5328 / 1.8547 m before and after. Moving IMU vs UWB RMS 0.7214 -> 0.4228 m on 211 samples and 1.8790 -> 1.8052 m on 249 samples. Maximum adjacent XY step 2.8624 -> 0.3730 and 1.6686 -> 0.8796 m. Second run legs 5 to 6 and 7 to 8 had X displacement errors -3.590 and +3.971 m. Separate 252-259 s return median (-0.970, -0.139) m, radial error 0.980 m.
  - **Simulation:** python -m unittest fusion.tests.test_demo1_motion fusion.tests.test_stop_recovery passed 11 tests.
  - **Theoretical expectations:** Constant acceleration error gives quadratic position error. A recovery step can include real movement and filter corrections. Only short continuous segments with an earlier rest are reconstructed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Includes INVALID diagnostics. UWB tag positions and snapped route 002825 are proxies. No live change, Pi deployment or hardware test. Pull blocked by FETCH_HEAD access. Preserved 132 unrelated staged files. Guard reports four existing large files. No commit or push.
- **Next steps:** Repeat surveyed straight motions with fixed board orientation, then after a 180 degree turn. Check acceleration projection, tilt and NHC innovations.

### 2026-12-15 - Stop gravity constraint for experimental S3
- **Record ID:** maa-2026-12-15-stop-gravity
- **Source:** Codex, 2026-12-15. Follow-up to maa-2026-12-15-stationary-yaw. Local Demo1 001718 / 002825, same windows and proxies as maa-2026-12-15-demo1-imu-stop-replay.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added stop_gravity_model and one gated recovery update in raptor/IMU/algorithms/hybrid_ins/navigator.py. Added tests for the Jacobian, covariance, activation, cruise and external corrections in fusion/tests/test_stop_recovery.py. Documented assumptions in fusion/uwb_ins/README.md.
- **Decisions:**
  - **Decision:** Use the mean horizontal specific force at a recovery stop to correct tilt and residual bias through the ESKF. Add correlated segment uncertainty before ZUPT using a tilt ramp and a velocity ramp. **Alternatives considered:** Gravity observation alone, higher tilt noise during motion, retrospective correction with future samples. **Reason:** The observation alone at sigma 0.02 m/s^2 barely changed RMSE (4.03 / 4.82 m), higher motion noise worsened run 1, and live processing requires past samples only. Trial scales 1 degree, 1 m/s horizontal and 0.3 m/s vertical were selected on these recordings. With 0.6 m/s horizontal the prototype scored 0.53 / 1.94 m.
  - **Decision:** Clear the rest reference after accepted external updates and retain the experimental switch. **Alternatives considered:** Apply the same covariance increment to externally corrected segments. **Reason:** Their accumulated error is no longer described by an unaided ramp.
- **Results / measurements:**
  - **Observed:** Offline replay_inputs with S3 stop_recovery. Stop XY median RMSE including diagnostic IMU outputs changed from 4.033 / 4.831 to 0.533 / 1.855 m. Heading distance from nearest 90 degrees 2.11 / 5.62 to 2.25 / 5.47 degrees. First P1 accepted ZUPT at 98.87 s. IMU gravity updates accepted 6 / 12, rejected 0 / 0. Mean horizontal residual evaluated on the same window before and after injection 0.0754 -> 0.0010 and 0.0766 -> 0.0010 m/s^2. This is an internal consistency check. No PSD violations. Fused gravity updates 0 / 0, unchanged XY RMSE 0.0813 / 0.1693 m and 14 / 22 resets. Max adjacent IMU position jumps 2.86 / 1.67 m. Separate sondeneme1 peak radius increased 6.37 -> 8.10 m without reference truth.
  - **Simulation:** Eight stop recovery tests passed, 12 hybrid, 31 NHC and 7 worklog tests passed. Fusion discovery 170/171 passed. Existing test_replay_runs_and_reports expected 0 grid drops and found 3.
  - **Theoretical expectations:** Force residual can reflect tilt, bias or real motion. The assumption of a linear ramp is approximate and the gravity window overlaps propagation samples.
  - **Unverified imported claims:** None.
- **Problems / open questions:** No continuous ground truth, second-run targets inferred from UWB, second-run worst stop 3.22 m. No Pi deployment or new hardware tests. Pull blocked by FETCH_HEAD permissions, preserved 132 unrelated staged files, no commit or push. Guard flags four existing large local files.
- **Next steps:** Independently measure new stops, maximum jumps, cruise after bumps, false stops and in-motion accuracy before promotion.

### 2026-12-15 - Limit direct heading corrections in experimental S3 stationary updates
- **Record ID:** maa-2026-12-15-stationary-yaw
- **Source:** Codex, 2026-12-15. Local Demo1 recordings 001718 and 002825. Follow-up to maa-2026-12-15-s3-early-stop, same stop windows, targets and metric definitions as maa-2026-12-15-demo1-imu-stop-replay.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Traced wrapped yaw changes across each error-state injection. Compared no constraint, ZUPT only, and ZUPT plus ZARU. Added per-update tilt_only in raptor/IMU/algorithms/zupt_zaru_ins/eskf.py, used for stationary updates and retries in the paired navigator only when enabled by hybrid_ins/navigator.py for S3_stop_recovery. Added covariance and turn/recovery regressions. Kept the default estimator unchanged.
- **Decisions:**
  - **Decision:** Treat the global vertical rotation as a Schmidt consider state for both stationary updates, using the constrained gain for state and Joseph covariance. **Alternatives considered:** Keep full gain or constrain only ZUPT. **Reason:** From 98.56 to 120 s in 001718 the original ZUPT injections alone changed IMU yaw by +16.95 degrees. With ZUPT-only protection ZARU contributed +4.77 degrees from 30 to 360 s and stop heading deviations averaged 5.70 / 6.91 degrees. Neither stationary observation measures absolute heading. Preserve tilt, bias, gyro propagation, NHC and external updates.
  - **Decision:** Keep this opt-in. **Alternatives considered:** Promote the new mode to default. **Reason:** Second-run IMU position RMSE and fused resets increased. No independent heading survey.
- **Results / measurements:**
  - **Observed:** Offline replay_inputs using the S3 stop_recovery GUI selection. Mean absolute deviation of stop circular mean from the nearest 90 degrees, old experimental -> new, IMU 23.147 -> 2.111 / 6.031 -> 5.621 degrees, fused 4.506 -> 2.663 / 7.647 -> 6.431 degrees. IMU XY stop RMSE 4.705 -> 4.033 / 4.714 -> 4.831 m. Fused XY RMSE 0.08136 -> 0.08132 / 0.17008 -> 0.16926 m. Fused resets 16 -> 14 / 20 -> 22. First P1 acceptance unchanged at 99.779 s, 1.18 s after detection. No PSD violations in either engine. Diagnostic INVALID estimates included, run 2 grid inferred from UWB. Separate sondeneme1 peak distance from origin 6.50 -> 6.37 m, final heading 60.04 -> 77.08 degrees, no truth to rank them. No new hardware tests.
  - **Simulation:** Four ideal consecutive 90-degree turns at 60 degrees/s with 4 s rests returned to initial heading (<0.1 degree error). IMU unittest discovery test_zupt*.py 48/48, test_hybrid_ins.py 12/12, test_nhc*.py 31/31. Worklog tools 7/7. Fusion discovery 168/169 passed. Existing test_replay_runs_and_reports expected zero grid drops, observed 3 as before.
  - **Theoretical expectations:** Suppressing a global vertical attitude increment can leave small Euler yaw changes when tilted. This does not supply an absolute heading reference.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Git pull blocked by FETCH_HEAD permissions. Preserved 132 unrelated staged UWB files. No commit, push or Pi deployment. Existing oversized local files remain outside the work scope.
- **Next steps:** Compare against surveyed headings and evaluate residual horizontal acceleration after gravity compensation during stops, especially in 002825.

### 2026-12-15 - Experimental early S3 ZUPT after a disturbed move
- **Record ID:** maa-2026-12-15-s3-early-stop
- **Source:** Codex, 2026-12-15. Follow-up to maa-2026-12-15-demo1-imu-stop-replay using the same local recordings and scoring windows.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added opt-in S3_stop_recovery to fusion/uwb_ins/inertial.py, gui_core.py and fusion/estimator_ui.py, plus s3_recovery in raptor/IMU/algorithms/hybrid_ins. Added fusion/tests/test_stop_recovery.py and replay instructions. The current S3 default, base detector, NHC, ZARU, UWB measurement logic and hardware settings are unchanged.
- **Decisions:**
  - **Decision:** After two moving samples with force norm deviations >= 1 m/s^2 within 100 ms, require 0.30 s of detector rest and residual horizontal acceleration >= 0.03 m/s^2 or vertical speed > 0.10 m/s within 3 s. Permit the ordinary gated ESKF update and recovery. **Alternatives considered:** Shorten or remove the speed veto unconditionally, or force velocity to zero. **Reason:** Preserve the existing guard on smooth cruises and require evidence of a mismatch on a level floor. This empirical rule cannot establish zero velocity from IMU alone.
  - **Decision:** Expose an experimental S3 choice for both engines and retain the existing default. **Alternatives considered:** Replace the default immediately. **Reason:** Heading worsened in some windows and held-out ground truth is unavailable.
- **Results / measurements:**
  - **Observed:** Browser runtime replay_inputs with an imu_estimator control before session_begin selected both engines. Demo1 001718 / 002825 IMU-only stop XY RMSE 18.43 -> 4.70 m / 13.07 -> 4.71 m. First P1 detector rest 98.599 s to first accepted ZUPT 99.779 s (1.18 vs 14.23 s). Mean distance to nearest 90 degrees 15.72 -> 23.15 degrees / 7.51 -> 6.03 degrees. Fused RMSE 0.0806 -> 0.0814 m / 0.1822 -> 0.1701 m. Fused heading proxy 4.58 -> 4.51 / 5.99 -> 7.65 degrees. Position resets 16 -> 16 / 43 -> 20. Second-run targets inferred from UWB. Includes INVALID IMU diagnostics. Same-session development results, no new hardware measurements. Separate sondeneme1 replay peak IMU distance from origin 97.63 -> 6.50 m, no position truth.
  - **Simulation:** All 5 new tests passed, including smooth forward travel for 5.2 s, transient motion/gap rejection, single spike rejection and gated recovery. python -m unittest discover -s fusion/tests -t . passed 167/168. Existing test_replay_runs_and_reports again expected 0 grid drops and found 3 on 001718. Hybrid 12/12, NHC 31/31 and worklog tools 7/7 passed.
  - **Theoretical expectations:** Rough motion followed by steady travel can mimic a stop. The 10 s fallback still applies in ambiguous cases.
  - **Unverified imported claims:** None.
- **Problems / open questions:** No Pi deployment. Saturation handling unchanged. Git pull failed on FETCH_HEAD permissions, 132 unrelated staged files preserved, no commit or push. Worklog guard flags four existing local files over 50 MB.
- **Next steps:** Compare both modes on new measured straight cruises, bumps followed by continued travel, turns and stops. Investigate yaw correction during ZUPT before considering a default change.

### 2026-12-15 - Demo1 IMU drift, delayed stops and gyro saturation
- **Record ID:** maa-2026-12-15-demo1-imu-stop-replay
- **Source:** Codex, 2026-12-15. Local fusion/data/sessions/Demo1_r1_20261215_001718 and 002825. Follows maa-2026-12-14-fused-guard-release-gaps. Both local ZIP archives match their extracted files byte for byte. Session names and sizes match the supplied copies (4536014 and 2853703 bytes). DNS prevented independent attachment hash verification.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Compared recorded MPU6500, UWB and S3 nhc_zupt_zaru outputs. Replayed timestamp-ordered inputs through UwbInsEngine with profile B, manual zero start, 10 ms period, 11 ms reorder hold, zero UWB latency. Tested alternative guard durations and NHC in memory only. No production edits, deployment or new hardware run.
- **Decisions:**
  - **Decision:** Investigate stop recovery and saturation reporting first. **Alternatives considered:** Replace the IMU, turn off NHC, or shorten the guard globally. **Reason:** Residual acceleration and a delayed velocity correction explain substantial drift. Removing NHC alone did not help. Shorter holds can worsen heading and cause false stops at constant velocity.
  - **Decision:** Score stationary windows only. **Alternatives considered:** Round the full path or score against fused positions. **Reason:** No time-stamped truth was recorded. The second run uses UWB-derived grid proxies and is unsuitable for independent accuracy claims.
- **Results / measurements:**
  - **Observed:** Equal-weight XY RMSE of window medians including diagnostic INVALID estimates. Run 1 windows in seconds from session start: 120-145, 161-181, 203-211, 235-256, 281-312, 330-360. User targets in metres: (0.6,0.6), (1.2,0.6), (0.6,-0.6), (-1.8,-0.6), (-3,0.6), (-2.4,0). UWB 0.126 m, fused 0.081 m, IMU 18.43 m. Excluded the extra stop after P6. P5 errors were 0.284 m UWB and 0.153 m fused. Run 2 windows: 43-50, 55-59, 64-71, 79-89, 94-101, 123-145, 166-174, 183-184.8, 201-222, 239-243. Nearest 0.6 m grid points from UWB medians: (0,0) x3, (0,-0.6) x2, (1.2,1.2), (1.8,0), (-1.2,-1.2), (-2.4,-1.2), (-1.2,-1.2). Approximate RMSE 0.146 / 0.182 / 13.07 m respectively. Mean absolute distance of circular mean heading to nearest 90 degrees, IMU vs fused: 15.72 vs 4.58 degrees, 7.51 vs 5.99 degrees. These are diagnostics, not surveyed heading errors.
  - **Observed:** At P1 the detector indicated rest at 98.599 s, speed 0.87 m/s and position error 2.81 m. First subsequent ZUPT acceptance at 112.829 s after 131 guard skips and 10 rejections, error 27.67 m. UWB median (0.568,0.567) m. The 0.2 m/s guard uses 3D speed. A detector interruption restarted the 10 s wait. In run 2 at 42 s, horizontal speed ~0.18 m/s plus ~0.18 m/s vertical crossed the guard. Run 2 gyro Z reached the positive rail for 11 samples from 250.691 s. Both engines reported halted from 250.753 s through end, including 19 fused VALID records. Raw acceleration hit a rail on 10 / 9 samples. The SI-only engine omits raw counts so +32767 at 1.99994 g misses the 2 g check.
  - **Simulation:** Offline replay matched all recorded IMU and fused XY values with motion diagnostics (6816 / 4098 per engine). IMU RMSE at 1 s guard 5.15 / 5.38 m, at 0 s 4.19 / 4.38 m. With 1 s the fused reset count changed 16 to 15 and 43 to 21. Fused XY RMSE 0.081 / 0.170 m. Disabling NHC alone gave ~18.8 / 23.1 m IMU RMSE. No new synthetic data.
  - **Offline exploratory calculation:** Manually selected motion intervals (s) 90.6-98.6, 148-153.5, 182.4-190.5, 212.1-220.3, 257.4-264 plus 268.1-269.3, 313-317.4 and 39.2-42, 50.5-53.8, 59.6-62.9, 72-77.5, 89.8-92.4, 101.1-110.9, 145.9-152, 174.8-182.5, 184.9-188.8, 222.4-227.2. Integrated gyro from 50 ms before each interval using preceding rest bias, rotated B-corrected acceleration, subtracted interpolated pre/post rest specific force, removed linear velocity drift to enforce zero end speed, accumulated XY. Rest averages from start minus 1.2 to minus 0.15 s and end plus 0.1 to plus 1.1 s. No UWB or grid corrections. RMSE 0.457 / 1.933 m, shifting all interval ends by +/-0.1 s gave 0.447-0.473 / 1.925-1.942 m. Uses future data and manual boundaries.
  - **Theoretical expectations:** P1 residual horizontal acceleration ~0.12 m/s^2 during rest is consistent with ~0.7 degree gravity projection error or equivalent bias. Cause not uniquely identifiable.
  - **Unverified imported claims:** User-supplied grid and intended headings, no independent pose survey.
  - **Validation:** python -m unittest discover -s fusion/tests -t . ran 163 tests. 162 passed. RecordedSessionTest.test_replay_runs_and_reports picks the first session and expects zero grid drops. ImuTimeGrid dropped 3 at 30.2554, 30.3363 and 30.3578 s in 001718, before the first movement. Run 002825 had one at 30.2374 s. All 7 tools tests passed. Scoped git diff --check passed. The worklog guard flagged four pre-existing local files above 50 MB. Existing UWB staging (132 files) and read-only Git metadata prevented commit and push.
- **Problems / open questions:** No continuous truth or measured tag offset. Git pull failed on FETCH_HEAD permissions. Unrelated staged UWB artifacts preserved.
- **Next steps:** Detect clipped raw counts and propagate halt status. Compare confirmed-stop updates, gravity alignment and short buffered motion reconstruction against held-out stops, steady travel and rotations. Keep UWB independent of IMU-only estimation.

### 2026-12-14 - Fused vs IMU-only divergence with UWB off: S3 speed-guard release blocked by IMU timestamp gaps
- **Record ID:** maa-2026-12-14-fused-guard-release-gaps
- **Source:** Claude Code; user request; work date 2026-12-14. Follows maa-2026-12-14-default-zupt-zaru-startup-norm (kept unchanged).
- **Requirements:** Unverified - Proposal Report mapping pending.
- **Problem:** Live, `S3_nhc_zupt_zaru`, UWB fusion switch off: IMU-only (-1.33, 1.40) m sigma 0.12 m; fused (3.84, 149.13) m sigma 12.96 m, mean NIS 465.89, INVALID.
- **What I did:** Compared the two paths: `gui_core` builds both engines with the same config except `mode`, same profile, period, start, detector, startup norm, NHC/ZUPT/ZARU, covariance and gates; with the switch off the fused engine gets no UWB events. Replay of `sondeneme1_r1_20261214_211125` through the live core with UWB off from the start: both engines bit-identical (same x, y, ZUPT/ZARU/NHC counts, g_ref 9.8955). NIS is computed only from UWB innovations (`filter.py` nis_window), so 465.89 shows the fused filter had UWB updates earlier in that experiment; the value stays frozen after switch-off. Fix: `StationaryDetector.rest_duration_s` (`raptor/IMU/algorithms/zupt_zaru_ins/detector.py`, classification unchanged) and the S3 speed-guard release in `raptor/IMU/algorithms/nhc_ins/navigator.py` uses it instead of `stationary_duration_s`. Thresholds (0.2 m/s, 10 s), NIS gating and UWB handling unchanged. Test: `StartupNormReferenceTest.test_speed_guard_releases_despite_imu_timestamp_gaps`.
- **Root cause:** When a stop begins with |v| above the 0.2 m/s S3 speed guard (here left by earlier UWB updates in the fused filter), ZUPT is held until 10 s of continuous rest. On the Pi, single missed IMU samples (`sondeneme1`: 156 intervals > 15 ms in 238 s; rest 140-160 s: 149.8, 150.0, 154.0 s) reset the detector window (`reset_on_gap`), which restarted `stationary_duration_s`; the release never fired, so the velocity error stayed uncorrected and the fused position ran away. IMU-only, without the UWB-induced velocity error, stopped below the guard and kept its ZUPTs.
- **Results / measurements:**
  - **Measured hardware results:** None new; recorded inputs replayed offline, raw data unchanged.
  - **Simulation / replay:** Live core, `sondeneme1`, UWB on then switched off at 82 s. At 154 s (rest): before, fused v 0.56 m/s, sigma 2.38 m, 7.1 m from IMU-only, ZUPT 550 vs 775; after, fused v 0.00 m/s, sigma 0.83 m, 0.6 m from IMU-only. Over 240 s the fused peak |p| fell from 111.9 m to 98.2 m; the rest is shared with IMU-only (both run away during the 200-215 s fast motion while the 10 s guard hold lasts; unchanged design). UWB off from the start: engines still identical. Synthetic regression (rest at 100 Hz, one missed sample per 3 s, injected 0.3 m/s): speed < 0.02 m/s after 25 s; without the fix it stays 0.2999 m/s (test fails). Tests: `fusion.tests` live_diagnostic_path, uwb_ins, gui_diagnostic, live_ui (48 OK); `raptor/IMU/tests` zupt_zaru_detector, nhc_ins, nhc_s32, hybrid_ins, zupt_zaru_pipeline (72 OK).
  - **Theoretical expectations:** A missed sample shows no motion; motion during the window refill fails a test when the window is full and ends the rest, so the release cannot follow real motion.
  - **Unverified imported claims:** None.
- **Decisions:** **Decision:** Measure the guard release from the rest start that gap resets do not interrupt. **Alternatives considered:** Disable `reset_on_gap`; shorten the 10 s release; widen the guard; reset fused velocity on switch-off. **Reason:** The first three change detector or threshold behaviour for all estimators; the last edits state outside the ESKF.
- **Open issues:** Live run not reproduced from a recording (no session of it); not redeployed or hardware-tested. Mean NIS stays at the last UWB value after switch-off. S6 significance guard (`hybrid_ins/navigator.py` `_guard_reason`) still uses `stationary_duration_s` (not changed). Pi IMU timing gaps remain. Not committed (unrelated files staged).
- **Next steps:** Redeploy; repeat the live UWB-off test and record a session.

### 2026-12-14 - Default S3 NHC + ZUPT + ZARU with startup norm reference for the stationary detector
- **Record ID:** maa-2026-12-14-default-zupt-zaru-startup-norm
- **Source:** Claude Code; user request; work date 2026-12-14. Follows maa-2026-12-14-live-api-motion-diagnostics and maa-2026-12-14-deploy-live-diagnostics.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **Problem:** Live default `S3_nhc` disables ZUPT/ZARU (`motion.zupt.reason="disabled_by_mode"`); the robot at rest showed stationary=True 0 % and 40+ cm/s false speed.
- **What I did:** Default estimator is now `S3_nhc_zupt_zaru` (`fusion/uwb_ins/config.py` `InertialParams.algorithm`; `fusion/uwb_ins/gui_core.py` `DEFAULT = ('S3', 'nhc_zupt_zaru')`). For this algorithm only, `fusion/uwb_ins/inertial.py` (`STARTUP_NORM`) enables the existing S3.2 option `detector.norm_reference=startup`: the detector compares |f| against |mean f| of the at-rest INS startup window instead of 9.80665 m/s^2. Detector thresholds, ZUPT/ZARU noise, NIS gates, speed guard, ESKF structure and the other algorithms are unchanged; the GUI catalog label (`estimator_ui.RECOMMENDED`, "önerilen" S3 nhc) and `web/index.html` are unchanged. Regression tests: `fusion/tests/test_live_diagnostic_path.py::StartupNormReferenceTest` (2 tests); `test_uwb_ins.ConfigTest.test_defaults` expects the new default.
- **Root cause:** With profile B the calibrated specific-force norm at rest is 9.90 m/s^2 on the current robot (startup window of `Raw_test1_1_r1_20261214_205207`: 9.9014; `sondeneme1_r1_20261214_211125`: 9.8957; live /state 2026-12-14: `accel_norm_dev` 0.078). The `accel_norm_dev` entry test (0.042 m/s^2) and `motion_energy` (13.0) against the nominal 9.80665 therefore never pass, so even `S3_nhc_zupt_zaru` never declared STATIONARY (replay: `accel_norm_dev+motion_energy`, 0 ZUPT). Raw |a| of the 2026-12-14 recordings is 1.058 g versus 1.040 g on 2026-12-10, so profile B no longer matches the sensor's norm.
- **Results / measurements:**
  - **Measured hardware results:** None new; recorded raw inputs replayed offline (`mode=imu_only`, raw files unchanged, not added to Git).
  - **Simulation / replay:** `sondeneme1_r1_20261214_211125`, first 130 s only (60 s rest, three motion bursts with stops). Motion proxy from raw IMU (not ground truth): moving where |gyro - startup bias| > 1.5 deg/s or ||a| - mean| > 0.02 g within +-0.25 s. Before (`S3_nhc`): rest after 60 s stationary 0.0 %, rest speed median 1.788 m/s (max 3.575), |p| 39.5 m, 0 ZUPT/ZARU. After (`S3_nhc_zupt_zaru` + startup norm): stationary 92.0 %, rest speed median 0.006 m/s (max 0.488 just after a stop), |p| 2.34 m, 620 ZUPT / 62 ZARU accepted, 0 rejected; 0 ZUPT/ZARU on core-motion samples, 6 ZUPT / 1 ZARU within 0.25 s of a motion edge. To 160 s: every rest segment ends at 0.001-0.016 m/s; 10 ZUPT NIS rejections just after stops. Synthetic (`StartupNormReferenceTest`): calibrated |f| = 9.89 m/s^2 gives reference 9.890, ZUPT and ZARU accepted at rest; an injected 0.020 m/s velocity error falls to 0.006 m/s in 1 s (10 ZUPT updates; NHC alone does not observe forward velocity); 30 deg/s in-place yaw leaves STATIONARY at its first processed sample with no ZUPT/ZARU accepted. Without the fix the test fails (reference 9.80665). `python -m unittest fusion.tests.test_live_diagnostic_path fusion.tests.test_uwb_ins fusion.tests.test_estimator_ui fusion.tests.test_web fusion.tests.test_gui_diagnostic fusion.tests.test_live_ui`: 69 tests OK.
  - **Theoretical expectations:** A constant scale-factor residual of profile B shifts |f| at rest; with the robot flat the shift is nearly constant, so the startup reference removes it without widening thresholds. A constant linear acceleration with no rotation or vibration is indistinguishable from tilt for this detector (unchanged limitation).
  - **Unverified imported claims:** None.
- **Decisions:** **Decision:** Default `S3_nhc_zupt_zaru` with `norm_reference=startup` for that algorithm only; no threshold changes. **Alternatives considered:** Widening `accel_norm_dev` / `motion_energy`; re-running the profile B calibration; `startup` plus bounded reference adaptation (`reference_tau_s`); applying it to S2 too. **Reason:** The mismatch is a calibration offset, not noise; widening thresholds would admit motion. The startup window is already required at rest and is calibrated with the same profile. Adaptation was the option that added false stationary time on development seeds (nhc_ins.yaml note). S2 and the other estimators stay as they were by request.
- **Open issues:** No hardware validation on the Pi yet; the deployed backend still runs `S3_nhc` until redeployed. S2_zupt_zaru keeps the nominal reference and stays non-stationary on this robot. The S4/S5 fused fallback (`gui_core.FUSED_FALLBACK = 'S3_nhc'`) and `evaluate.py` default are unchanged. The synthetic fused ablation (uwb_ins README) previously reported 12 resets for S3+ZUPT/ZARU; not re-run. Profile B may need re-calibration for the 2026-12-14 sensor state. Not committed: unrelated files are already staged in the index (AGENTS.md Git rule).
- **Next steps:** Redeploy the backend, restart at rest (30 s startup), check `/state` motion: `stationary` true at rest, `norm_reference_m_s2` ~9.9, `zupt.reason` accepted/waiting_update_period, and false ZUPT/ZARU during motion and in-place turns.

### 2026-12-14 - Live page: IMU tab, UWB fusion switch label, browser-only reference points
- **Record ID:** maa-2026-12-14-fusion-ui-imu-tab-refpoints
- **Source:** Claude Code; user request; work date 2026-12-14. Follows maa-2026-12-10-fusion-ui-simplify.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Changed only `fusion/web/index.html` and its page tests (`fusion/tests/test_page.py`, `test_estimator_ui.py`, `test_web.py`). The main view now shows only the UWB and fusion readouts and map points. A new third tab, **IMU**, holds the IMU X/Y readout, the IMU estimator selector and the rest-confirmation buttons (moved from Gelişmiş), plus **IMU Konumunu Göster** (default off). When it is on, the IMU point and trail are drawn and the IMU readout moves back into the top row. The UWB switch is relabelled **UWB'yi Füzyonda Kullan**; it still sends `uwb_fusion` and does not touch the independent UWB position. Added reference points in the Görünüm box: enter X/Y in metres, add, edit, delete; drawn as a cross labelled R1..Rn. Removed the extra "hesabı değiştirir, çizimi değil" text (the info box keeps the explanation). No backend, estimator or fusion code changed; colours unchanged.
- **Decisions:** **Decision:** Reuse the existing drawing-only `vis.imu` flag for IMU Konumunu Göster and bump `VIS_KEY` to `raptor.fusion.gorunum.v2`. **Alternatives considered:** A separate flag; keeping v1. **Reason:** One flag already hides the point, trail and arrow; with v1, browsers that saved `imu: true` would not start with IMU hidden. Cost: other Görünüm choices reset once. **Decision:** Keep reference points in `localStorage` (`raptor.fusion.refs.v1`) only. **Alternatives considered:** Store them in the arena file or the session. **Reason:** The request says they must not affect the fusion; never sending them also keeps them out of recordings and the replay comparison.
- **Results / measurements:**
  - **Measured hardware results:** None; not run against the Pi.
  - **Simulation:** `python -m unittest discover -s fusion/tests -t .` from `MehmetAliAkinci/`: 160 tests OK (2 new page tests). Headless Chrome against `fusion_cli.py demo`: no page exceptions; IMU readout hidden at start and inside the IMU tab; checkbox on moves it before the fusion readout, off moves it back; reference add/edit/delete/invalid input and reload persistence work; reference actions sent no POST (the only POST was `/control` from the UWB switch); with the switch off the UWB readout kept updating.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Opening the IMU readout's detail popover from the IMU tab shows it under the top row, not next to the tab. In demo/review the "Senaryo"/"Kayıt Aç" button is visible, so IMU is the fourth visible button there; in live it is the third.
- **Next steps:** Check the page on the live station (reload the GUI) before the next hardware test.

### 2026-12-14 - Deploy current backend and leave live station running
- **Record ID:** maa-2026-12-14-deploy-live-diagnostics
- **Source:** Codex; authorized Pi deployment/restart; work date 2026-12-14. Follows maa-2026-12-14-live-api-motion-diagnostics.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Confirmed no active recording, backed up Pi configuration, stopped old process 3796, deployed current local backend code and restarted process 5199. Reconnected the existing PC GUI and restored S3/nhc, UWB fusion disabled and previous manual initialization. Left GUI running at http://127.0.0.1:8090/.
- **Decisions:** **Decision:** Replace code only, excluding configuration/data from the deployment archive. **Alternatives considered:** Reattach to old process or overwrite bundled configuration. **Reason:** User explicitly required current backend deployment and preservation of configuration/recordings.
- **Results / measurements:**
  - **Observed:** Backend hashes match local engine.py/filter.py/gui_core.py; deployment stamp 2026-12-14T13:08:32Z. All 23 backed-up configuration files are byte-identical after deployment; all three recording folders remain. Backup: ~/raptor/fusion_config_backup_20261214_diagnostics.tgz. Local /state reports new session 6fede9e6, connected/running, S3/nhc, diagnostics_contract=raptor.diagnostics/1 and motion.contract=raptor.motion/1 for IMU/fused. ZUPT reports disabled_by_mode; sigma 0.1437 m at inspection. Before/after responses and deployment hashes retained under .worklog-state/deploy-20261214-diagnostics/.
  - **Simulation:** None; no tests/evaluations run.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** This verifies deployment and live telemetry availability, not navigation accuracy or combined-mode hardware success. Existing startup control acknowledgement says 5 s although ESKF initialization uses 30 s; no development authorized or performed.
- **Next steps:** Leave live GUI running for operator use. No Git writes, commit or push.

### 2026-12-14 - Trace live missing diagnostics and expose stationary constraints
- **Record ID:** maa-2026-12-14-live-api-motion-diagnostics
- **Source:** Codex; work date 2026-12-14; authorized read-only localhost `/state`, local source/history and regression tests. Corrects/extends maa-2026-12-14-gui-invalid-diagnostics. No remote commands, deployment, restart or Git writes.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Traced engine -> GUI core -> station proxy/hub -> HTTP -> browser. The live INVALID messages omit both pose and diagnostic_pose, unlike patched local source. Station._attempt attaches to an existing FUSION process without deploying. Added a diagnostic contract marker and missing-backend notice, and exported existing stationary detector state/reasons/flags/statistics/thresholds, gyro gate, estimated XYZ velocity/speed, calibration profile/norm reference, sample time/step, ZUPT/ZARU per-sample outcomes and all-sample counters to IMU details. Preserved the earlier diagnostic coordinate fix, navigation thresholds, configuration and local data.
- **Decisions:**
  - **Decision:** Keep INVALID diagnostics separate from navigation and explicitly identify an older backend. **Alternatives considered:** Reconstruct missing coordinates in the PC proxy, relax covariance limits, or restart the Pi now. **Reason:** Coordinates are absent from the actual wire response; inference would be false evidence and remote changes require approval.
  - **Decision:** Export existing detector/update telemetry without changing calibration, timing, modes or algorithms. **Alternatives considered:** Force ZUPT or retune thresholds. **Reason:** S3/nhc and S6/s3_nhc intentionally disable ZUPT/ZARU; the present API cannot establish live rejection reasons for combined modes. Cumulative counters avoid missing constraint activations between GUI publications.
- **Results / measurements:**
  - **Observed:** Invoke-RestMethod http://127.0.0.1:8090/state returned session f857e91b, IMU input 100 Hz (later 100.05), running manual initialization, S3/nhc active, algorithm S3_nhc, position sigma 22.0863 m, fresh IMU/fused timestamps 1894.2583 s, pose=null, no diagnostic_pose/stale fields. UWB packets arrive around 4.98 Hz but all 4 anchors report SYNC_LOST; zero usable ranges. User's earlier S6/s3_nhc and 6.62 m observation differs in time, but both estimator selections map to S3_nhc. Source confirms g -> m/s^2 and deg/s -> rad/s conversion, time-grid mapping, profile B diagonal accelerometer calibration and 30 s startup gyro bias upstream of the detector. Legacy fusion imu/ekf parameter fields do not select these S3/S6 constraints. No evidence of a units/conversion defect found in this path; actual live detector statistics are unavailable.
  - **Simulation:** Targeted 7-test run passed. New raw-input test runs 35 s at 100 Hz with inverse profile-B acceleration and nonzero gyro bias through S3 NHC-only, S3 combined and S6 deterministic. Combined modes accept ZUPT/ZARU; NHC-only reports disabled. Injected covariance above 6.62 m yields INVALID while changed coordinates survive station HTTP /state and actual browser JavaScript functions, without navigation poses/trails. Nonquiet input and timestamp gap rejection also checked. Existing Node tests now cover the legacy missing-field response and motion rejection display. Full fusion regression: `python -m unittest discover -s fusion/tests -t . -q` passed 158 tests in 99.112 s; the extended HTTP-to-Node test also passed separately after its final addition. `git diff --check` passed. Worklog guard preserved historical records and reported only the existing large-file findings listed below.
  - **Theoretical expectations:** Without absolute UWB corrections, covariance can grow past the unchanged 1 m validity threshold; NHC leaves forward velocity unconstrained. IMU stationarity alone cannot distinguish constant velocity from rest.
  - **Unverified imported claims:** Earlier 9-test success is local regression evidence, not hardware acceptance; user-reported GUI 17.4 Hz was not independently measured here. Configured publication period is 0.05 s (20 Hz target), distinct from 100 Hz IMU input.
- **Problems / open questions:** Running Pi remains unchanged and cannot supply missing coordinates or motion telemetry. Hardware calibration/gating and post-deployment diagnostics still need verification. Worklog guard reports only four preserved pre-existing local artifacts above 50 MB (raw static CSV and three SEGGER installers/archives); no staging or deletion performed.
- **Next steps:** Obtain approval to deploy/restart after preserving any recording; verify diagnostics_contract and motion in live /state, then verify stationary combined-mode activation and diagnostic updates beyond the unchanged covariance limit. No hardware success claimed.

### 2026-12-14 - Show INVALID estimates as separate live GUI diagnostics
- **Record ID:** maa-2026-12-14-gui-invalid-diagnostics
- **Source:** Codex; work date 2026-12-14; owner report of a frozen map with continuous 100 Hz IMU input; local main `7fe7260`. Follows maa-2026-12-14-gui-uwb-ins-integration.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Updated `fusion/uwb_ins/gui_core.py`, `fusion/status.py` and `fusion/web/index.html`: preserve fresh finite INVALID coordinates in `details.diagnostic_pose`, keep `pose=null` / `NO_FIX` and `valid=false`, retain estimate timestamps in the session clock, draw red diagnostic markers, and keep navigation trails separate. Readouts/details/status show sigma, heading and reasons; stale/disconnected states remain distinct. Corrected startup text to 30 s, documented Pi `python3-numpy` and restart steps, and added targeted regressions. Checked for `sigm_yaw`: absent in fusion and the hybrid INS; `engine.py` uses `sigma_yaw` and is unchanged. Preserved thresholds, algorithms, configuration, datasets, recording and launch workflow.
- **Decisions:**
  - **Decision:** Add a diagnostic field alongside the existing NO_FIX message, never promote INVALID to a navigation pose. **Alternatives considered:** Reclassify as DEGRADED or discard coordinates. **Reason:** Preserve estimator validity while making ongoing unreliable estimates visible.
  - **Decision:** Use original estimate time and the same estimate messages for status rows. **Alternatives considered:** Stamp cached estimates with publication time or retain legacy status objects. **Reason:** Avoid false freshness and contradictory cards/details.
- **Results / measurements:**
  - **Observed:** Six tests in `python -m unittest fusion.tests.test_gui_diagnostic -v` pass (including Node page syntax/behavior, finite checks, stale timestamps, source independence and trail recovery). `python -m unittest fusion.tests.test_uwb_ins.GuiRuntimeTest -v` passed as part of the initial targeted invocation; two existing tests in `python -m unittest fusion.tests.test_live_ui.StatusTextTests fusion.tests.test_live_ui.TrailTests -v` pass. Initial diagnostic run exposed a non-finite heading wrap exception and Windows subprocess encoding issue; both corrected and the six diagnostic tests passed. No full regression, benchmark or evaluation was run.
  - **Repository checks:** `git diff --check` clean; historical LOG entries preserved (addition only). Worklog guard reports only four pre-existing local files over 50 MB (ALLAN raw CSV and three J-Link archives/installers), left untouched and unstaged.
  - **Simulation:** Only fabricated estimates and the existing runtime plumbing test; no new accuracy measurement.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** Owner-reported live freeze/100 Hz input not re-observed on hardware; the coordinate discard is confirmed by local source inspection.
- **Problems / open questions:** No Pi access or browser pixel/click check. Physical display remains unverified. Local arena configuration and datasets preserved. No Git writes, staging, commit or push, per owner instruction.
- **Next steps:** Finish any recording, stop the station with Ctrl+C, restart from `fusion` with `.\fusion_live.ps1`, reload the browser and initialize at rest for 30 s. Install `python3-numpy` on the Pi if missing. No further implementation planned in this task.

### 2026-12-14 - Live localization page connected to fusion/uwb_ins (merge of the GUI branch)
- **Record ID:** maa-2026-12-14-gui-uwb-ins-integration
- **Source:** Claude Code; owner brief of 2026-12-14 (main edee0ab, merge of `mehmetali/localization-gui-update` d202843 in progress). Builds on maa-2026-12-14-uwb-imu-eskf.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:**
  - Resolved the four documentation conflicts (CURRENT_STATE, HANDOFF, LOG, README) by keeping both sides; no LOG line removed.
  - Added `fusion/uwb_ins/gui_core.py`: `UwbInsCore`, a subclass of the browser runtime's `FusionCore` that keeps its reorder buffer, controls, recording, start flow and status, and replaces only the estimators: two `UwbInsEngine`s on the same inputs (IMU-only and fused), the existing UWB map for UWB-only. Pose messages `uwb`, `imu`, `fused` stay independent; `status_doc['imu_estimator']` follows `fusion/GUI_CONTRACT.md` (`raptor.imu_estimator/1`).
  - `ekf.engine` parameter (`planar` default, so old sessions replay unchanged; `fusion_cli.py live / station / record` set `uwb_ins`, `demo` keeps `planar`). `runtime.py` builds the core through `make_core`.
  - Station deploy (`fusion_live.ps1`): the Pi archive now carries `raptor/IMU` algorithms, calibration, acquisition, configs; it no longer carries local `fusion/analysis` outputs (archive 192 MB -> 2.2 MB) or `fusion/uwb_ins/results`.
  - `fusion/uwb_ins/scenarios.py`: UWB event times cast to int (numpy ints were rejected by the envelope check).
- **Decisions:**
  - **Decision:** subclass `FusionCore` instead of a new runtime. **Alternatives considered:** a separate web runtime for `fusion.uwb_ins`. **Reason:** anchor editing, map, recording, review and `fusion_live.ps1` keep working unchanged.
  - **Decision:** S4/S5 selections drive the IMU-only track only; the fused track then uses S3 NHC-only and the status text says so. **Alternatives considered:** refusing S4/S5. **Reason:** brief (S4/S5 IMU-only); they have no measurement interface. Pairs whose code is missing (torch, evaluation modules: not in the Pi bundle) are not listed as supported; an unsupported request is refused, never substituted.
- **Results / measurements:**
  - **Observed:** `python -m unittest discover -s fusion/tests -t .` 151 tests OK (92 s, PC), including `GuiRuntimeTest` (three valid sources, refusal of an unsupported pair, contract block accepted by `estimator_ui.view`). Station archive unpacked in an empty folder: `supported_pairs()` lists S1, S2, S3 (2), S6 (2); `params --set ekf.engine=uwb_ins` works. Pi not accessed.
  - **Simulation:** plumbing check only (synthetic dynamic H00 through the runtime): all three sources published; no accuracy evaluation run.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** the page start flow keeps its 5 s calibration text, but the reused IMU stages need 30 s at rest (the status shows `calibrating` until then); `demo` stays on the planar EKF; the merge is not committed (owner instruction).
- **Next steps:** commit the merge; physical deployment with `.\fusion_live.ps1` and the tests P1-P7 in `fusion/uwb_ins/README.md`.

### 2026-12-14 - UWB + IMU error-state fusion (fusion/uwb_ins) implemented and evaluated offline
- **Record ID:** maa-2026-12-14-uwb-imu-eskf
- **Source:** Claude Code; work date 2026-12-14; owner brief "RAPTOR — UWB + IMU Fusion" (main at 1ac4da2, after S0-S6).
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:**
  - Added `fusion/uwb_ins/` (new package beside the existing `fusion/` 0.2.0 planar EKF, which is unchanged): `config.py` (all parameters, units, sources), `inertial.py` (S1-S6 selector), `filter.py` (UWB measurement models, gating, anchor health, re-initialisation, consistency, future camera/VIO `external()` update), `engine.py` (reorder buffer, IMU time grid, status logic), `scenarios.py`, `evaluate.py`, `__main__.py` (replay, simulate, live, evaluate, params, pack, deploy-list), `live_smoke.py`, README; tests `fusion/tests/test_uwb_ins.py` (21).
  - Reused without change: the S6 `HybridNavigationPipeline` and its `apply_measurement` (Joseph update, gate, injection, reset), the S0 calibration front end, the existing `LocalizationEngine` (ranging stages, calibration profile, solvers, anchor checks), `ReorderBuffer`, the fusion sensor reader threads, the S1-S5 held-out trajectories and raw-stream generator, the UWB packet simulator.
  - Results: `fusion/uwb_ins/results/` (`summary.json`, `runs.csv`, `table.md`, `real_replay.md`).
- **Decisions:**
  - **Decision:** one ESKF = the selected IMU stage's own 15-state ESKF; UWB enters only through `apply_measurement`. **Alternatives considered:** extend the planar EKF of `fusion/ekf.py`; a second filter fed with the IMU-only output. **Reason:** brief (S3 NHC-only through the S6 interface); a filter fed with IMU-only output double-counts the IMU.
  - **Decision:** default `uwb.update=range` (direct per-anchor ranges); `position` (solver fix as 2-D update) kept selectable. **Alternatives considered:** position-level only (current `fusion/` design). **Reason:** same accuracy on clean data (dynamic RMSE 0.033 vs 0.032 m), much better under NLOS (0.039 vs 0.155 m) and anchor relocation (0.034 vs 0.232 m) and consistent there (NEES/2 0.84 / 0.74 vs 11.8 / 15.6); usable with 1-3 anchors.
  - **Decision:** anchor exclusion only when the state-independent solver residuals of the same packet (standardised, Baarda w-test, blame correlation <= 0.9) blame the same anchor and 3 anchors stay in use; otherwise repeated inconsistency triggers a horizontal re-initialisation. **Alternatives considered:** exclusion on filter innovations alone (first implementation). **Reason:** on the first implementation the state pulled by a mis-surveyed anchor made the filter exclude a correct anchor (anchor_mismatch H03 RMSE 0.985 m); the final rule gives 0.102 m median over 12.
  - **Decision:** horizontal covariance floor `uwb.bias_floor_m` = 0.03 m before each UWB update. **Alternatives considered:** white range noise only; shaping filter states per anchor. **Reason:** without it static NEES/2 was 4.25 (overconfident against constant per-anchor bias); with it 1.30 (static) and 0.82 (dynamic). The 0.03 m value equals the simulated bias bound and is an assumption, not an arena measurement.
  - **Decision:** IMU time grid in the engine (read time -> whole-period sensor time, lag/lead bounded by 0.75 period). **Alternatives considered:** relax the S0 `TimestampChecker`. **Reason:** S0-S6 stay unchanged; fusion recordings carry read times with about +-2 ms jitter that S0 rejects as `irregular`.
  - **Decision:** live and replay share one engine; `live` writes the start spec, config and the `session_begin` event first. **Alternatives considered:** reuse `fusion/runtime.py` and the browser page. **Reason:** the browser runtime is bound to the planar EKF messages; the reader threads are reused. Live -> replay identical records shown offline.
- **Results / measurements:**
  - **Observed:** `python -m unittest discover -s fusion/tests -t .` 137 tests OK (93.8 s, PC). Replays of the three recorded fusion sessions of 2026-12-10: all INVALID with `imu_startup_failed` (device moved inside the 30 s S0 window; every UWB range `SYNC_LOST`) - no real UWB+IMU result exists. IMUSTATICV1 (10 min static, local raw data) IMU-only through the engine: S3_nhc drifts 6142 m (status INVALID from 50.1 s), S3_nhc_zupt_zaru and S6_deterministic 0.006 m; PC latency 0.22 ms mean, 0.79 ms p99 per IMU sample. `live` with fake sensors (`fusion/uwb_ins/live_smoke.py`): started, VALID fused estimates, replay identical. Pi not accessed.
  - **Simulation:** `python -m fusion.uwb_ins evaluate --workers 4` (184.8 s; rerun on the final code 189.0 s with identical metrics; 12 held-out trajectories x 7 scenarios + 1 static 120 s; identical inputs per variant; 5 Hz UWB, 5 cm noise, +-3 cm per-anchor bias). Median tag RMSE m (UWB-only / IMU-only / fused range / fused position): static 0.064 / 45.2 / 0.041 / 0.038; dynamic 0.094 / 0.878 / 0.033 / 0.032; dropout 0.093 / 0.881 / 0.061 / 0.055; NLOS 0.386 / 0.976 / 0.039 / 0.155; anchor mismatch 0.147 / 0.848 / 0.102 / 0.124; anchor relocation 0.301 / 0.858 / 0.034 / 0.232; delay 0.094 / 0.860 / 0.030 / 0.029; 25 deg initial heading error 0.090 / 3.007 / 0.032 / 0.039 (heading converged in 4.7 s). NEES/2 fused range 0.68-1.30 except anchor mismatch 7.3. Fused range beats UWB-only on 79/85 paired cases. Inertial ablation (dynamic, fused range): S1 0.035, S2 0.047, S3 combined 0.037, S6 0.033 m. PC latency per UWB packet 0.8-1.4 ms mean (fused range; varies between runs).
  - **Theoretical expectations:** a permanently mis-surveyed anchor is not observable from consistent ranges when its error is geometrically indistinguishable; the filter can only stay near the UWB solution (observed NEES/2 7.3).
  - **Unverified imported claims:** None.
- **Problems / open questions:** no real UWB+IMU dataset (the 2026-12-10 sessions lack UWB and fail the S0 startup); `uwb.range_sigma_m` 0.06 m and `bias_floor_m` 0.03 m are not measured on the arena; tag lever arm, NHC lever arm and IMU mounting not measured; anchor-mismatch case overconfident; S3 NHC-only has no ZUPT, so long UWB outages at rest drift fast (S6 or S3 combined are selectable); S4/S5 are IMU-only (no measurement interface); Pi latency not measured; no browser page for `fusion.uwb_ins` (terminal status only); the new `live` session folders are not shown by `fusion_cli.py review`.
- **Next steps:** owner priority: GUI integration of `fusion/uwb_ins` into the existing map page, then Pi deployment and the physical test plan in `fusion/uwb_ins/README.md` (static, straight line, loop, dropout, NLOS, anchor move); measure lever arms and range sigma; then re-check the default estimator and the floor on that data.

### 2026-12-14 - Live localization page: S1-S6 selection, sensor state and backend contract
- **Record ID:** maa-2026-12-14-localization-gui-update
- **Source:** Claude Code (Duet cloud task); work date 2026-12-14; owner request "update the existing RAPTOR live localization interface" (main at 1ac4da2, S6 merged); branch `mehmetali/localization-gui-update`.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:**
  - Kept the existing page, map, colours, visibility boxes, arena panel, recording/review and `fusion_live.ps1` launch unchanged; extended them in place (no new GUI).
  - Added `fusion/estimator_ui.py`: S1-S6 catalog with modes and config paths (recommended S3 `nhc`), checks of the backend's `imu_estimator` status block (contract `raptor.imu_estimator/1`), the page view (`legacy` / `contract` / `invalid` / `unknown`), alerts, and the request check.
  - `fusion/web.py`: status carries `imu_estimator_view`; action `imu_estimator` forwarded only for selections the backend lists as supported; `GET /imu-estimators`. `fusion/station.py`: view when the Pi is not connected (`unknown`, nothing sent).
  - `fusion/web/index.html`: per readout heading (IMU, fused), page update rate (Hz), validity; state text for calibration, initialization, interruption, failure, disconnection, degraded operation; SİMÜLE label (red with an alert in live mode); "IMU kestirici" box with S1-S6 selector and Uygula.
  - Wrote `fusion/GUI_CONTRACT.md` (data contract and integration checklist for the separately developed fusion backend); 13 tests in `fusion/tests/test_estimator_ui.py` with explicitly labelled simulated backend blocks.
- **Decisions:**
  - **Decision:** the page sends an S1-S6 selection only when the backend reports it as supported; the current backend reports nothing, so the page names the algorithm that runs (`imu.algorithm`) and keeps Uygula disabled. **Alternatives considered:** send the selection anyway; map S1-S6 onto `tilt`/`strapdown`; run the S1-S6 code from the page server. **Reason:** the current core ignores unknown controls, so a sent selection would look applied while nothing changed; estimator changes are out of scope and belong to the backend work.
  - **Decision:** update rate measured on the page (pose messages per data second, last 2 s); sensor sample rates stay in Gelişmiş. **Alternatives considered:** a new backend rate field for every source. **Reason:** works with the current backend; `rate_hz` in the contract is optional.
  - **Decision:** recommended selection S3 `nhc`; S6 `s3_nhc` listed as the same computation behind the fusion interface. **Alternatives considered:** recommend S6 `s3_nhc`. **Reason:** owner request; LOG maa-2026-12-14-s6-hybrid.
- **Results / measurements:**
  - **Observed (tests, PC, no hardware):** `python -m unittest discover -s fusion/tests -t .` 129 tests OK (116 existing unchanged + 13 new). `node --check` on the page script: OK. Demo smoke run (`python fusion_cli.py demo --port 8392`, synthetic): page served, `/imu-estimators` lists S1-S6, status `synthetic: true`, view `legacy` (tilt), `imu_estimator` action refused with 400.
  - **Simulation:** none beyond the synthetic demo; no estimator ran for this task.
  - **Theoretical expectations:** None.
  - **Unverified imported claims:** None.
- **Problems / open questions:**
  - No browser test runner here (no Chrome or Playwright installed; not installed without approval): page behaviour checked by static tests and the HTTP smoke run only, not by clicks or pixels.
  - The backend side of the contract (status block, control handling, session record) is not implemented; until then S1-S6 cannot be selected live.
  - `raptor/IMU` suite not run (no file there changed). Not run on the Pi.
- **Next steps:**
  - Backend: implement GUI_CONTRACT.md section 5; then a browser check of the selector against a fake Pi.

### 2026-12-14 - S6 hybrid IMU-only INS implemented and evaluated
- **Record ID:** maa-2026-12-14-s6-hybrid
- **Source:** Claude Code (Duet cloud task); work date 2026-12-14; owner brief "RAPTOR — S6: Hybrid IMU Navigation" (main at 57cb77d); branch `mehmetali/imu-s6-hybrid`, not merged.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:**
  - Added `raptor/IMU/algorithms/hybrid_ins/` (config, navigator, learned components, fusion interface, CLI) on the unchanged S0-S3 code; configs `configs/ins/hybrid_ins.yaml` 0.1.0 and `configs/ins/hybrid_ins_s3_nhc.yaml`; `algorithms/hybrid/README.md` now points to it.
  - Wrote the acceptance criteria (`analysis/hybrid_evaluation/acceptance.py`, AC1-AC10) before any S6 run; added `analysis/hybrid_evaluation/` reusing the unified evaluation's raw streams, initialization and metrics; ran development once, froze the configuration, ran 24 fresh validation seeds once, the fault scenarios, PC latency and the previous held-out set for continuity.
  - Targeted mathematical review of reused components (NHC Jacobian by finite differences, injection composition, global-error covariance reset, information use); 12 unit tests in `tests/test_hybrid_ins.py`; report `results/hybrid_ins/report.md`; updated HANDOFF, CURRENT_STATE, README, IMU README and RESEARCH.
- **Decisions:**
  - **Decision:** S6 changes only constraint gating (ZUPT stop-consistency guard, ZARU on a gyro-only detector, NHC deferred only to an accepted ZUPT); all numerics are S3. **Alternatives considered:** new filter or new academic algorithm. **Reason:** brief forbids new algorithms; S3 gating reproduces S3 bit for bit, which preserves the S0-S3 baselines.
  - **Decision:** guard release 30 s (S3 used 10 s). **Alternatives considered:** release 10 s, ZARU on the combined detector, S3 speed guard. **Reason:** predeclared rule on the development partition (fewest false ZUPTs, then geometric-mean ATE vs S3 combined): 1206 vs 1809 false ZUPT updates, ratio 0.48 vs 0.58. Known cost: S2_06 4.61 m vs 0.32 m (S3 combined).
  - **Decision:** S3 stays the recommended estimator; UWB fusion core = S3 NHC-only behind the S6 interface. **Alternatives considered:** recommend S6 deterministic (best accuracy) or S3 combined. **Reason:** S6 failed predeclared AC6 (covariance consistency); S3 NHC-only is the only variant with no NEES/dof > 10 trajectory in any partition; no re-tuning after validation.
  - **Decision:** learned ablations skipped. **Alternatives considered:** install torch, retrain S5. **Reason:** S5 `model.npz` not in the repository and retraining forbidden; torch not installed and not installed without the owner's approval.
- **Results / measurements:**
  - **Simulation (validation, 24 fresh seeds 2027031900-2027031923):** median horizontal ATE S6 0.255 m, S3 NHC-only 0.501 m, S3 combined 0.682 m; paired geometric-mean ratio S6/S3 NHC 0.350 (22/24 wins), S6/S3 combined 0.425 (21/24); heading RMSE median 0.011 / 0.117 / 0.037 deg; false ZUPT updates 277 (4 trajectories) vs 1274 (7) for S3 combined; NEES/dof > 10: 5 / 0 / 6; static drift median 3.2 / 20.1 / 2.9 mm/s. AC1-AC5, AC7-AC10 pass; AC6 fails.
  - **Simulation (development, 31 cases; previous held-out, 12 seeds 2027011900-11, continuity only):** S6 median ATE 0.105 and 0.260 m vs S3 combined 0.413 and 1.132 m. S3 rows reproduce the unified evaluation (48 pairs, max ATE difference 4e-12 m).
  - **Observed (PC latency, serial, mean / p99 us per sample):** S3 NHC-only 157 / 384, S3 combined 174 / 502, S6 188 / 510. Not a Pi measurement.
  - **Observed (tests):** full suite once: 387 tests, 95 skipped (no torch / matplotlib here), 1 error in the existing S4 test `test_false_stop_breakdown_counts_conditions` (imports torch without a skip guard; not changed). 12 S6 tests pass. `python tools/worklog_guard.py check`: PASS.
  - **Theoretical expectations:** IMU-only data cannot separate rest from constant velocity; the guard only refuses ZUPTs that contradict the filter.
  - **Unverified imported claims:** None.
- **Problems / open questions:**
  - Synthetic only; one generator family; no raw recordings in this environment, so no real-recording regression; no Pi timing; learned ablations not run.
  - ZARU on the gyro gate assumes a rate below the S2 gyro thresholds is zero; a slower steady turn would be read as bias.
- **Next steps:**
  - UWB+IMU fusion on `FusionState` / `apply_measurement()` with the S3 NHC-only preset; re-test S6 deterministic with UWB-aided stop evidence and on robot sessions.

### 2026-12-14 - Unified S1-S5 evaluation completed (real-data fix, final run, documentation)
- **Record ID:** maa-2026-12-14-unified-s1-s5-complete
- **Source:** Claude Code; work date 2026-12-14; owner brief "RAPTOR — Unified S1–S5 Evaluation" (main at 97f4363). Continues maa-2026-12-14-unified-s1-s5-review (Codex run interrupted before the real-data part; its entry is kept unchanged).
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:**
  - Checked the Codex work in the working tree: S4 bundle in `raptor/IMU/models/rins_w/s42/` (SHA-256 e170233fe146f65f53acbe739450758467f63ebcecb539faeed16a3dd2b51b76 = `SHA256SUMS` = committed `results/rins_w/model_card.json`; Git-ignored); `tests/test_validate.py` fixture fix (`analysis/validate_dataset.py` unchanged); S4 `standard_covariance` sign fix with its finite-difference test.
  - Found the cause of the interrupted run: `RuntimeError: S1_strapdown: no navigation outputs` on GXVALN90; the shared S1 initializer rejects its startup window (`accel_std_exceeded`, `accel_deviation_exceeded`). Real-recording selection now takes, per axis, the first registered validation rotation whose startup window the S1 initializer accepts, decided before any method runs (GXVALN90 rejected, GXVALP90 used; recorded in `manifest.json`).
  - Resume fingerprint limited to computation sources (path-normalized; report rendering and entry point excluded); library versions and thread settings now written by code.
  - Ran the evaluation once from a fresh output; wrote `review.md` verification, `HANDOFF.md`, CURRENT_STATE, README, IMU README and RESEARCH (S6 proposal section).
- **Decisions:**
  - **Decision:** select real rotations by startup acceptance, not by error. **Alternatives considered:** skip methods on rejected recordings; force initialization. **Reason:** all methods must share one nominal initialization; forcing it would fabricate a stationary start.
  - **Decision:** keep S3 as the preferred IMU-only estimator without choosing between NHC-only and combined. **Alternatives considered:** switch to NHC-only (best median) or to a learned variant. **Reason:** combined wins 6 of 12 paired cases (x0.86) despite the worse median; no learned variant wins most paired cases against S3.
  - **Decision:** S6 proposal = S3 core with separately gated NHC / ZUPT / ZARU, learned modules advisory and opt-in, independent wheel / UWB observations for stop and slip; not implemented. **Alternatives considered:** S4 or S5 as core. **Reason:** evidence below.
- **Results / measurements:**
  - **Observed:** `python -m analysis.comparative_evaluation --workers 4` exit 0, 28 cases + benchmark; the 12 held-out results equal the interrupted run's checkpoints. Full suite once after the fixes: 375 tests OK (4 skipped: allantools not installed; 3 POSIX-signal recorder tests). `test_recover_interrupted` 15 of 15 isolated reruns pass.
  - **Simulation (12 fresh seeds 2027011900-2027011911, horizontal ATE median m):** S1 4.658, S2 4.050, S3 NHC-only 0.705, S3 combined 1.132, S4 heuristic 1.553, S4 learned 5.051, S5 fixed 1.009, S5 learned 0.903. Paired vs S3 NHC-only: S5 learned 3/12 (x1.99), S4 heuristic 4/12 (x2.44); S5 learned vs fixed 5/12 (x1.07); S4 learned vs heuristic 3/12 (x2.01); S3 combined vs NHC-only 6/12 (x0.86). Slip (5 cases): S4 heuristic 0.85, S3 NHC-only 1.06, S5 learned 3.39. Slow motion (3): S3 NHC-only 0.45, S5 learned 0.99. Constant velocity (3): S4 heuristic 0.63, S3 NHC-only 1.06, S5 learned 6.60. False ZUPT updates (fresh): S4 heuristic 12897, S2 1103, S3 combined 564, S4 learned 219. NEES-in-95 % median: S3 NHC-only 0.69, S5 learned 0.65, S4 heuristic 0.10, S2 0.09; no covariance-health failure. Development scenarios (separate; previously used for tuning): S3 combined 0.109 m median ATE.
  - **Observed (real recordings, no motion truth):** IMUSTATICV1 10 min endpoint: S3 combined 0.0056 m; S5 learned 3408 m; S4 learned 1.25e4 m. Hand rotations (GXVALP90, GYVALN90, GZVALN180): heading endpoints reported per method in the report.
  - **Observed (PC latency, serial, one thread, mean us per sample):** S1 246, S2 262, S3 NHC-only 288, S3 combined 257, S4 heuristic 2930, S4 learned 7033, S5 fixed 321, S5 learned 365.
  - **Theoretical expectations:** IMU-only data cannot separate a stop from constant velocity; classifier confidence does not remove that ambiguity.
  - **Unverified imported claims:** None (the Codex review statements were checked against the final results).
- **Problems / open questions:**
  - Synthetic truth only for dynamics; 12 fresh trajectories are a bounded test. No robot sessions, measured mounting / lever arm or Pi latency.
  - `python tools/worklog_guard.py check` not run (it calls Git; Git operations are not authorized in this task). Historical LOG entries checked directly: unchanged.
- **Next steps:**
  - Record robot sessions with external position / heading truth (S7) and re-run this evaluation on them.
  - Decide S6 scope with the owner; predeclare false-ZUPT and consistency acceptance limits before any tuning.

### 2026-12-14 - Unified S1-S5 independent review and evaluation
- **Record ID:** maa-2026-12-14-unified-s1-s5-review
- **Source:** Codex local review; work date 2026-12-14; owner unified S1-S5 evaluation brief, following S4/S5 merge reported at 97f4363 (no Git inspection authorized).
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Verified the downloaded RINS-W_S4.2_model.zip against the existing SHA256SUMS; installed original raptor_imunet_s42.pt and metadata under ignored models/rins_w/s42; loaded the trained detector. Fixed the timestamp test fixture without changing production recovery guards. Corrected the S4 exported covariance Jacobian signs; internal filter P and trajectories are unchanged. Added analysis/comparative_evaluation, shared initialization assertions, independent seeds, checkpointed results, metrics and plots.
- **Decisions:**
  - **Decision:** Reuse native S1-S5 estimators and existing generators/metrics, with an evaluation-only S4 adapter for identical nominal initialization. **Alternatives considered:** compare differing startup windows or change runtime defaults. **Reason:** isolates initialization differences without changing baseline navigation behavior; covariance priors remain method-specific.
  - **Decision:** Use 12 fresh seeds 2027011900-2027011911, plus separate development scenarios and four real regressions. **Alternatives considered:** reuse old held-out headlines as a unified result. **Reason:** old studies differ in datasets/initialization and some seed ranges overlap; real dynamic truth is unavailable.
  - **Decision:** Correct S4 uncertainty conversion only; use actual wrapped yaw and position NEES in the new evaluation. **Alternatives considered:** preserve the erroneous mapping or rewrite the filter. **Reason:** finite differences of upstream state_update confirm the sign defect; native state baselines must remain unchanged.
- **Results / measurements:**
  - **Observed:** Model SHA-256 e170233fe146f65f53acbe739450758467f63ebcecb539faeed16a3dd2b51b76; all three bundle files verified; trained IMUNet loaded (511-sample receptive field). Timestamp regression and three new metric/covariance/seed tests pass.
  - **Simulation:** Unified evaluation running; completed case checkpoints in results/comparative_evaluation. Final numbers pending.
  - **Theoretical expectations:** IMU-only cannot observe constant forward velocity or heading without additional information; learned covariance is not an independent motion sensor.
  - **Unverified imported claims:** Prior study claims are historical until reproduced under stated common conditions. Existing reports preserved.
- **Problems / open questions:** Full test suite running once; no moving-robot ground truth, measured mounting/lever, or Pi latency. The Git-backed worklog guard is not run because the user forbids all Git operations; history preservation will be checked directly.
- **Next steps:** Finish artifacts, record full-suite outcome, and recommend S6 without implementation.

### 2026-12-14 - Merge of IMU stage S4 (RINS-W) into S5 main: conflict resolution and combined verification
- **Record ID:** maa-2026-12-14-merge-s4-s5
- **Source:** Claude Code; work date 2026-12-14; owner brief "Resolve the ongoing Git merge between S5 main (dcba7b9) and S4 RINS-W (be70e9a)". Merges maa-2026-12-13-rins-w-s4-1, maa-2026-12-13-rins-w-s4-2 and maa-2026-12-14-ai-imu-s5. Git staging and the merge commit are left to the owner.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:**
  - Resolved the 6 unmerged files (merge base da69efd):
    - `LOG.md`, `raptor/IMU/LOG.md`: kept both sides verbatim, newest first (S5 2026-12-14 above S4.2 and S4.1 2026-12-13). Checked: 0 lines of either side missing from the result.
    - `CURRENT_STATE.md`: stage table with S4 (partial) and S5 (done offline) rows, S6 not started; S3 named the preferred IMU-only estimator; combined evidence gaps (Pi, torch, detector data, S5 weights, KITTI) and validation commands for S4 and S5.
    - `raptor/IMU/README.md`: status sentence covers S3, S4, S5; S4 and S5 sections kept in stage order.
    - `raptor/IMU/RESEARCH.md`: S4 and S5 table rows, S4.1 / S4.2 text before the S5 section, implementation-status paragraph for both; architecture line for S4 annotated.
    - `raptor/IMU/tests/test_nhc_ins.py`: both sides assert `status == "candidate"`, which is the value in `configs/ins/nhc_ins.yaml`; one line kept.
  - Auto-merged `README.md` still said "No AI-IMU code exists yet" (from the S4 side): replaced by the S4.2 / S5 status and the S3 preference.
  - Reviewed shared-code changes: S4 changes no algorithm or calibration code shared with S1-S3 or S5; S5 changes only `baseline_ins/navigator.py` (`_propagate()` extracted from `process()`, same code and order). S4's `tests/test_characterization.py` change guards two module-level `np.array` constants when the analysis dependencies are missing and skips the read-only check only when running as POSIX root; with numpy installed both are no-ops. Across all test files the only removed assertion is the stale `status == "experimental"` (replaced by `candidate`).
- **Decisions:**
  - **Decision:** order the LOG entries by date, S5 above S4. **Alternatives considered:** S4 first (merged branch). **Reason:** the LOG is newest first.
  - **Decision:** keep S3 NHC+ZUPT+ZARU as the preferred IMU-only estimator in all status files. **Alternatives considered:** none. **Reason:** S4 heuristic beats S3 on 5 of 16 S4.2 scenarios but is worse on 11 (median 1.45 vs 0.32 m); S4 learned failed its acceptance rule; S5 learned is worse than S3 on 18 of 20 held-out trajectories.
  - **Decision:** do not change the flaky `test_validate` test. **Alternatives considered:** clamp or relax the quiet-time guard. **Reason:** pre-existing, outside the merge scope.
- **Results / measurements:**
  - **Observed:** combined suite `python -m unittest discover -s tests -t . -v` (raptor/IMU, once): 372 tests, 367 passed, 1 error, 4 skipped. S4 34 tests, S5 22 tests and all S1-S3 tests pass. Skipped: `test_characterization.Allan.test_against_allantools` (allantools not installed); `test_recorder.GracefulStop` hard-kill / SIGINT / SIGTERM tests (POSIX signals, Windows PC).
  - **Observed (error):** `tests.test_validate.Dataset.test_recover_interrupted`: `SystemExit: ... files changed -0 s ago`. With `RECOVER_QUIET_S` patched to 0 the guard is `changed_s < 0`; on this Windows file system `time.time()` is earlier than a just-set mtime in 213 of 2000 trials, and the single test failed in 1 of 5 reruns. Neither branch changed `analysis/validate_dataset.py` or `tests/test_validate.py`, so the merge did not cause it.
  - **Observed (independence):** S5 replay of IMUSTATICV1 (4500 raw samples) in modes fixed and learned: 1500 outputs each, without importing `algorithms.rins_w`. S4 `python -m algorithms.rins_w replay IMUSTATICV1 --limit 4500`: 1300 outputs, detector `heuristic_fallback`, final position (0, 0, 0) m, without importing `algorithms.ai_imu`.
  - **Simulation:** Not performed (no retraining and no evaluation rerun, as instructed).
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:**
  - The S4.2 pilot IMUNet weights (`raptor_imunet_s42.pt`) are not on this PC (`configs/ins/rins_w.yaml` weights null); the S4 learned mode and the S4.2 evaluation cannot run here until they are restored or retrained.
  - `test_recover_interrupted` is flaky on Windows (see above).
  - Local UWB stash `stash@{0}` and the modified `raptor/UWB/config/arena_live.yaml` are untouched.
- **Next steps:**
  - Owner: stage the resolved files and commit the merge.
  - Optional fix: make the recovery guard tolerate negative mtime lag (for example `changed_s <= RECOVER_QUIET_S` only when the quiet time is positive) with a regression test.

### 2026-12-14 - AI-IMU dead reckoning (IMU stage S5): upstream integration, pilot training, held-out evaluation
- **Record ID:** maa-2026-12-14-ai-imu-s5
- **Source:** Claude Code; work date 2026-12-14; task brief "RAPTOR — Complete S5: AI-IMU Dead-Reckoning" (pasted by the owner). Upstream: https://github.com/mbrossar/ai-imu-dr (MIT, Copyright (c) 2019 Martin Brossard), commit 32967812139af82cf12654c93438bf9065b7a241. Continues the S1-S3 records (maa-2026-12-13-nhc-s3-2-complete).
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:**
  - Upstream reuse (`raptor/IMU/third_party/ai-imu-dr`, unmodified, Git-ignored; provenance and pinned commit in `algorithms/ai_imu/upstream.py`): `NUMPYIEKF` (IEKF, Lie-group helpers, propagation, update), `TORCHIEKF`, `MesNet`, `InitProcessCovNet`, `precompute_lost`, `mini_batch_step`, `set_optimizer`, criterion and `max_grad_norm`. Import shim with placeholders for absent matplotlib / scipy / termcolor / torch and one compat alias (`torch.gesv` -> `torch.linalg.solve`; removed from torch in 1.2, used by the upstream update).
  - `algorithms/ai_imu/`: `navigator.py` (S1 front end: calibration profile, mounting, stationary leveling, integer-timestamp dt, gap / duplicate / saturation policy; the S1 `_propagate` step replaced by upstream propagate + update; `IekfCovariance` maps the 21-state right-invariant P to the S1 15-state error with periodic health checks), `model.py` (causal `MesNet` variant with left padding, streaming numpy network, model bundles with SHA-256 checks and compatibility checks), `config.py` + `configs/ins/ai_imu.yaml` (modes `fixed` / `learned`; Q and P0 from the MPU6500 noise model and S1 bias sigmas; lever arm and mounting states), `train.py`, `cli.py` (validate, show-config, model-info, build-dataset, train, replay, benchmark, evaluate, report, live), `scripts/ai_imu.sh`, README, HANDOFF.
  - S1 hook: `StrapdownNavigator._propagate()` extracted from `process()` (same code and order).
  - `analysis/ai_imu_evaluation/`: synthetic family (4 templates stop_turn / arcs / slow / cruise with slip, bumps, vibration, lever arm, mounting error, constant velocity, slow motion; built on the S3 `VehicleTrajectory` and the S2 error model with the measured MPU6500 noise), split by whole trajectory before training (40 train / 8 validation / 12 test); study and report comparing S1, S2, S3 (NHC only and NHC+ZUPT+ZARU) and S5 fixed / learned on identical raw streams.
  - Pilot training (bounded; no hyperparameter search): pilot 1 stopped after epoch 1; pilot 2 trained to early stop. Bundle `raptor/IMU/models/ai_imu/aiimu_family_v1_pilot2` (weights, normalization, card, history, log, SHA256SUMS; weights Git-ignored); reproducible command `python models/ai_imu/run_pilot2.py`.
  - Tests: `tests/test_ai_imu.py` (22). Corrected one stale S3 assertion in `tests/test_nhc_ins.py` (`status == "experimental"`; the committed S3.2 config is `candidate`; failing before this work).
  - `.gitignore` (IMU): upstream clone, model weights / checkpoints, synthetic datasets ignored; `results/ai_imu/*.csv` tracked.
- **Decisions:**
  - **Decision:** run the upstream IEKF per sample behind the S1 front end instead of reimplementing it. **Alternatives considered:** port the IEKF into the S2 ESKF; call upstream `run()` on whole arrays. **Reason:** the task requires reusing the upstream filter; per-sample calls keep live operation and the shared integrity policy.
  - **Decision:** causal network (left padding, same weights and shapes). **Alternatives considered:** upstream centred padding. **Reason:** upstream looks 8 samples (80 ms) ahead; a causal output at k equals the upstream output at k - 8 (verified, difference 0).
  - **Decision:** pilot 2 normalizes the loss per RPE window and keeps only gradient clipping. **Alternatives considered:** upstream absolute `max_loss` = 20 and the 3x gradient-norm skip (pilot 1). **Reason:** pilot 1 accepted 0 of 5 optimizer steps, because the fixed-covariance filter fails exactly on the slip trajectories the network has to learn.
  - **Decision:** keep S5 a research baseline (default mode `fixed`, `learned` opt-in); do not replace S3; no retraining after the pilot. **Alternatives considered:** more training or search; adding ZUPT / gating to S5. **Reason:** the learned covariance beats fixed but not S3; the task forbids repeated retraining; ZUPT / gating would make S5 a hybrid (S6 scope).
  - **Decision:** RPE windows 1 / 2 / 4 / 8 m instead of upstream 100-800 m. **Alternatives considered:** upstream lengths. **Reason:** synthetic paths are 2-21 m.
- **Results / measurements:**
  - **Observed:** full IMU suite `python -m unittest discover -s tests -t .` 338 tests OK (4 skipped); S5 focused 22 OK; Pi run-time test passes with torch / scipy / matplotlib / termcolor blocked (numpy only). Numpy run-time filter equals the torch training filter within 0.66 mm on a validation trajectory; numpy network equals torch within 4.7e-8 relative. Simulated live (`live --simulate --profile A --duration-s 45`): 1500 outputs at 100 Hz (profile B rejects the uncalibrated simulator, as for S3). Upstream pretrained KITTI weights: the README Dropbox link returns an error HTML page (104 kB), no archive; the KITTI pickle data link still resolves (23 MB, not downloaded).
  - **Observed (real recordings, offline replay, no motion truth):** IMUSTATICV1 10 min horizontal drift S5 fixed 3058 m, learned 3408 m (S1 2.08e4 m, S2/S3 0.006-0.007 m): no stationary update in AI-IMU. 14 hand-rotation recordings: vertical rotation error median 2.28 / 2.30 deg (S3 2.32 deg); final horizontal median 73 / 49 m (hand motion violates the vehicle constraint). Raw files unchanged (SHA-256).
  - **Observed (training, pilot 2):** early stop after epoch 9, best epoch 4; validation loss 0.516 vs 4.106 untrained and 4.314 fixed covariance; 2388 s on 8 CPU processes.
  - **Simulation (20 held-out trajectories, identical raw streams; horizontal ATE median / mean m):** S1 4.63 / 5.60; S2 3.51 / 4.25; S3 NHC only 0.45 / 1.83; S3 NHC+ZUPT+ZARU 0.15 / 0.74; S5 fixed 1.36 / 7.08; S5 learned 0.63 / 2.85. RTE median 120 / 78 / 8.3 / 6.0 / 34.8 / 22.6 %. Learned vs fixed: better on 12 of 20, geometric mean ratio 0.57; slip 5.92 -> 1.36 m, slow motion 6.75 -> 1.01 m, constant velocity 5.09 -> 1.88 m; worse on compliant S3 C3 (0.22 -> 0.53 m). Learned vs S3 NHC only: better on 5 of 20 (x1.87 geometric mean); vs S3 NHC+ZUPT+ZARU: 2 of 20 (x3.26). Position NEES per dof median 0.21 (conservative), 60 % of epochs in the 95 % bound; 0 covariance-health failures. Causality: perturbing the raw stream from sample K leaves all earlier outputs bit-identical.
  - **Simulation (latency, PC, one thread):** mean per sample S5 fixed 814 us, learned 952 us, S3 626 us; 10 ms budget at 100 Hz.
  - **Theoretical expectations:** the network sees only the IMU and cannot detect slip without an IMU signature; S5 drifts forward while stationary without ZUPT; synthetic training on the filter's own noise model is optimistic.
  - **Unverified imported claims:** None.
- **Problems / open questions:**
  - Synthetic data only; no moving-robot dataset with ground truth. KITTI reproduction not done (pretrained weights unavailable).
  - Weights are local only (`raptor/IMU/models/ai_imu/`); not yet uploaded to the team Google Drive.
  - Pi timing and live hardware runs not measured; mounting and lever arm unmeasured.
  - Upstream torch code needs the `torch.gesv` alias on torch >= 1.2.
  - `python tools/worklog_guard.py check` exits 1 only for 4 pre-existing local files over 50 MB (ALLAN raw CSV, J-Link
    installers); none belongs to this change (S5 weights 53 kB, synthetic dataset Git-ignored).
- **Next steps:**
  - Upload the pilot-2 bundle to the team Drive and link it in `raptor/IMU/models/ai_imu/README.md`.
  - Record robot motion sessions with ground truth; retrain S5 split by session; re-evaluate against S3.
  - Optional: KITTI reproduction from the still-available pickle data (retraining needed).
  - With authorization: deploy to the Pi, run `./scripts/ai_imu.sh test`, `benchmark`, `live-sim`.

### 2026-12-13 - RINS-W pilot detector training and synthetic S1-S4 comparison (IMU stage S4.2; S4 partially implemented)
- **Record ID:** maa-2026-12-13-rins-w-s4-2
- **Source:** Claude Duet cloud task; work date 2026-12-13; owner's task "S4.2" (train the RINS-W detector, compare S1-S4) and additional requirements (from_2vectors fix, N_init check, development-only covariance tuning, artifacts, pre-existing test failures). Continues `maa-2026-12-13-rins-w-s4-1` at 4f8561e.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:**
  - Investigated the two pre-existing full-suite failures and fixed the tests (not the code): `test_nhc_ins.Configuration.test_modes_select_updates` asserted status `experimental`, but commit da69efd promoted `configs/ins/nhc_zupt_zaru_ins.yaml` to `candidate` in the same commit (test/config inconsistency; README and LOG say candidate) -> assertion updated. `test_characterization.EndToEnd.test_read_only_state_is_reported_not_changed` relies on file permissions, which root ignores (checked: a 0400 file stays writable for uid 0) -> skipped when running as root. Also `test_characterization` failed to import when matplotlib/pandas are missing (module-level `np` use behind the optional import) -> guarded, so its tests skip cleanly.
  - `upstream/iekf.py` `SO3.from_2vectors`: replaced the NaN-prone upstream form by the identical stable form `Id + W + W^2/(1+c)` and an explicit half-turn branch for antiparallel vectors (marked `[RAPTOR]`, `upstream.patch` regenerated, PROVENANCE updated); 2 regression tests (parallel, nearly parallel, antiparallel, exactly level gravity at filter start).
  - New `raptor/IMU/analysis/rins_w_evaluation/`: `trajectories.py` (labelled synthetic missions from the existing `VehicleTrajectory` / `synthetic_motion` generators: rests, drives, arcs, in-place turns, creep, bursts, optional 8-40 Hz vibration, mounting +-3 deg, measured MPU6500 noise x0.8-1.5, bias and bias random walk, calibration profile B; labels from the vibration-free reference), `train.py` (upstream IMUNet with RAPTOR_NET_PARAMS, upstream VLoss and normalisation, upstream add_noise with MPU6500 sigmas, early stopping, model card), `detector_eval.py`, `dev_tuning.py`, `study.py`, `report.py`, CLI `python -m analysis.rins_w_evaluation train|evaluate`. Tests `tests/test_rins_w_evaluation.py` (5).
  - Data: 64 / 16 / 16 complete trajectories (train / val / test, disjoint seed ranges 2026121700+, +10000, +20000), 1.46 h / 0.36 h / 0.36 h, stationary fraction 0.35. Trained twice (run 1 undertrained, see Problems); run 2 kept.
  - `dev_tuning.py` on the 16 validation trajectories only (heuristic detector): N_init 50 / 100 / 200 and a staged pseudo-measurement std grid; `configs/ins/rins_w.yaml` -> 0.2.0 (pseudo std 1, 1, 1 m/s; status stays experimental).
  - `study.py` on the 16 held-out test trajectories and 16 named S2/S3 scenarios (03, 05-10, 11a/b, 16, 17a-c, c1_square, c2_curves): learned / heuristic / oracle detectors; S1 (S2 navigator baseline mode), S2 combined, S3 NHC default, S4 x 3 detectors on identical raw streams; NEES; causality; model loading; replay of a generated recording; CPU latency and paced simulated live.
  - Artifacts outside Git: weights `raptor_imunet_s42.pt` (319,807 B), model card, normalisation, `SHA256SUMS` in the project file storage `raptor-s4-rins-w/model/`; in Git only `results/rins_w/` (model card, normalisation, SHA256SUMS, training history, dev_tuning.json, summary.json, report.md).
  - Docs: rins_w README / HANDOFF / PROVENANCE, IMU README / RESEARCH / LOG, CURRENT_STATE. No S0-S3 code or configuration changed (only the two tests). No Pi access, hardware, physical experiment, BBBNet training or weights in Git.
- **Decisions:**
  - **Decision:** Train only on synthetic trajectories built from the existing generators and the measured noise model, split by whole trajectory. **Alternatives considered:** wait for robot data; window-level random split. **Reason:** no labelled robot data exist; a window split leaks a trajectory's noise realisation and bias into validation and test.
  - **Decision:** Bounded training: random 1948-sample crops (448 context + 1500 scored), batch 16, 100 steps per epoch, Adam lr 3e-3 (upstream weight decay 1e-2), cosine decay, at most 40 epochs, early stopping patience 6 on the upstream validation loss; pos_weight = negative/positive ratio of the training set (1.86). **Alternatives considered:** upstream 3600 full-batch epochs, lr 0.01, pos_weight 7 (KAIST class balance); a hyperparameter search. **Reason:** CPU budget; the task forbids expensive searches; the class balance here differs from KAIST.
  - **Decision:** Acceptance rule fixed before the evaluation (held-out F1 at 0.98 >= heuristic + 0.02 with no more false-stop seconds, AND no geometric-mean RMSE loss on the named scenarios); keep the heuristic fallback as runtime default either way. **Alternatives considered:** pick after seeing results; make the learned model default. **Reason:** avoids tuning on the test data; a synthetic-only model must not become the default.
  - **Decision:** Pseudo std 1, 1, 1 m/s and N_init 200 from the validation set only (rule: lowest mean horizontal RMSE). **Alternatives considered:** S3's 0.02 m/s; upstream 1, 2, 3; N_init 50/100. **Reason:** pre-declared rule; the test set and named scenarios stay untouched. The gain over upstream is marginal and recorded as such.
  - **Decision:** Fix `from_2vectors` in the vendored file with a marked patch. **Alternatives considered:** keep the upstream form and avoid the input in tests. **Reason:** exactly level synthetic gravity gives NaN, and the stable form is algebraically the same rotation.
  - **Decision:** Fix the two failing tests instead of the code. **Alternatives considered:** revert the S3.2 config status; drop the read-only test. **Reason:** the config status `candidate` is the documented S3.2 decision; the read-only check is valid for non-root users.
- **Results / measurements:**
  - **Simulation (synthetic only; no robot data; PC CPU):**
    - Training run 2: 12 epochs (best 6, validation loss 81.77; a constant predictor gives about 90), early stop, 256 s. Weights sha256 e170233fe146f65f53acbe739450758467f63ebcecb539faeed16a3dd2b51b76.
    - Held-out test trajectories, threshold 0.98: learned precision 0.938, recall 0.071, F1 0.131, false stops 2.1 s; heuristic precision 0.386, recall 0.307, F1 0.342, false stops 223 s (constant velocity declared stationary 40 %, slow motion 28 %, vibrating rest detected 2 %). At threshold 0.5 the learned F1 is 0.385 (false stops 45 s).
    - Named scenarios, median horizontal RMSE over 16: S1 20.5 m, S2 1.37 m, S3 0.32 m, S4 heuristic 1.45 m, S4 learned 5.4 m, S4 oracle (truth stops) 0.23 m. The learned model produced no ZUPT on 14 of 16 scenarios (and none on a 45 s stationary replay). Acceptance: (a) failed, (b) failed (geometric mean 3.09 m vs 1.16 m; much worse on 05, 06, 08, 09a, 10, 11a, 17a, 17c). Learned model is not an improvement; heuristic stays default.
    - Development set (16 validation trajectories, heuristic): mean horizontal RMSE upstream (1, 2, 3) 2.26 m; (1, 1, 1) 2.19 m; lateral/vertical 0.02 m/s 2.84 m (median 1.21 m but worst 21.6 m); ZUPT std 0.01 m/s 4.57 m. Position NEES far above 3 for every value. N_init 50 / 100 / 200: mean RMSE 3.81 / 4.54 / 2.26 m, gyro-bias error 0.24 / 0.22 / 0.15 mrad/s, tilt error <= 0.31 deg, alignment window at rest 16/16.
    - Causality: streaming == batch within 1.2e-7; future samples change no earlier output. Model card + sha256 loading OK; replay metadata labels every row `imunet_trained`.
  - **Observed (PC, Xeon 2.1 GHz, 1 torch thread, torch 2.15 CPU):** detector 2.2 ms mean / 3.4 ms p99 per sample; pipeline with learned detector 4.0 / 8.9 ms; heuristic 1.5 / 2.9 ms; paced 100 Hz simulated live with the learned detector 99 overruns in 2000 samples. `python -m unittest tests.test_rins_w`: 29 OK. Full suite `python -m unittest discover -s tests -t .` in `raptor/IMU`: 350 tests OK, 44 skipped (characterization tests skip without matplotlib/pandas, which are not installed in this container).
  - **Unverified imported claims:** none new; the paper's KAIST results remain unreproduced.
- **Problems / open questions:** Training run 1 (21 steps per epoch, patience 8) stopped after 11 epochs at validation loss 81.0 with test F1 0.009 at 0.98: undertrained; replaced by run 2 (100 steps per epoch). Run 2 still learned little: validation loss diverged from training loss after epoch 6, and its probabilities rarely exceed the upstream threshold 0.98. Constant-velocity motion is indistinguishable from rest in IMU data beyond the 5.1 s receptive field; synthetic data cannot provide the wheel/motor vibration that may separate them on the robot. RINS-W covariance is inconsistent whenever false ZUPTs occur. The alignment window is not checked for rest. Latency measured on a PC only.
- **Next steps:** Labelled robot sessions (split by session) and retraining with the same tooling; a validation-calibrated threshold instead of 0.98; check the 2 s alignment window with the stationary detector; Pi torch install and timing (stride or numpy forward pass if needed). Work is on branch `mehmetali/imu-s4-rins-w`, not merged into main.

### 2026-12-13 - RINS-W integration on the IMU stack (IMU stage S4.1; S4 partially implemented)
- **Record ID:** maa-2026-12-13-rins-w-s4-1
- **Source:** Claude Duet cloud task; work date 2026-12-13; task "S4.1 - RINS-W Integration" from the owner (Duet task thread). Paper arXiv:1903.02210; code https://github.com/mbrossar/RINS-W.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:**
  - Inspected upstream RINS-W at commit 35fa92c14e8e5076ed9f0c9b860b165a260eeb62: IEKF, SO(3) code, IMUNet / BBBNet, dependencies (torch, numpy; matplotlib and termcolor only for plots and prints), MIT license, released weights.
  - Vendored `src/iekf.py`, `networks.py`, `lie_algebra.py`, `utils.py`, `losses.py` and `LICENSE` into `raptor/IMU/algorithms/rins_w/upstream/` with a minimal patch (`upstream.patch`, edits marked `[RAPTOR]`): relative imports, no matplotlib, `torch.linalg.solve` / `torch.linalg.cross`, CPU instead of `.cuda()`, `is` -> `==` string comparison; trailing whitespace stripped.
  - Added RAPTOR wrappers in `algorithms/rins_w/`: `filter.py` (StreamingIEKF: causal per-sample upstream filter, noise-model Q, optional lever arm), `detector.py` (streaming IMUNet, model-card loader, refusal of KAIST and untrained weights, labelled heuristic fallback on the S2 detector), `navigator.py` (RinsWPipeline on ImuCalibrator, MountingTransform, sensor timestamps, gap bridging), `config.py`, `cli.py` (show-config, check-weights, replay, live --simulate), `configs/ins/rins_w.yaml` (v0.1.0, experimental).
  - Tests: `tests/test_rins_w.py` (27 tests, skipped without torch).
  - Docs: `algorithms/rins_w/README.md`, `PROVENANCE.md`, `HANDOFF.md` (S4.2); IMU README, RESEARCH, IMU LOG, CURRENT_STATE, README.
  - No S0-S3 code, configuration, calibration profile or raw data changed. No Pi access, SSH, physical experiment or model training. No weights or datasets committed.
- **Decisions:**
  - **Decision:** Vendor the upstream files with a minimal marked patch and wrap them, instead of re-implementing the filter. **Alternatives considered:** a clean re-implementation in numpy; a pip/submodule dependency on the upstream repo. **Reason:** the task requires reusing upstream code; the upstream repo is not a package and pins removed torch APIs; vendoring keeps the exact equations and a reviewable diff. The streaming wrapper is tested equal to upstream `BaseIEKF.forward` to 1e-12.
  - **Decision:** Refuse the released KAIST IMUNet weights and run without a trained detector. **Alternatives considered:** feed zeros for the magnetometer channels; use random weights. **Reason:** the weights take 9 inputs (gyro, accel, magnetometer of an Xsens on a car); the MPU6500 has no magnetometer, so any output would be meaningless. Random weights would be presented as a model.
  - **Decision:** Heuristic fallback = the S2 StationaryDetector (probability 1/0), labelled on every output row and in the metadata. **Alternatives considered:** no fallback (refuse to run); a new threshold detector. **Reason:** the task asks for an explicit fallback; reusing the validated S2 rule avoids a new untested detector.
  - **Decision:** Keep the upstream constant pseudo-measurement std (1, 2, 3 m/s), N_init 200 instead of 1000, and Q from the MPU6500 noise model. **Alternatives considered:** S3's 0.02 m/s; upstream Q. **Reason:** std tuning needs development data (S4.2); RAPTOR already estimates the gyro bias in the 30 s startup window, so 2 s suffices for the IEKF start; the noise model is the measured MPU6500 noise, upstream Q is for an Xsens.
  - **Decision:** Add an optional lever arm to the pseudo-measurement (default 0, identical to upstream). **Alternatives considered:** none (upstream assumes the IMU on the constraint point). **Reason:** S3 showed the lever arm is essential for pivot turns (14.4 m vs 0.03 m); same model `R^T v + w x l`.
  - **Decision:** torch is not added to `requirements.txt`. **Alternatives considered:** add it now. **Reason:** the recorder and S1-S3 do not need it, and the Pi install is unverified; S4 tests skip without torch.
- **Results / measurements:**
  - **Observed (PC, Python 3.13, torch 2.15 CPU):** `python -m unittest tests.test_rins_w`: 27 tests OK (about 20 s). Full suite `python -m unittest discover -s tests -t .` in `raptor/IMU`: 343 tests (316 existing + 27 new), 15 skipped, 2 failures. The same 2 failures and 15 skips occur on main da69efd without this change in the same container: `test_nhc_ins.Configuration.test_modes_select_updates` (expects config status experimental, the S3.2 config is candidate) and `test_characterization.EndToEnd.test_read_only_state_is_reported_not_changed` (the container runs as root, so read-only folders stay writable). Not caused by S4.1; not fixed here. `check-weights` on the KAIST weights: reported incompatible, exit 2.
  - **Simulation (synthetic, eval seeds):** oracle (truth) stops, std 0.05 m/s: square path horizontal RMSE 0.027 m, curves 0.040 m; pivot with lever arm 0.015 m vs 0.695 m without. Heuristic fallback, std (1, 2, 3): square 3.23 m, curves 2.36 m (S2 combined on the square: 3.22 m). Simulated live: mean 0.56 ms, p99 1.4 ms per sample, 0 overruns.
  - **Theoretical:** lever-arm Jacobian checked by finite differences; IMUNet causal (receptive field 511 samples = 5.1 s).
  - **Unverified imported claims:** the paper's KAIST results were not reproduced (data not available here).
- **Problems / open questions:** No labelled RAPTOR data, so no trained detector; the fallback has the S2 false-stop problem in constant-velocity cruising (curves: 2038 ZUPT steps vs 402 true). torch on the Pi ARM64 not installed or timed. Mounting and lever arm not measured. The published raw recordings are not in Git, so replay was tested on a generated recording only.
- **Next steps:** S4.2 per `raptor/IMU/algorithms/rins_w/HANDOFF.md`: labelled sessions, train IMUNet (6 inputs) with a model card, tune the std, Pi install and timing, hardware live runner, S7 evaluation. Work is on branch `mehmetali/imu-s4-rins-w`, not merged into main.

### 2026-12-13 - NHC-aided INS completed (IMU stage S3.2; Stage 3 done for the offline scope)
- **Record ID:** maa-2026-12-13-nhc-s3-2-complete
- **Source:** Claude Code; work date 2026-12-13; task brief "RAPTOR — S3.2: Complete NHC Stage" (pasted by the owner). Continues maa-2026-12-13-nhc-core-s3-1 and `raptor/IMU/algorithms/nhc_ins/HANDOFF.md`.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:**
  - Diagnosed the S3.1 early velocity-NEES spike (no covariance change).
  - Tuned the NHC covariance, validity thresholds and the ZUPT policy on synthetic DEVELOPMENT seeds only, with a truth-free constraint from the development rotation recordings.
  - Added to `raptor/IMU/algorithms/nhc_ins/`:
    - optional causal adaptive NHC covariance (`InnovationAdaptiveCovariance`);
    - an optional validity hold-off;
    - a ZUPT speed guard in the NHC modes (`NhcNavigator._zupt`, `zupt:` YAML section);
    - `cli.py`, `__main__.py`, `README.md`, and the completion record in `HANDOFF.md`.
  - Added to the S2 detector (`algorithms/zupt_zaru_ins/detector.py`, `config.py`, `navigator.py`) two opt-in refinements: a startup-relative norm reference (`set_norm_reference`) and bounded `f_ref` adaptation. The new keys default off, so S2 numbers are unchanged.
  - Added reuse seams with S2-preserving defaults:
    - `pipeline_cls` in `analysis/aided_evaluation/synthetic_eval.navigate` and `consistency.monte_carlo` (also `variants`, and NIS dof per update);
    - `Study.pipeline_cls/algorithm` and `rotations(modes=...)` in `analysis/aided_evaluation/study.py`.
  - New evaluation package `raptor/IMU/analysis/nhc_evaluation/`:
    - closed-form vehicle trajectories with slip, heave, lever arm and mounting error;
    - development and evaluation seeds;
    - the study, report (with figures) and benchmark.
  - Outputs in `results/nhc_ins/`: report, summary, three CSVs, three figures and the manifest.
  - Tests: `tests/test_nhc_s32.py` (13 tests). Two S3.1 tests were adjusted to the tuned configuration; one pins the S3.1 sigma, and the reason is documented.
  - Scripts: `scripts/nhc.ps1`, `scripts/nhc.sh`.
  - Config: `configs/ins/nhc_ins.yaml` v0.4.0, status candidate.
  - Docs: IMU README, RESEARCH, IMU LOG, README, new `CURRENT_STATE.md`.
  - `.gitignore` now keeps `results/nhc_ins/*.csv`.
  - No raw data, calibration profile, S1/S2 configuration or S2 result was changed. No Pi access, SSH or physical experiment.
- **Decisions:**
  - **Decision:** The S3.1 NEES spike is a probe artefact; covariance unchanged. **Alternatives considered:** inflate the initial velocity or attitude covariance. **Reason:** the probe injected the accelerometer bias as a step AFTER the stationary alignment. P0 models a bias present during the alignment: tilt and horizontal bias are correlated and cancel. Measured maximum velocity NEES: step after alignment 246; bias present during alignment 0.61. Inflating P0 would hide a modelling question instead of answering it.
  - **Decision:** ZUPT speed guard in the NHC modes. A due ZUPT is skipped while |v_N| > 0.2 m/s, and the guard releases after 10 s of continuous STATIONARY. **Alternatives considered:**
    - the S2 policy (recovery after 1 s, no guard);
    - no recovery;
    - guard 0.05 / 0.1 / 0.3 m/s;
    - release never / 3 / 5 / 20 s.
    **Reason:**
    - On the development seeds the S2 policy left the geometric-mean RMSE ratio at 0.94 of S2 (false stops freeze a cruising robot); the guard brings it to 0.033.
    - Without a release, hand-rotation recordings ended at rest with an estimated speed of 6 - 19 m/s, because every later ZUPT was locked out. With a 10 s release the maximum is 0.007 m/s.
    - S2 modes are unchanged.
  - **Decision:** sigma 0.02 m/s (lateral = vertical), tau 0.1 s, yaw-rate check off, specific-force check 0.5 m/s^2, hold-off 0. **Alternatives considered:** a grid of 5 sigmas x 2 taus, 4 x 4 thresholds and 3 hold-offs. **Reason:** pre-declared rule on development seeds: the minimum geometric mean, among candidates not worse than S2 on any scenario; the configured value is kept unless a candidate is better by more than 5 %. The final tuning run reproduces the YAML (`yaml_matches_choice` true).
  - **Decision:** Adaptive NHC covariance, detector refinements and hold-off are implemented but stay OFF by default. **Alternatives considered:** enabling them. **Reason:**
    - Adaptive R: scenario geometric mean 0.92x, worst 1.15x; Monte Carlo identical. Not a consistent gain.
    - Detector refinements: they fix the static scale-error case (synthetic D1: 10.5 m to 0.001 m; IMUSTATICV1 exits 2 to 1), but add 4.4 s of false stationary time on the development seeds, above the pre-declared 1 s limit.
    - Hold-off: no gain.
  - **Decision:** Mark Stage 3 done for the offline scope and set config status `candidate`, the same evidence class as S2. **Alternatives considered:** keep it partial. **Reason:**
    - every S3.2 item is implemented and verified offline;
    - the robot-dependent items (motion truth, mounting, Pi timing) need hardware and are recorded as limitations.
- **Results / measurements:**
  - **Observed (PC):**
    - Full suite `python -m unittest discover -s tests -t .` in `raptor/IMU`: 316 tests OK, 4 skipped.
    - `python -m algorithms.nhc_ins evaluate` (all parts, 24 min, without `--include-long`): config sha256 b2a33cb51e...; manifest 8/8 checksums verify.
    - S2 output reproduced bit for bit on IMUSTATICV1. Raw checksums unchanged.
    - S2 results manifest 33/33 verify. The S2 YAML content is identical: the LF-normalized sha256 is 916507228e...; the working-tree sha differs only by CRLF line endings.
    - Simulated live: `python -m algorithms.nhc_ins live --simulate --profile A --duration-s 45` ran to completion: 1500 outputs, exit 0. With the default profile B the simulated sensor's startup is rejected (accel_norm_error_exceeded); the S2 CLI behaves identically (existing behaviour).
    - Benchmark (PC only): about 228 us/sample mean for `nhc_zupt_zaru`; worst p99 880 us against the 10 ms budget at 100 Hz.
  - **Simulation**, evaluation seeds 2026121600+. Horizontal RMSE, NHC+ZUPT+ZARU vs S2 combined vs S1 baseline:
    - square with stops: 0.04 vs 3.22 vs 5.05 m;
    - continuous curves: 0.09 vs 3.78 vs 4.21 m;
    - pivot with lever arm: 0.03 m; without the lever arm configured: 14.4 m;
    - skid in fast turns: 1.12 m (NHC only: 27.3 m);
    - sideways push: 1.53 m (S1: 0.88 m; worse than unaided);
    - bumps: 0.15 m;
    - mounting yaw 2 / 5 deg: 0.06 / 0.13 m.
    - No PSD violation in any run.
  - **Monte Carlo:** 25 runs, S2 seeds 2026121400+.
    - Runtime detector: full-state ANEES/dof 0.67, final position RMS 0.056 m. S2: 8.40 and 28 m.
    - Oracle detector: 0.67 (S2: 0.70).
    - Mean NHC NIS 0.04 for 2 dof: R models slip that the synthetic truth does not have.
  - **Observability (numerical):** rank 7 on a straight line with NHC only (position, forward velocity, yaw, pitch and the bias combinations unobservable). Rank 11 with turns or stops: position and yaw unobservable.
  - **Real data (measured, no motion truth):**
    - IMUSTATICV1 final horizontal drift 0.0056 m (S2: 0.0072 m).
    - 14 hand-rotation recordings: median final displacement 1.19 m (S2: 0.59 m), max 8.5 m (S2: 18.1 m). Hand rotations violate NHC.
  - **Unverified imported claims:** None.
- **Problems / open questions:**
  - No moving-robot dataset with ground truth: dynamic accuracy on RAPTOR is unknown.
  - Tuning is synthetic; real slip and vibration may need a larger sigma.
  - Mounting and lever arm are unmeasured. The lever arm matters: in the pivot scenario, 0.03 m with it vs 14.4 m without.
  - Under a sustained constraint violation the result can be worse than unaided (sideways push).
  - A cruise slower than 0.2 m/s, or a false stop longer than 10 s, is still frozen.
  - Pi timing and live hardware runs are not measured.
  - The 5 h ALLAN replay was not run (optional).
  - `python tools/worklog_guard.py check` reports pre-existing local files over 50 MB (not part of this change).
- **Next steps:**
  - Measure the IMU mounting and the lever arm on the robot.
  - Record robot motion sessions with ground truth (straight, turns, stops, in-place turns) and register them in the partition file.
  - Re-tune sigma, the validity thresholds and the guard on robot development recordings only.
  - With authorization:
    - deploy to the Pi;
    - run `./scripts/nhc.sh test`, `benchmark` and `live-sim`.
  - Stage S4 (RINS-W) only after that evidence.

### 2026-12-13 - NHC core on the S2 ZUPT/ZARU ESKF (IMU stage S3.1, Stage 3 partial)
- **Record ID:** maa-2026-12-13-nhc-core-s3-1
- **Source:** Claude Code; work date 2026-12-13; task brief "RAPTOR — S3.1: NHC Core Implementation" (pasted by the owner).
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:**
  - Implemented the S3.1 core of non-holonomic constraint (NHC) aiding in `raptor/IMU/algorithms/nhc_ins/`:
    - `measurement.py`: constraint-point body velocity `v_c = C^T v_N + w_B x l_B`, analytical Jacobian `H = [0 | C^T | C^T [v_N x] | [l x] | 0]`, measurement builder for the enabled lateral (y) and/or vertical (z) axes. Gyro noise enters R through the lever arm.
    - `config.py`: strict YAML loading (`configs/ins/nhc_ins.yaml`, status experimental, v0.1.0). Modes `nhc`, `nhc_zupt`, `nhc_zaru`, `nhc_zupt_zaru` (default), plus the S2 modes with NHC off.
    - `navigator.py`: `NhcNavigator` / `NhcNavigationPipeline` subclass the S2 navigator and pipeline. The update uses the S2 `ErrorStateUpdater` (Joseph form, chi-square gate) and the S2 injection and covariance reset. It adds scheduling (`always` / `defer_to_zupt`), causal validity checks (yaw rate, roll/pitch rate, specific-force norm), a replaceable covariance callable for future adaptive R, and five output columns.
    - `HANDOFF.md`: status, conventions, interfaces and the S3.2 checklist.
  - S2 `algorithms/zupt_zaru_ins/navigator.py`: split `_after_propagation` into a new `_aid()` hook (detector + ZUPT + ZARU, returns whether a correction was injected). Same statements, same order.
  - `tests/test_nhc_ins.py` (18 tests).
  - Docs: IMU README (Turkish S3 section), RESEARCH.md (Stage 3 "partially implemented"), IMU LOG, this entry.
  - No raw dataset, calibration profile, S1/S2 configuration or result file was changed. No Raspberry Pi access, deployment or physical experiment.
- **Decisions:**
  - **Decision:** Implement NHC as a subclass of the S2 `AidedNavigator` in a new package, using a new `_aid()` hook in S2. **Alternatives considered:** adding NHC branches inside the S2 navigator; copying the S2 navigator. **Reason:** S1/S2 code paths and numbers stay untouched (verified bit-exact), and the same 15-state covariance, updater, injection and reset are reused instead of duplicated.
  - **Decision:** Measure the constraint-point velocity with a lever arm, `v_c = C^T v_N + w_B x l_B`, and add `[l x] Sg/dt [l x]^T` to R. **Alternatives considered:** IMU-point velocity only. **Reason:** with a non-zero offset, a turn in place gives a non-zero IMU lateral velocity that is not a violation (verified in the pivot test). The default lever arm is zero and unverified.
  - **Decision:** Default schedule `defer_to_zupt`: skip NHC while the S2 detector reports STATIONARY and ZUPT is enabled. **Alternatives considered:** always apply. **Reason:** ZUPT already constrains the full velocity at a stop; applying both would count the same information twice. `always` stays selectable.
  - **Decision:** Gate by probability (0.9999) with closed-form chi-square quantiles for 1 and 2 dof. **Alternatives considered:** a fixed chi-square value as in S2. **Reason:** the dimension depends on which axes are enabled.
  - **Decision:** Sigmas 0.05 m/s and validity thresholds (90 deg/s yaw, 20 deg/s roll/pitch, 2 m/s^2 norm) are placeholders; config status `experimental`. **Alternatives considered:** tuning now. **Reason:** no RAPTOR motion data; tuning belongs to S3.2 on development data only.
- **Results / measurements:**
  - **Observed:** In `raptor/IMU` on the PC:
    - `python -m unittest tests.test_nhc_ins`: 18 tests OK (about 14 s).
    - `python -m unittest tests.test_zupt_zaru_detector tests.test_zupt_zaru_eskf tests.test_zupt_zaru_pipeline`: 41 OK.
    - `python -m unittest tests.test_zupt_zaru_evaluation`: 6 OK.
    - The full suite (`unittest discover`) was not run in S3.1.
  - **Simulation:**
    - Jacobian: every block matches central finite differences, with and without a lever arm.
    - With NHC disabled, the output equals S2 in every S2 mode and S1 in baseline mode, row for row.
    - 20 s synthetic planar drive (0.5 m/s, optional 90 deg turn) with a 0.03 m/s^2 lateral accelerometer bias:
      - maximum body-lateral velocity error: S1 baseline 0.60 m/s (straight) and 0.40 m/s (curved);
      - NHC only: 0.072 m/s and 0.067 m/s;
      - no PSD violation.
    - Exact motion (no bias or noise): NHC does not disturb the solution.
    - Turn in place about a pivot 0.15 m behind the IMU (up to 60 deg/s), with the matching lever arm: residuals stay below 2e-3 m/s. Without the lever arm they exceed 0.1 m/s.
  - **Theoretical expectations:** NHC bounds lateral and vertical velocity error but does not observe forward velocity or yaw; accelerometer biases are only partly observable and couple through attitude.
  - **Unverified imported claims:** None.
- **Problems / open questions:**
  - Stage 3 is not complete.
  - Sigmas and validity thresholds are untuned.
  - The mounting and lever arm are unmeasured assumptions.
  - Early-epoch velocity NEES transient (about 69 at 2 s, below 8 by 4 s) in one probe; not yet investigated.
  - There is no CLI or replay path for the NHC modes yet.
- **Next steps:** S3.2 in the same package, following the checklist in `raptor/IMU/algorithms/nhc_ins/HANDOFF.md`:
  - detector and validity improvements;
  - adaptive covariance;
  - constraint-violation scenarios;
  - all ablations;
  - real-data replay;
  - synthetic comparisons;
  - Monte Carlo consistency;
  - benchmarks;
  - simulated live verification;
  - full regression;
  - final documentation.

### 2026-12-13 - ZUPT/ZARU error-state INS (IMU stage S2) with causal stationary detection
- **Record ID:** maa-2026-12-13-zupt-zaru-eskf
- **Source:** Claude Code; work date 2026-12-13; user task "RAPTOR - Stage 2: ZUPT/ZARU Error-State INS" (pasted task document). Follows maa-2026-12-13-baseline-strapdown-ins (commit ac6291d) and maa-2026-12-13-imu-calibration-infrastructure (commit 6bab82c). Data: existing recordings only (IMUSTATICV1, calibration sets 1-3, tilt recordings, the 23 rotation recordings, ALLAN_MPU6500_5H) plus synthetic data. The Raspberry Pi was not accessed, and no hardware command or physical experiment was run. Git staging, commit and push were left to the user, as the task requires.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:**
  - Implemented the S2 aided INS in `raptor/IMU/algorithms/zupt_zaru_ins/`:
    - `detector.py`: causal rolling-window stationary detector (pure Python, running sums).
    - `eskf.py`: generic `Measurement` interface, Joseph update, chi-square gate, Schmidt consider states, injection and reset Jacobian, velocity-covariance inflation for recovery.
    - `navigator.py`: `AidedNavigator` / `AidedNavigationPipeline` subclass the S1 navigator and pipeline; ZUPT/ZARU scheduling; extra output columns.
    - `config.py`, `cli.py`, `__main__.py`.
  - Configuration:
    - `configs/ins/zupt_zaru_ins.yaml` (status candidate; base = the unchanged S1 config);
    - `configs/ins/zupt_zaru_partitions.yaml`: development / evaluation partition of the recordings, synthetic seeds. IMUSTATICV1 is listed as a regression dataset.
  - Evaluation in `raptor/IMU/analysis/aided_evaluation/`:
    - threshold derivation (development partition only);
    - 21 labelled synthetic scenarios (the 17 task types, 09/11/17 split into variants) and an oracle detector for separate upper-bound runs;
    - metrics, Monte Carlo consistency, numerical observability, update-rate ablation, threshold sensitivity;
    - the study, figures (18), report and PC benchmark.
    - Additive generators in `analysis/synthetic_motion.py`.
  - The S1 code got three behaviour-preserving hooks: `StrapdownNavigator.output_type`; `NavigationPipeline._make_navigator` / `output_header`; `pipeline_factory` / `algorithm` in `replay.py` and `live.py`.
  - Scripts `scripts/zupt.ps1` (PC) and `scripts/zupt.sh` (Pi; documented, not run on the Pi). One command runs the complete evaluation: `zupt.ps1 evaluate`.
  - 47 new tests: `tests/test_zupt_zaru_detector.py` (12), `test_zupt_zaru_eskf.py` (12), `test_zupt_zaru_pipeline.py` (17), `test_zupt_zaru_evaluation.py` (6).
  - Results in `raptor/IMU/results/zupt_zaru_ins/` (2.3 MB):
    - `report.md`, `summary.json`, 10 CSV tables, 18 figures;
    - `analysis_manifest.json` with the SHA-256 of inputs, configuration, partition, profile and outputs.

    `.gitignore` now keeps `results/zupt_zaru_ins/*.csv`. The per-sample navigation CSVs stay in `datasets/processed/` (not in Git).
  - Docs:
    - `algorithms/zupt_zaru_ins/README.md` (mathematics, conventions, detector, observability, results, limitations, Pi notes);
    - `algorithms/baseline_ins/README.md` (the hooks);
    - `RESEARCH.md` (S2 status);
    - the IMU README (Turkish S2 section);
    - the IMU LOG and this README.
  - No raw recording, calibration coefficient, calibration module file or S1 result was changed. Raw checksums are verified before and after every replay.
  - Commands, in `raptor/IMU`:
    - `python -m algorithms.zupt_zaru_ins evaluate --include-long` (about 22 min on the PC);
    - `python -m algorithms.zupt_zaru_ins replay IMUSTATICV1 --mode combined`;
    - `python -m unittest discover -s tests -t .`.
- **Decisions:**
  - **Decision:** Error-state (indirect) Kalman filter on the unchanged S1 propagation and 15-state covariance: ZUPT and ZARU are Joseph-form updates with chi-square gating (99.99 %), followed by injection (global left attitude error) and the reset Jacobian G = I + 0.5 [dtheta x]. Every update goes through one generic `Measurement` interface. **Alternatives considered:** hard velocity reset; a new full-state EKF; the standard covariance update. **Reason:** The task requires genuine Kalman updates with consistent cross-covariances, and S1 must stay the unchanged baseline. Joseph form stays PSD for any gain, which a unit test checks over 300 updates. The hard reset is kept only as a labelled ablation, because it ignores the velocity/attitude/bias correlations: it leaves 0.11 m of drift on IMUSTATICV1 against 7 mm for the update.
  - **Decision:** ZARU measures the mean CALIBRATED rate over a 1 s window, and the prediction is `bg_ins`. R = S_g/T + (7.3e-5 rad/s)^2 absorbs the Earth rate as bias. The attitude is never forced. **Alternatives considered:** measuring the bias-corrected rate (h = 0); including the Earth rate in the model. **Reason:** Measuring the already-corrected rate would subtract the residual bias twice; a unit test checks the converged estimate. Earth rotation is neglected throughout S1/S2 (0.004 deg/s, below the residual bias uncertainty). Treating it as bias is consistent with that.
  - **Decision:** For repeated ZUPTs within one stop, R is inflated by max(1, tau/interval) with tau = 0.1 s, and the update interval is 0.1 s. **Alternatives considered:** an independent update at every sample. **Reason:** Successive zero-velocity pseudo-measurements of one stop share the same model error, so treating 100 per second as independent would make the filter overconfident. The rate ablation quantifies the effect (results table).
  - **Decision:** Stationary detector: causal 0.5 s window of the calibrated stream BEFORE the INS residual-bias correction.
    - Tests: gyro rms, gyro per-axis std, accelerometer norm deviation, accelerometer per-axis std, SHOE-like motion energy.
    - Entry: all tests pass continuously for 0.3 s.
    - Exit: a statistic exceeds 1.5 times its threshold; or the new exit-only `accel_change` test fires (window mean of f against its value at entry); or 2 consecutive samples exceed instantaneous limits.
    - Modes: gyro / accel / combined; combined is the default.

    **Alternatives considered:** a GLRT/SHOE likelihood threshold alone; the filter's own velocity estimate in the detector; no exit test. **Reason:**
    - Using filter estimates in the detector would create a feedback loop.
    - A smooth horizontal acceleration changes |f| only by a^2/2g. In synthetic scenario 05 (1 m translations at 0.39 m/s^2), the first version (norm and variance tests, pooled thresholds) classified 31.9 s of motion as rest.
    - The accel_change test sees the change of the specific-force direction. Together with the revised thresholds (next decision), scenario 05 drops to 1.6 s. With the revised thresholds but without accel_change, the sensitivity subset gives 92.8 s of false stationary time instead of 84.5 s, and an exit latency of 1.65 s instead of 0.27 s.
  - **Decision (revised during this task, before any evaluation recording was used):** Detector thresholds are derived only from the development partition (the twelve six-position recordings of calibration sets 1 and 2):
    - window tests: 1.5 times the median over recordings of each recording's 99.9 % quantile;
    - instantaneous tests: 1.5 times the median of the 99.99 % quantiles;
    - accelerometer norm tests floored at 1.5 times the profile B norm error measured on independent data (0.0276 m/s^2).

    **Alternatives considered:** the pooled 99.9 % quantile over all development samples (the first version, v0); thresholds from the noise model alone; thresholds tuned on the synthetic scenarios. **Reason:**
    - One development recording (CALS01ZNEG) contains a short disturbance that dominated the pooled quantile and made the accelerometer thresholds 2.7 times larger. With v0, the synthetic stop-and-go scenario 05 had no true-negative samples during motion.
    - The change was made after seeing the synthetic result. It is a disclosed design iteration, not blind validation. No evaluation recording entered either version.
    - Tuning on the synthetic scenarios would fit the simulator's own noise model.
  - **Decision:** Divergence recovery: if all ZUPTs of one stationary interval are gated out for 1 s, the velocity covariance is inflated by the squared residual and the update is retried once. This is logged as `recovered` and is configurable (`recovery_after_s: off`). **Alternatives considered:** no recovery; a hard velocity reset after a long rejection; a larger gate. **Reason:**
    - Synthetic scenario 16 (sharp and smooth starts): false ZUPTs during the smooth accelerations left a velocity error above the gate. Every later true stop was then rejected, and the final error reached 28 m.
    - Inflation is equivalent to admitting unmodelled velocity process noise. It keeps P PSD and the cross-covariances valid, unlike a reset.
    - Cost: a constant velocity misread as rest for more than 1 s is accepted. Scenario 17b (0.5 m/s cruise): 27.0 m without recovery, 30.8 m with. Scenario 07 (constant velocity): 26.3 m without, 21.0 m with. Both are reported, with `combined_no_recovery_ablation` as the ablation.
  - **Decision:** The S1 code received only three behaviour-preserving hooks: `output_type`, `_make_navigator` / `output_header`, and `pipeline_factory` / `algorithm` in replay and live. S2 subclasses the S1 navigator and pipeline. **Alternatives considered:** copying the S1 navigator; editing its propagation. **Reason:** One causal pipeline serves replay and live, and S1 stays the bit-identical baseline. Tests check this on synthetic data and on IMUSTATICV1, and the evaluation checks it on the full IMUSTATICV1 run against `results/baseline_ins/summary.json`.
  - **Decision:** Truth comparison in the synthetic scenarios rotates the truth by -yaw0 into the INS heading frame. **Alternatives considered:** comparing in the truth frame. **Reason:** The INS starts at yaw 0 by convention (yaw is unobservable at rest). Without the alignment, scenario 04 (initial yaw 30 deg) showed a 30 deg "error" that is a convention artifact.
  - **Decision:** The 5 h ALLAN recording is replayed only on request (`--include-long`), in combined mode, with every 50th epoch kept for the metrics. Detector statistics and update counts are kept for every epoch. **Alternatives considered:** keep every epoch; omit the recording. **Reason:** It is the noise-model source, so it is not independent evidence. Its role is disclosed in the report. Keeping 1.8 M epochs as Python rows would need several GB. The decimated sink gives the identical final metrics and detector statistics on IMUSTATICV1 (checked).
- **Results / measurements:**
  - **Observed** (PC, offline replay of measured recordings, profile B, full configuration; `results/zupt_zaru_ins/report.md`):
    - **IMUSTATICV1** (regression dataset, used in S1; at rest; 570.55 s after the 30 s startup window; all modes read the identical calibrated stream):
      - baseline mode = S1 exactly: 20,785.5 m horizontal, 273.3 m vertical, 122.2 m/s, yaw +3.4216 deg, 3D attitude change 4.587688 deg; position difference to `results/baseline_ins/summary.json` 0.000 m;
      - combined: 0.0072 m horizontal, 0.0017 m vertical, yaw +0.016 deg, attitude change 0.043 deg. Horizontal 0.001 / 0.001 / 0.002 / 0.007 m at 60 / 120 / 300 / 570.55 s, against S1's 6.6 / 100 / 2,390 / 20,786 m;
      - ZUPT only: 0.0071 m, yaw -0.957 deg (vertical gyro bias unobservable without ZARU);
      - ZARU only: 725 m horizontal, 9.9 m vertical, yaw +0.035 deg (tilt and velocity unobserved);
      - hard-reset ablation: 0.110 m.
      - Updates (combined): ZUPT 5,690/5,690 accepted, mean NIS 0.18; ZARU 567/568, mean NIS 2.80; no PSD violation; no recovery.
      - Detector: STATIONARY 99.7 % of the run, 2 exits. At 286.6 s, accel_change crossed 0.022 m/s^2 by slow drift against the entry reference. At 569.95 s, a real disturbance (norm deviation -0.22 m/s^2, gyro 0.17 deg/s) occurs in the last 0.6 s; the final speed of 0.020 m/s includes it. At the last stationary sample the speed was 0.002 m/s.
      - Final bias estimates: gyro (-0.0006, 0.0011, 0.0086) deg/s; accelerometer (0.0021, 0.0023, -0.0003) m/s^2.
    - **Detector on the evaluation partition:**
      - 10 rest recordings (calibration set 3, tilt recordings): stationary fraction 0.965-0.991 against the protocol label.
      - 8 motion and 2 diagnostic recordings: the 7 that pass the startup window have 0 stationary samples while |w| > 5 deg/s. That gyro-derived reference is not independent, so no confusion matrix is claimed.
      - The other 3 fail the startup window.
    - **Rotation recordings:** 14 of 23 navigate; 9 fail the startup window, as in S1.
      - Combined mode leaves the rotation angle within 0.001-0.20 deg of S1.
      - After the motion, the speed returns to 1-7 mm/s, against 2.1-19.4 m/s for S1.
      - Divergence recovery fired in 5 recordings.

      No position accuracy is claimed (hand-held, no truth).
    - **ALLAN 5 h** (noise-model source, long-duration behaviour only; combined): 0.556 m horizontal, 0.289 m vertical, yaw -0.048 deg after 5.00 h; yaw sigma 0.77 deg; ZUPT 179,197 accepted; ZARU 17,900 accepted and 14 gated.
      - Start: the detector first entered STATIONARY at 33.7 s and stayed from 70 s on, because the accelerometer norm deviation (0.04-0.05 m/s^2) and the motion energy exceeded the thresholds after the cold power-on. Most of the drift accrued in that period: 0.29 m at 60 s, 0.55 m at 600 s.
      - Exits: 8 of 11 by accel_change drift (one per 100-2,700 s).
    - **PC benchmark** (Windows, Python 3.11.4, 57,000 IMUSTATICV1 samples, per sample including calibration):
      - pipelines: baseline mean 182 us, p99 257 us, max 5.3 ms; combined mean 234 us, p99 674 us, max 7.7 ms (all maxima below the 10 ms target, on this PC only);
      - components: ZUPT update 367 us, ZARU update 371 us, detector 18 us, covariance propagation 108 us;
      - peak Python allocation about 1.0 MiB.
      - **The Pi was not measured.**
  - **Simulation** (synthetic scenarios with the filter's own noise model; `synthetic_*.csv`):
    - **Drift removed where the stops are found** (final horizontal error, combined vs. S1 baseline):
      - long rest: 0.006 m vs. 5,270 m; with gyro bias drift: 0.003 m vs. 5,214 m;
      - inclined rest: 0.002 m vs. 384 m;
      - stop-and-go: 0.027 m vs. 121 m (oracle 0.015 m);
      - square with stops: 0.037 m vs. 41 m;
      - short bursts: 0.12 m vs. 11 m;
      - transitions: 1.66 m vs. 41 m (oracle 0.018 m; without recovery 28.4 m).
    - **Honest failures:**
      - 03: accelerometer bias step of 0.075 m/s^2 after startup. No stop is detected: 31.0 m = baseline (oracle 0.14 m).
      - 14 / 15: temperature-like bias drift; noise x1.5 with biases. Recall 0.17 / 0.025; 1,224 m / 542 m (baseline 3,233 / 3,768 m; oracle 0.05 / 0.15 m).
      - 11a / 11b: vibration at the stops. Entry latency 14.7 s / recall 0.04; 0.66 / 2.70 m.
      - 06, 07, 17b, 17c: slow back-and-forth, constant velocity, 0.5 m/s cruise, 0.02 m/s creep. Classified stationary for 46 / 40 / 60 / 64 s; 07 ends at 21.0 m, 17b at 30.8 m (above ZARU-only, 2.0 m), 17c at 1.24 m.
      - 08: rotation at 0.1 deg/s. Classified stationary; ZARU NIS 39.7; 0.23 m.
      - Hard reset (ablation): 1.02 m on stop-and-go, against 0.027 m for the update.
    - **Monte Carlo** (25 runs of the square with stops; seeds 2026121400 + run; biases drawn from the noise model):
      - Oracle detector: ANEES/dof position 0.19, velocity 0.41, attitude 0.64, gyro bias 1.01, accelerometer bias 0.88, full 0.70, so conservative. ZUPT NIS mean 0.10 (R is a robot design value; the simulated stops are exactly still), ZARU NIS mean 2.03.
      - Runtime detector: full ANEES/dof 8.4.
        - 6 runs detect no stop, because the drawn vertical accelerometer bias of 0.044-0.076 m/s^2 exceeds the 0.042 m/s^2 norm threshold. These runs are unaided but consistent (0.27-1.46 sigma).
        - 1 run (bias -0.041 m/s^2) detects intermittently and ends at 12.7 m = 19 sigma. It dominates the mean.
        - The other 18 runs end within 0.69 sigma.
    - **Update-rate ablation** (oracle detector): ZUPT every 0.01 s without the R inflation raises the stop-and-go velocity NEES from 0.72 to 1.14 and shrinks the final velocity sigma from 0.003 to 0.001 m/s. At 0.1 s and 1 s the inflation factor is 1.
    - **Unobservable states over 300 s at rest:** the horizontal sigma grows (0.013 -> 0.077 m) and is never reset. The yaw sigma grows to 3.3 deg with ZUPT only and 0.16 deg combined. The vertical gyro-bias sigma stays at 0.0119 deg/s without ZARU.
    - **Threshold sensitivity:**
      - x0.5: nothing is detected.
      - x0.75: the worst real rest recording drops to 0.
      - x1.5-x3: synthetic F1 0.72 against 0.66, with more false stationary time (99-109 s against 84 s on the subset).

      The derived x1 is kept: it was derived before the sweep, and the sweep is reported, not used for tuning.
    - **Live = replay:** the simulated-sensor live run produces a navigation CSV identical to its offline replay (test).
  - **Theoretical expectations** (numerical observability with the runtime matrices; every theoretical unobservable direction is in the null space, and together they span it):
    - ranks: static ZUPT 8, ZARU 3, combined 9 (level or tilted); two stops 90 deg apart in yaw: combined 11, ZUPT 10;
    - position and yaw are never observable;
    - the tilt / horizontal accelerometer-bias pair is separable only after a heading change.
  - **Verification:**
    - Full IMU suite on the PC (Windows, Python 3.11.4): 285 tests, OK, 4 skipped (the same 4 as before: allantools not installed, 3 POSIX-signal recorder tests). That is the 238 of S1 plus 47 new ones.
    - Two full runs in this session passed, the second after the last code change: 285 tests, OK, 4 skipped, 119 s. No intermittent failure was observed. The intermittent calibration error mentioned in the task has no identified root cause and is not claimed fixed.
    - `validate`: config sha256 916507228e..., partitions 25 development / 22 evaluation, no overlap.
    - Script syntax checked (PowerShell parser, `bash -n`); `zupt.ps1 validate` and `zupt.ps1 report` run.
    - The complete evaluation (`evaluate --include-long`, 21.7 min) ran twice with identical deterministic results. All 33 output checksums in `analysis_manifest.json` verify.
    - `python tools/worklog_guard.py check` exits 1 only because of pre-existing local files over 50 MB that are not part of this change: the raw ALLAN recording (gitignored) and the J-Link installers under `raptor/UWB/`. Both LOG files gain lines only (0 deleted). `git diff --check` is clean.
    - The Pi suite was not run.
  - **Unverified imported claims:**
    - The task's historical numbers (S1 Profile B checkpoints, 238 tests, 9 of 23 startup failures) were checked and match.
    - The task's statement that one calibration test fails intermittently was not reproduced in this session.
- **Problems / open questions:**
  - **Live and timing:** the live runner is implemented but not hardware-validated; the Pi CPU time is not measured.
  - **No moving-robot validation:** there is no moving-robot dataset with ground truth, so the S2 accuracy in motion is unknown.
  - **Quiet-table thresholds:** robot vibration and motor noise will need a re-derivation on robot development recordings.
  - **The norm test compares |f| with g:** a residual vertical accelerometer bias near or above 0.042 m/s^2 hides the stops (03, Monte Carlo). After a cold start, warm-up delays the detection (ALLAN).
  - **The accel_change reference is fixed at entry:** slow drift splits long stops into pieces (0.3 s gaps).
  - **Inherent ambiguity:** constant velocity and slow rotation below the thresholds are indistinguishable from rest for an IMU-only detector. Divergence recovery makes a long false stop worse (17b).
  - **Provisional values:** sigma_zupt (0.01 m/s) and tau (0.1 s) are design values, and the bias random-walk K values remain provisional upper bounds.
- **Next steps:**
  - **On the Pi (with authorization):** deploy, then run `./scripts/zupt.sh test`, `./scripts/zupt.sh benchmark` and a stationary `./scripts/zupt.sh live --duration-s 600` with the recorder stopped. Replay the session on the PC.
  - **Detector:**
    - try a startup-referenced norm test (|f| against its startup-window mean) and a slowly updated accel_change reference on the development partition;
    - re-derive the thresholds on robot recordings (development partition) with motors running.
  - **Stage S3:** non-holonomic constraints for the differential-drive robot, through the same `Measurement` interface. They also address part of the constant-velocity ambiguity.
  - **Stage S7:** record motion sessions with independent ground truth and measure the mounting.

### 2026-12-13 - Classical strapdown INS baseline (IMU stage S1): implementation, evaluation, live runner
- **Record ID:** maa-2026-12-13-baseline-strapdown-ins
- **Source:** Claude Code; work date 2026-12-13; user task "RAPTOR - Stage 1: Classical Strapdown INS Baseline" (pasted task document). Follows maa-2026-12-13-imu-calibration-infrastructure (commit 6bab82c). Data: IMUSTATICV1 and the 23 registered rotation recordings of 2026-12-12, recorded and downloaded by the user (roles in `raptor/IMU/configs/calibration/experiments.yaml`).
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:**
  - Implemented the unaided quaternion strapdown INS in `raptor/IMU/algorithms/baseline_ins/`. Navigation is standard library + PyYAML, so it runs on the Pi; the covariance is optional and needs numpy. Modules:
    - `quaternion.py`: Hamilton product, scalar first, active rotation; exact exponential map with a series below 1e-3 rad; Euler ZYX; yaw unwrapping;
    - `mechanization.py`: midpoint rotation vector with an optional two-sample coning term; trapezoidal velocity and position; `a_N = R f + (0, 0, -9.80665)`;
    - `initialization.py`: stationary 30 s window, roll and pitch from gravity, yaw 0 relative;
    - `navigator.py`: `StrapdownNavigator` with the timestamp and integrity policy, and `NavigationPipeline` (raw -> `ImuCalibrator` -> navigator), the same object for replay and live;
    - `covariance.py`: 15-state error covariance (dp, dv, dtheta, dbg, dba) with exact discrete propagation, from `calibration.NoiseModel`;
    - `state.py`, `config.py` (strict loader of `configs/ins/baseline_ins.yaml`), `replay.py`, `live.py`, `cli.py`.
  - Evaluation in `raptor/IMU/analysis/navigation_evaluation/`:
    - `synthetic_suite.py`: 20 deterministic scenarios with truth, pure Python. The generators in `analysis/synthetic_motion.py` are independent of the navigator.
    - `metrics.py`, `figures.py`, `study.py`, `report.py`: numpy and matplotlib, PC only.
    - `benchmark.py`: pure Python.
    - Outputs: `raptor/IMU/results/baseline_ins/` (report, summary, 3 small CSVs, 8 figures, manifest, PC benchmark).
  - Scripts `scripts/ins.ps1` (PC) and `scripts/ins.sh` (Pi).
  - 66 new tests: `tests/test_ins_core.py`, `test_ins_pipeline.py`, `test_ins_covariance.py`, `test_ins_synthetic.py`, `test_ins_replay.py`, `test_ins_live.py`.
  - `.gitignore`: `datasets/live_ins/` ignored, `results/baseline_ins/*.csv` kept.
  - Docs: `algorithms/baseline_ins/README.md` (replaces the placeholder), `RESEARCH.md` (S1 status), the IMU README (Turkish section), `datasets/README.md`, the IMU LOG and this README.
  - No calibration coefficient, calibration module file, recorder or raw recording was changed. The Pi was not accessed, and no hardware-facing command was run.
  - Commands, in `raptor/IMU`: `python -m algorithms.baseline_ins evaluate --allow-experimental`, `python -m algorithms.baseline_ins replay IMUSTATICV1`, `python -m unittest discover -s tests -t .`.
- **Decisions:**
  - **Decision:** Midpoint (trapezoidal) rotation vector with the exact exponential map, normalized every step; trapezoidal velocity and position; coning term optional and off by default. **Alternatives considered:** first-order quaternion update; RK4; coning correction on by default. **Reason:** The scheme is exact for constant rate and acceleration and second order otherwise (measured ratio 4.00 when halving dt), and it is cheap in pure Python. The coning term halves the attitude error only under sustained coning (0.071 -> 0.036 deg in 10 s at 10 deg / 1 rev/s), which a slow ground robot does not produce. It stays configurable and tested.
  - **Decision:** Navigation in pure Python; the covariance is a separate optional numpy component; the live runner imports no analysis package. **Alternatives considered:** numpy throughout; no covariance. **Reason:** The Pi has no numpy. Later stages need P (ZUPT/ZARU updates). A test enforces that navigation-only mode loads no numpy, matplotlib, pandas or scipy.
  - **Decision:** Integrity policy:
    - dt comes from the integer sensor timestamps;
    - duplicates, backward timestamps and non-finite samples are skipped;
    - a step longer than one period and up to 50 ms (configurable) is integrated with the true dt and latches DEGRADED;
    - a longer step is not integrated and sets INVALID;
    - a saturated gyro sample sets INVALID, and a saturated accelerometer sample is skipped and bridged;
    - there is no automatic recovery: only a new stationary initialization (new segment, new origin) resumes.

    **Alternatives considered:** bridge every gap; reset or resume after a gap; clip saturated values. **Reason:** The task forbids silent bridging and treating later valid samples as restoring lost accuracy. The rotation during gyro saturation is unknowable. 50 ms (5 samples) keeps the linear interpolation error small for slow motion.
  - **Decision:** Profile A initializes from its own 30 s window with profile B's stationarity thresholds, except the accelerometer-norm limit (1.2 m/s^2), and applies no gyro correction. **Alternatives considered:** reuse profile B's startup result; skip the checks for A. **Reason:** The task requires an equivalent stationary initialization without corrections. The raw norm error on IMUSTATICV1 is 0.45 m/s^2, above B's 0.15 m/s^2 limit.
  - **Decision:** Startup samples are never integrated. The window-closing sample is the first epoch (t = 0, p = 0, v = 0), and yaw = 0 is a relative reference. **Alternatives considered:** start at the first sample after the window; integrate the window. **Reason:** The task requires navigation time to start at the first valid sample after initialization. Absolute heading is not observable.
  - **Decision:** P0 includes the leveling correlation between tilt and accelerometer bias (`dtheta_h = M C0 dba / g`).
    - Initial bias sigmas: from the noise model for B and C; datasheet tolerances for A (5 deg/s, 60 mg).
    - The bias random walk K uses the provisional upper bounds, labelled provisional; the bias instability B is not used as process noise.

    **Alternatives considered:** diagonal P0; B converted to a random walk. **Reason:** A diagonal P0 would predict drift from a bias that leveling has already absorbed (a test shows the correlation cancels it exactly). The task forbids converting B to a random walk.
  - **Decision:** Rotation recordings are scored by the accumulated rotation about the navigation vertical, from quaternion increments, 1 s after the last sample above 5 deg/s; the end-of-recording value is reported alongside. **Alternatives considered:** Euler yaw at the end of the recording. **Reason:** ZYX yaw is singular at pitch +-90 deg (sensor x up). After the hand rotation, slow handling added up to 4.8 deg (GZVALN180), which is not part of the reference.
  - **Decision:** Profile C (experimental) is evaluated offline only with the explicit `--allow-experimental` flag, as the task's optional comparison; profile B remains the default. **Alternatives considered:** omit C. **Reason:** The task asks for A, B and optionally C, and C needs explicit authorization by design.
  - **Decision:** The live runner reuses `acquisition/` unchanged: driver, FIFO reader, timestamp manager, CSV writer, events, and the shared I2C sensor lock. It records the raw samples in recorder format next to `navigation.csv`. **Alternatives considered:** a new driver; reading the recorder's growing file. **Reason:** There is no conflicting driver, and the recorder and the INS can never own the IMU at the same time. A simulated session replays to a bit-identical navigation.csv.
- **Results / measurements:**
  - **Observed** (PC, offline replay of measured recordings; raw checksums verified before and after every replay):
    - IMUSTATICV1, profile B, 570.55 s of navigation (57,056 epochs, 3,000 startup samples, status ok, no gap):
      - final position (-9853, 18302, -273) m: horizontal drift 20,786 m, vertical 273 m, position RMSE 7,466 m;
      - final speed 122 m/s;
      - roll change -2.60 deg, pitch change -0.20 deg, relative yaw +3.42 deg;
      - 3D orientation change 4.587688 deg; the independent numpy integration of the same calibrated rates differs by 1.7e-12 deg (published calibration-study value 4.5876875);
      - gravity residual at the first epoch 0.019 m/s^2;
      - the attitude-change term carries 100 % of the horizontal drift; mean residual rate (-0.0054, -0.0003, +0.0060) deg/s;
      - checkpoints of the horizontal drift: 0.22 / 3.2 / 6.6 / 100 / 2,390 / 20,786 m at 10 / 30 / 60 / 120 / 300 / 570 s.
    - Profile C: 20,940 m horizontal and 4.5965 deg orientation change.
    - Profile A: 812 km horizontal, 582 km vertical and 168 deg orientation change (uncorrected bias about 1.1 deg/s).
    - Covariance (B): final 1-sigma horizontal 62.6 km per axis, attitude 7.0 deg; actual error 0.06-0.46 sigma at the checkpoints, so the covariance is conservative. Health: PSD, maximum asymmetry before symmetrization 6e-8.
    - Rotation recordings: 14 of 23 navigated. The other 9 are rejected by the startup checks because they move in the first 30 s.
      - Profile B against the calibration study's projected-rate angle: median |difference| 0.029 deg, 12 of 14 within 0.2 deg, maximum 4.3 deg (GXCALN02, a diagnostic recording with a saturated accelerometer sample, marked degraded).
      - Against the hand references: mean |error| 1.04 % (max 1.84 %) with B, 0.65 % (max 2.14 %) with C.
    - PC benchmark only (Windows, Python 3.11.4, per sample including calibration): navigation only mean 28.3 us, median 30.0, p95 33.0, p99 38.3, max 4,677 us; with covariance mean 151.4, p95 162.5, max 7,924 us. Peak Python allocation about 0.94-0.97 MiB.
    - **The Pi was not measured.**
  - **Simulation:**
    - Synthetic suite (full pipeline: inverted profile B, a raw gyro offset removed by the startup window, 30 s prefix): 20/20 scenarios pass.
      - Exact cases at round-off: at most 5e-10 m and 5e-12 deg.
      - Second-order cases at 100 Hz: up to 5.4e-4 m and 1.05e-3 deg; ratio 100 / 200 Hz = 4.000 in every case.
      - A 720 deg turn at 240 deg/s unwraps to 720.0000 deg.
      - Accelerometer bias follows `b t^2 / 2` exactly. With the bias present at leveling, the horizontal part is absorbed.
      - Gyro bias matches the analytic `g (t/b - sin(bt)/b^2)` to 5e-5 relative.
      - Noise: Monte Carlo NEES 6.51 over 30 runs (99 % interval 4.50-7.75).
      - Fault cases: 30 ms gap -> degraded; 260 ms -> invalid and frozen; duplicate -> identical output; backward timestamp, non-finite and accelerometer saturation -> skipped and degraded; gyro saturation -> invalid.
    - Live runner against the register-level simulated sensor with a fake clock: profile A runs at 100 Hz output and replays bit-identically. Profile B's startup is rejected (exit 2), as the simulated scene has a 0.44 m/s^2 norm error. A held sensor lock is refused (exit 3).
  - **Theoretical expectations:**
    - A 1 deg tilt error leaks 0.171 m/s^2 of gravity, about 0.31 km of error after 60 s.
    - A constant horizontal gyro bias b gives `g b t^3 / 6`; the mean residual rate predicts (-2.6, 23.7) km against the measured (-9.9, 18.3) km. The order agrees, and the bias is not constant.
    - Neglected: Earth rotation (0.0042 deg/s), Coriolis and transport rate.
  - **Verification:**
    - Full IMU suite on the PC (Windows, Python 3.11.4): 238 tests, OK, 4 skipped (allantools not installed; 3 POSIX-signal recorder tests). That is the 172 tests that existed before this task (same count as in 6bab82c; baseline run at the start of this session: 172 OK, 4 skipped) plus 66 new ones.
    - Two consecutive full runs passed. No intermittent failure was observed, and no unresolved intermittent IMU test failure is recorded in LOG.md.
    - `tools` tests 7 OK. CLI and script smoke tests (validate, show-config, replay, startup rejection exit 2) passed.
    - The Pi test suite was not run.
  - **Unverified imported claims:** The task document's robot envelope (about 5 m radius, up to 30 min, slow motion with stops and turns) was not verified. The hardware description (Pi 4, MPU6500, 100 Hz, +-2 g, +-250 deg/s) matches the recording metadata.
- **Problems / open questions:**
  - The live runner is implemented but not hardware-validated. Pi CPU time, memory and real-time behaviour are not measured.
  - There is no dynamic dataset with independent ground truth, so the moving-robot accuracy of S1 is unknown.
  - The mounting is assumed (identity), and the lever arm is not applied.
  - The K values are provisional, and the linearized covariance is meaningless for profile A after seconds.
  - Gyro saturation ends a run (conservative): turns above 250 deg/s are not supported.
- **Next steps:**
  - With authorization: deploy, then on the Pi run `./scripts/ins.sh test`, `./scripts/ins.sh benchmark --no-covariance`, and a stationary `./scripts/ins.sh live --duration-s 600 --covariance off` session with the recorder stopped; replay that session on the PC.
  - Stage S2:
    - add a stationary detector (accelerometer variance plus gyro magnitude, or SHOE) in a subclass using `_after_propagation`;
    - add ZUPT (velocity = 0) and ZARU (rate = 0, observes the gyro bias) as error-state updates on this covariance, with thresholds from the noise model tuned on labelled sessions that are not used for evaluation;
    - compare against S1 on IMUSTATICV1 and on future dynamic data, leaving the S1 baseline unchanged.
  - Measure the mounting; record motion sessions with ground truth (S7).

### 2026-12-13 - MPU6500 calibration infrastructure: profiles, startup gyro bias, reproducible calibration study
- **Record ID:** maa-2026-12-13-imu-calibration-infrastructure
- **Source:** Claude Code; work date 2026-12-13; user task "RAPTOR - Complete IMU Characterization and Calibration Infrastructure" (pasted task document). Data: the calibration recordings of 2026-12-12 (six-position sets CALS01-03, inclined poses CALTILT*, rotations GX*/GY*/GZ*, static IMUSTATICV1), recorded and downloaded by the user; roles in `raptor/IMU/configs/calibration/experiments.yaml`. The historical coefficients and results come from the task document (a manual analysis of 2026-12-12/13 whose scripts were not preserved). Follows maa-2026-12-12-mpu6500-characterization.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:**
  - Built the shared calibration stage `raptor/IMU/calibration/` (standard library + PyYAML, so it runs on the Pi). It has: profile loading and validation (A raw baseline, B validated default, C experimental gyro scale, opt-in only); `ImuCalibrator` with per-sample correction, status, reset and metadata export; a 30 s startup gyro-bias estimator with stationarity checks; `RawImuSample`/`CalibratedImuSample` with quality flags; a timestamp checker (gaps, duplicates, shared FIFO read times); a sensor-to-body mounting transform with rotation/quaternion validation and gravity alignment; a noise model with SI conversions; a disabled temperature interface; and an offline replay that verifies raw checksums before and after and refuses to write into raw folders.
  - Configurations: `configs/calibration/profiles/*.yaml`, `experiments.yaml` (dataset roles), `analysis.yaml` (study settings, quality criteria, historical values), `configs/mounting/assumed_identity.yaml`, and `configs/noise/mpu6500_noise_model.yaml` (values of the 5 h run with provenance).
  - Wrote the reproducible PC study `raptor/IMU/analysis/calibration_study/` (numpy): accelerometer fit and independent validation, gyro rotation analysis with quality diagnostics, variants, window and timing sensitivity, IMUSTATICV1 startup bias and stationary drift, 9 figures, JSON/CSV and a generated report. Outputs are in `raptor/IMU/results/calibration_study/`.
  - Added the entry scripts `scripts/calibration.ps1` (Windows) and `scripts/calibration.sh` (Pi), and 73 tests (`tests/test_calibration_runtime.py`, `test_calibration_study.py`, `test_calibration_regression.py`, `calibration_fixtures.py`).
  - Documentation: `raptor/IMU/CALIBRATION.md` (report, inventory, limitations) and `calibration/README.md` (guide). Updated `RESEARCH.md` (steps 3-4 done; architecture and stages 1-7), the IMU, dataset, results and algorithm READMEs, and the IMU LOG.
  - Also committed with this work: the pre-existing `download.ps1` changes of the user that catalog these recordings (`datasets/manifest.json`, 47 added entries, no existing entry changed) and their `results/<id>/validation.json` reports.
  - No recording was made, the Pi was not accessed, raw data were not changed, and the recorder was not modified.
  - Commands, in `raptor/IMU`: `python -m analysis.calibration_study all`, `python -m unittest discover -s tests -t .`, and `python -m calibration validate|startup-check|compare IMUSTATICV1`.
- **Decisions:**
  - **Decision:** Diagonal accelerometer model only (bias and scale per axis), with the historical coefficients as the validated default. **Alternatives considered:** a full 3x3 matrix with non-orthogonality. **Reason:** The poses were placed by hand with 1.3-3.1 deg tilt, so off-diagonal terms cannot be separated from placement. The task forbids invented cross-axis terms.
  - **Decision:** Estimate the gyro bias in every session from a 30 s stationary startup window, and refuse to apply it when a stationarity check fails (status `startup_failed`, samples not `ready`). **Alternatives considered:** a stored bias; averaging the window without checks. **Reason:** Biases before the 23 turns spread by 0.15 / 0.17 / 0.58 deg/s (x / y / z) at 26.9-29.1 degC. A bias taken during motion would corrupt every later integration.
  - **Decision:** Keep the default gyro scale at 1. The candidate scales stay only in the experimental profile C (opt-in) and are not promoted. **Alternatives considered:** enable them by default; re-fit new scales. **Reason:** Independent validation is mixed (x better, y and z worse). The deviations (-0.8 to +0.5 %) are as large as the window, direction and misalignment effects. No rotation recording passes the mechanical quality criteria.
  - **Decision:** Two packages: a pure-Python runtime module (`calibration/`) and a numpy offline study (`analysis/calibration_study/`). The recorder does not import either. **Alternatives considered:** numpy in the runtime; calibration inside the recorder. **Reason:** The Pi has no numpy, and raw acquisition must stay independent of processing.
  - **Decision:** Fix dataset roles in one registry and enforce them in code (`DatasetLeakageError` when validation or excluded data would enter a fit). **Alternatives considered:** a naming convention only. **Reason:** Validation results must stay independent of the fit.
  - **Decision:** Rotation windows with hysteresis: motion is detected above 2 deg/s and extended until the rate falls to 0.3 deg/s. The single-threshold definition stays in the 54-definition sensitivity grid and is reported as a named variant. **Alternatives considered:** single threshold only, which is closer to the historical numbers. **Reason:** A synthetic smooth turn lost 0.05 deg on 180 deg with the single threshold, and up to 3.8 deg on 360 deg with a 5 deg/s threshold. The change moves the real-data results slightly away from the historical values, so it is not a tuning towards them.
  - **Decision:** Keep the nominal 10 ms time base for every reproduced result and report effective-rate variants separately. Do not overwrite the historical profile C coefficients with the reproduced ones. **Alternatives considered:** switch to the effective rate (100.09-100.10 Hz); update the profile with the new fit. **Reason:** The task forbids silently changing the historical time base or values. The effect is about 0.09 %, and the scale differences are within the window sensitivity.
  - **Decision:** Hash configurations as SHA-256 over LF-normalized text. **Alternatives considered:** a raw file hash. **Reason:** The Windows checkout uses autocrlf, and a raw hash would differ between PC and Pi for the same profile.
  - **Decision:** One `CALIBRATION.md` (report, dataset inventory, limitations) plus the module guide, instead of the seven suggested files. The Turkish operating guide gets a Turkish section. **Alternatives considered:** separate files per topic; translate the guide. **Reason:** The task asks to reuse documents and avoid redundancy. The operating guide was Turkish by an earlier decision (maa-2026-12-12-imu-long-static-acquisition).
- **Results / measurements:**
  - **Observed** (PC replay of the raw counts; checksums of all 47 registered recordings verified):
    - Accelerometer fit (SET01 + SET02): bias 0.416504 / 0.080752 / 0.277666 m/s^2, scale 1.00174803 / 1.00182634 / 1.02279698.
    - Accelerometer validation, norm error: SET03 0.323392 -> 0.014529 m/s^2; inclined poses (CALTILT01R2, 02, 03, 04) 0.360055 -> 0.027571 m/s^2; IMUSTATICV1 per sample after the startup window 0.447845 -> 0.018206 m/s^2 (mean |a| 9.806568). CALTILT01 is excluded (wrong placement).
    - Startup bias (IMUSTATICV1, 3000 samples, accepted): +1.123247 / +0.102651 / -1.144226 deg/s. Residual mean over the following 570.55 s: -0.00539 / -0.00031 / +0.00597 deg/s. Board pitched 8.3 deg.
    - Stationary integration after 570.55 s: raw z -649.432443 deg (RMSE 375.099084); bias-corrected z +3.405966 deg (RMSE 1.825670); about the measured vertical +3.807966 deg (RMSE 2.045938); 3-D attitude error 4.59 deg. Checkpoints for z at 60 / 120 / 300 / 570 s: +0.52 / +0.77 / +1.70 / +3.40 deg.
    - Gyro scales (direction-balanced, fit recordings only): 0.991779 / 1.004915 / 1.003058 (historical 0.991975 / 1.004855 / 1.003110). Window sensitivity: 0.98840-0.99247 / 1.00478-1.00687 / 1.00052-1.00306.
    - Validation RMSE, bias only -> with the historical scale: x 1.183 -> 0.780, y 0.950 -> 1.074, z 1.951 -> 2.187 deg (historical 1.177 -> 0.777, 0.927 -> 1.043, 1.929 -> 2.154). The same direction holds with causal bias, projected rate and single-threshold windows.
    - Mechanical quality: no X, Y or Z recording passes every criterion. Fit runs show 4-9 deg of transverse motion and up to 18 deg of reverse rotation. Axis misalignment is 2.8-3.7 deg for Y and 5.5-5.7 deg for Z.
    - Reproduction: the accelerometer, static-drift and startup values match to the printed digits (largest difference 5.9e-7 m/s^2, a rounding of the printed bias z). The gyro scales differ by -1.96e-4 / +6.0e-5 / -5.2e-5, and the validation RMSE by up to 0.033 deg. The historical z scale is 4.8e-5 above the sensitivity range; the x and y scales are inside it.
  - **Simulation:** On synthetic recordings in the recorder format, the study recovers a known accelerometer bias and scale and a known gyro scale (1.004 within 1.5e-4). It also reproduces the cos(tilt) loss of a 5.5 deg misaligned axis, separates offline from causal bias on a drifting bias, and detects 40 deg of reverse rotation.
  - **Theoretical expectations:** A 5.5 deg axis tilt reduces the main-axis angle by 0.46 %, larger than the z scale estimate. The nominal time base overstates angles by about 0.09 % at 100.09 Hz. Earth rotation (0.0042 deg/s) is the order of the residual bias.
  - **Verification:**
    - Full IMU suite on the PC (Windows, Python 3.11.4): 172 tests, OK, 4 skipped (allantools not installed; 3 POSIX-signal tests). That is the 99 existing tests plus 73 new ones.
    - Real-data regression tests: 6 of 6 passed.
    - CLI and script smoke tests on IMUSTATICV1 passed. Profile C without opt-in is refused.
    - Raw checksums were verified by every study run.
    - The Pi test suite was not run (no Pi access in this session).
  - **Unverified imported claims:** The historical values and the descriptions of the mechanical setup come from the task document. GZCALN03 and GZVALP90 are listed as excluded from the registry description; they are not on the PC and were not inspected.
- **Problems / open questions:**
  - The historical gyro window definitions are unknown, so the gyro reproduction is close but not exact.
  - The runtime module has been used on recordings only, not on a live stream.
  - The mounting on the robot is not measured (identity assumed), and the lever arm is unknown.
  - No dynamic data exist, so dynamic accuracy, g-sensitivity and the effect of the scale in motion are untested.
  - The raw recordings still have no Drive copy.
- **Next steps:**
  - Stage 1 of `raptor/IMU/RESEARCH.md`: a quaternion strapdown INS in `algorithms/baseline_ins/` on the `ImuCalibrator` stream (profile B), initialized from the startup window (roll and pitch from gravity, yaw 0), with an error-state covariance from `NoiseModel`. Tests: synthetic zero/constant-rate inputs and the IMUSTATICV1 replay (expected attitude error 4.59 deg after 570 s).
  - With authorization, deploy and run `./scripts/calibration.sh test` and `startup-check` on the Pi.
  - Measure the IMU mounting on the robot, then record motion sessions with independent ground truth (stage 7).

### 2026-12-12 - MPU6500 static error characterization from the 5 h recording
- **Record ID:** maa-2026-12-12-mpu6500-characterization
- **Source:** Claude Code; work date 2026-12-12; user task "MPU6500 Experimental Error Characterization" (pasted task document). Follows maa-2026-12-12-imu-long-static-acquisition. Data: `ALLAN_MPU6500_5H_20261212_025715` (recorded and downloaded by the user). References: MPU-6500 Product Specification PS-MPU-6500A-01 rev 1.3; NIST SP 1065 (Table 5); source code of RINS-W and AI-IMU on GitHub; full list in the report.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Wrote a reusable PC analysis, `raptor/IMU/analysis/characterize.py` with the package `analysis/characterization/` (checksums and integrity, time base, rolling statistics, warm-up and temperature regression, overlapping Allan deviation, PSD, correlation, vibration and step events, static drift, candidate noise model, figures, report), its configuration, a PowerShell wrapper (`scripts/characterize.ps1`) and 30 tests. Ran it on the full-rate CSV; results are in `raptor/IMU/results/ALLAN_MPU6500_5H_20261212_025715/characterization/` (start with `report.md`). Added the operator's statement to `operator_notes.yaml` and a hand-written `interpretation.md`. No new data were recorded, the Pi was not used, raw data were not changed, and no parameter of a running estimator was changed. Command: `python -m analysis.characterize ALLAN_MPU6500_5H_20261212_025715` in `raptor/IMU`.
- **Decisions:**
  - **Decision:** Use the effective rate (slope of the FIFO read time against the sample index, 100.0913 Hz) for every averaging time, frequency and integration; state that sampling jitter was not measured. **Alternatives considered:** nominal 100 Hz; statistics of `t_nominal_ns` steps. **Reason:** The nominal column is a sample counter with a constant step by construction; its spread is zero whatever the sensor does.
  - **Decision:** Report a noise parameter only where the local Allan slope matches its theory over a minimum range of tau; otherwise "not identifiable", with an upper bound where one exists. **Alternatives considered:** a least-squares fit of all five components to every curve. **Reason:** The fit always returns numbers, also for components that are not there. It is kept as a cross-check only.
  - **Decision:** Bound the random walk K with one-sided 99 % limits. **Alternatives considered:** the 68 % interval used at first. **Reason:** On 40 synthetic signals the first version excluded the true K in 28 %; the new one in none.
  - **Decision:** Start the steady region at 53.3 min (after the last time that the temperature slope exceeded 0.05 C/min), not at the first settling (15.6 min). **Alternatives considered:** 15.6 min; a fixed 60 min. **Reason:** A temperature drop of about 0.5 C at 45-50 min would otherwise be inside the steady data.
  - **Decision:** Drift test on later data than the calibration (parameters from 0-90 min, evaluation on 90-300 min); warm-up separately with alternating blocks, labelled as interpolation. **Alternatives considered:** fit and test on the whole record. **Reason:** Testing on the fitted data would overstate every correction.
  - **Decision:** Add method B2 (bias from the 60 s at rest before each window) and aligned variants of every bias method to the requested A-E. **Alternatives considered:** only A-E. **Reason:** A-D assume a level board and have position errors of about 900 m after 60 s from the uncalibrated accelerometer alone; the effect of the gyro correction is visible only with an aligned start.
  - **Decision:** Store candidates in `noise_model.yaml` with units and the continuous and discrete forms, and apply nothing. **Alternatives considered:** updating `fusion/` or `imu_odometry/` parameters. **Reason:** The task forbids it, and static noise is a lower limit for a moving robot.
- **Results / measurements:**
  - **Observed** (one sensor, one pose, one power-on, at rest):
    - Integrity: all 5 checksums OK before and after; files still read-only; 1,801,647 rows, no gap, no saturated sample.
    - Temperature: 25.27 C in the first 10 s, maximum 29.74 C at 36 min, 28.52 C at the end. Settled after 15.6 min (13.4-18.8 min for thresholds of 0.1-0.02 C/min), time constant 6.0 min.
    - Gyro bias, steady mean: +0.989 / -0.050 / -1.099 deg/s. Change in the first 16 min: -0.041 / -0.067 / +0.005 deg/s. Trend afterwards: +0.0165 / +0.0026 / -0.0025 deg/s per h.
    - Angle random walk 0.371 / 0.310 / 0.361 deg/sqrt(h); velocity random walk 0.068 / 0.067 / 0.112 m/s/sqrt(h). Allan and PSD agree within 4 %.
    - Bias instability: gyro 12.7 / 9.2 / 13.1 deg/h (z: low confidence); accelerometer 124 / 113 / 123 ug. Random walk K, quantization and ramp: not identifiable on any axis.
    - |f| = 10.293 m/s^2, 0.49 m/s^2 above standard gravity. Bias and scale error cannot be separated from one pose.
    - Temperature slopes of the gyro are not transferable between warm-up and steady region (x: -11 and -88 mdeg/s/C; z: sign change). Accelerometer x is consistent (-11 to -13 mm/s^2/C).
    - A 49.4 Hz vibration is on 23 % of the time (about 16 min on, 55 min off). Gyro y has four offsets of about -0.03 deg/s lasting 8-14 s; the accelerometer excludes a real rotation.
  - **Simulation** (integration of the recorded static samples; median of 210 held-out windows of 60 s):
    - Attitude error: raw 88.9 deg; constant bias 2.20 deg; bias re-measured before the window 0.27 deg; warm-up model 0.62 deg; temperature model 2.97 deg.
    - 3D position error with aligned start: raw 6164 m, constant bias 238 m, re-measured bias 21 m.
    - These are static error-growth figures, not positioning accuracy.
  - **Theoretical expectations:** The datasheet's typical noise (gyro 0.01 deg/s/sqrt(Hz), accelerometer 300 ug/sqrt(Hz)) is not exceeded (7.4-8.8 mdeg/s/sqrt(Hz), 167-270 ug/sqrt(Hz)). Its gyro scale tolerance of +-3 % would allow up to 10.8 deg of heading error per full turn; not measured.
  - **Verification of the analysis:** 30 new tests with known answers (1 skipped without allantools). On the full recording the Allan deviation equals allantools 2024.06 and the PSD equals scipy 1.17.1 within 1e-13 relative. Also run on the 5 min `SMOKE_MPU6500_5M_20261212_010149` recording to check reuse.
  - **Unverified imported claims:** The operator states that the sensor was cooled and powered again before the recording. Registers at power-on values and the 4.5 C rise are consistent with it. RINS-W and AI-IMU parameter values were read from their repositories, not tested.
- **Problems / open questions:**
  - The time from power-on to the first sample was not recorded and is unknown; the first part of the warm-up may be missing.
  - Temperature and time are strongly correlated (r = -0.93 in the steady region), so the temperature coefficients do not show causality.
  - Turn-on repeatability is unknown: gyro z differed by 0.17 deg/s from a 60 s pre-test of the same night.
  - The source of the vibration is not known (hypothesis: a compressor). The raw recording has no Drive copy yet.
- **Next steps:** One session after a 20 min warm-up with a recorded power-on time: gyro scale factor by full turns against a fixed edge (z first), then six accelerometer faces. Afterwards at least five cold power-ons of 20 min, and a driving recording with ground truth to tune the filter noise.

### 2026-12-12 - Long-duration raw MPU acquisition for IMU-only localization research
- **Record ID:** maa-2026-12-12-imu-long-static-acquisition
- **Source:** Claude Code; work date 2026-12-12; user task "RAPTOR IMU Research - MPU6050 Long-Duration Data Acquisition" (pasted task document). Register facts: InvenSense RM-MPU-6000A-00 rev 4.0; RM-MPU-9250A-00 rev 1.4 used for the MPU6500 because the TDK MPU-6500 documents returned HTTP 503; Linux `inv_mpu6050` driver (FIFO size, temperature constants).
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Created `raptor/IMU/` for the IMU-only localization research (roadmap: long static characterization, Allan deviation, calibration, dynamic data, baseline INS, RINS-W, AI-IMU, comparison, hybrid, optional dual IMU; only step 1 is implemented). Built a FIFO-based raw recorder (`acquisition/`): register-level MPU6050/MPU6500 driver with read-back, timestamp manager, FIFO reader with overflow/misalignment/stall/I2C-error handling, separate CSV writer thread, event log, sensor lock shared with `imu_odometry/i2c_guard.py`, preflight, status/stop. Added validation, manifest, catalog and basic statistics (`analysis/`), a register simulator and 69 unit tests, Pi scripts (`setup.sh`, `preflight.sh`, `record.sh`, `status.sh`, `stop.sh`, `hw_check.sh`) and PC scripts (`deploy.ps1`, `download.ps1`). Docs: `README.md` (Turkish operating guide), `RESEARCH.md`, `datasets/README.md` (format, units, frame, timestamp limits), placeholders for `calibration/` and `algorithms/{baseline_ins,rins_w,ai_imu,hybrid}`. Deployed to forge-pi `~/raptor/IMU` and ran pre-tests A-D. The 5 h recording was **not** started (the user starts it).
- **Decisions:**
  - **Decision:** Read the sensor FIFO (accel, temperature, gyro; 14-byte packets) instead of polling the data registers. **Alternatives considered:** register polling as in `imu_odometry/live.py`. **Reason:** Each sample is delivered exactly once and in order, independent of Python scheduling, and losses are visible through the overflow flag instead of silent duplicates or skips.
  - **Decision:** Take the sensor constants and the model in the experiment id from WHO_AM_I (here 0x70, MPU6500: `ALLAN_MPU6500_5H_...`); the config keeps `expected_model: MPU6050` and preflight warns. **Alternatives considered:** refuse anything but 0x68; force MPU6050 constants. **Reason:** The connected board is the one in the task's wiring. MPU6050 constants would give a wrong temperature (340 vs 333.87 LSB/C, offset 36.53 vs 21 C) and a wrong FIFO size (1024 vs 512 B), so overflows could go unnoticed.
  - **Decision:** On the MPU6500, also set ACCEL_CONFIG2 = 3 (accelerometer 41 Hz). **Alternatives considered:** leave its reset value 0 (about 460 Hz accelerometer bandwidth). **Reason:** DLPF_CFG = 3 is meant to band-limit both sensors near 42 Hz; a 460 Hz accelerometer bandwidth would alias at 100 Hz sampling.
  - **Decision:** DEVICE_RESET before configuration, read back every written register, and require zero gyro offset registers. **Alternatives considered:** write only the needed registers. **Reason:** Other programs (fusion, calibration) may have left settings or hardware offsets. Raw data must carry no hidden correction.
  - **Decision:** After an overflow, a lost packet alignment or an I2C error inside a FIFO read: reset the FIFO and start a new segment. Lost samples are estimated from the Pi clock and listed. **Alternatives considered:** FIFO stop-when-full mode; interpolating or repeating samples. **Reason:** The task forbids fabricated data. The reset restores packet alignment, and the jump in `t_nominal_ns` together with `summary.timing.gaps` makes every loss visible.
  - **Decision:** Run the recording in a tmux session under the user account, with no systemd unit. **Alternatives considered:** a system service, or `systemd-run --user` with linger. **Reason:** No system configuration change is needed (the access guide requires separate authorization for service changes). logind has `KillUserProcesses=no`, and the test below confirmed survival without SSH.
  - **Decision:** Accept the thermal label `cold` only with a given sensor power-on time, power-on register values and at most 300 s from power-on to start; otherwise refuse. Without a power-on time the label is `unknown`, and the metadata says the interval is unknown. **Alternatives considered:** a user flag alone. **Reason:** The task forbids labelling a warmed sensor as cold-start.
  - **Decision:** Keep raw recordings out of Git (folder-local `.gitignore`). Track id, location, size, SHA-256 and validation in `datasets/manifest.json`. **Alternatives considered:** Git LFS; team Drive now. **Reason:** About 250 MB per 5 h run, and the task allows no new paid storage without approval. Drive upload remains open.
  - **Decision:** A refused start writes only `run/refused.json`. `--recover-interrupted` refuses a live folder (run state, or files changed in the last 30 s). The recorder never replaces a `summary.json`/`checksums.sha256` created by another program. **Alternatives considered:** rely on the tmux-session check of `record.sh`. **Reason:** The Stage D stop test showed the failure (below); a direct second start bypasses `record.sh`.
  - **Decision:** Operating guide in Turkish; RESEARCH, dataset format, logs and console messages in English. **Alternatives considered:** all Turkish or all English. **Reason:** The user's guides are Turkish, the records must be English (AGENTS.md), and ASCII console output avoids terminal encoding issues.
- **Results / measurements:**
  - **Observed:** Pi forge-pi: Ubuntu 26.04.1, kernel 7.0.0-1024-raspi, Python 3.14.4, I2C bus 1 at 100 kHz (device tree), NTP synchronized.
    - Software: 69 tests passed on the Pi. On the PC (Windows, Python 3.11), 66 passed and 3 POSIX signal tests were skipped.
    - Stage B (`scripts/hw_check.sh`):
      - i2cdetect 0x68; WHO_AM_I 0x70; registers at power-on values before the first configuration.
      - All written registers read back equal.
      - FIFO full at 512 B after 0.55 s with the overflow flag set; flag and count cleared by a FIFO reset.
      - 10 s live: 1001 samples, 99.86 Hz, 0 overflows, 0 I2C errors.
    - Stage C (60 s, `SMOKE_MPU6500_1M_20261212_010026`):
      - 6005 samples, effective 100.0906 Hz; 0 missing, 0 overflows, 0 I2C errors; checksums OK.
      - Board on the desk, z up: |a| 10.311 m/s^2 (1.051 g; validator warning: uncalibrated).
      - Gyro mean (+0.94, +0.02, -0.93) deg/s, std 0.045-0.054 deg/s; die temperature 29.4-29.5 C.
    - Stage D (5 min via tmux, `SMOKE_MPU6500_5M_20261212_010149`):
      - The SSH session that started it was closed; the recorder ran for about 60 s with no SSH session at all and ended by itself.
      - 30028 samples, 100.0897 Hz; 0 missing, gaps, overflows or I2C errors; maximum FIFO fill 70/512 B; validation PASS.
      - Downloaded with `download.ps1`: checksums verified on Pi and PC, manifest entry written, a second run did not overwrite.
    - Concurrency: a second `record.sh`, a second recorder started directly and `hw_check.sh` were all refused while recording.
    - `stop.sh` (`SMOKE_MPU6500_10M_20261212_011433`): SIGTERM after 10 s; 1051 rows; `incomplete`, `signal:SIGTERM`; checksums valid.
    - Bug found in the first stop test (`SMOKE_MPU6500_10M_20261212_010853`):
      - The refused direct start deleted `run/current.json` of the running recording.
      - `--recover-interrupted` then wrote summary and checksums into the live folder, and the recorder could not close it (exit 1, checksum mismatch).
      - Fixed as in the decision above, with tests; repeated test passed. The folder is kept on the Pi as evidence.
  - **Simulation:** Register simulator with an 8 kHz internal rate when DLPF is off, oldest-byte loss on overflow, and fault injection.
    - Overflows of 1.0 s (MPU6500) and 1.5 s (MPU6050): missing-sample estimate within +-1 of the true loss.
    - Stray byte and 2-byte shift: detected and the FIFO reset.
    - I2C error inside a FIFO read: first block kept, gap recorded.
    - Power glitch: detected by register check and reconfigured.
    - Writer backlog: rows dropped visibly, never silently.
    - SIGTERM/SIGINT give a closed incomplete recording; kill -9 followed by recovery gives `complete=false, recovered=true`.
  - **Theoretical expectations:**
    - 5 h at 100.09 Hz is about 1.80 M rows, about 251 MB at the measured 139 B/row.
    - The 512 B FIFO holds 36 packets = 360 ms, so the reader can stall about 290 ms beyond the largest observed fill before data are lost.
    - A 5 h run supports Allan deviation to roughly tau = 30 min.
  - **Unverified imported claims:**
    - MPU6500 register details (ACCEL_CONFIG2, FIFO_MODE, reset values) come from the MPU-9250 map and the Linux driver, not from the MPU-6500 document; the FIFO size was measured.
    - The temperature constants (333.87 LSB/C, 21 C) were not independently calibrated.
- **Problems / open questions:**
  - The 5 h ALLAN recording has not been made.
  - The sensor is uncalibrated: |a| = 1.051 g and gyro offsets of about +-1 deg/s at rest.
  - Tonight's sensor is already warm, so a run without unplugging the Pi is `unknown`/`warm`, not cold.
  - No UPS: a power cut leaves an incomplete folder that has lost up to the last 10 s.
  - Raw data exist only on the Pi and the PC (no Drive link yet).
  - `unattended-upgrades` is enabled on the Pi (its automatic reboot setting is not enabled).
  - `worklog_guard.py check` reports only the three known local J-Link files above 50 MB (not staged).
- **Next steps:** The user starts `cd ~/raptor/IMU && ./scripts/record.sh --hours 5` and downloads in the morning with `.\MehmetAliAkinci\raptor\IMU\scripts\download.ps1`. Then:
  - write the Allan deviation, PSD and temperature analysis;
  - make a cold-start run (Pi unplugged for 60 min);
  - port six-face calibration to this raw format;
  - upload raw recordings to the team Drive and link them.

### 2026-12-11 - Prepare six-face MPU calibration and the LIS2DW12 comparison without hardware
- **Record ID:** maa-2026-12-11-calibration-lis-preparation
- **Source:** Claude Code; user request; follows maa-2026-12-11-resume-calibration-gate (reviewed and committed here as 0054b7f). ST datasheet DS11811 Rev 9 and AN5038 Rev 6, ST driver lis2dw12-pid, Linux driver inv_mpu6050, MPU-9250 register map.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** In `imu_odometry/`: guided, resumable pose recording (`calibrate_record.py`); `calibrate_faces.py` extended with pose checks, profiles and independent verification; sensor lock (`i2c_guard.py`); LIS2DW12 driver; raw recorder for one or two sensors (`raw_recording.py`, `record_sensors.py`); offline comparison (`compare_sensors.py`); simulated devices and tests; Turkish guides `AKSAM_REHBERI.md` and `LIS2DW12.md`. In `fusion/`: opt-in `--imu-profile`, and the station now copies the new modules. No algorithm parameter was changed; `tilt` stays the default.
- **Decisions:**
  - **Decision:** Keep a separate raw recorder for calibration and LIS data. **Alternatives considered:** new event kinds in fusion sessions. **Reason:** Fusion rejects unknown kinds and must replay old sessions; LIS data must stay away from the EKF; a stopped estimator must not stop a raw recording. Cost: it cannot run together with fusion.
  - **Decision:** One advisory lock per I2C address, taken before the first register write, plus a search for older programs by name. **Alternatives considered:** documentation only. **Reason:** Two readers would reconfigure the same sensor unnoticed.
  - **Decision:** Read the LIS2DW12 through its FIFO, with the count of unread samples. **Alternatives considered:** polling data-ready. **Reason:** No duplicates, and loss is reported by the sensor instead of being silent.
  - **Decision:** LIS at 200 Hz, 50 Hz bandwidth, +-2 g. **Alternatives considered:** other rates and filters. **Reason:** Closest setting to the 41 Hz of the MPU; differences are computed in a common band only.
  - **Decision:** Fit the six faces with their own tilt removed; accept up to 5 degrees. **Alternatives considered:** the earlier 0.03 g limit (1.7 degrees). **Reason:** A hand-placed board is rarely that square; 4 degrees would otherwise put 2.4 mg into the offset and scale.
  - **Decision:** A profile is used only when named, and only for its own part, recognised by the factory offset registers or the user's label. **Alternatives considered:** WHO_AM_I; automatic loading. **Reason:** WHO_AM_I names the model, not the part.
- **Results / measurements:**
  - **Observed:** No hardware access, deployment or new physical measurement. On existing MPU6500 recordings the pose limits accept 39 of 39 five-second windows of the three static runs (largest acceleration std 2.38 mg) and 0 of 34 windows of the three rotation runs. Replay of the three 2026-12-10 sessions is identical between 1a11fd0 and this version; both differ from the Pi's output by at most 3.6e-13, as known before. Software tests on the PC (Python 3.11): imu_odometry 122, fusion 116, tools 7, all passed.
  - **Simulation:** Simulated registers: offsets and scales put in are found within 0.5 mg / 0.0005 for both sensors, also with faces 4 degrees off; moving, incomplete, saturated and mislabelled poses are refused; a lost sensor leaves a hole in its own file only; a 4.3 ms delay difference is found within 0.7 ms.
  - **Theoretical expectations:** Still poses cannot show the angle between accelerometer and gyro axes. The 10 mg limit of the independent check is an assumption, not a requirement.
  - **Unverified imported claims:** The factory offset registers 0x77-0x7E come from the MPU-9250 map and the Linux driver; they have not been read from this MPU6500.
- **Problems / open questions:** Nothing here has run on the Pi (Python 3.14, SSH terminal, file locks, real I2C timing). The LIS board is known only as "V1.1": pins and supply are unknown. The LIS filter delay is not in the datasheet. Lift and turn drift are not fixed. `worklog_guard.py check` reports the three known local J-Link files above 50 MB (not staged).
- **Next steps:** Follow `AKSAM_REHBERI.md`: copy the files, record the six faces and four check poses, verify the profile on the PC. Wire the LIS2DW12 only after its board is identified.

### 2026-12-11 - Resume drift audit and reject disturbed fusion initialization
- **Record ID:** maa-2026-12-11-resume-calibration-gate
- **Source:** Codex; current checkout 1a11fd0, local recorded sessions and user-provided handover; follows maa-2026-12-11-imu-drift-second-pass.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Verified that the second pass was already committed and tilt was default; reran fusion/IMU tests and both session replays. Added all-axis calibration disturbance rejection to fusion/core.py and regression tests in fusion/tests/test_start_calibration.py. Findings and remaining work are in fusion/RESUME_AUDIT_20261211.md. Preserved the user's arena edits and original recordings.
- **Decisions:**
  - **Decision:** Reject a disturbed initial calibration before creating either estimator, using existing acceleration and gyro spread thresholds on all axes. **Alternatives considered:** Warn and continue as legacy tilt/yaw did, or increase calibration duration. **Reason:** Averaging moving measurements into offsets produces an invalid initial condition; duration alone does not establish rest.
  - **Decision:** Keep tilt default and do not tune offsets from the lift recordings. **Alternatives considered:** Deploy strapdown or fit these particular trials. **Reason:** Replay still shows substantial regression and the user confirmed that independent six-face calibration has not been recorded.
- **Results / measurements:**
  - **Observed:** Before changes: fusion 106 tests and IMU 68 tests passed. Nine disturbed-start subcases failed the new rejection expectations before the fix. After the fix: fusion 109 tests passed. Original non-summary session outputs reproduced (2470/1250 records; maximum numeric differences 3.33e-16/8.88e-16). Strapdown replay final distance from start: lift 7.036 m, tilt 75.493 m; no ground truth, so these are not endpoint accuracy measurements. No Pi access, deployment or new physical test in this session.
  - **Simulation:** New tests disturb each accelerometer axis and each gyro axis in tilt/yaw, verify failed initialization with continued UWB processing, and verify a quiet start still succeeds.
  - **Theoretical expectations:** Variance checks cannot prove zero velocity or reject every constant-rate motion. Independent offset/scale and alignment evidence remains necessary.
  - **Unverified imported claims:** Prior handover was superseded by the checked-in second-pass record. Hardware motion descriptions remain operator-provided.
- **Problems / open questions:** Lift/turn drift and default stop jumps are not fixed. Six-face data absent; rest UI hardware validation and stop/fetch messaging remain pending. Tool-side git pull failed because .git/FETCH_HEAD is not writable; user ran git pull --ff-only and reported Already up to date. Explicit staging failed on .git/index.lock (Permission denied), so no commit or push was performed. Worklog guard reports only the three pre-existing local J-Link files above 50 MB; git diff --check passed.
- **Next steps:** Acquire six stationary face records plus independent tilted validation poses, fit offset/scale and rerun held-out movement records. Validate before Pi deployment; do not present this startup guard as an accuracy fix.

### 2026-12-11 - Finish the drift work: tilt default again, rest confirmation, clipping and spin calibration
- **Record ID:** maa-2026-12-11-imu-drift-second-pass
- **Source:** Claude Code; continues maa-2026-12-11-imu-drift-reproduction, which Codex left unfinished at its usage limit.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Audited the unfinished Codex changes and re-ran its replays (same results). Set `tilt` as default again. Fixed the strapdown rest confirmation, clipping and raw recording after a fault; added `imu_odometry/calibrate_spin.py`, a held-out comparison in `fusion/diagnose_drift.py`, Turkish fault texts, a clipping warning and tests. Details and tables: `fusion/DRIFT_AUDIT_20261211.md`, section "Second pass".
- **Decisions:**
  - **Decision:** Default `tilt`, `strapdown` opt-in. **Alternatives considered:** keep strapdown as default. **Reason:** User decision; strapdown ends farther from the measured position in all 9 measured runs.
  - **Decision:** A confirmed rest ends when the readings change from the confirmation. **Alternatives considered:** keep the horizontal acceleration check. **Reason:** After a turn that value is attitude error, and it revoked true rests.
  - **Decision:** One clipped accelerometer sample adds velocity uncertainty; clipping above 50 ms or a clipped gyro needs a restart. **Alternatives considered:** restart on any clipped sample; ignore it. **Reason:** One sample leaves one bounded velocity step unknown; a lost attitude cannot be recovered.
  - **Decision:** No turn hold in strapdown; measure the offset instead. **Alternatives considered:** copy the turn hold of tilt. **Reason:** It would discard real roll and pitch during turns and hide the mismatch.
- **Results / measurements:**
  - **Observed:** No new hardware run and no Pi access. Replay of the two 2026-12-10 sessions with their recorded parameters still matches the recorded outputs (largest difference 3.6e-13). Replay of the 9 measured runs: lturn error 44.5-82.4 m without and 6.3-9.3 m with a held-out spin offset; tilt 0.13-0.26 m. Software tests: fusion 106, imu_odometry 68, tools 7, all passed.
  - **Simulation:** Analytic rigid-body cases (lift, tilt, cruise, launch, vibration, clipping, gaps, calibrations) pass; they check equations, not the sensor.
  - **Theoretical expectations:** A 10 mg offset error is a 0.6 deg attitude error that a turn brings into the horizontal acceleration.
  - **Unverified imported claims:** None.
- **Problems / open questions:** The 3-4 m stop jumps remain with the default algorithm. Accelerometer offset or skewed gyro axis: undecided. New page controls not tried in a browser. `worklog_guard.py check` reports three local files above 50 MB (J-Link installers, not staged).
- **Next steps:** Browser check of the rest controls; six-face and repeated spin recordings; Pi run of 0.2.0; then decide how the live page should show the retrospective correction of tilt.

### 2026-12-11 - Reproduce lift and tilt drift and audit physical assumptions
- **Record ID:** maa-2026-12-11-imu-drift-reproduction
- **Source:** Codex; local hardware sessions imu_test_r1_20261210_234806 and imu_test2_r1_20261210_234913; source commit f97e589; follows maa-2026-12-10-fusion-ekf-estimators and maa-2026-12-10-imu-12-run-analysis.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Read repository instructions/history, preserved existing arena/user work, pulled with --ff-only (already current). Replayed original session parameters before algorithm changes. Added reproducible read-only audit tooling and separate local analysis traces under fusion/analysis/20261211_audit_v1. Original recordings are untouched.
- **Decisions:**
  - **Decision:** Retain historical tilt/yaw paths for replay; implement physical strapdown as a distinct algorithm. **Alternatives considered:** Silently change the historical algorithm. **Reason:** Stored parameters must continue identifying the recorded behaviour.
  - **Decision:** Separate causal position from retrospective stop correction and require an explicit rest source for new ZUPT. **Alternatives considered:** Assume every calm interval is rest, clip corrections, or remove cross covariance. **Reason:** Constant velocity is inertially unobservable; corrections need measurement evidence, not display limits.
- **Results / measurements:**
  - **Observed:** No new hardware experiment or Pi access. Recorded hardware identifies MPU6500 / 0x70, +/-2g, +/-250 deg/s, both filter configuration readbacks 0x03, 500 calibration samples, no UWB fixes, UWB fusion disabled by recorded control. Original replay max numeric differences: 2.58e-14 (lift), 3.56e-13 (tilt), consistent with Python/platform floating arithmetic; all record structures match. No repeated complete six-axis readings or nonpositive dt; max gaps 16.810 / 11.545 ms. Recorded maximum adjacent IMU/fused position changes: 3.39894/3.52392 m (lift), 3.92627/3.98549 m (tilt). Their stop corrections reproduce the supplied preliminary figures. turn_rate=0 has no effect on either replay. Tilt recording contains one exact positive accelerometer rail, az=32767/16384 g at 39.074356 s; old software integrated it. No measured endpoint ground truth exists in either record.
  - **Simulation:** Independent analytic rigid-body regression cases are being added; final results recorded separately.
  - **Theoretical expectations:** Single-pose calibration cannot separate gravity direction and accelerometer offset. The old mean-minus-[0,0,1] convention assumes a level start. Unobserved persistent acceleration/attitude errors are not equivalent to the EKF's white acceleration noise. A legitimate velocity update can move position through P_pv; this alone is not a bug.
  - **Unverified imported claims:** User describes lift with minimal tilt and a tilt trial; no motion reference or physical observation independently verifies exact motion.
- **Problems / open questions:** Initial bias versus tilt, filter phase mismatch, aliasing and mechanical motion cannot be uniquely attributed from these records. First new replay removes unconfirmed ZUPT but has substantially larger uncorrected displacement; this is a regression, not demonstrated accuracy improvement. Independent accelerometer calibration and physical validation remain required.
- **Next steps:** Finish fault/quality handling, regression tests, old/new and horizontal-campaign comparisons; document measured/replayed/synthetic evidence separately and publish only scoped code and compact summaries.

### 2026-12-10 - Fusion page: the old live map's simplicity with the new functions (three X/Y readouts, Görünüm layers, status summary)
- **Record ID:** maa-2026-12-10-fusion-ui-simplify
- **Source:** Claude Code; user request of 2026-12-10, night, with two screenshots (local, not committed: `eski_arayuz.png`, the old UWB live map; `yeni_arayuz.png`, the fusion page with the Pi not connected and its page server lost); follows maa-2026-12-10-fusion-simple-real-ui. `fusion/web/index.html`, `raptor/UWB/livemap/index.html`, `fusion/web.py`, `fusion/status.py`, `fusion/station.py`, `fusion/core.py` (display events) and the fusion tests were read first.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** New layout of `fusion/web/index.html` only (server, status rows, estimators, calibration, recording and replay unchanged). Top line: mode, recording, a status summary (Pi · UWB · IMU · Füzyon dots and the most important problem in at most two lines, red on error, "+N" for more, one action button such as "Yeniden dene") and the tools. Below it three readouts `UWB / IMU / Füzyon  X: … m  Y: … m` in the map colours: "—" without a valid pose (never 0, 0); last values greyed with "Güncel değil · N s önce" when stale or after a NO_FIX; "Bağlantı yok" when the page server or the Pi link is lost; a click opens that source's details (state, age, yaw in (−180°, 180°], HDOP/residual, causal and corrected IMU, total turn, σ, NIS, accept/reject counts, its status rows). "Füzyonda UWB kullan" stays a separate switch beside them, labelled as changing the computation, not the drawing. The map takes the full width; panels open on the right only while open: a new Durum panel (the six rows with their texts and actions, problems that are not a row, the Pi log tail), arena, start pose, recording, review list, Gelişmiş. New "Görünüm" box on the map: UWB, IMU, Füzyon (each hides point, trail and heading arrow together), İzler, Yön okları, Mesafe çemberleri (UWB; drawn from the existing `details.anchors[id].floor_radius` of the current UWB message, no new computation), İzleri Temizle; kept in `localStorage`, all three sources visible at first. Long texts (arena file path, units, version and notes; anchor hint; start-pose definitions; recording and review notes; the switch explanation; the reference hint) moved behind "i" buttons that open on click. Alert boxes over the map and the legend line removed; "Son geçerli konum" is drawn once where markers overlap. `fusion/tests/test_page.py` (new, 4 static tests of the page text). Docs: `fusion/README.md` (Sayfa), `fusion/DESIGN.md` (section 10; notes in 7 and 9), `fusion/YARIN_TEST_PLANI.md` (references to rows, map alerts and the switch label), this README.
- **Decisions:**
  - **Decision:** Showing or hiding a source is a browser-only preference (`localStorage`) and is never sent to the server. **Alternatives considered:** keep sending `show_point`/`show_trail` as logged `display` events (stage 4 design); exclude display events from the replay comparison on the server. **Reason:** in review every injected page action, display ones included, disables the "replay matched the recording" comparison; live they add lines to the session; a restored preference would have to be re-sent at every page load; a disconnected station answered them with an error. A local preference cannot reach the estimators. The server still accepts the actions; no server change was needed.
  - **Decision:** One status summary at the top plus a Durum panel, instead of up to three alert boxes over the map and six rows beside it. **Alternatives considered:** keep the alert boxes on the map. **Reason:** the same error appeared twice and long texts covered the map (user screenshot); critical states (Pi link lost, page server lost, no valid position) stay on the first view through the summary and the readouts; explanation and remedy are one click away.
  - **Decision:** A stale source keeps its last values, greyed, with "Güncel değil · N s önce"; "—" only when no valid pose exists. **Alternatives considered:** "—" also for stale data. **Reason:** the request asked for "—" without a valid position and a short "Güncel değil" state for old data; greyed values with their age match the faded marker on the map.
- **Results / measurements:**
  - **Observed:** No hardware, Pi, real SSH or real sensor used. Windows, Python 3.11.4: fusion tests 91 passed (87 before + 4 new; `test_web` failed once because the trail button had been renamed "İzleri temizle", fixed by keeping "İzleri Temizle"), `raptor/UWB` 124 OK (6 skipped), `imu_odometry` 47 OK, `tools` 7 OK. Browser: headless Chrome 158 driven through the DevTools protocol (Node 26 script, real mouse events and typing) on a scratch harness reusing the test fakes: station + local fake Pi with fake IMU and fake UWB tag; a station with an unreachable Pi and A2-A4 TODO; a review server on the fake Pi's sessions. 55/55 checks passed on the final page: "—" for IMU and fused before the start pose, numbers after it; three Görünüm boxes checked and no explanation or side panel open at first (map full width); canvas pixel counts per colour: with one box on only that source's colour is drawn, with all off none; hidden sources keep newer poses, growing trails and numeric readouts (marked "haritada gizli") and their trails are drawn again when shown; İzler and Yön okları remove trail and arrow pixels; zero `POST /control` from Görünüm clicks and 0 display events counted by the fake Pi; a recording with layer changes in it has IMU and UWB inputs, no display event, and closed complete; after a reload the IMU box stays off, circles stay on and the trail history returns; details open on click and close with Escape; the fusion switch posts only `uwb_fusion`, the fake Pi's core switched, the UWB layer was untouched; Durum and arena panels open and close, the arena file path is behind "i"; Pi link lost: summary red with the link text and "Yeniden dene", readouts "Bağlantı yok" with greyed values, nothing over the map; page server stopped: summary red, dots unknown, header and map sizes unchanged, reconnection by itself; review: layers toggled during a 10× replay and the replay still reported a match (0 injected page actions); no JavaScript error. Screenshots at 1366x768, 1920x1080, 1100x700 and in light mode inspected. Three intermediate check failures were measurement errors of the check script (trail pixels at 80 % opacity missed by an exact colour match; fused arrow under the UWB marker; an old expected text), replaced by per-source measurements; the page was not changed for them.
  - **Simulation:** All sensor data synthetic (fake IMU, synthetic UWB packets on the demo geometry).
  - **Theoretical expectations:** None.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Not run with the real Pi or real sensors; checked in Chrome only (not Firefox, not a touch screen). At 1100x700 the readouts wrapped to two rows (map still more than 400 px high); 1366 px and wider keep one row.
- **Next steps:** Use the page in the field test on 2026-12-11 (updated `fusion/YARIN_TEST_PLANI.md`) and note anything unclear on the first view.

### 2026-12-10 - Fusion: simplified real-system interface (PC station, connection states, arena panel)
- **Record ID:** maa-2026-12-10-fusion-simple-real-ui
- **Source:** Claude Code; user request of 2026-12-10 evening (two parts: simplify the page around the old live map's arena/anchor flow; priority part: the normal start must open the real system, never demo or replay, and show the Pi, UWB, IMU and fusion states separately); follows maa-2026-12-10-fusion-report-field-plan and maa-2026-12-10-fusion-map-page. `raptor/UWB/live_map.ps1`, `livemap/{app,editor,check,server,state,index.html}` and `fusion/web/index.html` were read first.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** `fusion/station.py` (new): the PC side of the real system. Serves the page on 127.0.0.1:8090, probes the Pi over SSH (BatchMode), refuses to start while `uwb_cli.py map live`, unfetched live-map page values or `imu_odometry/live.py` run (never stops them), checks the PC arena file with `livemap.check`, packs the code with `tarfile` (same file list as before, plus the commit stamp), copies it with scp, starts `fusion_cli.py live` detached (`setsid nohup`), follows the Pi program over HTTP (`/state`, `/trails`, `/events`), forwards page actions and arena saves, reconnects with 2-30 s backoff, classifies SSH errors into Turkish texts, stops the Pi program and fetches sessions on Ctrl+C. `fusion_cli.py station` (the normal start; `fusion_live.ps1` is now a thin wrapper), `review` (recordings, nothing plays until "Kayıt Aç") and `demo` (developer only); `serve` removed. `fusion/status.py` (new): per-row connection/data states (Pi link, UWB data, UWB position, IMU data, IMU position, fusion) from facts taken in the estimator thread, and the alerts that stay on the map. `fusion/arena_edit.py` (new): the "Alan ve Anchor Ayarları" panel on `livemap.editor`/`livemap.check` (preview in metres from the server, Turkish messages, earlier arena files as read-only starting points). `fusion/recordings.py` (new): `imu_odometry/data` recordings read with `recording.load` and replayed IMU-only in their own frame. `fusion/runtime.py`: `request()`/`arena_set` (atomic arena write + fresh core, refused while recording), the UWB-fusion switch carried into a new core (logged, so replay agrees), facts in the status snapshot. `fusion/web.py`: trail breaks at data gaps and after NO_FIX, status rows and alerts, arena endpoints (`/arena-form`, `/arena-sources`, `POST /arena-preview`, `POST /arena`), review/demo split, IMU-only recordings. `fusion/web/index.html` rewritten: big XY map (true aspect, metre axes, wheel zoom, drag, "Haritaya sığdır"), toolbar, three compact rows (yaw only for IMU and fused, in (−180°, 180°]), separate "Füzyonda UWB kullan" switch, status rows, panels for arena, start pose, recording, review list and an advanced panel closed by default; last valid points drawn faded with their age. Tests: `fusion/tests/test_station.py`, `fusion/tests/test_live_ui.py` (new), `test_web.py` updated. `FusionHandler.do_POST` now reads the (size-limited) body before answering: a refused POST (wrong content type) occasionally reset the connection on Windows before the client read the 404 (seen as an intermittent `ConnectionAbortedError` in an existing test; the same pattern existed since stage 4). Docs: `fusion/README.md`, `fusion/YARIN_TEST_PLANI.md` (sections 0, B, C, E-I, troubleshooting), `fusion/DESIGN.md` section 9, this README.
- **Decisions:**
  - **Decision:** The page runs on the PC behind a small station that follows the Pi program; sensing and estimation stay on the Pi. **Alternatives considered:** open the Pi's address in the browser (previous design); a static PC page reaching the Pi with CORS. **Reason:** without the Pi the user must still get a page that says what failed (SSH, copy, start, stream), the SSH key must stay out of the browser, and browser access must not be confused with sensor connection.
  - **Decision:** The Pi program is started detached and the station attaches to a running one instead of starting a second. **Alternatives considered:** keep it attached to the SSH session (previous `fusion_live.ps1`). **Reason:** a dropped link must not stop a recording; one program keeps the single serial reader.
  - **Decision:** Arena edits reuse `livemap.editor.build` and `livemap.check` server-side; the live save goes through the estimator thread, writes the file atomically and starts a fresh core; refused while recording. **Alternatives considered:** a new form with its own checks and unit conversion in the page; swapping the estimator in place. **Reason:** one conversion and validation place; a session keeps one frame and its `arena.yaml` copy never changes; an experiment started in the old frame must not continue.
  - **Decision:** The field plan now checks and saves the anchors in the fusion page's arena panel (filled from the 2026-12-07 session copy only on request, labelled as not checked). This supersedes the anchor-entry step of maa-2026-12-10-fusion-report-field-plan (live-map form and copy-back). **Alternatives considered:** keep the live-map detour. **Reason:** the same form and checks are available without stopping and restarting another program, and the saved file is the one copied to the Pi.
  - **Decision:** `raptor/UWB/config/arena_live.yaml` was not changed. **Alternatives considered:** filling A2-A4 from the 2026-12-07 copy. **Reason:** user instruction: unmeasured coordinates are not to be presented as real values; the page shows A2-A4 as TODO and points to the panel.
- **Results / measurements:**
  - **Observed:** No hardware, Pi, real SSH/scp or real sensor used. Windows, Python 3.11.4: fusion tests 87 passed (new: 13 station tests with a fake SSH transport and a local fake Pi program, 16 live-state/arena/review/trail tests; covering: normal start shows no pose and only the PC arena; Pi unreachable gives an explanatory state, retries and never "Pi kapalı"; UWB map with no IMU reader and with a failing IMU; IMU without UWB starts and fuses with IMU only; packets without FIX draw nothing and point to the arena panel; a lost link ages the last poses and marks every row unknown; reconnection attaches without a second start and reports the gap; IMU-only recordings publish only 'imu' and are refused live; the tag's port opened once across arena changes and recordings; stopping a recording keeps the live view; arena preview cm to m, Turkish rejections, save/reload, refusal while recording, session copy unchanged, demo file untouched, review read-only; trail breaks). Repeated runs first showed three intermittent failures: two test-timing issues (a request sent before the player thread had loaded the scenario; the station's map restarting after a recording) fixed in the tests, and the POST reset above fixed in the server; afterwards `test_station`, `test_live_ui` and `test_web` passed 10 consecutive runs. `raptor/UWB` 124 OK (6 skipped), `imu_odometry` 47 OK, `tools` 7 OK. Browser: headless Chrome 158 driven through the DevTools protocol on a scratch harness (station with fake transport; station + local fake Pi with and without IMU; review page; developer demo). Clicked and checked: arena panel opened from the file (cm), values changed with a live preview (width 10.20 m, height 5.40 m), "abc", an anchor outside the area, a half-filled anchor and max < min each rejected with a Turkish message and nothing saved, a valid save applied on the fake Pi and the PC file and still there after a page reload; start pose applied (calibration then three current points); point and trail toggles; recording started, arena locked while recording, recording stopped with the UWB point still updating; advanced panel; review opened a real `imu_odometry/data` recording with only the IMU row active. Screenshots at 1366x768 and 1920x1080 inspected; the arena panel's save button fits without scrolling at 1366x768 (sticky footer).
  - **Simulation:** All sensor data in these checks was synthetic (fake IMU, synthetic UWB packets on the demo geometry).
  - **Theoretical expectations:** None new.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Not run against the real Pi: SSH options, `scp`, `tar xmf`, `setsid nohup`, `pgrep`/`pkill` patterns and Python 3.14 on the Pi are untested; Ctrl+C forwarding from `fusion_live.ps1` to Python under Windows PowerShell 5.1 was not observed. Real sensors untested. `arena_live.yaml` still has A2-A4 as TODO until the field check.
- **Next steps:** Field test on 2026-12-11 following the updated `fusion/YARIN_TEST_PLANI.md`; first check the station against the real Pi (start, stop, reconnect) before the recordings.

### 2026-12-10 - Fusion stage 5: endpoint report, field plan for 2026-12-11, README corrections
- **Record ID:** maa-2026-12-10-fusion-report-field-plan
- **Source:** Claude Code; same user request as maa-2026-12-10-fusion-recording-core, including its review note on the README sentence; follows maa-2026-12-10-fusion-map-page; local session `raptor/UWB/logs/live_map/map_20261208_003406` (`fixes.jsonl`, `arena.yaml`) recounted.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** `fusion/report.py` and `fusion_cli.py report`: per session the end estimate (mean of the last 2 s) against the measured end reference only (x, y, horizontal, wrapped yaw, total turn), stop points at markers, UWB-only static spread and mean error next to the assumed EKF sigma, flags (incomplete, IMU not quiet, fused not running); campaign summary (n, mean, median, min-max of absolute errors) with every unused session and its reason; `--set` re-analysis into a new folder. References can name the measured point (IMU or tag antenna; CLI `--end-point`, page select). `fusion/YARIN_TEST_PLANI.md` (Turkish): sections A-I with PowerShell/Pi commands, folders and expected output, axis check (turn left, yaw must increase), anchor re-check and tag_z measurement through the existing live-map form, tag-IMU offset, start and yaw alignment, the campaign (uwb_point 5-6 points x 30 s, static, straight, lturn, rotate360 x3, uwb_outage x2, rectangle 4-6 m perimeter x2), reading the report, troubleshooting. 6 tests (`tests/test_report.py`). `raptor/UWB/livemap/README.md`: replaced only the sentence "With one anchor it can only show NO FIX, so no real position has been shown yet" with the four-anchor output of 2026-12-07 recounted from the file, accuracy explicitly unverified. `README.md`: live-map status line corrected the same way; fusion status line added. `fusion/README.md`, `fusion/DESIGN.md` section 8.
- **Decisions:**
  - **Decision:** End estimate = 2 s mean; errors only for measured fields; UWB-only compared at the tag, IMU-only and fused at the IMU, moving a reference between them only with a measured yaw. **Alternatives considered:** last sample; nominal targets when nothing was measured; moving with the estimated yaw. **Reason:** user rules (measured references only, no fusion yaw for UWB-only); a short mean reduces single-sample noise at rest.
  - **Decision:** Synthetic and incomplete sessions are left out of the campaign summary by default and listed with the reason. **Alternatives considered:** include everything. **Reason:** synthetic success must not stand in for physical validation; outliers and exclusions must stay visible.
  - **Decision:** The field plan re-measures the anchors through the existing live-map form instead of a pre-filled arena file. **Alternatives considered:** fill `arena_live.yaml` with the 2026-12-07 values. **Reason:** user instruction not to present unverified coordinates as valid; the form and its copy-back already exist.
- **Results / measurements:**
  - **Observed:** No hardware or Pi used. Recount of `map_20261208_003406/fixes.jsonl`: 15,524 records, 2026-12-07 21:34:06.718 to 22:25:52.812 UTC (5.0 per second); arena version 8aac838b673d: 1,958 NO_FIX until 21:40:39.487; final version 361e8cb6de45 from 21:40:39.688: 12,341 FIX, 1,089 DEGRADED, 136 NO_FIX. Fusion tests: 58 passed. The guide's commands parse with the CLI (negative numbers, quote-free lists, `--exclude`). `report` run on a synthetic lturn session prints the nominal plan apart and the four method rows.
  - **Simulation:** Report tests on synthetic sessions only (arithmetic and rules, not sensor accuracy).
  - **Theoretical expectations:** For 1 m motions the UWB noise is a sizeable part of the motion; these tests mainly compare the IMU-weighted behaviour, the rectangle and outage tests show the UWB contribution.
  - **Unverified imported claims:** The review note placed the contradicting sentence in `raptor/UWB/README.md`; it was in `raptor/UWB/livemap/README.md` (`raptor/UWB/README.md` already states that four-anchor accuracy awaits a physical test). The livemap README line "Setup form, 2026-12-08: ... not yet run on the Pi" may also be outdated (the session's `arena.yaml` says "Saved from the map page"); left unchanged because the request limited the correction to one sentence.
- **Problems / open questions:** Nothing has run on the Pi. `arena_live.yaml` on the PC still has A2-A4 as TODO until tomorrow's check. Noise values remain assumptions until the uwb_point and static sessions are analysed.
- **Next steps:** Field test on 2026-12-11 following `fusion/YARIN_TEST_PLANI.md`; then report, R and Q review from the measured spread, and a decision on tight coupling.

### 2026-12-10 - Fusion stage 4: map page with the three estimates, live and demo/replay servers, Pi deploy script
- **Record ID:** maa-2026-12-10-fusion-map-page
- **Source:** Claude Code; same user request as maa-2026-12-10-fusion-recording-core; follows maa-2026-12-10-fusion-ekf-estimators; `raptor/UWB/livemap/server.py`, `index.html`, `live_map.ps1` and `imu_odometry/README.md` (Pi folders and key) reviewed.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** `fusion/web.py`: `FusionServer`/`FusionHandler` (subclasses of livemap's server: `/`, `/events`, `/state`, `/sessions`, `/trails`, `POST /control`), `LiveApp` (page actions to the runtime; session start/stop with the test description and start pose; measured reference to the session that has just ended), `ServeApp` (demo and recorded-session player with pause, speed, restart; compares the replay with the recorded outputs), `TrailHub` (bounded trail history), Turkish page warnings. `fusion/web/index.html` (Turkish): one map with UWB-only, IMU-only, fused and synthetic truth; per method point and trail switches, x, y, yaw (UWB: "yok"), age, status, quality lines; experiment start; "Füzyonda UWB düzeltmesini kullan"; recording form with today's checks; reference form; player controls; marker; clear trails; timing table. `fusion/cli.py`: `live`, `serve`, `params`. `fusion/fusion_live.ps1`: deploy to `~/raptor/fusion_root` on the Pi with a `DEPLOYED_VERSION.json` stamp, refuse to start while the UWB live map holds the serial port or page-typed arena values are not on the PC, run, fetch only new sessions. `session.update_reference` shared by the CLI and the page. Tuple parameters also accept quote-free lists (Windows PowerShell drops double quotes). 8 new tests (`tests/test_web.py`).
- **Decisions:**
  - **Decision:** A separate fusion page and program (port 8090) on livemap's server classes. **Alternatives considered:** adding fusion sources to the live map page. **Reason:** the UWB live map stays as tested; the serial port keeps a single reader.
  - **Decision:** Page actions are input events (recorded and replayed); display actions are logged and ignored by the core. **Alternatives considered:** handle display state in the server only. **Reason:** a replay reproduces everything the operator did, and showing or hiding cannot change a result (tested).
  - **Decision:** Server-side trail history (0.1 s, bounded). **Alternatives considered:** browser-only trails. **Reason:** a reloaded page or a Wi-Fi drop during a test would otherwise lose the drawn path (seen in the first screenshot check).
  - **Decision:** Deploy to a separate Pi folder with a commit stamp; fetch only sessions missing on the PC. **Alternatives considered:** reuse `~/raptor/uwb_cal`; mirror all sessions. **Reason:** existing Pi tools keep working; a reference entered on the PC is never overwritten by a fetch.
  - **Decision:** `arena_live.yaml` left unchanged (A2-A4 TODO). **Alternatives considered:** copying the 2026-12-07 four-anchor values from the local session copy. **Reason:** user instruction: unmeasured or unverified coordinates are not to be presented as valid for tomorrow; the guide has the anchors re-checked and saved through the existing live-map form.
- **Results / measurements:**
  - **Observed:** No hardware or Pi used. Windows, Python 3.11.4: fusion tests 52 passed (25 recording, 19 fusion, 8 web: endpoints, rejected inputs, SSE stream, speed and pause independence of the player, replay match and its loss after a page action or a changed parameter, live page recording with fake sensors and a measured reference). Existing suites unchanged and passing: `raptor/UWB` 124 OK (6 skipped), `imu_odometry` 47 OK, `tools` 7 OK. The page was opened with headless Chrome (`--screenshot`) on `fusion_cli.py serve` with the synthetic `tour` and `outage` scenarios and inspected: three method cards, calibration state without positions, the outage (UWB NO_FIX, fused DEGRADED with growing sigma), trails restored after a late page load. Clicking the page controls in a browser was not done; they were exercised through HTTP in the tests. `fusion_live.ps1`: PowerShell parser reports no errors and its tar command packs 92 entries without data or caches; it was not run against the Pi. `uwb_cli.py map check --config config/arena_live.yaml`: usable with warnings, A2-A4 TODO, only one anchor.
  - **Simulation:** Page checks used synthetic scenarios only.
  - **Theoretical expectations:** At the default assumed accelerometer noise the fused position sigma grows to about 1 m within 4 s of UWB outage while moving (seen in the outage screenshot); tomorrow's outage test will show whether the assumption is too pessimistic.
  - **Unverified imported claims:** None new.
- **Problems / open questions:** Not run on the Pi; Python 3.14 there not tested. On Windows under test load the fake IMU thread delivered about 45 Hz, so test calibrations use 2 s (the 5 s default needs 50 samples). Report and field plan still to do.
- **Next steps:** Stage 5: endpoint report, `YARIN_TEST_PLANI.md`, README corrections.

### 2026-12-10 - Fusion stage 3: IMU-only and loosely coupled EKF in the common core
- **Record ID:** maa-2026-12-10-fusion-ekf-estimators
- **Source:** Claude Code; user request of 2026-12-10 (same request as maa-2026-12-10-fusion-recording-core, including its review notes: loose coupling on the UWB fix, residual and HDOP are not covariances); `imu_odometry/odometry.py`, `simulate.py`, `raptor/UWB/localization/simulation.py`, `livemap/state.py` source.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** `fusion/ekf.py`: planar EKF, state [px, py, vx, vy, yaw, bg], pure Python, Joseph-form updates, UWB tag-position update with lever arm and yaw Jacobian, ZUPT, zero-rate bias update, wrapped yaw innovation, NIS gate, position reset, finiteness checks. `fusion/estimators.py`: IMU-only = `odometry.create` unchanged, placed in the arena by the initial pose; fused = EKF fed with the raw IMU levelled by imu_odometry's tilt quaternion. `fusion/core.py`: experiment start (5 s calibration; typed x0, y0, yaw0, or x0, y0 from the UWB mean with typed yaw0), UWB fix checks with logged reasons, `uwb_fusion` switch, IMU-loss interruption, stop-correction events rotated into the arena frame, `imu` and `fused` pose messages (livemap contract, metres, heading in rad), estimates with covariance summary in `outputs.jsonl`, final values in the summary. `fusion/config.py`: sections `mount`, `init`, `ekf` and `imu` (imu_odometry's own `Params`), with checks. `fusion/cli.py record`: `--start manual|uwb|none --x0 --y0 --yaw0`. `fusion/synthetic.py`: 10 scenarios with separate truth. `fusion/tests/test_fusion.py` (19 tests) and one more threaded live test; DESIGN.md sections 4-6; README.md (Turkish).
- **Decisions:**
  - **Decision:** Loose coupling on the existing UWB fix (x, y, status, HDOP). **Alternatives considered:** tight coupling with per-anchor ranges; complementary filter. **Reason:** Review note of the request; the fix carries the range calibration and outlier logic, is what UWB-only shows, and per-anchor range noise is unmeasured. Ranges and raw packets are recorded, so tight coupling can be replayed later.
  - **Decision:** EKF input = raw IMU levelled by imu_odometry's tilt attitude; no accelerometer bias states; IMU-only x, y and the `both` retrospective jump never enter the EKF. **Alternatives considered:** accel bias states; feeding the IMU-only position as a measurement. **Reason:** Accel biases are weakly observable in a planar loosely coupled model; the IMU-only output is correlated with the EKF input and its stop jump is retrospective.
  - **Decision:** UWB sigma = max(0.06 m x HDOP, 0.05 m), x3 for DEGRADED; residual_rms is recorded and shown but not used as a sigma. **Alternatives considered:** sigma from residual_rms; fixed sigma. **Reason:** Residual and HDOP are quality indicators, not covariances; 0.06 m is the T2-A1 single-link static raw RMSE (59 mm), an initial assumption to be checked on the taped points.
  - **Decision:** NIS gate 13.82 (2 dof, 99.9 %) and a position reset after 10 consecutive gated fixes that agree within 0.5 m. **Alternatives considered:** gate only; no gate. **Reason:** Single outliers are rejected, but a filter that drifted away (wrong typed start, ZUPT during smooth motion) is not locked out forever. Every reset is logged.
  - **Decision:** IMU gap above 0.5 s interrupts the experiment (IMU-only and fused NO_FIX until a new start); during calibration it fails the start. **Alternatives considered:** continue fused on UWB only; coast. **Reason:** Request: an IMU-less state must not be labelled as fusion; dead reckoning across an unknown gap is meaningless.
  - **Decision:** The fused ZUPT uses imu_odometry's stillness detector. **Alternatives considered:** a separate detector. **Reason:** One definition of "IMU quiet"; its known failure on smooth constant speed is documented by a test.
- **Results / measurements:**
  - **Observed:** No hardware or Pi used. Windows, Python 3.11.4: `python -m unittest discover -s fusion/tests -t .` 44 passed (25 recording, 19 fusion). Existing suites, no UWB or IMU file changed: `raptor/UWB` 124 OK (6 skipped), `imu_odometry` 47 OK, `tools` 7 OK. `fusion_cli.py record --start manual ... --seconds 3 --serial COM99` without sensors: start refused when --y0/--yaw0 were missing; with them, status "calibrating: waiting for IMU data", session complete, `check` reproduced all 4 output lines.
  - **Simulation:** SYNTHETIC ONLY (imu_odometry.simulate errors, UWB 3 cm range noise, demo arena with the 2026-12-07 corner geometry). Horizontal error vs synthetic truth, RMSE / max / end, m (UWB-only vs the tag truth): straight UWB 0.042 / 0.119, IMU-only (both) end 0.035, fused 0.017 / 0.060 / 0.008; lturn UWB 0.042, IMU-only end 0.066 (causal 0.207), fused 0.024 / 0.067 / 0.006; rotate360 with 15 cm tag offset: fused 0.030 RMSE with the offset configured, larger without (tested); outage 5.5 s: fused 0.033 / 0.078 / 0.002, sigma grows and recovers; outliers (A3 +1.5 m): UWB max 1.641, fused max 0.073, 4 fixes gated; delayed data: 1 late UWB rejected, 2 duplicate IMU rejected, 1 gap bridged, fused end 0.006; cruise (smooth constant speed, no vibration): IMU-only end 2.000 (detector sees rest), fused max 0.879 then end 0.006 (20 fixes gated, then reset); UWB switched off 8 s: only fused updates stop, UWB-only and IMU-only outputs identical to the run without the switch.
  - **Theoretical expectations:** Yaw is unobservable at rest; its sigma should stay near the start value (3 deg) in static and in-place tests unless the tag offset is non-zero.
  - **Unverified imported claims:** None new.
- **Problems / open questions:** All noise values are initial assumptions; nothing has run on the Pi or with real sensors. The typed start pose and the tag offset must be measured tomorrow. Not done yet: map page, demo/replay player, field report, `YARIN_TEST_PLANI.md`.
- **Next steps:** Stage 4: fusion map page and live/serve commands; then demo, report and the field guide.

### 2026-12-10 - Fusion stage 2: common time base, session recording and replay
- **Record ID:** maa-2026-12-10-fusion-recording-core
- **Source:** Claude Code; user request of 2026-12-10 (joint IMU-UWB field test planned for 2026-12-11); review of `raptor/UWB/livemap`, `communication`, `localization`, `imu_odometry` source and the local session `map_20261208_003406`.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** New package `fusion/` (standard library only): `timebase.py` (event envelope, monotonic ns), `reorder.py` (time ordering with a hold), `session.py` (session folder, bounded writer thread, atomic `session.json`, tolerant reader, references), `sensors.py` (IMU reader on the existing `live.MPU`; UWB reader wrapping the existing `SerialSource`, raw serial bytes through a tap), `uwb_adapter.py` (`LiveMap`/`UwbEstimator` on the fusion clock), `core.py` (time-ordered processing, UWB-only through the live-map engine, IMU timing checks, counters), `runtime.py` (inbox, estimator thread, session boundaries, replay, output comparison), `acquisition.py`, `config.py`, `frames.py` (units and frames in one place), `cli.py` with `record`, `check`, `sessions`, `reference`; `config/arena_demo_corners.yaml` (synthetic only); `README.md` (Turkish), `DESIGN.md`; 24 tests in `fusion/tests/`.
- **Decisions:**
  - **Decision:** Build the fusion as a separate package that imports the live-map and IMU code through adapters. **Alternatives considered:** extend `livemap/app.py` and `index.html` in place; copy the needed parts. **Reason:** The UWB map stays as tested; one serial reader and one packet parser remain (`SerialSource`, `communication.protocol`), and calibration logic is not duplicated.
  - **Decision:** Timestamp every reading on the Pi's `time.monotonic_ns()` (IMU: block-read midpoint; UWB: receive time), store the tag clock raw, latency corrections default 0 and labelled unmeasured. **Alternatives considered:** tag-to-Pi clock mapping; datasheet filter delay correction. **Reason:** One clock, no unmeasured delay presented as known; the raw tag clock and receive jitter are kept for later analysis.
  - **Decision:** Bounded re-ordering (hold 0.15 s, data-time watermark, logged ticks) with rejection of late events. **Alternatives considered:** state history with re-propagation. **Reason:** Thread-scheduling delays are milliseconds; the order depends only on logged data, so replay is exact. Latency corrections above the hold are refused by the configuration check.
  - **Decision:** Record all inputs in arrival order in one `inputs.jsonl`, outputs separately, raw serial bytes separately; lines flushed every 0.25 s by one writer thread with a bounded queue. **Alternatives considered:** per-sensor files; writing from the reader threads. **Reason:** One ordered input log makes replay deterministic; a slow card cannot block a reader; drops are counted.
- **Results / measurements:**
  - **Observed:** No hardware or Pi used. `python -m unittest discover -s fusion/tests -t .` (Windows, Python 3.11.4): 24 passed, including a threaded run with fake IMU and fake serial source whose session replays to identical outputs. `fusion_cli.py record --seconds 4 --serial COM99` on the PC without sensors: both readers reported down, the session closed complete and `check` reproduced its 3 output lines. Existing suites, no UWB or IMU file changed: `raptor/UWB` 124 tests OK (6 skipped: local captures absent), `imu_odometry` 47 OK, `tools` 7 OK.
  - **Simulation:** Fake sensors in the tests only; no estimator benchmark at this stage.
  - **Theoretical expectations:** Reader-to-estimator delays should stay far below the 0.15 s hold on a Pi 4; to be checked with the recorded `late_*` counters and `imu_dt_jitter_ms`.
  - **Unverified imported claims:** The Pi runs Python 3.14 with python3-smbus and the IMU at 100 Hz (user statement; not checked in this session).
- **Problems / open questions:** Not run on the Pi. `tools/worklog_guard.py check` reports three local J-Link installers over 50 MB (pre-existing, unstaged, untouched), so it exits 1 for that reason only.
- **Next steps:** Stage 3: IMU-only and EKF fusion in the same core; then the map page, demo, field guide.

### 2026-12-10 - Independently verify the completed IMU test campaign
- **Record ID:** maa-2026-12-10-imu-completed-campaign-review
- **Source:** Codex; local CSV replay, JSON metadata, README and source review; follows maa-2026-12-10-imu-12-run-analysis.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Independently replayed all 12 selected CSV files using analyze.analyze with both algorithms and default parameters; checked metadata and analysis warnings. Reviewed the updated defaults and test inventory.
- **Decisions:** No engineering decision made; implementation, defaults and datasets unchanged.
- **Results / measurements:**
  - **Observed:** python -m unittest -q passed 47 tests. All 12 metadata files report ACCEL_CONFIG2 readback 0x03 without setup warnings. Recomputed tilt/both median final errors: straight 0.121883 m, lturn 0.170902 m, rotate360 0.637417 m. Across nine motion runs: mean 0.431135 m, median 0.170902 m. rotate360 r1: causal 19.279060 m, both 2.229184 m; r3 worsens from 0.431771 to 0.637417 m. lturn r3 ends without detected rest; static endpoints are nominal. No new physical test or Pi connection.
  - **Simulation:** Existing synthetic unit tests only; no new benchmark.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** Current Pi deployment was not inspected; local documentation says the both default has not been deployed. The previously proposed start-tilt explanation for rotate360 r1 remains a hypothesis.
- **Problems / open questions:** Final endpoint errors do not establish trajectory accuracy or continuous real-time performance. Three repeats per type; no independent validation set for the selected correction. git pull --ff-only failed opening .git/FETCH_HEAD with Permission denied; commit and push unavailable under the read-only Git metadata permissions.
- **Next steps:** Verify both on the Pi, repeat the problematic rotation and incomplete-stop L-turn, and assess repeatability before claiming reliable standalone IMU positioning.

### 2026-12-10 - Analyze the 12 IMU odometry runs and make tilt and the both correction the defaults
- **Record ID:** maa-2026-12-10-imu-12-run-analysis
- **Source:** Claude Code; user request of 2026-12-10; local recordings in `imu_odometry/data/` made by the user on 2026-12-09 (static, straight) and 2026-12-10 (lturn, rotate360); follows maa-2026-12-09-imu-stop-correction and maa-2026-12-10-imu-readme-review.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:**
  - Ran `python analyze.py data/*.csv` in `imu_odometry/` on the 12 runs: static r1-r3 (`static_r1_20261209_203139`, `static_r2_20261209_203726`, `static_r3_20261209_203926`), straight r1-r3 (`straight_r1_20261209_210252`, `straight_r2_20261209_210559`, `straight_r3_20261209_205853`), lturn r1-r3 (`lturn_r1_20261210_163416`, `lturn_r2_20261210_164706`, `lturn_r3_20261210_165158`), rotate360 r1-r3 (`rotate360_r1_20261210_170041`, `rotate360_r2_20261210_170322`, `rotate360_r3_20261210_170513`). The glob does not enter `data/eski/`; straight has n=3.
  - `analyze.py`: the summary of each test now has mean, median and min-max rows (absolute errors). The stop-correction table has the same three rows per test and for all tests together (`hepsi`); median and range only from two runs on. Its rows follow the test order of the results table. Default `--algorithm` changed from `both` to `tilt`; `both` and `yaw` stay selectable.
  - `odometry.py`: `Params.stop_correction` default `rewind` -> `both`; `live.py` and `analyze.py` take their default from it. `live.py` already defaulted to `tilt` (Params default since maa-2026-12-09-imu-tilt-orientation); only its usage text changed. No threshold changed.
  - Tests: 47 (4 new: the summary helper, summary rows against the per-run rows, analyze defaults with the old algorithm still selectable, live defaults); one updated for the new default jump-list label.
  - `imu_odometry/README.md` (Turkish): status note, option tables, section 4, section 5 filled from the analyze output (results table, stop-correction table, limitations, diagnosis sentence), sections 7 and 9. `README.md`: IMU status line.
  - Diagnosis of rotate360 r1 with a scratch script outside the repository (method under Observed); defaults not changed by it.
- **Decisions:**
  - **Decision:** Default stop correction `both`, (a)+(b). **Alternatives considered:** keep `rewind` (default since maa-2026-12-09-imu-stop-correction); `off`; `debias`. **Reason:** User decision after the 12 runs. On the 9 runs with a measured end, new algorithm: (a)+(b) is below `rewind` in 7 of 9 and below causal in 8 of 9 (exact sign test, two-sided, p = 0.18 and 0.039); medians 0.171 / 0.352 / 0.432 m. The constant-residual assumption of (b) is still unverified.
  - **Decision:** `analyze.py` default `--algorithm tilt` (was `both`). **Alternatives considered:** keep `both` as the default. **Reason:** User request to make the new algorithm the default in analyze.py and live.py; the comparison stays available with `--algorithm both`, which section 5 uses.
  - **Decision:** Summary rows with median and min-max next to the mean, per test also in the stop-correction table. **Alternatives considered:** mean only; dropping rotate360 r1; a trimmed mean. **Reason:** User request: rotate360 r1 alone moves the mean (rotate360 causal mean 6.799 m, median 0.685 m). Median and range show this without discarding a measured run; per-test rows keep straight pushes, L turns and rotations apart.
  - **Decision:** No threshold changed, `turn_rate` included, after the rotate360 r1 diagnosis. **Alternatives considered:** `turn_rate` 0. **Reason:** User instruction; `--turn-rate 0` did not lower the r1 error (20.495 m against 19.279 m).
  - **Decision (user):** Leave `static_r3_20261209_205655.*` (empty CSV, old format) and `straight_r1_20261209_204436.*` (end not measured, sensor limit) in `data/eski/`, not deleted, outside the analysis. **Alternatives considered:** keep 204436 as straight r1. **Reason:** User decision; it closes the two-r1 question of maa-2026-12-09-imu-stop-correction. Its JSON lists (1, 0, 0) as measured, equal to the nominal end; `analyze.py` confirms the sensor-limit warning.
- **Results / measurements:**
  - **Observed:**
    - No hardware test in this session; the Pi was not accessed. Recordings by the user: Pi 4, MPU6500 (WHO_AM_I 0x70), 100 Hz, ACCEL_CONFIG2 0x03 read back in all 12. Replayed on Windows, Python 3.11.4, default thresholds. Commands: `python analyze.py data/*.csv` and `python analyze.py data/*.csv --algorithm both --no-plot`. The per-run rows (42) were identical before and after the code change.
    - End-position error, causal (no stop correction), new / old, median [min-max], m. With ZUPT: straight 0.224 [0.159-0.358] / 0.424 [0.222-0.430]; lturn 0.823 [0.332-1.044] / 0.316 [0.081-2.048]; rotate360 0.685 [0.432-19.279] / 0.294 [0.171-19.051]; static 0 by construction (end not measured, nominal 0). Without ZUPT: static 5.420 [1.853-6.384] / 3.413 [1.870-4.297]; straight 3.449 [0.817-4.276] / 4.172 [2.778-6.348]; lturn 10.011 [1.676-14.560] / 18.726 [13.941-21.202]; rotate360 1.737 [0.902-33.113] / 0.683 [0.663-30.185]. Yaw error with ZUPT, median: straight 0.9, lturn 0.9, rotate360 1.0 / 1.1 deg.
    - With (a)+(b), 9 measured runs: new mean 0.431, median 0.171, range 0.065-2.229 m; old 0.505, 0.132, 0.068-3.162 m. Median per test, new / old: straight 0.122 / 0.132, lturn 0.171 / 0.187, rotate360 0.637 / 0.079 m. Without rotate360 r1: mean 0.206 / 0.173 m.
    - Paired comparisons (exact two-sided sign test on the printed per-run values, scratch script): new below old with (a)+(b) in 7 of 9 (p = 0.18, median paired difference -0.018 m); causal with ZUPT in 3 of 9 (p = 0.51); without ZUPT in 3/3 straight, 3/3 lturn, 0/3 rotate360, 1/3 static. (a)+(b) below causal in 8 of 9 for both algorithms (p = 0.039); it increased the error in new rotate360 r3 (0.432 -> 0.637 m) and old lturn r1 (0.081 -> 0.187 m).
    - The user's statement that the new algorithm's advantage is in the uncorrected drift holds only for the no-ZUPT error of the push tests (straight, lturn); not for rotate360, static, or the causal error with ZUPT. README section 5 states this.
    - rotate360 r1 diagnosis, 5-15 s, new algorithm, default thresholds (scratch script replicating `TiltOdometry.update`; its end state matched `replay` exactly): turn hold (moving and window mean rate about the vertical above `turn_rate`) active in 845 of 999 moving samples; roll and pitch exactly constant inside hold runs (largest change 2e-15 deg) and changed only in three gaps (7.15-7.75, 9.34-9.84, 12.14-12.61 s), by at most 0.29 and 0.35 deg. World-frame horizontal acceleration: mean 26.0 mg at -18 deg; 1 s block means between -49 and +6 deg, 0.09-0.43 m/s^2, resultant ratio 0.95; in the heading frame the angle turned from +172 to +19 deg (ratio 0.71). Least-squares fits to 0.5 s block means, share of the sum of squares explained: world-fixed vector 0.76, sensor-fixed vector 0.43, start-tilt model (I - Rz(yaw)) A 0.85 with |A| 16.8 mg. Mean yaw rate 26 deg/s; moving 13.9 s (r2 7.9 s, r3 9.8 s). Same analysis for r2 (3-10 s) and r3 (2-11 s): hold active 74 % and 73 % of moving samples, world-fixed part 4.2 and 2.3 mg, explained 0.03 and 0.01. `--turn-rate 0` on r1: 20.495 m; old algorithm 19.051 m.
    - Warnings from `analyze.py`: lturn r3 ended before a stop was detected (end speed 0.02 m/s); static runs have no measured end. Two JSON ends were corrected by hand after recording (notes in the JSON): lturn r3 y, rotate360 r2 yaw sign.
    - `python -m unittest` in `imu_odometry/`: 47 passed (43 before the change).
  - **Simulation:** No new benchmark; the unit tests use synthetic data.
  - **Theoretical expectations:** With the turn hold, the attitude estimate turns about the world vertical. If the rotation axis is tilted against gravity at calibration and the "start is level" assumption takes that tilt as accelerometer offset, the gravity leak during a turn of yaw psi is (I - Rz(psi)) g t, where t is the horizontal tilt vector. Its world-fixed part t does not average out over a turn. The yaw-only algorithm has the same leak under this model, which agrees with its similar r1 error. 16.8 mg corresponds to about 1.0 deg. This is a hypothesis, not a verified cause.
  - **Unverified imported claims:** The user's reasons for the two exclusions (end of 204436 not measured) and that the motions were by hand. Location and floor were not recorded.
- **Problems / open questions:**
  - Three runs per test, moved by hand, two days; no confidence intervals. The ranking of the algorithms changes from run to run.
  - The cause of the rotate360 r1 outlier is not established; why only r1 has a large world-fixed leak (r2, r3: 2-4 mg) is unknown.
  - The `both` default has not been copied to or run on the Pi; the live displays of lturn r2-r3 and rotate360 used `rewind`, the others had no stop correction.
  - (b) increased the error in new rotate360 r3; its assumption is unverified in turns.
  - The diagnosis script is not in the repository; the method is described above.
  - Location / floor field in README section 5 is still blank.
- **Next steps:**
  - Copy `odometry.py`, `live.py` and `recording.py` to the Pi and check the live display with `both`.
  - Repeat rotate360 at about 8 s per turn and record location and floor; consider more than three runs per test.
  - Test the start-tilt hypothesis, for example by turning on a deliberately tilted board or comparing the leak with an independently levelled start.

### 2026-12-10 - Review IMU odometry before continuing the guide
- **Record ID:** maa-2026-12-10-imu-readme-review
- **Source:** Codex; local source, README, metadata and recorded-data inspection; work date 2026-12-10.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Reviewed imu_odometry README, implementation, recording and analysis workflow, synthetic generator and test coverage. Ran the existing unit suite and checked the recorded straight-push results.
- **Decisions:** No engineering decision made; implementation and thresholds unchanged.
- **Results / measurements:**
  - **Observed:** python -m unittest -q in imu_odometry passed all 43 tests. No Pi connection or new hardware experiment was performed.
  - **Simulation:** Existing synthetic cases exercised by the unit suite; no new benchmark campaign.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** Live operation of the stop correction remains unverified on the physical Pi.
- **Problems / open questions:** No lturn or rotate360 recordings in the local data folder. README section 8 contains historical hardware-status statements superseded by the opening status note. git pull --ff-only failed with Permission denied opening .git/FETCH_HEAD; Git metadata is read-only in this environment, so commit and push cannot be completed.
- **Next steps:** Continue through README with the user; verify current Pi deployment before live correction tests and collect missing turn recordings. Synchronize and commit this review record from a Git-writable environment.

### 2026-12-09 - Create a local-only localization study curriculum
- **Record ID:** maa-2026-12-09-private-localization-curriculum
- **Source:** Claude (project chat linked to the local folder through the desktop app; not Claude Code, no shell on the computer); user request of 2026-12-09; not an import.
- **Requirements:** Unverified - Proposal Report mapping pending (personal learning material, not a requirement deliverable).
- **What I did:** Read RULEBOOK.md, AGENTS.md, WORKFLOW.md, README.md and the LOG head/tail. Created `mehmetaliakinci_private/` with README.md, MUFREDAT.md (16-module self-paced curriculum covering state estimation, IMU, wheel odometry, UWB, camera/VIO, fusion architecture, fault detection, evaluation, real-time software, tuning and control, with mastery gates; about 585 focused hours estimated) and ILERLEME.md (progress and evidence tracker). Added `/mehmetaliakinci_private/` to `.gitignore` and one line to README.md. No other files were changed.
- **Decisions:**
  - **Decision:** Keep the curriculum in an ignored subfolder named `mehmetaliakinci_private`. **Alternatives considered:** Publishing it in the repository; storing it outside the repository. **Reason:** The owner asked for it to stay out of GitHub while sitting beside the working folder; `/private-local/` already uses the same pattern.
  - **Decision:** One interleaved theory-and-practice track with mastery gates and hour estimates instead of a calendar or two separate curricula. **Alternatives considered:** Separate theory and practice curricula; week-based schedule. **Reason:** The owner's free time varies with the exam calendar, and theory studied apart from implementation transfers poorly.
- **Results / measurements:**
  - **Observed:** Not performed. No Git command, `worklog_guard.py` run or `git check-ignore` check could be run in this session. Manual checks on the staged copies: the LOG insertion only adds lines above the first existing entry, and a text search found no existing record with this ID.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** The about 585 h total is a planning estimate for a student with an electrical engineering background, not a measurement; it will be recalibrated from the tracker.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Ignore rule, guard and diff review still have to be run locally. The M0 placement test has not been done.
- **Next steps:** From `MehmetAliAkinci/` run `git check-ignore -v mehmetaliakinci_private/README.md`, `python tools/worklog_guard.py check` and `git diff`; stage explicit paths (`.gitignore`, `README.md`, `LOG.md`) and commit as `[MehmetAliAkinci] short description`. Start M0 with a placement test.

### 2026-12-09 - Add a retrospective stop correction to the IMU odometry
- **Record ID:** maa-2026-12-09-imu-stop-correction
- **Source:** Claude Code; user specification of 2026-12-09; local recordings `imu_odometry/data/` of 2026-12-09 20:31-21:05, made by the user with the new `live.py`; follows maa-2026-12-09-imu-tilt-orientation and maa-2026-12-09-imu-accel-dlpf.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:**
  - `imu_odometry/odometry.py`: new `StopCorrection` with modes off, rewind (a), debias (b) and both, set by `Params.stop_correction` (default rewind). `State` gains `calm` (low-variance window), `cx` and `cy`; `x` and `y` stay causal. Both algorithms use it. `stop_corrected()` recomputes another mode from a replay.
  - `live.py`: `--stop-correction`. Prints the jump at each confirmed stop and the corrected position next to the causal one. The JSON holds both in `live.state` and every jump in `live.stops`.
  - `analyze.py`: per-mode errors and jump list; a table of causal against corrected errors for recordings with a measured end, with means per sensor set-up; the corrected path in the plot; the live-consistency check also covers `cx` and `cy`.
  - `simulate.py`: `shake` segment and `tilt_rates=False`.
  - Tests: 43 (7 new). README (Turkish): sections 3, 4, 5, 7, the new section 9, and the status note.
- **Decisions:**
  - **Decision:** The quiet interval starts at the first sample of the first window in the unbroken run of low-variance windows (acceleration and gyro spreads below `acc_std` and `gyro_std`) that ends with the confirmation. It never starts before the last still sample. **Alternatives considered:** The end of the first quiet window; the run of the tilt detector's `quiet` flag, which also checks |a| and the mean rate. **Reason:** The stationary decision is about the whole window; the user specified the low-variance interval; the spreads exist in both algorithms.
  - **Decision:** Keep `x` and `y` causal and add `cx` and `cy`. The correction is an offset applied at confirmation and does not feed back into the integration. **Alternatives considered:** Overwrite `x` and `y`. **Reason:** The user asked to keep the causal behaviour selectable and to log raw and corrected. Velocity is zero after a confirmed stop either way, so feedback would only move the same offset.
  - **Decision:** (b) works in the world frame, over the segment from the last still sample; for (a)+(b) the segment ends at the quiet start. **Alternatives considered:** A constant bias in the sensor frame; starting the segment at the first large motion. **Reason:** User specification; the last still sample is the only segment start the detector defines.
  - **Decision:** Default rewind. **Alternatives considered:** off; both (same mean on the real runs); debias. **Reason:** Rewind makes the fewest assumptions: it only undoes integration inside windows the detector itself judged stationary. The mean is 0.123 m against 0.122 m for both, which the evidence cannot separate. (b) assumes a constant residual, which the observed tilt lag (starting mid-push) does not satisfy.
  - **Decision:** No threshold changed, `turn_rate` included. **Alternatives considered:** `turn_rate` 0, which removed most of the tilt lag in three of four runs. **Reason:** The user said not to tune to a few recordings. The effect on end error was mixed. The turn hold exists for turns, and there are no turn recordings.
- **Results / measurements:**
  - **Observed:**
    - No hardware test was run in this work; the Pi was not accessed. The user's recordings were replayed on Windows (Python 3.11) with default thresholds.
    - Measured-end runs with the new set-up, new algorithm, error with ZUPT, causal / (a) / (b) / (a)+(b), in m:

      | Run | Causal | (a) | (b) | (a)+(b) |
      |---|---|---|---|---|
      | straight_r1_20261209_204436 | 0.033 | 0.057 | 0.147 | 0.101 |
      | straight_r1_20261209_210252 | 0.358 | 0.232 | 0.146 | 0.122 |
      | straight_r2_20261209_210559 | 0.159 | 0.098 | 0.080 | 0.072 |
      | straight_r3_20261209_205853 | 0.224 | 0.105 | 0.234 | 0.194 |
      | Mean, new algorithm | 0.193 | 0.123 | 0.152 | 0.122 |
      | Mean, yaw-only algorithm | 0.582 | 0.395 | 0.160 | 0.130 |

    - `data/eski/straight_r1_20261209_172746` (old set-up, not comparable): 1.165 / 0.920 / 0.180 / 0.175 m.
    - The user's evidence, checked:
      - Confirmed: from the moment speed fell below 0.35 m/s to the confirmed stop took 1.9-2.0 s, at 0.02-0.36 m/s, and the causal position moved 0.11-0.47 m.
      - Partly confirmed: the tilt estimate changed by 0.25-0.69 deg (roll and pitch combined) in the 2 s after confirmation.
      - Not confirmed: in all four runs the stop was confirmed at the first low-variance window. The horizontal check passed (`quiet_time` 0.01 s), and the `tilt_wait` fallback was never used. The delay is a decaying yaw oscillation after the push: in r3, gz reached +-10-25 deg/s with a period of about 1 s, until 6.6 s. The window spread is high during it, so (a) can only undo the last 0.5 s.
    - With `turn_rate` 0, the speed at confirmation fell from 0.13-0.29 to 0.05-0.08 m/s in three of four runs. End errors were 0.105 / 0.047 / 0.120 / 0.203 m.
    - Static runs with a nominal end: rewind changed static_r3_20261209_205513 from 0.049 to 0.017 m; all others stayed at 0.
    - Excluded: straight_r1_20261209_210212 (end not measured, estimate about 0 m); static_r2_20261209_205234 (moved at up to 1 m/s between 9.5 and 14 s, 28.7 s long); static_r3_20261209_205655.csv (empty file; `analyze.py` reports it as unreadable).
    - `python -m unittest`: 43 passed.
    - Playing straight r3 through `live.main` with a simulated sensor gave the jump (-0.096, +0.061 m) at 7.2 s.
  - **Simulation:** 20 seeds, default `Errors`, causal / (a) / (b) / (a)+(b), in m:
    - straight 0.070 / 0.050 / 0.029 / 0.029
    - lturn 0.129 / 0.093 / 0.045 / 0.042
    - rotate360 0.280 / 0.252 / 0.189 / 0.163
    - rotate360 with a 1 deg tilt 0.370 / 0.324 / 0.240 / 0.203
    - vibration-free 4 s push 0.986 / 1.000 / 1.002 / 1.000 (the known slow-motion failure)
    - Test scenario (1 m push, 0.4 deg pitch the gyro does not see, 1.5 s of shaking, vibration only): lag 0.365-0.381 deg; 0.382 / 0.281 / 0.108 / 0.091.
  - **Theoretical expectations:** A tilt error e appears as e g of horizontal acceleration: 0.004-0.012 g for 0.25-0.69 deg. (b) is exact when the residual is constant from the last still sample. The synthetic bias drift satisfies this; the observed tilt lag does not.
  - **Unverified imported claims:** The user's description: 0.15-0.35 m/s for 1.5-3.5 s, 0.2-0.9 m, a 0.3-0.4 deg lag, and late confirmation caused by the horizontal check and its 1 s fallback. The cause of the late confirmation was not reproduced. Whether the vehicle was still rolling during the oscillation cannot be told from the data.
- **Problems / open questions:**
  - Thin evidence: four runs, one test type, one floor, one day. The ranking changes from run to run, and (a) cannot be told apart from (a)+(b).
  - (b) is untested in turns.
  - Window-spread averaging lets the rewind reach about 0.1-0.2 s into the end of the vibration.
  - The tilt lag most likely comes from the turn hold during the yaw oscillation after the push; this is not changed.
  - There are two straight r1 recordings; the user decides which one goes into the README table.
- **Next steps:**
  - Copy `odometry.py`, `live.py` and `recording.py` to the Pi.
  - With a rigid mount, record lturn r1-r3 and rotate360 r1-r3.
  - Repeat the comparison on all 12 runs before choosing the default correction and `turn_rate`.
  - Check whether the yaw oscillation after the push comes from the vehicle or from the IMU mount.

### 2026-12-09 - Set the MPU6500 accelerometer filter and record the sensor registers
- **Record ID:** maa-2026-12-09-imu-accel-dlpf
- **Source:** Claude Code; user specification of 2026-12-09; follows the open problem in maa-2026-12-09-imu-tilt-orientation.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** `imu_odometry/live.py` now reads WHO_AM_I before configuring the sensor and writes ACCEL_CONFIG2 (0x1D). It then reads back 0x1A-0x1D and stores the model name (from WHO_AM_I; it was hard-coded "MPU6050"), WHO_AM_I, the written and read values and any mismatch in the recording JSON. New option `--accel-dlpf 0-7|off`, default 3. `analyze.py` warns about recordings without register readback, about a JSON model name that does not match WHO_AM_I, and about recordings made with different set-ups. The WHO_AM_I name table moved to `recording.py`. Updated `imu_odometry/README.md` (Turkish): earlier recordings are not comparable, all 12 tests must be re-recorded, the IMU must be rigidly mounted. The four earlier results moved to a separate table. Tests: 36 (6 new).
- **Decisions:**
  - **Decision:** Write ACCEL_CONFIG2 = 0x03 (bit 3 ACCEL_FCHOICE_B = 0, bits 2:0 A_DLPF_CFG = 3, bits 7:4 reserved = 0): 41 Hz, 11.80 ms delay, 1 kHz. **Alternatives considered:** A_DLPF_CFG = 4 (20 Hz, 19.80 ms) for more margin below the 50 Hz Nyquist limit of 100 Hz polling; 2 (92 Hz, 7.80 ms) for less delay. **Reason:** User's starting value; it matches the 41 Hz gyro filter set by CONFIG = 0x03. The option allows 4 if aliasing remains.
  - **Decision:** Write 0x1D only for WHO_AM_I 0x70 (MPU6500) and 0x73 (MPU9255). Never for 0x68 (MPU6050) or unknown values, which also produce a warning. **Alternatives considered:** Always write 0x1D; write it for every value other than 0x68. **Reason:** The register is documented only for these parts in the sources read, so nothing is written to an MPU6050 at an address it does not define for this purpose.
  - **Decision:** Take the bit layout and bandwidth table from the MPU-9255 register map and the register name and field from the MPU-6500 product specification. **Alternatives considered:** Wait for the MPU-6500 register map; use remembered values. **Reason:** RM-MPU-6500A-00 could not be downloaded (TDK and mirrors returned 502/503 or bot checks). The MPU-9255 table agrees with the one MPU-6500 data point in the product specification (A_DLPFCFG = 1 gives 184 Hz).
  - **Decision:** On a readback mismatch, warn on screen and in the JSON but keep recording. **Alternatives considered:** Abort the run. **Reason:** The raw data stay available; `analyze.py` reports the warning, and the README says to repeat the test.
  - **Decision:** Leave the existing recordings and their JSON files in `data/` unchanged. **Alternatives considered:** Correct the model name in them. **Reason:** They are raw records; `analyze.py` now reports the mismatch.
- **Results / measurements:**
  - **Observed:** No hardware test was run; the Pi was not accessed. `python -m unittest` in `imu_odometry/`: 36 tests passed (Python 3.11, Windows) on a simulated I2C bus with register memory. The tests cover: write order, readback, 0x1D never written for 0x68, the option values and invalid input, a register that does not keep its value, an unknown sensor, and the `analyze.py` warnings. `analyze.py` on the four 2026-12-09 recordings: each is flagged as made before the filter setting, with JSON model "MPU6050" but WHO_AM_I 0x70 (MPU6500).
  - **Documents read:** MPU-6500 Product Specification PS-MPU-6500A-01 rev 1.3 (05/15/2020), sec. 5.1, p. 27: "In ACCEL_CONFIG 2 (0x1D) set ACCEL_FCHOICE_B = 0 and A_DLPFCFG[2:0]=1(b001)" for 184 Hz. MPU-9255 Register Map RM-000008 rev 1.0 (10/10/2014), p. 9: reset value 0x00 for all registers except 107 and 117. Sec. 4.5: gyro DLPF_CFG = 3 gives 41 Hz, 5.9 ms. Sec. 4.8, pp. 14-15: Register 29 bits [7:4] reserved, [3] accel_fchoice_b, [2:0] A_DLPFCFG; A_DLPF_CFG 0 gives 460 Hz / 1.94 ms, 3 gives 41 Hz / 11.80 ms, ACCEL_FCHOICE = 0 gives 1.13 kHz / 4 kHz.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** If ACCEL_CONFIG2 was at its reset value in the earlier recordings, the accelerometer had 460 Hz bandwidth and vibration above 50 Hz aliased into the 100 Hz samples. With the new setting, the accelerometer lags the gyro by about 6 ms (11.80 against 5.9 ms).
  - **Unverified imported claims:** WHO_AM_I 0x70 = MPU6500-compatible, as given by the user. On an MPU6050, CONFIG filters both sensors (MPU-6000/6050 register map, not re-checked in this session).
- **Problems / open questions:** RM-MPU-6500A-00 itself was not read. The register values of the earlier recordings are unknown, because they were never read back. Whether aliasing caused the 0.5 m/s lateral velocity in straight r1 is unknown. The four earlier recordings cannot be compared with new ones. The 6 ms accelerometer-gyro delay difference is not compensated.
- **Next steps:** Copy `live.py`, `recording.py` and `odometry.py` to the Pi. Check that the start line shows MPU6500 and ACCEL_CONFIG2 0x03 without a warning. Mount the IMU rigidly and record all 12 tests with one `--accel-dlpf` value. Compare the vibration spread in pushes with the 2026-12-09 recordings. Check the values against RM-MPU-6500A-00 when it can be downloaded.

### 2026-12-09 - Estimate roll and pitch in the IMU odometry and make the stationary test tilt-invariant
- **Record ID:** maa-2026-12-09-imu-tilt-orientation
- **Source:** Claude Code; user specification of 2026-12-09; follows maa-2026-12-08-imu-odometry-tooling; local recordings `imu_odometry/data/` (static r1-r3, straight r1) of 2026-12-09.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added a second algorithm to `imu_odometry/odometry.py` (`Params.algorithm = "tilt"`, now the default): roll, pitch and yaw from all three gyro axes, gated accelerometer correction, gravity removed in the world frame, and a tilt-invariant stationary detector that re-estimates the three gyro biases and levels roll/pitch from gravity while still. The previous algorithm is kept unchanged as `"yaw"`. `analyze.py` replays both, with and without ZUPT, and plots roll/pitch. `live.py` takes `--algorithm`. `simulate.py` can add a tilt change during a segment and a tilt at calibration. Tests: 30 (8 new). Updated `imu_odometry/README.md` (Turkish), including that the IMU must be rigidly fixed.
- **Decisions:**
  - **Decision:** Take the calibration reading minus 1 g on Z as accelerometer offset, so the start is level, and follow only tilt changes. **Alternatives considered:** Take the whole calibration reading as tilt (a textbook complementary filter). **Reason:** At rest, tilt and offset cannot be separated in one position, and the sensor reads 1.057 g on Z, so offsets of tens of mg exist. Any split error makes the gravity estimate cone during turns. This choice matches the yaw-only assumption: level synthetic data give the same stationary flags and paths within 0.2 mm (ZUPT) and 6 mm (no ZUPT).
  - **Decision:** Hold roll/pitch during turns (0.5 s mean rate about the vertical above 10 deg/s). **Alternatives considered:** Always integrate all three gyro axes. **Reason:** With the IMU tilted 1 deg at calibration, the synthetic rotate360 error was 3.73 m without the hold, 0.37 m with it, and 0.28 m with the yaw-only algorithm. A cart turning in place on a flat floor does not tilt, so the x/y gyro rates in a turn are mostly axis error. The next stop re-levels.
  - **Decision:** Add one check to the specified detector: the horizontal part of the window-mean acceleration in the world frame (gyro attitude) must be below 0.03 g. After 1.0 s with every other check passed, skip it. **Alternatives considered:** Only window std, | |a| - 1 g | and gyro mean, as specified. **Reason:** |a| alone cannot tell smooth acceleration from tilt; 0.1 g horizontal changes |a| by 0.005 g. Without the check, a vibration-free 1 m push in 2.5 s was declared still mid-push: mean error 1.076 m against 0.035 m with the check (20 seeds; yaw-only 0.035 m). The 1.0 s fallback keeps a tilt the gyro missed from blocking ZUPT for good. Quiet-but-moving stretches inside synthetic pushes were at most 0.19 s, and 0 s in the real recording.
  - **Decision:** Correct roll/pitch while moving only if |a - expected gravity| < 0.01 g and |rate| < 2 deg/s, with gain 0.2 1/s. **Alternatives considered:** Gate on | |a| - 1 g | only, as specified. **Reason:** A norm gate passes smooth horizontal acceleration, which a continuous correction would absorb into tilt. The innovation gate also bounds | |a| - 1 g |.
  - **Decision:** Keep all thresholds at values chosen by reasoning; the new ones reuse the existing defaults where the meaning carries over. **Alternatives considered:** Tune on the four recordings. **Reason:** User instruction; there is one moving recording only.
- **Results / measurements:**
  - **Observed:** No hardware test was run; the Pi was not accessed. The four recordings made by the user on 2026-12-09 (Pi 4, MPU6500-compatible, `who_am_i` 0x70, 100 Hz) were replayed on Windows with default thresholds. Position error with / without ZUPT, new and old: straight r1 (measured end 1, 0, 0) 1.165 / 10.952 m new, 148.837 / 148.220 m old. Static r1-r3 (end not measured, nominal 0, 0, 0): with ZUPT 0 for both; without ZUPT new 2.258 / 4.552 / 9.544 m, old 3.389 / 6.589 / 2.262 m (means 5.451 and 4.080 m). In straight r1, the new detector finds rest from 5.8 s to the end; the old one only at 0-1.4 s. It estimates +2.48 deg pitch and +0.84 deg roll; accelerometer-implied change 2.36 / 0.79 deg, integrated x/y gyro about 2.37 / 1.1 deg. The old algorithm reaches 3.715 m only with `--acc-max` >= 0.05. The yaw-only replay matched the live state stored on the Pi. `python -m unittest` in `imu_odometry/`: 30 tests passed (Python 3.11, Windows). Computation 54 us per sample on this PC (yaw-only 39 us); not measured on the Pi.
  - **Simulation:** Assumed errors (`simulate.Errors`), 20 seeds, mean final position error, yaw-only / new, with ZUPT: straight 0.069 / 0.070 m; lturn 0.130 / 0.129; rotate360 0.277 / 0.280; 3 deg pitch during the push 4.554 / 0.071; 3 deg roll 4.863 / 0.068; lturn with +2 / -2 deg in the first push 23.766 / 0.129; IMU tilted 1 deg at calibration, lturn 0.130 / 0.151 and rotate360 0.277 / 0.370. Vibration-free 1 m push in 4 s: 0.924 / 0.986 m.
  - **Theoretical expectations:** A 3 deg tilt leaks 0.052 g. A tilt/offset split error e cones as 2 e sin(psi/2) during a turn of psi when x/y gyro rates are integrated.
  - **Unverified imported claims:** The recording conditions (straight push of about 1 m, measured end x = 1, y = 0) are as entered by the user.
- **Problems / open questions:** The straight error is still 1.17 m, mostly lateral. About 0.5 m/s of lateral velocity builds up in the most violent 0.5 s of the push (|gz| 114 deg/s, az 1.8 g); the old algorithm shows the same jump. Rest is detected only at 5.8 s. One moving recording does not show that the new algorithm is better in general, and no turn recordings exist. Without ZUPT the new static drift depends on `tilt_gain` (static r3: 44.9 / 9.5 / 2.1 m for 0 / 0.2 / 1.0), so it does not measure sensor drift. Known weaknesses: a sensor or floor tilted at calibration gives slightly more error in turns; smooth vibration-free acceleration lasting over about 1.5 s is taken for tilt. The rest reading changed by about 2 deg between the static runs and the straight run, which suggests a non-rigid mount. `live.py` writes only register 0x1A; on an MPU6500 that sets the gyro filter, and the accelerometer filter (0x1D, ACCEL_CONFIG2) stays at its reset value. Likely aliasing of vibration; not verified against the datasheet and not changed. Recording metadata still name the model "MPU6050".
- **Next steps:** Fix the IMU rigidly, copy the new `odometry.py` and `live.py` to the Pi, and record straight r2-r3, lturn r1-r3 and rotate360 r1-r3. Replay all 12 with `analyze.py` and choose the default algorithm and one common threshold set from them. Check the MPU6500 accelerometer filter register and the model name in the metadata.

### 2026-12-08 - Add test tooling for IMU-only 2D odometry
- **Record ID:** maa-2026-12-08-imu-odometry-tooling
- **Source:** Claude Code; user specification of 2026-12-08; starting point `imu_odom.py`.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added `imu_odometry/`: a hardware-independent odometry module, a live runner for the Pi that saves raw MPU6050 data (including the 5 s calibration) with the test name and measured end pose, a replay script with adjustable thresholds and plots, a synthetic data generator, automatic tests, and a Turkish guide with four tests of three runs each. Usage: [imu_odometry/README.md](imu_odometry/README.md).
- **Decisions:**
  - **Decision:** Compare the stationary window with the calibration bias. **Alternatives considered:** Compare with the continuously refreshed bias, as in `imu_odom.py`. **Reason:** The refreshed bias follows a slowly starting turn: a synthetic 100 deg turn at 1 deg/s^2 read 0 deg, and 88.6 deg after the change.
  - **Decision:** Standard library only on the Pi, plots on the PC. **Alternatives considered:** NumPy and matplotlib on the Pi. **Reason:** Earlier records show no NumPy or pip there.
  - **Decision:** "Without ZUPT" switches off the velocity reset, the yaw hold and the bias refresh together. **Alternatives considered:** Switch off only the velocity reset. **Reason:** It gives the plain integration that the test document uses as the IMU-only diagnostic.
- **Results / measurements:**
  - **Observed:** No hardware test was run and the Pi was not accessed. `python -m unittest` in `imu_odometry/` passed, 22 tests on Windows (Python 3.11), using synthetic data and a simulated I2C bus. The plots were inspected visually.
  - **Simulation:** Assumed sensor errors (`simulate.Errors`), 20 seeds, mean final position error with / without ZUPT: 1 m straight 0.069 / 0.443 m; 1 m, 90 deg, 1 m 0.130 / 1.299 m; 360 deg turn 0.277 / 0.686 m. A vibration-free 1 m push gave 0.035 m when done in 2.5 s but 0.924 m in 4 s, because slow motion is taken for standing still.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** The Pi setup (Ubuntu 26.04, bus 1, address 0x68, python3-smbus, IMU flat with X forward) is as given by the user.
- **Problems / open questions:** The detector thresholds are the untuned values of `imu_odom.py`. Smooth, slow or constant-speed motion can be mistaken for rest. Tilt is not estimated, so a floor slope appears as acceleration. The sampling rate on the Pi is unmeasured.
- **Next steps:** Run the 12 tests, tune the thresholds on the recordings with one common set, and fill in the results table.

### 2026-12-08 - Add UWB algorithm explanations and equations to the week 11 report
- **Record ID:** maa-2026-12-08-report-algorithms
- **Source:** Claude; user request of 2026-12-08; follows maa-2026-12-08-week11-report.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added short explanations with 12 native Word equations (two-way ranging, offset correction, position model, linear, nonlinear and Huber least squares, residual RMS) to the Mehmet Ali Akinci section of `Haftalık_rapor/Forge_week11_progress_report_MehmetAli.docx`.
- **Decisions:** No engineering decision made. Solver equations follow `raptor/UWB/localization/`.
- **Results / measurements:**
  - **Observed:** Document validation passed; pages inspected in LibreOffice. No new measurement.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** The ranging equation is the basic single-sided two-way ranging form.
  - **Unverified imported claims:** The ranging variant used by the supplied firmware (single- or double-sided) is not verified.
- **Problems / open questions:** Position error results are to be added by the user. No git commit or push.
- **Next steps:** Check equations in Word; confirm the firmware ranging variant.

### 2026-12-08 - Add UWB activities to the week 11 progress report
- **Record ID:** maa-2026-12-08-week11-report
- **Source:** Claude; user request of 2026-12-08; follows maa-2026-12-08-uwb-weekly-activities.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added a short first-person UWB summary with three figures to the Mehmet Ali Akinci section. The report was open in Word, so the result was saved as `Haftalık_rapor/Forge_week11_progress_report_MehmetAli.docx`; existing text was kept.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** Document validation passed; pages inspected in LibreOffice. No new measurement.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Sections 2-4 of the report may be out of date. No git commit or push.
- **Next steps:** Check the copy in Word and use it as the team report.

### 2026-12-08 - Weekly activity write-up and first four-anchor position record
- **Record ID:** maa-2026-12-08-uwb-weekly-activities
- **Source:** Claude; user request and live map screenshot of 2026-12-08; local session `map_20261208_003406`.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Wrote the UWB "activities completed in the last week" section as a Claude doc (https://claude.ai/artifact/GAUHYX7AAe296t6UT974Ax) with the range figures and the map screenshot.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** Four anchors, raw/NLS and calibrated toggled, 866 x 420 cm arena, anchors at 110 cm, tag at 0 cm. Of 2,902 packets after the final anchor entry: 1,714 FIX, 1,052 DEGRADED, 136 NO_FIX; 2,708 used four anchors; residual RMS median 10.2 cm, P95 21.9 cm.
  - **Simulation:** Not performed; the write-up cites the stored solver benchmark.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Position error against surveyed points is unmeasured. No git pull, commit or push; no shell on the PC.
- **Next steps:** Measure position error at surveyed floor points.

### 2026-12-08 - Report figures for the T2-A1 range error
- **Record ID:** maa-2026-12-08-uwb-range-figures
- **Source:** Claude; user request of 2026-12-08; local T2-A1 captures of Stages A and B.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added three report figures (PNG and PDF), a per-distance error table, suggested captions and the generating script in `raptor/UWB/results/figures/range_T2_A1/`.
- **Decisions:**
  - **Decision:** Show calibrated results held out by round. **Alternatives considered:** Apply the final 48.97 mm offset to the runs it was fitted on. **Reason:** The report should not score a model on its training data.
  - **Decision:** Show Stage A raw only. **Alternatives considered:** Calibrate Stage A too. **Reason:** The active model applies to the deployment setup.
- **Results / measurements:**
  - **Observed:** Recomputed from the 30 packet reports. Stage B raw to calibrated: bias +49.0 to +0.0 mm, RMSE 59.3 to 34.5, P95 106.9 to 64.1. Stage A raw: bias -105.1 mm, RMSE 142.4. These agree with the stored evaluation within 0.1 mm. Figures were inspected visually.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** No git pull, guard check, commit or push; no shell was available on the PC.
- **Next steps:** Insert the figures into the report, then commit and push.

### 2026-12-08 - Enter arena and anchor positions on the live map page
- **Record ID:** maa-2026-12-08-uwb-map-setup-form
- **Source:** Claude; user request of 2026-12-07.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added a setup form to the map page for arena limits, tag height and A1-A4, with a preview and click-to-place (`livemap/editor.py`, `GET /arena-form`, `POST /arena`). A live map applies and saves the values; `live_map.ps1` copies them back into the PC arena file.
- **Decisions:**
  - **Decision:** Keep the PC arena file as the copy that is deployed and fetch page edits into it. **Alternatives considered:** Keep the values only on the Pi. **Reason:** The script overwrites the Pi file at each start.
  - **Decision:** If both copies changed, use the PC file and keep the page version beside it. **Alternatives considered:** Newest timestamp wins. **Reason:** Neither version is lost silently.
- **Results / measurements:**
  - **Observed:** `tests/test_livemap.py` passed, 35 tests, in a Linux workspace. The form was inspected in headless Chromium with synthetic packets: preview, click-to-place, a rejected value, save and the following fix.
  - **Simulation:** The synthetic position was recovered after saving new anchor positions from the form.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Documentation:** Rewrote `raptor/UWB/livemap/README.md` as a guide for team members (demo, own computer, Pi, how it works) and linked it from both READMEs. `map demo --seconds 3` and `map check` ran in a fresh virtual environment on Linux.
- **Problems / open questions:** The `live_map.ps1` change was not executed. The form was not run on the Pi. The full test suite was not run. Not committed or pushed.
- **Next steps:** Run `live_map.ps1`, save from the page, stop, confirm the PC arena file holds the values, then commit and push.

### 2026-12-07 - Add a live 2D UWB map in the browser
- **Record ID:** maa-2026-12-07-uwb-live-map
- **Source:** Claude Code; user specification of 2026-12-07.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added `uwb_cli.py map live|replay|demo|check` and `live_map.ps1`. The Pi runs the existing LocalizationEngine on the tag's serial stream and serves a self-contained page with the arena, anchors, tag, trail and failure states. Live sessions save the serial log, fixes and arena file. Moved the serial reader from `uwb_cli.py` to `communication/serial_source.py` so the map shares it. Usage: [raptor/UWB/livemap/README.md](raptor/UWB/livemap/README.md).
- **Decisions:**
  - **Decision:** Python standard library with Server-Sent Events. **Alternatives considered:** WebSockets or a web framework; polling. **Reason:** The Pi has no pip or internet, and the data flows one way.
  - **Decision:** Write unmeasured anchors as TODO and never use them. **Alternatives considered:** Numeric placeholder positions with a warning. **Reason:** A placeholder position would produce a fix that looks real.
  - **Decision:** Serve only on the Pi's Tailscale address. **Alternatives considered:** All interfaces. **Reason:** The page has no login, the Pi is on the campus network and its firewall is off.
  - **Decision:** Blank the x and y numbers and leave only a dashed ring when there is no current fix. **Alternatives considered:** Keep the last position on screen. **Reason:** An old position must not look current.
  - **Decision:** Publish a `pose` message that names its source. **Alternatives considered:** Send the UWB engine record to the page. **Reason:** IMU, odometry or fused poses can be added without changing the page.
- **Results / measurements:**
  - **Observed:** On the Pi, T2 with A1 powered: A1 answered, A2-A4 timed out, 4.99 packets/s over 64 s, 13.6% of one CPU core (the existing `localize live` uses about 15% including start-up). Updates reached the PC browser every 200 ms on average, 214 ms at most, over 20 s. Every result was NO_FIX, because only A1 has a position. A1 read 0.91-0.94 m although the arena file puts it 1.10 m above the tag, which is impossible, so z or tag_z does not match the current placement. Ctrl+C, `-Stop` and closing the window each stopped the map on the Pi and completed its session files. The suite passed with 119 tests on Windows (6 skipped).
  - **Simulation:** Noise-free synthetic positions in all four quadrants were recovered within 5 mm. The page was inspected in headless Edge with synthetic data: fix, three anchors, no fix, stale, outside the arena, connection lost, calibrated ranges and a second pose source.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** The A1 position and the arena limits are as given by the user.
- **Problems / open questions:** No real position has been shown yet. Positions of A2-A4 and the T2 height are not measured.
- **Next steps:** Measure A1-A4 and the T2 height, replace the TODOs, power all four anchors and compare the map with taped positions.

### 2026-12-07 - Add per-link UWB range calibration and connect it to localization
- **Record ID:** maa-2026-12-07-uwb-link-calibration
- **Source:** Claude Code; user specification of 2026-12-07; local T2-A1 captures of Stages A and B.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added a calibration stage that corrects each set-tag-anchor link with its own model, usable alone (`uwb_cli.py ranges correct|replay|live`) and in localization (`range_method: calibrated`). Added field-run import, held-out evaluation and versioned training, trained Set 1 / T2 / A1, and copied the workspace to a new Pi folder, `~/raptor/uwb_cal`. Usage: [raptor/UWB/ranging/README.md](raptor/UWB/ranging/README.md).
- **Decisions:**
  - **Decision:** Subtract a constant 48.97 mm for T2-A1. **Alternatives considered:** Raw; affine. **Reason:** Offset had lower held-out RMSE than raw in 3 of 3 rounds; affine beat offset in only 2 of 3, by 0.3 mm overall.
  - **Decision:** Train on Stage B only. **Alternatives considered:** Stage A, or both. **Reason:** Stage B uses the deployment heights, and a Stage A model raises Stage B RMSE from 59.3 to 157.4 mm.
  - **Decision:** Give the solver the corrected slant range. **Alternatives considered:** Convert to horizontal range first. **Reason:** The solver already models anchor and tag heights, so converting would count height twice.
  - **Decision:** Pass the raw range with a status where a link has no model. **Alternatives considered:** Reuse the A1 model; drop the range. **Reason:** Only T2-A1 has been measured, and the solver needs at least three anchors.
  - **Decision:** Point ACTIVE_PROFILE at `deployment.yaml`. **Alternatives considered:** Keep `profile_v001.json`. **Reason:** One arena setting then enables calibration. The older `--range offset` and `--range affine` comparisons now need `--profile config/calibration/profiles/profile_v001.json`.
- **Results / measurements:**
  - **Observed:** Stage A has 12 runs, 7,159 valid and 38 unavailable ranges; Stage B has 18 runs, 10,715 valid and 83 unavailable. Stage B held out by round, raw to offset: bias +49.0 to +0.0 mm, MAE 50.0 to 27.8, RMSE 59.3 to 34.5, P95 107.0 to 64.2, maximum 266.9 to 213.2. Three of 18 runs got worse (B_022, B_023, B_029). A 10 s live check on the Pi corrected 48 of 49 T2-A1 packets and kept one timeout unavailable; live localization reported the A1 distance and NO_FIX. The true live distance was not measured. With calibration off, output matched the previous code on 56,685 replayed records. The suite passed with 89 tests on Windows (6 skipped, because the 3 December captures now sit in Old_tests) and on the Pi (7 skipped).
  - **Simulation:** Four synthetic anchors through the real solver: A1 corrected once, A2-A4 unchanged, known XY recovered within 2 mm without noise. With 20 mm noise and a 49 mm A1 bias, position RMSE fell from 5.6-5.7 cm to 3.4-3.7 cm over three seeds. With the same bias on all four anchors and only A1 corrected, it fell from 8.9 to 8.0 cm while the maximum error rose from 14.2 to 16.5 cm.
  - **Theoretical expectations:** At 25 cm horizontal and 110 cm height difference, a 42 mm slant error becomes 148 mm horizontally.
  - **Unverified imported claims:** The T2 antenna height of 0 cm is operator-entered; each centimetre higher adds about 7 mm to the fitted bias.
- **Problems / open questions:** Stage B covers one day, one room and no motion. Stage A reads 105 mm short while Stage B reads 49 mm long, and the cause is unknown. Physical four-anchor XY accuracy is unmeasured.
- **Next steps:** Measure the T2 antenna height; check T2-A1 live at an unused, tape-measured distance; calibrate A2-A4; measure XY error at surveyed points.

### 2026-12-07 - Complete deployment-height runs and enable Stage C
- **Record ID:** maa-2026-12-07-uwb-stage-c-recorder
- **Source:** Local field reports and schedule, Codex, 2026-12-07.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Reviewed B_013 through B_030 and extended run selection to the scheduled Stage C height comparisons.
- **Decisions:**
  - **Decision:** Count the operator-reported 21:23 B_020 capture once and retain the earlier capture separately. **Alternatives considered:** Pool both captures. **Reason:** The plan specifies three placements per distance.
- **Results / measurements:**
  - **Observed:** The 18 selected reports contain 10,715 valid ranges. B_030 returned 594 valid ranges and a +35.10 mm mean error. Offline replay with simulated SSH and transfer verified A_001, B_030 and C_031 setup labels, duration arguments and report references.
  - **Simulation:** No radio simulation performed.
  - **Theoretical expectations:** A 50 cm horizontal separation at equal heights gives a 0.50 m slant reference.
  - **Unverified imported claims:** None.
- **Problems / open questions:** The physical Stage C capture is pending. Git could not write FETCH_HEAD.
- **Next steps:** Collect C_031 with both antennas at the low tag height.

### 2026-12-07 - Complete the equal-height baseline and enable deployment captures
- **Record ID:** maa-2026-12-07-uwb-stage-b-recorder
- **Source:** Local field reports, schedule and Codex verification, 2026-12-07.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Checked all 12 Stage A reports with valid samples and extended the PowerShell recorder to scheduled Stage B runs.
- **Decisions:**
  - **Decision:** Reuse the existing recorder and compute the slant reference from three field measurements. **Alternatives considered:** A separate B recorder or fixed antenna heights. **Reason:** Preserve the tested capture path and account for the actual installation.
- **Results / measurements:**
  - **Observed:** The 12 successful runs contain 7,159 valid ranges. The earlier empty A_010 attempt is excluded. Offline checks with simulated SSH and file transfer exercised the recorder and report generator for A_012 and B_013. Horizontal separation 25 cm and a 60 cm height difference produced a 0.65 m reference in both setup and report.
  - **Simulation:** No RF simulation performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Physical deployment heights and the first live B capture are pending. Git pull could not write FETCH_HEAD.
- **Next steps:** Measure A1 and T2 heights and collect B_013 for 120 seconds with an open path.

### 2026-12-05 - Fix table split, symbols and error magnitudes in test document v3
- **Record ID:** maa-2026-12-05-localization-test-document-v3-symbols-and-magnitudes
- **Source:** Claude; user request on 2026-12-05 after a Word PDF export of v3.
- **Requirements:** LOC-1 and LOC-3 limits now apply to the error magnitude; limit values unchanged.
- **What I did:** Started Section 9 on a new page so Table 19 is not split; replaced plain-text symbols (h_t, sigma_r, d_ref, z_i) with inline Word equations; wrote LOC-1 and LOC-3 as |e_r| and |e_theta| in the requirement, test and analysis text; removed empty paragraphs before forced page breaks.
- **Decisions:** **Decision:** Judge signed range and heading errors by magnitude. **Alternatives considered:** Leave the wording as signed values. **Reason:** A large negative error would otherwise appear to pass.
- **Results / measurements:**
  - **Observed:** 16 pages in LibreOffice with math rendering; equations and Table 19 displayed correctly. No physical test.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Unchanged.
  - **Unverified imported claims:** New layout not checked in Microsoft Word.
- **Problems / open questions:** Setup photo or sketch and cover details missing. Guard, commit and push pending.
- **Next steps:** User checks in Word.

### 2026-12-05 - Remove page gap after Section 8.3 in test document v3
- **Record ID:** maa-2026-12-05-localization-test-document-v3-gap-after-8-3
- **Source:** Claude; user request on 2026-12-05.
- **Requirements:** Unchanged.
- **What I did:** Removed the forced page break before Section 8.4 and allowed the plot table to flow.
- **Decisions:** **Decision:** Let Section 8.4 follow 8.3 directly. **Alternatives considered:** Keep the forced break. **Reason:** User saw a large blank area.
- **Results / measurements:**
  - **Observed:** 14 pages in LibreOffice.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** None.
  - **Unverified imported claims:** Layout in Microsoft Word not checked.
- **Problems / open questions:** Guard, commit and push pending.
- **Next steps:** User checks in Word.

### 2026-12-05 - Final text and layout review of test document v3
- **Record ID:** maa-2026-12-05-localization-test-document-v3-final-review
- **Source:** Claude; user request on 2026-12-05.
- **Requirements:** Course Test Document Assessment Guidelines; limits unchanged.
- **What I did:** Reviewed all text and layout of v3; made vehicle wording consistent, reordered fusion and analysis paragraphs, clarified procedures, renamed range table columns, added a stop-along-route plot entry, adjusted page breaks and minus signs; checked equation XML text.
- **Decisions:** **Decision:** Keep content and limits, edit only consistency and layout. **Alternatives considered:** Further content changes. **Reason:** Submission deadline.
- **Results / measurements:**
  - **Observed:** 14 pages in LibreOffice; equations not displayable there. No physical test.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Unchanged.
  - **Unverified imported claims:** Layout in Microsoft Word not checked.
- **Problems / open questions:** Environment photo, room name and board sketch missing. Word check, guard, commit and push pending.
- **Next steps:** User checks the document in Word and submits.

### 2026-12-05 - Label hand-set and system-measured poses in test document v3
- **Record ID:** maa-2026-12-05-localization-test-document-v3-actual-vs-measured
- **Source:** Claude; user request on 2026-12-05.
- **Requirements:** Return position limit 35 cm unchanged; heading recorded.
- **What I did:** Renamed return table columns to actual start pose set by hand and return pose measured by the system, and updated the related text and equations to errors against the actual start pose.
- **Decisions:** **Decision:** Use the hand-set start pose as ground truth for the return. **Alternatives considered:** Difference between start and return estimates. **Reason:** User wants the hand and device measurements clearly distinguished.
- **Results / measurements:**
  - **Observed:** Document rebuilt; no physical measurement.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Ideal error is zero.
  - **Unverified imported claims:** Hand placement accuracy of a few centimetres and degrees.
- **Problems / open questions:** Return position error overlaps with the S6 result. Guard, commit and push pending.
- **Next steps:** User review.

### 2026-12-05 - Remove push speed levels from test document v3
- **Record ID:** maa-2026-12-05-localization-test-document-v3-no-speed-levels
- **Source:** Claude; user request on 2026-12-05.
- **Requirements:** Limits unchanged.
- **What I did:** Removed slower and faster conditions and the push speed parameter and plot from v3; the vehicle run is repeated three times as T1-T3; tables updated.
- **Decisions:** **Decision:** No speed parameter. **Alternatives considered:** Qualitative slower and faster runs. **Reason:** User preference; speed is not controlled by hand.
- **Results / measurements:**
  - **Observed:** Document rebuilt, 17 pages in LibreOffice; no physical test.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** None new.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Guard, commit and push pending.
- **Next steps:** User review.

### 2026-12-05 - Replace pose measurement with return-to-start difference in test document v3
- **Record ID:** maa-2026-12-05-localization-test-document-v3-return-difference
- **Source:** Claude; user request on 2026-12-05.
- **Requirements:** Return stop S6 position limit 35 cm unchanged; heading difference recorded.
- **What I did:** Removed the front and rear mark method and pose table; the vehicle is placed by hand on floor marks and returned to the start pose; added a table and equations for position and heading differences between return and start estimates.
- **Decisions:** **Decision:** Use the start pose as the reference for the return. **Alternatives considered:** Front and rear mark measurement. **Reason:** User places the vehicle back in the same pose by hand and wants the estimated difference.
- **Results / measurements:**
  - **Observed:** Document rebuilt; no physical measurement.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Ideal difference is zero.
  - **Unverified imported claims:** Hand placement accuracy of a few centimetres and degrees.
- **Problems / open questions:** Placement uncertainty not quantified. Guard, commit and push pending.
- **Next steps:** User review.

### 2026-12-05 - Use one fixed tag height in test document v3
- **Record ID:** maa-2026-12-05-localization-test-document-v3-fixed-height
- **Source:** Claude; user request on 2026-12-05.
- **Requirements:** Limits unchanged.
- **What I did:** Removed the board height parameter, 0.7 m and 0.5 m cases and related rows and plot; static and range tests use the vehicle with the tag at its fixed measured height; range reference is computed from horizontal distance and antenna heights.
- **Decisions:** **Decision:** Measure tag height once and keep it fixed. **Alternatives considered:** Vary tag height. **Reason:** Antennas keep a fixed height on the robot.
- **Results / measurements:**
  - **Observed:** Document rebuilt; no physical measurement.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Predictions are independent of height.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Fixed tag height value not yet measured. Guard, commit and push pending.
- **Next steps:** Measure tag and anchor heights.

### 2026-12-05 - Add 0.5 m grid ground truth and return-to-start to test document v3
- **Record ID:** maa-2026-12-05-localization-test-document-v3-grid-return
- **Source:** Claude; user request on 2026-12-05.
- **Requirements:** LOC-4 now includes the return stop S6, limit 35 cm.
- **What I did:** Defined test points as corners of a 0.5 m floor grid, added chosen-corner and vehicle pose tables, a two-mark pose equation, and a return-to-start stop in v3.
- **Decisions:** **Decision:** Measure the actual stopped pose from front and rear marks against the grid. **Alternatives considered:** Fixed point coordinates; forcing the vehicle into the exact start pose. **Reason:** Available area is uncertain and the vehicle will not stop exactly aligned.
- **Results / measurements:**
  - **Observed:** Document rebuilt; no physical measurement.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Predictions still refer to the suggested corners.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Final area size unknown. Guard, commit and push pending.
- **Next steps:** Lay the grid and confirm chosen corners.

### 2026-12-05 - Add test point and stop coordinate table to test document v3
- **Record ID:** maa-2026-12-05-localization-test-document-v3-stop-coordinates
- **Source:** Claude; user question on 2026-12-05.
- **Requirements:** Ground truth must be recorded for test points and stops.
- **What I did:** Added a table with planned coordinates, stop headings and empty measured columns to Section 6 of v3 and its builder.
- **Decisions:** **Decision:** Use measured coordinates as ground truth. **Alternatives considered:** Planned coordinates only in text. **Reason:** Actual floor marks may differ from plan.
- **Results / measurements:**
  - **Observed:** Document rebuilt; no physical measurement.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** None new.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Guard, commit and push pending.
- **Next steps:** Measure and fill coordinates.

### 2026-12-05 - Change vehicle test to one run with five stops and IMU drift diagnostic
- **Record ID:** maa-2026-12-05-localization-test-document-v3-five-stops
- **Source:** Claude; user request on 2026-12-05.
- **Requirements:** LOC-4 is now position RMSE at each of five stops, limit 35 cm.
- **What I did:** Replaced routes R1-R3 in v3 with one hand-pushed run G1, P2, P3, G2, P4; removed numeric speed levels and speed estimation; added an IMU-only diagnostic table and drift fit; updated tables, plots, demo and layout.
- **Decisions:** **Decision:** Report UWB-only and fused results at each stop, plus IMU-only error as a diagnostic without pass limit; runs are only slower or faster. **Alternatives considered:** Single goal per route; set speeds. **Reason:** User request; speed cannot be set by hand, and bounded fused error alone would not show IMU drift.
- **Results / measurements:**
  - **Observed:** Document rebuilt in LibreOffice; no physical test.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Stop RMSE 11-13 cm with UWB; IMU-only error grows with time.
  - **Unverified imported claims:** None.
- **Problems / open questions:** EKF and IMU-only processing not implemented. Word equation check, guard, commit and push pending.
- **Next steps:** User review; implement logger and processing.

### 2026-12-05 - Change motion test in test document v3 to a hand-pushed vehicle drive
- **Record ID:** maa-2026-12-05-localization-test-document-v3-vehicle-drive
- **Source:** Claude; user request on 2026-12-05.
- **Requirements:** LOC-4 is now position RMSE at the goal after the drive, limit 35 cm.
- **What I did:** Mounted the board on a hand-pushed wheeled vehicle for T-LOC4, added known-start filter initialization, speed estimate and planned zero-velocity correction, replaced the checkpoint laps with routes R1-R3 from P1, and updated parameters, tables, analysis, demo, layout figure and README.
- **Decisions:** **Decision:** IMU contributes to position and velocity from a known start, with UWB correction; evaluate after stopping at the goal. **Alternatives considered:** Heading-only IMU use; checkpoint laps. **Reason:** User defined the fused experiment this way; the planned EKF state already includes position and velocity.
- **Results / measurements:**
  - **Observed:** Document rebuilt, 16 pages in LibreOffice; no physical test.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Goal RMSE 11-13 cm from nominal HDOP and assumed 10 cm range error; accelerometer bias 0.05 m/s2 gives about 2.5 m after 10 s without correction.
  - **Unverified imported claims:** A wheeled vehicle will be available.
- **Problems / open questions:** EKF and zero-velocity correction not implemented. Word equation check, guard, commit and push pending.
- **Next steps:** User review; implement logger and filter.

### 2026-12-05 - Remove plumb line and phone stopwatch from test document v3
- **Record ID:** maa-2026-12-05-localization-test-document-v3-no-plumb-phone
- **Source:** Claude; user request on 2026-12-05.
- **Requirements:** Course rubric requires verification of measurement devices.
- **What I did:** Removed the plumb line and phone stopwatch, changed the clock check to Pi network time and timer, changed board alignment to a centred support, renumbered device checks M1-M7.
- **Decisions:** **Decision:** Use only the Pi for timing and a centred support for alignment. **Alternatives considered:** Plumb line and phone stopwatch. **Reason:** User preference for a simpler procedure.
- **Results / measurements:**
  - **Observed:** Document rebuilt; no physical measurement.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** None new.
  - **Unverified imported claims:** Pi has network access for NTP during tests.
- **Problems / open questions:** Alignment by support is less accurate than a plumb line. Guard, commit and push pending.
- **Next steps:** User review.

### 2026-12-05 - Simplify angle and clock checks in test document v3
- **Record ID:** maa-2026-12-05-localization-test-document-v3-angle-clock-checks
- **Source:** Claude; user request on 2026-12-05.
- **Requirements:** Course rubric requires verification of measurement devices.
- **What I did:** Replaced the 3-4-5 triangle check with a protractor check and the 600 s clock check with a 60 s logged recording timed by phone, in v3 and its builder.
- **Decisions:** **Decision:** Use protractor and log-based clock check. **Alternatives considered:** 3-4-5 triangle; online clock comparison. **Reason:** Simpler procedure requested by user.
- **Results / measurements:**
  - **Observed:** Document rebuilt; no physical measurement.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** 1 degree angle error corresponds to about 5 cm lateral offset at 3 m.
  - **Unverified imported claims:** Protractor availability assumed.
- **Problems / open questions:** Protractor axes are less precise than the triangle method. Guard, commit and push pending.
- **Next steps:** User review.

### 2026-12-05 - Change tape verification reference in test document v3
- **Record ID:** maa-2026-12-05-localization-test-document-v3-ruler-check
- **Source:** Claude; user request on 2026-12-05.
- **Requirements:** Course rubric requires verification of measurement devices.
- **What I did:** Replaced the A4-sheet check of the tape measure with a two-ruler check in v3 and its builder; updated the verification record rows.
- **Decisions:** **Decision:** Verify the tape against two separate steel rulers. **Alternatives considered:** A4 sheets; no tape check. **Reason:** User preference while keeping rubric verification.
- **Results / measurements:**
  - **Observed:** Document rebuilt; no physical measurement.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** 300 mm per ruler, 600 mm combined.
  - **Unverified imported claims:** Ruler length of 300 mm is assumed.
- **Problems / open questions:** Confirm ruler availability and length. Guard, commit and push pending.
- **Next steps:** User review.

### 2026-12-05 - Revise test document v3 after rubric self-assessment
- **Record ID:** maa-2026-12-05-localization-test-document-v3-rubric-revision
- **Source:** Claude; work date 2026-12-05; course Test Document Assessment Guidelines; user approval to apply improvements.
- **Requirements:** Module limits unchanged.
- **What I did:** Revised v3 and builder: device verification (A4 chain, online clock, raw UWB check, analysis software cases), HDOP-based predicted values in static and moving tables, 4 m range and 0.7 m height steps, lap speed rows, EKF definitions, offset, wrap, standard deviation, P95, confidence interval and speed equations, per-parameter plot list and a template figure.
- **Decisions:** **Decision:** Use an assumed 10 cm residual range error for predicted position RMSE while keeping the 35 cm pass limit. **Alternatives considered:** Show only limits in the expected column. **Reason:** Rubric asks for expected performance and error.
- **Results / measurements:**
  - **Observed:** Rendered to 16 pages with LibreOffice; equations not displayable there. No physical test.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Predicted RMSE 11-14 cm from nominal HDOP and assumed 10 cm range error.
  - **Unverified imported claims:** EKF model is a proposed design.
- **Problems / open questions:** Room name, photo and board sketch missing. Word equation check, guard, commit and push pending.
- **Next steps:** User review; add environment photo and board sketch.

### 2026-12-05 - Restore v3 layout with mode comparison
- **Record ID:** maa-2026-12-05-localization-test-document-v3-restore
- **Source:** Claude; work date 2026-12-05; user request to restore Claude's v3 form including the latest additions and keep working on v3.
- **Requirements:** No change to limits.
- **What I did:** Backed up the previous v3 DOCX as RAPTOR_2D_Localization_Test_Document_v3_backup.docx, then regenerated v3 from the updated builder with Section 8.2 (improvement equation and comparison table) and mode-separated demo rows.
- **Decisions:** **Decision:** Use v3 and its builder as the single working version. **Alternatives considered:** Keep the rewritten v3 variant. **Reason:** User reports a problem with it and requests the earlier form.
- **Results / measurements:**
  - **Observed:** Rendered to 14 pages with LibreOffice; added pages inspected; equations not displayable there. No physical test.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Improvement expected near zero for static points; not demonstrated.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Word check, guard, commit and push pending.
- **Next steps:** Continue section edits on v3.

### 2026-12-05 - Add UWB-only versus fusion comparison to test document v3
- **Record ID:** maa-2026-12-05-localization-test-document-v3-mode-comparison
- **Source:** Claude; work date 2026-12-05; user approval of three additions.
- **Requirements:** No change to limits.
- **What I did:** Found the v3 DOCX rewritten since the previous Claude edit and edited that current file in place: added Section 9.2 with improvement equation (16) and an empty comparison table (new Table 19, former Table 19 now 20); split the position, checkpoint and output-rate demo summary rows by mode.
- **Decisions:** **Decision:** Edit the current DOCX directly. **Alternatives considered:** Regenerate with build_localization_test_document_v3.py. **Reason:** The builder no longer matches the current document and would overwrite the rewrite.
- **Results / measurements:**
  - **Observed:** Rendered with LibreOffice (17 pages); added pages inspected; equations not displayable there. No physical test.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** build_localization_test_document_v3.py is stale. No log entry for the intervening rewrite was found at the top of LOG.md. Word check, guard, commit and push pending.
- **Next steps:** User review in Word.

### 2026-12-05 - Remove anchor fault test from localization test document v3
- **Record ID:** maa-2026-12-05-localization-test-document-v3-no-fault
- **Source:** Claude; work date 2026-12-05; user instruction with the assigned topic image.
- **Requirements:** Anchor-fault requirement (FR2.2 comparison) removed from this document's scope.
- **What I did:** Removed T-LOC5, the faulty-anchor requirement, related parameter, HDOP column, text, plot and demo item from the v3 document and builder; updated the layout legend.
- **Decisions:** **Decision:** Limit the document to four-anchor 2D localization, UWB-only and UWB-IMU fusion. **Alternatives considered:** Keep blocked or missing anchor tests. **Reason:** User states they are not part of the assigned topic.
- **Results / measurements:**
  - **Observed:** Rendered to 13 pages with LibreOffice; text searched for remaining fault content. No physical test.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Word visual check pending. Guard, commit and push not performed.
- **Next steps:** User review.

### 2026-12-05 - Expand explanatory text in localization test document v3
- **Record ID:** maa-2026-12-05-localization-test-document-v3-explanations
- **Source:** Claude; work date 2026-12-05; user request for more detailed and clearer explanatory sections.
- **Requirements:** No change.
- **What I did:** Expanded aim, subsystem, requirements, parameters, ground truth, environment, per-test aim, ground truth and expected outcome, analysis and demonstration text in the v3 document and builder.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** Rendered to 14 pages with LibreOffice; equations not displayable there.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Expected outcomes reworded; limits unchanged.
  - **Unverified imported claims:** None new.
- **Problems / open questions:** Word visual check pending. Guard, commit and push not performed.
- **Next steps:** User review.

### 2026-12-05 - Reformat localization test document v3
- **Record ID:** maa-2026-12-05-localization-test-document-v3-layout
- **Source:** Claude; work date 2026-12-05; user request for a tidier and clearer layout; follows maa-2026-12-05-localization-test-document-v3.
- **Requirements:** No change.
- **What I did:** Updated the v3 document and builder: colon labels, centred title and captions, justified body text, shaded table headers, merged repeated row labels, symbol list under the range equation, page breaks per test.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** Rendered to 12 pages with LibreOffice and inspected; equations and inline symbols not displayable there.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Word visual check pending. Guard, commit and push not performed.
- **Next steps:** User review.

### 2026-12-05 - Simplify localization test document for hand-moved board (v3)
- **Record ID:** maa-2026-12-05-localization-test-document-v3
- **Source:** Claude; work date 2026-12-05; user-supplied constraints (MPU6050, hand-moved board, not on robot, tape measure only, demo in about two weeks, submission this evening).
- **Requirements:** Module-test limits from maa-2026-12-05-development-test-limits; proposal targets listed separately; latency not covered.
- **What I did:** Created Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Document_v3.docx, its builder and layout_v3.png: nine sections, tests T-LOC1 to T-LOC5, native equations, empty tables with demo column.
- **Decisions:** **Decision:** Use five simple tests with 5 s stops at checkpoints. **Alternatives considered:** v2 set of seven tests with video synchronization. **Reason:** Available tools and deadline.
- **Results / measurements:**
  - **Observed:** Layout rendered with LibreOffice (equations not displayable there). No physical test.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Nominal HDOP only.
  - **Unverified imported claims:** All four anchors reported working by user; only single-anchor data recorded so far. MPU6050 settings are planned.
- **Problems / open questions:** EKF and IMU logging not verified as implemented. Equation appearance needs Word check. Worklog guard, commit and push not performed.
- **Next steps:** Review in Word and submit; then implement IMU logging and fusion, run four-anchor tests.

### 2026-12-05 - Create localization test document v2 with native equations
- **Record ID:** maa-2026-12-05-localization-test-document-v2
- **Source:** Claude; work date 2026-12-05; user request for a separate Word file with real equations and IMU fusion; follows maa-2026-12-05-localization-test-document-full-draft and maa-2026-12-05-development-test-limits.
- **Requirements:** Module-test limits from maa-2026-12-05-development-test-limits; proposal targets FR1.1, FR1.2, FR2.2 listed separately.
- **What I did:** Created Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Document_v2.docx and build_localization_test_document_v2.py with 16 native Word equations (range model, least squares, planned EKF, HDOP, metrics) and updated limits. Earlier files unchanged.
- **Decisions:** **Decision:** Apply the provisional module-test limits in the full document. **Alternatives considered:** Keep proposal targets as pass limits. **Reason:** Stay consistent with the user-requested working plan. **Decision:** Present an EKF with state x, y, vx, vy, heading, gyro bias as proposed. **Alternatives considered:** Omit filter equations. **Reason:** Document the IMU fusion method; implementation is still pending and the design needs review.
- **Results / measurements:**
  - **Observed:** Layout rendered with LibreOffice (12 pages); equations did not display there because its math component is unavailable, and equation XML was inspected instead. Visual check in Word pending. No physical test.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Nominal HDOP table unchanged.
  - **Unverified imported claims:** Preliminary arena dimensions.
- **Problems / open questions:** Section headings, IMU model, EKF design and demo scope await user answers. Worklog guard, commit and push not performed.
- **Next steps:** Review section by section with the user.

### 2026-12-05 - Set provisional development-test limits
- **Record ID:** maa-2026-12-05-development-test-limits
- **Source:** Codex; user explicitly requested increased error allowances and a Word update; follows maa-2026-12-05-heading-claim-scope.
- **Requirements:** Original proposal FR1.1, FR1.2 and FR2.2 targets retained separately; no claim of an approved system-requirement change.
- **What I did:** Updated Section 2 of the working DOCX with subsystem scope and a comparison table; replaced the obsolete pending-target table in Section 4 with interpretation rules. Updated builder and README. Kept Aim and arena text intact.
- **Decisions:** **Decision:** Use provisional limits of position RMSE <=0.35 m, absolute heading error <=10 degrees at every checkpoint during a 60 s initialized trial, UWB-only output >=4 Hz, fused output >=5 Hz, latency P95 <=250 ms and faulty-anchor position RMSE <=0.60 m. **Alternatives considered:** Keep stricter proposal thresholds as module-test gates or silently overwrite them. **Reason:** User requested more development margin; the selected limits are provisional engineering choices, not statistically justified forecasts or final acceptance limits.
- **Results / measurements:**
  - **Observed:** Updated DOCX saved and reopened; three tables and revised Section 2 verified. A scoped update script and synchronized builder preserve repeatability. No physical tests performed; visual rendering remains unavailable in this environment.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** No new quantitative performance prediction made.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Fault bias/duration and reference procedures remain to be specified. Original proposal lacks explicit aggregation definitions for some targets; the module definitions do not resolve final acceptance. Git write restriction persists; no commit/push performed.
- **Next steps:** Develop measurement-device verification and independent ground truth; set fixed trial conditions before data collection and assess final requirements separately.

### 2026-12-05 - Draft complete 2D localization test document against course rubric
- **Record ID:** maa-2026-12-05-localization-test-document-full-draft
- **Source:** Claude; work date 2026-12-05; user request with topic image (four-anchor 2D localization, UWB-only and fused with camera or IMU); course Test Document Assessment Guidelines; earlier working plan and teammates' test documents in Ders_Gereklilikleri.
- **Requirements:** FR1.1, FR1.2, FR2.2 as recorded in maa-2026-12-05-approved-aim-requirements (30 October 2026 proposal version).
- **What I did:** Aligned heading tests with maa-2026-12-05-heading-claim-scope (30, 60, 120 s drift). Created Ders_Gereklilikleri/RAPTOR_2D_Localization_Test_Document.docx with its builder build_localization_test_document.py and layout.png: environment, requirements, parameters, devices and verification, T-LOC1 to T-LOC7, demo scenario, empty tables, analysis methods and summary. Earlier plan files left unchanged.
- **Decisions:**
  - **Decision:** Use IMU fusion and exclude camera fusion. **Alternatives considered:** Camera fusion. **Reason:** Matches the previously approved Aim text.
  - **Decision:** Save a new document file. **Alternatives considered:** Overwrite the working plan. **Reason:** Preserve earlier drafts for comparison.
  - **Decision:** In Aim, refer to Section 4 for acceptance limits instead of Section 2. **Alternatives considered:** Keep the approved wording verbatim. **Reason:** The section reference was wrong. Added one sentence excluding camera fusion.
- **Results / measurements:**
  - **Observed:** Document rendered to 11 pages with LibreOffice and visually inspected. No physical test performed.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** HDOP computed for a symmetrised nominal anchor layout (table in the document).
  - **Unverified imported claims:** Preliminary anchor distances and heights.
- **Problems / open questions:** IMU model, surveyed anchor coordinates and EKF implementation pending. LOC-6, LOC-7 and other items marked proposed need team approval. No commit or push performed (no shell on the repository computer); worklog guard not run.
- **Next steps:** Review the draft, fill IMU model, survey anchors, run the guard, commit and push.

### 2026-12-05 - Qualify heading and timing performance claims
- **Record ID:** maa-2026-12-05-heading-claim-scope
- **Source:** Codex discussion; VectorNav AHRS primer https://www.vectornav.com/resources/inertial-navigation-primer/theory-of-operation/theory-ahrs; prior local range assessment.
- **Requirements:** Proposal heading error <5 degrees and FR1.2 remain targets, not demonstrated performance.
- **What I did:** Prepared realistic claim wording for Section 2 without modifying Word. Distinguished initialized relative heading tracking from autonomous absolute heading determination and project targets from experimental expectations.
- **Decisions:** **Decision:** Assess heading with a known initial direction, calibrated gyro bias, specified trial duration and independent angle references. **Alternatives considered:** Promise <5 degrees throughout arbitrary operation. **Reason:** No current mounted-IMU heading trial establishes that claim. Suggested 30, 60 and 120 s durations are proposed test conditions, not validated limits.
- **Results / measurements:**
  - **Observed:** No new sensor experiment; external primary source explains accelerometer roll/pitch reference, gyro drift and magnetic heading limitations.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Illustrative residual gyro bias 0.05 degrees/s contributes approximately 3 degrees in 60 s and 6 degrees in 120 s; these are hypothetical values, not measured device performance.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Actual mounted IMU model, residual bias, magnetic suitability, heading error statistic and acceptable duration remain unverified. Existing 5 Hz ranging evidence does not verify 10 Hz fused propagation or <100 ms latency. Git write restriction persists; no commit/push.
- **Next steps:** Use conditional test objectives in Section 2; establish heading drift and rotation results before claiming compliance. Retain approved system requirements without silently replacing them.

### 2026-12-05 - Record preliminary arena geometry and floor references
- **Record ID:** maa-2026-12-05-arena-reference-plan
- **Source:** User-reported site measurements in this conversation; work date 2026-12-05.
- **Requirements:** Supports FR1.1 position-error verification; proposal mapping previously inspected.
- **What I did:** Updated the working test plan environment paragraphs and builder with preliminary anchor separations, approximate heights, a centre-area origin, measured anchor coordinates and taped static reference positions. Kept anchor coordinate tables blank.
- **Decisions:** **Decision:** Establish an arbitrary marked origin near the centre with perpendicular signed axes; measure each anchor independently. **Alternatives considered:** Derive a symmetric rectangle from reported separations. **Reason:** Opposite widths differ and the supplied measurements do not establish unique signed coordinates. **Decision:** Align the tag reference point's vertical projection with each measured floor mark. **Alternatives considered:** Use an unspecified robot point. **Reason:** Keep estimated and reference positions consistent.
- **Results / measurements:**
  - **Observed:** Revised DOCX saved and reopened; three environment paragraphs verified. No physical measurement or visual render performed.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** An origin near the centre is sufficient; exact geometric centring is unnecessary if anchor and test coordinates share one frame.
  - **Unverified imported claims:** A2-A3 3.86 m, A4-A1 3.38 m, A4-A3 and A1-A2 each 8.64 m; approximately 0.90 m height for all anchors. Measurement projection/reference details remain to be confirmed.
- **Problems / open questions:** Exact anchor XYZ coordinates, axis directions, tag height and point spacing remain pending. Prior Git write restriction and missing renderer remain unresolved; no commit/push.
- **Next steps:** Measure and record anchor coordinates in the marked frame, select reference points, and continue stepwise drafting.

### 2026-12-05 - Assess localization targets against latest range captures
- **Record ID:** maa-2026-12-05-localization-target-feasibility
- **Source:** Codex; nine 2026-12-04 A_001-A_009 raw logs, corresponding setup/report JSON files in raptor/UWB/tests/uwb_single_distance; stored 2026-12-03 range evaluation; proposal Requirement Analysis Table 2 read in maa-2026-12-05-approved-aim-requirements.
- **Requirements:** Inspected proposal FR1.1 specifies position RMS <20 cm; FR1.2 specifies >=10 Hz and <100 ms latency. Neither a 95% within-20-cm criterion nor a maximum-position-error criterion is stated in that table. FR2.2 <40 cm and heading <5 degrees lack an explicit aggregation statistic there.
- **What I did:** Recomputed A1 valid counts, bias, RMSE, nearest-rank absolute-error P95, maximum error, within-20-cm fraction, availability and cycle rate directly from all nine raw logs. Compared count/RMSE to stored JSON reports; all matched. Reviewed setup records. Left Word targets unchanged pending interpretation.
- **Decisions:** **Decision:** Distinguish single-link range characterization from 2D position verification and retain the proposal target rather than lowering it to fit data. **Alternatives considered:** Infer position success from earlier short-range captures. **Reason:** Newer data shows large systematic range errors and does not contain four-anchor position ground truth.
- **Results / measurements:**
  - **Observed:** A_001-A_009 respectively: references [0.5,1,2,3,3,2,1,0.5,2] m; valid counts [593,592,599,599,600,599,594,595,600]; RMSE [3.47,5.13,12.14,26.05,29.97,11.13,2.94,9.53,13.99] cm; biases [-1.50,4.00,-12.11,-25.99,-29.93,-11.12,-0.81,-9.26,-13.96] cm. P95 absolute errors [7.1,10.0,13.6,28.8,32.6,12.2,5.7,12.4,15.3] cm. Both 3 m runs have zero valid ranges within 20 cm of recorded reference. Availability 98.83-100%; cycle rate 4.98-5.00 Hz. Setup records specify equal 50 cm tag/anchor heights and wooden-chair support; A_001 room A311, remaining paired runs A308. Two setup-only entries were not counted as recorded trials.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Define 2D position RMSE as sqrt(mean(dx^2+dy^2)); it is distinct from the fraction of fixes inside a radius. Persistent bias is not removed merely by averaging. A 5 Hz ranging cycle is not evidence of a 10 Hz estimator with fresh IMU propagation.
  - **Unverified imported claims:** Physical reference placement and antenna reference points were not independently observed; reported errors are relative to recorded setup distances.
- **Problems / open questions:** Latest 3 m errors differ substantially from prior day's approximately +8 cm bias; cause remains unresolved. Four-anchor geometry, per-anchor biases, longer ranges, fused heading and end-to-end latency remain untested. Git write restriction persists; no commit/push.
- **Next steps:** Verify distance reference and repeat setup, characterize each anchor, then test position RMSE and report P95, maximum error, within-20-cm fraction and availability separately. Define aggregation scope and heading/fault error metrics before acceptance testing.

### 2026-12-05 - Save approved objective and identify localization targets
- **Record ID:** maa-2026-12-05-approved-aim-requirements
- **Source:** Codex; user-approved objective text; follows maa-2026-12-05-localization-test-aim. Read Requirement Analysis, Table 2 of the saved 30 October 2026 proposal, Library ID libfile_1e4b813fea8c8191b4b4db754750c246.
- **Requirements:** FR1.1: position RMS <20 cm and heading error <5 degrees; FR1.2: update rate >=10 Hz and latency <100 ms; FR2.2: position error <40 cm with one faulty anchor, as stated in the inspected proposal version.
- **What I did:** Saved the exact approved Aim text to RAPTOR_2D_Localization_Test_Plan_Updated.docx because the original file remained locked. Synchronized the builder's objective text. Prepared the next section in chat, distinguishing subsystem-stage assessment from full UWB/IMU/camera system verification.
- **Decisions:** **Decision:** Preserve the open original and save a separate updated copy. **Alternatives considered:** Force-close Word. **Reason:** Preserve possible unsaved user edits. **Decision:** Treat proposal thresholds as system-level comparison targets for this staged test. **Alternatives considered:** Claim UWB-only or UWB/IMU testing fully verifies FR1.1. **Reason:** The proposal includes camera fusion, which is outside the current test scope.
- **Results / measurements:**
  - **Observed:** Updated copy reopened; all four approved paragraphs match exactly. Other sections remain unchanged. Proposal targets verified against the named saved version, not asserted to be the latest approved specification.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** A nominal 5 Hz ranging stream is distinct from the required estimator output rate.
  - **Unverified imported claims:** No new hardware or implementation claims verified.
- **Problems / open questions:** Original Word file remains locked. Heading-error statistic and faulty-anchor error statistic require operational definitions. Visual rendering remains unavailable. Git write permissions remain unavailable; no commit/push.
- **Next steps:** Review Section 2 draft, then add it to the working document; continue with measurement references and verification.

### 2026-12-05 - Refine localization test objective
- **Record ID:** maa-2026-12-05-localization-test-aim
- **Source:** Codex; user-requested stepwise drafting; reviewed course rubric and peer examples from maa-2026-12-05-test-rubric-peer-review.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Drafted four revised paragraphs for Aim of the Test, defining evaluated modes, reference-based metrics, matched comparisons, disturbance tests and subsystem scope. Attempted a scoped DOCX update, but saving was denied; neither the DOCX nor the builder was changed.
- **Decisions:** **Decision:** Refer to acceptance limits to be confirmed in Section 2 instead of inventing numerical thresholds. **Alternatives considered:** Copy peer-document limits. **Reason:** Localization requirements must be verified independently; the objective section alone cannot satisfy all rubric categories.
- **Results / measurements:**
  - **Observed:** Read the four existing objective paragraphs. Saving the revision raised PermissionError; the existing Word lock file suggests the document is open. Revised prose was delivered in chat. No successful file update or visual verification is claimed.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed beyond the previously documented reference-measurement limitations.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Acceptance limits and an independent heading reference remain to be specified. Existing Git permission restriction prevents commit/push; neither performed.
- **Next steps:** Develop Section 2 and confirm requirement mappings and expected performance before proceeding to measurement devices.

### 2026-12-05 - Review test rubric and peer examples
- **Record ID:** maa-2026-12-05-test-rubric-peer-review
- **Source:** Codex; work date 2026-12-05; local Test-Document-Assessment-Guidelines-1.pdf (both pages), RAPTOR_Test_Document_Object_Detection.docx and RAPTOR_Test_Document_VM.docx in Ders_Gereklilikleri.
- **Requirements:** Unverified - Proposal Report mapping pending; requirement codes in peer documents are source claims, not independently verified mappings.
- **What I did:** Read the rubric and both example documents, including native tables and the camera document's analysis equations. Identified the required content for the localization plan: objective, instruments and reference checks, expected performance, parameter ranges and steps, environment, repeatable procedures, blank results and analysis/presentation methods. Left all Word documents unchanged as requested for stepwise review.
- **Decisions:**
  - **Decision:** Use the motion document's compact per-test procedure structure and the camera document's explicit instrument/parameter tables as writing examples. **Alternatives considered:** Copy either example in full. **Reason:** Localization needs its own references, metrics and justified acceptance limits.
  - **Decision:** Plan trial counts and expected values before testing while leaving measured results blank. **Alternatives considered:** Leave every test-table field empty. **Reason:** The rubric explicitly assesses ranges, steps, trial counts, expected/actual performance and error.
- **Results / measurements:**
  - **Observed:** Rubric has four assessment categories. Motion example uses five repeated trials per setting; camera example separates fixed/varied parameters, device verification, seven test groups and result presentation. Some camera expected recall fields are empty; example target values are not automatically authoritative for localization.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Independent repeated placements should be distinguished from consecutive sensor packets; static floor marks alone do not establish a continuous dynamic reference trajectory.
  - **Unverified imported claims:** Example hardware, reported benchmarks and FR mappings were reviewed as document content, not validated experimentally.
- **Problems / open questions:** Localization thresholds, actual room geometry and available independent heading reference remain pending. Git write access remains blocked by the previously observed FETCH_HEAD permission error; no commit or push performed.
- **Next steps:** Develop the localization document one section at a time, beginning with a concise test objective and scope; then specify requirements, references, parameter sweeps and per-test tables. Review peer numerical/statistical assumptions before reuse.

### 2026-12-05 - Prepare course localization test document
- **Record ID:** maa-2026-12-05-course-2d-test-document
- **Source:** Codex; work date 2026-12-05; user-confirmed RAPTOR_Test_Document_2D_Localization_Working_Draft(1).docx, Library ID libfile_def83f3499a481919cc3d00f01dfb6ad; all 131 extracted lines read.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Created Ders_Gereklilikleri and an editable English Word test plan with its reproducible builder. Revised the source prose, retained eight sections and four tables, preserved blank measurement fields and the unfinished status of Sections 5–8. Linked the draft in README.
- **Decisions:**
  - **Decision:** Use black Times New Roman, 12 pt body text, 1.15 line spacing, A4 pages and native headings/tables. **Alternatives considered:** Preserve the compact original layout. **Reason:** User requested conventional readable Word formatting.
  - **Decision:** Qualify planned fusion functions and distinguish floor checkpoints from continuous dynamic ground truth. **Alternatives considered:** Retain unqualified source wording. **Reason:** Avoid implying completed implementation or reference measurements that are not available.
- **Results / measurements:**
  - **Observed:** DOCX saved and reopened successfully; eight headings, four tables and blank anchor coordinate cells verified. Final rendering was attempted but failed because bundled LibreOffice was unavailable; no visual pagination check is claimed.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Height differences require a slant-range model; a stationary single tag does not independently measure heading.
  - **Unverified imported claims:** Nominal five-cycle-per-second setup description retained as a target, not a measured four-anchor localization rate.
- **Problems / open questions:** Earlier startup git pull --ff-only failed with .git/FETCH_HEAD permission denied. The current environment restricts .git to read access; no staging, commit or push performed. Field geometry, approved limits, fusion configuration and Sections 5–8 remain pending. Page layout requires visual verification in Word.
- **Next steps:** Review the draft in Word, develop test procedures and result tables, then enter measured geometry and verified requirement limits before physical tests. Complete scoped Git publication from an environment with Git write access.

### 2026-12-04 - Prepare stage A capture command
- **Record ID:** maa-2026-12-04-uwb-stage-a-runner
- **Source:** Existing two-device field protocol and Pi recorder.
- **What I did:** Added a Windows runner for a single scheduled 120 s run, measured geometry, SSH acquisition, raw transfer and range reporting.
- **Decisions:** **Decision:** Label stand and floor conditions explicitly. **Alternatives considered:** Pool all equal-height runs. **Reason:** Floor proximity changes the propagation environment.
- **Results / measurements:** Offline smoke test with simulated SSH/SCP and an existing raw file produced a report and matching setup metadata. No live measurement performed.
- **Problems / open questions:** Startup pull blocked by read-only FETCH_HEAD. No commit or push.
- **Next steps:** Capture A_001 and inspect the target sample count and reference before proceeding.

### 2026-12-04 - Design two-device ranging field campaign
- **Record ID:** maa-2026-12-04-uwb-two-device-field-plan
- **Source:** Local T2–A1 recordings, research papers and NIST guidance linked in the UWB field protocol.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Created a field protocol and 76-row run sheet for measured slant-range references, independently repeated placements, mounted orientation, obstruction, drift and held-out validation.
- **Decisions:** **Decision:** Allocate time to repeated placements and matched geometries. **Alternatives considered:** Extend every static capture in one setup. **Reason:** Serial dependence and run-level bias variation limit the information gained from consecutive packets.
- **Results / measurements:** Computed adjacent-sample Pearson correlations of 0.41, 0.67 and 0.32 for the 2 m before/person/after recordings. Scheduled static acquisition totals 162 min. No new hardware run or simulation.
- **Problems / open questions:** Deployment heights and operational error limits are pending. Git pull failed because FETCH_HEAD was not writable. No commit or push performed.
- **Next steps:** Measure antenna reference features and heights, then execute the equal-height and deployment-height blocks.

### 2026-12-04 - Review existing UWB work for GitHub publication
- **Record ID:** maa-2026-12-04-uwb-publication-review
- **Source:** Codex local review on 2026-12-04 of the existing 2026-12-03 implementation and artifacts; follows maa-2026-12-03-uwb-calibration-localization-handoff.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Reviewed CLI, capture reader, ranging/calibration pipeline, localization solvers, arena/profile configuration, tests, generated summaries, documentation and five removed draft modules. Preserved existing work and LOG history. Removed trailing whitespace from the synthetic benchmark text only; did not rebuild the feature or run hardware experiments.
- **Decisions:**
  - **Decision:** Publish code, configuration, test source and compact evaluation summaries; retain capture datasets, packet-bearing JSON reports and per-packet fixes locally. **Alternatives considered:** Include the small capture files with the tests. **Reason:** RULEBOOK excludes datasets regardless of their size. No verified Drive link is available; capture-dependent tests explicitly skip without local inputs.
  - **Decision:** Leave access notes, credentials, vendor package, installers and the unrelated personal .gitignore change outside this commit. **Alternatives considered:** Publish all pending personal-folder changes. **Reason:** This task authorizes the reviewed UWB workflow; existing LOG records are preserved as history.
- **Results / measurements:**
  - **Observed:** git pull --ff-only succeeded (already up to date); main tracks origin/main, with no initially staged changes or outgoing commits. From raptor/UWB, python -m unittest discover -s tests ran 61 tests, all passing. git diff --check passed on tracked changes. No Python references to the five deleted module names remain under UWB. All 96 stored calibration result records were loaded; their 18 pooled summaries, decision flags and Markdown rendering agree. Worklog guard returned exit 1 solely for three pre-existing local J-Link artifacts over 50 MB, with no history or duplicate-ID finding. The two files under .local are ignored; JLink_Windows_V998_x86_64.exe is untracked and is not ignored. All three are preserved and excluded from publication.
  - **Simulation:** Reviewed stored synthetic four-anchor results: clean NLS RMSE 32.4 mm; corrupted-range NLS RMSE 297.8 mm and robust RMSE 240.2 mm. No new benchmark run was performed during publication review.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** The physical provenance of the stored Pi smoke artifact was not independently re-observed; its 100 NO_FIX records agree with offline replay tests and the documented single-anchor setup.
- **Problems / open questions:** Physical four-anchor accuracy and verified dataset hosting remain pending. Earlier FETCH_HEAD permission failures are historical; this session's pull succeeded. The guard is not reported as passing because it scans oversized local files even when unstaged.
- **Next steps:** Complete explicit-path staged review and normal Git publication; then obtain measured four-anchor reference-position data and verified team Drive links.

### 2026-12-03 - Verify and document the UWB calibration and localization handoff
- **Record ID:** maa-2026-12-03-uwb-calibration-localization-handoff
- **Source:** Claude Code local implementation, stored UWB evaluation and smoke-test artifacts, and Codex local verification.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Reviewed the generated range evaluation, solver benchmark and live smoke summary; reran the UWB test suite and documented entry points.
- **Decisions:**
  - **Decision:** Document raw ranges and nonlinear least squares as the example baseline. **Alternatives considered:** Default to a fitted range correction. **Reason:** No correction met the decision rule in both held-out evaluations.
- **Results / measurements:** 61 local tests passed. The existing live artifact reports 100 packets, all no-fix with the single-anchor setup. The synthetic benchmark reports clean NLS RMSE of 32.4 mm and corrupted-range RMSE of 297.8 mm for NLS and 240.2 mm for the robust solver. No new hardware run was performed.
- **Problems / open questions:** Physical four-anchor accuracy remains untested. Startup pull failed because FETCH_HEAD was not writable; no commit or push was performed.
- **Next steps:** Verify four-anchor fixes at measured reference positions and collect measured calibration runs per tag-anchor pair.

### 2026-12-03 - Verify post-obstruction open-view recovery at 2 m
- **Record ID:** maa-2026-12-03-uwb-02m-los-recovery
- **Source:** T2_A1_02m_LOS_after_20261203_221737.json; follows maa-2026-12-03-uwb-02m-human-obstruction.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Compared the post-obstruction report with the preceding open and obstructed runs.
- **Decisions:** No engineering decision made.
- **Results / measurements:** All three runs recorded 300 valid samples. RMSE was 44.32 mm before obstruction, 213.20 mm during obstruction, and 31.89 mm after obstruction. Open-view bias changed from +19.84 to -19.60 mm. Post-obstruction maximum absolute error was 85 mm.
- **Problems / open questions:** Cause of the open-view bias shift is unknown. Git pull failed because FETCH_HEAD was not writable. No commit or push performed.
- **Next steps:** Repeat the 3 m open-view condition with measured antenna separation and documented orientation.

### 2026-12-03 - Compare open and human-obstructed UWB ranging at 2 m
- **Record ID:** maa-2026-12-03-uwb-02m-human-obstruction
- **Source:** T2_A1_02m_LOS_before_20261203_220527.json and T2_A1_02m_NLOS_person_20261203_220833.json under raptor/UWB/tests/uwb_single_distance; analysed by Codex.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Compared the 2.000 m open and human-obstructed captures, including status counts and nearest-rank 95th percentile absolute error.
- **Decisions:** No engineering decision made.
- **Results / measurements:** Both runs had 300 OK A1 measurements and zero timeouts. Open to obstructed: bias +19.84 to +57.80 mm; RMSE 44.32 to 213.20 mm; sample standard deviation 39.69 to 205.56 mm; absolute error P95 93 to 461 mm. Signed error bounds changed from -55 to +213 mm to -372 to +778 mm.
- **Problems / open questions:** A post-obstruction open capture is pending. Git pull failed because FETCH_HEAD was not writable; no commit or push performed.
- **Next steps:** Record open visibility again without moving the devices and compare repeatability.

### 2026-12-03 - Compare static T2-A1 range captures
- **Record ID:** maa-2026-12-03-uwb-static-range-comparison
- **Source:** Local packet captures in raptor/UWB/tests/uwb_single_distance; analysed by Codex.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Recomputed error statistics and nearest-rank 95th percentile absolute error from four existing captures.
- **Decisions:**
  - **Decision:** Repeat the 3 m setup before applying calibration. **Alternatives considered:** Fit a correction from the current single run per distance. **Reason:** The large mean shift at 3 m is confounded with unrecorded setup changes.
- **Results / measurements:** For references 0.5, 1, 2 and 3 m respectively, valid counts were 146, 298, 300 and 300; bias was +24.89, +17.07, +21.64 and +81.31 mm; RMSE was 37.99, 26.72, 44.13 and 82.80 mm; absolute error P95 was 63, 53, 90 and 110 mm. The 3 m run had only positive errors (+24 to +128 mm). The 2 m run was more dispersed (-166 to +194 mm).
- **Problems / open questions:** One capture per distance and unknown setup repeatability. The 0.5 m reference is nominal. Git pull failed because .git/FETCH_HEAD is not writable; no commit or push.
- **Next steps:** Repeat 3 m with verified antenna separation and fixed orientation, then recheck 2 m under the same conditions.

### 2026-12-03 - Plan UWB range error characterization
- **Record ID:** maa-2026-12-03-uwb-range-error-plan
- **Source:** Codex; existing 0.50 m and 1.00 m records; Murata Type 2AB Hardware Design Guide Rev. F, section 10.2.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Compared existing static results and proposed repeatable line-of-sight, orientation, obstruction and motion tests.
- **Decisions:**
  - **Decision:** Evaluate a per-pair constant offset first, then a distance-dependent model only if it lowers error on held-out runs. **Alternatives considered:** Fit a line immediately or smooth raw data alone. **Reason:** Two static runs do not establish repeatability or a reliable slope.
- **Results / measurements:** Existing records report mean error of +24.9 mm at nominal 0.50 m and +17.1 mm at 1.00 m. No new physical or simulated measurements.
- **Problems / open questions:** Setup repeatability is unknown. Git pull failed because .git/FETCH_HEAD was not writable. No commit or push performed.
- **Next steps:** Capture repeated static runs and compare raw and corrected bias, RMSE, percentile error and availability before choosing filter parameters.

### 2026-12-03 - Set the output directory for static UWB tests
- **Record ID:** maa-2026-12-03-uwb-static-test-output
- **Source:** Codex; work date 2026-12-03; user request and existing test artifacts.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Documented the existing static-distance test directory in the UWB README and verified the 1 m raw capture and JSON report are present there.
- **Decisions:**
  - **Decision:** Save future static-distance captures and JSON reports in tests/uwb_single_distance with matching timestamped names. **Alternatives considered:** Continue using the host temporary directory. **Reason:** Keep corresponding test inputs and reports together across sessions.
- **Results / measurements:**
  - **Observed:** Both 1 m artifacts are present in the test directory. No new measurement was taken.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Git pull failed because .git/FETCH_HEAD is not writable. No commit or push performed.
- **Next steps:** Use the documented directory for the next distance capture and report.

### 2026-12-03 - UWB ranging result at 1.00 m reference (A1-T2)
- **Record ID:** maa-2026-12-03-uwb-ranging-100cm
- **Source:** Claude chat session; work date 2026-12-03; JSON report supplied by the user. References maa-2026-12-03-uwb-distance-sweep and maa-2026-12-03-uwb-ranging-50cm.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Recomputed the statistics from the packets in raptor/UWB/tests/uwb_single_distance/T2_A1_01m_partial_20261203_210638.json.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** 299 packets, sequence 745-1043 with no gaps, 59.6 s. A1: 298 OK, 1 TIMEOUT. Against the 1.000 m reference: mean 1017.1 mm, median 1018 mm, bias +17.1 mm, sample std 20.6 mm, MAE 21.5 mm, RMSE 26.7 mm, min 943 mm, max 1080 mm. Recomputed bias, std, MAE and RMSE match the report. The report lists 2 invalid lines (not inspected).
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** File is named "partial"; the reason is not recorded. Antenna height, orientation and environment not recorded. Two distances are not enough to establish a distance-dependent error.
- **Next steps:** Capture at 2 m and 3 m with the same setup and fit measured = a*true + b.

### 2026-12-03 - Prepare one-metre UWB distance sweep
- **Record ID:** maa-2026-12-03-uwb-distance-sweep
- **Source:** Codex; work date 2026-12-03; follows maa-2026-12-03-uwb-first-ranging.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Added a JSON range report for static serial captures and documented the capture procedure in the UWB README.
- **Decisions:**
  - **Decision:** Record each static distance separately and require an explicit reference when generating JSON. **Alternatives considered:** Combine all distances in one capture. **Reason:** Prevent movement samples from entering static error metrics and associate each packet with a measured reference.
- **Results / measurements:**
  - **Observed:** Offline check of the existing 75-packet capture preserved all packets and produced the expected signed extrema with an assumed 1 m input. That input validates the calculation only. Physical reference for the existing capture remains unknown.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** About 300 packets in 60 s at the previously observed 5 Hz.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Pi Ethernet SSH connection was denied before login, so no new hardware capture was started. Startup git pull failed because .git/FETCH_HEAD was not writable. No commit or push performed.
- **Next steps:** Measure and capture each static distance on Pi, then generate JSON reports using the measured references.

### 2026-12-03 - UWB ranging test at nominal 0.50 m (A1-T2)
- **Record ID:** maa-2026-12-03-uwb-ranging-50cm
- **Source:** Claude chat session; work date 2026-12-03; capture run by the user. References maa-2026-12-03-uwb-first-ranging.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Analysed a 30 s T2 capture over SSH, saved as raptor/UWB/logs/2026-12-03_T2_A1_50cm.jsonl. A1-T2 nominal separation 0.50 m (user-set; height, orientation and environment not recorded).
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** 150 cycles, sequence 10251-10400 with no gaps, 29.8 s. A1: 146 OK, 3 TIMEOUT, 1 SYNC_LOST (97.3% OK). OK distances: mean 524.9 mm, median 526 mm, sample std 28.8 mm, min 442 mm, max 592 mm, approx. 5th-95th percentile 469-563 mm. Mean error against nominal 500 mm: +24.9 mm.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Single distance only; distance-dependent error is unknown. Spread is much lower than in the first capture (std 90 mm); the cause of the difference is unknown.
- **Next steps:** Capture at 1, 2 and 3 m with the same setup and fit measured = a*true + b.

### 2026-12-03 - First UWB ranging between A1 and T2
- **Record ID:** maa-2026-12-03-uwb-first-ranging
- **Source:** Claude chat session; work date 2026-12-03; serial output run and pasted by the user. References maa-2026-12-03-uwb-host-readonly-attempt.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Read the T2 tag (J-Link 000760231265, /dev/ttyACM0) on the Raspberry Pi over SSH for 15 s (`stty -F $P 115200 raw -echo && timeout 15 cat $P`). A1 anchor planned on the Windows PC USB (J-Link 760226117), Set 1. Raw lines saved to raptor/UWB/logs/2026-12-03_T2_A1_first_ranging.jsonl.
- **Decisions:** No engineering decision made.
- **Results / measurements:**
  - **Observed:** 75 JSON cycles, sequence 7576-7650 with no gaps, 14.8 s between first and last (200 ms period, about 5 Hz). A1: 75/75 OK; distance mean 1186 mm, median 1189 mm, sample std 90 mm, min 924 mm, max 1521 mm. A2-A4: TIMEOUT in all cycles (not powered/not available).
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Not assessed.
  - **Unverified imported claims:** None.
- **Problems / open questions:** True antenna separation, height, orientation and environment were not recorded, so bias and accuracy cannot be evaluated. The spread (597 mm peak to peak) is large; its cause is unknown.
- **Next steps:** Repeat with a tape-measured line-of-sight distance, antennas fixed and away from metal and people; record 30-60 s at several distances.

### 2026-12-03 - Document RAPTOR access with separate private credentials
- **Record ID:** maa-2026-12-03-raptor-access-guide
- **Source:** Codex documentation task; user-provided SSH conversation excerpt and connection details; existing maa-2026-12-03-pi-network-persistence record; official Tailscale installation and sharing documentation reviewed on 2026-12-03. Import date: 2026-12-03.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Created RAPTOR_ERISIM_REHBERI.md in Turkish as explicitly requested, covering Windows/Linux installation, Ethernet fallback, SSH aliases, meturoam, authorized sharing/invites, local AI access and security. Created a separate private local credential note, excluded its directory through the personal .gitignore, and linked the password-free guide from README. Preserved pre-existing local work.
- **Decisions:**
  - **Decision:** Separate the shareable guide from the explicitly requested plaintext credential note. **Alternatives considered:** A single password-bearing repository guide. **Reason:** Meet the user's access-documentation request without putting credentials in Git; ignore rules are not encryption.
  - **Decision:** Describe existing OpenSSH over Tailscale without enabling Tailscale SSH or changing host configuration. **Alternatives considered:** Reconfigure authentication/networking during documentation. **Reason:** The request is for a guide, and existing access should be preserved.
  - **Decision:** Deliver local files without staging, commit or push after the startup pull permission failure. **Alternatives considered:** Request broader Git write access. **Reason:** The current permission profile permits only reading .git; local documentation can be delivered without changing repository history or including pre-existing LOG work.
- **Results / measurements:**
  - **Observed:** git check-ignore -v identifies the personal /private-local/ rule for the private note; git ls-files lists no private-note paths. git diff --cached --name-only is empty. git diff --check passed before this record. The worklog guard reports only three pre-existing local J-Link files exceeding 50 MB, with no history, duplicate-ID or staged-scope finding. Final history/diff checks follow this insertion.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Authorized Tailscale connectivity plus valid OpenSSH credentials should permit access; not a live test result.
  - **Unverified imported claims:** Supplied host/user/IP/credential details were not live-tested here. The earlier LOG reports recovered meturoam and Tailscale SSH but leaves reboot persistence untested; the guide preserves that distinction.
- **Problems / open questions:** git pull --ff-only failed with cannot open .git/FETCH_HEAD: Permission denied; remote freshness is unknown. No staging, commit or push performed. No installation, SSH login, invitation, reboot or local-AI acceptance test performed. Three existing oversized J-Link artifacts remain untouched; the guard is not reported as passing.
- **Next steps:** Owner runs the guide's acceptance checklist with Ethernet recovery available, rotates the weak SSH password and grants individual access as needed. Review the existing local LOG work separately and complete scoped Git publication from an authorized environment, excluding private-local and large artifacts.

### 2026-12-03 - Diagnose post-reboot meturoam failure and remote-access state (in progress)
- **Record ID:** maa-2026-12-03-pi-network-persistence
- **Source:** Claude Code; work date 2026-12-03; read-only inspection of the Pi over Ethernet SSH (192.168.77.2, existing `raptor_logger` ED25519 key, no sudo) and of the Windows host. Follows maa-2026-12-03-pi-meturoam-wifi.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Inspected the OS/kernel, brcmfmac driver/firmware, the journal of all six recorded boots, the netplan/networkd/wpa_supplicant units, chrony, Tailscale, ufw, rfkill and resources. On Windows: SSH config/keys, ssh-agent, Tailscale install/PATH/service/status and the PowerShell execution policy. No configuration was changed on either machine. Root access on the Pi is pending a temporary sudoers rule that the user will create, to be removed at session end.
- **Decisions:**
  - **Decision:** Treat the missing clock persistence as the primary cause of the post-reboot failure and fix it before touching the kernel, firmware or Wi-Fi settings. **Alternatives considered:** Disable certificate time checks (`tls_disable_time_checks`); change the kernel or firmware first. **Reason:** The journal directly shows the EAP failure caused by the wrong clock. Disabling time checks weakens the validation the user requires kept.
  - **Decision:** Persist time with chrony's own `-s` option (restore from the driftfile mtime), and order the supplicant after chrony. **Alternatives considered:** Install fake-hwclock (no internet at the time); write a custom save/restore timer; `tls_disable_time_checks=1`. **Reason:** It is built into the installed NTP client, adds no runtime process, and keeps full certificate validation. The restored time is at most about an hour stale after a power cut, which is far after the certificate's notBefore.
  - **Decision:** Restore internet with runtime-only actions first, before any disruptive change. **Alternatives considered:** Go straight to supplicant consolidation and reboot tests. **Reason:** The user asked for internet first so other people can work.
  - **Decision:** Do not change the Windows execution policy (LocalMachine = AllSigned). **Alternatives considered:** Set RemoteSigned/Bypass so the profile loads. **Reason:** SSH does not depend on the profile, and the user asked not to weaken the system policy.
- **Results / measurements:**
  - **Observed:** Ubuntu 26.04.1, kernel 7.0.0-1017-raspi, brcmfmac firmware BCM4345/6 7.45.265 (FWID 01-b677b91b). No RTC, and timesyncd is absent (chrony 4.8 is the NTP client, `DAEMON_OPTS="-F 1"`, no `-s`). All six boots start the clock at 2026-07-27 23:44:02 +03. In boots -1 and 0, every PEAP attempt fails with `certificate is not yet valid` for `border.metu.edu.tr` (chain to DigiCert Global Root G2), then EAP-FAILURE and disconnect reason 23, so the clock can never be synced. Boot -3 shows MSCHAPv2 error 691 (credential problem, since fixed per the user). `reason -52` counts per boot: 0, 0, 272, 132, 976, 164. They are always chanspecs 0xd022/0xd026/0xd02a/0xd02e (5 GHz channels 34/38/42/46). They arrive about every 11 s with wpa_supplicant's `Failed to initiate sched scan`, about 224 per 10 min during the auth-failure loop. Both `netplan-wpa-wlan0.service` (override uses `/etc/wpa_supplicant/raptor-wlan0.conf`) and the D-Bus `wpa_supplicant.service` are running. The latter manages no interface. ufw is enabled and active (rules not yet read). sshd listens on 0.0.0.0:22 and [::]:22. Runtime console loglevel is 1; persistent default is `kernel.printk = 4 4 1 7` (/usr/lib/sysctl.d/55-console-messages.conf). rfkill phy0 is soft=0 hard=0. Power save is enabled by the driver. `iw`/`rfkill` tools are not installed. Tailscale 1.106.3 shows NoState with no network. The Windows tailnet lists `forge-pi 100.67.246.121` (last seen 6 min), so the node record is intact. Windows: tailscale.exe is on the Machine PATH and the service is Automatic/Running. ssh-agent is Disabled. Existing keys include `raptor_logger` (ED25519), which logs in with BatchMode.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** Channels 34-46 are not allowed in TR, and the firmware rejects them (EBADE). The `-52` lines are expected to be scan-side noise that stops once the link authenticates. This is not yet verified by an A/B test. "tailscale not found" is expected in PowerShell sessions opened before the winget install updated the Machine PATH.
  - **Unverified imported claims:** None.
  - **Observed (after the user granted temporary sudo, rule `/etc/sudoers.d/90-claude-temp`):** Backed up the network, SSH, ufw, chrony, cloud-init and Tailscale state to root-only `/var/backups/raptor-net/20260727T205440Z-preclockfix/etc-net.tgz` (the folder name carries the wrong pre-fix clock). `raptor-wlan0.conf` holds the `e2...@metu.edu.tr` identity with `ca_cert` = system bundle and `domain_match="border.metu.edu.tr;netlogin.metu.edu.tr"`. The netplan-generated meturoam block has no server validation and is unused because of the override. ufw is installed but inactive. sshd has `PasswordAuthentication yes` (cloud-init drop-in) and `PermitRootLogin prohibit-password`. The chrony driftfile mtime is 2026-12-03 20:07:06 +03 (last clean shutdown). **Runtime recovery at the user's request (internet first):** set the clock from host UTC (17:18:46 UTC) and cleared meturoam's TEMP-DISABLED state (`wpa_cli disable_network 1; enable_network 1; reassociate`). Result: EAP-SUCCESS at 20:20:41 +03, COMPLETED/Authorized, 2.462 GHz BSS 34:3a:20:25:68:41, DHCP 144.122.247.148/22, default route via 144.122.244.1 metric 600, `ping -c 5 1.1.1.1` 0% loss with 12.865 ms average, `ubuntu.com` resolves, chrony synced (Leap Normal). Tailscale came back as `forge-pi` 100.67.246.121 with no re-registration. SSH from Windows to 100.67.246.121 with the key worked. `tailscale ping forge-pi` from Windows got no reply (8 attempts) even though TCP over Tailscale worked. **Persistent clock fix:** `/etc/default/chrony` DAEMON_OPTS `-F 1` changed to `-F 1 -s` (original kept at `/var/backups/raptor-net/chrony.default.orig`). Added `/etc/systemd/system/netplan-wpa-wlan0.service.d/10-after-clock.conf` (`After=chrony.service`). `systemd-analyze verify` reported no cycle. After the chrony restart, it resynced to 185.125.190.122 while Wi-Fi stayed connected. Not yet tested across a reboot.
- **Problems / open questions:** The clock fix is not yet tested across a reboot. Why `tailscale ping` fails while TCP works is unexplained (UDP on meturoam is suspected but unverified). Local guard findings: three ignored J-Link installers/archives over 50 MB stay outside Git and are not staged.
- **Next steps:** Back up configurations. Persist time across reboots (chrony `-s` from the driftfile, start wpa after chrony). Consolidate to one supplicant. Make eth0 static and non-default. Verify Tailscale. Harden SSH and ufw with rollback. Run the acceptance tests and record them as a follow-up under this ID.

### 2026-12-03 - Configure Raspberry Pi Wi-Fi for meturoam (in progress)
- **Record ID:** maa-2026-12-03-pi-meturoam-wifi
- **Source:** Claude Code; work date 2026-12-03; live Pi inspection and changes over Ethernet SSH (192.168.77.2); METU FAQ https://faq.cc.metu.edu.tr/node/2917. The user provided credentials in the conversation; they are not recorded here.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** At the user's request, began connecting the Pi (Ubuntu 26.04.1, netplan + systemd-networkd + wpasupplicant 2.11) to meturoam. Backed up `/etc/netplan/50-cloud-init.yaml` to `/var/backups/` and left it unchanged. Added root-only `/etc/netplan/55-eth0-static.yaml` (eth0 192.168.77.2/24). That address was present but not defined in netplan, so this keeps SSH after `netplan apply`. Added `/etc/netplan/60-meturoam.yaml` (PEAP/MSCHAPv2, anonymous identity, password stored as an NT hash). Ran `netplan generate` (OK) and `netplan apply`. Set the Pi clock from the host UTC (2026-12-03 16:38:30); before that it read 2026-07-27. Then disabled the meturoam network at runtime with `wpa_cli disable_network 1` to stop repeated failed logins.
- **Decisions:**
  - **Decision:** Persist the eth0 address before applying netplan. **Alternatives considered:** Apply netplan unchanged. **Reason:** networkd could drop the unmanaged address and cut the only SSH path.
  - **Decision:** Stop and ask the user instead of editing the pre-existing wpa_supplicant configuration. **Alternatives considered:** Overwrite it with the user's account. **Reason:** It was created earlier today, outside this session, and holds a different METU account. Its owner and intent are unknown.
- **Results / measurements:**
  - **Observed:** First EAP attempt: TLS failed with "certificate is not yet valid" for server `border.metu.edu.tr` (chain to DigiCert Global Root G2), caused by the wrong Pi clock. After the clock fix, TLS passed, but MSCHAPv2 returned error 691 (authentication failed). A pre-existing `netplan-wpa-wlan0.service.d/override.conf` (2026-12-03 17:02 +03) runs wpa_supplicant with `/etc/wpa_supplicant/raptor-wlan0.conf`. That file holds a different METU account, a plaintext password, CA validation and a server `domain_match`. So the 691 failure was for that account. My netplan Wi-Fi file is not used while the override exists. wlan0 has no IP and there is no default route. The existing "mali" PSK network was not changed.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** The Pi has no RTC. If the clock is wrong again after power loss, EAP-TLS validation will fail again until the time is corrected.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Who created the override, and which account should be used? The pre-existing file stores a plaintext password; both passwords were exposed in the chat and should be changed. The meturoam network stays disabled only until wpa_supplicant restarts.
- **Next steps:** After the user decides, put the chosen account into one configuration, keeping CA + domain_match validation. Remove the unused duplicate (likely `60-meturoam.yaml`). Verify DHCP, the default route, DNS, ping and NTP sync, then record the outcome as a new entry that references this ID.

### 2026-12-03 - Attempt read-only J-Link inspection of the Windows DWM3001CDK
- **Record ID:** maa-2026-12-03-uwb-host-readonly-attempt
- **Source:** Claude Code; work date 2026-12-03; live Windows inspection; user-reported serial observations. References maa-2026-12-03-uwb-closeout-audit (Windows flash unknown).
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Read-only inspection planned for the Windows-connected board (COM3, J-Link serial 760226117); Pi powered off and not used. Found `C:/Users/memoa/SEGGER/JLink_V998/JLink.exe` (V9.98, per-user install). Ran `exec DisableAutoUpdateFW` + `ShowEmuList USB` in a new folder `raptor/UWB/logs/hardware_discovery/host_readonly_20261203T144730Z/` (ignored by Git). No probe was listed, so I stopped before target access. Wrote the read-only command file (Connect, Halt, SaveBin flash/UICR/FICR, Go) but did not run it. Recorded USB driver state. Summary: `raptor/UWB/hardware/evidence/host_readonly_20261203T144730Z.md`.
- **Decisions:**
  - **Decision:** Stop after the failed probe listing and do not install the SEGGER USB driver. **Alternatives considered:** Install `USBDriver/x64/JLink.inf` with pnputil, or re-run the installer as administrator. **Reason:** It needs administrator rights and changes the system, which this read-only task did not authorize. The user should install it.
- **Results / measurements:**
  - **Observed:** `ShowEmuList USB` printed no probes (Commander exit code 0). `Get-PnpDevice`: COM3 serial interface OK, composite device `000760226117` OK, **BULK interface (MI_02) Error, ProblemCode 28** (driver not installed), no DriverInfPath. `pnputil /enum-drivers` showed no SEGGER package. Shell not elevated. No Connect/Halt/SaveBin/Go, erase, unlock, recover, load, write or probe firmware update was executed. No flash, UICR or FICR data obtained. Second read/SHA-256 comparison, FICR PART check, all-0xFF check and HEX comparison were not performed.
  - **User-reported (not re-observed by me):** COM3 returned no data in two 20 s listens with SW1/SW2 pressed. The BULK interface showed Error before the J-Link pack was installed. My check found it still Error after the per-user V9.98 install.
  - **Simulation:** Not performed.
  - **Theoretical expectations:** A per-user install that skipped the USB driver would explain the missing probe and the earlier `USB 760226117 ... FAILED`. Not yet confirmed by installing the driver.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Windows board firmware, role, set and bias are still unknown. COM3 silence does not prove a blank flash.
- **Next steps:** User installs the J-Link USB driver with administrator rights (for example, run the J-Link installer for all users, or right-click `C:\Users\memoa\SEGGER\JLink_V998\USBDriver\x64\JLink.inf` > Install), then replugs J9 and confirms the BULK interface shows OK. Then re-run `ShowEmuList USB` and the prepared read-only script into a new timestamped folder. Read flash twice and compare SHA-256, check FICR PART = 0x52833, check for all-0xFF, and if not blank, compare offline against the 32 package HEX images. No flashing.

### 2026-12-03 - Close UWB session with qualified flash evidence and incomplete software status
- **Record ID:** maa-2026-12-03-uwb-closeout-audit
- **Source:** User-requested stop; existing flash/FICR files, J-Link transcripts, live read-only process/file inspection, local source inspection; Codex; work date 2026-12-03. References maa-2026-12-03-uwb-blank-flash and maa-2026-12-03-uwb-discovery.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Stopped new development, found no active experiment/J-Link process, closed the assistant's interactive SSH shell and preserved unrelated sessions. Copied all Pi experimental logs and console records into a separate host closeout folder without deleting originals. Created SESSION_REPORT.md with all fourteen hardware answers and explicit unfinished-work status, current README, exact transcripts, hash audit and file inventory. Recorded draft localization code created before interruption.
- **Decisions:**
  - **Decision:** Qualify the earlier erased-flash claim as a single successful all-FF read strongly consistent with empty application flash. **Alternatives considered:** Treat the first read as conclusive physical erasure proof. **Reason:** Protection status and a second independent read were not checked; cause/time of erasure is unknown.
  - **Decision:** Stop hardware changes and feature development, preserving existing evidence. **Alternatives considered:** Continue synthetic validation and benchmark implementation. **Reason:** User explicitly requested closeout and a pause before work on the physical modules.
  - **Decision:** Commit source/documentation and compact evidence, retaining raw logs/dumps/installers locally and on Pi. **Alternatives considered:** Commit all acquired artifacts. **Reason:** Repository forbids datasets/large files; no verified Drive link is available.
- **Results / measurements:**
  - **Observed:** Recounted 524288 flash bytes, all FF; original Pi and two host copies hash identically. Previously captured FICR gives PART=0x52833, page size 4096 bytes, 128 pages, INFO.FLASH=512 KiB. No new target access was performed during closeout. Transcript/visible command audit found no issued erase/unlock/recover/program/protection operation; Pi Halt/SaveBin/Go did run, and J-Link initialization internals were not independently instrumented. Host J-Link failed before target connection. Pi initial serial test: 30.073 s, zero bytes, 0.1227% one-core process CPU. Reopen test: 35.103 s, zero bytes, three scheduled reopens, 0.1099% one-core process CPU. Host: 30.063 s, zero bytes. No RSS/localization CPU benchmark. Offline checksum checks passed for 32/32 HEX images, HEX/config parsing succeeded, 13 Python sources passed syntax-only AST parsing; three deployed Python hashes match host. These are not algorithm correctness tests.
  - **Simulation:** Not performed. No synthetic localization validation, benchmark, filter/calibration comparison or graphs exist. Five solver variants and support modules are untested drafts on host only. No localization CLI/config was delivered.
  - **Theoretical expectations:** All-FF vector table and captured HardFault support absence of runnable application, subject to unverified read/protection alternatives.
  - **Unverified imported claims:** DWM3001CDK board/DW3110 identity is documentation-based; physical markings/radio ID not inspected. Firmware protocol/rate/DS-TWR not demonstrated.
- **Problems / open questions:** Corrections to prior entries: flash emptiness is not independently confirmed, and the pure-Python Pi decision was not realized as a deployed/tested localization application. No evidence supports continuous three-hour experiment execution. Windows flash and cause of silence remain unknown. Initial closeout remote command had quoting errors; corrected subprocess invocation succeeded. Log clocks differ by months. Main flash/FICR dump is not a full UICR/OTP backup. Worklog guard returned exit 1 only for two ignored local SEGGER archives larger than 50 MB; neither is staged, and both are preserved. Tracked transcript copies normalize encoding/trailing blank lines; originals remain untouched.
- **Next steps:** After this requested pause, confirm physical board labels and plan read-only protection/flash verification; obtain explicit authorization before any provisioning. No firmware erase/write/protection change now. Complete scoped worklog/Git validation and report actual commit/push outcomes.

### 2026-12-03 - Diagnose blocked physical UWB ranging
- **Record ID:** maa-2026-12-03-uwb-blank-flash
- **Source:** Live serial tests and read-only SWD capture; Codex; work date 2026-12-03; follows maa-2026-12-03-uwb-discovery.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Deployed bounded recording code to Pi and ran 30-second initial serial acquisition. Downloaded official SEGGER V9.98 tools on host and transferred ARM64 archive offline. Disabled probe auto firmware update, read Pi module flash/FICR, then resumed core; did not flash/reset/erase. Saved capture and SHA-256 in UWB/hardware/discovery.json and local ignored logs.
- **Decisions:**
  - **Decision:** Mark physical ranging blocked and preserve erased flash. **Alternatives considered:** Program supplied tag image. **Reason:** User explicitly requires reporting necessary firmware changes and continuing other safe work.
  - **Decision:** Use dependency-light pure Python localization on Pi. **Alternatives considered:** Transfer NumPy binary wheels. **Reason:** Small two-dimensional systems can be solved without offline installation complexity; benchmark before expanding dependencies.
- **Results / measurements:**
  - **Observed:** Pi 30.073 s acquisition received zero bytes/packets/ranges; CPU 0.123% of one core. SWD identifies nRF52833 Cortex-M4; complete 524288-byte flash is all 0xFF, SHA-256 043e238a765f7cfbc62596a50e53c8ffb6b188a99357b0ebede251725d67589f. Halt showed HardFault PC FFFFFFFE; Go executed after capture. Windows J-Link connection failed while COM3 remains accessible. Linux probe device group access was temporarily granted to dialout; no persistent udev/network changes.
  - **Simulation:** Not performed yet.
  - **Theoretical expectations:** No valid ranges can be obtained from this erased Pi application without firmware provisioning.
  - **Unverified imported claims:** Installed host application, tag/anchor identity, DS-TWR implementation and adjustable ranging frequency remain unknown.
- **Problems / open questions:** T01/T02 cannot produce measurements; T03-T06/T08/T09 physical analysis blocked. No bias, RMSE or covariance is claimed. SEGGER user installer ignores custom directory for per-user install and installed at ~/SEGGER/JLink_V998; source edits remain personal-folder only.
- **Next steps:** Finish software reconnect check, synthetic localization and replay/filter tests, Pi benchmark/deployment and manual physical procedures. User must confirm board roles/labels and approve provisioning after return.

### 2026-12-03 - Inspect UWB package and establish Pi access
- **Record ID:** maa-2026-12-03-uwb-discovery
- **Source:** Local repository, supplied RAPTOR_UWB_GUIDE package, live Windows/Pi inspection; Codex; work date 2026-12-03.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Read required instructions and package Python readers/flash tooling. Preserved pre-existing untracked package. Verified password SSH then authorized existing public key; added Pi user to dialout for serial access. Inspected USB, ports and Pi resources.
- **Decisions:**
  - **Decision:** Use existing lowercase raptor/UWB workspace and one portable Python source tree. **Alternatives considered:** New uppercase RAPTOR tree and separate Pi implementation. **Reason:** Preserve actual layout and avoid divergent implementations.
  - **Decision:** Preserve installed firmware and use passive serial discovery before any configuration. **Alternatives considered:** Flash supplied HEX files. **Reason:** User prohibits unnecessary firmware changes; current firmware is unidentified.
- **Results / measurements:**
  - **Observed:** Startup pull succeeded to be1898e. Pi reports Raspberry Pi 4 Model B Rev 1.5, aarch64, 3.7 GiB RAM. Windows COM3 J-Link serial 000760226117; Pi ttyACM0 J-Link serial 000760231265. BatchMode SSH with explicit existing raptor_logger key succeeds. Initial reads at documented 115200 8N1 and newline probes return zero bytes on both devices. Initial Pi permission failure resolved via dialout membership/new SSH session. Pi UTC date is July 2026 while host date is December 3; clocks are not synchronized.
  - **Simulation:** Not performed yet.
  - **Theoretical expectations:** Package documents approximately 5 JSON cycles/s and four links per selected set; not measured.
  - **Unverified imported claims:** Package identifies DWM3001CDK hardware; connected USB bridges alone do not establish installed application identity or DS-TWR support.
- **Problems / open questions:** No ranging yet; firmware version/roles/set unknown. Pi has no default network route, NumPy or pip. SEGGER Commander not installed in inspected locations (Java jlink is unrelated). No IMU/VO implementation exists in inspected personal folder.
- **Next steps:** Record bounded serial tests, investigate safe firmware identification, develop offline-capable processing/localization and deploy to Pi. Preserve physical reference at user-reported 0.80 m; orientation/environment unknown.

### 2026-11-26 - Establish shared AI work-record workflow
- **Record ID:** maa-2026-11-26-work-record-setup
- **Source:** Local repository inspection and Codex; work date 2026-11-26; user-provided subsystem scope. No external work summary imported.
- **Requirements:** Unverified - Proposal Report mapping pending.
- **What I did:** Fully read RULEBOOK.md, GUIDE.md, personal README.md and LOG.md; inspected personal Git history; pulled successfully. Added shared AGENTS.md, importing CLAUDE.md, WORKFLOW.md, personal Codex/Claude hook settings, a Python guard and tests. Updated README to the assigned localization/state-estimation/sensor-fusion scope without claiming prior implementations.
- **Decisions:**
  - **Decision:** Keep shared instructions in AGENTS.md and import them from CLAUDE.md. **Alternatives considered:** Independent instruction copies per tool. **Reason:** Reduce conflicting or drifting rules across AI tools.
  - **Decision:** Use agent-authored structured records with startup and bounded Stop hooks. **Alternatives considered:** Append a generic record after every tool call or at process shutdown. **Reason:** Preserve meaningful evidence and avoid duplicate records, invented outcomes, and stop loops.
  - **Decision:** Keep hook configuration and helper files inside the personal folder; require normal host trust review. **Alternatives considered:** Global settings, repository-root hooks, or Git hook installation. **Reason:** Respect folder ownership and keep setup portable without bypassing host trust.
  - **Decision:** Pull with --ff-only and preserve conflicting work. **Alternatives considered:** Automatic merge/rebase, stash, or reset. **Reason:** Avoid implicit history changes and loss of records; report divergence for deliberate resolution.
  - **Decision:** Compare historical log content after normalizing Git LF/CRLF conversion. **Alternatives considered:** Compare checkout bytes directly with Git blob bytes. **Reason:** Direct comparison produced a false failure on this Windows checkout; actual historical content must remain intact.
- **Results / measurements:**
  - **Observed:** git pull --ff-only succeeded (already up to date). Seven Python unit tests passed, covering history preservation/removal, checkout line endings, duplicate IDs, Stop loop prevention, pull failure/retry/deduplication, and staged scope/size rejection. Both JSON hook configurations were invoked directly: SessionStart, Stop, and repeated Stop passed six protocol checks. Original LOG content was verified intact before insertion. Guard and git diff --check passed before this record was inserted; final staged validation is part of closeout.
  - **Simulation:** Not performed; no localization simulation was implemented or evaluated.
  - **Theoretical expectations:** Not assessed; no localization performance claims made.
  - **Unverified imported claims:** None.
- **Problems / open questions:** Codex CLI 0.153.4 is available, but host-loaded hook execution/trust is not verified by direct script tests. Claude Code is absent from PATH, so its runtime loading remains unverified. Hooks require Python, Git, host support/trust, and suitable credentials. FR mapping and sensor/validation details remain unconfirmed.
- **Next steps:** Review/trust hooks in the intended agent host and start it from the personal folder. Verify Proposal Report mappings and agree on sensor interfaces and validation criteria. Complete scoped Git closeout and report its observed outcome to the user.

### 2026-11-14 – Folder created
- **What I did:** Folder, README.md and LOG.md created from the team template.
- **Decisions:** –
- **Results / measurements:** –
- **Problems / open questions:** –
- **Next steps:** Fill in README.md (subsystem, related FR codes) and start logging work.
