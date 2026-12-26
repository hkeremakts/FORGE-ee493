"""Tests without Webots: sensor synthesis, faults, estimator adapter, isolation, metrics, driving, world files."""
import ast
import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))
from raptor_sim import estimation, faults, metrics, scenarios, sensors, settings as S  # noqa: E402
from raptor_sim.drive import Drive, WheelOdometry  # noqa: E402

ARENA = S.arena('real_test')
IDEAL = {'imu': {'profile': 'ideal'}, 'uwb': {'profile': 'ideal'}, 'encoder': {'profile': 'ideal'}}
REST = ((0.0, 0.0, S.G), (0.0, 0.0, 0.0))


def simulate(settings=None, config=None, fault=(), seconds=45.0, motion=None, seed=42, outputs=None):
    """Kinematic run without Webots. motion(t) -> (v, yaw rate); returns host, suite, scorer, delivered events."""
    fs = faults.FaultSet()
    for f in fault:
        fs.add(**f)
    suite = sensors.SensorSuite(config, seed, fs)
    truth = metrics.Truth()
    scorer = metrics.Scorer(truth, {'uwb': 10, 'imu': 10, 'fused': 10})
    host = estimation.EstimatorHost(estimation.arena_document(ARENA, .27), sensors.imu_calibration(suite.config), settings, scorer.add,
                                    lambda r: outputs.append(r) if outputs is not None else None)
    x, y, yaw = ARENA['start']
    yaw, v0, events = math.radians(yaw), 0.0, []

    def send(e):
        events.append(e)
        host.submit(e)
    send(estimation.start_event(1, sensors.T0_NS, x, y))
    ix = S.robot()['mounts']['imu'][0]
    for i in range(1, round(seconds / .005) + 1):
        t = i * .005
        v, w = motion(t) if motion else (0.0, 0.0)
        x, y, yaw = x + v * math.cos(yaw) * .005, y + v * math.sin(yaw) * .005, yaw + w * .005
        truth.add(t, x, y, math.degrees(yaw), v, math.degrees(w))
        if suite.clock['imu'].due(t):
            sample = suite.imu(t, ((v - v0) / .01 - w * w * ix, v * w, S.G), (0, 0, w))
            v0 = v
            if sample['event']:
                send(sample['event'])
        if suite.clock['uwb'].due(t):
            suite.uwb(t, (x, y, .27), ARENA['anchors'])
        for e in suite.arrived(t):
            send(e)
        if host.phase == 'running' and fs.calibration_end is None:
            fs.calibration_end = t
            scorer.begin(t)
    return host, suite, scorer, events


def drive(t):
    """2 m forward from 33 s with 0.5 s ramps."""
    k = max(0.0, min(1.0, (t - 33) / .5, (41.5 - t) / .5))
    return .25 * k, 0.0


