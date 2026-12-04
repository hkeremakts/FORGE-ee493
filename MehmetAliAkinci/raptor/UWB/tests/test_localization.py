"""Synthetic four-anchor tests of the configuration, solvers and packet-to-fix engine."""
import copy
import math
import random
import unittest

from localization.coordinate_system import parse_config
from localization.localization_engine import LocalizationEngine
from localization.simulation import make_packet
from ranging.profiles import SCHEMA, CalibrationProfile, validate

BASE = {'coordinate_system': {'units': 'cm', 'origin': [0, 0], 'width': 200, 'height': 200},
        'tag_id': 2, 'set_id': 1,
        'anchors': {1: {'x': 50, 'y': 50}, 2: {'x': 150, 'y': 50}, 3: {'x': 150, 'y': 150}, 4: {'x': 50, 'y': 150}}}
SOLVERS = ('linear', 'nls', 'robust')


def config(**changes):
    document = copy.deepcopy(BASE)
    for key, value in changes.items():
        document[key] = value
    return parse_config(document)


def exact_packet(cfg, x, y, sequence=1, drop=(), bias=None, statuses=None):
    """Noise-free packet (ranges rounded to the firmware's 1 mm)."""
    packet = make_packet(cfg, x, y, sequence, 10000 + 200 * sequence, random.Random(0), 0.0, bias,
                         {a: 1.0 for a in drop})
    for anchor, status in (statuses or {}).items():
        packet['ranges'][anchor - 1].update(status=status, distance_mm=None, timestamp_ms=None)
    return packet


class ConfigTests(unittest.TestCase):
    def test_units_convert_once_to_metres(self):
        cm = config()
        m = parse_config({**copy.deepcopy(BASE), 'coordinate_system': {'units': 'm', 'origin': [0, 0], 'width': 2, 'height': 2},
                          'anchors': {1: {'x': 0.5, 'y': 0.5}, 2: {'x': 1.5, 'y': 0.5}, 3: {'x': 1.5, 'y': 1.5}, 4: {'x': 0.5, 'y': 1.5}}})
        mm = parse_config({**copy.deepcopy(BASE), 'coordinate_system': {'units': 'mm', 'origin': [0, 0], 'width': 2000, 'height': 2000},
                           'anchors': {1: {'x': 500, 'y': 500}, 2: {'x': 1500, 'y': 500}, 3: {'x': 1500, 'y': 1500}, 4: {'x': 500, 'y': 1500}}})
        for other in (m, mm):
            self.assertAlmostEqual(other.width, cm.width)
            for anchor_id in (1, 2, 3, 4):
                self.assertAlmostEqual(other.anchors[anchor_id].x, cm.anchors[anchor_id].x)
                self.assertAlmostEqual(other.anchors[anchor_id].y, cm.anchors[anchor_id].y)
        self.assertAlmostEqual(cm.anchors[3].x, 1.5)
        self.assertAlmostEqual(cm.residual_limit, 0.15)

    def test_display_units(self):
        for units, factor in (('cm', 100), ('m', 1), ('mm', 1000)):
            cfg = config(display_units=units)
            record = LocalizationEngine(cfg).process_packet(exact_packet(cfg, 1.0, 0.8))
            self.assertEqual(record['units'], units)
            self.assertAlmostEqual(record['x'], 1.0 * factor, delta=0.002 * factor)
            self.assertAlmostEqual(record['anchors']['1']['raw'], math.hypot(0.5, 0.3) * factor, delta=0.001 * factor)

    def test_invalid_configs(self):
        with self.assertRaises(ValueError):
            config(anchors={5: {'x': 0, 'y': 0}})  # A5 belongs to set 2
        with self.assertRaises(ValueError):
            config(coordinate_system={'units': 'inch', 'width': 1, 'height': 1})
        with self.assertRaises(ValueError):
            config(solver={'name': 'kalman'})
        with self.assertRaises(ValueError):
            config(anchors={1: {'x': 'a', 'y': 0}})


