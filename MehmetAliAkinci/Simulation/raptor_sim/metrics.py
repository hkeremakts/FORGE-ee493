"""Scoring against the simulator truth. This is the only consumer of truth besides sensor synthesis and logging.

Reference point: every estimate is the TAG antenna point, so it is compared with the true tag position at the time the
estimate refers to (UWB: receive time, so latency counts as error). RMSE uses valid estimates only; coverage says how
many of the expected ones existed. 'numeric' also counts poses the estimator itself marked invalid.
"""
import bisect
import math

import numpy as np

from .settings import wrap_deg

SOURCES = ('uwb', 'imu', 'fused')
RECOVERED_M, HOLD_S = 0.15, 1.0


class Truth:
    """Append-only true states: t, tag x, tag y, yaw deg, speed, yaw rate."""

    def __init__(self):
        self.t, self.rows = [], []

    def add(self, t, x, y, yaw_deg, speed, rate_dps):
        self.t.append(t), self.rows.append((x, y, yaw_deg, speed, rate_dps))

    def at(self, t):
        i = bisect.bisect_left(self.t, t)
        if i <= 0 or i >= len(self.t):
            return self.rows[0 if i <= 0 else -1] if self.t and -0.02 < t - self.t[0 if i <= 0 else -1] < 0.02 else None
        a, b, t0, t1 = self.rows[i - 1], self.rows[i], self.t[i - 1], self.t[i]
        k = (t - t0) / (t1 - t0)
        return (a[0] + k * (b[0] - a[0]), a[1] + k * (b[1] - a[1]), a[2] + k * wrap_deg(b[2] - a[2]),
                a[3] + k * (b[3] - a[3]), a[4] + k * (b[4] - a[4]))


def stats(errors):
    """errors: rows (ex, ey, eh or nan)."""
    if not len(errors):
        return None
    e = np.asarray(errors, float)
    d = np.hypot(e[:, 0], e[:, 1])
    h = e[:, 2][np.isfinite(e[:, 2])]
    r = lambda v: round(float(v), 5)
    return {'n': len(e), 'rmse_m': r(np.sqrt(np.mean(d ** 2))), 'rmse_x_m': r(np.sqrt(np.mean(e[:, 0] ** 2))),
            'rmse_y_m': r(np.sqrt(np.mean(e[:, 1] ** 2))), 'mae_m': r(d.mean()), 'std_m': r(d.std()), 'max_m': r(d.max()),
            'bias_x_m': r(e[:, 0].mean()), 'bias_y_m': r(e[:, 1].mean()), 'final_m': r(d[-1]),
            'heading_mae_deg': r(np.abs(h).mean()) if len(h) else None, 'heading_max_deg': r(np.abs(h).max()) if len(h) else None}


def pose_values(message):
    """(t, x, y, heading deg or None, valid) of a pose message, also for a numeric pose marked invalid; else None."""
    pose, valid = message.get('pose'), True
    if pose is None:
        pose, valid = (message.get('details') or {}).get('diagnostic_pose'), False
    if pose is None:
        return None
    h = pose.get('heading')
    return message['t'], pose['x'], pose['y'], None if h is None else math.degrees(h), valid


