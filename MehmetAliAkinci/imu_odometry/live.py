"""Run one IMU odometry test on the Raspberry Pi and save its raw data.

    python3 live.py straight 1
    python3 live.py straight 1 --algorithm yaw     # old yaw-only algorithm for the live display

Needs python3-smbus. See README.md (Turkish) for the test procedure.
"""
import argparse
import csv
from dataclasses import asdict
import math
import signal
import struct
import sys
import threading
import time

from odometry import ALGORITHMS, Params, Sample, create
from recording import COLUMNS, TESTS, calibration_warnings, make_truth, new_path, write_meta

DT = 0.01
MAX_FAILURES = 20        # consecutive failed I2C reads (0.2 s) before giving up


class MPU6050:
    BUS, ADDRESS = 1, 0x68

    def __init__(self):
        from smbus import SMBus      # python3-smbus; smbus2 0.5.0 crashes on this Pi
        self.bus = SMBus(self.BUS)   # no "with": smbus.SMBus does not support it
        self._write(0x6B, 0x01)      # wake up, clock from the gyro
        self._write(0x1A, 0x03)      # low-pass about 44 Hz
        self._write(0x1B, 0x00)      # gyro +-250 deg/s
        self._write(0x1C, 0x00)      # accelerometer +-2 g
        self.who_am_i = self.bus.read_byte_data(self.ADDRESS, 0x75)
        time.sleep(0.5)

    def _write(self, register, value):
        self.bus.write_byte_data(self.ADDRESS, register, value)

    def read(self):
        data = self.bus.read_i2c_block_data(self.ADDRESS, 0x3B, 14)
        ax, ay, az, _, gx, gy, gz = struct.unpack(">7h", bytes(data))
        return ax / 16384, ay / 16384, az / 16384, gx / 131, gy / 131, gz / 131

    def close(self):
        self.bus.close()


def stream(imu, stop, stats):
    """Yield samples at 100 Hz until `stop` is set."""
    start = due = time.monotonic()
    failures = 0
    while not stop.is_set():
        # Rounded here, so that the odometry sees exactly what the CSV stores.
        t = round(time.monotonic() - start, 6)
        try:
            reading = imu.read()
        except OSError as error:
            stats["i2c_errors"] += 1
            failures += 1
            if failures == MAX_FAILURES:
                raise RuntimeError(f"IMU okunamıyor: {error}") from error
        else:
            failures = 0
            yield Sample(t, *reading)
        due += DT
        delay = due - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        else:
            due = time.monotonic()   # late: carry on from here instead of catching up


