"""Regression tests of the experimental adaptive IMU-only profiles and the offline research harness.

Covers: default and existing selections unchanged; the adaptive core with every adaptive component off reproduces S3;
IMU-only replay never reads UWB or truth (no leakage); causality (a prefix of the inputs gives the same outputs);
the profiles are selectable, report diagnostics and stay numerically healthy; the rest-anchored free strapdown and the
multi-window GLRT behave as documented; key synthetic behaviours (lateral slide, turn then long stop, quiet cruise).
Synthetic results are simulations, not hardware evidence.
"""
import math
import copy
import unittest
from unittest import mock

import numpy as np

from fusion import estimator_ui
from fusion.imu_research import benchmark, replay, synthetic as sy
from fusion.uwb_ins import inertial
from fusion.uwb_ins.config import UwbInsConfig
from fusion.uwb_ins.gui_core import ALGORITHM, DEFAULT


def _err(case, tr):
    d = tr.as_dict()
    k = np.clip(np.round(d['t'] / 0.01).astype(int), 0, len(case.p) - 1)
    return d, np.hypot(d['x'] - case.p[k, 0], d['y'] - case.p[k, 1])


class SelectionTests(unittest.TestCase):
    def test_defaults_unchanged_and_profiles_selectable(self):
        self.assertEqual(UwbInsConfig().inertial.algorithm, 'S3_nhc_zupt_zaru')
        self.assertEqual(DEFAULT, ('S3', 'nhc_zupt_zaru'))
        self.assertEqual(estimator_ui.RECOMMENDED, ('S3', 'nhc'))
        self.assertEqual(ALGORITHM[('S3', 'stop_recovery')], 'S3_stop_recovery')
        self.assertEqual(ALGORITHM[('S3', 'adaptive_board')], 'S3_adaptive_board')
        self.assertEqual(ALGORITHM[('S3', 'adaptive_robot')], 'S3_adaptive_robot')
        modes = [m['mode'] for st in estimator_ui.CATALOG if st['id'] == 'S3' for m in st['modes']]
        for mode in ('nhc', 'nhc_zupt_zaru', 'stop_recovery', 'adaptive_board', 'adaptive_robot'):
            self.assertIn(mode, modes)

    def test_adaptive_overrides_are_validated(self):
        cfg = inertial.adaptive_config('S3_adaptive_board', 'lateral_mode=off;iss_max_s=10')
        self.assertEqual((cfg.lateral_mode, cfg.iss_max_s), ('off', 10.0))
        for bad in ('nope=1', 'iss_max_s=abc', 'profile=robot', 'lateral_mode'):
            with self.assertRaises(ValueError):
                inertial.adaptive_config('S3_adaptive_board', bad)
        with self.assertRaises(ValueError):
            inertial.make('S3_nhc_zupt_zaru', inertial.load_profile('B'), 10_000_000, adaptive='lateral_mode=off')


class EquivalenceTests(unittest.TestCase):
    def test_core_off_reproduces_s3_exactly(self):
        """With every adaptive component off, the adaptive navigator is the S3 filter (same numbers)."""
        case = sy.build('Z10', 7)
        alg, sets = benchmark.sets_for('A_core_off')
        a = sy.run_case(case, alg, sets).as_dict()
        b = sy.run_case(case, 'S3_nhc_zupt_zaru').as_dict()
        for key in ('x', 'y', 'yaw', 'vx', 'bax', 'bgz'):
            np.testing.assert_allclose(a[key], b[key], rtol=0, atol=1e-9, err_msg=key)


class LeakageAndCausalityTests(unittest.TestCase):
    def test_imu_only_replay_uses_imu_events_only(self):
        imu, start, t0, arena = replay.session_inputs('cp_r1_20261215_031033')
        self.assertTrue(all(e['kind'] == 'imu' for e in imu))
        self.assertEqual((start['x'], start['y'], start['yaw_deg']), (0.0, 0.0, 0.0))
        with mock.patch('fusion.uwb_ins.engine.UwbInsEngine._uwb', side_effect=AssertionError('UWB used')):
            tr = replay.run_events(imu[:6000], start, arena, 'S3_adaptive_board', t0_ns=t0)
        self.assertIsNone(tr.failed)
        self.assertEqual(replay.config('S3_adaptive_board').mode, 'imu_only')

    def test_synthetic_events_carry_no_truth(self):
        case = sy.build('Z05', 3)
        keys = set().union(*(e.keys() for e in case.events))
        self.assertLessEqual(keys, {'kind', 'seq', 't_ns', 't_recv_ns', 'time_source', 'latency_corr_ns', 'acc_g',
                                    'gyro_dps', 'accel_range_g', 'arrival', 'session', 'read_start_ns'})

    def test_prefix_causality(self):
        """Outputs up to time T do not depend on inputs after T (live and replay share one causal core)."""
        case = sy.build('Z30', 2)
        full = sy.run_case(case, 'S3_adaptive_board').as_dict()
        cut = len(case.events) * 2 // 3
        part = replay.run_events(case.events[:cut], {'source': 'manual', 'x': 0.0, 'y': 0.0, 'yaw_deg': 0.0},
                                 sy.arena_path(), 'S3_adaptive_board', t0_ns=case.events[0]['t_ns']).as_dict()
        n = len(part['t']) - 1
        self.assertGreater(n, 100)
        for key in ('x', 'y', 'yaw', 'p_stat', 'c_lat', 'recovery'):
            np.testing.assert_array_equal(full[key][:n], part[key][:n], err_msg=key)