class Scorer:
    def __init__(self, truth, expected_hz):
        """expected_hz: source -> estimates per second that should exist."""
        self.truth, self.expected = truth, expected_hz
        self.rows = {s: [] for s in SOURCES}             # t, ex, ey, eh, valid, x, y
        self.count = {s: 0 for s in SOURCES}
        self.start = None
        self.range_error, self.latency = [], []

    def begin(self, t):
        if self.start is None:
            self.start = t

    def add(self, message):
        s = message['source']
        if self.start is None or s not in self.rows or message['t'] < self.start:
            return
        if self.rows[s] and message['t'] <= self.rows[s][-1][0]:
            return                                       # same estimate published again
        v = pose_values(message)
        if v is None:
            return
        t, x, y, h, valid = v
        ref = self.truth.at(t)
        if ref is None:
            return
        self.rows[s].append((t, x - ref[0], y - ref[1], math.nan if h is None else wrap_deg(h - ref[2]), valid, x, y))

    def add_ranges(self, sample):
        """Range error is a different quantity from position error and is reported separately."""
        if self.start is None or sample['t'] < self.start:
            return
        for k, true in sample['truth'].items():
            got = (sample['delivered'] or {}).get(k)
            if got is not None:
                self.range_error.append(got - true)
        if sample['delivered'] is not None:
            self.latency.append(sample['latency_s'])

    def rests(self):
        """[(t0, t1)] intervals of at least 2 s with the robot truly still."""
        out, begin = [], None
        for t, row in zip(self.truth.t[::4], self.truth.rows[::4]):
            still = row[3] < 0.003 and abs(row[4]) < 0.2 and self.start is not None and t >= self.start
            if still and begin is None:
                begin = t
            elif not still and begin is not None:
                if t - begin >= 2:
                    out.append((begin, t))
                begin = None
        if begin is not None and self.truth.t[-1] - begin >= 2:
            out.append((begin, self.truth.t[-1]))
        return out

    def report(self, window_s=None, rests=True):
        end = self.truth.t[-1] if self.truth.t else 0.0
        start = self.start if self.start is not None else end
        since = start if window_s is None else max(start, end - window_s)
        span = max(1e-9, end - since)
        still = self.rests() if rests and window_s is None else []
        out = {'start_s': round(start, 3), 'end_s': round(end, 3), 'sources': {}}
        for s, rows in self.rows.items():
            rows = [r for r in rows if r[0] >= since]
            good = [r[1:4] for r in rows if r[4]]
            entry = {'valid': stats(good), 'numeric': stats([r[1:4] for r in rows]), 'update_hz': round(len(rows) / span, 2),
                     'availability': round(min(1.0, len(good) / max(1.0, span * self.expected[s])), 4)}
            drift = []
            for a, b in still:
                seg = [r for r in rows if a + 0.5 <= r[0] <= b]
                if len(seg) > 1:
                    drift.append(math.hypot(seg[-1][5] - seg[0][5], seg[-1][6] - seg[0][6]))
            entry['stationary_drift_m'] = round(max(drift), 5) if drift else None
            out['sources'][s] = entry
        if window_s is None:
            e = np.asarray(self.range_error)
            out['uwb_range'] = None if not len(e) else {'n': len(e), 'rmse_m': round(float(np.sqrt((e ** 2).mean())), 5),
                                                         'bias_m': round(float(e.mean()), 5)}
            out['uwb_latency_s'] = round(float(np.mean(self.latency)), 4) if self.latency else None
        return out

    def recovery(self, source, fault_end):
        """Seconds after fault_end until the position error stays below RECOVERED_M for HOLD_S. None: not within the run."""
        since = None
        for t, ex, ey, _, valid, *_ in self.rows[source]:
            if t < fault_end:
                continue
            if valid and math.hypot(ex, ey) < RECOVERED_M:
                since = t if since is None else since
                if t - since >= HOLD_S:
                    return round(since - fault_end, 3)
            else:
                since = None
        return None


def fault_report(scorer, windows, alarms):
    """windows: [{'id','label','start','end'}] session s. alarms: [(t, text)] raised by the estimators themselves.
    An alarm is not proof of its cause. Alarms of the start-up calibration (no fix yet) are not counted."""
    out = []
    for w in windows:
        hit = next(((t, text) for t, text in alarms if t >= max(w['start'], scorer.start or 0.0) and (w['end'] is None or t <= w['end'] + 1)), None)
        row = {**w, 'detected_after_s': None if hit is None else round(hit[0] - w['start'], 3), 'detected_by': None if hit is None else hit[1]}
        if w['end'] is not None:
            row['recovery_s'] = {s: scorer.recovery(s, w['end']) for s in ('uwb', 'fused')}
        out.append(row)
    return out


class Alarms:
    """Estimator-side warnings (rejections, exclusions, lost fixes) as a time series, without any use of truth."""

    def __init__(self):
        self.items, self.last = [], {}

    def _raise(self, t, key, text):
        if self.last.get(key) != text:
            self.last[key] = text
            if text:
                self.items.append((t, text))

    def pose(self, message):
        if message['source'] in ('uwb', 'fused'):
            bad = message['status'] != 'FIX'
            self._raise(message['t'], message['source'], f"{message['source']} {message['status']}: {message.get('reason') or ''}"[:120] if bad else None)

    def output(self, t, record):
        if record.get('type') == 'uwb' and record.get('engine') == 'fused':
            anchors = (record.get('update') or {}).get('anchors') or {}
            bad = sorted(str(k) for k, v in anchors.items() if str(k).isdigit() and v != 'used')
            self._raise(t, 'range', 'A' + ', A'.join(bad) + ' reddedildi (NIS / w-test)' if bad else None)
