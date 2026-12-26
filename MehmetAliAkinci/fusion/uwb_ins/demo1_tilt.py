"""Offline Demo1 tilt sensitivity, with no reference positions or UWB updates."""
import argparse
import json
import math
from pathlib import Path

import numpy as np

from .config import UwbInsConfig
from .engine import UwbInsEngine
from algorithms.baseline_ins.quaternion import to_matrix
from localization.coordinate_system import load_config


def tilt_effect(times, vertical, force):
    """First-order velocity contribution if final apparent tilt grew linearly.

    The measured vertical specific force weights the instantaneous projection.
    This is a sensitivity calculation with no feedback from subsequent updates.
    """
    t = np.asarray(times, dtype=float)
    z = np.asarray(vertical, dtype=float)
    if len(t) < 2 or z.shape != t.shape or np.any(np.diff(t) <= 0) or force[2] <= 0:
        raise ValueError('Need increasing sample times and positive final vertical force')
    slope = np.asarray(force[:2]) / force[2]
    weight = z * (t - t[0]) / (t[-1] - t[0])
    integral = np.sum(np.diff(t) * (weight[1:] + weight[:-1]) * .5)
    return math.degrees(math.atan(np.linalg.norm(slope))), slope * integral


def audit(path, yaw, protect=False):
    cfg = UwbInsConfig().with_set(['mode=imu_only', 'inertial.algorithm=S3_stop_recovery',
                                   f'inertial.protect_nhc_tilt={protect}',
                                   'inertial.limit_nhc_xy=true', 'health.reorder_hold_s=0.011'])
    engine = UwbInsEngine(cfg, load_config(path/'arena.yaml'), dict(source='manual', x=0, y=0, yaw_deg=yaw))
    events = [json.loads(line) for line in (path/'inputs.jsonl').read_bytes().splitlines()]
    t0 = events[0]['t_ns']
    nav = engine.filter.nav
    original = nav._stop_gravity
    segment, rows = [], []

    def observe(sample, det):
        now = sample.t_sensor_ns
        if sample.quality.missing_before:
            segment.clear()
        if segment and nav._last_rest_ns == segment[-1][0]:
            segment[:] = segment[-1:]
        segment.append((now, nav._f_nav_prev[2]))
        state = nav.state
        v = np.array(state.v[:2])
        q, bias = tuple(state.q), tuple(state.ba_ins)
        accepted = original(sample, det)
        if accepted:
            mean = np.asarray(nav.detector.sf) / len(nav.detector.buf)
            force = np.asarray(to_matrix(q)) @ (mean - bias)
            if len(segment) >= 2 and segment[0][0] == nav._last_rest_ns:
                times, vertical = zip(*segment)
                angle, dv = tilt_effect((np.asarray(times)-times[0])*1e-9, vertical, force)
                rows.append(((now-t0)*1e-9, (now-times[0])*1e-9, angle, np.linalg.norm(force[:2]),
                             np.linalg.norm(v), np.linalg.norm(v-dv)))
            segment.clear()
        return accepted

    nav._stop_gravity = observe
    for e in sorted(events, key=lambda e: e['t_ns']):
        if e['kind'] == 'imu':
            engine.submit(e)
    engine.finish()
    if engine.failed or not rows:
        raise ValueError(engine.failed or 'No complete recovery windows')
    print('end_s duration_s equivalent_deg residual_mps2 speed_mps hypothetical_speed_mps')
    for row in rows:
        print(*np.round(row, 4))
    data = np.array(rows)
    print('complete / accepted', len(rows), nav.aid_counts['stop_gravity_accepted'],
          'lower hypothetical speed', int(sum(data[:,5] < data[:,4])),
          'median equivalent deg', round(float(np.median(data[:,2])), 3))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', type=Path)
    parser.add_argument('--yaw-deg', type=float, default=0.)
    parser.add_argument('--protect-nhc-tilt', action='store_true')
    args = parser.parse_args()
    audit(args.session, args.yaw_deg, args.protect_nhc_tilt)
