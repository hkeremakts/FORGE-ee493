"""Local synthetic raw-input / station HTTP regression; never hardware evidence."""
import json
import tempfile
import shutil
import subprocess
from pathlib import Path
import unittest
import urllib.request

from fusion.config import FusionConfig
from fusion.uwb_ins.config import UwbInsConfig
from fusion.uwb_ins.engine import UwbInsEngine
from fusion.uwb_ins.gui_core import UwbInsCore
from fusion.station import Station
from fusion.web import FusionServer
from fusion.tests.helpers import live_arena
from localization.coordinate_system import load_config


class LiveDiagnosticPathTest(unittest.TestCase):
    def test_raw_stationary_modes_and_invalid_http_path(self):
        with tempfile.TemporaryDirectory() as folder:
            arena_path = live_arena(folder)
            arena = load_config(arena_path)
            for algorithm in ('S3_nhc', 'S3_nhc_zupt_zaru', 'S6_deterministic'):
                with self.subTest(algorithm=algorithm):
                    cfg = UwbInsConfig().with_set(['mode=imu_only', 'inertial.algorithm=' + algorithm])
                    engine = UwbInsEngine(cfg, arena, dict(source='manual', x=0, y=0, yaw_deg=0))
                    # Profile B inverse: known constant specific force, nonzero raw gyro bias.
                    acc = [0.416504/9.80665, 0.080752/9.80665,
                           (9.80665*1.02279698+0.277667)/9.80665]
                    records = []
                    for i in range(3500):
                        records += engine.submit(dict(kind='imu', seq=i, t_ns=10**12+i*10**7,
                                                      acc_g=acc, gyro_dps=[1., -0.5, 0.8]))
                    records += engine.finish()
                    self.assertIsNone(engine.failed)
                    motion = engine.filter.motion_diagnostics()
                    self.assertTrue(motion['stationary'])
                    self.assertLess(motion['speed_mps'], 1e-6)
                    self.assertLess(motion['detector_stats_si']['gyro_rms'], 1e-8)
                    for name in ('zupt', 'zaru'):
                        if algorithm == 'S3_nhc':
                            self.assertEqual(motion[name]['reason'], 'disabled_by_mode')
                            self.assertEqual(motion['counts'][name+'_accepted'], 0)
                        else:
                            self.assertGreater(motion['counts'][name+'_accepted'], 0)
                    # Cross the actual covariance threshold in the real engine, not a fabricated GUI record.
                    engine.filter.nav.covariance.P[0, 0] = 100.
                    engine.filter.nav.state.p = (12., 13., 0.)
                    t = engine.last_imu_t
                    record = engine._estimate(t)
                    self.assertEqual(record['status'], 'INVALID')
                    self.assertGreater(record['sigma_h_m'], 6.62)
                    core = UwbInsCore.__new__(UwbInsCore)
                    core.config, core.mode = FusionConfig(), 'live'
                    record['data_t_s'] = record['t_s']
                    station = Station('unused', arena_path=arena_path)
                    # Same station ingestion and /state serialization used by the live page; no link thread.
                    server = FusionServer(('127.0.0.1', 0), station)
                    server.start()
                    try:
                        for x in (12., 14.):
                            engine.filter.nav.state.p = (x, 13., 0.)
                            record = engine._estimate(t)
                            record['data_t_s'] = record['t_s']
                            pose = core._pose('imu', record['t_s'] + .1, record)
                            station._take(pose)
                            with urllib.request.urlopen('http://127.0.0.1:%s/state' % server.server_address[1]) as response:
                                doc = json.load(response)
                            received = next(p for p in doc['poses'] if p['source'] == 'imu')
                            self.assertIsNone(received['pose'])
                            self.assertFalse(received['details']['valid'])
                            self.assertEqual(received['details']['diagnostic_pose']['x'], x)
                            self.assertEqual(received['details']['motion']['stationary'], True)
                            self.assertEqual(station.hub.trails(), {})
                            if shutil.which('node'):
                                page = (Path(__file__).parents[1] / 'web/index.html').read_text(encoding='utf-8')
                                script = page.split('<script>')[1].split('</script>')[0]
                                js = "const assert=require('node:assert/strict'); let poses={},valid={},trails={},broken={},arrivals={}; const MAX_TRAIL=100, render=()=>{},gapS=()=>.5;\n"
                                js += script[script.index('function onPose('):script.index('function onStatus(')]
                                js += script[script.index('function diagnostic('):script.index('function rowState(')]
                                js += 'onPose(' + json.dumps(received, allow_nan=False) + ');'
                                js += f"assert.equal(displayPose('imu').pose.x,{x}); assert.equal(valid.imu,undefined); assert.equal(trails.imu,undefined);"
                                result = subprocess.run(['node'], input=js, text=True, capture_output=True)
                                self.assertEqual(result.returncode, 0, result.stderr)

                    finally:
                        server.stop()
                    # Preserve a real timestamp gap and then reject nonquiet SI input.
                    for j in range(200):
                        engine.submit(dict(kind='imu', seq=3500+j, t_ns=t+100_000_000+j*10**7,
                                           acc_g=acc, gyro_dps=[11., -0.5, 0.8]))
                    engine.finish()
                    motion = engine.filter.motion_diagnostics()
                    self.assertFalse(motion['stationary'])
                    self.assertTrue(motion['detector_reason'])
                    self.assertGreater(engine.grid.gaps, 0)
                    if algorithm != 'S3_nhc':
                        self.assertFalse(motion['zupt']['accepted'])
                        self.assertNotEqual(motion['zupt']['reason'], 'disabled_by_mode')
                        self.assertFalse(motion['zaru']['accepted'])


