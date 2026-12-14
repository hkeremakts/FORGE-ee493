"""Synthetic UWB + IMU inputs with known truth, in the recorded event format (fusion/timebase.py envelope).

IMU: the IMU stages' own trajectories and raw-stream generator (raptor/IMU analysis/comparative_evaluation held-out
family, 30 s at rest first, profile-B raw offsets, noise, bias walk) - the same inputs S1-S6 were compared on.
UWB: per-anchor ranges from the TRUE 3-D tag antenna position (IMU position + R l_tag) in the RAPTOR packet format
of raptor/UWB/localization/simulation.py, 5 Hz (as the recorded sessions), white noise and a constant per-anchor
bias, receive latency and jitter, then the scenario's faults. Synthetic results validate the implementation and
the fault handling, not physical accuracy.

Scenarios (one fault family each; times are fractions of the moving part after the 30 s rest):
  static            first 120 s of the stationary IMU development scenario 01 (90 s after the start), clean UWB
  dynamic           clean UWB
  dropout           10 % random packet loss, one anchor 30 % loss, total UWB outage of 10 s at 40 %
  nlos              anchor 2 +0.6 m (+-0.2 m) NLOS excess for 12 s at 30 %; 1 % outliers +1.5..3 m on any anchor
  anchor_mismatch   anchor 3 surveyed 0.4 m / -0.3 m off (filter and UWB-only both believe the wrong position)
  anchor_relocation anchor 1 moved 0.8 m at 30 %; corrected survey sent (control event) at 60 %
  delay             latency 60 ms + U(0, 30) ms (60 ms compensated), 5 % of packets 0.3 s late (beyond the hold)
  init_error        start yaw off by 25 deg (sigma 30 deg), position from the UWB mean at rest
"""
import math
import random

import numpy as np

from . import inertial  # noqa: F401  (puts raptor/IMU on sys.path)

UWB_PERIOD_S = 0.2
NOISE_M = 0.05
BIAS_M = 0.03
LATENCY_S = 0.02
JITTER_S = 0.01
TAG_LEVER_M = (-0.10, 0.0, 0.25)       # IMU -> tag antenna, body (forward, left, up)
SCENARIOS = ('static', 'dynamic', 'dropout', 'nlos', 'anchor_mismatch', 'anchor_relocation', 'delay', 'init_error')
T_BASE_NS = 1_000_000_000_000


class Case:
    """Events (arrival order) + truth for one scenario on one trajectory."""

    def __init__(self, **kw):
        self.__dict__.update(kw)

    def truth_at(self, t_ns):
        """Truth (imu_xy, tag_xy, yaw) at an event time (nearest IMU sample)."""
        k = int(np.clip(np.searchsorted(self.t_truth, t_ns), 0, len(self.t_truth) - 1))
        return self.imu_xy[k], self.tag_xy[k], self.yaw[k]


def trajectory(ident):
    """(key, SyntheticRun, NHC lever arm) of a held-out trajectory, or the stationary development scenario."""
    from analysis.comparative_evaluation import study as cmp
    if ident == 'static':
        return cmp.case(('s2_development', '01'))[:3]
    key, run, lever, *_ = cmp.case(('held_out', int(ident)))
    return key, run, lever


def arena_document(xy, tag_z, margin=1.5):
    """Arena in metres around the trajectory, anchors at the corners at two heights (non-coplanar)."""
    lo, hi = xy.min(axis=0) - margin, xy.max(axis=0) + margin
    hi = np.maximum(hi, lo + 4.0)
    z = (2.0, 1.2, 2.0, 1.2)
    corners = ((hi[0], hi[1]), (lo[0], hi[1]), (lo[0], lo[1]), (hi[0], lo[1]))
    return {'coordinate_system': {'units': 'm', 'origin': [float(lo[0]), float(lo[1])],
                                  'width': float(hi[0] - lo[0]), 'height': float(hi[1] - lo[1])},
            'tag_id': 2, 'set_id': 1, 'tag_z': float(tag_z),
            'anchors': {i + 1: {'x': float(c[0]), 'y': float(c[1]), 'z': z[i]} for i, c in enumerate(corners)},
            'processing': {'range_method': 'raw'}, 'solver': {'name': 'nls', 'residual_limit': 0.15}}


