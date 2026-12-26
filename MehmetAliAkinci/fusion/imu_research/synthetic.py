"""Synthetic IMU scenarios with exact truth for the IMU-only research benchmark (simulation only).

Truth comes from the analytic trajectories of raptor/IMU/analysis/synthetic_motion.py (EulerTrajectory for the hand
board: independent position and attitude; PlanarRobotTrajectory for robot-like constant-speed driving). The truth is
corrupted with an MPU6500-like error model and written as session-format IMU events (acc_g, gyro_dps, Pi-like
timestamps) that go through the same engine as the recordings. Truth never enters the estimator.

Error model per seed (values from the measured characterisation, see OVERNIGHT_IMU_RESEARCH.md):
  white noise    gyro (0.066, 0.056, 0.066) deg/s, accel (0.011, 0.011, 0.018) m/s^2 per axis and sample (100 Hz,
                 DLPF 3; measured on Raw_test1, sondeneme and cp at rest; lag-1 correlation <= 0.11);
  residual bias  accel U(-0.06, 0.06) m/s^2 per axis after calibration (filter estimates reached 0.07 m/s^2);
                 gyro turn-on offset U(-1.2, 1.2) deg/s (removed by the 30 s startup window), drift 0;
  scale/coupling gyro scale U(-1, 1) %, gyro cross-axis U(-1, 1) % (datasheet +-2 %), accel scale U(-0.3, 0.3) %;
  quantisation   16384 or 8192 LSB/g, 131 LSB/(deg/s); clipping at the range;
  timestamps     read time = grid + U(0, 3) ms (the Pi read midpoint; recordings p99 dt about 13 ms).
These are assumptions for a simulation; perfect-IMU results are never reported as performance.
"""
import math
import random
from dataclasses import dataclass, field

import numpy as np

from ..uwb_ins import inertial  # noqa: F401  (puts raptor/IMU on sys.path)
from ..uwb_ins.engine import G

PREFIX_S = 35.0
PERIOD_NS = 10_000_000
T_BASE_NS = 100_000_000_000


@dataclass
class Scenario:
    key: str
    name: str
    kind: str                 # board (Euler) | robot (planar)
    segments: tuple
    tags: tuple = ()          # board | robot | lateral | turn | cruise | stop | rest | stress
    vibration: tuple = ()     # (t0, t1, accel amplitude m/s^2, gyro amplitude deg/s, frequency Hz)
    accel_bias_step: tuple = None   # (t, (dx, dy, dz) m/s^2)
    gyro_bias_step: tuple = None    # (t, (dx, dy, dz) deg/s)
    jitter_ms: float = 3.0
    gaps: tuple = ()          # (t, duration s)
    range_g: int = 4
    description: str = ''


def _board(segs):
    """Euler ramps from segments; returns (duration, scalars dict, rest intervals)."""
    from analysis import synthetic_motion as sm
    ramps = {k: [] for k in ('x', 'y', 'z', 'roll', 'pitch', 'yaw')}
    t, yaw = 0.0, 0.0
    for seg in segs:
        kind = seg[0]
        if kind == 'wait':
            t += seg[1]
            continue
        if kind in ('fwd', 'lat'):
            d, T = seg[1], seg[2]
            ang = yaw if kind == 'fwd' else yaw + math.pi / 2
            ramps['x'].append((t, T, d * math.cos(ang)))
            ramps['y'].append((t, T, d * math.sin(ang)))
        elif kind == 'turn':
            T = seg[2]
            ramps['yaw'].append((t, T, math.radians(seg[1])))
            yaw += math.radians(seg[1])
        elif kind == 'fwd_turn':      # straight-line displacement while the board rotates (board only)
            d, deg, T = seg[1], seg[2], seg[3]
            ramps['x'].append((t, T, d * math.cos(yaw)))
            ramps['y'].append((t, T, d * math.sin(yaw)))
            ramps['yaw'].append((t, T, math.radians(deg)))
            yaw += math.radians(deg)
        elif kind == 'tilt':
            T = seg[3]
            ramps['roll'].append((t, T, math.radians(seg[1])))
            ramps['pitch'].append((t, T, math.radians(seg[2])))
        elif kind == 'lift':
            ramps['z'].append((t, seg[2], seg[1]))
            T = seg[2]
        else:
            raise ValueError(kind)
        t += T
    sc = {k: sm.Scalar(ramps=tuple(v)) for k, v in ramps.items()}
    return t, sm.EulerTrajectory(t, name='board', **sc)


