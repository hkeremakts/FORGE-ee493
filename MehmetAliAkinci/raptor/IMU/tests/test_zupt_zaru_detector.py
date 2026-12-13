"""Stationary detector of the S2 INS: causality, hysteresis, instantaneous exit, gaps, modes, statistics, and the
stationary / constant-velocity ambiguity (pure Python; no numpy needed)."""
from dataclasses import replace
import math
import random
import unittest

import tests.helpers  # noqa: F401
from algorithms.zupt_zaru_ins import load_config
from algorithms.zupt_zaru_ins.config import InsConfigError, parse_config
from algorithms.zupt_zaru_ins.detector import MOVING, STATIONARY, DetectorFlag, StationaryDetector
from calibration.interface import SampleQuality

G = 9.80665
PERIOD = 10_000_000


class S:
    """Minimal calibrated sample for the detector."""
    __slots__ = ("t_sensor_ns", "gyro_rad_s", "accel_m_s2", "quality")

    def __init__(self, k, w=(0.0, 0.0, 0.0), f=(0.0, 0.0, G), missing_before=0):
        self.t_sensor_ns = k * PERIOD
        self.gyro_rad_s = tuple(w)
        self.accel_m_s2 = tuple(f)
        self.quality = SampleQuality(missing_before=missing_before)


def noisy(n, seed=1, sg=6e-4, sa=0.006, k0=0, w_bias=(0.0, 0.0, 0.0), f0=(0.0, 0.0, G)):
    rng = random.Random(seed)
    return [S(k0 + k, tuple(b + rng.gauss(0, sg) for b in w_bias), tuple(c + rng.gauss(0, sa) for c in f0))
            for k in range(n)]


def run(det, samples):
    return [det.update(s) for s in samples]


class DetectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config().detector

    def make(self, **kw):
        return StationaryDetector(replace(self.cfg, **kw) if kw else self.cfg, G, PERIOD)

    def test_rest_is_detected_after_window_and_min_duration(self):
        det = self.make()
        outs = run(det, noisy(300))
        first = next(i for i, o in enumerate(outs) if o.stationary)
        # full window (W samples) then min_stationary_s of passing tests
        expected = det.W - 1 + max(1, det.min_candidate) - 1
        self.assertEqual(first, expected)
        self.assertTrue(all(o.stationary for o in outs[first:]))
        self.assertEqual(outs[first].transition, "enter")
        self.assertTrue(outs[0].flags & DetectorFlag.WINDOW_FILLING)

    def test_causal(self):
        """Outputs up to sample k do not depend on samples after k."""
        base = noisy(400, seed=3)
        alt = base[:250] + [S(k, (0.5, 0.0, 0.0), (3.0, 0.0, G)) for k in range(250, 400)]
        a, b = run(self.make(), base), run(self.make(), alt)
        for x, y in zip(a[:250], b[:250]):
            self.assertEqual((x.state, x.stats, x.reason), (y.state, y.stats, y.reason))
        self.assertNotEqual([o.state for o in a[250:]], [o.state for o in b[250:]])

    def test_entry_hysteresis_min_duration(self):
        det = self.make(min_stationary_s=1.0)
        outs = run(det, noisy(400))
        first = next(i for i, o in enumerate(outs) if o.stationary)
        self.assertEqual(first, det.W - 1 + det.min_candidate - 1)
        self.assertEqual(det.min_candidate, 100)
        self.assertEqual(outs[first - 1].reason, "min_duration")

    def test_exit_hysteresis(self):
        """A statistic between the entry and the exit threshold keeps STATIONARY but prevents a new entry."""
        thr = self.cfg.entry["gyro_rms"]
        level = 1.2 * thr                        # above entry, below exit (exit_factor 1.5)
        det = self.make(instant_gyro_rad_s=10.0)
        rest = run(det, noisy(200, sg=1e-5, sa=1e-4))
        self.assertTrue(rest[-1].stationary)
        held = run(det, [S(200 + k, (level, 0.0, 0.0)) for k in range(200)])
        self.assertTrue(all(o.stationary for o in held))
        det2 = self.make(instant_gyro_rad_s=10.0)
        never = run(det2, [S(k, (level, 0.0, 0.0)) for k in range(300)])
        self.assertFalse(any(o.stationary for o in never))
        self.assertIn("gyro_rms", never[-1].reason)

    def test_instant_exit_needs_consecutive_samples(self):
        det = self.make()
        run(det, noisy(200, sg=1e-5, sa=1e-4))
        spike = det.update(S(200, (0.008, 0.0, 0.0)))          # one sample above the instantaneous limit
        self.assertTrue(spike.stationary)
        self.assertTrue(spike.flags & DetectorFlag.INSTANT_EXCEEDED)
        det.update(S(201))
        a = det.update(S(202, (0.008, 0.0, 0.0)))
        b = det.update(S(203, (0.008, 0.0, 0.0)))
        self.assertTrue(a.stationary)
        self.assertFalse(b.stationary)
        self.assertEqual(b.transition, "exit")
        self.assertIn("instant_gyro", b.reason)

    def test_gap_and_invalid_reset_the_window(self):
        det = self.make()
        run(det, noisy(200))
        o = det.update(S(205, missing_before=4))
        self.assertEqual(o.state, MOVING)
        self.assertEqual(o.transition, "exit")
        self.assertTrue(o.flags & DetectorFlag.GAP_RESET)
        self.assertEqual(o.window_n, 1)
        det2 = self.make()
        run(det2, noisy(200))
        o = det2.invalidate(200 * PERIOD, "saturated")
        self.assertEqual(o.state, MOVING)
        self.assertTrue(o.flags & DetectorFlag.INVALID_RESET)
        self.assertEqual(det2.update(S(201)).window_n, 1)

    def test_running_sums_match_direct_statistics(self):
        det = self.make()
        samples = noisy(523, seed=9, w_bias=(0.01, -0.02, 0.003))
        outs = run(det, samples)
        last = samples[-det.W:]
        w = [s.gyro_rad_s for s in last]
        f = [s.accel_m_s2 for s in last]
        n = len(last)
        rms = math.sqrt(sum(x * x for v in w for x in v) / n)
        std = max(math.sqrt(sum(v[i] ** 2 for v in w) / n - (sum(v[i] for v in w) / n) ** 2) for i in range(3))
        dev = abs(sum(math.sqrt(sum(x * x for x in v)) for v in f) / n - G)
        self.assertAlmostEqual(outs[-1].stats[0], rms, places=12)
        self.assertAlmostEqual(outs[-1].stats[1], std, places=9)
        self.assertAlmostEqual(outs[-1].stats[2], dev, places=12)

    def test_modes(self):
        rot = [S(k, (0.0, 0.0, 0.02)) for k in range(300)]   # constant rotation 1.15 deg/s, f = g
        self.assertFalse(any(o.stationary for o in run(self.make(mode="gyro"), rot)))
        self.assertTrue(any(o.stationary for o in run(self.make(mode="accel"), rot)),
                        "the accelerometer-only detector cannot see a rotation in place")
        shake = [S(k, (0.0, 0.0, 0.0), (0.3 * math.sin(k), 0.0, G)) for k in range(300)]
        self.assertTrue(any(o.stationary for o in run(self.make(mode="gyro"), shake)))
        self.assertFalse(any(o.stationary for o in run(self.make(mode="combined"), shake)))

    def test_zaru_refused_with_accel_only_detector(self):
        import yaml
        from algorithms.zupt_zaru_ins.config import DEFAULT_CONFIG
        data = yaml.safe_load(DEFAULT_CONFIG.read_text(encoding="utf-8"))
        data["detector"]["mode"] = "accel"
        with self.assertRaises(InsConfigError):
            parse_config(data, source="test")

    def test_accel_change_exit_on_slow_horizontal_acceleration(self):
        """0.1 m/s^2 horizontal acceleration ramped in over 2 s: the norm changes by a^2/2g (5e-4), the per-axis
        window std stays small; the change of the mean specific force since the entry triggers the exit."""
        det = self.make()
        rest = noisy(200, sg=1e-5, sa=1e-4)
        self.assertTrue(run(det, rest)[-1].stationary)
        ramp = [S(200 + k, (0.0, 0.0, 0.0), (0.1 * min(1.0, k / 200.0), 0.0, G)) for k in range(400)]
        outs = run(det, ramp)
        exits = [o for o in outs if o.transition == "exit"]
        self.assertTrue(exits)
        self.assertIn("accel_change", exits[0].reason)
        det_off = self.make(exit_accel_change_m_s2=None, instant_accel_change_m_s2=None)
        run(det_off, rest)
        self.assertTrue(all(o.stationary for o in run(det_off, ramp)),
                        "without the change test the slow acceleration is classified stationary")

    def test_score_is_a_heuristic_ratio(self):
        det = self.make()
        o = run(det, noisy(200))[-1]
        self.assertLessEqual(o.score, 1.0)
        import algorithms.zupt_zaru_ins.detector as module
        self.assertIn("HEURISTIC", module.__doc__)
        self.assertNotIn("probability of", module.__doc__.lower())
        self.assertIn("indistinguishable", det.metadata()["limitation"])

    def test_constant_velocity_is_indistinguishable_from_rest(self):
        """Ambiguity: the IMU of a body cruising at constant velocity measures exactly what it measures at rest."""
        from analysis import synthetic_motion as sm
        rest = sm.sample(sm.EulerTrajectory(20.0), prefix_s=0.0)
        cruise = sm.sample(sm.EulerTrajectory(20.0, x=sm.CruiseScalar(0.5, 2.0, 2.0, 100.0)), prefix_s=0.0)

        def outputs(run_):
            det = self.make()
            return [det.update(S(k, w, f)) for k, (w, f) in enumerate(zip(run_.w_body, run_.f_body))]
        a, b = outputs(rest), outputs(cruise)
        k0 = int(6.0 / 0.01)                                     # cruise phase (constant 0.5 m/s)
        self.assertTrue(all(x.stationary and y.stationary for x, y in zip(a[k0:], b[k0:])))
        self.assertGreater(math.hypot(*cruise.truth_v[k0][:2]), 0.49)
        for x, y in zip(a[k0 + 100:], b[k0 + 100:]):
            for u, v in zip(x.stats[:5], y.stats[:5]):
                self.assertAlmostEqual(u, v, places=9)


if __name__ == "__main__":
    unittest.main()
