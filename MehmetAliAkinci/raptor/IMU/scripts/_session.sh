#!/usr/bin/env bash
# Runs inside the tmux session started by record.sh. Not meant to be started by hand.
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"
echo "raptor-imu: recorder starting $(date -Is) in $ROOT"
"$PY" -m acquisition.recorder "$@"
rc=$?
echo "raptor-imu: recorder exited with code $rc at $(date -Is)"
exit $rc