def build(scenario, ident, seed=0):
    from analysis import synthetic_motion as sm
    from analysis.aided_evaluation.synthetic_eval import _profile
    from analysis.navigation_evaluation.synthetic_suite import GYRO_OFFSET
    from localization.coordinate_system import parse_config
    if scenario not in SCENARIOS:
        raise ValueError(f'unknown scenario {scenario!r}; choose one of {", ".join(SCENARIOS)}')
    key, run, lever = trajectory('static' if scenario == 'static' else ident)
    rng = random.Random(f'{scenario}/{key}/{seed}')
    t_rel = np.asarray(run.t_ns, dtype=np.int64)
    limit = len(t_rel) if scenario != 'static' else min(len(t_rel), int(120e9 / run.period_ns))
    P = np.asarray(run.truth_p[:limit], dtype=float)
    R = np.asarray(run.truth_R[:limit], dtype=float)
    l_tag = np.array(TAG_LEVER_M)
    tag = P + R @ l_tag
    offset = -0.5 * (tag[:, :2].min(axis=0) + tag[:, :2].max(axis=0))
    tag[:, :2] += offset
    imu = P[:, :2] + offset
    yaw = np.arctan2(R[:, 1, 0], R[:, 0, 0])
    t_truth = T_BASE_NS + t_rel[:limit]
    doc = arena_document(tag[:, :2], float(tag[run.nav_start_index, 2]))
    believed = parse_config(doc)
    true_anchors = {i: np.array([a.x, a.y, a.z]) for i, a in believed.anchors.items()}
    controls = []
    nav0 = t_truth[run.nav_start_index]
    span = t_truth[-1] - nav0

    def at(frac):
        return int(nav0 + frac * span)

    if scenario == 'anchor_mismatch':
        d = dict(doc, anchors=dict(doc['anchors']))
        a3 = dict(d['anchors'][3])
        a3['x'] += 0.4
        a3['y'] -= 0.3
        d['anchors'][3] = a3
        believed = parse_config(d)
        doc = d
    if scenario == 'anchor_relocation':
        moved = true_anchors[1] + np.array([-0.8 / math.sqrt(2), -0.8 / math.sqrt(2), 0.0])
        d = dict(doc, anchors=dict(doc['anchors']))
        d['anchors'][1] = {'x': float(moved[0]), 'y': float(moved[1]), 'z': float(moved[2])}
        controls.append({'kind': 'control', 'seq': 0, 't_ns': at(0.6), 'name': 'uwb_ins_arena', 'value': d})

    # --- IMU events (sensor-time stamps; arrival in order) ---
    raws = sm.raw_stream(run, _profile(), GYRO_OFFSET)
    events = []
    G = 9.80665
    for r in raws:
        if r.t_sensor_ns >= t_rel[limit - 1] + 1:
            break
        t = T_BASE_NS + r.t_sensor_ns
        events.append((t, {'kind': 'imu', 'seq': r.sample_id, 't_ns': t, 't_recv_ns': t,
                           'acc_g': [a / G for a in r.accel_m_s2], 'gyro_dps': [math.degrees(w) for w in r.gyro_rad_s]}))

    # --- UWB packets ---
    bias = {i: rng.uniform(-BIAS_M, BIAS_M) for i in true_anchors}
    latency, jitter, late_p = LATENCY_S, JITTER_S, 0.0
    if scenario == 'delay':
        latency, jitter, late_p = 0.06, 0.03, 0.05
    seq = 0
    t = t_truth[0] + int(0.05e9)
    while t < t_truth[-1]:
        k = int(np.searchsorted(t_truth, t))
        k = min(k, len(t_truth) - 1)
        pos = tag[k]
        anchors = dict(true_anchors)
        if scenario == 'anchor_relocation' and t >= at(0.3):
            anchors[1] = moved
        ranges = []
        drop_all = scenario == 'dropout' and at(0.4) <= t < at(0.4) + int(10e9)
        for i in sorted(anchors):
            r = float(np.linalg.norm(pos - anchors[i])) + bias[i] + rng.gauss(0.0, NOISE_M)
            lost = drop_all or (scenario == 'dropout' and (rng.random() < 0.10 or (i == 4 and rng.random() < 0.3)))
            if scenario == 'nlos':
                if i == 2 and at(0.3) <= t < at(0.3) + int(12e9):
                    r += 0.6 + rng.uniform(-0.2, 0.2)
                if rng.random() < 0.01:
                    r += rng.uniform(1.5, 3.0)
            if lost:
                ranges.append({'anchor_id': i, 'distance_mm': None, 'status': 'TIMEOUT', 'timestamp_ms': None})
            else:
                ranges.append({'anchor_id': i, 'distance_mm': max(0, int(round(r * 1000))), 'status': 'OK',
                               'timestamp_ms': int(t / 1e6) - 10})
        packet = {'tag_id': 2, 'set_id': 1, 'sequence': seq, 'timestamp_ms': int(t / 1e6), 'ranges': ranges}
        recv = t + int((latency + rng.uniform(0.0, jitter)) * 1e9)
        arrival = recv + (int(0.3e9) if rng.random() < late_p else 0)
        events.append((arrival, {'kind': 'uwb', 'seq': seq, 't_ns': int(recv), 't_recv_ns': int(recv), 'packet': packet}))
        seq += 1
        t += int(UWB_PERIOD_S * 1e9)
    for c in controls:
        events.append((c['t_ns'], c))
    events.sort(key=lambda e: e[0])

    # --- start pose ---
    k0 = run.nav_start_index
    if scenario == 'init_error':
        start = {'source': 'uwb', 'yaw_deg': math.degrees(yaw[k0]) + 25.0, 'yaw_sigma_deg': 30.0}
    else:
        start = {'source': 'manual', 'x': float(tag[k0, 0] + rng.gauss(0.0, 0.03)),
                 'y': float(tag[k0, 1] + rng.gauss(0.0, 0.03)),
                 'yaw_deg': math.degrees(yaw[k0]) + rng.gauss(0.0, 2.0)}
    windows = {'dropout': (at(0.4), at(0.4) + int(10e9)), 'nlos': (at(0.3), at(0.3) + int(12e9)),
               'anchor_relocation': (at(0.3), at(0.6))}
    return Case(scenario=scenario, key=key, events=[e for _, e in events], arena=believed, arena_doc=doc,
                start=start, t_truth=t_truth, imu_xy=imu, tag_xy=tag[:, :2], yaw=yaw, period_ns=run.period_ns,
                nav_start_ns=int(nav0), end_ns=int(t_truth[-1]), window=windows.get(scenario),
                uwb_latency_s=latency, tag_lever_m=TAG_LEVER_M, nhc_lever_m=tuple(lever))
