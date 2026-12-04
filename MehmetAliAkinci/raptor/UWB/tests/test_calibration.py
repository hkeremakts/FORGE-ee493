"""Manifest, fitting, profiles and run-split evaluation."""
import json
from pathlib import Path
import tempfile
import unittest

from ranging import dataset, evaluation, fitting, profiles

WORKSPACE = Path(__file__).resolve().parents[1]
HEADER = ','.join(dataset.COLUMNS)


def write_capture(path, values_mm, start_sequence=1):
    with open(path, 'w', encoding='utf-8', newline='\n') as output:
        for index, value in enumerate(values_mm):
            sequence, timestamp = start_sequence + index, 1000 + 200 * index
            first = ({'anchor_id': 1, 'distance_mm': value, 'status': 'OK', 'timestamp_ms': timestamp - 10}
                     if value is not None else {'anchor_id': 1, 'distance_mm': None, 'status': 'TIMEOUT', 'timestamp_ms': None})
            ranges = [first] + [{'anchor_id': a, 'distance_mm': None, 'status': 'TIMEOUT', 'timestamp_ms': None} for a in (2, 3, 4)]
            output.write(json.dumps({'tag_id': 2, 'set_id': 1, 'sequence': sequence, 'timestamp_ms': timestamp,
                                     'ranges': ranges}) + '\n')


class SyntheticRuns:
    """Temporary manifest of synthetic captures with raw = 1.02 * ref - 0.01 m (+/- 2 mm)."""

    def __init__(self, rows):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        lines = [HEADER]
        for run_id, reference, condition, use in rows:
            raw = 1.02 * reference - 0.01
            write_capture(self.dir / f'{run_id}.jsonl', [round(raw * 1000) + d for d in (-2, 0, 2, 0) * 5])
            lines.append(f'{run_id},{(self.dir / (run_id + ".jsonl")).as_posix()},2,1,{reference},m,nominal,'
                         f'{condition},{use},s,unknown,unknown,')
        self.manifest = self.dir / 'runs.csv'
        self.manifest.write_text('\n'.join(lines) + '\n', encoding='utf-8')

    def data(self):
        return [dataset.RunData(run) for run in dataset.load_manifest(self.manifest) if run.use != 'exclude']

    def close(self):
        self.tmp.cleanup()


class ManifestTests(unittest.TestCase):
    def test_repository_manifest_loads(self):
        runs = {run.run_id: run for run in dataset.load_manifest()}
        self.assertFalse(runs['T2A1_2m_person'].fit_eligible)
        self.assertEqual(runs['T2A1_2m_person'].condition, 'human_obstruction')
        self.assertTrue(runs['T2A1_3m_los_repeat'].fit_eligible)
        self.assertFalse(runs['T2A1_0p5m_initial'].fit_eligible)
        self.assertIsNone(runs['T2A1_first_ranging'].reference_m)

    def test_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'runs.csv'
            path.write_text(HEADER + '\nr1,x.log,2,1,2,m,nominal,human_obstruction,los_calibration,,,,\n')
            with self.assertRaises(ValueError):
                dataset.load_manifest(path)
            path.write_text(HEADER + '\nr1,x.log,2,1,,m,nominal,open_view,los_calibration,,,,\n')
            with self.assertRaises(ValueError):
                dataset.load_manifest(path)
            path.write_text(HEADER + '\nr1,x.log,2,1,200,cm,measured,open_view,los_calibration,,,,\n'
                                     'r1,y.log,2,1,2,m,nominal,open_view,los_calibration,,,,\n')
            with self.assertRaises(ValueError):
                dataset.load_manifest(path)
            path.write_text(HEADER + '\nr1,x.log,2,1,200,cm,measured,open_view,los_calibration,,,,\n')
            self.assertAlmostEqual(dataset.load_manifest(path)[0].reference_m, 2.0)

    def test_append_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / 'runs.csv'
            manifest.write_text(HEADER + '\n', encoding='utf-8')
            spec = dataset.RunSpec('new', 'a.log', 2, 1, 2.0, 'measured', 'open_view', 'los_calibration',
                                   reference_text='2.0', units='m')
            dataset.append_run(spec, manifest)
            self.assertEqual(dataset.load_manifest(manifest)[0].run_id, 'new')
            with self.assertRaises(ValueError):
                dataset.append_run(spec, manifest)


