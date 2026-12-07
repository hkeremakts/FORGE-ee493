"""Per-link range calibration: standalone use, replay, localization, and training.

The four-anchor cases are software integration tests on synthetic packets. They say nothing
about physical position accuracy.
"""
import argparse
import contextlib
import copy
import csv
import io
import json
import math
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from communication.capture import read_packets
from localization import localization_engine
from localization.coordinate_system import load_config, parse_config
from localization.localization_engine import LocalizationEngine, resolve_profile
import run_ranging
from ranging import dataset, field, link_models, profiles, training
from ranging.base import measurements_from_packet
from ranging.geometry import horizontal_m, slant_m
from ranging.pipeline import build_pipeline
import uwb_cli

WORKSPACE = Path(__file__).resolve().parents[1]
MODEL = WORKSPACE / 'config' / 'calibration' / 'models' / 'S1-T2-A1-deployment-v001.json'
# Own copy of the deployment profile with A1 only, so registering more anchors leaves these tests alone.
_TMP = tempfile.TemporaryDirectory()
DEPLOYMENT = Path(_TMP.name) / 'deployment.yaml'
DEPLOYMENT.write_text('\n'.join([f'schema: {link_models.LINK_PROFILE_SCHEMA}', 'profile_id: deployment', 'setup: deployment',
                                 'links:', f'  - {{set_id: 1, tag_id: 2, anchor_id: 1, model: "{MODEL.as_posix()}"}}']),
                      encoding='utf-8')
PAIR_PROFILE = WORKSPACE / 'config' / 'calibration' / 'profiles' / 'profile_v001.json'
B_013 = WORKSPACE / 'tests' / 'uwb_single_distance' / 'T2_A1_B_013_deployment_20261207_193358_331.log'
BIAS_M = json.loads(MODEL.read_text(encoding='utf-8'))['coefficients']['bias_m']

# 200 x 200 cm arena, anchors at different heights, tag antenna at 5 cm.
ARENA = {'coordinate_system': {'units': 'cm', 'origin': [0, 0], 'width': 200, 'height': 200},
         'tag_id': 2, 'set_id': 1, 'tag_z': 5,
         'anchors': {1: {'x': 50, 'y': 50, 'z': 115}, 2: {'x': 150, 'y': 50, 'z': 105},
                     3: {'x': 150, 'y': 150, 'z': 120}, 4: {'x': 50, 'y': 150, 'z': 95}}}
TRUE_XY = (0.70, 1.20)


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = uwb_cli.main(argv)
    return code, out.getvalue(), err.getvalue()


def packet(values, sequence=1, timestamp=10000, set_id=1):
    """values: {anchor_id: distance_mm}; anchors that are left out time out."""
    ranges = []
    for anchor in range(4 * set_id - 3, 4 * set_id + 1):
        ok = anchor in values
        ranges.append({'anchor_id': anchor, 'distance_mm': values.get(anchor), 'status': 'OK' if ok else 'TIMEOUT',
                       'timestamp_ms': timestamp - 10 if ok else None})
    return {'tag_id': 2, 'set_id': set_id, 'sequence': sequence, 'timestamp_ms': timestamp, 'ranges': ranges}


def true_slants_mm(x, y):
    """Independent of the code under test: millimetres straight from the arena in centimetres."""
    tag_z = ARENA['tag_z']
    return {a: round(10 * math.dist((s['x'], s['y'], s['z']), (x * 100, y * 100, tag_z)))
            for a, s in ARENA['anchors'].items()}


def engine(method='calibrated', **changes):
    config = parse_config(dict(copy.deepcopy(ARENA), **changes))
    return LocalizationEngine(config, method, profile=resolve_profile(config, method, str(DEPLOYMENT)))


@contextlib.contextmanager
def spy_on_solver():
    """Run the real NLS solver and keep the observations it was given."""
    real, calls = localization_engine.SOLVER_FUNCTIONS['nls'], []

    def spy(points, ranges, tag_z, **options):
        calls.append(dict(points=list(points), ranges=list(ranges), tag_z=tag_z))
        return real(points, ranges, tag_z, **options)
    with mock.patch.dict(localization_engine.SOLVER_FUNCTIONS, nls=spy):
        yield calls


