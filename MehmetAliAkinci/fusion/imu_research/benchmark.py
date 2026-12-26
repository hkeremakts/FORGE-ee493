"""One-command offline benchmark of the IMU-only estimators (synthetic Monte Carlo + recorded sessions).

    python -m fusion.imu_research benchmark [--seeds eval|dev] [--workers 6] [--quick]

Synthetic: every scenario of synthetic.SCENARIOS, seeds from SEEDS (dev seeds are used for tuning only; the report
uses eval seeds). Truth is used ONLY here, after the run, to score the trajectory.
Recorded sessions: no continuous truth exists. Only measurable quantities are reported (raw-IMU rest drift, velocity
at raw rest, peak radius, end point), plus the user-declared stop positions of Demo1 001718 (user statement,
not a surveyed reference) and the sign/size of the SDD sideways displacement (user statement: IMU faced +X, board
moved towards -Y; the distance was not measured).
"""
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from . import replay, sessions, synthetic as sy

RESULTS = Path(__file__).resolve().parent / 'results'
SEEDS = {'dev': tuple(range(0, 5)), 'eval': tuple(range(100, 110)), 'quick': (100, 101)}

# name: (inertial algorithm, inertial.adaptive overrides, extra --set assignments)
BASE_OFF = ('lateral_mode=fixed;protect_lateral_states=false;turn_slack=false;iss_release=false;cruise_guard=false;'
            'rest_yaw_consider=false;rest_position_hold=false;soft_zupt=false;s3_recovery_fallback=false')
VARIANTS = {
    'S3': ('S3_nhc_zupt_zaru', '', ()),
    'S3_early_zupt': ('S3_stop_recovery', '', ()),
    'A_core_off': ('S3_adaptive_board', BASE_OFF, ()),
    'A_lat_off': ('S3_adaptive_board', BASE_OFF.replace('lateral_mode=fixed', 'lateral_mode=off'), ()),
    'A_lat_nis': ('S3_adaptive_board', BASE_OFF.replace('lateral_mode=fixed', 'lateral_mode=nis'), ()),
    'A_lat_force': ('S3_adaptive_board', BASE_OFF.replace('lateral_mode=fixed', 'lateral_mode=force'), ()),
    'A_lat_combined': ('S3_adaptive_board', BASE_OFF.replace('lateral_mode=fixed', 'lateral_mode=combined')
                       .replace('protect_lateral_states=false', 'protect_lateral_states=true')
                       .replace('turn_slack=false', 'turn_slack=true'), ()),
    'A_zupt_iss': ('S3_adaptive_board', BASE_OFF.replace('iss_release=false', 'iss_release=true')
                   .replace('cruise_guard=false', 'cruise_guard=true'), ()),
    'A_rest_obs': ('S3_adaptive_board', BASE_OFF.replace('rest_yaw_consider=false', 'rest_yaw_consider=true')
                   .replace('rest_position_hold=false', 'rest_position_hold=true')
                   .replace('soft_zupt=false', 'soft_zupt=true'), ()),
    'A_zupt_s3fb': ('S3_adaptive_board', BASE_OFF.replace('s3_recovery_fallback=false', 's3_recovery_fallback=true'),
                    ()),
    'A_zupt_iss_s3fb': ('S3_adaptive_board', BASE_OFF.replace('iss_release=false', 'iss_release=true')
                        .replace('cruise_guard=false', 'cruise_guard=true')
                        .replace('s3_recovery_fallback=false', 's3_recovery_fallback=true'), ()),
    'Adaptive_Board': ('S3_adaptive_board', '', ()),
    'Adaptive_Robot': ('S3_adaptive_robot', '', ()),
}
# Existing S3_stop_recovery options (fusion/uwb_ins README): ablation on the recordings only
FLAG_VARIANTS = {f'S3ez+{flag}': ('S3_stop_recovery', '', (f'inertial.{flag}=true',))
                 for flag in ('limit_nhc_xy', 'limit_stop_xy', 'protect_nhc_tilt', 'limit_accel_bias')}
