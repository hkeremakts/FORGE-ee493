"""Simulation adapter: the unmodified RAPTOR estimators (fusion/, raptor/IMU, raptor/UWB) behind one event interface.

    EstimatorHost.submit(event)      event = imu | uwb | control, exactly the fusion/timebase.py envelope

Isolation: this module never imports the Webots API, the truth or the metrics. submit() refuses any event with a field
outside the sensor envelope, so a true pose cannot be passed in by accident. ZUPT/ZARU use the existing IMU detector.

SimCore subclasses fusion.uwb_ins.gui_core.UwbInsCore (the live-page core) and adds selections, not mathematics:
  * the pair ('SIM', 'n1z1r1') = the S3 core with NHC / ZUPT / ZARU switched independently. The three switches and all
    eight combinations exist in raptor/IMU/algorithms/hybrid_ins; the live page only offers some of them;
  * the calibration profile B with the simulated device's calibration values and its two corrections switchable;
  * full IMU->tag and IMU->axle lever arms from configs/robot.yaml.
The registration is local to this process. No file of the physical robot is changed.
"""
from collections import Counter
from contextlib import contextmanager
from dataclasses import replace
import math
import tempfile
from pathlib import Path

import yaml

from . import settings as S
from .sensors import T0_NS
from fusion import config as fusion_config
from fusion.core import FusionCore
from fusion.timebase import control_event
from fusion.uwb_adapter import FixKeepingEstimator, open_uwb_map
from fusion.uwb_ins import gui_core, inertial
from fusion.uwb_ins.config import UwbInsConfig

EVENT_FIELDS = {
    'imu': {'kind', 'seq', 't_ns', 't_recv_ns', 'read_start_ns', 'time_source', 'latency_corr_ns', 'acc_g', 'gyro_dps', 'accel_range_g'},
    'uwb': {'kind', 'seq', 't_ns', 't_recv_ns', 'time_source', 'latency_corr_ns', 'device_time_ms', 'time_utc', 'packet'},
    'control': {'kind', 'seq', 't_ns', 't_recv_ns', 'time_source', 'latency_corr_ns', 'name', 'value', 'origin'}}
PACKET_FIELDS = {'tag_id', 'set_id', 'sequence', 'timestamp_ms', 'ranges'}
RANGE_FIELDS = {'anchor_id', 'distance_mm', 'status', 'timestamp_ms'}
CONTROLS = {'experiment_start', 'uwb_fusion', 'uwb_ins_arena'}
OFF = 1e12                       # an innovation gate this wide never rejects

DEFAULTS = {
    'estimator': 'switches',     # 'switches' or a pair of the existing catalogue, for example 'S6:deterministic'; 'planar'
    'nhc': True, 'zupt': True, 'zaru': True,          # used by 'switches' and 'planar'
    'accel_correction': True, 'gyro_correction': True,
    'use_uwb': True,             # UWB enters the fused estimate
    'nis_gate': True,            # per-range innovation gate (3 sigma). The filter's joint chi-square / w-test has fixed limits
                                 # and stays on in every setting
    'uwb_update': 'range',       # range | position
    'uwb_median': False,         # existing 'median' range stage (spike suppression)
    'uwb_robust': False,         # existing robust solver (outlier rejection in the UWB-only fix)
}
NOT_AVAILABLE = [
    {'id': 'imu_spike', 'label': 'IMU spike rejection', 'why': 'Canlı IMU hattında böyle bir adım yok; yalnız UWB medyan filtresi var.'},
    {'id': 'wheel', 'label': 'Encoder / wheel odometry füzyonu', 'why': 'Mevcut kestiricilerde encoder girişi yok; encoder yalnız kaydedilir.'},
    {'id': 'vision', 'label': 'VO / VIO / SLAM', 'why': 'Bilinçli olarak geliştirilmedi; kamera verisi hazır.'},
]


def _switch_name(nhc, zupt, zaru):
    return f'n{int(nhc)}z{int(zupt)}r{int(zaru)}'