class StartupNormReferenceTest(unittest.TestCase):
    """Regression, live robot 2026-12-14: profile-B-calibrated |f| ~ 9.89 m/s^2 at rest against the nominal
    9.80665 m/s^2 failed the 0.042 m/s^2 accel_norm_dev entry test, so ZUPT / ZARU never ran. Synthetic raw input."""
    G0 = 9.80665
    GYRO = [1., -0.5, 0.8]   # raw gyro bias, deg/s

    def acc(self, norm):     # profile B inverse of the calibrated specific force (0, 0, norm)
        return [0.416504/self.G0, 0.080752/self.G0, (norm*1.02279698+0.277667)/self.G0]

    def engine(self, sets):
        with tempfile.TemporaryDirectory() as folder:
            arena = load_config(live_arena(folder))
        return UwbInsEngine(UwbInsConfig().with_set(['mode=imu_only'] + sets), arena,
                            dict(source='manual', x=0, y=0, yaw_deg=0))

    def feed(self, engine, n, gyro=None):
        seq = getattr(engine, 'test_seq', 0)   # own clock: last_imu_t lags behind the reorder hold
        engine.test_seq = seq + n
        for i in range(seq+1, seq+n+1):
            engine.submit(dict(kind='imu', seq=i, t_ns=10**12+i*10**7, acc_g=self.acc(9.89), gyro_dps=gyro or self.GYRO))
        return engine.filter.motion_diagnostics()

    def test_default_applies_zupt_zaru_at_rest_not_while_rotating(self):
        engine = self.engine([])
        self.assertEqual(engine.cfg.inertial.algorithm, 'S3_nhc_zupt_zaru')
        motion = self.feed(engine, 3500)
        self.assertIsNone(engine.failed)
        self.assertAlmostEqual(motion['norm_reference_m_s2'], 9.89, places=3)
        self.assertTrue(motion['stationary'])
        counts = dict(motion['counts'])
        self.assertGreater(counts['zupt_accepted'], 0)
        self.assertGreater(counts['zaru_accepted'], 0)
        # The ZUPT is an ESKF velocity update: an injected 2 cm/s error is removed (NHC does not observe forward v).
        engine.filter.nav.state.v = (0.02, 0.0, 0.0)
        motion = self.feed(engine, 100)
        self.assertGreater(motion['counts']['zupt_accepted'], counts['zupt_accepted'])
        self.assertLess(motion['speed_mps'], 0.01)   # 10 ZUPTs in 1 s: 0.020 -> 0.006 m/s observed
        # In-place rotation (30 deg/s yaw, unchanged specific force): from its first processed sample on, the detector
        # is moving and no ZUPT / ZARU is applied (the reorder hold delays processing, so compare by sensor time).
        t_rot = 10**12 + (engine.test_seq + 1) * 10**7
        before = None
        for _ in range(200):
            motion = self.feed(engine, 1, gyro=[self.GYRO[0], self.GYRO[1], self.GYRO[2]+30.])
            if motion['t_sensor_ns'] < t_rot:
                before = dict(motion['counts'])
                continue
            self.assertFalse(motion['stationary'])
            self.assertFalse(motion['gyro_quiet'])
            for name in ('zupt_accepted', 'zaru_accepted'):
                self.assertEqual(motion['counts'][name], before[name], name)
        self.assertGreater(motion['t_sensor_ns'], t_rot + 10**9)

    def test_speed_guard_releases_despite_imu_timestamp_gaps(self):
        """Regression, live 2026-12-14: after UWB updates the fused filter stopped with |v| above the S3 speed guard
        (0.2 m/s); the guard releases only after 10 s of rest, but one missed IMU sample every few seconds (Pi) reset
        the detector, so the release never came and the fused position ran away while IMU-only stayed put."""
        engine = self.engine(['mode=fused'])
        self.feed(engine, 3500)
        engine.filter.nav.state.v = (0.3, 0.0, 0.0)   # velocity error left by earlier updates, above the guard
        seq = engine.test_seq
        for k in range(1, 2501):                        # 25 s at rest, one sample missing every 3 s
            seq += 2 if k % 300 == 0 else 1
            engine.submit(dict(kind='imu', seq=seq, t_ns=10**12+seq*10**7, acc_g=self.acc(9.89), gyro_dps=self.GYRO))
        engine.test_seq = seq
        motion = self.feed(engine, 50)
        self.assertIsNone(engine.failed)
        self.assertGreater(engine.filter.nav.detector.counts['gap_resets'], 5)
        self.assertGreater(motion['counts']['zupt_speed_guard'], 0)   # the guard did hold the ZUPT first
        self.assertTrue(motion['stationary'])
        self.assertLess(motion['speed_mps'], 0.02)

    def test_nominal_reference_kept_for_other_algorithms(self):
        engine = self.engine(['inertial.algorithm=S2_zupt_zaru'])
        motion = self.feed(engine, 3500)
        self.assertAlmostEqual(motion['norm_reference_m_s2'], self.G0)
        self.assertFalse(motion['stationary'])   # unchanged behaviour of the other selectable estimators
        self.assertEqual(motion['counts']['zupt_accepted'], 0)
        engine = self.engine(['inertial.algorithm=S3_nhc'])
        motion = self.feed(engine, 3500)
        self.assertEqual(motion['zupt']['reason'], 'disabled_by_mode')
