"""Shared test fixtures: a fake clock driving the simulated sensor and the reader together."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from acquisition.fifo_reader import FifoReader  # noqa: E402
from acquisition.timestamp_manager import TimestampManager  # noqa: E402
from drivers import mpu6050 as reg  # noqa: E402
from drivers.simulated_mpu import SimulatedMPU  # noqa: E402


class FakeClock:
    def __init__(self, start_ns=1_000_000_000_000):
        self.now = start_ns

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += int(round(seconds * 1e9))

    def sleep(self, seconds):
        self.advance(seconds)


class Recorder:
    """Collects events instead of writing a file."""

    def __init__(self):
        self.items = []

    def emit(self, kind, level="info", **fields):
        self.items.append((kind, level, fields))

    def kinds(self):
        return [k for k, _, _ in self.items]


def rig(who_am_i=0x70, rate_error=0.0, settings=None):
    """(clock, sim, driver, reader, timestamps, events) with the FIFO streaming."""
    clock = FakeClock()
    sim = SimulatedMPU(who_am_i=who_am_i, clock=clock, rate_error=rate_error)
    driver = reg.MPUDriver(sim, sleep=clock.sleep)
    driver.identify()
    settings = settings or reg.Settings()
    result = driver.configure(settings)
    assert not result.mismatches, result.mismatches
    ts = TimestampManager(settings.period_ns)
    events = Recorder()
    reader = FifoReader(driver, settings, ts, events, clock=clock)
    reader.start()
    return clock, sim, driver, reader, ts, events


def run_polls(clock, reader, seconds, interval=0.02):
    rows = []
    for _ in range(int(round(seconds / interval))):
        clock.advance(interval)
        rows += reader.poll()
    return rows
