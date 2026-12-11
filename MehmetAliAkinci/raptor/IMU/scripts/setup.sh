#!/usr/bin/env bash
# One-time set-up on the Raspberry Pi; safe to repeat. Never touches datasets/ or results/.
#   ./scripts/setup.sh            install missing apt packages, create .venv, check imports and folders
#   ./scripts/setup.sh --test     also run the software tests
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"

missing=()
command -v tmux >/dev/null || missing+=(tmux)
command -v i2cdetect >/dev/null || missing+=(i2c-tools)
python3 -c "import smbus" 2>/dev/null || missing+=(python3-smbus)
python3 -c "import yaml" 2>/dev/null || missing+=(python3-yaml)
if ((${#missing[@]})); then
    echo "Installing missing packages: ${missing[*]}"
    sudo apt-get update
    sudo apt-get install -y "${missing[@]}"
else
    echo "apt packages present: tmux i2c-tools python3-smbus python3-yaml"
fi
if ! id -nG | grep -qw i2c; then
    echo "WARNING: user $USER is not in group i2c (sudo usermod -aG i2c $USER, then log in again)"
fi

# Virtual environment on top of the system packages (python3-smbus is only available from apt).
if [ ! -x .venv/bin/python ]; then
    if ! python3 -m venv --system-site-packages .venv >/dev/null 2>&1; then
        rm -rf .venv
        python3 -m venv --system-site-packages --without-pip .venv
    fi
    echo "created .venv ($(.venv/bin/python --version))"
fi
if ! .venv/bin/python -c "import yaml" 2>/dev/null; then
    .venv/bin/python -m pip install -r requirements.txt
fi
.venv/bin/python -c "import smbus, yaml, sys; print('imports ok: smbus, yaml; python', sys.version.split()[0])"

mkdir -p datasets/raw/static datasets/raw/calibration datasets/raw/dynamic datasets/processed results run
chmod +x scripts/*.sh
echo "folders ok: datasets/raw/{static,calibration,dynamic}, results, run"

if [ "${1:-}" = "--test" ]; then
    .venv/bin/python -m unittest discover -s tests -t . 2>&1 | tail -n 5
fi
echo "setup done in $ROOT"