MAIN = ('S3', 'S3_early_zupt', 'A_lat_off', 'A_lat_nis', 'A_lat_combined', 'A_zupt_iss', 'A_rest_obs',
        'Adaptive_Board', 'Adaptive_Robot')


def sets_for(variant, extra_adaptive=''):
    alg, adapt, extra = {**VARIANTS, **FLAG_VARIANTS}[variant]
    adapt = ';'.join(x for x in (adapt, extra_adaptive) if x)
    return alg, ((f'inertial.adaptive={adapt}',) if adapt else ()) + tuple(extra)


# --- synthetic metrics -----------------------------------------------------------------------------------------------

def _intervals(mask):
    """[(i0, i1)) runs of True."""
    m = np.concatenate([[False], mask, [False]]).astype(int)
    d = np.diff(m)
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def score_synthetic(case, tr):
    if tr.failed or not tr.rows:
        return dict(failed=True, reason=tr.failed or 'no estimates')
    d = tr.as_dict()
    t = d['t']
    n = len(case.p)
    k = np.clip(np.round(t / 0.01).astype(int), 0, n - 1)
    nav = t >= sy.PREFIX_S - 5.0                # after the startup window (estimates only exist from there)
    ex, ey = d['x'] - case.p[k, 0], d['y'] - case.p[k, 1]
    e = np.hypot(ex, ey)
    yaw_t = np.degrees(case.yaw[k])
    he = (d['yaw'] - yaw_t + 180.0) % 360.0 - 180.0
    tv = np.linalg.norm(case.v[k, :2], axis=1)
    rest = case.rest[k]
    out = dict(pos_rmse=float(np.sqrt(np.mean(e[nav] ** 2))), x_rmse=float(np.sqrt(np.mean(ex[nav] ** 2))),
               y_rmse=float(np.sqrt(np.mean(ey[nav] ** 2))), final_err=float(e[-1]), max_err=float(e[nav].max()),
               heading_rmse_deg=float(np.sqrt(np.mean(he[nav] ** 2))), heading_max_deg=float(np.abs(he[nav]).max()),
               endpoint_drift=float(np.hypot(d['x'][-1] - case.p[-1, 0], d['y'][-1] - case.p[-1, 1])))
    # cross-track: distance to the truth path polyline (sampled) for the estimate
    P = case.p[::10, :2]
    est = np.stack([d['x'][nav], d['y'][nav]], 1)[::5]
    if len(est) and len(P):
        dd = np.sqrt(((est[:, None, :] - P[None, :, :]) ** 2).sum(-1)).min(1)
        out['cross_track_rmse'] = float(np.sqrt(np.mean(dd ** 2)))
    zacc = d['zupt']
    moving = tv > 0.02
    out['false_zupt_rate'] = float(zacc[moving & nav].sum() / max(1.0, zacc[nav].sum()))
    out['false_zupt_s'] = float((zacc[moving & nav] > 0).sum() * 0.05)
    stops, missed, lat, rec, drift, vres = 0, 0, [], [], [], []
    for i0, i1 in _intervals(rest & nav):
        dur = t[i1 - 1] - t[i0]
        if dur < 1.0 or i0 == 0 or not nav[i0 - 1]:
            continue
        stops += 1
        z = np.flatnonzero(zacc[i0:i1] > 0)
        if not len(z):
            missed += 1
        else:
            lat.append(t[i0 + z[0]] - t[i0])
        slow = np.flatnonzero(d['speed'][i0:i1] < 0.05)
        rec.append(t[i0 + slow[0]] - t[i0] if len(slow) else dur)
        j = np.searchsorted(t, t[i0] + 1.0)
        if j < i1:
            drift.append(float(np.hypot(d['x'][i1 - 1] - d['x'][j], d['y'][i1 - 1] - d['y'][j])))
            vres.append(float(np.median(d['speed'][j:i1])))
    out.update(stops=stops, missed_zupt_rate=missed / stops if stops else math.nan,
               stop_latency_s=float(np.median(lat)) if lat else math.nan,
               recovery_time_s=float(np.median(rec)) if rec else math.nan,
               rest_drift_max=float(max(drift)) if drift else math.nan,
               velocity_residual=float(np.median(vres)) if vres else math.nan)
    lc = d['c_lat']
    comp = moving & nav & np.isfinite(lc)
    out['nhc_release_frac'] = float(np.mean(lc[comp] < 0.5)) if comp.any() else math.nan
    ba_true = np.asarray(case.errors.get('accel_bias', (0.0, 0.0, 0.0)), dtype=float)
    if case.scenario.accel_bias_step:
        ba_true = ba_true + np.asarray(case.scenario.accel_bias_step[1], dtype=float)
    out['ba_xy_err_final'] = float(np.hypot(d['bax'][-1] - ba_true[0], d['bay'][-1] - ba_true[1]))
    out['failed'] = tr.failed is not None
    out['nonfinite'] = bool(not np.all(np.isfinite(d['x'])))
    out['psd_violations'] = int(tr.counts.get('psd_violations', 0))
    if tr.cpu_ns:
        cpu = np.asarray(tr.cpu_ns) / 1e3
        out['cpu_us_mean'], out['cpu_us_p99'] = float(cpu.mean()), float(np.percentile(cpu, 99))
    return out


