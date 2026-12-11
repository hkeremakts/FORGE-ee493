"""Writes imu_raw.csv on its own thread so that disk stalls never delay the FIFO reads.

The reader hands over batches of rows through a bounded queue. Memory is bounded by `queue_batches`.
If the disk stops for so long that the queue is full, the reader waits at most `put_timeout_s` (the FIFO
keeps collecting meanwhile) and then DROPS that batch: the dropped sample_ids are logged, counted and leave
a visible hole in sample_id. Data is flushed to the OS every `flush_interval_s` and forced to the card with
fsync every `fsync_interval_s`, so a power cut loses at most that much plus a possibly cut last line.
The file is opened with mode "x": an existing file is never overwritten.
"""
import os
import queue
import threading
import time

from acquisition.schema import CSV_HEADER

_STOP = object()


class CsvWriter(threading.Thread):
    def __init__(self, path, scales, events, flush_interval_s=1.0, fsync_interval_s=10.0,
                 queue_batches=6000, put_timeout_s=0.1):
        super().__init__(name="csv-writer", daemon=True)
        self.path = path
        self.scales = scales
        self.events = events
        self.flush_ns = int(flush_interval_s * 1e9)
        self.fsync_ns = int(fsync_interval_s * 1e9)
        self.put_timeout = put_timeout_s
        self.queue = queue.Queue(maxsize=queue_batches)
        self.file = open(path, "x", encoding="ascii", newline="", buffering=1 << 20)
        self.file.write(",".join(CSV_HEADER) + "\n")
        self.rows_written = 0
        self.bytes_written = 0
        self.last_sample_id = None
        self.continuity_breaks = 0
        self.dropped_batches = 0
        self.dropped_rows = 0
        self.dropped_ranges = []
        self.max_queue_depth = 0
        self.flushes = 0
        self.fsyncs = 0
        self.max_write_ms = 0.0
        self.max_fsync_ms = 0.0
        self.error = None

    # -- reader side --
    def submit(self, rows):
        """Queue a batch. False if it had to be dropped (queue full, or the writer failed)."""
        if self.error is not None:
            return False
        try:
            self.queue.put(rows, timeout=self.put_timeout)
        except queue.Full:
            self.dropped_batches += 1
            self.dropped_rows += len(rows)
            first, last = rows[0][0], rows[-1][0]
            if len(self.dropped_ranges) < 1000:
                self.dropped_ranges.append([first, last])
            self.events.emit("writer_backlog_drop", level="error", first_sample_id=first, last_sample_id=last,
                             rows=len(rows), queue_depth=self.queue.qsize())
            return False
        depth = self.queue.qsize()
        if depth > self.max_queue_depth:
            self.max_queue_depth = depth
        return True

    def finish(self, timeout=60.0):
        """Write everything queued, fsync, close. Returns True when the thread ended."""
        while True:
            try:
                self.queue.put(_STOP, timeout=1.0)
                break
            except queue.Full:
                if not self.is_alive():
                    break
        self.join(timeout)
        return not self.is_alive()

    # -- writer thread --
    def run(self):
        last_flush = last_sync = time.monotonic_ns()
        line = self.scales.line
        try:
            while True:
                try:
                    batch = self.queue.get(timeout=0.25)
                except queue.Empty:
                    batch = None
                if batch is _STOP:
                    break
                if batch:
                    t0 = time.monotonic_ns()
                    text = "".join(line(*row) for row in batch)
                    self.file.write(text)
                    self.max_write_ms = max(self.max_write_ms, (time.monotonic_ns() - t0) / 1e6)
                    self.bytes_written += len(text)
                    first = batch[0][0]
                    if self.last_sample_id is not None and first != self.last_sample_id + 1:
                        self.continuity_breaks += 1
                    self.last_sample_id = batch[-1][0]
                    self.rows_written += len(batch)
                now = time.monotonic_ns()
                if now - last_flush >= self.flush_ns:
                    self.file.flush()
                    self.flushes += 1
                    last_flush = now
                if now - last_sync >= self.fsync_ns:
                    t0 = time.monotonic_ns()
                    os.fsync(self.file.fileno())
                    self.max_fsync_ms = max(self.max_fsync_ms, (time.monotonic_ns() - t0) / 1e6)
                    self.fsyncs += 1
                    last_sync = time.monotonic_ns()
            self.file.flush()
            os.fsync(self.file.fileno())
            self.fsyncs += 1
        except BaseException as error:          # disk full, I/O error: the reader stops the recording
            self.error = f"{type(error).__name__}: {error}"
            self.events.emit("writer_error", level="error", error=self.error)
        finally:
            try:
                self.file.close()
            except OSError as error:
                self.error = self.error or f"close: {error}"

    def report(self):
        return {
            "rows_written": self.rows_written, "bytes_written_excluding_header": self.bytes_written,
            "last_sample_id_written": self.last_sample_id, "continuity_breaks": self.continuity_breaks,
            "dropped_batches": self.dropped_batches, "dropped_rows": self.dropped_rows,
            "dropped_sample_id_ranges": self.dropped_ranges, "max_queue_depth_batches": self.max_queue_depth,
            "queue_capacity_batches": self.queue.maxsize, "flushes": self.flushes, "fsyncs": self.fsyncs,
            "max_write_ms": round(self.max_write_ms, 3), "max_fsync_ms": round(self.max_fsync_ms, 3),
            "error": self.error,
        }
