"""Packet sources that need no hardware. Like SerialSource, each has packets(), close() and summary().

packets() yields (packet, host_time_utc). A source knows nothing about positions or the display.
"""
from datetime import datetime, timezone
import random
import time

from communication.capture import read_packets
from localization.simulation import loop_trajectory, make_packet


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


class ReplaySource:
    """A recorded serial log at the pace of the tag's own clock."""

    def __init__(self, path, stats, on_restart, speed=1.0, loop=False, sleep=time.sleep):
        self.path, self.stats, self.on_restart = path, stats, on_restart
        self.speed, self.loop, self.sleep = speed, loop, sleep

    def packets(self):
        while True:
            previous = None
            for packet in read_packets(self.path, self.stats):
                if previous is not None:
                    gap = ((packet['timestamp_ms'] - previous) & 0xFFFFFFFF) / 1000.0
                    self.sleep(min(gap, 5.0) / self.speed)  # a restarted tag looks like a huge gap
                previous = packet['timestamp_ms']
                yield packet, None
            if not self.loop or previous is None:
                return
            self.sleep(1.0)
            self.on_restart()

    def close(self):
        pass

    def summary(self):
        return {'replayed': str(self.path), 'speed': self.speed}


class SyntheticSource:
    """A tag driving an ellipse round the arena, in the real packet format.

    With ``faults``, every minute also plays: the last anchor lost (20-26 s), one anchor left
    (26-32 s), no packets at all (32-38 s) and the tag outside the arena (38-44 s).
    ``truth`` maps sequence numbers to the true (x, y) in metres. The estimator never sees it.
    """

    def __init__(self, config, noise_m=0.02, rate_hz=5.0, loop_s=40.0, faults=False, count=None, seed=1,
                 sleep=time.sleep):
        self.config, self.noise_m, self.period, self.faults = config, noise_m, 1.0 / rate_hz, faults
        self.count, self.rng, self.sleep, self.truth = count, random.Random(seed), sleep, {}
        self.points = round(loop_s * rate_hz)
        self.path = loop_trajectory(config, self.points)

    def set_config(self, config):
        self.path = loop_trajectory(config, self.points)
        self.config = config

    def packets(self):
        index, last_anchor = 0, 4 * self.config.set_id
        while self.count is None or index < self.count:
            second = index * self.period % 60.0 if self.faults else 0.0
            x, y = self.path[index % len(self.path)]
            lost = {}
            if 20 <= second < 26:
                lost = {last_anchor: 1.0}
            elif 26 <= second < 32:
                lost = {last_anchor - i: 1.0 for i in range(3)}
            elif 38 <= second < 44:
                x = self.config.origin[0] + 1.1 * self.config.width
            if not 32 <= second < 38:
                sequence = 1000 + index
                timestamp = 200000 + round(index * self.period * 1000)
                self.truth[sequence] = (x, y)
                yield make_packet(self.config, x, y, sequence, timestamp, self.rng, self.noise_m, drop=lost), utc_now()
            index += 1
            self.sleep(self.period)

    def close(self):
        pass

    def summary(self):
        return {'synthetic': True, 'noise_m': self.noise_m, 'faults': self.faults}
