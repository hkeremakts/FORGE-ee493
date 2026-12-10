"""Synthetic scenarios with ground truth, for the demo and the tests. SYNTHETIC: says nothing about the sensors.

``build(name)`` returns (inputs, truth). ``inputs`` are ordinary input events (timebase.py) in delivery order,
exactly what the live readers would produce; ``truth`` is a separate list that only the evaluation (and the
demo's grey "truth" marker) reads. The estimators never see it.

Model (assumptions, not measurements):
- IMU 100 Hz on the robot reference point, flat, sensor = body axes unless a mount is given. Errors from
  imu_odometry.simulate.Errors (noise, vibration while moving, biases with a slow drift, time jitter),
  quantised like the MPU6500 (+-2 g, +-250 deg/s).
- UWB 5 Hz via localization.simulation.make_packet on the arena file's anchors, range noise 3 cm, the tag at
  ``tag_offset`` from the IMU. Receive = measurement + 15 ms (+-2 ms), so the fusion (which uses the receive
  time) sees a small, realistic, uncorrected delay.
"""
from dataclasses import dataclass, field, replace
import math
import random

from . import paths  # noqa: F401
from .frames import body_from_sensor
from .timebase import control_event, imu_event, uwb_event
from localization.coordinate_system import load_config
from localization.simulation import make_packet
from simulate import Errors, Motion, quantize, sensor_frame   # imu_odometry/simulate.py

T0_NS = 5_000_000_000_000      # an arbitrary monotonic origin
IMU_DT = 0.01
UWB_DT = 0.2


@dataclass(frozen=True)
class Scenario:
    name: str
    title: str                                   # shown on the page (Turkish)
    segments: tuple                              # ('wait', s) ('move', m, s) ('turn', deg, s) ('cruise', m, ramp s, s)
    start: tuple = (-1.0, -0.6, 0.0)             # x0 m, y0 m, yaw0 deg of the IMU
    tag_offset: tuple = (0.0, 0.0)               # m, (forward, left): what the tag really is, in the generator
    uwb_dead: tuple = ()                         # (from s, to s): all anchors time out (NO_FIX)
    uwb_outliers: tuple = ()                     # (time s, anchor id, extra range m)
    late_uwb: tuple = ()                         # (time s, extra delivery delay s)
    controls: tuple = ()                         # (time s, name, value)
    imu_dropouts: tuple = ()                     # (from s, to s): no IMU samples
    imu_duplicates: tuple = ()                   # times s: that IMU sample is delivered twice
    errors: Errors = field(default_factory=Errors)
    seed: int = 1


CAL = 6.0   # every scenario starts at rest: 5 s calibration + 1 s


def _rect(width, height, pause=2.0):
    seg = [('wait', CAL)]
    for i, side in enumerate((width, height, width, height)):
        seg += [('move', side, 1.2 + 1.4 * side), ('wait', pause), ('turn', 90.0, 2.5), ('wait', 1.0)]
    return tuple(seg + [('wait', 2.0)])


