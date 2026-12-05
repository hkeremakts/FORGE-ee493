#!/usr/bin/env bash
# RAPTOR camera stream. Runs on the Raspberry Pi 4 (Ubuntu 26.04 Server, rpicam-apps).
#
# Pi Camera V2 -> hardware H.264 encoder -> TCP port 8888 -> laptop (ffplay or YOLO demo.py)
#
#   --mode                  full-view sensor mode, picked from the detected sensor (override with MODE=):
#                             imx219 (Camera V2): 1640:1232:10:P (2x2 binned). Its own 640x480 mode is a
#                                                 centre crop (1280x960) and would shrink the view to ~26.5 deg.
#                             ov5647 (Camera V1): 1296:972:10:P (2x2 binned, full sensor, ~53.5 deg wide)
#   --width/--height        the Pi's image processor scales the full view down to 640x480
#   --framerate 30          30 images per second
#   --intra 15              a full picture (keyframe) every 15 frames = 0.5 s, so a glitch heals fast
#   --inline                send the stream header with every keyframe, so the laptop can join any time
#   --bitrate               H.264 target in bits per second (default here 3 Mbit/s)
#   --listen                wait for the laptop to connect before starting
#
# Usage:
#   ./start_stream.sh                          # normal stream
#   ./start_stream.sh --shutter 10000          # blur check: exposure capped at 10 ms (value in microseconds)
#   ./start_stream.sh --metadata exposure.txt --metadata-format txt   # log exposure time of every frame
#   PORT=9000 BITRATE=2000000 ./start_stream.sh                       # other port or bitrate
#   MODE=1296:972:10:P ./start_stream.sh                              # force a sensor mode
#
# When the laptop disconnects, rpicam-vid ends; the loop starts it again. Ctrl+C quits.

PORT="${PORT:-8888}"
BITRATE="${BITRATE:-3000000}"
if [ -z "${MODE}" ]; then
  SENSOR="$(rpicam-hello --list-cameras 2>/dev/null | grep -o -E 'imx219|ov5647|imx355|imx708|imx477' | head -n 1)"
  case "${SENSOR}" in
    imx219) MODE="1640:1232:10:P" ;;
    ov5647) MODE="1296:972:10:P" ;;
    "")     echo "No camera found (rpicam-hello --list-cameras). Check the ribbon cable."; exit 1 ;;
    *)      echo "Sensor ${SENSOR}: no full-view mode known. Run rpicam-hello --list-cameras and set MODE=w:h:10:P"; exit 1 ;;
  esac
  echo "camera sensor: ${SENSOR}, mode ${MODE}"
fi
trap 'echo; echo "stopped"; exit 0' INT TERM

while true; do
  echo "$(date +%T) waiting for the laptop on TCP port ${PORT} ..."
  rpicam-vid -t 0 -n --inline --listen \
    --mode "${MODE}" --width 640 --height 480 --framerate 30 \
    --intra 15 --bitrate "${BITRATE}" "$@" \
    -o "tcp://0.0.0.0:${PORT}"
  echo "$(date +%T) stream ended (laptop disconnected?). Restarting in 1 s, Ctrl+C to quit."
  sleep 1
done