def record(imu, path, calibration_s, duration, stats, params=Params()):
    """Calibrate, run and write the CSV. Returns (odometry, last state); None if not reached."""
    stop = threading.Event()
    calibration, odometry, state = [], None, None
    # "x": never overwrite an earlier recording (the Pi has no battery-backed clock).
    with open(path, "x", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        # A flag instead of KeyboardInterrupt, so no sample is half processed. SIGHUP: SSH lost.
        names = [n for n in ("SIGINT", "SIGTERM", "SIGHUP") if hasattr(signal, n)]
        previous = {n: signal.signal(getattr(signal, n), lambda *_: stop.set()) for n in names}
        try:
            print(f"Kalibrasyon: {calibration_s:g} s, dokunma...", flush=True)
            for s in stream(imu, stop, stats):
                if s.t < calibration_s:
                    calibration.append(s)
                    writer.writerow(("cal", *s))
                    continue
                if odometry is None:
                    odometry = create(calibration, params)
                    for warning in calibration_warnings(odometry.calibration):
                        print("UYARI:", warning)
                    start, shown = s.t, s.t
                    print("BAŞLA." + (f" {duration:g} s sürecek." if duration else " Bitince Ctrl+C."), flush=True)
                writer.writerow(("run", *s))
                state = odometry.update(s)
                if s.t - shown >= 0.5:
                    shown = s.t
                    print("%5.1f s | x %6.2f  y %6.2f m | hız %5.2f m/s | yaw %7.1f | eğim %+5.1f %+5.1f | %s" % (
                        s.t - start, state.x, state.y, math.hypot(state.vx, state.vy), state.yaw,
                        state.roll, state.pitch, "DURUYOR" if state.still else "hareket"), flush=True)
                if duration and s.t - start >= duration:
                    break
        except (RuntimeError, ValueError, OSError) as error:   # IMU, calibration, terminal or disk
            stats["error"] = str(error)
        finally:
            for n, handler in previous.items():
                signal.signal(getattr(signal, n), handler)
    return odometry, state


def ask_truth(nominal):
    """Ask for the measured end pose. Enter keeps the nominal value, marked as not measured."""
    values, measured = list(nominal or (None, None, None)), []
    print("\nBitiş konumu: IMU'nun başlangıç işaretine göre (Enter = köşeli parantezdeki değer).")
    questions = (("x_m", "x, ileri (+), metre"), ("y_m", "y, sola (+), metre"), ("yaw_deg", "yaw, sola (+), derece"))
    try:
        for i, (name, question) in enumerate(questions):
            while True:
                default = "bilinmiyor" if values[i] is None else f"{values[i]:g}"
                answer = input(f"  {question} [{default}]: ").strip().replace(",", ".")
                if not answer:
                    break
                try:
                    value = float(answer)
                except ValueError:
                    value = math.nan
                if math.isfinite(value):
                    values[i] = value
                    measured.append(name)
                    break
                print("  Sayı gir, örneğin 0.98")
    except (EOFError, KeyboardInterrupt):
        print()
    return None if None in values else make_truth(values, measured)


def main(argv=None, imu=None):
    parser = argparse.ArgumentParser(description="IMU odometri testi: kalibrasyon, kayıt, ölçülen gerçek konum.")
    parser.add_argument("test", help="static, straight, lturn, rotate360 veya başka bir ad")
    parser.add_argument("run", type=int, help="tekrar numarası (1, 2, 3)")
    parser.add_argument("--duration", type=float, help="süre, s (static: 60; diğerleri Ctrl+C ile biter)")
    parser.add_argument("--calibration", type=float, default=5.0, help="kalibrasyon süresi, s")
    parser.add_argument("--truth", type=float, nargs=3, metavar=("X", "Y", "YAW"), help="ölçülen bitiş: m m derece")
    parser.add_argument("--note", default="", help="serbest not")
    parser.add_argument("--algorithm", choices=ALGORITHMS, default=Params().algorithm,
                        help="canlı ekrandaki hesap: tilt (yeni, varsayılan) veya yaw (eski); ham veri aynı kaydedilir")
    parser.add_argument("--out", default="data", help="kayıt klasörü")
    args = parser.parse_args(argv)
    if not args.test.replace("_", "").replace("-", "").isalnum():
        parser.error("test adında yalnız harf, rakam, - ve _ kullan")

    nominal, default_duration = TESTS.get(args.test, (None, None))
    if imu is None:
        try:
            imu = MPU6050()
        except ImportError:
            sys.exit("smbus yok: sudo apt install python3-smbus")
        except OSError as error:
            sys.exit(f"MPU6050 açılamadı (bus 1, 0x68): {error}")

    path = new_path(args.out, args.test, args.run)
    stats = {"i2c_errors": 0}
    started = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    try:
        odometry, state = record(imu, path, args.calibration, args.duration or default_duration, stats,
                                 Params(algorithm=args.algorithm))
    finally:
        imu.close()

    meta = {
        "test": args.test, "run": args.run, "started": started, "note": args.note,
        "truth": make_truth(args.truth or nominal, ("x_m", "y_m", "yaw_deg") if args.truth else ()),
        "sensor": {"model": "MPU6050", "bus": MPU6050.BUS, "address": hex(MPU6050.ADDRESS),
                   "who_am_i": hex(imu.who_am_i)},
        **stats,
    }
    if state is not None:
        meta["calibration_still"] = odometry.calibration.still
        meta["live"] = {"params": asdict(odometry.params), "state": state._asdict()}
    write_meta(path, meta)       # before the questions, so nothing is lost if they are interrupted

    if "error" in stats:
        print("HATA:", stats["error"])
    if state is None:
        sys.exit(f"Kalibrasyon bitmeden durdu; kayıt kullanılamaz: {path}")
    if not args.truth:
        meta["truth"] = ask_truth(nominal)
        write_meta(path, meta)
    print(f"\nKaydedildi: {path}")
    print(f"Tahmin: x {state.x:.3f} m, y {state.y:.3f} m, yaw {state.yaw:.1f} derece")
    truth = meta["truth"]
    if truth:
        print(f"Konum hatası {math.hypot(state.x - truth['x_m'], state.y - truth['y_m']):.3f} m, "
              f"yaw hatası {state.yaw - truth['yaw_deg']:+.1f} derece")


if __name__ == "__main__":
    main()