def model(tag=2, anchor=1, set_id=1, setup='deployment', method='offset', values=None, name='test-model'):
    return training.model_document((set_id, tag, anchor), setup, method, values or {'bias_m': 0.03}, [1.0, 3.0], name, 1)


class FakeLink:
    """Serial link that delivers two A1 packets and is then interrupted like Ctrl+C."""
    lines = [json.dumps(packet({1: 1304}, i, 10000 + 200 * i)).encode() + b'\n' for i in (1, 2)]

    def __init__(self, port, baud=115200):
        self.connection, self.overflow, self.sent = None, 0, False

    def open(self):
        self.connection = object()

    def read(self):
        if self.sent:
            time.sleep(0.05)
            raise KeyboardInterrupt
        self.sent = True
        return b''.join(self.lines), self.lines

    def close(self):
        self.connection = None


class SameValueEverywhereTests(unittest.TestCase):
    def check(self, capture):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'ranges.jsonl'
            code, _, err = run_cli(['ranges', 'replay', str(capture), '--profile', str(DEPLOYMENT), '--format', 'none',
                                    '--out', str(out)])
            self.assertEqual(code, 0, err)
            replay = [json.loads(line) for line in out.read_text(encoding='utf-8').splitlines()]
        replay = {(r['sequence'], r['anchor_id']): r for r in replay}
        standalone = build_pipeline('calibrated', profiles.load_profile(DEPLOYMENT))
        localizer, compared = engine(), 0
        for p in read_packets(capture):
            record = localizer.process_packet(p)
            for result in p['ranges']:
                a = result['anchor_id']
                row, entry = replay[p['sequence'], a], record['anchors'][str(a)]
                self.assertEqual((row['status'], row['raw_mm'], row['device_timestamp_ms']),
                                 (result['status'], result['distance_mm'], p['timestamp_ms']))
                if result['status'] != 'OK':
                    self.assertEqual((row['corrected'], entry['corrected']), (None, None))
                    continue
                single = standalone.process_value(result['distance_mm'], p['set_id'], p['tag_id'], a)
                self.assertAlmostEqual(row['corrected'], single.value_m, places=6)
                self.assertAlmostEqual(entry['corrected'] / 100, single.value_m, places=6)  # arena display is cm
                self.assertEqual({row['model_id'], entry['model_id']}, {single.model_id})
                compared += 1
        return compared

    def test_synthetic_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            capture = Path(tmp) / 'four.jsonl'
            capture.write_text(''.join(json.dumps(packet({1: 1500 + i, 2: 1600 + i, 3: 1700}, i, 10000 + 200 * i)) + '\n'
                                       for i in range(1, 6)), encoding='utf-8')
            self.assertEqual(self.check(capture), 15)

    def test_recorded_capture(self):
        if not B_013.is_file():
            self.skipTest('Physical captures are local-only datasets; see README.md')
        self.assertEqual(self.check(B_013), 596)

    def test_one_value_on_the_command_line(self):
        code, out, _ = run_cli(['ranges', 'correct', '1219', '--profile', str(DEPLOYMENT), '--format', 'jsonl'])
        record = json.loads(out)
        self.assertEqual(code, 0)
        self.assertAlmostEqual(record['corrected'], 1.219 - BIAS_M, places=6)
        self.assertEqual((record['raw_mm'], record['units'], record['calibration_status'], record['model_id']),
                         (1219, 'm', 'applied', 'S1-T2-A1-deployment-v001'))
        _, out, _ = run_cli(['ranges', 'correct', '1.219', '--units', 'm', '--profile', str(DEPLOYMENT), '--format', 'jsonl'])
        self.assertEqual(json.loads(out)['corrected'], record['corrected'])
        _, out, _ = run_cli(['ranges', 'correct', '1219', '--range', 'raw', '--format', 'jsonl'])
        self.assertEqual((json.loads(out)['corrected'], json.loads(out)['model_id']), (1.219, None))

    def test_live_ranges_use_the_same_values(self):
        with mock.patch('communication.serial_link.SerialLink', FakeLink):
            code, out, err = run_cli(['ranges', 'live', '--port', 'FAKE', '--profile', str(DEPLOYMENT), '--anchor', '1',
                                      '--horizontal-cm', '25', '--anchor-height-cm', '110', '--tag-height-cm', '0',
                                      '--format', 'jsonl'])
        records = [json.loads(line) for line in out.splitlines()]
        self.assertEqual(code, 0, err)
        self.assertEqual([r['corrected'] for r in records], [round(1.304 - BIAS_M, 6)] * 2)
        self.assertTrue(all(r['host_time_utc'] and r['source'] == 'serial' for r in records))
        self.assertIn('check against reference 1.1281 m', err)

    def recorded_row(self, calibration):
        with tempfile.TemporaryDirectory() as tmp:
            args = argparse.Namespace(port='FAKE', seconds=5, reference=1.128, name='t', output=tmp, live=False,
                                      reopen_every=0, setup_note='', calibration=calibration)
            with mock.patch.object(run_ranging, 'SerialLink', FakeLink), contextlib.suppress(KeyboardInterrupt):
                run_ranging.collect(args)
            with next(Path(tmp).glob('*/raw_data.csv')).open(newline='') as source:
                return next(csv.DictReader(source))

    def test_recorder_fills_calibrated_range_only_when_asked(self):
        row = self.recorded_row(str(DEPLOYMENT))
        self.assertAlmostEqual(float(row['calibrated_range_m']), 1.304 - BIAS_M)
        self.assertEqual((float(row['raw_range_m']), row['calibration_model']), (1.304, 'S1-T2-A1-deployment-v001'))
        row = self.recorded_row(None)
        self.assertEqual((float(row['raw_range_m']), row['calibrated_range_m']), (1.304, ''))
        self.assertEqual(list(row), run_ranging.FIELDS)


