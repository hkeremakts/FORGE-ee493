#!/usr/bin/env bash
# Checks before a recording; does not write to the sensor unless --live-test S is given.
#   ./scripts/preflight.sh                       # for a 5 h recording
#   ./scripts/preflight.sh --duration-s 300 --live-test 3
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"
exec "$PY" -m acquisition.preflight --need-tmux "$@"
