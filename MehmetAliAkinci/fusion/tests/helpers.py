"""Stand-ins for the hardware, used by the tests. Synthetic data checks the software, not the sensors."""
import json
import random
import threading
import time

from fusion import paths
from localization.coordinate_system import load_config
from localization.simulation import make_packet

ARENA = paths.DEMO_ARENA


def arena_config():
    return load_config(ARENA)


class FakeImu:
    """Level, still IMU: about +1 g on z with a little noise. fail_after: raise OSError from that read on."""

    def __init__(self, seed=1, fail_after=None, fail_count=10**9):
        self.rng = random.Random(seed)
        self.reads = 0
        self.fail_after, self.fail_count = fail_after, fail_count
        self.closed = False

    def read(self):
        self.reads += 1
        if self.fail_after is not None and self.fail_after <= self.reads < self.fail_after + self.fail_count:
            raise OSError(121, 'Remote I/O error')
        g = self.rng.gauss
        return (0.01 + g(0, 0.002), -0.02 + g(0, 0.002), 1.03 + g(0, 0.002), g(0, 0.05), g(0, 0.05), 0.4 + g(0, 0.05))

    def description(self):
        return {'model': 'FAKE', 'who_am_i': '0x00', 'readback': {}, 'setup_warnings': []}

    def close(self):
        self.closed = True


class FakeSerialSource:
    """Yields packets of a tag standing at (x, y) m like SerialSource, and writes their bytes to ``raw``."""

    def __init__(self, x=0.5, y=0.2, rate_hz=5.0, errors_at=(), seed=2, on_reconnect=None, on_error=None):
        self.config = arena_config()
        self.x, self.y, self.period = x, y, 1.0 / rate_hz
        self.rng = random.Random(seed)
        self.seconds = None
        self.start = time.monotonic()
        self.raw = None
        self.errors_at = set(errors_at)
        self.on_reconnect, self.on_error = on_reconnect, on_error
        self.closed = threading.Event()

    def packets(self):
        index = 0
        while self.seconds is None or time.monotonic() - self.start < self.seconds:
            index += 1
            if index in self.errors_at:
                self.on_reconnect()
                self.on_error('device reports readiness to read but returned no data')
                time.sleep(self.period)
                continue
            packet = make_packet(self.config, self.x, self.y, 1000 + index, 50000 + 200 * index, self.rng, 0.02)
            line = (json.dumps(packet, separators=(',', ':')) + '\n').encode()
            if self.raw:
                self.raw.write(line)
                self.raw.flush()
            yield packet, None
            time.sleep(self.period)

    def close(self):
        self.closed.set()

    def summary(self):
        return {'fake': True}


def fake_serial(**kwargs):
    def make(on_reconnect, on_error):
        return FakeSerialSource(on_reconnect=on_reconnect, on_error=on_error, **kwargs)
    return make


def imu_events(count, start_ns=10**12, period_ns=10_000_000, seed=3):
    """Synthetic still IMU events (no reader thread)."""
    from fusion.timebase import imu_event
    imu = FakeImu(seed)
    out = []
    for i in range(count):
        t = start_ns + i * period_ns
        reading = imu.read()
        out.append(imu_event(i + 1, t - 200_000, t + 200_000, reading[:3], reading[3:]))
    return out


def uwb_events(count, start_ns=10**12, period_ns=200_000_000, x=0.5, y=0.2, seed=4, latency_ns=0):
    from fusion.timebase import uwb_event
    config = arena_config()
    rng = random.Random(seed)
    out = []
    for i in range(count):
        t = start_ns + i * period_ns + 3_000_000
        packet = make_packet(config, x, y, 2000 + i, 70000 + 200 * i, rng, 0.02)
        out.append(uwb_event(i + 1, t, packet, None, latency_ns))
    return out


def merged(*streams):
    """Interleave event lists by receive time, as reader threads would deliver them."""
    events = [e for stream in streams for e in stream]
    return sorted(events, key=lambda e: e['t_recv_ns'])


def live_arena(folder):
    """The demo geometry without the synthetic-only mark, so that 'live' mode accepts it in tests."""
    from pathlib import Path
    text = ARENA.read_text(encoding='utf-8').replace('synthetic_only: true', '')
    path = Path(folder) / 'arena_test_live.yaml'
    path.write_text(text, encoding='utf-8')
    return path
