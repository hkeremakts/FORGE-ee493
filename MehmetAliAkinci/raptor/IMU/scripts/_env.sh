# Sourced by the other scripts: IMU folder, Python of the virtual environment, tmux session name.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
if [ -x "$ROOT/.venv/bin/python" ]; then PY="$ROOT/.venv/bin/python"; else PY="$(command -v python3)"; fi
SESSION=raptor-imu
export PYTHONDONTWRITEBYTECODE=1