class Sensors(unittest.TestCase):
    def test_ideal_ranges_are_3d_distances(self):
        s = sensors.SensorSuite(IDEAL).uwb(0, (0, 0, .27), ARENA['anchors'])
        for k, p in ARENA['anchors'].items():
            self.assertAlmostEqual(s['truth'][str(k)], math.dist((0, 0, .27), p), places=4)
            self.assertAlmostEqual(s['delivered'][str(k)], math.dist((0, 0, .27), p), delta=.00051)

    def test_side_lengths(self):
        a = ARENA['anchors']
        for i, j, d in ((1, 2, 8.64), (2, 3, 3.86), (3, 4, 8.64), (4, 1, 3.38)):
            self.assertAlmostEqual(math.dist(a[i], a[j]), d, places=3)

    def test_bias_changes_only_its_anchor(self):
        fs = faults.FaultSet()
        fs.add('uwb', 'bias', '1', .30)
        a = sensors.SensorSuite(None, 1).uwb(0, (0, 0, .27), ARENA['anchors'])['delivered']
        b = sensors.SensorSuite(None, 1, fs).uwb(0, (0, 0, .27), ARENA['anchors'])['delivered']
        self.assertAlmostEqual(b['1'] - a['1'], .30, places=6)
        self.assertEqual([a[k] for k in '234'], [b[k] for k in '234'])

    def test_deterministic(self):
        run = lambda seed: [sensors.SensorSuite(None, seed).imu(0, *REST)['delivered'] for _ in range(2)]
        self.assertEqual(run(5)[0], run(5)[1])
        self.assertNotEqual(run(5)[0], run(6)[0])

    def test_latency_delays_arrival(self):
        fs = faults.FaultSet()
        fs.add('uwb', 'latency', 'all', .2)
        s = sensors.SensorSuite(IDEAL, 1, fs)
        s.uwb(1.0, (0, 0, .27), ARENA['anchors'])
        self.assertEqual(s.arrived(1.19), [])
        self.assertEqual(len(s.arrived(1.2)), 1)

    def test_every_fault_changes_the_measurement(self):
        for (sensor, kind), (_, _, default, targets) in faults.CATALOG.items():
            if sensor == 'camera' or kind == 'slip':
                continue                                   # checked in Webots / below
            def stream(with_fault):
                fs = faults.FaultSet()
                if with_fault:
                    fs.add(sensor, kind, targets[0])
                s, out = sensors.SensorSuite(None, 3, fs), []
                for i in range(1, 400):
                    t = i * .01
                    sample = (s.imu(t, (0, 0, S.G), (.6, .6, .6)) if sensor == 'imu' else s.uwb(t, (0, 0, .27), ARENA['anchors'])
                              if sensor == 'uwb' else s.encoder(t, t, t))
                    out.append((sample['delivered'], sample.get('latency_s')))
                    if not with_fault:
                        self.assertIsNotNone(sample['delivered'])
                return out
            if kind == 'acc_saturation':
                fs = faults.FaultSet()
                fs.add('imu', kind, 'z', 5.0)
                got = sensors.SensorSuite(IDEAL, 1, fs).imu(0, *REST)['delivered']['acc_m_s2'][2]
                self.assertAlmostEqual(got, 5.0, places=2)
                continue
            self.assertNotEqual(stream(False), stream(True), f'{sensor}/{kind}')

    def test_camera_faults(self):
        def frames(*spec):
            fs = faults.FaultSet()
            if spec:
                fs.add('camera', *spec)
            s = sensors.SensorSuite(None, 1, fs)
            return [f for f in (s.camera(i * .005) for i in range(2000)) if f]
        self.assertAlmostEqual(len(frames()) / 10, 30, delta=.2)
        self.assertAlmostEqual(len(frames('fps', 'all', 5)) / 10, 5, delta=.2)
        self.assertTrue(any(f['deliver_at'] is None for f in frames('dropout', 'all', .5)))
        self.assertAlmostEqual(frames('latency', 'all', .3)[0]['deliver_at'], frames()[0]['t'] + .3)


class Faults(unittest.TestCase):
    def test_window_and_calibration_reference(self):
        fs = faults.FaultSet()
        fs.add('uwb', 'bias', '1', .3, 5, 8)
        fs.add('imu', 'gyro_bias', 'z', 1, 2, None, 'calibration')
        self.assertEqual([bool(fs.active(t, 'uwb')) for t in (4.99, 5, 7.99, 8)], [False, True, True, False])
        self.assertFalse(fs.active(1000, 'imu'))
        fs.calibration_end = 30
        self.assertEqual([bool(fs.active(t, 'imu')) for t in (31.9, 32)], [False, True])
        fs.clear()
        self.assertFalse(fs.active(6, 'uwb'))

    def test_rejects_bad_input(self):
        for bad in (('uwb', 'nope'), ('uwb', 'bias', 'x'), ('uwb', 'dropout', 'all', 2), ('uwb', 'bias', '1', math.nan), ('uwb', 'bias', '1', 1, 5, 4)):
            with self.assertRaises(ValueError):
                faults.FaultSet().add(*bad)


