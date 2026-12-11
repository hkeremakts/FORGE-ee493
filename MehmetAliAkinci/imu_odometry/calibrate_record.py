"""Guided six-face calibration recording on the Pi (Turkish prompts). Standard library and python3-smbus only.

    python3 calibrate_record.py --sensor-id MPU-A                     six faces, then four tilted check poses
    python3 calibrate_record.py --resume data/calibration/MPU-A_...   carry on after an interruption
    python3 calibrate_record.py --resume FOLDER --redo +x             take one pose again
    python3 calibrate_record.py --sensor-id MPU-A --only-checks       tilted poses alone, to check an older profile
    python3 calibrate_record.py --sensor-id DENEME --synthetic        rehearsal without hardware

Each pose: put it down, wait until it is quiet, record 5 s of register values, check, accept or repeat. Every
attempt keeps its own raw recording and calibration.json is replaced after each one, so that nothing is lost when
the session ends early. No position is computed and the fusion program is not involved; it must not be running,
because one sensor has one reader (i2c_guard.py).

When all six faces are there, profile_mpu.json is written into the folder. It is not active anywhere by itself.
With --sensors mpu,lis the LIS2DW12 is recorded too; if it fails, the MPU poses are still accepted.
"""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import time

import accel_profile
import calibrate_faces
from calibrate_faces import FACES, HOLD_S, MIN_CHECK_POSES, evaluate, up_face
import i2c_guard
from odometry import Params, mean_std
import raw_recording
from raw_recording import Recording, new_folder, open_readers, write_json

HERE = Path(__file__).resolve().parent
CHECKS = ("egik-1", "egik-2", "egik-3", "egik-4")
SETTLE_MIN_S, SETTLE_MAX_S, QUIET_S = 2.0, 30.0, 1.0
FOLDER_NAMES = {"+": "arti_", "-": "eksi_"}
HINTS = {"egik-1": "düz duruştan bir yana yaklaşık 30-45° eğik", "egik-2": "öbür yana yaklaşık 30-45° eğik",
         "egik-3": "öne yaklaşık 30-45° eğik", "egik-4": "iki eksende birden eğik (köşe üstünde, destekli)"}


class Stop(Exception):
    """The user ends the session; everything done so far is saved."""


