"""Test stand-ins: a simulated clock and an MPU6500 on a simulated smbus (no hardware, no smbus package)."""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class Clock:
    """Monotonic nanoseconds that move only when the code sleeps or touches the bus."""

    def __init__(self, start_ns=1_000_000_000):
        self.now = start_ns

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += max(0, round(seconds * 1e9))


class FakeBus:
    """smbus-like MPU6500. Each access takes 0.2 ms of simulated time.

    fail_reads: number of next data reads that raise OSError; fail_until_ns: every access fails before that time;
    ignore_writes: registers that do not keep a written value; on_data(bus, n): called before the n-th data read.
    """

    def __init__(self, clock, who_am_i=0x70):
        self.clock, self.who_am_i = clock, who_am_i
        self.regs = {}
        self.writes = []
        self.fail_reads = 0
        self.fail_until_ns = 0
        self.ignore_writes = set()
        self.on_data = None
        self.data_reads = 0
        self.closed = False

    def _access(self):
        self.clock.now += 200_000
        if self.clock.now < self.fail_until_ns:
            raise OSError(121, "Remote I/O error")

    def read_byte_data(self, address, register):
        self._access()
        return self.who_am_i if register == 0x75 else self.regs.get(register, 0)

    def write_byte_data(self, address, register, value):
        self._access()
        self.writes.append((register, value))
        if register not in self.ignore_writes:
            self.regs[register] = value

    def read_i2c_block_data(self, address, register, length):
        if register != 0x3B:
            self._access()
            return [self.regs.get(register + i, 0) for i in range(length)]
        self.data_reads += 1
        if self.on_data:
            self.on_data(self, self.data_reads)
        self._access()
        if self.fail_reads:
            self.fail_reads -= 1
            raise OSError(121, "Remote I/O error")
        n = self.data_reads
        values = (n % 5 - 2, -3, 16384 + n % 3, 3339, 65 + n % 7, -40 - n % 3, 13 + n % 2)
        return list(struct.pack(">7h", *values))

    def close(self):
        self.closed = True
