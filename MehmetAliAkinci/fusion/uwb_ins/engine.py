"""Event engine of the UWB + IMU fusion: the same input events as fusion/ (inputs.jsonl envelope, timebase.py) in,
estimate records out. Live, simulated-live, replay and the synthetic evaluation all use this class.

    events (any arrival order) -> ReorderBuffer (time order, hold) -> IMU:  RawImuSample -> UwbInsFilter.imu
                                                                       UWB:  LocalizationEngine (existing ranging,
                                                                             calibration, plausibility, solver)
                                                                             -> UWB-only fix record (always)
                                                                             -> fused: ranges OR the fix, once
Nothing here reads a clock for estimation; processing time is measured only to report latency.

Output records (dicts, one JSON line each):
  {'type': 'estimate', 't_s', 'mode', 'algorithm', 'status' VALID|DEGRADED|INVALID, 'reasons', 'x', 'y' (IMU point),
   'tag_x', 'tag_y', 'yaw_deg', 'yaw_unwrapped_deg', 'turn_deg', 'sigma_h_m', 'sigma_yaw_deg', 'consistency',
   'anchors'} every health.output_period_s. turn_deg is signed net rotation from the requested initial yaw.
  {'type': 'uwb', 't_s', 'status' FIX|DEGRADED|NO_FIX, 'x', 'y' (tag), 'hdop', 'reason', 'update'}  every UWB packet
  {'type': 'event', 't_s', 'name', 'text'}  start, failures, resets, anchor exclusion
"""
import math
import time
from collections import deque

from .. import paths  # noqa: F401
from ..frames import G, uwb_fix_m
from ..reorder import ReorderBuffer
from . import inertial
from .filter import UwbInsFilter, wrap_pi

RECORD_SCHEMA = 'raptor-uwb-ins-output/1'


def open_uwb(arena, range_method=None, solver=None):
    """The existing UWB localization engine (ranging pipeline, calibration profile, solver) for this arena."""
    from localization.localization_engine import LocalizationEngine, resolve_profile
    method = range_method or arena.range_method
    return LocalizationEngine(arena, method, solver or arena.solver, resolve_profile(arena, method))


def mounting_for(spec):
    """None for the identity (keeps the S3 numerics bit for bit), else a MountingTransform from the signed axes."""
    from ..frames import AXES
    if tuple(s.strip().lower() for s in spec) == ('+x', '+y', '+z'):
        return None
    R = [[0, 0, 0] for _ in range(3)]
    for row, text in enumerate(spec):
        axis, sign = AXES[text.strip().lower()]
        R[row][axis] = sign
    from calibration.frames import MountingTransform
    return MountingTransform(R, mounting_id='fusion_body_from_sensor', status='assumed',
                             description=f'body_from_sensor {list(spec)} (fusion mount convention)')


class Latency:
    def __init__(self):
        self.values = {'imu': [], 'uwb': []}

    def add(self, kind, seconds):
        self.values[kind].append(seconds * 1e3)

    def summary(self):
        out = {}
        for kind, v in self.values.items():
            if v:
                s = sorted(v)
                out[kind] = {'n': len(s), 'mean_ms': round(sum(s) / len(s), 4),
                             'p99_ms': round(s[min(len(s) - 1, int(0.99 * len(s)))], 4), 'max_ms': round(s[-1], 4)}
        return out


class ImuTimeGrid:
    """Pi read time -> S0 sensor time. The IMU stages (raptor/IMU S0 TimestampChecker) require sample times on a
    whole-period grid (t_nominal_ns, sample counter x period) and reject other steps as 'irregular'; the fusion
    readers stamp each sample with its Pi monotonic read midpoint (jitter about +-2 ms, measured rate 99.99 Hz on the
    2026-12-10 sessions). Each sample advances the grid by n periods, n = round(step / period) with hysteresis: the
    grid may lead or lag the read time by up to 0.75 period before a sample is dropped (lead) or a one-period gap is
    inserted (lag), so the read-to-grid error stays below 0.75 period (7.5 ms at 100 Hz) and is bounded over hours.
    Exact-grid inputs (synthetic, raptor/IMU recordings) pass unchanged."""

    def __init__(self, period_ns):
        self.period, self.t_grid = int(period_ns), None
        self.dropped = self.gaps = 0
        self.max_error_ns = 0

    def map(self, t_ns):
        """Grid time of a sample read at t_ns, or None (dropped: the grid already leads by 0.75 period)."""
        if self.t_grid is None:
            self.t_grid = int(t_ns)
            return self.t_grid
        e = t_ns - self.t_grid                       # read time since the previous grid time
        n = max(1, math.ceil(e / self.period - 0.75))   # fewest periods that keep the lag below 0.75 period
        err = t_ns - (self.t_grid + n * self.period)
        if err < -0.75 * self.period:                # grid would lead by more than 0.75 period: drop this sample
            self.dropped += 1
            return None
        if n >= 2:
            self.gaps += 1
        self.t_grid += n * self.period
        self.max_error_ns = max(self.max_error_ns, abs(err))
        return self.t_grid


