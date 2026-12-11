"""The estimator core: one thread, events in, estimates out. Live, replay and demo use this same class.

``submit(event)`` takes input events in arrival order (as logged in inputs.jsonl). The core puts them in
time order (reorder.ReorderBuffer) and processes them one by one. Nothing in here reads a clock, sleeps or
looks at the wall time, so the same input log gives the same outputs, at any replay speed.

Policies for bad timing (all counted in ``stats`` and written to outputs.jsonl as decisions):
    IMU  duplicate sequence or t_ns not after the previous sample -> rejected
         late (older than what was already processed)           -> rejected
         dt above timing.imu_gap_s                               -> used, counted as a gap
    UWB  late                                                    -> UWB-only shows it; marked late for fusion
         duplicate tag sequence                                  -> dropped by the UWB engine itself

Experiment start (control 'experiment_start', or 'session_begin' carrying 'init'): the IMU must rest for
init.calibration_s. Then IMU-only and fused start from (x0, y0, yaw0): typed by the user ('manual'), or x0, y0
from the mean UWB fix during the calibration with the typed yaw0 ('uwb'; tag offset removed with that yaw0).
Before a start, IMU-only and fused publish NO_FIX ("not started"); raw data is still recorded.

IMU loss: a gap above timing.imu_stale_s while running interrupts the experiment ('interrupted'): IMU-only
and fused stop and publish NO_FIX until a new start, because dead reckoning across an unknown gap is
meaningless and a UWB-only track must not be labelled as fusion. During the calibration it fails the start.
UWB-only, recording and raw data continue. Shorter gaps are bridged (fused: constant velocity, counted).

Experimental strapdown algorithm (imu.algorithm=strapdown), in addition: IMU-only publishes the causal position;
an invalid sample, any gap above imu.max_dt_s, a clipped gyro or long clipping of the accelerometer interrupts
the experiment ('imu_interrupted'); the velocity is reset only while the operator's 'rest_confirmation' holds.
"""
from collections import Counter, deque
import math

from . import paths  # noqa: F401
from livemap.state import pose_message

from odometry import calibrate, clipped

from .ekf import FilterError
from .estimators import Fused, ImuOnly, Sample, attitude_for
from .frames import body_from_sensor, imu_position, rotate, uwb_fix_m, wrap_deg
from .reorder import ReorderBuffer
from .timebase import problem, to_ns, to_s

OUTPUT_SCHEMA = 'raptor-fusion-output/1'


class RateMeter:
    """Rate and gaps of one stream on the data clock."""

    def __init__(self, window=200):
        self.times = deque(maxlen=window)
        self.max_gap_s = 0.0
        self.gaps = 0

    def add(self, t_s, gap_s=None):
        if self.times:
            dt = t_s - self.times[-1]
            self.max_gap_s = max(self.max_gap_s, dt)
            if gap_s is not None and dt > gap_s:
                self.gaps += 1
        self.times.append(t_s)

    def rate(self, now_s=None, stale_s=None):
        times = list(self.times)
        if len(times) < 2:
            return 0.0
        if now_s is not None and stale_s is not None and now_s - times[-1] > stale_s:
            return 0.0
        return (len(times) - 1) / max(times[-1] - times[0], 1e-9)

    def jitter_s(self):
        times = list(self.times)
        if len(times) < 3:
            return None
        steps = [b - a for a, b in zip(times, times[1:])]
        mean = sum(steps) / len(steps)
        return math.sqrt(sum((s - mean) ** 2 for s in steps) / len(steps))

    def last(self):
        return self.times[-1] if self.times else None


