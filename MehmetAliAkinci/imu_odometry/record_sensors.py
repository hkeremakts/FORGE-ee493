"""Raw recording of the MPU6500 and the LIS2DW12 on one clock, on the Pi. Standard library and python3-smbus only.

    python3 record_sensors.py check                                    what is connected, with which settings
    python3 record_sensors.py record titresim --seconds 60 --mpu-id MPU-A --lis-id LIS-A --lis-axes=+x,+y,+z
    python3 record_sensors.py record titresim --sensors mpu --seconds 60
    python3 record_sensors.py record deneme --seconds 30 --synthetic   simulated sensors, marked as synthetic

Nothing is computed or corrected and nothing goes to the position filters; compare_sensors.py reads the recording.
Each sensor has its own reader, identity, rate and file: if one is lost the other goes on and the hole stays a hole.
While recording, a line typed and ended with ENTER is stored as a marker; Ctrl+C ends the recording properly.
"""
import argparse
import math
import os
from pathlib import Path
import sys
import threading
import time

import accel_profile
from calibrate_record import add_lis_arguments, label, refuse_other_readers
import lis2dw12
from raw_recording import Recording, new_folder, open_readers

HERE = Path(__file__).resolve().parent
NAMES = {"mpu": "MPU", "lis": "LIS"}


def status(readers, rows_before, seconds):
    """One line: rate since the last call, state and faults of every sensor."""
    parts = []
    for reader in readers:
        rate = (reader.stats["rows"] - rows_before.get(reader.name, 0)) / seconds
        rows_before[reader.name] = reader.stats["rows"]
        if reader.state != "up":
            parts.append(f"{NAMES[reader.name]} YOK ({reader.error})")
            continue
        text = f"{NAMES[reader.name]} {rate:5.1f} Hz"
        for key, word in (("read_errors", "okuma hatası"), ("discontinuities", "kopma"), ("saturated", "doygun örnek"),
                          ("lost", "bağlantı kaybı")):
            if reader.stats[key]:
                text += f", {reader.stats[key]} {word}"
        parts.append(text)
    return " | ".join(parts)


def norm_g(reader):
    """Mean |a| in g of the last readings."""
    at, d = reader.columns.index("ax"), reader.description
    rows = reader.recent[-100:]
    return sum(math.sqrt(sum(((v >> d["count_shift"]) * d["acc_g_per_count"]) ** 2 for v in row[at:at + 3]))
               for row in rows) / len(rows)


def check(readers, lis_bus, wait=time.sleep, say=print, open_bus=None):
    """Identify both sensors and read them for two seconds. Returns True if the MPU works."""
    try:
        found = lis2dw12.probe(lis_bus, open_bus)
        for address, chip in found.items():
            say(f"I2C bus {lis_bus}, {address:#04x}: " + ("cevap yok" if chip is None else f"WHO_AM_I {chip:#04x}, " + (
                "LIS2DW12" if chip == lis2dw12.CHIP_ID else "LIS2DW12 DEĞİL")))
    except (OSError, ImportError) as error:
        say(f"I2C bus {lis_bus} açılamadı: {error}")
    wait(1.0)
    before = {r.name: r.stats["rows"] for r in readers}
    wait(2.0)
    for reader in readers:
        if reader.state != "up":
            say(f"{NAMES[reader.name]}: AÇILAMADI: {reader.error}")
            continue
        d, rate = reader.description, (reader.stats["rows"] - before[reader.name]) / 2
        registers = ", ".join(f"{k} {v}" for k, v in d["readback"].items())
        say(f"{NAMES[reader.name]}: {d['model']} (WHO_AM_I {d['who_am_i']}), bus {d['bus']}, {d['address']}, "
            f"±{d['range_g']} g, {rate:.0f} Hz, |a| {norm_g(reader) if reader.recent else float('nan'):.3f} g\n"
            f"     geri okunan ayarlar: {registers}")
    mpu = next(r for r in readers if r.name == "mpu")
    if any(r.state != "up" for r in readers if r.name == "lis"):
        say("LIS yok: MPU kalibrasyonu ve kaydı bundan etkilenmez.")
    return mpu.state == "up"


def read_markers(recording, stopping):
    """Lines typed in the terminal, as markers. Ends with the program."""
    for line in sys.stdin:
        if stopping.is_set():
            return
        recording.event("user", "marker", {"label": line.strip() or "işaret"})
        print(f"  işaret: {line.strip() or 'işaret'}", flush=True)


