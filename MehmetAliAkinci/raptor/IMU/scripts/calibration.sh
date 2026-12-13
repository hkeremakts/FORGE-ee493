#!/usr/bin/env bash
# IMU calibration on the Raspberry Pi (or any Linux/macOS PC). Reads recordings only; never opens the sensor, so it
# can run while the recorder is active. Runtime commands need only Python 3 + PyYAML (no numpy).
#   ./scripts/calibration.sh profiles                  profiles A (raw baseline), B (validated default), C (experimental)
#   ./scripts/calibration.sh validate                  check profiles, mounting and noise configuration
#   ./scripts/calibration.sh show [B|C --allow-experimental]
#   ./scripts/calibration.sh startup-check <recording> [--profile B] [--offset-s S] [--json]
#                                                      exit 2: startup window rejected (motion / insufficient data)
#   ./scripts/calibration.sh compare <recording>       raw vs calibrated statistics, nothing written
#   ./scripts/calibration.sh replay <recording> [--profile C --allow-experimental] [--mounting assumed_identity]
#   ./scripts/calibration.sh noise                     noise model summary
#   ./scripts/calibration.sh study                     full study (PC with requirements-analysis.txt)
#   ./scripts/calibration.sh test                      all IMU unit tests (numpy-dependent ones skip on the Pi)
# <recording> is an experiment tag (IMUSTATICV1), an experiment id or a folder.
# Startup check on the Pi after a short stationary recording:
#   ./scripts/record.sh --seconds 60 --tag STARTUPCHK01 --mounting "<how it is mounted>" --notes "stationary"
#   ./scripts/calibration.sh startup-check STARTUPCHK01
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"
cmd="${1:-validate}"
shift || true
case "$cmd" in
  profiles|validate|show|startup-check|compare|replay|noise)
    exec "$PY" -m calibration "$cmd" "$@" ;;
  study)
    exec "$PY" -m analysis.calibration_study all "$@" ;;
  test)
    exec "$PY" -m unittest discover -s tests -t . "$@" ;;
  regression)
    exec "$PY" -m unittest tests.test_calibration_regression -v "$@" ;;
  -h|--help|help)
    sed -n '2,18p' "${BASH_SOURCE[0]}" ;;
  *)
    echo "unknown command: $cmd (see ./scripts/calibration.sh help)" >&2
    exit 1 ;;
esac
