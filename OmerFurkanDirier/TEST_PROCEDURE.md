# RAPTOR – Camera stream and Wi-Fi drive tests

**Owner:** Ömer Furkan Dirier · **Written:** 2026-11-30 · **Status:** B, D1, D2, D4, D5, D6 run on 2026-12-03 ([results](test_results/2026-12-03/RESULTS.md)); C1–C2 run without motors on 2026-12-14 ([results](test_results/2026-12-14/RESULTS.md)); A, C3–C7, D3, D7, D8 not run yet

> **Note (2026-12-03):** the camera on the Pi is currently an **OV5647 (Camera V1)**, not a Camera V2. Its full-view mode is `--mode 1296:972:10:P` (use it instead of `1640:1232:10:P` in D2 and D3; expected D3 width ≈ 1.01 m). `start_stream.sh` picks the right mode by itself. The Pi is on meturoam at `144.122.247.148` (hostname `forge-pi`); use that address instead of `raptor.local`. In Test C, always give the ESP32 port with `--port`: the UWB board's J-Link is also plugged into the Pi.
**Related requirements:** FR5.1 (GUI latency < 0.5 s), FR5.2 (e-stop < 0.5 s), FR2.5 (stop within 1 s on comm loss), FR4.2 (detect target ≤ 2 s)
**Code:** [`wifi_drive/`](wifi_drive/) (drive bridge + keyboard window), [`camera_stream/`](camera_stream/) (stream script + ms clock)

This document sets up and tests three links:

```
                         Wi-Fi (phone hotspot)  or  Ethernet cable (backup)
 Laptop (Windows) <-------------------------------------------------------> Raspberry Pi 4 (Ubuntu 26.04 Server)
   - laptop_drive.py   drive commands  ->  UDP 5005  ->  pi_bridge.py ---USB---> ESP32 ---> 2x BTS7960 ---> motors
   - ffplay / demo.py  <-  video, TCP 8888  <-  start_stream.sh (rpicam-vid) <---CSI--- Pi Camera V2
```

Order: **Part 1–2** (setup, once) → **Test A** (Pi–ESP32) → **Test B** (network) → **Test C** (Wi-Fi drive) → **Test D** (camera, stream, YOLO).
Each test has a record table. Fill it in on the day and copy the numbers into `LOG.md`.

## Names and numbers used everywhere

| Item | Value | Why |
|---|---|---|
| Pi hostname | `raptor` → reachable as `raptor.local` | No need to look up the Pi's address on the hotspot |
| Pi address on the cable | `192.168.77.2` | Fixed, because nobody hands out addresses on a direct cable |
| Laptop address on the cable | `192.168.77.1` | Same network as the Pi: first three numbers equal, last one different |
| Drive commands | UDP port `5005` | UDP: a late command is dropped, the newest one wins |
| Video | TCP port `8888` | Easy for ffplay and Ultralytics to open |
| Camera mode | `--mode 1640:1232:10:P`, output 640×480 at 30 fps | Full view. The sensor's own 640×480 mode is a centre crop (about 26.5° wide instead of 62.2°) |
| Keyframe | every 15 frames (0.5 s) | The picture heals within 0.5 s after a Wi-Fi glitch |
| Video bitrate | 3 Mbit/s (change with `BITRATE=`) | Predictable load on the hotspot; measured in Test D2 |
| Watchdog | Pi stops the motors after 0.5 s without a command | Wi-Fi drop or laptop crash |

## Equipment

- Raspberry Pi 4 (Ubuntu 26.04 Server on the SD card) and its 5 V / 3 A supply
- Pi Camera V2 with ribbon cable
- ESP32 with Şevval's sketch [`bts7960_test.ino`](../SevvalNidaSagir/firmware/bts7960_test/bts7960_test.ino) already flashed, both BTS7960 drivers, motors, 12 V supply with fuse (wired as in her [bench test procedure](../SevvalNidaSagir/tests/bench_test_procedure.pdf))
- USB cable ESP32 ↔ Pi (must be a data cable, not charge-only)
- Phone with hotspot and mobile data (the Pi needs internet once, to install packages)
- Laptop with Windows and Python 3. Ethernet cable. Ömer's laptop: USB-to-Ethernet adapter
- Box to lift the wheels off the ground, tape measure, the target (person or RC car)

