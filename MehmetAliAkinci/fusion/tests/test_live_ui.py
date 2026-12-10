"""The simplified page's backend: what each connection/data row says, the arena panel, review and demo
policies, trail breaks. Fake sensors only (tests); nothing here touches hardware or the real arena file."""
import json
from pathlib import Path
import tempfile
import unittest

from fusion import config as fconfig
from fusion import paths
from fusion.acquisition import LiveAcquisition
from fusion.runtime import Runtime
from fusion.session import load_session
from fusion.status import alerts, conditions, empty_facts
from fusion.web import GAP_S, LiveApp, ServeApp, TrailHub
from livemap.state import pose_message
from localization.coordinate_system import load_config

from .helpers import FakeImu, FakeSerialSource, live_arena
from .test_web import wait_for


def todo_arena(folder):
    """The test geometry with A2-A4 not measured: packets arrive, no position can be computed."""
    text = live_arena(folder).read_text(encoding='utf-8')
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped[:2] in ('2:', '3:', '4:') and '{' in stripped:
            indent = line[:len(line) - len(line.lstrip())]
            line = f'{indent}{stripped[:2]} {{x: TODO, y: TODO, z: TODO}}'
        lines.append(line)
    path = Path(folder) / 'arena_todo.yaml'
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return path


class Rig:
    """A live Pi program with fake sensors (LiveApp, as fusion_cli.py live builds it)."""

    def __init__(self, test, imu=True, uwb=True, arena=None, imu_opener=None):
        folder = tempfile.TemporaryDirectory()
        test.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        config = fconfig.apply_overrides(fconfig.FusionConfig(), ['init.calibration_s=2.0'])
        self.arena = arena(self.root) if callable(arena) else live_arena(self.root)
        self.hub = TrailHub()
        self.runtime = Runtime(config, self.arena, 'live', self.hub, sessions_root=self.root / 'sessions', live_ticks=True)
        self.opened = []

        def serial(on_reconnect, on_error):           # counts how often the tag's port is opened
            self.opened.append(1)
            return FakeSerialSource(on_reconnect=on_reconnect, on_error=on_error)

        self.acquisition = LiveAcquisition(self.runtime, imu_opener=(imu_opener or FakeImu) if imu else None,
                                           serial=serial if uwb else None)
        self.app = LiveApp(self.runtime, self.acquisition)
        self.acquisition.start()
        self.runtime.start()
        test.addCleanup(self.runtime.stop)
        test.addCleanup(self.acquisition.stop)

    def row(self, key):
        self.runtime.snapshot(force=True)
        return next(r for r in self.app.status()['conditions'] if r['key'] == key)

    def latest(self, source):
        return next((m for m in self.hub.snapshot() if m['source'] == source), None)

    def start(self, **init):
        init = init or {'mode': 'manual', 'x0_m': 0.0, 'y0_m': 0.0, 'yaw0_deg': 0.0}
        self.app.control('experiment_start', init)