class Session:
    """The poses of one folder. ``wait(seconds)`` lets the readers run, ``ask(text)`` returns the user's line."""

    def __init__(self, folder, progress, readers, ask=None, say=print, wait=time.sleep, clock=time.monotonic_ns,
                 threaded=True):
        self.folder, self.progress, self.readers = Path(folder), progress, readers
        self.ask, self.say, self.wait, self.clock, self.threaded = ask or input, say, wait, clock, threaded
        self.mpu = next(r for r in readers if r.name == "mpu")

    # ---- progress file
    @staticmethod
    def create(folder, sensors, synthetic=False, only_checks=False):
        """sensors: {"mpu": {"id", "axes"}, ...}; axes: which of its axes is x, y, z of the MPU."""
        progress = {"schema": calibrate_faces.SCHEMA, "synthetic": synthetic, "hold_s": HOLD_S, "only_checks": only_checks,
                    "started_local": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                    "faces": "name = the axis of the MPU board that points up",
                    "sensors": {name: dict(entry, identity=None) for name, entry in sensors.items()}, "poses": {}}
        write_json(Path(folder) / "calibration.json", progress)
        return progress

    def save(self):
        write_json(self.folder / "calibration.json", self.progress)

    def accepted(self, name):
        return bool(self.progress["poses"].get(name, {}).get("accepted"))

    # ---- one pose
    def _axes(self, reader):
        return self.progress["sensors"][reader.name]["axes"]

    def _window(self, reader, seconds):
        """(mean g, quiet?) of the last ``seconds`` of a reader, or None while there is too little data."""
        rows, d = reader.recent, reader.description
        if reader.state != "up" or not rows:
            return None
        rows = [r for r in rows if rows[-1][2] - r[2] <= seconds * 1e9]
        if len(rows) < 0.7 * seconds * d["nominal_rate_hz"] or self.clock() - rows[-1][2] > 0.3e9:
            return None
        at, params = reader.columns.index("ax"), Params()
        scale = d["acc_g_per_count"]
        acc = [mean_std([(r[at + i] >> d["count_shift"]) * scale for r in rows]) for i in range(3)]
        quiet = max(std for _, std in acc) <= params.acc_std
        if "gx" in reader.columns:
            at = reader.columns.index("gx")
            quiet = quiet and max(mean_std([r[at + i] * d["gyro_dps_per_count"] for r in rows])[1]
                                  for i in range(3)) <= params.gyro_std
        return [mean for mean, _ in acc], quiet

    def _settle(self):
        """Wait until the MPU is quiet. Returns a reason if it does not become so."""
        start, seen = self.clock(), False
        while self.clock() - start < SETTLE_MAX_S * 1e9:
            self.wait(0.25)
            window = self._window(self.mpu, QUIET_S)
            seen = seen or window is not None
            if window and window[1] and self.clock() - start >= SETTLE_MIN_S * 1e9:
                return None
        return (f"{SETTLE_MAX_S:.0f} s içinde sakinleşmedi (titreşim, oynayan kablo ya da elde tutma)" if seen else
                f"MPU verisi gelmiyor: {self.mpu.error or 'veri kesik'}")

    def _check_means(self, but):
        """Mean accelerations of the accepted tilted poses."""
        out = []
        for name, pose in self.progress["poses"].items():
            if name in CHECKS and name != but and pose.get("accepted"):
                out.append(pose["attempts"][-1]["quality"]["mpu"]["mean_g"] if pose["attempts"][-1]["accepted"] else
                           next(a for a in pose["attempts"] if a["folder"] == pose["accepted"])["quality"]["mpu"]["mean_g"])
        return out

    def record(self, name):
        """One attempt: record HOLD_S, check it from the files, save the outcome. Returns the reasons against it."""
        pose = self.progress["poses"].setdefault(name, {"accepted": None, "attempts": []})
        stem = FOLDER_NAMES[name[0]] + name[1] if name in FACES else name.replace("-", "_")
        number = len(pose["attempts"]) + 1
        while (self.folder / f"{stem}_{number}").exists():      # an attempt cut off by a power loss stays as it is
            number += 1
        folder = self.folder / f"{stem}_{number}"
        folder.mkdir()
        recording = Recording(folder, self.readers, {r.name: self.progress["sensors"][r.name]["id"] for r in self.readers},
                              {"pose": name, "calibration": self.folder.name}, self.progress["synthetic"], self.clock,
                              self.threaded)
        try:
            self.wait(HOLD_S)
        except BaseException:
            recording.finish("interrupted", complete=False)
            raise
        recording.finish("pose finished")
        reasons, quality, notes = self._judge(name, folder)
        reasons += [f"dosyaya yazılamadı: {e}" for e in recording.errors]
        pose["attempts"].append({"folder": folder.name, "accepted": not reasons, "reasons": reasons, "notes": notes,
                                 "quality": quality})
        if not reasons:
            pose["accepted"] = folder.name
        self.save()
        return reasons

    def _judge(self, name, folder):
        _, sensors, _ = raw_recording.load(folder)
        reasons, quality, notes = [], {}, []
        for reader in self.readers:
            data, entry = sensors.get(reader.name), self.progress["sensors"][reader.name]
            face = accel_profile.sensor_face(name, entry["axes"]) if name in FACES else None
            found, quality[reader.name] = evaluate(data, face, self._check_means(name) if reader is self.mpu else ())
            if data is not None:
                identity = accel_profile.identity(data.description, entry["id"])
                if entry["identity"] is None:
                    if not found:
                        entry["identity"] = identity
                else:
                    found += accel_profile.mismatches({"sensor": entry["identity"]}, data.description, entry["id"])
            if reader is self.mpu:
                reasons = found
            else:                               # a second sensor never costs an MPU pose
                notes += [f"{entry['id']} (LIS) bu pozda kullanılamaz: {r}" for r in found]
        return reasons, quality, notes

    # ---- dialogue
    def _question(self, text):
        answer = self.ask(text).strip().lower()
        if answer in ("q", "c", "ç"):
            raise Stop
        return answer

    def pose(self, name, title):
        """Repeat one pose until it is accepted (True) or skipped (False)."""
        while True:
            self.say(f"\n{title}")
            if self._question("  Hazır olunca ENTER (a = atla, q = kaydedip çık): ") == "a":
                self.say("  Atlandı.")
                return False
            self.say("  Elini çek, sakinleşmesi bekleniyor...")
            reason = self._settle()
            if reason is None and name in FACES:
                up, tilt = up_face(self._window(self.mpu, QUIET_S)[0])
                if up != name:                  # say so at once, not after another 5 s
                    reason = f"şu anda {up} yukarıda görünüyor, {name} bekleniyor. Kartı çevir"
            if reason is not None:
                self.say(f"  KAYIT BAŞLAMADI: {reason}.")
                continue
            self.say(f"  Kayıt: {HOLD_S:.0f} s, dokunma...")
            reasons = self.record(name)
            attempt = self.progress["poses"][name]["attempts"][-1]
            for note in attempt["notes"]:
                self.say(f"  Not: {note}.")
            if not reasons:
                q = attempt["quality"]["mpu"]
                self.say(f"  KABUL: {q['samples']} örnek, {q['rate_hz']:.1f} Hz, ivme std {max(q['std_g']) * 1e3:.1f} mg, "
                         f"en uzun boşluk {q['max_gap_ms']:.0f} ms, eğim {q['raw_tilt_deg']:.1f}°.")
                return True
            self.say("  REDDEDİLDİ: " + "; ".join(reasons) + ". Ham kayıt saklandı, poz tekrar alınacak.")

    def run(self, redo=()):
        """All poses that are still missing. Returns True if the six faces (--only-checks: the tilted ones) are there."""
        names = CHECKS if self.progress.get("only_checks") else FACES + CHECKS
        try:
            for name in redo:                   # the earlier recording stays until a new one is accepted
                self._title(name, "YENİDEN")
            for i, name in enumerate(names, start=1):
                if not self.accepted(name) and name not in redo:
                    if name == CHECKS[0]:
                        self.say("\nŞimdi kalibrasyonda KULLANILMAYACAK eğik kontrol pozları. Sensörü "
                                 "kitap ya da kama ile sabit destekle, elde tutma. Açıyı ölçmek gerekmez.")
                    self._title(name, f"{i}/{len(names)}")
        except (Stop, EOFError, KeyboardInterrupt):
            self.say("\nOturum durduruldu; kabul edilen pozlar kayıtlı.")
        return self.summary()

    def _title(self, name, number):
        what = f"{name.upper()} YUKARI: MPU kartında yazan {name[1].upper()} okunun " \
               f"{'ucu' if name[0] == '+' else 'ucunun tersi'} tavanı göstersin" if name in FACES else \
               f"{name.upper()} (kontrol): {HINTS[name]}"
        return self.pose(name, f"[{number}] {what}.")

    def summary(self):
        missing = [f for f in FACES if not self.accepted(f)]
        checks = sum(self.accepted(c) for c in CHECKS)
        self.say(f"\nKlasör: {self.folder}")
        if self.progress.get("only_checks"):
            self.say(f"Eğik kontrol pozu: {checks} (en az {MIN_CHECK_POSES}).\nBir profili bunlarla sınamak için: "
                     f"python3 calibrate_faces.py --poses {self.folder} --verify PROFIL.json")
            return checks >= MIN_CHECK_POSES
        self.say(f"Altı yön: {6 - len(missing)}/6" + (f", eksik: {', '.join(missing)}" if missing else "")
                 + f". Eğik kontrol pozu: {checks} (en az {MIN_CHECK_POSES}).")
        if missing:
            self.say(f"Devam: python3 calibrate_record.py --resume {self.folder}")
            return False
        for reader in self.readers:
            try:
                profile = calibrate_faces.build_profile(self.folder, reader.name)
            except (OSError, ValueError, KeyError, RuntimeError) as error:
                self.say(f"{reader.name}: profil oluşturulamadı: {error}")
                if reader is self.mpu:
                    return False
                continue
            path, number = self.folder / f"profile_{reader.name}.json", 1
            while path.exists():
                number += 1
                path = self.folder / f"profile_{reader.name}_{number}.json"
            calibrate_faces.save_profile(profile, path)
            self.say(calibrate_faces.describe(profile))
            self.say(f"Profil: {path}. Kendiliğinden aktif OLMAZ; gyro-ivmeölçer eksen uyumsuzluğunu ÇÖZMEZ.")
        if checks < MIN_CHECK_POSES:
            self.say(f"Eğik pozlar için devam: python3 calibrate_record.py --resume {self.folder}")
        return True


