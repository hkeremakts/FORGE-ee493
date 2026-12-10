# Live UWB map

See a UWB tag move on an x-y map in a web browser.

```text
 A1  A2  A3  A4          four anchors at known positions
   \  |   |  /           radio ranging
        T2               the tag measures its distance to each anchor, about 5 times a second
        |  USB (serial)
   computer with the tag (Raspberry Pi or PC): parse -> calculate x, y -> web server
        |  network
   web browser: map, anchors, position, setup form
```

## How it works

1. The tag firmware sends one packet per cycle with the distance to each anchor.
2. Each distance is a straight line between two antennas. Knowing the anchor positions and heights, the program finds the x, y whose distances fit best (least squares). It needs at least three anchors.
3. The browser draws the result. If there is no current position it says why, and never shows an old one as current.

## Choose how to run it

| you have | use |
|---|---|
| only a computer | [A. Demo](#a-demo-no-hardware) |
| the tag on your computer's USB port | [B. Own computer](#b-tag-on-your-own-computer) |
| the team's Raspberry Pi with the tag | [C. Raspberry Pi](#c-tag-on-the-raspberry-pi) |

### One-time setup (A, B and C)

Install [Python](https://www.python.org/downloads/) 3.9 or newer and Git, then:

```powershell
git clone https://github.com/hkeremakts/FORGE-ee493.git
cd FORGE-ee493/MehmetAliAkinci/raptor/UWB
python -m pip install -r requirements.txt
```

On Linux or macOS use `python3`. All commands below run from this `UWB` folder.

### A. Demo, no hardware

```powershell
python uwb_cli.py map demo
```

Open <http://127.0.0.1:8080>. A synthetic tag drives around invented anchors. Add `--faults` to see lost anchors and lost data. **Ctrl+C** stops it.

### B. Tag on your own computer

The board must run the RAPTOR tag firmware; the anchors only need power.

```powershell
python uwb_cli.py map live --serial COM5
```

Use the port shown in Windows Device Manager under *Ports*; on Linux it is usually `/dev/ttyACM0`. Open <http://127.0.0.1:8080>, press **Arena and anchors**, enter your measurements and **Save**. They are written to `config/arena_live.yaml` on your computer.

### C. Tag on the Raspberry Pi

If someone has already started it, you only need to be on the team's Tailscale network and open <http://100.67.246.121:8080>.

To start it yourself (Windows) you also need an SSH key that the Pi accepts; ask Mehmet Ali.

```powershell
.\live_map.ps1                                   # key in $HOME\.ssh\raptor_logger
.\live_map.ps1 -Key $HOME\.ssh\<your_key>        # or your own key
```

Open <http://100.67.246.121:8080>. **Ctrl+C** in PowerShell stops the map on the Pi. If Windows refuses to run the script: `powershell -ExecutionPolicy Bypass -File .\live_map.ps1`

Directly on the Pi, without copying anything:

```bash
cd ~/raptor/uwb_cal
python3 uwb_cli.py map live --host 100.67.246.121
```

The page has no password, so it is served only on the Pi's Tailscale address. Do not use `--host 0.0.0.0` on the campus network.

## Enter your arena

1. Mark a (0, 0) point on the floor and decide which way +x and +y go.
2. Measure every anchor's x and y from that point, and the height z of its antenna above the floor.
3. Measure the height of the tag antenna (**Tag z**).
4. Press **Arena and anchors** on the page, type the values in **cm**, and **Save**. The map uses them at once.

Leave all three boxes of an anchor empty if it is not measured. **Place** and a click on the map give a rough x, y only.

Where the values are kept:

- A live map writes them to its arena file. `live_map.ps1` copies the Pi's file back into `config/arena_live.yaml` on your PC when the map stops, or at the next start.
- You can also edit that file by hand and restart. If it was changed both on the PC and on the page, the PC file is used and the page's version is kept as `arena_live.yaml.from_pi`.
- Saving from the page rewrites the comments of the file.
- Demo and replay apply the values without writing any file.
- Anyone who can open the page can change them.

## The arena file

All lengths are in cm, and every x and y is measured from the same (0, 0) point.

```text
        y = +500  +-----------------------------+
                  |                             |
                  |             +y              |
                  |              ^              |
                  |              |              |     seen from above
           y = 0  |            (0,0)--> +x      |     z = height above the floor
                  |               A1            |
                  |           (+30, -86)        |
                  |                             |
        y = -400  +-----------------------------+
              x = -300         x = 0        x = +300
                  ^
                  origin: [-300, -400]   width: 600 (along x)   height: 900 (along y)
```

| field | meaning |
|---|---|
| `origin` | lower-left corner: smallest x, smallest y |
| `width`, `height` | arena size along x and along y |
| `anchors: 1: {x, y, z}` | antenna position, and its height above the floor |
| `TODO` | not measured yet. The anchor's range is shown, but it is never used for a position. |
| `enabled: false` | add this inside an anchor's braces to leave the anchor out |
| `tag_z` | height of T2's antenna. **Measure it**; the 0 in the file is not a measurement. |
| `range_method` | `raw` or `calibrated` |

A position needs three measured anchors; a fourth makes it more reliable. A1 is near the middle of the arena, so avoid placing two other anchors on one straight line with it. `python uwb_cli.py map check` tests the file without starting the map.

## On the screen

- **Green FIX:** four or more anchors that agree. **Amber DEGRADED:** only three anchors, or the ranges disagree. **Red:** there is no current position, and the x and y numbers go blank. A dashed ring marks where the tag *was*.
- **Anchors:** green square = answering, red cross = timeout, hollow = no fresh data, amber = answering but not usable.
- **Residual** is how well the ranges agree with the calculated position. It is not the position error.
- **Calibrated ranges** corrects only the anchors that have a model, today just A1, and that can make x and y worse. The "Used" column shows which ranges are corrected.
- **Smooth the marker** changes the drawing only. The numbers and the saved data stay unsmoothed.

## Replay a recording

```powershell
python uwb_cli.py map replay logs/live_map/map_20261207_234508       # a saved session
python uwb_cli.py map replay tests/uwb_single_distance/<name>.log    # any recorded log
```

Recordings are not in Git, so replay needs your own or a copied one.

## Saved sessions

Each live run is saved under `logs/live_map/` (on the Pi: `~/raptor/uwb_cal/logs/live_map/map_<date>_<time>/`): `raw.log` (serial data), `fixes.jsonl` (every fix), `arena.yaml` (the arena file used) and `session.json` (summary). Expect about 35 MB per hour. To copy one to the PC:

```powershell
mkdir -Force logs\live_map
scp -r -i $HOME\.ssh\raptor_logger raptor@100.67.246.121:raptor/uwb_cal/logs/live_map/map_20261207_234508 logs/live_map/
```

## Troubleshooting

| what you see | what to do |
|---|---|
| `python` is not recognised | Reinstall Python with *Add to PATH* ticked, or use `py` instead. |
| `YAML config needs PyYAML` | Run the `pip install` line of the one-time setup. |
| `needs fixing` or `ERROR` before it starts | Correct the arena file as the message says. |
| The page does not open | Check that Tailscale is connected on the PC and that PowerShell still shows the map running. |
| `Address already in use` | A map is still running: `.\live_map.ps1 -Stop` |
| NO FIX, `1 usable anchor` | Power the other anchors, or replace their TODO. |
| All anchors SYNC LOST | The tag needs A1 or A2 to be powered. |
| `shorter than its height` | That anchor's z or `tag_z` is wrong. |
| DEGRADED, the ranges disagree | An anchor position is wrong, or something blocks the signal. Look for the largest residual. |
| TAG DISCONNECTED | Check T2's USB cable, and that no other program is using the port. |
| STALE | The tag stopped sending. Check its power. |
| CONNECTION LOST | The Pi or the network is gone. The page reconnects by itself. |

## Files

| file | role |
|---|---|
| `uwb_cli.py` | entry point: `map demo`, `live`, `replay`, `check` |
| `live_map.ps1` | copies the code to the Pi and runs it there |
| `config/arena_live.yaml` | your arena |
| `communication/` | reads and checks the tag's packets |
| `ranging/` | optional [range calibration](../ranging/README.md) |
| `localization/` | calculates x, y |
| `livemap/` | web server, page and setup form |

## Adding IMU, odometry or fusion later

```text
source (packets)  ->  estimator (position)  ->  state message  ->  page
sources.py            uwb.py                    state.py           index.html
```

The page knows only the messages documented in [state.py](state.py). It draws each `pose` message under its `source` name, so a new estimator has to call `hub.publish(pose_message('fused', t, 'FIX', x, y, heading))` and the page needs no change. If a source called `fused` exists, the large numbers follow it.

## What has been verified

- **On the Pi, 2026-12-07:** T2 with A1 powered; A2–A4 timed out. 5.0 updates per second, about 14% of one CPU core. With one anchor it can only show NO FIX. Later that evening, with all four anchors entered on the page, the local session `logs/live_map/map_20261208_003406` (not in Git; 21:34–22:25 UTC, 15,524 records at 5.0 per second) produced four-anchor positions: 12,341 FIX, 1,089 DEGRADED and 136 NO_FIX records with the final arena values (from 21:40:39 UTC). The positions were not compared with an independent reference, so their accuracy is not verified.
- **Setup form, 2026-12-08:** tested with synthetic data in a Linux browser; not yet run on the Pi, and the new copy-back step of `live_map.ps1` has not been executed.
- **Synthetic data only:** known positions in all four quadrants, and every failure state on the page.
- **Not tested:** position accuracy with real anchors, and more than one anchor at a time.
