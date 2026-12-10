"""Bounded re-ordering of events from independent readers into one time-ordered stream.

Policy (first version):
- An event is held until no earlier event can still be expected: it is released once its t_ns is at
  most ``newest t_ns seen - hold``. Within equal times: control, link, imu, uwb, display, then arrival.
- An event older than the last released time is LATE. It is not inserted; the caller decides what a late
  event means (IMU: dropped; UWB: shown as UWB-only, rejected by the fusion). Late events are counted.
- A tick (live mode, no input for a while) moves the watermark to ``tick time - hold``.

The watermark depends only on the event times and the arrival order, never on the wall clock, so the
same input log gives the same order at any replay speed. Ticks are part of the log.
A delay longer than ``hold`` (for example a configured UWB latency correction above it) cannot be handled
and shows up as late events; there is no history buffer or re-propagation in this version.
"""
import heapq

PRIORITY = {'control': 0, 'imu_link': 1, 'uwb_link': 1, 'imu': 2, 'uwb': 3, 'display': 4}


class ReorderBuffer:
    def __init__(self, hold_ns):
        if hold_ns < 0:
            raise ValueError('hold must not be negative')
        self.hold_ns = hold_ns
        self.heap = []
        self.newest = None          # largest t_ns seen
        self.released_t = None      # t_ns of the last released event
        self.counter = 0            # tie breaker when no arrival index is given
        self.late = 0

    def __len__(self):
        return len(self.heap)

    def push(self, event):
        """Returns (released events in time order, late event or None)."""
        t = event['t_ns']
        if event['kind'] == 'tick':
            return self._release(t - self.hold_ns), None
        if self.released_t is not None and t < self.released_t:
            self.late += 1
            return [], event
        self.counter += 1
        order = event.get('arrival', self.counter)
        heapq.heappush(self.heap, (t, PRIORITY.get(event['kind'], 9), order, self.counter, event))
        self.newest = t if self.newest is None else max(self.newest, t)
        return self._release(self.newest - self.hold_ns), None

    def _release(self, watermark):
        out = []
        while self.heap and self.heap[0][0] <= watermark:
            out.append(heapq.heappop(self.heap)[-1])
        if out:
            self.released_t = out[-1]['t_ns']
        return out

    def flush(self):
        """Everything still held, in order (end of a recording or of a replay)."""
        out = [heapq.heappop(self.heap)[-1] for _ in range(len(self.heap))]
        if out:
            self.released_t = out[-1]['t_ns']
        return out
