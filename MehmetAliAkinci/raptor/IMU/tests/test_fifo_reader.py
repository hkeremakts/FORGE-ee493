"""FIFO reading on the simulated sensor: normal flow, overflow, I2C errors, misalignment, stall, saturation."""
import unittest

from tests.helpers import reg, rig, run_polls


class Normal(unittest.TestCase):
    def test_one_second_both_models(self):
        for who in (0x70, 0x68):
            with self.subTest(who=hex(who)):
                clock, sim, driver, reader, ts, events = rig(who)
                rows = run_polls(clock, reader, 1.0)
                self.assertIn(len(rows), (99, 100))
                self.assertEqual([r[0] for r in rows], list(range(len(rows))))
                self.assertEqual(reader.stats.overflows, 0)
                self.assertEqual(reader.stats.i2c_error_total, 0)
                self.assertEqual(ts.gap_count, 0)
                self.assertTrue(all(abs(r[5] - 16384 - 90) < 40 for r in rows))   # az near +1 g
                self.assertLessEqual(reader.stats.fifo_max_bytes, 3 * reg.PACKET_BYTES)

    def test_read_times_never_decrease(self):
        clock, sim, driver, reader, ts, events = rig()
        rows = run_polls(clock, reader, 2.0, interval=0.05)
        host = [r[2] for r in rows]
        self.assertEqual(host, sorted(host))
        self.assertEqual(ts.monotonic_violations, 0)


class Overflow(unittest.TestCase):
    def check_overflow(self, who, stall_s):
        clock, sim, driver, reader, ts, events = rig(who)
        base = sim.samples_generated      # produced before the FIFO started (8 kHz during the reset) do not count
        rows = run_polls(clock, reader, 0.5)
        clock.advance(stall_s)            # the reader is blocked: the FIFO overflows
        rows += reader.poll()
        self.assertEqual(reader.stats.overflows, 1)
        self.assertIn("fifo_overflow", reader.stats.fifo_resets)
        rows += run_polls(clock, reader, 0.5)
        clock.advance(0.02)
        rows += reader.poll()
        self.assertEqual([r[0] for r in rows], list(range(len(rows))))      # no hole in sample_id
        self.assertEqual(ts.gap_count, 1)
        produced = sim.samples_generated - base
        in_fifo = driver.fifo_count() // reg.PACKET_BYTES
        actually_lost = produced - len(rows) - in_fifo
        self.assertLessEqual(abs(ts.estimated_missing - actually_lost), 1,
                             (ts.estimated_missing, actually_lost))
        jumps = [b[1] - a[1] for a, b in zip(rows, rows[1:]) if b[1] - a[1] != 10_000_000]
        self.assertEqual(len(jumps), 1)
        self.assertIn("fifo_reset", [k for k, _, _ in events.items])

    def test_mpu6500_512_byte_fifo(self):
        self.check_overflow(0x70, 1.0)

    def test_mpu6050_1024_byte_fifo(self):
        self.check_overflow(0x68, 1.5)

    def test_mpu6050_no_overflow_below_capacity(self):
        clock, sim, driver, reader, ts, events = rig(0x68)
        run_polls(clock, reader, 0.2)
        clock.advance(0.6)                # 60 packets < 73
        reader.poll()
        self.assertEqual(reader.stats.overflows, 0)


class I2CErrors(unittest.TestCase):
    def test_error_on_status_keeps_data(self):
        clock, sim, driver, reader, ts, events = rig()
        rows = run_polls(clock, reader, 0.2)
        sim.fail_transactions.add(sim.transactions + 1)
        clock.advance(0.02)
        self.assertEqual(reader.poll(), [])
        rows += run_polls(clock, reader, 0.2)
        self.assertEqual(reader.stats.i2c_error_total, 1)
        self.assertEqual(ts.gap_count, 0)                  # the FIFO kept the samples
        self.assertEqual([r[0] for r in rows], list(range(len(rows))))
        self.assertEqual(rows[-1][1], (len(rows) - 1) * 10_000_000)

    def test_error_inside_fifo_read(self):
        clock, sim, driver, reader, ts, events = rig()
        rows = run_polls(clock, reader, 0.2)
        state = {"armed": True, "blocks": 0}

        def fail(op, register):
            if op == "block" and register == reg.FIFO_R_W and state["armed"]:
                state["blocks"] += 1
                if state["blocks"] == 2:          # second block of this poll fails
                    state["armed"] = False
                    return True
            return False
        sim.fail_hook = fail
        clock.advance(0.06)                       # 6 packets -> 3 blocks
        got = reader.poll()
        self.assertEqual(len(got), 2)             # the first block is kept
        self.assertEqual(reader.stats.fifo_resets.get("i2c_error_during_fifo_read"), 1)
        rows += got + run_polls(clock, reader, 0.3)
        self.assertEqual([r[0] for r in rows], list(range(len(rows))))
        self.assertEqual(ts.gap_count, 1)
        self.assertGreaterEqual(ts.estimated_missing, 3)


