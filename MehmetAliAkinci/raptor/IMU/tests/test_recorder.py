"""End-to-end recordings on the simulated sensor: files, refusals, graceful stop, hard kill, writer backlog."""
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

import tests.helpers  # noqa: F401
from acquisition import recorder, schema
from acquisition.csv_writer import CsvWriter
from acquisition.schema import Scales
from analysis import validate_dataset

ROOT = Path(__file__).resolve().parent.parent


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def folders(self):
        return sorted((self.out / "static").glob("*")) if (self.out / "static").exists() else []

    def record(self, *extra, duration="3"):
        return recorder.main(["--duration-s", duration, "--simulate", "--tag", "TEST", "--out-root", str(self.out),
                              "--no-run-files", *extra])


class Complete(Base):
    def test_files_and_validation(self):
        self.assertEqual(self.record(), recorder.EXIT_OK)
        [folder] = self.folders()
        self.assertTrue(folder.name.startswith("TEST_MPU6500_3S_"))
        names = sorted(p.name for p in folder.iterdir())
        self.assertEqual(names, sorted(schema.DATASET_FILES + (schema.CHECKSUMS_NAME,)))
        summary = json.loads((folder / schema.SUMMARY_NAME).read_text())
        self.assertTrue(summary["complete"])
        self.assertEqual(summary["verdict"], "clean")
        self.assertTrue(280 <= summary["samples_written"] <= 310)
        metadata = json.loads((folder / schema.METADATA_NAME).read_text())
        self.assertEqual(metadata["status"], "finished")
        self.assertEqual(metadata["sensor"]["model_detected"], "MPU6500")
        self.assertTrue(metadata["sensor"]["readback_ok"])
        self.assertEqual(metadata["thermal_start"]["label"], "unknown")
        self.assertIsNone(metadata["thermal_start"]["power_on_to_start_s"])
        self.assertFalse(any(metadata["processing"][k] for k in ("software_filtering", "calibration_correction",
                                                                  "bias_correction", "gravity_compensation")))
        report = validate_dataset.validate(folder, static_checks=True)
        self.assertEqual(report["status"], "pass", [c for c in report["checks"] if c["result"] != "pass"])

    def test_mpu6050_identity(self):
        self.assertEqual(self.record("--sim-who-am-i", "0x68"), recorder.EXIT_OK)
        [folder] = self.folders()
        metadata = json.loads((folder / schema.METADATA_NAME).read_text())
        self.assertEqual(metadata["sensor"]["model_detected"], "MPU6050")
        self.assertEqual(metadata["units"]["temp_lsb_per_c"], 340.0)
        self.assertEqual(metadata["sensor"]["filters"]["accel"]["bandwidth_hz"], 44)

    def test_never_overwrites(self):
        self.record()
        self.record()
        self.assertEqual(len(self.folders()), 2)


