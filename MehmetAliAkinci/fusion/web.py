"""The fusion map page. Extends livemap/server.py (same Hub, Server-Sent Events and headers).

Who serves it (one page, web/index.html, for all of them):
    station.py (PC)  the real system: the page on this computer, the data from the program on the Pi
    LiveApp   (Pi)   fusion_cli.py live: sensors -> Runtime (estimator thread) -> page and session folder
    ServeApp  (PC)   "review": recorded sessions, only after the user opens one ("Kayıt Aç"), never live;
                     "demo": synthetic scenarios, only with the explicit developer command fusion_cli.py demo

HTTP (no login: bind it to an address only you can reach, as the live map):
    GET  /               the page
    GET  /events         Server-Sent Events: arena, status every 0.5 s, pose messages 'uwb', 'imu', 'fused'
                         (and 'truth' in a demo: synthetic ground truth, never given to the estimators)
    GET  /state          the latest of each as one JSON document
    GET  /sessions       what "Kayıt Aç" can open (review), or the demo scenarios (demo)
    GET  /trails         recent positions of each source, with breaks at data gaps
    GET  /arena-form     the "Alan ve Anchor Ayarları" form (?source=ID: an earlier arena file, read only)
    GET  /arena-sources  earlier arena files that sessions used
    GET  /imu-estimators the S1-S6 choice list (estimator_ui.CATALOG); what the backend runs is in the status
    POST /arena-preview  {"form": {...}}: the arena the typed values would give (metres), nothing saved
    POST /arena          {"form": {...}}: use and save them (live), apply them (demo), refused (review)
    POST /control        {"name": ..., "value": {...}}: page actions, see FusionApp.control

The page decides nothing that changes a result: showing or hiding a point or a trail, and clearing the
trails, are only logged ('display' events, which the core counts and ignores).
"""
from collections import deque
from dataclasses import replace
import hashlib
from http.server import ThreadingHTTPServer
import json
import math
from pathlib import Path
import queue
import tempfile
import threading
import time
from urllib.parse import parse_qs, urlsplit

from . import paths
from livemap.server import Handler, Hub, MapServer
from livemap.state import SCHEMA, pose_message

from . import arena_edit, estimator_ui
from .config import apply_overrides
from .runtime import Runtime, compare_outputs, replay_inputs, session_config
from .session import list_sessions, load_session, update_reference
from .status import alerts, conditions, empty_facts
from .timebase import tick_event, to_ns

PAGE = paths.WEB / 'index.html'
DISPLAY = ('show_point', 'show_trail', 'clear_trails')
SOURCES = ('uwb', 'imu', 'fused', 'truth')
SPEEDS = (0.25, 0.5, 1.0, 2.0, 5.0, 10.0)
GAP_S = {'uwb': 1.0, 'imu': 0.5, 'fused': 0.5, 'truth': 1.0}   # a trail is never drawn across a longer gap
NOMINAL = {   # planned end of the basic tests, for the page's form only: a target, never a measurement
    'static': {'x_m': 0.0, 'y_m': 0.0, 'yaw_deg': 0.0}, 'straight': {'x_m': 1.0, 'y_m': 0.0, 'yaw_deg': 0.0},
    'lturn': {'x_m': 1.0, 'y_m': 1.0, 'yaw_deg': 90.0}, 'rotate360': {'x_m': 0.0, 'y_m': 0.0, 'yaw_deg': 360.0}}
REVIEW_ONLY = 'Kayıt inceleme: bu bir kayıt, canlı değil; kayıt başlatılamaz ve referans burada girilmez.'


class TrailHub(Hub):
    """livemap's Hub that also keeps a bounded, thinned history of the positions it published.
    A point after a gap longer than GAP_S, or after a NO_FIX of its source, starts a new segment ('brk')."""

    def __init__(self, period_s=0.1, size=6000):
        super().__init__()
        self.period_s, self.size = period_s, size
        self.history, self.broken = {}, set()

    def publish(self, message):
        if message.get('type') == 'pose':
            self._remember(message)
        super().publish(message)

    def _remember(self, message):
        source, pose = message['source'], message.get('pose')
        with self.lock:
            if pose is None or message.get('status') == 'NO_FIX':
                self.broken.add(source)
                return
            trail = self.history.setdefault(source, deque(maxlen=self.size))
            last, t = (trail[-1] if trail else None), message['t']
            gap = last is not None and (t < last['t'] or t - last['t'] > GAP_S.get(source, 1.0))
            brk = last is not None and (gap or source in self.broken)
            if last is None or brk or t - last['t'] >= self.period_s:
                trail.append({'x': pose['x'], 'y': pose['y'], 't': t, 'brk': brk})
                self.broken.discard(source)

    def restart(self, arena):
        with self.lock:
            self.history, self.broken = {}, set()
        super().restart(arena)

    def replace_history(self, history):
        """The history of another hub (the station takes the Pi's after a reconnection)."""
        with self.lock:
            self.history = {source: deque(points, maxlen=self.size) for source, points in (history or {}).items()}

    def clear_trails(self, sources=None):
        with self.lock:
            for source in list(self.history) if sources is None else sources:
                self.history.pop(source, None)

    def trails(self):
        with self.lock:
            return {source: list(points) for source, points in self.history.items()}


