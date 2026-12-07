"""Live map: arena checks, state messages, synthetic runs, server, recording and replay.

Synthetic positions test the software. They say nothing about physical accuracy.
"""
import contextlib
import copy
import hashlib
import http.client
import io
import json
import math
from pathlib import Path
import re
import signal
import tempfile
import time
import unittest
from unittest import mock

from communication.capture import CaptureStats
from livemap.app import DEMO_CONFIG, LiveMap, prepare
from livemap.check import check_arena
from livemap.editor import form_values, marker_of
from livemap.server import PAGE, MapServer
from livemap.session import open_session
from livemap.sources import ReplaySource, SyntheticSource
from livemap.state import SCHEMA, arena_message, pose_message
from livemap.uwb import UwbEstimator
from localization.coordinate_system import load_config, parse_config
from localization.simulation import make_packet
import uwb_cli

# The shape of config/arena_live.yaml, with A2-A4 filled in. Negative coordinates on purpose.
ARENA = {'coordinate_system': {'units': 'cm', 'origin': [-300, -400], 'width': 600, 'height': 900},
         'tag_id': 2, 'set_id': 1, 'tag_z': 5,
         'anchors': {1: {'x': 30, 'y': -86, 'z': 110}, 2: {'x': 280, 'y': 240, 'z': 120},
                     3: {'x': -80, 'y': 470, 'z': 100}, 4: {'x': -280, 'y': 20, 'z': 115}},
         'processing': {'calibration_profile': 'config/calibration/profiles/deployment.yaml'}}
TODO = {'x': 'TODO', 'y': 'TODO', 'z': 'TODO'}


def arena(**anchors):
    """ARENA with changed anchors: A2={...} replaces or extends, A2=None removes, A2=TODO marks as unmeasured."""
    document = copy.deepcopy(ARENA)
    for key, spec in anchors.items():
        number = int(key[1:])
        if spec is None:
            del document['anchors'][number]
        else:
            document['anchors'][number] = dict(document['anchors'][number], **spec)
    return parse_config(document)


def no_sleep(_):
    pass


