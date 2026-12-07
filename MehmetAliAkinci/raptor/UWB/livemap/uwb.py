"""UWB estimator for the map: packets through the existing LocalizationEngine, out as pose messages."""
from collections import deque
import threading

from localization.coordinate_system import to_metres
from localization.localization_engine import LocalizationEngine, resolve_profile
from ranging.geometry import horizontal_m
from .state import pose_message


class UwbEstimator:
    source = 'uwb'

    def __init__(self, config, method=None, solver=None):
        self.config, self.solver = config, solver
        self.lock = threading.Lock()  # the web server's thread can change the range method
        self.recent = {i: deque(maxlen=25) for i in range(4 * config.set_id - 3, 4 * config.set_id + 1)}
        self.engine = self._engine(method or config.range_method)
        try:
            warnings = self._engine('calibrated').describe().get('calibration_warnings', [])
            self.calibration = {'available': True, 'error': None, 'warnings': warnings}
        except (ValueError, OSError) as exc:
            self.calibration = {'available': False, 'error': str(exc), 'warnings': []}

    def _engine(self, method):
        return LocalizationEngine(self.config, method, self.solver, resolve_profile(self.config, method))

    @property
    def method(self):
        return self.engine.range_method

    def set_method(self, method):
        engine = self._engine(method)
        with self.lock:
            self.engine = engine

    def reset(self):
        with self.lock:
            self.engine.reset()
        for history in self.recent.values():
            history.clear()

    def process(self, packet, source, time_utc=None):
        """The engine's own fix record, or None for another tag's packet or a repeated one."""
        with self.lock:
            record = self.engine.process_packet(packet, source, host_time_utc=time_utc)
        if record is not None:
            for anchor_id, history in self.recent.items():
                history.append(record['anchors'].get(str(anchor_id), {}).get('status') == 'OK')
        return record

    def message(self, record, t):
        config = self.config

        def metres(value):
            return None if value is None else round(to_metres(value, record['units']), 4)

        anchors = {}
        for key, entry in record['anchors'].items():
            used = metres(entry['corrected']) if entry['used'] else None
            radius = None
            if used is not None:
                radius = horizontal_m(used, config.anchors[int(key)].z * 100, config.tag_z * 100)
            history = self.recent.get(int(key))
            anchors[key] = {'status': entry['status'], 'raw': metres(entry['raw']), 'used': used,
                            'calibration': entry.get('calibration_status'), 'model_id': entry.get('model_id'),
                            'excluded': entry['excluded_reason'], 'residual': metres(entry['residual']),
                            'floor_radius': None if radius is None else round(radius, 4),
                            'ok_fraction': round(sum(history) / len(history), 2) if history else None}
        details = {'sequence': record['sequence'], 'device_timestamp_ms': record['device_timestamp_ms'],
                   'range_method': record['range_method'], 'solver': record['solver'], 'anchors': anchors}
        return pose_message(self.source, t, record['fix_status'], metres(record['x']), metres(record['y']),
                            time_utc=record['host_time_utc'], in_bounds=record['in_bounds'], reason=record['reason'],
                            flags=record['flags'], residual_rms=metres(record['residual_rms']), details=details)
