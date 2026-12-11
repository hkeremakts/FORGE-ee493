"""python -m unittest discover -s imu_odometry -p "test_*.py"      (no hardware: simulated registers)"""
import contextlib
import io
import json
import math
from pathlib import Path
import random
import shutil
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import accel_profile
import calibrate_faces
import calibrate_record
from calibrate_record import CHECKS, FACES, Session

from sim_sensors import FACE_UP
from test_lis2dw12 import SensorTest

TILTED = dict(zip(CHECKS, ((0, 0.6, 0.8), (0, -0.6, 0.8), (0.6, 0, 0.8), (0.5, 0.5, -0.7))))
BIAS, SCALE = (0.041, -0.028, 0.055), (1.004, 0.996, 1.012)          # of sim_sensors.Rig


class FlowTest(SensorTest):
    """A session whose user is a script: ``answers[pose]`` is a list of actions before each ENTER."""

    def setUp(self):
        super().setUp()
        self.said = []

    def begin(self, rig, sensors=("mpu",), lis_axes=("+x", "+y", "+z"), folder="cal", progress=None, label="MPU-A"):
        path = self.folder / folder
        if progress is None:
            path.mkdir()
            entries = {"mpu": {"id": label, "axes": ["+x", "+y", "+z"]}, "lis": {"id": "LIS-A", "axes": list(lis_axes)}}
            progress = Session.create(path, {n: entries[n] for n in sensors}, synthetic=True)
        readers = self.readers(rig, sensors)
        session = Session(path, progress, readers, self.answer, self.said.append,
                          lambda s: rig.wait(s, readers), rig.clock, threaded=False)
        self.session, self.rig_, self.script, self.asked = session, rig, {}, []
        rig.wait(1.0, readers)
        return session

    def answer(self, _text):
        title = next(t for t in reversed(self.said) if "[" in t)
        name = title.split("] ")[1].split(" ")[0].lower()
        self.asked.append(name)
        if self.asked.count(name) > 5:
            raise AssertionError(f"{name} is refused again and again: {self.said[-3:]}")
        self.rig_.carrier.shake = self.rig_.carrier.turn = None
        self.rig_.carrier.place({**FACE_UP, **TILTED}[name])
        actions = self.script.get(name, [])
        result = actions.pop(0)() if actions else ""
        return result if isinstance(result, str) else ""

    def attempts(self, name):
        return self.session.progress["poses"][name]["attempts"]

    def test_known_offsets_and_scales_are_found_for_both_sensors(self):
        axes = ("+y", "-x", "+z")
        rig = self.rig(lis={"axes": axes})
        self.assertTrue(self.begin(rig, ("mpu", "lis"), axes).run())
        for name, bias, scale in (("mpu", BIAS, SCALE), ("lis", (-0.012, 0.018, 0.009), (0.994, 1.006, 1.003))):
            profile = accel_profile.load(self.session.folder / f"profile_{name}.json")
            for found, true in zip(profile["accel_bias_g"] + profile["accel_scale"], bias + scale):
                self.assertAlmostEqual(found, true, delta=0.0005)
            self.assertEqual(profile["validation"]["status"], "geçti")
            self.assertEqual(len(profile["validation"]["poses"]), 4)
            self.assertLess(profile["validation"]["max_calibrated_error_g"], 0.001)
            self.assertGreater(profile["validation"]["max_raw_error_g"], 0.02)
            self.assertTrue(profile["synthetic"])
            self.assertEqual(profile["temperature_c"], {"mpu": [24.0, 24.0], "lis": [27.0, 27.0]}[name])
            self.assertEqual(len({s["sha256"] for s in profile["sources"]}), 6)
            self.assertIn("NOT solved", " ".join(profile["notes"]))

    def test_moving_pose_is_refused_and_taken_again(self):
        rig = self.rig()
        session = self.begin(rig)
        carrier = rig.carrier

        def bumped():                                                # after settling, during the recording
            rig.at(5, lambda: setattr(carrier, "shake", lambda t: (0.1 * math.sin(40 * t), 0, 0)))

        def turning():
            rig.at(5, lambda: setattr(carrier, "turn", lambda t: (0, 0, 20 * math.sin(6 * t))))

        self.script = {"+x": [bumped, turning]}
        self.assertTrue(session.run())
        first, second, third = self.attempts("+x")
        self.assertIn("ivme sakin değil", first["reasons"][0])
        self.assertIn("jiroskop sakin değil", second["reasons"][0])
        self.assertEqual((first["accepted"], second["accepted"], third["accepted"]), (False, False, True))
        self.assertTrue((session.folder / first["folder"] / "mpu.csv").is_file())     # the raw data is kept
        self.assertEqual(session.progress["poses"]["+x"]["accepted"], third["folder"])

    def test_pose_that_never_settles_is_not_recorded(self):
        rig = self.rig()
        session = self.begin(rig)
        self.script = {"+x": [lambda: setattr(rig.carrier, "shake", lambda t: (0, 0.1 * math.sin(40 * t), 0)), lambda: "q"]}
        self.assertFalse(session.run())
        self.assertIn("sakinleşmedi", " ".join(self.said))
        self.assertEqual(session.progress["poses"], {})

    def test_wrongly_labelled_pose_is_refused(self):
        rig = self.rig()
        session = self.begin(rig)
        self.script = {"-y": [lambda: rig.carrier.place(FACE_UP["+y"])]}
        self.assertTrue(session.run())
        self.assertIn("+y yukarıda görünüyor, -y bekleniyor", " ".join(self.said))
        self.assertEqual(self.asked.count("-y"), 2)
        # and by the check of the file too, if the sensor is turned only then
        rig.carrier.place(FACE_UP["+z"])
        rig.wait(1, session.readers)
        self.assertIn("yanlış yön", session.record("+x")[0])

    def test_incomplete_pose_is_refused(self):
        rig = self.rig()
        session = self.begin(rig)
        def unplugged():
            rig.at(4, lambda: setattr(rig.mpu, "dead", True))
            rig.at(9, lambda: setattr(rig.mpu, "dead", False))
        self.script = {"+x": [unplugged], "+y": [lambda: rig.at(4.5, lambda: setattr(rig.mpu, "fail_next", 10))]}
        self.assertTrue(session.run())
        self.assertIn("örnek az", self.attempts("+x")[0]["reasons"][0])
        self.assertIn("boşluk", self.attempts("+y")[0]["reasons"][0])

    def test_saturated_and_slanted_poses_are_refused(self):
        rig = self.rig()
        session = self.begin(rig)
        rig.carrier.place((1, 0.3, 0))
        rig.wait(1, session.readers)
        self.assertIn("dik durmuyor", session.record("+x")[0])
        rig.carrier.place((0, 0.1, 1))
        rig.wait(1, session.readers)
        self.assertIn("yeterince eğik değil", session.record("egik-1")[0])
        rig.carrier.place(TILTED["egik-1"])
        rig.wait(1, session.readers)
        self.assertEqual(session.record("egik-1"), [])
        self.assertIn("çok yakın", session.record("egik-2")[0])
        rig.carrier.place(FACE_UP["+z"])
        rig.carrier.shake = lambda t: (0, 0, 1.5)
        rig.wait(1, session.readers)
        self.assertIn("ölçüm sınırına", " ".join(session.record("+z")))

    def test_faces_up_to_five_degrees_off_do_not_spoil_the_result(self):
        rig = self.rig()
        session = self.begin(rig)
        turn = math.tan(math.radians(4))
        for face, up in FACE_UP.items():
            i = next(i for i, v in enumerate(up) if v)
            slanted = list(up)
            slanted[(i + 1) % 3] = turn
            self.script[face] = [lambda s=slanted: rig.carrier.place(s)]
        self.assertTrue(session.run())
        profile = accel_profile.load(session.folder / "profile_mpu.json")
        for found, true in zip(profile["accel_bias_g"] + profile["accel_scale"], BIAS + SCALE):
            self.assertAlmostEqual(found, true, delta=0.0005)            # cos(4 deg) alone would give 0.0024
        self.assertAlmostEqual(profile["quality"]["+x"]["tilt_deg"], 4, delta=0.1)

    def test_interrupted_session_is_resumed(self):
        rig = self.rig()
        session = self.begin(rig)
        self.script = {"-y": [lambda: "q"]}
        self.assertFalse(session.run())
        folder = session.folder
        (folder / "eksi_y_1").mkdir()                                    # power lost while recording
        for reader in session.readers:
            reader.stop()
        progress = calibrate_record.load_progress(folder)
        self.assertEqual([n for n in progress["poses"]], ["+x", "-x", "+y"])
        session = self.begin(self.rig(), folder="cal", progress=progress)
        self.assertTrue(session.run())
        self.assertEqual(self.asked, ["-y", "+z", "-z", *CHECKS])
        self.assertEqual(session.progress["poses"]["-y"]["accepted"], "eksi_y_2")

    def test_resume_with_another_part_is_refused(self):
        session = self.begin(self.rig())
        self.script = {"-x": [lambda: "q"]}
        session.run()
        for reader in session.readers:
            reader.stop()
        progress = calibrate_record.load_progress(session.folder)
        session = self.begin(self.rig(mpu={"factory": (1, 2, 3, 4, 5, 6)}), progress=progress)
        self.script = {"-x": [lambda: "", lambda: "q"]}
        self.assertFalse(session.run())
        self.assertIn("başka bir parça", self.attempts("-x")[0]["reasons"][0])

    def test_redo_keeps_the_old_pose_until_a_new_one_is_accepted(self):
        session = self.begin(self.rig())
        self.assertTrue(session.run())
        self.script = {"+x": [lambda: "a"]}
        session.run(["+x"])
        self.assertEqual(session.progress["poses"]["+x"]["accepted"], "arti_x_1")
        self.script = {"+x": [lambda: "q"]}
        self.assertTrue(session.run(["+x"]))                              # leaving is not an error here either
        session.run(["+x"])
        self.assertEqual(session.progress["poses"]["+x"]["accepted"], "arti_x_2")
        self.assertEqual(sorted(p.name for p in session.folder.glob("profile*")),
                         [f"profile_mpu{n}.json" for n in ("", "_2", "_3", "_4")])

    def test_second_sensor_never_costs_an_mpu_pose(self):
        rig = self.rig(lis=False)
        session = self.begin(rig, ("mpu", "lis"))
        self.assertTrue(session.run())
        self.assertTrue((session.folder / "profile_mpu.json").is_file())
        self.assertFalse((session.folder / "profile_lis.json").exists())
        self.assertIn("LIS", " ".join(self.said))

    def test_too_few_check_poses_are_said_to_be_no_check(self):
        session = self.begin(self.rig())
        self.script = {name: [lambda: "a"] for name in CHECKS}
        self.assertTrue(session.run())
        self.assertEqual(accel_profile.load(session.folder / "profile_mpu.json")["validation"]["status"], "yapılmadı")
        self.assertIn("YAPILMADI", " ".join(self.said))

    def test_independent_session_and_command_line(self):
        self.assertTrue(self.begin(self.rig(), folder="a").run())
        good = self.session.folder / "profile_mpu.json"
        for reader in self.session.readers:
            reader.stop()
        session = self.begin(self.rig(), folder="b")
        session.run()
        folder = session.folder
        check = calibrate_faces.verify_file(good, folder)
        self.assertEqual(check["status"], "geçti")
        with self.assertRaisesRegex(ValueError, "bağımsız değil"):       # the same poses moved into the fit
            profile = json.loads(good.read_text(encoding="utf-8"))
            profile["sources"] = [{"sha256": p["sha256"]} for p in check["poses"].values()]
            cheat = self.folder / "cheat.json"
            cheat.write_text(json.dumps(profile), encoding="utf-8")
            calibrate_faces.verify_file(cheat, folder)
        profile = json.loads(good.read_text(encoding="utf-8"))
        profile["accel_bias_g"][2] += 0.03
        bad = self.folder / "bad.json"
        bad.write_text(json.dumps(profile), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit) as stop:
            calibrate_faces.main(["--poses", str(folder), "--verify", str(bad)])
        self.assertEqual(stop.exception.code, 1)
        self.assertIn("KALDI", out.getvalue())
        new = self.folder / "new.json"
        with contextlib.redirect_stdout(io.StringIO()) as out:
            calibrate_faces.main(["--poses", str(folder), "--profile", str(new)])
        self.assertIn("SENTETİK", out.getvalue())
        with self.assertRaises(SystemExit):                               # an existing profile is never replaced
            with contextlib.redirect_stdout(io.StringIO()):
                calibrate_faces.main(["--poses", str(folder), "--profile", str(new)])

    def test_check_poses_alone(self):
        self.assertTrue(self.begin(self.rig(), folder="a").run())
        profile = self.session.folder / "profile_mpu.json"
        for reader in self.session.readers:
            reader.stop()
        path = self.folder / "b"
        path.mkdir()
        progress = Session.create(path, {"mpu": {"id": "MPU-A", "axes": ["+x", "+y", "+z"]}}, True, only_checks=True)
        session = self.begin(self.rig(), folder="b", progress=progress)
        self.assertTrue(session.run())
        self.assertEqual(self.asked, list(CHECKS))
        self.assertEqual(calibrate_faces.verify_file(profile, path)["status"], "geçti")
        with self.assertRaisesRegex(ValueError, "eksik"):
            calibrate_faces.build_profile(path)

    def test_changed_raw_file_is_checked_again(self):
        session = self.begin(self.rig())
        self.assertTrue(session.run())
        shutil.copy(session.folder / "arti_z_1" / "mpu.csv", session.folder / "arti_x_1" / "mpu.csv")
        with self.assertRaisesRegex(ValueError, "yanlış yön"):
            calibrate_faces.build_profile(session.folder)

    def test_rehearsal_on_the_command_line(self):
        answers = iter([""] * 10)
        with contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit) as stop:
            with mock.patch("builtins.input", lambda _text: next(answers)):
                calibrate_record.main(["--sensor-id", "DENEME", "--synthetic", "--out", str(self.folder / "data")])
        self.assertEqual(stop.exception.code, 0)
        self.assertIn("SENTETİK PROVA", out.getvalue())
        self.assertIn("GEÇTİ", out.getvalue())


