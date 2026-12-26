"""What the page says about the connections and the data: one row per thing that can fail on its own.

    link       the Pi (station.py) or the page's own server
    uwb_data   UWB packets arriving            uwb_fix    a UWB position computed from them
    imu_data   IMU samples arriving            imu_pose   IMU-only started (initial pose and calibration)
    fusion     the fused estimate

Every text describes what was observed (a reader's error, an age, a state of the core), never a guess
such as "the Pi is off". Levels: ok, wait, warn, error, off (switched off or absent), unknown.
``facts`` is taken in the estimator thread (runtime.snapshot); the rows are built from it in the page's thread.
"""
import math
import re

TITLES = {'link': 'Pi bağlantısı', 'uwb_data': 'UWB verisi', 'uwb_fix': 'UWB konumu', 'imu_data': 'IMU verisi',
          'imu_pose': 'IMU konumu', 'fusion': 'Füzyon'}
ORDER = tuple(TITLES)

# texts of fusion/core.py, livemap and localization reasons, in Turkish (unknown ones stay as they are)
_TEXTS = [
    (r'^(?:start failed: )?only (\d+) IMU samples during the calibration$',
     r'kalibrasyonda yalnız \1 IMU örneği geldi (IMU hızı düşük ya da kesik)'),
    (r'^(?:start failed: )?UWB start needs (\d+) FIX records while the robot is still; got (\d+)\..*$',
     r'UWB’den başlangıç için robot dururken \1 FIX gerekir, \2 geldi. Elle başlatın ya da anchor’ları kontrol edin'),
    (r'^(?:start failed: )?the UWB fixes spread (\S+) m during the calibration \(limit (\S+) m\)$',
     r'kalibrasyondaki UWB konumları \1 m dağıldı (sınır \2 m): robot kıpırdadı ya da UWB gürültülü'),
    (r'^start failed: no IMU data for (\S+) s during the calibration$',
     r'kalibrasyon sırasında \1 s IMU verisi gelmedi'),
    (r'^(x0_m|y0_m|yaw0_deg) is missing or not a number$', r'\1 eksik ya da sayı değil'),
    (r'^(x0_m|y0_m|yaw0_deg) is not a number$', r'\1 sayı değil'),
    (r'^fewer_than_3_usable_anchors \((\d+)\).*$', r'\1 anchor kullanılabilir, en az 3 gerekli'),
    (r'^degenerate_geometry.*$', 'kullanılabilir anchor’lar aynı doğru üzerinde'),
    (r'^solver_failure.*$', 'mesafeler hiçbir konuma uymuyor'),
    (r'^filter error: (.*)$', r'filtre hatası: \1'),
    # strapdown algorithm (imu_odometry/odometry.py)
    (r'^(?:start failed: )?calibration moved.*$', 'kalibrasyon sırasında sensör kıpırdadı; sabit tutup yeniden başlatın'),
    (r'^(?:start failed: )?accelerometer clipped during the calibration.*$',
     'kalibrasyon sırasında ivmeölçer ölçüm sınırına dayandı; sabit tutup yeniden başlatın'),
    (r'^(?:start failed: )?calibration acceleration incompatible.*$',
     'kalibrasyondaki ivme yerçekimine uymuyor; ivmeölçer sapma/ölçek değerlerini kontrol edin'),
    (r'^accelerometer clipped for too long.*$', 'ivmeölçer 50 ms’den uzun süre ölçüm sınırında kaldı'),
    (r'^gyro clipped.*$', 'jiroskop ölçüm sınırına dayandı, yönelim artık bilinmiyor'),
    (r'^IMU time discontinuity.*$', 'IMU verisinde zaman boşluğu oluştu'),
    (r'^(?:non-finite|invalid) IMU sample.*$', 'geçersiz IMU örneği geldi'),
    (r'^confirmed rest inconsistent.*$',
     'onaylanan duruş filtrenin hızıyla uyuşmuyor, filtre fazla sürüklenmiş. Bilinen bir noktadan yeniden başlatın'),
]


def turkish(text):
    text = str(text or '')
    for pattern, replacement in _TEXTS:
        match = re.match(pattern, text)
        if match:
            return match.expand(replacement)
    return text.replace('_', ' ')


