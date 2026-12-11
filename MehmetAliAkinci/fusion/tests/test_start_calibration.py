"""Reject a disturbed start before publishing IMU/fused positions (synthetic input)."""
import unittest

from fusion.synthetic import T0_NS, build
from fusion.tests.test_fusion import run, estimates


class StartCalibrationTests(unittest.TestCase):
    def stream(self, field=None, axis=0):
        inputs, _ = build('static')
        short = [e for e in inputs if e['t_ns'] < T0_NS + 6_000_000_000]
        n = 0
        for e in short:
            if e['kind'] == 'imu' and e['t_ns'] < T0_NS + 5_000_000_000 and field:
                e[field] = list(e[field])
                e[field][axis] += (1 if n % 2 else -1) * (2 if field == 'gyro_dps' else 0.05)
                n += 1
        return short

    def assert_refused(self, outputs, core):
        self.assertEqual(core.phase, 'failed')
        self.assertTrue(any(e.get('what') == 'start_failed' for e in outputs))
        self.assertFalse(estimates(outputs, 'imu'))
        self.assertFalse(estimates(outputs, 'fused'))
        self.assertTrue(estimates(outputs, 'uwb'))

    def test_motion_on_each_gyro_axis_is_refused_for_legacy_algorithms(self):
        for algorithm in ('tilt', 'yaw'):
            for axis in range(3):
                with self.subTest(algorithm=algorithm, axis=axis):
                    self.assert_refused(*run(self.stream('gyro_dps', axis), 'imu.algorithm=' + algorithm))

    def test_acceleration_disturbance_on_each_axis_is_refused(self):
        for axis in range(3):
            with self.subTest(axis=axis):
                self.assert_refused(*run(self.stream('acc_g', axis)))

    def test_quiet_start_is_still_accepted(self):
        outputs, core = run(self.stream())
        self.assertEqual(core.phase, 'running')
        self.assertTrue(estimates(outputs, 'imu'))
        self.assertTrue(estimates(outputs, 'fused'))