# ---- values typed on the page
def number(value, name):
    if isinstance(value, str):
        value = value.strip().replace(',', '.')
        if not value:
            raise ValueError(f'{name} boş')
        try:
            value = float(value)
        except ValueError:
            raise ValueError(f'{name} bir sayı değil') from None
    if not (isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)):
        raise ValueError(f'{name} bir sayı olmalı')
    return float(value)


def text(value, limit=200):
    return ' '.join(str(value or '').split())[:limit]


def clean_init(value):
    """The start request: None (record only), manual (x0, y0, yaw0) or uwb (yaw0). Errors reach the page at once."""
    mode = (value or {}).get('mode')
    if mode in (None, '', 'none'):
        return None
    if mode not in ('manual', 'uwb'):
        raise ValueError("start mode must be 'manual', 'uwb' or 'none'")
    init = {'mode': mode, 'yaw0_deg': number(value.get('yaw0_deg'), 'yaw0')}
    if mode == 'manual':
        init.update(x0_m=number(value.get('x0_m'), 'x0'), y0_m=number(value.get('y0_m'), 'y0'))
    return init


def clean_test(value):
    name = text(value.get('name'), 60)
    if not name:
        raise ValueError('test adı boş')
    try:
        repeat = int(value.get('repeat'))
    except (TypeError, ValueError):
        raise ValueError('tekrar numarası tam sayı olmalı') from None
    if repeat < 1:
        raise ValueError('tekrar numarası 1 ya da daha büyük olmalı')
    test = {'name': name, 'repeat': repeat, 'init': clean_init(value.get('init'))}
    for key in ('location', 'floor', 'mount_note', 'note', 'operator'):
        test[key] = text(value.get(key))
    for key in ('anchors_checked_today', 'tag_z_measured_today', 'tag_offset_measured_today'):
        test[key] = bool(value.get(key))
    test['nominal'] = NOMINAL.get(name.lower())
    return test


# ---- warnings shown in the advanced section (Turkish: the page is the field-day interface)
def status_warnings(doc, config, live):
    warnings = []
    timing, stats = doc.get('timing') or {}, doc.get('stats') or {}
    readers = doc.get('readers') or {}
    imu_up = uwb_up = not live
    if live:
        for name in ('imu', 'uwb'):
            reader = readers.get(name)
            if reader is None:
                warnings.append(f'{name.upper()} okuyucusu kapalı (--no-{name} ile başlatıldı).')
            elif reader.get('state') != 'up':
                warnings.append(f"{name.upper()} bağlantısı yok ({reader.get('state')}): {reader.get('last_error') or '-'}")
            elif name == 'imu':
                imu_up = True
            else:
                uwb_up = True
    imu_rate, uwb_rate = timing.get('imu_rate_hz') or 0, timing.get('uwb_rate_hz') or 0
    if imu_up and stats.get('imu_samples') and imu_rate < 0.8 / config.timing.imu_period_s:
        warnings.append(f'IMU hızı düşük: {imu_rate:.0f} Hz (beklenen {1 / config.timing.imu_period_s:.0f}).')
    if uwb_up and stats.get('uwb_packets') and uwb_rate < 3:
        warnings.append(f'UWB hızı düşük: {uwb_rate:.1f} Hz (beklenen ~5).')
    hits = ((doc.get('facts') or {}).get('imu') or {}).get('clipped') or {}
    if hits:
        warnings.append('Sensör ölçüm sınırına dayandı (' + ', '.join(f'{k} {v} örnek' for k, v in hits.items())
                        + '; ±2 g, ±250 °/s): o andaki gerçek değer kaydedilemedi.')
    if timing.get('imu_gaps'):
        warnings.append(f"IMU boşluğu {timing['imu_gaps']} kez (en uzun {timing.get('imu_max_gap_ms')} ms).")
    late = {k: v for k, v in (timing.get('late') or {}).items() if v}
    if late:
        warnings.append('Geç gelen veri (sırası bozuk, füzyona alınmadı): ' + ', '.join(f'{k} {v}' for k, v in late.items()))
    dropped = sum((doc.get('inbox') or {}).get('dropped', {}).values())
    if dropped:
        warnings.append(f'Giriş kuyruğu taştı: {dropped} ölçüm atıldı.')
    recording = doc.get('recording') or {}
    if sum((recording.get('dropped_lines') or {}).values()) or recording.get('write_errors'):
        warnings.append('Kayıt satırı atıldı veya yazma hatası var: diske bak.')
    for error in (doc.get('errors') or [])[-2:]:
        warnings.append('Yazılım hatası: ' + error)
    start = (doc.get('experiment') or {}).get('start') or {}
    for item in start.get('imu_warnings') or ():
        warnings.append('IMU kalibrasyonu: ' + item)
    if tuple(config.mount.tag_offset_m) == (0.0, 0.0):
        warnings.append('Etiket–IMU ofseti 0,0 m: etiket IMU\'nun tam üstünde değilse ölç ve -Set mount.tag_offset_m ile gir.')
    return warnings


def params_sha(config):
    return hashlib.sha256(json.dumps(config.as_dict(), sort_keys=True).encode()).hexdigest()[:12]


