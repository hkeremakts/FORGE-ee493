"""Seeded random search of the adaptive profile parameters on DEVELOPMENT data only.

Objective (lower is better), per trial: mean over synthetic dev cases (scenario x dev seed) of
log((max_err + 0.05) / (max_err_S3 + 0.05)), plus the same log ratio of the dev recording metrics (Demo1_001718 stop
RMSE, CP 031033 rest drift sum) against Erken ZUPT. Paired against the baseline on identical inputs. Eval seeds,
validation and holdout recordings are never touched here. The default profile is kept unless a trial is better by a
margin AND is not worse on any scenario family by more than 20 % (overfitting guard); the decision is reported, not
applied automatically.
"""
import json
import math
import random
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from . import benchmark as bm

SPACE = {   # name: (low, high, log scale)
    'lat_force_on_m_s2': (0.04, 0.2, True),
    'lat_sum_on_m_s': (0.03, 0.12, True),
    'lat_quiet_s': (0.3, 2.0, False),
    'iss_release_speed_m_s': (0.04, 0.15, True),
    'iss_model_frac': (0.1, 0.6, False),
    'hold_after_s': (0.5, 3.0, False),
    'leak_tau_s': (2.0, 10.0, True),
}
SCEN = ('Z03', 'Z05', 'Z07', 'Z10', 'Z12', 'Z14', 'Z16', 'Z19', 'Z22', 'Z24', 'Z28', 'Z29', 'Z30', 'R02')
SEEDS = (0, 1)                                  # dev seeds
REAL = (('Demo1_r1_20261215_001718', 'demo1_stop_rmse_user'), ('cp_r1_20261215_031033', 'rest_drift_sum'))


def _sample(rng):
    out = {}
    for k, (lo, hi, log) in SPACE.items():
        u = rng.random()
        out[k] = round(math.exp(math.log(lo) + u * (math.log(hi) - math.log(lo))) if log else lo + u * (hi - lo), 4)
    return out


def _extra(params):
    return ';'.join(f'{k}={v}' for k, v in params.items())


def _syn(args):
    key, seed, variant, extra = args
    row = bm._syn_job((key, seed, variant, extra))
    if row.get('failed'):
        raise RuntimeError(f"{key} seed {seed}: {row.get('reason', 'incomplete navigation')}")
    return key, seed, row['max_err']


def _real(args):
    name, metric, variant, extra = args
    return name, bm._real_job((name, variant, extra)).get(metric, math.nan)


def _evaluate(ex, variant, extra):
    syn = list(ex.map(_syn, [(k, s, variant, extra) for k in SCEN for s in SEEDS]))
    real = list(ex.map(_real, [(n, m, variant, extra) for n, m in REAL]))
    return {(k, s): v for k, s, v in syn}, dict(real)


def random_search(profile='board', trials=24, seed=20261215, workers=6, out=bm.RESULTS):
    variant = 'Adaptive_Board' if profile == 'board' else 'Adaptive_Robot'
    rng = random.Random(seed)
    t0 = time.time()
    with ProcessPoolExecutor(workers) as ex:
        base_syn, _ = _evaluate(ex, 'S3', '')
        _, base_real = _evaluate(ex, 'S3_early_zupt', '')

        def score(syn, real):
            r = [math.log((syn[c] + 0.05) / (base_syn[c] + 0.05)) for c in syn]
            fam = {}
            for (k, _), v in zip(syn, r):
                fam.setdefault(k, []).append(v)
            rr = [math.log((real[n] + 0.05) / (base_real[n] + 0.05)) for n in real]
            return float(np.mean(r) + np.mean(rr)), {k: float(np.mean(v)) for k, v in fam.items()}, rr

        rows = []
        default_syn, default_real = _evaluate(ex, variant, '')
        s, fam, rr = score(default_syn, default_real)
        rows.append(dict(trial='default', params={}, objective=s, families=fam, real=rr))
        for i in range(trials):
            p = _sample(rng)
            syn, real = _evaluate(ex, variant, _extra(p))
            s, fam, rr = score(syn, real)
            rows.append(dict(trial=i, params=p, objective=s, families=fam, real=rr))
    d = rows[0]
    ok = [r for r in rows[1:] if r['objective'] < d['objective'] - 0.05
          and all(r['families'][k] <= d['families'][k] + math.log(1.2) for k in d['families'])]
    best = min(ok, key=lambda r: r['objective']) if ok else d
    res = dict(profile=profile, seed=seed, trials=trials, scenarios=SCEN, dev_seeds=SEEDS, real=REAL,
               wall_s=time.time() - t0, rows=rows, best=dict(trial=best['trial'], params=best['params'],
                                                              objective=best['objective'],
                                                              default_objective=d['objective'],
                                                              accepted=best is not d))
    (out / f'optimization_{profile}.json').write_text(json.dumps(res, indent=1))
    lines = [f'# Random search, profile {profile} (dev data only, seed {seed})', '',
             'Objective: mean log error ratio vs S3 (synthetic max error) plus vs Erken ZUPT (dev recordings); '
             'negative = better. Families: per-scenario mean log ratio.', '',
             '| trial | objective | worst family | params |', '|---|---|---|---|']
    for r in sorted(rows, key=lambda r: r['objective']):
        wf = max(r['families'], key=r['families'].get)
        lines.append(f"| {r['trial']} | {r['objective']:.3f} | {wf} {r['families'][wf]:+.2f} | "
                     f"{_extra(r['params']) or 'profile default'} |")
    lines += ['', f"Decision: {'trial ' + str(best['trial']) if best is not d else 'keep the profile default'} "
              f"(acceptance: objective better by > 0.05 and no family worse by > 20 %). Wall {res['wall_s']:.0f} s."]
    (out / f'optimization_{profile}.md').write_text('\n'.join(lines) + '\n')
    return res
