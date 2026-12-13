#!/usr/bin/env bash
# NHC-aided error-state INS (stage S3) on the Raspberry Pi (or any Linux PC). Needs numpy (error covariance); the S2
# modes with --mode baseline run without it. NOT deployed or measured on the Pi in this stage.
#   ./scripts/nhc.sh validate                          check the S3 configuration (and the S2/S1 ones it references)
#   ./scripts/nhc.sh show-config [--mode M]            configuration, conventions, numpy availability
#   ./scripts/nhc.sh replay <recording> [--mode nhc|nhc_zupt|nhc_zaru|nhc_zupt_zaru|combined|...] [--no-csv]
#   ./scripts/nhc.sh benchmark [<recording>] [--samples N]   processing time on THIS machine
#   ./scripts/nhc.sh evaluate [--parts P,...] [--skip-benchmark] [--include-long]   S3 evaluation (needs matplotlib)
#   ./scripts/nhc.sh report                            rewrite report.md from summary.json (no recomputation)
#   ./scripts/nhc.sh live [--mode M] [--duration-s S] [--profile B] [--udp HOST:PORT]
#        LIVE IS IMPLEMENTED BUT NOT HARDWARE-VALIDATED. It takes the same I2C lock as the raw recorder: stop the
#        recorder first (./scripts/stop.sh). Keep the robot stationary for the 30 s startup window.
#   ./scripts/nhc.sh live-sim                          the same runner against the simulated sensor (no hardware)
#   ./scripts/nhc.sh test                              S3 unit tests (numpy-dependent ones skip without numpy)
# <recording> is an experiment tag (IMUSTATICV1), an experiment id or a folder.
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"
cmd="${1:-validate}"
shift || true
case "$cmd" in
  validate|show-config|replay|benchmark|evaluate|report|live)
    exec "$PY" -m algorithms.nhc_ins "$cmd" "$@" ;;
  live-sim)
    exec "$PY" -m algorithms.nhc_ins live --simulate --profile A --duration-s 45 --tag INSNHCSIM "$@" ;;
  test)
    exec "$PY" -m unittest tests.test_nhc_ins tests.test_nhc_s32 "$@" ;;
  -h|--help|help)
    sed -n '2,15p' "${BASH_SOURCE[0]}" ;;
  *)
    echo "unknown command: $cmd (see ./scripts/nhc.sh help)" >&2
    exit 1 ;;
esac