def empty_arena(mode, session, bounds=(-2.0, 2.0, -2.0, 2.0)):
    """A map without anchors: nothing opened yet, or a recording that has no UWB. Never demo anchors."""
    x0, x1, y0, y1 = bounds
    return {'schema': SCHEMA, 'type': 'arena', 'session': session, 'mode': mode, 'stale_after_s': 1.0,
            'x_min': x0, 'x_max': x1, 'y_min': y0, 'y_max': y1, 'tag_id': None, 'set_id': None, 'tag_z': None,
            'anchors': []}


class FusionApp:
    """What the page talks to. ``runtime`` is replaced only by ServeApp when it loads something."""
    mode = None
    purpose = None

    def __init__(self, hub):
        self.hub = hub
        self.notices = deque(maxlen=8)          # results of page actions, newest last

    def notice(self, message):
        self.notices.append({'at': time.strftime('%H:%M:%S'), 'text': message})

    # ---- page documents
    def arena(self):
        runtime = self.runtime
        message = runtime.core.uwb_map.arena()
        message['fusion'] = self.fusion_info()
        return message

    def fusion_info(self):
        runtime = self.runtime
        mount, timing = runtime.config.mount, runtime.config.timing
        return {'mode': self.mode, 'purpose': self.purpose, 'synthetic': self.synthetic(),
                'tag_offset_m': list(mount.tag_offset_m), 'body_from_sensor': list(mount.body_from_sensor),
                'sources': list(SOURCES), 'gap_s': GAP_S,
                'stale_s': {'uwb': timing.uwb_stale_s, 'imu': timing.imu_stale_s, 'fused': timing.imu_stale_s},
                'params': runtime.config.as_dict(), 'params_sha': params_sha(runtime.config),
                'arena_file': arena_edit.describe(runtime.arena_path),
                'config_version': runtime.core.uwb_map.estimator.config.version, 'no_uwb': self.no_uwb()}

    def synthetic(self):
        return False

    def no_uwb(self):
        return False

    def rate(self):
        """Data seconds per wall second: the page uses it to let the ages run between two status messages."""
        return 1.0

    def now_s(self):
        core = self.runtime.core
        if core.t0_ns is None:
            return None
        return round(core.rel_s(self.runtime.clock()), 4)

    def readers(self):
        return None

    def link_row(self):
        return None

    def status(self):
        runtime = self.runtime
        doc = dict(runtime.status_doc or {})
        now = self.now_s()
        doc['readers'] = self.readers()
        last = runtime.last_session_folder
        doc.update(schema=SCHEMA, type='status', t=now, now=now, mode=self.mode, purpose=self.purpose,
                   rate=self.rate(), synthetic=self.synthetic(), use_uwb=runtime.core.use_uwb,
                   arena_warnings=list(runtime.core.uwb_map.warnings), notices=list(self.notices),
                   last_session=None if last is None else Path(last).name,
                   test=runtime.session_test)
        doc['warnings'] = status_warnings(doc, runtime.config, self.mode == 'live')
        rows = conditions(doc.get('facts') or empty_facts(), self.mode, doc['readers'], self.link_row(), self.no_uwb())
        doc['conditions'] = rows
        estimator = estimator_ui.view(doc.get('imu_estimator'), runtime.config.imu.algorithm, self.mode == 'live')
        doc['imu_estimator_view'] = estimator
        doc['alerts'] = estimator_ui.alerts(estimator, self.mode == 'live') + alerts(rows, doc)
        return doc

    def estimator_view(self):
        runtime = self.runtime
        return estimator_ui.view((runtime.status_doc or {}).get('imu_estimator'), runtime.config.imu.algorithm,
                                 self.mode == 'live')

    def sessions(self):
        return {'sessions': [], 'imu_recordings': [], 'scenarios': []}

    # ---- "Alan ve Anchor Ayarları"
    def arena_config(self):
        return self.runtime.core.uwb_map.estimator.config

    def arena_lock(self):
        """None if the arena may be changed now, else why not (Turkish)."""
        return 'Bu modda alan ayarları değiştirilemez.'

    def arena_form(self, source=None):
        config = self.arena_config()
        label = arena_edit.describe(self.runtime.arena_path)
        lock = self.arena_lock()
        if source:
            from localization.coordinate_system import load_config
            loaded = load_config(arena_edit.source_path(source))
            notes = [f'Önceki bir oturumun dosyasından yüklendi: {source}. Sahada kontrol edilmedi; '
                     'şerit metreyle doğrulayın. Kaydedene kadar hiçbir şey değişmez.']
            document = arena_edit.form_document(loaded, label, lock is None, notes, units=config.units)
        else:
            notes = [f'Bu değerler {label} dosyasından okundu; sahada bugün kontrol edildikleri anlamına gelmez. '
                     'Şerit metreyle kontrol edin.']
            document = arena_edit.form_document(config, label, lock is None, notes,
                                                mode='live' if self.mode == 'live' else 'demo')
        document['lock'] = lock
        document['experiment_running'] = self.runtime.core.phase in ('calibrating', 'running')
        return document

    def arena_preview(self, form):
        return arena_edit.preview(self.arena_config(), form, 'live' if self.mode == 'live' else 'demo')

    def set_arena(self, form):
        raise ValueError(self.arena_lock() or 'not available here')

    def arena_sources(self):
        return []

    # ---- page actions
    def control(self, name, value):
        runtime = self.runtime
        if name == 'experiment_start':
            init = clean_init(value)
            if init is None:
                raise ValueError('başlangıç türünü seçin (elle ya da UWB’den)')
            self._send(name, init)
            if isinstance(self.hub, TrailHub):
                self.hub.clear_trails(('imu', 'fused'))      # the old experiment's paths are not continued
            seconds = runtime.config.init.calibration_s
            return {'ok': True, 'text': f'Kalibrasyon başladı: robotu {seconds:g} s kıpırdatmayın.'}
        if name == 'uwb_fusion':
            enabled = bool(value.get('enabled'))
            self._send(name, {'enabled': enabled})
            return {'ok': True, 'text': 'Füzyonda UWB ' + ('kullanılıyor.' if enabled else 'kullanılmıyor (yalnız IMU).')}
        if name == 'rest_confirmation':
            if type(value.get('enabled')) is not bool:
                raise ValueError('enabled must be boolean')
            if runtime.config.imu.algorithm != 'strapdown':
                raise ValueError('Duruş onayını yalnız deneysel strapdown algoritması kullanır; tilt duruşu kendisi algılar.')
            if runtime.core.phase != 'running':
                raise ValueError('Çalışan bir deney yok: önce başlangıç konumunu girip deneyi başlatın.')
            self._send(name, {'enabled': value['enabled']})
            return {'ok': True, 'text': 'Duruş onayı gönderildi; sonucu Gelişmiş panelindeki “Duruş” satırında.'
                    if value['enabled'] else 'Duruş onayı kaldırıldı.'}
        if name == 'imu_estimator':
            # Sent only if the backend lists the selection as supported (GUI_CONTRACT.md); never assumed to run.
            choice = estimator_ui.check_request(value, self.estimator_view())
            self._send(name, choice)
            return {'ok': True, 'text': f'İstek gönderildi: {estimator_ui.label(choice)}. Uygulandığını arka ucun '
                                        'durum satırı gösterir (“Çalışan: …”).'}
        if name == 'marker':
            label = text(value.get('label'), 40) or 'işaret'
            self._send(name, {'label': label})
            return {'ok': True, 'text': f'İşaret: {label}'}
        if name in DISPLAY:
            source = value.get('source')
            if name != 'clear_trails' and source not in SOURCES:
                raise ValueError('unknown source')
            clean = {'source': source, 'on': bool(value.get('on'))} if name != 'clear_trails' else {}
            runtime.control(name, clean, origin='page', kind='display')
            if name == 'clear_trails' and isinstance(self.hub, TrailHub):
                self.hub.clear_trails()
            return {'ok': True}
        raise ValueError(f'unknown action {name!r} here')

    def _send(self, name, value):
        if not self.runtime.control(name, value, origin='page'):
            raise ValueError('the estimator is busy (input queue full): try again')


