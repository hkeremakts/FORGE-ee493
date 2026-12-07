"""Common range-measurement record and the stage interface shared by every range algorithm.

A packet from the tag holds one result per anchor of the selected set. Each result becomes a
:class:`RangeMeasurement`. Stages transform ``value_m`` in order. The firmware ``status`` is
never changed: a non-OK result keeps ``value_m = None`` through every stage, so no stage can
turn a TIMEOUT into a fresh measurement.

Units: the device reports integer millimetres. ``raw_m``/``value_m`` are metres; the
conversion happens once, in :class:`ranging.raw.RawStage`.
"""
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class RangeMeasurement:
    tag_id: int
    anchor_id: int
    sequence: int
    report_ms: int                 # packet timestamp_ms (tag clock, resets on power-up)
    result_ms: Optional[int]       # per-result timestamp_ms; None unless status is OK
    status: str                    # firmware status, preserved verbatim
    raw_mm: Optional[int]          # firmware distance_mm, preserved verbatim
    raw_m: Optional[float] = None
    value_m: Optional[float] = None
    calibration: Optional[str] = None   # e.g. "offset T2-A1 uwb-range-cal-v001" or "none"
    filter_window: Optional[int] = None  # number of samples in the median window
    flags: List[str] = field(default_factory=list)
    set_id: Optional[int] = None         # anchor set of the packet; None for legacy packets
    model_id: Optional[str] = None       # calibration model or profile that changed value_m
    calibration_status: Optional[str] = None  # set by calibration stages only, see calibrated.py

    @property
    def valid(self):
        return self.value_m is not None

    @property
    def pair(self):
        return self.tag_id, self.anchor_id

    @property
    def link(self):
        return f"S{self.set_id or '?'}-T{self.tag_id}-A{self.anchor_id}"

    def flag(self, name):
        if name not in self.flags:
            self.flags.append(name)


def measurements_from_packet(packet):
    """Convert a parsed protocol packet into one RangeMeasurement per anchor (packet order)."""
    return [RangeMeasurement(tag_id=packet['tag_id'], anchor_id=result['anchor_id'],
                             sequence=packet['sequence'], report_ms=packet['timestamp_ms'],
                             result_ms=result.get('timestamp_ms'), status=result['status'],
                             raw_mm=result.get('distance_mm'), set_id=packet.get('set_id'))
            for result in packet['ranges']]


class RangeStage:
    """Interface for one range-processing step.

    ``process`` receives every measurement of every packet in arrival order and returns it
    (possibly modified). ``reset`` clears any history (called at capture start and when the
    caller detects a device reset or serial reconnect).
    """

    name = 'stage'

    def process(self, measurement):  # pragma: no cover - interface
        raise NotImplementedError

    def reset(self):
        """Stateless stages have nothing to clear."""

    def describe(self):
        return {'name': self.name}
