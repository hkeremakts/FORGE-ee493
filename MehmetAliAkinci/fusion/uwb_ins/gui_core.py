"""The browser runtime's estimator core with fusion/uwb_ins behind it (GUI_CONTRACT.md, raptor.imu_estimator/1).

UwbInsCore is a FusionCore (same reorder buffer, UWB-only map, controls, recording, status facts, experiment start
controls) whose IMU-only and fused estimates come from two independent UwbInsEngine instances fed the same events:
  'imu'    UwbInsEngine(mode=imu_only, selected estimator)          -> pose 'imu'   (never sees UWB)
  'fused'  UwbInsEngine(mode=fused, selected ESKF, else S3 NHC-only) -> pose 'fused'
UWB-only stays the existing live-map solver (pose 'uwb'). Selected with the parameter ekf.engine=uwb_ins (the live,
station, record and demo commands set it; old sessions keep ekf.engine=planar and replay unchanged).

Start: the experiment start control (manual x0, y0, yaw0 or x0, y0 from UWB) starts both engines; the IMU stages'
own startup window (30 s at rest with profile B) is the calibration phase. Positions are the TAG antenna point.
"""
import importlib.util
import math

from .. import core as legacy
from .config import UwbInsConfig
from .engine import UwbInsEngine
from .rest_display import RestDisplay

# GUI catalog pair -> fusion/uwb_ins inertial algorithm (only pairs uwb_ins can run; others are not offered)
ALGORITHM = {('S1', 'baseline'): 'S1_strapdown', ('S2', 'combined'): 'S2_zupt_zaru', ('S3', 'nhc'): 'S3_nhc',
             ('S3', 'nhc_zupt_zaru'): 'S3_nhc_zupt_zaru', ('S3', 'stop_recovery'): 'S3_stop_recovery',
             ('S3', 'adaptive_board'): 'S3_adaptive_board', ('S3', 'adaptive_robot'): 'S3_adaptive_robot',
             ('S4', 'heuristic'): 'S4_heuristic',
             ('S4', 'learned'): 'S4_learned', ('S5', 'fixed'): 'S5_fixed', ('S5', 'learned'): 'S5_learned',
             ('S6', 's3_nhc'): 'S3_nhc', ('S6', 'deterministic'): 'S6_deterministic'}
DEFAULT = ('S3', 'nhc_zupt_zaru')   # stationary aiding at rest (inertial.STARTUP_NORM); S3 NHC-only selectable
FUSED_FALLBACK = 'S3_nhc'          # S4 / S5 have no measurement interface: the fused engine keeps S3 NHC-only
STATUS = {'VALID': 'FIX', 'DEGRADED': 'DEGRADED', 'INVALID': 'NO_FIX'}


def _has(module):
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def supported_pairs():
    """Pairs whose code is present here (S4 needs torch, S4/S5 the evaluation modules; the Pi bundle has neither).
    Model weights are checked only when the engine starts: a failure is reported, never replaced silently."""
    out = []
    for pair, name in ALGORITHM.items():
        if name.startswith('S4') and not (_has('torch') and _has('analysis.comparative_evaluation')):
            continue
        if name.startswith('S5') and not _has('analysis.ai_imu_evaluation'):
            continue
        out.append(pair)
    return out