def _register():
    for bits in range(8):
        nhc, zupt, zaru = bool(bits & 4), bool(bits & 2), bool(bits & 1)
        mode = _switch_name(nhc, zupt, zaru)
        name = 'SIM_' + mode
        inertial.ESKF[name] = ('hybrid_ins_s3_nhc.yaml', dict(nhc=nhc, zupt=zupt, zaru=zaru), True)
        if (zupt or zaru) and name not in inertial.STARTUP_NORM:
            inertial.STARTUP_NORM += (name,)            # same rest-norm reference as the live S3 NHC + ZUPT + ZARU
        gui_core.ALGORITHM['SIM', mode] = name


_register()


def pairs():
    """Existing selections that can run on this computer (S4/S5 need torch and local weights)."""
    return [p for p in gui_core.supported_pairs() if p[0] != 'SIM']


def check_settings(settings):
    unknown = set(settings or {}) - set(DEFAULTS)
    if unknown:
        raise ValueError(f'bilinmeyen algoritma ayarı: {", ".join(sorted(unknown))}')
    out = {**DEFAULTS, **(settings or {})}
    for key, default in DEFAULTS.items():
        if isinstance(default, bool) and type(out[key]) is not bool:
            raise ValueError(f'{key} true/false olmalı')
    if out['estimator'] not in ('switches', 'planar') and tuple(str(out['estimator']).split(':')) not in pairs():
        raise ValueError(f'kestirici bu bilgisayarda yok: {out["estimator"]}')
    if out['uwb_update'] not in ('range', 'position'):
        raise ValueError('uwb_update range veya position olmalı')
    return out


def arena_document(arena, tag_height, anchors=None):
    """The UWB arena file (raptor/UWB format) the algorithm believes, in metres."""
    loc = arena['localization']
    anchors = anchors or arena['anchors']
    return {'synthetic_only': True,
            'coordinate_system': {'units': 'm', 'origin': list(loc['origin']), 'width': loc['width'], 'height': loc['height']},
            'tag_id': 2, 'set_id': 1, 'tag_z': tag_height,
            'anchors': {int(k): {'x': float(p[0]), 'y': float(p[1]), 'z': float(p[2])} for k, p in anchors.items()},
            'processing': {'range_method': 'raw', 'calibration_profile': 'config/calibration/profiles/deployment.yaml'},
            'solver': {'name': 'nls', 'residual_limit': 0.15}}


def check_event(event):
    """Raise ValueError unless the event is a plain sensor or control event without any extra field."""
    kind = event.get('kind')
    if kind not in EVENT_FIELDS:
        raise ValueError(f'event kind {kind!r} is not an estimator input')
    extra = set(event) - EVENT_FIELDS[kind]
    if kind == 'uwb':
        extra |= set(event['packet']) - PACKET_FIELDS
        for r in event['packet']['ranges']:
            extra |= set(r) - RANGE_FIELDS
    if kind == 'control' and event['name'] not in CONTROLS:
        extra.add(event['name'])
    if extra:
        raise ValueError(f'fields not allowed in an estimator input: {sorted(extra)}')


@contextmanager
def _device_profile(calibration, settings):
    """While the engines are built, calibration profile B carries the simulated device's calibration values."""
    original = inertial.load_profile

    def load(name):
        p = replace(original(name), accel_bias_m_s2=tuple(calibration['accel_bias']), accel_scale=tuple(calibration['accel_scale']))
        if not settings['accel_correction']:
            p = replace(p, accel_bias_correction=False, accel_scale_correction=False)
        if not settings['gyro_correction']:
            p = replace(p, gyro_bias_method='none', startup=None)
        return p
    inertial.load_profile = load
    try:
        yield
    finally:
        inertial.load_profile = original


