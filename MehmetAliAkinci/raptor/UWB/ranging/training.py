"""Train and evaluate the range model of one link from a field manifest.

Held-out evaluation leaves out one complete group at a time, fits on the others and scores
every packet of the group left out:

- by round: the three repeats of the field plan. This is the primary result.
- by distance: all repeats at one horizontal distance. A secondary check, because the robot
  will stand at distances that were never measured.

Each run is one point in a fit (:mod:`ranging.fitting`), so placements weigh the same whatever
their packet counts. Candidates are applied through the runtime pipeline. Reported numbers pool
the packets that were held out; ``unavailable`` counts packets without a valid range.

Selection: start from raw and accept offset, then affine, only if it lowers the held-out RMSE
overall and in every held-out round. A draw or a mixed result keeps the simpler method.
"""
from collections import Counter
import copy
import dataclasses
from datetime import datetime, timezone

from .dataset import RunData
from .evaluation import apply_method, error_metrics
from .fitting import fit_affine, fit_offset, run_point
from .geometry import slant_m
from .link_models import LINK_MODEL_SCHEMA, MODEL_DIR, LinkProfile, link_name, next_model_version
from .per_link import FORMULAS as FORMULA_CODE

CANDIDATES = ('raw', 'offset', 'affine')
FORMULAS = {'raw': 'corrected_m = raw_m', 'offset': 'corrected_m = raw_m - bias_m',
            'affine': 'corrected_m = (raw_m - offset_m) / scale'}
# Evaluation also scores slopes that the model limits would refuse, so a poor fit is visible.
EVALUATION_SCALE_BOUNDS = (0.5, 1.5)


def select_runs(specs, identity, stage):
    """Load the usable runs of one link and stage, in manifest order."""
    set_id, tag_id, anchor_id = identity
    chosen = [s for s in specs if (s.tag_id, s.anchor_id, s.stage) == (tag_id, anchor_id, stage)
              and s.set_id in (None, set_id) and s.use != 'exclude']
    if not chosen:
        raise ValueError(f'the manifest has no usable {link_name(*identity)} runs of stage {stage!r}')
    missing = [s.file for s in chosen if not s.path.is_file()]
    if missing:
        raise ValueError(f'{len(missing)} captures are missing, first: {missing[0]}')
    if any(s.horizontal_cm is None or s.round is None for s in chosen):
        raise ValueError('every run needs round, horizontal_cm, anchor_height_cm and tag_height_cm')
    return [RunData(spec) for spec in chosen]


def coefficients(runs, method, scale_bounds=(0.95, 1.05)):
    """Fit one method with equal weight per run. Raises ValueError when the fit is refused."""
    if method == 'raw':
        return {}
    points = [point for point in map(run_point, runs) if point]
    fit = fit_offset(points) if method == 'offset' else fit_affine(points, scale_bounds=scale_bounds)
    if fit['status'] != 'ok':
        raise ValueError(f"{method} fit {fit['status']}")
    return {key: fit[key] for key in (('bias_m',) if method == 'offset' else ('scale', 'offset_m'))}


def model_document(identity, setup, method, values, references, model_id='candidate', version=0, **extra):
    set_id, tag_id, anchor_id = identity
    return dict(schema=LINK_MODEL_SCHEMA, model_id=model_id, version=version, set_id=set_id, tag_id=tag_id,
                anchor_id=anchor_id, setup=setup, units='m', quantity='antenna-to-antenna slant range',
                method=method, formula=FORMULAS[method], coefficients=values,
                supported_range_m=[min(references), max(references)], **extra)


def _candidate(identity, setup, train, method):
    values = coefficients(train, method, EVALUATION_SCALE_BOUNDS)
    references = [run.spec.reference_m for run in train]
    return LinkProfile.from_models([model_document(identity, setup, method, values, references)], setup), values


def _errors(run, profile):
    return apply_method(run, 'calibrated', profile)[0]


def _metrics(samples):
    """samples: [(errors_m, packet count)] of several runs, pooled over packets."""
    errors = [error for values, _ in samples for error in values]
    packets = sum(count for _, count in samples)
    metrics = error_metrics(errors, packets)
    largest = max((abs(metrics[k]) for k in ('min_error_mm', 'max_error_mm') if metrics[k] is not None), default=None)
    return dict(metrics, max_abs_mm=largest, n_unavailable=packets - len(errors))


