import unittest

import numpy as np

from fusion.uwb_ins.demo1_motion import reconstruct, score, quarter_turns, peak_displacement
from fusion.uwb_ins.demo1_legs import raw_stats


class MotionTests(unittest.TestCase):
    def test_fixed_horizon_uses_elapsed_time(self):
        t = np.array([0., .1, .3, 1.])
        xy = np.column_stack((3*t, 4*t))
        self.assertEqual(peak_displacement(t, xy, .2), 1.)
        self.assertEqual(peak_displacement(t, xy, 1.), 5.)
        self.assertIsNone(peak_displacement(t, xy, 2.))

    def test_quarter_turn_sign_and_radius(self):
        xy = np.array([[1., 2.], [0., -3.]])
        variants = quarter_turns(xy)
        np.testing.assert_array_equal(variants[-90], [[2., -1.], [-3., 0.]])
        for angle, points in variants.items():
            np.testing.assert_allclose(np.linalg.norm(points, axis=1), np.linalg.norm(xy, axis=1))
            undo = -angle if abs(angle) == 90 else angle
            np.testing.assert_array_equal(quarter_turns(points)[undo], xy)

    def test_raw_stats_separate_full_scale_samples_at_second_boundary(self):
        full = 32767 / 16384
        events = [dict(t_ns=t, gyro_dps=[0, 0, g], acc_g=[0, 0, z])
                  for t, g, z in [(10, 1, full), (20, 3, 1.99), (1000000010, 9, full)]]
        self.assertEqual(raw_stats(events, 10, 0), [2., full, 1])

    def test_constant_acceleration_drift_and_endpoint_preservation(self):
        t = np.array([0., .1, .2, .3, .4])
        xy = np.array([[1., 1.], [2., 0.], [5., -3.], [1., 1.], [2., 2.]])
        original = xy.copy()
        out = reconstruct(t, xy, [True, False, False, False, False], [0, 0, 0, 1, 1])
        np.testing.assert_allclose(out[:4], np.ones((4, 2)))
        np.testing.assert_array_equal(out[4], xy[4])
        np.testing.assert_array_equal(xy, original)

    def test_gap_reset_and_missing_evidence(self):
        xy = np.eye(4, 2)
        for times, rest, counts in [
                ([0., .1, .5, .6], True, [0, 0, 0, 1]),
                ([0., .1, .2, .3], False, [0, 0, 0, 1]),
                ([0., .1, .2, .3], True, [1, 1, 1, 0]),
                ([0., .1, .2, .3], True, [0, 0, 0, 0])]:
            result = reconstruct(np.array(times), xy, [rest, False, False, False], counts)
            np.testing.assert_array_equal(result, xy)

    def test_leg_errors_cancel_carried_offset(self):
        result = score(np.arange(3.), np.array([[1., 0], [2., 0], [3., 0]]),
                       [(0, 1), (2, 3)], [(0, 0), (2, 0)], [(0, 2)], np.array([[.5, 1.5, 0]]))
        self.assertEqual(result['leg_error_xy_m'], [[1., 0.], [0., 0.]])
        self.assertEqual(result['moving_uwb_rms_m'], 0.)
