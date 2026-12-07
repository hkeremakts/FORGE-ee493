"""Runs the map: data source -> estimator -> recording and browser. Commands: uwb_cli.py map ..."""
from collections import Counter, deque
import json
from pathlib import Path
import signal
import threading
import time
import uuid

from communication.capture import CaptureStats
from communication.serial_source import SerialSource
from localization.coordinate_system import SOLVERS, load_config
from ranging.pipeline import METHODS
from .check import check_arena
from .editor import build, form_values, save
from .server import Hub, MapServer
from .session import Session, open_session
from .sources import ReplaySource, SyntheticSource
from .state import SCHEMA, arena_message
from .uwb import UwbEstimator

WORKSPACE = Path(__file__).resolve().parents[1]
LIVE_CONFIG = WORKSPACE / 'config' / 'arena_live.yaml'
DEMO_CONFIG = WORKSPACE / 'config' / 'arena_demo.yaml'
SESSIONS = WORKSPACE / 'logs' / 'live_map'
STALE_AFTER_S = 1.0
RATE_WINDOW_S = 5.0
REPORT_PERIOD_S = 5.0


class LiveMap:
    """State shared by the data loop (main thread), the web server and the terminal report."""

    def __init__(self, estimator, mode, warnings=(), config_path=None):
        self.estimator, self.mode, self.warnings = estimator, mode, list(warnings)
        self.config_path, self.on_arena = config_path, []
        self.lock = threading.RLock()  # the page can change the arena while packets arrive
        self.session, self.hub, self.id = None, Hub(), uuid.uuid4().hex[:8]
        self.start, self.cpu_start = time.monotonic(), time.process_time()
        self.link, self.link_text = 'waiting', ''
        self.arrivals = deque(maxlen=200)
        self.fixes, self.ignored, self.last = Counter(), None, None
        self.too_short = {}  # anchor -> was its range impossibly short? for the last packets

    def now(self):
        return time.monotonic() - self.start

    def arena(self):
        return arena_message(self.estimator.config, self.id, self.mode, STALE_AFTER_S)

    def rate(self):
        """Packets per second over the last few seconds; 0 when they have stopped."""
        now = self.now()
        recent = [t for t in list(self.arrivals) if t > now - RATE_WINDOW_S]
        if len(recent) < 2 or now - recent[-1] > STALE_AFTER_S:
            return 0.0
        return round((len(recent) - 1) / max(recent[-1] - recent[0], 1e-6), 2)

    def status(self):
        estimator = self.estimator
        warnings = self.warnings + ([self.ignored] if self.ignored else []) + self.height_warnings()
        if estimator.method.startswith('calibrated'):
            warnings = warnings + estimator.calibration['warnings']
        return {'schema': SCHEMA, 'type': 'status', 't': round(self.now(), 4), 'link': self.link,
                'link_text': self.link_text, 'warnings': warnings, 'range_method': estimator.method,
                'calibration': estimator.calibration,
                'recording': self.session.folder.name if self.session else None,
                'sources': {estimator.source: {'rate_hz': self.rate(),
                                               'last_t': round(self.arrivals[-1], 4) if self.arrivals else None}}}

    def height_warnings(self):
        config = self.estimator.config
        return [f'The range of A{k} is shorter than its height above the tag '
                f'({abs(config.anchors[int(k)].z - config.tag_z):.2f} m), which is impossible. '
                f'Check z of A{k} and tag_z in the arena file.'
                for k, history in list(self.too_short.items()) if len(history) == 25 and sum(history) >= 20]

    def form(self):
        return form_values(self.estimator.config)

    def set_arena(self, form):
        """Use the values of the page from now on. Only a live map writes them to its arena file."""
        with self.lock:
            old = self.estimator
            text, config, warnings = build(old.config, form, self.mode)
            estimator = UwbEstimator(config, old.method, old.solver)
            saved = self.mode == 'live' and self.config_path is not None
            if saved:
                save(self.config_path, text)
                if self.session:
                    self.session.new_arena(self.config_path)
            self.estimator, self.warnings = estimator, warnings
            self.id, self.last, self.ignored = uuid.uuid4().hex[:8], None, None
            self.too_short = {}
            self.hub.restart(self.arena())  # the page forgets the trail of the old geometry
            for callback in self.on_arena:
                callback(config)
        print(f'arena changed from the page{", saved to " + Path(self.config_path).name if saved else ""}', flush=True)
        return {'saved': saved, 'warnings': warnings}

    def set_method(self, method):
        with self.lock:
            self.estimator.set_method(method)
        print(f'ranges are now {method}', flush=True)

    def link_down(self, text):
        self.link, self.link_text = 'down', text

    def handle(self, packet, time_utc):
        """One packet: estimate, record, show. Returns the pose message, or None if it was ignored."""
        with self.lock:
            return self._handle(packet, time_utc)

    def _handle(self, packet, time_utc):
        t, config = self.now(), self.estimator.config
        self.link, self.link_text = 'up', ''
        record = self.estimator.process(packet, 'serial' if self.mode == 'live' else self.mode, time_utc)
        if record is None:
            if (packet['tag_id'], packet.get('set_id')) != (config.tag_id, config.set_id):
                self.ignored = (f"Ignoring packets from T{packet['tag_id']} set {packet.get('set_id')}; "
                                f'the arena file says T{config.tag_id} set {config.set_id}.')
            return None
        self.arrivals.append(t)
        self.fixes[record['fix_status']] += 1
        if self.session:
            self.session.write(record)
        self.last = self.estimator.message(record, t)
        for key, anchor in self.last['details']['anchors'].items():
            if anchor['status'] == 'OK' and int(key) in config.anchors:
                self.too_short.setdefault(key, deque(maxlen=25)).append(
                    anchor['excluded'] == 'range_shorter_than_height_difference')
        self.hub.publish(self.last)
        return self.last

    def report(self):
        """One terminal line about the current state."""
        age = self.now() - self.arrivals[-1] if self.arrivals else None
        if self.link == 'down':
            state = f'SERIAL LINK DOWN: {self.link_text}'
        elif self.link == 'ended':
            state = 'end of the recording'
        elif age is None:
            state = 'waiting for the first packet'
        elif age > STALE_AFTER_S:
            state = f'STALE: no data for {age:.0f} s'
        else:
            m = self.last
            place = f"x={m['pose']['x']:+.2f} y={m['pose']['y']:+.2f} m" if m['pose'] else m['reason']
            anchors = ' '.join(f"A{k}:{a['status']}" + ('' if a['raw'] is None else f"({a['raw']:.2f} m)")
                               for k, a in m['details']['anchors'].items())
            state = f"{m['status']} {place} | {anchors} | {self.rate():.1f} Hz"
        todo = ', '.join(f'A{i}' for i in self.estimator.config.unmeasured)
        return (f'{state} | ranges {self.estimator.method} | browsers {len(self.hub.clients)}'
                + (f' | WARNING: {todo} still TODO in the arena file' if todo else '')
                + ''.join(f'\n  WARNING {text}' for text in self.height_warnings()))

    def summary(self):
        elapsed = max(self.now(), 1e-6)
        return {'elapsed_s': round(elapsed, 1), 'fixes': dict(self.fixes),
                'mean_rate_hz': round(sum(self.fixes.values()) / elapsed, 2),
                'cpu_percent_of_one_core': round(100 * (time.process_time() - self.cpu_start) / elapsed, 1)}


