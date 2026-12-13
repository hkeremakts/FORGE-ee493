"""Live strapdown INS on the Raspberry Pi: MPU6500 FIFO -> calibration -> navigation, incrementally at 100 Hz.

IMPLEMENTED BUT NOT HARDWARE-VALIDATED: this runner has been exercised with the register-level simulated sensor
only (tests/test_ins_live.py). It has not been run on the Pi with the real sensor.

It reuses the raw acquisition stack unchanged (acquisition/, drivers/): the register driver, the FIFO reader with
its overflow/misalignment/stall handling, the timestamp manager (sensor time base, gap estimation) and the sensor
lock. The lock is the one the raw recorder, hw_check, fusion and imu_odometry take, so the live INS and the raw
recorder can never own the IMU at the same time: whichever starts second is refused.

Session folder datasets/live_ins/<TAG>_<MODEL>_<YYYYMMDD_HHMMSS>/ (ignored by Git):
    imu_raw.csv              every sample received, in the raw recorder's format (replayable offline)
    metadata.json            sensor configuration, units, sampling (replay-compatible), INS configuration
    events.log               JSON Lines events of the reader (resets, overflows, I2C errors) and the runner
    navigation.csv           one row per navigation output (algorithms.baseline_ins.state.OUTPUT_HEADER)
    summary.json             counters, processing latency, output rate, navigation health, pipeline metadata
    checksums.sha256         SHA-256 of the files above, written last
Live state for other processes: run/ins_live.json (atomic, once per second); optional UDP JSON datagrams.

    python -m algorithms.baseline_ins live [--duration-s S] [--profile B] [--covariance auto|on|off] [--udp HOST:PORT]

Exit codes: 0 stopped normally (duration or signal); 1 error; 2 startup window rejected; 3 refused (sensor busy,
configuration).
"""
import array
from datetime import datetime
import json
import math
import os
from pathlib import Path
import queue
import signal
import socket
import statistics
import sys
import threading
import time

from acquisition import config as acq_config, schema, system_info
from acquisition.csv_writer import CsvWriter
from acquisition.events import EventLog
from acquisition.fifo_reader import FifoReader
from acquisition.schema import Scales
from acquisition.sensor_lock import SensorBusy, SensorLock, other_readers
from acquisition.timestamp_manager import TimestampManager
from calibration.interface import RawImuSample
from drivers import mpu6050 as reg

from analysis.validate_dataset import sha256_file

from algorithms.baseline_ins.config import IMU_ROOT
from algorithms.baseline_ins.navigator import NavigationPipeline, numpy_available
from algorithms.baseline_ins.state import OUTPUT_HEADER, NavStatus

LIVE_ROOT = IMU_ROOT / "datasets" / "live_ins"
STATUS_FILE = IMU_ROOT / "run" / "ins_live.json"
EXIT_OK, EXIT_ERROR, EXIT_STARTUP_FAILED, EXIT_REFUSED = 0, 1, 2, 3
LIVE_FORMAT = "raptor-imu-ins-live/1"
VALIDATION_STATUS = "implemented, simulated-sensor tested, NOT hardware-validated"


class Refused(Exception):
    pass


def write_json_atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=1, default=str)
        f.write("\n")
    os.replace(tmp, path)


class RowWriter(threading.Thread):
    """navigation.csv on its own thread (bounded queue), so disk stalls never delay the FIFO reads."""

    def __init__(self, path, header, queue_rows=60000):
        super().__init__(name="nav-writer", daemon=True)
        self.file = open(path, "x", encoding="ascii", newline="", buffering=1 << 20)
        self.file.write(",".join(header) + "\n")
        self.queue = queue.Queue(maxsize=queue_rows)
        self.rows = self.dropped = 0
        self.error = None

    def submit(self, row):
        try:
            self.queue.put_nowait(row)
        except queue.Full:
            self.dropped += 1

    def run(self):
        last_flush = time.monotonic()
        try:
            while True:
                try:
                    row = self.queue.get(timeout=0.25)
                except queue.Empty:
                    row = None
                if row is _STOP:
                    break
                if row is not None:
                    self.file.write(",".join(row) + "\n")
                    self.rows += 1
                if time.monotonic() - last_flush > 1.0:
                    self.file.flush()
                    last_flush = time.monotonic()
        except BaseException as error:
            self.error = f"{type(error).__name__}: {error}"
        finally:
            try:
                self.file.flush()
                os.fsync(self.file.fileno())
                self.file.close()
            except OSError as error:
                self.error = self.error or str(error)

    def finish(self, timeout=60.0):
        self.queue.put(_STOP)
        self.join(timeout)
        return not self.is_alive()


