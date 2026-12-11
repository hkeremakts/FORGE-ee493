#!/usr/bin/env bash
# Hardware check: identity, register read-back, FIFO capacity/overflow, live data. Writes a report only.
#   ./scripts/hw_check.sh --seconds 5
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"
exec "$PY" -m acquisition.hw_check "$@"
