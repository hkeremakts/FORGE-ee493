#!/usr/bin/env bash
# State of the running recording, or the result of the last ones. Read-only.
#   ./scripts/status.sh
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"
exec "$PY" -m acquisition.status "$@"
