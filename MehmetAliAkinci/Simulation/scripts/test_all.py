"""Run every simulation test. Exit status 0 only if all of them passed.

    python scripts/test_all.py            platform unit tests, Webots tests, baseline tests
    python scripts/test_all.py --quick    without Webots
"""
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEPS = [('platform', [sys.executable, '-m', 'unittest', '-v', 'tests/test_platform.py']),
         ('webots', [sys.executable, '-m', 'unittest', '-v', 'tests/test_webots.py']),
         ('baseline', [sys.executable, 'baseline/scripts/test_all.py'])]


def main():
    log = ROOT / 'logs' / time.strftime('tests-%Y%m%d_%H%M%S')
    log.mkdir(parents=True)
    env = {**os.environ, 'RAPTOR_TEST_LOG_DIR': str(log), 'PYTHONIOENCODING': 'utf-8'}
    failed = []
    for name, command in STEPS[:1] if '--quick' in sys.argv else STEPS:
        started = time.time()
        step_env = {k: v for k, v in env.items() if name != 'baseline' or k != 'RAPTOR_TEST_LOG_DIR'}
        with open(log / f'{name}.txt', 'w', encoding='utf-8') as out:
            code = subprocess.call(command, cwd=ROOT, env=step_env, stdout=out, stderr=subprocess.STDOUT)
        print(f'{name}: {"PASS" if code == 0 else "FAIL"} ({time.time() - started:.0f} s)', flush=True)
        if code:
            failed.append(name)
            print((log / f'{name}.txt').read_text(encoding='utf-8', errors='replace')[-4000:])
    print('logs:', log)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
