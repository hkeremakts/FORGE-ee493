"""events.log: one JSON object per line, machine-readable. Thread-safe and bounded.

Every line has t_host_ns (CLOCK_MONOTONIC), utc, kind and level. A kind that repeats (an I2C error storm)
is written individually only `per_kind_limit` times; after that the repeats are counted and one
'suppressed_events' line per minute says how many of which kind were not written. The counters in
summary.json are complete regardless.
"""
from datetime import datetime, timezone
import json
import os
import threading
import time


class EventLog:
    def __init__(self, path, clock=time.monotonic_ns, per_kind_limit=200, summary_interval_s=60):
        self.path = path
        self.clock = clock
        self.lock = threading.Lock()
        self.file = open(path, "x", encoding="utf-8", newline="\n") if path else None
        self.limit = per_kind_limit
        self.counts = {}
        self.suppressed = {}
        self.summary_ns = int(summary_interval_s * 1e9)
        self.last_summary = clock()
        self.listeners = []

    def emit(self, kind, level="info", **fields):
        now = self.clock()
        with self.lock:
            n = self.counts.get(kind, 0) + 1
            self.counts[kind] = n
            if n > self.limit:
                self.suppressed[kind] = self.suppressed.get(kind, 0) + 1
                self._maybe_summary(now)
                return
            self._write(now, kind, level, fields)
            self._maybe_summary(now)
        for listener in self.listeners:
            listener(kind, level, fields)

    def _maybe_summary(self, now):
        if self.suppressed and now - self.last_summary >= self.summary_ns:
            self._write(now, "suppressed_events", "warning", {"counts": dict(self.suppressed)})
            self.suppressed.clear()
            self.last_summary = now

    def _write(self, now, kind, level, fields):
        record = {"t_host_ns": now, "utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                  "kind": kind, "level": level}
        record.update(fields)
        if self.file:
            self.file.write(json.dumps(record, ensure_ascii=True, default=str) + "\n")
            self.file.flush()

    def sync(self):
        with self.lock:
            if self.file:
                self.file.flush()
                os.fsync(self.file.fileno())

    def close(self):
        with self.lock:
            if self.suppressed:
                self._write(self.clock(), "suppressed_events", "warning", {"counts": dict(self.suppressed)})
                self.suppressed.clear()
            if self.file:
                self.file.flush()
                os.fsync(self.file.fileno())
                self.file.close()
                self.file = None
