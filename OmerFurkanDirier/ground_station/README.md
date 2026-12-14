# ground_station – RAPTOR Ground Station (Windows app)

One window for everything that used to need four terminals: connect to the Pi, start the drive bridge and the
camera stream on it, drive with the keyboard or text commands, watch the video with YOLO, record, and switch the
Pi's Wi-Fi. A second tab, **Position**, shows Mehmet Ali's UWB / IMU / fusion position page.

**Related requirements:** FR5.1 (GUI ≥5 Hz, latency <0.5 s), FR5.2 (e-stop <0.5 s), FR2.3 / FR2.5 (comm outage, safe stop), FR4.2 (detect target)

## Get it (teammates)
1. Download `RAPTOR_GroundStation_<version>_win64_cuda126.zip` from the team Google Drive (link in
   [`../README.md`](../README.md)) and unzip it anywhere (about 4.5 GB unzipped).
2. Start `RAPTOR\RAPTOR.exe`. No Python needed. YOLO runs on an NVIDIA GPU if there is one (CUDA 12.6 build, needs a
   current NVIDIA driver), otherwise on the CPU.
3. **First time only – key login:** menu **Pi > Set up key login...** Enter the Pi password once. The app creates an
   SSH key on your PC if you have none (`%USERPROFILE%\.ssh\id_ed25519`) and authorises it on the Pi. The password is not saved.