---

## Part 1 – Raspberry Pi setup (once)

You need a keyboard and a monitor (micro-HDMI) on the Pi for the first steps. Ask Mehmet Ali for the user name and password he set when installing Ubuntu. In the commands below, `<user>` means that user name.

### 1.1 Name the Pi
```bash
sudo hostnamectl set-hostname raptor
```

### 1.2 Network: hotspot Wi-Fi + fixed address on the cable

Ubuntu Server configures the network with **netplan** files in `/etc/netplan/`. The installer (cloud-init) wrote one already. Tell cloud-init to stop rewriting it, then replace it with ours:

```bash
echo 'network: {config: disabled}' | sudo tee /etc/cloud/cloud.cfg.d/99-disable-network-config.cfg
ls /etc/netplan/                       # note the file name, usually 50-cloud-init.yaml
sudo nano /etc/netplan/50-cloud-init.yaml
```

Replace the whole file with this. Put your hotspot's name and password in. Use **spaces, not tabs**:

```yaml
network:
  version: 2
  renderer: networkd
  ethernets:
    eth0:
      dhcp4: true                    # still gets an address when plugged into a router
      addresses: [192.168.77.2/24]   # fixed address for the direct cable to the laptop
      optional: true                 # do not wait for the cable at boot
  wifis:
    wlan0:
      dhcp4: true
      optional: true
      regulatory-domain: "TR"        # country code; needed for 5 GHz channels
      access-points:
        "HOTSPOT_NAME":
          password: "HOTSPOT_PASSWORD"
```

```bash
sudo chmod 600 /etc/netplan/50-cloud-init.yaml   # netplan warns if others can read the password
sudo netplan try        # applies it; if you lose the connection and do not press Enter in 120 s, it rolls back
sudo netplan apply      # make it permanent
ip addr show wlan0      # should show an address from the hotspot
ip addr show eth0       # should show 192.168.77.2
ping -c 3 ubuntu.com    # internet through the hotspot
```

If Wi-Fi does not come up, check `journalctl -u systemd-networkd -b` and `sudo networkctl status wlan0`. The cable address still works for logging in from the laptop (Part 2.4).

