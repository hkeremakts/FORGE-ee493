"""Baseline INS: quaternion conventions, mechanization, gravity sign and configuration (standard library only)."""
import math
import random
import unittest

import tests.helpers  # noqa: F401  (puts the IMU folder on sys.path)
from algorithms.baseline_ins import quaternion as quat
from algorithms.baseline_ins.config import InsConfigError, load_config, parse_config
from algorithms.baseline_ins.mechanization import Mechanization, rotation_increment
from calibration import frames

G = 9.80665


def close(a, b, tol):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def mat_close(a, b, tol):
    return all(abs(a[i][j] - b[i][j]) <= tol for i in range(3) for j in range(3))


def rand_unit(rng):
    q = [rng.gauss(0, 1) for _ in range(4)]
    return quat.normalize(q)


class QuaternionConventions(unittest.TestCase):
    def setUp(self):
        self.rng = random.Random(4)

    def test_hamilton_product_and_identity(self):
        i, j, k = (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)
        self.assertTrue(close(quat.multiply(i, j), k, 0))          # Hamilton: ij = k
        self.assertTrue(close(quat.multiply(j, i), (0, 0, 0, -1), 0))
        q = rand_unit(self.rng)
        self.assertTrue(close(quat.multiply((1, 0, 0, 0), q), q, 1e-15))
        self.assertTrue(close(quat.multiply(q, quat.conjugate(q)), (1, 0, 0, 0), 1e-15))

    def test_active_rotation_z_plus_90(self):
        """q_nav_body for +90 deg about z maps body x to nav y (active, right-handed)."""
        q = quat.exp_rotation_vector((0, 0, math.pi / 2))
        self.assertTrue(close(quat.rotate(q, (1, 0, 0)), (0, 1, 0), 1e-15))
        self.assertTrue(close(quat.mat_vec(quat.to_matrix(q), (1, 0, 0)), (0, 1, 0), 1e-15))

    def test_matches_calibration_frames(self):
        for _ in range(50):
            q = rand_unit(self.rng)
            self.assertTrue(mat_close(quat.to_matrix(q), frames.quaternion_to_matrix(q), 1e-14))
            q2 = quat.from_matrix(quat.to_matrix(q))
            self.assertLess(quat.angle_between(q, q2), 1e-7)

    def test_euler_zyx_round_trip_and_composition(self):
        for _ in range(200):
            r = self.rng.uniform(-math.pi, math.pi)
            p = self.rng.uniform(-1.5, 1.5)
            y = self.rng.uniform(-math.pi, math.pi)
            q = quat.from_euler(r, p, y)
            qz = quat.exp_rotation_vector((0, 0, y))
            qy = quat.exp_rotation_vector((0, p, 0))
            qx = quat.exp_rotation_vector((r, 0, 0))
            self.assertLess(quat.angle_between(q, quat.multiply(quat.multiply(qz, qy), qx)), 1e-7)
            self.assertTrue(close(quat.to_euler(q), (r, p, y), 1e-9))

    def test_leveling_matches_calibration_roll_pitch(self):
        for _ in range(50):
            up = quat.normalize([0.0] + [self.rng.gauss(0, 0.3), self.rng.gauss(0, 0.3), 1.0])[1:]
            up = [u / math.sqrt(sum(x * x for x in up)) for u in up]
            roll, pitch = frames.roll_pitch_from_gravity(up)
            R = quat.to_matrix(quat.from_euler(roll, pitch, 0.0))
            # the body 'up' direction must map onto nav +z
            self.assertTrue(close(quat.mat_vec(R, up), (0, 0, 1), 1e-12))

    def test_exp_log_small_large_and_zero(self):
        self.assertEqual(quat.exp_rotation_vector((0, 0, 0)), (1.0, 0.0, 0.0, 0.0))
        for scale in (1e-12, 1e-6, 1e-4, 9e-4, 1.1e-3, 0.1, 1.0, 3.0):
            v = [self.rng.gauss(0, 1) for _ in range(3)]
            n = math.sqrt(sum(x * x for x in v))
            v = [x / n * scale for x in v]
            q = quat.exp_rotation_vector(v)
            self.assertAlmostEqual(quat.norm(q), 1.0, places=15)
            self.assertTrue(close(quat.log_rotation_vector(q), v, 1e-12 * max(1.0, scale)))
            self.assertAlmostEqual(quat.rotation_angle(q), scale, delta=1e-12 * max(1.0, scale))

    def test_series_branch_continuous(self):
        """The Taylor branch below 1e-3 rad and the exact branch agree at the switch."""
        a = quat.exp_rotation_vector((0.999999e-3, 0, 0))
        b = quat.exp_rotation_vector((1.000001e-3, 0, 0))
        self.assertLess(abs(a[1] - b[1]), 2e-9)
        self.assertLess(abs(a[0] - b[0]), 2e-12)

    def test_rotations_beyond_360(self):
        """Accumulating 1000 steps of 0.9 deg about z gives 900 deg = 180 deg; yaw unwraps to 900 deg."""
        q = (1.0, 0.0, 0.0, 0.0)
        unwrap = quat.AngleUnwrapper()
        for _ in range(1000):
            q = quat.normalize(quat.multiply(q, quat.exp_rotation_vector((0, 0, math.radians(0.9)))))
            unwrap.update(quat.to_euler(q)[2])
        self.assertAlmostEqual(abs(math.degrees(quat.to_euler(q)[2])), 180.0, places=6)
        self.assertAlmostEqual(math.degrees(unwrap.value), 900.0, places=6)

    def test_wrap_angle_range(self):
        for a in (-3 * math.pi, -math.pi, 0.0, math.pi, 2.5 * math.pi, 7.0):
            w = quat.wrap_angle(a)
            self.assertTrue(-math.pi < w <= math.pi)
            self.assertAlmostEqual(math.cos(w), math.cos(a), places=12)
            self.assertAlmostEqual(math.sin(w), math.sin(a), places=12)

    def test_normalization_corrects_drift(self):
        q = quat.normalize((2.0, 0.0, 0.0, 0.0))
        self.assertEqual(q, (1.0, 0.0, 0.0, 0.0))
        with self.assertRaises(ValueError):
            quat.normalize((0.0, 0.0, 0.0, 0.0))


