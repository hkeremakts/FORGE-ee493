"""Record raw MPU6500 data on the Raspberry Pi (Imu_locations, part A).

    python3 record.py --label static_10min --duration 600 --note "robot on the floor, motors off"
    python3 record.py --label dlpf0 --duration 60 --gyro-dlpf 0 --accel-dlpf 0

Writes datasets/<YYYYmmdd_HHMMSS>_<label>/ (imu_raw.csv, events.csv, meta.json; format in dataset.py) next to this
file unless --out-root is given. Stops at --duration or on Ctrl+C / SIGTERM / SIGHUP; the files stay valid and
meta.json records how the run ended. Needs python3 and python3-smbus only.
"""
import argparse
import os
from pathlib import Path
import platform
import signal
import socket
import subprocess
import sys
import time

import dataset
import i2c_lock
import imu_driver

HERE = Path(__file__).resolve().parent
EVENTS_SHOWN = ("i2c_error", "i2c_recovered", "reopen_failed", "reopened", "register_changed", "reconfigured",
                "reconfigure_failed", "watchdog_read_failed")


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--label", required=True, help="folder name suffix, e.g. static_10min")
    parser.add_argument("--duration", type=float, default=0.0, help="seconds; 0 = until Ctrl+C")
    parser.add_argument("--gyro-dlpf", type=int, default=4, choices=range(8), help="CONFIG DLPF_CFG (default 4)")
    parser.add_argument("--accel-dlpf", type=int, default=4, choices=range(8),
                        help="ACCEL_CONFIG2 A_DLPF_CFG (default 4)")
    parser.add_argument("--rate-hz", type=float, default=100.0, help="polling rate (default 100)")
    parser.add_argument("--note", default="", help="free text stored in meta.json (conditions, position, ...)")
    parser.add_argument("--out-root", default=str(HERE / "datasets"))
    return parser.parse_args(argv)


def pi_status():
    """Best effort: vcgencmd get_throttled and the SoC temperature; None where unavailable."""
    status = {"throttled": None, "soc_temp_c": None}
    try:
        status["throttled"] = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True,
                                             timeout=2).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        status["soc_temp_c"] = int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000
    except (OSError, ValueError):
        pass
    return status


def dlpf_text(gyro, accel):
    g, a = imu_driver.GYRO_DLPF[gyro], imu_driver.ACCEL_DLPF[accel]
    return {"gyro": {"DLPF_CFG": gyro, "bandwidth_hz": g[0], "delay_ms": g[1], "internal_rate_hz": g[2]},
            "accel": {"A_DLPF_CFG": accel, "bandwidth_hz": a[0], "delay_ms": a[1], "internal_rate_hz": a[2]},
            "source": "datasheet tables, see imu_driver.py docstring (expected values, not measured)"}


def _handle_signals(handler):
    """Install handler for SIGINT/SIGTERM/SIGHUP; returns a function that restores the previous ones."""
    old = {}
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            number = getattr(signal, name)
            old[number] = signal.signal(number, handler)
    return lambda: [signal.signal(number, previous) for number, previous in old.items()]


