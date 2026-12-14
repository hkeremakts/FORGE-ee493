"""Threads around the core: sensor readers -> bounded inbox -> estimator thread -> session files / browser.

    IMU reader ----\                                      /--> SessionWriter thread (bounded) -> disk
    UWB reader -----+--> Inbox (bounded, drop + count) --> estimator thread (FusionCore)
    page controls -/                                      \--> Hub (bounded per browser) -> page

No producer ever waits for a consumer. Only the estimator thread touches the core and the session; page
requests become control events in the inbox, so they are logged and replayed in their real order.
"""
from collections import Counter
import hashlib
import json
import platform
import queue
import subprocess
import sys
import threading
import time

from . import SOFTWARE_VERSION, paths
from .arena_edit import write_atomic
from .core import FusionCore
from .status import facts
from .session import SessionWriter, load_session
from .timebase import NS_PER_S, control_event, now_ns, tick_event, to_ns
from .uwb_adapter import open_uwb_map

# Handled by the runtime itself (session boundaries, a new arena); never passed to the core.
RUNTIME_CONTROLS = ('session_start', 'session_stop', 'arena_set')
RECORDING_REFUSES_ARENA = ('Kayıt sürüyor: alan ve anchor ayarları kayıt sırasında değiştirilemez (oturumun '
                           'koordinat çerçevesi sabit kalmalı). Önce kaydı durdurun, sonra kaydedin.')


class Inbox:
    def __init__(self, size):
        self.queue = queue.Queue(maxsize=size)
        self.dropped = Counter()
        self.max_seen = 0

    def emit(self, event):
        """Never blocks: a full inbox drops the newest event and counts it by kind."""
        try:
            self.queue.put_nowait(event)
        except queue.Full:
            self.dropped[event.get('kind', '?')] += 1
            return False
        self.max_seen = max(self.max_seen, self.queue.qsize())
        return True

    def put(self, event, timeout=None):
        """Blocking put for replay, where nothing may be lost."""
        self.queue.put(event, timeout=timeout)

    def get(self, timeout):
        return self.queue.get(timeout=timeout)


