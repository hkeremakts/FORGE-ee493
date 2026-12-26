"""Fault catalogue and the timed fault set. Pure data: the sensor models and the controller apply the values."""
import math
from dataclasses import asdict, dataclass

# (sensor, type) -> (Turkish label, unit, default magnitude, targets)
AXES, ANCHORS, SIDES = ('x', 'y', 'z', 'all'), ('1', '2', '3', '4', 'all'), ('left', 'right', 'all')
CATALOG = {
    ('uwb', 'bias'): ('Sabit mesafe biası (±)', 'm', 0.30, ANCHORS),
    ('uwb', 'ramp'): ('Zamanla büyüyen bias', 'm/s', 0.02, ANCHORS),
    ('uwb', 'noise'): ('Ek Gauss gürültüsü (σ)', 'm', 0.10, ANCHORS),
    ('uwb', 'outlier'): ('Aykırı ölçüm (%10 olasılık)', 'm', 1.50, ANCHORS),
    ('uwb', 'nlos'): ('NLOS (pozitif, üstel dağılımlı)', 'm', 0.40, ANCHORS),
    ('uwb', 'dropout'): ('Menzil kaybı olasılığı', '0–1', 1.0, ANCHORS),
    ('uwb', 'disable'): ('Anchor devre dışı', '–', 1.0, ANCHORS),
    ('uwb', 'packet_loss'): ('Paket kaybı olasılığı', '0–1', 0.30, ('all',)),
    ('uwb', 'latency'): ('Ek gecikme', 's', 0.20, ('all',)),
    ('imu', 'acc_bias'): ('İvmeölçer biası', 'm/s²', 0.10, AXES),
    ('imu', 'gyro_bias'): ('Jiroskop biası', '°/s', 1.0, AXES),
    ('imu', 'acc_noise'): ('İvmeölçer beyaz gürültü (σ)', 'm/s²', 0.10, AXES),
    ('imu', 'gyro_noise'): ('Jiroskop beyaz gürültü (σ)', '°/s', 0.50, AXES),
    ('imu', 'acc_walk'): ('İvme biası rastgele yürüyüş', 'm/s²/√s', 0.02, AXES),
    ('imu', 'gyro_walk'): ('Jiroskop biası rastgele yürüyüş', '°/s/√s', 0.10, AXES),
    ('imu', 'acc_drift'): ('İvme biası doğrusal sürüklenme', 'm/s³', 0.005, AXES),
    ('imu', 'gyro_drift'): ('Jiroskop doğrusal sürüklenme', '°/s²', 0.05, AXES),
    ('imu', 'acc_spike'): ('İvme ani sıçrama (%2 olasılık)', 'm/s²', 5.0, AXES),
    ('imu', 'gyro_spike'): ('Jiroskop ani sıçrama (%2 olasılık)', '°/s', 50.0, AXES),
    ('imu', 'acc_saturation'): ('İvmeölçer doyma sınırı', 'm/s²', 10.0, AXES),
    ('imu', 'gyro_saturation'): ('Jiroskop doyma sınırı', '°/s', 30.0, AXES),
    ('imu', 'dropout'): ('Örnek kaybı olasılığı', '0–1', 0.20, ('all',)),
    ('encoder', 'disable'): ('Encoder devre dışı', '–', 1.0, SIDES),
    ('encoder', 'scale'): ('Ölçek hatası', 'oran', 0.05, SIDES),
    ('encoder', 'dropout'): ('Ölçüm kaybı olasılığı', '0–1', 0.30, SIDES),
    ('encoder', 'slip'): ('Fiziksel teker kayması (sürtünme katsayısı)', 'µ', 0.05, ('all',)),
    ('camera', 'fps'): ('FPS düşürme (yeni değer)', 'FPS', 5.0, ('all',)),
    ('camera', 'dropout'): ('Kare kaybı olasılığı', '0–1', 0.50, ('all',)),
    ('camera', 'latency'): ('Ek gecikme', 's', 0.30, ('all',)),
}
PROBABILITIES = {('uwb', 'dropout'), ('uwb', 'packet_loss'), ('imu', 'dropout'), ('encoder', 'dropout'), ('camera', 'dropout')}
NON_NEGATIVE = {'noise', 'acc_noise', 'gyro_noise', 'latency', 'acc_walk', 'gyro_walk', 'nlos', 'slip', 'acc_saturation',
                'gyro_saturation'}