class UwbInsCore(legacy.FusionCore):
    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.engines = {}                       # 'imu', 'fused' -> UwbInsEngine
        self.latest = {}                        # 'imu', 'fused' -> newest estimate record
        self.selected, self.active = DEFAULT, None
        self.supported = supported_pairs()
        self.rest_display = RestDisplay(self.config.ekf.uwb_timeout_s)
        self.engine_failed = None

    # ---- engines
    def _engine_config(self, mode, algorithm):
        m = self.config.mount
        sets = [f'mode={mode}', f'inertial.algorithm={algorithm}', 'uwb.latency_s=0',
                'health.reorder_hold_s=0.011',   # events arrive already time-ordered from this core
                f'geometry.tag_lever_arm_m=[{float(m.tag_offset_m[0])},{float(m.tag_offset_m[1])},0.0]',
                'geometry.body_from_sensor=[' + ','.join(m.body_from_sensor) + ']']
        return UwbInsConfig().with_set(sets)

    def _start(self, t_ns, init):
        self.rest_display.clear()
        self.experiments += 1
        self.engines, self.latest, self.engine_failed = {}, {}, None
        self.imu_only = self.fused = self.attitude = None
        problem = legacy._init_problem(init)
        if problem:
            self.phase, self.phase_text, self.init = 'failed', problem, None
            return self._event(t_ns, 'start_refused', text=problem)
        self.init = dict(init)
        start = ({'source': 'manual', 'x': init['x0_m'], 'y': init['y0_m'], 'yaw_deg': init['yaw0_deg']}
                 if init['mode'] == 'manual' else {'source': 'uwb', 'yaw_deg': init['yaw0_deg']})
        imu_name = ALGORITHM[self.selected]
        fused_name = imu_name if not imu_name.startswith(('S4', 'S5')) else FUSED_FALLBACK
        arena = self.uwb_map.estimator.config
        period_ns = int(self.config.timing.imu_period_s * 1e9)
        try:
            self.engines = {'imu': UwbInsEngine(self._engine_config('imu_only', imu_name), arena, start, period_ns),
                            'fused': UwbInsEngine(self._engine_config('fused', fused_name), arena, start, period_ns)}
        except (ValueError, RuntimeError, OSError) as exc:
            self.engines = {}
            self.phase, self.phase_text = 'failed', f'estimator {imu_name} cannot start: {exc}'
            return self._event(t_ns, 'start_failed', text=self.phase_text)
        self.active = self.selected
        window = 30.0
        try:
            window = float(self.engines['imu'].filter.pipe.navigator.initializer.window_settings.duration_s)
        except AttributeError:
            pass
        self.phase, self.phase_text = 'calibrating', 'IMU startup window: keep the robot still'
        self.calibration_end = self.rel_s(t_ns) + window
        self._event(t_ns, 'calibration_started', init=self.init, calibration_s=window,
                    imu_estimator={'id': self.active[0], 'mode': self.active[1], 'imu_only': imu_name,
                                   'fused': fused_name})

    def _feed(self, event, names=('imu', 'fused')):
        for name in names:
            engine = self.engines.get(name)
            if engine is None:
                continue
            for record in engine.submit(event):
                self.output({'kind': 'uwb_ins', 'engine': name, 't_ns': event['t_ns'], **record})
                if record['type'] == 'estimate':
                    # Engine time starts at its first input, not at the session origin.
                    self.latest[name] = dict(record, data_t_s=self.rel_s(engine.t0_ns) + record['t_s'])
                elif record['type'] == 'event':
                    self._event(event['t_ns'], 'uwb_ins_' + record['name'], engine=name, text=record['text'])

    def _imu_sample(self, event, dt_s):
        t_ns = event['t_ns']
        if self.phase in ('calibrating', 'running') and self.engines:
            self._feed(event)
            imu = self.engines['imu']
            failure = imu.filter.startup_failure() if imu.filter is not None else None
            failed = imu.failed or self.engines['fused'].failed
            if failed and self.phase != 'failed':
                self.phase = 'failed'
                if 'gyro_saturation' in failed or 'gap_too_large' in failed:
                    cause = ('Jiroskop ölçüm sınırı aşıldı' if 'gyro_saturation' in failed
                             else 'IMU ölçümleri arasında uzun boşluk oluştu')
                    self.phase_text = f'{cause}. Aracı sabit tutup deneyi yeniden başlatın. ({failed})'
                else:
                    self.phase_text = f'estimator failed: {failed}'
                self._event(t_ns, 'fusion_failed', text=self.phase_text)
            elif self.phase == 'calibrating' and failure:
                self.phase, self.phase_text = 'failed', ('IMU startup rejected (' + ', '.join(failure) +
                                                         '): start again with the robot at rest')
                self._event(t_ns, 'start_failed', text=self.phase_text)
            elif self.phase == 'calibrating' and imu.filter is not None and imu.filter.started:
                self.phase, self.phase_text = 'running', ''
                self.start_info = {'source': self.init['mode'], 'imu_estimator': list(self.active)}
                self._event(t_ns, 'experiment_started', **self.start_info)
        if self.phase == 'running':
            if self.rest_display.points and not self._at_rest(self.rel_s(t_ns)):
                self.rest_display.clear()
            self._emit_estimates(t_ns)
        else:
            self._publish_waiting(t_ns)

    def _uwb(self, event, late):
        if self.phase in ('calibrating', 'running') and self.engines:
            self._feed(event, ('imu', 'fused') if self.use_uwb else ('imu',))
        return super()._uwb(event, late)

    def _at_rest(self, t):
        imu = self.latest.get('imu') or {}
        return (self.use_uwb and self.phase == 'running'
                and (imu.get('motion') or {}).get('stationary') is True
                and 'imu_stale' not in (imu.get('reasons') or [])
                and 0 <= t - imu['data_t_s'] <= self.config.timing.imu_stale_s)

    def _uwb_fix(self, event, record, late):
        if late:
            return
        t = self.rel_s(event['t_ns'])
        if self._at_rest(t):
            self.rest_display.add(t, self._uwb_output(event, record))
        else:
            self.rest_display.clear()

    def _record_imu(self, t_ns):
        return None      # engine records are written by _feed

    def _record_fused(self, t_ns):
        return None

    # ---- controls
    def _control(self, event):
        if event['name'] == 'uwb_fusion':
            self.rest_display.clear()
        if event['name'] != 'imu_estimator':
            return super()._control(event)
        value = event.get('value') or {}
        pair = (value.get('id'), value.get('mode'))
        if pair not in self.supported:
            return self._event(event['t_ns'], 'imu_estimator', result='refused', id=pair[0], mode=pair[1],
                               text='not supported by this backend')
        self.selected = pair
        when = 'next start' if self.phase in ('calibrating', 'running') else 'start'
        self._event(event['t_ns'], 'imu_estimator', result='accepted', id=pair[0], mode=pair[1], applies=when)

    # ---- outputs
    def _pose(self, source, t_s, record):
        status = STATUS[record['status']]
        data_t = record['data_t_s']
        stale = t_s - data_t > self.config.timing.imu_stale_s or 'imu_stale' in record.get('reasons', [])
        finite = all(isinstance(record.get(k), (int, float)) and math.isfinite(record[k])
                     for k in ('tag_x', 'tag_y', 'yaw_deg'))
        details = {'state': record['status'].lower(), 'text': '; '.join(record.get('reasons') or []),
                   'valid': record['status'] != 'INVALID' and finite and not stale,
                   'stale': stale, 'simulated': self.mode == 'demo',
                   'algorithm': record.get('algorithm'), 'point': 'tag',
                   'diagnostics_contract': 'raptor.diagnostics/1', 'motion': record.get('motion'),
                   'yaw_deg': record.get('yaw_deg') if finite else None,
                   'yaw_unwrapped_deg': record.get('yaw_unwrapped_deg') if finite and not stale else None,
                   'turn_deg': record.get('turn_deg') if finite and not stale else None,
                   'yaw_wrapped_deg': legacy.wrap_deg(record['yaw_deg']) if finite else None,
                   'sigma': {'h_m': record.get('sigma_h_m'), 'yaw_deg': record.get('sigma_yaw_deg')},
                   'consistency': record.get('consistency'), 'anchors': record.get('anchors')}
        if status == 'NO_FIX' or not finite or stale:
            if status == 'NO_FIX' and finite and not stale:
                details['diagnostic_pose'] = {'x': record['tag_x'], 'y': record['tag_y'],
                                              'heading': math.radians(record['yaw_deg'])}
            return legacy.pose_message(source, data_t, 'NO_FIX', reason=details['text'] or 'no estimate',
                                       details=details)
        heading = None if record.get('yaw_deg') is None else math.radians(record['yaw_deg'])
        return legacy.pose_message(source, data_t, status, record['tag_x'], record['tag_y'], heading,
                                   reason=details['text'] or None, details=details)

    def messages(self, t_ns):
        if self.phase != 'running':
            return super().messages(t_ns)
        t_s = self.rel_s(t_ns)
        out = []
        for name in ('imu', 'fused'):
            record = self.latest.get(name)
            out.append(self._pose(name, t_s, record) if record else
                       legacy.pose_message(name, t_s, 'NO_FIX', reason='no estimate yet', details={'state': 'running'}))
        if self._at_rest(t_s) and out[1]['pose'] is not None:
            out[1]['details']['rest_display'] = self.rest_display.snapshot(t_s)
        return out

    def estimator_block(self, now_s=None):
        """status_doc['imu_estimator'] (GUI_CONTRACT.md section 1)."""
        pair = lambda p: None if p is None else {'id': p[0], 'mode': p[1]}
        phase = self.phase
        record = self.latest.get('imu')
        stale = self.imu_age() is not None and self.imu_age() > self.config.timing.imu_stale_s
        if phase == 'calibrating':
            state = 'calibrating'
        elif phase == 'running':
            state = 'disconnected' if stale else (
                'degraded' if record is None or record['status'] != 'VALID' else 'running')
        elif phase in ('failed',):
            state = 'failed'
        elif phase in ('interrupted',):
            state = 'disconnected'
        else:
            state = 'idle'
        active = self.active if phase in ('calibrating', 'running') else None
        requested = self.selected if active != self.selected else None
        imu_name = ALGORITHM[active or self.selected]
        text = f'IMU-only: {imu_name}'
        if imu_name.startswith(('S4', 'S5')):
            text += f'; füzyon {FUSED_FALLBACK} ile (S4/S5 yalnız IMU)'
        if requested and active:
            text += '; yeni seçim bir sonraki başlangıçta'
        if phase == 'failed':
            text = (self.phase_text or 'failed')[:200]
        rate = None
        if phase == 'running' and now_s is not None:
            rate = round(self.imu_rate.rate(now_s, self.config.timing.imu_stale_s), 2)
        return {'contract': 'raptor.imu_estimator/1', 'supported': [pair(p) for p in self.supported],
                'active': pair(active), 'requested': pair(requested), 'state': state,
                'simulated': self.mode == 'demo',
                'valid': state in ('running', 'degraded') and record is not None and record['status'] != 'INVALID',
                'rate_hz': rate, 'text': text[:200]}

    def summary(self):
        out = super().summary()
        out['uwb_ins'] = {name: {k: v for k, v in engine.summary().items() if k != 'config'}
                          for name, engine in self.engines.items()}
        out['uwb_ins_active'] = None if self.active is None else list(self.active)
        return out


def make_core(config, *args, **kw):
    """FusionCore or UwbInsCore by config.ekf.engine."""
    cls = UwbInsCore if getattr(config.ekf, 'engine', 'planar') == 'uwb_ins' else legacy.FusionCore
    return cls(config, *args, **kw)
