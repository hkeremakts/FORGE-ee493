"""Tests inside Webots (headless): physics, camera, sensors, waypoints, every scenario, replay, control page."""
import csv
import json
import math
import os
import sys
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

SIM = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SIM), str(SIM / 'scripts')]
import run_sim  # noqa: E402
from raptor_sim import replay, scenarios, settings as S  # noqa: E402

LOG = Path(os.environ.get('RAPTOR_TEST_LOG_DIR', SIM / 'logs' / 'tests'))
BAD = ('Traceback', 'ERROR:', 'TIMEOUT', 'WARNING:')


def task(test, name, spec, arena='real_test', timeout=900):
    LOG.mkdir(parents=True, exist_ok=True)
    out = LOG / f'{name}.json'
    out.unlink(missing_ok=True)
    code, text = run_sim.run_task({**spec, 'out': str(out)}, arena, LOG / f'{name}.log', timeout)
    test.assertEqual(code, 0, text[-2500:])
    for word in BAD:
        test.assertNotIn(word, text)
    return json.loads(out.read_text(encoding='utf-8'))


class Physics(unittest.TestCase):
    def test_both_arenas(self):
        for arena in S.ARENAS:
            with self.subTest(arena):
                self.check(task(self, f'physics_{arena}', {'kind': 'physics'}, arena))

    def check(self, r):
        near = lambda value, want, tol, what: self.assertAlmostEqual(value, want, delta=tol, msg=what)
        near(r['camera_height_m'], .250, .0005, 'camera optical centre above the floor')
        for h in r['camera_height_moving']:
            near(h, .250, .001, 'camera height while driving')
        near(r['camera_axis_z'], 0, .001, 'camera looks horizontally')
        near(r['tag_height_m'], .270, .0005, 'tag height')
        self.assertLess(r['tilt_deg'], .1)
        near(r['rest_acc'][2], S.G, .01, 'specific force at rest is +g on z')
        near(math.hypot(*r['rest_acc'][:2]), 0, .01, 'no horizontal force at rest')
        for k, d in r['ranges_geometry'].items():
            near(r['ranges_true'][k], d, .0002, f'A{k} range equals the 3D distance in the scene')
        f = r['forward_1m']
        near(f['dx'], 1, .01, 'forward'), near(f['dy'], 0, .005, 'straight'), near(f['turn_deg'], 0, .2, 'straight')
        self.assertGreater(f['peak_ax'], .5)
        self.assertGreater(min(f['encoder']), 30)
        near(r['backward']['dx'], -1, .01, 'backward')
        self.assertLess(max(r['backward']['encoder']), -30)
        for name, angle in (('left_90', 90), ('right_90', -90), ('left_360', 360)):
            near(r[name]['turn_deg'], angle, 1.0, name)
            near(math.hypot(r[name]['dx'], r[name]['dy']), 0, .01, name)
            self.assertGreater(r[name]['peak_gz_dps'] * angle, 0)
        self.assertLess(r['left_90']['encoder'][0], 0)
        self.assertGreater(r['left_90']['encoder'][1], 0)
        self.assertGreater(r['curve']['dy'], .3)
        for name in ('forward_1m', 'fast_1.2m', 'curve'):
            self.assertLess(r[name]['peak_tilt_deg'], 2)
            near(r[name]['end_speed'], 0, .005, 'stops')
        c = r['collision']
        self.assertLess(c['penetration_m'], .005)
        self.assertLess(c['moved_m'], .7)
        self.assertLess(c['tilt_deg'], 5)
        self.assertLess(r['estop']['stop_distance_m'], .05)
        near(r['estop']['speed_after'], 0, .005, 'emergency stop')
        self.assertLess(r['slip']['moved_m'], .5 * r['slip']['encoder_m'])
        o = r['camera_optics']
        near(o['ahead'][0], o['size'][0] / 2, 4, 'object ahead is centred')
        self.assertGreater(o['after_left_turn'][0], o['ahead'][0] + 50)
        self.assertLess(o['after_right_turn'][0], o['ahead'][0] - 50)
        self.assertGreater(o['image_std'], 10)

    def test_waypoints(self):
        for source in ('encoder', 'truth'):
            r = task(self, f'waypoints_{source}', {'kind': 'waypoints', 'source': source})
            self.assertEqual(r['reached'], r['of'])
            self.assertLess(max(r['arrival_error_m']), .20)


