"""S3 stop recovery. Synthetic samples only, no dependence on local recordings."""
import tempfile
import unittest
from types import SimpleNamespace

from fusion import estimator_ui
from fusion.tests.helpers import live_arena
from fusion.uwb_ins.config import UwbInsConfig
from fusion.uwb_ins.engine import UwbInsEngine
from fusion.uwb_ins.gui_core import ALGORITHM, DEFAULT, supported_pairs
from algorithms.hybrid_ins.navigator import StopRecovery, TurnStop, stop_gravity_model
from localization.coordinate_system import load_config


class TurnStopTests(unittest.TestCase):
    def turn(self, rate=1.5):
        gate = TurnStop()
        gate.update(0, 0, True, True, 0, False)
        for i in range(1, 101):
            gate.update(i * 10**7, rate, False, False, .15, False)
        gate.update(1010_000_000, 0, True, False, .21, False)
        return gate

    def test_both_turn_directions_and_gate_retry(self):
        for rate in (1.5, -1.5):
            gate = self.turn(rate)
            gate.update(2000_000_000, 0, True, False, .25, False)
            self.assertFalse(gate.active)
            gate.update(2010_000_000, 0, True, False, .25, False)
            self.assertTrue(gate.active)
            gate.update(2110_000_000, 0, True, False, .22, False)
            self.assertTrue(gate.active)
            gate.update(2120_000_000, 0, False, False, .22, False)
            self.assertFalse(gate.active)

    def test_cruise_small_turn_and_gap_do_not_release(self):
        for rate, speed, gap in [(1.5, .21, False), (.3, .26, False), (1.5, .26, True)]:
            gate = self.turn(rate)
            gate.update(2010_000_000, 0, True, False, speed, gap)
            self.assertFalse(gate.active)
            gate.update(3010_000_000, 0, True, False, .4, False)
            self.assertFalse(gate.active)