class SetupFormTests(unittest.TestCase):
    """The arena values typed on the page."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'arena_live.yaml'
        self.path.write_text(json.dumps(ARENA), encoding='utf-8')
        self.original = self.path.read_bytes()
        self.app = prepare(self.path, 'live')

    def apply(self, form):
        with contextlib.redirect_stdout(io.StringIO()):
            return self.app.set_arena(form)

    def test_save_changes_the_file_and_the_position_solver(self):
        form = self.app.form()
        self.assertEqual(form['anchors']['1'], {'x': 30, 'y': -86, 'z': 110})
        form['anchors']['1'] = {'x': -250.5, 'y': -300, 'z': 95}
        form['tag_z'], form['x_min'] = 12, -350
        self.assertTrue(self.apply(form)['saved'])
        saved = load_config(self.path)
        self.assertEqual(form_values(saved), form)
        self.assertEqual(saved.calibration_profile, ARENA['processing']['calibration_profile'])
        pose = self.app.handle(make_packet(saved, -1.0, 2.0, 1, 1000), None)['pose']
        self.assertLess(math.hypot(pose['x'] + 1.0, pose['y'] - 2.0), 0.005)
        self.assertEqual(marker_of(self.path).read_text().strip(), hashlib.sha256(self.original).hexdigest())
        self.apply(form)  # a second save keeps the hash of the PC's version
        self.assertEqual(marker_of(self.path).read_text().strip(), hashlib.sha256(self.original).hexdigest())

    def test_empty_anchor_is_todo(self):
        form = self.app.form()
        form['anchors']['4'] = {'x': None, 'y': None, 'z': None}
        self.apply(form)
        self.assertEqual(load_config(self.path).unmeasured, (4,))
        self.assertIsNone(self.app.form()['anchors']['4'])

    def test_bad_values_change_nothing(self):
        for change, message in (({'x_max': -400}, 'larger than'), ({'tag_z': 'high'}, 'tag height'),
                                ({'tag_z': float('nan')}, 'tag height')):
            with self.assertRaisesRegex(ValueError, message):
                self.apply(dict(self.app.form(), **change))
        for anchor, message in (({'x': 1, 'y': None, 'z': 1}, 'all three'), ({'x': 900, 'y': 0, 'z': 100}, 'outside'),
                                ({'x': 280, 'y': 240, 'z': 100}, 'same place')):
            form = self.app.form()
            form['anchors']['1'] = anchor
            with self.assertRaisesRegex(ValueError, message):
                self.apply(form)
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertFalse(marker_of(self.path).exists())

    def test_demo_does_not_write(self):
        before = Path(DEMO_CONFIG).read_bytes()
        app = prepare(DEMO_CONFIG, 'demo')
        form = app.form()
        form['tag_z'] += 1
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(app.set_arena(form)['saved'])
        self.assertEqual((Path(DEMO_CONFIG).read_bytes(), app.form()), (before, form))

    def test_over_http(self):
        server = MapServer(('127.0.0.1', 0), self.app)
        server.start()
        self.addCleanup(server.stop)

        def request(method, path, body=None, kind='application/json'):
            connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)
            self.addCleanup(connection.close)
            connection.request(method, path, body, {'Content-Type': kind} if body else {})
            reply = connection.getresponse()
            return reply.status, json.loads(reply.read())

        client = self.app.hub.subscribe()
        status, form = request('GET', '/arena-form')
        self.assertEqual(status, 200)
        form['tag_z'] = 20
        self.assertEqual(request('POST', '/arena', json.dumps(form), 'text/plain')[0], 404)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(request('POST', '/arena', json.dumps(form))[0], 200)
        self.assertEqual((client.get_nowait()['type'], load_config(self.path).tag_z), ('arena', 0.2))
        self.assertEqual(request('POST', '/arena', '{}')[0], 400)


class ArenaCheckTests(unittest.TestCase):
    def errors(self, **anchors):
        return ' '.join(check_arena(arena(**anchors))[0])

    def warnings(self, **anchors):
        errors, warnings = check_arena(arena(**anchors))
        self.assertEqual(errors, [])
        return ' '.join(warnings)

    def test_good_arena_is_silent(self):
        self.assertEqual(check_arena(arena()), ([], []))
        self.assertEqual(check_arena(load_config(DEMO_CONFIG), 'demo'), ([], []))

    def test_missing_anchor(self):
        self.assertIn('A3 is missing', self.errors(A3=None))

    def test_anchor_outside_the_arena(self):
        text = self.errors(A2={'x': 301})
        self.assertIn('A2 at x = 301, y = 240 cm is outside the arena (x -300 to 300, y -400 to 500)', text)
        self.assertEqual(self.errors(A2={'x': 300, 'y': -400}), '')  # the edge itself is fine

    def test_duplicate_positions(self):
        self.assertIn('A1 and A4 are at the same place', self.errors(A4={'x': 30, 'y': -86}))

    def test_nearly_collinear_anchors(self):
        text = self.errors(A1={'x': -250, 'y': -86}, A2={'x': -50, 'y': -85}, A3={'x': 100, 'y': -86}, A4={'x': 280, 'y': -87})
        self.assertIn('almost on one straight line', text)
        text = self.warnings(A1={'x': -250, 'y': -86}, A2={'x': -50, 'y': -50}, A3={'x': 100, 'y': -50}, A4={'x': 280, 'y': -86})
        self.assertIn('close to one straight line', text)

    def test_three_of_four_collinear(self):
        # A1 lies almost between A2 and A4: fine until A3 times out.
        self.assertIn('Without A3', self.warnings(A2={'x': 270, 'y': 300}, A4={'x': -210, 'y': -470 + 80}))

    def test_unmeasured_anchors_warn_until_replaced(self):
        config = arena(A2=TODO, A3={'z': 'todo'}, A4=TODO)
        self.assertEqual((config.unmeasured, list(config.anchors)), ((2, 3, 4), [1]))
        text = self.warnings(A2=TODO, A3={'z': 'todo'}, A4=TODO)
        self.assertIn('A2, A3, A4: position is still TODO', text)
        self.assertIn('NO FIX', text)
        text = self.warnings(A4=TODO)
        self.assertIn('A4: position is still TODO', text)
        self.assertNotIn('NO FIX', text)

    def test_missing_height(self):
        document = copy.deepcopy(ARENA)
        del document['anchors'][2]['z']
        self.assertIn('A2: height z is missing', ' '.join(check_arena(parse_config(document))[1]))

    def test_demo_positions_are_refused_live(self):
        with self.assertRaisesRegex(ValueError, 'invented anchor positions'):
            prepare(DEMO_CONFIG, 'live')

    def load(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'a.yaml'
            path.write_text(text, encoding='utf-8')
            return load_config(path)

    def test_typing_mistakes(self):
        head = 'coordinate_system: {units: cm, width: 600, height: 900}\ntag_id: 2\nset_id: 1\nanchors:\n'
        for line, message in (('  1: {x: 30,5, y: 2}', 'unknown field 5'), ('  1: {x: "30,5", y: 2}', 'decimals with a dot'),
                              ('  1: {y: 2}', 'anchor 1 x must be a number, got None'),
                              ('  1: {x: 1, y: 2}\n  1: {x: 3, y: 4}', '1 is given twice'),
                              ('  1: {x: 1, y: 2', 'not valid YAML'), ('  7: {x: 1, y: 2}', 'not part of set 1')):
            with self.assertRaisesRegex(ValueError, message):
                self.load(head + line + '\n')
        with self.assertRaisesRegex(ValueError, 'must be a mapping'):
            self.load('coordinate_system: [1]\n')


class StateMessageTests(unittest.TestCase):
    def message(self, config=None, method='raw', x=-1.2, y=-0.9, **options):
        config = config or arena()
        estimator = UwbEstimator(config, method)
        record = estimator.process(make_packet(config, x, y, 7, 9000, **options), 'serial', '2026-12-08T10:00:00.000+00:00')
        return json.loads(json.dumps(estimator.message(record, 12.5)))

    def test_fix(self):
        m = self.message()
        self.assertEqual({k: m[k] for k in ('schema', 'type', 'source', 't', 'time_utc', 'status', 'in_bounds')},
                         {'schema': SCHEMA, 'type': 'pose', 'source': 'uwb', 't': 12.5, 'status': 'FIX', 'in_bounds': True,
                          'time_utc': '2026-12-08T10:00:00.000+00:00'})
        self.assertAlmostEqual(m['pose']['x'], -1.2, delta=0.002)  # metres, although the arena file is in cm
        self.assertAlmostEqual(m['pose']['y'], -0.9, delta=0.002)
        self.assertIsNone(m['pose']['heading'])
        a1 = m['details']['anchors']['1']
        self.assertAlmostEqual(a1['raw'], math.dist((-1.2, -0.9, 0.05), (0.30, -0.86, 1.10)), delta=0.001)
        self.assertAlmostEqual(a1['floor_radius'], math.dist((-1.2, -0.9), (0.30, -0.86)), delta=0.002)
        self.assertEqual((a1['used'], a1['status'], a1['calibration']), (a1['raw'], 'OK', None))

    def test_no_fix_has_no_position(self):
        m = self.message(drop={2: 1.0, 3: 1.0, 4: 1.0})
        self.assertEqual((m['status'], m['pose'], m['reason']), ('NO_FIX', None, 'fewer_than_3_usable_anchors (1)'))
        self.assertEqual([m['details']['anchors']['2'][k] for k in ('status', 'raw', 'used', 'floor_radius')],
                         ['TIMEOUT', None, None, None])
        self.assertIsNotNone(m['details']['anchors']['1']['floor_radius'])  # still worth a circle

    def test_outside_the_arena_is_not_clamped(self):
        m = self.message(x=4.0, y=6.0)
        self.assertEqual(m['in_bounds'], False)
        self.assertAlmostEqual(m['pose']['x'], 4.0, delta=0.005)
        self.assertAlmostEqual(m['pose']['y'], 6.0, delta=0.005)

    def test_shows_which_anchors_are_corrected(self):
        anchors = self.message(method='calibrated')['details']['anchors']
        self.assertEqual({k: a['calibration'] for k, a in anchors.items()},
                         {'1': 'applied', '2': 'raw_no_model', '3': 'raw_no_model', '4': 'raw_no_model'})
        self.assertLess(anchors['1']['used'], anchors['1']['raw'])
        self.assertEqual(anchors['2']['used'], anchors['2']['raw'])

    def test_unmeasured_anchor_shows_its_range_but_is_never_used(self):
        packet = make_packet(arena(), -1.2, -0.9, 7, 9000)
        config = arena(A4=TODO)
        estimator = UwbEstimator(config)
        m = estimator.message(estimator.process(packet, 'serial'), 0.0)
        a4 = m['details']['anchors']['4']
        self.assertEqual((a4['status'], a4['used'], a4['excluded']), ('OK', None, 'position_not_measured'))
        self.assertIsNotNone(a4['raw'])
        self.assertEqual(m['status'], 'DEGRADED')
        self.assertEqual(arena_message(config, 's', 'live', 1.0)['anchors'][3],
                         {'id': 4, 'state': 'todo', 'x': None, 'y': None, 'z': None})

    def test_contract_for_future_sources(self):
        m = pose_message('fused', 1.0, 'FIX', x=0.0, y=0.0, heading=1.57)
        self.assertEqual(m['pose'], {'x': 0.0, 'y': 0.0, 'heading': 1.57})
        for bad in (dict(status='NO_FIX', x=1.0, y=1.0), dict(status='FIX'), dict(status='GOOD', x=1.0, y=1.0)):
            with self.assertRaises(ValueError):
                pose_message('fused', 1.0, **bad)


class SyntheticRunTests(unittest.TestCase):
    def run_source(self, **options):
        config = arena()
        app = LiveMap(UwbEstimator(config), 'demo')
        source = SyntheticSource(config, sleep=no_sleep, **options)
        return source, [app.handle(*item) for item in source.packets()], app

    def test_known_positions_are_recovered_in_every_quadrant(self):
        source, messages, app = self.run_source(noise_m=0.0, count=200)
        quadrants = set()
        for m in messages:
            x, y = source.truth[m['details']['sequence']]
            self.assertEqual(m['status'], 'FIX')
            self.assertAlmostEqual(m['pose']['x'], x, delta=0.005)
            self.assertAlmostEqual(m['pose']['y'], y, delta=0.005)
            quadrants.add((x < 0, y < 0))
        self.assertEqual((len(messages), len(quadrants)), (200, 4))
        self.assertEqual(app.fixes, {'FIX': 200})

    def test_noisy_run_stays_close(self):
        source, messages, _ = self.run_source(noise_m=0.02, count=400)
        errors = [math.dist((m['pose']['x'], m['pose']['y']), source.truth[m['details']['sequence']]) for m in messages]
        self.assertLess(math.sqrt(sum(e * e for e in errors) / len(errors)), 0.08)

    def test_faults(self):
        source, messages, _ = self.run_source(noise_m=0.0, count=300, faults=True)
        self.assertEqual(len(messages), 270)  # six silent seconds
        self.assertEqual({m['status'] for m in messages}, {'FIX', 'DEGRADED', 'NO_FIX'})
        for m in messages:
            self.assertEqual(m['pose'] is None, m['status'] == 'NO_FIX')
        outside = [m for m in messages if m['in_bounds'] is False]
        self.assertEqual(len(outside), 30)
        self.assertTrue(all(abs(m['pose']['x'] - 3.6) < 0.02 for m in outside))


class AppTests(unittest.TestCase):
    def test_rate_drops_to_zero_when_packets_stop(self):
        app = LiveMap(UwbEstimator(arena()), 'live')
        self.assertEqual(app.status()['link'], 'waiting')
        clock = [0.0]
        app.now = lambda: clock[0]
        for i in range(20):
            clock[0] = i * 0.2
            app.handle(make_packet(app.estimator.config, 0, 0, i, 1000 + 200 * i), None)
        self.assertEqual((app.status()['sources']['uwb']['rate_hz'], app.status()['link']), (5.0, 'up'))
        clock[0] += 3.0
        self.assertEqual(app.rate(), 0.0)
        self.assertIn('STALE: no data for 3 s', app.report())
        app.link_down('port is gone')
        self.assertEqual((app.status()['link'], app.status()['link_text']), ('down', 'port is gone'))

    def test_impossible_heights_are_explained(self):
        app = LiveMap(UwbEstimator(arena()), 'live')
        packet = make_packet(app.estimator.config, 0, 0, 1, 1000)
        packet['ranges'][0]['distance_mm'] = 920  # A1 is 1.05 m above the tag
        for i in range(25):
            self.assertEqual(app.status()['warnings'], [])
            app.handle(dict(packet, sequence=i), None)
        warning, = app.status()['warnings']
        self.assertIn('The range of A1 is shorter than its height above the tag (1.05 m)', warning)
        self.assertIn(warning, app.report())

    def test_other_tag_is_explained(self):
        app = LiveMap(UwbEstimator(arena()), 'live')
        self.assertIsNone(app.handle(dict(make_packet(app.estimator.config, 0, 0, 1, 1000), tag_id=3), None))
        self.assertIn('Ignoring packets from T3', app.status()['warnings'][0])
        self.assertIsNone(app.status()['sources']['uwb']['last_t'])


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.app = LiveMap(UwbEstimator(arena(A4=TODO)), 'demo', ['a warning'])
        self.server = MapServer(('127.0.0.1', 0), self.app)
        self.server.start()
        self.addCleanup(self.server.stop)

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        self.addCleanup(connection.close)
        connection.request(method, path, body, headers or {})
        return connection.getresponse()

    def test_page_needs_nothing_else(self):
        response = self.request('GET', '/')
        self.assertEqual((response.status, response.read()), (200, PAGE.read_bytes()))
        page = PAGE.read_text(encoding='utf-8').replace('http://www.w3.org/2000/svg', '')
        self.assertEqual(re.findall(r'https?://|\bsrc=|@import|url\(', page), [])
        self.assertEqual(self.request('GET', '/../uwb_cli.py').status, 404)

    def test_stream(self):
        self.app.handle(make_packet(self.app.estimator.config, -1, -1, 1, 1000), None)  # before the browser connects
        response = self.request('GET', '/events')
        self.assertEqual(response.headers['Content-Type'], 'text/event-stream')
        messages = []

        def read():
            while True:
                line = response.readline()
                if line.startswith(b'data: '):
                    return json.loads(line[6:])
        for _ in range(3):
            messages.append(read())
        self.assertEqual([m['type'] for m in messages], ['arena', 'status', 'pose'])
        self.assertEqual((messages[0]['x_min'], messages[0]['y_max'], messages[1]['warnings']), (-3.0, 5.0, ['a warning']))
        self.app.handle(make_packet(self.app.estimator.config, 1, 1, 2, 1200), None)
        while (m := read())['type'] != 'pose':
            pass
        self.assertEqual(m['details']['sequence'], 2)
        state = json.loads(self.request('GET', '/state').read())
        self.assertEqual((state['arena']['type'], state['poses'][0]['details']['sequence']), ('arena', 2))

    def test_range_switch(self):
        good = {'Content-Type': 'application/json'}
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.request('POST', '/range', '{"method": "calibrated"}', good).status, 200)
        self.assertEqual(self.app.status()['range_method'], 'calibrated')
        for body, headers, status in (('{"method": "raw"}', {}, 404), ('{"method": "raw"}', {'Content-Type': 'text/plain'}, 404),
                                      ('{"method": "median"}', good, 400), ('[]', good, 400), ('nonsense', good, 400)):
            self.assertEqual(self.request('POST', '/range', body, headers).status, status)
        self.assertEqual(self.app.status()['range_method'], 'calibrated')

    def test_stalled_browser_does_not_block(self):
        client = self.app.hub.subscribe()
        for i in range(200):
            self.app.handle(make_packet(self.app.estimator.config, 0, 0, i, 1000 + 200 * i), None)
        received = [client.get_nowait()['details']['sequence'] for _ in range(client.qsize())]
        self.assertEqual(received, list(range(150, 200)))


class SessionTests(unittest.TestCase):
    def setUp(self):
        for name in ('SIGTERM', 'SIGHUP'):  # the map installs handlers
            if hasattr(signal, name):
                self.addCleanup(signal.signal, getattr(signal, name), signal.getsignal(getattr(signal, name)))

    def test_live_session_is_saved_and_replays_identically(self):
        config = arena()
        source = SyntheticSource(config, noise_m=0.02, count=10, sleep=no_sleep)
        lines = [json.dumps(p).encode() + b'\n' for p, _ in source.packets()]

        class FakeLink:
            """Delivers the packets, then fails like an unplugged cable."""
            def __init__(self, port, baud=115200):
                self.connection, self.overflow, self.sent = None, 0, False

            def open(self):
                self.connection = object()

            def read(self):
                if self.sent:
                    raise OSError('unplugged')
                self.sent = True
                return b''.join(lines), lines

            def close(self):
                self.connection = None

        with tempfile.TemporaryDirectory() as tmp:
            arena_file = Path(tmp) / 'mine.json'
            arena_file.write_text(json.dumps(ARENA), encoding='utf-8')
            out, err = io.StringIO(), io.StringIO()
            with mock.patch('communication.serial_link.SerialLink', FakeLink), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = uwb_cli.main(['map', 'live', '--config', str(arena_file), '--sessions', str(Path(tmp) / 's'),
                                     '--serial', 'FAKE', '--port', '0', '--seconds', '0.8'])
            self.assertEqual(code, 0, err.getvalue())
            self.assertEqual(err.getvalue().count('unplugged'), 1)  # not once per retry
            folder, = (Path(tmp) / 's').iterdir()
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ['arena.json', 'fixes.jsonl', 'raw.log', 'session.json'])
            self.assertEqual((folder / 'raw.log').read_bytes(), b''.join(lines))
            self.assertEqual((folder / 'arena.json').read_bytes(), arena_file.read_bytes())
            info = json.loads((folder / 'session.json').read_text())
            self.assertEqual((info['fixes'], info['mode'], info['range_method_at_start']), ({'FIX': 10}, 'live', 'raw'))
            saved = [json.loads(line) for line in (folder / 'fixes.jsonl').read_text().splitlines()]
            self.assertTrue(all(r['type'] == 'uwb_fix' and r['host_time_utc'] and r['source'] == 'serial' for r in saved))

            raw, saved_config = open_session(folder)
            app = prepare(saved_config, 'replay')
            pauses = []
            replay = ReplaySource(raw, CaptureStats(), app.estimator.reset, speed=2.0, sleep=pauses.append)
            again = [app.handle(*item)['pose'] for item in replay.packets()]
            self.assertEqual([(round(r['x'] / 100, 4), round(r['y'] / 100, 4)) for r in saved], [(p['x'], p['y']) for p in again])
            self.assertEqual(pauses, [0.1] * 9)  # 200 ms tag clock at double speed

    def test_replay_accepts_a_plain_log_and_rejects_others(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'x.log'
            log.write_bytes(b'')
            self.assertEqual(open_session(log), (log, None))
            with self.assertRaisesRegex(FileNotFoundError, 'neither a recorded log nor a session folder'):
                open_session(tmp)

    def test_busy_port_is_explained(self):
        server = MapServer(('127.0.0.1', 0), None)
        self.addCleanup(server.server_close)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = uwb_cli.main(['map', 'demo', '--port', str(server.server_port), '--seconds', '1'])
        self.assertEqual(code, 1)
        self.assertIn('Another map may still be running', err.getvalue())

    def test_demo_command_stops_by_itself(self):
        out, started = io.StringIO(), time.monotonic()
        with contextlib.redirect_stdout(out):
            self.assertEqual(uwb_cli.main(['map', 'demo', '--port', '0', '--seconds', '0.5']), 0)
        self.assertLess(time.monotonic() - started, 5)
        self.assertIn('Map stopped.', out.getvalue())


if __name__ == '__main__':
    unittest.main()
