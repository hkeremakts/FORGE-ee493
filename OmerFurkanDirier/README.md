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
| `camera_stream/` | `start_stream.sh` (Pi: rpicam-vid H.264 over TCP, picks the mode from the sensor), `ms_clock.py` (laptop: clock for delay measurement), `yolo_fps.py` (laptop: live YOLO with FPS) |
| `test_results/` | Filled-in record tables and screenshots, one folder per test day |
| `pi_esp32_link/` | Placeholder for the final Pi–ESP32 protocol (not started) |
| `PLAN.md` | Overall camera and communication plan (steps C1–C5, K1–K5) and reading list |
| `LOG.md` | Dated work log |

## How to run it
Follow [`TEST_PROCEDURE.md`](TEST_PROCEDURE.md): Part 1–2 (setup, once), then Tests A–D.

## Current status
Camera stream and network tested on the real hardware on 2026-12-03 ([results](test_results/2026-12-03/RESULTS.md)). Wi-Fi drive (Tests A, C) tested in simulation only.
- Camera: single camera (the course does not allow stereo). On the Pi now: a temporary **OV5647 (Camera V1)**; the final camera is still to arrive. Full-view sensor mode, 640×480 at 30 fps, hardware H.264 over TCP to the laptop — works on Ubuntu 26.04, about 13 % CPU.
- Measured over meturoam: ping 3 / 7 / 31 ms, about 8.4 Mbit/s (campus per-client limit); glass-to-glass delay 153 ms with ffplay, 842 ms with YOLO on a CPU-only laptop.
- Drive over Wi-Fi: laptop → UDP → Pi → USB → ESP32 (Şevval's test sketch), with a 0.5 s watchdog on the Pi.
- Network: the Pi is on meturoam at `144.122.247.148` (hostname `forge-pi`, user `raptor`); direct Ethernet cable as backup (laptop 192.168.77.1, Pi 192.168.77.2). Wi-Fi power save is off permanently.
- The Pi runs Ubuntu 26.04.1 Server.

## Open problems
- YOLO on a CPU laptop adds about 690 ms of delay (over FR5.1's 500 ms). Repeat D5–D6 on Kerem's GPU laptop.
- Tracker: IDs are lost after about 3 s out of view at 9 FPS, and the track buffer is set in frames, so it changes with FPS (FR4.3; Kerem's subsystem).
- meturoam limits each device to about 8 Mbit/s.
- `pi_bridge.py` picks the first USB serial device; the UWB J-Link is also on the Pi, so use `--port` in Test C.
- Field of view (D3) and blur (D7) to test with the final camera; cable baseline (D8) not run yet.
- Şevval's sketch: `S` ramps down (up to 0.6 s) and its own timeout is 5 s; both should be shorter for FR5.2 / FR2.5 (her file).
- Detection results are not yet sent back to the Pi; clock sync and frame timestamps are still to do (PLAN K3–K4).
- Camera height and tilt not decided; single-camera distance error not measured (PLAN C3–C4).
- Final Pi–ESP32 protocol not defined.

## Large files (Google Drive links)
- None yet.
