"""Run-split evaluation of range methods against reference distances.

Splitting is always by whole capture run; samples of one capture are never divided between
training and evaluation. Schemes and labels:

- ``no-fit``      raw and median: no parameters are fitted, every run is evaluated as is.
- ``training``    calibrated methods, profile fitted on all eligible LOS runs, evaluated on
                  those same runs (in-sample; optimistic).
- ``loro``        leave-one-run-out: fit on all other LOS runs, evaluate the held-out run.
- ``lodo``        leave-one-distance-out: fit on LOS runs at other reference distances,
                  evaluate every run at the held-out distance (affine extrapolates here).
- ``exploratory`` runs that are not LOS calibration runs (human obstruction, or condition
                  not confirmed) with the all-LOS profile; never used for fitting.

Metrics are per run, in millimetres, on the target pair's results. Signed error is
processed range minus reference. P95 is the nearest-rank 95th percentile of |error|.
``valid_rate`` is valid outputs / de-duplicated packets of the run.
"""
from collections import Counter
import math
import statistics

from .fitting import fit_profile
from .pipeline import build_pipeline, needs_profile
from .profiles import CalibrationProfile, validate

SCHEME_LABELS = {'no-fit': 'parameter-free (no fit)', 'training': 'training (in-sample)',
                 'loro': 'held-out run', 'lodo': 'held-out distance',
                 'exploratory': 'exploratory (not a LOS calibration run; profile trained on all LOS runs)'}


def p95_nearest_rank(values):
    ordered = sorted(values)
    return ordered[max(1, math.ceil(0.95 * len(ordered))) - 1]


def error_metrics(errors_m, n_packets):
    metrics = dict(n_packets=n_packets, n_valid=len(errors_m),
                   valid_rate=round(len(errors_m) / n_packets, 4) if n_packets else None)
    if not errors_m:
        return dict(metrics, bias_mm=None, mae_mm=None, rmse_mm=None, p95_abs_mm=None,
                    min_error_mm=None, max_error_mm=None, sd_mm=None)
    errors = [error * 1000.0 for error in errors_m]
    absolute = [abs(error) for error in errors]
    return dict(metrics,
                bias_mm=round(statistics.fmean(errors), 2),
                mae_mm=round(statistics.fmean(absolute), 2),
                rmse_mm=round(math.sqrt(statistics.fmean(e * e for e in errors)), 2),
                p95_abs_mm=round(p95_nearest_rank(absolute), 2),
                min_error_mm=round(min(errors), 2), max_error_mm=round(max(errors), 2),
                sd_mm=round(statistics.stdev(errors), 2) if len(errors) > 1 else None)


def apply_method(run_data, method, profile=None, median_max_gap_s=0.5):
    """Run one range method over a run from a clean state; return (errors_m, flag counts)."""
    pipeline = build_pipeline(method, profile, median_max_gap_s)
    pipeline.reset()
    errors, flags = [], Counter()
    for packet in run_data.packets:
        for measurement in pipeline.process_packet(packet):
            if measurement.anchor_id != run_data.spec.anchor_id:
                continue
            flags.update(measurement.flags)
            if measurement.valid:
                errors.append(measurement.value_m - run_data.spec.reference_m)
    return errors, dict(flags)


def evaluate_run(run_data, method, profile=None, scheme='no-fit', trained_on=None, median_max_gap_s=0.5):
    errors, flags = apply_method(run_data, method, profile, median_max_gap_s)
    spec = run_data.spec
    record = dict(run_id=spec.run_id, pair=f'T{spec.tag_id}-A{spec.anchor_id}',
                  reference_m=spec.reference_m, reference_type=spec.reference_type,
                  condition=spec.condition, scheme=scheme, label=SCHEME_LABELS[scheme],
                  method=method, trained_on=sorted(trained_on) if trained_on else None, flags=flags,
                  **error_metrics(errors, len(run_data.packets)))
    if profile is not None and needs_profile(method):
        kind = method.split('+')[0]
        entry = profile.pairs.get((spec.tag_id, spec.anchor_id))
        if kind == 'calibrated':
            kind = (entry or {}).get('method')
        record['model_status'] = (entry or {}).get(kind, {}).get('status', 'no entry for pair')
        record['profile_id'] = profile.profile_id
    return record


