# Live UWB map

Shows T2 moving on an x-y map in your PC's browser. The Pi reads the tag, calculates the position and serves the page.

## Run it

1. Edit [config/arena_live.yaml](../config/arena_live.yaml) on the PC and save.
2. In PowerShell:
   ```powershell
   cd C:\Users\memoa\FORGE-ee493\MehmetAliAkinci\raptor\UWB
   .\live_map.ps1
   ```
3. Open <http://100.67.246.121:8080>. **Ctrl+C** in PowerShell stops the map on the Pi.

After another edit, press Ctrl+C and run the script again. It copies the code and your arena file to `~/raptor/uwb_cal` each time, replacing the arena file there.

If Windows refuses to run the script: `powershell -ExecutionPolicy Bypass -File .\live_map.ps1`

Directly on the Pi, without copying anything:

```bash
cd ~/raptor/uwb_cal
python3 uwb_cli.py map live --host 100.67.246.121
```

The page has no password, so it is served only on the Pi's Tailscale address. Do not use `--host 0.0.0.0` on the campus network.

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

## Without hardware

```powershell
python uwb_cli.py map demo --faults                                  # synthetic tag, with staged failures
python uwb_cli.py map replay logs/live_map/map_20261207_234508       # a saved session
python uwb_cli.py map replay tests/uwb_single_distance/<name>.log    # any recorded log
```

Open <http://127.0.0.1:8080>. The demo uses invented anchors (`config/arena_demo.yaml`), which the live map refuses.

## Saved sessions

Each live run is saved on the Pi in `~/raptor/uwb_cal/logs/live_map/map_<date>_<time>/`: `raw.log` (serial data), `fixes.jsonl` (every fix), `arena.yaml` (the arena file used) and `session.json` (summary). Expect about 35 MB per hour. To copy one to the PC:

```powershell
mkdir -Force logs\live_map
scp -r -i $HOME\.ssh\raptor_logger raptor@100.67.246.121:raptor/uwb_cal/logs/live_map/map_20261207_234508 logs/live_map/
```

## Troubleshooting

| what you see | what to do |
|---|---|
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

## Adding IMU, odometry or fusion later

```text
source (packets)  ->  estimator (position)  ->  state message  ->  page
sources.py            uwb.py                    state.py           index.html
```

The page knows only the messages documented in [state.py](state.py). It draws each `pose` message under its `source` name, so a new estimator has to call `hub.publish(pose_message('fused', t, 'FIX', x, y, heading))` and the page needs no change. If a source called `fused` exists, the large numbers follow it.

## What has been verified

- **On the Pi, 2026-12-07:** T2 with A1 powered; A2–A4 timed out. 5.0 updates per second, about 14% of one CPU core. With one anchor it can only show NO FIX, so **no real position has been shown yet**.
- **Synthetic data only:** known positions in all four quadrants, and every failure state on the page.
- **Not tested:** position accuracy with real anchors, and more than one anchor at a time.
