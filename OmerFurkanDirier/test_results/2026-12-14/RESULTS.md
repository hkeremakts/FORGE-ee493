# Test results – 2026-12-14 (Test C, Wi-Fi drive)

**Procedure:** [`../../TEST_PROCEDURE.md`](../../TEST_PROCEDURE.md), Test C · **Conducted by:** Ömer Furkan Dirier
**Related requirements:** FR5.1 (GUI latency < 0.5 s), FR5.2 (e-stop < 0.5 s), FR2.5 (stop within 1 s on comm loss)
**Path tested:** laptop `laptop_drive.py` → meturoam → Pi `pi_bridge.py` → USB → ESP32 → BTS7960 → motors

**Status:** part 1 (no motors: C1, C2, protocol, watchdog, e-stop, Ctrl+C) done. **Part 2 (motors, C3–C7) not done today**: the session moved on to flashing the motor team's Test 9 program and adapting the bridge to it (see *After the dry run*). Repeat C3–C7 with Test 9.

## Setup used (differs from the procedure)

| Item | Procedure | Used today | Effect |
|---|---|---|---|
| Network | Phone hotspot, `raptor.local` | **meturoam**; Pi at `144.122.204.213` (new address today), laptop on meturoam | Pi and laptop on campus Wi-Fi, routed |
| ESP32 program | Şevval's `bts7960_test` (`L/R/B <percent>`, `S`) | **The motor team's newer speed-control program** (enquired from the ESP32 itself, see below). Source not in the repo | `pi_bridge.py` had to learn its commands (`--esp rpm`, new default) |
| Bridge terminal | plain SSH | bridge inside **tmux** on the Pi (`tmux new -s testC`) | the bridge keeps running when SSH drops in C5 (Wi-Fi off) |
| Bridge output | screen only | also written to `~/testC_2026-12-14_bridge.log` on the Pi (`tee -i`), copied here as [`C_bridge.log`](C_bridge.log) | exact ms timestamps for the stop tests |
| Speed unit | % PWM | **rpm**: laptop % × 2.5 (30 % → 75 rpm, 60 % → 150 rpm) | the ESP32 now runs a PI speed loop on the encoders |

## Pre-checks (Pi, before C1)

| Item | Result |
|---|---|
| Wi-Fi | meturoam, −41 dBm, 5680 MHz, tx 86.6 Mbit/s |
| Power save | off |
| `pi_bridge.py` on the Pi | same as the repo (md5) before today's change |
| Serial devices | `usb-SEGGER_J-Link…` (UWB, `ttyACM0`) and, after a cable change, `usb-Silicon_Labs_CP2102_USB_to_UART_Bridge_Controller_0001-if00-port0` (ESP32, `ttyUSB0`) |
| First USB cable | **not detected**: kernel `device descriptor read/64, error -32`. Another cable in another port worked. Treat the first cable as faulty (charge-only or bad data lines) |

## C1 – Bridge start and the ESP32 program

