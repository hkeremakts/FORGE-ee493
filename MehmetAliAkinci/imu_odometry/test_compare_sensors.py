"""python -m unittest discover -s imu_odometry -p "test_*.py"      (no hardware: simulated registers)"""
import contextlib
import io
import json
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import numpy as np
    import compare_sensors
except ImportError:                        # the Pi has no numpy; the tool is for the PC
    np = None
import accel_profile
import record_sensors
from raw_recording import Recording, load
from test_lis2dw12 import SensorTest

AXES = ("+y", "-x", "+z")


def shake(start, end):
    def g(t):
        if not start < t < end:
            return (0.0, 0.0, 0.0)
        w = 2 * math.pi * (t - start)
        return 0.15 * math.sin(1.3 * w) + 0.05 * math.sin(7.1 * w), 0.1 * math.sin(2.1 * w + 1), 0.08 * math.sin(3.7 * w + 2)
    return g


@unittest.skipIf(np is None, "numpy is not installed")
class CompareTest(SensorTest):
    def make(self, seconds=24, moving=(8, 16), axes=AXES, faults=None, mpu=None, lis=None, name="r"):
        rig = self.rig(mpu=mpu, lis=dict({"axes": axes}, **(lis or {})))
        readers = self.readers(rig)
        rig.wait(1.5, readers)
        folder = self.folder / name
        folder.mkdir()
        start = rig.now / 1e9
        if moving:
            rig.carrier.shake = shake(start + moving[0], start + moving[1])
        if faults:
            faults(rig)
        recording = Recording(folder, readers, {"mpu": "MPU-T", "lis": "LIS-T"}, {"axes": {"lis": list(AXES)}}, True,
                              rig.clock, threaded=False)
        rig.wait(seconds, readers)
        recording.finish("test")
        for reader in readers:
            reader.stop()
        return folder

    def test_axes_and_time_are_matched(self):
        """Delays put in: 11.8 ms + up to 1 ms sample age in the MPU, 8.0 ms in the LIS; offsets as in Rig."""
        out, arrays = compare_sensors.compare(self.make())
        self.assertAlmostEqual(out["alignment"]["lag_ms"], 4.3, delta=0.7)
        self.assertGreater(out["alignment"]["correlation"], 0.99)
        expected = (0.018 - 0.041, 0.012 + 0.028, 0.009 + 1.003 - 0.055 - 1.012)       # at rest, MPU axes
        for found, true in zip(out["difference"]["still"]["mean_g"], expected):
            self.assertAlmostEqual(found, true, delta=0.001)
        self.assertLess(max(out["difference"]["moving"]["std_g"]), 0.004)              # of a movement of 150 mg
        self.assertEqual([round(s["start_s"]) for s in out["still"]], [0, 17])
        self.assertLess(out["still"][0]["raw_angle_deg"], 4)

    def test_lag_of_the_other_sign(self):
        out, _ = compare_sensors.compare(self.make(lis={"delay_s": 0.030}))
        self.assertAlmostEqual(out["alignment"]["lag_ms"], -17.7, delta=0.7)

    def test_wrong_axes_are_reported(self):
        folder = self.make(axes=AXES)
        out, _ = compare_sensors.compare(folder, lis_axes="+x,+y,+z")
        self.assertIsNone(out["alignment"]["lag_ms"])
        out, _ = compare_sensors.compare(folder, lis_axes="+x,-z,+y")
        self.assertIn("eksen dönüşümü", " ".join(out["warnings"]))

    def test_no_movement_gives_no_time_shift(self):
        out, _ = compare_sensors.compare(self.make(10, None))
        self.assertIsNone(out["alignment"]["lag_ms"])
        self.assertIn("hareketli bölüm", out["alignment"]["why"])
        self.assertNotIn("moving", out["difference"])

    def test_a_hole_stays_a_hole(self):
        def faults(rig):
            rig.at(10, lambda: setattr(rig.lis, "dead", True))
            rig.at(13, lambda: setattr(rig.lis, "dead", False))
        out, arrays = compare_sensors.compare(self.make(faults=faults))
        self.assertEqual(len(out["sensors"]["lis"]["gaps"]), 1)
        self.assertEqual(out["sensors"]["mpu"]["gaps"], [])
        self.assertGreater(out["sensors"]["lis"]["gaps"][0]["length_ms"], 2900)
        t = arrays["sensors"][0].t
        hole = (t > 10.2) & (t < 12.8)
        self.assertTrue(np.isnan(arrays["lis_at_mpu"][hole]).all())
        self.assertGreater(out["not_compared_s"], 2.9)
        self.assertIn("Boşluklar doldurulmadı", " ".join(out["warnings"]))

    def test_only_common_bands_are_compared(self):
        out, arrays = compare_sensors.compare(self.make())
        self.assertEqual(out["vibration"]["compared_up_to_hz"], 41)
        self.assertEqual(list(out["vibration"]["still"]), ["1-5 Hz", "5-10 Hz", "10-20 Hz", "20-40 Hz"])
        f, power = arrays["spectra"]["moving"]["lis"]                    # 0.15 g at 1.3 Hz ... : RMS of the sines
        step = f[1] - f[0]
        total = math.sqrt(power[f > 0.5].sum() * step)
        self.assertAlmostEqual(total, math.sqrt((0.15 ** 2 + 0.05 ** 2 + 0.1 ** 2 + 0.08 ** 2) / 2), delta=0.01)
        out, _ = compare_sensors.compare(self.folder / "r", band_hz=5)
        with self.assertRaisesRegex(ValueError, "ortak sınırı"):
            compare_sensors.compare(self.folder / "r", band_hz=60)

    def test_one_sensor_only(self):
        out, arrays = compare_sensors.compare(self.make(faults=lambda rig: setattr(rig.lis, "dead", True), moving=None, seconds=8))
        self.assertEqual(list(out["sensors"]), ["mpu"])
        self.assertIn("LIS2DW12 verisi yok", " ".join(out["warnings"]))
        self.assertNotIn("difference", out)
        compare_sensors.report(out)

    def profile(self, name, folder, **changes):
        data = load(folder)[1][name]
        bias, scale = {"mpu": ((0.041, -0.028, 0.055), (1.004, 0.996, 1.012)),
                       "lis": ((-0.012, 0.018, 0.009), (0.994, 1.006, 1.003))}[name]
        document = {"schema": accel_profile.SCHEMA, "name": name, "synthetic": True, "accel_bias_g": bias,
                    "accel_scale": scale, "sensor": accel_profile.identity(data.description, data.id), **changes}
        path = self.folder / f"{name}.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        return path

    def test_profiles_are_applied_in_each_sensors_own_axes(self):
        folder = self.make()
        profiles = {n: accel_profile.load(self.profile(n, folder)) for n in ("mpu", "lis")}
        out, _ = compare_sensors.compare(folder, profiles)
        self.assertLess(max(abs(v) for v in out["difference"]["still"]["mean_g"]), 0.0005)
        for n in ("mpu", "lis"):
            values = out["still"][0]["sensors"][n]
            self.assertAlmostEqual(values["calibrated"]["norm_of_mean_g"], 1, delta=0.0005)
            self.assertNotAlmostEqual(values["raw"]["norm_of_mean_g"], 1, delta=0.005)

    def test_profile_of_another_sensor_is_refused(self):
        folder = self.make(6, None)
        path = self.profile("mpu", folder)
        with self.assertRaisesRegex(accel_profile.ProfileMismatch, "ait değil"):
            compare_sensors.compare(folder, {"lis": accel_profile.load(path)})
        path = self.profile("mpu", folder, synthetic=False)
        with self.assertRaisesRegex(ValueError, "sentetik"):
            compare_sensors.compare(folder, {"mpu": accel_profile.load(path)})

    def test_command_line_marks_synthetic_output_and_leaves_the_recording_alone(self):
        folder = self.make()
        before = {p.name: p.read_bytes() for p in folder.iterdir()}
        with contextlib.redirect_stdout(io.StringIO()) as out:
            compare_sensors.main([str(folder), "--mpu-profile", str(self.profile("mpu", folder))])
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}, before)
        made = folder / "karsilastirma"
        text = (made / "rapor.md").read_text(encoding="utf-8")
        for words in ("SENTETİK VERİ", "bias değildir", "Hiçbir sensör doğru kabul edilmedi", "jiroskop içermez",
                      "örnekleme anı değildir"):
            self.assertIn(words, text.replace("\n", " "))
        self.assertTrue(json.loads((made / "ozet.json").read_text(encoding="utf-8"))["synthetic"])
        self.assertIn("SENTETİK", out.getvalue())
        self.assertTrue((made / "yeniden_orneklenmis.csv").read_text(encoding="utf-8").startswith(
            "# SYNTHETIC. RESAMPLED, NOT RAW"))
        for name in ("axes.png", "difference.png", "spectrum.png"):
            self.assertGreater((made / name).stat().st_size, 10000)