def facts(core, now_s):
    """A copy of what the rows need, taken in the estimator thread. now_s: the current time on the core's
    clock (live: the Pi's monotonic clock now; replay: the data time), or None before the first event."""
    uwb_map = core.uwb_map
    config = uwb_map.estimator.config
    timing = core.config.timing
    arrivals = list(uwb_map.arrivals)
    last = uwb_map.last
    out = {'now_s': now_s,
           'uwb': {'packets': core.stats['uwb_packets'], 'rate_hz': None, 'last_age_s': None, 'last': None,
                   'unmeasured': list(config.unmeasured),
                   'usable_anchors': sum(1 for a in config.anchors.values() if a.enabled),
                   'link': uwb_map.link, 'link_text': uwb_map.link_text, 'stale_s': timing.uwb_stale_s},
           'imu': {'samples': core.stats['imu_samples'], 'rate_hz': None, 'last_age_s': None,
                   'stale_s': timing.imu_stale_s, 'clipped': {k: v for k, v in core.clipped.items() if v}},
           'experiment': {'phase': core.phase, 'text': core.phase_text, 'init': core.init,
                          'calibration_left_s': None, 'waiting_for_imu': False},
           'fused': None, 'use_uwb': core.use_uwb}
    if now_s is None:
        return out
    if arrivals:
        out['uwb']['last_age_s'] = round(max(0.0, now_s - arrivals[-1]), 3)
        out['uwb']['rate_hz'] = round(core.uwb_rate.rate(now_s, timing.uwb_stale_s), 2)
    if last is not None:
        out['uwb']['last'] = {'status': last['status'], 'reason': last['reason'], 'in_bounds': last['in_bounds'],
                              'flags': list(last['flags']), 'anchors_used': last['details'].get('anchors_used')}
    if core.last_imu is not None:
        out['imu']['last_age_s'] = round(max(0.0, now_s - core.rel_s(core.last_imu[1])), 3)
        out['imu']['rate_hz'] = round(core.imu_rate.rate(now_s, timing.imu_stale_s), 2)
    experiment = out['experiment']
    if core.phase == 'calibrating':
        experiment['calibration_left_s'] = round(max(0.0, core.calibration_end - core.now_s()), 2)
        age = out['imu']['last_age_s']
        experiment['waiting_for_imu'] = age is None or age > timing.imu_stale_s
    if core.phase == 'running' and core.fused is not None:
        status, state, text = core.fused.state(core.now_s(), core.imu_age())
        values = core.fused.values()
        out['fused'] = {'status': status, 'state': state, 'text': text,
                        'sigma_m': round(max(values['std_x'], values['std_y']), 4)}
    if core.phase == 'running' and hasattr(core, 'latest'):
        out['estimates'] = {m['source']: m for m in core.messages(core.t0_ns + int(now_s * 1e9))}
    return out


def _row(key, level, text, action=None):
    return {'key': key, 'title': TITLES[key], 'level': level, 'text': text, 'action': action}


def _age(seconds):
    return f'{seconds:.0f} s' if seconds >= 10 else f'{seconds:.1f} s'