class ComponentTests(unittest.TestCase):
    def test_rest_anchored_strapdown_cancels_tilt_and_bias_at_anchor(self):
        from algorithms.hybrid_ins.adaptive import RestAnchoredStrapdown
        iss = RestAnchoredStrapdown()
        C = np.eye(3).tolist()
        f_rest = (0.3, -0.2, 9.79)          # tilted / biased rest force, whatever its origin
        iss.anchor(0, C, f_rest, (0.01, 0.0, 0.0))
        for k in range(1, 501):              # 5 s at the same force: no apparent motion
            iss.step(k * 10_000_000, (0.0, 0.0, 0.0), f_rest, 15.0, quiet=True)
        self.assertLess(iss.speed_h, 1e-9)
        for k in range(501, 601):            # 1 s of 0.2 m/s^2 forward: 0.2 m/s
            iss.step(k * 10_000_000, (0.0, 0.0, 0.0), (f_rest[0] + 0.2, f_rest[1], f_rest[2]), 15.0)
        self.assertAlmostEqual(iss.speed_h, 0.2, delta=0.003)
        iss.step(601 * 10_000_000 + 200_000_000, (0.0, 0.0, 0.0), f_rest, 15.0)   # a gap invalidates it
        self.assertFalse(iss.valid)

    def test_glrt_window_separates_rest_from_motion(self):
        from algorithms.hybrid_ins.adaptive import _Window
        rng = np.random.default_rng(1)
        var_a, var_w = 0.011 ** 2, math.radians(0.066) ** 2
        rest, move = _Window(100), _Window(100)
        for _ in range(100):
            f = (rng.normal(0, 0.011), rng.normal(0, 0.011), 9.80665 + rng.normal(0, 0.011))
            rest.push(f, sum(rng.normal(0, math.radians(0.066), 3) ** 2))
            g = (0.3 + rng.normal(0, 0.011), rng.normal(0, 0.011), 9.80665 + rng.normal(0, 0.011))
            move.push(g, math.radians(5.0) ** 2)
        self.assertLess(rest.glrt(9.80665, var_a, var_w), 12.0)
        self.assertGreater(move.glrt(9.80665, var_a, var_w), 100.0)


class BehaviourTests(unittest.TestCase):
    """Synthetic simulations (MPU6500-like noise/bias, not hardware evidence)."""

    def test_lateral_slide_board(self):
        case = sy.build('Z05', 11)
        _, e_s3 = _err(case, sy.run_case(case, 'S3_nhc_zupt_zaru'))
        d, e_ab = _err(case, sy.run_case(case, 'S3_adaptive_board'))
        self.assertLess(e_ab[-1], 0.25)
        self.assertLess(e_ab[-1], e_s3[-1])

    def test_turn_then_long_stop_recovers(self):
        case = sy.build('Z28', 11)
        _, e_s3 = _err(case, sy.run_case(case, 'S3_nhc_zupt_zaru'))
        for alg in ('S3_adaptive_board', 'S3_adaptive_robot'):
            tr = sy.run_case(case, alg)
            d, e = _err(case, tr)
            self.assertLess(e.max(), 1.0, alg)
            self.assertLess(e.max(), 0.5 * e_s3.max(), alg)
            self.assertEqual(tr.counts.get('zupt_released_timeout', 0), 0, alg)   # not the 10 s S3 fallback

    def test_jolt_before_stop_invalidates_iss_and_stays_bounded(self):
        # A +-1 g spike 0.3 s before the final stop (hand bump): the free strapdown must be invalidated, not trusted.
        case = sy.build('Z28', 11)
        rest = np.asarray(case.rest)
        t_stop = case.t_truth[np.flatnonzero(np.diff(rest.astype(int)) == 1)[-1] + 1]
        ev = copy.deepcopy(case.events)
        i = min(range(len(ev)), key=lambda k: abs((ev[k]['t_ns'] - sy.T_BASE_NS) * 1e-9 - sy.PREFIX_S - (t_stop - 0.3)))
        ev[i]['acc_g'][2] += 1.0
        ev[i + 1]['acc_g'][2] -= 1.0
        jolt = sy.SyntheticCase(case.scenario, case.seed, ev, case.t_truth, case.p, case.v, case.yaw, case.rest,
                                case.errors)
        _, e_s3 = _err(jolt, sy.run_case(jolt, 'S3_nhc_zupt_zaru'))
        for alg in ('S3_adaptive_board', 'S3_adaptive_robot'):
            tr = sy.run_case(jolt, alg)
            _, e = _err(jolt, tr)
            self.assertGreater(tr.counts.get('iss_invalidated', 0), 0, alg)
            self.assertLess(e.max(), 1.0, alg)
            self.assertLess(e.max(), 0.5 * e_s3.max(), alg)

    def test_straight_move_and_rest_not_degraded(self):
        for key in ('Z03', 'Z01'):
            case = sy.build(key, 11)
            _, e_s3 = _err(case, sy.run_case(case, 'S3_nhc_zupt_zaru'))
            for alg in ('S3_adaptive_board', 'S3_adaptive_robot'):
                _, e = _err(case, sy.run_case(case, alg))
                self.assertLess(e[-1], max(0.05, 2.0 * e_s3[-1]), (key, alg))

    def test_diagnostics_and_numerics(self):
        case = sy.build('Z30', 5)
        tr = sy.run_case(case, 'S3_adaptive_robot')
        self.assertIsNone(tr.failed)
        d = tr.as_dict()
        self.assertTrue(np.all(np.isfinite(d['x'])))
        self.assertEqual(tr.counts.get('psd_violations', 0), 0)
        self.assertTrue(set(np.unique(d['recovery'])) <= set(range(6)))
        self.assertTrue(np.all((d['p_stat'] >= 0) & (d['p_stat'] <= 1)))


if __name__ == '__main__':
    unittest.main()