class MechanizationTests(unittest.TestCase):
    def test_gravity_sign_stationary_and_free_fall(self):
        """A level IMU at rest measures +g on z (specific force); a_nav = R f + (0,0,-g) = 0. Free fall: f = 0."""
        m = Mechanization(G)
        q = (1.0, 0.0, 0.0, 0.0)
        f_nav, a = m.initial_acceleration(q, (0.0, 0.0, G))
        self.assertEqual(a, (0.0, 0.0, 0.0))
        self.assertEqual(f_nav, (0.0, 0.0, G))
        _, a = m.initial_acceleration(q, (0.0, 0.0, 0.0))
        self.assertEqual(a, (0.0, 0.0, -G))

    def test_inclined_stationary_zero_acceleration(self):
        m = Mechanization(G)
        q = quat.from_euler(math.radians(20), math.radians(-35), math.radians(70))
        f_body = quat.mat_vec([list(r) for r in zip(*quat.to_matrix(q))], (0.0, 0.0, G))   # R^T (0,0,g)
        _, a = m.initial_acceleration(q, f_body)
        self.assertLess(max(abs(x) for x in a), 1e-14)

    def test_zero_rate_keeps_attitude(self):
        self.assertEqual(rotation_increment((0, 0, 0), (0, 0, 0), 0.01), (0.0, 0.0, 0.0))
        m = Mechanization(G)
        q0 = quat.from_euler(0.1, 0.2, 0.3)
        f = quat.mat_vec([list(r) for r in zip(*quat.to_matrix(q0))], (0.0, 0.0, G))
        p, v, q = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), q0
        _, a = m.initial_acceleration(q, f)
        for _ in range(1000):
            p, v, q, _, a = m.propagate(p, v, q, a, (0, 0, 0), (0, 0, 0), f, 0.01)
        self.assertLess(quat.angle_between(q, q0), 1e-12)
        self.assertLess(max(abs(x) for x in p), 1e-10)

    def test_constant_acceleration_exact(self):
        """Trapezoidal integration is exact for constant acceleration: x = a t^2 / 2."""
        m = Mechanization(G)
        q = (1.0, 0.0, 0.0, 0.0)
        f = (0.3, -0.1, G + 0.05)
        p, v = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
        _, a = m.initial_acceleration(q, f)
        for _ in range(1000):
            p, v, q, _, a = m.propagate(p, v, q, a, (0, 0, 0), (0, 0, 0), f, 0.01)
        for got, acc in zip(p, (0.3, -0.1, 0.05)):
            self.assertAlmostEqual(got, 0.5 * acc * 100.0, delta=1e-9)

    def test_constant_rate_exact(self):
        """A constant body rate is integrated exactly by the exponential map (any step size)."""
        m = Mechanization(G)
        w = (0.3, -0.2, 0.5)
        q = (1.0, 0.0, 0.0, 0.0)
        p = v = a = (0.0, 0.0, 0.0)
        for _ in range(500):
            p, v, q, _, a = m.propagate(p, v, q, a, w, w, (0.0, 0.0, 0.0), 0.02)
        ref = quat.exp_rotation_vector(tuple(x * 10.0 for x in w))
        self.assertLess(quat.angle_between(q, ref), 1e-10)


class ConfigTests(unittest.TestCase):
    def test_default_config_loads(self):
        cfg = load_config()
        self.assertEqual(cfg.config_id, "baseline_ins_stage1")
        self.assertEqual(cfg.gravity_m_s2, G)
        self.assertEqual(cfg.max_integration_gap_s, 0.05)
        self.assertEqual(cfg.attitude_integration, "midpoint")
        self.assertEqual(len(cfg.sha256), 64)
        self.assertFalse(cfg.source.startswith(("C:", "/")))

    def _raw(self):
        import yaml
        from algorithms.baseline_ins.config import DEFAULT_CONFIG
        return yaml.safe_load(DEFAULT_CONFIG.read_text(encoding="utf-8"))

    def test_rejects_unknown_key_bad_enum_and_bad_numbers(self):
        data = self._raw()
        data["mechanization"]["surprise"] = 1
        with self.assertRaises(InsConfigError):
            parse_config(data)
        data = self._raw()
        data["mechanization"]["attitude_integration"] = "euler"
        with self.assertRaises(InsConfigError):
            parse_config(data)
        data = self._raw()
        data["integrity"]["max_integration_gap_s"] = -1
        with self.assertRaises(InsConfigError):
            parse_config(data)
        data = self._raw()
        data["format"] = "other/1"
        with self.assertRaises(InsConfigError):
            parse_config(data)

    def test_overrides_clear_digest(self):
        cfg = load_config().with_overrides(attitude_integration="midpoint_coning")
        self.assertIsNone(cfg.sha256)
        self.assertTrue(cfg.coning_correction)
        self.assertIn("overridden", cfg.source)


if __name__ == "__main__":
    unittest.main()
