"""The page's view of the IMU estimator (S1-S6): what can be chosen, what the backend reports, what may be sent.

GUI layer only: nothing here computes a position, and no estimator is imported. The backend (the fusion runtime
on the Pi, being extended separately) reports its estimator in the status document under ``imu_estimator``,
following contract ``raptor.imu_estimator/1`` (GUI_CONTRACT.md). This module checks that block and turns it into
``imu_estimator_view`` for the page:

    backend 'contract'      a valid block: the page may offer the selections it lists as supported
    backend 'legacy'        no block: the current imu_odometry backend (imu.algorithm tilt / strapdown);
                            S1-S6 cannot be chosen, and the page says which algorithm really runs
    backend 'invalid'       a block that breaks the contract: shown as an error, nothing is sent
    backend 'unknown'       the station is not connected to the Pi: nothing is known, nothing is sent

A selection is sent to the backend only if the backend lists it as supported; otherwise the request is refused
with the reason. It is never stored as if it ran, and no fallback to another estimator or to simulated data
happens here.
"""

CONTRACT = 'raptor.imu_estimator/1'
STATES = ('idle', 'calibrating', 'initializing', 'running', 'degraded', 'disconnected', 'failed')
RECOMMENDED = ('S3', 'nhc')

# Stages and modes as implemented under raptor/IMU/algorithms on main 1ac4da2 (S6 merged). `note` is what the
# page shows next to the option: evidence status and what the mode needs; it is not a claim that it runs live.
CATALOG = (
    {'id': 'S1', 'title': 'S1 Strapdown INS', 'package': 'algorithms/baseline_ins', 'status': 'baseline',
     'modes': [{'mode': 'baseline', 'label': 'strapdown', 'config': 'configs/ins/baseline_ins.yaml',
                'note': 'Yalnız referans; düzeltme yok, hızla sürüklenir.'}]},
    {'id': 'S2', 'title': 'S2 ZUPT/ZARU ESKF', 'package': 'algorithms/zupt_zaru_ins', 'status': 'offline',
     'modes': [{'mode': 'combined', 'label': 'ZUPT + ZARU', 'config': 'configs/ins/zupt_zaru_ins.yaml', 'note': ''},
               {'mode': 'zupt', 'label': 'yalnız ZUPT', 'config': 'configs/ins/zupt_zaru_ins.yaml', 'note': ''},
               {'mode': 'zaru', 'label': 'yalnız ZARU', 'config': 'configs/ins/zupt_zaru_ins.yaml', 'note': ''}]},
    {'id': 'S3', 'title': 'S3 NHC destekli ESKF', 'package': 'algorithms/nhc_ins', 'status': 'offline',
     'modes': [{'mode': 'nhc', 'label': 'yalnız NHC', 'config': 'configs/ins/nhc_ins.yaml',
                'note': 'Önerilen: sentetik değerlendirmede kovaryansı tutarlı tek seçenek.'},
               {'mode': 'nhc_zupt_zaru', 'label': 'NHC + ZUPT + ZARU', 'config': 'configs/ins/nhc_ins.yaml', 'note': ''},
               {'mode': 'stop_recovery', 'label': 'Erken ZUPT (deneysel)',
                'config': 'configs/ins/hybrid_ins_s3_nhc.yaml',
                'note': 'NHC + ZUPT + ZARU. Ani hareket veya dönüş sonrası duruşta ve frenleme sonrası ters yönde büyüyen hız hatasında erken düzeltme yapabilir.'},
               {'mode': 'adaptive_board', 'label': 'Adaptive Board (deneysel)',
                'config': 'configs/ins/hybrid_ins_s3_nhc.yaml',
                'note': 'Tahta testi: yanal kayma algılanınca yanal NHC gevşer; dönüş sonrası duruşta serbest IMU '
                        'kontrolüyle ZUPT erken açılır. Yalnızca çevrimdışı doğrulandı.'},
               {'mode': 'adaptive_robot', 'label': 'Adaptive Robot (deneysel)',
                'config': 'configs/ins/hybrid_ins_s3_nhc.yaml',
                'note': 'Diferansiyel robot: güçlü yanal NHC, kayma algılanınca gevşer; sabit hızda yanlış ZUPT '
                        'koruması. Yalnızca çevrimdışı doğrulandı.'},
               {'mode': 'nhc_zupt', 'label': 'NHC + ZUPT', 'config': 'configs/ins/nhc_ins.yaml', 'note': ''},
               {'mode': 'nhc_zaru', 'label': 'NHC + ZARU', 'config': 'configs/ins/nhc_ins.yaml', 'note': ''}]},
    {'id': 'S4', 'title': 'S4 RINS-W', 'package': 'algorithms/rins_w', 'status': 'partial',
     'modes': [{'mode': 'heuristic', 'label': 'sezgisel dedektör', 'config': 'configs/ins/rins_w.yaml',
                'note': 'torch gerekir.'},
               {'mode': 'learned', 'label': 'öğrenilmiş IMUNet', 'config': 'configs/ins/rins_w.yaml',
                'note': 'torch ve ağırlık gerekir; sentetik pilot kabul ölçütünü geçemedi.'}]},
    {'id': 'S5', 'title': 'S5 AI-IMU', 'package': 'algorithms/ai_imu', 'status': 'offline',
     'modes': [{'mode': 'fixed', 'label': 'sabit kovaryans', 'config': 'configs/ins/ai_imu.yaml', 'note': ''},
               {'mode': 'learned', 'label': 'öğrenilmiş kovaryans', 'config': 'configs/ins/ai_imu.yaml',
                'note': 'Yerel model dosyası gerekir (Git dışı).'}]},
    {'id': 'S6', 'title': 'S6 Hibrit INS', 'package': 'algorithms/hybrid_ins', 'status': 'experimental',
     'modes': [{'mode': 's3_nhc', 'label': 'S3 yalnız NHC ön ayarı', 'config': 'configs/ins/hybrid_ins_s3_nhc.yaml',
                'note': 'S3 yalnız NHC ile aynı hesap, füzyon arayüzünün arkasında.'},
               {'mode': 'deterministic', 'label': 'deterministik', 'config': 'configs/ins/hybrid_ins.yaml',
                'note': 'Deneysel: kovaryans tutarlılığı ölçütü (AC6) geçmedi.'}]},
)
STATUS_TEXT = {'baseline': 'referans', 'offline': 'çevrimdışı doğrulandı', 'partial': 'kısmen uygulandı',
               'experimental': 'deneysel'}
