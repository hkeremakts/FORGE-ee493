#!/usr/bin/env bash
# ZUPT/ZARU error-state INS (stage S2) on the Raspberry Pi (or any Linux PC). The updates need numpy (error
# covariance); --mode baseline runs without it. NOT deployed or measured on the Pi in this stage.
#   ./scripts/zupt.sh validate                         check the S2 configuration and the partitions
#   ./scripts/zupt.sh show-config [--mode M]           configuration, conventions, numpy availability
#   ./scripts/zupt.sh replay <recording> [--mode baseline|zupt|zaru|combined] [--profile B] [--no-csv]
#   ./scripts/zupt.sh detect <recording> [--detector-mode gyro|accel|combined] [--csv FILE]
#   ./scripts/zupt.sh thresholds [--json FILE]         re-derive thresholds (development partition)
#   ./scripts/zupt.sh synthetic [--only 05 16 ...]     labelled synthetic scenarios (simulation)
#   ./scripts/zupt.sh consistency [--runs N]           Monte Carlo NEES/NIS
#   ./scripts/zupt.sh observability                    numerical observability rank
#   ./scripts/zupt.sh benchmark [<recording>] [--samples N]   processing time on THIS machine
#   ./scripts/zupt.sh evaluate [--include-long] [--skip-benchmark]   complete S2 evaluation (needs matplotlib)
#   ./scripts/zupt.sh report                           rewrite report.md from summary.json (no recomputation)
#   ./scripts/zupt.sh live [--mode M] [--duration-s S] [--profile B] [--udp HOST:PORT]
#        LIVE IS IMPLEMENTED BUT NOT HARDWARE-VALIDATED. It takes the same I2C lock as the raw recorder: stop the
#        recorder first (./scripts/stop.sh). Keep the robot stationary for the 30 s startup window.
#        Output: datasets/live_ins/<session>/, live state in run/ins_live.json.
#   ./scripts/zupt.sh live-sim                         the same runner against the simulated sensor (no hardware)
#   ./scripts/zupt.sh test                             S2 unit tests (numpy-dependent ones skip without numpy)
# <recording> is an experiment tag (IMUSTATICV1), an experiment id or a folder.
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"
cmd="${1:-validate}"
shift || true
case "$cmd" in
  validate|show-config|replay|detect|thresholds|synthetic|consistency|observability|benchmark|evaluate|report|live)
    exec "$PY" -m algorithms.zupt_zaru_ins "$cmd" "$@" ;;
  live-sim)
    exec "$PY" -m algorithms.zupt_zaru_ins live --simulate --profile A --duration-s 45 --tag INSAIDEDSIM "$@" ;;
  test)
    exec "$PY" -m unittest tests.test_zupt_zaru_detector tests.test_zupt_zaru_eskf tests.test_zupt_zaru_pipeline \
      tests.test_zupt_zaru_evaluation "$@" ;;
  -h|--help|help)
    sed -n '2,21p' "${BASH_SOURCE[0]}" ;;
  *)
    echo "unknown command: $cmd (see ./scripts/zupt.sh help)" >&2
    exit 1 ;;
esac
