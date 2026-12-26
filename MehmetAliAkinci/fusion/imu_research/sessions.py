"""Recorded sessions: loading, audit statistics and the development / validation / holdout split.

The split is fixed here BEFORE any parameter search (record maa-2026-12-15-imu-adaptive). It is by physical
experiment, never by file: derived copies (zip archives) and repeats of the same experiment stay in one group.
"""
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1] / 'data' / 'sessions'

# role: dev = may tune parameters; val = checked after tuning, no tuning; holdout = touched once at the end;
# regression = static / startup-only checks (no motion claims). Reference descriptions are user statements and are
# NOT measured ground truth.
SPLIT = {
    'cp_r1_20261215_031033': dict(role='dev', motion='straight legs along X, return, left turn, stops',
                                  reference='user: 8, 8, 7.6 inch legs along X, return, left turn (no tape log)'),
    'Demo1_r1_20261215_001718': dict(role='dev', motion='6-stop grid route, turns in place',
                                     reference='user grid targets at stops (60 cm grid); UWB fixes available'),
    'sdd_r1_20261215_033822': dict(role='val', motion='X legs then sideways -Y slide while facing +X',
                                   reference='user: IMU faced +X, moved -Y; X stops approx; no tape log'),
    'Demo1_r1_20261215_002825': dict(role='val', motion='10-stop grid route (second Demo1 run)',
                                     reference='grid targets inferred from UWB; initial heading inferred -90 deg'),
    'sd_r1_20261215_033313': dict(role='holdout', motion='unknown short test before sdd (same day)',
                                  reference='none'),
    'Imucodex_r1_20261215_030318': dict(role='holdout', motion='unknown (IMU test, same day)', reference='none'),
    'sondeneme1_r1_20261214_211125': dict(role='regression', motion='rest/move check 130 s', reference='none'),
    'sondeneme_r1_20261214_211102': dict(role='regression', motion='short check', reference='none'),
    'Raw_test1_r1_20261214_205132': dict(role='regression', motion='short raw check', reference='none'),
    'Raw_test1_1_r1_20261214_205207': dict(role='regression', motion='short raw check', reference='none'),
    'imu_first_r1_20261210_232417': dict(role='regression', motion='first IMU session; startup fails (moved)',
                                         reference='none'),
    'imu_test_r1_20261210_234806': dict(role='regression', motion='IMU test', reference='none'),
    'imu_test2_r1_20261210_234913': dict(role='regression', motion='IMU test', reference='none'),
}

GYRO_FS_DPS = 250.0

# Operator excluded everything after the second forward stop. Use session
# time, not the estimator clock (which restarted about 9.3 s into the file).
VALID_END_S = {'denemesel2_r1_20261215_131537': 94}


def load(name):
    """(session.json dict, list of input events in file order)."""
    folder = ROOT / name
    meta = json.loads((folder / 'session.json').read_text(encoding='utf-8'))
    events, bad = [], 0
    limit = VALID_END_S.get(name)
    with (folder / 'inputs.jsonl').open('rb') as stream:
        for line in stream:
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except ValueError:
                bad += 1
                continue
            if limit is not None and events and event['t_ns'] - events[0]['t_ns'] > limit * 10**9:
                break
            events.append(event)
    meta['_bad_input_lines'] = bad
    return meta, events


def controls(events):
    return [e for e in events if e.get('kind') == 'control']


def experiment_start(events):
    """(t_ns, init dict) of the LAST experiment_start before the first motion, or None (start = first IMU)."""
    starts = [e for e in controls(events) if e.get('name') == 'experiment_start']
    return (starts[0]['t_ns'], starts[0].get('value') or {}) if starts else None


