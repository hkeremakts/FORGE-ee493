"""Raw recordings of one or two inertial sensors on one clock: reader threads, files, loading. Standard library only.

No position is computed here, so no estimator fault can stop a recording. One folder per recording:

    session.json    sensors (identity label, registers, scales), clock, what the times mean, counters, ``complete``
    mpu.csv lis.csv the sensors' register values as integers, never scaled, filtered, resampled or filled in
    events.jsonl    link up/down, read errors, sensor state every 2 s (temperature), markers, phases

Each sensor has its own thread and file: one that fails is reported, tried again and does not hold up the other.
All times are time.monotonic_ns() of the computer that reads the sensors. They are READING times; load() estimates
sampling times from them and says how (``time_source``). See LIS2DW12.md for the columns.
"""
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import queue
import sys
import threading
import time

from lis2dw12 import LIS2DW12, sample_times

SCHEMA = "raptor-raw-imu/1"
CHECK_S = 2.0                # s between two state events of a sensor
MAX_FAILURES = 20            # read errors in a row before the sensor is opened again
REOPEN_S = 0.5
FROZEN = 25                  # identical MPU readings in a row: its noise makes that impossible while it measures
RECENT = 400
HERE = Path(__file__).resolve().parent

# MPU6500 / MPU9255 accelerometer filter A_DLPF_CFG: 3 dB bandwidth in Hz and delay in ms, see live.py.
MPU_ACCEL_FILTER = {0: (460, 1.94), 1: (184, 5.80), 2: (92, 7.80), 3: (41, 11.80), 4: (20, 19.80), 5: (10, 35.70),
                    6: (5, 66.96), 7: (460, 1.94)}


class MpuSource:
    """live.MPU as a source of raw counts: the same set-up and register read-back."""
    kind = "mpu"
    columns = ("seq", "read_start_ns", "read_end_ns", "ax", "ay", "az", "temp", "gx", "gy", "gz")
    period_s = 0.01              # 100 Hz, as live.py and fusion

    def __init__(self, accel_dlpf=3, clock=time.monotonic_ns):
        from live import MPU
        self.clock, self.imu, self.last, self.repeats = clock, MPU(accel_dlpf), None, 0
        if self.imu.warnings:        # live.py only warns; a calibration with unknown settings is worth nothing
            self.imu.close()
            raise RuntimeError("; ".join(self.imu.warnings))

    def description(self):
        out = dict(self.imu.description(), kind=self.kind)
        filter_bits = out["readback"].get("ACCEL_CONFIG2")
        known = out["who_am_i"] != "0x68" and filter_bits is not None
        bandwidth, delay = MPU_ACCEL_FILTER[int(filter_bits, 16) & 7] if known else (None, None)
        return dict(out, range_g=2, acc_g_per_count=1 / 16384, count_shift=0, acc_rail_counts=[-32768, 32767],
                    gyro_range_dps=250, gyro_dps_per_count=1 / 131, gyro_rail_counts=[-32768, 32767],
                    nominal_rate_hz=1 / self.period_s, accel_bandwidth_hz=bandwidth, accel_delay_ms=delay,
                    time_source="pi_monotonic_read: start and end of the register read, NOT the sampling time; the "
                                "sensor samples by itself at 1 kHz, so a value is up to 1 ms old, plus the delay of "
                                "its filter")

    def poll(self):
        start = self.clock()
        counts = self.imu.read_counts()
        end = self.clock()
        self.repeats = self.repeats + 1 if counts == self.last else 0
        self.last = counts
        if self.repeats >= FROZEN:
            raise OSError(f"IMU {FROZEN} kez aynı değeri verdi: ölçmüyor (besleme kesintisi?)")
        return [(start, end, *counts)]

    def check(self):
        raw = self.last[3] if self.last else None
        # MPU6500: 333.87 counts per deg C and 21 deg C at 0 (constants of the Linux driver inv_mpu6050).
        known = raw is not None and self.imu.name == "MPU6500"
        return {"temp_raw": raw, "temp_c": round(raw / 333.87 + 21, 2) if known else None}

    def close(self):
        self.imu.close()