class LiveApp(FusionApp):
    """On the Pi (fusion_cli.py live). The arena panel changes the file the UWB solver reads."""
    mode = 'live'
    purpose = 'live'

    def __init__(self, runtime, acquisition):
        super().__init__(runtime.hub)
        self.runtime, self.acquisition = runtime, acquisition
        runtime.on_session.append(self._session_changed)
        runtime.on_arena.append(self._arena_changed)

    def _session_changed(self, session):
        if session is not None:                  # a fresh core: the page starts a new map
            self.hub.restart(self.arena())

    def _arena_changed(self):
        self.hub.restart(self.arena())

    def readers(self):
        return self.acquisition.status() if self.acquisition is not None else {}

    def arena_lock(self):
        if self.runtime.session is not None:
            from .runtime import RECORDING_REFUSES_ARENA
            return RECORDING_REFUSES_ARENA
        return None

    def set_arena(self, form):
        lock = self.arena_lock()
        if lock:
            raise ValueError(lock)
        text_, _, warnings = arena_edit.checked(self.arena_config(), form, 'live')
        result = self.runtime.request('arena_set', {'text': text_})
        label = arena_edit.describe(self.runtime.arena_path)
        message = f'Alan ayarları kaydedildi ({label}); UWB konum çözücüsü bunları kullanıyor.'
        if result['stopped_experiment']:
            message += ' Çalışan IMU/füzyon deneyi durduruldu: yeni çerçevede yeni başlangıç gerekli.'
        self.notice(message)
        return {'ok': True, 'saved': True, 'file': label, 'text': message, 'warnings': warnings,
                'stopped_experiment': result['stopped_experiment'], 'version': self.arena_config().version}

    def arena_sources(self):
        return arena_edit.arena_sources()

    def control(self, name, value):
        runtime = self.runtime
        if name == 'session_start':
            test = clean_test(value)
            self._send('session_start', test)
            return {'ok': True, 'text': f"Kayıt başlıyor: {test['name']} r{test['repeat']}"
                                         + ('; robotu kıpırdatmayın (kalibrasyon).' if test['init'] else
                                            ' (IMU ve füzyon başlatılmadı: yalnız ham veri).')}
        if name == 'session_stop':
            if runtime.session is None:
                raise ValueError('kayıt yok')
            self._send('session_stop', {'reason': 'stopped from the page'})
            return {'ok': True, 'text': 'Kayıt durduruluyor; canlı görüntü sürüyor.'}
        if name == 'reference':
            folder = runtime.last_session_folder
            if runtime.session is not None:
                raise ValueError('önce kaydı durdurun; referans az önce biten oturuma yazılır')
            if folder is None:
                raise ValueError('henüz biten bir kayıt yok')
            end = {}
            for key, label in (('x_m', 'x'), ('y_m', 'y'), ('yaw_deg', 'yaw')):
                raw = value.get(key)
                end[key] = None if raw in (None, '') else number(raw, label)
            if all(v is None for v in end.values()):
                raise ValueError('en az bir ölçülmüş değer girin')
            update_reference(folder, end, (), 'imu', text(value.get('how')) or 'entered on the page',
                             'tag' if value.get('point') == 'tag' else 'imu')
            measured = ', '.join(k for k, v in end.items() if v is not None)
            self.notice(f'Referans kaydedildi ({Path(folder).name}): {measured}')
            return {'ok': True, 'text': f'Ölçülen referans kaydedildi: {measured}'}
        if name in ('open', 'open_imu', 'demo'):
            raise ValueError('Canlı sistemde kayıt ya da demo açılmaz: kayıtlar için python fusion_cli.py review')
        return super().control(name, value)


