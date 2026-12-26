"""Engine heading continuity, NHC gain and invalidation regression tests."""
import math
from types import SimpleNamespace
import unittest

import numpy as np

from fusion.tests.helpers import ARENA, load_config
from fusion.uwb_ins.config import UwbInsConfig
from fusion.uwb_ins.engine import UwbInsEngine
from fusion.uwb_ins.gui_core import UwbInsCore
from fusion.config import FusionConfig
from algorithms.zupt_zaru_ins.eskf import ErrorStateUpdater, Measurement


class TurnIntegrity(unittest.TestCase):
    def engine(self, yaw=0, mode='imu_only', algorithm='S3_stop_recovery'):
        cfg = UwbInsConfig().with_set(['mode=' + mode, 'inertial.algorithm=' + algorithm])
        return UwbInsEngine(cfg, load_config(ARENA), dict(source='manual', x=0, y=0, yaw_deg=yaw))

    def test_full_turns_both_directions_from_nonzero_heading(self):
        for mode, sign in [('imu_only', 1), ('fused', -1)]:
            eng = self.engine(170*sign, mode)
            eng.t0_ns = 0
            eng.filter.started = True
            eng.filter.motion_diagnostics = lambda: None
            for step in range(73):
                angle = sign*(170 + 10*step)
                yaw = (angle+180) % 360 - 180
                eng.filter.pose = lambda: dict(x=0, y=0, tag_x=0, tag_y=0,
                                              yaw=math.radians(yaw), sigma_h=None)
                rec = eng._estimate(step*100_000_000)
                self.assertEqual(rec['turn_deg'], sign*step*10)
                self.assertEqual(rec['yaw_unwrapped_deg'], angle)
                self.assertAlmostEqual(math.cos(math.radians(rec['yaw_deg'])), math.cos(math.radians(yaw)))
            core = UwbInsCore.__new__(UwbInsCore)
            core.config, core.mode = FusionConfig(), 'live'
            rec['data_t_s'] = 1
            self.assertEqual(core._pose('imu', 1, rec)['details']['turn_deg'], sign*720)
            self.assertIsNone(core._pose('imu', 10, rec)['details']['turn_deg'])

    def test_weak_heading_gain_is_persistent_directional_and_covariance_consistent(self):
        cov = SimpleNamespace(P=np.eye(15))
        u = ErrorStateUpdater(cov)
        H = np.eye(15)[[8]]
        for i, sign, limited in [(0, 1, False), (1, 1, False), (2, 1, False), (3, 1, True),
                                 (4, -1, False), (5, -1, False), (6, -1, False), (10, -1, False)]:
            before = cov.P[8, 8]
            meas = Measurement('nhc', [sign], [0], H, [[1.]])
            _, dx = u.update(meas, i*100_000_000, nhc_yaw_limit_rad=.01)
            gain = .01 if limited else before/(before+1)
            self.assertAlmostEqual(dx[8], sign*gain)
            self.assertAlmostEqual(cov.P[8, 8], (1-gain)**2 * before + gain**2)
        self.assertFalse(self.engine(algorithm='S3_nhc_zupt_zaru').filter.nav.limit_slow_nhc_yaw)
        self.assertTrue(self.engine().filter.nav.limit_slow_nhc_yaw)

    def test_gap_and_gyro_saturation_never_publish_a_frozen_pose(self):
        for reason in ['gap_too_large', 'gyro_saturation']:
            eng = self.engine()
            records = []
            for n in range(3120):
                gap = 10 if n >= 3050 and reason == 'gap_too_large' else 0
                gz = 32767/131 if n == 3050 and reason == 'gyro_saturation' else 0
                records.extend(eng.submit(dict(kind='imu', seq=n, t_ns=10**12+(n+gap)*10**7,
                                               accel_range_g=4, gyro_dps=[0., 0., gz],
                                               acc_g=[.04247, .00823, 1.0598])))
            records.extend(eng.finish())
            self.assertTrue(any('turn_deg' in row for row in records))
            self.assertIn(reason, eng.failed)
            final = [row for row in records if row['type']=='estimate'][-1]
            self.assertEqual(final['status'], 'INVALID')
            self.assertNotIn('yaw_deg', final)
            self.assertNotIn('x', final)
