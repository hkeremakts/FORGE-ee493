"""Checks before a recording. Read-only towards the sensor unless --live-test is given.

    python -m acquisition.preflight --duration-s 18000
    python -m acquisition.preflight --live-test 3        # also configure the sensor and read its FIFO for 3 s

Prints one line per check: PASS, WARN (recording possible, read it) or FAIL (do not record). Exit 0 when
nothing failed, 1 otherwise. Without --live-test no register is written, so the sensor's power-on state
(evidence for a cold start) is preserved.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import time

from acquisition import config as configuration, system_info
from acquisition.sensor_lock import SensorBusy, SensorLock, other_readers, probe
from drivers import mpu6050 as reg

ROOT = system_info.ROOT


class Results:
    def __init__(self):
        self.items = []

    def add(self, level, name, detail=""):
        self.items.append((level, name, detail))
        print(f"[{level}] {name}: {detail}" if detail else f"[{level}] {name}", flush=True)

    @property
    def failed(self):
        return any(level == "FAIL" for level, _, _ in self.items)


recorder_running = system_info.recorder_running


def interrupted_recordings(out_root):
    found = []
    base = Path(out_root)
    if not base.is_dir():
        return found
    running, data = recorder_running()
    active = data.get("dir") if running and data else None
    for meta in base.glob("*/*/metadata.json"):
        folder = meta.parent
        if not (folder / "summary.json").exists() and not system_info.same_path(folder, active):
            found.append(folder.name)
    return sorted(found)


def run(args):
    r = Results()
    r.add("PASS" if sys.version_info >= (3, 9) else "FAIL", "python", sys.version.split()[0] + f" ({sys.executable})")
    try:
        cfg = configuration.load(args.config)
        settings = configuration.settings(cfg)
        r.add("PASS", "config", f"{cfg['_path']}: {settings.sample_rate_hz:g} Hz, DLPF_CFG {settings.dlpf_cfg}, "
                                f"+-{reg.ACCEL_RANGE_G[settings.accel_afs_sel]} g, "
                                f"+-{reg.GYRO_RANGE_DPS[settings.gyro_fs_sel]} deg/s, FIFO accel+gyro+temp, "
                                "no software processing")
    except Exception as error:
        r.add("FAIL", "config", str(error))
        return r
    rec = cfg["recording"]
    bus, address = int(cfg["sensor"]["bus"]), int(cfg["sensor"]["address"])
    try:
        __import__("smbus")
        r.add("PASS", "python3-smbus", "importable")
    except ImportError:
        r.add("FAIL", "python3-smbus", "not importable: sudo apt install python3-smbus, then scripts/setup.sh")
    if args.need_tmux:
        r.add("PASS" if shutil.which("tmux") else "FAIL", "tmux", shutil.which("tmux") or "not installed")
    device = f"/dev/i2c-{bus}"
    if os.path.exists(device):
        r.add("PASS" if os.access(device, os.R_OK | os.W_OK) else "FAIL", "i2c device",
              device + ("" if os.access(device, os.R_OK | os.W_OK) else ": no permission (user not in group i2c?)"))
    else:
        r.add("FAIL", "i2c device", f"{device} missing (I2C not enabled?)")
        return r

    running, data = recorder_running()
    if running:
        r.add("FAIL", "recorder", f"already recording {data.get('experiment_id')} (pid {data.get('pid')}); "
                                  "scripts/status.sh / scripts/stop.sh")
        return r
    r.add("PASS", "recorder", "no recording running")
    free, holder = probe(bus, address)
    r.add("PASS" if free else "FAIL", "sensor lock", "free" if free else holder)
    others = other_readers()
    r.add("FAIL" if others else "PASS", "other IMU programs", "; ".join(others) if others else "none running")
    if not free or others:
        return r

    try:
        lock = SensorLock(bus, address, label="acquisition.preflight")
    except SensorBusy as busy:
        r.add("FAIL", "sensor lock", str(busy))
        return r
    smbus_bus = None
    try:
        smbus_bus = reg.open_smbus(bus)
        driver = reg.MPUDriver(smbus_bus, address)
        try:
            initial = driver.initial_state()
        except OSError as error:
            r.add("FAIL", "sensor", f"no answer at bus {bus} address {address:#04x}: {error}. Check wiring and power "
                                    "(i2cdetect -y 1 should show 68)")
            return r
        who = initial["WHO_AM_I"]
        accepted = cfg["sensor"]["accepted_who_am_i"]
        if who not in accepted or who not in reg.MODELS:
            r.add("FAIL", "WHO_AM_I", f"{who:#04x} not accepted ({', '.join(f'{k:#04x}' for k in accepted)})")
            return r
        model = driver.identify(who)
        expected = cfg["sensor"]["expected_model"]
        r.add("PASS" if model.name == expected else "WARN", "WHO_AM_I",
              f"{who:#04x} = {model.name}" + ("" if model.name == expected else
                                              f" (config expects {expected}; {model.name} constants will be used "
                                              "and recorded: FIFO "
                                              f"{model.fifo_bytes} B, {model.temp_formula})"))
        reset_like = all(v == (model.pwr_mgmt_1_reset if k == "PWR_MGMT_1" else 0)
                         for k, v in initial.items() if k != "WHO_AM_I")
        r.add("INFO", "sensor state", ("registers at power-on values: not configured since its last power-on"
                                       if reset_like else "configured earlier by a program (it has been running): "
                                                          "do not label the next recording cold")
              + " [" + ", ".join(f"{k}={v:#04x}" for k, v in initial.items() if k != "WHO_AM_I") + "]")
        if args.live_test:
            live_test(r, driver, settings, model, args.live_test)
    finally:
        if smbus_bus is not None:
            smbus_bus.close()
        lock.release()

    out_root = Path(rec["out_root"])
    out_root = out_root if out_root.is_absolute() else ROOT / out_root
    out_root.mkdir(parents=True, exist_ok=True)
    expected_bytes = args.duration_s * settings.sample_rate_hz * float(rec["bytes_per_row_estimate"])
    need = expected_bytes * float(rec["disk_safety_factor"]) + float(rec["min_free_bytes"])
    free_bytes = system_info.disk_free_bytes(out_root)
    r.add("PASS" if free_bytes >= need else "FAIL", "disk space",
          f"{free_bytes / 1e9:.1f} GB free; {args.duration_s / 3600:.2f} h needs about {expected_bytes / 1e6:.0f} MB "
          f"(required with margin {need / 1e9:.2f} GB)")
    clock = system_info.clock_status()
    r.add("PASS" if clock.get("ntp_synchronized") else "WARN", "clock",
          f"NTP synchronized: {clock.get('ntp_synchronized')}, time zone {clock.get('timezone')}; "
          "the experiment id and UTC times use this clock")
    thr = system_info.throttled()
    if thr is None:
        r.add("INFO", "power", "throttling flags not readable on this system")
    else:
        bad = bool(thr["under_voltage_now"] or thr["under_voltage_occurred"])
        r.add("WARN" if bad else "PASS", "power", f"under-voltage now {thr['under_voltage_now']}, since boot "
                                                  f"{thr['under_voltage_occurred']} ({thr['source']})")
    temp = system_info.cpu_temperature_c()
    r.add("INFO", "cpu temperature", f"{temp:.1f} C" if temp is not None else "not readable")
    i2c = system_info.i2c_bus_info(bus)
    r.add("INFO", "i2c bus clock", f"{i2c['clock_frequency_hz']} Hz" if i2c["clock_frequency_hz"] else "not readable")
    stale = interrupted_recordings(Path(rec["out_root"]) if Path(rec["out_root"]).is_absolute()
                                   else ROOT / rec["out_root"])
    if stale:
        r.add("WARN", "unclosed recordings", f"{len(stale)} folder(s) without summary.json (power cut?): "
              + ", ".join(stale[:5]) + " -- kept as they are; see README 'Hata durumunda'")
    return r


def live_test(r, driver, settings, model, seconds):
    """Configure and read the FIFO for a few seconds. Writes registers; data are not saved."""
    from acquisition.events import EventLog
    from acquisition.fifo_reader import FifoReader
    from acquisition.timestamp_manager import TimestampManager
    result = driver.configure(settings, model)
    r.add("FAIL" if result.mismatches else "PASS", "register read-back",
          "; ".join(result.mismatches) if result.mismatches else
          ", ".join(f"{k}={v:#04x}" for k, v in result.readback.items()))
    if result.mismatches:
        return
    tsm = TimestampManager(settings.period_ns)
    events = EventLog(None)
    reader = FifoReader(driver, settings, tsm, events)
    reader.start()
    t0 = time.monotonic()
    rows = []
    while time.monotonic() - t0 < seconds:
        rows += reader.poll()
        time.sleep(0.02)
    reader.stop()
    s = reader.stats
    n = len(rows)
    rate = n / seconds
    ok = abs(rate / settings.sample_rate_hz - 1) < 0.05 and not s.overflows and not s.i2c_error_total
    r.add("PASS" if ok else "FAIL", "live FIFO test", f"{n} samples in {seconds:g} s ({rate:.1f} Hz), overflows "
                                                    f"{s.overflows}, I2C errors {s.i2c_error_total}, FIFO max "
                                                    f"{s.fifo_max_bytes}/{model.fifo_bytes} B")
    if n:
        a = [sum(row[3 + i] for row in rows) / n / reg.ACCEL_LSB_PER_G[settings.accel_afs_sel] for i in range(3)]
        g = [sum(row[7 + i] for row in rows) / n / reg.GYRO_LSB_PER_DPS[settings.gyro_fs_sel] for i in range(3)]
        t = model.temperature_c(sum(row[6] for row in rows) / n)
        norm = sum(x * x for x in a) ** 0.5
        r.add("INFO", "live means", f"a = ({a[0]:+.4f}, {a[1]:+.4f}, {a[2]:+.4f}) g, |a| = {norm:.4f} g, "
                                    f"w = ({g[0]:+.3f}, {g[1]:+.3f}, {g[2]:+.3f}) deg/s, T = {t:.2f} C")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--duration-s", type=float, default=18000.0)
    p.add_argument("--config", default=str(configuration.DEFAULT_CONFIG))
    p.add_argument("--live-test", type=float, default=0.0, metavar="S", help="configure and read for S seconds")
    p.add_argument("--need-tmux", action="store_true")
    args = p.parse_args(argv)
    r = run(args)
    print("PREFLIGHT " + ("FAILED: do not record" if r.failed else "OK"), flush=True)
    return 1 if r.failed else 0


if __name__ == "__main__":
    sys.exit(main())