def saturated(row, columns, description):
    """Whether a value is at the end of the measuring range: the true one is at least this, not equal to it."""
    at, shift = columns.index("ax"), description["count_shift"]
    low, high = description["acc_rail_counts"]
    if any(not low < v >> shift < high for v in row[at:at + 3]):
        return True
    if "gx" not in columns:
        return False
    at, (low, high) = columns.index("gx"), description["gyro_rail_counts"]
    return any(not low < v < high for v in row[at:at + 3])


class Reader:
    """Reads one sensor over and over. step() is one cycle; start() runs the cycles in a thread.

    open_source() returns an object like MpuSource or LIS2DW12. Rows go to ``sink(name, rows)``, events to
    ``on_event(name, what, fields)``. A sensor that cannot be opened or read is tried again every REOPEN_S.
    """

    def __init__(self, name, open_source, clock=time.monotonic_ns):
        self.name, self.open_source, self.clock = name, open_source, clock
        self.source = self.description = self.sink = self.on_event = None
        self.state, self.error = "starting", ""
        self.columns = None
        self.seq = self.failures = 0
        self.due = self.checked = None
        self.stats = dict.fromkeys(("rows", "read_errors", "late_cycles", "opened", "lost", "discontinuities",
                                    "saturated"), 0)
        self.recent = ()             # the last RECENT rows, replaced as a whole
        self.stopping, self.thread = threading.Event(), None

    def event(self, what, **fields):
        on_event = self.on_event           # the recording may end between the check and the call
        if on_event is not None:
            on_event(self.name, what, fields)

    def _down(self, text):
        if self.source is not None:
            self.stats["lost"] += 1
            try:
                self.source.close()
            except OSError:
                pass
            self.source = None
        if (self.state, self.error) != ("down", text):
            self.state, self.error = "down", text
            self.event("down", text=text)
        return self.clock() + int(REOPEN_S * 1e9)

    def step(self):
        """Open the sensor, or read it once. Returns when (ns) the next step is due."""
        now = self.clock()
        if self.source is None:
            try:
                self.source = self.open_source()
                self.description = self.source.description()
            except (OSError, RuntimeError, ImportError) as error:
                return self._down(f"{type(error).__name__}: {error}")
            self.columns = self.source.columns
            self.stats["opened"] += 1
            self.state, self.error, self.failures = "up", "", 0
            self.due = self.checked = self.clock()
            self.event("up", description=self.description)
            return self.due
        try:
            rows = self.source.poll()
            self.failures = 0
            if now - self.checked > CHECK_S * 1e9:
                self.checked = now
                self.event("state", **self.source.check())
        except OSError as error:
            rows = []
            self.stats["read_errors"] += 1
            self.failures += 1
            self.event("read_error", text=str(error))
            if self.failures >= MAX_FAILURES or not getattr(error, "errno", None):
                return self._down(str(error))       # without errno: the source itself says that it does not measure
        except RuntimeError as error:
            return self._down(str(error))
        if rows:
            self._deliver(rows)
        self.due += int(self.source.period_s * 1e9)
        now = self.clock()
        if self.due < now:                          # late: carry on from here instead of catching up, as live.py
            self.stats["late_cycles"] += 1
            self.due = now
        return self.due

    def _deliver(self, rows):
        numbered = []
        for row in rows:
            self.seq += 1
            numbered.append((self.seq, *row))
            self.stats["saturated"] += saturated(numbered[-1], self.columns, self.description)
            self.stats["discontinuities"] += bool(self.source.kind == "lis" and row[4])
        self.stats["rows"] += len(rows)
        self.recent = (self.recent + tuple(numbered))[-RECENT:]
        sink = self.sink
        if sink is not None:
            sink(self.name, numbered)

    # ---- thread
    def start(self):
        self.thread = threading.Thread(target=self._run, name=f"{self.name}-reader", daemon=True)
        self.thread.start()

    def _run(self):
        while not self.stopping.is_set():
            try:
                due = self.step()
            except Exception as error:       # noqa: BLE001 - a fault in the program is reported like one in the sensor
                due = self._down(f"unexpected {type(error).__name__}: {error}")
            delay = (due - self.clock()) / 1e9
            if delay > 0:
                time.sleep(delay) if delay < 0.1 else self.stopping.wait(delay)
        if self.source is not None:
            self.source.close()

    def stop(self):
        self.stopping.set()
        if self.thread is not None:
            self.thread.join(timeout=3)          # the thread closes the sensor
        elif self.source is not None:
            self.source.close()
            self.source = None


