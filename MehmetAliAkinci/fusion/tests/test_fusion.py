"""Stage 3: EKF, IMU-only and fused estimators. Synthetic data: checks the software, not the sensors.

The fusion is not required to win everywhere: the cruise test documents an IMU failure mode and how the
fusion behaves there, and the outage test documents growing uncertainty.
"""
from dataclasses import replace
import math
import unittest

from fusion import config as fconfig
from fusion import paths
from fusion.ekf import BG, PX, PY, VX, VY, YAW, PlanarEkf
from fusion.runtime import replay_inputs
from fusion.synthetic import CAL, SCENARIOS, T0_NS, build, evaluate
from fusion.timebase import control_event

ARENA = paths.DEMO_ARENA


def run(inputs, *overrides):
    config = fconfig.apply_overrides(fconfig.FusionConfig(), list(overrides))
    outputs, core = replay_inputs(config, ARENA, [dict(e) for e in inputs], mode='demo')
    return outputs, core


def estimates(outputs, source):
    return [o for o in outputs if o.get('kind') == 'estimate' and o['source'] == source]


def without(outputs, kinds=('summary',)):
    return [o for o in outputs if o.get('kind') not in kinds]


def insert_at_receive_time(inputs, extra):
    """Deliver extra events where the live readers would: after everything received before them."""
    stream = list(inputs)
    for event in sorted(extra, key=lambda e: e['t_recv_ns']):
        k = next((i for i, e in enumerate(stream) if e['t_recv_ns'] > event['t_recv_ns']), len(stream))
        stream.insert(k, event)
    return stream


def ekf(**kw):
    base = dict(x0=[0, 0, 0, 0, 0, 0], p0_diag=[0.01, 0.01, 1e-4, 1e-4, 1e-3, 1e-6],
                accel_noise=0.3, gyro_noise=0.005, bias_walk=1e-4)
    base.update(kw)
    return PlanarEkf(**base)


class EkfTests(unittest.TestCase):
    def test_prediction_units_and_yaw_sign(self):
        f = ekf()
        f.predict(1.0, (1.0, 0.0), 0.0)                  # 1 m/s^2 forward for 1 s, facing +x
        self.assertAlmostEqual(f.x[PX], 0.5)
        self.assertAlmostEqual(f.x[VX], 1.0)
        g = ekf(x0=[0, 0, 0, 0, math.pi / 2, 0])          # facing +y: forward is +y
        g.predict(1.0, (1.0, 0.0), 0.0)
        self.assertAlmostEqual(g.x[PY], 0.5)
        self.assertAlmostEqual(g.x[PX], 0.0)
        h = ekf()
        h.predict(1.0, (0.0, 0.0), math.radians(10))     # positive rate turns counter-clockwise
        self.assertAlmostEqual(math.degrees(h.x[YAW]), 10.0)

    def test_yaw_innovation_is_wrapped(self):
        f = ekf(x0=[0, 0, 0, 0, math.radians(179), 0])
        accepted, _, innovation = f.update_yaw(math.radians(-179), math.radians(1))
        self.assertTrue(accepted)
        self.assertAlmostEqual(math.degrees(innovation), 2.0, places=6)
        self.assertGreater(math.degrees(f.x[YAW]), 179.0)  # moved the short way, past 180

    def test_lever_arm_jacobian_matches_finite_difference(self):
        offset = (0.3, -0.1)
        f = ekf(x0=[1, 2, 0, 0, 0.7, 0])
        c, s = math.cos(0.7), math.sin(0.7)
        analytic = (-s * offset[0] - c * offset[1], c * offset[0] - s * offset[1])
        e = 1e-6
        f.x[YAW] += e
        hx1, hy1 = f.tag_prediction(offset)
        f.x[YAW] -= 2 * e
        hx0, hy0 = f.tag_prediction(offset)
        self.assertAlmostEqual((hx1 - hx0) / (2 * e), analytic[0], places=5)
        self.assertAlmostEqual((hy1 - hy0) / (2 * e), analytic[1], places=5)

    def test_gate_rejects_far_fix_and_leaves_state(self):
        f = ekf()
        before = (list(f.x), [row[:] for row in f.P])
        accepted, nis, _ = f.update_position((5.0, 0.0), 0.1, gate=13.82)
        self.assertFalse(accepted)
        self.assertGreater(nis, 13.82)
        self.assertEqual((f.x, f.P), before)

    def test_covariance_stays_symmetric_positive_and_grows_without_uwb(self):
        f = ekf()
        for k in range(2000):
            f.predict(0.01, (0.3 * math.sin(k / 50), 0.1), 0.2)
            if k % 20 == 0 and k < 1000:
                f.update_position((f.x[PX] + 0.01, f.x[PY]), 0.05, (0.1, 0.05))
            if k == 999:
                std_with_uwb = f.std(PX)
        self.assertGreater(f.std(PX), 3 * std_with_uwb)    # 10 s without UWB
        for i in range(6):
            self.assertGreater(f.P[i][i], 0)
            for j in range(6):
                self.assertAlmostEqual(f.P[i][j], f.P[j][i], places=12)

    def test_zero_velocity_and_bias_updates(self):
        f = ekf(x0=[0, 0, 0.5, -0.2, 0, 0], p0_diag=[0.01, 0.01, 0.25, 0.25, 1e-3, 1e-4])
        f.update_zero_velocity(0.01)
        self.assertLess(abs(f.x[VX]), 0.01)
        for _ in range(50):
            f.update_rate_bias(math.radians(0.5), math.radians(0.2))
        self.assertAlmostEqual(math.degrees(f.x[BG]), 0.5, places=1)