1. First start (16:38, unchanged bridge): opened the port and listened, but **no line from the ESP32 for 3.5 min**.
2. Serial probes from the Pi (motors unplugged) showed:
   - the ESP32 answers `S` with `>> DUR   hedef SOL 0 rpm   SAG 0 rpm` and prints a status line every ≈ 250 ms:
     `DUR   | SOL hedef 0  olcum 0.0 rpm  pwm 0.0% | SAG hedef 0  olcum 0.0 rpm  pwm 0.0%`
   - its help text (`?`): `Komutlar: I <rpm> ileri, G <rpm> geri, L <rpm> sola, R <rpm> saga, S dur (ornek: I 60)`,
     `KP/KI/KF <sayi> kazanc ayari, YS/YR motor yonu, ES/ER encoder isareti`, `KP 0.120 KI 0.800 KF 0.100`
   - `L 40` gives `hedef SOL 20 rpm, SAG 40 rpm`: a **forward curve** (inner wheel half speed), not a spin in place.
   - So it is **not** the repo sketch, and **not** `test9_odometri.ino` either (Şevval's file, received today: its `L` spins in place, its help text differs). It is an earlier version of the same family (Test 7/8).
   - The old bridge's `B <pct>` is an unknown command for it, and `L/R <pct>` mean something else, so the old bridge could not drive it.
3. **Garbled serial output, sometimes.** In two of five probes the ESP32's output arrived as non-text bytes without line ends at 115200 baud for 6–12 s or longer (once even after commands); at other times, the same port at 115200 was perfectly clean. A read-only baud scan found clean text only at 115200. ModemManager on the Pi probes the port when it is plugged in (log: 16:27:16 and at boot 16:46:56, "not supported by any plugin"), but not at the time of the garbled reads. With the garbled output the bridge prints nothing (it only prints whole lines), which explains run 1. **Cause found later (18:3x, see below):** the USB chip runs at another speed although Linux reports 115200.
4. Bridge change (in `wifi_drive/pi_bridge.py`, decision in `LOG.md`): new option `--esp rpm` sends `I/G <rpm>`, `L/R <rpm>` and `S` (scale then 1 % = 2.5 rpm); `--esp pct` keeps the old sketch's `L/R/B <percent>`. Checked locally against a fake ESP32, then copied to the Pi (old copy kept as `~/wifi_drive/pi_bridge.py.2026-12-03`). This behaviour is now `--esp rpm-curve`; `rpm` became Test 9 later in the day (see *After the dry run*). The table below and the dry run used this version.

| Laptop keys (speed 30 %) | Laptop sends (left, right %) | ESP32 gets |
|---|---|---|
| none | 0, 0 | `S` |
| W / S | +30,+30 / −30,−30 | `I 75` / `G 75` |
| A / D | −30,+30 / +30,−30 | `L 75` / `R 75` (on this ESP32 program: forward curve, not a spin) |
| W+A / W+D | +15,+45 / +45,+15 | `L 112` / `R 112` |
| S+A / S+D | −45,−15 / −15,−45 | `G 75` (no backward curve in the program) |

5. Second start (16:58, new bridge in tmux): `>> DUR` answer and status lines every ≈ 250 ms. ✔

## Dry run without motors (12 V off, motors unplugged), 16:58

Laptop → meturoam → bridge → ESP32 with a small UDP script (same packets as `laptop_drive.py`):

| Item | Result |
|---|---|
| W 30 % → ESP32 | `>> ILERI hedef SOL 75 rpm SAG 75 rpm` ✔ |
| Watchdog (packets stopped) | bridge `WATCHDOG` at 16:58:20.366, ESP32 `>> DUR` 21 ms later ✔ |
| Emergency stop (`X`) | ESP32 `>> DUR` 21 ms after the bridge got it ✔ |
| Ctrl+C on the bridge (run 1, 16:42) | `Ctrl+C` 16:42:16.039 → `sent S to the ESP32, bridge stopped` 16:42:16.094 ✔ |
| Round trip (19 pings) | min 3.5 / median 4.4 / mean 6.6 / max 46.8 ms |

## C2 – Drive window (`laptop_drive.py`, still without motors), 17:05

| Item | Result |
|---|---|
| Window | **LINK OK**, `bridge: link OK, accepting drive commands (1 % = 2.5 rpm)`, ESP32 lines shown ✔ ([`C2_window.png`](C2_window.png)) |
| Round trip in the window (last 40 pings) | last 17 / **mean 17 / max 19 ms** |
| W held → ESP32 | `>> ILERI hedef SOL 75 rpm SAG 75 rpm` while held, `>> DUR` on release ✔ |
| Laptop address seen by the bridge | `144.122.248.29` |

- The window's 17 ms is mostly its own frame wait: it checks for replies once per screen frame (60 Hz, ≤ 17 ms). The raw UDP round trip measured without the window was 4.4 ms (median), so the network adds ≈ 4–7 ms.
- Two watchdog stops happened while the window was open but not sending (17:05:23 and 17:05:42), each followed by "link OK" when packets resumed. They match moments when the window was clicked or moved: Windows pauses a pygame window while its title bar is held, so it stops sending. That is the intended safe behaviour (motors stop), but the driver should not touch the title bar while driving.

**Safety note:** with no encoder feedback (motors unplugged) the ESP32's PI loop winds the PWM up to its 60 % limit within ≈ 0.5 s at a 75 rpm target. With motors connected, a dead or reversed encoder would do the same: the wheel would run at 60 % PWM. Check in C3 that `olcum` (measured) follows `hedef` (target) on both wheels.

## After the dry run: Test 9 program on the ESP32 (18:00–19:00)

1. **Test 9 flashed.** Şevval sent `test9_odometri.ino` (Wi-Fi drive page + encoder position). I compiled it here (arduino-cli, ESP32 core 3.3.13, "ESP32 Dev Module": 978 KB, 74 %; image checked: classic ESP32, 4 MB DIO, valid hash, network name `RAPTOR` and its password inside). A backup read of the old program with esptool failed three times on this laptop ("Packet content transfer stopped", 921600 / 460800 / 115200 baud), and the write attempt lost the port; the team then flashed Test 9 themselves. **The previous program is not backed up.**
2. **Test 9 confirmed on the robot** (from the Pi, 18:3x): status line `DUR | SOL 0/ 0.0 rpm 0.0% | SAG ... | x 0.0 cm y 0.0 cm aci 0.0 yol 0.0 cm | wifi 1`, every 500 ms. Driving from Şevval's phone page worked (reported by the team).
3. **Garbled serial output: cause.** Right after a Pi reboot (18:24, power bank), the first open of the port gave **340 810 bytes in 2 s** at "115200" (far above what 115200 baud can carry, ≈ 23 000 bytes in 2 s), 51 % printable, 4 line ends. Setting 9600 and then 115200 on the open port gave clean lines at once, and it stayed clean after closing and reopening. So the CP2102 was running at another speed than Linux reported. Fix in both bridges (`wifi_drive/` and the app's copy): after opening the port, set 9600 and then the real speed.
4. **Bridge for Test 9** (decision in `LOG.md`): `--esp rpm` (default) = Test 9 (`L/R` spin in place, curves → straight), `--esp rpm-curve` = the previous version, `--esp pct` = first sketch. Scale **1 % = 4.5 rpm** (100 % = 450 rpm). Checked against a fake ESP32 (all key combinations, watchdog 0.47 s, emergency stop). Copied to the Pi (`~/wifi_drive/`) and into the app.

| Keys | Test 9 gets (30 %) |
|---|---|
| W / S | `I 135` / `G 135` |
| A / D | `L 270` / `R 270` (spin, each wheel 135 rpm) |
| W+A / W+D | `I 135` (no curve command in Test 9) |

5. **450 rpm build** (asked for today): copy `test9_odometri_450rpm.ino` with `MAKS_RPM` 150 → 450, PWM limit 60 → 100 %, web slider 150 → 450; nothing else changed (checked line by line). Compiles. Kept outside the repo (Şevval's code); the team flashes it. With a 100 % PWM limit, a dead or reversed encoder drives that wheel at full power.
6. **Odometry angle (TI) check by the team:** 5 turns in place showed on average **−100°** (Test 9's angle, `TI` = 184 mm assumed). New `TI` = 184 × (shown total / real total): **173.8 mm** if the turns were to the left, **194.2 mm** if to the right. Direction still to be confirmed.
7. **First try from the ground station app: wheels did not move.** Found: `laptop_drive.py` from C2 was still open (sending `D,0,0` 20× per second with packet numbers above 150 000, so the bridge ignored the app's lower numbers) and the app was open twice. Not re-tested after closing them.

## Test C record table

| Item | Result |
|---|---|
| Round trip in the window, mean / max (ms) | 17 / 19 (40 pings, meturoam; incl. ≤ 17 ms frame wait) |
| Wheel directions correct (W/S/A/D) | not done (motors not connected) |
| SPACE → wheels stopped (s, from video) | not done; without motors: ESP32 `>> DUR` 21 ms after the bridge got X |
| Wi-Fi off → wheels stopped (s, from video) | not done; without motors: bridge watchdog 0.50 s, ESP32 `>> DUR` 21 ms later |
| Ctrl+C on the bridge → stopped (yes/no) | yes, without motors: `S` sent 55 ms after Ctrl+C (twice: 16:42 and 18:06) |
| USB pulled → ESP32 self-stop (s) | not done |
| Floor drive OK (yes/no), notes | not done |

## Next
- Repeat C3–C7 with Test 9 and the motors connected (wheels in the air first). Close every other controller first (`laptop_drive.py`, a second app, the phone page).
- Confirm the turn direction of the 5-turn test, then set `TI` (173.8 or 194.2 mm) and repeat in both directions.
- Rebuild the app (telemetry parser for Test 9) before giving it to the team.
