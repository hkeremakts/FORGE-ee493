"""Offline Demo1 002825. Isolate NHC effects with identical pre-leg states."""
import argparse
import copy
import json
from pathlib import Path

import numpy as np

from .config import UwbInsConfig
from .engine import UwbInsEngine
from algorithms.baseline_ins.quaternion import to_euler, to_matrix
from localization.coordinate_system import load_config


def trace(engine, events, t0, nhc):
    branch = copy.deepcopy(engine)
    nav = branch.filter.pipe.navigator
    nav.nhc_enabled = nhc
    before, y0 = nav.state.p[:2]
    aid, epoch = nav._aid, nav._nhc_epoch
    rows = []

    def observe_nhc(sample):
        x, vx = nav.state.p[0], nav.state.v[0]
        result = epoch(sample)
        rows[-1].extend([nav.state.p[0]-x, nav.state.v[0]-vx])
        return result

    # The Z term is one part of the rotated specific force, not a tilt error estimate.
    # For a -90 degree frame hypothesis the original dy equals the rotated dx.
    def observe(sample):
        state = nav.state
        force = np.asarray(sample.accel_m_s2) - state.ba_ins
        rot = np.asarray(to_matrix(state.q))
        rows.append([(sample.t_sensor_ns-t0)*1e-9, *np.degrees(to_euler(state.q)),
                     nav._a_prev[0], rot[0, 2]*force[2]])
        changed = aid(sample)
        if not nhc:
            rows[-1].extend([0., 0.])
        rows[-1].extend([state.p[0]-before, state.v[0], state.p[1]-y0])
        return changed

    nav._aid, nav._nhc_epoch = observe, observe_nhc
    for event in events:
        branch._process(event)
    if branch.failed or not rows:
        raise ValueError(branch.failed or 'No integrated IMU samples')
    return np.array(rows)


def raw_stats(segment, t0, sec):
    samples = [e for e in segment if sec <= (e['t_ns']-t0)*1e-9 < sec+1]
    z = np.array([e['acc_g'][2] for e in samples])
    return [np.mean([e['gyro_dps'][2] for e in samples]), z.max(), np.sum(z >= 32767/16384)]


def run(path):
    if not path.name.endswith('002825'):
        raise ValueError('Leg windows are specific to Demo1 002825')
    events = [json.loads(line) for line in (path/'inputs.jsonl').read_bytes().splitlines()]
    t0 = events[0]['t_ns']
    imu = sorted((e for e in events if e['kind'] == 'imu'), key=lambda e: e['t_ns'])
    cfg = UwbInsConfig().with_set(['mode=imu_only', 'inertial.algorithm=S3_stop_recovery'])
    engine = UwbInsEngine(cfg, load_config(path/'arena.yaml'), dict(source='manual', x=0, y=0, yaw_deg=0))
    with (path/'outputs.jsonl').open(encoding='utf8') as f:
        uwb = np.array([((r['t_ns']-t0)*1e-9, r['x_m'], r['y_m']) for r in map(json.loads, f)
                        if r['kind'] == 'estimate' and r.get('source') == 'uwb' and r.get('x_m') is not None])
    i = 0
    for start, end in [(100, 114), (174, 184)]:
        while imu[i]['t_ns'] < t0 + start*10**9:
            engine._process(imu[i])
            i += 1
        segment = [e for e in imu[i:] if e['t_ns'] < t0 + end*10**9]
        a = trace(engine, segment, t0, True)
        b = trace(engine, segment, t0, False)
        u0 = np.median(uwb[(uwb[:,0] >= start-1) & (uwb[:,0] < start),1])
        print('sec roll_deg pitch_deg yaw_deg ax_mps2 z_term_mps2 nhc_dx_m nhc_dvx_mps dx_m vx_mps dx_rot_minus90_m no_nhc_dx_m median_uwb_dx_m raw_gz_dps peak_z_g z_max_count')
        for sec in range(start,end):
            z = a[(a[:,0] >= sec) & (a[:,0] < sec+1)]
            v = b[(b[:,0] >= sec) & (b[:,0] < sec+1)]
            u = uwb[(uwb[:,0] >= sec) & (uwb[:,0] < sec+1),1]
            print(sec, *np.round([*z[-1,1:4], *z[:,4:6].mean(0), *z[:,6:8].sum(0),
                                  *z[-1,8:], v[-1,8], np.median(u)-u0, *raw_stats(segment, t0, sec)], 3), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', type=Path)
    run(parser.parse_args().session)
