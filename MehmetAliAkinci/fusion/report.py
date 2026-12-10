"""Errors against MEASURED references only, per session and as a campaign summary. Raw data is never changed.

Per session:
- end: the mean of each method's estimates over the last ``end_window_s`` before the session end, against
  ``reference.end``. Only the fields listed in ``reference.end.measured`` are compared; a nominal target
  never is. x and y errors separately, the horizontal error only when both were measured, the yaw error
  wrapped to (-180, 180], and the total-turn error (continuous yaw difference, for the full turn).
- points: a measured reference point whose label equals a marker label is compared with the mean over
  [marker, marker + point_window_s] (the robot stands still there). Stop points only: no full-path truth.
- static UWB (tests ``uwb_point`` and ``static``): spread of the UWB-only fixes (precision) and error of their
  mean (accuracy), next to the sigma the EKF assumes, to check the UWB noise assumption.
UWB-only reports the tag antenna; IMU-only and fused the IMU. A reference of the other point is moved with the
measured yaw and the session's tag offset; without a measured yaw that works only for a zero offset,
otherwise the comparison is skipped and the reason given.

Campaign: absolute errors per test and method: n, mean, median, min-max. Sessions not used are listed with
the reason (incomplete, synthetic, no measured reference, excluded by the user); nothing is dropped silently.
"""
import json
import math
from pathlib import Path
import statistics
import time

from . import paths
from .config import apply_overrides
from .frames import imu_position, tag_position, yaw_error_deg
from .runtime import replay_session, session_config
from .session import load_session

METHODS = ('uwb', 'imu', 'imu_causal', 'fused')     # imu: as published, stop-corrected ('both') with tilt and yaw,
                                                    # causal with strapdown; imu_causal: never corrected
POINT = {'uwb': 'tag', 'imu': 'imu', 'imu_causal': 'imu', 'fused': 'imu'}
STATIC_TESTS = ('uwb_point', 'static')
METRICS = ('horizontal_m', 'dx_m', 'dy_m', 'yaw_deg', 'turn_deg')


def usable(o, source):
    if o.get('kind') != 'estimate' or o.get('source') != source or o.get('x_m') is None:
        return False
    return o.get('status', 'FIX') in ('FIX', 'DEGRADED') if source != 'imu' else True


def window(outputs, method, t0, t1):
    source = 'imu' if method == 'imu_causal' else method
    if source in ('imu', 'fused'):
        valid = True
        for event in outputs:
            if not isinstance(event.get('t_ns'), int) or event['t_ns'] > t1:
                continue
            what = event.get('what')
            if what == 'initialized':
                valid = True
                t0 = max(t0, event['t_ns'])
            elif what in ('calibration_started', 'imu_interrupted', 'experiment_interrupted', 'start_failed'):
                valid = False
            elif source == 'fused' and (what == 'fusion_failed' or
                                       (what == 'zupt' and event.get('accepted') is False)):
                valid = False
        if not valid:
            return []       # the last pose before a fault is not an estimate of the end or of a stop point
    items = [o for o in outputs if usable(o, source) and t0 <= o['t_ns'] <= t1]
    if method == 'imu_causal':
        items = [dict(o, x_m=o['causal_x_m'], y_m=o['causal_y_m']) for o in items]
    return items


def mean_pose(items):
    if not items:
        return None
    yaws = [o['yaw_deg'] for o in items if o.get('yaw_deg') is not None]
    pose = {'n': len(items), 'x_m': statistics.fmean(o['x_m'] for o in items),
            'y_m': statistics.fmean(o['y_m'] for o in items),
            'yaw_deg': statistics.fmean(yaws) if yaws else None}   # continuous yaw: a plain mean is fine
    if items[0].get('still') is not None:
        pose['still_fraction'] = sum(1 for o in items if o.get('still')) / len(items)
    if items[0].get('state') is not None:
        pose['states'] = sorted({o['state'] for o in items})
    return pose


def reference_at(ref, want, offset):
    """(x, y, yaw, note): the measured reference moved to the point 'imu' or 'tag'; None = not measured."""
    measured = set(ref.get('measured') or ())
    x = ref.get('x_m') if 'x_m' in measured else None
    y = ref.get('y_m') if 'y_m' in measured else None
    yaw = ref.get('yaw_deg') if 'yaw_deg' in measured else None
    point = ref.get('point', 'imu')
    if point == want or tuple(offset) == (0.0, 0.0) or x is None or y is None:
        return x, y, yaw, None
    if yaw is None:
        return None, None, None, (f'reference is the {point} position, the tag offset is not zero and the yaw '
                                  f'was not measured: cannot move it to the {want}')
    move = tag_position if want == 'tag' else imu_position
    x, y = move(x, y, math.radians(yaw), offset)
    return x, y, yaw, f'reference moved from the {point} to the {want} with the measured yaw'