def _robot(segs):
    """Planar speed/heading ramps: ('acc', dv, T), ('cruise', T), ('turn', deg, T), ('wait', T)."""
    from analysis import synthetic_motion as sm
    sp, hd = [], []
    t = 0.0
    for seg in segs:
        kind = seg[0]
        if kind in ('wait', 'cruise'):
            t += seg[1]
            continue
        if kind == 'acc':
            sp.append((t, seg[2], seg[1]))
        elif kind == 'turn':
            hd.append((t, seg[2], math.radians(seg[1])))
        else:
            raise ValueError(kind)
        t += seg[2]
    return t, sm.PlanarRobotTrajectory(t, sm.Scalar(ramps=tuple(sp)), sm.Scalar(ramps=tuple(hd)), name='robot')


W, W2 = ('wait', 3.0), ('wait', 5.0)
SCENARIOS = [
    Scenario('Z01', 'static_60s', 'board', (('wait', 60.0),), ('rest',)),
    Scenario('Z02', 'static_300s', 'board', (('wait', 300.0),), ('rest', 'long')),
    Scenario('Z03', 'forward_60cm', 'board', (W, ('fwd', 0.6, 3.0), W2), ('board', 'stop')),
    Scenario('Z04', 'backward_60cm', 'board', (W, ('fwd', -0.6, 3.0), W2), ('board', 'stop')),
    Scenario('Z05', 'slide_right_1m', 'board', (W, ('lat', -1.0, 4.0), W2), ('board', 'lateral')),
    Scenario('Z06', 'slide_left_1m', 'board', (W, ('lat', 1.0, 4.0), W2), ('board', 'lateral')),
    Scenario('Z07', 'turn_90', 'board', (W, ('turn', 90, 3.0), W2), ('board', 'turn')),
    Scenario('Z08', 'turn_180', 'board', (W, ('turn', 180, 4.0), W2), ('board', 'turn')),
    Scenario('Z09', 'turn_360', 'board', (W, ('turn', 360, 6.0), W2), ('board', 'turn')),
    Scenario('Z10', 'forward_then_turn', 'board', (W, ('fwd', 0.6, 3.0), W, ('turn', 90, 3.0), W2),
             ('board', 'turn')),
    Scenario('Z11', 'turn_then_forward', 'board', (W, ('turn', 90, 3.0), W, ('fwd', 0.6, 3.0), W2),
             ('board', 'turn')),
    Scenario('Z12', 'square_return', 'board', (W,) + (('fwd', 1.0, 4.0), W, ('turn', 90, 3.0), W) * 4 + (W2,),
             ('board', 'turn', 'loop')),
    Scenario('Z13', 'rectangle', 'board', (W, ('fwd', 1.2, 4.0), W, ('turn', 90, 3.0), W, ('fwd', 0.6, 3.0), W,
                                          ('turn', 90, 3.0), W, ('fwd', 1.2, 4.0), W, ('turn', 90, 3.0), W,
                                          ('fwd', 0.6, 3.0), W2), ('board', 'turn', 'loop')),
    Scenario('Z14', 'circle_r0.5', 'robot', (W, ('acc', 0.2, 1.5), ('turn', 360, 15.708), ('acc', -0.2, 1.5), W2),
             ('robot', 'turn', 'cruise')),
    Scenario('Z15', 'figure_eight', 'robot', (W, ('acc', 0.2, 1.5), ('turn', 360, 15.708), ('turn', -360, 15.708),
                                             ('acc', -0.2, 1.5), W2), ('robot', 'turn', 'cruise')),
    Scenario('Z16', 'long_cruise_quiet', 'robot', (W, ('acc', 0.3, 2.0), ('cruise', 20.0), ('acc', -0.3, 2.0), W2),
             ('robot', 'cruise', 'stress'), description='no vibration: worst case for false ZUPT'),
    Scenario('Z17', 'very_slow_cruise', 'robot', (W, ('acc', 0.03, 1.0), ('cruise', 20.0), ('acc', -0.03, 1.0), W2),
             ('robot', 'cruise', 'stress')),
    Scenario('Z18', 'sudden_stop', 'robot', (W, ('acc', 0.4, 1.5), ('cruise', 3.0), ('acc', -0.4, 0.4), W2),
             ('robot', 'stop')),
    Scenario('Z19', 'slow_stop', 'robot', (W, ('acc', 0.4, 1.5), ('cruise', 3.0), ('acc', -0.4, 4.0), W2),
             ('robot', 'stop')),
    Scenario('Z20', 'vibrating_rest', 'board', (('wait', 60.0),), ('rest', 'stress'),
             vibration=((5.0, 55.0, 0.15, 0.4, 23.0),)),
    Scenario('Z21', 'lift_and_lower', 'board', (W, ('lift', 0.15, 1.5), ('wait', 2.0), ('lift', -0.15, 1.5), W2),
             ('board', 'stress')),
    Scenario('Z22', 'pitch_roll_change', 'board', (W, ('tilt', 5.0, -5.0, 2.0), ('wait', 4.0),
                                                  ('fwd', 0.6, 3.0), W, ('tilt', -5.0, 5.0, 2.0), W2),
             ('board', 'tilt')),
    Scenario('Z23', 'accel_bias_step', 'board', (W, ('fwd', 0.6, 3.0), ('wait', 10.0), ('fwd', -0.6, 3.0), W2),
             ('board', 'stress'), accel_bias_step=(10.0, (0.05, -0.04, 0.0))),
    Scenario('Z24', 'gyro_bias_step', 'board', (W, ('fwd', 0.6, 3.0), ('wait', 10.0), ('turn', 90, 3.0), W2),
             ('board', 'stress'), gyro_bias_step=(10.0, (0.0, 0.0, 0.1))),
    Scenario('Z25', 'timestamp_jitter', 'board', (W, ('fwd', 0.6, 3.0), W, ('turn', 90, 3.0), W, ('fwd', 0.6, 3.0),
                                                 W2), ('board', 'stress'), jitter_ms=7.0),
    Scenario('Z26', 'data_loss', 'board', (W, ('fwd', 0.6, 3.0), W, ('turn', 90, 3.0), W, ('fwd', 0.6, 3.0), W2),
             ('board', 'stress'), gaps=((4.5, 0.06), (10.0, 0.2), (14.0, 0.3))),
    Scenario('Z27', 'clipping', 'board', (W, ('fwd', 0.3, 0.35), ('wait', 1.0), ('turn', 180, 0.9), W2),
             ('board', 'stress'), range_g=2),
    Scenario('Z28', 'turn_then_long_stop', 'board', (W, ('fwd_turn', 0.6, 90, 4.0), ('wait', 40.0)),
             ('board', 'turn', 'stop')),
    Scenario('Z29', 'repeated_short_moves', 'board', (W,) + (('fwd', 0.2, 1.2), ('wait', 1.0)) * 5 + (W2,),
             ('board', 'stop')),
    Scenario('Z30', 'combined', 'board', (W, ('fwd', 0.6, 3.0), W, ('lat', -0.5, 3.0), W, ('turn', 90, 3.0),
                                         ('tilt', 3.0, 0.0, 1.5), ('fwd', 0.6, 3.0), ('tilt', -3.0, 0.0, 1.5), W,
                                         ('fwd_turn', 0.4, -45, 3.0), W2), ('board', 'lateral', 'turn')),
    # robot-specific extras (adaptive robot profile)
    Scenario('R01', 'robot_cruise_vibrating', 'robot', (W, ('acc', 0.3, 2.0), ('cruise', 20.0), ('acc', -0.3, 2.0),
                                                       W2), ('robot', 'cruise'),
             vibration=((3.0, 27.0, 0.25, 0.8, 31.0),)),
    Scenario('R02', 'robot_l_route', 'robot', (W, ('acc', 0.3, 1.5), ('cruise', 3.0), ('turn', 90, 3.0),
                                              ('cruise', 3.0), ('acc', -0.3, 1.5), W2), ('robot', 'turn')),
]
BY_KEY = {s.key: s for s in SCENARIOS}