def _syn_job(args):
    key, seed, variant, extra = args
    alg, sets = sets_for(variant, extra)
    case = sy.build(key, seed)
    t0 = time.perf_counter()
    tr = sy.run_case(case, alg, sets, timing=True)
    r = score_synthetic(case, tr)
    r.update(scenario=key, seed=seed, variant=variant, wall_s=time.perf_counter() - t0)
    return r


# --- recorded sessions -----------------------------------------------------------------------------------------------

DEMO1_001718 = ([(120, 145), (161, 181), (203, 211), (235, 256), (281, 312), (330, 360)],
                [(.6, .6), (1.2, .6), (.6, -.6), (-1.8, -.6), (-3, .6), (-2.4, 0)])   # fusion/uwb_ins/demo1_motion.py


def raw_rest_mask(name, t_rel, t0_ns):
    """Rest from raw IMU only (1 s windows; gyro std < 0.2 deg/s, accel std < 0.02 g on every axis)."""
    meta, events = sessions.load(name)
    imu = [e for e in events if e.get('kind') == 'imu']
    t = np.array([(e['t_ns'] - t0_ns) * 1e-9 for e in imu])
    a = np.array([e['acc_g'] for e in imu])
    g = np.array([e['gyro_dps'] for e in imu])
    rest = np.zeros(len(t_rel), dtype=bool)
    edges = np.arange(math.floor(t.min()), math.ceil(t.max()) + 1)
    idx = np.searchsorted(t, edges)
    still = {}
    for lo, i0, i1 in zip(edges[:-1], idx[:-1], idx[1:]):
        if i1 - i0 > 50:
            still[int(lo)] = bool(g[i0:i1].std(0).max() < 0.2 and a[i0:i1].std(0).max() < 0.02)
    for j, tt in enumerate(t_rel):
        rest[j] = still.get(int(math.floor(tt)), False)
    return rest