def _interrupt(*_):
    raise KeyboardInterrupt


def prepare(config_path, mode, method=None, solver=None):
    config = load_config(config_path)
    errors, warnings = check_arena(config, mode)
    if errors:
        raise ValueError(f'{Path(config_path).name} needs fixing:\n' + '\n'.join(f'  - {text}' for text in errors))
    return LiveMap(UwbEstimator(config, method, solver), mode, warnings, config_path)


def _run(args, app, config_path, make_source, record=False):
    """make_source(stats, raw_path) -> source. Runs until Ctrl+C, a stop signal or --seconds."""
    for name in ('SIGTERM', 'SIGHUP'):  # SIGHUP: the SSH connection that started the map is gone
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _interrupt)
    try:
        server = MapServer((args.host, args.port), app)
    except OSError as exc:
        raise ValueError(f'cannot open http://{args.host}:{args.port} ({exc.strerror or exc}). Another map may still '
                         'be running, or this computer does not have that address.') from None
    source, stats, finished = None, CaptureStats(), threading.Event()

    def reporter():
        while not finished.wait(REPORT_PERIOD_S):
            print(app.report(), flush=True)

    server.start()
    try:
        if record:
            app.session = Session(args.sessions, config_path, {
                'mode': app.mode, 'range_method_at_start': app.estimator.method,
                'solver': app.estimator.engine.solver, 'config_version': app.estimator.config.version})
        source = make_source(stats, app.session.raw_path if app.session else None)
        print(f'\n  Open    http://{args.host}:{server.server_port}\n  Stop    Ctrl+C\n  Arena   {Path(config_path).name}\n'
              f'  Ranges  {app.estimator.method}')
        if app.session:
            print(f'  Saving  {app.session.folder}')
        if args.host in ('0.0.0.0', '::'):
            print('  Note    anyone on any network this computer is on can open the page')
        for warning in app.warnings:
            print(f'  WARNING {warning}')
        print(flush=True)
        threading.Thread(target=reporter, daemon=True).start()
        deadline = float('inf') if args.seconds is None else time.monotonic() + args.seconds
        for packet, time_utc in source.packets():
            app.handle(packet, time_utc)
            if time.monotonic() >= deadline:
                break
        else:
            app.link = 'ended'
            while time.monotonic() < deadline:
                time.sleep(0.2)
    except KeyboardInterrupt:
        pass
    finally:
        finished.set()
        if source is not None:
            source.close()
        if app.session:
            app.session.close(dict(app.summary(), capture=stats.as_dict(), source=source.summary() if source else None))
        server.stop()
    print('\nMap stopped. ' + json.dumps(app.summary()), flush=True)
    return 0


