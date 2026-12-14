"""final_fusion tests (no hardware). Run from MehmetAliAkinci: python -m unittest discover -s final_fusion/tests -t .

Simulation results are SIMULATED; the static test uses the real 2026-12-14 Imu_locations recordings.
"""
import math
from pathlib import Path
import tempfile
import unittest

from final_fusion import paths
from final_fusion.config import Config, ACCEL_LSB_PER_G, GYRO_LSB_PER_DPS
from final_fusion.engine import Engine
from final_fusion.imu_estimator import Hampel, ImuEstimator, FLAG_REINIT
from final_fusion.kf2d import Kf2d
from final_fusion.offline import Recorder, evaluate_sim, load_imu_dataset, load_session, run_offline, stats
from localization.coordinate_system import load_config

DEMO = load_config(str(paths.DEMO_ARENA))
DATASETS = paths.IMU_DRIVER / 'datasets'


def still_raw(g=10.4, bias_dps=(1.0, 0.1, -0.9), tilt=(0.5, 0.27)):
    """A still, slightly tilted sensor reading |a| = g (not 9.81, as the real board)."""
    ax, ay = tilt
    az = math.sqrt(g * g - ax * ax - ay * ay)
    k = ACCEL_LSB_PER_G / 9.80665
    return (round(ax * k), round(ay * k), round(az * k), 900) + tuple(round(b * GYRO_LSB_PER_DPS) for b in bias_dps)


def feed(est, seconds, raw_fn, t0=0.0, rate=100.0):
    n = int(seconds * rate)
    for i in range(n):
        t = t0 + i / rate
        est.sample(t, raw_fn(i, t))
    return t0 + n / rate


class HampelTest(unittest.TestCase):
    def test_single_spike_is_replaced_and_steps_pass(self):
        h = Hampel(2, 4.0, 8.0)
        out = []
        values = [100] * 10 + [5000] + [100] * 10 + [400] * 10
        for i, v in enumerate(values):
            r = h.push(i, (v,))
            if r:
                out.append(r[1][0])
        self.assertNotIn(5000, out)
        self.assertEqual(out[-1], 400)          # a real step is kept
        self.assertGreaterEqual(h.replaced, 1)


class ImuEstimatorTest(unittest.TestCase):
    def test_still_detector_uses_measured_norm(self):
        est = ImuEstimator()
        feed(est, 10.0, lambda i, t: still_raw())
        self.assertTrue(est.calibrated)
        self.assertAlmostEqual(est.g0, 10.4, delta=0.01)
        est.set_origin(1.0, 2.0, 0.0)
        feed(est, 20.0, lambda i, t: still_raw(), t0=10.0)
        self.assertTrue(est.still)
        self.assertAlmostEqual(est.x, 1.0, places=6)
        self.assertAlmostEqual(est.y, 2.0, places=6)
        self.assertAlmostEqual(est.yaw, 0.0, places=6)

    def test_calibration_restarts_when_moving(self):
        est = ImuEstimator()
        feed(est, 3.5, lambda i, t: still_raw(bias_dps=(0, 0, 30.0 * math.sin(t * 6))))
        self.assertEqual(est.phase, 'calibrating')
        self.assertGreaterEqual(est.counters['calib_restarts'], 1)
        self.assertTrue(any('hareket' in text for _, text in est.warnings))

    def test_zero_samples_of_a_reset_chip_are_dropped(self):
        est = ImuEstimator()
        end = feed(est, 5.0, lambda i, t: still_raw())
        est.set_origin(0, 0, 0)
        feed(est, 1.0, lambda i, t: (0, 0, 0, 0, 0, 0, 0) if 20 <= i < 50 else still_raw(), t0=end)
        self.assertGreater(est.counters['bad_norm'], 20)
        self.assertAlmostEqual(est.x, 0.0, places=6)

    def test_reinit_flag_samples_are_not_used(self):
        est = ImuEstimator()
        feed(est, 5.0, lambda i, t: still_raw())
        before = est.counters['reinit_skipped']
        for i in range(30):
            est.sample(5.0 + i / 100, still_raw(), FLAG_REINIT)
        self.assertGreater(est.counters['reinit_skipped'], before)

    def test_turn_is_integrated_about_up_axis(self):
        est = ImuEstimator()
        end = feed(est, 4.0, lambda i, t: still_raw(bias_dps=(0, 0, 0)))
        est.set_origin(0, 0, 0)
        # 90 deg left at 45 deg/s, with vibration so the still detector sees motion
        end = feed(est, 2.0, lambda i, t: still_raw(bias_dps=(3 * (-1) ** i, 0, 45.0)), t0=end)
        self.assertAlmostEqual(math.degrees(est.yaw), 90.0, delta=4.0)


@unittest.skipUnless(DATASETS.exists(), 'Imu_locations datasets not present')
class RealStaticRecordingTest(unittest.TestCase):
    """REAL data (2026-12-14, Pi, MPU6500, desk, no motion): the IMU-only position must not drift."""

    def test_static_recordings_do_not_drift(self):
        for folder in sorted(DATASETS.iterdir()):
            if not (folder / 'imu_raw.csv').exists():
                continue
            with self.subTest(folder=folder.name):
                engine = Engine()
                result = run_offline(load_imu_dataset(folder), engine)
                track = result['tracks']['imu']
                self.assertTrue(track)
                drift = max(math.hypot(x - track[0][1], y - track[0][2]) for _, x, y in track)
                self.assertLess(drift, 0.05)
                self.assertLess(abs(math.degrees(engine.imu.yaw)), 1.0)
                self.assertGreater(engine.imu.g0, 10.0)     # the real board reads ~10.4 m/s^2 at rest


