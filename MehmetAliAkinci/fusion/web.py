"""The fusion map page. Extends livemap/server.py (same Hub, Server-Sent Events and headers).

Live (Pi):  sensors -> Runtime (estimator thread) -> page, and the session folder when recording.
Serve (PC): demo scenarios and recorded sessions played into the same Runtime / FusionCore by one player
            thread, with pause and speed. No hardware, nothing recorded.

HTTP (no login: bind it to an address only you can reach, as the live map):
    GET  /          the page (web/index.html)
    GET  /events    Server-Sent Events: arena, status every 0.5 s, pose messages 'uwb', 'imu', 'fused'
                    (and 'truth' in a demo: synthetic ground truth, never given to the estimators)
    GET  /state     the latest of each as one JSON document
    GET  /sessions  recorded sessions
    GET  /trails    recent positions of each source (so a reloaded page or a dropped connection keeps the trails)
    POST /control   {"name": ..., "value": {...}}: page actions, see FusionApp.control

The page decides nothing that changes a result: showing or hiding a point or a trail, and clearing the
trails, are only logged ('display' events, which the core counts and ignores).
"""
from collections import deque
from dataclasses import replace
from http.server import ThreadingHTTPServer
import json
import math
from pathlib import Path
import queue
import threading
import time

from . import paths
from livemap.server import Handler, Hub, MapServer
from livemap.state import SCHEMA, pose_message

from .config import apply_overrides
from .runtime import Runtime, compare_outputs, session_config
from .session import list_sessions, load_session, update_reference
from .timebase import tick_event, to_ns

PAGE = paths.WEB / 'index.html'
DISPLAY = ('show_point', 'show_trail', 'clear_trails')
SOURCES = ('uwb', 'imu', 'fused', 'truth')
SPEEDS = (0.25, 0.5, 1.0, 2.0, 5.0, 10.0)
NOMINAL = {   # planned end of the basic tests, for the page's form only: a target, never a measurement
    'static': {'x_m': 0.0, 'y_m': 0.0, 'yaw_deg': 0.0}, 'straight': {'x_m': 1.0, 'y_m': 0.0, 'yaw_deg': 0.0},
    'lturn': {'x_m': 1.0, 'y_m': 1.0, 'yaw_deg': 90.0}, 'rotate360': {'x_m': 0.0, 'y_m': 0.0, 'yaw_deg': 360.0}}


class TrailHub(Hub):
    """livemap's Hub that also keeps a bounded, thinned history of the positions it published."""

    def __init__(self, period_s=0.1, size=6000):
        super().__init__()
        self.period_s, self.size = period_s, size
        self.history = {}

    def publish(self, message):
        pose = message.get('pose') if message.get('type') == 'pose' else None
        if pose is not None and message.get('status') != 'NO_FIX':
            with self.lock:
                trail = self.history.setdefault(message['source'], deque(maxlen=self.size))
                if not trail or message['t'] - trail[-1]['t'] >= self.period_s or message['t'] < trail[-1]['t']:
                    trail.append({'x': pose['x'], 'y': pose['y'], 't': message['t']})
        super().publish(message)

    def restart(self, arena):
        with self.lock:
            self.history = {}
        super().restart(arena)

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
            raise ValueError(f'{name} is empty')
        try:
            value = float(value)
        except ValueError:
            raise ValueError(f'{name} is not a number') from None
    if not (isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)):
        raise ValueError(f'{name} must be a number')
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
        raise ValueError('test name is empty')
    try:
        repeat = int(value.get('repeat'))
    except (TypeError, ValueError):
        raise ValueError('repeat must be a whole number') from None
    if repeat < 1:
        raise ValueError('repeat must be 1 or more')
    test = {'name': name, 'repeat': repeat, 'init': clean_init(value.get('init'))}
    for key in ('location', 'floor', 'mount_note', 'note', 'operator'):
        test[key] = text(value.get(key))
    for key in ('anchors_checked_today', 'tag_z_measured_today', 'tag_offset_measured_today'):
        test[key] = bool(value.get(key))
    test['nominal'] = NOMINAL.get(name.lower())
    return test


# ---- warnings shown on the page (Turkish: the page is the field-day interface)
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
        warnings.append('Etiket–IMU ofseti 0,0 m: etiket IMU\'nun tam üstünde değilse ölç ve --set mount.tag_offset_m ile gir.')
    return warnings