SCENARIOS = {s.name: s for s in (
    Scenario('static', 'Sabit bekleme (30 s)', (('wait', CAL), ('wait', 30.0))),
    Scenario('straight', '1 m düz, sonra dur', (('wait', CAL), ('move', 1.0, 2.5), ('wait', 3.0))),
    Scenario('lturn', '1 m + 90° sola + 1 m', (('wait', CAL), ('move', 1.0, 2.5), ('wait', 1.0), ('turn', 90.0, 2.5),
                                              ('wait', 1.0), ('move', 1.0, 2.5), ('wait', 3.0))),
    Scenario('rotate360', 'Yerinde 360° dönüş (etiket 15 cm önde)', (('wait', CAL), ('turn', 360.0, 8.0), ('wait', 3.0)),
             tag_offset=(0.15, 0.0)),
    Scenario('outage', 'UWB kesintisi ve geri gelişi', (('wait', CAL), ('move', 1.5, 3.5), ('wait', 1.0), ('move', 1.5, 3.5),
                                                       ('wait', 1.0), ('move', 1.0, 3.0), ('wait', 3.0)),
             uwb_dead=((CAL + 4.0, CAL + 9.5),)),
    Scenario('outlier', 'UWB aykırı ölçümleri (A3 +1,5 m)', (('wait', CAL), ('move', 2.0, 4.0), ('wait', 4.0)),
             uwb_outliers=tuple((CAL + 1.0 + 0.2 * k, 3, 1.5) for k in range(4))),
    Scenario('delayed', 'Gecikmiş / sırası bozuk veri', (('wait', CAL), ('move', 1.0, 2.5), ('wait', 1.0), ('turn', 90.0, 2.5),
                                                         ('wait', 3.0)),
             late_uwb=((CAL + 0.6, 0.08), (CAL + 1.4, 0.10), (CAL + 2.2, 0.45)),
             imu_dropouts=((CAL + 3.0, CAL + 3.12),), imu_duplicates=(CAL + 1.0, CAL + 4.5)),
    Scenario('cruise', 'Yumuşak başlangıç + sabit hız, titreşimsiz zemin', (('wait', CAL), ('cruise', 2.0, 2.5, 9.0), ('wait', 3.0)),
             errors=replace(Errors(), vibration=0.0)),
    Scenario('uwb_toggle', 'Dikdörtgen, UWB düzeltmesi 8 s kapalı', _rect(2.0, 1.2),
             controls=((CAL + 6.0, 'uwb_fusion', {'enabled': False}), (CAL + 14.0, 'uwb_fusion', {'enabled': True}))),
    Scenario('tour', 'Demo turu: dikdörtgen, kesinti, aykırı ölçüm, 360°', _rect(2.0, 1.2) + (('turn', 360.0, 8.0), ('wait', 3.0)),
             tag_offset=(0.10, 0.0), uwb_dead=((CAL + 9.0, CAL + 13.0),),
             uwb_outliers=tuple((CAL + 22.0 + 0.2 * k, 2, 1.2) for k in range(3))),
)}


# ---- trajectory
def _smooth(u):
    """Minimum-jerk shape and its first two derivatives (with respect to u)."""
    return (10 * u ** 3 - 15 * u ** 4 + 6 * u ** 5, 30 * u ** 2 - 60 * u ** 3 + 30 * u ** 4,
            60 * u - 180 * u ** 2 + 120 * u ** 3)


def _duration(segment):
    return segment[-1]


def trajectory(scenario):
    """state(t) -> (x, y, yaw rad, forward speed, forward acceleration, yaw rate rad/s, moving), and the length."""
    x0, y0, yaw0 = scenario.start
    starts, t, x, y, yaw = [], 0.0, x0, y0, math.radians(yaw0)
    for segment in scenario.segments:
        starts.append((t, x, y, yaw))
        kind = segment[0]
        if kind == 'move':
            x, y = x + segment[1] * math.cos(yaw), y + segment[1] * math.sin(yaw)
        elif kind == 'cruise':
            x, y = x + segment[1] * math.cos(yaw), y + segment[1] * math.sin(yaw)
        elif kind == 'turn':
            yaw += math.radians(segment[1])
        t += _duration(segment)
    total, end = t, (x, y, yaw)

    def state(time):
        for segment, (ts, sx, sy, syaw) in zip(scenario.segments, starts):
            T = _duration(segment)
            if time < ts + T:
                tau, kind = time - ts, segment[0]
                if kind == 'wait':
                    return sx, sy, syaw, 0.0, 0.0, 0.0, False
                if kind == 'move':
                    d = segment[1]
                    s, ds, dds = _smooth(tau / T)
                    dist, v, a = d * s, d * ds / T, d * dds / T ** 2
                    return sx + dist * math.cos(syaw), sy + dist * math.sin(syaw), syaw, v, a, 0.0, True
                if kind == 'turn':
                    angle = math.radians(segment[1])
                    s, ds, _ = _smooth(tau / T)
                    return sx, sy, syaw + angle * s, 0.0, 0.0, angle * ds / T, True
                d, ramp = segment[1], segment[2]
                V = d / (T - ramp)
                if tau < ramp:
                    u = tau / ramp
                    s, ds, _ = _smooth(u)
                    dist, v, a = V * ramp * (2.5 * u ** 4 - 3 * u ** 5 + u ** 6), V * s, V * ds / ramp
                elif tau < T - ramp:
                    dist, v, a = V * ramp / 2 + V * (tau - ramp), V, 0.0
                else:
                    u = (tau - (T - ramp)) / ramp
                    s, ds, _ = _smooth(u)
                    dist = V * ramp / 2 + V * (T - 2 * ramp) + V * ramp * (u - (2.5 * u ** 4 - 3 * u ** 5 + u ** 6))
                    v, a = V * (1 - s), -V * ds / ramp
                return sx + dist * math.cos(syaw), sy + dist * math.sin(syaw), syaw, v, a, 0.0, True
        return end[0], end[1], end[2], 0.0, 0.0, 0.0, False
    return state, total


