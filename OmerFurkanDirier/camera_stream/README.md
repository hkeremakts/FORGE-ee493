# camera_stream

Live video from the Pi Camera V2 to a laptop, for Kerem's YOLO model.

```
Pi Camera V2 --CSI--> rpicam-vid (Pi 4 hardware H.264) --TCP 8888--> laptop: ffplay or demo.py
```

| File | Runs on | What it does |
|---|---|---|
| `start_stream.sh` | Raspberry Pi 4 | Starts `rpicam-vid`: full-view sensor mode (picked from the detected sensor: IMX219 1640×1232, OV5647 1296×972; `MODE=` overrides) scaled to 640×480, 30 fps, keyframe every 0.5 s, 3 Mbit/s, waits for one viewer on TCP 8888. Restarts by itself when the viewer disconnects. Extra options are passed on (`--shutter`, `--metadata`) |
| `ms_clock.py` | Windows laptop | Big millisecond clock for measuring the delay: film it with the Pi camera and take screenshots |
| `yolo_fps.py` | Laptop | Live YOLO (same tracking as Kerem's `demo.py`) on the stream, with FPS and inference time on the picture and a summary when you quit |

**How to run:** see [`../TEST_PROCEDURE.md`](../TEST_PROCEDURE.md), Test D.

**Status:** works on the Pi (Ubuntu 26.04, temporary OV5647 camera), tested 2026-12-03: hardware H.264 at about 13 % CPU, 153 ms glass-to-glass over meturoam with ffplay. [Results](../test_results/2026-12-03/RESULTS.md).