def score_session(name, tr, t0_ns):
    if tr.failed:
        return dict(failed=True, reason=tr.failed)
    d = tr.as_dict()
    t = d['t']
    if not len(t):        # no navigation output at all (e.g. the board moved during the 30 s startup window)
        return dict(failed=True, no_output=True, reason=str(tr.failed or 'no estimates: startup not completed'))
    out = dict(no_output=False, peak_radius=float(np.hypot(d['x'], d['y']).max()), end_x=float(d['x'][-1]), end_y=float(d['y'][-1]),
               failed=tr.failed is not None, nonfinite=bool(not np.all(np.isfinite(d['x']))))
    rest = raw_rest_mask(name, t, t0_ns)
    drift, vres = [], []
    for i0, i1 in _intervals(rest):
        if t[i1 - 1] - t[i0] < 3.0:
            continue
        j = np.searchsorted(t, t[i0] + 1.0)
        drift.append(float(np.hypot(d['x'][i1 - 1] - d['x'][j], d['y'][i1 - 1] - d['y'][j])))
        vres.append(float(np.median(d['speed'][j:i1])))
    out.update(raw_rest_windows=len(drift), rest_drift_max=max(drift) if drift else math.nan,
               rest_drift_sum=float(sum(drift)), rest_speed_median=float(np.median(vres)) if vres else math.nan,
               rest_speed_max=float(max(vres)) if vres else math.nan)
    if name.startswith('sdd'):
        m = (t >= 168.3) & (t < 201.3)          # quiet window after the reported -Y slide (diagnostic only)
        out['sdd_slide_x'], out['sdd_slide_y'] = float(np.median(d['x'][m])), float(np.median(d['y'][m]))
        out['sdd_y_peak'] = float(d['y'].max())
    if name.startswith('cp_'):
        m = (t >= 155) & (t < 175)
        out['cp_rest_x'], out['cp_rest_y'] = float(np.median(d['x'][m])), float(np.median(d['y'][m]))
    if name == 'Demo1_r1_20261215_001718':
        meta, events = sessions.load(name)
        tb = (t0_ns - min(e['t_ns'] for e in events if 't_ns' in e)) * 1e-9 + t   # session_begin time base
        errs = []
        for (lo, hi), (x, y) in zip(*DEMO1_001718):
            m = (tb >= lo) & (tb < hi)
            if m.any():
                errs.append(math.hypot(np.median(d['x'][m]) - x, np.median(d['y'][m]) - y))
        out['demo1_stop_rmse_user'] = float(np.sqrt(np.mean(np.square(errs)))) if errs else math.nan
    if tr.cpu_ns:
        cpu = np.asarray(tr.cpu_ns) / 1e3
        out['cpu_us_mean'], out['cpu_us_p99'] = float(cpu.mean()), float(np.percentile(cpu, 99))
    zc = tr.counts
    out.update(zupt_accepted=int(zc.get('zupt_accepted', 0)), guard_skips=int(zc.get('zupt_speed_guard', 0)),
               lateral_released=int(zc.get('lateral_released', 0)),
               iss_releases=int(zc.get('zupt_released_iss', 0)), cruise_holds=int(zc.get('zupt_cruise_hold', 0)))
    return out


def _real_job(args):
    name, variant, extra = args
    alg, sets = sets_for(variant, extra)
    imu, start, t0, arena = replay.session_inputs(name)
    tr = replay.run_events(imu, start, arena, alg, sets, t0_ns=t0, timing=True)
    r = score_session(name, tr, t0)
    r.update(session=name, variant=variant)
    return r


# --- driver ------------------------------------------------------------------------------------------------------

def _stats(values):
    v = np.asarray([x for x in values if x is not None and np.isfinite(x)], dtype=float)
    if not len(v):
        return dict(mean=math.nan, median=math.nan, p95=math.nan, worst=math.nan)
    return dict(mean=float(v.mean()), median=float(np.median(v)), p95=float(np.percentile(v, 95)),
                worst=float(v.max()))


def run(seeds='eval', workers=6, variants=MAIN, scenarios=None, real=True, out=RESULTS, extra='', tag=''):
    out.mkdir(parents=True, exist_ok=True)
    keys = scenarios or [s.key for s in sy.SCENARIOS]
    jobs = [(k, s, v, extra) for v in variants for k in keys for s in SEEDS[seeds]]
    t0 = time.time()
    with ProcessPoolExecutor(workers) as ex:
        syn = list(ex.map(_syn_job, jobs, chunksize=2))
        (out / f'benchmark{tag}_synthetic.json').write_text(json.dumps(dict(meta=dict(seeds=seeds), rows=syn), indent=1))
        rj = []
        if real:
            names = sorted(p.name for p in sessions.ROOT.iterdir() if p.is_dir() and (p / 'inputs.jsonl').exists())
            rv = list(variants) + ([] if extra else list(FLAG_VARIANTS))
            rj = list(ex.map(_real_job, [(n, v, extra) for v in rv for n in names], chunksize=1))
    meta = dict(seeds=seeds, seed_values=SEEDS[seeds], variants=list(variants), scenarios=keys, extra=extra,
                wall_s=time.time() - t0, workers=workers)
    (out / f'benchmark{tag}_synthetic.json').write_text(json.dumps(dict(meta=meta, rows=syn), indent=1))
    if real:
        (out / f'benchmark{tag}_real.json').write_text(json.dumps(dict(meta=meta, rows=rj), indent=1))
    return syn, rj, meta


