#!/usr/bin/env bash
# Stops the running recording cleanly (SIGTERM). Data recorded so far, summary and checksums are kept.
#   ./scripts/stop.sh
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"
exec "$PY" -m acquisition.status --stop