class FittingTests(unittest.TestCase):
    def test_offset_is_unweighted_mean_of_runs(self):
        points = [dict(run_id='a', reference_m=1.0, reference_type='nominal', n_ok=10, mean_raw_m=1.02, mean_error_m=0.02),
                  dict(run_id='b', reference_m=2.0, reference_type='nominal', n_ok=1000, mean_raw_m=2.06, mean_error_m=0.06)]
        fit = fitting.fit_offset(points)
        self.assertAlmostEqual(fit['bias_m'], 0.04)
        self.assertEqual(fit['n_runs'], 2)

    def test_affine_recovers_model_and_rejects_bad_fits(self):
        runs = SyntheticRuns([('r1', 1.0, 'open_view', 'los_calibration'), ('r2', 2.0, 'open_view', 'los_calibration'),
                              ('r3', 3.0, 'open_view', 'los_calibration')])
        try:
            doc = fitting.fit_profile(runs.data(), 1)
            affine = doc['pairs'][0]['affine']
            self.assertEqual(affine['status'], 'ok')
            self.assertAlmostEqual(affine['scale'], 1.02, places=3)
            self.assertAlmostEqual(affine['offset_m'], -0.01, places=3)
            self.assertEqual(doc['pairs'][0]['fitted_interval_m'], [1.0, 3.0])
        finally:
            runs.close()
        one = [dict(run_id='a', reference_m=2.0, reference_type='nominal', n_ok=5, mean_raw_m=2.02, mean_error_m=0.02)] * 2
        self.assertTrue(fitting.fit_affine(one)['status'].startswith('rejected: underdetermined'))
        steep = [dict(run_id='a', reference_m=1.0, mean_raw_m=1.0), dict(run_id='b', reference_m=2.0, mean_raw_m=2.5)]
        self.assertIn('outside', fitting.fit_affine(steep)['status'])

    def test_obstruction_runs_never_fitted(self):
        runs = SyntheticRuns([('los1', 1.0, 'open_view', 'los_calibration'),
                              ('los2', 2.0, 'open_view', 'los_calibration'),
                              ('person', 2.0, 'human_obstruction', 'robustness')])
        try:
            doc = fitting.fit_profile(runs.data(), 1)
            self.assertEqual(doc['pairs'][0]['source_runs'], ['los1', 'los2'])
            records = evaluation.cross_validate(runs.data(), ['raw', 'offset', 'affine'])
            for record in records:
                if record['trained_on']:
                    self.assertNotIn('person', record['trained_on'])
                if record['scheme'] in ('loro', 'lodo'):
                    self.assertNotIn(record['run_id'], record['trained_on'])
            self.assertEqual({r['scheme'] for r in records if r['run_id'] == 'person'}, {'exploratory'})
        finally:
            runs.close()

    def test_held_out_affine_on_exact_synthetic_model(self):
        runs = SyntheticRuns([(f'r{i}', ref, 'open_view', 'los_calibration') for i, ref in enumerate((1.0, 2.0, 3.0, 4.0))])
        try:
            records = evaluation.cross_validate(runs.data(), ['raw', 'affine'])
            lodo = [r for r in records if r['scheme'] == 'lodo' and r['method'] == 'affine']
            self.assertEqual(len(lodo), 4)
            for record in lodo:
                self.assertLess(abs(record['bias_mm']), 1.0)
            raw = [r for r in records if r['method'] == 'raw']
            self.assertTrue(all(r['scheme'] == 'no-fit' for r in raw))
            decision = evaluation.benefit_decision(evaluation.summarize(records))
            self.assertTrue(decision['affine']['benefit_demonstrated'])
        finally:
            runs.close()


