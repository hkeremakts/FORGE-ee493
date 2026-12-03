# OmerFurkanDirier – Work Log

Newest entry at the top. Format is defined in [RULEBOOK.md](../RULEBOOK.md).

### 2026-12-03 – First hardware run: network, camera stream and live YOLO
- **What I did:**
  - Ran Test B and Tests D1, D2, D4, D5, D6 from [`TEST_PROCEDURE.md`](TEST_PROCEDURE.md) on the real Pi 4. Full record tables and screenshots: [`test_results/2026-12-03/RESULTS.md`](test_results/2026-12-03/RESULTS.md).
  - Pi setup: installed `iw`, `iperf3`, `avahi-daemon` and the Wi-Fi power-save service (Part 1.4); power save stayed off after a reboot. Copied the code to the Pi. Key-based SSH login from my laptop.
  - Laptop setup: ffplay, iperf3, pygame-ce (pygame does not build on Python 3.14), and a separate CPU-only YOLO environment (PyTorch 2.15.0, Ultralytics 8.4.220) outside the repo. Kerem's quick check on `bus.jpg` gave exactly his reference result.
  - `start_stream.sh` now detects the camera sensor and picks its full-view mode (`MODE=` overrides it).
  - New [`camera_stream/yolo_fps.py`](camera_stream/yolo_fps.py): same tracking as Kerem's `demo.py`, with FPS on the picture and a summary at the end.
- **Decisions:**
  - **Decision:** Test today on meturoam instead of the phone hotspot.
    **Alternatives considered:** Phone hotspot (as in the procedure); Ethernet cable.
    **Reason:** The Pi was already on meturoam (Mehmet Ali's setup) and reachable from my laptop; the hotspot netplan would have replaced his configuration on a shared Pi.
  - **Decision:** Pick the camera mode from the detected sensor instead of a fixed `--mode 1640:1232:10:P`.
    **Alternatives considered:** Hard-code the OV5647 mode; pass `--mode` by hand each time.
    **Reason:** The camera on the Pi is an OV5647 (V1), on which the V2 mode does not exist, and the final camera will change again. Unknown sensors stop with a message instead of streaming a wrong (cropped) view.
  - **Decision:** Run D5–D6 on my CPU laptop now, and repeat them on Kerem's GPU laptop.
    **Alternatives considered:** Wait for Kerem's laptop.
    **Reason:** Proves the camera → Wi-Fi → YOLO chain end to end today; CPU numbers are a lower bound.
  - **Decision:** Skip D3 (field of view) until the final camera arrives.
    **Alternatives considered:** Measure it on the OV5647.
    **Reason:** The result only matters for the camera we will use.
- **Results / measurements:**
  - Camera is an **OV5647 (Camera V1)**, temporary. Full-view mode 1296×972 (2×2 binned), about 53.5° HFOV.
  - Network (meturoam, 5620 MHz, −49 dBm): ping 3 / 7 / 31 ms, 0 % loss; iperf3 7.96 Mbit/s laptop→Pi, 8.60 Mbit/s Pi→laptop. Flat at about 8.4 Mbit/s although the link is 86.6 Mbit/s: a per-client limit on meturoam. The 3 Mbit/s video uses about 35 % of it.
  - Hardware H.264 encoder works on Ubuntu 26.04: 2.2 Mbit/s for a static scene, rpicam-vid about 13 % CPU.
  - Glass-to-glass delay over meturoam: **ffplay 153 ms** (pass, FR5.1 < 500 ms); **YOLO on my CPU 842 ms** (fail; YOLO adds about 690 ms on this laptop).
  - YOLO on CPU: mean 8.9 FPS (min 2.9, max 13.5), about 160 ms per inference. Detection happens on the first frame the target appears in (FR4.2 met).
  - Tracking: ID kept while the person is in view. After about 3 s out of view the ID is sometimes kept, sometimes new (BoT-SORT track buffer 30 frames ≈ 3.3 s at 9 FPS). IDs advance by about 8 (short-lived tentative tracks).
- **Problems / open questions:**
  - YOLO delay on CPU is over 500 ms. To check on a GPU; if still high, look at frame buffering in the Ultralytics/OpenCV stream reader.
  - meturoam's per-client limit (about 8 Mbit/s) leaves little headroom for higher resolution or bitrate.
  - Tracker settings are in frames, so behaviour changes with FPS. Reacquiring the same person (FR4.3) needs ReID or own logic. To tell Kerem (his subsystem).
  - `pi_bridge.py` takes the first device under `/dev/serial/by-id/`. The UWB board's J-Link is plugged into the Pi, so Test C must give `--port` explicitly, or the bridge should only accept the ESP32's USB chip.
  - Only 3 delay readings per path instead of 5.
- **Next steps:** D5–D6 on Kerem's GPU laptop; D8 cable baseline; Tests A and C with the ESP32; D3 and D7 when the final camera arrives.

### 2026-11-30 – Test design: Wi-Fi drive, camera stream to YOLO, wired backup
- **What I did:**
  - Planned this week's tests: live object detection (Pi Camera V2 → Pi 4 → laptop running Kerem's YOLO) and driving the motors over Wi-Fi.
  - Wrote [`TEST_PROCEDURE.md`](TEST_PROCEDURE.md): Pi setup on Ubuntu 26.04 Server, laptop setup, Tests A–D with record tables. Printable version with a checkbox on every step: [`TEST_PROCEDURE.pdf`](TEST_PROCEDURE.pdf) (shared in the team group chat as the reference).
  - Wrote the code: [`wifi_drive/pi_bridge.py`](wifi_drive/pi_bridge.py), [`wifi_drive/laptop_drive.py`](wifi_drive/laptop_drive.py), [`camera_stream/start_stream.sh`](camera_stream/start_stream.sh), [`camera_stream/ms_clock.py`](camera_stream/ms_clock.py).
  - Tested the bridge and the keyboard window in simulation (fake ESP32 on a virtual serial port, UDP on localhost).
  - Read a Raspberry Pi forum thread on rolling vs global shutter (2020–21, answers by Raspberry Pi engineers).