def _tables(results):
    """results: {run: (errors, packets)} -> overall, per round, per distance and per run metrics."""
    def grouped(key):
        groups = {}
        for run, sample in results.items():
            groups.setdefault(key(run.spec), []).append(sample)
        return {name: _metrics(groups[name]) for name in sorted(groups)}
    return {'overall': _metrics(list(results.values())), 'by_round': grouped(lambda s: s.round),
            'by_distance': grouped(lambda s: s.horizontal_cm), 'by_run': grouped(lambda s: s.run_id)}


def held_out(runs, identity, group=lambda spec: spec.round):
    """Leave one group out. Returns {method: tables + the coefficients of each fold}."""
    groups = sorted({group(run.spec) for run in runs})
    if len(groups) < 2:
        raise ValueError('held-out evaluation needs at least two rounds')
    report = {}
    for method in CANDIDATES:
        results, folds = {}, {}
        for name in groups:
            train = [run for run in runs if group(run.spec) != name]
            profile, folds[name] = _candidate(identity, runs[0].spec.setup, train, method)
            for run in runs:
                if group(run.spec) == name:
                    results[run] = (_errors(run, profile), len(run.packets))
        report[method] = dict(_tables(results), folds=folds)
    return report


def transfer(train, test, identity):
    """Fit on all runs of one stage and score another stage."""
    report = {}
    for method in CANDIDATES:
        profile, values = _candidate(identity, train[0].spec.setup, train, method)
        report[method] = dict(_tables({run: (_errors(run, profile), len(run.packets)) for run in test}),
                              coefficients=values)
    return report


def select_method(report):
    chosen, steps = 'raw', []
    for method in CANDIDATES[1:]:
        new, old = report[method], report[chosen]
        rounds = [new['by_round'][r]['rmse_mm'] < old['by_round'][r]['rmse_mm'] for r in new['by_round']]
        accepted = new['overall']['rmse_mm'] < old['overall']['rmse_mm'] and all(rounds)
        steps.append(f"{method} vs {chosen}: held-out RMSE {new['overall']['rmse_mm']} vs {old['overall']['rmse_mm']} mm, "
                     f"lower in {sum(rounds)} of {len(rounds)} rounds -> {'accepted' if accepted else 'not accepted'}")
        chosen = method if accepted else chosen
    return chosen, steps


def with_tag_height(runs, tag_height_cm):
    """The same captures with another tag antenna height. Files and manifest are untouched."""
    changed = []
    for run in runs:
        spec = run.spec
        new = copy.copy(run)
        new.spec = dataclasses.replace(spec, tag_height_cm=tag_height_cm, reference_m=slant_m(
            spec.horizontal_cm, spec.anchor_height_cm, tag_height_cm))
        changed.append(new)
    return changed


def height_sensitivity(runs, identity, added_cm=(0, 1, 2, 3, 5)):
    """What would be selected and fitted if the true tag antenna height was higher than recorded."""
    rows = []
    for added in added_cm:
        height = runs[0].spec.tag_height_cm + added
        shifted = with_tag_height(runs, height)
        report = held_out(shifted, identity)
        method = select_method(report)[0]
        rows.append(dict(selected=method, tag_height_cm=height, coefficients=coefficients(shifted, method, EVALUATION_SCALE_BOUNDS),
                         raw_rmse_mm=report['raw']['overall']['rmse_mm'],
                         held_out_rmse_mm=report[method]['overall']['rmse_mm']))
    return rows


def common_geometry(runs):
    """Heights shared by all runs, or None. Used to warn about a different arena mounting."""
    heights = {(run.spec.anchor_height_cm, run.spec.tag_height_cm) for run in runs}
    if len(heights) != 1 or None in next(iter(heights)):
        return None
    anchor, tag = heights.pop()
    return {'anchor_height_cm': anchor, 'tag_height_cm': tag,
            'horizontal_cm': sorted({run.spec.horizontal_cm for run in runs})}


def _below(run, values, method, limit_m):
    """Ranges that localization would exclude as shorter than the antenna height difference."""
    return sum(FORMULA_CODE[method](None, values, raw) < limit_m for raw in run.raw_values_m())


