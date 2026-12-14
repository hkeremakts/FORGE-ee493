"""Synthetic comparison of UWB-only, IMU-only and fused operation on IDENTICAL inputs, plus real-recording replay.

    python -m fusion.uwb_ins evaluate [--workers 4] [--count 12]      (from MehmetAliAkinci/)

Every scenario/trajectory is built once (scenarios.build) and the same event list is given to every mode:
  uwb_only        the existing UWB localization fix (solver of the arena file), no IMU
  imu_only        the selected IMU-stage estimator (default S3 NHC-only), start pose only, no UWB
  fused_range     one ESKF, direct calibrated per-anchor range updates (default)
  fused_position  the same ESKF, the solver fix as a 2-D position update (the existing position-level fusion style)
plus an inertial-algorithm ablation of fused_range on the dynamic scenario.

Metrics (truth from the synthetic generator only; nothing here is a hardware result):
  rmse_m / p95_m / max_m   horizontal TAG position error over every post-start estimate that carries a position
  available                fraction of post-start estimate records with status VALID or DEGRADED
  yaw_rmse_deg             heading error (fused / IMU-only)
  nees2                    mean NEES / 2 of the IMU-point horizontal position (consistent = 1); p_out95 = fraction
                           above the 2-dof 95 % bound (5.99; consistent = 0.05)
  recovery_s               after the fault window ends: time until the error stays <= 0.15 m for 1 s
  window_max_m             maximum error inside the fault window
  yaw_conv_s (init_error)  time after the start until |heading error| stays <= 5 deg for 2 s
  latency                  per-event processing time on this PC (mean, p99) - not a Raspberry Pi measurement
"""
import argparse
import csv
import json
import math
import platform
import statistics
import time
from pathlib import Path

import numpy as np

from . import scenarios
from .config import UwbInsConfig

OUT = Path(__file__).resolve().parent / 'results'
MODES = {'uwb_only': ['mode=uwb_only'], 'imu_only': ['mode=imu_only'],
         'fused_range': ['mode=fused', 'uwb.update=range'], 'fused_position': ['mode=fused', 'uwb.update=position']}
ABLATION = ('S1_strapdown', 'S2_zupt_zaru', 'S3_nhc_zupt_zaru', 'S6_deterministic')
RECOVERY_M, HOLD_S = 0.15, 1.0
YAW_OK_DEG, YAW_HOLD_S = 5.0, 2.0


def config_for(case, mode_sets, algorithm=None):
    sets = list(mode_sets) + [f'uwb.latency_s={case.uwb_latency_s}',
                              f'geometry.tag_lever_arm_m={list(case.tag_lever_m)}',
                              f'inertial.nhc_lever_arm_m={list(case.nhc_lever_m)}']
    if algorithm:
        sets.append(f'inertial.algorithm={algorithm}')
    return UwbInsConfig().with_set(sets)


def run_case(case, cfg):
    from .engine import UwbInsEngine
    eng = UwbInsEngine(cfg, case.arena, case.start, case.period_ns)
    recs = []
    t = time.perf_counter()
    for e in case.events:
        recs.extend(eng.submit(e))
    recs.extend(eng.finish())
    return eng, recs, time.perf_counter() - t


def _hold_time(times, ok, t_from, hold):
    """First time >= t_from from which ok stays true for `hold` seconds (None if never)."""
    start = None
    for t, good in zip(times, ok):
        if t < t_from:
            continue
        if good:
            start = t if start is None else start
            if t - start >= hold:
                return start
        else:
            start = None
    return None


