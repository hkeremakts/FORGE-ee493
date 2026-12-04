"""Range algorithms: raw, offset, affine, median and their composition."""
import unittest

from ranging.pipeline import METHODS, build_pipeline
from ranging.profiles import SCHEMA, CalibrationProfile, validate


def profile(entries=None):
    entries = entries if entries is not None else [{
        'tag_id': 2, 'anchor_id': 1, 'fitted_interval_m': [1.0, 3.0],
        'offset': {'status': 'ok', 'bias_m': 0.05},
        'affine': {'status': 'ok', 'scale': 1.02, 'offset_m': -0.01}}]
    return CalibrationProfile(validate({'schema': SCHEMA, 'profile_id': 'test-v001', 'version': 1, 'units': 'm',
                                        'pairs': entries}))


def packet(sequence, timestamp, values):
    """values: {anchor_id: distance_mm or status string}."""
    ranges = []
    for anchor in (1, 2, 3, 4):
        value = values.get(anchor, 'TIMEOUT')
        if isinstance(value, str):
            ranges.append({'anchor_id': anchor, 'distance_mm': None, 'status': value, 'timestamp_ms': None})
        else:
            ranges.append({'anchor_id': anchor, 'distance_mm': value, 'status': 'OK', 'timestamp_ms': timestamp - 10})
    return {'tag_id': 2, 'set_id': 1, 'sequence': sequence, 'timestamp_ms': timestamp, 'ranges': ranges}


def a1(pipeline, sequence, timestamp, value):
    return pipeline.process_packet(packet(sequence, timestamp, {1: value}))[0]


class RawAndCalibrationTests(unittest.TestCase):
    def test_raw_unit_conversion_and_status(self):
        out = build_pipeline('raw').process_packet(packet(1, 1000, {1: 2034, 2: 'SYNC_LOST'}))
        self.assertAlmostEqual(out[0].value_m, 2.034)
        self.assertEqual(out[0].raw_mm, 2034)
        self.assertEqual((out[1].status, out[1].value_m), ('SYNC_LOST', None))

    def test_offset_and_affine_math(self):
        prof = profile()
        offset = a1(build_pipeline('offset', prof), 1, 1000, 2050)
        self.assertAlmostEqual(offset.value_m, 2.0)
        self.assertIn('offset T2-A1 test-v001', offset.calibration)
        affine = a1(build_pipeline('affine', prof), 1, 1000, 2030)
        self.assertAlmostEqual(affine.value_m, (2.030 + 0.01) / 1.02)
        self.assertAlmostEqual(affine.raw_m, 2.030)

    def test_uncalibrated_anchor_passes_through(self):
        out = build_pipeline('offset', profile()).process_packet(packet(1, 1000, {1: 2050, 3: 1500}))
        self.assertAlmostEqual(out[2].value_m, 1.5)
        self.assertEqual(out[2].calibration, 'none')
        self.assertIn('uncalibrated', out[2].flags)

    def test_rejected_model_is_not_applied(self):
        prof = profile([{'tag_id': 2, 'anchor_id': 1, 'fitted_interval_m': [2.0, 2.0],
                         'offset': {'status': 'ok', 'bias_m': 0.02},
                         'affine': {'status': 'rejected: underdetermined'}}])
        out = a1(build_pipeline('affine', prof), 1, 1000, 2000)
        self.assertAlmostEqual(out.value_m, 2.0)
        self.assertEqual(out.calibration, 'none')

    def test_extrapolation_flag_and_raw_policy(self):
        prof = profile()
        flagged = a1(build_pipeline('offset', prof), 1, 1000, 4550)
        self.assertIn('extrapolated', flagged.flags)
        self.assertAlmostEqual(flagged.value_m, 4.5)
        raw_policy = a1(build_pipeline('offset', prof, extrapolation='raw'), 1, 1000, 4550)
        self.assertIn('extrapolated', raw_policy.flags)
        self.assertAlmostEqual(raw_policy.value_m, 4.55)
        inside = a1(build_pipeline('offset', prof), 1, 1000, 2050)
        self.assertNotIn('extrapolated', inside.flags)

    def test_invalid_results_stay_invalid_through_calibration(self):
        out = a1(build_pipeline('offset+median', profile()), 1, 1000, 'TIMEOUT')
        self.assertEqual((out.status, out.value_m), ('TIMEOUT', None))

    def test_calibrated_method_requires_profile(self):
        with self.assertRaises(ValueError):
            build_pipeline('offset')
        with self.assertRaises(ValueError):
            build_pipeline('kalman')

    def test_all_methods_build(self):
        for method in METHODS:
            pipeline = build_pipeline(method, profile())
            self.assertEqual(pipeline.method, method)
            self.assertEqual(pipeline.stages[0].name, 'raw')