class FusionApp:
    """What the page talks to. ``runtime`` is replaced only by ServeApp when it loads something."""
    mode = None

    def __init__(self, hub):
        self.hub = hub
        self.notices = deque(maxlen=8)          # results of page actions, newest last

    def notice(self, message):
        self.notices.append({'at': time.strftime('%H:%M:%S'), 'text': message})

    # ---- page documents
    def arena(self):
        runtime = self.runtime
        message = runtime.core.uwb_map.arena()
        mount = runtime.config.mount
        message['fusion'] = {'mode': self.mode, 'synthetic': self.synthetic(),
                             'tag_offset_m': list(mount.tag_offset_m), 'body_from_sensor': list(mount.body_from_sensor),
                             'sources': list(SOURCES)}
        return message

    def synthetic(self):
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
        return {}

    def status(self):
        runtime = self.runtime
        doc = dict(runtime.status_doc or {})
        now = self.now_s()
        doc['readers'] = self.readers()
        last = runtime.last_session_folder
        doc.update(schema=SCHEMA, type='status', t=now, now=now, mode=self.mode, rate=self.rate(),
                   synthetic=self.synthetic(), use_uwb=runtime.core.use_uwb,
                   arena_warnings=list(runtime.core.uwb_map.warnings), notices=list(self.notices),
                   last_session=None if last is None else Path(last).name,
                   test=runtime.session_test)
        doc['warnings'] = status_warnings(doc, runtime.config, self.mode == 'live')
        return doc

    def sessions(self):
        return list_sessions(self.runtime.sessions_root)

    # ---- page actions
    def control(self, name, value):
        runtime = self.runtime
        if name == 'experiment_start':
            init = clean_init(value)
            if init is None:
                raise ValueError('choose a start mode')
            self._send(name, init)
            if isinstance(self.hub, TrailHub):
                self.hub.clear_trails(('imu', 'fused'))      # the old experiment's paths are not continued
            return {'ok': True, 'text': 'Kalibrasyon başladı: robotu 5 s kıpırdatma.'}
        if name == 'uwb_fusion':
            enabled = bool(value.get('enabled'))
            self._send(name, {'enabled': enabled})
            return {'ok': True, 'text': 'Füzyonda UWB düzeltmesi ' + ('açık.' if enabled else 'kapalı.')}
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
    mode = 'live'

    def __init__(self, runtime, acquisition):
        super().__init__(runtime.hub)
        self.runtime, self.acquisition = runtime, acquisition
        runtime.on_session.append(self._session_changed)

    def _session_changed(self, session):
        if session is not None:                  # a fresh core: the page starts a new map
            self.hub.restart(self.arena())

    def readers(self):
        return self.acquisition.status() if self.acquisition is not None else {}

    def control(self, name, value):
        runtime = self.runtime
        if name == 'session_start':
            test = clean_test(value)
            self._send('session_start', test)
            return {'ok': True, 'text': f"Kayıt başlıyor: {test['name']} r{test['repeat']}"
                                         + ('; robotu 5 s kıpırdatma.' if test['init'] else ' (tahminciler başlatılmadı).')}
        if name == 'session_stop':
            if runtime.session is None:
                raise ValueError('no session is being recorded')
            self._send('session_stop', {'reason': 'stopped from the page'})
            return {'ok': True, 'text': 'Kayıt durduruluyor.'}
        if name == 'reference':
            folder = runtime.last_session_folder
            if runtime.session is not None:
                raise ValueError('stop the recording first; the reference goes to the session that has just ended')
            if folder is None:
                raise ValueError('no finished session yet')
            end = {}
            for key, label in (('x_m', 'x'), ('y_m', 'y'), ('yaw_deg', 'yaw')):
                raw = value.get(key)
                end[key] = None if raw in (None, '') else number(raw, label)
            if all(v is None for v in end.values()):
                raise ValueError('enter at least one measured value')
            update_reference(folder, end, (), 'imu', text(value.get('how')) or 'entered on the page',
                             'tag' if value.get('point') == 'tag' else 'imu')
            measured = ', '.join(k for k, v in end.items() if v is not None)
            self.notice(f'Referans kaydedildi ({Path(folder).name}): {measured}')
            return {'ok': True, 'text': f'Ölçülen referans kaydedildi: {measured}'}
        return super().control(name, value)