def summary_table(syn, variants, metrics=('pos_rmse', 'final_err', 'max_err', 'heading_rmse_deg', 'rest_drift_max',
                                          'false_zupt_s', 'missed_zupt_rate', 'recovery_time_s', 'cpu_us_mean')):
    lines = ['| variant | ' + ' | '.join(metrics) + ' |', '|---|' + '---|' * len(metrics)]
    for v in variants:
        rows = [r for r in syn if r['variant'] == v and not r.get('failed')]
        cells = []
        for m in metrics:
            s = _stats([r.get(m) for r in rows])
            cells.append(f"{s['median']:.3g} / {s['p95']:.3g} / {s['worst']:.3g}")
        lines.append(f'| {v} | ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines)


def scenario_table(syn, variants, metric='max_err'):
    keys = sorted({r['scenario'] for r in syn}, key=lambda k: (k[0] != 'Z', k))
    lines = ['| scenario | ' + ' | '.join(variants) + ' |', '|---|' + '---|' * len(variants)]
    for k in keys:
        cells = []
        for v in variants:
            runs = [r for r in syn if r['scenario'] == k and r['variant'] == v]
            vals = [r[metric] for r in runs if not r.get('failed')]
            cell = f'{np.median(vals):.3f}' if vals else '-'
            cells.append(cell + (f' ({len(runs)-len(vals)} failed)' if len(vals) < len(runs) else ''))
        lines.append(f'| {k} {sy.BY_KEY[k].name} | ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines)


def real_table(rows, variants, metrics):
    names = sorted({r['session'] for r in rows})
    out = []
    for m in metrics:
        sel = [n for n in names if any(m in r and r['session'] == n for r in rows)]
        if not sel:
            continue
        out.append(f'\n**{m}**\n')
        out.append('| session | ' + ' | '.join(variants) + ' |')
        out.append('|---|' + '---|' * len(variants))
        for n in sel:
            cells = []
            for v in variants:
                r = next((r for r in rows if r['session'] == n and r['variant'] == v), None)
                x = None if r is None else r.get(m)
                cells.append('-' if x is None or (isinstance(x, float) and not np.isfinite(x)) else
                             (f'{x:.3f}' if isinstance(x, float) else str(x)))
            out.append(f'| {n} | ' + ' | '.join(cells) + ' |')
    return '\n'.join(out)


def write_report(syn, rj, meta, path):
    variants = meta['variants']
    rv = variants + [v for v in FLAG_VARIANTS if any(r['variant'] == v for r in rj)]
    parts = [f"# IMU-only benchmark ({meta['seeds']} seeds {list(meta['seed_values'])})\n",
             'Generated by `python -m fusion.imu_research benchmark`. Synthetic results are simulation, not hardware.',
             'Cells show median / P95 / worst over completed runs. Scenario tables count failed runs separately. Units are m, deg, s and microseconds (PC, Windows).\n',
             summary_table(syn, variants),
             '\n## Maximum position error per scenario (median over seeds, m)\n', scenario_table(syn, variants),
             '\n## Final position error per scenario (median over seeds, m)\n',
             scenario_table(syn, variants, 'final_err'),
             '\n## Recorded sessions (no continuous truth; measurable quantities only)\n',
             real_table(rj, rv, ('peak_radius', 'rest_drift_max', 'rest_drift_sum', 'rest_speed_median', 'sdd_slide_x',
                                 'sdd_slide_y', 'sdd_y_peak', 'cp_rest_x', 'cp_rest_y', 'demo1_stop_rmse_user',
                                 'guard_skips', 'iss_releases', 'cruise_holds', 'lateral_released', 'cpu_us_mean',
                                 'cpu_us_p99', 'failed'))]
    Path(path).write_text('\n'.join(parts) + '\n')