def _profile(train, settings=None):
    return CalibrationProfile(validate(fit_profile(train, version=0, settings=settings)))


def _reference_key(run_data):
    return round(run_data.spec.reference_m, 3)


def cross_validate(run_data_list, methods, settings=None, median_max_gap_s=0.5):
    records = []
    pairs = {}
    for data in run_data_list:
        if data.spec.use == 'exclude' or data.spec.reference_m is None:
            continue
        pairs.setdefault((data.spec.tag_id, data.spec.anchor_id), []).append(data)
    calibrated = [method for method in methods if needs_profile(method)]
    free = [method for method in methods if not needs_profile(method)]
    for pair_runs in pairs.values():
        los = [data for data in pair_runs if data.spec.fit_eligible]
        other = [data for data in pair_runs if not data.spec.fit_eligible]
        for data in los + other:
            for method in free:
                scheme = 'no-fit' if data in los else 'exploratory'
                records.append(evaluate_run(data, method, None, scheme, None, median_max_gap_s))
        if not calibrated or not los:
            continue
        full = _profile(los, settings)
        trained = [data.spec.run_id for data in los]
        for data in los:
            for method in calibrated:
                records.append(evaluate_run(data, method, full, 'training', trained, median_max_gap_s))
        for data in other:
            for method in calibrated:
                records.append(evaluate_run(data, method, full, 'exploratory', trained, median_max_gap_s))
        for held in los:
            train = [data for data in los if data is not held]
            if not train:
                continue
            profile = _profile(train, settings)
            for method in calibrated:
                records.append(evaluate_run(held, method, profile, 'loro',
                                            [d.spec.run_id for d in train], median_max_gap_s))
        references = sorted({_reference_key(data) for data in los})
        if len(references) < 2:
            continue
        for reference in references:
            train = [data for data in los if _reference_key(data) != reference]
            profile = _profile(train, settings)
            for held in (data for data in los if _reference_key(data) == reference):
                for method in calibrated:
                    records.append(evaluate_run(held, method, profile, 'lodo',
                                                [d.spec.run_id for d in train], median_max_gap_s))
    return records


def _pooled_rmse(records):
    samples = sum(record['n_valid'] for record in records)
    if not samples:
        return None
    return round(math.sqrt(sum(record['n_valid'] * record['rmse_mm'] ** 2 for record in records
                               if record['n_valid']) / samples), 2)


def summarize(records):
    """Pooled comparison of every method against raw on the same runs, per scheme."""
    raw = {record['run_id']: record for record in records if record['method'] == 'raw'}
    summary = []
    for scheme in ('no-fit', 'training', 'loro', 'lodo', 'exploratory'):
        methods = sorted({r['method'] for r in records if r['scheme'] == scheme and r['method'] != 'raw'})
        for method in methods:
            subset = [r for r in records if r['scheme'] == scheme and r['method'] == method and r['n_valid']]
            base = [raw[r['run_id']] for r in subset if r['run_id'] in raw]
            if not subset or len(base) != len(subset):
                continue
            improved = sum(r['rmse_mm'] < raw[r['run_id']]['rmse_mm'] for r in subset)
            worsened = sum(r['rmse_mm'] > raw[r['run_id']]['rmse_mm'] for r in subset)
            summary.append(dict(scheme=scheme, label=SCHEME_LABELS[scheme], method=method,
                                runs=len(subset), pooled_rmse_mm=_pooled_rmse(subset),
                                raw_pooled_rmse_mm=_pooled_rmse(base),
                                worst_run_rmse_mm=max(r['rmse_mm'] for r in subset),
                                raw_worst_run_rmse_mm=max(r['rmse_mm'] for r in base),
                                runs_improved=improved, runs_worsened=worsened))
    return summary


