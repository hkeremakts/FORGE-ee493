# camera_stream

Live video from the Pi Camera V2 to a laptop, for Kerem's YOLO model.

```
Pi Camera V2 --CSI--> rpicam-vid (Pi 4 hardware H.264) --TCP 8888--> laptop: ffplay or demo.py
```

| File | Runs on | What it does |
|---|---|---|
| `start_stream.sh` | Raspberry Pi 4 | Starts `rpicam-vid`: full-view sensor mode (1640×1232) scaled to 640×480, 30 fps, keyframe every 0.5 s, 3 Mbit/s, waits for one viewer on TCP 8888. Restarts by itself when the viewer disconnects. Extra options are passed on (`--shutter`, `--metadata`) |
| `ms_clock.py` | Windows laptop | Big millisecond clock for measuring the delay: film it with the Pi camera and take screenshots |

**How to run:** see [`../TEST_PROCEDURE.md`](../TEST_PROCEDURE.md), Test D.

**Status:** not yet run on the Pi. Camera support on Ubuntu 26.04 Server is the main thing to prove (Test D1–D2).