class Refusals(Base):
    def test_cold_without_power_on_time(self):
        self.assertEqual(self.record("--start-condition", "cold"), recorder.EXIT_REFUSED)
        self.assertEqual(self.folders(), [])

    def test_cold_too_long_after_power_on(self):
        old = (datetime.now() - timedelta(minutes=30)).isoformat(timespec="seconds")
        self.assertEqual(self.record("--start-condition", "cold", "--sensor-power-on", old), recorder.EXIT_REFUSED)

    def test_cold_accepted_fresh_sensor(self):
        recent = (datetime.now() - timedelta(seconds=40)).isoformat(timespec="seconds")
        self.assertEqual(self.record("--start-condition", "cold", "--sensor-power-on", recent), recorder.EXIT_OK)
        [folder] = self.folders()
        thermal = json.loads((folder / schema.METADATA_NAME).read_text())["thermal_start"]
        self.assertEqual(thermal["label"], "cold")
        self.assertTrue(30 <= thermal["power_on_to_start_s"] <= 60)
        self.assertTrue(thermal["registers_at_power_on_values"])

    def test_cold_refused_when_sensor_was_configured(self):
        args = recorder.parse_args(["--duration-s", "1", "--start-condition", "cold", "--sensor-power-on",
                                    datetime.now().isoformat()])
        from drivers.mpu6050 import MODELS
        initial = {"WHO_AM_I": 0x70, "PWR_MGMT_1": 0x01, "CONFIG": 0x03}
        with self.assertRaises(recorder.Refused):
            recorder.thermal_start(args, initial, MODELS[0x70], recorder.system_info.utc_now(), 100.0)

    def test_processing_flags_refused(self):
        cfg = (ROOT / "configs" / "mpu6050.yaml").read_text().replace("bias_correction: false",
                                                                       "bias_correction: true")
        path = self.out / "bad.yaml"
        path.write_text(cfg)
        self.assertEqual(self.record("--config", str(path)), recorder.EXIT_REFUSED)
        self.assertEqual(self.folders(), [])

    def test_bad_tag(self):
        self.assertEqual(self.record("--tag", "bad tag"), recorder.EXIT_REFUSED)

    def test_refusal_keeps_the_running_recorders_files(self):
        """Found on the Pi: a refused second start deleted run/current.json of the running recording."""
        run = self.out / "run"
        run.mkdir()
        paths = {"RUN_DIR": run, "CURRENT": run / "current.json", "LAST": run / "last.json",
                 "REFUSED": run / "refused.json"}
        paths["CURRENT"].write_text('{"pid": 1, "state": "recording"}')
        with mock.patch.multiple(recorder, **paths):
            code = recorder.main(["--duration-s", "3", "--simulate", "--tag", "bad tag", "--out-root", str(self.out)])
        self.assertEqual(code, recorder.EXIT_REFUSED)
        self.assertEqual(paths["CURRENT"].read_text(), '{"pid": 1, "state": "recording"}')
        self.assertFalse(paths["LAST"].exists())
        self.assertEqual(json.loads(paths["REFUSED"].read_text())["verdict"], "refused")


class ForeignFiles(Base):
    def test_summary_and_checksums_made_by_another_program_are_kept(self):
        """Found on the Pi: --recover-interrupted run on a live folder wrote summary.json and checksums."""
        def intruder():                              # another program writing into the live folder
            t0 = time.monotonic()
            while not self.folders() and time.monotonic() - t0 < 10:
                time.sleep(0.05)
            time.sleep(1.0)
            [live] = self.folders()
            (live / schema.SUMMARY_NAME).write_text('{"foreign": true}\n')
            (live / schema.CHECKSUMS_NAME).write_text("0" * 64 + "  imu_raw.csv\n")
        thread = threading.Thread(target=intruder)
        thread.start()
        code = self.record(duration="4")              # main thread: it installs signal handlers
        thread.join(10)
        self.assertEqual(code, recorder.EXIT_OK)
        [folder] = self.folders()
        self.assertEqual((folder / schema.SUMMARY_NAME).read_text(), '{"foreign": true}\n')      # kept
        self.assertEqual((folder / schema.CHECKSUMS_NAME).read_text(), "0" * 64 + "  imu_raw.csv\n")
        own = json.loads((folder / "summary.recorder.json").read_text())
        self.assertTrue(own["complete"])
        self.assertEqual(own["foreign_files"]["files"], [schema.SUMMARY_NAME, schema.CHECKSUMS_NAME])
        listed = validate_dataset.read_checksums(folder / "checksums.recorder.sha256")
        self.assertIn("summary.recorder.json", listed)
        for name, digest in listed.items():
            self.assertEqual(validate_dataset.sha256_file(folder / name), digest, name)


