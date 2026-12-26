"""The page's IMU estimator view (S1-S6) and the GUI contract with the fusion backend (GUI_CONTRACT.md).

Every backend block used here is SIMULATED test input (a dict written in this file); no estimator runs and nothing
touches hardware or the real arena file. The live tests use the fake sensors of test_live_ui.Rig."""
import json
from pathlib import Path
import re
import tempfile
import unittest
import urllib.request

from fusion import config as fconfig
from fusion import estimator_ui as eu
from fusion import paths
from fusion.runtime import Runtime
from fusion.web import FusionServer, ServeApp

from .test_live_ui import Rig
from .test_station import StationRig
from .test_web import Client, wait_for

IMU_REPO = paths.ROOT / 'raptor' / 'IMU'
PAGE = (paths.WEB / 'index.html').read_text(encoding='utf-8')
SCRIPT = PAGE[PAGE.index('<script>'):]


def simulated_block(**changes):
    """A backend block as GUI_CONTRACT.md defines it. SIMULATED: test input, not from any estimator."""
    block = {'contract': eu.CONTRACT, 'supported': [{'id': 'S3', 'mode': 'nhc'}, {'id': 'S6', 'mode': 's3_nhc'}],
             'active': {'id': 'S3', 'mode': 'nhc'}, 'requested': None, 'state': 'running', 'simulated': True,
             'valid': True, 'rate_hz': 100.0, 'text': 'test girdisi (simüle)'}
    block.update(changes)
    return block


class CatalogTests(unittest.TestCase):
    def test_every_stage_and_mode_points_at_existing_code(self):
        doc = eu.catalog_document()
        self.assertEqual([s['id'] for s in doc['stages']], ['S1', 'S2', 'S3', 'S4', 'S5', 'S6'])
        self.assertEqual(doc['recommended'], {'id': 'S3', 'mode': 'nhc'})
        recommended = [(s['id'], m['mode']) for s in doc['stages'] for m in s['modes'] if m['recommended']]
        self.assertEqual(recommended, [('S3', 'nhc')])
        for stage in doc['stages']:
            self.assertTrue((IMU_REPO / stage['package']).is_dir(), stage['package'])
            for m in stage['modes']:
                self.assertTrue((IMU_REPO / m['config']).is_file(), m['config'])
        nhc = (IMU_REPO / 'configs/ins/nhc_ins.yaml').read_text(encoding='utf-8')
        for mode in ('nhc', 'nhc_zupt', 'nhc_zaru', 'nhc_zupt_zaru', 'zupt', 'zaru', 'combined', 'baseline'):
            self.assertIn(mode, nhc)
        self.assertIn('mode: fixed                # fixed | learned', (IMU_REPO / 'configs/ins/ai_imu.yaml').read_text())


