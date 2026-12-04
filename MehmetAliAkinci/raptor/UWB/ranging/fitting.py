"""Fit offset and affine calibration models from whole line-of-sight runs.

Every run is first reduced to one point: (reference_m, mean of its OK raw ranges). Samples
inside one static capture are strongly correlated and the run-to-run shift is the dominant
error, so each run counts once regardless of its sample count:

- offset: bias_m = unweighted mean over runs of (mean_raw - reference). The between-run
  standard deviation of those run biases is stored as a repeatability indicator.
- affine: ordinary least squares of mean_raw on reference over the run points
  (raw = scale * reference + offset_m), equal weight per run. Rejected (status not "ok")
  when fewer than ``affine_min_distinct_references`` distinct references exist, when the
  result is not finite, or when the scale leaves ``affine_scale_bounds``. With exactly two
  points the fit has no residual degrees of freedom and is marked so.

Fits never use the median filter, obstruction runs or runs with an unknown reference.
"""
from datetime import datetime, timezone
import math
import statistics

from .profiles import SCHEMA

DEFAULT_SETTINGS = {
    'samples': 'firmware status OK only; raw ranges (no median filter)',
    'run_reduction': 'mean of OK raw ranges per run',
    'offset_combination': 'unweighted mean of per-run mean errors (each run counts once)',
    'affine_method': 'ordinary least squares on run points, equal weight per run',
    'affine_min_distinct_references': 2,
    'affine_scale_bounds': [0.95, 1.05],
    'reference_rounding_m': 0.001,
    'eligible_runs': 'use=los_calibration, condition=open_view, reference_type measured or nominal',
}


def run_point(run_data):
    values = run_data.raw_values_m()
    if not values:
        return None
    mean_raw = statistics.fmean(values)
    return dict(run_id=run_data.spec.run_id, reference_m=run_data.spec.reference_m,
                reference_type=run_data.spec.reference_type, n_ok=len(values),
                mean_raw_m=mean_raw, mean_error_m=mean_raw - run_data.spec.reference_m)


def fit_offset(points):
    if not points:
        return {'status': 'rejected: no eligible runs'}
    errors = [point['mean_error_m'] for point in points]
    return {'status': 'ok', 'bias_m': statistics.fmean(errors), 'n_runs': len(points),
            'between_run_sd_m': statistics.stdev(errors) if len(errors) > 1 else None,
            'run_bias_range_m': [min(errors), max(errors)]}


def fit_affine(points, min_distinct=2, scale_bounds=(0.95, 1.05), rounding=0.001):
    distinct = sorted({round(point['reference_m'] / rounding) * rounding for point in points})
    if len(distinct) < min_distinct:
        return {'status': f'rejected: underdetermined ({len(distinct)} distinct reference '
                          f'distance(s); need >= {min_distinct})', 'n_runs': len(points),
                'n_distinct_references': len(distinct)}
    xs = [point['reference_m'] for point in points]
    ys = [point['mean_raw_m'] for point in points]
    x_mean, y_mean = statistics.fmean(xs), statistics.fmean(ys)
    sxx = sum((x - x_mean) ** 2 for x in xs)
    sxy = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys))
    scale = sxy / sxx if sxx > 0 else float('nan')
    offset = y_mean - scale * x_mean
    result = {'n_runs': len(points), 'n_distinct_references': len(distinct),
              'residual_dof': len(points) - 2}
    if not (math.isfinite(scale) and math.isfinite(offset)):
        return dict(result, status='rejected: non-finite fit')
    residuals = [y - (scale * x + offset) for x, y in zip(xs, ys)]
    result.update(scale=scale, offset_m=offset,
                  run_residual_rms_m=math.sqrt(statistics.fmean(r * r for r in residuals)))
    if not scale_bounds[0] <= scale <= scale_bounds[1]:
        return dict(result, status=f'rejected: scale {scale:.4f} outside {list(scale_bounds)}')
    result['status'] = 'ok'
    if result['residual_dof'] == 0:
        result['warning'] = 'exactly determined: no residual degrees of freedom'
    return result


def fit_pair(points, settings=DEFAULT_SETTINGS):
    references = [point['reference_m'] for point in points]
    return {
        'tag_id': None, 'anchor_id': None,
        'source_runs': [point['run_id'] for point in points],
        'reference_types': sorted({point['reference_type'] for point in points}),
        'fitted_interval_m': [min(references), max(references)] if references else None,
        'run_points': [{key: (round(value, 6) if isinstance(value, float) else value)
                        for key, value in point.items()} for point in points],
        'offset': fit_offset(points),
        'affine': fit_affine(points, settings['affine_min_distinct_references'],
                             tuple(settings['affine_scale_bounds']), settings['reference_rounding_m']),
    }


def fit_profile(run_data_list, version, manifest='config/calibration/runs.csv', settings=None,
                parent=None, status='provisional', notes=None):
    """Fit every (tag, anchor) pair that has eligible runs. Returns a profile document."""
    settings = dict(DEFAULT_SETTINGS, **(settings or {}))
    groups = {}
    for data in run_data_list:
        if not data.spec.fit_eligible:
            continue
        point = run_point(data)
        if point is not None:
            groups.setdefault((data.spec.tag_id, data.spec.anchor_id), []).append(point)
    pairs = []
    for (tag, anchor), points in sorted(groups.items()):
        entry = fit_pair(points, settings)
        entry.update(tag_id=tag, anchor_id=anchor)
        pairs.append(entry)
    return {
        'schema': SCHEMA,
        'profile_id': f'uwb-range-cal-v{version:03d}',
        'version': version,
        'created_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'status': status,
        'units': 'm',
        'parent_profile': parent,
        'manifest': manifest,
        'fit_settings': settings,
        'notes': notes or [],
        'pairs': pairs,
    }