class Scenarios(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folders = task(cls(), 'scenarios', {'kind': 'scenarios', 'keys': list(scenarios.SCENARIOS)}, timeout=1800)
        cls.path = {k: S.SIM / 'logs' / 'sessions' / v for k, v in cls.folders.items()}
        cls.metrics = {k: json.loads((p / 'metrics.json').read_text(encoding='utf-8')) for k, p in cls.path.items()}

    def runTest(self):
        pass

    def samples(self, key, kind):
        with open(self.path[key] / 'sensors.jsonl', encoding='utf-8') as f:
            return [s for s in map(json.loads, f) if s['kind'] == kind]

    def events(self, key):
        return [json.loads(x) for x in (self.path[key] / 'faults.jsonl').read_text(encoding='utf-8').splitlines()]

    def test_all_ran(self):
        for k, m in self.metrics.items():
            with self.subTest(k):
                self.assertEqual(m['phase'], 'running', m['phase_text'])

    def test_robot_never_blocked(self):
        """True displacement agrees with the encoders, so no scenario route touches an obstacle."""
        from raptor_sim.drive import WheelOdometry
        for k, p in self.path.items():
            if k == 'T19':
                continue                                    # encoder fault
            start = json.loads((p / 'config.json').read_text(encoding='utf-8'))['believed_arena'] and S.arena('real_test')['start']
            o = WheelOdometry(*start)
            for s in self.samples(k, 'encoder'):
                o.update(s['delivered'])
            with open(p / 'truth.csv', encoding='utf-8') as f:
                last = list(csv.reader(f))[-1]
            self.assertLess(math.hypot(o.x - float(last[1]), o.y - float(last[2])), .06, k)
            travelled = sum(abs(v * T) for T, v, _ in scenarios.SCENARIOS[k]['program'])
            with open(p / 'truth.csv', encoding='utf-8') as f:
                speed = [abs(float(r[4])) for r in list(csv.reader(f))[1:]]
            if k != 'T03':                                  # T03 is cut short by its emergency stop
                self.assertAlmostEqual(sum(speed) * .005, travelled, delta=.02 * travelled + .03, msg=k)

    def test_rates(self):
        r = self.metrics['T01']['rates_hz']
        self.assertAlmostEqual(r['imu'], 100, delta=.5)
        self.assertAlmostEqual(r['uwb'], 10, delta=.1)
        self.assertAlmostEqual(r['encoder'], 50, delta=.5)

    def test_zupt_zaru_nhc_engage(self):
        d = self.metrics['T09']['diagnostics']['fused']
        for key in ('zupt', 'zaru', 'nhc'):
            self.assertGreater(d[key]['accepted'], 0, key)

    def test_faults_reach_the_measurement(self):
        t0 = next(e['t_s'] for e in self.events('T13') if e['event'] == 'fault_on')
        diff = [s['delivered']['1'] - s['healthy']['1'] for s in self.samples('T13', 'uwb')]
        times = [s['t'] for s in self.samples('T13', 'uwb')]
        for t, d in zip(times, diff):
            self.assertAlmostEqual(d, .30 if t0 <= t < t0 + 12 else 0, delta=.0011)
        self.assertTrue(any(s['delivered']['3'] is None for s in self.samples('T14', 'uwb')))
        self.assertGreater(self.metrics['T18']['lost_samples']['uwb'], 70)
        self.assertTrue(any(s['delivered']['left'] is None for s in self.samples('T19', 'encoder')))
        for key, field in (('T16', 'gyro_dps'), ('T17', 'acc_m_s2')):
            i = 2 if key == 'T16' else 0
            last = self.samples(key, 'imu')[-1]
            self.assertAlmostEqual(last['delivered'][field][i] - last['healthy'][field][i], 1.0 if key == 'T16' else .10, delta=.02)

    def test_startup_bias_is_removed_by_calibration(self):
        early, late = (self.metrics[k]['sources']['imu']['numeric']['heading_mae_deg'] for k in ('T21', 'T16'))
        self.assertLess(early, late)

    def test_moved_anchor(self):
        e = next(e for e in self.events('T15') if e['event'] == 'anchor_moved')
        self.assertNotEqual(e['physical'], e['believed'])

    def test_replay_is_exact(self):
        live = self.metrics['T09']['sources']
        self.assertEqual(replay.run(self.path['T09'])['metrics']['sources'], live)

    def test_comparisons(self):
        for key in ('T10', 'T11', 'T12'):
            name = {'T10': 'zupt', 'T11': 'zaru', 'T12': 'nhc'}[key]
            on, off = json.loads((self.path[key] / 'comparison.json').read_text(encoding='utf-8')).values()
            self.assertGreater(on['diagnostics']['imu'][name]['accepted'], 0)
            self.assertEqual(off['diagnostics']['imu'][name]['accepted'], 0)
            self.assertNotEqual(on['metrics']['sources']['imu'], off['metrics']['sources']['imu'])

    def test_same_seed_same_data(self):
        import numpy as np
        a, b = (S.SIM / 'logs' / 'sessions' / task(self, f'repeat_{i}', {'kind': 'scenarios', 'keys': ['T09']})['T09'] for i in (1, 2))
        self.assertEqual((a / 'inputs.jsonl').read_bytes(), (b / 'inputs.jsonl').read_bytes())     # fresh process: identical
        x, y = (np.loadtxt(p / 'truth.csv', delimiter=',', skiprows=1) for p in (a, self.path['T09']))
        self.assertEqual(x.shape, y.shape)
        self.assertLess(np.abs(x[:, 1:3] - y[:, 1:3]).max(), .001)                                 # later in a process: settling


class Panel(unittest.TestCase):
    PORT = 8197

    @classmethod
    def setUpClass(cls):
        LOG.mkdir(parents=True, exist_ok=True)
        cls.log = open(LOG / 'panel.log', 'wb')
        cls.webots = run_sim.launch('real_test', '--batch', '--mode=fast', '--minimize', env={'RAPTOR_PORT': str(cls.PORT)}, stdout=cls.log, stderr=cls.log)
        for _ in range(120):
            try:
                cls.get('/static')
                return
            except OSError:
                time.sleep(.5)
        raise RuntimeError('control page did not start')

    @classmethod
    def tearDownClass(cls):
        cls.webots.kill()
        cls.webots.wait()
        cls.log.close()

    @classmethod
    def get(cls, path, host=None):
        r = urllib.request.Request(f'http://127.0.0.1:{cls.PORT}{path}', headers={'Host': host} if host else {})
        body = urllib.request.urlopen(r, timeout=10).read()
        if path.endswith('.jpg') or path == '/':
            return body

        def refuse(x):
            raise ValueError(f'{x} is not JSON')
        return json.loads(body, parse_constant=refuse)

    def cmd(self, cmd, ok=True, **args):
        r = urllib.request.Request(f'http://127.0.0.1:{self.PORT}/cmd', json.dumps({'cmd': cmd, **args}).encode(), {'Content-Type': 'application/json'})
        out = json.loads(urllib.request.urlopen(r, timeout=20).read())
        self.assertEqual(out['ok'], ok, out)
        return out

    def wait(self, condition, seconds=60):
        end = time.time() + seconds
        while time.time() < end:
            s = self.get('/state')
            if s and condition(s):
                return s
            time.sleep(.1)
        self.fail(f'timeout; phase {s.get("phase")} t {s.get("t")}')

    def test_session(self):
        self.assertIn(b'RAPTOR', self.get('/'))
        self.cmd('nonsense', ok=False)
        self.cmd('fault_add', ok=False, sensor='uwb', type='bias', target='9')
        self.cmd('sensors', ok=False, uwb={'rate_hz': -1})
        self.cmd('start')
        self.cmd('drive', ok=False, v=.2, w=0)               # calibration: must stay still
        self.wait(lambda s: s['phase'] == 'running')
        self.assertEqual(self.get('/camera.jpg')[:2], b'\xff\xd8')
        x0 = self.get('/state')['truth']['x']
        for _ in range(8):
            self.cmd('drive', v=.3, w=0)
            time.sleep(.1)
        self.assertGreater(self.wait(lambda s: s['truth']['x'] > x0 + .1)['truth']['x'], x0)
        self.cmd('estop', on=True)
        self.cmd('drive', ok=False, v=.3, w=0)
        self.wait(lambda s: abs(s['truth']['speed']) < .01 and s['drive']['estop'])
        self.cmd('estop', on=False)
        # algorithm switch: needs a restart; UWB input: at once
        self.assertTrue(self.cmd('algorithm', zupt=False)['restart'])
        self.assertFalse(self.cmd('algorithm', zupt=True)['restart'] is None)
        self.assertFalse(self.cmd('algorithm', use_uwb=False)['restart'])
        self.cmd('algorithm', use_uwb=True)
        # anchors: physical only, synchronised, disabled
        self.cmd('anchor_move', id=2, x=-4, y=1.5, z=1.2, sync=False)
        s = self.wait(lambda s: s['anchors']['2']['physical'][2] == 1.2)
        self.assertNotEqual(s['anchors']['2']['believed'], s['anchors']['2']['physical'])
        self.cmd('anchor_move', id=2, x=-4, y=1.5, z=1.2, sync=True)
        self.wait(lambda s: s['anchors']['2']['believed'] == s['anchors']['2']['physical'])
        self.cmd('anchor_enable', id=3, enabled=False)
        self.wait(lambda s: s['last']['uwb']['delivered']['3'] is None)
        self.cmd('fault_add', sensor='uwb', type='bias', target='1', magnitude=.5)
        self.wait(lambda s: s['last']['uwb']['delivered']['1'] - s['last']['uwb']['healthy']['1'] > .49)
        self.cmd('faults_clear')
        self.wait(lambda s: not s['faults'] and s['last']['uwb']['delivered']['3'] is not None
                  and abs(s['last']['uwb']['delivered']['1'] - s['last']['uwb']['healthy']['1']) < .01)
        self.cmd('pause', on=True)
        time.sleep(.3)
        t = self.get('/state')['t']
        time.sleep(.5)
        self.assertEqual(self.get('/state')['t'], t)
        self.cmd('pause', on=False)
        self.cmd('snapshot')
        self.cmd('stop')
        s = self.wait(lambda s: s['last_result'])
        self.assertTrue((S.SIM / 'logs' / 'sessions' / s['last_result']['folder'] / 'metrics.json').is_file())
        self.cmd('reset')
        s = self.wait(lambda s: s['phase'] == 'idle' and abs(s['truth']['x'] - S.arena('real_test')['start'][0]) < .005)
        self.assertEqual(s['anchors']['2']['physical'], S.arena('real_test')['anchors'][2])

    def test_foreign_pages_are_refused(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.get('/state', host='evil.example')


if __name__ == '__main__':
    unittest.main()