class LiveStateTests(unittest.TestCase):
    def test_uwb_map_works_without_imu(self):
        rig = Rig(self, imu=False)
        self.assertTrue(wait_for(lambda: (rig.latest('uwb') or {}).get('status') == 'FIX', 10))
        self.assertEqual(rig.row('uwb_data')['level'], 'ok')
        self.assertEqual(rig.row('uwb_fix')['level'], 'ok')
        imu = rig.row('imu_data')
        self.assertEqual(imu['level'], 'off')
        self.assertIn('UWB haritası çalışmaya devam ediyor', imu['text'])
        self.assertEqual(rig.row('imu_pose')['level'], 'wait')
        self.assertEqual(alerts([rig.row(k) for k in ('uwb_data', 'uwb_fix', 'imu_data')]), [])
        self.assertIn('uwb', rig.hub.trails())

    def test_uwb_map_works_with_a_failing_imu(self):
        rig = Rig(self, imu_opener=lambda: FakeImu(fail_after=1))
        self.assertTrue(wait_for(lambda: (rig.latest('uwb') or {}).get('status') == 'FIX', 10))
        self.assertTrue(wait_for(lambda: rig.row('imu_data')['level'] == 'error', 10))
        self.assertIn('UWB haritası çalışmaya devam ediyor', rig.row('imu_data')['text'])
        doc = rig.app.status()
        self.assertNotIn('imu_data', [a['text'] for a in doc['alerts']])   # the IMU is not in use: no alarm on the map
        self.assertFalse(any('IMU' in a['text'] for a in doc['alerts']))

    def test_imu_without_uwb_starts_and_fuses_with_imu_only(self):
        rig = Rig(self, uwb=False)
        self.assertEqual(rig.row('uwb_data')['level'], 'off')
        self.assertIn('Başlangıç konumu ve yönü girilmedi', rig.row('imu_pose')['text'])
        rig.start()
        self.assertTrue(wait_for(lambda: rig.runtime.core.phase == 'calibrating', 5))
        self.assertIn('kalibrasyonu', rig.row('imu_pose')['text'])
        self.assertTrue(wait_for(lambda: rig.runtime.core.phase == 'running', 10), rig.runtime.core.phase_text)
        self.assertTrue(wait_for(lambda: (rig.latest('imu') or {}).get('status') == 'FIX', 5))
        self.assertEqual(rig.row('imu_pose')['level'], 'ok')
        fusion = rig.row('fusion')
        self.assertEqual(fusion['level'], 'warn')
        self.assertIn('yalnız IMU ile ilerliyor, belirsizlik artıyor', fusion['text'])

    def test_packets_without_a_position_draw_nothing(self):
        rig = Rig(self, imu=False, arena=todo_arena)
        self.assertTrue(wait_for(lambda: rig.runtime.core.stats['uwb_packets'] >= 5, 10))
        latest = rig.latest('uwb')
        self.assertEqual(latest['status'], 'NO_FIX')
        self.assertIsNone(latest['pose'])
        self.assertNotIn('uwb', rig.hub.trails())
        fix = rig.row('uwb_fix')
        self.assertEqual((fix['level'], fix['action']), ('error', 'arena'))
        self.assertIn('A2, A3, A4 ölçülmedi', fix['text'])
        self.assertIn('Alan ayarları eksik', [a['text'] for a in rig.app.status()['alerts']][0])

    def test_one_serial_reader_through_arena_changes_and_recordings(self):
        rig = Rig(self, imu=False)
        self.assertTrue(wait_for(lambda: rig.latest('uwb') is not None, 10))
        form = rig.app.arena_form()['form']
        form['tag_z'] = 25
        rig.app.set_arena(form)
        rig.app.control('session_start', {'name': 'static', 'repeat': 1})
        self.assertTrue(wait_for(lambda: rig.runtime.session is not None, 5))
        rig.app.control('session_stop', {})
        self.assertTrue(wait_for(lambda: rig.runtime.session is None, 5))
        self.assertEqual(len(rig.opened), 1)             # the port was opened once, by one reader

    def test_stopping_a_recording_keeps_the_live_view(self):
        rig = Rig(self)
        rig.app.control('session_start', {'name': 'static', 'repeat': 1, 'init': {'mode': 'none'}})
        self.assertTrue(wait_for(lambda: rig.runtime.session is not None and rig.latest('uwb') is not None, 10))
        rig.app.control('session_stop', {})
        self.assertTrue(wait_for(lambda: rig.runtime.session is None, 5))
        t_stop = rig.latest('uwb')['t']
        self.assertTrue(wait_for(lambda: rig.latest('uwb')['t'] > t_stop + 0.5, 10))   # still updating
        self.assertEqual(rig.app.readers()['uwb']['state'], 'up')
        self.assertEqual(rig.app.readers()['imu']['state'], 'up')

    def test_old_recordings_and_demo_are_refused_live(self):
        rig = Rig(self, imu=False)
        for name, value in (('open_imu', {'recording': 'x.csv'}), ('open', {'session': 'x'}), ('demo', {'scenario': 'tour'})):
            with self.assertRaises(ValueError):
                rig.app.control(name, value)
        self.assertFalse(rig.app.synthetic())
        self.assertEqual(rig.app.status()['purpose'], 'live')


