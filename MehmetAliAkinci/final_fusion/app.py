"""Runs final_fusion with the existing UWB live map page: UWB orange, IMU blue, fusion green.

The map server, page, arena editor and UWB estimator are the live map's own (raptor/UWB/livemap), imported.
This module only adds: the IMU reader thread, the fusion engine, recording, replay / simulation clocks and
fixed colours per source on the page.
"""
from collections import deque
from http.server import ThreadingHTTPServer
import json
import math
from pathlib import Path
import signal
import threading
import time

from . import paths
from .engine import Engine
from livemap.app import LiveMap
from livemap.check import check_arena
from livemap.server import Handler, MapServer
from livemap.uwb import UwbEstimator
from localization.coordinate_system import load_config

COLOUR_FROM = "color: COLORS[Object.keys(sources).length % COLORS.length]"
COLOUR_TO = ("color: ({imu: '--s1', uwb: '--s2', fused: '--s3'})[m.source] "
             "|| COLORS[Object.keys(sources).length % COLORS.length]")
RATE_WINDOW_S = 2.0
REPORT_PERIOD_S = 5.0


def page_bytes():
    """The live map page with fixed colours: IMU blue (--s1), UWB orange (--s2), fusion green (--s3)."""
    text = paths.PAGE.read_text(encoding='utf-8')
    if COLOUR_FROM in text:
        text = text.replace(COLOUR_FROM, COLOUR_TO, 1)
    text = text.replace('<title>', '<title>final_fusion · ', 1)
    return text.encode('utf-8')


class RecordKeepingEstimator(UwbEstimator):
    """The live map's UWB estimator; also keeps the last fix record for the fusion."""
    last_record = None

    def process(self, packet, source, time_utc=None):
        self.last_record = super().process(packet, source, time_utc)
        return self.last_record


class FinalMap(LiveMap):
    def __init__(self, estimator, mode, warnings, config_path, engine, recorder=None, clock=None):
        super().__init__(estimator, mode, warnings, config_path)
        self.estimator.__class__ = RecordKeepingEstimator
        self.engine, self.recorder, self.clock = engine, recorder, clock
        self.published = {'imu': deque(maxlen=400), 'fused': deque(maxlen=400)}
        self.on_arena.append(self._arena_changed)

    def now(self):
        return self.clock() if self.clock is not None else super().now()

    # -- the arena was changed on the page: new frame, start the fusion again
    def _arena_changed(self, config):
        self.estimator.__class__ = RecordKeepingEstimator
        old = self.engine
        self.engine = Engine(old.c, old.origin, math.degrees(old.yaw0), old.simulated)
        self.engine.warn(self.now(), 'Alan değişti: IMU ve füzyon yeniden başlatıldı (kalibrasyon için robotu kıpırdatmayın).')

    def _publish(self, messages):
        for m in messages:
            self.hub.publish(m)
            if m['pose'] is not None and m['source'] in self.published:
                self.published[m['source']].append(m['t'])

    def _handle(self, packet, time_utc):
        t = self.now()
        if self.recorder is not None:
            self.recorder.uwb(t, packet, time_utc)
        message = super()._handle(packet, time_utc)
        record = self.estimator.last_record if message is not None else None
        if record is not None:
            self._publish(self.engine.uwb_record(t, record))
        return message

    def on_imu(self, t, raw, flags):
        with self.lock:
            if self.recorder is not None:
                self.recorder.imu(t, raw, flags)
            self._publish(self.engine.imu_sample(t, raw, flags))

    def on_imu_event(self, t, kind, detail):
        with self.lock:
            if self.recorder is not None:
                self.recorder.event(t, kind, detail)
            self.engine.imu_event(t, kind, detail)
            print(f'IMU event {kind}: {json.dumps(detail, ensure_ascii=False)[:200]}', flush=True)

    def tick(self):
        with self.lock:
            self._publish(self.engine.tick(self.now()))

    def _rate(self, times):
        now = self.now()
        recent = [t for t in list(times) if t > now - RATE_WINDOW_S]
        if len(recent) < 2 or now - recent[-1] > 1.0:
            return 0.0
        return round((len(recent) - 1) / max(recent[-1] - recent[0], 1e-6), 2)

    def status(self):
        s = super().status()
        with self.lock:
            s['warnings'] = self.engine.warnings(self.now()) + s['warnings']
        for name, times in self.published.items():
            s['sources'][name] = {'rate_hz': self._rate(times), 'last_t': round(times[-1], 4) if times else None}
        return s

    def report(self):
        line = super().report()
        with self.lock:
            imu = self.engine.imu_message(self.now())
            fused = self.engine.fused_message(self.now())
        def show(m):
            if m['pose'] is None:
                return f"{m['status']} ({m['reason']})"
            return f"{m['status']} x={m['pose']['x']:+.2f} y={m['pose']['y']:+.2f}"
        return f'{line}\n  IMU {show(imu)} | FUSED {show(fused)}'


