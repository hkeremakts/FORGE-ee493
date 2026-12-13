#!/usr/bin/env bash
# Baseline strapdown INS (stage S1) on the Raspberry Pi (or any Linux PC). Navigation needs only Python 3 + PyYAML;
# covariance propagation needs numpy (--covariance off on a Pi without numpy).
#   ./scripts/ins.sh validate                            check configs/ins/baseline_ins.yaml
#   ./scripts/ins.sh show-config                         configuration, conventions, numpy availability
#   ./scripts/ins.sh replay <recording> [--profile B] [--covariance auto|on|off] [--no-csv]
#   ./scripts/ins.sh benchmark [<recording>] [--samples N] [--no-covariance]    processing time on THIS machine
#   ./scripts/ins.sh live [--duration-s S] [--profile B] [--covariance off] [--udp HOST:PORT]
#        LIVE IS IMPLEMENTED BUT NOT HARDWARE-VALIDATED. It takes the same I2C lock as the raw recorder: stop the
#        recorder first (./scripts/stop.sh). Keep the robot stationary for the 30 s startup window (warm-up 20 min).
#        Ctrl-C stops cleanly. Output: datasets/live_ins/<session>/, live state in run/ins_live.json.
#   ./scripts/ins.sh live-sim                            the same runner against the simulated sensor (no hardware)
#   ./scripts/ins.sh synthetic                           synthetic scenarios (numpy optional)
#   ./scripts/ins.sh test                                INS unit tests (numpy-dependent ones skip on the Pi)
# <recording> is an experiment tag (IMUSTATICV1), an experiment id or a folder.
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"
cmd="${1:-validate}"
shift || true
case "$cmd" in
  validate|show-config|replay|benchmark|synthetic|evaluate)
    exec "$PY" -m algorithms.baseline_ins "$cmd" "$@" ;;
  live)
    exec "$PY" -m algorithms.baseline_ins live "$@" ;;
  live-sim)
    exec "$PY" -m algorithms.baseline_ins live --simulate --profile A --duration-s 45 --tag INSSIM "$@" ;;
  test)
    exec "$PY" -m unittest tests.test_ins_core tests.test_ins_pipeline tests.test_ins_covariance \
      tests.test_ins_synthetic tests.test_ins_replay tests.test_ins_live "$@" ;;
  -h|--help|help)
    sed -n '2,16p' "${BASH_SOURCE[0]}" ;;
  *)
    echo "unknown command: $cmd (see ./scripts/ins.sh help)" >&2
    exit 1 ;;
esac
