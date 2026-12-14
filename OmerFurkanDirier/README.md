# OmerFurkanDirier

**Owner:** Ömer Furkan Dirier
**Subsystem:** Communication (lead; member: Hüseyin Kerem Aktaş). Also responsible for the camera.
**Related requirements:** FR5.1 (GUI ≥5 Hz, latency <0.5 s), FR5.2 (e-stop <0.5 s), FR2.3 (tolerate comm outage ≤2 s), FR2.5 (safe stop on comm loss >2 s), FR4.2 (detect target ≤2 s)

## What this part does
Provides the data links between the Raspberry Pi 4 on RAPTOR and the ground-station PC: the camera stream to the PC (detection runs offboard on team PCs), detection results and commands back to the Pi, telemetry to the GUI, and the e-stop path. Also the Pi ↔ ESP32 link to the drive system.

## Folder contents
| Path | What |
|---|---|
| `ground_station/` | **RAPTOR Ground Station**, Windows app (exe): connect to the Pi, start bridge + stream, keyboard and text-command driving, E-STOP, video with YOLO, recording, graphs, Pi Wi-Fi switching, and a Position tab with Mehmet Ali's UWB/IMU/fusion page in English. See its [README](ground_station/README.md) |
| `TEST_PROCEDURE.md` | Setup and test procedure for this week's tests: Pi–ESP32, network, Wi-Fi drive, camera stream to YOLO, wired backup |
| `TEST_PROCEDURE.pdf` | Printable version of the same procedure (10 pages), with checkboxes and blank record tables |
| `wifi_drive/` | `pi_bridge.py` (Pi: UDP → USB serial to the ESP32, watchdog) and `laptop_drive.py` (Windows: keyboard drive window) |
| `camera_stream/` | `start_stream.sh` (Pi: rpicam-vid H.264 over TCP, picks the mode from the sensor), `ms_clock.py` (laptop: clock for delay measurement), `yolo_fps.py` (laptop: live YOLO with FPS) |
| `test_results/` | Filled-in record tables and screenshots, one folder per test day |
| `pi_esp32_link/` | Placeholder for the final Pi–ESP32 protocol (not started) |
| `PLAN.md` | Overall camera and communication plan (steps C1–C5, K1–K5) and reading list |
| `LOG.md` | Dated work log |

## How to run it
- **Everyday use:** `ground_station/` app (`RAPTOR.exe` from the team Google Drive); see [its README](ground_station/README.md).
- **Tests:** follow [`TEST_PROCEDURE.md`](TEST_PROCEDURE.md): Part 1–2 (setup, once), then Tests A–D.

## Current status
Camera stream and network tested on the real hardware on 2026-12-03 ([results](test_results/2026-12-03/RESULTS.md)). Wi-Fi drive: Test C1–C2 on the real Pi and ESP32 without motors on 2026-12-14 ([results](test_results/2026-12-14/RESULTS.md)); C3–C7 with motors not run yet.
- Camera: single camera (the course does not allow stereo). On the Pi now: a temporary **OV5647 (Camera V1)**; the final camera is still to arrive. Full-view sensor mode, 640×480 at 30 fps, hardware H.264 over TCP to the laptop — works on Ubuntu 26.04, about 13 % CPU.
- Measured over meturoam: ping 3 / 7 / 31 ms, about 8.4 Mbit/s (campus per-client limit); glass-to-glass delay 153 ms with ffplay, 842 ms with YOLO on a CPU-only laptop.
- Drive over Wi-Fi: laptop → UDP → Pi → USB → ESP32, with a 0.5 s watchdog on the Pi. The ESP32 runs the motor team's **Test 9** (rpm control on the encoders, odometry); `pi_bridge.py` speaks it (`--esp`, 1 % = 4.5 rpm) and ramps starts and direction changes against wheel spin (`--ramp`). Motorless run 2026-12-14: command → ESP32 in about 20 ms, watchdog 0.50 s, raw UDP round trip median 4.4 ms.
- Network: the Pi is on meturoam (DHCP: `144.122.247.148` on 2026-12-03, `144.122.86.172` on 2026-12-12, `144.122.204.213` on 2026-12-14; Tailscale `100.67.246.121`) (hostname `forge-pi`, user `raptor`); direct Ethernet cable as backup (laptop 192.168.77.1, Pi 192.168.77.2). Wi-Fi power save is off permanently.
- The Pi runs Ubuntu 26.04.1 Server.
- Ground station app v0.4.0 (2026-12-14): odometry panel (x, y, angle, path map from the ESP32's encoders, Reset position) and start ramp; built, self-test passed. v0.3.0 connected to the real Pi with the ESP32 (LINK OK); its encoder graphs stayed empty because it was built before the Test 9 parser (fixed in v0.4.0). Untested on real hardware: driving with motors from the app, the odometry panel, the Position tab's Live mode, the Wi-Fi switch/hotspot functions, GPU YOLO in the exe.

## Open problems
- Test C3–C7 with motors (directions, E-STOP, Wi-Fi off, Ctrl+C, USB pulled, floor) and a drive from the app with the odometry panel and the start ramp; tune `--ramp` against wheel spin. Suggest to Şevval a ramp inside the ESP32 (also for her phone page); a stop ramp is noted for later.
- Driving from two places at once (app, `laptop_drive.py`, a second app, the phone page) conflicts silently: lock the bridge to one controller and allow one copy of the app.
- The ESP32's original program was not backed up before Test 9 was flashed (esptool read-flash failed).
- Ground station: Wi-Fi switch + hotspot test (tell Mehmet Ali before the first hotspot: it adds `-I` to his wpa_supplicant override); GPU test of the exe on Kerem's laptop.
- YOLO on a CPU laptop adds about 690 ms of delay (over FR5.1's 500 ms). Repeat D5–D6 on Kerem's GPU laptop.
- Tracker: IDs are lost after about 3 s out of view at 9 FPS, and the track buffer is set in frames, so it changes with FPS (FR4.3; Kerem's subsystem).
- meturoam limits each device to about 8 Mbit/s.
- `wifi_drive/pi_bridge.py` picks the first USB serial device; the UWB J-Link is also on the Pi, so use `--port` in Test C (the ground station app chooses the ESP32 itself and never the J-Link).
- Field of view (D3) and blur (D7) to test with the final camera; cable baseline (D8) not run yet.
- Test 9: its own serial timeout is 5 s (FR2.5 asks ≤ 2 s; the Pi watchdog covers it while the bridge runs). Odometry calibration (`TC` / `TI`) to finish with the motor team (5 spins showed −100°: TI 184 → 173.8 mm if they were left turns, 194.2 mm if right; direction to confirm).
- Detection results are not yet sent back to the Pi; clock sync and frame timestamps are still to do (PLAN K3–K4).
- Camera height and tilt not decided; single-camera distance error not measured (PLAN C3–C4).
- Final Pi–ESP32 protocol not defined.

## Large files (Google Drive links)
- `RAPTOR_GroundStation_0.1.0_win64_cuda126.zip` (ground station exe, about 2.5 GB): _link to add after upload_