class MedianFilterTests(unittest.TestCase):
    def test_causal_median_and_warm_up(self):
        pipeline = build_pipeline('median')
        outputs = [a1(pipeline, s, 1000 + 200 * s, v) for s, v in enumerate([1000, 1300, 1100, 900, 5000], 1)]
        self.assertEqual([o.filter_window for o in outputs], [1, 2, 3, 3, 3])
        self.assertAlmostEqual(outputs[0].value_m, 1.0)
        self.assertAlmostEqual(outputs[1].value_m, 1.15)
        self.assertAlmostEqual(outputs[2].value_m, 1.1)
        self.assertAlmostEqual(outputs[3].value_m, 1.1)
        self.assertAlmostEqual(outputs[4].value_m, 1.1)  # spike rejected
        self.assertEqual(outputs[4].raw_mm, 5000)

    def test_timeout_is_not_turned_into_a_measurement(self):
        pipeline = build_pipeline('median')
        a1(pipeline, 1, 1200, 1000)
        a1(pipeline, 2, 1400, 1000)
        out = a1(pipeline, 3, 1600, 'TIMEOUT')
        self.assertEqual((out.status, out.value_m, out.filter_window), ('TIMEOUT', None, None))

    def test_single_missed_cycle_keeps_history_and_stale_gap_resets(self):
        pipeline = build_pipeline('median', median_max_gap_s=0.5)
        a1(pipeline, 1, 1000, 1000)
        a1(pipeline, 2, 1200, 1010)
        a1(pipeline, 3, 1400, 'TIMEOUT')
        kept = a1(pipeline, 4, 1600, 1020)  # 0.4 s since last valid -> history kept
        self.assertEqual(kept.filter_window, 3)
        a1(pipeline, 5, 1800, 'TIMEOUT')
        a1(pipeline, 6, 2000, 'TIMEOUT')
        reset = a1(pipeline, 7, 2200, 3000)  # 0.6 s gap -> reset
        self.assertEqual(reset.filter_window, 1)
        self.assertIn('filter_reset_gap', reset.flags)
        self.assertAlmostEqual(reset.value_m, 3.0)

    def test_device_reset_clears_history(self):
        pipeline = build_pipeline('median')
        for s in range(1, 4):
            a1(pipeline, 100 + s, 50000 + 200 * s, 2000)
        out = a1(pipeline, 0, 300, 4000)  # sequence and tag clock restarted
        self.assertEqual(out.filter_window, 1)
        self.assertIn('filter_reset_device', out.flags)
        self.assertAlmostEqual(out.value_m, 4.0)

    def test_pairs_have_separate_histories(self):
        pipeline = build_pipeline('median')
        for s, (v1, v2) in enumerate([(1000, 3000), (1000, 3000)], 1):
            out = pipeline.process_packet(packet(s, 1000 + 200 * s, {1: v1, 2: v2}))
        self.assertAlmostEqual(out[0].value_m, 1.0)
        self.assertAlmostEqual(out[1].value_m, 3.0)
        self.assertEqual((out[0].filter_window, out[1].filter_window), (2, 2))

    def test_reset_method(self):
        pipeline = build_pipeline('median')
        a1(pipeline, 1, 1000, 1000)
        pipeline.reset()
        self.assertEqual(a1(pipeline, 2, 1200, 2000).filter_window, 1)

    def test_offset_plus_median_order(self):
        pipeline = build_pipeline('offset+median', profile())
        values = [a1(pipeline, s, 1000 + 200 * s, v).value_m for s, v in enumerate([2050, 2150, 2070], 1)]
        self.assertAlmostEqual(values[-1], 2.02)  # median(2.00, 2.10, 2.02)


if __name__ == '__main__':
    unittest.main()