class Misalignment(unittest.TestCase):
    def stray_byte(self, temp_jump):
        clock, sim, driver, reader, ts, events = rig()
        reader.temp_jump = temp_jump
        rows = run_polls(clock, reader, 0.2)
        with sim.lock:
            sim.fifo += b"\x00"                    # one stray byte: alignment lost for good
        rows += run_polls(clock, reader, 0.3)
        return reader, rows

    def test_stray_byte_caught_by_temperature(self):
        reader, rows = self.stray_byte(500)
        self.assertEqual(reader.stats.temperature_jump_resets, 1)
        self.assertTrue(all(abs(r[6] - 2000) < 200 for r in rows))

    def test_count_rule_alone(self):
        reader, rows = self.stray_byte(10 ** 9)  # temperature check off: the byte count rule must catch it
        self.assertEqual(reader.stats.misaligned_resets, 1)
        self.assertGreaterEqual(reader.stats.partial_count_observations, 3)

    def test_temperature_jump_detects_shifted_packets(self):
        clock, sim, driver, reader, ts, events = rig()
        rows = run_polls(clock, reader, 0.2)
        clock.advance(0.04)
        with sim.lock:
            sim._advance()
            del sim.fifo[:2]                      # shift by 2 bytes, count still a multiple of 14 ...
            sim.fifo += b"\x00\x00"
        got = reader.poll()
        self.assertEqual(got, [])                 # ... but the temperature field is now gyro x: rejected
        self.assertEqual(reader.stats.temperature_jump_resets, 1)
        self.assertGreater(reader.stats.discarded_packets, 0)
        rows += run_polls(clock, reader, 0.2)
        self.assertTrue(all(abs(r[6] - 2000) < 200 for r in rows))
        self.assertEqual([r[0] for r in rows], list(range(len(rows))))


class Stall(unittest.TestCase):
    def test_power_glitch_reconfigures(self):
        clock, sim, driver, reader, ts, events = rig()
        rows = run_polls(clock, reader, 0.3)
        sim.power_glitch()                        # registers back to reset values, FIFO off
        rows += run_polls(clock, reader, 1.0)
        self.assertEqual(reader.stats.sensor_reconfigurations, 1)
        self.assertEqual(reader.stats.stalls, 1)
        self.assertEqual(ts.gap_count, 1)
        self.assertGreater(len(rows), 60)
        self.assertEqual([r[0] for r in rows], list(range(len(rows))))
        self.assertIn("sensor_reconfigured", events.kinds())

    def test_register_check_reconfigures(self):
        clock, sim, driver, reader, ts, events = rig()
        run_polls(clock, reader, 0.2)
        sim.regs[reg.GYRO_CONFIG] = 0x18          # someone changed the range
        self.assertTrue(reader.check_registers())
        self.assertEqual(reader.stats.register_mismatch_events, 1)
        self.assertEqual(driver.verify_streaming(), [])


class Saturation(unittest.TestCase):
    def test_rails_counted_per_axis(self):
        clock, sim, driver, reader, ts, events = rig()
        original = sim._sample

        def railed():
            v = original()
            v[0] = 32767
            v[6] = -32768
            return v
        sim._sample = railed
        rows = run_polls(clock, reader, 0.5)
        self.assertEqual(reader.stats.saturation["ax"], len(rows))
        self.assertEqual(reader.stats.saturation["gz"], len(rows))
        self.assertEqual(reader.stats.saturation["ay"], 0)
        self.assertEqual(events.kinds().count("saturation"), 2)


if __name__ == "__main__":
    unittest.main()