class ServeApp(FusionApp):
    """Review (recordings) and demo (synthetic) on the PC. One player thread does all core work; page
    actions reach it through the runtime's inbox, stamped with the data time of the last event fed in.

    purpose 'review': starts with nothing; plays only what the user opens. purpose 'demo': synthetic
    scenarios, for development only (fusion_cli.py demo)."""

    def __init__(self, config, sessions_root=paths.SESSIONS, hub=None, demo_arena=paths.DEMO_ARENA, assignments=(),
                 purpose='review', imu_folder=None):
        if purpose not in ('review', 'demo'):
            raise ValueError('purpose must be review or demo')
        super().__init__(hub or TrailHub())
        self.purpose = purpose
        self.base_config, self.sessions_root, self.demo_arena = config, Path(sessions_root), demo_arena
        from .recordings import IMU_DATA
        self.imu_folder = Path(imu_folder) if imu_folder else IMU_DATA
        self.assignments = list(assignments)
        self.requests = queue.Queue()
        self.speed, self.paused = 1.0, False
        self.events, self.truth, self.next, self.truth_next = [], [], 0, 0
        self.position_ns = self.fed_ns = 0
        self.source, self.loaded, self.finished, self.injected = None, None, False, 0
        self.outputs, self.recorded, self.match = [], None, None
        self.behind_s = 0.0
        self.extent = None                     # map bounds of a recording without UWB
        self.measured_end = None               # the measured end pose stored with the recording
        self.scratch = None                    # demo: folder of an arena changed on the page (never the demo file)
        self.stopping = threading.Event()
        self.thread = None
        self.runtime = self._runtime(config, demo_arena, self.mode)

    # ---- set-up
    def _runtime(self, config, arena, mode):
        runtime = Runtime(config, arena, mode, self.hub, sessions_root=self.sessions_root, clock=self.clock,
                          live_ticks=False)
        self.outputs = []
        runtime.core.output = self.outputs.append
        return runtime

    def clock(self):
        return self.fed_ns

    @property
    def mode(self):
        return 'demo' if self.purpose == 'demo' else 'replay'

    def synthetic(self):
        return self.purpose == 'demo'

    def no_uwb(self):
        return bool(self.source and self.source['kind'] == 'imu_recording')

    def rate(self):
        return 0.0 if (self.paused or self.finished or not self.events) else self.speed

    def arena(self):
        if self.source is None or self.no_uwb():
            message = empty_arena(self.mode, 'empty' if self.source is None else 'imu-' + self.source['name'],
                                  self.extent or (-2.0, 2.0, -2.0, 2.0))
        else:
            message = self.runtime.core.uwb_map.arena()
        message['fusion'] = dict(self.fusion_info(), empty=self.source is None, measured_end=self.measured_end,
                                 source=self.source)
        return message

    def status(self):
        doc = super().status()
        if self.source is None:
            doc['conditions'] = conditions(empty_facts(), self.mode, None,
                                           {'key': 'link', 'title': 'Pi bağlantısı', 'level': 'off', 'action': 'open',
                                            'text': ('Kayıt inceleme: henüz bir kayıt açılmadı. “Kayıt Aç” ile seçin.'
                                                     if self.purpose == 'review' else 'Demo: bir senaryo seçin.')})
            doc['alerts'] = []
            doc['arena_warnings'] = []
        doc['player'] = {'source': self.source, 'paused': self.paused, 'speed': self.speed, 'finished': self.finished,
                         'position_s': round((self.fed_ns - self.events[0]['t_recv_ns']) / 1e9, 2) if self.events else 0,
                         'duration_s': round((self.events[-1]['t_recv_ns'] - self.events[0]['t_recv_ns']) / 1e9, 2)
                         if self.events else 0, 'behind_s': round(self.behind_s, 2), 'replay_matches': self.match,
                         'page_actions': self.injected, 'speeds': list(SPEEDS)}
        return doc

    def sessions(self):
        if self.purpose == 'demo':
            from .synthetic import SCENARIOS
            return {'sessions': [], 'imu_recordings': [],
                    'scenarios': [{'name': s.name, 'title': s.title} for s in SCENARIOS.values()]}
        from .recordings import list_imu_recordings
        return {'sessions': list_sessions(self.sessions_root), 'scenarios': [],
                'imu_recordings': [{k: r[k] for k in ('name', 'test', 'run', 'started', 'old')}
                                   for r in list_imu_recordings(self.imu_folder)]}

    def load_demo(self, name):
        self.requests.put(('demo', name))

    def load_session(self, folder):
        self.requests.put(('open', str(folder)))

    def load_imu_recording(self, name):
        self.requests.put(('imu', name))

    def _load(self, kind, name):
        truth, recorded = [], None
        extent = measured_end = None
        if kind == 'demo':
            if self.purpose != 'demo':
                raise ValueError('demo scenarios are only played by fusion_cli.py demo')
            from .synthetic import SCENARIOS, build
            scenario = SCENARIOS[name]
            config = self.base_config
            if scenario.tag_offset != (0.0, 0.0):    # the synthetic robot's tag offset, as if it had been measured
                config = replace(config, mount=replace(config.mount, tag_offset_m=tuple(scenario.tag_offset)))
            config = apply_overrides(config, self.assignments)
            arena = self.scratch_arena() or self.demo_arena
            events, truth = build(name, arena_path=arena)
            runtime = self._runtime(config, arena, 'demo')
            source = {'kind': 'demo', 'name': name, 'title': scenario.title}
        elif kind == 'imu':
            if self.purpose != 'review':
                raise ValueError('recordings are opened by fusion_cli.py review')
            from .recordings import imu_recording_events, imu_recording_path
            path = imu_recording_path(name, self.imu_folder)
            events, calibration_s, info = imu_recording_events(path)
            config = apply_overrides(self.base_config, [f'init.calibration_s={calibration_s}'] + self.assignments)
            outputs, _ = replay_inputs(config, paths.DEMO_ARENA, [dict(e) for e in events], mode='replay')
            extent = _extent(outputs, info.get('truth'))
            runtime = self._runtime(config, paths.DEMO_ARENA, 'replay')   # the arena file is never shown or used
            publish = runtime.core.publish
            runtime.core.publish = lambda message: message['source'] == 'imu' and publish(message)
            truth_meta = info.get('truth') or {}
            measured_end = _measured(truth_meta, truth_meta.get('measured') or (), 'imu')
            source = {'kind': 'imu_recording', 'name': name,
                      'title': f"IMU-only kaydı: {info.get('test')} r{info.get('run')} ({info.get('started') or '?'})",
                      'complete': True, 'problems': [], 'changed_params': list(self.assignments)}
        else:
            if self.purpose != 'review':
                raise ValueError('recordings are opened by fusion_cli.py review')
            folder = Path(name)
            if not folder.is_absolute() and not (folder / 'session.json').exists():
                folder = self.sessions_root / name
            data = load_session(folder)
            config = apply_overrides(session_config(data.meta), self.assignments)
            events, recorded = data.inputs, data.outputs
            runtime = self._runtime(config, data.arena_path, 'replay')
            test = data.meta.get('test') or {}
            end = (data.meta.get('reference') or {}).get('end') or {}
            measured_end = _measured(end, end.get('measured') or (), end.get('point') or 'imu')
            source = {'kind': 'replay', 'name': folder.name, 'title': f"{test.get('name')} r{test.get('repeat')}",
                      'complete': bool(data.meta.get('complete')), 'problems': list(data.problems),
                      'synthetic': bool(data.meta.get('synthetic')), 'changed_params': list(self.assignments)}
        self.runtime, self.extent, self.measured_end = runtime, extent, measured_end
        self.events, self.truth, self.recorded = events, truth, recorded
        self.next = self.truth_next = 0
        self.position_ns = self.fed_ns = events[0]['t_recv_ns'] if events else 0
        self.finished, self.injected, self.match, self.behind_s = False, 0, None, 0.0
        self.paused = False
        self.source, self.loaded = source, (kind, name)
        self.hub.restart(self.arena())
        runtime.snapshot(force=True)
        self.notice(('Demo (sentetik): ' if kind == 'demo' else 'Açıldı: ') + source['title'])

    # ---- arena panel: demo applies in memory (a scratch file), review shows the recording's arena read only
    def arena_lock(self):
        if self.purpose == 'review':
            return 'Kayıt inceleme: oturumun kaydedilmiş alan ayarları değiştirilemez (oturum kendi kopyasıyla oynatılır).'
        if self.source is None:
            return 'Önce bir demo senaryosu seçin.'
        return None

    def arena_form(self, source=None):
        if self.source is None or self.no_uwb():
            raise ValueError('Bu kayıtta UWB alanı yok.' if self.no_uwb() else
                             'Önce bir kayıt açın.' if self.purpose == 'review' else 'Önce bir senaryo seçin.')
        return super().arena_form(None)          # earlier files are offered only for the real arena

    def scratch_arena(self):
        return None if self.scratch is None else Path(self.scratch.name) / 'arena_demo_page.yaml'

    def set_arena(self, form):
        lock = self.arena_lock()
        if lock:
            raise ValueError(lock)
        text_, _, warnings = arena_edit.checked(self.arena_config(), form, 'demo')
        if self.scratch is None:
            self.scratch = tempfile.TemporaryDirectory(prefix='fusion_demo_arena_')
        arena_edit.write_atomic(self.scratch_arena(), text_)
        self.requests.put(('restart',))            # the synthetic tag is regenerated for the new anchors
        message = 'Demo: değerler yalnız bu demo için uygulandı (hiçbir dosyaya yazılmadı); senaryo baştan başlıyor.'
        self.notice(message)
        return {'ok': True, 'saved': False, 'text': message, 'warnings': warnings}

    # ---- player thread
    def start(self):
        self.thread = threading.Thread(target=self.run, name='player', daemon=True)
        self.thread.start()

    def stop(self):
        self.stopping.set()
        if self.thread is not None:
            self.thread.join(timeout=5)
        if self.scratch is not None:
            self.scratch.cleanup()

    def run(self):
        last = time.monotonic()
        while not self.stopping.is_set():
            self._requests()
            now = time.monotonic()
            wall_dt, last = min(now - last, 0.25), now
            self.step(wall_dt)
            time.sleep(0.01)

    def _requests(self):
        while True:
            try:
                request = self.requests.get_nowait()
            except queue.Empty:
                return
            try:
                if request[0] == 'restart':
                    if self.loaded:
                        self._load(*self.loaded)
                else:
                    self._load(*request)
            except (OSError, ValueError, KeyError) as exc:
                self.notice(f'Açılamadı: {exc}')

    def step(self, wall_dt, budget_s=0.05):
        """Advance the data time by wall_dt * speed and feed what is due. Public for the tests."""
        runtime = self.runtime
        if self.events and not self.paused and not self.finished:
            self.position_ns += int(wall_dt * self.speed * 1e9)
        actions = 0
        while True:                                   # page actions, stamped at fed_ns
            try:
                event = runtime.inbox.queue.get_nowait()
            except queue.Empty:
                break
            actions += 1
            runtime.handle(event)
        self.injected += actions
        if actions and (self.paused or self.finished or self.next >= len(self.events)):
            # no data is flowing to move the reorder watermark: release the actions now
            runtime.handle(tick_event(self.fed_ns + to_ns(runtime.config.timing.reorder_hold_s)))
        deadline = time.monotonic() + budget_s
        while self.next < len(self.events) and self.events[self.next]['t_recv_ns'] <= self.position_ns:
            event = dict(self.events[self.next])
            self.next += 1
            self.fed_ns = event['t_recv_ns']
            runtime.handle(event)
            if time.monotonic() > deadline:
                break
        self.behind_s = max(0.0, (self.position_ns - self.fed_ns) / 1e9) if self.next < len(self.events) else 0.0
        if self.behind_s > 0.5:                       # the PC cannot keep up: slow the clock instead of skipping
            self.position_ns = self.fed_ns + int(0.5e9)
        self._publish_truth()
        if self.events and self.next >= len(self.events) and not self.finished:
            runtime.core.finish()
            self.finished = True
            summary = runtime.core.summary()
            self.outputs.append({'kind': 'summary', **summary})
            if self.recorded is not None and not self.injected:
                self.match = compare_outputs(self.recorded, self.outputs) is None
            self.notice('Bitti.' + ('' if self.match is None else
                                    ' Replay kayıttaki çıktıları birebir verdi.' if self.match else
                                    ' Replay kayıttaki çıktılardan FARKLI (parametre değişti mi?).'))
        runtime.snapshot(force=self.finished)

    def _publish_truth(self):
        core = self.runtime.core
        while self.truth_next < len(self.truth) and self.truth[self.truth_next]['t_ns'] <= self.fed_ns:
            sample = self.truth[self.truth_next]
            self.truth_next += 10                      # 10 Hz is enough for a reference marker
            if core.t0_ns is None:
                continue
            self.hub.publish(pose_message('truth', core.rel_s(sample['t_ns']), 'FIX', sample['x'], sample['y'],
                                          math.radians(sample['yaw_deg']),
                                          details={'synthetic': True, 'tag': {'x': sample['tag_x'], 'y': sample['tag_y']},
                                                   'yaw_deg': sample['yaw_deg']}))

    # ---- page
    def control(self, name, value):
        if name == 'demo':
            from .synthetic import SCENARIOS
            if self.purpose != 'demo':
                raise ValueError('Demo yalnız geliştirici komutuyla açılır: python fusion_cli.py demo')
            if value.get('scenario') not in SCENARIOS:
                raise ValueError('unknown scenario')
            self.load_demo(value['scenario'])
            return {'ok': True}
        if name in ('open', 'open_imu'):
            if self.purpose != 'review':
                raise ValueError('Kayıtlar python fusion_cli.py review ile açılır.')
            if name == 'open_imu':
                recording = text(value.get('recording'), 300)
                from .recordings import imu_recording_path
                imu_recording_path(recording, self.imu_folder)          # only listed names
                self.load_imu_recording(recording)
                return {'ok': True}
            session = text(value.get('session'), 200)
            if not session or '/' in session or '\\' in session or session.startswith('.'):
                raise ValueError('listeden bir oturum seçin')
            if not (self.sessions_root / session / 'session.json').exists():
                raise ValueError('böyle bir oturum yok')
            self.load_session(self.sessions_root / session)
            return {'ok': True}
        if name in ('session_start', 'session_stop', 'reference'):
            raise ValueError(REVIEW_ONLY if self.purpose == 'review' else 'Demo: kayıt ve referans yalnız canlı sistemde.')
        if self.source is None and name not in DISPLAY:
            raise ValueError('Önce bir kayıt açın.' if self.purpose == 'review' else 'Önce bir senaryo seçin.')
        if name == 'pause':
            self.paused = bool(value.get('paused', not self.paused))
            return {'ok': True, 'paused': self.paused}
        if name == 'speed':
            speed = number(value.get('speed'), 'speed')
            if speed not in SPEEDS:
                raise ValueError(f'speed must be one of {SPEEDS}')
            self.speed = speed
            return {'ok': True, 'speed': speed}
        if name == 'restart':
            self.requests.put(('restart',))
            return {'ok': True}
        return super().control(name, value)


