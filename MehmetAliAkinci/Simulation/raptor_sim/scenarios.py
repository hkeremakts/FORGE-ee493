"""Repeatable simulation scenarios. T-numbers are internal to this simulation, not the project's official test numbers.

program: [(duration s, v m/s, w rad/s)], started settle_s after the start-up calibration ended. Fault times use the same
reference ('calibration'). compare: algorithm variants replayed afterwards on the identical recorded sensor events.
"""
import math

Q = math.pi / 2
REST = (3.0, 0.0, 0.0)
FORWARD = lambda metres, v=0.25: (metres / v, v, 0.0)
TURN = lambda quarter, w=0.6: (abs(quarter) * Q / w, 0.0, math.copysign(w, quarter))
SQUARE = [part for _ in range(4) for part in (FORWARD(1.0), (1.0, 0, 0), TURN(1), (1.0, 0, 0))] + [REST]
TOUR = [FORWARD(2.0), (1.0, 0, 0), TURN(1), (1.0, 0, 0), FORWARD(0.8), REST, TURN(1), (1.0, 0, 0), FORWARD(1.5), REST]
ON_OFF = lambda key: {f'{key.upper()} açık': {key: True}, f'{key.upper()} kapalı': {key: False}}


def _s(title, program, settings=None, faults=(), compare=None, action=None, focus='fused', start=None):
    return {'title': title, 'program': program, 'settings': settings or {}, 'faults': list(faults), 'compare': compare,
            'action': action, 'focus': focus, 'start': start}


def _f(sensor, type, target, magnitude, start, end=None, ref='calibration'):
    return dict(sensor=sensor, type=type, target=target, magnitude=magnitude, start_s=start, end_s=end, ref=ref)


SCENARIOS = {
    'T01': _s('60 saniye sabit duruş', [(60.0, 0, 0)]),
    'T02': _s('1 metre düz hareket', [REST, FORWARD(1.0), REST]),
    'T03': _s('İleri hareket ve ani duruş', [REST, FORWARD(1.6, 0.4), REST], action={'type': 'estop', 't': 6.0}),
    'T04': _s('90 derece dönüş', [REST, TURN(1), REST]),
    'T05': _s('360 derece dönüş', [REST, TURN(4), REST]),
    'T06': _s('Kare rota ve başlangıca dönüş', [REST, *SQUARE]),
    'T07': _s('UWB-only lokalizasyon', [REST, *TOUR], focus='uwb'),
    'T08': _s('IMU-only lokalizasyon', [REST, *TOUR], focus='imu'),
    'T09': _s('IMU + UWB füzyon', [REST, *TOUR]),
    'T10': _s('ZUPT açık/kapalı', [REST, *TOUR], compare=ON_OFF('zupt'), focus='imu'),
    'T11': _s('ZARU açık/kapalı', [REST, *TOUR], compare=ON_OFF('zaru'), focus='imu'),
    'T12': _s('NHC açık/kapalı', [REST, *TOUR], compare=ON_OFF('nhc'), focus='imu'),
    'T13': _s('A1 anchor +30 cm bias', [REST, *TOUR], faults=[_f('uwb', 'bias', '1', 0.30, 8.0, 20.0)],
              compare={'Menzil NIS kapısı açık': {'nis_gate': True}, 'Menzil NIS kapısı kapalı': {'nis_gate': False}}),
    'T14': _s('Bir anchor bağlantısının kesilmesi', [REST, *TOUR], faults=[_f('uwb', 'disable', '3', 1.0, 6.0, 18.0)]),
    'T15': _s('Bir anchorun fiziksel taşınması (yalnız fiziksel)', [REST, *TOUR],
              action={'type': 'move_anchor', 't': 8.0, 'anchor': 2, 'delta': [0.0, -0.8, 0.0], 'sync': False}),
    'T16': _s('Kalibrasyondan sonra jiroskop biası', [REST, *TOUR], faults=[_f('imu', 'gyro_bias', 'z', 1.0, 5.0)],
              compare=ON_OFF('zaru')),
    'T17': _s('Kalibrasyondan sonra ivmeölçer biası', [REST, *TOUR], faults=[_f('imu', 'acc_bias', 'x', 0.10, 5.0)],
              compare=ON_OFF('zupt')),
    'T18': _s('UWB geçici kaybı ve geri kazanımı', [REST, *TOUR], faults=[_f('uwb', 'packet_loss', 'all', 1.0, 8.0, 16.0)]),
    'T19': _s('Encoder kaybı', [REST, *TOUR], faults=[_f('encoder', 'disable', 'left', 1.0, 6.0)]),
    'T20': _s('Tüm sensörlerle hareket', [REST, *SQUARE, *TOUR[:4]]),
    'T21': _s('Başlangıçta mevcut jiroskop biası (kalibrasyon öncesi)', [REST, *TOUR],
              faults=[_f('imu', 'gyro_bias', 'z', 1.0, 0.0, None, 'sim')]),
}


def document():
    return [{'id': k, 'title': v['title'], 'focus': v['focus'], 'compare': bool(v['compare'])} for k, v in SCENARIOS.items()]