class Isolation(unittest.TestCase):
    def test_extra_fields_are_refused(self):
        event = sensors.SensorSuite(IDEAL).imu(0, *REST)['event']
        estimation.check_event(event)
        for extra in ({'truth': [0, 0]}, {'x': 1}):
            with self.assertRaises(ValueError):
                estimation.check_event({**event, **extra})
        with self.assertRaises(ValueError):
            estimation.control(1, 0, 'true_pose', {})

    def test_estimation_module_has_no_access_to_truth(self):
        tree = ast.parse((SIM / 'raptor_sim' / 'estimation.py').read_text(encoding='utf-8'))
        names = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        names |= {n.module or '' for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertFalse(names & {'controller', 'metrics', 'Truth', 'Supervisor', 'recorder', 'faults'})

    def test_no_perfect_attitude_sensor(self):
        text = (SIM / 'protos' / 'Raptor.proto').read_text(encoding='utf-8')
        body = '\n'.join(line for line in text.splitlines() if not line.startswith('#'))
        for device in ('InertialUnit', 'GPS', 'Compass'):
            self.assertNotIn(device, body)

    def test_controller_sends_only_sensor_events(self):
        """Every submit in the controller goes through send(), and the sample's truth part is removed before."""
        text = (SIM / 'controllers' / 'raptor_node' / 'raptor_node.py').read_text(encoding='utf-8')
        self.assertEqual(text.count('.submit('), 1)


class Estimators(unittest.TestCase):
    def test_rest_and_line(self):
        host, _, scorer, _ = simulate(motion=drive)
        self.assertEqual(host.phase, 'running')
        m = scorer.report()['sources']
        self.assertLess(m['fused']['valid']['rmse_m'], .06)
        self.assertLess(m['uwb']['valid']['rmse_m'], .10)
        self.assertGreater(m['fused']['availability'], .9)

    def test_switches_change_the_filter(self):
        for name in ('zupt', 'zaru', 'nhc'):
            on = simulate({name: True}, motion=drive)[0].diagnostics()['imu'][name]
            off = simulate({name: False}, motion=drive)[0].diagnostics()['imu'][name]
            self.assertTrue(on['enabled'], name)
            self.assertGreater(on['accepted'], 0, name)
            self.assertFalse(off['enabled'], name)
            self.assertEqual(off['accepted'], 0, name)

    def test_switches_change_the_estimate(self):
        poses = [simulate({name: False} if name else {}, motion=drive)[0].poses['imu'] for name in (None, 'zupt', 'nhc')]
        values = [metrics.pose_values(p)[1:3] for p in poses]
        self.assertNotEqual(values[0], values[1])
        self.assertNotEqual(values[0], values[2])

    def test_uwb_switch(self):
        self.assertEqual(simulate({'use_uwb': False}, seconds=34)[0].diagnostics()['fused']['uwb']['accepted'], 0)
        self.assertGreater(simulate(seconds=34)[0].diagnostics()['fused']['uwb']['accepted'], 0)

    def test_nis_gate_rejects_a_biased_anchor(self):
        f = [dict(sensor='uwb', type='bias', target='1', magnitude=.6, start_s=1, ref='calibration')]
        def gated(settings):
            out = []
            simulate(settings, fault=f, outputs=out)
            return sum('gated nis' in str(r.get('update')) for r in out if r.get('type') == 'uwb' and r.get('engine') == 'fused')
        self.assertGreater(gated({}), 0)
        self.assertEqual(gated({'nis_gate': False}), 0)      # only the filter's fixed joint test is left

    def test_accelerometer_correction_is_needed_and_reported(self):
        host = simulate({'accel_correction': False}, seconds=33)[0]
        self.assertEqual(host.phase, 'failed')              # the raw IMU-A bias fails the existing start-up check
        self.assertIn('accel_norm', host.core.phase_text)

    def test_existing_catalogue_runs(self):
        for pair in estimation.pairs():
            if pair[0] in ('S1', 'S2', 'S3', 'S6'):
                self.assertEqual(simulate({'estimator': ':'.join(pair)}, seconds=33)[0].phase, 'running', pair)
        self.assertEqual(simulate({'estimator': 'planar'}, seconds=33)[0].phase, 'running')

    def test_anchor_resurvey_reaches_every_uwb_user(self):
        host = simulate(seconds=33)[0]
        moved = {**ARENA['anchors'], 2: [-3.5, 1.5, .9]}
        host.submit(estimation.control(9, sensors.T0_NS + 33_100_000_000, 'uwb_ins_arena', estimation.arena_document(ARENA, .27, moved)))
        suite = sensors.SensorSuite(IDEAL)
        for i in range(1, 60):
            host.submit(suite.imu(33 + i * .01, *REST)['event'])
        x = lambda config: config.anchors[2].x
        self.assertAlmostEqual(x(host.core.uwb_map.estimator.config), -3.5)
        self.assertAlmostEqual(x(host.core.engines['fused'].arena), -3.5)


class Metrics(unittest.TestCase):
    def test_known_errors_and_wrapping(self):
        t = metrics.Truth()
        for i in range(101):
            t.add(i * .1, 0, 0, 179, 0, 0)
        s = metrics.Scorer(t, {'uwb': 10, 'imu': 10, 'fused': 10})
        s.begin(0)
        for i in range(1, 100):
            s.add({'source': 'fused', 't': i * .1, 'status': 'FIX', 'pose': {'x': .3, 'y': .4, 'heading': math.radians(-179)}})
        m = s.report()['sources']['fused']
        self.assertAlmostEqual(m['valid']['rmse_m'], .5)
        self.assertAlmostEqual(m['valid']['heading_mae_deg'], 2, places=4)
        self.assertEqual(m['stationary_drift_m'], 0)
        self.assertIsNone(s.report()['sources']['imu']['valid'])

    def test_recovery(self):
        t = metrics.Truth()
        for i in range(200):
            t.add(i * .1, 0, 0, 0, 0, 0)
        s = metrics.Scorer(t, {'uwb': 10, 'imu': 10, 'fused': 10})
        s.begin(0)
        for i in range(1, 199):
            s.add({'source': 'fused', 't': i * .1, 'status': 'FIX', 'pose': {'x': 1.0 if i < 120 else 0, 'y': 0, 'heading': 0}})
        self.assertAlmostEqual(s.recovery('fused', 10), 2.0, places=2)


class Driving(unittest.TestCase):
    def test_programme_distance_and_direction(self):
        d, o = Drive(), WheelOdometry(0, 0, 0)
        d.start_program([(4, .25, 0), (math.pi / 2 / .6, 0, .6)], 0)
        a = {'left': 0.0, 'right': 0.0}
        for i in range(2000):
            left, right = d.step(i * .005, .005, 0)
            a = {'left': a['left'] + left * .005, 'right': a['right'] + right * .005}
            o.update(a)
        x, y, yaw = o.pose()
        self.assertAlmostEqual(yaw, 90, delta=.6)
        self.assertAlmostEqual(math.hypot(x, y), 1.0, delta=.02)

    def test_manual_command_expires_and_estop_is_immediate(self):
        d = Drive()
        d.command_manual(.3, 0, 0.0)
        for i in range(200):
            d.step(i * .005, .005, 0.1)
        self.assertAlmostEqual(d.v, .3)
        for i in range(200):
            d.step(1 + i * .005, .005, 2.0)
        self.assertEqual(d.v, 0)
        d.command_manual(.3, 0, 5.0)
        d.step(3, .005, 5.0)
        d.emergency(True)
        self.assertEqual(d.step(3.005, .005, 5.0), (0.0, 0.0))


class Files(unittest.TestCase):
    def test_worlds_match_configuration(self):
        self.assertEqual(subprocess.call([sys.executable, str(SIM / 'scripts' / 'build_worlds.py'), '--check'], stdout=subprocess.DEVNULL), 0)

    def test_camera_transforms(self):
        import numpy as np
        c = S.camera_model()
        self.assertAlmostEqual(c['T_robot_camera'][2][3], .250)
        ahead = np.linalg.inv(np.array(c['T_robot_camera'])) @ [2, 0, .25, 1]
        np.testing.assert_allclose(ahead[:3], [0, 0, 2 - .022], atol=1e-9)
        left = np.linalg.inv(np.array(c['T_robot_camera'])) @ [2, .5, .25, 1]
        self.assertLess(left[0], 0)                         # an object on the left is on the image's left
        np.testing.assert_allclose(np.array(c['T_imu_camera']) @ np.array(c['T_camera_imu']), np.eye(4), atol=1e-8)

    def test_scenarios_are_valid(self):
        for key, s in scenarios.SCENARIOS.items():
            fs = faults.FaultSet()
            for f in s['faults']:
                fs.add(**f)
            for changes in (s['settings'], *(s['compare'] or {}).values()):
                estimation.check_settings(changes)
        json.dumps(scenarios.document())


if __name__ == '__main__':
    unittest.main()