class ViewTests(unittest.TestCase):
    def test_legacy_backend_says_what_runs_and_refuses_a_selection(self):
        view = eu.view(None, 'tilt', live=True)
        self.assertEqual((view['backend'], view['legacy_algorithm'], view['supported']), ('legacy', 'tilt', []))
        self.assertIn('“tilt”', view['text'])
        self.assertEqual(eu.alerts(view, True), [])
        with self.assertRaisesRegex(ValueError, 'desteklemiyor'):
            eu.check_request({'id': 'S3', 'mode': 'nhc'}, view)

    def test_contract_block_allows_only_supported_selections(self):
        view = eu.view(simulated_block(simulated=False, text=''), 'tilt', live=True)
        self.assertEqual(view['backend'], 'contract')
        self.assertEqual(view['text'], 'Çalışan: S3 · yalnız NHC · Çalışıyor')
        self.assertEqual(eu.check_request({'id': 'S6', 'mode': 's3_nhc'}, view), {'id': 'S6', 'mode': 's3_nhc'})
        with self.assertRaisesRegex(ValueError, 'çalıştırılamıyor'):
            eu.check_request({'id': 'S4', 'mode': 'learned'}, view)
        with self.assertRaisesRegex(ValueError, 'unknown selection'):
            eu.check_request({'id': 'S7', 'mode': 'x'}, view)
        pending = eu.view(simulated_block(simulated=False, requested={'id': 'S6', 'mode': 's3_nhc'}), live=True)
        self.assertIn('istenen: S6 · S3 yalnız NHC ön ayarı (henüz uygulanmadı)', pending['text'])

    def test_simulated_data_is_named_and_an_error_in_live_mode(self):
        live = eu.view(simulated_block(), live=True)
        self.assertTrue(live['text'].startswith('SİMÜLE VERİ'))
        self.assertEqual(live['level'], 'error')
        self.assertIn('SİMÜLE', eu.alerts(live, True)[0]['text'])
        demo = eu.view(simulated_block(), live=False)
        self.assertEqual((demo['level'], eu.alerts(demo, False)), ('warn', []))

    def test_states_are_reported(self):
        for state, level in (('calibrating', 'warn'), ('initializing', 'warn'), ('degraded', 'warn'),
                             ('failed', 'error'), ('disconnected', 'error'), ('running', 'ok'), ('idle', 'ok')):
            view = eu.view(simulated_block(simulated=False, state=state), live=True)
            self.assertEqual(view['level'], level, state)
            self.assertIn(eu.STATE_TEXT[state], view['text'])
        self.assertEqual(eu.view(simulated_block(simulated=False, valid=False), live=True)['level'], 'warn')

    def test_broken_blocks_are_not_trusted(self):
        for change in ({'contract': 'raptor.imu_estimator/0'}, {'state': 'fine'}, {'simulated': 'no'},
                       {'supported': [{'id': 'S9', 'mode': 'x'}]}, {'rate_hz': -1}, {'valid': None}):
            view = eu.view(simulated_block(**change), 'tilt', live=True)
            self.assertEqual(view['backend'], 'invalid', change)
            self.assertEqual(eu.alerts(view, True)[0]['action'], 'advanced')
            with self.assertRaises(ValueError):
                eu.check_request({'id': 'S3', 'mode': 'nhc'}, view)
        unknown = eu.unknown_view('Pi’ye bağlı değil.')
        self.assertEqual((unknown['backend'], unknown['state']), ('unknown', 'disconnected'))
        with self.assertRaises(ValueError):
            eu.check_request({'id': 'S3', 'mode': 'nhc'}, unknown)


class FakeBackend:
    """Makes the live runtime's status document carry a SIMULATED contract block, as the new backend will."""

    def __init__(self, test, runtime, block):
        cls = type(runtime)
        self.block = block
        backend = self

        def get(obj):
            doc = obj.__dict__.get('_doc')
            return None if doc is None else {**doc, 'imu_estimator': backend.block}

        def put(obj, value):
            obj.__dict__['_doc'] = value

        runtime.__dict__['_doc'] = runtime.__dict__.pop('status_doc', None)
        runtime.__class__ = type('SimulatedContractRuntime', (cls,), {'status_doc': property(get, put)})
        test.addCleanup(setattr, runtime, '__class__', cls)


class LiveAppTests(unittest.TestCase):
    def sent(self, rig):
        calls = []
        original = rig.runtime.control

        def spy(name, value=None, **kwargs):
            calls.append(name)
            return original(name, value, **kwargs)
        rig.runtime.control = spy
        return calls

    def test_current_backend_never_receives_a_selection(self):
        rig = Rig(self)
        self.assertTrue(wait_for(lambda: rig.runtime.status_doc is not None, 5))
        status = rig.app.status()
        self.assertEqual(status['imu_estimator_view']['backend'], 'legacy')
        self.assertEqual(status['imu_estimator_view']['legacy_algorithm'], rig.runtime.config.imu.algorithm)
        calls = self.sent(rig)
        with self.assertRaisesRegex(ValueError, 'desteklemiyor'):
            rig.app.control('imu_estimator', {'id': 'S3', 'mode': 'nhc'})
        self.assertEqual(calls, [])
        self.assertFalse(status['synthetic'])

    def test_contract_backend_gets_supported_selections_and_simulated_data_is_an_alert(self):
        rig = Rig(self)
        self.assertTrue(wait_for(lambda: rig.runtime.status_doc is not None, 5))
        FakeBackend(self, rig.runtime, simulated_block())
        rig.runtime.snapshot(force=True)
        status = rig.app.status()
        view = status['imu_estimator_view']
        self.assertEqual((view['backend'], view['simulated'], view['level']), ('contract', True, 'error'))
        self.assertTrue(any('SİMÜLE' in a['text'] for a in status['alerts']))
        calls = self.sent(rig)
        answer = rig.app.control('imu_estimator', {'id': 'S6', 'mode': 's3_nhc'})
        self.assertTrue(answer['ok'])
        self.assertEqual(calls, ['imu_estimator'])
        with self.assertRaises(ValueError):
            rig.app.control('imu_estimator', {'id': 'S2', 'mode': 'zupt'})
        self.assertEqual(calls, ['imu_estimator'])