def metrics(case, eng, recs):
    t_nav = (case.nav_start_ns - eng.t0_ns) * 1e-9
    est = [r for r in recs if r['type'] == 'estimate' and r['t_s'] >= t_nav]
    pos = [r for r in est if 'tag_x' in r]
    m = {'available': round(sum(r['status'] != 'INVALID' for r in est) / max(len(est), 1), 4),
         'valid': round(sum(r['status'] == 'VALID' for r in est) / max(len(est), 1), 4)}
    if not pos:
        return m
    times = np.array([r['t_s'] for r in pos])
    err, yerr, nees = [], [], []
    for r in pos:
        imu, tag, yaw = case.truth_at(eng.t0_ns + int(round(r['t_s'] * 1e9)))
        err.append(math.hypot(r['tag_x'] - tag[0], r['tag_y'] - tag[1]))
        if 'yaw_deg' in r:
            yerr.append(abs((math.radians(r['yaw_deg']) - yaw + math.pi) % (2 * math.pi) - math.pi))
        if r.get('P_xy'):
            e = np.array([r['x'] - imu[0], r['y'] - imu[1]])
            try:
                nees.append(float(e @ np.linalg.solve(np.array(r['P_xy']), e)))
            except np.linalg.LinAlgError:
                pass
    err = np.array(err)
    m.update(rmse_m=round(float(np.sqrt(np.mean(err ** 2))), 4), p95_m=round(float(np.percentile(err, 95)), 4),
             max_m=round(float(err.max()), 4), final_m=round(float(err[-1]), 4))
    if yerr:
        y = np.degrees(yerr)
        m.update(yaw_rmse_deg=round(float(np.sqrt(np.mean(y ** 2))), 3), yaw_final_deg=round(float(y[-1]), 3))
        if case.scenario == 'init_error' and len(y) == len(times):
            conv = _hold_time(times, y <= YAW_OK_DEG, t_nav, YAW_HOLD_S)
            m['yaw_conv_s'] = None if conv is None else round(conv - t_nav, 2)
    if nees:
        n = np.array(nees)
        m.update(nees2=round(float(n.mean() / 2.0), 3), p_out95=round(float(np.mean(n > 5.991)), 4))
    if case.window:
        w0, w1 = ((w - eng.t0_ns) * 1e-9 for w in case.window)
        inside = err[(times >= w0) & (times <= w1)]
        m['window_max_m'] = round(float(inside.max()), 4) if inside.size else None
        rec = _hold_time(times, err <= RECOVERY_M, w1, HOLD_S)
        m['recovery_s'] = None if rec is None else round(rec - w1, 2)
    fc = eng.summary()['filter_counts'] or {}
    m.update(resets=fc.get('resets', 0), ranges_gated=fc.get('ranges_gated', 0),
             ranges_excluded=fc.get('ranges_excluded', 0), late_events=eng.counts['late_events'],
             exclusions=sum(1 for r in recs if r['type'] == 'event' and r['name'] == 'anchor_excluded'))
    lat = eng.latency.summary()
    m['lat_imu_ms'] = lat.get('imu', {}).get('mean_ms')
    m['lat_imu_p99_ms'] = lat.get('imu', {}).get('p99_ms')
    m['lat_uwb_ms'] = lat.get('uwb', {}).get('mean_ms')
    m['lat_uwb_p99_ms'] = lat.get('uwb', {}).get('p99_ms')
    return m


def _task(spec):
    scenario, ident, variants = spec
    case = scenarios.build(scenario, ident)
    rows = []
    for label, sets, algorithm in variants:
        eng, recs, wall = run_case(case, config_for(case, sets, algorithm))
        rows.append(dict(scenario=scenario, trajectory=case.key, variant=label,
                         algorithm=algorithm or 'S3_nhc' if label != 'uwb_only' else None,
                         events=len(case.events), wall_s=round(wall, 2), **metrics(case, eng, recs)))
    return rows


def tasks(count):
    base = [(name, sets, None) for name, sets in MODES.items()]
    out = [('static', 'static', base)]
    for scenario in scenarios.SCENARIOS:
        if scenario == 'static':
            continue
        for i in range(count):
            variants = list(base)
            if scenario == 'dynamic':
                variants += [(f'fused_range/{a}', MODES['fused_range'], a) for a in ABLATION]
            out.append((scenario, i, variants))
    return out


def _median(values):
    v = [x for x in values if x is not None]
    return round(statistics.median(v), 4) if v else None


def summarize(rows):
    table = {}
    for r in rows:
        table.setdefault((r['scenario'], r['variant']), []).append(r)
    out = []
    for (scenario, variant), rs in table.items():
        s = {'scenario': scenario, 'variant': variant, 'n': len(rs)}
        for key in ('rmse_m', 'p95_m', 'max_m', 'available', 'yaw_rmse_deg', 'nees2', 'p_out95', 'window_max_m',
                    'recovery_s', 'yaw_conv_s', 'lat_imu_ms', 'lat_uwb_ms', 'lat_imu_p99_ms', 'lat_uwb_p99_ms'):
            if any(key in r for r in rs):
                s[key] = _median([r.get(key) for r in rs])
        if any('recovery_s' in r for r in rs):
            s['not_recovered'] = sum(r.get('recovery_s') is None for r in rs)
        if any('yaw_conv_s' in r for r in rs):
            s['yaw_not_converged'] = sum(r.get('yaw_conv_s') is None for r in rs)
        s['resets'] = sum(r.get('resets', 0) for r in rs)
        s['exclusions'] = sum(r.get('exclusions', 0) for r in rs)
        out.append(s)
    return out