### 1.3 Install the packages
```bash
sudo apt update
sudo apt install -y openssh-server avahi-daemon iw iperf3 python3-serial rpicam-apps
```
- `openssh-server`: log in from the laptop (`ssh <user>@raptor.local`)
- `avahi-daemon`: makes the Pi answer to `raptor.local`
- `iw`: Wi-Fi settings (power save) · `iperf3`: network speed test · `python3-serial`: pyserial for the bridge
- `rpicam-apps`: camera tools. Ubuntu packages them since 25.04 ([Ubuntu docs](https://ubuntu.com/hardware/docs/boards/how-to/special_hardware/rpi-camera/))

### 1.4 Turn off Wi-Fi power saving (permanently)

With power saving on, ping spikes of 175–1457 ms were reported on a Pi 4 (see LOG 2026-11-18). That alone would break FR5.1 and FR5.2.

```bash
sudo nano /etc/systemd/system/wifi-powersave-off.service
```
```ini
[Unit]
Description=Turn off Wi-Fi power saving on wlan0
After=sys-subsystem-net-devices-wlan0.device network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/bin/sh -c 'iw dev wlan0 set power_save off'

[Install]
WantedBy=multi-user.target
```
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now wifi-powersave-off.service
iw dev wlan0 get power_save      # must print: Power save: off
```
Check this line again before every test. If it ever says `on`, run `sudo systemctl restart wifi-powersave-off`.

### 1.5 Allow your user to use the serial port
```bash
sudo usermod -aG dialout $USER
```
Log out and in again (or reboot) for this to take effect.

### 1.6 Firewall
```bash
sudo ufw status
```
Ubuntu Server normally has it `inactive`. If it is `active`:
```bash
sudo ufw allow 5005/udp && sudo ufw allow 8888/tcp && sudo ufw allow 5201/tcp   # drive, video, iperf3
```

### 1.7 Copy the code to the Pi
On the laptop, in the `FORGE-ee493` folder (Windows 10/11 have `scp` built in):
```powershell
scp -r OmerFurkanDirier\wifi_drive OmerFurkanDirier\camera_stream <user>@raptor.local:~/
```
On the Pi:
```bash
chmod +x ~/camera_stream/start_stream.sh
```

---

## Part 2 – Laptop setup (Windows, once)

### 2.1 Python packages
```powershell
pip install pygame
```
If that fails (very new Python versions), use `pip install pygame-ce`, which is imported the same way. Kerem's laptop already has Python 3.12 and Ultralytics for `demo.py`.

### 2.2 ffplay (video player for the stream check)
Install FFmpeg, which includes `ffplay`, for example `winget install --id Gyan.FFmpeg -e`, or download a Windows build from ffmpeg.org. Open a new terminal and check with `ffplay -version`.

### 2.3 Firewall
The first time `python.exe` or `ffplay.exe` uses the network, Windows asks whether to allow it. Tick **both private and public networks** and click Allow. Windows treats the direct cable (and sometimes the hotspot) as a "public" network. If it is blocked, the drive window shows `NO REPLY FROM PI` even though ping works.
Fix later if needed: *Windows Security → Firewall & network protection → Allow an app through firewall*.

### 2.4 Fixed address for the cable (backup)
1. Find the adapter name: `netsh interface show interface` (often `Ethernet`; the USB adapter may be `Ethernet 2`).
2. In a terminal opened **as administrator**:
   ```powershell
   netsh interface ipv4 set address name="Ethernet" static 192.168.77.1 255.255.255.0
   ```
3. Plug in the cable and check: `ping 192.168.77.2`.
4. To undo later: `netsh interface ipv4 set address name="Ethernet" dhcp`

Address check (why `192.168.77.x` is safe): run `ipconfig` while the laptop is on the hotspot and on your home Wi-Fi. If none of the "IPv4 Address" lines starts with `192.168.77.`, there is no clash. If one does, change the third number (for example `192.168.78.1` and `.2`) on both the laptop and in the Pi's netplan file.

### 2.5 Log in to the Pi from the laptop
```powershell
ssh <user>@raptor.local        # over the hotspot
ssh <user>@192.168.77.2        # over the cable
```

---

## Test A – Pi ↔ ESP32 over USB

**Goal:** the Pi can send Şevval's commands to the ESP32 and read its replies. **Safety:** wheels off the ground, power switch in reach. Do this only after Şevval's bench Tests 2–5 have passed.

1. Plug the ESP32 into a Pi USB port. List it:
   ```bash
   ls -l /dev/serial/by-id/
   ```
   Expect one entry, for example `usb-Silicon_Labs_CP2102...` or `usb-1a86_USB_Serial...` (the USB chip on the DevKit). This name never changes, unlike `/dev/ttyUSB0`.
2. Open a terminal to it (pyserial's built-in terminal; exit with **Ctrl+]**):
   ```bash
   python3 -m serial.tools.miniterm /dev/serial/by-id/usb-* 115200
   ```
   The ESP32 restarts when the port opens and prints `RAPTOR BTS7960 testi hazir...`
3. Type each command and press Enter: `L 20`, `S`, `R 20`, `S`, `B 20`, `S`. The matching wheel must turn, and the status lines must show the pwm % and rpm.
4. Type `B 20` and wait without typing: the ESP32 must stop by itself after about 5 s (its own timeout).

| Item | Result |
|---|---|
| Name under `/dev/serial/by-id/` | |
| ESP32 restarted when the port opened (yes/no) | |
| `L 20` / `R 20` / `B 20` / `S` work (yes/no each) | |
| Self-stop after no command (s) | |
| Notes | |

**Pass:** all commands work from the Pi.

---

## Test B – Network check

**Goal:** know the real speed and delay of the hotspot and the cable before blaming the code.

1. On the Pi:
   ```bash
   iw dev wlan0 link              # signal (dBm), bitrate, frequency (2.4 or 5 GHz)
   iw dev wlan0 get power_save    # must be off
   ```
2. On the laptop (on the same hotspot):
   ```powershell
   ping -n 100 raptor.local
   ```
   If `raptor.local` is not found, use the Pi's address from `hostname -I` on the Pi.
3. Speed. On the Pi: `iperf3 -s`. On the laptop (if iperf3 is installed there):
   ```powershell
   iperf3 -c raptor.local -t 10        # laptop -> Pi
   iperf3 -c raptor.local -t 10 -R     # Pi -> laptop (the video direction)
   ```
4. Repeat steps 2–3 over the cable with `192.168.77.2`.

| Link | Signal / band | Ping min / avg / max (ms) | Loss (%) | iperf3 laptop→Pi (Mbit/s) | iperf3 Pi→laptop (Mbit/s) |
|---|---|---|---|---|---|
| Hotspot | | | | | |
| Cable | – | | | | |

**Pass:** ping loss 0 %, ping max well under 100 ms, Pi→laptop speed far above the 3 Mbit/s video.

---

## Test C – Wi-Fi drive

> **Note (2026-12-14):** the robot now runs the motor team's **Test 9** program (`test9_odometri.ino`: rpm control on the
> encoders, odometry, own Wi-Fi page). `pi_bridge.py` speaks it by default (`--esp rpm`, 1 % = 4.5 rpm; `--esp pct` for the
> old `bts7960_test`), ramps starts and direction changes (`--ramp`, default 1.5 s to 100 %; stops stay immediate) and
> re-sets the serial speed after opening the port. Run the bridge inside tmux so a Wi-Fi test does not kill it:
> `tmux new -s testC`, then `python3 ~/wifi_drive/pi_bridge.py --port /dev/serial/by-id/usb-Silicon_Labs_CP2102_* 2>&1 | tee ~/testC_bridge.log`.
> Test 9 stops at once on `S` and stops by itself 5 s after the last serial command (0.5 s after the last phone-page
> command), so the notes on Şevval's older sketch at the end of this test no longer apply to it.

**Goal:** drive the wheels from the laptop keyboard and prove that every failure stops the motors.
**Safety:** wheels off the ground until C6 passes. Someone at the 12 V switch. Speed setting 30 % or less.

1. **Pi:** start the bridge.
   ```bash
   python3 ~/wifi_drive/pi_bridge.py
   ```
   It finds the ESP32, waits 2.5 s for it to restart, then prints `listening for drive commands on UDP port 5005`.
2. **Laptop:** in the folder with `laptop_drive.py`:
   ```powershell
   python laptop_drive.py                      # hotspot
   python laptop_drive.py --pi 192.168.77.2    # cable
   ```
   The window must show **LINK OK**, round-trip times and the ESP32 lines. Click the window so it gets the keys.
3. **Keys:** W forward, S backward, A/D spin, W+A or W+D curve, Up/Down speed ±5 %. Check that each wheel turns the right way. If a wheel turns backwards, write it down (wiring or sketch sign). Do not change the code on the day.
4. **Emergency stop:** while driving, press SPACE. The window shows `E-STOP`; the wheels must stop. Press R to release.
5. **Watchdog (Wi-Fi drop):** hold W at 30 %, then switch off the laptop's Wi-Fi (or the cable). The Pi prints `WATCHDOG: no command for 0.50 s -> motors stopped` and the wheels must stop. Film it with a phone and read the stop time from the video. Turn Wi-Fi back on: the window must show LINK OK again.
6. **Pi failure:** hold W, then press Ctrl+C in the bridge terminal. It sends `S` before quitting, so the wheels stop. Then hold W again with the bridge running and pull the ESP32's USB cable: the ESP32 must stop by itself after about 5 s.
7. **Floor:** only if steps 3–6 passed. Robot on the floor in an empty area, speed 20–30 %, short drives.

| Item | Result |
|---|---|
| Round trip in the window, mean / max (ms) | |
| Wheel directions correct (W/S/A/D) | |
| SPACE → wheels stopped (s, from video) | |
| Wi-Fi off → wheels stopped (s, from video) | |
| Ctrl+C on the bridge → stopped (yes/no) | |
| USB pulled → ESP32 self-stop (s) | |
| Floor drive OK (yes/no), notes | |

**Pass:** every stop case works. Wi-Fi off → stopped in about 1 s or less (0.5 s watchdog + motor ramp-down).

Things to know about the current ESP32 sketch (Şevval's file, do not change it yourself):
- `S` ramps the power down by 1 % every 10 ms, so stopping from 30 % takes 0.3 s and from 60 % takes 0.6 s. That is over the 0.5 s of FR5.2. Ask Şevval to make `S` stop at once.
- Its own timeout is 5 s. For driving tests, ask her to shorten it to about 1 s (FR2.5).
- The round trip shown in the window includes up to one screen refresh (about 17 ms) of the window itself.

---

## Test D – Camera, stream and YOLO

**Goal:** Pi Camera V2 → Wi-Fi → Kerem's YOLO model, live, with measured delay.

### D1 Camera check
Power off the Pi, connect the ribbon cable, power on.
```bash
rpicam-hello --list-cameras
```
Expected for a Camera V2 with IMX219 (from the [Raspberry Pi docs](https://www.raspberrypi.com/documentation/computers/camera_software.html)): a line `0 : imx219 [3280x2464] ...` and modes including `640x480 [206.65 fps - (1000, 752)/1280x960 crop]` and `1640x1232 [41.85 fps - (0, 0)/3280x2464 crop]`.
- Camera Module 2 boards made from November 2026 use an **IMX355** sensor instead ([Raspberry Pi docs](https://www.raspberrypi.com/documentation/accessories/camera-module-2.html)). If you see `imx355`, write down its mode list. Then the `--mode` value in `start_stream.sh` must change to its full-view mode.
- No camera found: check the ribbon (contacts facing the right way at both ends), then `dmesg | grep -i -E "imx|unicam"` and `grep camera /boot/firmware/config.txt`.

### D2 Recording and hardware encoder check
```bash
rpicam-vid -t 5000 -n --mode 1640:1232:10:P --width 640 --height 480 --framerate 30 --intra 15 --bitrate 3000000 -o test.h264
ls -l test.h264        # size in bytes; bitrate ≈ size × 8 / 5 s
```
While it records, run `top` in a second SSH window and note rpicam-vid's CPU %. The Pi 4's hardware encoder should keep it low. Copy the clip to the laptop and play it:
```powershell
scp <user>@raptor.local:~/test.h264 .
ffplay test.h264
```
If rpicam-vid fails with an encoder error, write down the full error message. A software-encoding fallback is possible but uses much more CPU.

### D3 Field-of-view check (proves the full-view mode)
Stand the camera 1.00 m from a wall with a tape measure stretched horizontally on it.
```bash
rpicam-still -n --mode 1640:1232:10:P --width 640 --height 480 -o fov.jpg
```
Copy `fov.jpg` to the laptop and read how much of the tape is visible from edge to edge.

| Mode | Expected visible width at 1.00 m |
|---|---|
| Full view (1640×1232, our setting) | 2 × 1.00 × tan(31.1°) ≈ **1.21 m** |
| Sensor's 640×480 crop (wrong) | ≈ **0.47 m** |

### D4 Stream check with ffplay
**Pi:**
```bash
~/camera_stream/start_stream.sh
```
**Laptop:**
```powershell
ffplay tcp://raptor.local:8888 -vf "setpts=N/30" -fflags nobuffer -flags low_delay -framedrop
```
The stream accepts **one viewer at a time**. Close ffplay before starting YOLO; the script restarts the camera by itself.

### D5 Live YOLO (Kerem's laptop, `HuseyinKeremAktas/raptor-detection`)
```powershell
python scripts/demo.py --weights runs/<best_run>/weights/best.pt --source tcp://raptor.local:8888
```
Check that boxes and track IDs appear on the target, and note the FPS. Walk the target in and out of view.

### D6 Delay ("glass-to-glass") with the ms clock
1. Laptop: `python ms_clock.py`. Point the Pi camera at the clock on the laptop screen.
2. Put the video window (ffplay or demo.py) next to the clock on the same screen.
3. Take 5 screenshots (Win+Shift+S). In each: live clock − clock seen in the video = delay.
4. Do it for ffplay and for demo.py, over the hotspot and over the cable.

| Path | Viewer | 5 delays (ms) | Mean (ms) |
|---|---|---|---|
| Hotspot | ffplay | | |
| Hotspot | demo.py | | |
| Cable | ffplay | | |
| Cable | demo.py | | |

Cable minus hotspot = the delay Wi-Fi adds. **Targets:** below 500 ms for the picture (FR5.1); the target must be detected within 2 s of appearing (FR4.2).

### D7 Blur check (rolling shutter and exposure)
The Pi Camera V2 reads its rows from top to bottom over about 23 ms in this mode, so fast motion makes things lean (skew). Long exposure in dim light makes them smear (blur). Only the blur can be reduced, by capping the exposure.
1. Restart the stream with the exposure logged:
   ```bash
   ~/camera_stream/start_stream.sh --metadata exposure.txt --metadata-format txt
   ```
2. Target stands still at about 2 m. Turn the robot (or the camera by hand) at about a quarter turn per second while YOLO runs. Watch whether the box stays on the target.
3. Stop the stream and read the exposure time (in µs) from `exposure.txt`: `grep -i exposure exposure.txt | tail -5`.
4. If the target smears or the box is lost, repeat with the exposure capped at 10 ms:
   ```bash
   ~/camera_stream/start_stream.sh --shutter 10000
   ```
   The picture gets darker; the camera raises the gain to compensate, which adds noise.

| Setting | Exposure (µs) | Box kept while turning? | Picture brightness / noise |
|---|---|---|---|
| Automatic | | | |
| `--shutter 10000` | 10000 | | |

### D8 Backup over the cable
Repeat D4–D6 with `192.168.77.2` instead of `raptor.local` (for example `--source tcp://192.168.77.2:8888`).

---

## Troubleshooting

| Problem | Check |
|---|---|
| `raptor.local` not found | Use the Pi's address (`hostname -I` on the Pi, or the hotspot's device list). Is `avahi-daemon` installed? |
| Ping works, drive window says NO REPLY | Is `pi_bridge.py` running? Windows firewall (Part 2.3)? Same port (5005) on both sides? |
| `Permission denied: /dev/ttyUSB0` | Part 1.5, then log out and in |
| No device under `/dev/serial/by-id/` | Charge-only USB cable? Run `dmesg | tail` right after plugging in |
| ffplay: connection refused | Is `start_stream.sh` running and waiting? Another viewer already connected? |
| Video delay keeps growing | Write it down with the ping and iperf3 results; try the cable. If only Wi-Fi grows, we change the video transport later |
| Hotspot: the two devices cannot ping each other | Some hotspots block traffic between devices. Use another phone, or the cable |