class StationTests(unittest.TestCase):
    def test_without_the_pi_nothing_is_known_or_sent(self):
        rig = StationRig(self, transport_pi=False, retry_s=(0.05,))
        self.assertTrue(wait_for(lambda: rig.station.state == 'unreachable', 5))
        view = rig.station.status()['imu_estimator_view']
        self.assertEqual((view['backend'], view['state']), ('unknown', 'disconnected'))
        with self.assertRaises(ValueError):
            rig.station.control('imu_estimator', {'id': 'S3', 'mode': 'nhc'})


class ServerTests(unittest.TestCase):
    def test_demo_serves_the_catalog_and_labels_synthetic_data(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        app = ServeApp(fconfig.FusionConfig(), sessions_root=Path(folder.name), purpose='demo')
        app.speed = 10.0
        app.load_demo('straight')
        app.start()
        self.addCleanup(app.stop)
        server = FusionServer(('127.0.0.1', 0), app)
        server.start()
        self.addCleanup(server.stop)
        client = Client(server)
        self.assertTrue(wait_for(lambda: app.source is not None))
        catalog = client.json('/imu-estimators')
        self.assertEqual(catalog['contract'], eu.CONTRACT)
        state = client.json('/state')
        self.assertTrue(state['status']['synthetic'])                       # the demo is synthetic and says so
        self.assertEqual(state['status']['imu_estimator_view']['backend'], 'legacy')
        code, answer = client.post('imu_estimator', {'id': 'S3', 'mode': 'nhc'})
        self.assertEqual(code, 400)
        self.assertIn('desteklemiyor', answer['error'])


class PageTests(unittest.TestCase):
    def test_readouts_show_heading_rate_validity_and_state(self):
        for k in ('uwb', 'imu', 'fused'):
            self.assertIn(f'<span class="mt" id="{k}_mt"></span>', PAGE)
        for words in ("'yön '", "' Hz'", "'geçerli'", "'geçersiz'", "'kısıtlı'", "'SİMÜLE'", 'Kalibrasyon: robotu kıpırdatmayın',
                      'Başlatılıyor', 'Bağlantı yok', 'güncel · kısıtlı (DEGRADED)'):
            self.assertIn(words, SCRIPT)

    def test_a_selection_is_sent_only_by_the_apply_button(self):
        self.assertEqual(SCRIPT.count("act('imu_estimator'"), 1)
        self.assertIn("$('b_est').onclick = async () =>", SCRIPT)
        self.assertRegex(SCRIPT, r"\$\('b_est'\)\.disabled = [^;]*!contract[^;]*!supported\.has\(sel\.value\)")
        self.assertNotIn('imu_estimator', SCRIPT[SCRIPT.index('function loadVis'):SCRIPT.index('function saveVis')])

    def test_existing_map_controls_are_kept(self):
        for node in ('v_uwb', 'v_imu', 'v_fused', 'v_trail', 'v_heading', 'v_circles', 'c_uwb', 't_arena', 't_start',
                     't_rec', 't_adv', 't_open', 'fit'):
            self.assertIn(f'id="{node}"', PAGE)
        self.assertIn("const VIS_KEY = 'raptor.fusion.gorunum.v2';", SCRIPT)
        self.assertTrue(re.search(r'--uwb: #[0-9a-f]{6}', PAGE) and re.search(r'--imu: #', PAGE))


if __name__ == '__main__':
    unittest.main()
