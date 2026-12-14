"""Dataset validation, manifest, statistics and catalog on recordings made with the simulated sensor."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

import tests.helpers  # noqa: F401
from unittest import mock

from acquisition import recorder, schema, system_info
from acquisition.sensor_lock import SensorBusy, SensorLock, is_reader
from analysis import basic_statistics, catalog, manifest, validate_dataset


class Dataset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        out = Path(cls.tmp.name)
        code = recorder.main(["--duration-s", "3", "--simulate", "--tag", "TEST", "--out-root", str(out),
                              "--no-run-files"])
        assert code == 0
        [cls.good] = list((out / "static").iterdir())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def copy(self, name):
        target = Path(self.tmp.name) / "copies" / name
        shutil.copytree(self.good, target)
        return target

    def failed(self, report):
        return {c["check"] for c in report["checks"] if c["result"] == "fail"}

    def test_good(self):
        report = validate_dataset.validate(self.good, static_checks=True)
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["csv"]["gaps_found"], 0)
        self.assertAlmostEqual(report["static"]["mean_accel_norm_m_s2"], 9.86, delta=0.1)

    def test_cut_last_line(self):
        folder = self.copy("cut")
        csv = folder / schema.CSV_NAME
        data = csv.read_bytes()
        csv.write_bytes(data[:-20])
        report = validate_dataset.validate(folder)
        self.assertIn("last_line_complete", self.failed(report))
        self.assertIn("checksums", self.failed(report))
        self.assertIn("rows_complete", self.failed(report))

    def test_missing_row(self):
        folder = self.copy("hole")
        csv = folder / schema.CSV_NAME
        lines = csv.read_text().splitlines(keepends=True)
        del lines[50]
        csv.write_text("".join(lines))
        failed = self.failed(validate_dataset.validate(folder))
        self.assertIn("sample_id_continuous", failed)
        self.assertIn("rows_match_summary", failed)

    def test_wrong_header(self):
        folder = self.copy("header")
        csv = folder / schema.CSV_NAME
        text = csv.read_text().replace("raw_temp", "raw_t", 1)
        csv.write_text(text)
        self.assertIn("csv_header", self.failed(validate_dataset.validate(folder)))

    def test_si_column_tampered(self):
        folder = self.copy("si")
        csv = folder / schema.CSV_NAME
        lines = csv.read_text().splitlines(keepends=True)
        fields = lines[10].rstrip("\n").split(",")
        fields[12] = "1.2345678"                     # az_m_s2 no longer equals raw_az * scale
        lines[10] = ",".join(fields) + "\n"
        csv.write_text("".join(lines))
        self.assertIn("si_equals_raw_times_scale", self.failed(validate_dataset.validate(folder)))

    def test_recover_refuses_closed_recording(self):
        with self.assertRaises(SystemExit):
            validate_dataset.recover_interrupted(self.copy("closed"))

    def open_copy(self, name):
        """A copy without summary and checksums, as a running or interrupted recording looks."""
        folder = self.copy(name)
        (folder / schema.SUMMARY_NAME).unlink()
        (folder / schema.CHECKSUMS_NAME).unlink()
        return folder

    def test_running_recording_is_in_progress_not_interrupted(self):
        folder = self.open_copy("running")
        with mock.patch.object(system_info, "active_recording_dir", return_value=str(folder)):
            report = validate_dataset.validate(folder)
            self.assertEqual(report["status"], "in_progress")
            with self.assertRaises(SystemExit):                  # never add a summary while it is written
                validate_dataset.recover_interrupted(folder)
            entries = catalog.catalog(folder.parent.name, root=folder.parent.parent)
            self.assertEqual({e["experiment_id"]: e["state"] for e in entries}["running"], "recording")
        self.assertFalse((folder / schema.SUMMARY_NAME).exists())

    def test_recover_interrupted(self):
        folder = self.open_copy("cut_power")
        with mock.patch.object(system_info, "active_recording_dir", return_value=None):
            self.assertEqual(validate_dataset.validate(folder)["status"], "incomplete")
            now = 2_000_000_000.0
            for name in (schema.CSV_NAME, schema.EVENTS_NAME):
                os.utime(folder / name, (now, now))
            # Fixed clock also covers files whose mtime is ahead of the host clock.
            with mock.patch("time.time", return_value=now - 0.001):
                with self.assertRaises(SystemExit):
                    validate_dataset.recover_interrupted(folder)
            with mock.patch("time.time", return_value=now + validate_dataset.RECOVER_QUIET_S - 1):
                with self.assertRaises(SystemExit):
                    validate_dataset.recover_interrupted(folder)
            with mock.patch("time.time", return_value=now + validate_dataset.RECOVER_QUIET_S + 1):
                summary = validate_dataset.recover_interrupted(folder)
        self.assertFalse(summary["complete"])
        self.assertTrue(summary["recovered"])
        report = validate_dataset.validate(folder)
        self.assertEqual(report["status"], "incomplete")
        self.assertNotIn("checksums", self.failed(report))

    def test_manifest_upsert(self):
        path = Path(self.tmp.name) / "manifest.json"
        report = validate_dataset.validate(self.good)
        e1 = manifest.upsert_from_folder(self.good, report, {"host": "forge-pi", "path": "/x"}, path=path)
        e2 = manifest.upsert_from_folder(self.good, path=path)
        data = json.loads(path.read_text())
        self.assertEqual(len(data["datasets"]), 1)
        self.assertEqual(e2["source"]["host"], "forge-pi")            # kept on update
        self.assertEqual(e2["validation"]["status"], "pass")
        self.assertEqual({f["name"] for f in e1["files"]},
                         set(schema.DATASET_FILES + (schema.CHECKSUMS_NAME,)))
        self.assertTrue(all(f["sha256"] for f in e1["files"] if f["name"] != schema.CHECKSUMS_NAME))

    def test_basic_statistics(self):
        result, blocks = basic_statistics.statistics(self.good, block_s=1.0)
        self.assertGreater(result["samples"], 250)
        self.assertIn(len(blocks), (3, 4))                      # 0-1, 1-2, 2-3 s and the sample at 3.00 s
        self.assertAlmostEqual(result["channels"]["az_m_s2"]["mean"], (16384 + 90) * 9.80665 / 16384, delta=0.01)
        corr = result["correlation_inertial"]["matrix"]
        self.assertAlmostEqual(corr[0][0], 1.0)

    def test_catalog(self):
        entries = catalog.catalog("static", root=self.good.parent.parent)
        self.assertEqual(entries[0]["state"], "complete")
        self.assertTrue(entries[0]["has_checksums"])


class Lock(unittest.TestCase):
    def test_second_claim_refused(self):
        first = SensorLock(99, 0x68)
        try:
            with self.assertRaises(SensorBusy):
                SensorLock(99, 0x68)
        finally:
            first.release()
        SensorLock(99, 0x68).release()

    def test_reader_names(self):
        self.assertTrue(is_reader(["python3", "-m", "acquisition.recorder", "--duration-s", "5"]))
        self.assertTrue(is_reader(["/usr/bin/python3", "/home/raptor/raptor/fusion_root/fusion/fusion_cli.py", "live"]))
        self.assertTrue(is_reader(["python3", "imu_test.py"]))
        self.assertFalse(is_reader(["bash", "-c", "python3 -m acquisition.recorder"]))
        self.assertFalse(is_reader(["python3", "-m", "acquisition.status"]))


if __name__ == "__main__":
    import unittest as u
    u.main()
