"""Real-time heading on the Raspberry Pi, with the raw recording made at the same time (Imu_locations, part B).

    python3 live_heading.py --label heading_t1 --duration 300 --note "T1, desk"
    python3 live_heading.py --label demo --set output.udp_enabled=true      # also stream JSON to udp_host:udp_port

Writes datasets/<YYYYmmdd_HHMMSS>_<label>/ as record.py does (imu_raw.csv, events.csv, meta.json) plus
heading.csv (every estimate) and the configuration in meta.json, so replay_heading.py can recompute and compare.
Prints a summary at output.print_hz. Stops at --duration or on Ctrl+C / SIGTERM / SIGHUP.

Interface for other Python code on the Pi (no other system is connected here):
    live = LiveHeading(config.load(), label="x"); live.start(); ... live.get_latest() -> (t_ns, heading_rad,
    sigma_rad, valid); live.stop()
Optional local UDP: one JSON object per estimate (format "imu_locations.heading/1", fields of heading.Estimate).
Needs python3 and python3-smbus (no NumPy).
"""
import argparse
import json
import math
import socket
import sys
import threading
import time

import config
import heading
import i2c_lock
import imu_driver
import record

UDP_FORMAT = "imu_locations.heading/1"
HEADING_COLUMNS = heading.Estimate._fields


def estimate_row(e):
    return (f"{e.t_ns},{e.heading_rad:.9f},{e.yaw_rate_rad_s:.9f},{int(e.stationary)},{e.bias_rad_s:.9e},"
            f"{e.sigma_rad:.9e},{int(e.valid)}\n")


