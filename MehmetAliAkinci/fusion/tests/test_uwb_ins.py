"""UWB + IMU error-state fusion (fusion/uwb_ins). Synthetic inputs: these check the software, not the sensors.

Run from MehmetAliAkinci/:  python -m unittest fusion.tests.test_uwb_ins
"""
import math
import unittest
from pathlib import Path

import numpy as np

from fusion.uwb_ins import config as C
from fusion.uwb_ins import evaluate as ev
from fusion.uwb_ins import inertial, scenarios
from fusion.uwb_ins.engine import ImuTimeGrid, UwbInsEngine

SESSIONS = Path(__file__).resolve().parents[1] / 'data' / 'sessions'
_CACHE = {}


def case(scenario, ident):
    key = (scenario, ident)
    if key not in _CACHE:
        _CACHE[key] = scenarios.build(scenario, ident)
    return _CACHE[key]


def run(scenario, ident, variant='fused_range', algorithm=None):
    c = case(scenario, ident)
    eng, recs, _ = ev.run_case(c, ev.config_for(c, ev.MODES[variant], algorithm))
    return c, eng, recs, ev.metrics(c, eng, recs)


def events(recs, name=None):
    return [r for r in recs if r['type'] == 'event' and (name is None or r['name'] == name)]


class ConfigTest(unittest.TestCase):
    def test_defaults(self):
        cfg = C.UwbInsConfig()
        self.assertEqual(cfg.mode, 'fused')
        self.assertEqual(cfg.inertial.algorithm, 'S3_nhc')   # S3 NHC-only through the S6 interface
        self.assertEqual(cfg.uwb.update, 'range')             # direct range updates are the default

    def test_overrides_and_validation(self):
        cfg = C.UwbInsConfig().with_set(['uwb.update=position', 'geometry.tag_lever_arm_m=[0.1,0,0.2]'])
        self.assertEqual(cfg.uwb.update, 'position')
        self.assertEqual(tuple(cfg.geometry.tag_lever_arm_m), (0.1, 0.0, 0.2))
        for bad in (['uwb.nonexistent=1'], ['mode=both'], ['uwb.latency_s=0.5'], ['inertial.profile=C'],
                    ['uwb.update=fix']):
            with self.assertRaises(ValueError, msg=bad):
                C.UwbInsConfig().with_set(bad)

    def test_every_imu_stage_selectable(self):
        for name in ('S1_strapdown', 'S2_zupt_zaru', 'S3_nhc', 'S3_nhc_zupt_zaru', 'S6_deterministic'):
            self.assertIn(name, inertial.ESKF)
        for name in ('S4_heuristic', 'S4_learned', 'S5_fixed', 'S5_learned'):
            self.assertIn(name, inertial.IMU_ONLY)
        self.assertEqual(set(inertial.ALGORITHMS), set(inertial.ESKF) | set(inertial.IMU_ONLY))


class TimeGridTest(unittest.TestCase):
    def test_exact_grid_unchanged(self):
        g = ImuTimeGrid(10_000_000)
        ts = [5_000_000_000 + i * 10_000_000 for i in range(500)]
        self.assertEqual([g.map(t) for t in ts], ts)
        self.assertEqual((g.dropped, g.gaps), (0, 0))

    def test_jitter_bounded_and_gap_kept(self):
        rng = np.random.default_rng(3)
        g = ImuTimeGrid(10_000_000)
        t = 1_000_000_000 + np.arange(20000, dtype=np.int64) * 9_998_900 + rng.uniform(-2e6, 2e6, 20000).astype(np.int64)
        t[10000:] += 50_000_000                                  # 50 ms reader stall
        out = [g.map(int(x)) for x in t]
        kept = [o for o in out if o is not None]
        self.assertTrue(all(b - a >= 10_000_000 and (b - a) % 10_000_000 == 0 for a, b in zip(kept, kept[1:])))
        self.assertLess(g.max_error_ns, 7_500_001)               # below 0.75 period, also after 20000 samples
        self.assertGreaterEqual(g.gaps, 1)