class GracefulStop(Base):
    def test_stop_flag_like_a_signal(self):
        """The loop's clean-stop path, as taken after SIGTERM/SIGINT (in-process, any OS)."""
        args = recorder.parse_args(["--duration-s", "30", "--simulate", "--tag", "TEST", "--out-root", str(self.out),
                                    "--no-run-files"])
        rec = recorder.Recorder(args)
        rec.install_signals = lambda: None
        timer = threading.Timer(2.0, lambda: setattr(rec, "signal_name", "SIGTERM"))
        timer.start()
        code = rec.run()
        rec.cleanup()
        self.assertEqual(code, recorder.EXIT_STOPPED)
        [folder] = self.folders()
        summary = json.loads((folder / schema.SUMMARY_NAME).read_text())
        self.assertFalse(summary["complete"])
        self.assertEqual(summary["stop_reason"], "signal:SIGTERM")
        self.assertEqual(summary["verdict"], "incomplete")
        report = validate_dataset.validate(folder)
        self.assertEqual(report["status"], "incomplete")
        self.assertFalse(report["checks"] and [c for c in report["checks"] if c["result"] == "fail"])

    @unittest.skipUnless(os.name == "posix", "POSIX signals")
    def test_sigterm_subprocess(self):
        proc = self.spawn()
        time.sleep(3)
        proc.send_signal(signal.SIGTERM)
        self.assertEqual(proc.wait(30), recorder.EXIT_STOPPED)
        [folder] = self.folders()
        summary = json.loads((folder / schema.SUMMARY_NAME).read_text())
        self.assertEqual(summary["stop_reason"], "signal:SIGTERM")
        self.assertTrue(validate_dataset.validate(folder)["checksums"][schema.CSV_NAME])

    @unittest.skipUnless(os.name == "posix", "POSIX signals")
    def test_sigint_subprocess(self):
        proc = self.spawn()
        time.sleep(3)
        proc.send_signal(signal.SIGINT)
        self.assertEqual(proc.wait(30), recorder.EXIT_STOPPED)

    @unittest.skipUnless(os.name == "posix", "POSIX signals")
    def test_hard_kill_then_recover(self):
        proc = self.spawn()
        time.sleep(4)
        proc.kill()                                  # like a power cut: no clean end
        proc.wait(10)
        [folder] = self.folders()
        self.assertFalse((folder / schema.SUMMARY_NAME).exists())
        report = validate_dataset.validate(folder)
        self.assertEqual(report["status"], "incomplete")
        self.assertGreater(report["csv"]["rows"], 0)
        with self.assertRaises(SystemExit):              # files changed seconds ago: maybe still recording
            validate_dataset.recover_interrupted(folder)
        with mock.patch.object(validate_dataset, "RECOVER_QUIET_S", 0):
            summary = validate_dataset.recover_interrupted(folder)
        self.assertFalse(summary["complete"])
        self.assertTrue(summary["recovered"])
        report = validate_dataset.validate(folder)
        self.assertEqual(report["status"], "incomplete")
        self.assertTrue(all(report["checksums"].values()))

    def spawn(self):
        return subprocess.Popen([sys.executable, "-m", "acquisition.recorder", "--duration-s", "60", "--simulate",
                                 "--tag", "TEST", "--out-root", str(self.out), "--no-run-files"], cwd=ROOT,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class WriterBacklog(unittest.TestCase):
    def test_full_queue_drops_visibly(self):
        from tests.helpers import Recorder as Events
        with tempfile.TemporaryDirectory() as tmp:
            events = Events()
            w = CsvWriter(Path(tmp) / "x.csv", Scales(16384, 131, 333.87, 21), events, queue_batches=1,
                          put_timeout_s=0.01)
            row = lambda i: (i, i * 10_000_000, 1000 + i, 0, 0, 16384, 2000, 0, 0, 0)  # noqa: E731
            self.assertTrue(w.submit([row(0), row(1)]))
            self.assertFalse(w.submit([row(2), row(3)]))          # thread not started: queue full
            w.start()
            self.assertTrue(w.submit([row(4)]))
            self.assertTrue(w.finish())
            self.assertEqual(w.dropped_rows, 2)
            self.assertEqual(w.dropped_ranges, [[2, 3]])
            self.assertEqual(w.continuity_breaks, 1)
            self.assertIn("writer_backlog_drop", events.kinds())
            lines = (Path(tmp) / "x.csv").read_text().splitlines()
            self.assertEqual([l.split(",")[0] for l in lines[1:]], ["0", "1", "4"])

    def test_existing_file_never_overwritten(self):
        from tests.helpers import Recorder as Events
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.csv"
            path.write_text("keep")
            with self.assertRaises(FileExistsError):
                CsvWriter(path, Scales(16384, 131, 333.87, 21), Events())
            self.assertEqual(path.read_text(), "keep")


if __name__ == "__main__":
    unittest.main()
