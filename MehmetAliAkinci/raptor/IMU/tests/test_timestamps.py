"""Sample ids, nominal times, gap estimation, effective rate, monotonicity (Stage A)."""
import unittest

import tests.helpers  # noqa: F401  (path set-up)
from acquisition.timestamp_manager import TimestampManager

P = 10_000_000


def packets(n):
    return [(i, 0, 16384, 2000, 0, 0, 0) for i in range(n)]


class Timestamps(unittest.TestCase):
    def test_continuous(self):
        ts = TimestampManager(P)
        t = 5_000_000_000
        rows = []
        for k in range(50):
            t += 2 * P
            rows += ts.assign(packets(2), [t + 1000] * 2, t, 2)
        self.assertEqual([r[0] for r in rows], list(range(100)))
        self.assertEqual([r[1] for r in rows], [i * P for i in range(100)])
        self.assertEqual(ts.gap_count, 0)
        self.assertEqual(ts.estimated_missing, 0)

    def test_gap_estimate(self):
        ts = TimestampManager(P)
        t = 0
        for _ in range(10):
            t += 2 * P
            ts.assign(packets(2), [t] * 2, t, 2)
        ts.mark_discontinuity("fifo_overflow", t + 50 * P)
        t += 51 * P                       # 49 samples never received, then 2 new ones in the FIFO
        rows = ts.assign(packets(2), [t] * 2, t, 2)
        self.assertEqual(rows[0][0], 20)  # sample_id has no hole
        gap = ts.gaps[0]
        self.assertEqual(gap["after_sample_id"], 19)
        self.assertEqual(gap["estimated_missing_samples"], 49)
        self.assertEqual(rows[0][1], (20 + 49) * P)
        self.assertEqual(ts.segment_count, 2)
        self.assertEqual(gap["reasons"], ["fifo_overflow"])

    def test_reset_without_loss(self):
        ts = TimestampManager(P)
        t = 0
        for _ in range(5):
            t += 2 * P
            ts.assign(packets(2), [t] * 2, t, 2)
        ts.mark_discontinuity("stall_no_data", t)
        t += 2 * P
        rows = ts.assign(packets(2), [t] * 2, t, 2)
        self.assertEqual(ts.gaps[0]["estimated_missing_samples"], 0)
        self.assertEqual(rows[0][1], 10 * P)

    def test_discontinuity_before_data_is_not_a_gap(self):
        ts = TimestampManager(P)
        ts.mark_discontinuity("fifo_overflow", 0)
        ts.assign(packets(1), [P], P, 1)
        self.assertEqual(ts.gap_count, 0)

    def test_effective_rate_from_fit(self):
        ts = TimestampManager(P)
        true_period = P * 100 / 99.5      # sensor clock 0.5 % slow
        t = 0.0
        for k in range(3000):
            t += true_period
            ts.assign(packets(1), [int(t)], int(t + 3_000_000), 1)
        rep = ts.report()
        self.assertAlmostEqual(rep["effective_rate_hz_fit"], 99.5, places=3)
        self.assertAlmostEqual(rep["effective_rate_hz_span"], 99.5, places=2)

    def test_gap_uses_effective_period(self):
        ts = TimestampManager(P)
        true_period = int(P * 100 / 98)   # 2 % slow sensor clock
        t = 0
        for _ in range(2000):
            t += true_period
            ts.assign(packets(1), [t], t + P // 2, 1)
        ts.mark_discontinuity("fifo_overflow", t)
        t += 501 * true_period            # 500 lost
        ts.assign(packets(1), [t], t + P // 2, 1)
        self.assertLessEqual(abs(ts.gaps[0]["estimated_missing_samples"] - 500), 1)

    def test_monotonic_violation_counted(self):
        ts = TimestampManager(P)
        ts.assign(packets(1), [100], 100, 1)
        ts.assign(packets(1), [50], 150, 1)
        self.assertEqual(ts.monotonic_violations, 1)

    def test_bounded_gap_list(self):
        ts = TimestampManager(P, max_listed=3)
        t = 0
        for i in range(10):
            t += 5 * P
            ts.assign(packets(1), [t], t, 1)
            ts.mark_discontinuity("x", t)
        self.assertEqual(len(ts.gaps), 3)
        self.assertEqual(ts.gap_count, 9)
        self.assertEqual(ts.estimated_missing, 9 * 4)


if __name__ == "__main__":
    unittest.main()