def conditions(f, mode, readers=None, link=None, no_uwb=False):
    """The rows, in ORDER. readers: the live readers' states ({} or None outside live). link: the row of
    station.py; None for a page served by the Pi itself or a replay. no_uwb: a recording without UWB."""
    live = mode == 'live'
    readers = readers or {}
    rows = [link or _row('link', *{
        'live': ('ok', 'Bu sayfa doğrudan Pi’deki programdan geliyor.'),
        'replay': ('off', 'Kayıt inceleme: canlı bağlantı yok (CANLI DEĞİL).'),
        'demo': ('off', 'Demo: sentetik veri, gerçek sensör yok.')}.get(mode, ('off', mode)))]
    uwb, imu, experiment = f['uwb'], f['imu'], f['experiment']

    # UWB packets
    reader = readers.get('uwb')
    if no_uwb:
        rows.append(_row('uwb_data', 'off', 'Bu kayıtta UWB yok.'))
    elif live and 'uwb' in readers and reader is None:
        rows.append(_row('uwb_data', 'off', 'UWB okuyucusu kapalı (--no-uwb ile başlatıldı).'))
    elif live and reader and reader.get('state') == 'down':
        rows.append(_row('uwb_data', 'error', 'UWB bağlantısı yok: ' + (reader.get('last_error') or 'seri port açılamadı') +
                         '. Etiketin USB kablosunu ve portu başka bir programın kullanmadığını kontrol edin.'))
    elif not uwb['packets']:
        rows.append(_row('uwb_data', 'wait', 'Pi bağlı, UWB verisi bekleniyor.' if live else 'Henüz UWB verisi yok.'))
    elif uwb['last_age_s'] is not None and uwb['last_age_s'] > uwb['stale_s']:
        rows.append(_row('uwb_data', 'error', f"UWB verisi {_age(uwb['last_age_s'])}’dir gelmiyor; son konum güncel değil."))
    else:
        rows.append(_row('uwb_data', 'ok', f"UWB paketleri geliyor ({uwb['rate_hz'] or 0:.1f} Hz)."))
    uwb_flowing = rows[-1]['level'] == 'ok'

    # UWB position
    last = uwb['last']
    if no_uwb:
        rows.append(_row('uwb_fix', 'off', 'Bu kayıtta UWB yok.'))
    elif uwb['usable_anchors'] < 3:
        missing = ', '.join(f'A{i}' for i in uwb['unmeasured'])
        rows.append(_row('uwb_fix', 'error', 'Alan ayarları eksik' + (f': {missing} ölçülmedi' if missing else '') +
                         f"; {uwb['usable_anchors']} anchor ile konum hesaplanamaz. “Alan ve Anchor Ayarları”ndan girin.",
                         action='arena'))
    elif not uwb_flowing or last is None:
        rows.append(_row('uwb_fix', 'wait' if not uwb['packets'] else 'warn',
                         'UWB verisi gelmeden konum hesaplanamaz.' if not uwb['packets'] else 'Son UWB konumu güncel değil.'))
    elif last['status'] == 'NO_FIX':
        rows.append(_row('uwb_fix', 'warn', 'UWB paketleri geliyor, geçerli konum hesaplanamıyor: ' + turkish(last['reason']) + '.'))
    else:
        used = last.get('anchors_used')
        where = '' if last.get('in_bounds') is not False else ' Konum alanın dışında.'
        if last['status'] == 'DEGRADED':
            why = []
            if 'three_anchors' in last['flags']:
                why.append('yalnız 3 anchor')
            if 'high_residual' in last['flags']:
                why.append('mesafeler tutarsız')
            rows.append(_row('uwb_fix', 'warn', 'Konum var ama zayıf (DEGRADED' + (': ' + ', '.join(why) if why else '') + ').' + where))
        else:
            rows.append(_row('uwb_fix', 'warn' if where else 'ok', f'Konum var (FIX, {used} anchor).' + where))

    # IMU samples
    reader = readers.get('imu')
    if live and 'imu' in readers and reader is None:
        rows.append(_row('imu_data', 'off', 'IMU okuyucusu kapalı (--no-imu); UWB haritası çalışmaya devam ediyor.'))
    elif live and reader and reader.get('state') == 'down':
        rows.append(_row('imu_data', 'error', 'IMU verisi gelmiyor (' + (reader.get('last_error') or 'sensör açılamadı') +
                         '); UWB haritası çalışmaya devam ediyor.'))
    elif not imu['samples']:
        rows.append(_row('imu_data', 'wait' if live else 'off',
                         'IMU verisi bekleniyor; UWB haritası çalışmaya devam ediyor.' if live else 'Bu kayıtta IMU yok.'))
    elif imu['last_age_s'] is not None and imu['last_age_s'] > imu['stale_s']:
        rows.append(_row('imu_data', 'error', f"IMU verisi {_age(imu['last_age_s'])}’dir gelmiyor; UWB haritası çalışmaya devam ediyor."))
    else:
        rows.append(_row('imu_data', 'ok', f"IMU verisi geliyor ({imu['rate_hz'] or 0:.0f} Hz)."))
    imu_flowing = rows[-1]['level'] == 'ok'

    # IMU-only: started?
    phase = experiment['phase']
    if phase == 'idle':
        rows.append(_row('imu_pose', 'wait', 'Başlangıç konumu ve yönü girilmedi; IMU konum hesabı başlatılmadı. '
                         '“Başlangıç Konumu”ndan başlatın.', action='start'))
    elif phase == 'calibrating':
        if experiment['waiting_for_imu']:
            rows.append(_row('imu_pose', 'wait', 'IMU kalibrasyonu IMU verisini bekliyor.'))
        else:
            left = experiment['calibration_left_s'] or 0.0
            rows.append(_row('imu_pose', 'wait', f'IMU kalibrasyonu sürüyor; sensörü sabit tutun ({left:.1f} s).'))
    elif phase == 'failed':
        rows.append(_row('imu_pose', 'error', 'Başlatılamadı: ' + turkish(experiment['text']) + '.', action='start'))
    elif phase == 'interrupted':
        why = 'IMU verisi kesildi; IMU ve füzyon durduruldu (boşluk üzerinden hesaba devam edilmez).'
        if turkish(experiment['text']) != str(experiment['text']).replace('_', ' '):
            why = 'IMU ve füzyon durduruldu: ' + turkish(experiment['text']) + '.'
        rows.append(_row('imu_pose', 'error', why + ' Robot bilinen bir noktadayken yeni başlangıç yapın.', action='start'))
    elif not imu_flowing:
        rows.append(_row('imu_pose', 'error', 'IMU verisi yok; IMU konumu güncel değil.'))
    else:
        source = (experiment.get('init') or {}).get('mode')
        text = 'Çalışıyor' + {'manual': ' (başlangıç elle girildi).',
                              'uwb': ' (x0, y0 UWB ortalamasından).'}.get(source, '.')
        hits = imu.get('clipped') or {}
        if hits:
            text += (' Sensör ölçüm sınırına dayandı (' + ', '.join(f"{ {'acc': 'ivmeölçer', 'gyro': 'jiroskop'}[k]} {v} örnek"
                                                                  for k, v in hits.items())
                     + '): gerçek ivme/dönüş o anda bilinmiyor, IMU konumuna güvenmeyin.')
        rows.append(_row('imu_pose', 'warn' if hits else 'ok', text))

    # fused
    fused = f['fused']
    if no_uwb:
        rows.append(_row('fusion', 'off', 'Bu kayıtta UWB yok: füzyon gösterilmez.'))
    elif phase != 'running' or fused is None:
        rows.append(_row('fusion', 'wait', 'Füzyon için gerekli veriler henüz hazır değil (IMU başlangıcı bekleniyor).'))
    else:
        sigma = f"σ {fused['sigma_m'] * 100:.0f} cm" if math.isfinite(fused['sigma_m']) else 'σ çok büyük'
        rows.append(_row('fusion', *{
            'running': ('ok', 'UWB düzeltmeli.'),
            'no_uwb': ('warn', f'UWB gelmiyor: füzyon yalnız IMU ile ilerliyor, belirsizlik artıyor ({sigma}).'),
            'uwb_off': ('warn', f'Füzyonda UWB kapalı: yalnız IMU ile ilerliyor, belirsizlik artıyor ({sigma}).'),
            'conditional_attitude': ('warn', f'UWB düzeltmeli, deneysel IMU algoritması ({sigma}; eğim ve ivmeölçer '
                                             'sapması hatasını kapsamaz).'),
            'stale': ('error', 'IMU verisi yok: füzyon durdu.'),
            'failed': ('error', 'Filtre hatası: ' + turkish(fused['text']))}.get(fused['state'], ('warn', fused['text']))))
    # The ESKF adapter has no legacy imu_only/fused objects. Use its actual estimates for both rows.
    for source, key in (('imu', 'imu_pose'), ('fused', 'fusion')):
        p = (f.get('estimates') or {}).get(source)
        if p is None or (source == 'fused' and no_uwb):
            continue
        d = p['details']
        stale = d.get('stale') or f['now_s'] - p['t'] > imu['stale_s']
        level = 'error' if stale or not d.get('valid') else ('warn' if p['status'] == 'DEGRADED' else 'ok')
        text = 'Güncel değil (eski veri)' if stale else ('Güncel · güvenilmez (INVALID)' if not d.get('valid') else p['status'])
        sigma, yaw = (d.get('sigma') or {}).get('h_m'), d.get('yaw_deg')
        if sigma is not None:
            text += f' · σh {sigma:.2f} m'
        if yaw is not None:
            text += f' · yön {yaw:.1f}°'
        if p.get('reason'):
            text += ' · ' + p['reason']
        rows = [_row(key, level, text) if r['key'] == key else r for r in rows]
    return rows