# ---- events
def build(name, arena_path=None, mount=('+x', '+y', '+z'), seed=None, init=None):
    """(inputs in delivery order, truth list). name: a key of SCENARIOS or a Scenario.
    init overrides the start request sent to the estimators."""
    scenario = name if isinstance(name, Scenario) else SCENARIOS[name]
    name = scenario.name
    seed = scenario.seed if seed is None else seed
    rng = random.Random(f'{name}-{seed}')
    config = load_config(arena_path or paths.DEMO_ARENA)
    state, total = trajectory(scenario)
    errors = scenario.errors
    to_body = body_from_sensor(mount)
    to_sensor = [list(col) for col in zip(*to_body.matrix)]     # inverse of a rotation = transpose

    def sensor(vector):
        return tuple(sum(to_sensor[r][c] * vector[c] for c in range(3)) for r in range(3))

    deliveries, truth = [], []                    # (delivery time s, order, event)
    x0, y0, yaw0 = scenario.start
    begin = {'name': name, 'repeat': 1, 'synthetic': True,
             'init': init or {'mode': 'manual', 'x0_m': x0, 'y0_m': y0, 'yaw0_deg': yaw0}}
    deliveries.append((0.0, 0, control_event(1, T0_NS, 'session_begin', begin, origin='synthetic')))
    for k, (t, cname, value) in enumerate(scenario.controls, 2):
        deliveries.append((t, 0, control_event(k, T0_NS + round(t * 1e9), cname, value, origin='synthetic')))

    seq, steps = 0, int(total / IMU_DT)
    for i in range(1, steps + 1):
        t_true = i * IMU_DT + 0.002
        if any(a <= t_true < b for a, b in scenario.imu_dropouts):
            continue
        x, y, yaw, v, a, w, moving = state(t_true)
        tag = (x + math.cos(yaw) * scenario.tag_offset[0] - math.sin(yaw) * scenario.tag_offset[1],
               y + math.sin(yaw) * scenario.tag_offset[0] + math.cos(yaw) * scenario.tag_offset[1])
        truth.append({'t_ns': T0_NS + round(t_true * 1e9), 'x': x, 'y': y, 'yaw_deg': math.degrees(yaw),
                      'tag_x': tag[0], 'tag_y': tag[1], 'moving': moving})
        acc, gyro = sensor_frame(Motion(a, 0.0, 0.0, 0.0, 0.0, math.degrees(w), moving))
        late = t_true / total
        acc_noise = math.hypot(errors.acc_noise, errors.vibration if moving else 0.0)
        acc_bias = errors.acc_bias + late * errors.acc_shift
        acc = [acc[0] + acc_bias + rng.gauss(0, acc_noise), acc[1] + acc_bias + rng.gauss(0, acc_noise),
               acc[2] + rng.gauss(0, acc_noise)]
        gyro = [gyro[0] + rng.gauss(0, errors.gyro_noise), gyro[1] + rng.gauss(0, errors.gyro_noise),
                gyro[2] + errors.gyro_bias + late * errors.gyro_shift + rng.gauss(0, errors.gyro_noise)]
        acc = [quantize(c, 16384) for c in sensor(acc)]
        gyro = [quantize(c, 131) for c in sensor(gyro)]
        stamp = T0_NS + round((t_true + rng.uniform(0, errors.jitter)) * 1e9)
        seq += 1
        event = imu_event(seq, stamp - 150_000, stamp + 150_000, acc, gyro)
        deliveries.append((t_true + 0.0002, 1, event))
        if any(abs(t_true - d) < IMU_DT / 2 for d in scenario.imu_duplicates):
            deliveries.append((t_true + 0.0003, 1, dict(event)))

    sequence, k = 3000, 0
    while True:
        t_meas = 0.013 + k * UWB_DT
        if t_meas > total:
            break
        k += 1
        x, y, yaw, *_ = state(t_meas)
        tx = x + math.cos(yaw) * scenario.tag_offset[0] - math.sin(yaw) * scenario.tag_offset[1]
        ty = y + math.sin(yaw) * scenario.tag_offset[0] + math.cos(yaw) * scenario.tag_offset[1]
        dead = any(a <= t_meas < b for a, b in scenario.uwb_dead)
        drop = {a: 1.0 for a in config.anchors} if dead else None
        bias = {anchor: extra for at, anchor, extra in scenario.uwb_outliers if abs(at - t_meas) < UWB_DT / 2}
        device_ms = 800_000 + round(t_meas * 1000 * (1 + 40e-6))
        packet = make_packet(config, tx, ty, sequence + k, device_ms, rng, 0.03, bias or None, drop)
        t_recv = t_meas + 0.015 + rng.gauss(0, 0.002)
        extra = next((d for at, d in scenario.late_uwb if abs(at - t_meas) < UWB_DT / 2), 0.0)
        deliveries.append((t_recv + extra, 2, uwb_event(k, T0_NS + round(t_recv * 1e9), packet)))

    deliveries.sort(key=lambda item: (item[0], item[1]))
    return [event for _, _, event in deliveries], truth


