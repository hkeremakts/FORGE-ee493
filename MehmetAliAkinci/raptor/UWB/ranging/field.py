"""Build a training manifest from field captures, checking that they agree with each other.

Inputs are the run sheet (docs/T2_A1_field_runs.csv) and, per attempt, the recorder's
``T<tag>_A<anchor>_<run>_<setup>_<time>.setup.json`` with its raw ``.log`` and ``.json`` report.
Inputs are only read. Exactly one capture per scheduled run is used; every other attempt is
listed in the manifest with ``use=exclude`` and the reason.
"""
import csv
import json
from pathlib import Path

from .dataset import COLUMNS, FIELD_COLUMNS, WORKSPACE, RunData, RunSpec
from .geometry import slant_m

TOLERANCE_M = 2e-6  # reports store the reference rounded to 1 micrometre


def _relative(path):
    try:
        return path.resolve().relative_to(WORKSPACE).as_posix()
    except ValueError:
        return str(path.resolve())


def _check(spec, setup, report, data):
    """Disagreements between one capture's setup entry, raw log and report."""
    problems = []
    valid = len(data.raw_values_m())
    recorded = slant_m(setup['horizontal_cm'], setup['anchor_height_cm'], setup['tag_height_cm'])
    if abs(recorded - setup['reference_m']) > TOLERANCE_M:
        problems.append('setup reference differs from its own measurements')
    if abs(recorded - report['reference_m']) > TOLERANCE_M:
        problems.append('report reference differs from the setup')
    if (report['tag_id'], report['anchor_id']) != (spec.tag_id, spec.anchor_id):
        problems.append('report is for another link')
    if (report['valid_samples'], report['unavailable_samples']) != (valid, sum(data.statuses.values()) - valid):
        problems.append('report counts differ from the raw log')
    if data.other_tag_packets:
        problems.append(f'{data.other_tag_packets} packets belong to another tag or set')
    return problems


def import_field(sheet, captures, stages, set_id, tag_id, anchor_id, select=None, tag_height_cm=None,
                 fit_stage='B'):
    """Return (specs, loaded runs). Raises ValueError when a scheduled run cannot be resolved.

    select: {run_id: capture name} for runs with several usable captures.
    fit_stage: runs of this stage may be fitted; other stages are for comparison only.
    tag_height_cm: {stage: cm} replaces the recorded tag height, for a revised measurement.
    """
    select, tag_height_cm = dict(select or {}), dict(tag_height_cm or {})
    with Path(sheet).open(newline='', encoding='utf-8-sig') as source:
        schedule = [row for row in csv.DictReader(source) if row['stage'] in stages]
    specs, runs, problems, owner = [], [], [], {}
    for row in schedule:
        run_id, attempts = row['run_id'], []
        for path in sorted(Path(captures).rglob(f'T{tag_id}_A{anchor_id}_{run_id}_*.setup.json')):
            name = path.name[:-len('.setup.json')]
            setup = json.loads(path.read_text(encoding='utf-8-sig'))
            if (setup['run_id'], setup['name']) != (run_id, name):
                problems.append(f"{name}: setup entry says {setup['run_id']} / {setup['name']}")
                continue
            height, notes = setup['tag_height_cm'], ''
            if row['stage'] in tag_height_cm:
                height = tag_height_cm[row['stage']]
                notes = f"tag height revised from the recorded {setup['tag_height_cm']} cm"
            spec = RunSpec(run_id, _relative(path.with_name(name + '.log')), tag_id, anchor_id,
                           slant_m(setup['horizontal_cm'], setup['anchor_height_cm'], height), 'measured',
                           'open_view' if row['condition'] == 'open' else row['condition'], 'exclude',
                           setup=setup['setup'], notes=notes, set_id=set_id, stage=row['stage'],
                           round=int(row['repeat']), horizontal_cm=setup['horizontal_cm'],
                           anchor_height_cm=setup['anchor_height_cm'], tag_height_cm=height)
            data = RunData(spec) if spec.path.is_file() else None
            if data is None:
                reason = 'no raw log was saved for this attempt'
            elif not data.raw_values_m():
                reason = 'raw log has no valid range'
            elif path.parent.resolve() != Path(captures).resolve():
                reason = f'set aside by the operator in {path.parent.name}'
            else:
                reason = None
            attempts.append((name, spec, setup, data, reason))
        usable = [a for a in attempts if a[4] is None]
        chosen = [a for a in usable if a[0] == select[run_id]] if run_id in select else usable
        if len(chosen) != 1:
            problems.append(f'{run_id}: need exactly one usable capture, found '
                            f'{[a[0] for a in usable] or "none"}; choose with --select {run_id}=NAME')
            continue
        for name, spec, setup, data, reason in attempts:
            if name != chosen[0][0]:
                spec.run_id = f'{run_id}@{name.rsplit(run_id, 1)[1].lstrip("_")}'
                spec.notes = reason or f'extra capture; {chosen[0][0]} is the scheduled one'
                specs.append(spec)
                continue
            report = json.loads(spec.path.with_suffix('.json').read_text(encoding='utf-8'))
            problems += [f'{name}: {p}' for p in _check(spec, setup, report, data)]
            if abs(float(row['planned_horizontal_m']) * 100 - spec.horizontal_cm) > 1:
                spec.notes = '; '.join(filter(None, [spec.notes, f"planned {row['planned_horizontal_m']} m"]))
            for packet in data.packets:
                other = owner.setdefault((packet['sequence'], packet['timestamp_ms']), name)
                if other != name:
                    problems.append(f'{name}: repeats a packet of {other}')
                    break
            spec.use = 'los_calibration' if row['stage'] == fit_stage else 'evaluate_only'
            specs.append(spec)
            runs.append(data)
    unknown = set(select) - {row['run_id'] for row in schedule}
    if unknown:
        problems.append(f'--select names runs that are not scheduled: {sorted(unknown)}')
    if problems:
        raise ValueError('field captures are inconsistent:\n  ' + '\n  '.join(problems))
    return specs, runs


def write_manifest(specs, path, comment):
    with Path(path).open('x', newline='', encoding='utf-8') as output:
        output.write(''.join(f'# {line}\n' for line in comment))
        writer = csv.DictWriter(output, fieldnames=COLUMNS + FIELD_COLUMNS, lineterminator='\n')
        writer.writeheader()
        for spec in specs:
            writer.writerow(spec.row())
