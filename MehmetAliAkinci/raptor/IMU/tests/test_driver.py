"""Packet parsing, signed conversion, units, temperature, configuration and read-back (Stage A)."""
import math
import struct
import unittest

from tests.helpers import FakeClock, reg, SimulatedMPU
from acquisition.schema import CSV_HEADER, Scales, STANDARD_GRAVITY, duration_label


class PacketParsing(unittest.TestCase):
    def test_big_endian_signed_order(self):
        values = (1, -1, 16384, 2000, -32768, 32767, 0)
        data = struct.pack(">7h", *values)
        self.assertEqual(reg.parse_packets(data), [values])

    def test_raw_bytes_twos_complement(self):
        # 0x80 0x00 is -32768, 0x7F 0xFF is 32767, 0xFF 0xFF is -1, 0x40 0x00 is 16384
        data = bytes([0x80, 0x00, 0x7F, 0xFF, 0xFF, 0xFF, 0x40, 0x00, 0x00, 0x01, 0xFF, 0x85, 0x00, 0x00])
        self.assertEqual(reg.parse_packets(data), [(-32768, 32767, -1, 16384, 1, -123, 0)])

    def test_several_packets(self):
        packets = [tuple(range(i, i + 7)) for i in range(0, 70, 7)]
        data = b"".join(struct.pack(">7h", *p) for p in packets)
        self.assertEqual(reg.parse_packets(data), packets)

    def test_partial_packet_rejected(self):
        with self.assertRaises(ValueError):
            reg.parse_packets(bytes(15))


class Units(unittest.TestCase):
    def test_accel_and_gyro_scales(self):
        s = Scales(16384, 131, 333.87, 21.0)
        self.assertAlmostEqual(16384 * s.accel, STANDARD_GRAVITY, places=12)
        self.assertAlmostEqual(131 * s.gyro, math.pi / 180, places=15)
        self.assertAlmostEqual(-32768 * s.accel, -2 * STANDARD_GRAVITY, places=12)

    def test_temperature_mpu6050(self):
        m = reg.MODELS[0x68]
        self.assertAlmostEqual(m.temperature_c(0), 36.53)
        self.assertAlmostEqual(m.temperature_c(-3400), 26.53)
        self.assertAlmostEqual(m.temperature_c(340), 37.53)

    def test_temperature_mpu6500(self):
        m = reg.MODELS[0x70]
        self.assertAlmostEqual(m.temperature_c(0), 21.0)
        self.assertAlmostEqual(m.temperature_c(3338.7), 31.0, places=6)

    def test_csv_line_order_and_values(self):
        s = Scales(16384, 131, 340.0, 36.53)
        line = s.line(7, 70_000_000, 123, 16384, -16384, 0, 340, 131, -131, 0)
        fields = line.strip().split(",")
        self.assertEqual(len(fields), len(CSV_HEADER))
        row = dict(zip(CSV_HEADER, fields))
        self.assertEqual(row["raw_temp"], "340")          # temperature last among raw columns
        self.assertEqual(row["raw_gx"], "131")
        self.assertAlmostEqual(float(row["ax_m_s2"]), STANDARD_GRAVITY, places=6)
        self.assertAlmostEqual(float(row["ay_m_s2"]), -STANDARD_GRAVITY, places=6)
        self.assertAlmostEqual(float(row["gx_rad_s"]), math.pi / 180, places=8)
        self.assertAlmostEqual(float(row["temperature_c"]), 37.53, places=4)

    def test_duration_label(self):
        self.assertEqual(duration_label(18000), "5H")
        self.assertEqual(duration_label(300), "5M")
        self.assertEqual(duration_label(60), "1M")
        self.assertEqual(duration_label(45), "45S")


