"""python -m unittest discover -s imu_odometry -p "test_*.py"      (no hardware: simulated registers)"""
import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import time
import types
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import i2c_guard
import lis2dw12
from lis2dw12 import LIS2DW12, SetupError
import raw_recording
from raw_recording import Recording, load, open_readers
from sim_sensors import Rig


class SensorTest(unittest.TestCase):
    """One lock folder and one file folder per test; the simulated bus replaces smbus."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.addCleanup(setattr, i2c_guard, "FOLDER", i2c_guard.FOLDER)
        i2c_guard.FOLDER = self.folder

    def rig(self, **options):
        rig = Rig(**options)
        self.addCleanup(rig.install())
        return rig

    def lis(self, rig, **options):
        sensor = LIS2DW12(open_bus=rig.SMBus, clock=rig.clock, sleep=rig.sleep, **options)
        self.addCleanup(sensor.close)
        return sensor

    def readers(self, rig, wanted=("mpu", "lis"), **options):
        readers = open_readers(wanted, rig.clock, **options)
        for reader in readers:
            self.addCleanup(reader.stop)
        return readers

    def record(self, rig, readers, seconds, name="r"):
        folder = self.folder / name
        folder.mkdir()
        recording = Recording(folder, readers, {"mpu": "MPU-T", "lis": "LIS-T"}, synthetic=True, clock=rig.clock,
                              threaded=False)
        rig.wait(seconds, readers)
        recording.finish("test")
        return load(folder)


class ConversionTest(unittest.TestCase):
    def test_examples_of_the_application_note(self):
        """AN5038 table 14, ±2 g: the only worked examples that ST gives."""
        for low, high, mg in ((0x60, 0xFD, -41), (0x78, 0x00, 7), (0xFC, 0x42, 1046)):
            counts, = struct.unpack("<h", bytes((low, high)))
            self.assertAlmostEqual(lis2dw12.to_g(counts, 2) * 1000, mg, delta=0.6)

    def test_signed_values_and_every_range(self):
        for range_g, mg in ((2, 0.244), (4, 0.488), (8, 0.976), (16, 1.952)):
            with self.subTest(range_g=range_g):
                self.assertAlmostEqual(lis2dw12.to_g(4, range_g), mg / 1000)               # one digit
                self.assertAlmostEqual(lis2dw12.to_g(-4, range_g), -mg / 1000)
                self.assertAlmostEqual(lis2dw12.to_g(-32768, range_g), -range_g, delta=range_g * 0.001)
                self.assertAlmostEqual(lis2dw12.to_g(32764, range_g), range_g, delta=range_g * 0.001)
                one_g = round(1000 / mg) << 2
                self.assertAlmostEqual(lis2dw12.to_ms2(one_g, range_g), 9.80665, delta=0.02)
                self.assertAlmostEqual(lis2dw12.to_ms2(-one_g, range_g), -9.80665, delta=0.02)


class SetupTest(SensorTest):
    def test_settings_are_written_and_read_back(self):
        rig = self.rig()
        sensor = self.lis(rig)
        description = sensor.description()
        self.assertEqual(description["readback"], description["written"])
        self.assertEqual({k: description["readback"][k] for k in ("CTRL1", "CTRL2", "CTRL6", "FIFO_CTRL")},
                         {"CTRL1": "0x64", "CTRL2": "0x0c", "CTRL6": "0x44", "FIFO_CTRL": "0xc0"})
        self.assertEqual((description["who_am_i"], description["accel_bandwidth_hz"]), ("0x44", 50))
        self.assertIsNone(description["accel_delay_ms"])           # the datasheet gives none

    def test_every_range_is_written_and_scaled(self):
        for range_g, bits in ((2, 0), (4, 1), (8, 2), (16, 3)):
            with self.subTest(range_g=range_g):
                rig = self.rig(lis={"bias": (0, 0, 0), "scale": (1, 1, 1), "noise_g": 0})
                sensor = self.lis(rig, range_g=range_g)
                self.assertEqual(rig.lis.registers[lis2dw12.CTRL6] >> 4 & 3, bits)
                rig.wait(0.1)
                rows = sensor.poll()
                self.assertAlmostEqual(lis2dw12.to_g(rows[-1][-1], range_g), 1.0, delta=0.001 * range_g)
                sensor.close()

    def test_wrong_chip_is_refused_before_anything_is_written(self):
        for who_am_i in (0x33, 0x00, 0xFF):
            rig = self.rig(lis={"who_am_i": who_am_i})
            with self.assertRaisesRegex(SetupError, "LIS2DW12 değil"):
                self.lis(rig)
            self.assertEqual(rig.lis.writes, [])
            i2c_guard.Claim(1, 0x19).release()                     # and the lock is free again

    def test_failed_read_back_of_any_register_is_refused(self):
        for register in (lis2dw12.CTRL1, lis2dw12.CTRL2, lis2dw12.CTRL6, lis2dw12.FIFO_CTRL):
            with self.subTest(register=lis2dw12.NAMES[register]):
                rig = self.rig()
                rig.lis.ignored.add(register)
                with self.assertRaisesRegex(SetupError, lis2dw12.NAMES[register]):
                    self.lis(rig)

    def test_address_and_bad_settings(self):
        rig = self.rig(lis_address=0x18)
        self.assertEqual(lis2dw12.probe(1, rig.SMBus), {0x18: 0x44, 0x19: None})
        self.assertEqual(self.lis(rig, address=0x18).description()["address"], "0x18")
        with self.assertRaises(OSError):
            self.lis(rig, address=0x19)
        for bad in ({"range_g": 3}, {"odr_hz": 1600}, {"bandwidth": 3}, {"address": 0x68}):
            with self.assertRaises(ValueError):
                self.lis(rig, **bad)

    def test_it_cannot_be_used_as_the_imu_of_the_fusion(self):
        self.assertFalse(hasattr(LIS2DW12, "read"))


class GuardTest(SensorTest):
    def test_one_sensor_has_one_reader(self):
        rig = self.rig()
        first = self.lis(rig)
        writes = len(rig.lis.writes)
        with self.assertRaisesRegex(i2c_guard.SensorBusy, "başka bir programda"):
            self.lis(rig)
        self.assertEqual(len(rig.lis.writes), writes)              # the second one configured nothing
        from live import MPU
        mpu = MPU()                                                # another address is another sensor
        with self.assertRaises(i2c_guard.SensorBusy):
            MPU()
        mpu.close()
        MPU().close()
        first.close()
        self.lis(rig)

    def test_programs_are_recognised_by_their_command_line(self):
        for words, expected in (("python3 live.py static 1", True), ("python3 -u fusion/fusion_cli.py live --port 1", True),
                                ("python3 fusion/fusion_cli.py review", False), ("python3 calibrate_record.py", True),
                                ("python3 /home/x/record_sensors.py record a", True), ("bash -c live.py", False),
                                ("python3 uwb_cli.py map live", False), ("vim live.py", False)):
            self.assertEqual(i2c_guard.is_reader(words.split()), expected, words)


class DataTest(SensorTest):
    def test_no_new_sample_gives_no_row(self):
        rig = self.rig(step_ns=1000)                              # so fast that no sample is due in between
        sensor = self.lis(rig)
        rig.wait(0.1)
        first = sensor.poll()
        self.assertGreater(len(first), 10)
        self.assertEqual([sensor.poll(), sensor.poll()], [[], []])
        rig.wait(0.0052)
        self.assertEqual(len(sensor.poll()), 1)

    def test_every_sample_is_stored_once(self):
        rig = self.rig(mpu={})
        readers = self.readers(rig, ("lis",))
        rig.wait(1.0, readers)
        rig.lis.true_times.clear()
        _, sensors, _ = self.record(rig, readers, 20)
        data = sensors["lis"]
        self.assertEqual(len(data.rows), len(rig.lis.true_times))
        self.assertEqual(len(set(rig.lis.true_times)), len(data.rows))
        self.assertEqual([r[0] for r in data.rows], list(range(data.rows[0][0], data.rows[0][0] + len(data.rows))))
        self.assertAlmostEqual(len(data.rows), 20 * 200 * 1.012, delta=6)
        self.assertEqual(data.breaks, [])

    def test_estimated_times_and_rate(self):
        """The sensor's clock is 1.2 % fast here; the times come from the FIFO counts alone."""
        rig = self.rig()
        readers = self.readers(rig, ("lis",))
        rig.wait(1.0, readers)
        rig.lis.true_times.clear()
        _, sensors, _ = self.record(rig, readers, 30)
        data = sensors["lis"]
        self.assertAlmostEqual(data.timing["rate_hz"], 202.4, delta=0.1)
        errors = [abs(a - b) / 1e6 for a, b in zip(data.times_ns, rig.lis.true_times)]
        self.assertLess(max(errors), 1.0)                                     # ms; the period is 4.9 ms
        self.assertLess(max(errors), data.timing["half_width_ms"] + 0.3)      # and the stated uncertainty covers it

    def test_overrun_is_marked_and_not_filled(self):
        rig = self.rig()
        sensor = self.lis(rig)
        rig.wait(0.05)
        sensor.poll()
        rig.wait(0.5)                                             # 100 samples, the FIFO has room for 32
        rows = sensor.poll()
        self.assertEqual(len(rows), 32)
        self.assertEqual([r[4] for r in rows], ["overrun"] + [""] * 31)
        rig.wait(0.02)
        self.assertEqual({r[4] for r in sensor.poll()}, {""})

    def test_read_error_is_marked(self):
        rig = self.rig()
        sensor = self.lis(rig)
        rig.wait(0.1)
        sensor.poll()
        rig.wait(0.05)
        rig.lis.fail_next = 1
        with self.assertRaises(OSError):
            sensor.poll()
        self.assertEqual(sensor.poll()[0][4], "read_error")

    def test_saturation_is_counted(self):
        rig = self.rig()
        readers = self.readers(rig)
        rig.wait(1.0, readers)
        rig.carrier.shake = lambda t: (2.5, 0, 0)
        _, sensors, _ = self.record(rig, readers, 1)
        for name in ("mpu", "lis"):
            self.assertGreater(len(sensors[name].saturated), 0.9 * len(sensors[name].rows), name)

    def test_a_sensor_that_stops_measuring_is_reported(self):
        rig = self.rig()
        readers = self.readers(rig, ("lis",))
        rig.wait(1.0, readers)
        rig.lis.stopped = True
        rig.at(1.0, lambda: setattr(rig.lis, "stopped", False))
        _, sensors, events = self.record(rig, readers, 4)
        self.assertTrue([e for e in events if e["what"] == "down" and "yeni örnek" in e["text"]])
        self.assertEqual(len([i for i, r in enumerate(sensors["lis"].rows) if r[5]]), 1)

    def test_lost_settings_are_noticed(self):
        rig = self.rig()
        sensor = self.lis(rig)
        self.assertEqual(sensor.check()["temp_c"], 27.0)
        rig.lis.power_cycle()
        with self.assertRaisesRegex(SetupError, "ayarını kaybetti"):
            sensor.check()


