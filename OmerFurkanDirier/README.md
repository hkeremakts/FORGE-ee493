# OmerFurkanDirier

**Owner:** Ömer Furkan Dirier
**Subsystem:** Communication (lead; member: Hüseyin Kerem Aktaş). Also responsible for the camera.
**Related requirements:** FR5.1 (GUI ≥5 Hz, latency <0.5 s), FR5.2 (e-stop <0.5 s), FR2.3 (tolerate comm outage ≤2 s), FR2.5 (safe stop on comm loss >2 s), FR4.2 (detect target ≤2 s)

## What this part does
Provides the data links between the Raspberry Pi 4 on RAPTOR and the ground-station PC: the camera stream to the PC (detection runs offboard on team PCs), detection results and commands back to the Pi, telemetry to the GUI, and the e-stop path. Also the Pi ↔ ESP32 link to the drive system.

## Folder contents
| Path | What |
|---|---|
| `TEST_PROCEDURE.md` | Setup and test procedure for this week's tests: Pi–ESP32, network, Wi-Fi drive, camera stream to YOLO, wired backup |
| `TEST_PROCEDURE.pdf` | Printable version of the same procedure (10 pages), with checkboxes and blank record tables |
| `wifi_drive/` | `pi_bridge.py` (Pi: UDP → USB serial to the ESP32, watchdog) and `laptop_drive.py` (Windows: keyboard drive window) |
| `camera_stream/` | `start_stream.sh` (Pi: rpicam-vid H.264 over TCP) and `ms_clock.py` (laptop: clock for delay measurement) |
| `pi_esp32_link/` | Placeholder for the final Pi–ESP32 protocol (not started) |
| `PLAN.md` | Overall camera and communication plan (steps C1–C5, K1–K5) and reading list |
| `LOG.md` | Dated work log |

## How to run it
Follow [`TEST_PROCEDURE.md`](TEST_PROCEDURE.md): Part 1–2 (setup, once), then Tests A–D.

## Current status
Code written and tested in simulation only; nothing has run on the real hardware yet.
- Camera: single Pi Camera V2 (the course does not allow stereo). Full-view sensor mode, 640×480 at 30 fps, H.264 over TCP to the laptop.
- Drive over Wi-Fi: laptop → UDP → Pi → USB → ESP32 (Şevval's test sketch), with a 0.5 s watchdog on the Pi.
- Network: phone hotspot first; direct Ethernet cable as backup (laptop 192.168.77.1, Pi 192.168.77.2).
- The Pi runs Ubuntu 26.04 Server.

## Open problems
- Camera and hardware H.264 encoder on Ubuntu 26.04 Server not yet proven (Test D1–D2). Sensor type (IMX219 or the newer IMX355) to check.
- Şevval's sketch: `S` ramps down (up to 0.6 s) and its own timeout is 5 s; both should be shorter for FR5.2 / FR2.5 (her file).
- Real Wi-Fi delay and throughput not measured yet (Test B).
- Detection results are not yet sent back to the Pi; clock sync and frame timestamps are still to do (PLAN K3–K4).
- Camera height and tilt not decided; single-camera distance error not measured (PLAN C3–C4).
- Final Pi–ESP32 protocol not defined.

## Large files (Google Drive links)
- None yet.
