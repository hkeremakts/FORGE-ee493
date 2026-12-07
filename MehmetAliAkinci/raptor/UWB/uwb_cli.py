#!/usr/bin/env python3
"""RAPTOR UWB range calibration and 2D localization - single command-line entry point.

  ranges correct    one raw range -> calibrated range, no arena needed
  ranges replay     recorded capture -> calibrated ranges, no arena needed
  ranges live       tag serial stream -> calibrated ranges, no arena needed
  ranges evaluate   one capture, every range method, error statistics vs a reference
  runs list|add     inspect / extend the run manifest (config/calibration/runs.csv)
  runs import-field field captures -> verified manifest for one link
  calib evaluate-link  held-out raw/offset/affine comparison for one link
  calib train-link     fit and save a new model version for one link
  calib fit         fit a new versioned calibration profile from the manifest LOS runs
  calib evaluate    run-split evaluation (training / held-out run / held-out distance)
  calib compare     compare two profiles on the manifest runs
  calib select      choose the active profile (or 'none')
  calib show        print a profile
  localize replay   recorded capture -> position records
  localize compare  same capture through several solvers (optionally scored with --truth)
  localize live     tag serial stream -> position records
  simulate capture  synthetic four-anchor capture + separate ground-truth file
  simulate solvers  baseline vs robust solvers on identical synthetic corrupted ranges

Run with -h after any command for its options. Paths are relative to the current directory;
manifest/profile paths inside config files are relative to this script's directory.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import statistics
import sys
import time

WORKSPACE = Path(__file__).resolve().parent
if str(WORKSPACE) not in sys.path:
    sys.path.insert(0, str(WORKSPACE))

from communication.capture import CaptureStats, parse_line, read_packets  # noqa: E402
from communication.protocol import SequenceTracker  # noqa: E402
from localization.coordinate_system import SOLVERS, load_config  # noqa: E402
from localization.localization_engine import LocalizationEngine, resolve_profile  # noqa: E402
from localization import simulation  # noqa: E402
from ranging import dataset, evaluation, field, fitting, link_models, profiles, training  # noqa: E402
from ranging.geometry import horizontal_m, slant_m  # noqa: E402
from ranging.pipeline import (FITTED_METHODS, METHODS, build_pipeline, check_profile,  # noqa: E402
                              needs_link_profile, needs_profile)

DEFAULT_PORT = '/dev/serial/by-id/usb-SEGGER_J-Link_000760231265-if00'
DEFAULT_CONFIG = WORKSPACE / 'config' / 'arena_example.yaml'
DEFAULT_RESULTS = WORKSPACE / 'results' / 'calibration'


def _table(rows, columns):
    widths = [max(len(str(c)), *(len(str(r.get(c, ''))) for r in rows)) for c in columns]
    lines = ['  '.join(str(c).ljust(w) for c, w in zip(columns, widths)),
             '  '.join('-' * w for w in widths)]
    for row in rows:
        lines.append('  '.join(str('-' if row.get(c) is None else row.get(c)).ljust(w) for c, w in zip(columns, widths)))
    return '\n'.join(lines)


def _methods(text, allowed=METHODS):
    methods = list(allowed) if text in (None, 'all') else [m.strip() for m in text.split(',') if m.strip()]
    unknown = [m for m in methods if m not in allowed]
    if unknown:
        raise SystemExit(f'unknown range method(s) {unknown}; choose from {", ".join(allowed)}')
    return methods


def _load_profile_arg(value):
    path = profiles.resolve_profile_path(value)
    return profiles.load_profile(path) if path else None


def _metric_row(record):
    return {key: record.get(key) for key in ('method', 'label', 'n_valid', 'n_packets', 'valid_rate', 'bias_mm',
                                             'mae_mm', 'rmse_mm', 'p95_abs_mm', 'min_error_mm', 'max_error_mm')}


# ---------------------------------------------------------------- ranges

def cmd_ranges_evaluate(args):
    reference_m = args.reference * dataset.UNIT_SCALE[args.units]
    capture = Path(args.capture).resolve()
    spec = dataset.RunSpec(run_id=capture.stem, file=str(capture), tag_id=args.tag, anchor_id=args.anchor,
                           reference_m=reference_m, reference_type=args.reference_type, condition='unknown',
                           use='evaluate_only')
    data = dataset.RunData(spec)
    if not data.packets:
        raise SystemExit(f'no valid packets for tag {args.tag} in {capture}')
    methods = _methods(args.methods)
    profile = _load_profile_arg(args.profile) if any(needs_profile(m) for m in methods) else None
    training_runs = set()
    if profile is not None:
        sources = profile.source_runs(args.tag, args.anchor)
        for manifest in sorted(dataset.MANIFEST.parent.glob('*.csv')):
            training_runs.update(run.run_id for run in dataset.load_manifest(manifest) if run.run_id in sources
                                 and (run.tag_id, run.anchor_id) == (args.tag, args.anchor)
                                 and run.path.resolve() == capture)
    rows = []
    for method in methods:
        if needs_profile(method) and profile is None:
            print(f'skipping {method}: no calibration profile (use --profile PATH or select one)', file=sys.stderr)
            continue
        if needs_link_profile(method) and not profile.per_link:
            print(f'skipping {method}: {profile.profile_id} is not a link profile', file=sys.stderr)
            continue
        record = evaluation.evaluate_run(data, method, profile if needs_profile(method) else None,
                                         'no-fit', None, args.median_max_gap_s)
        if needs_profile(method):
            record['label'] = ('training (capture is a source run of the profile)' if training_runs
                               else 'not a source run of the profile')
            record['label'] += f" [{record.get('model_status')}]"
        else:
            record['label'] = 'parameter-free'
        rows.append(record)
    print(f'capture: {capture}\npair: T{args.tag}-A{args.anchor}  reference: {reference_m:.3f} m ({args.reference_type})')
    print(f"packets: {len(data.packets)}  statuses: {data.statuses}  invalid lines: {data.capture.invalid_lines}  "
          f"missing sequences: {data.tracker.missing}")
    if profile is not None:
        print(f'profile: {profile.profile_id} ({profile.status})')
    print(_table([_metric_row(r) for r in rows], ['method', 'n_valid', 'n_packets', 'valid_rate', 'bias_mm', 'mae_mm',
                                                  'rmse_mm', 'p95_abs_mm', 'min_error_mm', 'max_error_mm', 'label']))
    if args.json:
        Path(args.json).write_text(json.dumps({'capture': str(capture), 'run': data.summary(), 'results': rows},
                                              indent=2) + '\n', encoding='utf-8')
    return 0


def _range_pipeline(args):
    profile = None
    if needs_profile(args.range):
        profile = check_profile(args.range, _load_profile_arg(args.profile))
    return build_pipeline(args.range, profile)


def _range_record(m, pipeline, source, host_time_utc=None):
    """One range result with everything needed to trace it: link, times, raw, corrected, model."""
    return {'type': 'uwb_range', 'source': source, 'set_id': m.set_id, 'tag_id': m.tag_id, 'anchor_id': m.anchor_id,
            'sequence': m.sequence, 'device_timestamp_ms': m.report_ms, 'result_timestamp_ms': m.result_ms,
            'host_time_utc': host_time_utc, 'status': m.status, 'units': 'm', 'raw_mm': m.raw_mm, 'raw': m.raw_m,
            'corrected': None if m.value_m is None else round(m.value_m, 6), 'range_method': pipeline.method,
            'calibration_status': m.calibration_status, 'calibration': m.calibration, 'model_id': m.model_id,
            'calibration_profile': pipeline.profile.profile_id if pipeline.profile else None, 'flags': list(m.flags)}


def _range_text(record):
    name = link_models.link_name(record['set_id'], record['tag_id'], record['anchor_id'])
    if record['raw'] is None:
        return f"{name} {record['status']}"
    corrected = 'withheld' if record['corrected'] is None else f"{record['corrected']:.3f} m"
    detail = record['calibration_status'] or f"{record['range_method']}, calibration off"
    if record['model_id']:
        detail += f", {record['model_id']}"
    return f"{name} raw {record['raw']:.3f} m -> {corrected} [{detail}]" + ''.join(
        f' {flag}' for flag in record['flags'] if flag != 'uncalibrated')


def _check_geometry(args):
    """(anchor height, tag height, reference slant) from the tape-measure options, or None."""
    values = args.horizontal_cm, args.anchor_height_cm, args.tag_height_cm
    if values == (None, None, None):
        return None
    if None in values or args.anchor is None:
        raise ValueError('a distance check needs --anchor, --horizontal-cm, --anchor-height-cm and --tag-height-cm')
    return args.anchor_height_cm, args.tag_height_cm, slant_m(*values)


class _RangeRun:
    """Packets -> range records, for ranges replay and ranges live."""

    def __init__(self, args):
        self.args, self.check = args, _check_geometry(args)
        self.pipeline = _range_pipeline(args)
        self.tracker, self.links, self.values = SequenceTracker(), {}, []
        self.file = open(args.out, 'x', encoding='utf-8', newline='\n') if args.out else None

    def reset(self):
        self.pipeline.reset()
        self.tracker = SequenceTracker()

    def process(self, packet, source, host_time_utc=None):
        if not self.tracker.update(packet['sequence'], packet['timestamp_ms']):
            return
        shown = []
        for m in self.pipeline.process_packet(packet):
            if self.args.anchor not in (None, m.anchor_id):
                continue
            record = _range_record(m, self.pipeline, source, host_time_utc)
            link = self.links.setdefault(m.link, dict(packets=0, valid=0, statuses=Counter(), calibration=Counter(),
                                                      raw=[], corrected=[], model_id=None))
            link['packets'] += 1
            link['statuses'][m.status] += 1
            link['calibration'][m.calibration_status or 'off'] += 1
            link['model_id'] = m.model_id or link['model_id']
            if m.valid:
                link['valid'] += 1
                link['raw'].append(m.raw_m)
                link['corrected'].append(m.value_m)
                self.values.append((m.raw_m, m.value_m))
            line = json.dumps(record, separators=(',', ':'))
            if self.file:
                self.file.write(line + '\n')
            if self.args.format == 'jsonl':
                print(line, flush=True)
            shown.append(_range_text(record))
        if self.args.format == 'text' and shown:
            print(f"seq={packet['sequence']} " + ' | '.join(shown), flush=True)

    def close(self):
        if self.file:
            self.file.close()

    def finish(self, capture_stats, extra):
        links = {}
        for name, link in self.links.items():
            raw, corrected = link.pop('raw'), link.pop('corrected')
            links[name] = dict(link, statuses=dict(link['statuses']), calibration=dict(link['calibration']),
                               mean_raw_m=round(statistics.fmean(raw), 4) if raw else None,
                               mean_corrected_m=round(statistics.fmean(corrected), 4) if corrected else None)
        profile = self.pipeline.profile
        print(json.dumps(dict(range=self.pipeline.describe(), capture=capture_stats.as_dict(), links=links,
                              calibration_profile=profile.profile_id if profile else None, **extra), indent=2),
              file=sys.stderr)
        if self.check and self.values:
            anchor_cm, tag_cm, reference = self.check
            print(f'check against reference {reference:.4f} m slant ({self.args.horizontal_cm:g} cm horizontal):',
                  file=sys.stderr)
            for name, column in (('raw', 0), ('corrected', 1)):
                values = [pair[column] for pair in self.values]
                metrics = evaluation.error_metrics([v - reference for v in values], len(values))
                mean = statistics.fmean(values)
                flat = horizontal_m(mean, anchor_cm, tag_cm)
                flat = 'impossible: shorter than the height difference' if flat is None else f'{flat * 100:.1f} cm horizontal'
                print(f"  {name:9} mean {mean:.4f} m ({flat}), error {metrics['bias_mm']:+.1f} mm, RMSE "
                      f"{metrics['rmse_mm']:.1f}, P95 {metrics['p95_abs_mm']:.1f} mm, {len(values)} ranges", file=sys.stderr)
        return 0 if self.values else 2


def cmd_ranges_correct(args):
    raw_mm = int(round(args.raw * dataset.UNIT_SCALE[args.units] * 1000))
    if not 0 < raw_mm <= 100000:
        raise ValueError('raw range must be above 0 and at most 100 m')
    identity = _identity(args)
    pipeline = _range_pipeline(args)
    measurement = pipeline.process_value(raw_mm, *identity)
    record = _range_record(measurement, pipeline, 'manual')
    for key in ('sequence', 'device_timestamp_ms', 'result_timestamp_ms', 'host_time_utc'):
        del record[key]  # a typed-in value has none
    print(json.dumps(record) if args.format == 'jsonl' else _range_text(record))
    if args.anchor_height_cm is not None and measurement.valid:
        flat = horizontal_m(measurement.value_m, args.anchor_height_cm, args.tag_height_cm)
        print('horizontal: ' + ('impossible, the range is shorter than the height difference' if flat is None
                                else f'{flat:.3f} m'), file=sys.stderr if args.format == 'jsonl' else sys.stdout)
    return 0 if measurement.valid else 2


def cmd_ranges_replay(args):
    run, stats = _RangeRun(args), CaptureStats()
    try:
        for packet in read_packets(args.capture, stats):
            run.process(packet, 'replay')
    finally:
        run.close()
    return run.finish(stats, {'capture_file': str(args.capture)})


def cmd_ranges_live(args):
    run, stats = _RangeRun(args), CaptureStats()
    source = _SerialSource(args, stats, run.reset)
    print(f'live: port={args.port} {json.dumps(run.pipeline.describe())}', file=sys.stderr, flush=True)
    try:
        for packet, now in source.packets():
            run.process(packet, 'serial', now)
    except KeyboardInterrupt:
        pass
    finally:
        source.close()
        run.close()
    return run.finish(stats, source.summary())


# ---------------------------------------------------------------- runs

def _load_runs(manifest, include_missing=False):
    runs, data = dataset.load_manifest(manifest), []
    for run in runs:
        if run.use == 'exclude':
            continue
        if not run.path.is_file():
            print(f'warning: {run.run_id}: capture not found: {run.file}', file=sys.stderr)
            continue
        data.append(dataset.RunData(run))
    return runs, data


def cmd_runs_list(args):
    rows = []
    for run in dataset.load_manifest(args.manifest):
        row = dict(run_id=run.run_id, ref_m=None if run.reference_m is None else round(run.reference_m, 3),
                   ref_type=run.reference_type, condition=run.condition, use=run.use, fit=run.fit_eligible)
        if not run.path.is_file():
            row['packets'] = 'file missing'
        else:
            data = dataset.RunData(run)
            values = data.raw_values_m()
            row.update(packets=len(data.packets), ok=len(values))
            if values and run.reference_m:
                metrics = evaluation.error_metrics([v - run.reference_m for v in values], len(data.packets))
                row.update(bias_mm=metrics['bias_mm'], rmse_mm=metrics['rmse_mm'], p95_abs_mm=metrics['p95_abs_mm'])
        rows.append(row)
    print(_table(rows, ['run_id', 'ref_m', 'ref_type', 'condition', 'use', 'fit', 'packets', 'ok', 'bias_mm',
                        'rmse_mm', 'p95_abs_mm']))
    return 0


def cmd_runs_add(args):
    path = Path(args.file)
    try:
        relative = path.resolve().relative_to(WORKSPACE).as_posix()
    except ValueError:
        relative = str(path.resolve())
    spec = dataset.RunSpec(run_id=args.run_id or path.stem, file=relative, tag_id=args.tag, anchor_id=args.anchor,
                           reference_m=None, reference_type=args.reference_type, condition=args.condition, use=args.use,
                           setup=args.setup, antenna_height=args.antenna_height, orientation=args.orientation,
                           notes=args.notes, reference_text='' if args.reference is None else repr(args.reference),
                           units=args.units)
    if not spec.path.is_file():
        raise SystemExit(f'capture not found: {spec.path}')
    spec.reference_m = None if args.reference is None else args.reference * dataset.UNIT_SCALE[args.units]
    data = dataset.RunData(spec)
    if not data.statuses:
        raise SystemExit(f'no T{args.tag}-A{args.anchor} results in {spec.file}')
    dataset.append_run(spec, args.manifest)
    print(f'added {spec.run_id}: {len(data.packets)} packets, statuses {data.statuses}, fit eligible: {spec.fit_eligible}')
    return 0


def _assignments(values, cast=str):
    result = {}
    for value in values or []:
        key, separator, item = value.partition('=')
        if not separator:
            raise ValueError(f'{value!r} must look like NAME=VALUE')
        result[key] = cast(item)
    return result


def cmd_runs_import_field(args):
    identity = _identity(args)
    out = Path(args.out or _field_manifest(args))
    stages = [stage.strip() for stage in args.stages.split(',')]
    specs, runs = field.import_field(args.sheet, args.captures, stages, *identity, _assignments(args.select),
                                     _assignments(args.tag_height_cm, float), args.fit_stage)
    field.write_manifest(specs, out, [
        f'{link_models.link_name(*identity)} field runs, written by `uwb_cli.py runs import-field`.',
        'The reference is the slant range computed from the three cm columns. Heights are operator-entered.'])
    for stage in stages:
        chosen = [run for run in runs if run.spec.stage == stage]
        valid = sum(len(run.raw_values_m()) for run in chosen)
        print(f'stage {stage}: {len(chosen)} runs, {valid} valid ranges, '
              f'{sum(sum(run.statuses.values()) for run in chosen) - valid} unavailable')
    for spec in specs:
        if spec.use == 'exclude':
            print(f'not used: {spec.run_id}: {spec.notes}')
    print(f'wrote {out}')
    return 0


# ---------------------------------------------------------------- calib

def _identity(args):
    return link_models.validate_link({'set_id': args.set, 'tag_id': args.tag, 'anchor_id': args.anchor}, 'link')


def _field_manifest(args):
    return dataset.MANIFEST.parent / f'field_T{args.tag}_A{args.anchor}.csv'


def cmd_calib_evaluate_link(args):
    identity = _identity(args)
    specs = dataset.load_manifest(args.manifest or _field_manifest(args))
    runs = training.select_runs(specs, identity, args.stage)
    other = training.select_runs(specs, identity, args.compare_stage) if args.compare_stage else None
    report = training.evaluate(runs, identity, other)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"{report['link']}-{report['setup']}_evaluation"
    (out_dir / f'{name}.json').write_text(json.dumps(report, indent=1) + '\n', encoding='utf-8')
    with (out_dir / f'{name}.md').open('w', encoding='utf-8', newline='\n') as output:
        output.write(training.render(report, [spec for spec in specs if spec.use == 'exclude']))
    for step in report['selection']:
        print(step)
    print(f"selected: {report['selected']}\nwrote {out_dir / name}.md and .json")
    return 0


def cmd_calib_train_link(args):
    identity = _identity(args)
    manifest = Path(args.manifest or _field_manifest(args))
    runs = training.select_runs(dataset.load_manifest(manifest), identity, args.stage)
    try:
        label = manifest.resolve().relative_to(WORKSPACE).as_posix()
    except ValueError:
        label = str(manifest)
    document = training.train(runs, identity, None if args.method == 'auto' else args.method, label, args.model_dir)
    path = link_models.save_model(document, args.model_dir)
    for step in document['held_out']['selection']:
        print(step)
    values = ', '.join(f'{k}={v:.6f}' for k, v in document['coefficients'].items())
    print(f"wrote {path}\n{document['model_id']}: {document['method']} {values} from {len(runs)} runs, "
          f"supported {document['supported_range_m'][0]:.3f}-{document['supported_range_m'][1]:.3f} m")
    print('Not in use yet: name this file in a link profile (config/calibration/profiles/*.yaml).')
    return 0


def cmd_calib_fit(args):
    runs, data = _load_runs(args.manifest)
    version = profiles.next_version(args.profile_dir)
    out = Path(args.out) if args.out else Path(args.profile_dir) / f'profile_v{version:03d}.json'
    parent = None
    active = profiles.resolve_profile_path('active')
    if active and active.is_file():
        parent = profiles.load_profile(active).profile_id
    try:
        manifest_label = Path(args.manifest).resolve().relative_to(WORKSPACE).as_posix()
    except ValueError:
        manifest_label = str(args.manifest)
    notes = list(args.note or []) + [
        'Provisional: references in the manifest are nominal unless marked measured; '
        'check calib evaluate (held-out results) before selecting a calibrated range method.']
    document = fitting.fit_profile(data, version, manifest_label, parent=parent, status=args.status, notes=notes)
    if not document['pairs']:
        raise SystemExit('no eligible LOS runs in the manifest; nothing to fit')
    profiles.save_profile(document, out)
    print(f"wrote {out} ({document['profile_id']}, status {document['status']})")
    for entry in document['pairs']:
        offset, affine = entry['offset'], entry['affine']
        print(f"  T{entry['tag_id']}-A{entry['anchor_id']}: runs={len(entry['source_runs'])} "
              f"interval={entry['fitted_interval_m']} m")
        if offset.get('status') == 'ok':
            sd = offset['between_run_sd_m']
            print(f"    offset: bias={offset['bias_m'] * 1000:+.2f} mm "
                  f"(between-run SD {'-' if sd is None else f'{sd * 1000:.2f}'} mm)")
        else:
            print(f"    offset: {offset['status']}")
        if affine.get('status') == 'ok':
            print(f"    affine: scale={affine['scale']:.5f} offset={affine['offset_m'] * 1000:+.2f} mm "
                  f"(run-point residual RMS {affine['run_residual_rms_m'] * 1000:.2f} mm, dof {affine['residual_dof']})")
        else:
            print(f"    affine: {affine['status']}")
    print('Not selected. Compare with `calib evaluate` / `calib compare`, then `calib select PATH`.')
    return 0


def cmd_calib_evaluate(args):
    runs, data = _load_runs(args.manifest)
    methods = _methods(args.methods, FITTED_METHODS)
    if 'raw' not in methods:
        methods.insert(0, 'raw')
    records = evaluation.cross_validate(data, methods, median_max_gap_s=args.median_max_gap_s)
    summary = evaluation.summarize(records)
    decisions = evaluation.benefit_decision(summary)
    run_rows = []
    by_id = {d.spec.run_id: d for d in data}
    for run in runs:
        row = dict(run_id=run.run_id, file=run.file, reference_m=run.reference_m, reference_type=run.reference_type,
                   condition=run.condition, use=run.use)
        if run.run_id in by_id:
            summary_row = by_id[run.run_id].summary()
            row.update(packets=summary_row['packets'], statuses=summary_row['statuses'],
                       missing_sequences=summary_row['missing_sequences'],
                       capture_invalid_lines=summary_row['capture_invalid_lines'])
        else:
            row.update(packets='not loaded (excluded or file missing)')
        run_rows.append(row)
    full_profile = fitting.fit_profile(data, 0, settings=None)
    report = dict(generated_utc=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                  manifest=str(args.manifest), methods=methods, runs=run_rows, records=records,
                  summary=summary, decisions=decisions,
                  all_los_fit={f"T{p['tag_id']}-A{p['anchor_id']}": {'offset': p['offset'], 'affine': p['affine'],
                                                                     'fitted_interval_m': p['fitted_interval_m'],
                                                                     'source_runs': p['source_runs']}
                               for p in full_profile['pairs']})
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / 'range_evaluation.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    with (out_dir / 'range_evaluation.md').open('w', encoding='utf-8', newline='\n') as output:
        output.write(evaluation.render_markdown(report))
    print(_table(summary, ['scheme', 'method', 'runs', 'pooled_rmse_mm', 'raw_pooled_rmse_mm', 'worst_run_rmse_mm',
                           'raw_worst_run_rmse_mm', 'runs_improved', 'runs_worsened']))
    print()
    for method, decision in decisions.items():
        print(f"{method}: benefit demonstrated on held-out data = {decision['benefit_demonstrated']} "
              f"(LORO {decision['loro']}, LODO {decision['lodo']})")
    print(f'wrote {out_dir / "range_evaluation.md"} and range_evaluation.json')
    return 0


def cmd_calib_compare(args):
    old, new = profiles.load_profile(args.old), profiles.load_profile(args.new)
    runs, data = _load_runs(args.manifest)
    methods = _methods(args.methods)
    rows = []
    for item in data:
        if item.spec.reference_m is None:
            continue
        raw = evaluation.evaluate_run(item, 'raw')
        for method in [m for m in methods if needs_profile(m)]:
            row = dict(run_id=item.spec.run_id, ref_m=round(item.spec.reference_m, 3), method=method,
                       raw_rmse=raw['rmse_mm'])
            for name, profile in (('old', old), ('new', new)):
                record = evaluation.evaluate_run(item, method, profile)
                source = profile.source_runs(item.spec.tag_id, item.spec.anchor_id)
                label = ('training' if item.spec.run_id in source else
                         'held-out' if item.spec.fit_eligible else 'exploratory')
                row[f'{name}_label'] = label if record.get('model_status') == 'ok' else f"{label}/{record.get('model_status')}"
                row[f'{name}_rmse'] = record['rmse_mm']
                row[f'{name}_bias'] = record['bias_mm']
            rows.append(row)
    print(f'old: {old.profile_id} ({old.path})\nnew: {new.profile_id} ({new.path})')
    for key in sorted(set(old.pairs) | set(new.pairs)):
        parts = []
        for name, profile in (('old', old), ('new', new)):
            offset = profile.model('offset', *key)
            affine = profile.model('affine', *key)
            bias_text = '-' if not offset else '{:+.1f} mm'.format(offset['bias_m'] * 1000)
            affine_text = '-' if not affine else '{:.4f}/{:+.1f} mm'.format(affine['scale'], affine['offset_m'] * 1000)
            parts.append(f'{name}: bias={bias_text}, affine={affine_text}')
        print(f'T{key[0]}-A{key[1]}  ' + ' | '.join(parts))
    print(_table(rows, ['run_id', 'ref_m', 'method', 'raw_rmse', 'old_label', 'old_bias', 'old_rmse', 'new_label',
                        'new_bias', 'new_rmse']))
    print('Rows labelled training are in-sample for that profile; use `calib evaluate` for held-out comparisons.')
    return 0


def cmd_calib_select(args):
    if args.profile.lower() == 'none':
        profiles.set_active(None)
        print('active profile cleared (calibrated range methods now need --profile)')
        return 0
    profile = profiles.set_active(Path(args.profile))
    print(f'active profile: {profile.profile_id} ({profile.status}) -> {profiles.ACTIVE_POINTER}')
    print('Range method is chosen separately (processing.range_method or --range); raw ignores the profile.')
    return 0


def cmd_calib_show(args):
    path = profiles.resolve_profile_path(args.profile)
    if path is None:
        raise SystemExit('no profile selected')
    profile = profiles.load_profile(path)
    print(json.dumps(profile.document, indent=2))
    return 0


# ---------------------------------------------------------------- localize

def _engine(args, solver=None):
    config = load_config(args.config)
    method = args.range or config.range_method
    profile = resolve_profile(config, method, args.profile)
    return LocalizationEngine(config, method, solver or args.solver or config.solver, profile)


def _text_line(record):
    if record['fix_status'] == 'NO_FIX':
        position = f"reason={record['reason']}"
    else:
        position = f"x={record['x']:.1f} y={record['y']:.1f} {record['units']} rms={record['residual_rms']:.2f}"
    ranges = ' '.join(f"A{k}:{'-' if v['corrected'] is None else round(v['corrected'], 1)}"
                      f"{'' if v['used'] else '(' + v['status'] + ')'}" for k, v in record['anchors'].items())
    flags = ','.join(record['flags']) or '-'
    return f"seq={record['sequence']} {record['fix_status']} {position} used={record['anchors_used']} {ranges} flags={flags}"


class _Emitter:
    def __init__(self, fmt, out):
        self.fmt = fmt
        self.file = open(out, 'x', encoding='utf-8', newline='\n') if out else None
        self.counts = Counter()
        self.residuals = []

    def emit(self, record):
        self.counts[record['fix_status']] += 1
        if record['residual_rms'] is not None:
            self.residuals.append(record['residual_rms'])
        line = json.dumps(record, separators=(',', ':'))
        if self.file:
            self.file.write(line + '\n')
        if self.fmt == 'jsonl':
            print(line, flush=True)
        elif self.fmt == 'text':
            print(_text_line(record), flush=True)

    def close(self):
        if self.file:
            self.file.close()


def _summary(engine, emitter, capture_stats, extra=None):
    summary = dict(engine.describe(), fixes=dict(emitter.counts), capture=capture_stats.as_dict(),
                   engine=dict(engine.stats),
                   median_residual_rms=statistics.median(emitter.residuals) if emitter.residuals else None,
                   units=engine.config.display_units, **(extra or {}))
    print(json.dumps(summary, indent=2), file=sys.stderr)
    return summary


def cmd_localize_replay(args):
    engine = _engine(args)
    emitter = _Emitter(args.format, args.out)
    stats = CaptureStats()
    try:
        for packet in read_packets(args.capture, stats):
            record = engine.process_packet(packet, 'replay')
            if record is not None:
                emitter.emit(record)
    finally:
        emitter.close()
    _summary(engine, emitter, stats, {'capture_file': str(args.capture)})
    return 0 if sum(emitter.counts.values()) else 2


def _load_truth(path):
    truth = {}
    with open(path, encoding='utf-8') as source:
        for line in source:
            if line.strip():
                item = json.loads(line)
                truth[item['sequence']] = item
    return truth


def cmd_localize_compare(args):
    truth = _load_truth(args.truth) if args.truth else None
    rows = []
    for solver in [s.strip() for s in args.solvers.split(',')]:
        if solver not in SOLVERS:
            raise SystemExit(f'unknown solver {solver!r}; choose from {", ".join(SOLVERS)}')
        engine = _engine(args, solver)
        stats, counts, errors, residuals = CaptureStats(), Counter(), [], []
        for packet in read_packets(args.capture, stats):
            record = engine.process_packet(packet, 'replay')
            if record is None:
                continue
            counts[record['fix_status']] += 1
            if record['x'] is None:
                continue
            residuals.append(record['residual_rms'])
            if truth and record['sequence'] in truth:
                target = truth[record['sequence']]
                if target['units'] != record['units']:
                    raise SystemExit('truth and output units differ; set display_units to the truth units')
                errors.append(math.hypot(record['x'] - target['x'], record['y'] - target['y']))
        row = dict(solver=solver, range_method=engine.range_method, FIX=counts['FIX'], DEGRADED=counts['DEGRADED'],
                   NO_FIX=counts['NO_FIX'],
                   median_residual_rms=round(statistics.median(residuals), 3) if residuals else None)
        if errors:
            ordered = sorted(errors)
            row.update(mean_error=round(statistics.fmean(errors), 3),
                       rmse=round(math.sqrt(statistics.fmean(e * e for e in errors)), 3),
                       p95_error=round(ordered[max(1, math.ceil(0.95 * len(ordered))) - 1], 3),
                       max_error=round(ordered[-1], 3))
        rows.append(row)
    units = load_config(args.config).display_units
    print(f'capture: {args.capture}  units: {units}  truth: {args.truth or "none (no position error)"}')
    print(_table(rows, ['solver', 'range_method', 'FIX', 'DEGRADED', 'NO_FIX', 'median_residual_rms', 'mean_error',
                        'rmse', 'p95_error', 'max_error']))
    return 0


class _SerialSource:
    """Packets from a live tag, with reconnects and optional raw recording."""

    def __init__(self, args, stats, on_reconnect):
        import serial  # pyserial; imported here so offline commands do not need it
        from communication.serial_link import SerialLink

        self.io_errors = (serial.SerialException, OSError)
        self.args, self.stats, self.on_reconnect = args, stats, on_reconnect
        self.raw = open(args.record_raw, 'xb') if args.record_raw else None
        self.link = SerialLink(args.port)
        self.reconnects = 0
        self.start = time.monotonic()

    def packets(self):
        link = self.link
        while self.args.seconds is None or time.monotonic() - self.start < self.args.seconds:
            try:  # only serial I/O errors trigger a reconnect; output errors end the run
                if link.connection is None:
                    link.open()
                chunk, lines = link.read()
            except self.io_errors as exc:
                print(f'serial error: {exc}; reconnecting', file=sys.stderr, flush=True)
                link.close()
                self.on_reconnect()
                self.reconnects += 1
                time.sleep(0.5)
                continue
            if self.raw and chunk:
                self.raw.write(chunk)
                self.raw.flush()
            now = datetime.now(timezone.utc).isoformat(timespec='milliseconds')
            for line in lines:
                packet = parse_line(line, self.stats)
                if packet is not None:
                    yield packet, now

    def close(self):
        self.link.close()
        if self.raw:
            self.raw.close()

    def summary(self):
        return {'port': self.args.port, 'elapsed_s': round(time.monotonic() - self.start, 3),
                'reconnects': self.reconnects, 'line_overflow': self.link.overflow}


def cmd_localize_live(args):
    engine = _engine(args)
    emitter = _Emitter(args.format, args.out)
    stats = CaptureStats()
    source = _SerialSource(args, stats, engine.reset)
    print(f'live: port={args.port} {json.dumps(engine.describe())}', file=sys.stderr, flush=True)
    try:
        for packet, now in source.packets():
            record = engine.process_packet(packet, 'serial', host_time_utc=now)
            if record is not None:
                emitter.emit(record)
    except KeyboardInterrupt:
        pass
    finally:
        source.close()
        emitter.close()
    _summary(engine, emitter, stats, source.summary())
    return 0 if sum(emitter.counts.values()) else 2


# ---------------------------------------------------------------- simulate

def _pairs(values, cast=float):
    result = {}
    for value in values or []:
        anchor, _, amount = value.partition(':')
        result[int(anchor)] = cast(amount)
    return result


def cmd_simulate_capture(args):
    config = load_config(args.config)
    truth = args.truth or str(Path(args.out).with_suffix('')) + '_truth.jsonl'
    bias = {k: v / 1000.0 for k, v in _pairs(args.bias).items()}
    count = simulation.write_capture(config, args.out, truth, args.packets, args.seed, args.noise_mm / 1000.0,
                                     bias, _pairs(args.drop), args.rate_hz)
    print(f'wrote {count} synthetic packets to {args.out} and ground truth to {truth} '
          f'(noise {args.noise_mm} mm, bias {args.bias or "none"}, drop {args.drop or "none"}, seed {args.seed})')
    return 0


def cmd_simulate_solvers(args):
    config = load_config(args.config)

    def factory(solver):
        return LocalizationEngine(config, 'raw', solver, None)

    result = simulation.compare_solvers(config, factory, grid=args.grid, trials=args.trials,
                                        noise_m=args.noise_mm / 1000.0, bias_m=args.bias_mm / 1000.0, seed=args.seed)
    rows = []
    for row in result['summary']:
        rows.append(dict(solver=row['solver'], case=row['case'], fixes=row['fixes'],
                         status=' '.join(f'{k}:{v}' for k, v in sorted(row['status'].items())),
                         median_mm=None if row['median_error_m'] is None else round(row['median_error_m'] * 1000, 1),
                         rmse_mm=None if row['rmse_m'] is None else round(row['rmse_m'] * 1000, 1),
                         p95_mm=None if row['p95_error_m'] is None else round(row['p95_error_m'] * 1000, 1),
                         max_mm=None if row['max_error_m'] is None else round(row['max_error_m'] * 1000, 1),
                         high_residual=None if row['high_residual_flag_rate'] is None else round(row['high_residual_flag_rate'], 3),
                         identified=None if row.get('identification_rate') is None else round(row['identification_rate'], 3),
                         identified_central=None if row.get('central_identification_rate') is None
                         else round(row['central_identification_rate'], 3)))
    print(json.dumps(result['settings']))
    print(_table(rows, ['solver', 'case', 'fixes', 'status', 'median_mm', 'rmse_mm', 'p95_mm', 'max_mm',
                        'high_residual', 'identified', 'identified_central']))
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return 0


# ---------------------------------------------------------------- parser

def build_parser():
    parser = argparse.ArgumentParser(prog='uwb_cli.py', description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    groups = parser.add_subparsers(dest='group', required=True)

    ranges = groups.add_parser('ranges', help='range-method evaluation on one capture').add_subparsers(dest='command', required=True)
    p = ranges.add_parser('evaluate', help='every range method on one capture vs a reference distance')
    p.add_argument('capture')
    p.add_argument('--reference', type=float, required=True, help='reference distance in --units')
    p.add_argument('--units', choices=sorted(dataset.UNIT_SCALE), default='m')
    p.add_argument('--reference-type', choices=dataset.REFERENCE_TYPES, default='nominal')
    p.add_argument('--tag', type=int, default=2)
    p.add_argument('--anchor', type=int, default=1)
    p.add_argument('--methods', default='all', help=f'comma list or all ({",".join(METHODS)})')
    p.add_argument('--profile', default='active', help="profile path, 'active' or 'none'")
    p.add_argument('--median-max-gap-s', type=float, default=0.5)
    p.add_argument('--json', help='also write the results as JSON')
    p.set_defaults(func=cmd_ranges_evaluate)

    def link_args(p):
        p.add_argument('--set', type=int, choices=(1, 2), default=1)
        p.add_argument('--tag', type=int, default=2)
        p.add_argument('--anchor', type=int, default=1)

    def range_args(p):
        p.add_argument('--range', choices=METHODS, default='calibrated', help='raw turns calibration off')
        p.add_argument('--profile', default='active', help="link profile path or 'active'")

    def stream_args(p):
        range_args(p)
        p.add_argument('--anchor', type=int, help='show only this anchor (default: all)')
        p.add_argument('--horizontal-cm', type=float, help='tape-measured horizontal separation: adds an error check')
        p.add_argument('--anchor-height-cm', type=float)
        p.add_argument('--tag-height-cm', type=float)
        p.add_argument('--format', choices=('text', 'jsonl', 'none'), default='text')
        p.add_argument('--out', help='write JSONL records to this new file')

    p = ranges.add_parser('correct', help='one raw range -> calibrated range')
    p.add_argument('raw', type=float, help='firmware range in --units')
    p.add_argument('--units', choices=sorted(dataset.UNIT_SCALE), default='mm')
    link_args(p)
    range_args(p)
    p.add_argument('--anchor-height-cm', type=float, help='also print the horizontal distance')
    p.add_argument('--tag-height-cm', type=float, default=0.0)
    p.add_argument('--format', choices=('text', 'jsonl'), default='text')
    p.set_defaults(func=cmd_ranges_correct)
    p = ranges.add_parser('replay', help='recorded capture -> calibrated ranges')
    p.add_argument('capture')
    stream_args(p)
    p.set_defaults(func=cmd_ranges_replay)
    p = ranges.add_parser('live', help='tag serial stream -> calibrated ranges')
    p.add_argument('--port', default=DEFAULT_PORT)
    stream_args(p)
    p.add_argument('--seconds', type=float, help='stop after this many seconds (default: until Ctrl+C)')
    p.add_argument('--record-raw', help='also save the raw serial bytes (replayable) to this new file')
    p.set_defaults(func=cmd_ranges_live)

    runs = groups.add_parser('runs', help='run manifest').add_subparsers(dest='command', required=True)
    p = runs.add_parser('list', help='manifest rows with recomputed raw statistics')
    p.add_argument('--manifest', default=str(dataset.MANIFEST))
    p.set_defaults(func=cmd_runs_list)
    p = runs.add_parser('add', help='append a capture to the manifest (validated)')
    p.add_argument('--file', required=True)
    p.add_argument('--run-id')
    p.add_argument('--tag', type=int, default=2)
    p.add_argument('--anchor', type=int, default=1)
    p.add_argument('--reference', type=float, help='omit when unknown')
    p.add_argument('--units', choices=sorted(dataset.UNIT_SCALE), default='m')
    p.add_argument('--reference-type', choices=dataset.REFERENCE_TYPES, required=True)
    p.add_argument('--condition', required=True, help='open_view | human_obstruction | unknown | ...')
    p.add_argument('--use', choices=dataset.USES, required=True)
    p.add_argument('--setup', default='unknown')
    p.add_argument('--antenna-height', default='unknown')
    p.add_argument('--orientation', default='unknown')
    p.add_argument('--notes', default='')
    p.add_argument('--manifest', default=str(dataset.MANIFEST))
    p.set_defaults(func=cmd_runs_add)
    p = runs.add_parser('import-field', help='field captures -> verified manifest for one link')
    link_args(p)
    p.add_argument('--sheet', default=str(WORKSPACE / 'docs' / 'T2_A1_field_runs.csv'))
    p.add_argument('--captures', default=str(WORKSPACE / 'tests' / 'uwb_single_distance'))
    p.add_argument('--stages', default='A,B')
    p.add_argument('--fit-stage', default='B', help='stage that may be fitted; the others are for comparison')
    p.add_argument('--select', action='append', metavar='RUN=NAME', help='capture to use when a run has several')
    p.add_argument('--tag-height-cm', action='append', metavar='STAGE=CM', help='revised tag height, e.g. B=3.5')
    p.add_argument('--out', help='new manifest (default: config/calibration/field_T<tag>_A<anchor>.csv)')
    p.set_defaults(func=cmd_runs_import_field)

    calib = groups.add_parser('calib', help='calibration profiles').add_subparsers(dest='command', required=True)
    p = calib.add_parser('fit', help='fit a new versioned profile from manifest LOS runs')
    p.add_argument('--manifest', default=str(dataset.MANIFEST))
    p.add_argument('--profile-dir', default=str(profiles.PROFILE_DIR))
    p.add_argument('--out', help='output path (default: next profile_vNNN.json); never overwrites')
    p.add_argument('--status', default='provisional')
    p.add_argument('--note', action='append')
    p.set_defaults(func=cmd_calib_fit)
    p = calib.add_parser('evaluate', help='run-split evaluation of all range methods')
    p.add_argument('--manifest', default=str(dataset.MANIFEST))
    p.add_argument('--methods', default='all')
    p.add_argument('--median-max-gap-s', type=float, default=0.5)
    p.add_argument('--out-dir', default=str(DEFAULT_RESULTS))
    p.set_defaults(func=cmd_calib_evaluate)
    p = calib.add_parser('compare', help='compare two profiles on the manifest runs')
    p.add_argument('old')
    p.add_argument('new')
    p.add_argument('--manifest', default=str(dataset.MANIFEST))
    p.add_argument('--methods', default='offset,affine')
    p.set_defaults(func=cmd_calib_compare)
    p = calib.add_parser('select', help="set the active profile (path) or 'none'")
    p.add_argument('profile')
    p.set_defaults(func=cmd_calib_select)
    p = calib.add_parser('show', help="print a profile (path or 'active')")
    p.add_argument('profile', nargs='?', default='active')
    p.set_defaults(func=cmd_calib_show)
    p = calib.add_parser('evaluate-link', help='held-out raw/offset/affine comparison for one link')
    link_args(p)
    p.add_argument('--manifest', help='default: config/calibration/field_T<tag>_A<anchor>.csv')
    p.add_argument('--stage', default='B')
    p.add_argument('--compare-stage', help='also score this stage and its transfer to --stage, e.g. A')
    p.add_argument('--out-dir', default=str(DEFAULT_RESULTS))
    p.set_defaults(func=cmd_calib_evaluate_link)
    p = calib.add_parser('train-link', help='fit and save a new model version for one link')
    link_args(p)
    p.add_argument('--manifest', help='default: config/calibration/field_T<tag>_A<anchor>.csv')
    p.add_argument('--stage', default='B')
    p.add_argument('--method', choices=('auto',) + training.CANDIDATES, default='auto',
                   help='auto: simplest method supported by the held-out rounds')
    p.add_argument('--model-dir', default=str(link_models.MODEL_DIR))
    p.set_defaults(func=cmd_calib_train_link)

    localize = groups.add_parser('localize', help='2D localization').add_subparsers(dest='command', required=True)

    def common(p):
        p.add_argument('--config', default=str(DEFAULT_CONFIG), help='arena YAML/JSON')
        p.add_argument('--range', choices=METHODS, help='range method (default: config processing.range_method)')
        p.add_argument('--profile', help="calibration profile path, 'active' or 'none' (default: config)")

    p = localize.add_parser('replay', help='recorded capture -> position records')
    p.add_argument('capture')
    common(p)
    p.add_argument('--solver', choices=SOLVERS, help='default: config solver.name')
    p.add_argument('--format', choices=('jsonl', 'text', 'none'), default='text')
    p.add_argument('--out', help='write JSONL records to this new file')
    p.set_defaults(func=cmd_localize_replay)
    p = localize.add_parser('compare', help='same capture through several solvers')
    p.add_argument('capture')
    common(p)
    p.add_argument('--solvers', default=','.join(SOLVERS))
    p.add_argument('--truth', help='ground-truth JSONL (sequence, x, y, units) for scoring only')
    p.set_defaults(func=cmd_localize_compare)
    p = localize.add_parser('live', help='tag serial stream -> position records')
    p.add_argument('--port', default=DEFAULT_PORT)
    common(p)
    p.add_argument('--solver', choices=SOLVERS, help='default: config solver.name')
    p.add_argument('--seconds', type=float, help='stop after this many seconds (default: until Ctrl+C)')
    p.add_argument('--format', choices=('jsonl', 'text', 'none'), default='text')
    p.add_argument('--out', help='write JSONL records to this new file')
    p.add_argument('--record-raw', help='also save the raw serial bytes (replayable) to this new file')
    p.set_defaults(func=cmd_localize_live)

    simulate = groups.add_parser('simulate', help='synthetic data').add_subparsers(dest='command', required=True)
    p = simulate.add_parser('capture', help='synthetic capture + ground-truth sidecar')
    p.add_argument('--config', default=str(DEFAULT_CONFIG))
    p.add_argument('--out', required=True)
    p.add_argument('--truth')
    p.add_argument('--packets', type=int, default=100)
    p.add_argument('--noise-mm', type=float, default=20.0)
    p.add_argument('--bias', action='append', metavar='ANCHOR:MM', help='e.g. 3:500 (repeatable)')
    p.add_argument('--drop', action='append', metavar='ANCHOR:PROB', help='e.g. 4:1.0 (repeatable)')
    p.add_argument('--rate-hz', type=float, default=5.0)
    p.add_argument('--seed', type=int, default=1)
    p.set_defaults(func=cmd_simulate_capture)
    p = simulate.add_parser('solvers', help='baseline vs robust on identical corrupted ranges')
    p.add_argument('--config', default=str(DEFAULT_CONFIG))
    p.add_argument('--grid', type=int, default=9)
    p.add_argument('--trials', type=int, default=5)
    p.add_argument('--noise-mm', type=float, default=30.0)
    p.add_argument('--bias-mm', type=float, default=500.0)
    p.add_argument('--seed', type=int, default=1)
    p.add_argument('--json')
    p.set_defaults(func=cmd_simulate_solvers)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError, FileExistsError) as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 1
    except BrokenPipeError:
        # Output consumer closed (e.g. piped into head): stop quietly; files are already closed.
        import os
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