class SolverTests(unittest.TestCase):
    def test_known_positions_all_solvers(self):
        cfg = config()
        for x, y in ((1.0, 1.0), (0.7, 1.3), (1.42, 0.61), (0.2, 1.9)):
            for solver in SOLVERS:
                record = LocalizationEngine(cfg, solver=solver).process_packet(exact_packet(cfg, x, y))
                self.assertEqual(record['fix_status'], 'FIX', (solver, x, y))
                self.assertEqual(record['anchors_used'], [1, 2, 3, 4])
                self.assertAlmostEqual(record['x'] / 100, x, delta=0.003, msg=solver)
                self.assertAlmostEqual(record['y'] / 100, y, delta=0.003, msg=solver)
                self.assertLess(record['residual_rms'], 0.2)

    def test_known_heights(self):
        cfg = config(anchors={1: {'x': 50, 'y': 50, 'z': 120}, 2: {'x': 150, 'y': 50, 'z': 120},
                              3: {'x': 150, 'y': 150, 'z': 40}, 4: {'x': 50, 'y': 150, 'z': 120}}, tag_z=20)
        for solver in SOLVERS:
            record = LocalizationEngine(cfg, solver=solver).process_packet(exact_packet(cfg, 0.9, 1.2))
            self.assertEqual(record['fix_status'], 'FIX')
            self.assertAlmostEqual(record['x'], 90, delta=0.3)
            self.assertAlmostEqual(record['y'], 120, delta=0.3)

    def test_one_missing_anchor_is_degraded(self):
        cfg = config()
        for solver in SOLVERS:
            record = LocalizationEngine(cfg, solver=solver).process_packet(exact_packet(cfg, 1.1, 0.9, drop=(4,)))
            self.assertEqual(record['fix_status'], 'DEGRADED')
            self.assertIn('three_anchors', record['flags'])
            self.assertEqual(record['anchors_used'], [1, 2, 3])
            self.assertEqual(record['anchors']['4']['excluded_reason'], 'status_TIMEOUT')
            self.assertAlmostEqual(record['x'], 110, delta=0.3)

    def test_fewer_than_three_is_no_fix(self):
        cfg = config()
        record = LocalizationEngine(cfg).process_packet(exact_packet(cfg, 1.0, 1.0, statuses={3: 'SYNC_LOST', 4: 'INVALID'}))
        self.assertEqual(record['fix_status'], 'NO_FIX')
        self.assertIsNone(record['x'])
        self.assertTrue(record['reason'].startswith('fewer_than_3_usable_anchors'))

    def test_degenerate_geometry_is_no_fix(self):
        cfg = config(anchors={1: {'x': 0, 'y': 50}, 2: {'x': 100, 'y': 50}, 3: {'x': 200, 'y': 50}, 4: {'x': 50, 'y': 150}})
        for solver in SOLVERS:
            record = LocalizationEngine(cfg, solver=solver).process_packet(exact_packet(cfg, 1.0, 1.0, drop=(4,)))
            self.assertEqual(record['fix_status'], 'NO_FIX')
            self.assertIn('degenerate_geometry', record['reason'])
        # The same three collinear anchors plus a fourth off the line are solvable.
        record = LocalizationEngine(cfg).process_packet(exact_packet(cfg, 1.0, 1.0))
        self.assertEqual(record['fix_status'], 'FIX')

    def test_biased_range_is_flagged_and_solvers_compared(self):
        cfg = config()
        packet = exact_packet(cfg, 0.8, 0.7, bias={3: 0.5})
        results = {s: LocalizationEngine(cfg, solver=s).process_packet(packet) for s in SOLVERS}
        for solver, record in results.items():
            self.assertEqual(record['fix_status'], 'DEGRADED', solver)
            self.assertIn('high_residual', record['flags'])
        errors = {s: math.hypot(r['x'] / 100 - 0.8, r['y'] / 100 - 0.7) for s, r in results.items()}
        # Documented non-guarantee: here the robust solver down-weights the corrupted A3 yet
        # ends farther from the truth than plain NLS.
        self.assertIn(3, results['robust']['downweighted_anchors'])
        self.assertGreater(errors['robust'], errors['nls'])

    def test_robust_vs_nls_on_identical_corrupted_grid(self):
        cfg = config()
        errors = {'nls': [], 'robust': []}
        for x in (0.3, 0.6, 0.9, 1.2, 1.5, 1.8):
            for y in (0.3, 0.6, 0.9, 1.2, 1.5, 1.8):
                packet = exact_packet(cfg, x, y, bias={2: 0.5})
                for solver in errors:
                    record = LocalizationEngine(cfg, solver=solver).process_packet(packet)
                    errors[solver].append(math.hypot(record['x'] / 100 - x, record['y'] / 100 - y))
        median = {s: sorted(e)[len(e) // 2] for s, e in errors.items()}
        # Observed on this grid: lower median error for robust, but not in every case.
        self.assertLess(median['robust'], median['nls'])
        self.assertTrue(any(r > n for r, n in zip(errors['robust'], errors['nls'])))

    def test_out_of_bounds_is_flagged_not_clamped(self):
        cfg = config()
        record = LocalizationEngine(cfg).process_packet(exact_packet(cfg, 2.3, 1.0))
        self.assertFalse(record['in_bounds'])
        self.assertIn('out_of_bounds', record['flags'])
        self.assertAlmostEqual(record['x'], 230, delta=0.3)


class EngineTests(unittest.TestCase):
    def test_missing_anchor_is_not_filled_from_previous_cycle(self):
        cfg = config()
        engine = LocalizationEngine(cfg, range_method='median')
        first = engine.process_packet(exact_packet(cfg, 1.0, 1.0, sequence=1))
        second = engine.process_packet(exact_packet(cfg, 1.0, 1.0, sequence=2, drop=(2,)))
        self.assertEqual(first['anchors_used'], [1, 2, 3, 4])
        self.assertEqual(second['anchors_used'], [1, 3, 4])
        self.assertIsNone(second['anchors']['2']['corrected'])

    def test_duplicates_and_other_tags_are_skipped(self):
        cfg = config()
        engine = LocalizationEngine(cfg)
        packet = exact_packet(cfg, 1.0, 1.0, sequence=5)
        self.assertIsNotNone(engine.process_packet(packet))
        self.assertIsNone(engine.process_packet(packet))
        other = dict(packet, tag_id=3, sequence=6)
        self.assertIsNone(engine.process_packet(other))
        self.assertEqual(engine.stats['duplicates'], 1)
        self.assertEqual(engine.stats['skipped_other_tag_or_set'], 1)

    def test_device_reset_flagged(self):
        cfg = config()
        engine = LocalizationEngine(cfg, range_method='median')
        engine.process_packet(exact_packet(cfg, 1.0, 1.0, sequence=50))
        packet = exact_packet(cfg, 1.0, 1.0, sequence=1)
        packet['timestamp_ms'] = 300
        for result in packet['ranges']:
            result['timestamp_ms'] = 290
        record = engine.process_packet(packet)
        self.assertIn('device_reset', record['flags'])
        self.assertEqual(record['anchors']['1']['filter_window'], 1)

    def test_uncalibrated_anchors_with_calibrated_method(self):
        cfg = config()
        profile = CalibrationProfile(validate({'schema': SCHEMA, 'profile_id': 'p', 'version': 1, 'units': 'm', 'pairs': [
            {'tag_id': 2, 'anchor_id': 1, 'fitted_interval_m': [0.5, 3.0], 'offset': {'status': 'ok', 'bias_m': 0.03}}]}))
        packet = exact_packet(cfg, 1.0, 1.0, bias={1: 0.03})
        record = LocalizationEngine(cfg, range_method='offset', profile=profile).process_packet(packet)
        self.assertEqual(record['calibration_profile'], 'p')
        self.assertIn('uncalibrated_anchor', record['flags'])
        self.assertEqual(record['anchors']['2']['calibration'], 'none')
        self.assertTrue(record['anchors']['1']['calibration'].startswith('offset T2-A1'))
        self.assertAlmostEqual(record['anchors']['1']['corrected'], record['anchors']['1']['raw'] - 3.0, places=3)
        self.assertEqual(record['fix_status'], 'FIX')
        self.assertAlmostEqual(record['x'], 100, delta=0.3)

    def test_raw_mode_reports_no_profile(self):
        cfg = config()
        record = LocalizationEngine(cfg, range_method='raw').process_packet(exact_packet(cfg, 1.0, 1.0))
        self.assertIsNone(record['calibration_profile'])
        self.assertIsNone(record['anchors']['1']['calibration'])

    def test_disabled_anchor(self):
        cfg = config(anchors={1: {'x': 50, 'y': 50}, 2: {'x': 150, 'y': 50}, 3: {'x': 150, 'y': 150},
                              4: {'x': 50, 'y': 150, 'enabled': False}})
        record = LocalizationEngine(cfg).process_packet(exact_packet(cfg, 1.0, 1.0))
        self.assertEqual(record['anchors']['4']['excluded_reason'], 'disabled_in_config')
        self.assertEqual(record['anchors_used'], [1, 2, 3])


if __name__ == '__main__':
    unittest.main()