@dataclass
class SyntheticCase:
    scenario: Scenario
    seed: int
    events: list
    t_truth: np.ndarray        # s since the first event (= start of the startup window)
    p: np.ndarray              # truth position (N x 3), IMU, navigation frame (= arena frame, start at origin)
    v: np.ndarray
    yaw: np.ndarray            # rad
    rest: np.ndarray           # truth at rest (bool)
    errors: dict = field(default_factory=dict)


def _vib(t, spec):
    a = np.zeros((len(t), 3))
    w = np.zeros((len(t), 3))
    for t0, t1, amp_a, amp_w, f in spec:
        m = (t >= t0) & (t < t1)
        ph = 2 * math.pi * f * t[m]
        a[m, 0] += amp_a * np.sin(ph)
        a[m, 1] += 0.7 * amp_a * np.sin(1.3 * ph + 0.5)
        a[m, 2] += 1.2 * amp_a * np.sin(0.9 * ph + 1.1)
        w[m, 0] += amp_w * np.sin(1.1 * ph)
        w[m, 1] += amp_w * np.sin(0.8 * ph + 0.3)
        w[m, 2] += 0.5 * amp_w * np.sin(1.7 * ph)
    return a, np.radians(w)


def build(key, seed=0, ideal=False):
    """SyntheticCase of scenario ``key`` with seed ``seed`` (ideal=True: no sensor error, for software checks only)."""
    from analysis import synthetic_motion as sm
    from calibration import profiles
    sc = BY_KEY[key]
    dur, traj = (_board if sc.kind == 'board' else _robot)(sc.segments)
    run = sm.sample(traj, prefix_s=PREFIX_S, duration_s=dur + 0.01)
    rng = np.random.default_rng(seed * 1000 + int(key[1:]) + (500 if key[0] == 'R' else 0))   # reproducible
    n = len(run.t_ns)
    t = np.asarray(run.t_ns, dtype=float) * 1e-9
    tau = t - PREFIX_S
    f = np.asarray(run.f_body, dtype=float)
    w = np.asarray(run.w_body, dtype=float)
    va, vw = _vib(tau, sc.vibration)
    f, w = f + va, w + vw
    err = {}
    if ideal:
        ba = np.zeros(3)
        Mg = Ma = np.eye(3)
        off = np.zeros(3)
        ng = na = np.zeros(3)
    else:
        ba = rng.uniform(-0.06, 0.06, 3)
        off = np.radians(rng.uniform(-1.2, 1.2, 3))
        Mg = np.eye(3) + np.diag(rng.uniform(-0.01, 0.01, 3))
        cross = rng.uniform(-0.01, 0.01, (3, 3))
        np.fill_diagonal(cross, 0.0)
        Mg = Mg + cross
        Ma = np.eye(3) + np.diag(rng.uniform(-0.003, 0.003, 3))
        ng = np.radians([0.066, 0.056, 0.066])
        na = np.array([0.011, 0.011, 0.018])
        err = dict(accel_bias=ba.tolist(), gyro_offset_dps=np.degrees(off).tolist(),
                   gyro_matrix=Mg.tolist(), accel_scale=np.diag(Ma).tolist())
    fm = f @ Ma.T + ba + na * rng.standard_normal((n, 3))
    wm = w @ Mg.T + off + ng * rng.standard_normal((n, 3))
    if sc.accel_bias_step:
        ts, d = sc.accel_bias_step
        fm[tau >= ts] += np.asarray(d)
    if sc.gyro_bias_step:
        ts, d = sc.gyro_bias_step
        wm[tau >= ts] += np.radians(np.asarray(d))
    # invert the profile-B calibration so that the engine's S0 front end returns fm / wm (+ the startup offset)
    prof = profiles.load_profile('validated_default')
    sa, pb = np.asarray(prof.effective_accel_scale), np.asarray(prof.effective_accel_bias)
    sg = np.asarray(prof.effective_gyro_scale)
    a_raw = fm * sa + pb
    w_raw = wm * sg
    lsb = 32768 // sc.range_g
    acc_g = np.clip(np.round(a_raw / G * lsb), -32768, 32767) / lsb
    gyro_dps = np.clip(np.round(np.degrees(w_raw) * 131), -32768, 32767) / 131
    drop = np.zeros(n, dtype=bool)
    for tg, dg in sc.gaps:
        drop |= (tau >= tg) & (tau < tg + dg)
    jit = rng.uniform(0.0, sc.jitter_ms, n) * 1e6
    events = []
    for k in range(n):
        if drop[k]:
            continue
        tn = T_BASE_NS + run.t_ns[k] + int(jit[k])
        events.append({'kind': 'imu', 'seq': k, 't_ns': tn, 't_recv_ns': tn + 200_000,
                       'acc_g': [float(x) for x in acc_g[k]], 'gyro_dps': [float(x) for x in gyro_dps[k]],
                       'accel_range_g': sc.range_g})
    events.sort(key=lambda e: e['t_ns'])
    R = np.asarray(run.truth_R, dtype=float)
    p = np.asarray(run.truth_p, dtype=float)
    v = np.asarray(run.truth_v, dtype=float)
    tw = np.asarray(run.truth_w, dtype=float)
    yaw = np.arctan2(R[:, 1, 0], R[:, 0, 0])
    rest = (np.linalg.norm(v, axis=1) < 1e-3) & (np.linalg.norm(tw, axis=1) < 1e-3)
    return SyntheticCase(sc, seed, events, t, p, v, yaw, rest, err)


ARENA = None


def arena_path():
    """A minimal arena file for IMU-only runs (anchors are never used)."""
    from pathlib import Path
    global ARENA
    if ARENA is None:
        ARENA = Path(__file__).resolve().parents[1] / 'data' / 'sessions' / 'cp_r1_20261215_031033' / 'arena.yaml'
        if not ARENA.exists():
            import tempfile
            import yaml
            doc = {'frame': 'arena', 'units': 'm', 'tag_height_m': 0.2,
                   'anchors': {i: {'x': x, 'y': y, 'z': 1.0} for i, (x, y) in
                               enumerate(((0, 0), (5, 0), (5, 5), (0, 5)), 1)}}
            path = Path(tempfile.gettempdir()) / 'imu_research_arena.yaml'
            path.write_text(yaml.safe_dump(doc))
            ARENA = path
    return ARENA


def run_case(case, algorithm, sets=(), timing=False):
    from . import replay
    start = dict(source='manual', x=0.0, y=0.0, yaw_deg=0.0)
    return replay.run_events(case.events, start, arena_path(), algorithm, sets, t0_ns=T_BASE_NS, timing=timing)
