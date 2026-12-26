"""Record raw MPU6500 data on the Raspberry Pi (Imu_locations, part A).

    python3 record.py --label static_10min --duration 600 --note "robot on the floor, motors off"
    python3 record.py --label dlpf0 --duration 60 --gyro-dlpf 0 --accel-dlpf 0
    python3 record.py --label div4 --duration 180 --smplrt-div 4

Writes datasets/<YYYYmmdd_HHMMSS>_<label>/ (imu_raw.csv, events.csv, meta.json; format in dataset.py) next to this
file unless --out-root is given. Stops at --duration or on Ctrl+C / SIGTERM / SIGHUP; the files stay valid and
meta.json records how the run ended. Needs python3 and python3-smbus only.

Session (lock, configured sensor, dataset folder, statistics) is shared with live_heading.py.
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
    parser.add_argument("--smplrt-div", type=int, default=9, choices=range(256), metavar="0-255",
                        help="SMPLRT_DIV (default 9: 100 Hz sensor output; 4: 200 Hz)")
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


def dlpf_text(gyro, accel, smplrt_div=9):
    g, a = imu_driver.GYRO_DLPF[gyro], imu_driver.ACCEL_DLPF[accel]
    return {"gyro": {"DLPF_CFG": gyro, "bandwidth_hz": g[0], "delay_ms": g[1], "internal_rate_hz": g[2],
                     "output_rate_hz": imu_driver.gyro_output_rate_hz(gyro, smplrt_div)},
            "accel": {"A_DLPF_CFG": accel, "bandwidth_hz": a[0], "delay_ms": a[1], "internal_rate_hz": a[2]},
            "smplrt_div": smplrt_div,
            "source": "datasheet tables, see imu_driver.py docstring (expected values, not measured)"}


def handle_signals(handler):
    """Install handler for SIGINT/SIGTERM/SIGHUP; returns a function that restores the previous ones."""
    old = {}
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            number = getattr(signal, name)
            old[number] = signal.signal(number, handler)
    return lambda: [signal.signal(number, previous) for number, previous in old.items()]


def default_lock():
    return i2c_lock.Claim(imu_driver.BUS, imu_driver.ADDRESS)


class Session:
    """One recording: the sensor lock, the configured sensor and an open dataset folder.

    open() -> 0 ok, 1 sensor set-up failed (nothing recorded), 2 sensor busy. samples() yields every sample after
    writing it to imu_raw.csv; close(status) writes the final statistics (rate, CPU, recorder counters) to meta.json.
    """

    def __init__(self, label, note="", argv=None, gyro_dlpf=4, accel_dlpf=4, smplrt_div=9, rate_hz=100.0,
                 out_root=HERE / "datasets", extra_meta=None, open_bus=imu_driver.open_smbus, lock=default_lock,
                 others=i2c_lock.other_readers, clock=time.monotonic_ns, sleep=time.sleep, out=print):
        self.label, self.note, self.argv = label, note, argv
        self.settings = {"gyro_dlpf": gyro_dlpf, "accel_dlpf": accel_dlpf, "smplrt_div": smplrt_div}
        self.rate_hz, self.out_root, self.extra_meta = rate_hz, out_root, extra_meta or {}
        self.open_bus, self.lock, self.others, self.clock, self.sleep, self.out = \
            open_bus, lock, others, clock, sleep, out
        self.sampler = self.writer = self.claim = self.folder = None
        self.first = self.last = None
        self._cpu0 = self._wall0 = None

    def open(self):
        found = self.others()
        if found:
            self.out("Another program reads the IMU (stop it first):\n  " + "\n  ".join(found))
            return 2
        try:
            self.claim = self.lock()
        except i2c_lock.SensorBusy as error:
            self.out(f"IMU busy: {error}")
            return 2
        self.sampler = imu_driver.Sampler(self.open_bus, imu_driver.register_plan(**self.settings),
                                          on_event=lambda *e: None,   # replaced once the dataset folder exists
                                          rate_hz=self.rate_hz, clock=self.clock, sleep=self.sleep)
        try:
            self.sampler.open()
        except (OSError, imu_driver.SensorError) as error:
            self.out(f"IMU set-up failed, nothing recorded: {type(error).__name__}: {error}")
            self._release()
            return 1
        self.sampler.on_event = self._on_event
        self.folder = dataset.new_folder(self.out_root, self.label)
        self.writer = dataset.Writer(self.folder, dict({
            "label": dataset.safe_label(self.label), "note": self.note,
            "argv": sys.argv if self.argv is None else self.argv,
            "created_local": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "host": socket.gethostname(),
            "python": platform.python_version(), "sensor": self.sampler.description(),
            "dlpf": dlpf_text(self.settings["gyro_dlpf"], self.settings["accel_dlpf"], self.settings["smplrt_div"]),
            "smplrt_div": self.settings["smplrt_div"], "scales": dataset.SCALES, "rate_hz_nominal": self.rate_hz,
            "watchdog_s": self.sampler.watchdog_ns / 1e9, "reinit_s": self.sampler.reinit_ns / 1e9,
            "flags": {"1": "gap > 1.5 periods", "2": "reinit window after re-configuration", "4": "I2C retry"},
            "pi_status_start": pi_status()}, **self.extra_meta))
        self._cpu0, self._wall0 = os.times(), time.monotonic()
        self.writer.event(self.clock(), "start", {"folder": self.folder.name})
        return 0

    def _on_event(self, t_ns, kind, detail):
        self.writer.event(t_ns, kind, detail)
        if kind in EVENTS_SHOWN:
            self.out(f"  EVENT {kind} {detail}")

    def event(self, t_ns, kind, detail):
        """Events of other components (e.g. the heading estimator) go to the same events.csv."""
        self.writer.event(t_ns, kind, detail)

    def elapsed_s(self):
        return (self.last - self.first) / 1e9 if self.first is not None else 0.0

    def rate_hz_measured(self):
        span = self.elapsed_s()
        return (self.sampler.stats["samples"] - 1) / span if span > 0 else 0.0

    def cpu_percent(self):
        """Process CPU time (all threads) per wall time since open(), in % of one core."""
        cpu1, wall = os.times(), time.monotonic() - self._wall0
        used = (cpu1.user - self._cpu0.user) + (cpu1.system - self._cpu0.system)
        return round(100 * used / wall, 1) if wall > 0 else None

    def samples(self, duration_s=0.0):
        next_flush = 0.0
        for sample in self.sampler.samples():
            self.writer.sample(sample)
            self.first = sample.t_ns if self.first is None else self.first
            self.last = sample.t_ns
            elapsed = self.elapsed_s()
            if elapsed >= next_flush:
                self.writer.flush()
                next_flush += 1.0
            yield sample
            if duration_s and elapsed >= duration_s:
                return

    def stop(self):
        """Safe from a signal handler and from another thread: the sample loop ends after the current cycle."""
        self.sampler.stop()

    def close(self, status, **final):
        self.writer.event(self.clock(), "stop", {"status": status})
        samples = self.sampler.stats["samples"]
        span = self.elapsed_s()
        stats = dict(self.sampler.stats, duration_s=round(span, 3),
                     mean_rate_hz=round((samples - 1) / span, 3) if span else None,
                     cpu_percent_one_core=self.cpu_percent())
        self.writer.close(status, stats=stats, pi_status_end=pi_status(), **final)
        self.sampler.close()
        self._release()
        self.out(f"{status}: {self.folder}")
        self.out(f"  samples {samples}, {span:.1f} s, mean {stats['mean_rate_hz']} Hz, gaps {stats['gaps']} "
                 f"(long {stats['long_gaps']}), max dt {stats['max_dt_ns'] / 1e6:.1f} ms, I2C errors "
                 f"{stats['read_errors']}, register changes {stats['register_changes']}, CPU "
                 f"{stats['cpu_percent_one_core']} % of one core")
        return stats

    def _release(self):
        if self.claim is not None:
            self.claim.release()
            self.claim = None


def main(argv=None, open_bus=imu_driver.open_smbus, lock=default_lock, others=i2c_lock.other_readers,
         clock=time.monotonic_ns, sleep=time.sleep, out=print):
    args = parse_args(argv)
    session = Session(args.label, args.note, argv, args.gyro_dlpf, args.accel_dlpf, args.smplrt_div, args.rate_hz,
                      args.out_root, open_bus=open_bus, lock=lock, others=others, clock=clock, sleep=sleep, out=out)
    code = session.open()
    if code:
        return code
    stopped = []
    restore = handle_signals(lambda *_: (stopped.append(True), session.stop()))
    status = "error"
    next_report = 0.0
    try:
        for sample in session.samples(args.duration):
            elapsed = session.elapsed_s()
            if elapsed >= next_report:
                stats = session.sampler.stats
                g = [round(v / dataset.GYRO_LSB_PER_DPS, 3) for v in sample.raw[4:7]]
                out(f"{elapsed:7.1f} s  n={stats['samples']}  {session.rate_hz_measured():6.2f} Hz  "
                    f"gaps={stats['gaps']}  i2c_err={stats['read_errors']}  reg_changes={stats['register_changes']}"
                    f"  T={dataset.temp_c(sample.raw[3]):.2f} C  gyro={g} dps")
                next_report += 1.0
        status = "stopped" if stopped else "complete"
    except Exception as error:      # unexpected: keep the data, record why it ended
        status = f"error: {type(error).__name__}: {error}"
        raise
    finally:
        restore()
        session.close(status)
    return 0


if __name__ == "__main__":
    sys.exit(main())
