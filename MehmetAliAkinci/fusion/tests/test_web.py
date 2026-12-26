"""Stage 4: the map page server, the demo/replay player and the live page actions (fake sensors)."""
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

from fusion import config as fconfig
from fusion import paths
from fusion.runtime import Runtime, replay_inputs
from fusion.session import load_session
from fusion.synthetic import build
from fusion.web import FusionServer, LiveApp, ServeApp, clean_init, clean_test, status_warnings
from livemap.server import Hub

from .helpers import FakeImu, fake_serial, live_arena


def wait_for(condition, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.02)
    return False


class Client:
    def __init__(self, server):
        self.base = f'http://127.0.0.1:{server.server_port}'

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=5) as response:
            body = response.read()
            return response.status, response.headers.get('Content-Type'), body

    def json(self, path):
        return json.loads(self.get(path)[2])

    def post(self, name, value=None, kind='application/json', raw=None):
        data = raw if raw is not None else json.dumps({'name': name, 'value': value or {}}).encode()
        request = urllib.request.Request(self.base + '/control', data=data, method='POST',
                                         headers={'Content-Type': kind})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())


def drive(app, wall_steps):
    """Run the player without its thread: each item is (wall seconds, speed or 'pause')."""
    for wall, speed in wall_steps:
        if speed == 'pause':
            app.paused = True
        else:
            app.paused, app.speed = False, speed
        app.step(wall, budget_s=10.0)
    while not app.finished:
        app.paused, app.speed = False, 10.0
        app.step(1.0, budget_s=10.0)