def paired(rows, a, b):
    """Per-scenario count of trajectories where variant a has a lower RMSE than variant b."""
    out = {}
    by = {(r['scenario'], r['trajectory'], r['variant']): r for r in rows}
    for (scenario, traj, variant), r in by.items():
        if variant != a or (scenario, traj, b) not in by:
            continue
        rb = by[(scenario, traj, b)]
        if r.get('rmse_m') is None or rb.get('rmse_m') is None:
            continue
        w, n = out.get(scenario, (0, 0))
        out[scenario] = (w + (r['rmse_m'] < rb['rmse_m']), n + 1)
    return {k: f'{w}/{n}' for k, (w, n) in sorted(out.items())}


COLUMNS = (('rmse_m', 'RMSE m'), ('p95_m', 'p95 m'), ('max_m', 'max m'), ('available', 'avail'),
           ('yaw_rmse_deg', 'yaw RMSE deg'), ('nees2', 'NEES/2'), ('p_out95', 'NEES>95%'),
           ('window_max_m', 'fault-window max m'), ('recovery_s', 'recovery s'), ('not_recovered', 'not rec.'), ('yaw_conv_s', 'yaw conv. s'),
           ('resets', 'resets'), ('exclusions', 'excl.'), ('lat_imu_ms', 'IMU ms'), ('lat_uwb_ms', 'UWB ms'),
           ('lat_uwb_p99_ms', 'UWB p99 ms'))


def render(summary):
    """Markdown table of summary.json (medians over trajectories; generated, not edited by hand)."""
    lines = [f"# UWB + IMU fusion: synthetic evaluation table ({summary['evidence']})", '',
             f"Generated by `python -m fusion.uwb_ins evaluate`; {summary['trajectories_per_scenario']} held-out "
             f"trajectories per scenario (static: one 120 s stationary scenario); medians over trajectories; "
             f"{summary['platform']}, Python {summary['python']}, {summary['wall_s']} s wall. Resets and exclusions are "
             f"TOTALS over the trajectories; latency is PC mean per IMU sample / UWB packet. Blank = not applicable.",
             '', '| scenario | variant | n | ' + ' | '.join(t for _, t in COLUMNS) + ' |',
             '|' + '---|' * (3 + len(COLUMNS))]
    for r in summary['summary']:
        cells = ['' if r.get(k) is None else f'{r[k]:.3g}' if isinstance(r[k], float) else str(r[k])
                 for k, _ in COLUMNS]
        lines.append(f"| {r['scenario']} | {r['variant']} | {r['n']} | " + ' | '.join(cells) + ' |')
    lines += ['', 'Paired, fused_range RMSE below the other variant (trajectories):', '']
    for key in ('paired_fused_range_vs_uwb_only', 'paired_fused_range_vs_fused_position'):
        lines.append(f"- {key}: " + ', '.join(f'{k} {v}' for k, v in summary[key].items()))
    return '\n'.join(lines) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m fusion.uwb_ins evaluate')
    ap.add_argument('--count', type=int, default=12, help='held-out trajectories per scenario (max 12)')
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--out', default=str(OUT))
    ap.add_argument('--render-only', action='store_true', help='rewrite table.md from an existing summary.json')
    args = ap.parse_args(argv)
    out = Path(args.out)
    if args.render_only:
        (out / 'table.md').write_text(render(json.loads((out / 'summary.json').read_text(encoding='utf-8'))),
                                      encoding='utf-8')
        return
    out.mkdir(parents=True, exist_ok=True)
    specs = tasks(min(args.count, 12))
    t0 = time.time()
    rows = []
    if args.workers > 1:
        from multiprocessing import Pool
        with Pool(args.workers) as pool:
            for part in pool.imap_unordered(_task, specs):
                rows.extend(part)
    else:
        for spec in specs:
            rows.extend(_task(spec))
    rows.sort(key=lambda r: (r['scenario'], r['trajectory'], r['variant']))
    keys = sorted({k for r in rows for k in r})
    with open(out / 'runs.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    summary = {'schema': 'raptor-uwb-ins-evaluation/1', 'evidence': 'synthetic simulation only',
               'trajectories_per_scenario': min(args.count, 12), 'wall_s': round(time.time() - t0, 1),
               'platform': platform.platform(), 'python': platform.python_version(),
               'config_default': UwbInsConfig().as_dict(), 'summary': summarize(rows),
               'paired_fused_range_vs_uwb_only': paired(rows, 'fused_range', 'uwb_only'),
               'paired_fused_range_vs_fused_position': paired(rows, 'fused_range', 'fused_position')}
    (out / 'summary.json').write_text(json.dumps(summary, indent=1), encoding='utf-8')
    (out / 'table.md').write_text(render(summary), encoding='utf-8')
    print(json.dumps({k: summary[k] for k in ('wall_s', 'paired_fused_range_vs_uwb_only',
                                              'paired_fused_range_vs_fused_position')}))
    for s in summary['summary']:
        print(s)


if __name__ == '__main__':
    main()