class FusionTest(unittest.TestCase):
    def test_dynamic_modes_identical_inputs(self):
        _, eng_f, recs_f, fused = run('dynamic', 1)
        _, _, _, uwb = run('dynamic', 1, 'uwb_only')
        _, eng_i, _, imu = run('dynamic', 1, 'imu_only')
        self.assertIsNone(eng_f.failed)
        self.assertLess(fused['rmse_m'], 0.10)
        self.assertLess(fused['rmse_m'], uwb['rmse_m'])
        self.assertGreater(fused['available'], 0.95)
        self.assertEqual(eng_i.filter.counts['uwb_updates'], 0)  # IMU-only never sees UWB
        self.assertTrue(events(recs_f, 'started'))

    def test_no_double_counting(self):
        _, eng_r, _, _ = run('dynamic', 1)
        _, eng_p, _, _ = run('dynamic', 1, 'fused_position')
        fr, fp = eng_r.filter.counts, eng_p.filter.counts
        self.assertEqual(fr['position_updates'], 0)              # ranges OR the fix of a packet, never both
        self.assertEqual(fp['ranges_used'], 0)
        self.assertEqual(fr['uwb_packets'], eng_r.counts['uwb'])  # each packet offered to the filter exactly once
        self.assertLessEqual(fr['uwb_updates'], fr['uwb_packets'])
        self.assertEqual(fr['external_updates'], 0)

    def test_deterministic_replay(self):
        c = case('dynamic', 1)
        cfg = ev.config_for(c, ev.MODES['fused_range'])
        a = ev.run_case(c, cfg)[1]
        b = ev.run_case(c, cfg)[1]
        strip = lambda rs: [r for r in rs if r['type'] != 'summary']
        self.assertEqual(strip(a), strip(b))

    def test_static_covariance_consistent(self):
        _, _, _, m = run('static', 0)
        self.assertLess(m['rmse_m'], 0.08)
        self.assertLess(m['nees2'], 3.0)                         # overconfidence guard (bias floor)

    def test_nlos_anchor_excluded(self):
        _, _, recs, fused = run('nlos', 2)
        _, _, _, uwb = run('nlos', 2, 'uwb_only')
        self.assertLess(fused['rmse_m'], uwb['rmse_m'])
        self.assertLess(fused['rmse_m'], 0.10)
        self.assertTrue(events(recs, 'anchor_excluded'))

    def test_dropout_recovers(self):
        _, eng, _, m = run('dropout', 1)
        self.assertIsNone(eng.failed)
        self.assertIsNotNone(m['recovery_s'])
        self.assertLess(m['recovery_s'], 5.0)

    def test_delayed_uwb_used_not_dropped(self):
        _, eng, _, m = run('delay', 5)
        self.assertEqual(eng.filter.counts['late'], 0)
        self.assertGreater(eng.filter.counts['uwb_updates'], 100)
        self.assertLess(m['rmse_m'], 0.10)

    def test_anchor_relocation_and_resurvey(self):
        _, eng, recs, m = run('anchor_relocation', 4)
        self.assertEqual(eng.counts['arena_changes'], 1)
        self.assertTrue(events(recs, 'arena_changed'))
        self.assertLess(m['rmse_m'], 0.10)

    def test_initial_heading_error_converges(self):
        _, _, _, m = run('init_error', 6)
        self.assertIsNotNone(m['yaw_conv_s'])
        self.assertLess(m['yaw_conv_s'], 20.0)

    def test_status_reports_degradation(self):
        _, _, recs, _ = run('dropout', 1)
        statuses = {r['status'] for r in recs if r['type'] == 'estimate'}
        self.assertTrue({'VALID', 'DEGRADED', 'INVALID'} <= statuses)
        before = [r for r in recs if r['type'] == 'estimate' and r['status'] == 'INVALID']
        self.assertTrue(any('imu_startup' in ' '.join(r['reasons']) for r in before))

    def test_external_measurement_interface(self):
        from algorithms.zupt_zaru_ins.eskf import Measurement
        _, eng, _, _ = run('dynamic', 1)
        f = eng.filter
        H = np.zeros((2, 15))
        H[0, 0] = H[1, 1] = 1.0
        p = np.asarray(f.state().p, dtype=float)
        res = f.external(f.t_ns, Measurement('vio_xy', p[:2], p[:2], H, np.eye(2) * 0.05 ** 2, ('x', 'y')))
        self.assertTrue(res.accepted)
        self.assertEqual(f.counts['external_updates'], 1)
        self.assertIsNone(f.external(f.t_ns - 10**9, Measurement('vio_xy', p[:2], p[:2], H, np.eye(2), ('x', 'y'))))

    def test_imu_only_algorithm_refused_for_fusion(self):
        c = case('dynamic', 1)
        with self.assertRaises(ValueError):
            UwbInsEngine(ev.config_for(c, ev.MODES['fused_range'], 'S5_fixed'), c.arena, c.start, c.period_ns)

    def test_startup_motion_reported(self):
        rng = np.random.default_rng(1)
        cfg = C.UwbInsConfig().with_set(['mode=imu_only'])
        c = case('dynamic', 1)
        eng = UwbInsEngine(cfg, c.arena, {'source': 'manual', 'x': 0.0, 'y': 0.0, 'yaw_deg': 0.0}, 10_000_000)
        recs = []
        for i in range(3200):   # 32 s of rocking: the 30 s startup window must fail, not wait forever
            w = 30.0 * math.sin(i * 0.05)
            recs += eng.submit({'kind': 'imu', 'seq': i, 't_ns': 10**12 + i * 10**7,
                                'acc_g': [0.05 * math.sin(i * 0.05), 0.0, 1.0 + rng.normal(0, 0.01)],
                                'gyro_dps': [w, 0.0, 0.0]})
        recs += eng.finish()
        self.assertTrue(events(recs, 'imu_startup_failed'))
        last = [r for r in recs if r['type'] == 'estimate'][-1]
        self.assertEqual(last['status'], 'INVALID')
        self.assertIn('imu_startup_failed', ' '.join(last['reasons']))