class LiveHeading:
    """Sensor -> HeadingEstimator loop with recording. get_latest() is safe from any thread (one atomic reference)."""

    def __init__(self, cfg, label, note="", argv=None, out_root=record.HERE / "datasets", duration_s=0.0,
                 open_bus=imu_driver.open_smbus, lock=record.default_lock, others=i2c_lock.other_readers,
                 clock=time.monotonic_ns, sleep=time.sleep, out=print):
        self.cfg, self.duration_s, self.out = cfg, duration_s, out
        imu = cfg["imu"]
        self.session = record.Session(label, note, argv, imu["gyro_dlpf"], imu["accel_dlpf"], imu["smplrt_div"],
                                      imu["rate_hz"], out_root, extra_meta={"program": "live_heading.py",
                                                                            "heading_config": cfg},
                                      open_bus=open_bus, lock=lock, others=others, clock=clock, sleep=sleep, out=out)
        self.estimator = heading.HeadingEstimator(cfg, on_event=self._on_event)
        self._latest = heading.Estimate(None, 0.0, 0.0, True, 0.0, 0.0, False)
        self._file = self._udp = self._thread = None
        self._stop_requested = self._closed = False
        self.udp_errors = 0
        self.status = "not started"

    # ------------------------------------------------------------------ interface
    def get_latest(self):
        """(t_ns, heading_rad, sigma_rad, valid) of the newest estimate; t_ns is Pi time.monotonic_ns()."""
        e = self._latest
        return e.t_ns, e.heading_rad, e.sigma_rad, e.valid

    def latest_estimate(self):
        return self._latest

    def open(self):
        """0 ok, 1 sensor set-up failed, 2 sensor busy (record.Session.open)."""
        code = self.session.open()
        if code:
            return code
        self._file = open(self.session.folder / "heading.csv", "w", newline="", encoding="utf-8")
        self._file.write(",".join(HEADING_COLUMNS) + "\n")
        out = self.cfg["output"]
        if out["udp_enabled"]:
            self._udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._udp_target = (out["udp_host"], out["udp_port"])
        self.status = "running"
        return 0

    def run(self):
        """Sample loop in the calling thread until stop() or the duration; then close()."""
        status = "error"
        try:
            for n, sample in enumerate(self.session.samples(self.duration_s), 1):
                e = self.estimator.update(sample.t_ns, sample.raw, sample.flags)
                self._latest = e
                self._file.write(estimate_row(e))
                if n % 100 == 0:
                    self._file.flush()
                if self._udp is not None:
                    self._send(e)
            status = "stopped" if self._stop_requested else "complete"
        except Exception as error:      # keep the data, record why it ended
            status = f"error: {type(error).__name__}: {error}"
            raise
        finally:
            self.close(status)

    def start(self):
        """open() and run() in a daemon thread. Returns the open() code."""
        code = self.open()
        if code == 0:
            self._thread = threading.Thread(target=self.run, name="imu-heading", daemon=True)
            self._thread.start()
        return code

    def stop(self, timeout=5.0):
        self._stop_requested = True
        self.session.stop()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout)

    def running(self):
        return self._thread is not None and self._thread.is_alive()

    # ------------------------------------------------------------------ internals
    def _on_event(self, t_ns, kind, detail):
        self.session.event(t_ns, kind, detail)
        if kind == "start_rejected":
            self.out(f"  START REJECTED (attempt {detail['attempt']}): {'; '.join(detail['reasons'])}")
        elif kind == "start_accepted":
            self.out(f"  START ACCEPTED: bias {detail['bias_dps']} deg/s, tilt {detail['tilt_deg']} deg, thresholds "
                     f"{detail['omega_threshold_dps']:.4f} deg/s, {detail['acc_var_threshold_g2']:.3g} g^2")

    def _send(self, e):
        message = dict(e._asdict(), format=UDP_FORMAT)
        try:
            self._udp.sendto(json.dumps(message).encode("ascii"), self._udp_target)
        except OSError:
            self.udp_errors += 1

    def close(self, status):
        if self._closed:
            return
        self._closed, self.status = True, status
        if self._file is not None:
            self._file.close()
        if self._udp is not None:
            self._udp.close()
        self.session.close(status, heading_summary=self.estimator.summary(), udp_errors=self.udp_errors)

    def summary_line(self):
        e, stats = self._latest, self.session.sampler.stats
        if self.estimator.phase != "running":
            state = f"START {self.session.elapsed_s():5.1f} s (attempt {self.estimator.start_attempts + 1})"
        else:
            state = "still " if e.stationary else "MOTION"
        return (f"{self.session.elapsed_s():7.1f} s  heading {math.degrees(e.heading_rad):+8.2f} deg  "
                f"rate {math.degrees(e.yaw_rate_rad_s):+7.2f} deg/s  {state}  sigma {math.degrees(e.sigma_rad):5.2f} "
                f"deg  valid {int(e.valid)}  | {self.session.rate_hz_measured():6.2f} Hz  gaps {stats['gaps']}  "
                f"i2c_err {stats['read_errors']}  reg_changes {stats['register_changes']}  "
                f"CPU {self.session.cpu_percent()} %")


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--label", required=True)
    parser.add_argument("--duration", type=float, default=0.0, help="seconds; 0 = until Ctrl+C")
    parser.add_argument("--note", default="")
    parser.add_argument("--config", default=str(config.DEFAULT_PATH))
    parser.add_argument("--set", action="append", default=[], metavar="section.key=value",
                        help="override a config.yaml value (repeatable)")
    parser.add_argument("--out-root", default=str(record.HERE / "datasets"))
    return parser.parse_args(argv)


def main(argv=None, out=print, **hardware):
    args = parse_args(argv)
    try:
        cfg = config.load(args.config, args.set)
    except (OSError, config.ConfigError) as error:
        out(f"configuration: {error}")
        return 2
    live = LiveHeading(cfg, args.label, args.note, sys.argv if argv is None else argv, args.out_root, args.duration,
                       out=out, **hardware)
    code = live.start()
    if code:
        return code
    restore = record.handle_signals(lambda *_: live.stop(timeout=0))
    period = 1.0 / cfg["output"]["print_hz"]
    try:
        while live.running():
            time.sleep(period)
            out(live.summary_line())
    finally:
        restore()
        live.stop()
    return 0 if not live.status.startswith("error") else 1


if __name__ == "__main__":
    sys.exit(main())