class ScenarioTests(unittest.TestCase):
    def test_basic_scenarios_run_and_stay_close(self):
        for name in ('straight', 'lturn'):
            inputs, truth = build(name)
            outputs, core = run(inputs)
            result = evaluate(outputs, truth)
            self.assertEqual(core.phase, 'running', name)
            self.assertLess(result['fused']['end_m'], 0.10, name)
            self.assertLess(abs(result['fused']['end_yaw_deg']), 3.0, name)
            self.assertLess(result['uwb']['rmse_m'], 0.10, name)

    def test_tag_offset_matters_during_rotation(self):
        inputs, truth = build('rotate360')                  # the tag is really 15 cm ahead of the IMU
        right = evaluate(run(inputs, 'mount.tag_offset_m=[0.15,0.0]')[0], truth)['fused']
        wrong = evaluate(run(inputs)[0], truth)['fused']     # offset ignored
        self.assertLess(right['rmse_m'], 0.06)
        self.assertGreater(wrong['rmse_m'], right['rmse_m'] + 0.03)
        # UWB-only reports the tag, so it is right whatever the fusion assumes
        self.assertLess(evaluate(run(inputs)[0], truth)['uwb']['rmse_m'], 0.08)

    def test_imu_only_never_sees_uwb(self):
        inputs, _ = build('lturn')
        no_uwb = [e for e in inputs if e['kind'] != 'uwb']
        shifted = []
        for e in inputs:
            if e['kind'] == 'uwb':
                e = dict(e, packet=dict(e['packet'], ranges=[dict(r, distance_mm=None if r['distance_mm'] is None
                                                                  else r['distance_mm'] + 700)
                                                             for r in e['packet']['ranges']]))
            shifted.append(e)
        reference = estimates(run(inputs)[0], 'imu')
        self.assertEqual(reference, estimates(run(no_uwb)[0], 'imu'))
        self.assertEqual(reference, estimates(run(shifted)[0], 'imu'))
        self.assertNotEqual(estimates(run(inputs)[0], 'fused'), estimates(run(shifted)[0], 'fused'))

    def test_uwb_switch_stops_only_fusion_updates(self):
        inputs, _ = build('uwb_toggle')
        plain = [e for e in inputs if not (e['kind'] == 'control' and e['name'] == 'uwb_fusion')]
        toggled_out, _ = run(inputs)
        plain_out, _ = run(plain)
        self.assertEqual(estimates(toggled_out, 'uwb'), estimates(plain_out, 'uwb'))
        self.assertEqual(estimates(toggled_out, 'imu'), estimates(plain_out, 'imu'))
        t_off, t_on = (T0_NS + round((CAL + 6.0) * 1e9), T0_NS + round((CAL + 14.0) * 1e9))
        before = [o for o in estimates(toggled_out, 'fused') if o['t_ns'] < t_off]
        self.assertEqual(before, [o for o in estimates(plain_out, 'fused') if o['t_ns'] < t_off])
        decisions = [o for o in toggled_out if o.get('what') == 'uwb_update']
        off = [d for d in decisions if t_off <= d['t_ns'] < t_on]
        self.assertTrue(off and all(d['reason'] == 'disabled_by_user' for d in off))
        after = [d for d in decisions if d['t_ns'] >= t_on and d['result'] == 'accepted']
        self.assertTrue(after)
        states = {o['state'] for o in estimates(toggled_out, 'fused') if t_off < o['t_ns'] < t_on}
        self.assertEqual(states, {'uwb_off'})

    def test_display_events_change_nothing(self):
        inputs, _ = build('straight')
        noisy = insert_at_receive_time(inputs, [
            control_event(100 + k, T0_NS + round(at * 1e9), name, {'source': 'fused', 'on': False}, kind='display')
            for k, (at, name) in enumerate(((7.0, 'show_point'), (8.0, 'show_trail'), (9.5, 'clear_trails')))])
        a, core = run(inputs)
        b, core_b = run(noisy)
        self.assertEqual(without(a), without(b))
        self.assertEqual(core_b.stats['display_events'], 3)

    def test_outage_grows_uncertainty_then_recovers(self):
        inputs, truth = build('outage')
        outputs, core = run(inputs)
        fused = estimates(outputs, 'fused')
        dead_from, dead_to = T0_NS + round((CAL + 4.0) * 1e9), T0_NS + round((CAL + 9.5) * 1e9)
        inside = [o for o in fused if dead_from + 2 * 10**9 < o['t_ns'] < dead_to]
        before = [o for o in fused if o['t_ns'] < dead_from][-1]
        self.assertTrue(all(o['state'] == 'no_uwb' and o['status'] == 'DEGRADED' for o in inside))
        self.assertGreater(inside[-1]['std_x_m'], 2 * before['std_x_m'])
        last = fused[-1]
        self.assertEqual(last['state'], 'running')
        self.assertLess(last['std_x_m'], inside[-1]['std_x_m'])
        self.assertLess(evaluate(outputs, truth)['fused']['end_m'], 0.10)
        reasons = {o['reason'] for o in outputs if o.get('what') == 'uwb_update' and dead_from <= o['t_ns'] < dead_to}
        self.assertEqual(reasons, {'no_fix'})

    def test_outliers_are_gated(self):
        inputs, truth = build('outlier')
        outputs, core = run(inputs)
        self.assertGreaterEqual(core.rejected['uwb_update:gate'], 1)
        result = evaluate(outputs, truth)
        self.assertGreater(result['uwb']['max_m'], 0.3)            # UWB-only shows the bad fixes
        self.assertLess(result['fused']['max_m'], 0.15)

    def test_delayed_duplicate_and_gap_data(self):
        inputs, truth = build('delayed')
        outputs, core = run(inputs)
        self.assertEqual(core.stats['late_uwb'], 1)
        self.assertEqual(core.rejected['uwb_update:late'], 1)
        self.assertEqual(core.rejected['imu:duplicate_sequence'], 2)
        self.assertEqual(core.stats['imu_gaps'], 1)
        self.assertTrue(any(o.get('what') == 'fused_coast' for o in outputs))
        self.assertLess(evaluate(outputs, truth)['fused']['end_m'], 0.10)

    def test_constant_speed_without_vibration_fools_the_imu_detector(self):
        """Documented failure mode: smooth constant speed looks like rest to the IMU detector."""
        inputs, truth = build('cruise')
        outputs, core = run(inputs)
        result = evaluate(outputs, truth)
        self.assertGreater(result['imu']['end_m'], 1.0)            # IMU-only stops counting the distance
        self.assertGreater(core.rejected['uwb_update:gate'], 0)    # ZUPT fights the UWB fixes
        self.assertGreater(result['fused']['max_m'], 0.3)          # visible transient error
        self.assertLess(result['fused']['end_m'], 0.10)            # recovered by the end

    def test_start_from_uwb_and_refusals(self):
        inputs, truth = build('straight', init={'mode': 'uwb', 'yaw0_deg': 0.0})
        outputs, core = run(inputs)
        started = next(o for o in outputs if o.get('what') == 'initialized')
        self.assertTrue(started['init_source'].startswith('uwb_mean_of_'))
        self.assertLess(math.hypot(started['pose0']['x_m'] - truth[0]['x'], started['pose0']['y_m'] - truth[0]['y']), 0.05)
        self.assertTrue(all(o['init_source'] == started['init_source'] for o in estimates(outputs, 'imu')))
        dark = replace(SCENARIOS['straight'], uwb_dead=((0.0, CAL),))
        outputs, core = run(build(dark, init={'mode': 'uwb', 'yaw0_deg': 0.0})[0])
        self.assertEqual(core.phase, 'failed')
        self.assertIn('FIX records', core.phase_text)
        self.assertFalse(estimates(outputs, 'fused'))
        bad, _ = build('straight', init={'mode': 'manual', 'yaw0_deg': 0.0})
        outputs, core = run(bad)
        self.assertEqual(core.phase, 'failed')
        self.assertTrue(any(o.get('what') == 'start_refused' for o in outputs))

    def test_restart_resets_estimators_in_a_defined_way(self):
        inputs, _ = build('static')                         # 36 s at rest
        t = T0_NS + round(10.0 * 1e9)
        restart = control_event(50, t, 'experiment_start', {'mode': 'manual', 'x0_m': 0.0, 'y0_m': 0.0, 'yaw0_deg': 90.0})
        outputs, core = run(insert_at_receive_time(inputs, [restart]))
        starts = [o for o in outputs if o.get('what') == 'initialized']
        self.assertEqual(len(starts), 2)
        self.assertEqual(starts[1]['pose0'], {'x_m': 0.0, 'y_m': 0.0, 'yaw_deg': 90.0})
        self.assertEqual(core.experiments, 2)
        # during the new calibration both estimators say so (NO_FIX, no position), then restart from the new pose
        calibrating = [o for o in outputs if o.get('kind') == 'estimate' and o['source'] in ('imu', 'fused')
                       and t < o['t_ns'] < t + 5 * 10**9]
        self.assertEqual(calibrating, [])
        imu_after = [o for o in estimates(outputs, 'imu') if o['t_ns'] > t + 5 * 10**9]
        self.assertAlmostEqual(imu_after[-1]['yaw_deg'], 90.0, delta=1.0)
        self.assertLess(math.hypot(imu_after[-1]['x_m'], imu_after[-1]['y_m']), 0.05)
        # the fused filter restarted at (0, 0) but UWB says (-1, -0.6): its gate resets the position
        fused_after = [o for o in estimates(outputs, 'fused') if o['t_ns'] > t + 5 * 10**9]
        self.assertLess(math.hypot(fused_after[-1]['x_m'] + 1.0, fused_after[-1]['y_m'] + 0.6), 0.1)

    def test_imu_loss_interrupts_and_uwb_only_continues(self):
        scenario = replace(SCENARIOS['lturn'], imu_dropouts=((CAL + 2.0, CAL + 3.0),))
        inputs, _ = build(scenario)
        config = fconfig.FusionConfig()
        published = []
        outputs, core = replay_inputs(config, ARENA, inputs, mode='demo', publish=published.append)
        self.assertEqual(core.phase, 'interrupted')
        lost = T0_NS + round((CAL + 2.0) * 1e9)
        back = T0_NS + round((CAL + 3.0) * 1e9)
        self.assertTrue(any(o.get('what') == 'experiment_interrupted' for o in outputs))
        # no IMU-only / fused estimate after the IMU came back: no silent continuation
        self.assertFalse([o for o in outputs if o.get('kind') == 'estimate' and o['source'] in ('imu', 'fused')
                          and o['t_ns'] > back])
        self.assertTrue([o for o in estimates(outputs, 'uwb') if o['t_ns'] > back])
        # while it was missing the page was told: fused NO_FIX (no position) and stale, never a fresh pose
        gap_msgs = [m for m in published if m.get('source') == 'fused' and lost + 6 * 10**8 < T0_NS + m['t'] * 1e9 < back]
        self.assertTrue(gap_msgs)
        self.assertTrue(all(m['status'] == 'NO_FIX' and 'x' not in m for m in gap_msgs))
        after = [m for m in published if m.get('source') in ('imu', 'fused') and T0_NS + m['t'] * 1e9 > back + 10**8]
        self.assertTrue(after and all(m['status'] == 'NO_FIX' for m in after))
        self.assertIn('final', outputs[-1])

    def test_sensor_mount_rotation_is_undone(self):
        inputs, _ = build('lturn')
        turned, _ = build('lturn', mount=('-y', '+x', '+z'))     # sensor X points to the robot's left
        a = estimates(run(inputs)[0], 'imu')
        b = estimates(run(turned, 'mount.body_from_sensor=["-y","+x","+z"]')[0], 'imu')
        self.assertEqual(a, b)
        c = estimates(run(turned)[0], 'imu')                     # mount not configured: wrong
        self.assertNotEqual(a[-1]['yaw_deg'], c[-1]['yaw_deg'])


if __name__ == '__main__':
    unittest.main()
