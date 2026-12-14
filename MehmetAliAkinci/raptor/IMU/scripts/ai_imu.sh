#!/usr/bin/env bash
# AI-IMU dead reckoning (stage S5) on the Raspberry Pi (or any Linux PC). The run-time path needs numpy only (upstream
# NUMPYIEKF from third_party/ai-imu-dr + the numpy causal network); training and evaluation need torch / matplotlib
# and run on the PC. NOT deployed or measured on the Pi in this stage. The Pi needs the upstream clone (pinned commit,
# algorithms/ai_imu/upstream.py) and, for --mode learned, the model bundle directory (weights are not in Git).
#   ./scripts/ai_imu.sh validate                       check the S5 configuration (and the S1 one it references)
#   ./scripts/ai_imu.sh show-config [--mode fixed|learned]
#   ./scripts/ai_imu.sh model-info [--model DIR]       model card, checksum and run-time compatibility
#   ./scripts/ai_imu.sh replay <recording> [--mode fixed|learned] [--no-csv]
#   ./scripts/ai_imu.sh benchmark [<recording>] [--samples N]   processing time on THIS machine
#   ./scripts/ai_imu.sh live [--mode M] [--duration-s S] [--profile B] [--udp HOST:PORT]
#        LIVE IS IMPLEMENTED BUT NOT HARDWARE-VALIDATED. It takes the same I2C lock as the raw recorder: stop the
#        recorder first (./scripts/stop.sh). Keep the robot stationary for the 30 s startup window.
#   ./scripts/ai_imu.sh live-sim                       the same runner against the simulated sensor (no hardware)
#   ./scripts/ai_imu.sh test                           S5 unit tests (torch tests skip without torch)
# <recording> is an experiment tag (IMUSTATICV1), an experiment id or a folder.
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"
cmd="${1:-validate}"
shift || true
case "$cmd" in
  validate|show-config|model-info|replay|benchmark|live)
    exec "$PY" -m algorithms.ai_imu "$cmd" "$@" ;;
  live-sim)
    exec "$PY" -m algorithms.ai_imu live --simulate --profile A --duration-s 45 --tag INSAIIMUSIM "$@" ;;
  test)
    exec "$PY" -m unittest tests.test_ai_imu "$@" ;;
  -h|--help|help)
    sed -n '2,16p' "${BASH_SOURCE[0]}" ;;
  *)
    echo "unknown command: $cmd (see ./scripts/ai_imu.sh help)" >&2
    exit 1 ;;
esac
