"""Offline Demo1 IMU diagnostic. Never feed retrospective positions to control."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from .config import UwbInsConfig
from .engine import UwbInsEngine
from localization.coordinate_system import load_config


# Times relative to session_begin, in seconds. Second route inferred from UWB.
ROUTES = {
    '001718': (
        [(120,145),(161,181),(203,211),(235,256),(281,312),(330,360)],
        [(.6,.6),(1.2,.6),(.6,-.6),(-1.8,-.6),(-3,.6),(-2.4,0)],
        [(90.6,98.6),(148,153.5),(182.4,190.5),(212.1,220.3),(257.4,264),(268.1,269.3),(313,317.4)]),
    '002825': (
        [(43,50),(55,59),(64,71),(79,89),(94,101),(123,145),(166,174),(183,184.8),(201,222),(239,243)],
        [(0,0),(0,0),(0,0),(0,-.6),(0,-.6),(1.2,1.2),(1.8,0),(-1.2,-1.2),(-2.4,-1.2),(-1.2,-1.2)],
        [(39.2,42),(50.5,53.8),(59.6,62.9),(72,77.5),(89.8,92.4),(101.1,110.9),
         (145.9,152),(174.8,182.5),(184.9,188.8),(222.4,227.2)])}


def reconstruct(t, xy, rest, counts):
    """Spread a recovery step as constant acceleration error over the preceding leg."""
    result = xy.copy()
    start = None
    for j in range(len(t)):
        if j and not 0 < t[j] - t[j-1] <= .25:
            start = None
        if j and counts[j] != counts[j-1]:
            if (start is not None and j > start + 1 and counts[j] == counts[j-1] + 1
                    and t[j] - t[start] <= 10.25):
                s = (t[start:j] - t[start]) / (t[j-1] - t[start])
                result[start:j] += s[:, None]**2 * (xy[j] - xy[j-1])
            start = None
        if rest[j]:
            start = j
    return result


def replay(path, yaw_deg=0, limit_nhc_xy=False, limit_stop_xy=False, protect_nhc_tilt=False,
           limit_accel_bias=False):
    events = [json.loads(line) for line in (path/'inputs.jsonl').read_bytes().splitlines()]
    t0 = events[0]['t_ns']
    cfg = UwbInsConfig().with_set(['mode=imu_only', 'inertial.algorithm=S3_stop_recovery',
                                   f'inertial.limit_nhc_xy={limit_nhc_xy}',
                                   f'inertial.limit_stop_xy={limit_stop_xy}',
                                   f'inertial.protect_nhc_tilt={protect_nhc_tilt}',
                                   f'inertial.limit_accel_bias={limit_accel_bias}',
                                   'uwb.latency_s=0', 'health.reorder_hold_s=0.011'])
    engine = UwbInsEngine(cfg, load_config(path/'arena.yaml'), dict(source='manual', x=0, y=0, yaw_deg=yaw_deg))

    def estimates():
        for e in sorted(events, key=lambda x: x['t_ns']):
            if e['kind'] == 'imu':
                yield from engine.submit(e)
        yield from engine.finish()

    rows = []
    speeds = []
    for r in estimates():
        if r['type'] != 'estimate' or not r.get('motion') or r.get('x') is None:
            continue
        m = r['motion']
        speeds.append(m['speed_mps'])
        rest = bool(m['stationary'] and m['stationary_s'] > .5 and m['speed_mps'] < .04)
        rows.append(((m['t_sensor_ns']-t0)*1e-9, r['x'], r['y'], rest,
                     m['counts']['stop_gravity_accepted'], r['status']))
    if engine.failed or len(rows) < 2:
        raise ValueError(engine.failed or 'Insufficient IMU estimates')
    delays = []
    missed = 0
    for i in range(1, len(rows)):
        if rows[i][4] <= rows[i-1][4]:
            continue
        delay = None
        for j in range(i, len(rows)):
            elapsed = rows[j][0] - rows[i][0]
            if elapsed > 2 or rows[j][4] != rows[i][4]:
                break
            if speeds[j] < .04:
                delay = elapsed
                break
        if delay is None:
            missed += 1
        else:
            delays.append(delay)
    print('Seconds to first speed below 0.04 m/s after recovery',
          np.round(delays, 3).tolist(), 'unresolved within 2 s', missed)
    if limit_stop_xy:
        for name in ('stop_gravity', 'zupt'):
            stats = engine.filter.nav.updater.stats.get(name, {})
            print(name, 'limited / accepted in final segment',
                  stats.get('xy_limited', 0), '/', stats.get('accepted', 0))
    if limit_nhc_xy:
        stats = engine.filter.nav.updater.stats.get('nhc', {})
        print('NHC updates limited / accepted in final segment',
              stats.get('xy_limited', 0), '/', stats.get('accepted', 0))
    nav = engine.filter.nav
    print('Final residual accel bias (body m/s^2)', np.round(nav.state.ba_ins, 6).tolist())
    if limit_accel_bias:
        print('Accel bias limits by observation in final segment',
              {name: st.get('bias_limited', 0) for name, st in nav.updater.stats.items()})
    return t0, rows


def score(t, xy, windows, targets, intervals, u):
    medians = []
    for lo, hi in windows:
        points = xy[(t >= lo) & (t < hi)]
        if not len(points):
            raise ValueError(f'Missing stop at {lo} s')
        medians.append(np.median(points, axis=0))
    errors = np.subtract(medians, targets)
    delta = np.diff(errors, axis=0, prepend=np.zeros((1, 2)))
    samples = u[np.logical_or.reduce([(u[:, 0] >= a) & (u[:, 0] < b) for a, b in intervals])]
    samples = samples[(samples[:, 0] >= t[0]) & (samples[:, 0] <= t[-1])]
    if not len(samples):
        raise ValueError('No overlapping UWB positions')
    interp = np.column_stack([np.interp(samples[:, 0], t, axis) for axis in xy.T])
    def rms(v):
        return round(float(np.sqrt(np.mean(np.sum(v*v, axis=1)))), 4)
    return dict(stop_rmse_m=rms(errors), leg_error_xy_m=delta.round(3).tolist(),
                moving_uwb_rms_m=rms(interp-samples[:, 1:]), uwb_samples=len(samples),
                peak_step_m=round(float(np.linalg.norm(np.diff(xy, axis=0), axis=1).max()), 4))


def peak_displacement(t, xy, seconds):
    """Largest endpoint distance over a fixed horizon at recorded start times."""
    end = t + seconds
    keep = end <= t[-1]
    if not np.any(keep):
        return None
    endpoint = np.column_stack([np.interp(end[keep], t, axis) for axis in xy.T])
    return round(float(np.linalg.norm(endpoint - xy[keep], axis=1).max()), 4)


def quarter_turns(xy):
    """Compare fixed frame hypotheses about the Demo1 origin, without fitting a trajectory."""
    x, y = xy.T
    return {0: xy, -90: np.column_stack((y, -x)), 90: np.column_stack((-y, x)), 180: -xy}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', type=Path)
    parser.add_argument('--csv', type=Path)
    parser.add_argument('--limit-accel-bias', action='store_true', help='Limit each accelerometer bias step to 0.01 m/s^2')
    parser.add_argument('--protect-nhc-tilt', action='store_true', help='Block direct tilt corrections from NHC')
    parser.add_argument('--limit-nhc-xy', action='store_true', help='Limit each direct NHC XY correction to 0.20 m')
    parser.add_argument('--limit-stop-xy', action='store_true', help='Limit each gravity and ZUPT XY correction to 0.30 m')
    parser.add_argument('--yaw-deg', type=int, choices=(0, -90, 90, 180), default=0,
                        help='Override the initial yaw for this replay only')
    args = parser.parse_args()
    path = args.session
    route = ROUTES[path.name.split('_')[-1]]
    t0, rows = replay(path, args.yaw_deg, args.limit_nhc_xy, args.limit_stop_xy, args.protect_nhc_tilt,
                      args.limit_accel_bias)
    print('Experimental NHC tilt protection', args.protect_nhc_tilt)
    print('Experimental stop XY limit enabled', args.limit_stop_xy)
    print('Experimental NHC XY limit enabled', args.limit_nhc_xy)
    t, x, y, rest, counts = np.array([r[:5] for r in rows]).T
    if np.any(np.diff(t) <= 0):
        raise ValueError('Non-monotonic IMU time')
    raw = np.column_stack((x, y))
    corrected = reconstruct(t, raw, rest, counts)
    # Only evaluation uses the logged UWB positions.
    with (path/'outputs.jsonl').open(encoding='utf8') as f:
        u = np.array([((r['t_ns']-t0)*1e-9, r['x_m'], r['y_m']) for r in map(json.loads, f)
                      if r['kind'] == 'estimate' and r.get('x_m') is not None and r.get('y_m') is not None])
    if not len(u):
        raise ValueError('No UWB samples')
    print('Diagnostic only, including INVALID estimates. UWB and inferred 002825 stops are proxies.')
    print('Initial yaw (deg)', args.yaw_deg)
    peak = 1 + np.argmax(np.linalg.norm(np.diff(raw, axis=0), axis=1))
    print('Peak step ends at (s)', round(float(t[peak]), 3),
          'stop gravity counter change', int(counts[peak] - counts[peak-1]))
    print('Whole-run peak displacement (m) by interval (s)',
          {s: peak_displacement(t, raw, s) for s in (.1, 1.)})
    for angle, rotated in quarter_turns(raw).items():
        metrics = score(t, rotated, *route, u)
        print('Additional XY rotation (deg)', angle, 'stop RMSE (m)', metrics['stop_rmse_m'],
              'moving UWB RMS (m)', metrics['moving_uwb_rms_m'])
    for name, xy in [('causal', raw), ('offline', corrected)]:
        print(name, json.dumps(score(t, xy, *route, u)))
    if path.name.endswith('002825'):
        stop = raw[(t >= 252) & (t < 259)]
        if len(stop):
            closure = np.median(stop, axis=0)
            print('Return to origin, 252-259 s, separate from ten-stop score',
                  closure.round(3), round(float(np.linalg.norm(closure)), 3), 'm')
    if args.csv:
        with args.csv.open('x', newline='', encoding='utf8') as f:
            writer = csv.writer(f)
            writer.writerow(['time_s','x_m','y_m','rest','recoveries','status','offline_x_m','offline_y_m'])
            for row, point in zip(rows, corrected):
                writer.writerow((*row, *point))


if __name__ == '__main__':
    main()
