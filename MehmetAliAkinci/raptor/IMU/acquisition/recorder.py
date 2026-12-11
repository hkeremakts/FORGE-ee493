"""Long raw MPU recording into one new, uniquely named experiment folder.

    python -m acquisition.recorder --duration-s 18000                       # 5 h, tag ALLAN
    python -m acquisition.recorder --duration-s 60 --tag SMOKE --simulate   # no hardware

Normally started by scripts/record.sh inside tmux, so it does not depend on the SSH session. Stops by itself
when the duration is reached, or cleanly on SIGINT / SIGTERM / SIGHUP (scripts/stop.sh sends SIGTERM).

Folder <out_root>/<kind>/<TAG>_<MODEL>_<DURATION>_<YYYYMMDD_HHMMSS>/:
    imu_raw.csv        every sample received, raw register values plus SI conversions
    metadata.json      sensor, configuration and read-back, clocks, host, software, thermal start, mounting
    summary.json       written at the end: completeness, counters, gaps, effective rate, statistics
    events.log         JSON lines: resets, overflows, I2C errors, progress, clock anchors
    recorder.log       human-readable log
    checksums.sha256   SHA-256 of the five files above (sha256sum -c format), written last
A folder without summary.json / checksums.sha256 was not closed cleanly (power cut, kill -9): incomplete.

Exit codes: 0 duration reached; 2 stopped early by a signal or low disk; 1 error; 3 refused to start.
"""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
import math
import os
from pathlib import Path
import re
import signal
import sys
import time

from acquisition import __version__, config as configuration, system_info
from acquisition.csv_writer import CsvWriter
from acquisition.events import EventLog
from acquisition.fifo_reader import FifoReader
from acquisition import schema
from acquisition.schema import Scales
from acquisition.sensor_lock import SensorBusy, SensorLock, other_readers
from acquisition.timestamp_manager import TimestampManager
from drivers import mpu6050 as reg

ROOT = system_info.ROOT
RUN_DIR = ROOT / "run"
CURRENT = RUN_DIR / "current.json"
LAST = RUN_DIR / "last.json"
REFUSED = RUN_DIR / "refused.json"    # starts that were refused; never touches a running recorder's files
START_CONDITIONS = ("unknown", "warm", "cold")
COLD_MAX_AGE_S = 300          # "cold" only if the recording starts within 5 min of the sensor's power-on
EXIT_OK, EXIT_ERROR, EXIT_STOPPED, EXIT_REFUSED = 0, 1, 2, 3

log = logging.getLogger("recorder")


class Refused(Exception):
    """Do not start: nothing was written to the sensor."""


def write_json_atomic(path, data):
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, default=str)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fsync_dir(path):
    if os.name == "posix":
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


class Welford:
    __slots__ = ("n", "mean", "m2", "min", "max")

    def __init__(self):
        self.n, self.mean, self.m2, self.min, self.max = 0, 0.0, 0.0, None, None

    def add(self, x):
        self.n += 1
        d = x - self.mean
        self.mean += d / self.n
        self.m2 += d * (x - self.mean)
        self.min = x if self.min is None or x < self.min else self.min
        self.max = x if self.max is None or x > self.max else self.max

    def result(self, scale=1.0, offset=0.0):
        if not self.n:
            return None
        std = math.sqrt(self.m2 / (self.n - 1)) if self.n > 1 else 0.0
        return {"n": self.n, "mean": self.mean * scale + offset, "std": std * abs(scale),
                "min": self.min * scale + offset, "max": self.max * scale + offset}


# ---------------------------------------------------------------- arguments and start conditions