def write_json(path, document):
    """Replace the file in one step, so that it is never half written."""
    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    with open(temporary, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(document, indent=2, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporary, path)


def new_folder(root, name):
    """root/name_<date>_<time>, never an existing one (the Pi has no battery-backed clock)."""
    base = Path(root) / f"{name}_{time.strftime('%Y%m%d_%H%M%S')}"
    for number in range(1, 1000):
        folder = base if number == 1 else base.with_name(f"{base.name}_{number}")
        try:
            folder.mkdir(parents=True)
            return folder
        except FileExistsError:
            continue
    raise FileExistsError(f"{base}: no free name")


def open_readers(wanted, clock=time.monotonic_ns, mpu=None, lis=None):
    """One Reader per name in ``wanted`` ("mpu", "lis"); mpu, lis: options of MpuSource and LIS2DW12."""
    sources = {"mpu": (MpuSource, mpu), "lis": (LIS2DW12, lis)}
    return [Reader(name, lambda name=name: sources[name][0](clock=clock, **(sources[name][1] or {})), clock)
            for name in wanted]


def software():
    files = sorted(HERE.glob("*.py"))
    digest = hashlib.sha256(b"".join(f.name.encode() + b"\0" + f.read_bytes() for f in files))
    return {"sources_sha256": digest.hexdigest()[:16], "python": sys.version.split()[0], "platform": platform.platform()}


class Recording:
    """Writes what the readers deliver between creation and finish(). Reader threads only queue; one thread writes."""

    def __init__(self, folder, readers, labels, meta=None, synthetic=False, clock=time.monotonic_ns, threaded=True):
        """folder: an empty one. labels: {sensor: the user's name for this very part}."""
        self.folder, self.readers, self.labels, self.clock = Path(folder), readers, labels, clock
        self.meta = dict(meta or {}, schema=SCHEMA, synthetic=bool(synthetic), name=self.folder.name,
                         started_local=time.strftime("%Y-%m-%dT%H:%M:%S%z"), started_ns=clock(), complete=False,
                         clock="time.monotonic_ns of the recording computer, one clock for all sensors",
                         software=software())
        self.errors, self.files, self.headers = [], {}, set()
        self.rows = dict.fromkeys((r.name for r in readers), 0)
        self.before = {r.name: dict(r.stats) for r in readers}
        self.lock = threading.Lock()
        self._save()
        self.queue = queue.SimpleQueue()
        self.thread = threading.Thread(target=self._write, name="raw-writer", daemon=True) if threaded else None
        if self.thread:
            self.thread.start()
        for reader in readers:
            reader.on_event = self.event
            self.event(reader.name, "recording_started", {"state": reader.state, "error": reader.error})
            reader.sink = self._rows

    def event(self, sensor, what, fields=None):
        self.queue.put(("events.jsonl", json.dumps({"t_ns": self.clock(), "sensor": sensor, "what": what,
                                                    **(fields or {})}, ensure_ascii=False) + "\n"))

    def _rows(self, sensor, rows):
        self.queue.put((sensor, rows))

    def _write(self):
        flushed = time.monotonic()
        running = True
        while running:
            try:
                running = self._write_one(self.queue.get(timeout=0.25))
            except queue.Empty:
                pass
            if time.monotonic() - flushed > 0.25 or not running:
                flushed = time.monotonic()
                for f in self.files.values():
                    self._guarded(f.flush)

    def _write_one(self, item):
        if item is None:
            return False
        name, content = item
        self._guarded(self._append, name, content)
        return True

    def _append(self, name, content):
        if isinstance(content, str):
            text = content
        else:
            buffer = io.StringIO()
            writer = csv.writer(buffer, lineterminator="\n")
            if name not in self.headers:
                self.headers.add(name)
                writer.writerow(next(r.columns for r in self.readers if r.name == name))
            writer.writerows(content)
            self.rows[name] += len(content)
            text, name = buffer.getvalue(), name + ".csv"
        if name not in self.files:
            self.files[name] = open(self.folder / name, "x", encoding="utf-8", newline="")
        self.files[name].write(text)

    def _guarded(self, action, *args):
        try:
            action(*args)
        except (OSError, ValueError) as error:       # disk full or removed: say so, keep reading
            if str(error) not in self.errors and len(self.errors) < 20:
                self.errors.append(str(error))

    def _save(self, **fields):
        with self.lock:
            self.meta.update(fields, write_errors=list(self.errors), sensors={
                r.name: {"id": self.labels.get(r.name), "state": r.state, "error": r.error, "rows": self.rows[r.name],
                         "counters": {k: v - self.before[r.name][k] for k, v in r.stats.items()},
                         "description": r.description} for r in self.readers})
            write_json(self.folder / "session.json", self.meta)

    def finish(self, reason="", complete=True, **fields):
        for reader in self.readers:
            reader.sink = reader.on_event = None
        self.queue.put(None)
        if self.thread:
            self.thread.join(timeout=30)
        else:
            while self._write_one(self.queue.get()):
                pass
        for f in self.files.values():
            self._guarded(f.flush)
            self._guarded(os.fsync, f.fileno())
            f.close()
        self._save(complete=complete and not self.errors, end_reason=reason, ended_ns=self.clock(), **fields)


# ---- reading back
class SensorData:
    """One sensor of a recording. ``rows`` are the integers of the file; everything else is derived from them."""

    def __init__(self, name, entry, columns, rows, problems):
        self.name, self.id, self.description = name, entry.get("id"), entry.get("description") or {}
        self.entry, self.columns, self.rows, self.problems = entry, columns, rows, problems
        d = self.description
        first = columns.index("ax")
        if d.get("kind") == "lis":
            self.times_ns, self.timing = sample_times([row[1:] for row in rows], d["nominal_rate_hz"])
            self.times_ns = [round(t) for t in self.times_ns]
            self.breaks = [i for i, row in enumerate(rows) if i and row[columns.index("discontinuity")]]
        else:
            self.times_ns = [(row[1] + row[2]) // 2 for row in rows]
            span = self.times_ns[-1] - self.times_ns[0] if len(rows) > 1 else 0
            self.timing = {"rate_hz": 1e9 * (len(rows) - 1) / span if span else None, "half_width_ms": None}
            self.breaks = []
        shift, scale = d["count_shift"], d["acc_g_per_count"]
        self.acc_g = [tuple((v >> shift) * scale for v in row[first:first + 3]) for row in rows]
        self.saturated = [i for i, row in enumerate(rows) if saturated(row, columns, d)]
        self.gyro_dps = None
        if "gx" in columns:
            at, scale = columns.index("gx"), d["gyro_dps_per_count"]
            self.gyro_dps = [tuple(v * scale for v in row[at:at + 3]) for row in rows]


def _read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        columns, rows, problems = next(reader, None), [], []
        if not columns:
            return [], [], [f"{path.name}: empty"]
        text_at = columns.index("discontinuity") if "discontinuity" in columns else None
        for row in reader:
            try:
                if len(row) != len(columns):
                    raise ValueError
                rows.append(tuple(v if i == text_at else int(v) for i, v in enumerate(row)))
            except ValueError:
                if next(reader, None) is not None:
                    raise ValueError(f"{path.name}: bad row at line {reader.line_num - 1}") from None
                problems.append(f"{path.name}: the last line was cut off and left out")
    return columns, rows, problems


def load(folder):
    """(metadata, {sensor: SensorData}, events). A sensor without any sample is missing from the dictionary."""
    folder = Path(folder)
    meta = json.loads((folder / "session.json").read_text(encoding="utf-8"))
    if meta.get("schema") != SCHEMA:
        raise ValueError(f"{folder.name}: schema {meta.get('schema')!r}, expected {SCHEMA}")
    events = []
    if (folder / "events.jsonl").is_file():
        for line in (folder / "events.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                events.append(json.loads(line))
            except ValueError:
                pass                                     # cut off by a power loss
    sensors = {}
    for name, entry in meta["sensors"].items():
        if not (folder / f"{name}.csv").is_file():
            continue
        if not entry.get("description"):                 # the sensor came up later and the program was killed
            entry["description"] = next((e["description"] for e in reversed(events)
                                         if e["sensor"] == name and e["what"] == "up"), None)
        columns, rows, problems = _read_csv(folder / f"{name}.csv")
        if rows and entry["description"]:
            sensors[name] = SensorData(name, entry, columns, rows, problems)
    return meta, sensors, events