def _measured(values, measured, point):
    """The measured fields of an end reference only (a nominal or unmeasured value is never drawn)."""
    kept = {k: values.get(k) for k in ('x_m', 'y_m', 'yaw_deg') if k in measured and values.get(k) is not None}
    if 'x_m' not in kept or 'y_m' not in kept:
        return None
    return dict(kept, point=point)


def _extent(outputs, truth=None, margin=0.5, least=2.0):
    xs, ys = [0.0], [0.0]
    for record in outputs:
        if record.get('kind') == 'estimate' and record.get('source') == 'imu':
            xs.append(record['x_m'])
            ys.append(record['y_m'])
    for key, axis in (('x_m', xs), ('y_m', ys)):
        if truth and isinstance(truth.get(key), (int, float)):
            axis.append(truth[key])
    x0, x1, y0, y1 = min(xs) - margin, max(xs) + margin, min(ys) - margin, max(ys) + margin
    if x1 - x0 < least:
        x0, x1 = (x0 + x1) / 2 - least / 2, (x0 + x1) / 2 + least / 2
    if y1 - y0 < least:
        y0, y1 = (y0 + y1) / 2 - least / 2, (y0 + y1) / 2 + least / 2
    return round(x0, 2), round(x1, 2), round(y0, 2), round(y1, 2)


