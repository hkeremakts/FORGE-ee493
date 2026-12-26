"""HeadingEstimator on synthetic data: bias, turn sign, tilted mounts, stationarity, ZARU, start, reinit, wrap."""
import copy
import math
import unittest

import synth
import config
import heading
import imu_driver

CFG = config.load()


def run(stream, cfg=CFG):
    events = []
    est = heading.HeadingEstimator(copy.deepcopy(cfg), lambda t, k, d: events.append(((t - synth.T0_NS) / 1e9, k, d)))
    out = [est.update(t, raw, flags) for t, raw, flags in stream]
    return est, out, events


def deg(x):
    return math.degrees(x)


def at(out, t_s):
    """Estimate at the first sample with time >= t_s."""
    return next(e for e in out if e.t_ns >= synth.T0_NS + t_s * 1e9)


class StartTest(unittest.TestCase):
    def test_static_start_accepts_and_estimates_bias_and_up(self):
        est, out, events = run(synth.samples(synth.until(25, lambda t: 0.0)))
        self.assertEqual([k for _, k, _ in events], ["start_accepted"])
        self.assertAlmostEqual(events[0][0], 20.0, delta=0.02)
        for got, want in zip(est.bias, (0.95, 0.09, -0.85)):
            self.assertAlmostEqual(got, want, delta=0.005)
        self.assertGreater(est.up[2], 0.9999)
        self.assertFalse(at(out, 19.9).valid)
        self.assertTrue(out[-1].valid)

    def test_motion_in_start_window_is_rejected_with_reason_then_retried(self):
        stream = synth.samples(synth.until(50, synth.turn(5, 3, 45)), acc_shake=lambda t: 0.01 if 5 <= t < 8 else 0)
        est, out, events = run(stream)
        kinds = [k for _, k, _ in events]
        self.assertEqual(kinds, ["start_rejected", "start_accepted"])
        self.assertTrue(any("window mean |w - bias|" in r for r in events[0][2]["reasons"]))
        self.assertAlmostEqual(events[1][0], 40.0, delta=0.05)
        self.assertEqual(est.start_info["attempt"], 2)

    def test_too_many_reinit_samples_reject_the_start(self):
        stream = synth.samples(synth.until(45, lambda t: 0.0),
                               flags=lambda t: imu_driver.FLAG_REINIT if 3 <= t < 5 else 0)
        est, out, events = run(stream)
        self.assertEqual([k for _, k, _ in events], ["start_rejected", "start_accepted"])
        self.assertIn("usable samples", events[0][2]["reasons"][0])

    def test_absolute_noise_limit(self):
        cfg = copy.deepcopy(CFG)
        cfg["start"]["max_window_omega_dps"] = 0.03         # below the synthetic noise floor (about 0.064)
        est, out, events = run(synth.samples(synth.until(25, lambda t: 0.0)), cfg)
        self.assertEqual([k for _, k, _ in events], ["start_rejected"])
        self.assertEqual(est.phase, "start")


class HeadingTest(unittest.TestCase):
    def test_constant_bias_does_not_drift_while_stationary(self):
        est, out, events = run(synth.samples(synth.until(320, lambda t: 0.0)))
        self.assertLess(abs(deg(out[-1].heading_rad)), 0.05)
        self.assertEqual(est.counts["motion_declarations"], 0)

    def test_constant_bias_does_not_drift_while_integrating(self):
        """Shaking (accelerometer) declares motion without rotation: the heading integrates (w - bias) only."""
        est, out, events = run(synth.samples(synth.until(140, lambda t: 0.0), acc_shake=lambda t: 0.01 if t >= 22 else 0))
        self.assertFalse(out[-1].stationary)
        self.assertEqual(est.counts["frozen_windows"], 4)        # 20-22 s, before the shaking
        self.assertLess(abs(deg(out[-1].heading_rad)), 0.2)        # noise only: ARW over 2 min is ~0.03 deg
        self.assertGreater(deg(out[-1].sigma_rad), 1.0)              # sqrt(0.03 deg^2/s x 118 s) = 1.9 deg

    def test_left_turn_is_positive_and_right_turn_negative(self):
        for angle in (90.0, -90.0):
            est, out, events = run(synth.samples(synth.until(40, synth.turn(25, 3, angle))))
            self.assertAlmostEqual(deg(out[-1].heading_rad), angle, delta=0.3, msg=angle)
            self.assertTrue(out[-1].stationary)
            self.assertEqual([k for _, k, _ in events], ["start_accepted", "motion", "stationary"])

    def test_tilted_and_upside_down_mounts(self):
        for mount in (synth.rot_x(30), synth.matmul(synth.rot_y(-20), synth.rot_x(10)), synth.rot_x(180)):
            est, out, events = run(synth.samples(synth.until(40, synth.turn(25, 3, 90)), mount=mount))
            self.assertAlmostEqual(deg(out[-1].heading_rad), 90.0, delta=0.3, msg=mount)

    def test_short_turn_is_kept_although_motion_is_not_declared(self):
        """A 30 deg turn in 0.8 s gives fewer than motion_windows non-quiet windows: still integrated."""
        est, out, events = run(synth.samples(synth.until(35, synth.turn(25.1, 0.8, 30))))
        self.assertEqual([k for _, k, _ in events], ["start_accepted"])
        self.assertAlmostEqual(deg(out[-1].heading_rad), 30.0, delta=0.5)

    def test_heading_wraps_to_minus_pi_pi(self):
        est, out, events = run(synth.samples(synth.until(40, synth.turn(25, 6, 270))))
        self.assertAlmostEqual(deg(out[-1].heading_rad), -90.0, delta=0.5)
        self.assertTrue(all(-math.pi <= e.heading_rad < math.pi for e in out))
        self.assertAlmostEqual(est.summary()["heading_unwrapped_deg"], 270.0, delta=0.5)

    def test_output_contains_the_turn_while_it_happens(self):
        est, out, events = run(synth.samples(synth.until(40, synth.turn(25, 4, 90))))
        mid = at(out, 27.0)                     # half way through the raised-cosine turn: 45 deg
        self.assertAlmostEqual(deg(mid.heading_rad), 45.0, delta=1.5)
        self.assertAlmostEqual(deg(mid.yaw_rate_rad_s), 45.0, delta=1.0)


