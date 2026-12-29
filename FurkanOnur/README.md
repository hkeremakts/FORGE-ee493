# FurkanOnur

**Owner:** Furkan Onur
**Subsystem:** User Interface and Ground Station (lead). Member of Power Management and Motion Control.
**Related requirements:**
- FR5.1 Display robot, sensor and tracking status (≥ 5 Hz, latency < 0.5 s)
- FR5.2 Accept operator commands and emergency stop (e-stop < 0.5 s)
- FR2.5 Stop safely or return to the safe zone
- FR2.3 Tolerate communication packet loss (≤ 2 s), shared with Communication
- Support: FR3.1–FR3.3 (Motion Control), C10 30-min mission (Power Management)
- Work package: T11 Communication, mission, GUI

## What this part does
The ground station GUI shows the robot position, target track, sensor health, mission status and faults in real time. It logs data and lets the operator set up the mission, send commands and trigger an emergency stop.

## Folder contents
| Path | What |
|---|---|
| `LOG.md` | Dated work log |
| `dataset_candidates.md` | Proposed public datasets for Kerem's detection model (obstacles, low camera angle) |
| `test_document_review/` | Corrected Object Detection test document and patched generator, for handover to Kerem |
| `test_documents/` | Subsystem test documents. Final version: `FORGE_RAPTOR_Test_VehicleMotion.pdf` (all three test sheets: Vehicle Motion, 2D Localization, Object Detection) |

## How to run it
Ground station: not runnable yet.

Motion Control bench test (Test 5: ESP32 + BTS7960 + JGB37-520):
1. Install Arduino IDE 2.x, the Espressif ESP32 board package and the CP210x USB–UART driver.
2. Open `test5_motor_encoder.ino`, select board "ESP32 Dev Module" and the COM port, then upload.
3. Open Serial Monitor at 115200 baud, line ending "New Line". Send commands such as `L 20` (left motor 20 % forward), `L -20` (reverse), `S` (stop), `Z` (reset the encoder counts).

## Current status
- **Ground station:** Desktop program selected. The first version of the main window exists. The complete GUI is not tested yet; the stop command was tested only without motors. Robot data arrives 2 times per second (FR5.1 needs at least 5). The design is in the Conceptual Design Report, Section 4.10 and Appendix G. Researched UWB communication methods (pros/cons list ready for discussion) and camera options (preliminary recommendation ready, not yet discussed with the team).
- Support work for detection: dataset candidates for obstacles and low-angle views listed in `dataset_candidates.md`, to be reviewed by Kerem.
- Support work for detection: reviewed Kerem's Object Detection test document against the rubric; corrected version in `test_document_review/`, to be applied by Kerem.
- **Motion Control support (2026-12-03):** ESP32 toolchain set up and Test 5 run on the left motor. Forward works. Reverse fails because the GPIO19 → LPWM signal does not reach the driver; the BTS7960 itself was shown to be fine. Encoders give no signal (count stays 0). Right motor not tested yet. See LOG.md.
- **Test documents (2026-12-29):** Subsystem test sheets in the new template, Vehicle Motion results filled in. Final version: `test_documents/FORGE_RAPTOR_Test_VehicleMotion.pdf`.
- **Conceptual Design Report (2026-12-26):** my sections are written and the full report is checked against the rubric. The report is in the team's LTX project.

## Open problems
- Robot–ground station communication method is not defined yet (with Ömer, Communication). Camera choice depends on it, since the link bandwidth limits the video that can be streamed to the ground station. To be agreed with Ömer and Kerem (Target and Obstacle Detection).
- Video-transfer (capture + Wi-Fi latency) test for the FR4.2 end-to-end time not written yet.
- Test 5: GPIO19 → LPWM path (left motor reverse). GPIO21 is the fallback pin.
- Test 5: encoders give no signal on either motor. They worked in Test 4.
- GUI data rate is 2 per second; FR5.1 needs at least 5.
- ESP32 backup stop if the Pi fails takes 5 s; the limit is 1 s.

## Large files (Google Drive links)
- _Datasets, videos, model weights: link them here, never commit them._
