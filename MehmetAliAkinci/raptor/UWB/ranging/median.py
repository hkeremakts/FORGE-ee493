"""Causal three-sample median filter, independent of calibration.

- One history per (tag_id, anchor_id) pair; the output at cycle n uses only cycles <= n.
- Only valid results enter the history. A non-OK result stays invalid and produces no
  output: the filter never re-emits an old median in place of a TIMEOUT.
- History is cleared when the time since the pair's last valid result exceeds
  ``max_gap_s`` (stale gap, tag clock), and when the packet sequence or tag clock goes
  backwards or repeats (device reset or duplicate). Callers also call ``reset()`` on
  serial reconnects and at the start of every replayed capture.
- Warm-up: with one or two samples in the window the output is the median of what is
  available (the sample itself, or the mean of two). ``filter_window`` records the count.

Default ``max_gap_s = 0.5``: at the ~5 Hz report rate one missed cycle (0.4 s gap) keeps
the history and two consecutive missed cycles (0.6 s) reset it.
"""
from collections import Counter, deque
import statistics

from .base import RangeStage

U32 = 0xFFFFFFFF


class MedianFilter(RangeStage):
    name = 'median'

    def __init__(self, window=3, max_gap_s=0.5):
        if type(window) is not int or window < 1 or window % 2 == 0:
            raise ValueError('median window must be a positive odd integer')
        if not max_gap_s > 0:
            raise ValueError('max_gap_s must be positive')
        self.window = window
        self.max_gap_ms = max_gap_s * 1000.0
        self.state = {}
        self.resets = Counter()

    def reset(self):
        self.state.clear()

    @staticmethod
    def _restarted(state, measurement):
        if state['last_sequence'] is None:
            return False
        sequence_step = (measurement.sequence - state['last_sequence']) & U32
        clock_step = (measurement.report_ms - state['last_report_ms']) & U32
        return sequence_step == 0 or sequence_step > 0x7FFFFFFF or clock_step > 0x7FFFFFFF

    def process(self, measurement):
        state = self.state.get(measurement.pair)
        if state is not None and self._restarted(state, measurement):
            state = None
            self.resets['device_reset'] += 1
            measurement.flag('filter_reset_device')
        if state is None:
            state = self.state[measurement.pair] = dict(values=deque(maxlen=self.window),
                                                        last_valid_ms=None, last_sequence=None,
                                                        last_report_ms=None)
        state['last_sequence'] = measurement.sequence
        state['last_report_ms'] = measurement.report_ms
        if not measurement.valid:
            return measurement
        if state['values'] and ((measurement.report_ms - state['last_valid_ms']) & U32) > self.max_gap_ms:
            state['values'].clear()
            self.resets['stale_gap'] += 1
            measurement.flag('filter_reset_gap')
        state['values'].append(measurement.value_m)
        state['last_valid_ms'] = measurement.report_ms
        measurement.value_m = statistics.median(state['values'])
        measurement.filter_window = len(state['values'])
        return measurement

    def describe(self):
        return {'name': self.name, 'window': self.window, 'max_gap_s': self.max_gap_ms / 1000.0}