class StationarityTest(unittest.TestCase):
    def test_hysteresis_three_motion_five_still_windows(self):
        est, out, events = run(synth.samples(synth.until(45, synth.turn(25, 5, 90))))
        (t_motion, _, _), (t_still, _, _) = [(t, k, d) for t, k, d in events if k in ("motion", "stationary")]
        self.assertAlmostEqual(t_motion, 26.5, delta=0.1)       # end of the third non-quiet window of the turn
        self.assertAlmostEqual(t_still, 32.5, delta=0.1)        # end of the fifth quiet window after the turn (30 s)
        self.assertTrue(at(out, 26.4).stationary)
        self.assertFalse(at(out, 26.6).stationary)
        self.assertTrue(at(out, 34.5).stationary)

    def test_heading_frozen_while_stationary_even_with_bias_error(self):
        """Bias jumps by 0.02 deg/s after the start (below the detection limit): no drift while stationary,
        and ZARU moves the bias estimate to the new value (time constant 25 s)."""
        jump = lambda t: (0.95, 0.09, -0.85 + (0.02 if t >= 21 else 0.0))
        est, out, events = run(synth.samples(synth.until(200, lambda t: 0.0), bias_dps=jump))
        self.assertEqual(est.counts["motion_declarations"], 0)
        self.assertLess(abs(deg(out[-1].heading_rad)), 0.05)       # unfrozen it would be 0.02 x 180 = 3.6 deg
        self.assertAlmostEqual(est.bias[2], -0.83, delta=0.003)
        self.assertAlmostEqual(deg(out[-1].bias_rad_s), -0.83, delta=0.003)

    def test_zaru_waits_for_quiet_time_after_motion(self):
        est, out, events = run(synth.samples(synth.until(45, synth.turn(25, 5, 90))))
        before = est.counts["zaru_updates"]
        self.assertGreater(before, 0)
        cfg = copy.deepcopy(CFG)
        cfg["zaru"]["after_still_s"] = 1000.0
        est2, _, _ = run(synth.samples(synth.until(45, synth.turn(25, 5, 90))), cfg)
        self.assertEqual(est2.counts["zaru_updates"], 0)

    def test_sigma_grows_only_while_integrating(self):
        est, out, events = run(synth.samples(synth.until(60, synth.turn(25, 10, 90))))
        s_before, s_after, s_end = (deg(at(out, t).sigma_rad) for t in (24.9, 40, 59.9))
        self.assertEqual(s_before, 0.0)
        self.assertGreater(s_after, math.sqrt(0.03 * 10) * 0.9)
        self.assertAlmostEqual(s_after, s_end, places=6)


class ReinitTest(unittest.TestCase):
    def test_reinit_samples_are_skipped_and_raise_sigma(self):
        flags = lambda t: imu_driver.FLAG_REINIT if 30 <= t < 31 else 0
        est, out, events = run(synth.samples(synth.until(40, lambda t: 0.0), flags=flags))
        self.assertEqual(est.counts["skipped_reinit"], 100)
        self.assertAlmostEqual(est.counts["skipped_time_s"], 1.0 + 0.01 - 0.05, delta=0.011)
        expected = math.sqrt(25.0 * est.counts["skipped_time_s"] + 0.03 * 0.5 * est.counts["incomplete_windows"])
        self.assertAlmostEqual(deg(out[-1].sigma_rad), expected, delta=0.2)
        self.assertGreater(deg(out[-1].sigma_rad), 4.5)

    def test_large_sigma_makes_the_estimate_invalid(self):
        flags = lambda t: imu_driver.FLAG_REINIT if 30 <= t < 40 else 0      # 10 s: sigma ~16 deg > 15
        est, out, events = run(synth.samples(synth.until(45, lambda t: 0.0), flags=flags))
        self.assertTrue(at(out, 29).valid)
        self.assertFalse(out[-1].valid)


if __name__ == "__main__":
    unittest.main()
