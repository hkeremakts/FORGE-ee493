"""Pictures of the live control page (Chrome or Edge, headless) while scenario T13 runs in Webots.

    python scripts/dashboard_shot.py            # outputs/presentation/11_Simulation_Dashboard.png and every tab in outputs/raw
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_sim  # noqa: E402
from raptor_sim import settings as S  # noqa: E402

PORT = 8196


def browser():
    roots = [os.environ.get(v, '') for v in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA')]
    for tail in ('Google/Chrome/Application/chrome.exe', 'Microsoft/Edge/Application/msedge.exe'):
        for root in roots:
            if (Path(root) / tail).is_file():
                return str(Path(root) / tail)
    found = next(filter(None, map(shutil.which, ('google-chrome', 'chromium', 'chromium-browser', 'msedge'))), None)
    return found or sys.exit('Chrome or Edge is needed for this picture')


def call(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    r = urllib.request.Request(f'http://127.0.0.1:{PORT}{path}', data, {'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(r, timeout=20).read())


def wait(condition, seconds=180):
    end = time.time() + seconds
    while time.time() < end:
        try:
            s = call('/state')
            if s and condition(s):
                return s
        except OSError:
            pass
        time.sleep(.2)
    raise SystemExit('the simulation did not reach the expected state')


def shoot(tab, file):
    subprocess.run([browser(), '--headless=new', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=1.5', '--window-size=1720,1010',
                    '--virtual-time-budget=6000', f'--screenshot={file}', f'http://127.0.0.1:{PORT}/#{tab}'], check=True, timeout=60,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    raw, out = S.SIM / 'outputs' / 'raw', S.SIM / 'outputs' / 'presentation'
    raw.mkdir(parents=True, exist_ok=True), out.mkdir(parents=True, exist_ok=True)
    webots = run_sim.launch('real_test', '--batch', '--mode=realtime', env={'RAPTOR_PORT': str(PORT)}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait(lambda s: s['t'] > .5)
        call('/cmd', {'cmd': 'scenario', 'id': 'T13'})
        call('/cmd', {'cmd': 'speed', 'fast': True})
        wait(lambda s: s['phase'] == 'running')
        call('/cmd', {'cmd': 'speed', 'fast': False})
        wait(lambda s: s['calibration_end'] and s['t'] > s['calibration_end'] + 18)
        shoot(0, out / '11_Simulation_Dashboard.png')
        for tab in range(1, 8):
            call('/cmd', {'cmd': 'pause', 'on': True})
            shoot(tab, raw / f'tab_{tab}.png')
        call('/cmd', {'cmd': 'pause', 'on': False})
    finally:
        webots.kill()


if __name__ == '__main__':
    main()