def load_progress(folder):
    path = Path(folder) / "calibration.json"
    if not path.is_file():
        sys.exit(f"{folder}: calibration.json yok, kalibrasyon klasörü değil.")
    progress = json.loads(path.read_text(encoding="utf-8"))
    if progress.get("schema") != calibrate_faces.SCHEMA:
        sys.exit(f"{folder}: tanınmayan kalibrasyon kaydı.")
    return progress


def add_lis_arguments(parser):
    parser.add_argument("--lis-id", default="LIS-A", help="your label for this very LIS2DW12 board")
    parser.add_argument("--lis-bus", type=int, default=1)
    parser.add_argument("--lis-address", type=lambda v: int(v, 0), default=0x19, choices=(0x18, 0x19),
                        help="0x18 or 0x19, see record_sensors.py check")
    parser.add_argument("--lis-axes", default="+x,+y,+z", metavar="X,Y,Z",
                        help="which signed LIS axis points along the MPU's x, y, z, e.g. +y,-x,+z")


def label(text):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,30}", text):
        raise argparse.ArgumentTypeError("yalnız harf, rakam, - ve _ (en çok 31)")
    return text


def refuse_other_readers():
    others = i2c_guard.other_readers()
    if others:
        sys.exit("IMU başka bir programda açık; önce onu kapat:\n  " + "\n  ".join(others))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sensor-id", type=label, help="your label for this very MPU board, e.g. MPU-A")
    parser.add_argument("--resume", type=Path, metavar="FOLDER")
    parser.add_argument("--redo", action="append", default=[], choices=FACES + CHECKS, metavar="POSE",
                        help="with --resume: take this pose again, e.g. --redo=-x")
    parser.add_argument("--only-checks", action="store_true", help="new session with the tilted check poses only")
    parser.add_argument("--sensors", choices=("mpu", "mpu,lis"), default="mpu")
    parser.add_argument("--out", type=Path, default=HERE / "data" / "calibration")
    parser.add_argument("--synthetic", action="store_true", help="simulated sensors; everything is marked as synthetic")
    add_lis_arguments(parser)
    args = parser.parse_args(argv)
    if bool(args.sensor_id) == bool(args.resume):
        parser.error("give --sensor-id for a new session or --resume FOLDER")
    if args.only_checks and args.resume:
        parser.error("--only-checks is for a new session")
    if args.redo and not args.resume:
        parser.error("--redo needs --resume")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.resume:
        folder, progress = args.resume, load_progress(args.resume)
        if bool(progress["synthetic"]) != args.synthetic:
            sys.exit("Sentetik oturum yalnız --synthetic ile, gerçek oturum onsuz sürdürülür.")
    else:
        sensors = {"mpu": {"id": args.sensor_id, "axes": list(accel_profile.IDENTITY)}}
        if args.sensors == "mpu,lis":
            try:
                axes = list(accel_profile.parse_axes(args.lis_axes))
            except ValueError as error:
                sys.exit(str(error))
            sensors["lis"] = {"id": args.lis_id, "axes": axes, "bus": args.lis_bus, "address": args.lis_address}
        folder = new_folder(args.out, args.sensor_id + ("_kontrol" if args.only_checks else ""))
        progress = Session.create(folder, sensors, args.synthetic, args.only_checks)
    lis = progress["sensors"].get("lis")
    options = dict(wanted=tuple(progress["sensors"]), lis=lis and {"bus": lis["bus"], "address": lis["address"]})
    print(f"Kalibrasyon klasörü: {folder}")
    if args.synthetic:
        finished = rehearse(folder, progress, options, args.redo)
    else:
        refuse_other_readers()
        if os.name != "posix":
            sys.exit("Sensör bu bilgisayarda değil; Pi'de çalıştır ya da --synthetic ile prova yap.")
        readers = open_readers(**options)
        for reader in readers:
            reader.start()
        try:
            time.sleep(2.0)
            if readers[0].state != "up":
                sys.exit(f"MPU açılamadı: {readers[0].error}")
            for reader in readers[1:]:
                if reader.state != "up":
                    print(f"Uyarı: LIS açılamadı, yalnız MPU ile sürüyor: {reader.error}")
            finished = Session(folder, progress, readers).run(args.redo)
        finally:
            for reader in readers:
                reader.stop()
    sys.exit(0 if finished else 1)


def rehearse(folder, progress, options, redo):
    """The same session with simulated sensors that put themselves into the pose asked for."""
    from sim_sensors import FACE_UP, Rig
    print("SENTETİK PROVA: sensör yok, veriler benzetimdir.")
    poses = dict(FACE_UP, **dict(zip(CHECKS, ((0, 0.6, 0.8), (0, -0.6, 0.8), (0.6, 0, 0.8), (0.5, 0.5, -0.7)))))
    lis = progress["sensors"].get("lis")
    rig = Rig(lis["address"] if lis else 0x19, lis={"axes": lis["axes"]} if lis else False)
    readers = open_readers(clock=rig.clock, **options)
    session = Session(folder, progress, readers, clock=rig.clock, threaded=False,
                      wait=lambda seconds: rig.wait(seconds, readers))

    def pose(name, title, original=session.pose):
        rig.carrier.place(poses[name])
        return original(name, title)

    session.pose = pose
    undo = rig.install()
    try:
        rig.wait(1.0, readers)
        return session.run(redo)
    finally:
        for reader in readers:
            reader.stop()
        undo()


if __name__ == "__main__":
    main()
