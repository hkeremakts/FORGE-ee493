"""Cross-platform launcher for the RAPTOR baseline world (port of the original run_sim.sh).

Usage: python scripts/run_sim.py [extra Webots arguments]
Starts Webots in batch/fast mode exactly like the original launcher. Environment:
  WEBOTS_HOME          Webots installation folder (optional; auto-detected otherwise)
  RAPTOR_WEBOTS_PORT   Webots port (default 12420)
  RAPTOR_LOG_DIR       run output folder (default <Simulation>/logs/latest)
  RAPTOR_DURATION, RAPTOR_COLLISION are read by the controllers, unchanged.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORLD = ROOT / 'worlds' / 'raptor_arena.wbt'


def find_webots():
    home = os.environ.get('WEBOTS_HOME')
    candidates = []
    if home:
        home = Path(home)
        candidates += [home / 'msys64' / 'mingw64' / 'bin' / 'webots.exe',  # Windows
                       home / 'webots',                                     # Linux
                       home / 'Contents' / 'MacOS' / 'webots']              # macOS
    found = shutil.which('webots')
    if found:
        candidates.append(Path(found))
    candidates += [Path(r'C:\Program Files\Webots\msys64\mingw64\bin\webots.exe'),
                   Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'Webots' / 'msys64' / 'mingw64' / 'bin' / 'webots.exe',
                   Path('/usr/local/webots/webots'), Path('/usr/bin/webots'), Path('/snap/bin/webots'),
                   Path('/Applications/Webots.app/Contents/MacOS/webots')]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SystemExit('Webots not found. Set WEBOTS_HOME to the Webots installation folder.')


def main(extra):
    env = dict(os.environ)
    log_dir = Path(env.get('RAPTOR_LOG_DIR', ROOT / 'logs' / 'latest')).resolve()
    log_dir.mkdir(parents=True, exist_ok=True)
    env['RAPTOR_LOG_DIR'] = str(log_dir)
    command = [str(find_webots()), '--port=' + env.get('RAPTOR_WEBOTS_PORT', '12420'),
               '--batch', '--mode=fast', '--stdout', '--stderr', str(WORLD), *extra]
    return subprocess.call(command, cwd=ROOT, env=env)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
