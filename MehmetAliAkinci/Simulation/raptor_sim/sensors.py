"""Sensor synthesis: ideal value -> hardware model -> injected faults -> the event envelope of fusion/timebase.py.

Each sample keeps three stages for the log: truth (geometry/physics), healthy (hardware model), delivered (after
faults, None when lost). Only 'delivered' ever reaches an estimator. Every noise source has its own seeded stream, so
switching one fault on does not change the noise of anything else.
"""
import copy
import heapq
import math
import random

from . import settings as S
from .faults import FaultSet

T0_NS = 1_000_000_000_000            # arbitrary monotonic origin of simulated events
READ_NS = 150_000                    # half of the 0.3 ms I2C block read (fusion/synthetic.py)
RAD = math.pi / 180
PROFILES = ('ideal', 'realistic', 'custom')


def default_config():
    return copy.deepcopy(S.load_yaml(S.SIM / 'configs' / 'sensors.yaml')['defaults'])


def hardware():
    return S.load_yaml(S.SIM / 'configs' / 'sensors.yaml')['imu_hardware']


def check_config(config):
    """A complete, validated sensor configuration (missing entries take the default)."""
    out = default_config()
    for name, values in (config or {}).items():
        if name not in out:
            raise ValueError(f'bilinmeyen sensör: {name}')
        for key, value in values.items():
            if key not in out[name]:
                raise ValueError(f'bilinmeyen sensör ayarı: {name}.{key}')
            out[name][key] = type(out[name][key])(value)
    step = S.robot()['basic_time_step_ms'] / 1000
    for name in out:
        rate = out[name]['rate_hz']
        if not (isinstance(rate, (int, float)) and 0 < rate <= 1 / step):
            raise ValueError(f'{name}: örnekleme frekansı 0 ile {1 / step:.0f} Hz arasında olmalı')
        if out[name].get('profile', 'ideal') not in PROFILES:
            raise ValueError(f'{name}: profil {", ".join(PROFILES)} olmalı')
    if out['imu']['hardware'] not in hardware():
        raise ValueError('IMU donanımı MPU6500 veya BMI270 olmalı')
    if out['imu']['rate_hz'] != 100:
        raise ValueError('Mevcut kestirim hattı 100 Hz IMU için doğrulandı; başka frekans desteklenmiyor')
    if not 0 <= out['uwb']['sigma_m'] <= 1 or not 0 <= out['uwb']['latency_s'] <= 1 or not 0 <= out['imu']['noise_scale'] <= 100:
        raise ValueError('gürültü veya gecikme değeri aralık dışında')
    return out


def imu_calibration(config):
    """What the operator knows about the simulated accelerometer: its six-position calibration (not the truth)."""
    if config['imu']['profile'] == 'ideal':
        return {'accel_bias': [0.0] * 3, 'accel_scale': [1.0] * 3}
    hw = hardware()[config['imu']['hardware']]
    return {'accel_bias': [b + e for b, e in zip(hw['accel_bias'], hw['accel_calibration_error'])],
            'accel_scale': list(hw['accel_scale'])}


class Clock:
    """Sample instants on the simulation step grid; keeps the requested mean rate without drifting."""

    def __init__(self, rate_hz, offset=0.0):
        self.period, self.next = 1.0 / rate_hz, offset

    def due(self, t):
        if t + 1e-9 < self.next:
            return False
        while self.next <= t + 1e-9:
            self.next += self.period
        return True