class CliTest(unittest.TestCase):
    def test_recorded_start_spec_is_reused(self):
        from types import SimpleNamespace
        from fusion.uwb_ins import __main__ as cli
        spec = {'source': 'unknown', 'yaw_deg': 12.0, 'yaw_sigma_deg': 30.0}
        args = SimpleNamespace(start=None)
        self.assertEqual(cli._start(args, {'mode': 'unknown', 'uwb_ins_start': spec}), spec)
        self.assertEqual(cli._start(args, {'mode': 'manual', 'x0_m': 1.0, 'y0_m': 2.0, 'yaw0_deg': 5.0}),
                         {'source': 'manual', 'x': 1.0, 'y': 2.0, 'yaw_deg': 5.0})

    def test_pack_is_self_contained(self):
        import tarfile
        import tempfile
        from fusion.uwb_ins import __main__ as cli
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'b.tar.gz'
            cli.main(['pack', str(out)])
            names = tarfile.open(out).getnames()
        self.assertIn('fusion/uwb_ins/engine.py', names)
        self.assertIn('raptor/IMU/acquisition/schema.py', names)      # imported by raptor/IMU/calibration
        self.assertIn('raptor/IMU/configs/ins/hybrid_ins_s3_nhc.yaml', names)
        self.assertFalse([n for n in names if '__pycache__' in n or n.endswith(('.pt', '.npz', '.jsonl'))])


@unittest.skipUnless(any(SESSIONS.glob('*/inputs.jsonl')), 'no recorded fusion sessions on this computer')
class RecordedSessionTest(unittest.TestCase):
    def test_replay_runs_and_reports(self):
        from fusion.uwb_ins import __main__ as cli
        folder = sorted(p.parent for p in SESSIONS.glob('*/inputs.jsonl'))[0]
        evs, _ = cli.read_session(folder)
        eng = UwbInsEngine(C.UwbInsConfig(), cli._arena(folder / 'arena.yaml'),
                           {'source': 'manual', 'x': 0.0, 'y': 0.0, 'yaw_deg': 0.0}, 10_000_000)
        recs = []
        for e in evs:
            recs += eng.submit(e)
        recs += eng.finish()
        self.assertIsNone(eng.failed)
        self.assertEqual(eng.grid.dropped, 0)
        self.assertTrue(all(r['status'] in ('VALID', 'DEGRADED', 'INVALID') for r in recs if r['type'] == 'estimate'))


if __name__ == '__main__':
    unittest.main()


class GuiRuntimeTest(unittest.TestCase):
    """Browser runtime (fusion/runtime.py, ekf.engine=uwb_ins) -> fusion/uwb_ins/gui_core.py: the three sources are
    published independently and the estimator block meets GUI_CONTRACT.md."""

    def test_three_sources_and_contract(self):
        import json
        import tempfile
        from fusion import estimator_ui
        from fusion.config import FusionConfig, apply_overrides
        from fusion.runtime import replay_inputs
        from fusion.timebase import control_event
        case = scenarios.build('dynamic', 0)
        s = case.start
        t0 = case.events[0]['t_ns']
        events = [control_event(1, t0 - 3, 'imu_estimator', {'id': 'S9', 'mode': 'x'}),
                  control_event(2, t0 - 2, 'imu_estimator', {'id': 'S6', 'mode': 'deterministic'}),
                  control_event(3, t0 - 1, 'experiment_start',
                                {'mode': 'manual', 'x0_m': s['x'], 'y0_m': s['y'], 'yaw0_deg': s['yaw_deg']})]
        with tempfile.TemporaryDirectory() as tmp:
            arena = Path(tmp) / 'arena.json'
            arena.write_text(json.dumps(case.arena_doc), encoding='utf-8')
            msgs = []
            outs, core = replay_inputs(apply_overrides(FusionConfig(), ['ekf.engine=uwb_ins']), str(arena),
                                       events + case.events, publish=msgs.append)
        self.assertEqual(type(core).__name__, 'UwbInsCore')
        self.assertEqual(core.phase, 'running')
        valid = {m['source'] for m in msgs if m.get('type') == 'pose' and m['status'] != 'NO_FIX'}
        self.assertEqual(valid, {'uwb', 'imu', 'fused'})
        refused = [o for o in outs if o.get('what') == 'imu_estimator' and o.get('result') == 'refused']
        self.assertEqual(len(refused), 1)                       # unsupported pair refused, never substituted
        block = core.estimator_block(core.now_s())
        self.assertEqual(block['active'], {'id': 'S6', 'mode': 'deterministic'})
        self.assertFalse(block['simulated'])                    # replay of recorded-format inputs, not demo
        self.assertIn(block['state'], ('running', 'degraded'))
        self.assertGreater(block['rate_hz'], 50)
        estimator_ui.view(block, None, False)                   # the page's own contract check accepts it