def audit(name):
    meta, events = load(name)
    imu = [e for e in events if e.get('kind') == 'imu']
    uwb = [e for e in events if e.get('kind') == 'uwb']
    out = dict(session=name, role=SPLIT.get(name, {}).get('role', 'unlisted'))
    sensor = meta.get('imu_sensor') or {}
    out['sensor'] = sensor.get('model', 'unknown')
    rng = sensor.get('range_g') or (imu[0].get('accel_range_g') if imu and 'accel_range_g' in imu[0] else 2)
    out['range_g'] = rng
    out['dlpf'] = sensor.get('accel_dlpf')
    out['software'] = (meta.get('software') or {}).get('version')
    out['bad_lines'] = meta['_bad_input_lines']
    if not imu:
        out['imu_samples'] = 0
        return out
    t = np.array([e['t_ns'] for e in imu], dtype=np.int64)
    order_ok = bool(np.all(np.diff(t) > 0))
    ts = np.sort(t)
    dt = np.diff(ts) * 1e-6  # ms
    dur = (ts[-1] - ts[0]) * 1e-9
    out.update(imu_samples=len(imu), duration_s=round(dur, 2), rate_hz=round((len(imu) - 1) / dur, 3),
               dt_ms_p50=round(float(np.median(dt)), 3), dt_ms_p01=round(float(np.percentile(dt, 1)), 3),
               dt_ms_p99=round(float(np.percentile(dt, 99)), 3), dt_ms_max=round(float(dt.max()), 2),
               non_monotonic=int(np.sum(np.diff(t) <= 0)), time_order_ok=order_ok)
    nominal = 10.0
    gaps = np.round(dt / nominal) - 1
    out['missing_samples_est'] = int(np.sum(gaps[gaps > 0]))
    out['dropout_pct'] = round(100.0 * out['missing_samples_est'] / (len(imu) + out['missing_samples_est']), 3)
    out['gaps_over_50ms'] = int(np.sum(dt > 50))
    a = np.array([e['acc_g'] for e in imu], dtype=float)
    w = np.array([e['gyro_dps'] for e in imu], dtype=float)
    lim_a = rng * (1 - 1.0 / 32768 * 2)
    out['accel_clipped'] = int(np.sum(np.any(np.abs(a) >= lim_a, axis=1)))
    out['gyro_clipped'] = int(np.sum(np.any(np.abs(w) >= GYRO_FS_DPS * (1 - 2 / 32768), axis=1)))
    out['accel_abs_max_g'] = round(float(np.abs(a).max()), 3)
    out['gyro_abs_max_dps'] = round(float(np.abs(w).max()), 2)
    # first 30 s from the experiment start: rest quality of the startup window
    xs = experiment_start(events)
    t0 = xs[0] if xs else ts[0]
    sel = (t >= t0) & (t < t0 + 30e9)
    if np.any(sel):
        out['startup_gyro_std_dps'] = round(float(np.linalg.norm(w[sel].std(axis=0))), 4)
        out['startup_acc_norm_g'] = round(float(np.linalg.norm(a[sel].mean(axis=0))), 5)
        out['startup_acc_std_g'] = round(float(np.linalg.norm(a[sel].std(axis=0))), 5)
    out['experiment_start_s'] = None if xs is None else round((xs[0] - ts[0]) * 1e-9, 3)
    out['init'] = None if xs is None else xs[1]
    sel_e = [c.get('value') for c in controls(events) if c.get('name') == 'imu_estimator']
    out['estimator_selected'] = sel_e[-1] if sel_e else None
    fus = [c.get('value') for c in controls(events) if c.get('name') == 'uwb_fusion']
    out['uwb_fusion_toggles'] = fus
    ok = 0
    for e in uwb:
        rs = (e.get('packet') or {}).get('ranges') or []
        if sum(1 for r in rs if r.get('status') == 'OK' and r.get('distance_mm') is not None) >= 3:
            ok += 1
    out['uwb_packets'] = len(uwb)
    out['uwb_packets_3plus_ok'] = ok
    # crude motion summary: fraction of 1 s windows with gyro norm std > 1 dps or accel std > 0.02 g
    k = 100
    n = len(a) // k
    if n:
        ws = w[:n * k].reshape(n, k, 3).std(axis=1)
        as_ = a[:n * k].reshape(n, k, 3).std(axis=1)
        moving = (np.linalg.norm(ws, axis=1) > 1.0) | (np.linalg.norm(as_, axis=1) > 0.02)
        out['moving_window_pct'] = round(100.0 * moving.mean(), 1)
        yaw_rate = w[:, 2] - w[sel][:, 2].mean() if np.any(sel) else w[:, 2]
        out['net_yaw_deg_raw'] = round(float(np.sum(yaw_rate) * 0.01), 1)
        out['max_yaw_rate_dps'] = round(float(np.abs(yaw_rate).max()), 1)
    return out


def audit_all():
    names = sorted(p.name for p in ROOT.iterdir() if p.is_dir() and (p / 'inputs.jsonl').exists())
    return [audit(n) for n in names]


def write_audit(path):
    rows = audit_all()
    cols = ['session', 'role', 'sensor', 'range_g', 'dlpf', 'software', 'bad_lines', 'imu_samples', 'duration_s', 'rate_hz',
            'dt_ms_p50', 'dt_ms_p01', 'dt_ms_p99', 'dt_ms_max', 'non_monotonic', 'missing_samples_est',
            'dropout_pct', 'gaps_over_50ms', 'accel_clipped', 'gyro_clipped', 'accel_abs_max_g', 'gyro_abs_max_dps',
            'startup_gyro_std_dps', 'startup_acc_norm_g', 'startup_acc_std_g', 'experiment_start_s',
            'moving_window_pct', 'net_yaw_deg_raw', 'max_yaw_rate_dps', 'uwb_packets', 'uwb_packets_3plus_ok',
            'estimator_selected', 'uwb_fusion_toggles']
    lines = ['| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)]
    for r in rows:
        lines.append('| ' + ' | '.join('' if r.get(c) is None else json.dumps(r.get(c)).strip('"') for c in cols)
                     + ' |')
    Path(path).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return rows


if __name__ == '__main__':
    import sys
    for row in audit_all():
        print(json.dumps(row))