class UwbInsEngine:
    def __init__(self, config, arena, start, period_ns=10_000_000, emit=None):
        """config: UwbInsConfig. arena: the localization ArenaConfig the filter believes (anchor survey).
        start: {'source': 'manual'|'uwb'|'unknown', 'x', 'y' (tag, m; manual), 'yaw_deg', optional 'position_sigma_m',
        'yaw_sigma_deg'}. emit: callable(record) or None (records are then returned by submit/finish only)."""
        self.cfg, self.arena, self.start_spec = config, arena, dict(start)
        self._initial_yaw = math.radians(float(start.get('yaw_deg') or 0.0))
        self._continuous_yaw = self._initial_yaw
        self.emit = emit
        self.reorder = ReorderBuffer(int(config.health.reorder_hold_s * 1e9))
        u = config.uwb
        self.uwb = open_uwb(arena, u.range_method or None, u.solver or None)
        self.filter = None
        if config.mode != 'uwb_only':
            profile = inertial.load_profile(config.inertial.profile)
            self.filter = UwbInsFilter(config, arena, profile, period_ns, mounting_for(config.geometry.body_from_sensor))
            self.filter.set_start(self._resolve_start)
        self.start_fixes = deque(maxlen=50)
        self.last_imu_t = self.last_uwb_t = self.last_fix_t = self.last_fix = None
        self.next_output_t = None
        self.failed = None
        self.latency = Latency()
        self.counts = {'imu': 0, 'uwb': 0, 'late_events': 0, 'imu_rejected': 0, 'arena_changes': 0}
        self.grid = ImuTimeGrid(period_ns)
        self.startup_reported = False
        self.excluded_seen = set()
        self.t0_ns = None

    # --- input -------------------------------------------------------------------------------------------------------

    def submit(self, event):
        if event.get('kind') == 'uwb' and self.cfg.uwb.latency_s:
            # latency compensation BEFORE time ordering: the packet is then processed when the IMU state reaches
            # the measurement time (as fusion/core.py does with timing.uwb_latency_s)
            event = dict(event, t_ns=event['t_ns'] - int(self.cfg.uwb.latency_s * 1e9))
        released, late = self.reorder.push(event)
        out = []
        if late is not None:
            self.counts['late_events'] += 1
            out.append(self._event(late['t_ns'], 'late_input', f"{late['kind']} older than the reorder hold: dropped"))
        for e in released:
            out.extend(self._process(e))
        return out

    def finish(self):
        out = []
        for e in self.reorder.flush():
            out.extend(self._process(e))
        return out

    def _process(self, event):
        if self.t0_ns is None:
            self.t0_ns = event['t_ns']
        kind = event.get('kind')
        if kind == 'imu':
            return self._imu(event)
        if kind == 'uwb':
            return self._uwb(event)
        if kind == 'control' and event.get('name') == 'uwb_ins_arena':
            return self._arena(event)
        return []

    def t_s(self, t_ns):
        return (t_ns - self.t0_ns) * 1e-9

    def _event(self, t_ns, name, text=''):
        rec = {'type': 'event', 't_s': round(self.t_s(t_ns), 4) if self.t0_ns is not None else 0.0,
               'name': name, 'text': text}
        if self.emit:
            self.emit(rec)
        return rec

    # --- IMU ---------------------------------------------------------------------------------------------------------

    def _imu(self, event):
        t_ns = event['t_ns']
        if event.get('accel_range_g', 2) not in (2, 4):
            self.counts['imu_rejected'] += 1
            return [self._event(t_ns, 'imu_rejected', 'Unsupported accelerometer range')]
        if self.last_imu_t is not None and t_ns <= self.last_imu_t:
            self.counts['imu_rejected'] += 1
            return []
        out = []
        if self.last_imu_t is not None and (t_ns - self.last_imu_t) * 1e-9 > self.cfg.health.imu_stale_s:
            out.append(self._event(t_ns, 'imu_gap', f'no IMU for {(t_ns - self.last_imu_t) * 1e-9:.2f} s'))
        self.last_imu_t = t_ns
        self.counts['imu'] += 1
        t_grid = self.grid.map(t_ns)
        if self.filter is not None and self.failed is None and t_grid is not None:
            from calibration.interface import RawImuSample
            # New MPU recordings carry the range. Recover the signed ADC counts
            # for exact saturation checks. Keep the SI path for legacy replays.
            counts = None
            if 'accel_range_g' in event:
                scale = 32768 // event['accel_range_g']
                counts = (tuple(round(a * scale) for a in event['acc_g']) +
                          tuple(round(w * 131) for w in event['gyro_dps']))
            raw = RawImuSample(sample_id=int(event.get('seq', self.counts['imu'])), t_sensor_ns=int(t_grid),
                               accel_m_s2=tuple(a * G for a in event['acc_g']),
                               gyro_rad_s=tuple(math.radians(w) for w in event['gyro_dps']),
                               t_host_ns=event.get('t_recv_ns'), raw_counts=counts)
            started = self.filter.started
            t = time.perf_counter()
            try:
                self.filter.imu(raw)
                # The INS latches invalid on a long gap or gyro saturation.
                # Fresh incoming packets do not make its frozen pose usable.
                reason = getattr(self.filter.nav, 'invalid_reason', None)
                if reason:
                    self.failed = f'IMU navigation stopped: {reason}. Restart at rest.'
                    out.append(self._event(t_ns, 'failed', self.failed))
            except (ValueError, RuntimeError, FloatingPointError) as exc:
                self.failed = str(exc)
                out.append(self._event(t_ns, 'failed', self.failed))
            self.latency.add('imu', time.perf_counter() - t)
            if not started and not self.startup_reported and self.filter.startup_failure():
                self.startup_reported = True
                out.append(self._event(t_ns, 'imu_startup_failed', ', '.join(self.filter.startup_failure()) +
                                       ': restart with the robot at rest for the whole startup window'))
            if not started and self.filter.started:
                x, y, yaw, sp, sy = self.filter.start
                out.append(self._event(t_ns, 'started', f'start ({x:.3f}, {y:.3f}) m, yaw {math.degrees(yaw):.1f} deg, '
                                                       f'sigma {sp:.2f} m / {math.degrees(sy):.1f} deg'))
        if self.next_output_t is None:
            self.next_output_t = t_ns
        if t_ns >= self.next_output_t:
            self.next_output_t = t_ns + int(self.cfg.health.output_period_s * 1e9)
            out.append(self._estimate(t_ns))
        return out

    def _resolve_start(self):
        """Start pose at the first navigation epoch (the robot has been at rest for the IMU startup window)."""
        s, i = self.start_spec, self.cfg.init
        source = s.get('source', 'manual')
        yaw = math.radians(float(s['yaw_deg']))
        yaw_sigma = math.radians(float(s.get('yaw_sigma_deg', i.yaw_sigma_deg)))
        if source == 'manual':
            return float(s['x']), float(s['y']), yaw, float(s.get('position_sigma_m', i.position_sigma_m)), yaw_sigma
        fixes = list(self.start_fixes)[-25:]
        if source == 'uwb':
            if len(fixes) < i.uwb_min_fixes:
                raise ValueError(f'start from UWB needs {i.uwb_min_fixes} FIX records at rest, got {len(fixes)}')
            mx, my = sum(f[0] for f in fixes) / len(fixes), sum(f[1] for f in fixes) / len(fixes)
            spread = max(math.hypot(f[0] - mx, f[1] - my) for f in fixes)
            if spread > i.uwb_max_spread_m:
                raise ValueError(f'UWB start fixes spread {spread:.2f} m > {i.uwb_max_spread_m} m: not at rest or NLOS')
            return mx, my, yaw, float(s.get('position_sigma_m', i.uwb_position_sigma_m)), yaw_sigma
        if source == 'unknown':
            a = self.arena
            cx, cy = a.origin[0] + a.width / 2.0, a.origin[1] + a.height / 2.0
            return cx, cy, yaw, float(s.get('position_sigma_m', i.unknown_position_sigma_m)), yaw_sigma
        raise ValueError(f"start source must be manual, uwb or unknown, not {source!r}")

    # --- UWB ---------------------------------------------------------------------------------------------------------

    def _uwb(self, event):
        t_ns = event['t_ns']
        self.counts['uwb'] += 1
        t = time.perf_counter()
        record = self.uwb.process_packet(event['packet'], 'live')
        if record is None:
            return []
        fix = uwb_fix_m(record)
        status = record['fix_status']
        from localization.coordinate_system import to_metres
        fixd = {'x': fix['x_m'], 'y': fix['y_m'], 'status': status, 'hdop': record.get('hdop'),
                'residuals': {k: to_metres(e['residual'], record['units']) for k, e in record['anchors'].items()
                              if e.get('residual') is not None}}
        self.last_uwb_t, self.last_fix = t_ns, fixd
        if status == 'FIX':
            self.last_fix_t = t_ns
            if self.filter is not None and not self.filter.started:
                self.start_fixes.append((fix['x_m'], fix['y_m']))
        upd = None
        out = []
        f = self.filter
        if f is not None and self.cfg.mode == 'fused' and self.failed is None:
            if self.cfg.uwb.update == 'range':
                ranges = {int(k): v for k, v in fix['ranges_used_m'].items()}
                upd = f.uwb_ranges(t_ns, ranges, fixd) if ranges else {'applied': False, 'reason': 'no_ranges'}
            else:
                upd = f.uwb_position(t_ns, fixd)
            self.latency.add('uwb', time.perf_counter() - t)
            if upd.get('reset'):
                why = ('two or more anchors inconsistent with the state' if upd.get('reason') == 'anchors_inconsistent'
                       else 'every UWB measurement rejected repeatedly')
                out.append(self._event(t_ns, 'position_reset', f'{why}: horizontal position re-initialised'))
            for anchor_id, info in f.anchor_report(t_ns).items():
                if info['state'] != 'ok' and anchor_id not in self.excluded_seen:
                    self.excluded_seen.add(anchor_id)
                    out.append(self._event(t_ns, 'anchor_excluded', f'A{anchor_id}: innovations inconsistent '
                                                                    '(NLOS, outlier burst or moved anchor)'))
                elif info['state'] == 'ok':
                    self.excluded_seen.discard(anchor_id)
        rec = {'type': 'uwb', 't_s': round(self.t_s(t_ns), 4), 'status': status, 'x': fix['x_m'], 'y': fix['y_m'],
               'hdop': record.get('hdop'), 'reason': record.get('reason'),
               'anchors_used': record.get('anchors_used'), 'update': upd}
        if self.emit:
            self.emit(rec)
        out.append(rec)
        return out

    def _arena(self, event):
        """Anchor survey changed (anchor relocated and re-measured): new UWB engine; filter keeps its state."""
        from localization.coordinate_system import parse_config
        arena = parse_config(event['value'])
        self.arena = arena
        self.uwb = open_uwb(arena, self.cfg.uwb.range_method or None, self.cfg.uwb.solver or None)
        if self.filter is not None:
            self.filter.arena_changed(arena)
        self.counts['arena_changes'] += 1
        return [self._event(event['t_ns'], 'arena_changed', 'anchor coordinates replaced; anchor health restarted')]

    # --- estimate + health -------------------------------------------------------------------------------------------

    def _estimate(self, t_ns):
        h, mode = self.cfg.health, self.cfg.mode
        rec = {'type': 'estimate', 't_s': round(self.t_s(t_ns), 4), 'mode': mode,
               'algorithm': None if self.filter is None else self.cfg.inertial.algorithm}
        reasons = []
        if mode == 'uwb_only':
            status, reasons = self._uwb_only_status(t_ns)
            if status != 'INVALID':
                rec.update(tag_x=round(self.last_fix['x'], 4), tag_y=round(self.last_fix['y'], 4))
            return self._finish(rec, status, reasons)
        f = self.filter
        if self.failed:
            return self._finish(rec, 'INVALID', [f'failed: {self.failed}'])
        if not f.started:
            failure = f.startup_failure()
            if failure:
                return self._finish(rec, 'INVALID', ['imu_startup_failed (' + ', '.join(failure) + '): the IMU startup '
                                                     'window was rejected (motion or missing samples); restart at rest'])
            return self._finish(rec, 'INVALID', ['imu_startup: keep the robot still (IMU calibration window)'])
        pose = f.pose()
        rec['motion'] = f.motion_diagnostics()
        # Keep the map angle wrapped. Sum shortest signed changes at engine
        # output rate, independent of the slower browser refresh.
        if math.isfinite(pose['yaw']):
            self._continuous_yaw += wrap_pi(pose['yaw'] - self._continuous_yaw)
            rec['yaw_unwrapped_deg'] = round(math.degrees(self._continuous_yaw), 3)
            rec['turn_deg'] = round(math.degrees(self._continuous_yaw - self._initial_yaw), 3)
        rec.update(x=round(pose['x'], 4), y=round(pose['y'], 4), tag_x=round(pose['tag_x'], 4),
                   tag_y=round(pose['tag_y'], 4), yaw_deg=round(math.degrees(wrap_pi(pose['yaw'])), 3))
        status = 'VALID'
        if pose['sigma_h'] is None:
            status, reasons = 'DEGRADED', ['no covariance (S4/S5 IMU-only estimator)']
        else:
            rec.update(sigma_h_m=round(pose['sigma_h'], 4), sigma_yaw_deg=round(math.degrees(pose['sigma_yaw']), 3),
                       P_xy=[[round(v, 8) for v in row] for row in pose['P_xy']])
            if pose['sigma_h'] > h.max_position_sigma_m:
                status = 'INVALID'
                reasons.append(f"position sigma {pose['sigma_h']:.2f} m > {h.max_position_sigma_m} m")
            elif pose['sigma_h'] > h.degraded_position_sigma_m:
                status = 'DEGRADED'
                reasons.append(f"position sigma {pose['sigma_h']:.2f} m")
            if math.degrees(pose['sigma_yaw']) > h.degraded_yaw_sigma_deg and status == 'VALID':
                status = 'DEGRADED'
                reasons.append(f"heading sigma {math.degrees(pose['sigma_yaw']):.1f} deg (not yet observed)")
        if mode == 'imu_only':
            reasons.append('imu_only: dead reckoning, no absolute correction')
            if status == 'VALID':
                status = 'DEGRADED'
        else:
            age = None if f.last_update_t_ns is None else (t_ns - f.last_update_t_ns) * 1e-9
            if age is None or age > h.uwb_stale_s:
                reasons.append('uwb_outage: coasting on the IMU' if age is not None else 'no UWB update yet')
                status = 'DEGRADED' if status == 'VALID' else status
            cons = f.consistency()
            rec['consistency'] = cons
            if cons and cons['state'] == 'optimistic':
                reasons.append(f"innovations larger than predicted (mean NIS {cons['mean_nis']:.2f})")
                status = 'DEGRADED' if status == 'VALID' else status
            anchors = f.anchor_report(t_ns)
            rec['anchors'] = anchors
            bad = [f'A{k}:{v["state"]}' for k, v in anchors.items() if v['state'] != 'ok']
            if bad:
                reasons.append('anchors ' + ', '.join(bad))
                status = 'DEGRADED' if status == 'VALID' else status
        if self.last_imu_t is not None and (t_ns - self.last_imu_t) * 1e-9 > h.imu_stale_s:
            status, reasons = 'INVALID', reasons + ['imu_stale']
        return self._finish(rec, status, reasons)

    def _uwb_only_status(self, t_ns):
        """UWB-only = the existing solver fix of the newest packet (tag position), never extrapolated."""
        fix = self.last_fix
        if fix is None or (t_ns - self.last_uwb_t) * 1e-9 > self.cfg.health.uwb_stale_s:
            return 'INVALID', ['uwb_stale']
        if fix['status'] == 'NO_FIX' or fix['x'] is None:
            return 'INVALID', ['uwb NO_FIX']
        return ('VALID', []) if fix['status'] == 'FIX' else ('DEGRADED', ['uwb DEGRADED fix'])

    def _finish(self, rec, status, reasons):
        rec['status'], rec['reasons'] = status, reasons
        if self.emit:
            self.emit(rec)
        return rec

    def summary(self):
        f = self.filter
        return {'schema': RECORD_SCHEMA, 'mode': self.cfg.mode, 'counts': dict(self.counts),
                'filter_counts': None if f is None else dict(f.counts), 'failed': self.failed,
                'latency': self.latency.summary(), 'reorder_late': self.reorder.late,
                'imu_time_grid': {'dropped': self.grid.dropped, 'gaps': self.grid.gaps,
                                  'max_error_ms': round(self.grid.max_error_ns / 1e6, 3)},
                'config': self.cfg.as_dict()}
