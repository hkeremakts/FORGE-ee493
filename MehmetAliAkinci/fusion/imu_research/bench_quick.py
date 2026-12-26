"""Quick paired comparison used during development: a few synthetic cases + the two problem recordings.

Development helper only (results go to stdout); the full benchmark is ``python -m fusion.imu_research benchmark``.
"""
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from . import replay, synthetic as sy

CASES = ('Z03', 'Z05', 'Z07', 'Z10', 'Z12', 'Z16', 'Z18', 'Z22', 'Z28', 'Z30')


def _syn(args):
    key, alg, sets, seed = args
    c = sy.build(key, seed)
    tr = sy.run_case(c, alg, sets)
    d = tr.as_dict()
    k = np.clip(np.round(d['t'] / 0.01).astype(int), 0, len(c.p) - 1)
    e = np.hypot(d['x'] - c.p[k, 0], d['y'] - c.p[k, 1])
    return key, seed, float(e[-1]), float(e.max())


def _real(args):
    name, alg, sets = args
    tr = replay.run_session(name, alg, sets)
    d = tr.as_dict()
    t = d['t']
    if name.startswith('sdd'):
        m = (t >= 168.3) & (t < 201.3)
        return name[:3], float(np.median(d['x'][m])), float(np.median(d['y'][m])), float(np.hypot(d['x'], d['y']).max())
    m = (t >= 155) & (t < 175)
    return name[:3], float(np.median(d['x'][m])), float(np.median(d['y'][m])), float(np.hypot(d['x'], d['y']).max())


def main(alg, sets=(), seeds=(0, 1)):
    jobs = [(k, alg, tuple(sets), s) for k in CASES for s in seeds]
    with ProcessPoolExecutor(6) as ex:
        syn = list(ex.map(_syn, jobs))
        real = list(ex.map(_real, [(n, alg, tuple(sets)) for n in ('sdd_r1_20261215_033822', 'cp_r1_20261215_031033')]))
    by = {}
    for key, seed, fin, mx in syn:
        by.setdefault(key, []).append((fin, mx))
    line = ' '.join(f"{k}:{np.median([x[0] for x in v]):.2f}/{np.median([x[1] for x in v]):.2f}" for k, v in by.items())
    print(alg, sets, '| syn final/max', line)
    for r in real:
        print('   ', r[0], 'win med (%.3f, %.3f) peakR %.2f' % r[1:])


if __name__ == '__main__':
    alg = sys.argv[1]
    sets = sys.argv[2:]
    main(alg, sets)