def truth_at(truth, t_ns):
    """The truth sample nearest to t_ns (truth is 100 Hz and sorted)."""
    lo, hi = 0, len(truth) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if truth[mid]['t_ns'] < t_ns:
            lo = mid + 1
        else:
            hi = mid
    if lo > 0 and abs(truth[lo - 1]['t_ns'] - t_ns) < abs(truth[lo]['t_ns'] - t_ns):
        lo -= 1
    return truth[lo]


def evaluate(outputs, truth, end_s=None):
    """Errors against the synthetic truth. UWB-only is compared with the TAG truth; IMU-only and fused with
    the IMU truth. Full-path RMSE is possible only because the truth is synthetic."""
    from .frames import yaw_error_deg
    rows = {}
    series = {'uwb': [], 'imu': [], 'imu_causal': [], 'fused': []}
    for o in outputs:
        if o.get('kind') != 'estimate' or o.get('x_m') is None:
            continue
        ref = truth_at(truth, o['t_ns'])
        if o['source'] == 'uwb':
            if o['status'] in ('FIX', 'DEGRADED'):
                series['uwb'].append((o['t_ns'], o['x_m'] - ref['tag_x'], o['y_m'] - ref['tag_y'], None))
        elif o['source'] == 'imu':
            series['imu'].append((o['t_ns'], o['x_m'] - ref['x'], o['y_m'] - ref['y'],
                                  yaw_error_deg(o['yaw_deg'], ref['yaw_deg'])))
            series['imu_causal'].append((o['t_ns'], o['causal_x_m'] - ref['x'], o['causal_y_m'] - ref['y'], None))
        elif o['source'] == 'fused':
            series['fused'].append((o['t_ns'], o['x_m'] - ref['x'], o['y_m'] - ref['y'],
                                    yaw_error_deg(o['yaw_deg'], ref['yaw_deg'])))
    for name, items in series.items():
        if not items:
            rows[name] = None
            continue
        horizontal = [math.hypot(dx, dy) for _, dx, dy, _ in items]
        last = items[-1]
        rows[name] = {'n': len(items), 'rmse_m': math.sqrt(sum(h * h for h in horizontal) / len(horizontal)),
                      'max_m': max(horizontal), 'end_m': math.hypot(last[1], last[2]),
                      'end_yaw_deg': last[3]}
    return rows