class SettingsChecks(unittest.TestCase):
    def test_defaults(self):
        s = reg.Settings()
        self.assertEqual(s.sample_rate_hz, 100.0)
        self.assertEqual(s.period_ns, 10_000_000)
        self.assertEqual(s.fifo_en_value, 0xF8)

    def test_rejects_unfiltered_rate(self):
        with self.assertRaises(ValueError):
            reg.Settings(dlpf_cfg=0)
        with self.assertRaises(ValueError):
            reg.Settings(dlpf_cfg=7)

    def test_requires_full_packet(self):
        with self.assertRaises(ValueError):
            reg.Settings(fifo_temperature=False)


class Configuration(unittest.TestCase):
    def configure(self, who):
        clock = FakeClock()
        sim = SimulatedMPU(who_am_i=who, clock=clock)
        sim.regs[reg.XG_OFFS_USR] = 0x12                  # a user gyro offset left by another program
        driver = reg.MPUDriver(sim, sleep=clock.sleep)
        model = driver.identify()
        result = driver.configure(reg.Settings())
        return sim, driver, model, result

    def test_mpu6500_plan_and_readback(self):
        sim, driver, model, result = self.configure(0x70)
        self.assertEqual(model.name, "MPU6500")
        self.assertEqual(result.mismatches, [])
        self.assertEqual(result.readback["SMPLRT_DIV"], 9)
        self.assertEqual(result.readback["CONFIG"], 3)
        self.assertEqual(result.readback["ACCEL_CONFIG2"], 3)
        self.assertEqual(result.readback["GYRO_CONFIG"], 0)
        self.assertEqual(result.readback["ACCEL_CONFIG"], 0)
        self.assertEqual(result.readback["PWR_MGMT_1"], 1)
        self.assertEqual(result.gyro_user_offsets, [0] * 6)  # device reset removed the user offset

    def test_mpu6050_has_no_accel_config2(self):
        sim, driver, model, result = self.configure(0x68)
        self.assertEqual(model.name, "MPU6050")
        self.assertNotIn("ACCEL_CONFIG2", result.written)
        self.assertEqual(result.mismatches, [])

    def test_streaming_registers_verified(self):
        sim, driver, model, result = self.configure(0x70)
        driver.start_fifo()
        self.assertEqual(driver.verify_streaming(), [])
        sim.regs[reg.CONFIG] = 0
        self.assertEqual(len(driver.verify_streaming()), 1)

    def test_unknown_identity(self):
        sim = SimulatedMPU(who_am_i=0x70)
        sim.regs[reg.WHO_AM_I] = 0x98
        with self.assertRaises(reg.SensorError):
            reg.MPUDriver(sim).identify()

    def test_readback_mismatch_reported(self):
        clock = FakeClock()
        sim = SimulatedMPU(who_am_i=0x70, clock=clock)
        original = sim.write_byte_data

        def ignore_config(address, register, value):
            if register != reg.CONFIG:
                original(address, register, value)
        sim.write_byte_data = ignore_config
        driver = reg.MPUDriver(sim, sleep=clock.sleep)
        driver.identify()
        result = driver.configure(reg.Settings())
        self.assertEqual(len(result.mismatches), 1)
        self.assertIn("CONFIG", result.mismatches[0])

    def test_fifo_reset_needs_fifo_disabled(self):
        clock = FakeClock()
        sim = SimulatedMPU(who_am_i=0x70, clock=clock)
        driver = reg.MPUDriver(sim, sleep=clock.sleep)
        driver.identify()
        driver.configure(reg.Settings())
        driver.start_fifo()
        clock.advance(0.1)
        self.assertGreater(driver.fifo_count(), 0)
        sim.write_byte_data(0x68, reg.USER_CTRL, reg.USER_CTRL_FIFO_EN | reg.USER_CTRL_FIFO_RESET)  # wrong way
        self.assertGreater(driver.fifo_count(), 0)
        driver.reset_fifo()                                                                       # right way
        self.assertEqual(driver.fifo_count(), 0)


if __name__ == "__main__":
    unittest.main()
