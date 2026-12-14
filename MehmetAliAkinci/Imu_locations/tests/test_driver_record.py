"""imu_driver (set-up, watchdog, I2C errors, timing flags) and record.py end to end, on a simulated sensor."""
import json
from pathlib import Path
import struct
import tempfile
import unittest

from fakes import Clock, FakeBus
import dataset
import imu_driver as d
import record

PLAN = d.register_plan()


def make(rate_hz=100.0, **options):
    clock = Clock()
    bus = FakeBus(clock)
    events = []
    sampler = d.Sampler(lambda: bus, PLAN, lambda t, kind, detail: events.append((t, kind, detail)),
                        rate_hz=rate_hz, clock=clock, sleep=clock.sleep, **options)
    return clock, bus, sampler, events


def take(sampler, n):
    sampler.open()
    out = []
    for sample in sampler.samples():
        out.append(sample)
        if len(out) == n:
            break
    return out


class Mpu6500Test(unittest.TestCase):
    def test_plan_values_and_validation(self):
        self.assertEqual(PLAN, ((0x6B, 0x01), (0x19, 0x09), (0x1A, 0x04), (0x1B, 0x00), (0x1C, 0x00), (0x1D, 0x04)))
        self.assertEqual(dict(d.register_plan(0, 7))[0x1A], 0)
        self.assertEqual(dict(d.register_plan(0, 7))[0x1D], 7)
        with self.assertRaises(ValueError):
            d.register_plan(8, 4)

    def test_configure_wakes_first_and_reads_back(self):
        bus = FakeBus(Clock())
        mpu = d.Mpu6500(bus, PLAN, sleep=lambda s: None)
        mpu.configure()
        self.assertEqual(bus.writes[0], (0x6B, 0x01))
        self.assertEqual(mpu.readback, dict(PLAN))

    def test_wrong_sensor_is_refused_before_any_write(self):
        bus = FakeBus(Clock(), who_am_i=0x68)
        with self.assertRaisesRegex(d.SensorError, "WHO_AM_I 0x68"):
            d.Mpu6500(bus, PLAN, sleep=lambda s: None).configure()
        self.assertEqual(bus.writes, [])

    def test_register_that_does_not_keep_its_value(self):
        bus = FakeBus(Clock())
        bus.ignore_writes = {0x1D}
        with self.assertRaisesRegex(d.SensorError, "ACCEL_CONFIG2 written 0x04, read back 0x00"):
            d.Mpu6500(bus, PLAN, sleep=lambda s: None).configure()
        self.assertEqual(sum(1 for r, _ in bus.writes if r == 0x1D), 3)

    def test_burst_read_is_big_endian_signed(self):
        bus = FakeBus(Clock())
        bus.read_i2c_block_data = lambda a, r, n: list(struct.pack(">7h", -2, 1, 16384, -500, -32768, 32767, 0))
        self.assertEqual(d.Mpu6500(bus, PLAN).read_raw(), (-2, 1, 16384, -500, -32768, 32767, 0))