def errors(pose, ref_x, ref_y, ref_yaw):
    out = {}
    if pose is None:
        return out
    if ref_x is not None:
        out['dx_m'] = pose['x_m'] - ref_x
    if ref_y is not None:
        out['dy_m'] = pose['y_m'] - ref_y
    if ref_x is not None and ref_y is not None:
        out['horizontal_m'] = math.hypot(out['dx_m'], out['dy_m'])
    if ref_yaw is not None and pose.get('yaw_deg') is not None:
        out['yaw_deg'] = yaw_error_deg(pose['yaw_deg'], ref_yaw)
        out['turn_deg'] = pose['yaw_deg'] - ref_yaw
    return out


def session_end_ns(outputs):
    ends = [o['t_ns'] for o in outputs if o.get('what') == 'control' and o.get('name') == 'session_end']
    if ends:
        return ends[-1]
    times = [o['t_ns'] for o in outputs if isinstance(o.get('t_ns'), int)]
    return max(times) if times else None


def static_uwb(outputs, t0, t1, ekf):
    fixes = [o for o in outputs if o.get('kind') == 'estimate' and o.get('source') == 'uwb' and t0 <= o['t_ns'] <= t1]
    good = [o for o in fixes if o['status'] in ('FIX', 'DEGRADED') and o['x_m'] is not None]
    counts = {s: sum(1 for o in fixes if o['status'] == s) for s in ('FIX', 'DEGRADED', 'NO_FIX')}
    if len(good) < 2:
        return {'n': len(good), 'counts': counts}
    hdop = [o['hdop'] for o in good if o.get('hdop')]
    mean_hdop = statistics.fmean(hdop) if hdop else None
    return {'n': len(good), 'counts': counts, 'x_m': statistics.fmean(o['x_m'] for o in good),
            'y_m': statistics.fmean(o['y_m'] for o in good), 'std_x_m': statistics.stdev(o['x_m'] for o in good),
            'std_y_m': statistics.stdev(o['y_m'] for o in good), 'mean_hdop': mean_hdop,
            'assumed_sigma_m': None if mean_hdop is None else
            max(ekf.get('uwb_range_sigma_m', 0.06) * max(mean_hdop, 1.0), ekf.get('uwb_sigma_min_m', 0.05)),
            'residual_rms_m_median': statistics.median(o['residual_rms_m'] for o in good if o.get('residual_rms_m') is not None)
            if any(o.get('residual_rms_m') is not None for o in good) else None,
            '_good': good}


