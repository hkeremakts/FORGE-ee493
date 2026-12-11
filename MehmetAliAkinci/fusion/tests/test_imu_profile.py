"""python -m unittest discover -s fusion/tests -t .      (from MehmetAliAkinci)"""
import ast
import json
from pathlib import Path
import tarfile
import tempfile
import time
import unittest

from fusion import paths
from fusion.config import FusionConfig, load
from fusion.imu_profile import checked, notice, select, summary
from fusion.sensors import ImuReader
from fusion.station import CODE, PI_PROFILE, Station, pack, probe_command, start_command
from fusion.tests.helpers import FakeImu, live_arena
from fusion.web import params_sha
import accel_profile

DESCRIPTION = {'model': 'MPU6500', 'who_am_i': '0x70', 'readback': {'CONFIG': '0x03'}, 'setup_warnings': [],
               'factory_offsets': '1234'}


class Imu(FakeImu):
    factory = '1234'

    def description(self):
        return dict(DESCRIPTION, factory_offsets=self.factory)


class ProfileSelectionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def file(self, **changes):
        document = {'schema': accel_profile.SCHEMA, 'name': 'MPU-A_1', 'synthetic': False,
                    'sensor': accel_profile.identity(DESCRIPTION, 'MPU-A'), 'accel_bias_g': [0.01, 0.02, 0.03],
                    'accel_scale': [1.01, 1.02, 1.03], 'validation': {'status': 'geçti'}, **changes}
        path = self.folder / 'p.json'
        path.write_text(json.dumps(document), encoding='utf-8')
        return path

    def test_nothing_is_used_unless_it_is_named(self):
        self.file()
        config, profile = select(None)
        self.assertIsNone(profile)
        self.assertEqual(config, FusionConfig())
        self.assertEqual((config.imu.algorithm, config.imu.accel_bias_g), ('tilt', (0.0, 0.0, 0.0)))
        opener = object()
        self.assertIs(checked(opener, None), opener)

    def test_values_go_into_the_body_frame_and_nothing_else_changes(self):
        config, profile = select(self.file(), None, ['mount.body_from_sensor=["+y","-x","+z"]'])
        self.assertEqual(config.imu.accel_bias_g, (0.02, -0.01, 0.03))
        self.assertEqual(config.imu.accel_scale, (1.02, 1.01, 1.03))
        self.assertEqual(config.imu.algorithm, 'tilt')
        self.assertIn('only strapdown', notice(profile, config))
        self.assertEqual(summary(profile)['validation'], 'geçti')

    def test_refused_profiles(self):
        with self.assertRaisesRegex(ValueError, 'synthetic'):
            select(self.file(synthetic=True))
        with self.assertRaisesRegex(ValueError, 'exclude each other'):
            select(self.file(), None, ['imu.accel_bias_g=[0,0,0.1]'])
        with self.assertRaisesRegex(ValueError, 'geçersiz'):
            select(self.file(accel_scale=[1, 1, 2]))
        with self.assertRaises(ValueError):
            select(self.file(schema='x'))

    def test_another_sensor_is_closed_and_shown_as_a_fault(self):
        _, profile = select(self.file())
        for factory, state in (('1234', 'up'), ('9999', 'down')):
            events = []
            imu = Imu()
            imu.factory = factory
            reader = ImuReader(checked(lambda imu=imu: imu, profile), events.append, 0.01)
            reader.start()
            time.sleep(0.2)
            reader.stop()
            reader.join(timeout=3)
            self.assertEqual(reader.stats['state'], state)
            self.assertEqual(any(e['kind'] == 'imu' for e in events), state == 'up')      # refused: not one sample
            if state == 'down':
                self.assertTrue(imu.closed)
                self.assertIn('bu sensöre ait değil', reader.stats['last_error'])

    def test_station_copies_the_named_profile_and_expects_its_values(self):
        arena, path = live_arena(self.folder), self.file()
        plain = Station('x', arena_path=arena, transport=object())
        named = Station('x', arena_path=arena, transport=object(), imu_profile=path)
        self.assertNotEqual(plain.expected_sha, named.expected_sha)
        self.assertEqual(plain.expected_sha, params_sha(load()))
        pack(self.folder / 'a.tar', arena, stamp={'x': 1}, imu_profile=path)
        pack(self.folder / 'b.tar', arena, stamp={'x': 1})
        with tarfile.open(self.folder / 'a.tar') as tar:
            self.assertEqual(tar.extractfile(PI_PROFILE).read(), path.read_bytes())
        with tarfile.open(self.folder / 'b.tar') as tar:
            self.assertNotIn(PI_PROFILE, tar.getnames())
        self.assertIn(f'--imu-profile {PI_PROFILE}', start_command('a.yaml', 'h', 1, imu_profile=True))
        self.assertNotIn('--imu-profile', start_command('a.yaml', 'h', 1))
        with self.assertRaises(ValueError):
            Station('x', arena_path=arena, transport=object(), imu_profile=self.file(synthetic=True))


class DeploymentTests(unittest.TestCase):
    def test_every_imu_module_that_is_imported_is_copied_to_the_pi(self):
        copied = {Path(name).stem for name in CODE if name.startswith('imu_odometry/')}
        local = {p.stem for p in paths.IMU.glob('*.py')}
        todo, seen = [paths.IMU / f'{name}.py' for name in copied] + [
            p for p in paths.PACKAGE.glob('*.py') if p.name != 'diagnose_drift.py'], set()      # that one runs on the PC
        for path in todo:
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                names = ([a.name for a in node.names] if isinstance(node, ast.Import) else
                         [node.module] if isinstance(node, ast.ImportFrom) and not node.level and node.module else [])
                seen |= {(path.name, n) for n in names if n in local}
        self.assertIn(('live.py', 'i2c_guard'), seen)
        self.assertEqual({(where, name) for where, name in seen if name not in copied}, set())

    def test_calibration_programs_block_the_start(self):
        for name in ('[c]alibrate_record', '[r]ecord_sensors', '[l]ive[.]py'):
            self.assertIn(name, probe_command('a.yaml'))


if __name__ == '__main__':
    unittest.main()