def cmd_live(args):
    app = prepare(args.config, 'live', args.range, args.solver)
    return _run(args, app, args.config, lambda stats, raw_path: SerialSource(
        args.serial, stats, lambda: app.estimator.reset(), args.seconds, raw_path, app.link_down), record=True)


def cmd_replay(args):
    raw, saved_config = open_session(args.capture)
    config = args.config or saved_config or LIVE_CONFIG
    app = prepare(config, 'replay', args.range, args.solver)
    return _run(args, app, config, lambda stats, _: ReplaySource(
        raw, stats, lambda: app.estimator.reset(), args.speed, args.loop))


def cmd_demo(args):
    app = prepare(args.config, 'demo', args.range, args.solver)
    def source(stats, _):
        synthetic = SyntheticSource(app.estimator.config, args.noise_mm / 1000.0, faults=args.faults)
        app.on_arena.append(synthetic.set_config)
        return synthetic

    return _run(args, app, args.config, source)


def cmd_check(args):
    errors, warnings = check_arena(load_config(args.config))
    for text in errors:
        print(f'ERROR   {text}')
    for text in warnings:
        print(f'WARNING {text}')
    if errors:
        return 1
    print(f'{Path(args.config).name} can be used' + (', with the warnings above.' if warnings else '.'))
    return 0


def _port(text):
    value = int(text)
    if not 0 <= value <= 65535:
        raise ValueError
    return value


def _speed(text):
    value = float(text)
    if not 0 < value <= 100:
        raise ValueError
    return value


def add_commands(groups, default_serial):
    commands = groups.add_parser('map', help='live 2D map in the browser').add_subparsers(dest='command', required=True)

    def common(p):
        p.add_argument('--host', default='127.0.0.1', help='address to serve on (default: this computer only)')
        p.add_argument('--port', type=_port, default=8080)
        p.add_argument('--range', choices=METHODS, help='default: range_method in the arena file')
        p.add_argument('--solver', choices=SOLVERS, help='default: solver.name in the arena file')
        p.add_argument('--seconds', type=float, help='stop by itself after this long')

    p = commands.add_parser('live', help='tag on the serial port; saves every session')
    p.add_argument('--config', default=str(LIVE_CONFIG))
    p.add_argument('--serial', default=default_serial, help='serial port of the tag')
    p.add_argument('--sessions', default=str(SESSIONS), help='where session folders are saved')
    common(p)
    p.set_defaults(func=cmd_live)
    p = commands.add_parser('replay', help='a saved session folder or a recorded log')
    p.add_argument('capture')
    p.add_argument('--config', help='default: the arena file saved with the session')
    p.add_argument('--speed', type=_speed, default=1.0)
    p.add_argument('--loop', action='store_true')
    common(p)
    p.set_defaults(func=cmd_replay)
    p = commands.add_parser('demo', help='synthetic tag, no hardware')
    p.add_argument('--config', default=str(DEMO_CONFIG))
    p.add_argument('--noise-mm', type=float, default=20.0)
    p.add_argument('--faults', action='store_true', help='also play lost anchors, silence and leaving the arena')
    common(p)
    p.set_defaults(func=cmd_demo)
    p = commands.add_parser('check', help='check an arena file without starting the map')
    p.add_argument('--config', default=str(LIVE_CONFIG))
    p.set_defaults(func=cmd_check)