class StopEvidenceTests(unittest.TestCase):
    def test_accel_bias_limit_scales_only_bias_and_keeps_joseph_covariance(self):
        import numpy as np
        from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater, Measurement
        p = np.eye(15)
        p[12:, 4] = p[4, 12:] = [.12, -.16, .15]
        h = np.eye(15)[4:5]
        for name in ('nhc', 'zupt', 'stop_gravity', 'zaru', 'position'):
            for enabled in (False, True):
                cov = SimpleNamespace(P=p.copy())
                u = ErrorStateUpdater(cov, limit_accel_bias=enabled)
                m = Measurement(name, [2.], [0.], h, [[1.]])
                _, dx = u.update(m)
                limited = enabled and name != 'position'
                expected = p[:, 4].copy()
                if limited:
                    expected[12:] *= .01 / .25
                np.testing.assert_allclose(dx, expected)
                self.assertEqual(u.stats[name].get('bias_limited', 0), int(limited))
                k = expected[:, None] / 2
                a = np.eye(15) - k @ h
                np.testing.assert_allclose(cov.P, a @ p @ a.T + k @ k.T)
                self.assertTrue(u.check_psd())

    def test_accel_bias_limit_scope(self):
        flag = 'inertial.limit_accel_bias=true'
        self.assertFalse(UwbInsConfig().inertial.limit_accel_bias)
        for settings in ([flag], ['mode=imu_only', flag], ['inertial.limit_accel_bias=1']):
            with self.assertRaises(ValueError):
                UwbInsConfig().with_set(settings)
        cfg = UwbInsConfig().with_set(['mode=imu_only', 'inertial.algorithm=S3_stop_recovery', flag])
        self.assertTrue(cfg.inertial.limit_accel_bias)

    def test_nhc_consider_tilt_only(self):
        import numpy as np
        from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater, Measurement
        p = np.eye(15)
        p[6:9, 4] = p[4, 6:9] = [.2, .3, .4]
        h = np.eye(15)[4:5]
        cov = SimpleNamespace(P=p)
        updater = ErrorStateUpdater(cov)
        m = Measurement('nhc', [1.], [0.], h, [[1.]])
        _, dx = updater.update(m, protect_nhc_tilt=True)
        np.testing.assert_allclose(dx[6:9], [0., 0., .2])
        self.assertAlmostEqual(dx[4], .5)
        a = np.eye(15) - dx[:, None] @ h
        np.testing.assert_allclose(cov.P, a @ p @ a.T + np.outer(dx, dx))
        self.assertTrue(updater.check_psd())
        with self.assertRaises(ValueError):
            updater.update(Measurement('zupt', [1.], [0.], h, [[1.]]), protect_nhc_tilt=True)
        with self.assertRaises(ValueError):
            UwbInsConfig().with_set(['inertial.protect_nhc_tilt=true'])

    def test_linear_tilt_sensitivity(self):
        import numpy as np
        from fusion.uwb_ins.demo1_tilt import tilt_effect
        angle, dv = tilt_effect([3., 3.5, 5.], [10.]*3, [.1, -.2, 10.])
        np.testing.assert_allclose(dv, [.1, -.2])
        self.assertAlmostEqual(angle, np.degrees(np.arctan(np.sqrt(.05)/10)))
        with self.assertRaises(ValueError):
            tilt_effect([1., 1.], [10., 10.], [0., 0., 10.])

    def test_stop_limit_is_opt_in_and_excludes_other_measurements(self):
        import numpy as np
        from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater, Measurement
        p = np.eye(15)
        p[:2, 4] = p[4, :2] = [.3, .4]
        for name in ('zupt', 'stop_gravity', 'zaru', 'nhc', 'position'):
            for enabled, tilt in ((False, True), (True, False), (True, True)):
                cov = SimpleNamespace(P=p.copy())
                u = ErrorStateUpdater(cov, limit_stop_xy=enabled)
                m = Measurement(name, [0.], [-2.], np.eye(15)[4:5], [[1.]])
                _, dx = u.update(m, tilt_only=tilt)
                limited = enabled and tilt and name in ('zupt', 'stop_gravity')
                self.assertAlmostEqual(np.linalg.norm(dx[:2]), .30 if limited else .50)
                self.assertAlmostEqual(dx[4], .60 if limited else 1.)
                self.assertEqual(u.stats[name].get('xy_limited', 0), int(limited))
                self.assertTrue(u.check_psd())

    def test_stop_limit_config(self):
        settings = ['inertial.algorithm=S3_stop_recovery', 'inertial.limit_stop_xy=true']
        self.assertFalse(UwbInsConfig().inertial.limit_stop_xy)
        for invalid in (settings, ['mode=imu_only', settings[1]], ['inertial.limit_stop_xy=1']):
            with self.assertRaises(ValueError):
                UwbInsConfig().with_set(invalid)
        self.assertTrue(UwbInsConfig().with_set(['mode=imu_only'] + settings).inertial.limit_stop_xy)

    def test_nhc_limit_requires_explicit_experimental_imu_mode(self):
        settings = ['inertial.algorithm=S3_stop_recovery', 'inertial.limit_nhc_xy=true']
        self.assertFalse(UwbInsConfig().inertial.limit_nhc_xy)
        for invalid in (settings, ['mode=imu_only', settings[1]], ['inertial.limit_nhc_xy=1']):
            with self.assertRaises(ValueError):
                UwbInsConfig().with_set(invalid)
        self.assertTrue(UwbInsConfig().with_set(['mode=imu_only'] + settings).inertial.limit_nhc_xy)

    def test_nhc_limits_xy_by_scaling_full_gain_and_covariance_update(self):
        import numpy as np
        from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater, Measurement
        p = np.eye(15)
        p[:2, 4] = p[4, :2] = [.3, .4]
        h = np.eye(15)[4:5]
        m = Measurement('nhc', [0.], [-2.], h, [[1.]])
        def apply(limit, gate=None):
            cov = SimpleNamespace(P=p.copy())
            updater = ErrorStateUpdater(cov)
            _, dx = updater.update(m, gate=gate, nhc_xy_limit_m=limit)
            return dx, cov.P
        base, original = apply(None)
        dx, updated = apply(.2)
        np.testing.assert_allclose(dx[:2], [.12, .16])
        np.testing.assert_allclose(dx, .4 * base)
        gain = dx[:, None] / 2
        a = np.eye(15) - gain @ h
        np.testing.assert_allclose(updated, a @ p @ a.T + gain @ gain.T)
        self.assertGreater(np.linalg.eigvalsh(updated).min(), 0)
        small, unchanged = apply(1.)
        np.testing.assert_array_equal(small, base)
        np.testing.assert_array_equal(unchanged, original)
        rejected, untouched = apply(.2, gate=.1)
        self.assertIsNone(rejected)
        np.testing.assert_array_equal(untouched, p)

    def test_gravity_jacobian_and_segment_covariance(self):
        import numpy as np
        from algorithms.baseline_ins import quaternion as quat
        q = quat.exp_rotation_vector((.08, -.04, .6))
        state = SimpleNamespace(q=q, ba_ins=(.02, -.01, .03))
        force = np.array([.1, .2, 9.8])
        meas, extra = stop_gravity_model(state, force, 4.)
        self.assertGreaterEqual(np.linalg.eigvalsh(extra).min(), -1e-12)
        self.assertEqual(extra[8, 8], 0.)
        self.assertGreater(extra[0, 3], 0.)
        for i in (6, 7, 8, 12, 13, 14):
            step = np.eye(15)[i] * 1e-6
            def predicted(d):
                rot = quat.multiply(quat.exp_rotation_vector(d[6:9]), q)
                return (np.asarray(quat.to_matrix(rot)) @ (force - state.ba_ins - d[12:]))[:2]
            np.testing.assert_allclose(meas.H[:, i], (predicted(step)-predicted(-step))/2e-6, atol=1e-8)

    def setUp(self):
        self.guard = StopRecovery()

    def sample(self, ms, *, peak=False, quiet_ms=None, ax=0.0, vz=0.0, gap=False):
        sample = SimpleNamespace(t_sensor_ns=ms * 1_000_000, accel_m_s2=(0, 0, 11.5 if peak else 9.8),
                                 quality=SimpleNamespace(missing_before=int(gap)))
        det = SimpleNamespace(stationary=quiet_ms is not None, stationary_duration_s=(quiet_ms or 0) / 1000)
        self.guard.update(sample, det, (ax, 0, 0), 9.8, vz)
        return self.guard.active

    def test_quiet_drift_and_single_spike_do_not_release(self):
        for peak_times in ([], [10], [10, 200], [0, 10]):
            self.guard.reset()
            for t in peak_times:
                self.sample(t, peak=True)
            # Last case is deliberately too late to reuse the disturbance.
            start = 3500 if peak_times == [0, 10] else 800
            for i in range(0, 1100, 10):
                self.assertFalse(self.sample(start + i, quiet_ms=i, ax=.12))

    def test_requires_persistent_stop_and_residual(self):
        self.sample(0, peak=True)
        self.sample(10, peak=True)
        for i in range(0, 500, 10):
            self.assertFalse(self.sample(800 + i, quiet_ms=i))
        self.assertTrue(self.sample(1300, quiet_ms=500, vz=.17))
        self.assertTrue(self.sample(1310, quiet_ms=510))  # latch through innovation gate retries
        self.assertFalse(self.sample(1320))
        self.assertFalse(self.sample(2300, quiet_ms=400, ax=.12))

    def test_motion_or_gap_cancels_evidence(self):
        for gap in (True, False):
            self.guard.reset()
            self.sample(0, peak=True)
            self.sample(10, peak=True)
            self.assertFalse(self.sample(900, quiet_ms=200, ax=.12))
            self.assertFalse(self.sample(910, gap=gap))
            self.assertFalse(self.sample(2000, quiet_ms=500, ax=.12))