# ---- HTTP
class FusionHandler(Handler):
    def do_GET(self):
        parts = urlsplit(self.path)
        path, app = parts.path, self.server.app
        try:
            if path == '/':
                self._send(200, 'text/html; charset=utf-8', PAGE.read_bytes())
            elif path == '/state':
                self._json(200, {'arena': app.arena(), 'status': app.status(), 'poses': app.hub.snapshot()})
            elif path == '/events':
                self._stream(app)
            elif path == '/sessions':
                self._json(200, app.sessions())
            elif path == '/trails':
                self._json(200, app.hub.trails() if isinstance(app.hub, TrailHub) else {})
            elif path == '/arena-form':
                source = (parse_qs(parts.query).get('source') or [None])[0]
                self._json(200, app.arena_form(source))
            elif path == '/arena-sources':
                self._json(200, app.arena_sources())
            elif path == '/imu-estimators':
                self._json(200, estimator_ui.catalog_document())
            else:
                self._json(404, {'error': 'not found'})
        except (ValueError, OSError, KeyError) as exc:
            self._json(400, {'error': str(exc)})

    def do_POST(self):
        self.close_connection = True
        try:
            length = int(self.headers.get('Content-Length', 0))
        except ValueError:
            length = -1
        # Read the body before any answer: closing a socket with unread data resets the connection on Windows,
        # and the browser would see an aborted request instead of the error.
        body = self.rfile.read(length) if 0 < length <= 4000 else b''
        # Another website cannot send this content type without a preflight, which is never answered.
        if self.path not in ('/control', '/arena', '/arena-preview') or self.headers.get('Content-Type') != 'application/json':
            return self._json(404, {'error': 'not found'})
        try:
            if not body:
                raise ValueError('bad request size')
            request = json.loads(body)
            if not isinstance(request, dict):
                raise ValueError('the request must be a JSON object')
            app = self.server.app
            if self.path == '/control':
                if not isinstance(request.get('name'), str):
                    raise ValueError('the action name is missing')
                value = request.get('value') or {}
                if not isinstance(value, dict):
                    raise ValueError('value must be an object')
                result = app.control(request['name'], value)
            else:
                form = request.get('form')
                if not isinstance(form, dict):
                    raise ValueError('the form is missing')
                result = app.arena_preview(form) if self.path == '/arena-preview' else app.set_arena(form)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            return self._json(400, {'error': str(exc)})
        self._json(200, result)


class FusionServer(MapServer):
    def __init__(self, address, app):
        self.app, self.stopping = app, threading.Event()
        ThreadingHTTPServer.__init__(self, address, FusionHandler)
