"""Range and solver selections reach the normal CLI paths (replay, compare, live, calib)."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import uwb_cli

WORKSPACE = Path(__file__).resolve().parents[1]
CONFIG = WORKSPACE / 'config' / 'arena_example.yaml'
PROFILE = WORKSPACE / 'config' / 'calibration' / 'profiles' / 'profile_v001.json'
CAPTURE_2M = WORKSPACE / 'tests' / 'uwb_single_distance' / 'T2_A1_02m_LOS_before_20261203_220527.log'


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = uwb_cli.main(argv)
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.capture = cls.dir / 'synthetic.jsonl'
        cls.truth = cls.dir / 'synthetic_truth.jsonl'
        code, _, _ = run(['simulate', 'capture', '--config', str(CONFIG), '--out', str(cls.capture),
                          '--truth', str(cls.truth), '--packets', '20', '--drop', '4:0.3', '--seed', '5'])
        assert code == 0

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def records(self, path):
        return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines()]

    def test_replay_selection_reaches_records(self):
        for method in ('raw', 'median', 'offset', 'affine', 'offset+median'):
            for solver in ('linear', 'nls', 'robust'):
                out = self.dir / f'replay_{method.replace("+", "_")}_{solver}.jsonl'
                code, _, err = run(['localize', 'replay', str(self.capture), '--config', str(CONFIG), '--range', method,
                                    '--solver', solver, '--profile', str(PROFILE), '--format', 'none', '--out', str(out)])
                self.assertEqual(code, 0, err)
                records = self.records(out)
                self.assertEqual(len(records), 20)
                self.assertEqual({r['range_method'] for r in records}, {method})
                self.assertEqual({r['solver'] for r in records}, {solver})
                expected_profile = None if method in ('raw', 'median') else 'uwb-range-cal-v001'
                self.assertEqual({r['calibration_profile'] for r in records}, {expected_profile})
                summary = json.loads(err)
                self.assertEqual(summary['range']['method'], method)

    def test_raw_is_config_default_and_profile_none_works(self):
        out = self.dir / 'default.jsonl'
        code, _, err = run(['localize', 'replay', str(self.capture), '--config', str(CONFIG), '--profile', 'none',
                            '--format', 'none', '--out', str(out)])
        self.assertEqual(code, 0, err)
        records = self.records(out)
        self.assertEqual({(r['range_method'], r['solver']) for r in records}, {('raw', 'nls')})
        code, _, err = run(['localize', 'replay', str(self.capture), '--config', str(CONFIG), '--range', 'offset',
                            '--profile', 'none', '--format', 'none'])
        self.assertEqual(code, 1)
        self.assertIn('needs a calibration profile', err)

    def test_compare_with_truth(self):
        code, out, err = run(['localize', 'compare', str(self.capture), '--config', str(CONFIG), '--truth', str(self.truth)])
        self.assertEqual(code, 0, err)
        for solver in ('linear', 'nls', 'robust'):
            self.assertIn(solver, out)
        self.assertIn('rmse', out)

    def test_live_path_with_fake_serial(self):
        lines = [line + b'\n' for line in self.capture.read_bytes().splitlines()]

        class FakeLink:
            def __init__(self, port, baud=115200):
                self.port, self.connection, self.overflow, self.sent = port, None, 0, False

            def open(self):
                self.connection = object()

            def read(self):
                if self.sent:
                    raise KeyboardInterrupt
                self.sent = True
                return b''.join(lines), lines

            def close(self):
                self.connection = None

        out, raw = self.dir / 'live.jsonl', self.dir / 'live_raw.log'
        with mock.patch('communication.serial_link.SerialLink', FakeLink):
            code, _, err = run(['localize', 'live', '--port', 'FAKE', '--config', str(CONFIG), '--range', 'median',
                                '--solver', 'robust', '--format', 'none', '--out', str(out), '--record-raw', str(raw)])
        self.assertEqual(code, 0, err)
        records = self.records(out)
        self.assertEqual(len(records), 20)
        self.assertEqual({(r['source'], r['range_method'], r['solver']) for r in records}, {('serial', 'median', 'robust')})
        self.assertTrue(all(r['host_time_utc'] for r in records))
        self.assertEqual(raw.read_bytes(), b''.join(lines))

    def test_replay_of_recorded_live_session_matches_live_output(self):
        """Physical Pi live run (T2 serial, only A1 powered) replayed offline through the same engine."""
        smoke = WORKSPACE / 'tests' / 'uwb_live_smoke'
        if not all((smoke / name).is_file() for name in (
                'T2_live_20261203_raw_serial.log', 'T2_live_20261203_raw_nls_fixes.jsonl')):
            self.skipTest('Physical smoke captures are local-only datasets; see README.md')
        out = self.dir / 'replay_of_live.jsonl'
        code, _, err = run(['localize', 'replay', str(smoke / 'T2_live_20261203_raw_serial.log'), '--config', str(CONFIG),
                            '--range', 'raw', '--solver', 'nls', '--format', 'none', '--out', str(out)])
        self.assertEqual(code, 0, err)
        ignore = {'source', 'host_time_utc', 'solve_ms', 'config_version'}
        live = [{k: v for k, v in r.items() if k not in ignore} for r in self.records(smoke / 'T2_live_20261203_raw_nls_fixes.jsonl')]
        replay = [{k: v for k, v in r.items() if k not in ignore} for r in self.records(out)]
        self.assertEqual(len(live), 100)
        self.assertEqual(live, replay)
        self.assertEqual({r['fix_status'] for r in replay}, {'NO_FIX'})

    def test_closed_stdout_does_not_trigger_serial_reconnect(self):
        line = self.capture.read_bytes().splitlines()[0] + b'\n'
        opens = []

        class FakeLink:
            def __init__(self, port, baud=115200):
                self.connection, self.overflow = None, 0

            def open(self):
                opens.append(1)
                self.connection = object()

            def read(self):
                return line, [line]

            def close(self):
                self.connection = None

        class ClosedStdout(io.StringIO):
            def write(self, text):
                raise BrokenPipeError(32, 'Broken pipe')

        args = uwb_cli.build_parser().parse_args(['localize', 'live', '--port', 'FAKE', '--config', str(CONFIG),
                                                  '--format', 'jsonl', '--seconds', '5'])
        with mock.patch('communication.serial_link.SerialLink', FakeLink), \
                contextlib.redirect_stdout(ClosedStdout()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(BrokenPipeError):
                uwb_cli.cmd_localize_live(args)
        self.assertEqual(len(opens), 1)

    def test_ranges_evaluate_on_recorded_capture(self):
        if not CAPTURE_2M.is_file():
            self.skipTest('Physical range capture is a local-only dataset; see README.md')
        out = self.dir / 'eval.json'
        code, text, err = run(['ranges', 'evaluate', str(CAPTURE_2M), '--reference', '200', '--units', 'cm',
                               '--profile', str(PROFILE), '--json', str(out)])
        self.assertEqual(code, 0, err)
        results = {r['method']: r for r in json.loads(out.read_text())['results']}
        self.assertEqual(set(results), {'raw', 'median', 'offset', 'affine', 'offset+median', 'affine+median'})
        self.assertAlmostEqual(results['raw']['bias_mm'], 19.84, places=1)
        self.assertIn('training', results['offset']['label'])  # this run is a v001 source run

    def test_fit_compare_and_select_into_temporary_locations(self):
        from ranging import dataset
        if not all(run.path.is_file() for run in dataset.load_manifest() if run.use != 'exclude'):
            self.skipTest('Physical calibration captures are local-only datasets; see README.md')
        profile_dir = self.dir / 'profiles'
        code, out, err = run(['calib', 'fit', '--profile-dir', str(profile_dir)])
        self.assertEqual(code, 0, err)
        new = profile_dir / 'profile_v001.json'
        self.assertTrue(new.is_file())
        code, out, err = run(['calib', 'compare', str(PROFILE), str(new)])
        self.assertEqual(code, 0, err)
        self.assertIn('T2A1_2m_person', out)
        from ranging import profiles
        with mock.patch.object(profiles, 'ACTIVE_POINTER', self.dir / 'ACTIVE_PROFILE'):
            self.assertEqual(run(['calib', 'select', str(new)])[0], 0)
            self.assertEqual(profiles.resolve_profile_path('active').resolve(), new.resolve())
            self.assertEqual(run(['calib', 'select', 'none'])[0], 0)

    def test_subprocess_entry_point(self):
        result = subprocess.run([sys.executable, str(WORKSPACE / 'uwb_cli.py'), 'localize', 'replay', str(self.capture),
                                 '--config', str(CONFIG), '--solver', 'linear', '--format', 'jsonl'],
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        first = json.loads(result.stdout.splitlines()[0])
        self.assertEqual(first['solver'], 'linear')


if __name__ == '__main__':
    unittest.main()