class CommonRecordingTest(SensorTest):
    def test_one_sensor_is_lost_and_the_other_goes_on(self):
        """With real threads and the real clock, as on the Pi: opening a sensor again takes 0.5 s of its own thread."""
        for lost, other in (("lis", "mpu"), ("mpu", "lis")):
            with self.subTest(lost=lost):
                rig = self.rig(realtime=True)
                readers = self.readers(rig)
                for reader in readers:
                    reader.start()
                time.sleep(0.8)
                folder = self.folder / lost
                folder.mkdir()
                recording = Recording(folder, readers, {}, synthetic=True)
                time.sleep(0.5)
                getattr(rig, lost).dead = True
                time.sleep(1.2)
                getattr(rig, lost).dead = False
                time.sleep(1.8)
                recording.finish("test")
                for reader in readers:
                    reader.stop()
                meta, sensors, events = load(folder)
                times = sensors[other].times_ns
                self.assertGreater(times[-1] - times[0], 3.2e9)
                self.assertEqual(meta["sensors"][other]["counters"]["lost"], 0)
                self.assertEqual(sensors[other].breaks, [])
                self.assertLess(max(b - a for a, b in zip(times, times[1:])), 0.4e9)          # (a busy PC may pause)
                times = sensors[lost].times_ns
                gap = max(b - a for a, b in zip(times, times[1:])) / 1e9
                self.assertTrue(1.1 < gap < 2.9, gap)                                         # a hole, not filled
                whats = [e["what"] for e in events if e["sensor"] == lost]
                self.assertIn("read_error", whats)
                self.assertLess(whats.index("down"), whats.index("up"))
                self.assertTrue(meta["complete"])

    def test_two_identities_one_clock_and_honest_times(self):
        rig = self.rig()
        meta, sensors, _ = self.record(rig, self.readers(rig), 3)
        self.assertEqual([sensors[n].id for n in ("mpu", "lis")], ["MPU-T", "LIS-T"])
        self.assertTrue(meta["synthetic"])
        for data in sensors.values():
            self.assertIn("NOT the sampling time", data.description["time_source"])
        self.assertLess(abs(sensors["mpu"].times_ns[-1] - sensors["lis"].times_ns[-1]), 60e6)
        self.assertAlmostEqual(sensors["mpu"].timing["rate_hz"], 100, delta=1)

    def test_missing_second_sensor(self):
        rig = self.rig(lis=False)
        meta, sensors, _ = self.record(rig, self.readers(rig), 2)
        self.assertEqual(list(sensors), ["mpu"])
        self.assertEqual(meta["sensors"]["lis"]["state"], "down")
        self.assertIn("121", meta["sensors"]["lis"]["error"])

    def test_a_fault_in_the_program_stays_in_its_own_reader(self):
        """With real threads and the real clock."""
        class Broken:
            kind, columns, period_s = "lis", LIS2DW12.columns, 0.01

            def description(self):
                return {}

            def poll(self):
                raise ZeroDivisionError("bug")

            def close(self):
                pass

        self.rig(realtime=True)
        readers = open_readers(("mpu",)) + [raw_recording.Reader("lis", Broken)]
        for reader in readers:
            reader.start()
        time.sleep(0.8)
        folder = self.folder / "threads"
        folder.mkdir()
        recording = Recording(folder, readers, {}, synthetic=True)
        time.sleep(0.6)
        recording.finish("test")
        for reader in readers:
            reader.stop()
        meta, sensors, _ = load(folder)
        self.assertGreater(len(sensors["mpu"].rows), 30)
        self.assertIn("ZeroDivisionError", meta["sensors"]["lis"]["error"])

    def test_cut_off_file_is_readable_and_a_damaged_one_is_not(self):
        rig = self.rig()
        self.record(rig, self.readers(rig), 2)
        path = self.folder / "r" / "mpu.csv"
        text = path.read_text(encoding="utf-8")
        path.write_text(text[:-9], encoding="utf-8")
        _, sensors, _ = load(self.folder / "r")
        self.assertIn("cut off", sensors["mpu"].problems[0])
        lines = text.splitlines()
        lines[20] = lines[20][:15]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "bad row"):
            load(self.folder / "r")


if __name__ == "__main__":
    unittest.main()