class SimCore(gui_core.UwbInsCore):
    sim_settings, sim_calibration = DEFAULTS, None

    def _engine_config(self, mode, algorithm):
        s, m = self.sim_settings, S.robot_cached()['mounts']
        lever = [t - i for t, i in zip(m['tag'], m['imu'])]
        axle = [0.0 - m['imu'][0], 0.0 - m['imu'][1], 0.0]
        median = 'median' if s['uwb_median'] else 'raw'
        sets = [f'mode={mode}', f'inertial.algorithm={algorithm}', 'uwb.latency_s=0', 'health.reorder_hold_s=0.011',
                f'geometry.tag_lever_arm_m={lever}', f'inertial.nhc_lever_arm_m={axle}', f'uwb.update={s["uwb_update"]}',
                f'uwb.range_method={median}', f'uwb.solver={"robust" if s["uwb_robust"] else "nls"}']
        if not s['nis_gate']:
            sets += [f'uwb.gate_nis_range={OFF:.1f}', f'uwb.gate_nis_position={OFF:.1f}']
        return UwbInsConfig().with_set(sets)

    def _start(self, t_ns, init):
        with _device_profile(self.sim_calibration, self.sim_settings):
            super()._start(t_ns, init)

    def _control(self, event):
        if event['name'] == 'uwb_ins_arena':            # anchors moved AND re-surveyed: every UWB user gets the new file
            self._feed(event)
            replace_uwb_arena(self.uwb_map, event['value'])
            return self._event(event['t_ns'], 'arena_synchronised')
        return super()._control(event)


class SimPlanarCore(FusionCore):
    """The older imu_odometry + planar EKF core. An anchor re-survey reaches its UWB solver."""

    def _control(self, event):
        if event['name'] == 'uwb_ins_arena':
            replace_uwb_arena(self.uwb_map, event['value'])
            return self._event(event['t_ns'], 'arena_synchronised')
        return super()._control(event)


def replace_uwb_arena(uwb_map, document):
    from localization.coordinate_system import parse_config
    old = uwb_map.estimator
    uwb_map.estimator = FixKeepingEstimator(parse_config(document), old.method, old.engine.solver)


