"""Cross-platform port of the original test_all.sh: unit tests, four Webots runs, validation.

Usage: python scripts/test_all.py [extra Webots arguments, e.g. --no-rendering]
Every invocation writes to a fresh logs/tests-XXXXXXXX folder (or RAPTOR_TEST_LOG_DIR,
which must not exist yet); existing results are never overwritten.
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ERROR = re.compile(r'ERROR:|Traceback \(most recent call last\)')
RUNS = [('nominal', {}, 120), ('repeat', {}, 120),
        ('collision', {'RAPTOR_COLLISION': '1', 'RAPTOR_DURATION': '10'}, 90),
        ('wall', {'RAPTOR_COLLISION': 'wall', 'RAPTOR_DURATION': '10'}, 90)]


def main(extra):
    (ROOT / 'logs').mkdir(exist_ok=True)
    if os.environ.get('RAPTOR_TEST_LOG_DIR'):
        test_root = Path(os.environ['RAPTOR_TEST_LOG_DIR']).resolve()
        test_root.mkdir(parents=True)
    else:
        test_root = Path(tempfile.mkdtemp(prefix='tests-', dir=ROOT / 'logs'))
    print('Test output folder:', test_root, flush=True)
    with (test_root / 'unit_tests.log').open('w') as out:
        if subprocess.call([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-v'],
                           cwd=ROOT, stdout=out, stderr=subprocess.STDOUT):
            raise SystemExit('Unit tests failed: ' + str(test_root / 'unit_tests.log'))
    for name, overrides, timeout in RUNS:
        env = dict(os.environ, RAPTOR_LOG_DIR=str(test_root / name), **overrides)
        env.pop('RAPTOR_TEST_LOG_DIR', None)
        if not overrides:
            env.pop('RAPTOR_COLLISION', None); env.pop('RAPTOR_DURATION', None)
        log = test_root / (name + '_webots.log')
        with log.open('w') as out:
            code = subprocess.call([sys.executable, str(ROOT / 'scripts' / 'run_sim.py'), '--minimize', *extra],
                                   cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT, timeout=timeout)
        text = log.read_text(errors='replace')
        if code or ERROR.search(text):
            raise SystemExit(f'Controller/world error in run {name!r} (exit {code}): {log}')
    return subprocess.call([sys.executable, str(ROOT / 'scripts' / 'validate_runs.py'),
                            '--log-root', str(test_root), '--output', str(test_root / 'validation.json')], cwd=ROOT)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