class StopEngineTests(unittest.TestCase):
    def engine(self, algorithm):
        cfg = UwbInsConfig().with_set(['mode=imu_only', 'inertial.algorithm=' + algorithm])
        with tempfile.TemporaryDirectory() as tmp:
            arena = load_config(live_arena(tmp))
        return UwbInsEngine(cfg, arena, dict(source='manual', x=0, y=0, yaw_deg=0))

    def feed(self, engine, n, ax=0.0, az=9.89, turn=0.0):
        # Invert calibration profile B so the body receives the requested SI values.
        acc = [(ax * 1.00174802 + .416504) / 9.80665, .080752 / 9.80665,
               (az * 1.02279698 + .277667) / 9.80665]
        for _ in range(n):
            self.seq += 1
            engine.submit(dict(kind='imu', seq=self.seq, t_ns=10**12 + self.seq * 10**7,
                               acc_g=acc, gyro_dps=[1.0, -.5, .8 + turn]))
        self.assertIsNone(engine.failed)
        return engine.filter.motion_diagnostics()

    def test_opt_in_recovers_through_eskf_without_hard_reset(self):
        pair = ('S3', 'stop_recovery')
        self.assertIn(pair, supported_pairs())
        self.assertIn(pair, estimator_ui._pairs())
        self.assertEqual(DEFAULT, ('S3', 'nhc_zupt_zaru'))
        for choice in (DEFAULT, pair):
            self.seq = 0
            eng = self.engine(ALGORITHM[choice])
            self.feed(eng, 3400)
            self.feed(eng, 12, az=11.6, turn=15)
            self.feed(eng, 10, turn=15)
            eng.filter.nav.state.v = (.75, 0, .15)
            during = self.feed(eng, 40, turn=15)
            self.assertFalse(during['stationary'])
            self.assertEqual(during['counts']['zupt_guard_released'], 0)
            end = self.feed(eng, 290, ax=.12)
            self.assertTrue(end['stationary'])
            self.assertEqual(end['counts']['hard_resets'], 0)
            if choice == pair:
                self.assertEqual(end['counts']['stop_gravity_accepted'], 1)
                self.assertEqual(end['counts']['psd_violations'], 0)
                self.assertEqual(end['counts']['zupt_guard_released'], 1)
                self.assertGreater(end['counts']['zupt_accepted'], during['counts']['zupt_accepted'])
                self.assertLess(end['speed_mps'], .2)
            else:
                self.assertNotIn('stop_gravity_accepted', end['counts'])
                self.assertEqual(end['counts']['zupt_guard_released'], 0)
                self.assertGreater(end['speed_mps'], .5)

    def test_external_update_invalidates_free_drift_segment(self):
        import numpy as np
        from algorithms.zupt_zaru_ins.eskf import Measurement
        self.seq = 0
        eng = self.engine('S3_stop_recovery')
        self.feed(eng, 3400)
        self.feed(eng, 12, az=11.6, turn=15)
        nav = eng.filter.nav
        self.assertIsNotNone(nav._last_rest_ns)
        fix = Measurement('external_xy', [0, 0], nav.state.p[:2], np.eye(2, 15), np.eye(2))
        self.assertTrue(nav.apply_measurement(fix).accepted)
        self.assertIsNone(nav._last_rest_ns)
        nav.state.v = (.75, 0, .15)
        end = self.feed(eng, 270, ax=.12)
        self.assertEqual(end['counts']['stop_gravity_accepted'], 0)

    def test_smooth_forward_cruise_stays_guarded(self):
        self.seq = 0
        eng = self.engine('S3_stop_recovery')
        self.feed(eng, 3400)
        self.feed(eng, 100, ax=.5)
        early = self.feed(eng, 120)
        end = self.feed(eng, 400)
        self.assertTrue(end['stationary'])  # IMU motion statistics alone cannot distinguish cruising
        self.assertGreater(end['speed_mps'], .3)
        self.assertEqual(end['counts']['zupt_guard_released'], 0)
        self.assertEqual(end['counts']['stop_gravity_accepted'], 0)
        self.assertEqual(end['counts']['zupt_accepted'], early['counts']['zupt_accepted'])
        self.assertGreater(end['counts']['zupt_speed_guard'], early['counts']['zupt_speed_guard'])

    def test_post_turn_smooth_cruise_stays_guarded(self):
        self.seq = 0
        eng = self.engine('S3_stop_recovery')
        self.feed(eng, 3400)
        self.feed(eng, 300, turn=30)
        self.feed(eng, 100, ax=.5)
        end = self.feed(eng, 400)
        self.assertTrue(end['stationary'])
        self.assertGreater(end['speed_mps'], .3)
        self.assertGreater(end['counts']['zupt_speed_guard'], 0)
        self.assertEqual(end['counts']['turn_stop_released'], 0)

    def test_growing_post_turn_speed_uses_normal_zupt(self):
        self.seq = 0
        eng = self.engine('S3_stop_recovery')
        self.feed(eng, 3400)
        self.feed(eng, 300, turn=30)
        nav = eng.filter.nav
        nav.state.v = (0., .22, 0.)
        early = self.feed(eng, 145, ax=.035)
        self.assertEqual(early['counts']['turn_stop_released'], 0)
        end = self.feed(eng, 220, ax=.035)
        self.assertEqual(end['counts']['turn_stop_released'], 1)
        self.assertGreater(end['counts']['zupt_accepted'], early['counts']['zupt_accepted'])
        self.assertLess(end['speed_mps'], .04)
        self.assertEqual(end['counts']['hard_resets'], 0)

    def test_stationary_gain_is_local_to_recovery_and_preserves_turns(self):
        for algorithm in ('S3_nhc_zupt_zaru', 'S3_stop_recovery'):
            self.seq = 0
            eng = self.engine(algorithm)
            self.feed(eng, 3400)
            nav = eng.filter.nav
            self.assertEqual(nav.stationary_tilt_only, algorithm == 'S3_stop_recovery')
            if not nav.stationary_tilt_only:
                continue
            from algorithms.baseline_ins.quaternion import to_euler
            import math
            self.feed(eng, 200, turn=30)
            self.feed(eng, 180)
            before = math.degrees(to_euler(nav.state.q)[2])
            self.assertAlmostEqual(before, 60, delta=1)
            # Deliberately correlate vertical rotation with velocity and gyro bias.
            # A large velocity innovation forces the gated retry path.
            import numpy as np
            nav.covariance.P = np.eye(15) * .0001
            nav.covariance.P[8, 3] = nav.covariance.P[3, 8] = .00004
            nav.covariance.P[8, 11] = nav.covariance.P[11, 8] = .00004
            nav.state.v = (1.0, 0., 0.)
            nav.stop_recovery.active = True
            nav._zupt_gated_run = nav._zupt_recover_n - 1
            self.assertTrue(nav._zupt(nav.state.t_ns))
            self.assertEqual(nav._zupt_res.reason, 'recovered')
            self.assertEqual(nav._zupt_res.dx[8], 0.)
            self.assertLess(abs(nav.state.v[0]), .02)
            nav._zaru_k = nav._zaru_n
            nav._zaru_sum = [0., 0., .001 * nav._zaru_k]
            self.assertTrue(nav._zaru(nav.state.t_ns))
            self.assertEqual(nav._zaru_res.dx[8], 0.)
            self.assertNotEqual(nav._zaru_res.dx[11], 0.)
            self.assertAlmostEqual(math.degrees(to_euler(nav.state.q)[2]), before, delta=.01)
            self.assertTrue(nav.updater.check_psd())