_STOP = object()


class LatencyStats:
    """Per-sample processing times (ns), all kept (8 bytes per sample: 14 MB for 30 min) for exact percentiles."""

    def __init__(self):
        self.values = array.array("q")

    def add(self, ns):
        self.values.append(ns)

    def summary(self):
        v = self.values
        if not v:
            return None
        s = sorted(v)
        n = len(s)
        return {"samples": n, "mean_us": sum(s) / n / 1e3, "median_us": statistics.median(s) / 1e3,
                "p95_us": s[min(n - 1, int(math.ceil(0.95 * n)) - 1)] / 1e3, "p99_us": s[min(n - 1, int(math.ceil(0.99 * n)) - 1)] / 1e3,
                "max_us": s[-1] / 1e3, "achievable_rate_hz_from_mean": 1e9 / (sum(s) / n) if sum(s) else None}


class LiveRunner:
    def __init__(self, profile, mounting, config, *, covariance="auto", duration_s=None, tag="INSLIVE",
                 out_root=LIVE_ROOT, simulate=False, acquisition_config=acq_config.DEFAULT_CONFIG,
                 status_file=STATUS_FILE, udp=None, udp_rate_hz=10.0, print_interval_s=1.0, clock=time.monotonic_ns,
                 sleep=time.sleep, install_signals=True, quiet=False, simulator_factory=None, pipeline_factory=None,
                 label="algorithms.baseline_ins.live"):
        self.profile, self.mounting, self.config = profile, mounting, config
        # pipeline_factory(profile, mounting, config, covariance=, period_ns=, accel_full_scale_g=,
        # gyro_full_scale_dps=) lets a later stage run its own pipeline in this runner (default: the S1 pipeline).
        self.pipeline_factory = pipeline_factory or NavigationPipeline
        self.label = label
        if covariance == "auto":
            self.covariance = config.covariance_enabled and numpy_available()
        elif covariance in ("on", True):
            self.covariance = True
        else:
            self.covariance = False
        self.duration_ns = None if duration_s is None else int(duration_s * 1e9)
        self.tag = tag
        self.out_root = Path(out_root)
        self.simulate = simulate
        self.acq_config_path = acquisition_config
        self.status_file = status_file
        self.udp = udp
        self.udp_period_ns = int(1e9 / udp_rate_hz) if udp_rate_hz > 0 else None
        self.print_ns = int(print_interval_s * 1e9)
        self.clock, self.sleep = clock, sleep
        self.install = install_signals
        self.quiet = quiet
        self.simulator_factory = simulator_factory
        self.stop_signal = None
        self.lock = self.bus = self.events = self.raw_writer = self.nav_writer = None
        self.session_dir = None
        self.sock = None
        self.latency = LatencyStats()
        self.age = LatencyStats()
        self.outputs = 0
        self.first_output_ns = None
        self.last_output = None
        self.exit_reason = None
        self.console = []

    # --- helpers --------------------------------------------------------------------------------------------------

    def log(self, text):
        self.console.append(f"{datetime.now().isoformat(timespec='seconds')} {text}")
        if not self.quiet:
            print(text, flush=True)

    def _signals(self):
        def handler(signum, frame):
            self.stop_signal = signal.Signals(signum).name
        for name in ("SIGINT", "SIGTERM", "SIGHUP"):
            if hasattr(signal, name):
                signal.signal(getattr(signal, name), handler)

    def _open_sensor(self, cfg):
        sensor = cfg["sensor"]
        bus_number, address = int(sensor["bus"]), int(sensor["address"])
        if self.simulate:
            from drivers.simulated_mpu import SimulatedMPU
            self.bus = (self.simulator_factory or (lambda clock: SimulatedMPU(clock=clock)))(self.clock)
        else:
            try:
                self.lock = SensorLock(bus_number, address, label=self.label)
            except SensorBusy as busy:
                raise Refused(str(busy)) from None
            others = other_readers()
            if others:
                raise Refused("other programs read the IMU: " + "; ".join(others))
            self.bus = reg.open_smbus(bus_number)
        return reg.MPUDriver(self.bus, address, sleep=self.sleep)

    def _session_dir(self, model):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.out_root.mkdir(parents=True, exist_ok=True)
        for i in range(1, 100):
            name = f"{self.tag}_{model}_{stamp}" + ("" if i == 1 else f"_{i}")
            try:
                (self.out_root / name).mkdir()
                return self.out_root / name
            except FileExistsError:
                continue
        raise Refused("cannot create a unique session folder")

    # --- run ------------------------------------------------------------------------------------------------------

    def run(self):
        try:
            return self._run()
        except Refused as refused:
            self.log(f"REFUSED: {refused}")
            self.exit_reason = f"refused: {refused}"
            return EXIT_REFUSED
        finally:
            self._cleanup()

    def _run(self):
        try:
            cfg = acq_config.load(self.acq_config_path)
            settings = acq_config.settings(cfg)
        except (acq_config.ConfigError, ValueError, KeyError, OSError) as error:
            raise Refused(f"acquisition configuration: {error}")
        if self.covariance and not numpy_available():
            raise Refused("covariance propagation requested but numpy is not installed (use --covariance off)")
        accel_g = reg.ACCEL_RANGE_G[settings.accel_afs_sel]
        gyro_dps = reg.GYRO_RANGE_DPS[settings.gyro_fs_sel]
        expected = (self.profile.sensor.get("accel_full_scale_g"), self.profile.sensor.get("gyro_full_scale_dps"))
        if expected != (None, None) and expected != (accel_g, gyro_dps):
            raise Refused(f"profile {self.profile.profile_id} is for +-{expected[0]} g / +-{expected[1]} deg/s, the "
                          f"sensor is configured for +-{accel_g} g / +-{gyro_dps} deg/s")
        driver = self._open_sensor(cfg)
        initial = driver.initial_state()
        who = initial["WHO_AM_I"]
        if who not in cfg["sensor"]["accepted_who_am_i"]:
            raise Refused(f"WHO_AM_I {who:#04x} not accepted")
        model = driver.identify(who)
        result = driver.configure(settings, model)
        if result.mismatches:
            raise reg.SensorError("register read-back mismatch: " + "; ".join(result.mismatches))
        scales = Scales(reg.ACCEL_LSB_PER_G[settings.accel_afs_sel], reg.GYRO_LSB_PER_DPS[settings.gyro_fs_sel],
                        model.temp_lsb_per_c, model.temp_offset_c)
        pipeline = self.pipeline_factory(self.profile, self.mounting, self.config, covariance=self.covariance,
                                         period_ns=settings.period_ns, accel_full_scale_g=accel_g,
                                         gyro_full_scale_dps=gyro_dps)
        self.session_dir = self._session_dir(model.name)
        self.events = EventLog(self.session_dir / schema.EVENTS_NAME, clock=self.clock)
        self.events.emit("ins_live_created", session=self.session_dir.name, model=model.name,
                         profile=self.profile.profile_id, covariance=self.covariance, validation=VALIDATION_STATUS)
        metadata = self._metadata(cfg, settings, model, who, result, scales, accel_g, gyro_dps, pipeline)
        write_json_atomic(self.session_dir / schema.METADATA_NAME, metadata)
        self.raw_writer = CsvWriter(self.session_dir / schema.CSV_NAME, scales, self.events)
        self.raw_writer.start()
        self.nav_writer = RowWriter(self.session_dir / "navigation.csv",
                                    getattr(pipeline, "output_header", OUTPUT_HEADER))
        self.nav_writer.start()
        if self.udp:
            host, port = self.udp.rsplit(":", 1)
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.setblocking(False)
            self.udp_target = (host, int(port))
        tsm = TimestampManager(settings.period_ns)
        fifo = cfg["fifo"]
        reader = FifoReader(driver, settings, tsm, self.events, clock=self.clock,
                            stall_timeout_s=float(fifo["stall_timeout_s"]),
                            temp_jump_counts=int(fifo["temp_jump_counts"]),
                            packets_per_block=int(fifo["packets_per_block"]))
        if self.install:
            self._signals()
        code = self._loop(reader, pipeline, scales, settings, tsm, float(fifo["poll_interval_ms"]))
        self._finish(reader, pipeline, tsm, settings, code)
        return code

    def _loop(self, reader, pipeline, scales, settings, tsm, poll_ms):
        poll_ns = int(poll_ms * 1e6)
        reader.start()
        t0 = self.clock()
        self.t_start = t0
        next_poll = t0
        last_print = last_status = last_check = last_udp = t0
        rate_window = [(t0, 0)]
        announced = None
        code = EXIT_OK
        self.log(f"session {self.session_dir}\nprofile {self.profile.profile_id}, covariance "
                 f"{'on' if self.covariance else 'off'}; {VALIDATION_STATUS}")
        self.log(f"KEEP THE ROBOT STATIONARY for the {self.profile.startup.duration_s if self.profile.startup else 30:g} "
                 f"s startup window (warm the sensor up for 20 min first).")
        while True:
            now = self.clock()
            if self.stop_signal:
                self.exit_reason = f"signal:{self.stop_signal}"
                break
            if self.duration_ns is not None and now - t0 >= self.duration_ns:
                self.exit_reason = "duration_reached"
                break
            rows = reader.poll()
            if rows:
                self._process(rows, pipeline, scales)
                self.raw_writer.submit(rows)
            status = pipeline.status
            if status != announced:
                self._announce(status, pipeline)
                announced = status
            if status == NavStatus.INIT_FAILED:
                self.exit_reason = "startup_rejected"
                code = EXIT_STARTUP_FAILED
                break
            if self.raw_writer.error or self.nav_writer.error:
                self.exit_reason = "write_error"
                code = EXIT_ERROR
                break
            now = self.clock()
            if now - last_print >= self.print_ns:
                rate_window.append((now, self.outputs))
                while len(rate_window) > 2 and now - rate_window[0][0] > 10e9:
                    rate_window.pop(0)
                self._print(pipeline, rate_window, reader)
                last_print = now
            if now - last_status >= 1e9:
                self._status_file(pipeline, rate_window, reader)
                last_status = now
            if self.sock and self.last_output is not None and self.udp_period_ns and now - last_udp >= self.udp_period_ns:
                self._udp()
                last_udp = now
            if now - last_check >= 60e9:
                reader.check_registers()
                self.events.emit("clock_anchor", **system_info.clock_anchor())
                last_check = now
            next_poll += poll_ns
            delay = next_poll - self.clock()
            if delay > 0:
                self.sleep(delay / 1e9)
            elif delay < -poll_ns:
                next_poll = self.clock()
        if self.exit_reason in ("duration_reached",) or str(self.exit_reason).startswith("signal"):
            rows = reader.poll()
            if rows:
                self._process(rows, pipeline, scales)
                self.raw_writer.submit(rows)
        reader.stop()
        return code

    def _process(self, rows, pipeline, scales):
        for row in rows:
            sid, t_nom, t_host, ax, ay, az, temp, gx, gy, gz = row
            raw = RawImuSample.from_counts(sid, t_nom, (ax, ay, az, gx, gy, gz), temp, t_host,
                                           accel_lsb_per_g=scales.accel_lsb_per_g,
                                           gyro_lsb_per_dps=scales.gyro_lsb_per_dps,
                                           temp_lsb_per_c=scales.temp_lsb_per_c, temp_offset_c=scales.temp_offset_c)
            t_a = time.perf_counter_ns()
            out = pipeline.process(raw)
            self.latency.add(time.perf_counter_ns() - t_a)
            if out is not None:
                now = self.clock()
                self.age.add(max(0, now - t_host))
                if self.first_output_ns is None:
                    self.first_output_ns = now
                self.outputs += 1
                self.last_output = out
                self.nav_writer.submit(out.as_row())

    def _announce(self, status, pipeline):
        nav = pipeline.navigator
        if status == NavStatus.INIT_FAILED:
            reasons = nav.initializer.result.reasons if nav.initializer.result else []
            self.log(f"STARTUP REJECTED: {', '.join(reasons)}. Keep the robot still and start again.")
        elif status == NavStatus.OK:
            init = nav.initializer.result
            self.log(f"navigation started: roll {math.degrees(init.roll):+.2f} deg, pitch {math.degrees(init.pitch):+.2f} "
                     f"deg, yaw 0 (relative reference)")
        elif status == NavStatus.DEGRADED:
            self.log("navigation DEGRADED: a step was bridged across missing or rejected samples")
        elif status == NavStatus.INVALID:
            self.log(f"navigation INVALID ({nav.invalid_reason}): stopped; raw logging continues; a new stationary "
                     "start is required")
        self.events.emit("navigation_status", status=status, reason=nav.invalid_reason)

    def _rate(self, window):
        if len(window) >= 2 and window[-1][0] > window[0][0]:
            return (window[-1][1] - window[0][1]) / ((window[-1][0] - window[0][0]) / 1e9)
        return None

    def _print(self, pipeline, window, reader):
        if self.quiet:
            return
        nav = pipeline.navigator
        if pipeline.status == NavStatus.INITIALIZING:
            got, need = nav.initializer.progress()
            print(f"startup window {got}/{need} samples - keep stationary", flush=True)
            return
        o = self.last_output
        if o is None:
            return
        lat = self.latency.values[-200:]
        mean = sum(lat) / len(lat) / 1e3 if lat else float("nan")
        rate = self._rate(window)
        print(f"t {o.elapsed_s:8.2f} s  {o.status:8s}  x {o.p[0]:+9.3f} y {o.p[1]:+9.3f} z {o.p[2]:+9.3f} m  "
              f"yaw {math.degrees(o.euler[2]):+7.2f} deg  out {rate or 0:6.1f} Hz  proc {mean:6.1f} us  "
              f"fifo max {reader.stats.fifo_max_bytes} B", flush=True)

    def _state(self, pipeline, window, reader):
        o = self.last_output
        nav = pipeline.navigator
        lat = self.latency.values[-500:]
        d = {"format": LIVE_FORMAT, "validation": VALIDATION_STATUS, "pid": os.getpid(),
             "session": self.session_dir.name if self.session_dir else None, "status": pipeline.status,
             "invalid_reason": nav.invalid_reason, "output_rate_hz": self._rate(window),
             "processing_mean_us_recent": sum(lat) / len(lat) / 1e3 if lat else None,
             "fifo_overflows": reader.stats.overflows, "i2c_errors": reader.stats.i2c_error_total,
             "invalid_samples": nav.counts["skipped"], "bridged_steps": nav.counts["bridged_steps"]}
        if o is not None:
            r, p, y = o.euler
            d.update({"elapsed_s": o.elapsed_s, "position_m": list(o.p), "velocity_m_s": list(o.v),
                      "quaternion_wxyz": list(o.q), "roll_pitch_yaw_deg": [math.degrees(r), math.degrees(p),
                                                                           math.degrees(y)],
                      "sigma": o.sigma, "frame": "nav: local level, z up, yaw relative to the start"})
        return d

    def _status_file(self, pipeline, window, reader):
        if self.status_file:
            try:
                write_json_atomic(self.status_file, self._state(pipeline, window, reader))
            except OSError:
                pass

    def _udp(self):
        o = self.last_output
        r, p, y = o.euler
        msg = {"t_sensor_ns": o.t_sensor_ns, "elapsed_s": o.elapsed_s, "status": o.status, "p": list(o.p),
               "v": list(o.v), "q": list(o.q), "rpy_deg": [math.degrees(r), math.degrees(p), math.degrees(y)]}
        try:
            self.sock.sendto(json.dumps(msg).encode(), self.udp_target)
        except OSError:
            pass

    def _metadata(self, cfg, settings, model, who, result, scales, accel_g, gyro_dps, pipeline):
        return {
            "format": LIVE_FORMAT, "validation": VALIDATION_STATUS,
            "experiment": {"id": self.session_dir.name, "kind": "live_ins", "simulated_sensor": self.simulate},
            "time": {"start_utc": system_info.utc_now().isoformat(), "clock_anchor_start": system_info.clock_anchor(),
                     "timestamp_convention": schema.TIMESTAMP_CONVENTION},
            "sensor": {"model_detected": model.name, "who_am_i": f"{who:#04x}",
                       "configuration": {"accel_range_g": accel_g, "gyro_range_dps": gyro_dps,
                                         "smplrt_div": settings.smplrt_div, "dlpf_cfg": settings.dlpf_cfg},
                       "registers_readback": {k: f"{v:#04x}" for k, v in result.readback.items()}},
            "sampling": {"nominal_rate_hz": settings.sample_rate_hz, "nominal_period_ns": settings.period_ns},
            "units": scales.as_dict(),
            "processing": {"raw_log": "imu_raw.csv holds the uncorrected samples in the raw recorder format",
                           "navigation": "navigation.csv from the live pipeline"},
            "ins": {"profile": self.profile.metadata(), "mounting": self.mounting.metadata(),
                    "config": self.config.metadata(), "covariance": self.covariance,
                    "conventions": pipeline.navigator.metadata()["conventions"]},
            "software": {"git": system_info.git_info(), "python": sys.version.split()[0]},
        }

    def _finish(self, reader, pipeline, tsm, settings, code):
        pipeline.finish()
        self.raw_writer.finish()
        self.nav_writer.finish()
        end = self.clock()
        elapsed_s = (end - self.t_start) / 1e9
        nav_s = (end - self.first_output_ns) / 1e9 if self.first_output_ns is not None else 0.0
        try:
            import resource
            max_rss_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        except (ImportError, AttributeError):
            max_rss_kb = None
        summary = {
            "format": LIVE_FORMAT, "validation": VALIDATION_STATUS, "exit_reason": self.exit_reason,
            "exit_code": code, "run_time_s": elapsed_s, "navigation_outputs": self.outputs,
            "navigation_time_s": nav_s,
            "output_rate_hz_mean": self.outputs / nav_s if nav_s > 0 else None,
            "output_rate_definition": "navigation outputs / monotonic time from the first output to the stop",
            "processing_time_per_sample": self.latency.summary(),
            "output_age_after_fifo_read": self.age.summary(),
            "latency_definitions": {"processing_time_per_sample": "perf_counter around pipeline.process (calibration + "
                                                                  "navigation [+ covariance]) of one sample",
                                    "output_age_after_fifo_read": "monotonic time from the end of the FIFO block read to "
                                                                  "the navigation output (includes processing of the "
                                                                  "other samples of the block); excludes the FIFO "
                                                                  "residence time and the sensor filter delay"},
            "max_rss_kb": max_rss_kb, "platform": system_info.host_info() if not self.simulate else "simulated",
            "reader": reader.stats.as_dict(reader.model.fifo_bytes), "timing": tsm.report(),
            "raw_writer": self.raw_writer.report(), "navigation_rows_written": self.nav_writer.rows,
            "navigation_rows_dropped": self.nav_writer.dropped, **pipeline.metadata(),
        }
        write_json_atomic(self.session_dir / schema.SUMMARY_NAME, summary)
        lat = summary["processing_time_per_sample"] or {}
        self.log(f"stopped ({self.exit_reason}); {self.outputs} navigation outputs; processing mean "
                 f"{lat.get('mean_us', float('nan')):.1f} us, p95 {lat.get('p95_us', float('nan')):.1f} us, max "
                 f"{lat.get('max_us', float('nan')):.1f} us; files in {self.session_dir}")
        self.events.emit("ins_live_finished", exit_reason=self.exit_reason, outputs=self.outputs)
        self.events.close()
        self.events = None
        names = (schema.CSV_NAME, schema.METADATA_NAME, schema.SUMMARY_NAME, schema.EVENTS_NAME, schema.LOG_NAME,
                 "navigation.csv")
        lines = []
        for name in names:
            path = self.session_dir / name
            if name == schema.LOG_NAME:
                path.write_text("\n".join(self.console) + "\n", encoding="utf-8")
            lines.append(f"{sha256_file(path)}  {name}\n")
        (self.session_dir / schema.CHECKSUMS_NAME).write_text("".join(lines), encoding="ascii")
        self.summary = summary

    def _cleanup(self):
        for writer in (self.raw_writer, self.nav_writer):
            if writer is not None and writer.is_alive():
                writer.finish(5.0)
        if self.events is not None:
            try:
                self.events.close()
            except Exception:
                pass
        if self.sock:
            self.sock.close()
        if self.bus is not None and not self.simulate:
            try:
                self.bus.close()
            except Exception:
                pass
        if self.lock:
            self.lock.release()
        if self.status_file and Path(self.status_file).exists():
            try:
                data = json.loads(Path(self.status_file).read_text(encoding="utf-8"))
                if data.get("pid") == os.getpid():
                    data["status"] = f"stopped ({self.exit_reason})"
                    write_json_atomic(self.status_file, data)
            except (OSError, ValueError):
                pass