class FusionCore:
    def __init__(self, config, uwb_map, mode='replay', publish=None, output=None, t0_ns=None):
        """uwb_map: uwb_adapter.UwbMap. publish(message): to the browser. output(record): to outputs.jsonl."""
        self.config, self.uwb_map, self.mode = config, uwb_map, mode
        self.publish = publish or (lambda message: None)
        self.output = output or (lambda record: None)
        self.buffer = ReorderBuffer(to_ns(config.timing.reorder_hold_s))
        self.t0_ns = t0_ns          # session clock origin; the first event if None
        self.t_ns = None            # data time: last processed event
        self.stats = Counter()
        self.rejected = Counter()   # reason -> count
        self.imu_rate, self.uwb_rate = RateMeter(), RateMeter(50)
        self.last_imu = None        # (seq, t_ns) of the last accepted IMU sample
        self.imu_link = {'state': 'unknown', 'text': '', 'info': None}
        self.uwb_offsets = deque(maxlen=50)   # receive ms - device ms, for the serial delay jitter
        self.markers = []
        self.controls = []
        self.uwb_map.clock = self.now_s
        # estimators
        self.mount = body_from_sensor(config.mount.body_from_sensor)
        self.phase, self.phase_text = 'idle', 'not started: no initial pose given'
        self.init = None                 # the experiment's init request
        self.calibration, self.calibration_fixes, self.calibration_end = [], [], None
        self.imu_only = self.fused = self.attitude = None
        self.separate_attitude = False
        self.use_uwb = config.ekf.use_uwb
        self.last_still = None
        self.last_publish, self.last_record = {}, {}
        self.experiments = 0
        self.start_info = None           # pose, source and IMU calibration warnings of the running experiment
        self.strapdown = config.imu.algorithm == 'strapdown'
        self.clipped = Counter()         # samples of this experiment at the end of the range: 'acc', 'gyro'

    # ---- clock of the data
    def now_s(self):
        return 0.0 if self.t_ns is None else to_s(self.t_ns - self.t0_ns)

    def rel_s(self, t_ns):
        return to_s(t_ns - self.t0_ns)

    # ---- input
    def submit(self, event):
        """One event in arrival order."""
        reason = problem(event)
        if reason:
            self.stats['malformed'] += 1
            self._decision(event.get('t_ns') if isinstance(event, dict) else None, 'input', 'rejected', reason)
            if (reason in ('imu_values_missing', 'imu_values_not_finite') and self.strapdown
                    and self.phase in ('calibrating', 'running')):
                self.phase, self.phase_text = 'interrupted', 'invalid IMU sample: restart required'
                self._event(event['t_ns'], 'imu_interrupted', text=self.phase_text)
            return
        if self.t0_ns is None:
            self.t0_ns = event['t_ns']
        released, late = self.buffer.push(event)
        if late is not None:
            self._late(late)
        for item in released:
            self._process(item)

    def finish(self):
        """End of the input: process everything still held."""
        for item in self.buffer.flush():
            self._process(item)

    def _late(self, event):
        kind = event['kind']
        self.stats[f'late_{kind}'] += 1
        if kind == 'uwb':                 # UWB-only does not depend on the IMU order; the fusion does
            self._uwb(event, late=True)
        elif kind in ('control', 'imu_link', 'uwb_link', 'display'):
            self._dispatch(event)         # a user action or link change is never dropped
        else:
            self._decision(event['t_ns'], kind, 'rejected', 'late')

    def _process(self, event):
        self.t_ns = event['t_ns'] if self.t_ns is None else max(self.t_ns, event['t_ns'])
        self._dispatch(event)

    def _dispatch(self, event):
        kind = event['kind']
        if kind == 'imu':
            self._imu(event)
        elif kind == 'uwb':
            self._uwb(event, late=False)
        elif kind == 'uwb_link':
            self._uwb_link(event)
        elif kind == 'imu_link':
            self.imu_link = {'state': event['state'], 'text': event.get('text', ''),
                             'info': event.get('info') or self.imu_link.get('info')}
            self._event(event['t_ns'], 'imu_link', state=event['state'], text=event.get('text', ''))
        elif kind == 'control':
            self.controls.append({'t_s': self.rel_s(event['t_ns']), 'name': event['name'], 'value': event['value']})
            self._control(event)
        elif kind == 'display':
            self.stats['display_events'] += 1   # logged only: must not change an estimate

    # ---- IMU
    def _imu(self, event):
        t = event['t_ns']
        if self.last_imu is not None:
            seq, previous = self.last_imu
            if event['seq'] == seq:
                return self._decision(t, 'imu', 'rejected', 'duplicate_sequence')
            if t <= previous:
                return self._decision(t, 'imu', 'rejected', 'time_not_increasing')
        gap = self.config.timing.imu_gap_s
        dt_s = None if self.last_imu is None else to_s(t - self.last_imu[1])
        if dt_s is not None and dt_s > gap:
            self.stats['imu_gaps'] += 1
            self._event(t, 'imu_gap', dt_s=round(dt_s, 6))
        self.last_imu = (event['seq'], t)
        self.stats['imu_samples'] += 1
        self.imu_rate.add(self.rel_s(t), gap)
        self._imu_sample(event, dt_s)

    def _imu_sample(self, event, dt_s):
        t_s = self.rel_s(event['t_ns'])
        acc, gyro = self.mount(event['acc_g']), self.mount(event['gyro_dps'])
        sample = Sample(t_s, *acc, *gyro)
        if self.phase in ('calibrating', 'running'):
            # Counted for the page with every algorithm. tilt still integrates the clipped reading, as it always
            # did, so that older sessions replay to the same outputs.
            for name, hit in zip(('acc', 'gyro'), clipped(sample)):
                self.clipped[name] += hit
        stale = self.config.timing.imu_stale_s
        if dt_s is not None and dt_s > stale and self.phase in ('calibrating', 'running'):
            if self.phase == 'calibrating':
                self.phase, self.phase_text = 'failed', f'start failed: no IMU data for {dt_s:.1f} s during the calibration'
                self._event(event['t_ns'], 'start_failed', text=self.phase_text)
            else:
                self.phase = 'interrupted'
                self.phase_text = (f'IMU data stopped for {dt_s:.1f} s: IMU-only and fused paused, '
                                   'start a new experiment from a known pose')
                self._event(event['t_ns'], 'experiment_interrupted', imu_gap_s=round(dt_s, 4))
        if self.phase == 'calibrating':
            if t_s < self.calibration_end:
                self.calibration.append(sample)
                self._publish_waiting(event['t_ns'])
                return
            self._finish_start(event['t_ns'])
        if self.phase != 'running':
            self._publish_waiting(event['t_ns'])
            return
        try:
            state, stops = self.imu_only.update(sample)
        except ValueError as exc:
            self.phase, self.phase_text = 'interrupted', str(exc)
            self._event(event['t_ns'], 'imu_interrupted', text=str(exc))
            self._publish_waiting(event['t_ns'])
            return
        still = state.still
        if self.separate_attitude:
            still = self.attitude.update(sample).still
        for stop in stops:            # imu_odometry gives the jump in its start frame: rotate it into the arena
            dx, dy = rotate(math.radians(self.imu_only.pose0[2]), stop['dx'], stop['dy'])
            self._event(event['t_ns'], 'stop_correction', mode=self.config.imu.stop_correction,
                        dx_m=round(dx, 4), dy_m=round(dy, 4), quiet_start_s=round(stop['quiet_start'], 4),
                        end_speed_mps=round(stop['end_speed'], 4))
        if state.still != self.last_still:
            self._event(event['t_ns'], 'imu_quiet' if state.still else 'imu_moving',
                        **({'rest': self.attitude.rest_note} if self.strapdown else {}))
            self.last_still = state.still
        if self.fused is not None and not self.fused.failed:
            try:
                for item in self.fused.imu(sample, dt_s, still):
                    self._event(event['t_ns'], **item)
            except FilterError as exc:
                self.fused.failed = f'filter error: {exc}'
                self._event(event['t_ns'], 'fusion_failed', text=str(exc))
        self._emit_estimates(event['t_ns'])

    # ---- experiment start
    def _start(self, t_ns, init):
        """Begin the calibration of a new experiment. init: {mode, x0_m, y0_m, yaw0_deg}."""
        self.experiments += 1
        self.imu_only = self.fused = self.attitude = None
        self.calibration, self.calibration_fixes = [], []
        self.last_still = None
        self.start_info = None
        self.clipped.clear()
        problem_text = _init_problem(init)
        if problem_text:
            self.phase, self.phase_text, self.init = 'failed', problem_text, None
            return self._event(t_ns, 'start_refused', text=problem_text)
        self.init = dict(init)
        self.phase, self.phase_text = 'calibrating', 'calibrating: keep the robot still'
        self.calibration_end = self.rel_s(t_ns) + self.config.init.calibration_s
        self._event(t_ns, 'calibration_started', init=self.init, calibration_s=self.config.init.calibration_s)

    def _finish_start(self, t_ns):
        init, cfg = self.init, self.config
        yaw0 = float(init['yaw0_deg'])
        try:
            imu_only_probe = len(self.calibration) >= cfg.imu.window
            if not imu_only_probe:
                raise ValueError(f'only {len(self.calibration)} IMU samples during the calibration')
            # Legacy odometry only warned about a disturbed calibration (and its
            # still flag checks gyro Z only). A live start must validate all six
            # channels before accepting their means as offsets. Keep the legacy
            # odometry equations unchanged for standalone historical analysis.
            calibration = calibrate(self.calibration, cfg.imu)
            spread = calibration.std
            if (max(spread.ax, spread.ay, spread.az) >= cfg.imu.acc_std
                    or max(spread.gx, spread.gy, spread.gz) >= cfg.imu.gyro_std):
                raise ValueError('calibration moved: repeat at confirmed rest')
            if init['mode'] == 'manual':
                x0, y0 = float(init['x0_m']), float(init['y0_m'])
                sigma, source, details = cfg.init.position_sigma_m, 'manual', {}
            else:
                fixes = self.calibration_fixes
                if len(fixes) < cfg.init.uwb_min_fixes:
                    raise ValueError(f'UWB start needs {cfg.init.uwb_min_fixes} FIX records while the robot is still; '
                                     f'got {len(fixes)}. Use a typed start, or check the anchors')
                mx, my = sum(f[0] for f in fixes) / len(fixes), sum(f[1] for f in fixes) / len(fixes)
                spread = math.sqrt(sum((f[0] - mx) ** 2 + (f[1] - my) ** 2 for f in fixes) / len(fixes))
                if spread > cfg.init.uwb_max_spread_m:
                    raise ValueError(f'the UWB fixes spread {spread:.2f} m during the calibration '
                                     f'(limit {cfg.init.uwb_max_spread_m} m)')
                x0, y0 = imu_position(mx, my, math.radians(yaw0), cfg.mount.tag_offset_m)
                sigma, source = cfg.init.uwb_position_sigma_m, f'uwb_mean_of_{len(fixes)}_fixes'
                details = {'uwb_tag_mean_m': [round(mx, 4), round(my, 4)], 'uwb_spread_m': round(spread, 4)}
            pose0 = (x0, y0, yaw0)
            self.imu_only = ImuOnly(self.calibration, cfg.imu, pose0, source)
            self.attitude, self.separate_attitude = attitude_for(self.imu_only, self.calibration, cfg.imu)
            self.fused = Fused(cfg, self.attitude, pose0, self.calibration[-1].t, sigma, source)
            self.fused.set_use_uwb(self.use_uwb, self.calibration[-1].t)
        except (ValueError, KeyError, TypeError) as exc:
            self.phase, self.phase_text = 'failed', f'start failed: {exc}'
            self.imu_only = self.fused = None
            return self._event(t_ns, 'start_failed', text=str(exc))
        from recording import calibration_warnings   # imu_odometry's own checks (Turkish texts)
        calibration = self.imu_only.calibration
        warnings = calibration_warnings(calibration)
        self.phase, self.phase_text = 'running', ''
        self.start_info = {'init_source': source, 'pose0': {'x_m': x0, 'y_m': y0, 'yaw_deg': yaw0},
                           'calibration_still': calibration.still, 'imu_warnings': warnings}
        self._event(t_ns, 'initialized', init_source=source, pose0={'x_m': x0, 'y_m': y0, 'yaw_deg': yaw0},
                    position_sigma_m=sigma, samples=len(self.calibration), calibration_still=calibration.still,
                    calibration_mean=list(calibration.mean[1:]), calibration_std=list(calibration.std[1:]),
                    imu_warnings=warnings, separate_attitude=self.separate_attitude, **details)

    # ---- UWB
    def _uwb(self, event, late):
        uwb_map = self.uwb_map
        message = uwb_map.handle(event['packet'], event.get('time_utc'))
        record = uwb_map.estimator.last_record
        if message is None or record is None:
            self.stats['uwb_ignored'] += 1
            return self._decision(event['t_ns'], 'uwb', 'ignored', 'other tag or repeated sequence')
        self.stats['uwb_packets'] += 1
        self.stats['uwb_' + record['fix_status']] += 1
        self.uwb_rate.add(self.rel_s(event['t_ns']))
        device = event.get('device_time_ms')
        if type(device) is int:
            self.uwb_offsets.append(event['t_recv_ns'] / 1e6 - device)
            if 'device_reset' in record['flags']:
                self.uwb_offsets.clear()
        self.output(self._uwb_output(event, record))
        self._uwb_fix(event, record, late)
        if not late:
            age = self.imu_age()
            if age is None or age > self.config.timing.imu_gap_s:
                self._publish_waiting(event['t_ns'])    # no IMU: keep the page told (stale, not started)

    def _uwb_output(self, event, record):
        fix = uwb_fix_m(record)
        return {'kind': 'estimate', 'source': 'uwb', 't_ns': event['t_ns'], 'seq': event['seq'],
                'sequence': record['sequence'], 'device_time_ms': record['device_timestamp_ms'],
                'status': record['fix_status'], 'x_m': fix['x_m'], 'y_m': fix['y_m'], 'yaw_deg': None,
                'residual_rms_m': fix['residual_rms_m'], 'hdop': record['hdop'],
                'anchors_used': record['anchors_used'], 'flags': record['flags'], 'in_bounds': record['in_bounds'],
                'reason': record['reason'], 'range_method': record['range_method'],
                'ranges_used_m': fix['ranges_used_m'], 'point': 'tag_antenna'}

    def _uwb_fix(self, event, record, late):
        t_s = self.rel_s(event['t_ns'])
        fix = uwb_fix_m(record)
        if self.phase == 'calibrating' and self.init and self.init['mode'] == 'uwb':
            if not late and record['fix_status'] == 'FIX' and record['in_bounds'] and t_s < self.calibration_end:
                self.calibration_fixes.append((fix['x_m'], fix['y_m']))
            return
        if self.phase != 'running' or self.fused is None or self.fused.failed:
            return
        imu_age = None if self.last_imu is None else t_s - self.rel_s(self.last_imu[1])
        try:
            decision = self.fused.uwb(t_s, record, fix, late, imu_age)
        except FilterError as exc:
            self.fused.failed = f'filter error: {exc}'
            return self._event(event['t_ns'], 'fusion_failed', text=str(exc))
        self.stats['fused_uwb_' + decision['result']] += 1
        if decision['reason']:
            self.rejected['uwb_update:' + decision['reason']] += 1
        self.output(dict({'kind': 'decision', 't_ns': event['t_ns']}, **decision))
        if decision.get('position_reset'):
            self._event(event['t_ns'], 'fused_position_reset')
        if decision['result'] == 'accepted':
            self._record_fused(event['t_ns'])

    def _uwb_link(self, event):
        if event['state'] == 'reset':
            self.uwb_map.estimator.reset()
        elif event['state'] == 'down':
            self.uwb_map.link_down(event.get('text', ''))
        self._event(event['t_ns'], 'uwb_link', state=event['state'], text=event.get('text', ''))

    # ---- controls
    def _control(self, event):
        name, value = event['name'], event.get('value')
        if name == 'rest_confirmation':
            enabled = (value or {}).get('enabled') is True
            if not self.strapdown:
                in_force, note = False, 'refused: only the strapdown algorithm uses it'
            elif self.phase != 'running':
                in_force, note = False, 'refused: no experiment running'
            else:
                in_force = self.attitude.confirm_rest(enabled)
                note = self.attitude.rest_note
            return self._event(event['t_ns'], name, enabled=enabled, in_force=in_force, note=note, source='operator')
        if name in ('session_begin', 'experiment_start'):
            init = (value or {}).get('init') if name == 'session_begin' else value
            self._event(event['t_ns'], 'control', name=name, value=value)
            if init:
                self._start(event['t_ns'], init)
            return
        if name == 'uwb_fusion':
            enabled = bool((value or {}).get('enabled'))
            self.use_uwb = enabled
            if self.fused is not None:
                self.fused.set_use_uwb(enabled, self.rel_s(event['t_ns']))
            return self._event(event['t_ns'], 'uwb_fusion', enabled=enabled)
        if name == 'marker':
            label = str((value or {}).get('label', ''))[:40]
            self.markers.append({'t_s': self.rel_s(event['t_ns']), 'label': label})
            self._event(event['t_ns'], 'marker', label=label)
        else:
            self._event(event['t_ns'], 'control', name=name, value=value)

    # ---- estimates: browser (publish_period_s) and outputs.jsonl (record_period_s), both on data time
    def _due(self, table, key, t_s, period):
        if t_s - table.get(key, -math.inf) >= period - 1e-9:
            table[key] = t_s
            return True
        return False

    def imu_age(self):
        if self.last_imu is None or self.t_ns is None:
            return None
        return to_s(self.t_ns - self.last_imu[1])

    def _emit_estimates(self, t_ns):
        t_s = self.rel_s(t_ns)
        out = self.config.output
        if self._due(self.last_publish, 'est', t_s, out.publish_period_s):
            for message in self.messages(t_ns):
                self.publish(message)
        if self._due(self.last_record, 'imu', t_s, out.record_period_s):
            self._record_imu(t_ns)
            self._record_fused(t_ns)

    def _record_imu(self, t_ns):
        w = self.imu_only.world()
        x, y = self._imu_xy(w)
        self.output({'kind': 'estimate', 'source': 'imu', 't_ns': t_ns, 'state': 'running',
                     'x_m': round(x, 5), 'y_m': round(y, 5), 'causal_x_m': round(w['x'], 5),
                     'causal_y_m': round(w['y'], 5), 'yaw_deg': round(w['yaw_deg'], 4), 'still': w['still'],
                     'speed_mps': round(w['speed'], 4), 'correction': self.config.imu.stop_correction,
                     'point': 'imu', 'init_source': self.imu_only.init_source,
                     **({'retrospective_x_m': round(w['cx'], 5), 'retrospective_y_m': round(w['cy'], 5),
                         'roll_deg': round(w['roll_deg'], 4), 'pitch_deg': round(w['pitch_deg'], 4),
                         **self._strapdown_details()} if self.strapdown else {})})

    def _imu_xy(self, world):
        """The IMU-only position that is shown and recorded: tilt and yaw with the retrospective stop
        correction (it jumps when a stop is confirmed), strapdown causal."""
        return (world['x'], world['y']) if self.strapdown else (world['cx'], world['cy'])

    def _strapdown_details(self):
        attitude = self.attitude
        return {'quality': 'unbounded_dead_reckoning', 'quiet_candidate': attitude.quiet_candidate,
                'rest_source': attitude.rest_source, 'rest_note': attitude.rest_note,
                'clipped_samples': attitude.clipped_samples}

    def _record_fused(self, t_ns):
        fused = self.fused
        if fused is None:
            return
        v = fused.values()
        status, state, _ = fused.state(self.rel_s(t_ns), self.imu_age())
        self.output({'kind': 'estimate', 'source': 'fused', 't_ns': t_ns, 'status': status, 'state': state,
                     'x_m': round(v['x'], 5), 'y_m': round(v['y'], 5), 'yaw_deg': round(v['yaw_deg'], 4),
                     'vx_mps': round(v['vx'], 4), 'vy_mps': round(v['vy'], 4), 'bias_dps': round(v['bias_dps'], 4),
                     'std_x_m': round(v['std_x'], 5), 'std_y_m': round(v['std_y'], 5), 'cov_xy_m2': round(v['cov_xy'], 7),
                     'std_yaw_deg': round(v['std_yaw_deg'], 4), 'std_bias_dps': round(v['std_bias_dps'], 4),
                     'use_uwb': fused.use_uwb, 'accepted': fused.accepted, 'rejected': fused.rejected,
                     'point': 'imu', 'init_source': fused.init_source,
                     **({'covariance_scope': 'conditional_on_attitude_and_accel_bias'} if self.strapdown else {})})

    def _publish_waiting(self, t_ns):
        if self._due(self.last_publish, 'wait', self.rel_s(t_ns), 0.2):
            for message in self.messages(t_ns):
                self.publish(message)

    def phase_reason(self, t_s):
        age = self.imu_age()
        if self.phase == 'calibrating' and (age is None or age > self.config.timing.imu_stale_s):
            return 'calibrating: waiting for IMU data'
        if self.phase == 'calibrating':
            left = max(0.0, self.calibration_end - t_s)
            return f'calibrating, keep still: {left:.1f} s left'
        return self.phase_text

    def messages(self, t_ns):
        """pose messages 'imu' and 'fused' (livemap/state.py contract; heading in rad, positions in m)."""
        t_s = self.rel_s(t_ns)
        if self.phase != 'running':
            reason = self.phase_reason(t_s)
            details = {'state': self.phase, 'text': reason}
            return [pose_message('imu', t_s, 'NO_FIX', reason=reason, details=details),
                    pose_message('fused', t_s, 'NO_FIX', reason=reason, details=details)]
        imu_age = self.imu_age()
        w = self.imu_only.world()
        stale = imu_age is None or imu_age > self.config.timing.imu_stale_s
        imu_details = {'state': 'stale' if stale else 'running', 'yaw_deg': w['yaw_deg'], 'yaw_wrapped_deg': wrap_deg(w['yaw_deg']),
                       'causal': {'x': w['x'], 'y': w['y']}, 'corrected': {'x': w['cx'], 'y': w['cy']},
                       'correction': self.config.imu.stop_correction, 'still': w['still'], 'speed': w['speed'],
                       'roll_deg': w['roll_deg'], 'pitch_deg': w['pitch_deg'], 'init_source': self.imu_only.init_source,
                       'point': 'imu'}
        if stale:
            imu = pose_message('imu', t_s, 'NO_FIX', reason='no IMU data', details=imu_details)
        else:
            if self.strapdown:
                imu_details.update(self._strapdown_details())
            x, y = self._imu_xy(w)
            imu = pose_message('imu', t_s, 'DEGRADED' if self.strapdown else 'FIX', x, y,
                               math.radians(w['yaw_deg']), details=imu_details)
        fused = self.fused
        status, state, text = fused.state(t_s, imu_age)
        v = fused.values()
        tag = fused.tag()
        decision = fused.last_decision or {}
        fused_details = {'state': state, 'text': text, 'yaw_deg': v['yaw_deg'], 'yaw_wrapped_deg': wrap_deg(v['yaw_deg']),
                         'sigma': {'x': v['std_x'], 'y': v['std_y'], 'yaw_deg': v['std_yaw_deg'], 'v': v['std_v']},
                         'bias_dps': v['bias_dps'], 'speed': math.hypot(v['vx'], v['vy']),
                         'tag': {'x': tag[0], 'y': tag[1]}, 'use_uwb': fused.use_uwb,
                         'uwb': {'accepted': fused.accepted, 'rejected': fused.rejected, 'resets': fused.resets,
                                 'last_result': decision.get('result'), 'last_reason': decision.get('reason'),
                                 'last_nis': decision.get('nis'),
                                 'since_accept_s': None if fused.last_accept is None else t_s - fused.last_accept},
                         'init_source': fused.init_source, 'point': 'imu'}
        if self.strapdown:
            fused_details['covariance_scope'] = 'conditional_on_attitude_and_accel_bias'
        if status == 'NO_FIX':
            fused_msg = pose_message('fused', t_s, 'NO_FIX', reason=text, details=fused_details)
        else:
            fused_msg = pose_message('fused', t_s, status, v['x'], v['y'], math.radians(v['yaw_deg']),
                                     reason=text or None, details=fused_details)
        return [imu, fused_msg]

    def method_status(self):
        """Compact state of the experiment for the status message."""
        t_s = self.now_s()
        return {'phase': self.phase, 'text': self.phase_reason(t_s), 'experiments': self.experiments,
                'init': self.init, 'use_uwb': self.use_uwb, 'start': self.start_info,
                'calibration_left_s': max(0.0, self.calibration_end - t_s) if self.phase == 'calibrating' else None}

    # ---- records
    def _decision(self, t_ns, what, result, reason, **details):
        self.rejected[f'{what}:{reason}'] += result == 'rejected'
        self.output(dict({'kind': 'decision', 't_ns': t_ns, 'what': what, 'result': result, 'reason': reason},
                         **details))

    def _event(self, t_ns, what, **details):
        self.output(dict({'kind': 'event', 't_ns': t_ns, 'what': what}, **details))

    # ---- status for the page
    def timing(self):
        now = self.now_s()
        timing = self.config.timing
        jitter = self.imu_rate.jitter_s()
        offsets = list(self.uwb_offsets)
        serial_jitter = (max(offsets) - min(offsets)) if len(offsets) > 1 else None
        return {'imu_rate_hz': round(self.imu_rate.rate(now, timing.imu_stale_s), 2),
                'imu_dt_jitter_ms': None if jitter is None else round(jitter * 1000, 2),
                'imu_max_gap_ms': round(self.imu_rate.max_gap_s * 1000, 1), 'imu_gaps': self.imu_rate.gaps,
                'uwb_rate_hz': round(self.uwb_rate.rate(now, timing.uwb_stale_s), 2),
                'uwb_max_gap_ms': round(self.uwb_rate.max_gap_s * 1000, 1),
                'uwb_receive_jitter_ms': None if serial_jitter is None else round(serial_jitter, 1),
                'held_events': len(self.buffer), 'late': {k[5:]: v for k, v in self.stats.items() if k.startswith('late_')}}

    def summary(self):
        final = {}
        if self.imu_only is not None and self.imu_only.state is not None and self.fused is not None:
            w = self.imu_only.world()
            v = self.fused.values()
            x, y = self._imu_xy(w)
            final = {'imu': {'x_m': x, 'y_m': y, 'causal_x_m': w['x'], 'causal_y_m': w['y'],
                             'yaw_deg': w['yaw_deg'], 'correction': self.config.imu.stop_correction},
                     'fused': {'x_m': v['x'], 'y_m': v['y'], 'yaw_deg': v['yaw_deg'], 'std_x_m': v['std_x'],
                               'std_y_m': v['std_y'], 'std_yaw_deg': v['std_yaw_deg'],
                               'accepted': self.fused.accepted, 'rejected': self.fused.rejected,
                               'resets': self.fused.resets, 'failed': self.fused.failed}}
        if self.strapdown and final:
            final['position_valid_at_end'] = self.phase == 'running' and not self.fused.failed
            final['quality'] = 'conditional_dead_reckoning' if final['position_valid_at_end'] else 'restart_required'
        return {'stats': dict(self.stats), 'rejected': dict(self.rejected), 'timing': self.timing(),
                'markers': list(self.markers), 'controls': list(self.controls), 'phase': self.phase,
                'phase_text': self.phase_text, 'final': final}


def _init_problem(init):
    """Why an initial-pose request is unusable, or None. Values come from people: check them."""
    if not isinstance(init, dict):
        return 'initial pose missing'
    mode = init.get('mode')
    if mode not in ('manual', 'uwb'):
        return "start mode must be 'manual' (typed x0, y0, yaw0) or 'uwb' (x0, y0 from UWB, typed yaw0)"
    names = ('x0_m', 'y0_m', 'yaw0_deg') if mode == 'manual' else ('yaw0_deg',)
    for name in names:
        value = init.get(name)
        if isinstance(value, str):
            try:
                value = float(value.replace(',', '.'))
            except ValueError:
                return f'{name} is not a number'
            init[name] = value
        if not (isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)):
            return f'{name} is missing or not a number'
    return None
