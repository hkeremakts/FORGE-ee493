"""Replay a recorded session. Example:
    python scripts/replay.py logs/sessions/<folder> --set zupt=false --set estimator=S6:deterministic
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from raptor_sim import replay  # noqa: E402


def value(text):
    return {'true': True, 'false': False}.get(text.lower(), text)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('session', type=Path)
    p.add_argument('--set', action='append', default=[], metavar='NAME=VALUE')
    p.add_argument('--scenario', help='replay the comparison variants of this scenario, write comparison.json')
    p.add_argument('--full', action='store_true', help='print everything as JSON')
    a = p.parse_args()
    if a.scenario:
        from raptor_sim.scenarios import SCENARIOS
        for name, r in replay.compare(a.session, SCENARIOS[a.scenario]['compare']).items():
            print(name, {s: (m['numeric'] or {}).get('rmse_m') for s, m in r['metrics']['sources'].items()})
        sys.exit()
    out = replay.run(a.session, {k: value(v) for k, v in (s.split('=', 1) for s in a.set)})
    if a.full:
        print(json.dumps(out, indent=1, ensure_ascii=False, default=str))
    else:
        print('phase:', out['phase'], out['text'])
        for s, m in out['metrics']['sources'].items():
            print(f"{s:6} valid={m['valid']}  availability={m['availability']}  rest drift={m['stationary_drift_m']}")