class FourAnchorTests(unittest.TestCase):
    """Synthetic packets through the real engine and solver."""

    def packet(self, **changes):
        """Exact slant ranges, with A1 reading long by exactly its trained bias."""
        values = true_slants_mm(*TRUE_XY)
        values[1] += round(BIAS_M * 1000)
        values.update({int(k[1:]): v for k, v in changes.items()})
        return packet({a: v for a, v in values.items() if v is not None})

    def test_only_a1_is_corrected_and_only_once(self):
        source = self.packet()
        before = copy.deepcopy(source)
        with spy_on_solver() as calls:
            record = engine().process_packet(source)
        raw = {r['anchor_id']: r['distance_mm'] / 1000 for r in source['ranges']}
        self.assertEqual(source, before)  # the packet itself keeps the firmware ranges
        self.assertEqual(len(calls), 1)
        self.assertEqual(record['anchors_used'], [1, 2, 3, 4])
        self.assertAlmostEqual(calls[0]['ranges'][0], raw[1] - BIAS_M, places=9)
        self.assertEqual(calls[0]['ranges'][1:], [raw[2], raw[3], raw[4]])
        for (x, y, z), spec in zip(calls[0]['points'], ARENA['anchors'].values()):  # identity keeps its position
            self.assertEqual([round(v, 9) for v in (x, y, z)], [spec['x'] / 100, spec['y'] / 100, spec['z'] / 100])
        statuses = {a: e['calibration_status'] for a, e in record['anchors'].items()}
        self.assertEqual(statuses, {'1': 'applied', '2': 'raw_no_model', '3': 'raw_no_model', '4': 'raw_no_model'})
        self.assertEqual(record['anchors']['1']['model_id'], 'S1-T2-A1-deployment-v001')
        self.assertIsNone(record['anchors']['2']['model_id'])
        self.assertEqual(record['anchors']['1']['raw_mm'], source['ranges'][0]['distance_mm'])

    def test_known_position_units_and_heights(self):
        with spy_on_solver() as calls:
            record = engine().process_packet(self.packet())
        self.assertEqual(record['fix_status'], 'FIX')
        self.assertAlmostEqual(record['x'], TRUE_XY[0] * 100, delta=0.2)  # cm
        self.assertAlmostEqual(record['y'], TRUE_XY[1] * 100, delta=0.2)
        self.assertAlmostEqual(calls[0]['tag_z'], 0.05)
        for got, want in zip(calls[0]['ranges'], true_slants_mm(*TRUE_XY).values()):  # slant, in metres
            self.assertAlmostEqual(got, want / 1000, delta=0.001)
        raw = engine('raw').process_packet(self.packet())
        error = math.dist((raw['x'], raw['y']), (TRUE_XY[0] * 100, TRUE_XY[1] * 100))
        self.assertGreater(error, 1.0)  # the uncorrected A1 bias does move the solution

    def test_impossible_range_is_excluded_not_flattened(self):
        # A1 is 1.10 m above the tag. 1.14 m raw is possible; 1.14 m less the bias is not.
        with spy_on_solver() as calls:
            record = engine().process_packet(self.packet(A1=1140))
        entry = record['anchors']['1']
        self.assertEqual((entry['used'], entry['excluded_reason']), (False, 'range_shorter_than_height_difference'))
        self.assertEqual((record['anchors_used'], record['fix_status']), ([2, 3, 4], 'DEGRADED'))
        self.assertEqual(len(calls[0]['ranges']), 3)
        self.assertTrue(engine('raw').process_packet(self.packet(A1=1140))['anchors']['1']['used'])

    def test_timeout_stays_unavailable(self):
        record = engine().process_packet(self.packet(A1=None))
        entry = record['anchors']['1']
        self.assertEqual((entry['status'], entry['corrected'], entry['calibration_status'], entry['used']),
                         ('TIMEOUT', None, 'unavailable', False))
        self.assertEqual(record['fix_status'], 'DEGRADED')

    def test_single_anchor_reports_distance_without_a_fix(self):
        with spy_on_solver() as calls:
            record = engine().process_packet(packet({1: 1304}))
        self.assertEqual((record['fix_status'], record['reason'], record['x']),
                         ('NO_FIX', 'fewer_than_3_usable_anchors (1)', None))
        self.assertAlmostEqual(record['anchors']['1']['corrected'], (1.304 - BIAS_M) * 100, places=4)
        self.assertEqual(calls, [])

    def test_disabled_calibration_keeps_the_raw_output(self):
        with spy_on_solver() as calls:
            record = engine('raw').process_packet(self.packet())
        self.assertEqual(calls[0]['ranges'], [r['distance_mm'] / 1000 for r in self.packet()['ranges']])
        self.assertIsNone(record['calibration_profile'])
        self.assertEqual(list(record['anchors']['1']), [
            'status', 'raw_mm', 'raw', 'corrected', 'age_ms', 'calibration', 'filter_window', 'flags', 'used',
            'excluded_reason', 'residual', 'weight'])

    def test_shipped_calibrated_arena(self):
        config = load_config(WORKSPACE / 'config' / 'arena_calibrated.yaml')
        localizer = LocalizationEngine(config, profile=resolve_profile(config, config.range_method))
        described = localizer.describe()
        self.assertEqual((described['range']['method'], described['calibration_profile']), ('calibrated', 'deployment'))
        self.assertEqual(described['calibration_warnings'], [])

    def test_selected_in_the_arena_file(self):
        processing = {'range_method': 'calibrated', 'calibration_profile': str(DEPLOYMENT)}
        config = parse_config(dict(copy.deepcopy(ARENA), processing=processing))
        localizer = LocalizationEngine(config, profile=resolve_profile(config, config.range_method))
        record = localizer.process_packet(self.packet())
        self.assertEqual((record['range_method'], record['calibration_profile']), ('calibrated', 'deployment'))
        self.assertEqual(localizer.describe()['calibration_warnings'], [])
        flat = copy.deepcopy(ARENA['anchors'])
        flat[1]['z'] = 5  # A1 entered at tag height although the model was trained 110 cm above it
        self.assertIn('A1', engine(anchors=flat).describe()['calibration_warnings'][0])


class LinkProfileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def write(self, *links, setup='deployment'):
        """links: (identity on the profile line, model document, enabled)."""
        entries = []
        for index, ((set_id, tag, anchor), document, enabled) in enumerate(links):
            path = self.dir / f'm{index}.json'
            path.write_text(json.dumps(document), encoding='utf-8')
            entries.append(f'  - {{set_id: {set_id}, tag_id: {tag}, anchor_id: {anchor}, enabled: {str(enabled).lower()}, '
                           f'model: "{path.as_posix()}"}}')
        profile = self.dir / 'p.yaml'
        profile.write_text('\n'.join([f'schema: {link_models.LINK_PROFILE_SCHEMA}', 'profile_id: test',
                                      f'setup: {setup}', 'links:'] + entries) + '\n', encoding='utf-8')
        return profile

    def values(self, profile, source):
        return {m.anchor_id: m for m in build_pipeline('calibrated', profiles.load_profile(profile)).process_packet(source)}

    def test_second_anchor_needs_only_configuration(self):
        affine = model(anchor=2, method='affine', values={'scale': 1.02, 'offset_m': -0.01}, name='a2')
        out = self.values(self.write(((1, 2, 1), model(), True), ((1, 2, 2), affine, True)), packet({1: 2000, 2: 2030, 3: 1500}))
        self.assertAlmostEqual(out[1].value_m, 1.97)
        self.assertAlmostEqual(out[2].value_m, (2.030 + 0.01) / 1.02)
        self.assertEqual((out[3].value_m, out[3].calibration_status), (1.5, 'raw_no_model'))

    def test_disabled_link_and_other_set_pass_raw(self):
        profile = self.write(((1, 2, 1), model(), False))
        out = self.values(profile, packet({1: 2000}))
        self.assertEqual((out[1].value_m, out[1].calibration_status), (2.0, 'raw_model_disabled'))
        profile = self.write(((1, 2, 1), model(), True))
        self.assertEqual(self.values(profile, packet({5: 2000}, set_id=2))[5].calibration_status, 'raw_no_model')
        unknown_set = packet({1: 2000})
        del unknown_set['set_id']
        self.assertEqual(self.values(profile, unknown_set)[1].calibration_status, 'raw_no_model')

    def test_wrong_model_is_refused(self):
        for links, setup in (([((1, 2, 2), model(anchor=1), True)], 'deployment'),
                             ([((1, 2, 1), model(setup='Stand'), True)], 'deployment'),
                             ([((1, 2, 5), model(), True)], 'deployment'),
                             ([((1, 2, 1), model(), True), ((1, 2, 1), model(), True)], 'deployment'),
                             ([((1, 2, 1), model(values={'bias_m': float('nan')}), True)], 'deployment')):
            with self.assertRaises(ValueError):
                profiles.load_profile(self.write(*links, setup=setup))

    def test_calibrated_needs_a_link_profile(self):
        with self.assertRaisesRegex(ValueError, 'needs a link profile'):
            resolve_profile(parse_config(ARENA), 'calibrated', str(PAIR_PROFILE))

    def test_a_range_cannot_be_corrected_twice(self):
        stages = build_pipeline('calibrated', profiles.load_profile(DEPLOYMENT)).stages
        m = measurements_from_packet(packet({1: 2000}))[0]
        for stage in stages:
            stage.process(m)
        self.assertAlmostEqual(m.value_m, 2.0 - BIAS_M)
        with self.assertRaisesRegex(ValueError, 'already processed'):
            stages[-1].process(m)

    def test_nonpositive_result_is_withheld(self):
        out = self.values(self.write(((1, 2, 1), model(values={'bias_m': 0.5}), True)), packet({1: 400}))
        self.assertEqual((out[1].status, out[1].value_m, out[1].calibration_status), ('OK', None, 'rejected_nonpositive'))

    def test_model_versions_are_never_overwritten(self):
        document = model(name='S1-T2-A1-deployment-v001')
        link_models.save_model(document, self.dir)
        with self.assertRaises(FileExistsError):
            link_models.save_model(document, self.dir)
        self.assertEqual(link_models.next_model_version('S1-T2-A1', 'deployment', self.dir), 2)