class ArenaPanelTests(unittest.TestCase):
    def cm_arena(self, folder):
        text = ('coordinate_system:\n  origin: [-300, -400]\n  width: 600\n  height: 900\n  units: cm\n'
                '  x_axis: east\n  y_axis: north\n\ntag_id: 2\nset_id: 1\ntag_z: 0\n\nanchors:\n'
                '  1: {x: 30, y: -86, z: 110}\n  2: {x: TODO, y: TODO, z: TODO}\n  3: {x: TODO, y: TODO, z: TODO}\n'
                '  4: {x: TODO, y: TODO, z: TODO}\n')
        path = Path(folder) / 'arena_cm.yaml'
        path.write_text(text, encoding='utf-8')
        return path

    def test_form_in_file_units_preview_in_metres(self):
        rig = Rig(self, imu=False, uwb=False, arena=self.cm_arena)
        doc = rig.app.arena_form()
        self.assertEqual(doc['units'], 'cm')
        self.assertEqual(doc['per_metre'], 100.0)
        self.assertEqual((doc['form']['x_min'], doc['form']['x_max']), (-300.0, 300.0))
        self.assertTrue(doc['editable'])
        self.assertIn('sahada bugün kontrol edildikleri anlamına gelmez', doc['notes'][0])
        self.assertTrue(any('tag z' in w for w in doc['warnings']))
        form = doc['form']
        form['anchors'] = {'1': {'x': 30, 'y': -86, 'z': 110}, '2': {'x': 250, 'y': -86, 'z': 110},
                           '3': {'x': 250, 'y': 350, 'z': 110}, '4': None}
        preview = rig.app.arena_preview(form)
        self.assertEqual((preview['width_m'], preview['height_m']), (6.0, 9.0))
        arena = preview['arena']
        self.assertEqual((arena['x_min'], arena['y_max']), (-3.0, 5.0))
        self.assertEqual([(a['id'], a['x']) for a in arena['anchors'] if a['state'] == 'measured'],
                         [(1, 0.3), (2, 2.5), (3, 2.5)])
        self.assertEqual(rig.arena.read_text(encoding='utf-8').count('TODO'), 9)   # a preview saves nothing

    def test_bad_values_are_refused_in_turkish(self):
        rig = Rig(self, imu=False, uwb=False, arena=self.cm_arena)
        base = rig.app.arena_form()['form']
        cases = [
            (dict(base, x_max=-500), 'en büyük'),
            (dict(base, anchors=dict(base['anchors'], **{'1': {'x': 900, 'y': 0, 'z': 100}})), 'alanın dışında'),
            (dict(base, anchors=dict(base['anchors'], **{'2': {'x': 10, 'y': None, 'z': None}})), 'üçünü de'),
            (dict(base, tag_z='abc'), 'Etiket yüksekliği'),
        ]
        before = rig.arena.read_bytes()
        for form, words in cases:
            with self.assertRaises(ValueError) as caught:
                rig.app.set_arena(form)
            self.assertIn(words, str(caught.exception))
            with self.assertRaises(ValueError):
                rig.app.arena_preview(form)
        self.assertEqual(rig.arena.read_bytes(), before)

    def test_save_reload_and_the_solver_uses_it(self):
        rig = Rig(self, uwb=False, arena=self.cm_arena)
        rig.start()
        self.assertTrue(wait_for(lambda: rig.runtime.core.phase in ('calibrating', 'running'), 5))
        old_session = rig.app.arena()['session']
        form = rig.app.arena_form()['form']
        self.assertTrue(rig.app.arena_form()['experiment_running'])
        form.update(x_min=-200, tag_z=21.5)
        form['anchors'] = {'1': {'x': 30, 'y': -86, 'z': 110}, '2': {'x': 250, 'y': -86, 'z': 110},
                           '3': {'x': 250, 'y': 350, 'z': 110}, '4': {'x': -150, 'y': 350, 'z': 110}}
        result = rig.app.set_arena(form)
        self.assertTrue(result['saved'])
        self.assertTrue(result['stopped_experiment'])
        self.assertIn('yeni başlangıç gerekli', result['text'])
        saved = load_config(rig.arena)                        # the file the solver reads at the next start too
        self.assertEqual(saved.units, 'cm')
        self.assertAlmostEqual(saved.origin[0], -2.0)
        self.assertAlmostEqual(saved.tag_z, 0.215)
        self.assertEqual(sorted(saved.anchors), [1, 2, 3, 4])
        estimator = rig.runtime.core.uwb_map.estimator.config
        self.assertAlmostEqual(estimator.tag_z, 0.215)        # used at once, not only drawn
        self.assertEqual(rig.runtime.core.phase, 'idle')
        self.assertNotEqual(rig.app.arena()['session'], old_session)
        again = rig.app.arena_form()['form']                    # "reload"
        self.assertEqual((again['x_min'], again['tag_z']), (-200.0, 21.5))
        self.assertFalse(rig.arena.with_name(rig.arena.name + '.tmp').exists())

    def test_refused_while_recording_and_the_session_copy_never_changes(self):
        rig = Rig(self, imu=False)
        rig.app.control('session_start', {'name': 'static', 'repeat': 1})
        self.assertTrue(wait_for(lambda: rig.runtime.session is not None, 5))
        self.assertFalse(rig.app.arena_form()['editable'])
        self.assertIn('Kayıt sürüyor', rig.app.arena_form()['lock'])
        form = rig.app.arena_form()['form']
        form['tag_z'] = 33                                       # cm, the units of the file
        with self.assertRaises(ValueError) as caught:
            rig.app.set_arena(form)
        self.assertIn('Önce kaydı durdurun', str(caught.exception))
        rig.app.control('session_stop', {})
        self.assertTrue(wait_for(lambda: rig.runtime.session is None, 5))
        folder = rig.runtime.last_session_folder
        copy = (folder / 'arena.yaml').read_bytes()
        rig.app.set_arena(form)                                 # now allowed: the next session uses it
        self.assertEqual((folder / 'arena.yaml').read_bytes(), copy)
        self.assertAlmostEqual(load_config(rig.arena).tag_z, 0.33)
        self.assertNotAlmostEqual(load_config(folder / 'arena.yaml').tag_z, 0.33)

    def test_demo_applies_in_memory_and_review_is_read_only(self):
        demo_before = paths.DEMO_ARENA.read_bytes()
        app = ServeApp(fconfig.FusionConfig(), sessions_root=Path(tempfile.gettempdir()) / 'none_here', purpose='demo')
        self.addCleanup(app.stop)
        with self.assertRaises(ValueError):
            app.set_arena({})                                   # nothing loaded
        app._load('demo', 'straight')
        form = app.arena_form()['form']
        form['tag_z'] = 31                                       # cm, the units of the demo file
        result = app.set_arena(form)
        self.assertFalse(result['saved'])
        app._requests()                                          # the player regenerates the scenario
        self.assertAlmostEqual(app.runtime.core.uwb_map.estimator.config.tag_z, 0.31)
        self.assertEqual(paths.DEMO_ARENA.read_bytes(), demo_before)
        review = ServeApp(fconfig.FusionConfig(), sessions_root=Path(tempfile.gettempdir()) / 'none_here')
        self.addCleanup(review.stop)
        self.assertIn('Kayıt inceleme', review.arena_lock())
        with self.assertRaises(ValueError):
            review.set_arena(form)


