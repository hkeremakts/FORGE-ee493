"""Hardware check of the sensor (Stage B). Writes registers; saves a JSON report, not a dataset.

    python -m acquisition.hw_check [--seconds 5]

1. identity: WHO_AM_I, initial registers, factory fingerprint;
2. configuration: device reset, register plan, read-back of every register, gyro user offsets zero;
3. FIFO capacity and overflow: the FIFO is filled without reading for 1.5x its capacity; the byte count it
   stops at is the real FIFO size and INT_STATUS must show FIFO_OFLOW;
4. live data: N seconds through the same FifoReader as the recorder: rate, overflows, I2C errors, means,
   accelerometer norm, gyro mean and spread, temperature.
Report: results/hardware_checks/hw_check_<YYYYMMDD_HHMMSS>.json
"""
import argparse
import json
import math
import sys
import time

from acquisition import config as configuration, system_info
from acquisition.events import EventLog
from acquisition.fifo_reader import FifoReader
from acquisition.sensor_lock import SensorLock, other_readers
from acquisition.timestamp_manager import TimestampManager
from drivers import mpu6050 as reg

ROOT = system_info.ROOT


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seconds", type=float, default=5.0)
    p.add_argument("--config", default=str(configuration.DEFAULT_CONFIG))
    p.add_argument("--simulate", action="store_true")
    args = p.parse_args(argv)
    cfg = configuration.load(args.config)
    settings = configuration.settings(cfg)
    bus_n, address = int(cfg["sensor"]["bus"]), int(cfg["sensor"]["address"])
    report = {"tool": "acquisition.hw_check", "utc": system_info.utc_now().isoformat(timespec="seconds"),
              "host": system_info.host_info(bus_n), "checks": {}}
    lock = None
    if args.simulate:
        from drivers.simulated_mpu import SimulatedMPU
        bus = SimulatedMPU()
    else:
        others = other_readers()
        if others:
            print("other IMU programs are running: " + "; ".join(others))
            return 1
        lock = SensorLock(bus_n, address, label="acquisition.hw_check")
        bus = reg.open_smbus(bus_n)
    ok = True
    try:
        driver = reg.MPUDriver(bus, address)
        initial = driver.initial_state()
        model = driver.identify(initial["WHO_AM_I"])
        report["checks"]["identity"] = {"who_am_i": f"{initial['WHO_AM_I']:#04x}", "model": model.name,
                                        "initial_registers": {k: f"{v:#04x}" for k, v in initial.items()},
                                        "fingerprint": driver.fingerprint()}
        print(f"WHO_AM_I {initial['WHO_AM_I']:#04x} -> {model.name}; initial registers "
              + ", ".join(f"{k}={v:#04x}" for k, v in initial.items() if k != "WHO_AM_I"))

        result = driver.configure(settings, model)
        report["checks"]["readback"] = {"written": {k: f"{v:#04x}" for k, v in result.written.items()},
                                        "readback": {k: f"{v:#04x}" for k, v in result.readback.items()},
                                        "gyro_user_offsets": bytes(result.gyro_user_offsets).hex(),
                                        "mismatches": result.mismatches, "pass": not result.mismatches}
        print("read-back: " + ("PASS " if not result.mismatches else "FAIL ")
              + ", ".join(f"{k}={v:#04x}" for k, v in result.readback.items())
              + (f"; mismatches: {result.mismatches}" if result.mismatches else ""))
        ok &= not result.mismatches

        # FIFO capacity / overflow
        driver.start_fifo()
        fill_s = 1.5 * model.fifo_bytes / reg.PACKET_BYTES / settings.sample_rate_hz
        driver.read(reg.INT_STATUS)
        time.sleep(fill_s)
        status = driver.int_status()
        count = driver.fifo_count()
        streaming = driver.verify_streaming()
        cap_ok = count == model.fifo_bytes and bool(status & reg.INT_FIFO_OFLOW)
        report["checks"]["fifo_capacity"] = {"waited_s": round(fill_s, 3), "fifo_count_bytes": count,
                                             "expected_capacity_bytes": model.fifo_bytes,
                                             "int_status": f"{status:#04x}",
                                             "overflow_flag": bool(status & reg.INT_FIFO_OFLOW),
                                             "streaming_register_mismatches": streaming, "pass": cap_ok}
        print(f"FIFO capacity: count {count} B after {fill_s:.2f} s (expected {model.fifo_bytes}), INT_STATUS "
              f"{status:#04x} overflow flag {bool(status & reg.INT_FIFO_OFLOW)} -> {'PASS' if cap_ok else 'FAIL'}")
        ok &= cap_ok
        driver.reset_fifo()                       # reads INT_STATUS once at its end
        after = driver.int_status(), driver.fifo_count()
        cleared = not after[0] & reg.INT_FIFO_OFLOW and after[1] < model.fifo_bytes
        report["checks"]["fifo_capacity"]["after_reset"] = {"int_status": f"{after[0]:#04x}", "fifo_count": after[1],
                                                            "overflow_cleared": cleared}
        print(f"after FIFO reset: INT_STATUS {after[0]:#04x}, count {after[1]} B -> overflow cleared: {cleared}")
        ok &= cleared

        # live data
        tsm = TimestampManager(settings.period_ns)
        events = EventLog(None)
        reader = FifoReader(driver, settings, tsm, events)
        reader.start()
        t0 = time.monotonic()
        rows = []
        while time.monotonic() - t0 < args.seconds:
            rows += reader.poll()
            time.sleep(cfg["fifo"]["poll_interval_ms"] / 1000)
        span = time.monotonic() - t0
        reader.stop()
        s = reader.stats
        n = len(rows)
        acc = reg.ACCEL_LSB_PER_G[settings.accel_afs_sel]
        gyr = reg.GYRO_LSB_PER_DPS[settings.gyro_fs_sel]
        mean = [sum(r[3 + i] for r in rows) / n for i in range(7)] if n else [0] * 7
        std = [math.sqrt(sum((r[3 + i] - mean[i]) ** 2 for r in rows) / max(1, n - 1)) for i in range(7)] if n else []
        a_g = [mean[i] / acc for i in range(3)]
        norm_m_s2 = math.sqrt(sum(x * x for x in a_g)) * 9.80665
        g_dps = [mean[4 + i] / gyr for i in range(3)]
        g_std = [std[4 + i] / gyr for i in range(3)] if n else []
        temp_c = model.temperature_c(mean[3])
        rate = n / span
        live_ok = abs(rate / settings.sample_rate_hz - 1) < 0.03 and not s.overflows and not s.i2c_error_total
        report["checks"]["live"] = {
            "seconds": round(span, 3), "samples": n, "rate_hz": rate, "reader": s.as_dict(model.fifo_bytes),
            "mean_accel_g": a_g, "accel_norm_m_s2": norm_m_s2, "std_accel_mg": [std[i] / acc * 1000 for i in range(3)],
            "mean_gyro_dps": g_dps, "std_gyro_dps": g_std, "temperature_c": temp_c,
            "first_rows": [list(r) for r in rows[:5]], "pass": live_ok}
        print(f"live: {n} samples in {span:.2f} s = {rate:.2f} Hz, overflows {s.overflows}, I2C errors "
              f"{s.i2c_error_total}, FIFO max {s.fifo_max_bytes}/{model.fifo_bytes} B -> {'PASS' if live_ok else 'FAIL'}")
        print(f"  accel mean ({a_g[0]:+.4f}, {a_g[1]:+.4f}, {a_g[2]:+.4f}) g, |a| = {norm_m_s2:.4f} m/s^2; gyro mean "
              f"({g_dps[0]:+.3f}, {g_dps[1]:+.3f}, {g_dps[2]:+.3f}) deg/s, std "
              + ", ".join(f"{x:.4f}" for x in g_std) + f" deg/s; temperature {temp_c:.2f} C")
        for r in rows[:3]:
            print("  row", r)
        ok &= live_ok
    finally:
        try:
            bus.close()
        except Exception:
            pass
        if lock:
            lock.release()
    report["pass"] = bool(ok)
    out = ROOT / "results" / "hardware_checks"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"hw_check_{time.strftime('%Y%m%d_%H%M%S')}{'_sim' if args.simulate else ''}.json"
    path.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    print(("HARDWARE CHECK PASS" if ok else "HARDWARE CHECK FAIL") + f"; report {path}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