def alerts(rows, doc=None):
    """Short messages that stay on the map even with the advanced section closed: what is broken now."""
    doc = doc or {}
    phase = ((doc.get('facts') or {}).get('experiment') or {}).get('phase')
    out = []
    for row in rows:
        if row['level'] != 'error':
            continue
        if row['key'] == 'imu_data' and phase not in ('calibrating', 'running'):
            continue                      # IMU not in use: the row says it, the map is not covered
        out.append({'text': row['text'], 'action': row.get('action')})
    recording = doc.get('recording') or {}
    if sum((recording.get('dropped_lines') or {}).values()) or recording.get('write_errors'):
        out.append({'text': 'Kayıt satırı atıldı ya da diske yazılamadı.', 'action': 'advanced'})
    if sum(((doc.get('inbox') or {}).get('dropped') or {}).values()):
        out.append({'text': 'Giriş kuyruğu taştı: ölçüm atıldı.', 'action': 'advanced'})
    if doc.get('errors'):
        out.append({'text': 'Yazılım hatası: ' + doc['errors'][-1], 'action': 'advanced'})
    return out


def unknown_rows(rows, text):
    """The rows of a Pi that cannot be reached: nothing is known about its sensors now."""
    return [row if row['key'] == 'link' else dict(row, level='unknown', text=text, action=None) for row in rows]


def empty_facts():
    """No data at all (the station before the first contact with the Pi, a review with nothing open)."""
    return {'now_s': None,
            'uwb': {'packets': 0, 'rate_hz': None, 'last_age_s': None, 'last': None, 'unmeasured': [],
                    'usable_anchors': 4, 'link': 'waiting', 'link_text': '', 'stale_s': 1.0},
            'imu': {'samples': 0, 'rate_hz': None, 'last_age_s': None, 'stale_s': 0.5},
            'experiment': {'phase': 'idle', 'text': '', 'init': None, 'calibration_left_s': None, 'waiting_for_imu': False},
            'fused': None, 'use_uwb': True}
