"""IMU-only replay of recorded sessions or synthetic event lists through the live engine (fusion.uwb_ins).

The engine, filter and navigator are exactly those of the live page (UwbInsEngine, mode=imu_only). Only IMU events
are submitted: UWB packets, the recorded estimates and any reference are never given to the estimator. The trace is
sampled at every estimate record (health.output_period_s, 20 Hz) and reads the navigator state read-only.
"""
import math
import time

import numpy as np

from ..uwb_ins.config import UwbInsConfig
from ..uwb_ins.engine import UwbInsEngine
from . import sessions

TRACE_FIELDS = ('t', 'x', 'y', 'z', 'yaw', 'vx', 'vy', 'vz', 'speed', 'stationary', 'zupt', 'zupt_skip', 'zaru',
                'nhc_acc', 'bax', 'bay', 'baz', 'bgx', 'bgy', 'bgz', 'p_stat', 'c_lat', 'state', 'recovery')


def config(algorithm, sets=()):
    return UwbInsConfig().with_set(['mode=imu_only', f'inertial.algorithm={algorithm}', 'uwb.latency_s=0',
                                    'health.reorder_hold_s=0.011', *sets])


def session_inputs(name):
    """(IMU events sorted by time from the experiment start, start pose dict, t0_ns, arena path)."""
    meta, events = sessions.load(name)
    xs = sessions.experiment_start(events)
    imu = sorted((e for e in events if e.get('kind') == 'imu'), key=lambda e: e['t_ns'])
    if xs is not None:
        t0, init = xs
        imu = [e for e in imu if e['t_ns'] >= t0]
    else:
        t0, init = imu[0]['t_ns'], (meta.get('init') or {})
    start = dict(source='manual', x=float(init.get('x0_m') or 0.0), y=float(init.get('y0_m') or 0.0),
                 yaw_deg=float(init.get('yaw0_deg') or 0.0))
    return imu, start, t0, sessions.ROOT / name / 'arena.yaml'


class Trace:
    def __init__(self):
        self.rows = []
        self.cpu_ns = []
        self.failed = None
        self.counts = {}
        self.records = 0

    def array(self, name):
        i = TRACE_FIELDS.index(name)
        return np.array([r[i] for r in self.rows], dtype=float)

    def as_dict(self):
        return {k: self.array(k) for k in TRACE_FIELDS}


def _row(t, rec, nav, dc):
    """One trace row; ``dc`` = aid-count increments since the previous record (all samples, not decimated)."""
    from algorithms.baseline_ins import quaternion as quat
    s = nav.state
    m = rec.get('motion') or {}
    diag = getattr(nav, 'adaptive_diag', None)
    d = diag() if callable(diag) else {}
    yaw = math.degrees(quat.to_euler(s.q)[2])
    return (t, rec.get('x', math.nan), rec.get('y', math.nan), float(s.p[2]),
            rec.get('yaw_deg', yaw) if rec.get('yaw_deg') is not None else yaw,
            float(s.v[0]), float(s.v[1]), float(s.v[2]), math.sqrt(sum(v * v for v in s.v)),
            float(bool(m.get('stationary'))), float(dc.get('zupt_accepted', 0)),
            float(dc.get('zupt_due', 0) - dc.get('zupt_accepted', 0) - dc.get('zupt_rejected', 0)),
            float(dc.get('zaru_accepted', 0)), float(dc.get('nhc_accepted', 0)),
            *[float(x) for x in s.ba_ins], *[float(x) for x in s.bg_ins],
            float(d.get('p_stationary', math.nan)), float(d.get('lateral_confidence', math.nan)),
            float(d.get('state_code', math.nan)), float(d.get('recovery_code', math.nan)))


def run_events(imu_events, start, arena_path, algorithm, sets=(), t0_ns=None, emit_every=1, timing=False):
    """Replay IMU events; returns a Trace. ``emit_every`` thins the trace (1 = every 20 Hz record)."""
    from localization.coordinate_system import load_config as load_arena
    cfg = config(algorithm, sets)
    engine = UwbInsEngine(cfg, load_arena(arena_path), start)
    tr = Trace()
    t0 = imu_events[0]['t_ns'] if t0_ns is None else t0_ns
    k = 0
    perf = time.perf_counter_ns
    prev = {}

    def take(records):
        nonlocal k, prev
        for rec in records:
            if rec.get('type') != 'estimate' or rec.get('x') is None:
                continue
            nav = engine.filter.nav
            if nav is None or engine.filter.last_out is None:
                continue
            k += 1
            if k % emit_every == 0:
                now = dict(nav.aid_counts)
                dc = {key: now[key] - prev.get(key, 0) for key in now}
                prev = now
                t = (engine.filter.last_out.t_sensor_ns - t0) * 1e-9
                tr.rows.append(_row(t, rec, nav, dc))

    for e in imu_events:
        if timing:
            a = perf()
            recs = engine.submit(e)
            tr.cpu_ns.append(perf() - a)
        else:
            recs = engine.submit(e)
        take(recs)
    take(engine.finish())
    tr.failed = engine.failed
    nav = engine.filter.nav
    tr.counts = dict(nav.aid_counts) if nav is not None else {}
    tr.engine = engine
    return tr


def run_session(name, algorithm, sets=(), timing=False):
    imu, start, t0, arena = session_inputs(name)
    return run_events(imu, start, arena, algorithm, sets, t0_ns=t0, timing=timing)
