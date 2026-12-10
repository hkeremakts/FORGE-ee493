"""The experimental strapdown algorithm in the fusion core, and what the page says about bad IMU data.

Synthetic data: checks the software, not the sensors. The default (tilt) behaviour is covered by the other
test files; here it is only checked that the new parts leave it alone.
"""
import unittest

from fusion import config as fconfig
from fusion import status
from fusion.ekf import PX, VX
from fusion.estimators import levelled_input
from fusion.report import window
from fusion.synthetic import T0_NS, build
from fusion.tests.test_fusion import ekf, estimates, insert_at_receive_time, run, without
from fusion.timebase import control_event
from odometry import ACC_RAIL_G, Params, Sample, create, q_from_rotation, q_multiply

STRAPDOWN = 'imu.algorithm=strapdown'


def at(seconds):
    return T0_NS + int(seconds * 1e9)


def confirm(seconds, enabled=True, seq=100):
    return control_event(seq, at(seconds), 'rest_confirmation', {'enabled': enabled})


def clip(inputs, start_s, count=1, values=(0.0, 0.0, ACC_RAIL_G)):
    first = next(i for i, e in enumerate(inputs) if e['kind'] == 'imu' and e['t_ns'] > at(start_s))
    hits = [i for i, e in enumerate(inputs) if i >= first and e['kind'] == 'imu'][:count]
    return [dict(e, acc_g=list(values)) if i in hits else e for i, e in enumerate(inputs)]


def events(outputs, what):
    return [o for o in outputs if o.get('what') == what]


class FilterTests(unittest.TestCase):
    def test_heading_rate_is_the_euler_yaw_rate(self):
        # A pure roll of a pitched body turns about the world vertical too, but its yaw stays constant.
        attitude = create([Sample(i * 0.01, 0, 0, 1, 0, 0, 0) for i in range(500)], Params(algorithm='strapdown'))
        attitude.q = q_multiply(q_from_rotation(0, 0.4, 0), q_from_rotation(0.3, 0, 0))
        self.assertAlmostEqual(levelled_input(attitude, Sample(5, 0, 0, 1, 20, 0, 0))[1], 0, places=12)

    def test_zupt_moves_the_position_through_the_covariance(self):
        f = ekf()
        f.predict(2, (0.05, 0), 0)
        before, cross = f.x[PX], f.P[PX][VX]
        self.assertGreater(cross, 0)
        self.assertTrue(f.update_zero_velocity(0.02, 13.82))
        self.assertLess(f.x[PX], before)
        self.assertGreater(f.last_update['gain'][PX][0], 0)

    def test_an_inconsistent_zupt_is_rejected_and_changes_nothing(self):
        f = ekf()
        f.x[VX] = 10
        before = (list(f.x), [list(row) for row in f.P])
        self.assertFalse(f.update_zero_velocity(0.02, 13.82))
        self.assertEqual((f.x, f.P), before)
        self.assertGreater(f.last_update['nis'], 13.82)

    def test_an_unknown_acceleration_adds_its_velocity_step_to_the_uncertainty(self):
        known, unknown = ekf(), ekf()
        known.predict(0.01, (0.1, 0), 0)
        unknown.predict(0.01, (0.1, 0), 0, 20.0)
        self.assertEqual(known.x, unknown.x)
        self.assertAlmostEqual(unknown.P[VX][VX] - known.P[VX][VX], (20.0 * 0.01) ** 2, places=12)