def main(argv=None, open_bus=imu_driver.open_smbus, lock=lambda: i2c_lock.Claim(imu_driver.BUS, imu_driver.ADDRESS),
         others=i2c_lock.other_readers, clock=time.monotonic_ns, sleep=time.sleep, out=print):
    args = parse_args(argv)
    found = others()
    if found:
        out("Another program reads the IMU (stop it first):\n  " + "\n  ".join(found))
        return 2
    try:
        claim = lock()
    except i2c_lock.SensorBusy as error:
        out(f"IMU busy: {error}")
        return 2

    sampler = imu_driver.Sampler(open_bus, imu_driver.register_plan(args.gyro_dlpf, args.accel_dlpf),
                                 on_event=lambda *e: None,      # replaced once the dataset folder exists
                                 rate_hz=args.rate_hz, clock=clock, sleep=sleep)
    try:
        sampler.open()
    except (OSError, imu_driver.SensorError) as error:
        out(f"IMU set-up failed, nothing recorded: {type(error).__name__}: {error}")
        if claim is not None:
            claim.release()
        return 1

    def on_event(t_ns, kind, detail):
        writer.event(t_ns, kind, detail)
        if kind in EVENTS_SHOWN:
            out(f"  EVENT {kind} {detail}")

    sampler.on_event = on_event
    folder = dataset.new_folder(args.out_root, args.label)
    writer = dataset.Writer(folder, {
        "label": dataset.safe_label(args.label), "note": args.note, "argv": sys.argv if argv is None else argv,
        "created_local": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "host": socket.gethostname(),
        "python": platform.python_version(), "sensor": sampler.description(),
        "dlpf": dlpf_text(args.gyro_dlpf, args.accel_dlpf), "scales": dataset.SCALES,
        "rate_hz_nominal": args.rate_hz, "duration_s_requested": args.duration,
        "watchdog_s": sampler.watchdog_ns / 1e9, "reinit_s": sampler.reinit_ns / 1e9,
        "flags": {"1": "gap > 1.5 periods", "2": "reinit window after re-configuration", "4": "I2C retry"},
        "pi_status_start": pi_status()})
    stopped = []
    restore = _handle_signals(lambda *_: (stopped.append(True), sampler.stop()))
    status = "error"
    cpu0, wall0 = os.times(), time.monotonic()
    first = last = None
    next_report = 0
    try:
        writer.event(clock(), "start", {"folder": folder.name})
        for sample in sampler.samples():
            writer.sample(sample)
            first = sample.t_ns if first is None else first
            last = sample.t_ns
            elapsed = (last - first) / 1e9
            if elapsed >= next_report:
                writer.flush()
                n = sampler.stats["samples"]
                rate = (n - 1) / elapsed if elapsed > 0 else 0.0
                g = [round(v / dataset.GYRO_LSB_PER_DPS, 3) for v in sample.raw[4:7]]
                out(f"{elapsed:7.1f} s  n={n}  {rate:6.2f} Hz  gaps={sampler.stats['gaps']}  "
                    f"i2c_err={sampler.stats['read_errors']}  reg_changes={sampler.stats['register_changes']}  "
                    f"T={dataset.temp_c(sample.raw[3]):.2f} C  gyro={g} dps")
                next_report += 1.0
            if args.duration and elapsed >= args.duration:
                break
        status = "stopped" if stopped else "complete"
    except Exception as error:      # unexpected: keep the data, record why it ended
        status = f"error: {type(error).__name__}: {error}"
        raise
    finally:
        restore()
        writer.event(clock(), "stop", {"status": status})
        wall = time.monotonic() - wall0
        cpu1 = os.times()
        samples = sampler.stats["samples"]
        span = (last - first) / 1e9 if first is not None and last != first else 0.0
        final = dict(sampler.stats, duration_s=round(span, 3),
                     mean_rate_hz=round((samples - 1) / span, 3) if span else None,
                     cpu_percent_one_core=round(100 * ((cpu1.user - cpu0.user) + (cpu1.system - cpu0.system))
                                                / wall, 1) if wall > 0 else None)
        writer.close(status, stats=final, pi_status_end=pi_status())
        sampler.close()
        if claim is not None:
            claim.release()
        out(f"{status}: {folder}")
        out(f"  samples {samples}, {span:.1f} s, mean {final['mean_rate_hz']} Hz, gaps {final['gaps']} "
            f"(long {final['long_gaps']}), max dt {final['max_dt_ns'] / 1e6:.1f} ms, I2C errors "
            f"{final['read_errors']}, register changes {final['register_changes']}, CPU "
            f"{final['cpu_percent_one_core']} % of one core")
    return 0


if __name__ == "__main__":
    sys.exit(main())