class EstimatorHost:
    """One run of the estimators. poses: source -> newest pose message (uwb, imu, fused), tag antenna point."""

    def __init__(self, arena_doc, calibration, settings=None, on_pose=None, on_output=None):
        self.settings = check_settings(settings)
        self.on_pose, self.on_output = on_pose or (lambda m: None), on_output or (lambda r: None)
        self.poses, self.events, self.uwb_update = {}, [], None
        self.reported = Counter()
        s, m = self.settings, S.robot_cached()['mounts']
        planar = s['estimator'] == 'planar'
        sets = [f'ekf.engine={"planar" if planar else "uwb_ins"}', f'ekf.use_uwb={s["use_uwb"]}',
                f'mount.tag_offset_m=[{m["tag"][0] - m["imu"][0]},{m["tag"][1] - m["imu"][1]}]']
        if planar:
            sets += [f'ekf.{k}={s[k]}' for k in ('zupt', 'zaru', 'nhc')] + [f'imu.zupt={s["zupt"]}']
            if not s['nis_gate']:
                sets.append(f'ekf.uwb_gate_chi2={OFF}')
        cfg = fusion_config.apply_overrides(fusion_config.FusionConfig(), sets)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'arena.yaml'
            path.write_text(yaml.safe_dump(arena_doc), encoding='utf-8')
            uwb_map = open_uwb_map(path, 'demo', clock=lambda: 0.0, method='median' if s['uwb_median'] else 'raw',
                                   solver='robust' if s['uwb_robust'] else 'nls')
        uwb_map.hub = self
        self.core = (SimPlanarCore if planar else SimCore)(cfg, uwb_map, 'demo', publish=self.publish, output=self._output,
                                                           t0_ns=T0_NS)
        self.planar, self.calibration = planar, calibration
        if not planar:
            self.core.sim_settings, self.core.sim_calibration = s, calibration
            pair = ('SIM', _switch_name(s['nhc'], s['zupt'], s['zaru'])) if s['estimator'] == 'switches' else tuple(s['estimator'].split(':'))
            self.core.selected = pair
            self.core.supported = [*self.core.supported, pair]

    # hub interface of the live map
    def publish(self, message):
        if message.get('type') == 'pose':
            self.poses[message['source']] = message
            self.on_pose(message)

    def restart(self, *_):
        pass

    def _output(self, record):
        if record.get('type') == 'uwb' and record.get('engine') == 'fused':
            self.uwb_update = record.get('update')
        if record.get('kind') == 'event':
            self.events.append(record)
            del self.events[:-200]
        self.on_output(record)

    def submit(self, event):
        check_event(event)
        if self.planar and event['kind'] == 'imu':       # this core has no calibration profile of its own for tilt
            event = {k: v for k, v in event.items() if k != 'accel_range_g'}
            if self.settings['accel_correction']:
                b, k = self.calibration['accel_bias'], self.calibration['accel_scale']
                event['acc_g'] = [(a - bi / S.G) / ki for a, bi, ki in zip(event['acc_g'], b, k)]
        self.core.submit(event)

    @property
    def phase(self):
        return self.core.phase

    def diagnostics(self):
        """Per algorithm: enabled, triggered (attempts), accepted, rejected and the last reason. From the filters' own counters."""
        out = {'phase': self.core.phase, 'text': self.core.phase_text, 'gravity_compensation': 'mekanizasyonun parçası (her zaman açık)'}
        if self.planar:
            f = self.core.fused
            out['algorithm'] = 'planar (imu_odometry + PlanarEkf)'
            out['stationary'] = None
            out['fused'] = {} if f is None else {'counts': {k: v for k, v in dict(getattr(f, 'counts', {}) or {}).items()}}
            out['imu'] = {}
            return out
        for name in ('imu', 'fused'):
            engine = self.core.engines.get(name)
            record = self.core.latest.get(name) or {}
            motion = record.get('motion')
            block = {'algorithm': record.get('algorithm'), 'status': record.get('status'), 'reasons': record.get('reasons')}
            if motion:
                n = motion['counts']
                block['stationary'], block['speed_mps'] = motion['stationary'], motion['speed_mps']
                for key in ('zupt', 'zaru', 'nhc'):
                    enabled = motion[key]['enabled'] if key in motion else bool(getattr(engine.filter.nav, 'nhc_enabled', False))
                    accepted, rejected = n.get(key + '_accepted', 0), n.get(key + '_rejected', 0)
                    due = n.get(key + '_due', accepted + rejected)
                    block[key] = {'enabled': enabled, 'triggered': due, 'accepted': accepted, 'rejected': rejected,
                                  'skipped': max(0, due - accepted - rejected),
                                  'reason': motion[key]['reason'] if key in motion else None}
            if engine is not None and engine.filter is not None and name == 'fused':
                c = engine.filter.counts
                block['uwb'] = {'enabled': self.core.use_uwb, 'triggered': c.get('uwb_packets', 0),
                                'accepted': c.get('uwb_updates', 0) + c.get('position_updates', 0),
                                'rejected': c.get('ranges_gated', 0) + c.get('position_gated', 0),
                                'excluded': c.get('ranges_excluded', 0), 'last': self.uwb_update}
                block['anchors'] = record.get('anchors')
            out[name] = block
        return out


def start_event(seq, t_ns, x=None, y=None, yaw_deg=0.0, mode='manual'):
    init = {'mode': mode, 'yaw0_deg': float(yaw_deg)}
    if mode == 'manual':
        init.update(x0_m=float(x), y0_m=float(y))
        if not all(math.isfinite(v) for v in (init['x0_m'], init['y0_m'], init['yaw0_deg'])):
            raise ValueError('başlangıç konumu sonlu olmalı')
    return control_event(seq, t_ns, 'experiment_start', init, origin='simulation')


def control(seq, t_ns, name, value):
    if name not in CONTROLS:
        raise ValueError(f'control {name!r} is not an estimator input')
    return control_event(seq, t_ns, name, value, origin='simulation')