class RecorderTest(SensorTest):
    def test_check_names_what_it_finds(self):
        for lis, words in (({}, ("0x19: WHO_AM_I 0x44, LIS2DW12", "0x18: cevap yok", "LIS: LIS2DW12", "±2 g, 20")),
                           (False, ("0x19: cevap yok", "LIS: AÇILAMADI", "bundan etkilenmez")),
                           ({"who_am_i": 0x33}, ("0x19: WHO_AM_I 0x33, LIS2DW12 DEĞİL", "LIS: AÇILAMADI"))):
            with self.subTest(lis=lis):
                rig, said = self.rig(lis=lis), []
                readers = self.readers(rig)
                self.assertTrue(record_sensors.check(readers, 1, lambda s: rig.wait(s, readers), said.append, rig.SMBus))
                for reader in readers:
                    reader.stop()
                text = "\n".join(said)
                self.assertIn("MPU: MPU6500 (WHO_AM_I 0x70)", text)
                for word in words:
                    self.assertIn(word, text)

    def test_synthetic_recording_on_the_command_line(self):
        with contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit) as stop:
            record_sensors.main(["record", "deneme", "--seconds", "5", "--synthetic", "--out", str(self.folder / "raw"),
                                 "--lis-axes=+y,-x,+z", "--mpu-id", "M1"])
        self.assertEqual(stop.exception.code, 0)
        self.assertIn("SENTETİK", out.getvalue())
        folder, = (self.folder / "raw").iterdir()
        meta, sensors, _ = load(folder)
        self.assertEqual((meta["synthetic"], meta["axes"]["lis"], sensors["mpu"].id), (True, ["+y", "-x", "+z"], "M1"))
        self.assertAlmostEqual(len(sensors["mpu"].rows), 500, delta=5)


if __name__ == "__main__":
    unittest.main()