STATE_TEXT = {'idle': 'Başlatılmadı', 'calibrating': 'Kalibrasyon', 'initializing': 'Başlatılıyor',
              'running': 'Çalışıyor', 'degraded': 'Kısıtlı', 'disconnected': 'Bağlantı yok', 'failed': 'Hata'}


def _pairs():
    return {(stage['id'], m['mode']) for stage in CATALOG for m in stage['modes']}


def label(choice):
    """'S3 · yalnız NHC' for {'id': 'S3', 'mode': 'nhc'}; the raw values for anything outside the catalog."""
    if not choice:
        return '—'
    for stage in CATALOG:
        for m in stage['modes']:
            if (stage['id'], m['mode']) == (choice.get('id'), choice.get('mode')):
                return f"{stage['id']} · {m['label']}"
    return f"{choice.get('id')} · {choice.get('mode')} (katalogda yok)"


def catalog_document():
    """GET /imu-estimators: the fixed choice list (no file access, the same on the PC and on the Pi)."""
    return {'contract': CONTRACT, 'recommended': {'id': RECOMMENDED[0], 'mode': RECOMMENDED[1]},
            'states': {k: STATE_TEXT[k] for k in STATES},
            'stages': [{**stage, 'status_text': STATUS_TEXT[stage['status']],
                        'modes': [{**m, 'recommended': (stage['id'], m['mode']) == RECOMMENDED} for m in stage['modes']]}
                       for stage in CATALOG]}


def _choice(value, where):
    if not isinstance(value, dict):
        raise ValueError(f'{where}: an object {{id, mode}} is expected')
    pair = (value.get('id'), value.get('mode'))
    if pair not in _pairs():
        raise ValueError(f'{where}: unknown selection {pair[0]!r} / {pair[1]!r}')
    return {'id': pair[0], 'mode': pair[1]}


def _number(value, where):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value or value < 0:
        raise ValueError(f'{where} must be a non-negative number or null')
    return float(value)


def check_block(block):
    """The backend's ``imu_estimator`` block, checked field by field (raises ValueError with the first problem)."""
    if not isinstance(block, dict):
        raise ValueError('imu_estimator must be an object')
    if block.get('contract') != CONTRACT:
        raise ValueError(f"contract {block.get('contract')!r} is not {CONTRACT!r}")
    supported = block.get('supported')
    if not isinstance(supported, list):
        raise ValueError('supported must be a list')
    supported = [_choice(s, 'supported') for s in supported]
    active = None if block.get('active') is None else _choice(block['active'], 'active')
    requested = None if block.get('requested') is None else _choice(block['requested'], 'requested')
    if block.get('state') not in STATES:
        raise ValueError(f"state {block.get('state')!r} is not one of {', '.join(STATES)}")
    for key in ('simulated', 'valid'):
        if type(block.get(key)) is not bool:
            raise ValueError(f'{key} must be true or false')
    text = block.get('text', '')
    if not isinstance(text, str):
        raise ValueError('text must be a string')
    return {'supported': supported, 'active': active, 'requested': requested, 'state': block['state'],
            'simulated': block['simulated'], 'valid': block['valid'], 'rate_hz': _number(block.get('rate_hz'), 'rate_hz'),
            'text': text[:200]}


