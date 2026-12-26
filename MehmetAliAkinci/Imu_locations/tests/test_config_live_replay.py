"""config.py parser, live_heading.py on the simulated sensor (recording, get_latest, UDP) and replay equivalence."""
import copy
import csv
import json
from pathlib import Path
import socket
import tempfile
import unittest

from fakes import Clock, FakeBus
import config
import dataset
import imu_driver
import live_heading
import record
import replay_heading


class ConfigTest(unittest.TestCase):
    def test_config_yaml_loads_and_has_every_key(self):
        cfg = config.load()
        self.assertEqual(cfg["stationarity"]["k"], 5.0)
        self.assertEqual(cfg["imu"]["smplrt_div"], 9)
        self.assertIs(cfg["output"]["udp_enabled"], False)
        self.assertEqual(cfg["output"]["udp_host"], "127.0.0.1")

    def test_parser_subset(self):
        text = "a:\n  b: 1   # comment\n  c: 2.5e-3\n  d: 'x # y'\n  e: true\nf:\n  g: null\n"
        self.assertEqual(config.parse(text), {"a": {"b": 1, "c": 0.0025, "d": "x # y", "e": True}, "f": {"g": None}})
        for bad in ("a:\n  b: [1, 2]\n", "a: 1\n  b: 2\n", "a:\n  b: 1\n  b: 2\n", "a\n"):
            with self.assertRaises(config.ConfigError, msg=bad):
                config.parse(bad)

    def test_validation_rejects_missing_unknown_and_out_of_range(self):
        base = config.load()
        for change, text in ((lambda c: c["zaru"].pop("alpha"), "missing zaru.alpha"),
                             (lambda c: c["zaru"].update(extra=1), "unknown key zaru.extra"),
                             (lambda c: c["zaru"].update(alpha=2.0), "zaru.alpha must be in (0, 1]"),
                             (lambda c: c["imu"].update(gyro_dlpf="4"), "imu.gyro_dlpf must be int")):
            cfg = copy.deepcopy(base)
            change(cfg)
            with self.assertRaisesRegex(config.ConfigError, text.replace("(", r"\(").replace(")", r"\)")
                                        .replace("[", r"\[").replace("]", r"\]")):
                config.validate(cfg)

    def test_overrides(self):
        cfg = config.load(overrides=["stationarity.k=3", "output.udp_enabled=true"])
        self.assertEqual(cfg["stationarity"]["k"], 3.0)
        self.assertIs(cfg["output"]["udp_enabled"], True)
        with self.assertRaises(config.ConfigError):
            config.load(overrides=["stationarity.kk=3"])


class SmplrtDivTest(unittest.TestCase):
    def test_plan_and_expected_output_rate(self):
        self.assertEqual(dict(imu_driver.register_plan())[0x19], 9)
        self.assertEqual(dict(imu_driver.register_plan(smplrt_div=4))[0x19], 4)
        self.assertEqual(imu_driver.gyro_output_rate_hz(4, 9), 100.0)
        self.assertEqual(imu_driver.gyro_output_rate_hz(4, 4), 200.0)
        self.assertEqual(imu_driver.gyro_output_rate_hz(0, 4), 8000)
        with self.assertRaises(ValueError):
            imu_driver.register_plan(smplrt_div=256)

    def test_record_writes_the_divider(self):
        with tempfile.TemporaryDirectory() as root:
            clock = Clock()
            bus = FakeBus(clock)
            code = record.main(["--label", "div4", "--duration", "1", "--smplrt-div", "4", "--out-root", root],
                               open_bus=lambda: bus, lock=lambda: None, others=lambda: [], clock=clock,
                               sleep=clock.sleep, out=lambda *a: None)
            self.assertEqual(code, 0)
            meta = json.loads(next(Path(root).iterdir()).joinpath("meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["sensor"]["readback"]["SMPLRT_DIV"], "0x04")
            self.assertEqual(meta["dlpf"]["gyro"]["output_rate_hz"], 200.0)


def make_live(root, seconds, cfg=None, out=None):
    clock = Clock()
    bus = FakeBus(clock)
    cfg = cfg or config.load()
    lines = [] if out is None else out
    live = live_heading.LiveHeading(cfg, "live test", "sim", ["test"], root, seconds, open_bus=lambda: bus,
                                    lock=lambda: None, others=lambda: [], clock=clock, sleep=clock.sleep,
                                    out=lines.append)
    return live, lines


class LiveReplayTest(unittest.TestCase):
    def test_live_records_heading_and_replay_reproduces_it(self):
        with tempfile.TemporaryDirectory() as root:
            live, lines = make_live(root, 25)
            self.assertEqual(live.get_latest(), (None, 0.0, 0.0, False))
            self.assertEqual(live.open(), 0)
            live.run()
            self.assertEqual(live.status, "complete")
            t_ns, heading_rad, sigma, valid = live.get_latest()
            self.assertTrue(valid)
            self.assertIsInstance(t_ns, int)
            self.assertTrue(any("START ACCEPTED" in line for line in lines), lines)
            self.assertIn("heading", live.summary_line())
            folder = live.session.folder
            meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["program"], "live_heading.py")
            self.assertEqual(meta["heading_summary"]["phase"], "running")
            self.assertEqual(meta["heading_config"]["stationarity"]["k"], 5.0)
            with open(folder / "heading.csv", newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), len(dataset.load(folder)["t_ns"]))
            self.assertEqual(list(rows[0]), list(live_heading.HEADING_COLUMNS))
            kinds = [e["kind"] for e in dataset.load(folder)["events"]]
            self.assertEqual(kinds, ["start", "start_accepted", "stop"])

            self.assertEqual(replay_heading.main([str(folder), "--no-plot"]), 0)
            summary = json.loads((folder / "heading_replay" / "summary.json").read_text(encoding="utf-8"))
            self.assertTrue(summary["live_vs_replay"]["identical"], summary["live_vs_replay"])
            self.assertEqual(summary["config_source"], "meta.json (live run)")

    def test_udp_stream(self):
        receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        receiver.bind(("127.0.0.1", 0))
        receiver.settimeout(2.0)
        try:
            cfg = config.load(overrides=["output.udp_enabled=true",
                                         f"output.udp_port={receiver.getsockname()[1]}"])
            with tempfile.TemporaryDirectory() as root:
                live, _ = make_live(root, 0.2, cfg)
                self.assertEqual(live.open(), 0)
                live.run()
                message = json.loads(receiver.recv(4096))
            self.assertEqual(message["format"], live_heading.UDP_FORMAT)
            self.assertEqual(set(message) - {"format"}, set(live_heading.HEADING_COLUMNS))
            self.assertFalse(message["valid"])
        finally:
            receiver.close()

    def test_main_runs_in_a_thread_and_stops_at_the_duration(self):
        with tempfile.TemporaryDirectory() as root:
            clock = Clock()
            bus = FakeBus(clock)
            lines = []
            code = live_heading.main(["--label", "t", "--duration", "21", "--out-root", root], out=lines.append,
                                     open_bus=lambda: bus, lock=lambda: None, others=lambda: [], clock=clock,
                                     sleep=clock.sleep)
            self.assertEqual(code, 0, lines)
            self.assertTrue(any(line.startswith("complete:") for line in lines), lines)

    def test_bad_configuration_is_reported(self):
        lines = []
        code = live_heading.main(["--label", "t", "--set", "zaru.alpha=5"], out=lines.append)
        self.assertEqual(code, 2)
        self.assertIn("zaru.alpha", lines[0])


if __name__ == "__main__":
    unittest.main()
