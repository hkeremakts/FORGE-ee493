# Test results – 2026-12-03 (camera and network, first hardware run)

**Procedure:** [`../../TEST_PROCEDURE.md`](../../TEST_PROCEDURE.md) · **Conducted by:** Ömer Furkan Dirier
**Related requirements:** FR5.1 (GUI latency < 0.5 s), FR4.2 (detect target ≤ 2 s), FR4.3 (reacquire ≤ 3 s)
**Run today:** Test B, D1, D2, D4, D5, D6. **Skipped:** D3 (camera is temporary), D7, D8, Tests A and C (drive).

## Setup used (differs from the procedure)

| Item | Procedure | Used today | Effect |
|---|---|---|---|
| Camera | Pi Camera V2 (IMX219) | **OV5647 (Camera V1, 5 MP)**, temporary | Full-view mode is `1296:972:10:P`, not `1640:1232:10:P`. HFOV about 53.5° instead of 62.2°. `start_stream.sh` now detects the sensor and picks the mode. |
| Network | Phone hotspot, `raptor.local` | **meturoam** (campus Wi-Fi, set up by Mehmet Ali), Pi at `144.122.247.148`, laptop at `144.122.211.151` | Pi and laptop on different campus subnets; traffic is routed through the campus network. |
| Pi hostname | `raptor` | `forge-pi` (user `raptor`) | Logged in by IP. |
| YOLO laptop | Kerem's (NVIDIA GPU) | **Ömer's (Intel Iris Xe, no NVIDIA GPU)**, CPU-only PyTorch 2.15.0, Ultralytics 8.4.220, model `raptor_yolo26s_round3.pt` | FPS and delay with YOLO are a lower bound; must be repeated on a GPU. |
| Pi | Raspberry Pi 4, Ubuntu 26.04 Server | Raspberry Pi 4 Model B Rev 1.5, Ubuntu 26.04.1 LTS, libcamera v0.7.0 | Pi was shared with a teammate during the test. |

Setup done before the tests: installed `iw`, `iperf3`, `avahi-daemon`; installed `wifi-powersave-off.service` (Part 1.4) — power save stayed **off** after a Pi reboot; copied `wifi_drive/` and `camera_stream/` to the Pi.

## Test B – Network

| Link | Signal / band | Ping min / avg / max (ms) | Loss (%) | iperf3 laptop→Pi (Mbit/s) | iperf3 Pi→laptop (Mbit/s) |
|---|---|---|---|---|---|
| meturoam | −49 dBm, 5620 MHz, link 86.6 Mbit/s, power save off | 3 / 7 / 31 (100 pings) | 0 | 7.96 | 8.60 (343 TCP retransmissions) |
| Cable | not tested | | | | |

- **Result: pass, with a narrow margin.** Throughput is flat at about 8.4 Mbit/s in both directions although the radio link is 86.6 Mbit/s, which points to a per-client rate limit on meturoam. The 3 Mbit/s video uses about 35 % of it (2.8× headroom).
- Screenshots: [`B_ping_iperf3_laptop.png`](B_ping_iperf3_laptop.png), [`B_iperf3_pi_server.png`](B_iperf3_pi_server.png)

## Test D1 – Camera check

| Item | Result |
|---|---|
| Sensor | `ov5647 [2592x1944 10-bit GBRG]` |
| Modes | 640×480 @ 62.50 fps (16,0)/2560×1920 · **1296×972 @ 46.34 fps (0,0)/2592×1944 (used)** · 1920×1080 @ 32.81 fps (348,434)/1928×1080 crop · 2592×1944 @ 15.63 fps |

## Test D2 – Recording and hardware encoder

| Item | Result |
|---|---|
| Command | `rpicam-vid -t 5000 -n --mode 1296:972:10:P --width 640 --height 480 --framerate 30 --intra 15 --bitrate 3000000 -o test.h264` |
| Errors | none — hardware H.264 encoder works on Ubuntu 26.04 |
| File size | 1,389,517 bytes in 5 s → **2.2 Mbit/s** (static scene; target 3 Mbit/s) |
| rpicam-vid CPU (`top`) | **≈ 13 %** (read approximately; Pi shared with another process) |
| Clip plays on laptop (ffplay) | yes, normal picture |

## Test D3 – Field of view

**Skipped**: the OV5647 is a temporary camera. Repeat with the final camera. (Expected for the OV5647: 2 × 1.00 m × tan(26.75°) ≈ 1.01 m at 1.00 m.)

## Test D4 – Stream with ffplay

| Item | Result |
|---|---|
| Stream opens | yes |
| Picture | smooth, no artefacts |
| Delay grows over time | not observed |

## Test D5 – Live YOLO (CPU laptop)

| Item | Result |
|---|---|
| Tool | [`camera_stream/yolo_fps.py`](../../camera_stream/yolo_fps.py) (same `model.track`, BoT-SORT, conf 0.4 as Kerem's `demo.py`, plus FPS overlay) |
| Boxes on the target | yes — the box appears in the same frame the person first appears in |
| FPS (Intel CPU) | **mean 8.9, min 2.9, max 13.5** over 904 s |
| Inference per frame | ≈ 160 ms (single image, CPU) |
| Track ID while in view | kept |
| Track ID after leaving view ≈ 3 s | sometimes kept, sometimes new |
| ID numbering | advances in steps of about 8 |

Interpretation:
- BoT-SORT keeps a lost track for `track_buffer` = 30 frames. At ≈ 9 FPS that is ≈ 3.3 s, which matches the 50/50 behaviour at a 3 s absence. At 80 FPS on a GPU it would be only ≈ 0.4 s, so the buffer must be set from the real frame rate (in seconds) for FR4.3.
- ID jumps of ≈ 8 come from short-lived tentative tracks (brief low-confidence detections) that use up IDs without ever being shown. Re-identifying the same person after they leave needs ReID in the tracker or own logic (Kerem's subsystem).

## Test D6 – Delay ("glass-to-glass") with `ms_clock.py`

| Path | Viewer | Delays (ms) | Mean (ms) |
|---|---|---|---|
| meturoam | ffplay | 156, 147 (±20, blurred digit), 155 | **153** |
| meturoam | yolo_fps.py (CPU) | 826, 844, 856 | **842** |
| Cable | ffplay / YOLO | not tested | |

- Each reading is ±≈ 20 ms (60 Hz screen refresh 17 ms, camera frame 33 ms). 3 readings each instead of 5.
- **ffplay: pass** — 153 ms is about 30 % of FR5.1's 500 ms. Camera, encoder and meturoam together are fast.
- **YOLO on CPU: fails 500 ms.** YOLO on this laptop adds ≈ 690 ms (842 − 153), likely frames queueing behind ≈ 160 ms CPU inference. Not a network or camera problem. Repeat on Kerem's GPU laptop before drawing conclusions.
- FR4.2 (detect ≤ 2 s) is met even at 842 ms, since detection occurs on the first frame the target appears in.
- Screenshots: [`D6_delay_ffplay.png`](D6_delay_ffplay.png), [`D6_delay_yolo_cpu.png`](D6_delay_yolo_cpu.png)

## Still to do
- D5–D6 on Kerem's GPU laptop (FPS, delay, ID behaviour at high FPS).
- D8 cable baseline (stream delay and iperf3 without Wi-Fi).
- D3 and D7 with the final camera.
- Tests A and C (ESP32, Wi-Fi drive).
- 2 more D6 readings per path (procedure asks for 5).