class StrapdownCoreTests(unittest.TestCase):
    def test_a_confirmed_rest_is_logged_and_the_published_position_is_causal(self):
        inputs, _ = build('straight')
        outputs, _ = run(insert_at_receive_time(inputs, [confirm(6)]), STRAPDOWN)
        answer = events(outputs, 'rest_confirmation')[0]
        self.assertEqual((answer['enabled'], answer['in_force'], answer['note']), (True, True, 'confirmed'))
        updates = events(outputs, 'zupt')
        self.assertTrue(updates and all(u['accepted'] and u['source'] == 'operator_confirmed' for u in updates))
        self.assertIn('innovation_covariance', updates[0])
        self.assertIn('ended', events(outputs, 'imu_moving')[-1]['rest'])      # the push ends it by itself
        for o in estimates(outputs, 'imu'):
            self.assertEqual((o['x_m'], o['y_m']), (o['causal_x_m'], o['causal_y_m']))
            self.assertIn('retrospective_x_m', o)

    def test_one_clipped_accelerometer_sample_raises_the_uncertainty_and_goes_on(self):
        inputs, _ = build('straight')
        plain, _ = run(inputs, STRAPDOWN, 'ekf.use_uwb=false')
        outputs, core = run(clip(inputs, 8), STRAPDOWN, 'ekf.use_uwb=false')
        self.assertEqual(core.phase, 'running')
        self.assertEqual(len(events(outputs, 'imu_clipped')), 1)
        self.assertEqual(events(outputs, 'imu_interrupted'), [])
        self.assertGreater(estimates(outputs, 'fused')[-1]['std_x_m'], estimates(plain, 'fused')[-1]['std_x_m'])
        self.assertEqual(estimates(outputs, 'imu')[-1]['clipped_samples'], 1)

    def test_long_clipping_interrupts_until_a_new_start(self):
        inputs, _ = build('straight')
        outputs, core = run(clip(inputs, 8, 20), STRAPDOWN)
        self.assertEqual(core.phase, 'interrupted')
        fault = events(outputs, 'imu_interrupted')[0]
        self.assertFalse(any(o['t_ns'] >= fault['t_ns'] for o in estimates(outputs, 'imu') + estimates(outputs, 'fused')))
        self.assertTrue(any(o['t_ns'] > fault['t_ns'] for o in estimates(outputs, 'uwb')))     # UWB-only goes on
        self.assertTrue(all(m['status'] == 'NO_FIX' for m in core.messages(core.t_ns)))
        self.assertFalse(core.summary()['final']['position_valid_at_end'])
        row = next(r for r in status.conditions(status.facts(core, core.now_s()), 'demo') if r['key'] == 'imu_pose')
        self.assertEqual(row['level'], 'error')
        self.assertIn('ölçüm sınırında', row['text'])                           # the reason, in Turkish

    def test_a_gap_interrupts(self):
        inputs, _ = build('straight')
        inputs = [e for e in inputs if not (e['kind'] == 'imu' and at(8) < e['t_ns'] < at(8.2))]
        _, core = run(inputs, STRAPDOWN)
        self.assertEqual(core.phase, 'interrupted')
        _, core = run(inputs)
        self.assertEqual(core.phase, 'running')                                 # tilt bridges it, as before

    def test_smooth_constant_speed_is_not_taken_for_a_rest(self):
        inputs, _ = build('cruise')
        aided, core = run(inputs, STRAPDOWN)
        alone, other = run(inputs, STRAPDOWN, 'ekf.use_uwb=false')
        self.assertEqual(estimates(aided, 'imu'), estimates(alone, 'imu'))      # IMU-only never sees UWB
        self.assertEqual(events(aided, 'zupt'), [])
        self.assertEqual(core.rejected['uwb_update:gate'], 0)
        self.assertEqual(other.fused.accepted, 0)


class DefaultTests(unittest.TestCase):
    def test_the_default_is_tilt_and_a_rest_confirmation_does_not_touch_it(self):
        self.assertEqual(fconfig.FusionConfig().imu.algorithm, 'tilt')
        inputs, _ = build('straight')
        plain, _ = run(inputs)
        outputs, _ = run(insert_at_receive_time(inputs, [confirm(6)]))
        answer = events(outputs, 'rest_confirmation')
        self.assertFalse(answer[0]['in_force'])
        self.assertIn('refused', answer[0]['note'])
        self.assertEqual([o for o in without(outputs) if o.get('what') != 'rest_confirmation'], without(plain))

    def test_clipping_is_reported_with_the_default_algorithm_too(self):
        inputs, _ = build('straight')
        outputs, core = run(clip(inputs, 8))
        self.assertEqual(core.phase, 'running')
        self.assertEqual(events(outputs, 'imu_clipped'), [])                    # outputs as before 0.2.0
        row = next(r for r in status.conditions(status.facts(core, core.now_s()), 'demo') if r['key'] == 'imu_pose')
        self.assertEqual(row['level'], 'warn')
        self.assertIn('ivmeölçer 1 örnek', row['text'])


class ReportTests(unittest.TestCase):
    def test_a_pose_before_a_fault_is_not_an_end_position(self):
        for what in ('imu_interrupted', 'experiment_interrupted'):
            outputs = [{'kind': 'estimate', 'source': 'imu', 't_ns': 10, 'x_m': 1, 'y_m': 2},
                       {'kind': 'event', 'what': what, 't_ns': 11}]
            with self.subTest(what):
                self.assertEqual(window(outputs, 'imu', 0, 12), [])
                self.assertEqual(len(window(outputs, 'imu', 0, 10)), 1)


if __name__ == '__main__':
    unittest.main()
