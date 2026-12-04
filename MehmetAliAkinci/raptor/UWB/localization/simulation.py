"""Synthetic four-anchor data in the exact RAPTOR packet format (for solver validation only).

Synthetic results validate the implementation, not physical accuracy. Ground truth is
written to a separate sidecar file and is never read by replay or live processing.
"""
import json
import math
import random

from .coordinate_system import from_metres


def true_range(anchor, x, y, tag_z):
    return math.sqrt((x - anchor.x) ** 2 + (y - anchor.y) ** 2 + (tag_z - anchor.z) ** 2)


def make_packet(config, x, y, sequence, timestamp_ms, rng=None, noise_m=0.0, bias_m=None,
                drop=None, drop_status='TIMEOUT'):
    """One tag report for true position (x, y) metres.

    bias_m: {anchor_id: metres added to that anchor's range}; drop: {anchor_id: probability}
    (1.0 = always missing). Anchors of the set that are not in the config always time out.
    """
    rng = rng or random.Random(0)
    bias_m = bias_m or {}
    drop = drop or {}
    ranges = []
    for anchor_id in range(4 * config.set_id - 3, 4 * config.set_id + 1):
        anchor = config.anchors.get(anchor_id)
        missing = anchor is None or rng.random() < drop.get(anchor_id, 0.0)
        if missing:
            ranges.append({'anchor_id': anchor_id, 'distance_mm': None, 'status': drop_status, 'timestamp_ms': None})
            continue
        distance = true_range(anchor, x, y, config.tag_z) + bias_m.get(anchor_id, 0.0)
        if noise_m:
            distance += rng.gauss(0.0, noise_m)
        ranges.append({'anchor_id': anchor_id, 'distance_mm': max(0, int(round(distance * 1000))),
                       'status': 'OK', 'timestamp_ms': timestamp_ms - 10})
    return {'tag_id': config.tag_id, 'set_id': config.set_id, 'sequence': sequence,
            'timestamp_ms': timestamp_ms, 'ranges': ranges}


def loop_trajectory(config, count):
    """Ellipse through the arena interior (35 % of width/height around the centre)."""
    cx = config.origin[0] + config.width / 2
    cy = config.origin[1] + config.height / 2
    return [(cx + 0.35 * config.width * math.cos(2 * math.pi * i / count),
             cy + 0.35 * config.height * math.sin(2 * math.pi * i / count)) for i in range(count)]


def write_capture(config, capture_path, truth_path, count=100, seed=1, noise_m=0.02, bias_m=None,
                  drop=None, rate_hz=5.0, start_sequence=1000, start_ms=200000):
    rng = random.Random(seed)
    period = int(round(1000 / rate_hz))
    with open(capture_path, 'x', encoding='utf-8', newline='\n') as capture, \
            open(truth_path, 'x', encoding='utf-8', newline='\n') as truth:
        for index, (x, y) in enumerate(loop_trajectory(config, count)):
            sequence, timestamp = start_sequence + index, start_ms + index * period
            packet = make_packet(config, x, y, sequence, timestamp, rng, noise_m, bias_m, drop)
            capture.write(json.dumps(packet, separators=(',', ':')) + '\n')
            truth.write(json.dumps({'sequence': sequence, 'x': round(from_metres(x, config.display_units), 4),
                                    'y': round(from_metres(y, config.display_units), 4),
                                    'units': config.display_units}) + '\n')
    return count


def compare_solvers(config, engine_factory, solvers=('linear', 'nls', 'robust'), grid=9, trials=5,
                    noise_m=0.03, bias_m=0.5, seed=1):
    """Same corrupted inputs for every solver: one anchor at a time gets +bias_m.

    Returns per-solver statistics for clean and corrupted cases, and for the robust solver
    how often the most down-weighted anchor is the corrupted one.
    """
    rng = random.Random(seed)
    anchors = sorted(a for a, spec in config.anchors.items() if spec.enabled)
    margin_x, margin_y = 0.05 * config.width, 0.05 * config.height
    xs = [config.origin[0] + margin_x + i * (config.width - 2 * margin_x) / (grid - 1) for i in range(grid)]
    ys = [config.origin[1] + margin_y + i * (config.height - 2 * margin_y) / (grid - 1) for i in range(grid)]
    cx, cy = config.origin[0] + config.width / 2, config.origin[1] + config.height / 2
    central_radius = 0.25 * min(config.width, config.height)
    cases = [('clean', None)] + [(f'bias_A{a}', a) for a in anchors]
    results = {solver: {} for solver in solvers}
    sequence = 1
    for x in xs:
        for y in ys:
            central = math.hypot(x - cx, y - cy) <= central_radius
            for trial in range(trials):
                for case, bad in cases:
                    packet_seed = rng.random()
                    packet = make_packet(config, x, y, sequence, 1000 + 200 * sequence, random.Random(packet_seed),
                                         noise_m, {bad: bias_m} if bad else None)
                    sequence += 1
                    for solver in solvers:
                        record = engine_factory(solver).process_packet(packet)
                        bucket = results[solver].setdefault('clean' if bad is None else 'corrupted', {
                            'errors_m': [], 'status': {}, 'identified': 0, 'identifiable_cases': 0,
                            'central_identified': 0, 'central_cases': 0, 'flagged_high_residual': 0})
                        bucket['status'][record['fix_status']] = bucket['status'].get(record['fix_status'], 0) + 1
                        if record['x'] is None:
                            continue
                        scale = {'m': 1.0, 'cm': 0.01, 'mm': 0.001}[record['units']]
                        bucket['errors_m'].append(math.hypot(record['x'] * scale - x, record['y'] * scale - y))
                        bucket['flagged_high_residual'] += 'high_residual' in record['flags']
                        if bad is not None and solver == 'robust':
                            weights = {int(k): v['weight'] for k, v in record['anchors'].items() if v['weight'] is not None}
                            suspect = min(weights, key=weights.get) if weights and min(weights.values()) < 1 else None
                            bucket['identifiable_cases'] += 1
                            bucket['identified'] += suspect == bad
                            if central:
                                bucket['central_cases'] += 1
                                bucket['central_identified'] += suspect == bad
    summary = []
    for solver, buckets in results.items():
        for case, bucket in buckets.items():
            errors = sorted(bucket['errors_m'])
            n = len(errors)
            row = {'solver': solver, 'case': case, 'fixes': n, 'status': bucket['status'],
                   'median_error_m': errors[n // 2] if n else None,
                   'rmse_m': math.sqrt(sum(e * e for e in errors) / n) if n else None,
                   'p95_error_m': errors[max(1, math.ceil(0.95 * n)) - 1] if n else None,
                   'max_error_m': errors[-1] if n else None,
                   'high_residual_flag_rate': bucket['flagged_high_residual'] / n if n else None}
            if solver == 'robust' and case == 'corrupted':
                row['identification_rate'] = bucket['identified'] / bucket['identifiable_cases'] if bucket['identifiable_cases'] else None
                row['central_identification_rate'] = (bucket['central_identified'] / bucket['central_cases']
                                                      if bucket['central_cases'] else None)
            summary.append(row)
    settings = dict(grid=grid, trials=trials, noise_m=noise_m, bias_m=bias_m, seed=seed,
                    positions=len(xs) * len(ys), corrupted_anchor_cases=len(anchors),
                    central_radius_m=central_radius)
    return {'settings': settings, 'summary': summary}