class GeometryTests(unittest.TestCase):
    def test_slant_and_horizontal(self):
        self.assertAlmostEqual(slant_m(25, 110, 0), 1.128051, places=6)  # B_013
        self.assertAlmostEqual(horizontal_m(slant_m(25, 110, 0), 110, 0), 0.25)
        self.assertIsNone(horizontal_m(1.05, 110, 0))
        with self.assertRaises(ValueError):
            slant_m(-1, 110, 0)


class FieldTests(unittest.TestCase):
    """Synthetic field campaign: two distances, three rounds."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.schedule, self.sequence = [], 0

    def attempt(self, run_id, distance_m, error_mm, name='x', count=40, height_cm=110):
        """error_mm: what this placement adds to every range."""
        stem = f'T2_A1_{run_id}_deployment_{name}'
        reference = slant_m(distance_m * 100, height_cm, 0)
        lines = []
        for i in range(count):
            self.sequence += 1
            lines.append(json.dumps(packet({1: round(reference * 1000) + error_mm + (-2, 0, 2, 0)[i % 4]}, self.sequence,
                                           1000 + 200 * self.sequence)))
        (self.dir / f'{stem}.log').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        (self.dir / f'{stem}.json').write_text(json.dumps({'reference_m': reference, 'tag_id': 2, 'anchor_id': 1,
                                                           'valid_samples': count, 'unavailable_samples': 0}))
        (self.dir / f'{stem}.setup.json').write_text(json.dumps(
            {'run_id': run_id, 'name': stem, 'setup': 'deployment', 'horizontal_cm': distance_m * 100,
             'anchor_height_cm': height_cm, 'tag_height_cm': 0, 'reference_m': reference}), encoding='utf-8-sig')
        return stem

    def campaign(self, errors):
        """errors: one list of placement errors (mm) per round, one value per distance."""
        for number, round_errors in enumerate(errors, 1):
            for distance, error in zip((1, 2), round_errors):
                run_id = f'B_{len(self.schedule) + 1:03d}'
                self.schedule.append(dict(run_id=run_id, stage='B', repeat=number, planned_horizontal_m=distance, condition='open'))
                self.attempt(run_id, distance, error)

    def load(self, **options):
        sheet = self.dir / 'sheet.csv'
        with sheet.open('w', newline='') as output:
            writer = csv.DictWriter(output, fieldnames=list(self.schedule[0]))
            writer.writeheader()
            writer.writerows(self.schedule)
        return field.import_field(sheet, self.dir, ['B'], 1, 2, 1, **options)

    def test_constant_error_selects_offset_and_round_trips_through_the_manifest(self):
        self.campaign([(50, 52), (47, 49), (51, 48)])
        specs, _ = self.load()
        manifest = self.dir / 'field.csv'
        field.write_manifest(specs, manifest, ['test'])
        runs = training.select_runs(dataset.load_manifest(manifest), (1, 2, 1), 'B')
        self.assertAlmostEqual(runs[0].spec.reference_m, slant_m(100, 110, 0))
        document = training.train(runs, (1, 2, 1), model_dir=self.dir)
        self.assertEqual((document['method'], document['model_id']), ('offset', 'S1-T2-A1-deployment-v001'))
        self.assertAlmostEqual(document['coefficients']['bias_m'], 0.0495, delta=0.0006)
        folds = training.held_out(runs, (1, 2, 1))['offset']['folds']
        self.assertAlmostEqual(folds[1]['bias_m'], 0.04875, delta=0.0006)  # rounds 2 and 3 only

    def test_inconsistent_error_keeps_raw(self):
        self.campaign([(40, 38), (-41, -39), (2, -1)])
        document = training.train(self.load()[1], (1, 2, 1), model_dir=self.dir)
        self.assertEqual((document['method'], document['coefficients']), ('raw', {}))

    def test_every_placement_weighs_the_same(self):
        self.campaign([(10, 10), (10, 10), (10, 10)])
        self.attempt('B_001', 1, 70, count=400)  # ten times the packets of the others
        self.assertAlmostEqual(training.coefficients(self.load()[1], 'offset')['bias_m'], (5 * 0.010 + 0.070) / 6, delta=0.0006)

    def test_several_captures_need_a_choice_and_extras_are_listed(self):
        self.campaign([(10, 10), (10, 10)])
        second = self.attempt('B_002', 2, 30, name='retry')
        with self.assertRaisesRegex(ValueError, 'choose with --select B_002'):
            self.load()
        specs, runs = self.load(select={'B_002': second})
        self.assertEqual(len(runs), 4)
        extra = [s for s in specs if s.use == 'exclude']
        self.assertEqual([s.run_id for s in extra], ['B_002@deployment_x'])

    def test_disagreeing_report_and_repeated_packets_are_refused(self):
        self.campaign([(10, 10), (10, 10)])
        path = self.dir / 'T2_A1_B_001_deployment_x.json'
        report = json.loads(path.read_text())
        path.write_text(json.dumps(dict(report, valid_samples=39)))
        with self.assertRaisesRegex(ValueError, 'report counts differ'):
            self.load()
        path.write_text(json.dumps(report))
        for suffix in ('log', 'json'):  # the same physical measurement saved under another run
            (self.dir / f'T2_A1_B_003_deployment_x.{suffix}').write_bytes((self.dir / f'T2_A1_B_001_deployment_x.{suffix}').read_bytes())
        with self.assertRaisesRegex(ValueError, 'repeats a packet'):
            self.load()

    def test_revised_tag_height_changes_the_reference_only_in_the_manifest(self):
        self.campaign([(10, 10), (10, 10)])
        original = (self.dir / 'T2_A1_B_001_deployment_x.setup.json').read_bytes()
        specs, _ = self.load(tag_height_cm={'B': 4.0})
        self.assertAlmostEqual(specs[0].reference_m, slant_m(100, 110, 4))
        self.assertEqual((self.dir / 'T2_A1_B_001_deployment_x.setup.json').read_bytes(), original)


class RecordedCampaignTests(unittest.TestCase):
    """The stored T2-A1 results, recomputed from the local captures."""

    def setUp(self):
        self.specs = dataset.load_manifest(WORKSPACE / 'config' / 'calibration' / 'field_T2_A1.csv')
        if not all(s.path.is_file() for s in self.specs if s.use != 'exclude'):
            self.skipTest('Physical captures are local-only datasets; see README.md')

    def test_counts_and_held_out_result(self):
        stages = {stage: training.select_runs(self.specs, (1, 2, 1), stage) for stage in 'AB'}
        self.assertEqual({k: (len(v), sum(len(r.raw_values_m()) for r in v)) for k, v in stages.items()},
                         {'A': (12, 7159), 'B': (18, 10715)})
        report = training.held_out(stages['B'], (1, 2, 1))
        self.assertEqual({m: round(report[m]['overall']['rmse_mm'], 1) for m in training.CANDIDATES},
                         {'raw': 59.3, 'offset': 34.5, 'affine': 34.2})
        self.assertEqual(training.select_method(report)[0], 'offset')
        self.assertAlmostEqual(training.coefficients(stages['B'], 'offset')['bias_m'], BIAS_M, places=9)
        with self.assertRaisesRegex(ValueError, 'not marked for fitting'):
            training.train(stages['A'], (1, 2, 1))


def tearDownModule():
    _TMP.cleanup()


if __name__ == '__main__':
    unittest.main()