def view(block, legacy_algorithm=None, live=False):
    """``imu_estimator_view`` for the page, from the backend's raw block (None: legacy backend)."""
    base = {'contract': CONTRACT, 'recommended': {'id': RECOMMENDED[0], 'mode': RECOMMENDED[1]},
            'supported': [], 'active': None, 'requested': None, 'state': None, 'simulated': None, 'valid': None,
            'rate_hz': None, 'legacy_algorithm': None, 'problem': None, 'level': 'ok'}
    if block is None:
        algorithm = legacy_algorithm or 'bilinmiyor'
        return {**base, 'backend': 'legacy', 'legacy_algorithm': legacy_algorithm, 'level': 'off',
                'text': f'Bu arka uç S1–S6 seçimini desteklemiyor; çalışan IMU-only: imu_odometry “{algorithm}”. '
                        'Seçim gönderilmez.'}
    try:
        checked = check_block(block)
    except ValueError as exc:
        return {**base, 'backend': 'invalid', 'level': 'error', 'problem': str(exc),
                'text': f'Arka ucun IMU kestirici bilgisi sözleşmeye uymuyor ({exc}); seçim kapalı.'}
    out = {**base, **checked, 'backend': 'contract'}
    running = label(checked['active']) if checked['active'] else 'seçilmedi'
    out['text'] = f"Çalışan: {running} · {STATE_TEXT[checked['state']]}" + (f" · {checked['text']}" if checked['text'] else '')
    if checked['requested'] and checked['requested'] != checked['active']:
        out['text'] += f" · istenen: {label(checked['requested'])} (henüz uygulanmadı)"
    if checked['simulated']:
        out['text'] = 'SİMÜLE VERİ · ' + out['text']
        out['level'] = 'error' if live else 'warn'
    elif checked['state'] in ('failed', 'disconnected'):
        out['level'] = 'error'
    elif checked['state'] in ('degraded', 'calibrating', 'initializing') or not checked['valid']:
        out['level'] = 'warn'
    return out


def unknown_view(reason):
    """The station without a Pi link: nothing about the estimator is known."""
    out = view({'contract': CONTRACT, 'supported': [], 'active': None, 'state': 'disconnected',
                'simulated': False, 'valid': False})
    return {**out, 'backend': 'unknown', 'level': 'unknown', 'text': 'Bilinmiyor: ' + reason}


def alerts(estimator_view, live):
    """Lines for the status summary: a simulated estimator in live mode, a broken block, a failed estimator."""
    v = estimator_view or {}
    if v.get('backend') == 'invalid':
        return [{'text': v['text'], 'action': 'advanced'}]
    if v.get('backend') != 'contract':
        return []
    if v.get('simulated') and live:
        return [{'text': 'IMU kestiricisi SİMÜLE veri bildiriyor; canlı modda bu beklenmez. Konumlar gerçek değil.',
                 'action': 'advanced'}]
    if v.get('state') == 'failed':
        return [{'text': 'IMU kestiricisi hata bildirdi: ' + (v.get('text') or ''), 'action': 'advanced'}]
    return []


def check_request(value, estimator_view):
    """Page action ``imu_estimator``: the clean {id, mode} to send, or ValueError (Turkish) saying why not."""
    choice = _choice(value, 'seçim')
    v = estimator_view or {}
    backend = v.get('backend')
    if backend == 'legacy':
        raise ValueError(f"Bu arka uç S1–S6 seçimini desteklemiyor (çalışan: imu_odometry "
                         f"“{v.get('legacy_algorithm') or 'bilinmiyor'}”). Seçim gönderilmedi.")
    if backend != 'contract':
        raise ValueError('IMU kestirici seçimi şu an gönderilemez: ' + (v.get('text') or 'arka uç bilinmiyor.'))
    if choice not in v.get('supported', []):
        raise ValueError(f'{label(choice)} bu arka uçta çalıştırılamıyor (desteklenenler: '
                         + (', '.join(label(s) for s in v['supported']) or 'yok') + '). Seçim gönderilmedi.')
    return choice
