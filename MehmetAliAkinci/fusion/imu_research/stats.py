"""Mean / median / P95 / worst of every synthetic metric per variant -> results/benchmark_eval_stats.md.

python -m fusion.imu_research.stats [benchmark_synthetic.json]
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

from .benchmark import RESULTS

METRICS = ('pos_rmse', 'x_rmse', 'y_rmse', 'final_err', 'max_err', 'heading_rmse_deg', 'heading_max_deg',
           'endpoint_drift', 'cross_track_rmse', 'rest_drift_max', 'velocity_residual', 'false_zupt_s',
           'false_zupt_rate', 'missed_zupt_rate', 'stop_latency_s', 'nhc_release_frac', 'recovery_time_s',
           'ba_xy_err_final', 'cpu_us_mean', 'cpu_us_p99')


def table(rows):
    variants = list(dict.fromkeys(r['variant'] for r in rows))
    out = ['| metric | variant | mean | median | P95 | worst | n |', '|---|---|---|---|---|---|---|']
    for m in METRICS:
        for v in variants:
            x = np.array([r.get(m, math.nan) for r in rows if r['variant'] == v], float)
            x = x[np.isfinite(x)]
            if not x.size:
                continue
            out.append(f'| {m} | {v} | {x.mean():.4g} | {np.median(x):.4g} | {np.percentile(x, 95):.4g} | '
                       f'{x.max():.4g} | {x.size} |')
    health = ['| variant | runs | failed | non-finite | PSD violations |', '|---|---|---|---|---|']
    for v in variants:
        rv = [r for r in rows if r['variant'] == v]
        health.append(f"| {v} | {len(rv)} | {sum(bool(r.get('failed')) for r in rv)} | "
                      f"{sum(int(r.get('nonfinite') or 0) for r in rv)} | {sum(int(r.get('psd_violations') or 0) for r in rv)} |")
    return out, health


def main(path=None):
    path = Path(path or RESULTS / 'benchmark_synthetic.json')
    d = json.loads(path.read_text())
    out, health = table(d['rows'])
    meta = d['meta']
    text = [f"# Synthetic metric statistics ({meta.get('seeds')} seeds {meta.get('seed_values', '')})", '',
            'Simulation, not hardware. Statistics over all scenarios x seeds per variant. Units: m, deg, s, m/s, '
            'm/s^2, microseconds on a Windows PC (not the Pi). Rates are fractions.', '', *health, '', *out]
    dst = path.with_name(path.stem.replace('_synthetic', '') + '_stats.md')
    dst.write_text('\n'.join(text) + '\n')
    return dst


if __name__ == '__main__':
    print(main(*sys.argv[1:]))
