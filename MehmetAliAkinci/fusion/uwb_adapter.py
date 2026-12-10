"""The existing live-map UWB pipeline, driven by the fusion's clock instead of the wall clock.

Nothing about packets, ranges, calibration or the position solver is re-implemented here:
packets -> livemap.uwb.UwbEstimator (localization.LocalizationEngine) -> fix record -> pose message 'uwb'.
Two small additions by subclassing: the last fix record is kept for the fusion, and the message details
also carry ``hdop`` and ``anchors_used`` for the page.
"""
from . import paths  # noqa: F401
from livemap.app import LiveMap
from livemap.check import check_arena
from livemap.uwb import UwbEstimator
from localization.coordinate_system import load_config


class FixKeepingEstimator(UwbEstimator):
    last_record = None

    def process(self, packet, source, time_utc=None):
        self.last_record = super().process(packet, source, time_utc)
        return self.last_record

    def message(self, record, t):
        message = super().message(record, t)
        message['details']['hdop'] = record.get('hdop')
        message['details']['anchors_used'] = len(record.get('anchors_used') or ())
        return message


class UwbMap(LiveMap):
    """LiveMap whose ``now`` is the fusion clock (seconds), so 'uwb' messages share one time base."""

    def __init__(self, estimator, mode, warnings, config_path, clock):
        super().__init__(estimator, mode, warnings, config_path)
        self.clock = clock

    def now(self):
        return self.clock()


def open_uwb_map(arena_path, mode, clock, method=None, solver=None):
    """Like livemap.app.prepare: refuses an arena file with errors (in live mode also the demo file)."""
    config = load_config(arena_path)
    errors, warnings = check_arena(config, 'live' if mode == 'live' else 'demo')
    if errors:
        raise ValueError(f'{arena_path} needs fixing:\n' + '\n'.join(f'  - {text}' for text in errors))
    if config.tag_z == 0:
        warnings.append('tag_z is 0 in the arena file. Unless the tag antenna really is on the floor, it has '
                        'not been measured: measure it and enter it before trusting x, y.')
    return UwbMap(FixKeepingEstimator(config, method, solver), mode, warnings, arena_path, clock)