class SamplerTest(unittest.TestCase):
    def test_steady_rate_without_flags_or_events(self):
        clock, bus, sampler, events = make()
        samples = take(sampler, 300)
        dts = [b.t_ns - a.t_ns for a, b in zip(samples, samples[1:])]
        self.assertTrue(all(9_000_000 <= dt <= 11_000_000 for dt in dts), (min(dts), max(dts)))
        self.assertTrue(all(s.flags == 0 for s in samples))
        self.assertEqual(events, [])
        self.assertGreaterEqual(sampler.stats["watchdog_checks"], 2)
        self.assertEqual(samples[0].raw[2], 16384 + 1 % 3)

    def test_watchdog_reports_reverted_registers_reconfigures_and_flags_one_second(self):
        clock, bus, sampler, events = make()

        def revert(b, n):
            if n == 250:                 # the observed fault: CONFIG and ACCEL_CONFIG2 back to 0x00
                b.regs[0x1A] = b.regs[0x1D] = 0x00
        bus.on_data = revert
        samples = take(sampler, 600)
        kinds = [k for _, k, _ in events]
        self.assertEqual(kinds, ["register_changed", "reconfigured"])     # PWR_MGMT_1 was awake: no 50 ms wait
        t_changed, _, detail = events[0]
        self.assertEqual(detail["changed"], {"CONFIG": ["0x04", "0x00"], "ACCEL_CONFIG2": ["0x04", "0x00"]})
        self.assertLess(detail["last_ok_check_ns"], t_changed)
        self.assertGreater(detail["last_ok_check_ns"], t_changed - 1_100_000_000)
        self.assertEqual({r: bus.regs[r] for r, _ in PLAN}, dict(PLAN))
        flagged = [s for s in samples if s.flags & d.FLAG_REINIT]
        self.assertTrue(90 <= len(flagged) <= 101, len(flagged))
        self.assertGreaterEqual(flagged[0].t_ns, t_changed)
        self.assertLess(flagged[-1].t_ns - flagged[0].t_ns, 1_000_000_000)
        self.assertEqual(sampler.stats["register_changes"], 1)

    def test_transient_i2c_error_is_retried(self):
        clock, bus, sampler, events = make()

        def fail_once(b, n):
            if n == 50:
                b.fail_reads = 1
        bus.on_data = fail_once
        samples = take(sampler, 100)
        self.assertEqual(sum(1 for s in samples if s.flags & d.FLAG_RETRY), 1)
        self.assertEqual(sampler.stats["read_errors"], 1)
        self.assertEqual(sampler.stats["outages"], 0)
        self.assertEqual(events, [])

    def test_outage_reopens_and_never_raises(self):
        clock, bus, sampler, events = make()

        def unplug(b, n):
            if n == 100:
                b.fail_until_ns = clock.now + 1_200_000_000
        bus.on_data = unplug
        samples = take(sampler, 300)
        kinds = [k for _, k, _ in events]
        self.assertEqual(kinds[0], "i2c_error")
        self.assertIn("reopen_failed", kinds)
        self.assertEqual(kinds.count("reopen_failed"), 1)       # same error text: reported once
        self.assertIn("reopened", kinds)
        self.assertIn("i2c_recovered", kinds)
        after = samples[99]
        self.assertTrue(after.flags & d.FLAG_GAP and after.flags & d.FLAG_REINIT)
        self.assertGreater(after.t_ns - samples[98].t_ns, 1_000_000_000)
        self.assertEqual(sampler.stats["outages"], 1)
        self.assertGreaterEqual(sampler.stats["reopens"], 1)

    def test_failed_reconfiguration_keeps_sampling_and_flagging(self):
        clock, bus, sampler, events = make()

        def stuck(b, n):
            if n == 150:
                b.ignore_writes = {0x1A}
                b.regs[0x1A] = 0x00
        bus.on_data = stuck
        samples = take(sampler, 500)
        kinds = [k for _, k, _ in events]
        self.assertGreaterEqual(kinds.count("reconfigure_failed"), 2)
        self.assertNotIn("reconfigured", kinds)
        self.assertTrue(samples[-1].flags & d.FLAG_REINIT)

    def test_slow_cycle_sets_gap_and_long_gap_event(self):
        clock, bus, sampler, events = make()
        calls = []

        def late_wakeup(seconds):        # the 40th sleep returns 60 ms late (scheduler delay)
            calls.append(seconds)
            clock.sleep(seconds + (0.06 if len(calls) == 40 else 0))
        sampler.sleep = late_wakeup
        samples = take(sampler, 60)
        gaps = [s for s in samples if s.flags & d.FLAG_GAP]
        self.assertEqual(len(gaps), 1)
        self.assertEqual([k for _, k, _ in events], ["long_gap"])
        self.assertEqual(sampler.stats["long_gaps"], 1)


class RecordTest(unittest.TestCase):
    def run_record(self, argv, bus=None, others=()):
        clock = Clock()
        bus = bus or FakeBus(clock)
        bus.clock = clock
        lines = []
        code = record.main(argv, open_bus=lambda: bus, lock=lambda: None, others=lambda: list(others),
                           clock=clock, sleep=clock.sleep, out=lines.append)
        return code, lines

    def test_writes_dataset_folder(self):
        with tempfile.TemporaryDirectory() as root:
            code, lines = self.run_record(["--label", "static test", "--duration", "3", "--gyro-dlpf", "0",
                                           "--note", "desk", "--out-root", root])
            self.assertEqual(code, 0, lines)
            (folder,) = Path(root).iterdir()
            self.assertTrue(folder.name.endswith("_static_test"))
            meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["status"], "complete")
            self.assertEqual(meta["sensor"]["written"]["CONFIG"], "0x00")
            self.assertEqual(meta["sensor"]["readback"]["ACCEL_CONFIG2"], "0x04")
            self.assertEqual(meta["dlpf"]["gyro"]["bandwidth_hz"], 250)
            data = dataset.load(folder)
            self.assertEqual(len(data["t_ns"]), meta["stats"]["samples"])
            self.assertTrue(300 <= len(data["t_ns"]) <= 302)
            self.assertAlmostEqual(meta["stats"]["mean_rate_hz"], 100, delta=1)
            self.assertEqual([e["kind"] for e in data["events"]], ["start", "stop"])
            header = (folder / "imu_raw.csv").read_text(encoding="utf-8").splitlines()[0]
            self.assertEqual(header, "t_mono_ns,ax,ay,az,temp,gx,gy,gz,flags")

    def test_wrong_sensor_records_nothing(self):
        with tempfile.TemporaryDirectory() as root:
            clock = Clock()
            code, lines = self.run_record(["--label", "x", "--duration", "1", "--out-root", root],
                                          bus=FakeBus(clock, who_am_i=0x68))
            self.assertEqual(code, 1)
            self.assertIn("WHO_AM_I 0x68", lines[-1])
            self.assertEqual(list(Path(root).iterdir()), [])

    def test_other_reader_blocks_start(self):
        with tempfile.TemporaryDirectory() as root:
            code, lines = self.run_record(["--label", "x", "--out-root", root], others=["42: python3 live.py"])
            self.assertEqual(code, 2)
            self.assertIn("live.py", lines[0])


if __name__ == "__main__":
    unittest.main()