- **Decisions:**
  - **Decision:** Pi ↔ ESP32 over USB, using the fixed name under `/dev/serial/by-id/` and waiting 2.5 s after opening the port. Switch to UART only if USB fails.
    **Alternatives considered:** UART on the Pi's GPIO14/15 or an extra UART (uart2–5).
    **Reason:** One cable that also powers the ESP32; Şevval's sketch works unchanged (it uses `Serial` = USB); same setup as the laptop bench test. UART would need the Linux serial console turned off, the Pi 4's mini UART replaced (its baud rate follows the core clock), a separate ESP32 supply and a firmware change. Speed is not a factor: a command takes under 1 ms at 115200 baud.
  - **Decision:** Keep Şevval's text commands (`L`, `R`, `B`, `S`) for this week. The real protocol (speeds in SI units, sequence number, checksum) comes later in `pi_esp32_link/`.
    **Alternatives considered:** Define the final protocol now.
    **Reason:** No firmware change before the first test; her PID is not ready yet.
  - **Decision:** Laptop → Pi drive commands over UDP (port 5005), sent 20×/s as a heartbeat. The Pi stops the motors after 0.5 s without a command.
    **Alternatives considered:** TCP; ROS 2 topics over Wi-Fi now.
    **Reason:** With TCP, commands sent during a Wi-Fi stall are delivered late in a burst, so the robot would carry out stale commands. With UDP the newest command wins. ROS 2 networking over Wi-Fi is not worth setting up this week; the bridge can become a ROS 2 node later. Ubuntu 26.04 is Tier 1 for ROS 2 Lyrical on arm64.
  - **Decision:** Keyboard control in a pygame window on Windows (my laptop now, Kerem's later).
    **Alternatives considered:** Terminal input; web page served by the Pi.
    **Reason:** A terminal cannot easily detect key release. A window can show the link state, round-trip time and ESP32 data.
  - **Decision:** Video: `rpicam-vid` hardware H.264 over TCP (port 8888), full-view sensor mode `--mode 1640:1232:10:P` scaled to 640×480, 30 fps, keyframe every 15 frames, 3 Mbit/s.
    **Alternatives considered:** UDP or RTSP for video; the sensor's own 640×480 mode; MJPEG.
    **Reason:**
    - The sensor's 640×480 mode is a centre crop (1280×960 region), which would shrink the view from 62.2° to about 26.5° (bad for FR4.3).
    - TCP is what ffplay and Ultralytics open most easily, and Ultralytics drops old frames on its side. A late frame is useless for a robot, so if the delay builds up over Wi-Fi we change the transport later.
    - A keyframe every 0.5 s instead of 2 s means the picture heals faster after a glitch.
  - **Decision:** First tests on a phone hotspot. Backup: a direct Ethernet cable, with the laptop at 192.168.77.1 and the Pi at 192.168.77.2 (the Pi keeps DHCP as well).
    **Alternatives considered:** Campus Wi-Fi; networking over the Pi 4's USB-C port; the laptop's Windows hotspot.
    **Reason:** The Pi cannot easily join eduroam. USB-C is also the Pi's 5 V / 3 A power input, which a laptop port cannot reliably supply. A Windows hotspot is still Wi-Fi. The cable also gives a way to log in if the Wi-Fi setup fails, and a baseline for the delay: cable minus Wi-Fi = what Wi-Fi adds. `192.168.77.x` avoids the common home-router networks (`192.168.0.x`, `192.168.1.x`, and `192.168.50.x` on many ASUS routers).
  - **Decision:** Add a blur check to the camera test: log the exposure time, turn the robot, and repeat with the exposure capped at 10 ms (`--shutter 10000`) if the target smears.
    **Alternatives considered:** No check; buying a global shutter camera.
    **Reason:** All official Pi camera modules before 2023 are rolling shutter, with no setting to change that (forum, Raspberry Pi engineers). The calculated skew is small (below), but exposure blur in dim light can be larger and is easy to reduce.
  - **Decision:** Code in two new folders, `wifi_drive/` and `camera_stream/`.
- **Results / measurements:**
  - Course rule (from the team): stereo cameras are not allowed, so the single Pi Camera V2 is now required, not only chosen.
  - Professor: wheel encoders will not be used for localization (wheel slip). They are still needed on the ESP32 for wheel-speed control.
  - Ubuntu: since 25.04, all Pi models with a camera port can use the camera stack, and `rpicam-apps` installs with apt (Ubuntu docs). Not yet proven on our Pi.
  - IMX219 modes (Raspberry Pi docs): 640×480 at 206.65 fps is a crop of the (1000, 752) 1280×960 region; 1640×1232 at 41.85 fps is the full sensor.
  - Rolling shutter: 18.9 µs per row (3448 pixel-times at 182.4 Mpixel/s, kernel driver), so about 23 ms for 1232 rows. A person walking at 1 m/s, 2 m away: skew about 6 px. Robot turning at 90°/s: about 19 px (image speed f·ω is independent of distance).
  - Raspberry Pi docs: Camera Module 2 boards made from November 2026 use an IMX355 sensor instead of the IMX219.
  - Simulation of `pi_bridge.py`: watchdog stopped 0.48 s after the last packet; an old (out-of-order) packet was ignored; 90 % was capped to 60 %; emergency stop, Ctrl+C and window close all sent `S`; pings and ESP32 lines reached the laptop.
- **Problems / open questions:**
  - Camera and hardware encoder on Ubuntu 26.04 Server: unproven until Test D1–D2. Which sensor is on our camera (IMX219 or IMX355)?
  - Şevval's sketch: `S` ramps down 1 % per 10 ms (0.6 s from 60 %, over the 0.5 s of FR5.2), and its own timeout is 5 s (FR2.5 wants a stop within 1 s). To ask her; her file.
  - Some phone hotspots block traffic between connected devices. Check with ping first.
  - Mehmet Ali also plans camera calibration. Agree who does it.
  - Nothing has run on the real hardware yet.
- **Next steps:** Run Part 1–2 setup, then Tests A–D from `TEST_PROCEDURE.md`, and log the numbers. Ask Şevval about the immediate stop and a 1 s timeout.

### 2026-11-24 – Depth calculations for the Week 9 report
- **What I did:**
  - Wrote out the single camera vs stereo depth-error calculation with derivations (pinhole model, lecture slides 27–36).
  - Rewrote my part of the Week 9 progress report: this week's work, the formulas as Word equations and the comparison table, within 2 pages.
- **Decisions:** –
- **Results / measurements:** (calculated, not measured)
  - Corrected inputs compared with 2026-11-22: camera height h = 0.26 m (from Şevval's chassis CAD: camera centre at 261.5 mm), f = 530 px for the Pi Camera V2 at 640 px (62.2° HFOV), f = 432 px for the IMX219-83 stereo reference.
  - Depth error at 2 m: stereo 3.1 cm (0.2 px disparity error) to 7.7 cm (0.5 px); single camera 5.8 cm (2 px row error). The 0.2 px value is implied by Luxonis's published OAK-D Lite accuracy under ideal texture.
  - Unknown robot pitch adds δZ ≈ Z²δθ/h: about 13 cm at 2 m for 0.5°.
  - The "similar accuracy" in the 2026-11-22 entry depends on the assumed pixel errors: stereo is 1.9× better at 0.2 px matching, 1.3× worse at 0.5 px.
- **Problems / open questions:** The pixel errors and pitch accuracy are assumptions. The calculation script was not committed.
- **Next steps:** Measure the real distance error with a target at 1–5 m.

### 2026-11-22 – Stereo vs single camera on a single-CSI Pi 4; plan written
- **What I did:**
  - Re-read the RAPTOR project description for camera-related requirements.
  - Compared stereo hardware routes for the Pi 4 against single-camera geometry.
  - Created `pi_esp32_link/` as a placeholder for the Pi–ESP32 serial protocol (work on it later).
- **Decisions:**
  - **Decision:** Proceed with the single camera (Pi Camera V2, already owned) as the working solution. Revisit if single-camera obstacle detection turns out to be inadequate.
    **Alternatives considered:** Arducam CamArray synchronized stereo kit (about $165–260); ELP synchronized USB stereo board (about $80–84); Waveshare IMX219-83 (4,206 TL, needs two CSI ports, so unusable on Pi 4 as-is); OAK-D Lite ($269, does its own detection); two unsynchronized webcams (rejected: frame offset exceeds the signal).
    **Reason:** Total team budget is $350, reduced by about $80 equipment rent (so roughly $270 left for everything); we already own the Camera V2; by hand-calculation, ground-plane ranging gives similar accuracy to 60 mm-baseline stereo at 1–3 m. Caveat: that comparison used assumed pixel errors (0.5 px stereo, 2 px ground plane) and an estimated camera height (0.23 m), so it must be verified by measurement (plan step C3). Advisor will not allow ToF/ultrasonic sensors (user's reading), so obstacle detection must come from the camera.
- **Equipment (as of today):** Department supplied the Raspberry Pi 4 (4 GB) and one DWM3001CDK; BMI270 board is on the list, not received yet; Camera V2 is our own. The other four UWB anchors are set up by the course in a 10×10 m arena.
- **Plan:** Written to `PLAN.md` (camera steps C1–C5, communication steps K1–K5). Hüseyin Kerem Aktaş owns the detection model.
- **Results / measurements:** (public sources and my own calculations, not measurements)
  - Project text: camera must contribute to localization; target detect ≤2 s, reacquire ≤3 s, follow at safe distance; avoid obstacles. "External localization aids such as LiDAR, GPS, or additional ranging devices shall not be used."
  - Stereo depth error δZ = Z²·δd/(f·B). For 60 mm baseline, 73° HFOV, 640 px (f ≈ 432 px), δd = 0.5 px: 1.9 cm at 1 m, 7.7 cm at 2 m, 17 cm at 3 m, 48 cm at 5 m.
  - Single camera on a flat floor (ground plane): Z = f·h/(v − v_horizon). With camera height h ≈ 0.23 m (my estimate from Şevval's chassis numbers, to verify) and 2 px bounding-box error: 2.0 cm at 1 m, 8.0 cm at 2 m, 18 cm at 3 m, 50 cm at 5 m. Almost the same as stereo. Weak point: pitch error, δZ ≈ Z²·δθ/h (1.3° caster rocking gives about 40 cm at 2 m unless the IMU corrects it). Fails if the target's feet are hidden.
  - With h ≈ 0.23 m and 50° VFOV, a 1.7 m person is fully in view only beyond about 3.2 m.
  - Two unsynchronized webcams: up to 33 ms frame offset at 30 fps; turning at 1 rad/s shifts the image about 14 px, more than the 8.6 px true disparity at 3 m. Not usable.
  - Prices (USD/TRY 50.52, Wise, 2026-11-22; imports exclude shipping/customs):
    - Waveshare IMX219-83 (60 mm baseline, 73° HFOV, ICM20948 IMU): 4,206.07 TL incl. KDV at Robotistan, shown sold out. Needs two CSI ports.
    - Arducam CamArray stereo kits (one CSI port, hardware sync, Pi 4B listed): OV9281 mono global shutter $164.99 (~8,300 TL); AR0234 color $259.99 (~13,100 TL). 8MP IMX219 kit discontinued ($129.99).
    - Luxonis OAK-D Lite (75 mm baseline, on-device depth and AI, BMI270): $269 (~13,600 TL).
    - ELP synchronized USB stereo board (1.3 MP, side-by-side up to 2560×960 at 60 fps, MJPEG, USB 2.0): $80–84 (~4,050–4,250 TL). Only synchronized stereo option inside 5000 TL.
  - Raspberry Pi docs: libcamera has no stereo support; Pi 4 has one camera connector.
- **Problems / open questions:**
  - Is 5000 TL a hard limit for the camera? Do we already own a Pi Camera V2?
  - Advisor: are ToF/ultrasonic sensors allowed for obstacle avoidance only? Would a stereo camera count as a "ranging device"?
  - Team following distance (decides camera tilt).
  - Effect of H.264 compression on stereo matching on the PC: confirmed as a trade-off in literature, no numbers found; must measure.
  - Pi 4 vs Pi 5: Şevval's README and LOG say Raspberry Pi 5; we use Pi 4. Team must confirm which board is real (affects camera ports and H.264 hardware encoding).
  - Pi operating system (Raspberry Pi OS vs Ubuntu) is undecided; affects libcamera and ROS 2 setup.
  - What the PC sends back (proposal: timestamped detections, not motor commands) is not agreed.
  - Camera height and tilt not decided (my task); a person is fully in view only beyond about 3.2 m at 0.23 m height and 50° VFOV.
  - Following distance not decided by the team.
  - The ToF/ultrasonic ban is my reading of the advisor's view; worth confirming with him.
- **Next steps:** Follow PLAN.md: boot the Pi 4 with the chosen OS, get a frame from the Camera V2 (C1), and run iperf3/ping with power save off (K1). Raise Pi 4 vs 5 and the OS choice in the group chat. Study the reading list in PLAN.md; calibration and range exercises were skipped for now.

### 2026-11-18 – Wi-Fi link research and stereo camera options
- **What I did:** Researched whether the Pi 4 built-in Wi-Fi can stream the camera to a PC for offboard detection (FR5.1, FR5.2, FR2.3). Researched stereo camera options for the Pi 4 under a 5000 TL budget.
- **Decisions:** –
- **Results / measurements:** (all from public sources, not our own measurements)
  - Pi 4 Wi-Fi chip: 802.11ac, 2.4/5 GHz, 1x1, max 433.3 Mbit/s on air. Measured by others: 63.8–76.3 Mbit/s (5 GHz, iperf3, Tom's Hardware); 58–71 Mbit/s on a dedicated access point vs. 12.4 Mbit/s on a busy home router (dev.to ROS robot).
  - Pi 4 hardware H.264 encoder: 1080p30 max. YouTube guide bitrates: 480p30 4 Mbit/s, 720p30 8 Mbit/s. Raw 640×480×30 fps ≈ 221 Mbit/s, too large for the link.
  - Wi-Fi power save on: ping 175–1457 ms; off: about 10 ms (Linux kernel mailing list, Pi 4, 5 GHz).
  - Pi 4 has one CSI port, so IMX219-83 (two CSI cables) cannot be used directly. Multiplexer is one camera at a time. Arducam stereo/CamArray HAT merges two cameras but lists only Arducam camera kits; IMX219-83 support unconfirmed. USB UVC stereo boards (e.g., ELP-USB960P2CAM-V90, about $80 in 2023) are the practical alternative; no current Turkish price found.
- **Problems / open questions:** See README "Open problems". Delay for Pi 4 + Camera V2 over Wi-Fi not found in any source. DFRobot CG0328 specs conflict between sellers (0.3 MP VGA vs 2 MP).
- **Next steps:** Run iperf3 between Pi and PC across the full arena. Check and disable Wi-Fi power save. Decide router/access point. Ask Arducam/Waveshare whether IMX219-83 works with their HAT, or choose a USB stereo board. Check FR links to the Proposal Report.

### 2026-11-14 – Folder created
- **What I did:** Folder, README.md and LOG.md created from the team template.
- **Decisions:** –
- **Results / measurements:** –
- **Problems / open questions:** –
- **Next steps:** Fill in README.md (subsystem, related FR codes) and start logging work.
