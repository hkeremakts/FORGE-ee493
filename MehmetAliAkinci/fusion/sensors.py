"""Sensor reader threads. Each one only reads, timestamps and hands events on; it never waits for the
estimator, the recorder or the browser (``emit`` must not block; see runtime.Inbox).

IMU: the existing MPU driver of imu_odometry/live.py (register set-up with read-back, WHO_AM_I) is reused.
UWB: the existing communication.serial_source.SerialSource is the only reader of the tag's serial port and
the only parser (communication.protocol). This module only stamps the Pi receive time on what it yields.
"""
import threading
import time

from . import paths  # noqa: F401  (makes the UWB and IMU code importable)
from .timebase import imu_event, link_event, uwb_event


class ImuReader(threading.Thread):
    """Reads the IMU every ``period_s`` on the monotonic clock. A late cycle is not caught up (as live.py).

    open_imu() returns an object with read() -> (ax, ay, az g, gx, gy, gz deg/s), description() and close().
    After ``max_failures`` consecutive read errors the link is reported down and the sensor is re-opened
    (registers written again) every ``reopen_s`` until it answers.
    """

    def __init__(self, open_imu, emit, period_s=0.01, max_failures=20, reopen_s=0.5, latency_ns=0,
                 clock=time.monotonic_ns, sleep=time.sleep):
        super().__init__(name='imu-reader', daemon=True)
        self.open_imu, self.emit, self.period_s = open_imu, emit, period_s
        self.max_failures, self.reopen_s, self.latency_ns = max_failures, reopen_s, latency_ns
        self.clock, self.sleep = clock, sleep
        self.stopping = threading.Event()
        self.imu, self.description = None, None
        self.seq = self.link_seq = 0
        self.stats = {'samples': 0, 'read_errors': 0, 'late_cycles': 0, 'reopened': 0, 'state': 'starting',
                      'last_error': ''}

    def _link(self, state, text='', info=None):
        self.link_seq += 1
        self.stats['state'] = state
        self.emit(link_event('imu_link', self.link_seq, self.clock(), state, text, info))

    def _open(self):
        try:
            self.imu = self.open_imu()
            self.description = self.imu.description()
            self.stats['range_g'] = (self.description or {}).get('range_g')
        except (OSError, ImportError, RuntimeError) as exc:
            self.imu = None
            self.stats['last_error'] = str(exc)
            return False
        self._link('up', '', self.description)
        return True

    def run(self):
        failures = 0
        if not self._open():
            self._link('down', self.stats['last_error'])
        due = time.monotonic()
        while not self.stopping.is_set():
            if self.imu is None:
                if self.stopping.wait(self.reopen_s):
                    break
                if self._open():
                    self.stats['reopened'] += 1
                    failures = 0
                    due = time.monotonic()
                continue
            start = self.clock()
            try:
                reading = self.imu.read()
            except OSError as exc:
                self.stats['read_errors'] += 1
                self.stats['last_error'] = str(exc)
                failures += 1
                if failures >= self.max_failures:
                    self._close_imu()
                    self._link('down', f'{failures} reads failed in a row: {exc}')
                    continue
            else:
                end = self.clock()
                failures = 0
                self.seq += 1
                self.stats['samples'] += 1
                event = imu_event(self.seq, start, end, reading[:3], reading[3:6], self.latency_ns)
                if self.stats.get('range_g') in (2, 4):
                    event['accel_range_g'] = self.stats['range_g']
                self.emit(event)
            due += self.period_s
            delay = due - time.monotonic()
            if delay > 0:
                self.sleep(delay)
            else:
                self.stats['late_cycles'] += 1
                due = time.monotonic()
        self._close_imu()

    def _close_imu(self):
        if self.imu is not None:
            try:
                self.imu.close()
            except OSError:
                pass
            self.imu = None

    def stop(self):
        self.stopping.set()


class RawTap:
    """Stands in for SerialSource's raw file: the serial bytes go to the current session, or nowhere."""

    def __init__(self):
        self.sink = None
        self.bytes = 0

    def write(self, chunk):
        self.bytes += len(chunk)
        sink = self.sink
        if sink is not None:
            sink(chunk)

    def flush(self):
        pass

    def close(self):
        self.sink = None


class UwbReader(threading.Thread):
    """Runs SerialSource.packets() and stamps each packet with the Pi monotonic time when it is yielded.

    make_source(on_reconnect, on_error) returns a SerialSource (or a stand-in with packets(), close(),
    summary() and a ``seconds`` attribute). Serial errors become uwb_link events: one 'reset' (the UWB
    estimator history must be cleared, as the live map does) and one 'down' per outage or new error text.
    """

    def __init__(self, make_source, emit, latency_ns=0, clock=time.monotonic_ns):
        super().__init__(name='uwb-reader', daemon=True)
        self.make_source, self.emit, self.latency_ns, self.clock = make_source, emit, latency_ns, clock
        self.tap = RawTap()
        self.source = None
        self.seq = self.link_seq = 0
        self.down_text = None
        self.stats = {'packets': 0, 'link_errors': 0, 'state': 'starting', 'last_error': ''}

    def _on_reconnect(self):
        pass   # reported together with the error text in _on_error

    def _on_error(self, text):
        self.stats['link_errors'] += 1
        self.stats['last_error'] = text
        if text == self.down_text:
            return
        if self.down_text is None:
            self.link_seq += 1
            self.emit(link_event('uwb_link', self.link_seq, self.clock(), 'reset', text))
        self.down_text = text
        self.stats['state'] = 'down'
        self.link_seq += 1
        self.emit(link_event('uwb_link', self.link_seq, self.clock(), 'down', text))

    def run(self):
        try:
            self.source = self.make_source(self._on_reconnect, self._on_error)
        except (OSError, ImportError, ValueError) as exc:
            self.stats['state'] = 'down'
            self.stats['last_error'] = str(exc)
            self.link_seq += 1
            self.emit(link_event('uwb_link', self.link_seq, self.clock(), 'down', f'cannot start: {exc}'))
            return
        self.source.raw = self.tap
        try:
            for packet, time_utc in self.source.packets():
                received = self.clock()
                self.down_text = None
                self.stats['state'] = 'up'
                self.stats['packets'] += 1
                self.seq += 1
                self.emit(uwb_event(self.seq, received, packet, time_utc, self.latency_ns))
        finally:
            self.source.close()

    def stop(self):
        if self.source is not None:
            self.source.seconds = 0    # SerialSource checks this every read (<= 0.2 s) or reconnect (0.5 s)