def analyze_session(folder, assignments=(), end_window_s=2.0, point_window_s=1.0):
    data = load_session(folder)
    meta = data.meta
    outputs = data.outputs
    params = meta.get('params') or {}
    if assignments:
        config = apply_overrides(session_config(meta), list(assignments))
        outputs, _, _ = replay_session(folder, config)
        params = config.as_dict()
    offset = tuple((params.get('mount') or {}).get('tag_offset_m') or (0.0, 0.0))
    test = meta.get('test') or {}
    reference = meta.get('reference') or {}
    end_ref = reference.get('end')
    result = {'session': Path(folder).name, 'test': (test.get('name') or '').lower(), 'repeat': test.get('repeat'),
              'complete': bool(meta.get('complete')), 'synthetic': bool(meta.get('synthetic')),
              'problems': list(data.problems), 'changed_params': list(assignments), 'tag_offset_m': list(offset),
              'nominal': reference.get('nominal'), 'reference_end': end_ref, 'end': {}, 'points': [], 'flags': []}
    if not result['complete']:
        result['flags'].append('session not closed cleanly (incomplete): ' + str(meta.get('end_reason')))
    t_end = session_end_ns(outputs)
    begin = next((o['t_ns'] for o in outputs if o.get('what') == 'control' and o.get('name') == 'session_begin'), None)
    if t_end is None:
        result['flags'].append('no outputs')
        return result
    t0 = t_end - round(end_window_s * 1e9)
    for method in METHODS:
        pose = mean_pose(window(outputs, method, t0, t_end))
        row = {'pose': pose}
        if pose is None:
            row['note'] = f'no usable estimate in the last {end_window_s:g} s'
        elif end_ref and end_ref.get('measured'):
            rx, ry, ryaw, note = reference_at(end_ref, POINT[method], offset)
            row['errors'] = errors(pose, rx, ry, ryaw if method != 'uwb' else None)
            if note:
                row['note'] = note
        result['end'][method] = row
    if not (end_ref and end_ref.get('measured')):
        result['flags'].append('no measured end reference: end errors not computed (the nominal target is never used)')
    imu_pose = result['end'].get('imu', {}).get('pose') or {}
    if imu_pose.get('still_fraction') is not None and imu_pose['still_fraction'] < 0.8:
        result['flags'].append(f"IMU rest not established in the end window ({imu_pose['still_fraction']:.0%}); no stationary assumption")
    fused_pose = result['end'].get('fused', {}).get('pose') or {}
    if fused_pose.get('states') and fused_pose['states'] != ['running']:
        result['flags'].append(f"fused state in the end window: {', '.join(fused_pose['states'])}")
    markers = [o for o in outputs if o.get('what') == 'marker']
    for label, point in sorted((reference.get('points') or {}).items()):
        mark = next((m for m in markers if m.get('label', '').strip().lower() == label.strip().lower()), None)
        item = {'label': label, 'reference': point}
        if mark is None:
            item['note'] = 'no marker with this label: not compared'
        else:
            t1 = mark['t_ns'] + round(point_window_s * 1e9)
            ref = dict(point, measured=['x_m', 'y_m'])
            item['methods'] = {}
            for method in METHODS:
                pose = mean_pose(window(outputs, method, mark['t_ns'], t1))
                rx, ry, _, note = reference_at(ref, POINT[method], offset)
                item['methods'][method] = {'pose': pose, 'errors': errors(pose, rx, ry, None), 'note': note}
        result['points'].append(item)
    if result['test'] in STATIC_TESTS and begin is not None:
        stats = static_uwb(outputs, begin + round(1e9), t_end, params.get('ekf') or {})
        good = stats.pop('_good', [])
        if end_ref and end_ref.get('measured') and stats['n'] >= 2:
            rx, ry, _, note = reference_at(end_ref, 'tag', offset)
            if rx is not None and ry is not None:
                stats['mean_error_m'] = math.hypot(stats['x_m'] - rx, stats['y_m'] - ry)
                stats['rms_error_m'] = math.sqrt(statistics.fmean((o['x_m'] - rx) ** 2 + (o['y_m'] - ry) ** 2 for o in good))
            if note:
                stats['note'] = note
        result['static_uwb'] = stats
    return result


def summarize(results, include_incomplete=False, include_synthetic=False, excluded=None):
    """Group by test; absolute errors per method: n, mean, median, min, max. Returns (summary, exclusions)."""
    excluded = dict(excluded or {})
    used, exclusions = [], []
    for r in results:
        reason = excluded.get(r['session'])
        if reason:
            exclusions.append((r['session'], 'excluded by the user: ' + reason))
        elif not r['complete'] and not include_incomplete:
            exclusions.append((r['session'], 'incomplete session (use --include-incomplete to use it)'))
        elif r['synthetic'] and not include_synthetic:
            exclusions.append((r['session'], 'synthetic data: not a physical result'))
        elif not any(row.get('errors') for row in r['end'].values()):
            exclusions.append((r['session'], 'no measured end reference or no estimate in the end window'))
        else:
            used.append(r)
    summary = {}
    for r in used:
        for method, row in r['end'].items():
            for metric, value in (row.get('errors') or {}).items():
                summary.setdefault(r['test'], {}).setdefault(method, {}).setdefault(metric, []).append(abs(value))
    table = {}
    for test, methods in summary.items():
        for method, metrics in methods.items():
            for metric, values in metrics.items():
                table.setdefault(test, {}).setdefault(method, {})[metric] = {
                    'n': len(values), 'mean': statistics.fmean(values), 'median': statistics.median(values),
                    'min': min(values), 'max': max(values)}
    return table, exclusions


