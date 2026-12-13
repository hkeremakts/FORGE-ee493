"""15-state error covariance of the baseline INS (needs numpy; skipped without it)."""
import math
import unittest

import tests.helpers  # noqa: F401

try:
    import numpy as np
except ImportError:          # pragma: no cover - the Pi runtime has no numpy
    np = None


@unittest.skipIf(np is None, "numpy not installed (navigation-only runtime)")
class CovarianceTests(unittest.TestCase):
    def setUp(self):
        from algorithms.baseline_ins.covariance import ErrorStateCovariance
        from algorithms.baseline_ins import quaternion as quat
        self.C = np.array(quat.to_matrix(quat.from_euler(0.2, -0.1, 0.7)))
        self.f = np.array([0.3, -0.2, 9.80665])
        self.cov = ErrorStateCovariance((3e-4, 2.5e-4, 2e-4), (2e-3, 2.2e-3, 2.6e-3), (1e-5, 2e-5, 1.5e-5),
                                        (1e-4, 2e-4, 3e-4))

    def test_phi_is_matrix_exponential(self):
        dt = 0.5
        Phi, _ = self.cov.transition(self.C, self.f, dt)
        F, _ = self.cov.matrices(self.C, self.f, dt)
        series = np.eye(15)
        term = np.eye(15)
        for k in range(1, 12):
            term = term @ (F * dt) / k
            series = series + term
        self.assertLess(np.abs(Phi - series).max(), 1e-12)
        self.assertLess(np.abs(np.linalg.matrix_power(F, 4)).max(), 1e-12)     # nilpotent: exact at order 3

    def test_qd_matches_fine_riccati(self):
        dt = 0.5
        _, Qd = self.cov.transition(self.C, self.f, dt)
        F, Q = self.cov.matrices(self.C, self.f, dt)
        n = 20000
        h = dt / n
        P = np.zeros((15, 15))
        for _ in range(n):                      # RK2 (Heun) on the Lyapunov equation from P = 0
            k1 = F @ P + P @ F.T + Q
            Pm = P + h * k1
            k2 = F @ Pm + Pm @ F.T + Q
            P = P + 0.5 * h * (k1 + k2)
        scale = np.abs(Qd).max()
        self.assertLess(np.abs(P - Qd).max() / scale, 1e-6)

    def test_yaw_variance_analytic(self):
        """Stationary, level: var(yaw) = N^2 t + sigma_b0^2 t^2 + K^2 t^3 / 3 (rate white noise, initial bias,
        bias random walk) with exact discrete propagation."""
        from algorithms.baseline_ins.covariance import ErrorStateCovariance
        N, K, sb0 = 2e-4, 3e-5, 1e-3
        cov = ErrorStateCovariance((N,) * 3, (2e-3,) * 3, (K,) * 3, (1e-4,) * 3)
        P0 = ErrorStateCovariance.initial_covariance(np.eye(3), 9.80665, 0.0, (sb0,) * 3, (0.0,) * 3)
        cov.initialize(P0)
        dt = 0.01
        for _ in range(6000):
            cov.propagate(np.eye(3), np.array([0.0, 0.0, 9.80665]), dt)
        t = 60.0
        expected = N ** 2 * t + sb0 ** 2 * t ** 2 + K ** 2 * t ** 3 / 3
        self.assertAlmostEqual(cov.P[8, 8] / expected, 1.0, places=9)

    def test_symmetric_psd_and_health(self):
        from algorithms.baseline_ins.covariance import ErrorStateCovariance
        P0 = ErrorStateCovariance.initial_covariance(self.C, 9.80665, 0.001, (2e-4,) * 3, (0.03,) * 3, 1e-4)
        self.cov.initialize(P0)
        for k in range(3000):
            f = self.f + np.array([math.sin(k / 50.0), math.cos(k / 70.0), 0.0])
            self.cov.propagate(self.C, f, 0.01)
        P = self.cov.P
        self.assertTrue(np.array_equal(P, P.T))
        h = self.cov.health()
        self.assertTrue(h["positive_semidefinite"])
        self.assertTrue(h["finite"])
        self.assertGreaterEqual(np.linalg.eigvalsh(P).min(), -1e-12 * np.abs(P).max())

    def test_leveling_correlation_cancels_accel_bias_at_rest(self):
        """With only an initial accelerometer-bias uncertainty, leveling absorbs its horizontal part: a stationary
        level IMU then predicts no horizontal velocity error growth from it (P0 correlation)."""
        from algorithms.baseline_ins.covariance import ErrorStateCovariance
        cov = ErrorStateCovariance((0.0,) * 3, (0.0,) * 3, (0.0,) * 3, (0.0,) * 3)
        P0 = ErrorStateCovariance.initial_covariance(np.eye(3), 9.80665, 0.0, (0.0,) * 3, (0.05,) * 3)
        cov.initialize(P0)
        for _ in range(1000):
            cov.propagate(np.eye(3), np.array([0.0, 0.0, 9.80665]), 0.01)
        # round-off only: without the correlation the horizontal sigma would be 0.5 m/s (variance 0.25)
        self.assertLess(cov.P[3, 3], 1e-15 * cov.P[5, 5])
        self.assertLess(cov.P[4, 4], 1e-15 * cov.P[5, 5])
        self.assertAlmostEqual(cov.P[5, 5], (0.05 * 10.0) ** 2, places=9)     # vertical bias is not absorbed

    def test_mounting_rotates_sensor_noise(self):
        from algorithms.baseline_ins.covariance import ErrorStateCovariance
        R = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
        cov = ErrorStateCovariance((1e-4, 3e-4, 2e-4), (1.0, 2.0, 3.0), (0.0,) * 3, (0.0,) * 3, R_body_sensor=R)
        self.assertTrue(np.allclose(np.diag(cov.Sa), [4.0, 1.0, 9.0]))



if __name__ == "__main__":
    unittest.main()
