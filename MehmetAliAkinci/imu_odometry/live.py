"""Run one IMU odometry test on the Raspberry Pi and save its raw data.

    python3 live.py straight 1
    python3 live.py straight 1 --algorithm yaw     # old yaw-only algorithm for the live display (default tilt)
    python3 live.py straight 1 --accel-dlpf off    # leave the MPU6500 accelerometer filter at reset
    python3 live.py straight 1 --stop-correction rewind   # another stop correction (default both); off: causal only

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

from i2c_guard import Claim
from odometry import ALGORITHMS, STOP_CORRECTIONS, Params, Sample, create
from recording import (COLUMNS, SENSOR_NAMES, TESTS, calibration_warnings, make_truth, new_path, sensor_name,
                       write_meta)

DT = 0.01
MAX_FAILURES = 20        # consecutive failed I2C reads (0.2 s) before giving up


# Registers (decimal 26-29, 107, 117).
CONFIG, GYRO_CONFIG, ACCEL_CONFIG, ACCEL_CONFIG2 = 0x1A, 0x1B, 0x1C, 0x1D
PWR_MGMT_1, WHO_AM_I = 0x6B, 0x75
REGISTER_NAMES = {CONFIG: "CONFIG", GYRO_CONFIG: "GYRO_CONFIG", ACCEL_CONFIG: "ACCEL_CONFIG",
                  ACCEL_CONFIG2: "ACCEL_CONFIG2"}
# Bit values, MPU-9255 Register Map and Descriptions, RM-000008 rev 1.0, sec. 4.8 "Register 29 -
# Accelerometer Configuration 2" (pages 14-15): [7:4] reserved, [3] accel_fchoice_b, [2:0]
# A_DLPFCFG; reset value 0x00. Table "Accelerometer Data Rates and Bandwidths (Normal Mode)",
# ACCEL_FCHOICE = 1 (accel_fchoice_b = 0):
#   A_DLPF_CFG   0     1     2     3      4      5      6      7
#   bandwidth    460   184   92    41     20     10     5      460   Hz (3 dB)
#   delay        1.94  5.80  7.80  11.80  19.80  35.70  66.96  1.94  ms, rate 1 kHz
# ACCEL_FCHOICE = 0 bypasses the filter: 1.13 kHz bandwidth, 4 kHz rate.
# The MPU-6500 Product Specification, PS-MPU-6500A-01 rev 1.3, sec. 5.1 (page 27), confirms the
# register: "In ACCEL_CONFIG 2 (0x1D) set ACCEL_FCHOICE_B = 0 and A_DLPFCFG[2:0]=1(b001)" for
# 184 Hz. The MPU-6500 register map itself (RM-MPU-6500A-00 rev 2.1) could not be downloaded on
# 2026-12-09 (TDK server errors). Same source, sec. 4.5-4.7: CONFIG [2:0] DLPF_CFG = 3 with
# GYRO_CONFIG [1:0] FCHOICE_B = 00 gives the gyro 41 Hz, 5.9 ms, 1 kHz; GYRO_CONFIG [4:3] = 00 is
# +-250 deg/s; ACCEL_CONFIG [4:3] = 00 is +-2 g.
#
# An MPU6050 is never written at 0x1D. Its CONFIG register filters both sensors (MPU-6000/6050
# register map; not re-checked on 2026-12-09), so 0x1D has no use there.
#
# Sensors with the separate accelerometer filter register ACCEL_CONFIG2 (0x1D): MPU6500, MPU9255.
ACCEL_CONFIG2_SENSORS = (0x70, 0x73)
# Accelerometer offset registers, which the sensor loads from its factory memory: XA_OFFSET_H/L 0x77-0x78,
# YA 0x7A-0x7B, ZA 0x7D-0x7E (MPU-9250 register map, sec. 4.39; the Linux driver inv_mpu6050 uses the same start
# 0x77 for the MPU6500). Only read here, to tell two sensors of the same model apart; WHO_AM_I cannot do that.
FACTORY_OFFSETS = (0x77, 0x78, 0x7A, 0x7B, 0x7D, 0x7E)
DEFAULT_ACCEL_DLPF = 3      # 41 Hz, near the 41 Hz of the gyro, below the 50 Hz Nyquist limit of 100 Hz polling


def accel_dlpf(text):
    """Command-line value: A_DLPF_CFG 0-7, or "off" to leave ACCEL_CONFIG2 unwritten."""
    if text == "off":
        return None
    if text not in tuple("01234567"):
        raise argparse.ArgumentTypeError("0-7 veya off olmalı")
    return int(text)


class MPU:
    """MPU6050 or MPU6500-type sensor on I2C. The model is told by WHO_AM_I."""
    BUS, ADDRESS = 1, 0x68

    def __init__(self, accel_filter=DEFAULT_ACCEL_DLPF, accel_range_g=2):
        if accel_range_g not in (2, 4):
            raise ValueError("accel_range_g must be 2 or 4")
        self.range_g = int(accel_range_g)
        self.accel_lsb_per_g = 32768 // self.range_g
        from smbus import SMBus      # python3-smbus; smbus2 0.5.0 crashes on this Pi
        self.claim = Claim(self.BUS, self.ADDRESS)     # before any write: one program per sensor
        self.bus = None
        try:
            self.bus = SMBus(self.BUS)   # no "with": smbus.SMBus does not support it
            self._configure(accel_filter)
        except BaseException:
            self.close()
            raise

    def _configure(self, accel_filter):
        self._write(PWR_MGMT_1, 0x01)   # wake up, clock from the gyro
        self.who_am_i = self.bus.read_byte_data(self.ADDRESS, WHO_AM_I)
        self.name = sensor_name(self.who_am_i)
        self.accel_filter = accel_filter
        self.written = {
            CONFIG: 0x03,           # DLPF_CFG = 3: gyro 41 Hz on MPU6500; both sensors on MPU6050
            GYRO_CONFIG: 0x00,      # +-250 deg/s, FCHOICE_B = 00 (filter on)
            ACCEL_CONFIG: 0x08 if self.range_g == 4 else 0x00,  # ACCEL_FS_SEL bits 4:3
        }
        self.warnings = []
        if self.who_am_i not in SENSOR_NAMES:
            self.warnings.append(f"bilinmeyen sensör (WHO_AM_I {self.who_am_i:#04x}); ivmeölçer süzgeci (0x1D) yazılmadı")
        elif accel_filter is not None and self.who_am_i in ACCEL_CONFIG2_SENSORS:
            self.written[ACCEL_CONFIG2] = accel_filter     # bit 3 ACCEL_FCHOICE_B = 0, bits 7:4 = 0
        for register, value in self.written.items():
            self._write(register, value)
        self.readback = {register: self.bus.read_byte_data(self.ADDRESS, register) for register in REGISTER_NAMES}
        if (self.readback[ACCEL_CONFIG] & 0x18) != self.written[ACCEL_CONFIG]:
            raise OSError(f"ACCEL_CONFIG range mismatch: expected +/-{self.range_g} g, "
                          f"read {self.readback[ACCEL_CONFIG]:#04x}")
        for register, value in self.written.items():
            if self.readback[register] != value:
                self.warnings.append(f"{REGISTER_NAMES[register]} yazılan {value:#04x}, okunan "
                                     f"{self.readback[register]:#04x}")
        self.factory_offsets = self._factory_offsets()
        time.sleep(0.5)

    def _factory_offsets(self):
        """The factory offset registers as hex text, or None if they cannot tell sensors apart."""
        if self.who_am_i not in ACCEL_CONFIG2_SENSORS:
            return None
        try:
            values = [self.bus.read_byte_data(self.ADDRESS, register) for register in FACTORY_OFFSETS]
        except OSError:
            return None
        return bytes(values).hex() if any(values) else None

    def _write(self, register, value):
        self.bus.write_byte_data(self.ADDRESS, register, value)

    def description(self):
        """Sensor part of the recording JSON."""
        def registers(values):
            return {REGISTER_NAMES[r]: f"{v:#04x}" for r, v in values.items()}

        return {
            "model": self.name, "who_am_i": f"{self.who_am_i:#04x}", "bus": self.BUS, "address": hex(self.ADDRESS),
            "accel_dlpf": "off" if self.accel_filter is None else self.accel_filter,
            "range_g": self.range_g, "accel_lsb_per_g": self.accel_lsb_per_g,
            "written": registers(self.written), "readback": registers(self.readback),
            "setup_warnings": self.warnings, "factory_offsets": self.factory_offsets,
        }

    def read_counts(self):
        """The registers as they are: ax, ay, az, temperature, gx, gy, gz (signed 16 bit)."""
        return struct.unpack(">7h", bytes(self.bus.read_i2c_block_data(self.ADDRESS, 0x3B, 14)))

    def read(self):
        ax, ay, az, _, gx, gy, gz = self.read_counts()
        scale = self.accel_lsb_per_g
        return ax / scale, ay / scale, az / scale, gx / 131, gy / 131, gz / 131

    def close(self):
        if self.bus is not None:
            self.bus.close()
        self.claim.release()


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
                    if params.algorithm == "strapdown":
                        print("Deneysel strapdown: duruşta hız kendiliğinden sıfırlanmaz, konum sürüklenir.", flush=True)
                    for warning in calibration_warnings(odometry.calibration):
                        print("UYARI:", warning)
                    start, shown = s.t, s.t
                    print("BAŞLA." + (f" {duration:g} s sürecek." if duration else " Bitince Ctrl+C."), flush=True)
                writer.writerow(("run", *s))
                if duration and s.t - start >= duration:
                    stop.set()               # ends the stream after this sample
                if "estimator_fault" in stats:
                    continue                 # only the raw data goes on
                stops = len(odometry.stop.events)
                try:
                    state = odometry.update(s)
                except ValueError as error:  # strapdown: the result is void, the recording is not
                    stats["estimator_fault"] = {"t": s.t, "text": str(error)}
                    print(f"{s.t - start:5.1f} s | KONUM HESABI DURDU: {error}. Ham kayıt sürüyor.", flush=True)
                    continue
                if len(odometry.stop.events) > stops:
                    event = odometry.stop.events[-1]
                    print("%5.1f s | DURDU: düzeltme %+.3f %+.3f m (sessiz aralık %.1f s'de başladı) | "
                          "düzeltilmiş x %6.2f  y %6.2f m, düzeltmesiz x %6.2f  y %6.2f m" % (
                              s.t - start, event["dx"], event["dy"], event["quiet_start"] - start,
                              state.cx, state.cy, state.x, state.y), flush=True)
                if s.t - shown >= 0.5:
                    shown = s.t
                    corrected = "" if params.stop_correction == "off" else " (düz. %6.2f %6.2f)" % (state.cx, state.cy)
                    print("%5.1f s | x %6.2f  y %6.2f m%s | hız %5.2f m/s | yaw %7.1f | eğim %+5.1f %+5.1f | %s" % (
                        s.t - start, state.x, state.y, corrected, math.hypot(state.vx, state.vy), state.yaw,
                        state.roll, state.pitch, "DURUYOR" if state.still else "hareket"), flush=True)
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
    parser.add_argument("--accel-bias-g", type=float, nargs=3, default=(0., 0., 0.), metavar=("BX", "BY", "BZ"),
                        help="yalnız strapdown: ölçülmüş ivmeölçer sapması, g (calibrate_faces.py / calibrate_spin.py)")
    parser.add_argument("--accel-scale", type=float, nargs=3, default=(1., 1., 1.), metavar=("SX", "SY", "SZ"),
                        help="yalnız strapdown: ölçülmüş ivmeölçer ölçeği, g/g")
    parser.add_argument("--truth", type=float, nargs=3, metavar=("X", "Y", "YAW"), help="ölçülen bitiş: m m derece")
    parser.add_argument("--note", default="", help="serbest not")
    parser.add_argument("--algorithm", choices=ALGORITHMS, default=Params().algorithm,
                        help="canlı ekrandaki hesap: tilt (yeni, varsayılan) veya yaw (eski); ham veri aynı kaydedilir")
    parser.add_argument("--stop-correction", choices=STOP_CORRECTIONS, default=Params().stop_correction,
                        help="durma düzeltmesi (varsayılan %(default)s): off yok, rewind sessiz aralığın başına geri "
                             "sar, debias sabit artık ivmeyi çıkar, both ikisi. Düzeltmesiz konum da kaydedilir")
    parser.add_argument("--accel-dlpf", type=accel_dlpf, default=DEFAULT_ACCEL_DLPF, metavar="0-7|off",
                        help="MPU6500 ivmeölçer süzgeci A_DLPF_CFG (varsayılan 3: 41 Hz); off: yazma. "
                             "MPU6050'de 0x1D yazılmaz")
    parser.add_argument("--accel-range-g", type=int, choices=(2, 4), default=2)
    parser.add_argument("--out", default="data", help="kayıt klasörü")
    args = parser.parse_args(argv)
    if not args.test.replace("_", "").replace("-", "").isalnum():
        parser.error("test adında yalnız harf, rakam, - ve _ kullan")

    nominal, default_duration = TESTS.get(args.test, (None, None))
    if imu is None:
        try:
            imu = MPU(args.accel_dlpf, args.accel_range_g)
        except ImportError:
            sys.exit("smbus yok: sudo apt install python3-smbus")
        except OSError as error:
            sys.exit(f"IMU açılamadı (bus {MPU.BUS}, {MPU.ADDRESS:#04x}): {error}")
    sensor = imu.description()
    print(f"Sensör: {sensor['model']} (WHO_AM_I {sensor['who_am_i']}); yazmaçlar: "
          + ", ".join(f"{name} {value}" for name, value in sensor["readback"].items()))
    for warning in sensor["setup_warnings"]:
        print("UYARI:", warning)

    path = new_path(args.out, args.test, args.run)
    stats = {"i2c_errors": 0}
    started = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    try:
        odometry, state = record(imu, path, args.calibration, args.duration or default_duration, stats,
                                 Params(algorithm=args.algorithm, stop_correction=args.stop_correction,
                                        accel_bias_g=tuple(args.accel_bias_g), accel_scale=tuple(args.accel_scale)))
    finally:
        imu.close()

    meta = {
        "test": args.test, "run": args.run, "started": started, "note": args.note,
        "truth": make_truth(args.truth or nominal, ("x_m", "y_m", "yaw_deg") if args.truth else ()),
        "sensor": sensor,
        **stats,
    }
    if state is not None:
        meta["calibration_still"] = odometry.calibration.still
        # state: x, y causal, cx, cy with the stop correction; stops: every correction jump (t as in the CSV).
        meta["live"] = {"params": asdict(odometry.params), "state": state._asdict(), "stops": odometry.stop.events}
    write_meta(path, meta)       # before the questions, so nothing is lost if they are interrupted

    if "error" in stats:
        print("HATA:", stats["error"])
    if state is None:
        sys.exit(f"Kalibrasyon bitmeden durdu; kayıt kullanılamaz: {path}")
    if not args.truth:
        meta["truth"] = ask_truth(nominal)
        write_meta(path, meta)
    print(f"\nKaydedildi: {path}")
    if "estimator_fault" in stats:
        print(f"Konum hesabı kayıt bitmeden durdu ({stats['estimator_fault']['text']}); bitiş tahmini yok.")
        return
    print(f"Tahmin: x {state.x:.3f} m, y {state.y:.3f} m, yaw {state.yaw:.1f} derece")
    mode = odometry.params.stop_correction
    if mode != "off":
        print(f"Durma düzeltmeli ({mode}, {len(odometry.stop.events)} duruş): x {state.cx:.3f} m, y {state.cy:.3f} m")
    truth = meta["truth"]
    if truth:
        print(f"Konum hatası {math.hypot(state.x - truth['x_m'], state.y - truth['y_m']):.3f} m, "
              f"yaw hatası {state.yaw - truth['yaw_deg']:+.1f} derece")
        if mode != "off":
            print(f"Konum hatası, durma düzeltmeli: {math.hypot(state.cx - truth['x_m'], state.cy - truth['y_m']):.3f} m")


if __name__ == "__main__":
    main()