class SensorSuite:
    def __init__(self, config=None, seed=42, faults=None):
        self.config, self.seed = check_config(config), int(seed)
        self.faults = faults if faults is not None else FaultSet()
        self.hw = hardware()[self.config['imu']['hardware']]
        self._streams = {}
        self.walk = {'acc': [0.0] * 3, 'gyro': [0.0] * 3}
        self.fault_walk = {}
        self.seq = {'imu': 0, 'uwb': 0, 'encoder': 0, 'camera': 0}
        self.clock = {n: Clock(self.config[n]['rate_hz'], 0.013 if n == 'uwb' else 0.0) for n in self.seq}
        self.pending, self._order = [], 0
        self.encoder_last = {}

    def rng(self, name):
        if name not in self._streams:
            self._streams[name] = random.Random(f'{self.seed}/{name}')
        return self._streams[name]

    # ---- IMU
    def imu(self, t, acc, gyro):
        """acc: specific force (m/s^2), gyro (rad/s), IMU axes = body axes. Returns the log sample; .event may be None."""
        c, hw, f = self.config['imu'], self.hw, self.faults
        ideal, dt = c['profile'] == 'ideal', 1.0 / c['rate_hz']
        k = 0.0 if ideal else (c['noise_scale'] if c['profile'] == 'custom' else 1.0)
        ha, hg = [], []
        for i in range(3):
            r = self.rng(f'imu{i}')
            n = [r.gauss(0, 1) for _ in range(4)]
            if ideal:
                ha.append(acc[i]), hg.append(gyro[i])
                continue
            self.walk['acc'][i] += k * hw['accel_walk'][i] * math.sqrt(dt) * n[0]
            self.walk['gyro'][i] += k * hw['gyro_walk'][i] * math.sqrt(dt) * n[1]
            ha.append(hw['accel_scale'][i] * acc[i] + hw['accel_bias'][i] + self.walk['acc'][i]
                      + k * hw['accel_noise'][i] / math.sqrt(dt) * n[2])
            hg.append(gyro[i] + hw['gyro_bias_dps'][i] * RAD + self.walk['gyro'][i]
                      + k * hw['gyro_noise'][i] / math.sqrt(dt) * n[3])
        da, dg = list(ha), list(hg)
        for i, axis in enumerate('xyz'):
            for kind, out, unit in (('acc', da, 1.0), ('gyro', dg, RAD)):
                add = f.total(t, 'imu', f'{kind}_bias', axis)
                add += sum(x.magnitude * age for x, age in f.active(t, 'imu', f'{kind}_drift', axis))
                for x, _ in f.active(t, 'imu', f'{kind}_noise', axis):
                    add += self.rng(f'fault{x.id}{axis}').gauss(0, x.magnitude)
                for x, _ in f.active(t, 'imu', f'{kind}_walk', axis):
                    key = (x.id, axis)
                    self.fault_walk[key] = self.fault_walk.get(key, 0.0) + self.rng(f'fault{x.id}{axis}').gauss(0, x.magnitude * math.sqrt(dt))
                    add += self.fault_walk[key]
                for x, _ in f.active(t, 'imu', f'{kind}_spike', axis):
                    r = self.rng(f'fault{x.id}{axis}')
                    add += (r.random() < 0.02) * x.magnitude * r.choice((-1, 1))
                out[i] += add * unit
                limits = [x.magnitude * unit for x, _ in f.active(t, 'imu', f'{kind}_saturation', axis)]
                limits.append((hw['accel_range_g'] * S.G) if kind == 'acc' else hw['gyro_range_dps'] * RAD)
                out[i] = max(-min(limits), min(min(limits), out[i]))
        lsb_a, lsb_g = 32768 / hw['accel_range_g'], 131.0
        acc_g = [max(-32768, min(32767, round(a / S.G * lsb_a))) / lsb_a for a in da]
        gyro_dps = [max(-32768, min(32767, round(w / RAD * lsb_g))) / lsb_g for w in dg]
        self.seq['imu'] += 1
        p = f.probability(t, 'imu', 'dropout', 'all')
        lost = p > 0 and self.rng('imu_dropout').random() < p
        stamp = T0_NS + round(t * 1e9)
        event = None if lost else {
            'kind': 'imu', 'seq': self.seq['imu'], 't_ns': stamp, 't_recv_ns': stamp + READ_NS, 'read_start_ns': stamp - READ_NS,
            'time_source': 'simulation_time', 'latency_corr_ns': 0, 'acc_g': acc_g, 'gyro_dps': gyro_dps,
            'accel_range_g': hw['accel_range_g']}
        si = lambda a, w: {'acc_m_s2': [round(x, 6) for x in a], 'gyro_dps': [round(x / RAD, 6) for x in w]}
        return {'kind': 'imu', 't': t, 'truth': si(acc, gyro), 'healthy': si(ha, hg),
                'delivered': None if lost else si([a * S.G for a in acc_g], [w * RAD for w in gyro_dps]), 'event': event}

    # ---- UWB
    def uwb(self, t, tag, anchors, disabled=()):
        """tag and anchors {id: xyz} are the PHYSICAL positions: distances are true 3D slant ranges."""
        c, f, r = self.config['uwb'], self.faults, self.rng('uwb')
        sigma = 0.0 if c['profile'] == 'ideal' else c['sigma_m']
        self.seq['uwb'] += 1
        truth, healthy, delivered, ranges = {}, {}, {}, []
        for a in range(1, 5):
            noise, d = r.gauss(0, 1), math.dist(tag, anchors[a])
            truth[a], healthy[a] = d, d + sigma * noise
            m = healthy[a] + f.total(t, 'uwb', 'bias', a)
            m += sum(x.magnitude * age for x, age in f.active(t, 'uwb', 'ramp', a))
            for x, _ in f.active(t, 'uwb', None, a):
                fr = self.rng(f'fault{x.id}a{a}')
                if x.type == 'noise':
                    m += fr.gauss(0, x.magnitude)
                elif x.type == 'nlos' and x.magnitude > 0:
                    m += 0.5 * x.magnitude + fr.expovariate(2 / x.magnitude)
                elif x.type == 'outlier':
                    m += (fr.random() < 0.10) * x.magnitude
            p = f.probability(t, 'uwb', 'dropout', a)
            gone = a in disabled or bool(f.active(t, 'uwb', 'disable', a)) or p > 0 and self.rng(f'uwb_dropout{a}').random() < p
            delivered[a] = None if gone else max(0, round(m * 1000)) / 1000
            ms = 800_000 + round(t * 1000)
            ranges.append({'anchor_id': a, 'distance_mm': None if gone else max(0, round(m * 1000)),
                           'status': 'TIMEOUT' if gone else 'OK', 'timestamp_ms': None if gone else ms - 10})
        p = f.probability(t, 'uwb', 'packet_loss', 'all')
        lost = p > 0 and self.rng('uwb_packet').random() < p
        latency = (0.0 if c['profile'] == 'ideal' else c['latency_s']) + f.total(t, 'uwb', 'latency', 'all')
        event = None
        if not lost:
            recv = T0_NS + round((t + latency) * 1e9)
            packet = {'tag_id': 2, 'set_id': 1, 'sequence': 3000 + self.seq['uwb'], 'timestamp_ms': 800_000 + round(t * 1000), 'ranges': ranges}
            event = {'kind': 'uwb', 'seq': self.seq['uwb'], 't_ns': recv, 't_recv_ns': recv, 'time_source': 'simulation_time',
                     'latency_corr_ns': 0, 'device_time_ms': packet['timestamp_ms'], 'time_utc': None, 'packet': packet}
            self._order += 1
            heapq.heappush(self.pending, (t + latency, self._order, event))
        tidy = lambda d: {str(k): None if v is None else round(v, 5) for k, v in d.items()}
        return {'kind': 'uwb', 't': t, 'truth': tidy(truth), 'healthy': tidy(healthy),
                'delivered': None if lost else tidy(delivered), 'latency_s': latency, 'event': event}

    def arrived(self, t):
        """UWB events whose receive time has come, in receive order."""
        out = []
        while self.pending and self.pending[0][0] <= t + 1e-9:
            out.append(heapq.heappop(self.pending)[2])
        return out

    # ---- encoders: recorded and used by the waypoint driver. No existing estimator has a wheel-odometry input.
    def encoder(self, t, left, right):
        f, ideal = self.faults, self.config['encoder']['profile'] == 'ideal'
        self.seq['encoder'] += 1
        lsb = 2 * math.pi / S.robot_cached()['geometry']['encoder_counts_per_rev']
        healthy, delivered = {}, {}
        for side, angle in (('left', left), ('right', right)):
            healthy[side] = angle if ideal else math.floor(angle / lsb) * lsb
            last_true, value = self.encoder_last.get(side, (healthy[side], healthy[side]))
            value += (healthy[side] - last_true) * (1 + f.total(t, 'encoder', 'scale', side))
            self.encoder_last[side] = (healthy[side], value)
            p = f.probability(t, 'encoder', 'dropout', side)
            gone = bool(f.active(t, 'encoder', 'disable', side)) or p > 0 and self.rng(f'encoder_{side}').random() < p
            delivered[side] = None if gone else round(value, 6)
        return {'kind': 'encoder', 't': t, 'truth': {'left': round(left, 6), 'right': round(right, 6)},
                'healthy': {k: round(v, 6) for k, v in healthy.items()}, 'delivered': delivered}

    # ---- camera: decides which rendered frames are delivered, and when
    def camera(self, t):
        """None (no frame due) or {'deliver_at': s or None (dropped)}."""
        f = self.faults
        slow = [x.magnitude for x, _ in f.active(t, 'camera', 'fps')]
        self.clock['camera'].period = 1.0 / min([self.config['camera']['rate_hz'], *slow])
        if not self.config['camera']['enabled'] or not self.clock['camera'].due(t):
            return None
        self.seq['camera'] += 1
        p = f.probability(t, 'camera', 'dropout', 'all')
        lost = p > 0 and self.rng('camera').random() < p
        return {'seq': self.seq['camera'], 't': t, 'deliver_at': None if lost else t + f.total(t, 'camera', 'latency', 'all')}