class FinalHandler(Handler):
    def do_GET(self):
        if self.path.split('?')[0] == '/':
            return self._send(200, 'text/html; charset=utf-8', page_bytes())
        return super().do_GET()


class FinalServer(MapServer):
    def __init__(self, address, app):
        self.app, self.stopping = app, threading.Event()
        ThreadingHTTPServer.__init__(self, address, FinalHandler)


def make_app(arena_path, mode, engine, recorder=None, clock=None, method=None, solver=None):
    config = load_config(arena_path)
    errors, warnings = check_arena(config, 'live' if mode == 'live' else 'demo')
    if errors:
        raise ValueError(f'{Path(arena_path).name} needs fixing:\n' + '\n'.join(f'  - {text}' for text in errors))
    return FinalMap(UwbEstimator(config, method, solver), mode, warnings, str(arena_path), engine, recorder, clock)


def _interrupt(*_):
    raise KeyboardInterrupt


def serve(app, host, port, body, seconds=None, hold=False):
    """Starts the page, a ticker and a terminal report, then runs body(expired) (the data loop) until it
    returns, Ctrl+C, a stop signal or ``seconds``. hold: keep the page open after the data ended (Ctrl+C)."""
    for name in ('SIGTERM', 'SIGHUP'):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _interrupt)
    try:
        server = FinalServer((host, port), app)
    except OSError as exc:
        raise ValueError(f'cannot open http://{host}:{port} ({exc.strerror or exc}). Another map may still be '
                         'running, or this computer does not have that address.') from None
    finished = threading.Event()

    def ticker():
        last_report = time.monotonic()
        while not finished.wait(0.5):
            app.tick()
            if time.monotonic() - last_report >= REPORT_PERIOD_S:
                last_report = time.monotonic()
                print(app.report(), flush=True)

    server.start()
    print(f'\n  Open    http://{host}:{server.server_port}\n  Stop    Ctrl+C\n  Mode    {app.mode}'
          + ('\n  Note    SİMÜLE VERİ (synthetic, no sensors)' if app.engine.simulated else ''), flush=True)
    for warning in app.warnings:
        print(f'  WARNING {warning}', flush=True)
    threading.Thread(target=ticker, daemon=True).start()
    deadline = None if seconds is None else time.monotonic() + seconds
    try:
        body(lambda: deadline is not None and time.monotonic() >= deadline)
        if app.link != 'down':
            app.link = 'ended' if app.mode != 'live' else app.link
        if hold and deadline is None:
            print('End of the data. The page stays open; Ctrl+C to stop.', flush=True)
        while (hold and deadline is None) or (deadline is not None and time.monotonic() < deadline):
            time.sleep(0.2)
    except KeyboardInterrupt:
        pass
    finally:
        finished.set()
        server.stop()
    return app.engine.summary()