def evaluate(runs, identity, other=None):
    """Full evaluation of the runs to be fitted, and of another stage when given."""
    by_round = held_out(runs, identity)
    chosen, steps = select_method(by_round)
    report = dict(link=link_name(*identity), setup=runs[0].spec.setup, stage=runs[0].spec.stage,
                  held_out_rounds=by_round, selected=chosen, selection=steps,
                  held_out_distances={method: tables['overall'] for method, tables in
                                      held_out(runs, identity, lambda s: s.horizontal_cm).items()})
    geometry = common_geometry(runs)
    if geometry:
        report['tag_height_sensitivity'] = height_sensitivity(runs, identity)
        limit = abs(geometry['anchor_height_cm'] - geometry['tag_height_cm']) / 100.0
        report['below_height_difference'] = {
            method: {run.spec.run_id: below for run in runs
                     for below in [_below(run, by_round[method]['folds'][run.spec.round], method, limit)] if below}
            for method in CANDIDATES}
    if other:
        report['other_stage'] = dict(stage=other[0].spec.stage, setup=other[0].spec.setup,
                                     held_out_rounds=held_out(other, identity),
                                     transfer=transfer(other, runs, identity))
    report['runs'] = [dict(run_id=r.spec.run_id, file=r.spec.file, stage=r.spec.stage, round=r.spec.round,
                           horizontal_cm=r.spec.horizontal_cm, anchor_height_cm=r.spec.anchor_height_cm,
                           tag_height_cm=r.spec.tag_height_cm, reference_m=round(r.spec.reference_m, 6),
                           packets=len(r.packets), statuses=r.statuses,
                           mean_error_mm=round(run_point(r)['mean_error_m'] * 1000, 1))
                      for r in list(other or []) + runs]
    return report


def train(runs, identity, method=None, manifest='', model_dir=MODEL_DIR):
    """Final fit on all given runs. Returns the model document; save it with save_model."""
    refused = [run.spec.run_id for run in runs if not run.spec.fit_eligible]
    if refused:
        raise ValueError(f'runs not marked for fitting (use=los_calibration, open_view): {refused}')
    setups = {run.spec.setup for run in runs}
    if len(setups) != 1:
        raise ValueError(f'runs mix mounting setups {sorted(setups)}; train one model per setup')
    setup = setups.pop()
    report = held_out(runs, identity)
    chosen, steps = select_method(report)
    if method and method != chosen:
        steps.append(f'operator chose {method} instead of {chosen}')
    method = method or chosen
    values = coefficients(runs, method)
    references = [run.spec.reference_m for run in runs]
    name = link_name(*identity)
    version = next_model_version(name, setup, model_dir)
    statuses = sum((Counter(run.statuses) for run in runs), Counter())
    document = model_document(identity, setup, method, values, references, f'{name}-{setup}-v{version:03d}', version)
    final = LinkProfile.from_models([document], setup)
    keys = ('n_valid', 'n_unavailable', 'bias_mm', 'mae_mm', 'rmse_mm', 'p95_abs_mm', 'max_abs_mm')

    def brief(metrics):
        return {key: metrics[key] for key in keys}
    document.update(
        created_utc=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        applicable_setup='static, open view, firmware bias 0 mm; heights and distances in training.geometry',
        training=dict(fit='final fit on all runs listed here', manifest=manifest, stage=runs[0].spec.stage,
                      runs=[run.spec.run_id for run in runs], run_weighting='equal weight per run',
                      geometry=common_geometry(runs), statuses=dict(statuses),
                      in_sample=brief(_tables({r: (_errors(r, final), len(r.packets)) for r in runs})['overall'])),
        held_out=dict(scheme='each round scored by a fit on the other rounds; not the final coefficients',
                      selection=steps, **{m: brief(report[m]['overall']) for m in CANDIDATES}))
    return document


def _row(label, metrics):
    return (f"| {label} | {metrics['n_valid']} / {metrics['n_unavailable']} | {metrics['bias_mm']:+.1f} | "
            f"{metrics['mae_mm']:.1f} | {metrics['rmse_mm']:.1f} | {metrics['p95_abs_mm']:.1f} | {metrics['max_abs_mm']:.1f} |")


HEADER = ['| {} | valid / unavailable | bias | MAE | RMSE | P95 abs | max abs |', '|---|---:|---:|---:|---:|---:|---:|']


def _method_rows(tables):
    return [_row(method, tables[method]['overall']) for method in CANDIDATES]


def _group_table(report, group, title, label):
    lines = [HEADER[0].format(title), HEADER[1]]
    for name in report['raw'][group]:
        lines += [_row(f'{label.format(name)}, {method}', report[method][group][name]) for method in CANDIDATES]
    return lines


def worse_than_raw(report, method):
    """Distances and runs where the method's held-out result is worse than raw."""
    found = []
    for group, label in (('by_distance', '{:g} cm'), ('by_run', '{}')):
        for key, name in (('rmse_mm', 'RMSE'), ('p95_abs_mm', 'P95'), ('max_abs_mm', 'max')):
            for item, metrics in report[method][group].items():
                raw = report['raw'][group][item][key]
                if metrics[key] > raw:
                    found.append(f'{label.format(item)} {name} {raw:.1f} -> {metrics[key]:.1f}')
    return found