class KfTest(unittest.TestCase):
    def test_gate_rejects_outlier_and_accepts_good(self):
        kf = Kf2d(0.5)
        kf.init(0, 0, 0.1)
        for _ in range(20):
            kf.predict(0.1)
            self.assertTrue(kf.update_position(0.0, 0.0, 0.1, 13.8)[0])
        kf.predict(0.1)
        ok, nis = kf.update_position(3.0, 0.0, 0.1, 13.8)
        self.assertFalse(ok)
        self.assertGreater(nis, 13.8)

    def test_constant_velocity_tracking(self):
        kf = Kf2d(0.3)
        kf.init(0, 0, 0.1)
        for i in range(1, 60):
            kf.predict(0.1)
            kf.update_position(0.5 * i * 0.1, 0.0, 0.05, 13.8)
        self.assertAlmostEqual(kf.s[2], 0.5, delta=0.05)


class SimulatedSystemTest(unittest.TestCase):
    """SIMULATED end to end: synthetic MPU6500 counts + UWB packets through the real UWB solver."""

    def test_fusion_beats_uwb_alone(self):
        for seed in (1, 2):
            result, _, _ = evaluate_sim(DEMO, seed=seed)
            m = result['metrics']
            self.assertLess(m['fused']['rms'], m['uwb']['rms'])
            self.assertLess(m['fused']['rms'], 0.05)
            self.assertLess(m['fused']['max'], 0.15)

    def test_wrong_start_heading_is_corrected_from_uwb_track(self):
        result, _, engine = evaluate_sim(DEMO, seed=1, yaw0_deg=30.0)
        self.assertLess(result['metrics']['fused']['rms'], 0.05)
        self.assertAlmostEqual(math.degrees(engine.heading_correction), -30.0, delta=5.0)

    def test_uwb_dropout_and_chip_reset(self):
        result, _, engine = evaluate_sim(DEMO, seed=1, uwb_dropout=(30.0, 34.0), reset_at=50.0)
        self.assertLess(result['metrics']['fused']['max'], 1.0)       # bounded while coasting 4 s
        self.assertLess(result['metrics']['fused']['rms'], 0.1)
        texts = ' '.join(result['warnings'])
        self.assertIn('resetlenmiş', texts)
        self.assertGreater(engine.imu.counters['bad_norm'], 0)

    def test_coasting_status(self):
        engine = Engine(simulated=True)
        engine.uwb_fix(0.0, 1.0, 1.0, 'FIX')
        self.assertEqual(engine.fused_message(0.5)['status'], 'FIX')
        m = engine.fused_message(2.0)
        self.assertEqual((m['status'], m['reason']), ('DEGRADED', 'imu_only_coasting'))
        self.assertEqual(engine.fused_message(10.0)['status'], 'NO_FIX')


class RecordReplayTest(unittest.TestCase):
    def test_recorded_session_replays_to_the_same_result(self):
        from livemap.uwb import UwbEstimator
        from final_fusion.app import make_app
        from final_fusion.sim import SimSensors
        sensors = SimSensors(DEMO, seed=3, laps=1)
        events = list(sensors.events())
        with tempfile.TemporaryDirectory() as root:
            recorder = Recorder(root, 'test', {'command': 'test'}, str(paths.DEMO_ARENA))
            now = [0.0]
            app = make_app(str(paths.DEMO_ARENA), 'demo', Engine(), recorder, clock=lambda: now[0])
            for e in events:
                now[0] = e[1]
                if e[0] == 'imu':
                    app.on_imu(e[1], e[2], e[3])
                elif e[0] == 'imu_event':
                    app.on_imu_event(e[1], e[2], e[3])
                else:
                    app.handle(e[2], None)
            live_fused = app.engine.fused_message(now[0])
            recorder.close(app.engine.summary())
            replay_engine = Engine()
            arena = load_config(str(recorder.folder / 'arena.yaml'))
            run_offline(list(load_session(recorder.folder)), replay_engine, UwbEstimator(arena))
            replay_fused = replay_engine.fused_message(now[0])
        self.assertEqual(live_fused['pose'], replay_fused['pose'])


class MiscTest(unittest.TestCase):
    def test_page_colour_patch_applies(self):
        from final_fusion.app import COLOUR_FROM, page_bytes
        self.assertIn(COLOUR_FROM, paths.PAGE.read_text(encoding='utf-8'))
        self.assertIn(b"fused: '--s3'", page_bytes())

    def test_config_set(self):
        c = Config()
        c.set('kf.accel_sigma=0.9')
        c.set('imu.forward_axis=-y')
        c.set('kf.heading_from_track=false')
        self.assertEqual((c.kf.accel_sigma, c.imu.forward_axis, c.kf.heading_from_track), (0.9, '-y', False))
        with self.assertRaises(ValueError):
            c.set('kf.nothing=1')

    def test_stats(self):
        self.assertEqual(stats([])['n'], 0)
        self.assertAlmostEqual(stats([3.0, 4.0])['rms'], math.sqrt(12.5), places=4)


if __name__ == '__main__':
    unittest.main()