class PlayerTests(unittest.TestCase):
    def test_speed_and_pauses_do_not_change_results(self):
        config = fconfig.FusionConfig()
        runs = []
        for steps in ([(0.01, 1.0)] * 300, [(0.05, 5.0)] * 20 + [(1.0, 'pause')] * 5 + [(0.2, 0.25)] * 10,
                      [(0.5, 10.0)] * 3):
            app = ServeApp(config, sessions_root=Path(tempfile.gettempdir()) / 'no_sessions_here', purpose='demo')
            app._load('demo', 'straight')
            drive(app, steps)
            runs.append(app.outputs)
        self.assertEqual(runs[0], runs[1])
        self.assertEqual(runs[0], runs[2])
        inputs, _ = build('straight')
        reference, _ = replay_inputs(config, paths.DEMO_ARENA, inputs, mode='demo')
        self.assertEqual(runs[0], reference)      # the page player and the plain replay agree

    def test_replay_of_a_recorded_session_matches_and_page_actions_are_counted(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        live = live_session(root, seconds_until=lambda rt: rt.core.stats['fused_uwb_accepted'] >= 3)
        app = ServeApp(fconfig.FusionConfig(), sessions_root=root / 'sessions')
        app._load('open', str(live))
        drive(app, [(0.5, 10.0)])
        self.assertTrue(app.match)
        app._load('open', str(live))
        app.paused = True
        app.control('uwb_fusion', {'enabled': False})
        app.step(0.5, budget_s=10.0)              # paused: released at once by a tick, before any data
        self.assertFalse(app.runtime.core.use_uwb)
        drive(app, [(0.5, 10.0)])
        self.assertEqual(app.injected, 1)
        self.assertIsNone(app.match)              # not compared: the page changed something

    def test_changed_parameters_replay_into_a_new_analysis(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        live = live_session(root, seconds_until=lambda rt: rt.core.stats['fused_uwb_accepted'] >= 3)
        before = (live / 'inputs.jsonl').read_bytes()
        app = ServeApp(fconfig.FusionConfig(), sessions_root=root / 'sessions', assignments=['ekf.zupt=false'])
        app._load('open', str(live))
        drive(app, [(0.5, 10.0)])
        self.assertFalse(app.match)               # different parameters, different outputs
        self.assertEqual(before, (live / 'inputs.jsonl').read_bytes())   # raw data untouched


def live_session(root, seconds_until, init=None):
    from fusion.acquisition import LiveAcquisition
    config = fconfig.apply_overrides(fconfig.FusionConfig(), ['init.calibration_s=2.0'])
    runtime = Runtime(config, live_arena(root), 'live', Hub(), sessions_root=root / 'sessions', live_ticks=True)
    acquisition = LiveAcquisition(runtime, imu_opener=FakeImu, serial=fake_serial())
    acquisition.start()
    runtime.start()
    runtime.control('session_start', {'name': 'static', 'repeat': 1,
                                      'init': init or {'mode': 'manual', 'x0_m': 0.0, 'y0_m': 0.0, 'yaw0_deg': 0.0}})
    try:
        assert wait_for(lambda: runtime.session is not None and seconds_until(runtime), 20), runtime.core.phase_text
        runtime.control('session_stop', {'reason': 'test'})
        assert wait_for(lambda: runtime.session is None)
    finally:
        acquisition.stop()
        runtime.stop()
    return runtime.last_session_folder


class ServerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = ServeApp(fconfig.FusionConfig(), sessions_root=Path(folder.name), purpose='demo')
        self.app.speed = 10.0
        self.app.load_demo('straight')
        self.app.start()
        self.addCleanup(self.app.stop)
        self.server = FusionServer(('127.0.0.1', 0), self.app)
        self.server.start()
        self.addCleanup(self.server.stop)
        self.client = Client(self.server)
        assert wait_for(lambda: self.app.source is not None)     # the player thread loads it; actions wait for it

    def test_page_state_and_stream(self):
        status, kind, body = self.client.get('/')
        self.assertEqual(status, 200)
        self.assertIn('text/html', kind)
        for text in ("UWB'yi Füzyonda Kullan", 'Alan ve Anchor Ayarları', 'Başlangıç Konumu', 'İzleri Temizle', 'Gelişmiş',
                     'Haritaya sığdır', 'Uygula ve Kaydet', 'Vazgeç', 'Başlangıcı Uygula / Yeni Deney'):
            self.assertIn(text.encode(), body)
        self.assertTrue(wait_for(lambda: self.app.finished, 20))
        state = self.client.json('/state')
        self.assertEqual(state['status']['mode'], 'demo')
        self.assertTrue(state['status']['synthetic'])
        self.assertTrue(state['arena']['fusion']['synthetic'])
        self.assertEqual({p['source'] for p in state['poses']}, {'uwb', 'imu', 'fused', 'truth'})
        fused = next(p for p in state['poses'] if p['source'] == 'fused')
        self.assertIn(fused['status'], ('FIX', 'DEGRADED'))
        self.assertIn('sigma', fused['details'])
        listing = self.client.json('/sessions')
        self.assertEqual((listing['sessions'], listing['imu_recordings']), ([], []))   # a demo lists scenarios only
        self.assertIn('straight', [s['name'] for s in listing['scenarios']])
        trails = self.client.json('/trails')
        self.assertEqual(set(trails), {'uwb', 'imu', 'fused', 'truth'})
        self.assertGreater(len(trails['fused']), 20)
        self.assertEqual(self.client.post('clear_trails')[0], 200)
        self.assertEqual(self.client.json('/trails'), {})
        with urllib.request.urlopen(self.client.base + '/events', timeout=5) as stream:
            types = []
            for line in stream:
                if line.startswith(b'data: '):
                    types.append(json.loads(line[6:])['type'])
                if 'status' in types and 'pose' in types:
                    break
        self.assertEqual(types[0], 'arena')

    def test_controls_are_checked(self):
        c = self.client
        self.assertEqual(c.post('pause', {'paused': True}), (200, {'ok': True, 'paused': True}))
        self.assertEqual(c.post('speed', {'speed': 3})[0], 400)
        self.assertEqual(c.post('open', {'session': '../secret'})[0], 400)
        self.assertEqual(c.post('open', {'session': 'missing'})[0], 400)
        self.assertEqual(c.post('session_start', {'name': 'x', 'repeat': 1})[0], 400)
        self.assertEqual(c.post('experiment_start', {'mode': 'manual', 'x0_m': '', 'y0_m': 0, 'yaw0_deg': 0})[0], 400)
        self.assertEqual(c.post('experiment_start', {'mode': 'manual', 'x0_m': '0,5', 'y0_m': 0, 'yaw0_deg': 0})[0], 200)
        self.assertEqual(c.post('show_point', {'source': 'nope', 'on': False})[0], 400)
        self.assertEqual(c.post('show_point', {'source': 'imu', 'on': False})[0], 200)
        self.assertEqual(c.post('x', raw=b'not json')[0], 400)
        self.assertEqual(c.post('pause', kind='text/plain')[0], 404)
        self.assertEqual(c.post('nothing')[0], 400)
        code, answer = c.post('rest_confirmation', {'enabled': True})      # the default algorithm has no use for it
        self.assertEqual(code, 400)
        self.assertIn('strapdown', answer['error'])
        self.assertTrue(wait_for(lambda: self.app.runtime.core.stats['display_events'] == 1))


class LiveAppTests(unittest.TestCase):
    def test_page_records_and_stores_a_measured_reference(self):
        from fusion.acquisition import LiveAcquisition
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        # 2 s: under test load on Windows the fake IMU thread delivers only ~45 Hz, and the start needs one
        # full detector window (50 samples) inside the calibration
        config = fconfig.apply_overrides(fconfig.FusionConfig(), ['init.calibration_s=2.0'])
        runtime = Runtime(config, live_arena(root), 'live', Hub(), sessions_root=root / 'sessions', live_ticks=True)
        acquisition = LiveAcquisition(runtime, imu_opener=FakeImu, serial=fake_serial())
        app = LiveApp(runtime, acquisition)
        acquisition.start()
        runtime.start()
        self.addCleanup(runtime.stop)
        self.addCleanup(acquisition.stop)
        with self.assertRaises(ValueError):
            app.control('reference', {'x_m': 1})            # nothing recorded yet
        with self.assertRaises(ValueError):
            app.control('session_start', {'name': '', 'repeat': 1})
        first_arena = app.arena()['session']
        app.control('session_start', {'name': 'lturn', 'repeat': 2, 'anchors_checked_today': True,
                                      'init': {'mode': 'manual', 'x0_m': '1,5', 'y0_m': 0, 'yaw0_deg': 90}})
        self.assertTrue(wait_for(lambda: runtime.session is not None and runtime.core.phase == 'running', 15),
                        runtime.core.phase_text)
        self.assertNotEqual(app.arena()['session'], first_arena)  # the page got a fresh map
        status = app.status()
        self.assertEqual(status['test']['name'], 'lturn')
        self.assertEqual(status['readers']['imu']['state'], 'up')
        with self.assertRaises(ValueError):
            app.control('reference', {'x_m': 1})            # still recording
        app.control('session_stop', {})
        self.assertTrue(wait_for(lambda: runtime.session is None))
        app.control('reference', {'x_m': '2.48', 'y_m': '', 'yaw_deg': 91, 'how': 'tape'})
        data = load_session(runtime.last_session_folder)
        end = data.meta['reference']['end']
        self.assertEqual(end['measured'], ['x_m', 'yaw_deg'])
        self.assertIsNone(end['y_m'])
        self.assertEqual(data.meta['reference']['nominal'], {'x_m': 1.0, 'y_m': 1.0, 'yaw_deg': 90.0})
        self.assertTrue(data.meta['checks']['anchors_checked_today'])
        self.assertEqual(data.meta['init'], {'mode': 'manual', 'yaw0_deg': 90.0, 'x0_m': 1.5, 'y0_m': 0.0})


    def test_a_rest_confirmed_on_the_page_is_recorded_and_replays(self):
        from fusion.acquisition import LiveAcquisition
        from fusion.runtime import compare_outputs, replay_session
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        # max_dt_s: the fake IMU thread pauses for longer than 50 ms under test load
        config = fconfig.apply_overrides(fconfig.FusionConfig(), ['imu.algorithm=strapdown', 'imu.max_dt_s=0.5',
                                                                  'init.calibration_s=2.0'])
        runtime = Runtime(config, live_arena(root), 'live', Hub(), sessions_root=root / 'sessions', live_ticks=True)
        acquisition = LiveAcquisition(runtime, imu_opener=FakeImu, serial=fake_serial())
        app = LiveApp(runtime, acquisition)
        acquisition.start()
        runtime.start()
        self.addCleanup(runtime.stop)
        self.addCleanup(acquisition.stop)
        with self.assertRaisesRegex(ValueError, 'deney yok'):
            app.control('rest_confirmation', {'enabled': True})
        app.control('session_start', {'name': 'static', 'repeat': 1,
                                      'init': {'mode': 'manual', 'x0_m': 0, 'y0_m': 0, 'yaw0_deg': 0}})
        self.assertTrue(wait_for(lambda: runtime.session is not None and runtime.core.phase == 'running', 15),
                        runtime.core.phase_text)
        with self.assertRaises(ValueError):
            app.control('rest_confirmation', {'enabled': 'yes'})
        self.assertTrue(app.control('rest_confirmation', {'enabled': True})['ok'])
        self.assertTrue(wait_for(lambda: runtime.core.attitude.rest_authorized), runtime.core.attitude.rest_note)
        self.assertTrue(wait_for(lambda: runtime.core.fused.last_zupt > 0))
        app.control('session_stop', {})
        self.assertTrue(wait_for(lambda: runtime.session is None))
        recorded = load_session(runtime.last_session_folder)
        self.assertTrue(any(o.get('what') == 'zupt' for o in recorded.outputs))
        self.assertIsNone(compare_outputs(recorded.outputs, replay_session(runtime.last_session_folder)[0]))


class ValueTests(unittest.TestCase):
    def test_typed_values(self):
        self.assertIsNone(clean_init({'mode': 'none'}))
        self.assertEqual(clean_init({'mode': 'uwb', 'yaw0_deg': '-90'}), {'mode': 'uwb', 'yaw0_deg': -90.0})
        for bad in ({'mode': 'manual', 'x0_m': 'a', 'y0_m': 0, 'yaw0_deg': 0}, {'mode': 'x'},
                    {'mode': 'uwb', 'yaw0_deg': float('nan')}):
            with self.assertRaises(ValueError):
                clean_init(bad)
        test = clean_test({'name': ' Rotate360 ', 'repeat': '3'})
        self.assertEqual(test['nominal'], {'x_m': 0.0, 'y_m': 0.0, 'yaw_deg': 360.0})
        self.assertIsNone(clean_test({'name': 'rectangle', 'repeat': 1})['nominal'])
        with self.assertRaises(ValueError):
            clean_test({'name': 'a', 'repeat': 0})

    def test_warnings(self):
        config = fconfig.FusionConfig()
        doc = {'readers': {'imu': {'state': 'up'}, 'uwb': {'state': 'down', 'last_error': 'no port'}},
               'timing': {'imu_rate_hz': 60.0, 'late': {'uwb': 2}}, 'stats': {'imu_samples': 100},
               'inbox': {'dropped': {'imu': 3}}}
        text = '\n'.join(status_warnings(doc, config, live=True))
        for part in ('UWB bağlantısı yok', 'IMU hızı düşük', 'Geç gelen', 'taştı', 'ofseti 0,0'):
            self.assertIn(part, text)
        moved = fconfig.apply_overrides(config, ['mount.tag_offset_m=[0.1,0.0]'])
        self.assertNotIn('ofseti', '\n'.join(status_warnings({}, moved, live=False)))


if __name__ == '__main__':
    unittest.main()