@dataclass
class Fault:
    id: int
    sensor: str
    type: str
    target: str
    magnitude: float
    start_s: float
    end_s: float = None      # None: until cleared
    ref: str = 'sim'         # 'sim': session time; 'calibration': seconds after the start-up calibration ended
    enabled: bool = True

    def window(self, calibration_end):
        """(start, end) in session time, or None while its reference does not exist yet."""
        base = 0.0 if self.ref == 'sim' else calibration_end
        if base is None:
            return None
        return base + self.start_s, math.inf if self.end_s is None else base + self.end_s

    def hits(self, target):
        return self.target in ('all', str(target))


class FaultSet:
    def __init__(self):
        self.items, self.calibration_end, self._next, self._active = [], None, 1, set()

    def add(self, sensor, type, target='all', magnitude=None, start_s=0.0, end_s=None, ref='sim', enabled=True):
        key = (sensor, type)
        if key not in CATALOG:
            raise ValueError(f'bilinmeyen hata türü: {sensor}/{type}')
        _, _, default, targets = CATALOG[key]
        target = str(target)
        if target not in targets:
            raise ValueError(f'{sensor}/{type} hedefi {", ".join(targets)} olmalı')
        value = default if magnitude is None else float(magnitude)
        start_s = float(start_s)
        end_s = None if end_s is None else float(end_s)
        if not all(math.isfinite(v) for v in (value, start_s, 0.0 if end_s is None else end_s)):
            raise ValueError('değerler sonlu olmalı')
        if key in PROBABILITIES and not 0 <= value <= 1:
            raise ValueError('olasılık 0 ile 1 arasında olmalı')
        if type in NON_NEGATIVE and value < 0 or key == ('camera', 'fps') and value <= 0:
            raise ValueError('bu büyüklük negatif olamaz')
        if start_s < 0 or end_s is not None and end_s <= start_s:
            raise ValueError('bitiş zamanı başlangıçtan sonra olmalı')
        if ref not in ('sim', 'calibration'):
            raise ValueError("zaman referansı 'sim' veya 'calibration' olmalı")
        fault = Fault(self._next, sensor, type, target, value, start_s, end_s, ref, bool(enabled))
        self._next += 1
        self.items.append(fault)
        return fault

    def set_enabled(self, fault_id, enabled):
        for f in self.items:
            if f.id == fault_id:
                f.enabled = bool(enabled)
                return f
        raise ValueError(f'hata #{fault_id} yok')

    def clear(self):
        self.items = []

    def active(self, t, sensor, type=None, target=None):
        """[(fault, seconds since it began)]"""
        out = []
        for f in self.items:
            if not f.enabled or f.sensor != sensor or type is not None and f.type != type:
                continue
            if target is not None and not f.hits(target):
                continue
            w = f.window(self.calibration_end)
            if w and w[0] <= t < w[1]:
                out.append((f, t - w[0]))
        return out

    def total(self, t, sensor, type, target):
        return sum(f.magnitude for f, _ in self.active(t, sensor, type, target))

    def probability(self, t, sensor, type, target):
        keep = 1.0
        for f, _ in self.active(t, sensor, type, target):
            keep *= 1 - f.magnitude
        return 1 - keep

    def transitions(self, t):
        """Faults that began or ended since the last call, for the event log."""
        now = {f.id: f for f in self.items if any(g is f for g, _ in self.active(t, f.sensor, f.type))}
        began = [('fault_on', asdict(f)) for i, f in now.items() if i not in self._active]
        ended = [('fault_off', {'id': i}) for i in self._active if i not in now]
        self._active = set(now)
        return began + ended

    def document(self, t):
        ids = {f.id for s in ('uwb', 'imu', 'encoder', 'camera') for f, _ in self.active(t, s)}
        return [{**asdict(f), 'active': f.id in ids, 'label': CATALOG[f.sensor, f.type][0],
                 'unit': CATALOG[f.sensor, f.type][1]} for f in self.items]


def catalog_document():
    return [{'sensor': s, 'type': t, 'label': c[0], 'unit': c[1], 'default': c[2], 'targets': list(c[3])}
            for (s, t), c in CATALOG.items()]