def text_report(results, table, exclusions, end_window_s):
    def f(v, d=3):
        return '-' if v is None else f'{v:+.{d}f}'
    lines = [f'Errors against MEASURED references only (end = mean of the last {end_window_s:g} s). '
             'UWB-only: tag antenna; IMU-only (stop-corrected) and fused: IMU.', '']
    for r in results:
        head = f"{r['session']}  test={r['test']} r{r['repeat']}" + ('' if r['complete'] else '  INCOMPLETE') + \
               ('  SYNTHETIC' if r['synthetic'] else '') + (f"  params changed: {r['changed_params']}" if r['changed_params'] else '')
        lines.append(head)
        ref = r['reference_end']
        lines.append('  reference end: ' + ('none measured' if not (ref and ref.get('measured')) else
                     f"{ref.get('point', 'imu')} " + ', '.join(f"{k}={ref[k]}" for k in ref['measured']) + f" ({ref.get('how', '')})"))
        if r['nominal']:
            lines.append(f"  nominal plan (not used for errors): {r['nominal']}")
        for method in METHODS:
            row = r['end'].get(method) or {}
            pose, e = row.get('pose'), row.get('errors') or {}
            if pose is None:
                lines.append(f"  {method:10s} {row.get('note', '')}")
                continue
            lines.append(f"  {method:10s} end x {pose['x_m']:.3f} y {pose['y_m']:.3f} yaw {'-' if pose['yaw_deg'] is None else format(pose['yaw_deg'], '.1f')}"
                         f" | dx {f(e.get('dx_m'))} dy {f(e.get('dy_m'))} horiz {f(e.get('horizontal_m'))} m"
                         f" yaw {f(e.get('yaw_deg'), 1)} turn {f(e.get('turn_deg'), 1)} deg" + (f"  [{row['note']}]" if row.get('note') else ''))
        for item in r['points']:
            if 'methods' not in item:
                lines.append(f"  point {item['label']}: {item['note']}")
                continue
            parts = [f"{m} {f((v.get('errors') or {}).get('horizontal_m'))}" for m, v in item['methods'].items()]
            lines.append(f"  point {item['label']} (stop, 1 s after the marker) horizontal error m: " + ', '.join(parts))
        if 'static_uwb' in r:
            s = r['static_uwb']
            if s.get('n', 0) >= 2:
                lines.append(f"  static UWB: {s['n']} fixes {s['counts']}, std x {s['std_x_m'] * 100:.1f} cm, std y {s['std_y_m'] * 100:.1f} cm, "
                             f"mean HDOP {f(s['mean_hdop'], 2)}, EKF assumes sigma {f(s['assumed_sigma_m'])} m"
                             + (f", error of the mean {s['mean_error_m'] * 100:.1f} cm, RMS {s['rms_error_m'] * 100:.1f} cm" if 'mean_error_m' in s else ''))
        for flag in r['flags']:
            lines.append('  NOTE ' + flag)
        lines.append('')
    lines.append('Campaign summary (absolute errors; mean / median / min-max; m or deg):')
    for test, methods in sorted(table.items()):
        for method in METHODS:
            for metric in METRICS:
                s = (methods.get(method) or {}).get(metric)
                if s:
                    lines.append(f"  {test:10s} {method:10s} {metric:12s} n={s['n']}  {s['mean']:.3f} / {s['median']:.3f} / {s['min']:.3f}-{s['max']:.3f}")
    lines.append('Not used:' if exclusions else 'Not used: none')
    for name, reason in exclusions:
        lines.append(f'  {name}: {reason}')
    return '\n'.join(lines)


def expand(arguments):
    """Session folders from the arguments: a session folder, or a folder of sessions."""
    folders = []
    for argument in arguments:
        path = Path(argument)
        if (path / 'session.json').exists():
            folders.append(path)
        elif path.is_dir():
            folders.extend(sorted(p.parent for p in path.glob('*/session.json')))
        else:
            raise FileNotFoundError(f'{argument} is not a session folder')
    return folders


def run(arguments, assignments=(), end_window_s=2.0, point_window_s=1.0, include_incomplete=False,
        include_synthetic=False, excluded=None, out=None):
    results = [analyze_session(folder, assignments, end_window_s, point_window_s) for folder in expand(arguments)]
    table, exclusions = summarize(results, include_incomplete, include_synthetic, excluded)
    text = text_report(results, table, exclusions, end_window_s)
    out = Path(out) if out else paths.DATA / 'analysis' / time.strftime('report_%Y%m%d_%H%M%S')
    out.mkdir(parents=True, exist_ok=False)
    document = {'end_window_s': end_window_s, 'point_window_s': point_window_s, 'changed_params': list(assignments),
                'sessions': results, 'summary': table, 'not_used': [{'session': n, 'reason': r} for n, r in exclusions]}
    (out / 'report.json').write_text(json.dumps(document, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    (out / 'report.txt').write_text(text + '\n', encoding='utf-8')
    return text, out, document
