"""Raw baseline: pass valid firmware ranges through with unit conversion only (mm -> m)."""
from .base import RangeStage


class RawStage(RangeStage):
    name = 'raw'

    def process(self, measurement):
        if measurement.status == 'OK' and type(measurement.raw_mm) is int:
            measurement.raw_m = measurement.raw_mm / 1000.0
            measurement.value_m = measurement.raw_m
        else:
            # Firmware status is preserved; the protocol parser already rejects OK results
            # without an integer distance, so this branch covers TIMEOUT/INVALID/etc.
            measurement.raw_m = None
            measurement.value_m = None
        return measurement
