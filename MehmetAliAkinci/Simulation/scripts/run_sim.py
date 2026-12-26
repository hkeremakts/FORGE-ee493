"""Start the RAPTOR simulation and its Turkish control page.

    python scripts/run_sim.py                          real test area, control page on http://127.0.0.1:8095/
    python scripts/run_sim.py --arena mission_10x10    10 x 10 m arena
    python scripts/run_sim.py --baseline               the earlier simulation (baseline/), unchanged
Environment: WEBOTS_HOME (optional), RAPTOR_PORT, RAPTOR_SEED.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from raptor_sim import settings as S  # noqa: E402


def find_webots():
    home = os.environ.get('WEBOTS_HOME')
    names = [Path(home) / p for p in ('msys64/mingw64/bin/webots.exe', 'webots')] if home else []
    if os.name == 'nt':
        names += [Path(os.environ.get(v, '')) / 'Webots/msys64/mingw64/bin/webots.exe' for v in ('ProgramFiles', 'LOCALAPPDATA')]
        names += [Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs/Webots/msys64/mingw64/bin/webots.exe']
    names += [Path('/usr/local/webots/webots'), Path('/snap/bin/webots'), Path('/Applications/Webots.app/Contents/MacOS/webots')]
    for name in names:
        if name.is_file():
            return str(name)
    found = shutil.which('webots')
    if found:
        return found
    raise SystemExit('Webots not found. Install Webots R2025a or set WEBOTS_HOME.')


def launch(arena, *extra, env=None, **kw):
    port = os.environ.get('RAPTOR_WEBOTS_PORT', '12421')
    # Webots starts "python": put this interpreter first on PATH, so both processes have the same packages.
    env = {**os.environ, **(env or {})}
    env['PATH'] = str(Path(sys.executable).parent) + os.pathsep + env['PATH']
    env['PYTHONIOENCODING'] = 'utf-8'
    return subprocess.Popen([find_webots(), f'--port={port}', '--stdout', '--stderr', *extra, str(S.world_path(arena))], cwd=ROOT, env=env, **kw)


def run_task(task, arena=S.DEFAULT_ARENA, log=None, timeout=600, seed=42, rendering=False):
    """Headless batch run of scripts/webots_tasks.py. Returns (exit code, console text)."""
    p = launch(arena, '--batch', '--mode=fast', '--minimize', *([] if rendering else ['--no-rendering']), env={'RAPTOR_TASK': json.dumps(task), 'RAPTOR_SEED': str(seed)},
               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    lines, watchdog = [], threading.Timer(timeout, p.kill)
    watchdog.start()
    for raw in p.stdout:
        lines.append(raw.decode('utf-8', 'replace'))
        if "'raptor_node' controller exited with status" in lines[-1] or "'raptor_node' controller crashed" in lines[-1]:
            p.kill()                                     # it could not reach simulationQuit
    code = p.wait()
    if not watchdog.is_alive():
        lines.append('TIMEOUT\n')
    watchdog.cancel()
    text = ''.join(lines)
    if log:
        Path(log).write_text(text, encoding='utf-8')
    return code, text


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--arena', choices=S.ARENAS, default=S.DEFAULT_ARENA)
    p.add_argument('--port', type=int, default=int(os.environ.get('RAPTOR_PORT', 8095)))
    p.add_argument('--no-browser', action='store_true')
    p.add_argument('--baseline', action='store_true')
    a = p.parse_args()
    if a.baseline:
        return subprocess.call([sys.executable, str(ROOT / 'baseline' / 'scripts' / 'run_sim.py')])
    url = f'http://127.0.0.1:{a.port}/'
    webots = launch(a.arena, '--mode=realtime', env={'RAPTOR_PORT': str(a.port)})

    def open_page():
        for _ in range(120):
            try:
                urllib.request.urlopen(url, timeout=1).close()
                return webbrowser.open(url)
            except OSError:
                time.sleep(0.5)
    if not a.no_browser:
        threading.Thread(target=open_page, daemon=True).start()
    print('Kontrol paneli:', url)
    return webots.wait()


if __name__ == '__main__':
    sys.exit(main())
