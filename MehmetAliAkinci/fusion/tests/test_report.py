"""Stage 5: the endpoint report. Synthetic sessions (truth known), so the numbers check the arithmetic only."""
from dataclasses import replace
import math
from pathlib import Path
import tempfile
import unittest

from fusion import config as fconfig
from fusion import paths
from fusion.report import analyze_session, errors, run, summarize
from fusion.runtime import replay_inputs
from fusion.session import SessionWriter, update_reference
from fusion.synthetic import CAL, SCENARIOS, build


def make_session(root, scenario, repeat=1, seed=None, complete=True, overrides=()):
    scenario = SCENARIOS[scenario] if isinstance(scenario, str) else scenario
    config = fconfig.apply_overrides(fconfig.FusionConfig(), list(overrides))
    inputs, truth = build(scenario, seed=seed)
    outputs, _ = replay_inputs(config, paths.DEMO_ARENA, [dict(e) for e in inputs], mode='demo')
    meta = {'params': config.as_dict(), 'synthetic': True, 'test': {'name': scenario.name, 'repeat': repeat},
            'reference': {'nominal': {'x_m': 9.0, 'y_m': 9.0, 'yaw_deg': 0.0}, 'end': None, 'points': {}}}
    writer = SessionWriter(root, scenario.name, repeat, meta, arena_path=paths.DEMO_ARENA, raw=False)
    for event in inputs:
        writer.input(event)
    for record in outputs:
        writer.output(record)
    writer.close('test', complete=complete)
    return writer.folder, truth


class ReportTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_only_measured_fields_are_compared_never_the_nominal(self):
        folder, truth = make_session(self.root, 'lturn')
        result = analyze_session(folder)
        self.assertTrue(any('no measured end reference' in f for f in result['flags']))
        self.assertFalse(any(row.get('errors') for row in result['end'].values()))
        end = truth[-1]
        update_reference(folder, {'x_m': end['x'], 'y_m': None, 'yaw_deg': end['yaw_deg']}, how='test')
        result = analyze_session(folder)
        fused = result['end']['fused']['errors']
        self.assertEqual(set(fused), {'dx_m', 'yaw_deg', 'turn_deg'})       # no dy, so no horizontal error
        self.assertLess(abs(fused['dx_m']), 0.1)                           # the nominal x is 9 m away
        self.assertLess(abs(fused['yaw_deg']), 3.0)
        self.assertEqual(set(result['end']['uwb']['errors']), {'dx_m'})    # UWB-only has no yaw
        self.assertIn('imu_causal', result['end'])

    def test_reference_moves_between_tag_and_imu_only_with_a_measured_yaw(self):
        folder, truth = make_session(self.root, 'rotate360', overrides=['mount.tag_offset_m=[0.15,0.0]'])
        end = truth[-1]
        update_reference(folder, {'x_m': end['tag_x'], 'y_m': end['tag_y']}, end_point='tag')
        result = analyze_session(folder)
        self.assertLess(result['end']['uwb']['errors']['horizontal_m'], 0.05)
        self.assertFalse(result['end']['fused'].get('errors'))
        self.assertIn('cannot move', result['end']['fused']['note'])
        update_reference(folder, {'x_m': end['tag_x'], 'y_m': end['tag_y'], 'yaw_deg': end['yaw_deg']}, end_point='tag')
        result = analyze_session(folder)
        self.assertLess(result['end']['fused']['errors']['horizontal_m'], 0.06)
        self.assertLess(abs(result['end']['fused']['errors']['turn_deg']), 5.0)

    def test_yaw_is_wrapped_and_the_total_turn_is_not(self):
        e = errors({'x_m': 0, 'y_m': 0, 'yaw_deg': 365.0}, None, None, 360.0)
        self.assertAlmostEqual(e['yaw_deg'], 5.0)
        self.assertAlmostEqual(e['turn_deg'], 5.0)
        e = errors({'x_m': 0, 'y_m': 0, 'yaw_deg': 359.0}, None, None, -1.0)
        self.assertAlmostEqual(e['yaw_deg'], 0.0)
        self.assertAlmostEqual(e['turn_deg'], 360.0)                         # a missed full turn stays visible

    def test_stop_points_use_markers_and_static_uwb_is_summarised(self):
        scenario = replace(SCENARIOS['straight'], controls=((CAL + 3.2, 'marker', {'label': 'K1'}),))
        folder, truth = make_session(self.root, scenario)
        end = truth[-1]
        update_reference(folder, points=[('K1', end['x'], end['y']), ('K9', 0.0, 0.0)])
        points = {p['label']: p for p in analyze_session(folder)['points']}
        self.assertLess(points['K1']['methods']['fused']['errors']['horizontal_m'], 0.08)
        self.assertIn('no marker', points['K9']['note'])
        folder, truth = make_session(self.root, 'static')
        update_reference(folder, {'x_m': truth[0]['tag_x'], 'y_m': truth[0]['tag_y']}, end_point='tag')
        stats = analyze_session(folder)['static_uwb']
        self.assertGreater(stats['n'], 100)
        self.assertLess(stats['mean_error_m'], 0.03)
        self.assertLess(stats['std_x_m'], 0.06)
        self.assertGreater(stats['assumed_sigma_m'], 0.0)

    def test_campaign_summary_lists_every_session_not_used(self):
        folders = []
        for repeat, seed, complete in ((1, 1, True), (2, 2, True), (3, 3, False), (4, 4, True)):
            folder, truth = make_session(self.root, 'straight', repeat, seed, complete)
            update_reference(folder, {'x_m': truth[-1]['x'], 'y_m': truth[-1]['y'], 'yaw_deg': truth[-1]['yaw_deg']})
            folders.append(folder)
        results = [analyze_session(f) for f in folders]
        table, exclusions = summarize(results)
        self.assertEqual(table, {})
        self.assertEqual(len(exclusions), 4)
        self.assertTrue(all('synthetic' in r or 'incomplete' in r for _, r in exclusions))
        table, exclusions = summarize(results, include_synthetic=True, excluded={folders[3].name: 'tag fell off'})
        reasons = dict(exclusions)
        self.assertIn('incomplete', reasons[folders[2].name])
        self.assertIn('tag fell off', reasons[folders[3].name])
        fused = table['straight']['fused']['horizontal_m']
        self.assertEqual(fused['n'], 2)
        values = sorted(abs(r['end']['fused']['errors']['horizontal_m']) for r in results[:2])
        self.assertAlmostEqual(fused['min'], values[0])
        self.assertAlmostEqual(fused['max'], values[1])
        self.assertAlmostEqual(fused['median'], sum(values) / 2)

    def test_reanalysis_with_changed_parameters_leaves_the_session_untouched(self):
        folder, truth = make_session(self.root, 'straight')
        update_reference(folder, {'x_m': truth[-1]['x'], 'y_m': truth[-1]['y']})
        before = {name: (folder / name).read_bytes() for name in ('inputs.jsonl', 'outputs.jsonl', 'session.json')}
        text, out, document = run([folder], ['ekf.zupt=false'], include_synthetic=True, out=self.root / 'analysis')
        self.assertEqual(before, {name: (folder / name).read_bytes() for name in before})
        self.assertEqual(document['changed_params'], ['ekf.zupt=false'])
        self.assertTrue((out / 'report.json').exists() and (out / 'report.txt').exists())
        self.assertIn('params changed', text)
        self.assertIn('nominal plan (not used for errors)', text)


if __name__ == '__main__':
    unittest.main()