def benefit_decision(summary):
    """A calibrated method counts as beneficial only if, in BOTH held-out schemes (loro and
    lodo), its pooled RMSE is below raw and it improves more held-out runs than it worsens."""
    decisions = {}
    methods = {row['method'] for row in summary if row['scheme'] in ('loro', 'lodo')}
    for method in sorted(methods):
        rows = {row['scheme']: row for row in summary if row['method'] == method}
        checks = []
        for scheme in ('loro', 'lodo'):
            row = rows.get(scheme)
            checks.append(bool(row) and row['pooled_rmse_mm'] < row['raw_pooled_rmse_mm']
                          and row['runs_improved'] > row['runs_worsened'])
        decisions[method] = dict(loro=checks[0], lodo=checks[1], benefit_demonstrated=all(checks))
    return decisions


def _fmt(value, digits=1):
    if value is None:
        return '-'
    if isinstance(value, float):
        return f'{value:.{digits}f}'
    return str(value)


def render_markdown(report):
    lines = [f"# UWB range-method evaluation ({report['generated_utc']})", '',
             'Generated by `python uwb_cli.py calib evaluate`. Units: mm unless stated. '
             'Signed error = processed range - reference. Splits are by whole run. '
             'All references in the current manifest are nominal (measurement method not recorded).', '',
             '## Runs (recomputed from packets)', '',
             '| run | file | ref (m) | ref type | condition | use | packets | target statuses | missing seq | invalid lines |',
             '|---|---|---:|---|---|---|---:|---|---:|---:|']
    for run in report['runs']:
        lines.append('| {run_id} | `{file}` | {ref} | {reference_type} | {condition} | {use} | {packets} | {statuses} | '
                     '{missing} | {invalid} |'.format(
                         ref=_fmt(run['reference_m'], 3), statuses=run.get('statuses', '-'),
                         missing=run.get('missing_sequences', '-'), invalid=run.get('capture_invalid_lines', '-'),
                         packets=run.get('packets', '-'), **{k: run[k] for k in ('run_id', 'file', 'reference_type', 'condition', 'use')}))
    lines += ['', '## Per-run results', '',
              '| scheme | run | ref (m) | method | valid/packets | bias | MAE | RMSE | P95 abs | min | max | notes |',
              '|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---|']
    order = {'no-fit': 0, 'exploratory': 1, 'training': 2, 'loro': 3, 'lodo': 4}
    for record in sorted(report['records'], key=lambda r: (order[r['scheme']], r['reference_m'], r['run_id'], r['method'])):
        notes = []
        if record.get('model_status') not in (None, 'ok'):
            notes.append(f"model {record['model_status']}")
        for flag in ('extrapolated', 'uncalibrated'):
            if record['flags'].get(flag):
                notes.append(f"{flag} x{record['flags'][flag]}")
        lines.append(f"| {record['scheme']} | {record['run_id']} | {_fmt(record['reference_m'], 3)} | {record['method']} | "
                     f"{record['n_valid']}/{record['n_packets']} | {_fmt(record['bias_mm'])} | {_fmt(record['mae_mm'])} | "
                     f"{_fmt(record['rmse_mm'])} | {_fmt(record['p95_abs_mm'])} | {_fmt(record['min_error_mm'])} | "
                     f"{_fmt(record['max_error_mm'])} | {'; '.join(notes)} |")
    lines += ['', '## Pooled comparison with raw on the same runs', '',
              '| scheme | method | runs | pooled RMSE | raw pooled RMSE | worst-run RMSE | raw worst-run RMSE | improved | worsened |',
              '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for row in report['summary']:
        lines.append(f"| {row['scheme']} | {row['method']} | {row['runs']} | {_fmt(row['pooled_rmse_mm'])} | "
                     f"{_fmt(row['raw_pooled_rmse_mm'])} | {_fmt(row['worst_run_rmse_mm'])} | "
                     f"{_fmt(row['raw_worst_run_rmse_mm'])} | {row['runs_improved']} | {row['runs_worsened']} |")
    lines += ['', '## Decision rule', '',
              'A calibrated method is recommended over raw only if, in both held-out schemes (leave-one-run-out and '
              'leave-one-distance-out), its pooled RMSE is lower than raw and it improves more held-out runs than it worsens.', '',
              '| method | LORO pass | LODO pass | benefit demonstrated |', '|---|---|---|---|']
    for method, decision in report['decisions'].items():
        lines.append(f"| {method} | {decision['loro']} | {decision['lodo']} | {decision['benefit_demonstrated']} |")
    lines.append('')
    return '\n'.join(lines)