class ProfileTest(unittest.TestCase):
    DESCRIPTION = {"model": "MPU6500", "who_am_i": "0x70", "readback": {"CONFIG": "0x03"}, "factory_offsets": "aa"}

    def profile(self, **changes):
        sensor = dict(accel_profile.identity(self.DESCRIPTION, "MPU-A"), **changes)
        return {"name": "p", "sensor": sensor, "accel_bias_g": [0.01, 0.02, 0.03], "accel_scale": [1.01, 1.02, 1.03]}

    def test_only_the_calibrated_part_with_its_settings_is_accepted(self):
        accel_profile.check(self.profile(), self.DESCRIPTION)
        accel_profile.check(self.profile(), self.DESCRIPTION, "MPU-A")
        for changes, word in (({"factory_offsets": "bb"}, "başka bir parça"), ({"registers": {"CONFIG": "0x01"}}, "CONFIG"),
                              ({"model": "MPU9255"}, "model"), ({"range_g": 4}, "ölçüm aralığı"),
                              ({"factory_offsets": None}, "doğrulanamadı")):
            with self.subTest(word=word), self.assertRaisesRegex(accel_profile.ProfileMismatch, word):
                accel_profile.check(self.profile(**changes), self.DESCRIPTION)
        with self.assertRaisesRegex(accel_profile.ProfileMismatch, "etiketi"):
            accel_profile.check(self.profile(), self.DESCRIPTION, "MPU-B")

    def test_body_values_are_the_same_correction(self):
        rng = random.Random(1)
        for spec in ("+x,+y,+z", "+y,-x,+z", "-x,-y,+z", "+z,+x,+y"):
            to_body = accel_profile.axis_map(spec)
            raw = [rng.uniform(-1, 1) for _ in range(3)]
            expected = to_body(accel_profile.corrector(self.profile())(raw))
            bias, scale = accel_profile.body_values(self.profile(), spec)
            for a, b, s, e in zip(to_body(raw), bias, scale, expected):
                self.assertAlmostEqual((a - b) / s, e)

    def test_axes(self):
        for spec in ("+y,-x,+z", "-z,+x,-y", "+z,+x,+y"):
            there, back = accel_profile.axis_map(spec), accel_profile.axis_map(accel_profile.inverse_axes(spec))
            self.assertEqual(back(there((1, 2, 3))), (1, 2, 3))
        for bad in ("+x,+y,-z", "+x,+x,+z", "+x,+y", "x,y,z"):
            with self.assertRaises(ValueError):
                accel_profile.parse_axes(bad)
        self.assertEqual(accel_profile.axis_map("+y,-x,+z")((1, 2, 3)), (2, -1, 3))
        self.assertEqual(accel_profile.sensor_face("+x", "+y,-x,+z"), "+y")      # this one's y is along x
        self.assertEqual(accel_profile.sensor_face("+y", "+y,-x,+z"), "-x")


if __name__ == "__main__":
    unittest.main()