## Use it
| Part | What to do |
|---|---|
| **Connect** | Pick the Pi address (or *Auto (try all)*: meturoam IP, `forge-pi.local`, cable `192.168.77.2`, Tailscale) and press **Connect** (Ctrl+K). The app uploads its Pi scripts to `~/raptor_app/`, starts the drive bridge and the camera stream, and stops them again on Disconnect or when you close the app. After connecting, it saves the Pi's current Wi-Fi and Tailscale addresses at the top of the list (meturoam gives the Pi a new address now and then). When not connected, the video area shows these steps. |
| **Top-bar toggles** | **SSH** · **Bridge** · **Camera** · **YOLO** are buttons: the **dot** shows the real state (green running, yellow starting/waiting, red failed, grey off), the **pressed look** shows what you asked for. SSH = Connect/Disconnect. Bridge stops/starts `pi_bridge.py` (motors stopped first; frees the ESP32's USB port, e.g. for flashing). Camera stops/starts the stream (frees the camera for others). YOLO = *Detect objects*. Bridge and Camera are remembered for the next Connect. A click during a start/stop is done right after. **ESP32** is an indicator only (green = telemetry arrives). With the Bridge on, a newly plugged-in ESP32 starts the bridge by itself. |
| **Problem bar** | Under the top bar: what is wrong right now, in plain words, with the fix as a button, e.g. *No ESP32 found* [Choose port…], *Drive bridge stopped* [Restart bridge], *The camera is used by another program* [Stop the other program…], *E-STOP is on* [ACTIVATE], Pi undervoltage / too hot, YOLO errors. |
| **Pi health** | Top bar: Pi CPU temperature (yellow ≥ 70 °C, red ≥ 80 °C) and **⚡ undervoltage** when the Pi's power is too weak; the tooltip counts undervoltage events since connecting. |
| **Keyboard drive** | Click the video (green frame = keyboard active). **W/S** forward/back, **A/D** spin in place, **Up/Down** or the slider: power. Same keys as `wifi_drive/laptop_drive.py`. With the motor team's Test 9 program on the ESP32 (see *ESP32 program* below) the power is a wheel speed: **1 % = 4.5 rpm** (30 % = 135 rpm ≈ 0.46 m/s); the default limit *Max power* 60 % = 270 rpm, set it to 100 % in Settings → Driving for the sketch's 450 rpm. Test 9 has no curve command: W+A / W+D drive straight. **Start ramp** (Settings → Driving, default 1.5 s from 0 to 100 %): starting, speeding up and changing direction rise gradually so the wheels do not spin (30 % is reached after 0.45 s; W → S ramps down to 0 first). Releasing the keys still stops at once. The ramp runs in `pi_bridge.py`, so it also applies to text commands (a '2 f30' covers slightly less distance). |
| **E-STOP** | **Space** or the red **E-STOP** button. Latched: the button turns into a green **ACTIVATE** button; click it (or press **R**) to drive again. ACTIVATE ignores clicks for 1 s after a stop (double-click guard). Space only ever stops; Esc keeps its normal meaning. On the Position tab, a compact E-STOP / ACTIVATE button sits in the top bar (keyboard driving works only in the Drive & Camera tab). |
| **Text commands** | `<seconds> <f\|b><power>`: `5 f30` = 5 s forward at 30 %, `3 b20` = 3 s backward at 20 %. Several in one line (`5 f30, 2 b20`) or a `.txt` file (*Load .txt...*, one or more per line, `#` = comment). They queue up and run in order (also while you watch the Position tab). Turns (r/l) are not supported yet. |
| **YOLO** | Tick *Detect objects*. Default model: Kerem's current `raptor_yolo26s_round4.pt` (built in); choose another `.pt` (e.g. round 3), confidence, tracker (BoT-SORT / ByteTrack) and device (auto / GPU / CPU). |
| **Position** | Tab with three sub-tabs, see below: **Live** (from the Pi, press Start), **Recording Review**, **Demo**. |
| **Record** | **F9** starts/stops an MP4 (H.264), **F12** saves a PNG, into `Documents\RAPTOR` (Settings). *Video > Include YOLO boxes* decides whether boxes are in the files. |
| **Odometry** | Right column, *Odometry (encoders)*: x (forward), y (left), angle, path length and target / measured rpm per wheel, plus a map of the path (square = 50 cm, + = start, yellow triangle = robot), like the phone page of Test 9. The ESP32 computes the position from the encoders and prints it every 500 ms; the bridge forwards that line, so it works over the Pi (no need to join the ESP32's `RAPTOR` Wi-Fi). **Reset position** zeroes x / y / angle / path on the ESP32 (`O`) and clears the map: put the robot at the start, facing forward, first. Only Test 9 sends a position; older programs fill in the wheel rows only. Wheel slip is not seen, so the error grows with distance (calibration: `TC` / `TI` in the sketch). |
| **Graphs** | Wheel rpm (measured, from the ESP32 telemetry: Test 9, the earlier speed sketch and the first `bts7960_test` format are all read), round-trip time, video frames per second; last 60 s. |
| **Pi Wi-Fi** | *Pi > Wi-Fi networks...* (asks for the Pi's sudo password, kept only while the window is open). Lists saved networks and networks in range; **Switch** and **Add hotspot** (see below). |
| **Layout** | The right column's sections (Keyboard drive, Odometry, Text commands, YOLO) fold by clicking their title; the app remembers it. Hover over any button or dot for an explanation. *Settings* has tabs: Connection, Driving, Video, Pi Wi-Fi. |

### Safety: when does the robot stop?
- Keys released, E-STOP, the window losing focus.
- The app freezes for more than 0.6 s (the drive thread then sends 0 and cancels the queue).
- No command reaches the Pi for 0.5 s: `pi_bridge.py` watchdog (Wi-Fi drop, app crash, laptop off).
- The bridge is stopped (Disconnect, app closed, SSH session lost): Ctrl+C / SIGTERM / SIGHUP all send `S`.
- A text command queue is cancelled by W/A/S/D, *Stop & clear*, E-STOP, link loss or an app pause.
- The start ramp never delays a stop: stops, E-STOP, watchdog and exit are sent at once.
- Backup: the ESP32 program stops by itself 5 s after the last serial command (Test 9: `S` stops at once, no ramp).
- Do not drive from two places at once (the app, `laptop_drive.py`, a second copy of the app, or Test 9's phone page):
  the bridge follows the sender with the highest packet number and the others are silently ignored, and the bridge's
  keep-alive `S` stops whatever the phone page asks for.

### ESP32 program (motor team's firmware)
`pi_bridge.py` speaks three ESP32 programs, chosen with `--esp` (the app uses the default):

| `--esp` | Program | Serial commands | Laptop % → |
|---|---|---|---|
| `rpm` (default) | **Test 9** `test9_odometri.ino` (Şevval, December 2026): PI speed control on the encoders, Wi-Fi page `RAPTOR` / 192.168.4.1, encoder position (x, y, angle) | `I <rpm>` forward, `G <rpm>` back, `L/R <h>` spin in place (each wheel h/2), `S` stop | rpm, × 4.5 (`--rpm-per-pct`) |
| `rpm-curve` | the version before Test 9 (on the robot until 2026-12-14) | same, but `L/R` = forward curve | rpm, × 4.5 |
| `pct` | Şevval's first `bts7960_test` | `L/R/B <percent>`, `S` | percent PWM |

- Key → command (Test 9): W `I`, S `G`, A `L`, D `R`, W+A/W+D straight `I` (no curve command), nothing pressed `S`.
  A non-zero command is never sent as `I 0`, which the sketch reads as its default 60 rpm.
- The original Test 9 caps at 150 rpm (and 60 % PWM); the 450 rpm build of 2026-12-14 caps at 450 rpm and 100 % PWM.
  With 100 % PWM a dead or reversed encoder makes that wheel run at full power: check that measured rpm follows the
  target before driving fast.
- After a Pi reboot, the ESP32's USB chip (CP2102) was found running at a different speed although Linux reported
  115200 baud (garbage, no line ends; 2026-12-14). The bridge now sets 9600 and then 115200 after opening the port,
  which makes the driver program the chip again.

### Switching the Pi's Wi-Fi
The Pi's Wi-Fi is Mehmet Ali's setup: wpa_supplicant with `/etc/wpa_supplicant/raptor-wlan0.conf` (meturoam login),
started by a systemd drop-in override. The app **never writes that file**.
- **Add hotspot:** password networks only (WPA2/WPA3). The Pi stores the derived 64-hex WPA key, not the password,
  in `/etc/wpa_supplicant/raptor-hotspots.conf`. The first time, the app adds `-I/etc/wpa_supplicant/raptor-hotspots.conf`
  to ExecStart in the override (after a backup in `/var/backups/raptor-app/`), so wpa_supplicant reads the file at
  the next boot. The app asks before doing this; tell Mehmet Ali.
- **Switch:** the app stops driving and the camera and starts `wifi_helper.py switch` detached on the Pi (systemd-run).
  Connect the laptop to the same network (or keep the Ethernet cable in); the app keeps trying all addresses (type the
  Pi's new IP into the address box if you know it). When it reaches the Pi it confirms, and the Pi stays. **If the app
  has not confirmed within 90 s (Settings), the Pi switches back by itself.** If the Pi cannot join the new network
  (wrong password, out of range), it switches back after 30 s.

### Position tab (Mehmet Ali's UWB + IMU fusion)
His page from [`../../MehmetAliAkinci/fusion`](../../MehmetAliAkinci/fusion/README.md), run **unchanged** inside the app
(his servers in-process, his page in an embedded browser) and shown **in English**: the app injects
`gs/position/translate.js`, which replaces his Turkish phrases on display using `gs/position/translations_en.json`
(also on the map and in his status texts). His files are never edited. The three sub-tabs are his three modes:
- **Live**: press **Start**. This is his `fusion_live.ps1` / `fusion_cli.py station`: it copies his fusion program to
  the Pi over ssh/scp and runs it there (it reads the UWB tag and the IMU); the page shows UWB, IMU and fused position,
  the map, status, arena/anchor settings, start position, recording. It uses the Pi you are connected to in the Drive
  tab (else it tries the addresses) and your SSH key. **Stop** (or closing the app) stops his program on the Pi and copies
  new recordings to `Documents\RAPTOR\position_sessions`. **Do not start it while Mehmet Ali runs his own copy**: both
  would control the same program on the Pi.
- **Recording Review**: his review mode, recordings from `Documents\RAPTOR\position_sessions` (on this PC, not live).
- **Demo**: his synthetic demo (no Pi, invented sensors and anchors).

Differences from running his scripts directly, all done by the app at runtime (his code is unchanged):
ssh/scp run without console windows; ssh accepts the Pi's host key the first time (`StrictHostKeyChecking=accept-new`;
a changed key is still refused); the arena file is the app's copy `%APPDATA%\RAPTOR\position\arena_live.yaml`, seeded
from his `raptor/UWB/config/arena_live.yaml` and refreshed when his file changes, unless it was edited in the app.
When he changes his Turkish texts, run `python tools/position_tr_check.py` and add the phrases it lists to
`gs/position/translations_en.json`; until then a new phrase just shows in Turkish.

## Files
| Path | What |
|---|---|
| `raptor_gs.py` | Start the app (`--selftest` checks a built exe) |
| `gs/` | App code: `ui/` (windows), `drive_link.py` (UDP heartbeat, text-command timing), `ssh_link.py` (SSH, upload, Pi programs), `video.py` (stream, YOLO thread, recorder), `yolo_engine.py`, `wifi.py`, `commands.py`, `telemetry.py` (ESP32 status lines → numbers), `config.py`, `position/` (runs Mehmet Ali's fusion servers, English table and page script) |
| `tools/position_tr_check.py` | Lists Turkish phrases of his page/code that the English table does not cover yet |
| `pi/` | Uploaded to the Pi: `pi_bridge.py` (copy of `../wifi_drive/pi_bridge.py` + clean stop on SIGTERM/SIGHUP; keep both in step), `start_stream.sh` (copy of `../camera_stream/`), `wifi_helper.py` (new) |
| `tests/` | `pytest tests`: parsers, Wi-Fi helper file handling, drive link against the real `pi_bridge.py` with a fake ESP32, video/YOLO/recording against an ffmpeg H.264 stream |
| `packaging/` | `build_exe.ps1` + `raptor_gs.spec` (PyInstaller, one folder) |

Settings live per Windows user in `%APPDATA%\RAPTOR\settings.json` (no passwords); the app's log of the last run is
`%APPDATA%\RAPTOR\last_session.log`.

## Build the exe
```powershell
py -3.13 -m venv D:\venvs\raptor-gs
D:\venvs\raptor-gs\Scripts\pip install torch==2.14.1 torchvision --index-url https://download.pytorch.org/whl/cu126
D:\venvs\raptor-gs\Scripts\pip install -r requirements.txt
D:\venvs\raptor-gs\Scripts\python -m pytest tests
powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1 -Python D:\venvs\raptor-gs\Scripts\python.exe -OutDir D:\raptor_build
```
The script runs PyInstaller, then the exe's self-test (YOLO + tracker, recorder, SSH library, bundled Pi scripts,
Position: Mehmet Ali's code, English table, his demo page, browser engine), then zips `RAPTOR\` (about 2.7 GB).
Upload the zip to the team Drive. Do not commit it (RULEBOOK rule 5). `git pull` first: the exe ships the current
`MehmetAliAkinci/` code and Kerem's current model.

## Status (2026-12-14, v0.4.0)
- **Odometry panel** (new): the GUI showed no encoder data with Test 9 because the v0.3.0 exe was built before the
  telemetry parser learned the Test 9 line; the parser was fixed in the source but not built. v0.4.0 is built with it
  and adds the odometry panel and *Reset position* (new `O,<seq>` packet; the bridge passes `O` to the ESP32 only with
  `--esp rpm`, once per 0.5 s). Şevval's phone page itself cannot be embedded: it is served by the ESP32 on its own
  Wi-Fi, which the laptop would have to join (losing the Pi, camera and YOLO); the numbers it shows are the same ones the
  ESP32 prints on USB, so the app draws them itself. The serial line comes every 500 ms (the phone page polls every 250 ms).
- **Start ramp** (new, against wheel spin at starts and direction changes): in `pi_bridge.py` (`--ramp`, default 1.5 s
  to 100 %), setting in Settings → Driving. Why: Test 9 jumps its target rpm at once, so its controller gives ~60 % PWM in
  the first 50 ms of a 270 rpm start. Stops are still immediate; a stop ramp is noted for later. A ramp inside the ESP32
  (also for the phone page) would be the long-term place: suggestion for Şevval.
- 44 tests (new: `tests/test_odometry_panel.py`; in the drive integration test `test_reset_odometry` and
  `test_start_ramp`; `ramp_toward` cases in `test_parsers.py`). Not yet tried on the real robot with motors.
- Bridge (`pi/pi_bridge.py`, kept in step with `../wifi_drive/pi_bridge.py`) speaks the Test 9 program (`--esp`, table
  above) and re-sets the serial speed after opening; telemetry parser reads the new formats. 40/40 tests pass
  (`tests/test_parsers.py`: command mapping per sketch and the new telemetry lines; the drive integration test now runs
  the fake first sketch with `--esp pct`).
- Before v0.4.0: the v0.3.0 exe on Ömer's laptop got the new `pi_bridge.py` copied into `dist\RAPTOR\_internal\pi\`
  (so it drives Test 9), but its rpm graphs stayed empty with Test 9. The zip on the Drive is still v0.3.0.
- First drive try from the app on the real robot did not move the wheels: `laptop_drive.py` from Test C was still open
  and two copies of the app were running (see *Do not drive from two places at once*). Not re-tested yet.
- Open: lock the bridge to one controller and show "another controller is driving"; allow only one copy of the app.

## Status (2026-12-13, v0.3.0)
- Top-bar toggles (SSH, Bridge, Camera, YOLO), problem bar with fixes, start-up guide, foldable right column,
  tooltips, Settings in tabs, remembered Pi addresses, ESP32 plug-in detection, Pi temperature/undervoltage.
- Tested against the stand-in Pi (24/24 checks: toggles incl. fast double-clicks, ESP32 plugged in later → bridge
  starts by itself, camera busy → problem bar → back, nothing left running); Pi status parsing tested with the real
  Pi's output. **Not yet run on the real Pi** (it was off).

## Status (2026-12-12, v0.2.0)
- First run on the real Pi (2026-12-12): the app connected over meturoam and started its camera stream on the Pi
  (camera only: no ESP32 was plugged in, so driving was not tested).
- v0.2.0: E-STOP button toggles to ACTIVATE (1 s double-click guard, Space stops only, Esc no longer stops); Position
  tab with Mehmet Ali's page in English (Demo and Recording Review tested in the app; **Live not yet run from the app on
  the real Pi**); built-in YOLO model round 4.

## Status (2026-12-09)
- Tested on Windows without the robot: all `tests/` pass; the whole window was driven against a stand-in Pi
  (MSYS2 sshd on localhost, fake `rpicam-vid`, fake ESP32): connect, J-Link skipped, keyboard drive, text-command
  timing (±10 ms), E-STOP (<1 ms to the ESP32), YOLO, nothing left running after Disconnect.
- **Not yet tested on the real Pi / ESP32 / camera.** Also untested: the Wi-Fi switch and hotspot functions (need the
  Pi's wpa_supplicant), and YOLO on an NVIDIA GPU from the exe (this laptop has none; the CPU fallback works).
- Open: turns (r/l) in text commands (need encoder- or IMU-based turning); delay display (needs clock sync, PLAN K3–K4).