class ServeApp(FusionApp):
    """Demo and replay on the PC. One player thread does all core work; page actions reach it through
    the runtime's inbox, stamped with the data time of the last event fed in (so they stay in order)."""

    def __init__(self, config, sessions_root=paths.SESSIONS, hub=None, demo_arena=paths.DEMO_ARENA, assignments=()):
        super().__init__(hub or TrailHub())
        self.base_config, self.sessions_root, self.demo_arena = config, Path(sessions_root), demo_arena
        self.assignments = list(assignments)
        self.requests = queue.Queue()
        self.speed, self.paused = 1.0, False
        self.events, self.truth, self.next, self.truth_next = [], [], 0, 0
        self.position_ns = self.fed_ns = 0
        self.source, self.loaded, self.finished, self.injected = None, None, False, 0
        self.outputs, self.recorded, self.match = [], None, None
        self.behind_s = 0.0
        self.stopping = threading.Event()
        self.thread = None
        self.runtime = self._runtime(config, demo_arena, 'demo')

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
        return self.source['kind'] if self.source else 'demo'

    def synthetic(self):
        return bool(self.source and self.source['kind'] == 'demo')

    def rate(self):
        return 0.0 if (self.paused or self.finished or not self.events) else self.speed

    def load_demo(self, name):
        self.requests.put(('demo', name))

    def load_session(self, folder):
        self.requests.put(('open', str(folder)))

    def _load(self, kind, name):
        from .synthetic import SCENARIOS, build
        truth, recorded = [], None
        if kind == 'demo':
            scenario = SCENARIOS[name]
            config = self.base_config
            if scenario.tag_offset != (0.0, 0.0):    # the synthetic robot's tag offset, as if it had been measured
                config = replace(config, mount=replace(config.mount, tag_offset_m=tuple(scenario.tag_offset)))
            config = apply_overrides(config, self.assignments)
            events, truth = build(name, arena_path=self.demo_arena)
            runtime = self._runtime(config, self.demo_arena, 'demo')
            source = {'kind': 'demo', 'name': name, 'title': scenario.title}
        else:
            folder = Path(name)
            if not folder.is_absolute() and not (folder / 'session.json').exists():
                folder = self.sessions_root / name
            data = load_session(folder)
            config = apply_overrides(session_config(data.meta), self.assignments)
            events, recorded = data.inputs, data.outputs
            runtime = self._runtime(config, data.arena_path, 'replay')
            test = data.meta.get('test') or {}
            source = {'kind': 'replay', 'name': folder.name, 'title': f"{test.get('name')} r{test.get('repeat')}",
                      'complete': bool(data.meta.get('complete')), 'problems': list(data.problems),
                      'changed_params': list(self.assignments)}
        self.runtime = runtime
        self.events, self.truth, self.recorded = events, truth, recorded
        self.next = self.truth_next = 0
        self.position_ns = self.fed_ns = events[0]['t_recv_ns'] if events else 0
        self.finished, self.injected, self.match, self.behind_s = False, 0, None, 0.0
        self.source, self.loaded = source, (kind, name)
        self.hub.restart(self.arena())
        runtime.snapshot(force=True)
        self.notice(('Demo: ' if kind == 'demo' else 'Replay: ') + source['title'])

    # ---- player thread
    def start(self):
        self.thread = threading.Thread(target=self.run, name='player', daemon=True)
        self.thread.start()

    def stop(self):
        self.stopping.set()
        if self.thread is not None:
            self.thread.join(timeout=5)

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
    def status(self):
        doc = super().status()
        doc['player'] = {'source': self.source, 'paused': self.paused, 'speed': self.speed, 'finished': self.finished,
                         'position_s': round((self.fed_ns - self.events[0]['t_recv_ns']) / 1e9, 2) if self.events else 0,
                         'duration_s': round((self.events[-1]['t_recv_ns'] - self.events[0]['t_recv_ns']) / 1e9, 2)
                         if self.events else 0, 'behind_s': round(self.behind_s, 2), 'replay_matches': self.match,
                         'page_actions': self.injected, 'speeds': list(SPEEDS)}
        from .synthetic import SCENARIOS
        doc['scenarios'] = [{'name': s.name, 'title': s.title} for s in SCENARIOS.values()]
        return doc

    def control(self, name, value):
        if name == 'demo':
            from .synthetic import SCENARIOS
            if value.get('scenario') not in SCENARIOS:
                raise ValueError('unknown scenario')
            self.load_demo(value['scenario'])
            return {'ok': True}
        if name == 'open':
            session = text(value.get('session'), 200)
            if not session or '/' in session or '\\' in session or session.startswith('.'):
                raise ValueError('choose a session from the list')
            if not (self.sessions_root / session / 'session.json').exists():
                raise ValueError('no such session')
            self.load_session(self.sessions_root / session)
            return {'ok': True}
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
        if name in ('session_start', 'session_stop', 'reference'):
            raise ValueError('recording and references are only on the Pi (live mode)')
        return super().control(name, value)


# ---- HTTP
class FusionHandler(Handler):
    def do_GET(self):
        path, app = self.path.split('?')[0], self.server.app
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
        else:
            self._json(404, {'error': 'not found'})

    def do_POST(self):
        self.close_connection = True
        # Another website cannot send this content type without a preflight, which is never answered.
        if self.path != '/control' or self.headers.get('Content-Type') != 'application/json':
            return self._json(404, {'error': 'not found'})
        try:
            length = int(self.headers.get('Content-Length', 0))
            if not 0 < length <= 4000:
                raise ValueError('bad request size')
            request = json.loads(self.rfile.read(length))
            if not isinstance(request, dict) or not isinstance(request.get('name'), str):
                raise ValueError('the action name is missing')
            value = request.get('value') or {}
            if not isinstance(value, dict):
                raise ValueError('value must be an object')
            result = self.server.app.control(request['name'], value)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            return self._json(400, {'error': str(exc)})
        self._json(200, result)


class FusionServer(MapServer):
    def __init__(self, address, app):
        self.app, self.stopping = app, threading.Event()
        ThreadingHTTPServer.__init__(self, address, FusionHandler)
