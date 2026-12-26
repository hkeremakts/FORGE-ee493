"""Hardware-free driver, station and saturation tests."""
import struct
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fusion.acquisition import mpu_opener
from fusion.cli import build_parser
from fusion.sensors import ImuReader
from fusion.station import Station, start_command
from fusion.tests.helpers import live_arena
from fusion.timebase import problem
from fusion.uwb_ins.config import UwbInsConfig
from fusion.uwb_ins.engine import UwbInsEngine
from calibration.interface import saturation_flags
from localization.coordinate_system import load_config
import live


class RangeTests(unittest.TestCase):
    def setUp(self):
        self.bus = Mock()
        registers = {live.WHO_AM_I: 0x70}
        self.bus.write_byte_data.side_effect = lambda addr, reg, val: registers.update({reg: val})
        self.bus.read_byte_data.side_effect = lambda addr, reg: registers.get(reg, 0)
        for ctx in (patch.dict(sys.modules, smbus=SimpleNamespace(SMBus=lambda n: self.bus)),
                    patch.object(live, 'Claim'), patch.object(live.time, 'sleep')):
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_driver_range_and_conversion(self):
        for g, reg, scale in [(2, 0, 16384), (4, 8, 8192)]:
            sensor = mpu_opener(accel_range_g=g)()
            self.addCleanup(sensor.close)
            self.assertEqual(sensor.description()['range_g'], g)
            self.assertEqual(sensor.readback[live.ACCEL_CONFIG], reg)
            self.bus.read_i2c_block_data.return_value = struct.pack('>7h', scale, -scale, 0, 0, 131, -131, 0)
            self.assertEqual(sensor.read(), (1., -1., 0., 1., -1., 0.))

    def test_mismatch_closes_sensor(self):
        self.bus.read_byte_data.side_effect = lambda addr, reg: 0x70 if reg == live.WHO_AM_I else 0
        with self.assertRaisesRegex(OSError, 'range mismatch'):
            mpu_opener(accel_range_g=4)()
        self.bus.close.assert_called_once()
        with self.assertRaises(ValueError):
            live.MPU(accel_range_g=8)

    def test_station_and_cli(self):
        for cmd in (['station'], ['live'], ['record', '--test', 'test', '--repeat', '1']):
            self.assertEqual(build_parser().parse_args(cmd).accel_range_g, 2)
            self.assertEqual(build_parser().parse_args(cmd + ['--accel-range-g', '4']).accel_range_g, 4)
        self.assertIn('--accel-range-g 4', start_command('arena.yaml', 'pi', 8090, accel_range_g=4))

    def test_station_warns_on_attached_program_range(self):
        info = dict(text='connected', level='ok', connected=True)
        station = SimpleNamespace(pi_arena=None, local=None, no_imu=False, accel_range_g=4)
        for actual, level in [(None, 'warn'), (2, 'warn'), (4, 'ok')]:
            station.pi_status = {'readers': {'imu': {'range_g': actual}}}
            self.assertEqual(Station._link_row(station, info)['level'], level)

    def test_incompatible_external_profile_rejected(self):
        import accel_profile
        sensor = mpu_opener()()
        profile = {'sensor': accel_profile.identity(sensor.description(), 'test')}
        sensor.close()
        other = mpu_opener(accel_range_g=4)()
        self.addCleanup(other.close)
        with self.assertRaises(accel_profile.ProfileMismatch):
            accel_profile.check(profile, other.description(), 'test')

    def test_reader_to_filter_and_legacy_replay(self):
        self.bus.read_i2c_block_data.return_value = struct.pack('>7h', 20480, 32767, -32768, 0, 131, 0, 0)
        events = []
        def emit(event):
            if event['kind'] == 'imu':
                events.append(event)
                reader.stop()
        reader = ImuReader(mpu_opener(accel_range_g=4), emit)
        reader.run()
        event, = events
        self.assertEqual(event['accel_range_g'], 4)
        self.assertIsNone(problem(event))
        with tempfile.TemporaryDirectory() as tmp:
            arena = load_config(live_arena(tmp))
            for tagged in (True, False):
                eng = UwbInsEngine(UwbInsConfig(mode='imu_only'), arena, dict(source='manual', x=0, y=0, yaw_deg=0))
                data = dict(event)
                if not tagged:
                    del data['accel_range_g']
                with patch.object(eng.filter, 'imu') as process:
                    eng.submit(data)
                    eng.finish()
                    raw = process.call_args.args[0]
                    if tagged:
                        self.assertEqual(raw.raw_counts, (20480, 32767, -32768, 131, 0, 0))
                        self.assertEqual(saturation_flags(raw, 19.61, 4.36)[0], (False, True, True))
                    else:
                        self.assertIsNone(raw.raw_counts)