def _git(*args):
    try:
        result = subprocess.run(['git', '-C', str(paths.ROOT), *args], capture_output=True, timeout=3, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.decode('utf-8', 'replace').strip() if result.returncode == 0 else None


def software_info():
    """Version, Git commit (or the one written by fusion_live.ps1 when copied to the Pi) and source hashes."""
    files = sorted(paths.PACKAGE.glob('*.py'))
    files += [paths.IMU / name for name in ('odometry.py', 'recording.py', 'live.py')]
    for package in ('communication', 'localization', 'ranging', 'livemap'):
        files += sorted((paths.UWB / package).glob('*.py'))
    digest = hashlib.sha256()
    for path in files:
        if path.is_file():
            digest.update(path.relative_to(paths.ROOT).as_posix().encode() + b'\0' + path.read_bytes())
    info = {'version': SOFTWARE_VERSION, 'sources_sha256': digest.hexdigest()[:16], 'source_files': len(files),
            'python': sys.version.split()[0], 'platform': platform.platform()}
    commit = _git('rev-parse', 'HEAD')
    if commit:
        status = _git('status', '--porcelain', '--', 'fusion', 'imu_odometry', 'raptor/UWB/communication',
                      'raptor/UWB/localization', 'raptor/UWB/ranging', 'raptor/UWB/livemap')
        info.update(git_commit=commit, git_dirty=bool(status))
    deployed = paths.PACKAGE / 'DEPLOYED_VERSION.json'
    if deployed.is_file():
        try:
            info['deployed_from'] = json.loads(deployed.read_text(encoding='utf-8'))
        except ValueError:
            info['deployed_from'] = 'unreadable DEPLOYED_VERSION.json'
    return info


def arena_info(uwb_map):
    config = uwb_map.estimator.config
    return {'path': str(config.path), 'config_version': config.version, 'units_in_file': config.units,
            'tag_id': config.tag_id, 'set_id': config.set_id, 'tag_z_m': config.tag_z,
            'anchors_m': {str(a.anchor_id): {'x': a.x, 'y': a.y, 'z': a.z, 'enabled': a.enabled}
                          for a in config.anchors.values()},
            'unmeasured': list(config.unmeasured), 'range_method': uwb_map.estimator.method,
            'solver': uwb_map.estimator.engine.solver, 'warnings': list(uwb_map.warnings)}


class Runtime:
    """One estimator thread with its inbox, the current session and the browser hub."""

    def __init__(self, config, arena_path, mode, hub, sessions_root=paths.SESSIONS, method=None, solver=None,
                 clock=now_ns, live_ticks=None, info=None):
        self.config, self.arena_path, self.mode, self.hub = config, arena_path, mode, hub
        self.sessions_root, self.method, self.solver, self.clock = sessions_root, method, solver, clock
        self.live_ticks = (mode == 'live') if live_ticks is None else live_ticks
        self.info = dict(info or {})           # extra session metadata (sensor description, serial port...)
        self.inbox = Inbox(config.output.queue_size)
        self.session = None
        self.arrival = 0
        self.control_seq = 0
        self.lock = threading.Lock()           # control_seq only
        self.stopping = threading.Event()
        self.thread = None
        self.on_session = []                   # callbacks(session or None), e.g. the raw serial tap
        self.info_provider = None              # () -> dict merged into the session metadata at start
        self.status_doc = {}
        self.last_snapshot = 0.0
        self.errors = []                       # unexpected errors in the estimator thread (shown on the page)
        self.last_session_folder = None
        self.session_test = None               # the test description of the session being recorded
        self.replies = {}                      # control seq -> waiter of request()
        self.on_arena = []                     # callbacks() after the arena file changed (a new core)
        self.core = self.new_core()

    # ---- core life cycle
    def new_core(self, t0_ns=None):
        uwb_map = open_uwb_map(self.arena_path, self.mode, clock=lambda: 0.0, method=self.method, solver=self.solver)
        uwb_map.hub = self.hub
        from .uwb_ins.gui_core import make_core
        return make_core(self.config, uwb_map, self.mode, publish=self.hub.publish, output=self._output, t0_ns=t0_ns)

    def _output(self, record):
        if self.session is not None:
            self.session.output(record)

    # ---- producers
    def control(self, name, value=None, origin='gui', kind='control'):
        """From any thread: a user action as an event, in order with the sensor data."""
        with self.lock:
            self.control_seq += 1
            seq = self.control_seq
        return self.inbox.emit(control_event(seq, self.clock(), name, value, origin, kind))

    def request(self, name, value, timeout=5.0):
        """From a page thread: a runtime control whose answer the page waits for (raises ValueError with it)."""
        waiter = {'done': threading.Event(), 'result': None}
        with self.lock:
            self.control_seq += 1
            seq = self.control_seq
            self.replies[seq] = waiter
        if not self.inbox.emit(control_event(seq, self.clock(), name, value, 'page')):
            self.replies.pop(seq, None)
            raise ValueError('the estimator is busy (input queue full): try again')
        if not waiter['done'].wait(timeout):
            self.replies.pop(seq, None)
            raise ValueError('the estimator thread did not answer')
        if isinstance(waiter['result'], Exception):
            raise waiter['result']
        return waiter['result']

    def _reply(self, event, result):
        waiter = self.replies.pop(event.get('seq'), None)
        if waiter is not None:
            waiter['result'] = result
            waiter['done'].set()

    # ---- estimator thread
    def start(self):
        self.thread = threading.Thread(target=self.run, name='estimator', daemon=True)
        self.thread.start()

    def run(self):
        tick_s = self.config.timing.tick_s
        while not self.stopping.is_set():
            try:
                event = self.inbox.get(timeout=tick_s)
            except queue.Empty:
                if self.live_ticks:
                    self.handle(tick_event(self.clock()))
                self.snapshot()
                continue
            self.handle(event)
            self.snapshot()

    def handle(self, event):
        """Estimator thread only. An unexpected error is recorded and shown; it never stops the thread."""
        try:
            self._handle(event)
        except Exception as exc:  # noqa: BLE001 - the field day must go on; the error is logged and shown
            text = f'{type(exc).__name__}: {exc} (while handling {event.get("kind")} {event.get("name", "")})'
            self.errors = (self.errors + [text])[-10:]
            self.core.stats['core_errors'] += 1
            self._output({'kind': 'event', 't_ns': event.get('t_ns'), 'what': 'core_error', 'text': text})

    def _handle(self, event):
        if event.get('kind') == 'control' and event.get('name') in RUNTIME_CONTROLS:
            return self._runtime_control(event)
        self.arrival += 1
        event['arrival'] = self.arrival
        if self.session is not None:
            event['session'] = self.session.session_id
            self.session.input(event)
        self.core.submit(event)

    def _runtime_control(self, event):
        if event['name'] == 'session_start':
            self.start_session(event['value'] or {}, event['t_ns'])
        elif event['name'] == 'arena_set':
            try:
                self._reply(event, self.set_arena_text((event['value'] or {}).get('text', '')))
            except (ValueError, OSError) as exc:
                self._reply(event, ValueError(str(exc)))
        else:
            self.stop_session((event['value'] or {}).get('reason', 'stopped from the page'), complete=True)

    def set_arena_text(self, text):
        """Estimator thread: write the arena file read by the UWB solver and start a fresh core with it.
        Refused while recording: a session keeps one coordinate frame (its copy of the arena never changes).
        A running IMU/fused experiment ends here, because its start pose was given in the old frame."""
        if self.session is not None:
            raise ValueError(RECORDING_REFUSES_ARENA)
        if not text.strip():
            raise ValueError('empty arena text')
        was = self.core.phase
        use_uwb = self.core.use_uwb
        write_atomic(self.arena_path, text)
        self.core = self.new_core()
        if use_uwb != self.core.use_uwb:       # the page switch survives (no session: nothing is logged)
            self.handle(control_event(0, self.clock(), 'uwb_fusion', {'enabled': use_uwb}, origin='runtime'))
        for callback in self.on_arena:
            callback()
        return {'stopped_experiment': was in ('calibrating', 'running')}

    def start_session(self, test, t_ns=None):
        """New folder, fresh core. The first logged event is 'session_begin' with the test description."""
        if self.session is not None:
            self.stop_session('a new session was started', complete=True)
        t_ns = self.clock() if t_ns is None else t_ns
        use_uwb = self.core.use_uwb
        self.core = self.new_core(t0_ns=t_ns)
        meta = self.session_meta(test)
        self.session = SessionWriter(self.sessions_root, test.get('name') or 'session', test.get('repeat'), meta,
                                     arena_path=self.arena_path, raw=self.mode == 'live')
        self.arrival = 0
        self.session_test = dict(test)
        for callback in self.on_session:
            callback(self.session)
        self.handle(control_event(0, t_ns, 'session_begin', test, origin='runtime'))
        if use_uwb != self.core.use_uwb:       # the page switch survives the new core; logged, so replay agrees
            self.handle(control_event(0, t_ns, 'uwb_fusion', {'enabled': use_uwb}, origin='runtime'))
        return self.session

    def session_meta(self, test):
        uwb_map = self.core.uwb_map
        info = dict(self.info, **(self.info_provider() if self.info_provider else {}))
        return dict(info, mode=self.mode, synthetic=self.mode == 'demo', software=software_info(),
                    test={k: test.get(k) for k in ('name', 'repeat', 'location', 'floor', 'mount_note', 'note',
                                                    'operator')},
                    checks={k: bool(test.get(k)) for k in ('anchors_checked_today', 'tag_z_measured_today')},
                    init=test.get('init'),
                    reference={'nominal': test.get('nominal'), 'end': None, 'points': {}},
                    arena=arena_info(uwb_map), params=self.config.as_dict(),
                    clock={'estimation': 'time.monotonic_ns of the acquisition computer',
                           'session_start_monotonic_ns': self.core.t0_ns, 'wall_clock_use': 'names and display only'})

    def stop_session(self, reason, complete=True):
        if self.session is None:
            return None
        self.handle(control_event(0, self.clock() if self.mode == 'live' else (self.core.t_ns or 0),
                                  'session_end', {'reason': reason}, origin='runtime'))
        self.core.finish()
        summary = self.core.summary()
        self.session.output({'kind': 'summary', **summary})
        session = self.session
        self.session = None
        self.session_test = None
        self.last_session_folder = session.folder
        for callback in self.on_session:
            callback(None)
        session.close(reason, complete=complete, summary=summary,
                      inbox_dropped=dict(self.inbox.dropped), inbox_max_queued=self.inbox.max_seen)
        return session

    def snapshot(self, force=False):
        now = time.monotonic()
        if not force and now - self.last_snapshot < 0.2:
            return
        self.last_snapshot = now
        session = self.session
        core = self.core
        now_s = None if core.t0_ns is None else round(core.rel_s(self.clock()), 4)
        self.status_doc = {'timing': self.core.timing(), 'stats': dict(self.core.stats), 'errors': list(self.errors),
                           'facts': facts(core, now_s),
                           'experiment': self.core.method_status(),
                           'inbox': {'queued': self.inbox.queue.qsize(), 'dropped': dict(self.inbox.dropped)},
                           'recording': None if session is None else {
                               'name': session.folder.name, 'pending_lines': session.pending(),
                               'dropped_lines': dict(session.dropped), 'write_errors': len(session.errors)}}
        if hasattr(core, 'estimator_block'):
            self.status_doc['imu_estimator'] = core.estimator_block(now_s)

    def stop(self, reason='program stopped', complete=False):
        """Ctrl+C or a fatal error: close the session as incomplete unless told otherwise."""
        self.stopping.set()
        if self.thread is not None and self.thread is not threading.current_thread():
            self.thread.join(timeout=5)
        if self.session is not None:
            self.stop_session(reason, complete=complete)


# ---- replay without threads
def replay_inputs(config, arena_path, inputs, mode='replay', publish=None, method=None, solver=None):
    """Feed logged inputs (arrival order) to a fresh core. Returns (outputs, core). Deterministic."""
    outputs = []
    uwb_map = open_uwb_map(arena_path, mode, clock=lambda: 0.0, method=method, solver=solver)
    if publish is not None:
        uwb_map.hub.publish = publish
    from .uwb_ins.gui_core import make_core
    core = make_core(config, uwb_map, mode, publish=publish, output=outputs.append)
    for event in inputs:
        core.submit(event)
    core.finish()
    outputs.append({'kind': 'summary', **core.summary()})
    return outputs, core


def session_config(meta, base=None):
    """The parameters stored with a session, optionally changed (base: a FusionConfig to start from)."""
    from .config import from_dict
    return from_dict(meta.get('params') or {}, base)


def replay_session(folder, config=None, method=None, solver=None):
    """(outputs, core, session data). config None: the session's own parameters."""
    data = load_session(folder)
    config = config or session_config(data.meta)
    arena = data.arena_path
    if arena is None:
        raise FileNotFoundError(f'{folder}: no arena file in the session folder')
    rng = data.meta.get('arena') or {}
    outputs, core = replay_inputs(config, arena, data.inputs, method=method or rng.get('range_method'),
                                  solver=solver or rng.get('solver'))
    return outputs, core, data


def compare_outputs(recorded, replayed):
    """None if equal, else a text naming the first difference."""
    if len(recorded) != len(replayed):
        first = next((i for i, (a, b) in enumerate(zip(recorded, replayed)) if a != b), min(len(recorded), len(replayed)))
    else:
        first = next((i for i, (a, b) in enumerate(zip(recorded, replayed)) if a != b), None)
        if first is None:
            return None
    a = recorded[first] if first < len(recorded) else None
    b = replayed[first] if first < len(replayed) else None
    return (f'{len(recorded)} recorded and {len(replayed)} replayed output lines; first difference at line '
            f'{first + 1}:\n  recorded {json.dumps(a)[:300]}\n  replayed {json.dumps(b)[:300]}')


def seconds_between(a_ns, b_ns):
    return (b_ns - a_ns) / NS_PER_S


__all__ = ['Inbox', 'Runtime', 'replay_inputs', 'replay_session', 'compare_outputs', 'software_info', 'to_ns']
