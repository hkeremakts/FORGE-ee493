"""Packets from a live tag, with reconnects and optional raw recording.

Shared by ``ranges live``, ``localize live`` and the live map.
"""
from datetime import datetime, timezone
import sys
import time

from .capture import parse_line


class SerialSource:
    def __init__(self, port, stats, on_reconnect, seconds=None, record_raw=None, on_error=None):
        """on_reconnect() runs after every serial error; on_error(text) also gets the reason."""
        import serial  # pyserial; imported here so offline commands do not need it
        from communication.serial_link import SerialLink

        self.io_errors = (serial.SerialException, OSError)
        self.port, self.seconds, self.stats = port, seconds, stats
        self.on_reconnect, self.on_error = on_reconnect, on_error
        self.raw = open(record_raw, 'xb') if record_raw else None
        self.link = SerialLink(port)
        self.reconnects = 0
        self.start = time.monotonic()

    def packets(self):
        link, shown = self.link, None
        while self.seconds is None or time.monotonic() - self.start < self.seconds:
            try:  # only serial I/O errors trigger a reconnect; output errors end the run
                if link.connection is None:
                    link.open()
                chunk, lines = link.read()
            except self.io_errors as exc:
                if str(exc) != shown:  # an unplugged tag fails twice a second with the same text
                    print(f'serial error: {exc}; reconnecting', file=sys.stderr, flush=True)
                    shown = str(exc)
                link.close()
                self.on_reconnect()
                if self.on_error:
                    self.on_error(str(exc))
                self.reconnects += 1
                time.sleep(0.5)
                continue
            if self.raw and chunk:
                self.raw.write(chunk)
                self.raw.flush()
            now = datetime.now(timezone.utc).isoformat(timespec='milliseconds')
            for line in lines:
                packet = parse_line(line, self.stats)
                if packet is not None:
                    shown = None
                    yield packet, now

    def close(self):
        self.link.close()
        if self.raw:
            self.raw.close()

    def summary(self):
        return {'port': self.port, 'elapsed_s': round(time.monotonic() - self.start, 3),
                'reconnects': self.reconnects, 'line_overflow': self.link.overflow}