class ReviewTests(unittest.TestCase):
    def imu_recording(self, folder):
        """An imu_odometry recording (still IMU, 2 s calibration, 3 s run) with a measured end pose."""
        imu, rows, t = FakeImu(5), ['phase,t_s,ax_g,ay_g,az_g,gx_dps,gy_dps,gz_dps'], 0.0
        for phase, count in (('cal', 200), ('run', 300)):
            for _ in range(count):
                t += 0.01
                rows.append(','.join([phase, f'{t:.4f}'] + [f'{v:.5f}' for v in imu.read()]))
        path = Path(folder) / 'static_r1_20261210_120000.csv'
        path.write_text('\n'.join(rows) + '\n', encoding='utf-8')
        path.with_suffix('.json').write_text(json.dumps({'test': 'static', 'run': 1, 'started': '2026-12-10T12:00:00+0300',
                                                         'truth': {'x_m': 0.0, 'y_m': 0.0, 'yaw_deg': 0.0,
                                                                   'measured': ['x_m', 'y_m']}}), encoding='utf-8')
        return path

    def test_review_starts_empty_and_refuses_demo(self):
        app = ServeApp(fconfig.FusionConfig(), sessions_root=Path(tempfile.gettempdir()) / 'none_here')
        self.addCleanup(app.stop)
        app.step(1.0)
        self.assertIsNone(app.source)
        self.assertEqual(app.hub.snapshot(), [])                # nothing plays until "Kayıt Aç"
        self.assertEqual(app.arena()['anchors'], [])
        self.assertTrue(app.arena()['fusion']['empty'])
        status = app.status()
        self.assertEqual((status['mode'], status['purpose'], status['synthetic']), ('replay', 'review', False))
        self.assertIn('Kayıt Aç', status['conditions'][0]['text'])
        with self.assertRaises(ValueError):
            app.control('demo', {'scenario': 'tour'})
        with self.assertRaises(ValueError):
            app._load('demo', 'tour')
        with self.assertRaises(ValueError):
            app.control('pause', {})

    def test_an_imu_only_recording_is_never_mixed_with_uwb(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.imu_recording(folder.name)
        app = ServeApp(fconfig.FusionConfig(), sessions_root=Path(folder.name) / 'none', imu_folder=folder.name)
        self.addCleanup(app.stop)
        listing = app.sessions()['imu_recordings']
        self.assertEqual([r['name'] for r in listing], ['static_r1_20261210_120000.csv'])
        with self.assertRaises(ValueError):
            app.control('open_imu', {'recording': '../secret.csv'})
        app.control('open_imu', {'recording': listing[0]['name']})
        app._requests()
        while not app.finished:
            app.step(1.0, budget_s=10.0)
        latest = {m['source']: m for m in app.hub.snapshot()}
        self.assertEqual(set(latest), {'imu'})                  # no UWB, no fused, none invented
        self.assertEqual(latest['imu']['status'], 'FIX')
        self.assertEqual(set(app.hub.trails()), {'imu'})
        arena = app.arena()
        self.assertEqual(arena['anchors'], [])
        self.assertTrue(arena['fusion']['no_uwb'])
        self.assertEqual(arena['fusion']['measured_end'], {'x_m': 0.0, 'y_m': 0.0, 'point': 'imu'})
        rows = {r['key']: r for r in app.status()['conditions']}
        self.assertEqual((rows['uwb_data']['level'], rows['fusion']['level']), ('off', 'off'))
        with self.assertRaises(ValueError):
            app.arena_form()


class TrailTests(unittest.TestCase):
    def test_gaps_and_lost_fixes_break_the_trail(self):
        hub = TrailHub(period_s=0.0)
        for t in (0.0, 0.2, 0.4):
            hub.publish(pose_message('uwb', t, 'FIX', t, 0.0))
        hub.publish(pose_message('uwb', 0.6, 'NO_FIX', reason='no fix'))
        hub.publish(pose_message('uwb', 0.8, 'FIX', 0.8, 0.0))
        hub.publish(pose_message('uwb', 0.8 + GAP_S['uwb'] + 0.1, 'FIX', 2.0, 0.0))
        hub.publish(pose_message('imu', 0.0, 'FIX', 0.0, 0.0, 0.0))
        hub.publish(pose_message('imu', 0.6, 'FIX', 0.1, 0.0, 0.0))     # IMU: 0.5 s is already a gap
        trail = hub.trails()
        self.assertEqual([p['brk'] for p in trail['uwb']], [False, False, False, True, True])
        self.assertEqual([p['brk'] for p in trail['imu']], [False, True])


class StatusTextTests(unittest.TestCase):
    def test_texts_follow_what_was_observed(self):
        facts = empty_facts()
        rows = {r['key']: r for r in conditions(facts, 'live', {'imu': {'state': 'up'}, 'uwb': {'state': 'up'}})}
        self.assertEqual(rows['uwb_data']['text'], 'Pi bağlı, UWB verisi bekleniyor.')
        self.assertEqual(rows['fusion']['text'], 'Füzyon için gerekli veriler henüz hazır değil (IMU başlangıcı bekleniyor).')
        facts['experiment']['phase'] = 'interrupted'
        rows = {r['key']: r for r in conditions(facts, 'live', {})}
        self.assertIn('boşluk üzerinden hesaba devam edilmez', rows['imu_pose']['text'])
        self.assertEqual(rows['imu_pose']['level'], 'error')
        for row in rows.values():
            self.assertNotIn('kapalı', row['text'].replace('okuyucusu kapalı', ''))


if __name__ == '__main__':
    unittest.main()
