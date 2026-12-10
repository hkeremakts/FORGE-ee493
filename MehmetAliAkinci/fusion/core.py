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
"""
from collections import Counter, deque
import math

from .frames import uwb_fix_m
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
        """Estimators hook (stage 3)."""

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
        """Fusion hook (stage 3)."""

    def _uwb_link(self, event):
        if event['state'] == 'reset':
            self.uwb_map.estimator.reset()
        elif event['state'] == 'down':
            self.uwb_map.link_down(event.get('text', ''))
        self._event(event['t_ns'], 'uwb_link', state=event['state'], text=event.get('text', ''))

    # ---- controls
    def _control(self, event):
        name, value = event['name'], event.get('value')
        if name == 'marker':
            label = str((value or {}).get('label', ''))[:40]
            self.markers.append({'t_s': self.rel_s(event['t_ns']), 'label': label})
            self._event(event['t_ns'], 'marker', label=label)
        else:
            self._event(event['t_ns'], 'control', name=name, value=value)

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
        return {'stats': dict(self.stats), 'rejected': dict(self.rejected), 'timing': self.timing(),
                'markers': list(self.markers), 'controls': list(self.controls)}