class ProfileTests(unittest.TestCase):
    def test_save_never_overwrites_and_versions_increment(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = {'schema': profiles.SCHEMA, 'profile_id': 'x-v001', 'version': 1, 'units': 'm', 'pairs': []}
            path = Path(tmp) / 'profile_v001.json'
            profiles.save_profile(doc, path)
            with self.assertRaises(FileExistsError):
                profiles.save_profile(doc, path)
            self.assertEqual(profiles.next_version(tmp), 2)

    def test_invalid_profiles(self):
        base = {'schema': profiles.SCHEMA, 'profile_id': 'x', 'version': 1, 'units': 'm'}
        with self.assertRaises(ValueError):
            profiles.validate(dict(base, units='mm', pairs=[]))
        with self.assertRaises(ValueError):
            profiles.validate(dict(base, pairs=[{'tag_id': 2, 'anchor_id': 1, 'affine': {'status': 'ok', 'scale': -1, 'offset_m': 0}}]))

    def test_repository_profile_and_selection(self):
        path = WORKSPACE / 'config' / 'calibration' / 'profiles' / 'profile_v001.json'
        profile = profiles.load_profile(path)
        self.assertEqual(profile.status, 'provisional')
        self.assertIsNotNone(profile.model('offset', 2, 1))
        self.assertIsNone(profile.model('offset', 2, 3))  # A2-A4 have no calibration data
        with tempfile.TemporaryDirectory() as tmp:
            pointer = Path(tmp) / 'ACTIVE_PROFILE'
            original = profiles.ACTIVE_POINTER
            profiles.ACTIVE_POINTER = pointer
            try:
                profiles.set_active(path)
                self.assertEqual(profiles.resolve_profile_path('active').resolve(), path.resolve())
                profiles.set_active(None)
                self.assertIsNone(profiles.resolve_profile_path('active'))
            finally:
                profiles.ACTIVE_POINTER = original


class MetricTests(unittest.TestCase):
    def test_metrics(self):
        metrics = evaluation.error_metrics([0.01, -0.02, 0.03, 0.04], 5)
        self.assertEqual(metrics['n_valid'], 4)
        self.assertEqual(metrics['valid_rate'], 0.8)
        self.assertAlmostEqual(metrics['bias_mm'], 15.0)
        self.assertAlmostEqual(metrics['mae_mm'], 25.0)
        self.assertAlmostEqual(metrics['p95_abs_mm'], 40.0)
        self.assertEqual((metrics['min_error_mm'], metrics['max_error_mm']), (-20.0, 40.0))
        self.assertEqual(evaluation.p95_nearest_rank(list(range(1, 101))), 95)

    def test_recorded_two_metre_statistics(self):
        runs = {run.run_id: run for run in dataset.load_manifest()}
        expected = {'T2A1_2m_los_before': (19.84, 44.32), 'T2A1_2m_los_after': (-19.6, 31.89),
                    'T2A1_3m_sweep': (81.31, 82.8), 'T2A1_3m_los_repeat': (80.99, 83.6),
                    'T2A1_2m_person': (57.8, 213.2)}
        if not all(runs[run_id].path.is_file() for run_id in expected):
            self.skipTest('Physical range captures are local-only datasets; see README.md')
        for run_id, (bias, rmse) in expected.items():
            record = evaluation.evaluate_run(dataset.RunData(runs[run_id]), 'raw')
            self.assertAlmostEqual(record['bias_mm'], bias, places=1, msg=run_id)
            self.assertAlmostEqual(record['rmse_mm'], rmse, places=1, msg=run_id)
            self.assertEqual(record['n_valid'], 300)


if __name__ == '__main__':
    unittest.main()
