# wifi_drive

Drive the robot's wheels from a laptop keyboard over Wi-Fi (or the backup Ethernet cable).

```
laptop_drive.py (Windows) --UDP 5005--> pi_bridge.py (Pi 4) --USB serial--> ESP32 (bts7960_test sketch)
```

| File | Runs on | What it does |
|---|---|---|
| `pi_bridge.py` | Raspberry Pi 4 | Receives drive commands, forwards them to the ESP32, sends its rpm lines back. Stops the motors after 0.5 s without a command (watchdog), on emergency stop and on exit |
| `laptop_drive.py` | Windows laptop | Pygame window: W/A/S/D drive, Up/Down speed, SPACE latched emergency stop, R release. Sends the command 20×/s as a heartbeat and shows the round-trip time |

Packet format, safety rules and all options are described at the top of each file (`--help` lists the options).

**How to run:** see [`../TEST_PROCEDURE.md`](../TEST_PROCEDURE.md), Test C.

**Tested so far:** only in simulation (2026-11-30): a fake ESP32 on a virtual serial port. The watchdog stopped the motors 0.48 s after the last packet; old packets were ignored; values above 60 % were capped; X, Ctrl+C and closing the window all sent `S`. Not yet tested on the real Pi and ESP32.