def render(report, excluded=()):
    rounds, chosen = report['held_out_rounds'], report['selected']
    lines = [f"# Range calibration of {report['link']}, setup {report['setup']}", '',
             'Generated by `python uwb_cli.py calib evaluate-link`. Errors are in mm: range minus slant reference. '
             'Every number is held out unless it says otherwise, and pools all packets of the scored runs.', '',
             f"## Stage {report['stage']}: each round scored by a fit on the other rounds", '',
             HEADER[0].format('method'), HEADER[1], *_method_rows(rounds), '',
             f'**Selected: {chosen}.** ' + ' '.join(step + '.' for step in report['selection']), '']
    for method in CANDIDATES[1:]:
        folds = '; '.join(f'round {name}: ' + ', '.join(f'{k} {v:.5f}' for k, v in values.items())
                          for name, values in rounds[method]['folds'].items())
        lines += [f'- {method} coefficients when scoring {folds}']
    if chosen != 'raw':
        worse = worse_than_raw(rounds, chosen)
        lines += ['', f'Where {chosen} is worse than raw: ' + ('; '.join(worse) if worse else 'nowhere') + '.']
    lines += ['', '### Per round', '', *_group_table(rounds, 'by_round', 'round, method', 'round {}'),
              '', '### Per horizontal distance', '',
              *_group_table(rounds, 'by_distance', 'distance, method', '{:g} cm'),
              '', '### Secondary check: each distance scored by a fit on the other distances', '',
              HEADER[0].format('method'), HEADER[1],
              *(_row(method, report['held_out_distances'][method]) for method in CANDIDATES)]
    if report.get('tag_height_sensitivity'):
        lines += ['', '### If the tag antenna was higher than recorded', '',
                  '| tag height (cm) | selected | final coefficients | raw RMSE | held-out RMSE |', '|---:|---|---|---:|---:|']
        lines += [f"| {row['tag_height_cm']:g} | {row['selected']} | " + ', '.join(f'{k} {v:.5f}' for k, v in row['coefficients'].items())
                  + f" | {row['raw_rmse_mm']:.1f} | {row['held_out_rmse_mm']:.1f} |" for row in report['tag_height_sensitivity']]
    if 'below_height_difference' in report:
        lines += ['', '### Ranges shorter than the antenna height difference', '',
                  'Localization excludes these instead of treating them as a horizontal distance.', '']
        for method in CANDIDATES:
            counts = report['below_height_difference'][method]
            lines.append(f'- {method}: ' + (', '.join(f'{run} {n}' for run, n in counts.items()) or 'none'))
    other = report.get('other_stage')
    if other:
        lines += ['', f"## Stage {other['stage']} (setup {other['setup']}), scored on its own rounds", '',
                  HEADER[0].format('method'), HEADER[1], *_method_rows(other['held_out_rounds']), '',
                  *_group_table(other['held_out_rounds'], 'by_distance', 'distance, method', '{:g} cm'), '',
                  f"## Trained on stage {other['stage']}, scored on stage {report['stage']}", '',
                  HEADER[0].format('method'), HEADER[1], *_method_rows(other['transfer'])]
        lines += ['', *(f'- {method}: ' + ', '.join(f'{k} {v:.5f}' for k, v in other['transfer'][method]['coefficients'].items())
                        for method in CANDIDATES[1:])]
    lines += ['', '## Runs used', '',
              '| run | round | horizontal (cm) | heights anchor/tag (cm) | reference (m) | packets | statuses | mean error |',
              '|---|---:|---:|---|---:|---:|---|---:|']
    lines += [f"| {r['run_id']} | {r['round']} | {r['horizontal_cm']:g} | {r['anchor_height_cm']:g} / {r['tag_height_cm']:g} | "
              f"{r['reference_m']:.6f} | {r['packets']} | " + ', '.join(f'{k} {v}' for k, v in sorted(r['statuses'].items()))
              + f" | {r['mean_error_mm']:+.1f} |" for r in report['runs']]
    for stage in sorted({r['stage'] for r in report['runs']}):
        rows = [r for r in report['runs'] if r['stage'] == stage]
        lines += ['', f"Stage {stage}: {len(rows)} runs, {sum(r['statuses'].get('OK', 0) for r in rows)} valid ranges."]
    if excluded:
        lines += ['', '## Captures not used', '', *(f'- {spec.run_id}: {spec.notes}' for spec in excluded)]
    return '\n'.join(lines) + '\n'