def record(args, sensors, labels, options):
    meta = {"note": args.note, "axes": {"lis": list(accel_profile.parse_axes(args.lis_axes))},
            "axes_meaning": "which signed LIS axis points along the MPU's x, y, z; declared by the user, not measured"}
    if args.synthetic:
        return record_synthetic(args, sensors, labels, options, meta)
    readers = open_readers(sensors, **options)
    for reader in readers:
        reader.start()
    recording, stopping = None, threading.Event()
    reason, complete = f"--seconds {args.seconds:g} reached", True
    try:
        time.sleep(2.0)
        if all(reader.state != "up" for reader in readers):
            sys.exit("Hiçbir sensör açılamadı: " + status(readers, {}, 1))
        recording = Recording(new_folder(args.out, args.name), readers, labels, meta)
        print(f"Kayıt: {recording.folder}\nİşaret için yazıp ENTER; bitirmek için Ctrl+C.", flush=True)
        if sys.stdin is not None and sys.stdin.isatty():
            threading.Thread(target=read_markers, args=(recording, stopping), daemon=True).start()
        end, before, last = time.monotonic() + args.seconds, {r.name: r.stats["rows"] for r in readers}, time.monotonic()
        while (left := end - time.monotonic()) > 0:
            time.sleep(min(2.0, left))
            now = time.monotonic()
            print(f"{max(0, end - now):5.0f} s kaldı | {status(readers, before, now - last)}", flush=True)
            last = now
    except KeyboardInterrupt:
        reason = "stopped with Ctrl+C"
    finally:
        stopping.set()
        if recording is not None:
            recording.finish(reason, complete)
        for reader in readers:
            reader.stop()
    return finished(recording)


def finished(recording):
    if recording is None:
        return 1
    for name, rows in recording.rows.items():
        print(f"{NAMES[name]}: {rows} örnek")
    for error in recording.errors:
        print(f"DOSYA HATASI: {error}")
    print(f"Kaydedildi: {recording.folder}")
    return 0 if recording.meta["complete"] and any(recording.rows.values()) else 1


def record_synthetic(args, sensors, labels, options, meta):
    """Rest, 40 % shaking, rest; both sensors on one simulated carrier."""
    from sim_sensors import Rig
    rig = Rig(args.lis_address, lis={"axes": args.lis_axes})
    readers = open_readers(sensors, rig.clock, **options)
    print("SENTETİK: sensör yok, veriler benzetimdir.")
    undo = rig.install()
    try:
        rig.wait(1.5, readers)
        recording = Recording(new_folder(args.out, args.name), readers, labels, meta, True, rig.clock, threaded=False)
        start, end = rig.now / 1e9 + 0.3 * args.seconds, rig.now / 1e9 + 0.7 * args.seconds

        def shake(t):
            if not start < t < end:
                return (0.0, 0.0, 0.0)
            w = 2 * math.pi * (t - start)
            return (0.15 * math.sin(1.3 * w) + 0.05 * math.sin(7.1 * w), 0.1 * math.sin(2.1 * w + 1) + 0.04 * math.sin(12.7 * w),
                    0.08 * math.sin(3.7 * w + 2) + 0.05 * math.sin(16.3 * w))

        rig.carrier.shake = shake
        rig.wait(args.seconds, readers)
        recording.finish(f"--seconds {args.seconds:g} reached")
        for reader in readers:
            reader.stop()
    finally:
        undo()
    return finished(recording)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("check", "record"))
    parser.add_argument("name", nargs="?", type=label, help="record: short name of the test")
    parser.add_argument("--seconds", type=float, default=60.0)
    parser.add_argument("--sensors", choices=("mpu,lis", "mpu", "lis"), default="mpu,lis")
    parser.add_argument("--mpu-id", type=label, default="MPU-A", help="your label for this very MPU board")
    parser.add_argument("--lis-range", type=int, choices=tuple(lis2dw12.FS_BITS), default=2, help="g")
    parser.add_argument("--lis-odr", type=float, choices=tuple(lis2dw12.ODR_BITS), default=200, help="Hz")
    parser.add_argument("--lis-bandwidth", type=int, choices=tuple(lis2dw12.BANDWIDTH), default=4,
                        help="cut-off = ODR / this (default 200 Hz / 4 = 50 Hz; the MPU6500 is set to 41 Hz)")
    parser.add_argument("--note", default="", help="how and where the sensors are mounted")
    parser.add_argument("--out", type=Path, default=HERE / "data" / "raw")
    parser.add_argument("--synthetic", action="store_true", help="simulated sensors; everything is marked as synthetic")
    add_lis_arguments(parser)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.command == "record" and not args.name:
        parser.error("record needs a name")
    if args.seconds <= 0:
        parser.error("--seconds must be positive")
    try:
        accel_profile.parse_axes(args.lis_axes)
    except ValueError as error:
        sys.exit(str(error))
    sensors = ("mpu", "lis") if args.command == "check" else tuple(args.sensors.split(","))
    odr = int(args.lis_odr) if args.lis_odr == int(args.lis_odr) else args.lis_odr
    options = {"lis": {"bus": args.lis_bus, "address": args.lis_address, "range_g": args.lis_range, "odr_hz": odr,
                       "bandwidth": args.lis_bandwidth}}
    if args.synthetic and args.command == "check":
        parser.error("check is for real sensors")
    if not args.synthetic:
        if os.name != "posix":
            sys.exit("Sensörler bu bilgisayarda değil; Pi'de çalıştır ya da record ... --synthetic ile prova yap.")
        refuse_other_readers()
    if args.command == "record":
        sys.exit(record(args, sensors, {"mpu": args.mpu_id, "lis": args.lis_id}, options))
    readers = open_readers(sensors, **options)
    for reader in readers:
        reader.start()
    try:
        sys.exit(0 if check(readers, args.lis_bus) else 1)
    finally:
        for reader in readers:
            reader.stop()


if __name__ == "__main__":
    main()
