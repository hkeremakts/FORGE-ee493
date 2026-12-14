# wifi_drive

Drive the robot's wheels from a laptop keyboard over Wi-Fi (or the backup Ethernet cable).

```
laptop_drive.py (Windows) --UDP 5005--> pi_bridge.py (Pi 4) --USB serial--> ESP32 (motor team's sketch)
```

| File | Runs on | What it does |
|---|---|---|
| `pi_bridge.py` | Raspberry Pi 4 | Receives drive commands, forwards them to the ESP32, sends its lines back. Stops the motors after 0.5 s without a command (watchdog), on emergency stop and on exit |
| `laptop_drive.py` | Windows laptop | Pygame window: W/A/S/D drive, Up/Down speed, SPACE latched emergency stop, R release. Sends the command 20×/s as a heartbeat and shows the round-trip time |

Packet format, safety rules and all options are described at the top of each file (`--help` lists the options).

**ESP32 program (`pi_bridge.py --esp`, since 2026-12-14):**
- `rpm` (default): the motor team's **Test 9** (`test9_odometri.ino`): `I/G <rpm>` forward/back, `L/R <h>` spin in place, `S`. The laptop's percent becomes rpm × 4.5 (`--rpm-per-pct`): 30 % = 135 rpm, 100 % = 450 rpm. No curve command: W+A / W+D drive straight.
- `rpm-curve`: the version before Test 9 (`L/R` = forward curve).
- `pct`: Şevval's first `bts7960_test` sketch (`L/R/B <percent>`).
- `laptop_drive.py --max` (default 60 %) still limits what the window sends; `--max 100` for the full 450 rpm.
- **Start ramp** (`--ramp`, default 1.5 s from 0 to 100 %, `0` = off; 2026-12-14): the wheels spun on the floor at sudden
  starts. Starting, speeding up and direction changes now rise in steps (new value at most every 50 ms); a direction
  change ramps down to 0 first. Stops, slowing down, E-STOP, watchdog and exit stay immediate (a stop ramp may come later).
- Do not run `laptop_drive.py` and the ground station app at the same time: the bridge follows only one of them.

**How to run:** see [`../TEST_PROCEDURE.md`](../TEST_PROCEDURE.md), Test C. On the Pi, give the ESP32 port and run it inside tmux (Wi-Fi tests drop SSH):
```bash
tmux new -s testC
python3 ~/wifi_drive/pi_bridge.py --port /dev/serial/by-id/usb-Silicon_Labs_CP2102_USB_to_UART_Bridge_Controller_0001-if00-port0
```

**Tested:**
- 2026-11-30, simulation (fake ESP32): watchdog stopped the motors 0.48 s after the last packet; old packets ignored; values above 60 % capped; X, Ctrl+C and closing the window all sent `S`.
- 2026-12-14, real Pi + ESP32, **motors not connected** ([results](../test_results/2026-12-14/RESULTS.md)): over meturoam, window round trip 17 ms mean / 19 ms max; watchdog and emergency stop reached the ESP32 (`>> DUR`) 21 ms after the bridge acted; Ctrl+C sent `S` within 55 ms. Wheel tests (C3–C7) still to do.
