#!/usr/bin/env bash
# Starts a long raw IMU recording that runs on the Pi by itself (tmux session "raptor-imu"): closing the
# SSH connection or switching the PC off does not stop it. It ends by itself after the given duration.
#
#   ./scripts/record.sh --hours 5
#   ./scripts/record.sh --hours 5 --mounting "flat on the lab table, z up, x to the window"
#   ./scripts/record.sh --hours 5 --start-condition cold --sensor-power-on boot     (see README: cold start)
#   ./scripts/record.sh --minutes 5 --tag SMOKE
#
# Duration: --hours H, --minutes M, --seconds S (added together).
# Passed to the recorder: --tag TAG (default ALLAN), --start-condition unknown|warm|cold,
#   --sensor-power-on ISO-time|boot, --unpowered-before-min N, --mounting TEXT, --notes TEXT,
#   --sensor-label LABEL, --config FILE.
# --foreground   run in this terminal instead of tmux (tests; stops when the terminal closes)
# Status: ./scripts/status.sh     Stop early: ./scripts/stop.sh
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"

hours=0; minutes=0; seconds=0; foreground=0; config_args=(); pass=()
while [ $# -gt 0 ]; do
    case "$1" in
        --hours) hours="$2"; shift 2 ;;
        --minutes) minutes="$2"; shift 2 ;;
        --seconds) seconds="$2"; shift 2 ;;
        --foreground) foreground=1; shift ;;
        --config) config_args=(--config "$2"); pass+=("$1" "$2"); shift 2 ;;
        --tag|--start-condition|--sensor-power-on|--unpowered-before-min|--mounting|--notes|--sensor-label)
            [ $# -ge 2 ] || { echo "missing value for $1"; exit 3; }
            pass+=("$1" "$2"); shift 2 ;;
        -h|--help) sed -n '2,19p' "$0"; exit 0 ;;
        *) echo "unknown option: $1 (see ./scripts/record.sh --help)"; exit 3 ;;
    esac
done

duration=$("$PY" - "$hours" "$minutes" "$seconds" <<'PYEOF'
import sys
try:
    h, m, s = (float(x) for x in sys.argv[1:4])
except ValueError:
    print("bad"); sys.exit()
d = h * 3600 + m * 60 + s
print(f"{d:g}" if d > 0 else "bad")
PYEOF
)
if [ "$duration" = "bad" ]; then
    echo "give the duration, for example --hours 5 (or --minutes / --seconds)"; exit 3
fi

if command -v tmux >/dev/null && tmux has-session -t "$SESSION" 2>/dev/null; then
    echo "A tmux session '$SESSION' already exists: a recording is running or was left open."
    echo "Check with ./scripts/status.sh (attach: tmux attach -t $SESSION)."; exit 1
fi

echo "== preflight for ${duration} s =="
if ! "$PY" -m acquisition.preflight --duration-s "$duration" --need-tmux "${config_args[@]}"; then
    echo "Not started: fix the FAIL lines above."; exit 1
fi

if [ "$foreground" = 1 ]; then
    echo "== recording in the foreground (Ctrl+C stops cleanly) =="
    exec "$PY" -m acquisition.recorder --duration-s "$duration" "${pass[@]}"
fi

mkdir -p run
launch=$(date +%s)
inner="bash scripts/_session.sh $(printf '%q ' --duration-s "$duration" "${pass[@]}")"
TMUX= tmux new-session -d -s "$SESSION" -x 200 -y 50 -c "$ROOT" "$inner"
tmux pipe-pane -t "$SESSION" -o "cat >> $(printf '%q' "$ROOT/run/console.log")" 2>/dev/null || true

echo "== waiting for the first samples =="
for _ in $(seq 1 40); do
    sleep 0.5
    state=$("$PY" - "$launch" <<'PYEOF'
import json, os, sys
launch = float(sys.argv[1])
try:
    with open("run/current.json") as f:
        d = json.load(f)
    if os.path.getmtime("run/current.json") >= launch and d.get("samples", 0) > 0:
        print("ok")
        sys.exit()
except (OSError, ValueError):
    pass
for name in ("run/last.json", "run/refused.json"):
    try:
        if os.path.getmtime(name) >= launch:
            print("ended")
            sys.exit()
    except OSError:
        pass
print("wait")
PYEOF
)
    [ "$state" = "wait" ] || break
    tmux has-session -t "$SESSION" 2>/dev/null || { state="ended"; break; }
done

if [ "$state" = "ok" ]; then
    "$PY" - "$duration" <<'PYEOF'
import json, sys
from datetime import datetime, timedelta
d = json.load(open("run/current.json"))
end = datetime.now().astimezone() + timedelta(seconds=float(sys.argv[1]) - d["elapsed_s"])
print(f"RECORDING STARTED: {d['experiment_id']}")
print(f"  folder:   {d['dir']}")
print(f"  ends at:  {end:%Y-%m-%d %H:%M:%S %Z} (by itself)")
print(f"  samples so far: {d['samples']}, rate {d.get('rate_recent_hz') or '-'} Hz")
PYEOF
    echo "You can now close the SSH connection and switch the PC off."
    echo "  status: cd ~/raptor/IMU && ./scripts/status.sh"
    echo "  stop:   cd ~/raptor/IMU && ./scripts/stop.sh"
    echo "  watch:  tmux attach -t $SESSION   (leave with Ctrl-b then d; Ctrl+C there stops the recording)"
    exit 0
fi
echo "THE RECORDING DID NOT START."
for f in run/refused.json run/last.json; do
    [ -f "$f" ] && [ "$(stat -c %Y "$f")" -ge "$launch" ] && { echo "--- $f ---"; cat "$f"; }
done
[ -f run/console.log ] && { echo "--- end of run/console.log ---"; tail -n 25 run/console.log; }
exit 1