def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--duration-s", type=float, required=True, help="recording length in seconds")
    p.add_argument("--config", default=str(configuration.DEFAULT_CONFIG))
    p.add_argument("--tag", help="experiment id prefix (A-Z, 0-9), default from config (ALLAN)")
    p.add_argument("--kind", help="dataset kind folder under out_root (default from config: static)")
    p.add_argument("--out-root", help="override recording.out_root (relative to the IMU folder)")
    p.add_argument("--start-condition", choices=START_CONDITIONS, default="unknown",
                   help="thermal start condition stated by the operator (cold is checked)")
    p.add_argument("--sensor-power-on", help="when the sensor was powered: ISO time (local if no offset) "
                                             "or 'boot' (powered together with the Pi)")
    p.add_argument("--unpowered-before-min", type=float,
                   help="operator statement: minutes the sensor was unpowered before its power-on")
    p.add_argument("--mounting", help="mounting / orientation description for this run")
    p.add_argument("--sensor-label", help="override sensor.label (physical label of the board)")
    p.add_argument("--notes", default="", help="free text stored in metadata")
    p.add_argument("--simulate", action="store_true", help="simulated sensor (tests, no hardware)")
    p.add_argument("--sim-who-am-i", default="0x70", help=argparse.SUPPRESS)
    p.add_argument("--no-run-files", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    if args.duration_s <= 0:
        p.error("--duration-s must be positive")
    return args


def parse_power_on(text, now_utc, uptime):
    if not text:
        return None, None
    if text == "boot":
        if uptime is None:
            raise Refused("--sensor-power-on boot: the Pi's uptime cannot be read")
        return now_utc - timedelta(seconds=uptime), "Pi boot time from /proc/uptime (operator states the sensor " \
                                                    "was powered together with the Pi)"
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        raise Refused(f"--sensor-power-on {text!r}: use an ISO time such as 2026-12-12T21:05:00 or 'boot'")
    if value.tzinfo is None:
        value = value.astimezone()          # local time of the Pi
    return value.astimezone(timezone.utc), "operator-provided time"


def reset_state(initial, model):
    """True when every inspected register still has its power-on reset value."""
    for name, value in initial.items():
        if name == "WHO_AM_I":
            continue
        expected = model.pwr_mgmt_1_reset if name == "PWR_MGMT_1" else 0
        if value != expected:
            return False
    return True


def thermal_start(args, initial, model, start_utc, uptime):
    power_on, source = parse_power_on(args.sensor_power_on, start_utc, uptime)
    age = (start_utc - power_on).total_seconds() if power_on else None
    untouched = reset_state(initial, model)
    label = args.start_condition
    if label == "cold":
        if power_on is None:
            raise Refused("--start-condition cold needs --sensor-power-on (time or 'boot'); without it the time "
                          "between power-on and recording start is unknown and the run cannot be called cold")
        if age < -5:
            raise Refused(f"--sensor-power-on is {-age:.0f} s in the future")
        if age > COLD_MAX_AGE_S:
            raise Refused(f"sensor powered {age:.0f} s before the start (> {COLD_MAX_AGE_S} s): it has warmed up; "
                          "record it as warm or unknown")
        if not untouched:
            raise Refused("the sensor registers are not at their power-on values: a program has configured it since "
                          "its power-on, so it has been running; not a cold start")
    if label == "cold":
        note = "Cold start: sensor registers at power-on values and recording started within " \
               f"{COLD_MAX_AGE_S} s of the stated power-on."
    elif power_on is None:
        note = "UNKNOWN time between sensor power-on and recording start (not provided)."
    else:
        note = f"Sensor powered {age:.0f} s before the recording start ({source})."
    return {
        "label": label,
        "label_source": "operator (--start-condition), checked against register state and power-on age",
        "sensor_power_on_utc": power_on.isoformat() if power_on else None,
        "sensor_power_on_source": source,
        "power_on_to_start_s": round(age, 1) if age is not None else None,
        "unpowered_before_min_stated": args.unpowered_before_min,
        "registers_at_power_on_values": untouched,
        "registers_at_power_on_values_meaning": (
            "True: no program wrote the configuration registers since the sensor's last power-on or reset "
            "(consistent with a fresh power-on, not a proof of one). False: the sensor had been configured "
            "and was very likely running before this recording."),
        "pi_uptime_s_at_start": uptime,
        "cold_label_rule": f"cold requires a stated power-on time, registers at power-on values and at most "
                           f"{COLD_MAX_AGE_S} s from power-on to start",
        "note": note,
    }


def experiment_dir(out_root, kind, tag, model, duration_s, now_local):
    base = f"{tag}_{model}_{schema.duration_label(duration_s)}_{now_local:%Y%m%d_%H%M%S}"
    folder = Path(out_root) / kind
    folder.mkdir(parents=True, exist_ok=True)
    for i in range(1, 100):
        name = base if i == 1 else f"{base}_{i}"
        try:
            (folder / name).mkdir()          # exclusive: never reuse or overwrite a folder
            return name, folder / name
        except FileExistsError:
            continue
    raise Refused(f"cannot create a unique folder for {base}")


# ---------------------------------------------------------------- the recording

class Recorder:
    def __init__(self, args):
        self.args = args
        self.stop_reason = None
        self.signal_name = None
        self.error = None
        self.exp_id = None
        self.exp_dir = None
        self.lock = None
        self.bus = None
        self.events = None
        self.writer = None
        self.reader = None
        self.file_handler = None
        self.write_run_files = not args.no_run_files
        self.closing_files = {}        # summary.json / checksums.sha256 -> the path this recorder wrote
        self.foreign_files = []        # closing files another program created during the recording (kept)
        self.stats = [Welford() for _ in range(7)]      # ax ay az temp gx gy gz (raw counts)
        self.temp_first = None
        self.temp_last = None

    # -- signals --
    def install_signals(self):
        def handler(signum, frame):
            name = signal.Signals(signum).name
            if self.signal_name is None:
                self.signal_name = name
                log.warning("%s received: stopping cleanly", name)
        for name in ("SIGINT", "SIGTERM", "SIGHUP"):
            if hasattr(signal, name):
                signal.signal(getattr(signal, name), handler)

    # -- run files (status for status.sh / stop.sh) --
    def status_file(self, data):
        if self.write_run_files:
            RUN_DIR.mkdir(exist_ok=True)
            write_json_atomic(CURRENT, data)

    def last_file(self, data):
        """run/last.json, and run/current.json removed, unless another recorder is running: its files are kept."""
        if not self.write_run_files:
            return
        RUN_DIR.mkdir(exist_ok=True)
        running, current = system_info.recorder_running()
        if running and current and current.get("pid") != os.getpid():
            write_json_atomic(REFUSED, data)
            return
        write_json_atomic(LAST, data)
        try:
            CURRENT.unlink()
        except FileNotFoundError:
            pass

    def refused_file(self, data):
        if self.write_run_files:
            RUN_DIR.mkdir(exist_ok=True)
            write_json_atomic(REFUSED, data)

    def closing_path(self, name):
        """Path for summary.json / checksums.sha256. They are created only by this recorder at the end; if
        another program created one meanwhile, that file is kept and this recorder writes beside it."""
        if name in self.closing_files:
            return self.closing_files[name]
        path = self.exp_dir / name
        if path.exists():
            stem, _, ext = name.partition(".")
            n = 1
            while (self.exp_dir / f"{stem}.recorder{'' if n == 1 else n}.{ext}").exists():
                n += 1
            alt = self.exp_dir / f"{stem}.recorder{'' if n == 1 else n}.{ext}"
            self.foreign_files.append(name)
            log.error("%s was created by another program during the recording: kept unchanged; this recorder "
                      "writes %s instead. The folder needs manual review.", name, alt.name)
            path = alt
        self.closing_files[name] = path
        return path

    # -- set-up --
    def open_sensor(self, cfg):
        sensor = cfg["sensor"]
        bus_number, address = int(sensor["bus"]), int(sensor["address"])
        if self.args.simulate:
            from drivers.simulated_mpu import SimulatedMPU
            self.bus = SimulatedMPU(who_am_i=int(self.args.sim_who_am_i, 16))
        else:
            self.lock = SensorLock(bus_number, address, label="acquisition.recorder")
            others = other_readers()
            if others:
                raise Refused("other programs read the IMU: " + "; ".join(others))
            self.bus = reg.open_smbus(bus_number)
        return reg.MPUDriver(self.bus, address)

    def run(self):
        args = self.args
        try:
            cfg = configuration.load(args.config)
            settings = configuration.settings(cfg)
        except (configuration.ConfigError, ValueError, KeyError, OSError) as error:
            raise Refused(f"configuration {args.config}: {error}")
        rec = cfg["recording"]
        if args.duration_s > float(rec["max_duration_s"]):
            raise Refused(f"duration {args.duration_s:g} s exceeds recording.max_duration_s")
        tag = (args.tag or rec["default_tag"]).upper()
        if not re.fullmatch(r"[A-Z0-9]{1,16}", tag):
            raise Refused("--tag: 1-16 characters A-Z or 0-9")
        kind = args.kind or rec["kind"]
        if not re.fullmatch(r"[a-z0-9_]{1,32}", kind):
            raise Refused("--kind: lower-case letters, digits, underscore")
        out_root = Path(args.out_root or rec["out_root"])
        if not out_root.is_absolute():
            out_root = ROOT / out_root

        driver = self.open_sensor(cfg)
        initial = driver.initial_state()                  # BEFORE any write
        who = initial["WHO_AM_I"]
        accepted = cfg["sensor"]["accepted_who_am_i"]
        if who not in accepted:
            raise Refused(f"WHO_AM_I {who:#04x} is not accepted by {cfg['_path']} "
                          f"({', '.join(f'{k:#04x}' for k in accepted)})")
        model = driver.identify(who)
        start_utc = system_info.utc_now()
        uptime = system_info.uptime_s()
        thermal = thermal_start(args, initial, model, start_utc, uptime)

        out_root.mkdir(parents=True, exist_ok=True)
        expected_bytes = args.duration_s * settings.sample_rate_hz * float(rec["bytes_per_row_estimate"])
        need = expected_bytes * float(rec["disk_safety_factor"]) + float(rec["min_free_bytes"])
        free_start = system_info.disk_free_bytes(out_root)
        if free_start < need:
            raise Refused(f"not enough disk space: {free_start / 1e9:.2f} GB free, {need / 1e9:.2f} GB needed")

        self.exp_id, self.exp_dir = experiment_dir(out_root, kind, tag, model.name, args.duration_s,
                                                    start_utc.astimezone())
        self.file_handler = logging.FileHandler(self.exp_dir / schema.LOG_NAME, mode="x", encoding="utf-8")
        self.file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(self.file_handler)
        log.info("experiment %s in %s", self.exp_id, self.exp_dir)
        log.info("sensor %s (WHO_AM_I %#04x), expected %s; label %s", model.name, who,
                 cfg["sensor"]["expected_model"], args.sensor_label or cfg["sensor"]["label"])
        if model.name != cfg["sensor"]["expected_model"]:
            log.warning("detected model %s differs from expected_model %s: the detected model's constants are "
                        "used and recorded", model.name, cfg["sensor"]["expected_model"])
        log.info("thermal start: %s", thermal["note"])
        self.events = EventLog(self.exp_dir / schema.EVENTS_NAME)
        self.events.emit("recording_created", experiment_id=self.exp_id, model=model.name,
                         initial_registers={k: f"{v:#04x}" for k, v in initial.items()})

        fingerprint = driver.fingerprint()
        result = driver.configure(settings, model)
        self.events.emit("sensor_configured", written={k: f"{v:#04x}" for k, v in result.written.items()},
                         readback={k: f"{v:#04x}" for k, v in result.readback.items()},
                         mismatches=result.mismatches)
        if result.mismatches:
            raise reg.SensorError("register read-back mismatch: " + "; ".join(result.mismatches))
        log.info("registers written and read back: %s",
                 ", ".join(f"{k}={v:#04x}" for k, v in result.readback.items()))

        scales = Scales(reg.ACCEL_LSB_PER_G[settings.accel_afs_sel], reg.GYRO_LSB_PER_DPS[settings.gyro_fs_sel],
                        model.temp_lsb_per_c, model.temp_offset_c)
        host = system_info.host_info(int(cfg["sensor"]["bus"]))
        anchor_start = system_info.clock_anchor()
        self.metadata = self.build_metadata(cfg, settings, model, who, initial, fingerprint, result, scales, host,
                                            thermal, start_utc, anchor_start, free_start)
        write_json_atomic(self.exp_dir / schema.METADATA_NAME, self.metadata)

        fifo = cfg["fifo"]
        self.writer = CsvWriter(self.exp_dir / schema.CSV_NAME, scales, self.events,
                                flush_interval_s=float(rec["flush_interval_s"]),
                                fsync_interval_s=float(rec["fsync_interval_s"]),
                                queue_batches=int(rec["writer_queue_batches"]),
                                put_timeout_s=float(rec["writer_put_timeout_s"]))
        self.writer.start()
        tsm = TimestampManager(settings.period_ns)
        self.reader = FifoReader(driver, settings, tsm, self.events,
                                 stall_timeout_s=float(fifo["stall_timeout_s"]),
                                 temp_jump_counts=int(fifo["temp_jump_counts"]),
                                 packets_per_block=int(fifo["packets_per_block"]))
        self.loop(cfg, settings, model, tsm, scales, out_root, free_start)
        return self.finish(cfg, settings, model, tsm, scales, out_root, free_start)

    def build_metadata(self, cfg, settings, model, who, initial, fingerprint, result, scales, host, thermal,
                       start_utc, anchor, free_start):
        args = self.args
        public = configuration.public(cfg)
        public["sensor"] = dict(public["sensor"], accepted_who_am_i={f"{k:#04x}": v for k, v in
                                                                      cfg["sensor"]["accepted_who_am_i"].items()})
        return {
            "format": schema.METADATA_FORMAT_VERSION,
            "data_format": schema.DATA_FORMAT_VERSION,
            "status": "recording",
            "experiment": {
                "id": self.exp_id, "tag": self.exp_id.split("_")[0], "kind": self.exp_dir.parent.name,
                "requested_duration_s": args.duration_s,
                "description": "Long-duration static raw IMU recording for noise characterization "
                               "(Allan deviation, PSD, temperature drift). No motion is intended.",
                "notes": args.notes,
                "simulated_sensor": bool(args.simulate),
            },
            "time": {
                "start_utc": start_utc.isoformat(), "start_local": start_utc.astimezone().isoformat(),
                "end_utc": None, "end_local": None,
                "clock_anchor_start": anchor, "clock_anchor_end": None,
                "clock": system_info.clock_status(),
                "timestamp_convention": schema.TIMESTAMP_CONVENTION,
            },
            "sensor": {
                "model_detected": model.name, "model_expected": cfg["sensor"]["expected_model"],
                "model_note": None if model.name == cfg["sensor"]["expected_model"] else
                f"WHO_AM_I {who:#04x} identifies an {model.name}-type die; the team refers to the board as "
                f"{cfg['sensor']['expected_model']}. {model.name} constants are used.",
                "who_am_i": f"{who:#04x}", "label": args.sensor_label or cfg["sensor"]["label"],
                "bus": int(cfg["sensor"]["bus"]), "address": f"{int(cfg['sensor']['address']):#04x}",
                "fingerprint": fingerprint,
                "initial_registers_before_any_write": {k: f"{v:#04x}" for k, v in initial.items()},
                "configuration": {
                    "smplrt_div": settings.smplrt_div, "dlpf_cfg": settings.dlpf_cfg,
                    "accel_dlpf_cfg_mpu6500": settings.accel_dlpf_cfg_mpu6500 if model.has_accel_config2 else None,
                    "gyro_fs_sel": settings.gyro_fs_sel, "accel_afs_sel": settings.accel_afs_sel,
                    "clock_source": settings.clock_source,
                    "accel_range_g": reg.ACCEL_RANGE_G[settings.accel_afs_sel],
                    "gyro_range_dps": reg.GYRO_RANGE_DPS[settings.gyro_fs_sel],
                    "fifo_en": f"{settings.fifo_en_value:#04x}",
                    "fifo_contents": "accel xyz, temperature, gyro xyz (14-byte packets, big-endian int16, "
                                     "register order 0x3B-0x48)",
                    "fifo_capacity_bytes": model.fifo_bytes,
                    "device_reset_before_configuration": True,
                },
                "registers_written": {k: f"{v:#04x}" for k, v in result.written.items()},
                "registers_readback": {k: f"{v:#04x}" for k, v in result.readback.items()},
                "readback_ok": not result.mismatches,
                "streaming_registers": {"FIFO_EN": f"{settings.fifo_en_value:#04x}",
                                        "USER_CTRL": f"{reg.USER_CTRL_FIFO_EN:#04x}"},
                "gyro_user_offset_registers_0x13_0x18": bytes(result.gyro_user_offsets).hex(),
                "filters": settings.filters(model),
                "temperature_formula": model.temp_formula,
                "rail_counts": list(reg.RAIL_COUNTS),
                "register_sources": list(model.sources),
            },
            "sampling": {
                "nominal_rate_hz": settings.sample_rate_hz, "nominal_period_ns": settings.period_ns,
                "effective_rate_hz": None, "effective_rate_note": "filled at the end from the FIFO sample count "
                                                                  "against the Pi clock (see summary.json timing)",
                "poll_interval_ms": cfg["fifo"]["poll_interval_ms"],
            },
            "units": scales.as_dict(),
            "processing": {
                "software_filtering": False, "calibration_correction": False, "bias_correction": False,
                "gravity_compensation": False,
                "statement": "raw_* columns are the sensor registers as read from the FIFO. SI columns are a pure "
                             "scale conversion with the datasheet sensitivities. No filter, offset, scale, "
                             "misalignment, temperature or gravity correction is applied by software. The sensor "
                             "was device-reset before configuration, so its gyro user offset registers are zero "
                             "(read back). Its hardware low-pass filters are active (sensor.filters).",
            },
            "calibration": {"status": "uncalibrated", "applied": None,
                            "note": "No calibration exists for this sensor in this pipeline yet. Calibrations "
                                    "derived later must be stored separately and never written into this folder."},
            "mounting": {
                "description": args.mounting or cfg["mounting"]["description"],
                "frame_note": cfg["mounting"]["frame_note"],
                "observed_gravity_axis": None,
            },
            "thermal_start": thermal,
            "software": {
                "name": "raptor-imu-acquisition", "version": __version__,
                "repository_path": "MehmetAliAkinci/raptor/IMU",
                "git": system_info.git_info(), "source_digest": system_info.source_digest(),
                "python": sys.version.split()[0],
                "command": " ".join([Path(sys.executable).name, "-m", "acquisition.recorder"] + sys.argv[1:]),
                "config_file": cfg["_path"],
                "config_sha256": hashlib.sha256(cfg["_text"].encode()).hexdigest(),
                "config": public,
            },
            "host": host,
            "storage": {"out_root": str(self.exp_dir.parent.parent), "free_bytes_at_start": free_start},
            "files": {
                schema.CSV_NAME: "samples (" + ",".join(schema.CSV_HEADER) + ")",
                schema.METADATA_NAME: "this file; rewritten once at the end with end time and effective rate",
                schema.SUMMARY_NAME: "written at the end: completeness, counters, gaps, statistics",
                schema.EVENTS_NAME: schema.EVENTS_FORMAT_VERSION,
                schema.LOG_NAME: "human-readable log",
                schema.CHECKSUMS_NAME: "SHA-256 of the files above, sha256sum -c format, written last",
            },
        }

    # -- the loop --
    def loop(self, cfg, settings, model, tsm, scales, out_root, free_start):
        rec, fifo = cfg["recording"], cfg["fifo"]
        poll_ns = int(float(fifo["poll_interval_ms"]) * 1e6)
        intervals = {k: int(float(rec[k]) * 1e9) for k in ("progress_interval_s", "status_interval_s",
                                                         "register_check_interval_s", "clock_anchor_interval_s",
                                                         "fsync_interval_s")}
        stop_free = float(rec["stop_free_bytes"])
        duration_ns = int(self.args.duration_s * 1e9)
        startup_ns = int(float(rec["startup_check_s"]) * 1e9)
        self.install_signals()
        self.reader.start()
        t0 = time.monotonic_ns()
        self.t0 = t0
        self.events.emit("recording_started", duration_s=self.args.duration_s, clock_anchor=system_info.clock_anchor())
        log.info("recording started: %g s, nominal %.1f Hz; stop with scripts/stop.sh", self.args.duration_s,
                 settings.sample_rate_hz)
        last = {k: t0 for k in intervals}
        window = []                                   # (time, samples) for the recent rate
        startup_checked = False
        next_poll = t0
        stats, temp_stats = self.stats, None
        while True:
            now = time.monotonic_ns()
            if self.signal_name:
                self.stop_reason = f"signal:{self.signal_name}"
                break
            if now - t0 >= duration_ns:
                self.stop_reason = "duration_reached"
                break
            rows = self.reader.poll()
            if rows:
                for row in rows:
                    for i, value in enumerate(row[3:]):
                        stats[i].add(value)
                if self.temp_first is None:
                    self.temp_first = rows[0][6]
                self.temp_last = rows[-1][6]
                self.writer.submit(rows)
            if self.writer.error:
                self.stop_reason = "write_error"
                break
            now = time.monotonic_ns()
            if not startup_checked and now - t0 >= startup_ns:
                startup_checked = True
                expected = (now - t0) / settings.period_ns
                if tsm.samples < 0.8 * expected:
                    self.stop_reason = "startup_check_failed"
                    self.error = f"only {tsm.samples} samples in the first {(now - t0) / 1e9:.1f} s " \
                                 f"(expected about {expected:.0f})"
                    log.error(self.error)
                    break
                log.info("startup check passed: %d samples in %.1f s", tsm.samples, (now - t0) / 1e9)
            if now - last["status_interval_s"] >= intervals["status_interval_s"]:
                last["status_interval_s"] = now
                window.append((now, tsm.samples))
                while len(window) > 2 and now - window[0][0] > 60e9:
                    window.pop(0)
                self.status_file(self.status(now, t0, duration_ns, tsm, scales, out_root, window, model))
            if now - last["progress_interval_s"] >= intervals["progress_interval_s"]:
                last["progress_interval_s"] = now
                free = system_info.disk_free_bytes(out_root)
                self.progress(now, t0, duration_ns, tsm, scales, free, window, model)
                if free < stop_free:
                    self.stop_reason = "disk_low"
                    log.error("free disk space %.2f GB below the stop limit: stopping", free / 1e9)
                    break
            if now - last["register_check_interval_s"] >= intervals["register_check_interval_s"]:
                last["register_check_interval_s"] = now
                self.reader.check_registers()
            if now - last["clock_anchor_interval_s"] >= intervals["clock_anchor_interval_s"]:
                last["clock_anchor_interval_s"] = now
                self.events.emit("clock_anchor", **system_info.clock_anchor(),
                                 cpu_temperature_c=system_info.cpu_temperature_c())
            if now - last["fsync_interval_s"] >= intervals["fsync_interval_s"]:
                last["fsync_interval_s"] = now
                self.events.sync()
            next_poll += poll_ns
            delay = next_poll - time.monotonic_ns()
            if delay > 0:
                time.sleep(delay / 1e9)
            elif delay < -poll_ns:
                next_poll = time.monotonic_ns()
        # Samples already in the FIFO belong to the recording.
        if self.stop_reason in ("duration_reached",) or self.stop_reason.startswith("signal"):
            rows = self.reader.poll()
            if rows:
                for row in rows:
                    for i, value in enumerate(row[3:]):
                        stats[i].add(value)
                self.temp_last = rows[-1][6]
                self.writer.submit(rows)
        self.t_end = time.monotonic_ns()
        self.reader.stop()

    def status(self, now, t0, duration_ns, tsm, scales, out_root, window, model):
        rate = None
        if len(window) >= 2 and window[-1][0] > window[0][0]:
            rate = (window[-1][1] - window[0][1]) / ((window[-1][0] - window[0][0]) / 1e9)
        s = self.reader.stats
        return {
            "state": "recording", "pid": os.getpid(), "boot_id": system_info.boot_id(),
            "experiment_id": self.exp_id, "dir": str(self.exp_dir),
            "started_utc": self.metadata["time"]["start_utc"],
            "updated_utc": system_info.utc_now().isoformat(timespec="seconds"),
            "elapsed_s": round((now - t0) / 1e9, 1), "duration_s": self.args.duration_s,
            "samples": tsm.samples, "rate_recent_hz": round(rate, 3) if rate else None,
            "estimated_missing_samples": tsm.estimated_missing, "gaps": tsm.gap_count,
            "fifo_overflows": s.overflows, "i2c_errors": s.i2c_error_total, "fifo_resets": sum(s.fifo_resets.values()),
            "fifo_max_bytes": s.fifo_max_bytes, "fifo_capacity_bytes": model.fifo_bytes,
            "saturated_samples": sum(s.saturation.values()),
            "writer_queue_depth": self.writer.queue.qsize(), "writer_dropped_rows": self.writer.dropped_rows,
            "rows_written": self.writer.rows_written,
            "temperature_c": round(scales.temperature_c(self.temp_last), 2) if self.temp_last is not None else None,
            "disk_free_bytes": system_info.disk_free_bytes(out_root),
            "cpu_temperature_c": system_info.cpu_temperature_c(),
        }

    def progress(self, now, t0, duration_ns, tsm, scales, free, window, model):
        s = self.reader.stats
        rate = None
        if len(window) >= 2 and window[-1][0] > window[0][0]:
            rate = (window[-1][1] - window[0][1]) / ((window[-1][0] - window[0][0]) / 1e9)
        elapsed = (now - t0) / 1e9
        temp = scales.temperature_c(self.temp_last) if self.temp_last is not None else float("nan")
        log.info("%s / %s  samples %d  rate %s Hz  missing~%d  overflows %d  i2c errors %d  FIFO max %d/%d B  "
                 "queue %d  temp %.2f C  free %.1f GB", hms(elapsed), hms(duration_ns / 1e9), tsm.samples,
                 f"{rate:.3f}" if rate else "-", tsm.estimated_missing, s.overflows, s.i2c_error_total,
                 s.fifo_max_bytes, model.fifo_bytes, self.writer.queue.qsize(), temp, free / 1e9)
        self.events.emit("progress", elapsed_s=round(elapsed, 1), samples=tsm.samples,
                         rate_recent_hz=round(rate, 4) if rate else None, estimated_missing=tsm.estimated_missing,
                         overflows=s.overflows, i2c_errors=s.i2c_error_total, fifo_max_bytes=s.fifo_max_bytes,
                         queue_depth=self.writer.queue.qsize(), rows_written=self.writer.rows_written,
                         temperature_c=round(temp, 3), disk_free_bytes=free,
                         cpu_temperature_c=system_info.cpu_temperature_c())

    # -- the end --
    def finish(self, cfg, settings, model, tsm, scales, out_root, free_start):
        finished = self.writer.finish(timeout=120)
        if not finished:
            self.error = (self.error or "") + " CSV writer did not finish within 120 s"
        end_utc = system_info.utc_now()
        anchor_end = system_info.clock_anchor()
        timing = tsm.report()
        reader = self.reader.stats.as_dict(model.fifo_bytes)
        writer = self.writer.report()
        complete = self.stop_reason == "duration_reached" and finished and writer["error"] is None
        loss = bool(timing["estimated_missing_samples"] or reader["fifo_overflows"] or writer["dropped_rows"]
                    or reader["discarded_packets"] or timing["gap_count"])
        verdict = ("clean" if complete and not loss else "complete_with_data_loss" if complete else "incomplete")
        channels = ("ax", "ay", "az", "temp", "gx", "gy", "gz")
        raw_stats = {c: w.result() for c, w in zip(channels, self.stats)}
        si = {}
        for c, w in zip(channels, self.stats):
            if c == "temp":
                si["temperature_c"] = w.result(1 / scales.temp_lsb_per_c, scales.temp_offset_c)
            elif c.startswith("a"):
                si[f"{c}_m_s2"] = w.result(scales.accel)
            else:
                si[f"{c}_rad_s"] = w.result(scales.gyro)
        gravity = None
        means = [self.stats[i].mean for i in range(3)] if self.stats[0].n else None
        if means:
            axis = max(range(3), key=lambda i: abs(means[i]))
            norm = math.sqrt(sum(m * m for m in means)) * scales.accel
            gravity = {"axis": ("+" if means[axis] > 0 else "-") + "xyz"[axis],
                       "mean_specific_force_m_s2": [round(m * scales.accel, 5) for m in means],
                       "norm_m_s2": round(norm, 5),
                       "note": "observed from the uncalibrated mean accelerometer output of this recording"}
        recorded_s = (self.t_end - self.t0) / 1e9
        free_end = system_info.disk_free_bytes(out_root)
        limitations = [
            "The MPU has no hardware timestamp: t_nominal_ns counts sensor samples; t_host_read_ns is a read time.",
            "Across a gap the number of lost samples is estimated from the Pi clock (about +-1 sample).",
            "Packet alignment is checked through the FIFO byte count and the temperature channel continuity; a "
            "misalignment that keeps the temperature plausible would not be detected.",
            "Data are uncalibrated: offsets, scale factors and axis misalignment are those of the sensor.",
        ]
        if model.name == "MPU6500":
            limitations.append("MPU6500 register facts were checked against the MPU-9250 register map (same register "
                               "set) because the MPU-6500 map could not be downloaded; FIFO size and temperature "
                               "constants also against the Linux driver.")
        if not complete:
            limitations.append("Recording incomplete: " + (self.stop_reason or "unknown") +
                               (f" ({self.error})" if self.error else ""))
        summary = {
            "format": schema.SUMMARY_FORMAT_VERSION,
            "experiment_id": self.exp_id,
            "complete": complete,
            "verdict": verdict,
            "stop_reason": self.stop_reason,
            "error": self.error,
            "requested_duration_s": self.args.duration_s,
            "recorded_duration_s": round(recorded_s, 3),
            "start_utc": self.metadata["time"]["start_utc"],
            "end_utc": end_utc.isoformat(),
            "samples_written": writer["rows_written"],
            "expected_samples_nominal": int(round(recorded_s * settings.sample_rate_hz)),
            "integrity": {
                "sample_id_continuous": writer["continuity_breaks"] == 0 and writer["dropped_rows"] == 0,
                "t_host_read_monotonic": timing["t_host_read_monotonic_violations"] == 0,
                "fifo_overflows": reader["fifo_overflows"],
                "i2c_errors": reader["i2c_errors"],
                "estimated_missing_samples": timing["estimated_missing_samples"],
                "gaps": timing["gap_count"],
                "writer_dropped_rows": writer["dropped_rows"],
                "discarded_misaligned_packets": reader["discarded_packets"],
                "partial_packet_count_observations": reader["partial_packet_count_observations"],
                "saturated_samples_by_axis": reader["saturated_samples_by_axis"],
                "sensor_reconfigurations": reader["sensor_reconfigurations"],
                "limitations": limitations,
            },
            "timing": timing,
            "reader": reader,
            "writer": writer,
            "statistics_raw_counts": raw_stats,
            "statistics_si": si,
            "temperature_c": {
                "first": scales.temperature_c(self.temp_first) if self.temp_first is not None else None,
                "last": scales.temperature_c(self.temp_last) if self.temp_last is not None else None,
                "min": si["temperature_c"]["min"] if si.get("temperature_c") else None,
                "max": si["temperature_c"]["max"] if si.get("temperature_c") else None,
            },
            "observed_gravity": gravity,
            "disk": {"free_bytes_start": free_start, "free_bytes_end": free_end},
            "host_end": {"cpu_temperature_c": system_info.cpu_temperature_c(),
                         "throttled": system_info.throttled(), "uptime_s": system_info.uptime_s()},
        }
        summary_path = self.closing_path(schema.SUMMARY_NAME)
        self.closing_path(schema.CHECKSUMS_NAME)          # decided now, so that the summary and the log tell
        if self.foreign_files:
            summary["foreign_files"] = {"files": list(self.foreign_files), "note": (
                "created by another program while this recording was running; kept unchanged; this recorder's "
                "own summary is " + summary_path.name)}
        write_json_atomic(summary_path, summary)
        md = self.metadata
        md["status"] = "finished" if complete else "stopped_early"
        md["time"]["end_utc"] = end_utc.isoformat()
        md["time"]["end_local"] = end_utc.astimezone().isoformat()
        md["time"]["clock_anchor_end"] = anchor_end
        md["sampling"]["effective_rate_hz"] = timing["effective_rate_hz_fit"]
        md["mounting"]["observed_gravity_axis"] = gravity["axis"] if gravity else None
        md["temperature_c"] = summary["temperature_c"]
        write_json_atomic(self.exp_dir / schema.METADATA_NAME, md)
        self.events.emit("recording_finished", complete=complete, verdict=verdict, stop_reason=self.stop_reason,
                         samples=writer["rows_written"])
        self.events.close()
        log.info("finished: %s, %s, %d samples in %.1f s, effective %.4f Hz, missing~%d, overflows %d, "
                 "i2c errors %d", verdict, self.stop_reason, writer["rows_written"], recorded_s,
                 timing["effective_rate_hz_fit"] or float("nan"), timing["estimated_missing_samples"],
                 reader["fifo_overflows"], reader["i2c_errors"])
        self.close_log()
        self.write_checksums()
        print(f"checksums written: {self.closing_files[schema.CHECKSUMS_NAME]}", flush=True)
        self.last_file({"experiment_id": self.exp_id, "dir": str(self.exp_dir), "pid": os.getpid(),
                        "complete": complete, "verdict": verdict, "stop_reason": self.stop_reason,
                        "error": self.error, "end_utc": end_utc.isoformat(), "samples": writer["rows_written"]})
        if complete:
            return EXIT_OK
        return EXIT_STOPPED if self.stop_reason.startswith("signal") or self.stop_reason == "disk_low" else EXIT_ERROR

    def close_log(self):
        if self.file_handler:
            log.removeHandler(self.file_handler)
            self.file_handler.close()
            self.file_handler = None

    def write_checksums(self):
        names = list(schema.DATASET_FILES)
        own_summary = self.closing_files.get(schema.SUMMARY_NAME)
        if own_summary is not None and own_summary.name != schema.SUMMARY_NAME:
            names.append(own_summary.name)
        lines = [f"{sha256_file(self.exp_dir / n)}  {n}\n" for n in names if (self.exp_dir / n).exists()]
        target = self.closing_path(schema.CHECKSUMS_NAME)
        with open(target, "x", encoding="ascii", newline="\n") as f:
            f.writelines(lines)
            f.flush()
            os.fsync(f.fileno())

    def fail(self, message):
        """Close what is open after an error so that the partial recording stays usable."""
        self.error = message
        if self.reader:
            self.reader.stop()
        if self.writer and self.writer.is_alive():
            self.writer.finish(timeout=60)
        if self.exp_dir is None:
            return
        summary = {
            "format": schema.SUMMARY_FORMAT_VERSION, "experiment_id": self.exp_id, "complete": False,
            "verdict": "incomplete", "stop_reason": "error", "error": message,
            "samples_written": self.writer.rows_written if self.writer else 0,
            "writer": self.writer.report() if self.writer else None,
            "reader": self.reader.stats.as_dict(self.reader.model.fifo_bytes) if self.reader else None,
            "timing": self.reader.ts.report() if self.reader else None,
            "end_utc": system_info.utc_now().isoformat(),
        }
        try:
            write_json_atomic(self.closing_path(schema.SUMMARY_NAME), summary)
            if self.events:
                self.events.emit("recording_failed", level="error", error=message)
                self.events.close()
            log.error("recording failed: %s", message)
            self.close_log()
            if schema.CHECKSUMS_NAME not in self.closing_files or not self.closing_files[schema.CHECKSUMS_NAME].exists():
                self.write_checksums()
        except Exception as error:      # keep the original error visible
            print(f"could not close the recording cleanly: {error}", file=sys.stderr)

    def cleanup(self):
        if self.bus is not None:
            try:
                self.bus.close()
            except Exception:
                pass
        if self.lock:
            self.lock.release()


def hms(seconds):
    seconds = int(seconds)
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def main(argv=None):
    args = parse_args(argv)
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(console)
    log.setLevel(logging.INFO)
    log.propagate = False
    recorder = Recorder(args)
    code = EXIT_ERROR
    try:
        code = recorder.run()
    except Refused as refused:
        log.error("REFUSED: %s", refused)
        code = EXIT_REFUSED
        recorder.refused_file({"experiment_id": recorder.exp_id, "pid": os.getpid(), "complete": False,
                               "verdict": "refused", "stop_reason": "refused", "error": str(refused),
                               "end_utc": system_info.utc_now().isoformat()})
        if recorder.exp_dir:
            recorder.fail(f"refused: {refused}")
    except SensorBusy as busy:
        log.error("REFUSED: %s", busy)
        code = EXIT_REFUSED
        recorder.refused_file({"experiment_id": None, "pid": os.getpid(), "complete": False, "verdict": "refused",
                               "stop_reason": "sensor_busy", "error": str(busy),
                               "end_utc": system_info.utc_now().isoformat()})
    except BaseException as error:
        import traceback
        message = f"{type(error).__name__}: {error}"
        log.error("ERROR: %s\n%s", message, traceback.format_exc())
        recorder.fail(message)
        recorder.last_file({"experiment_id": recorder.exp_id, "dir": str(recorder.exp_dir) if recorder.exp_dir else None,
                            "pid": os.getpid(), "complete": False, "verdict": "incomplete", "stop_reason": "error",
                            "error": message, "end_utc": system_info.utc_now().isoformat()})
        code = EXIT_ERROR
    finally:
        recorder.cleanup()
        recorder.close_log()
        log.removeHandler(console)
    return code


if __name__ == "__main__":
    sys.exit(main())
