"""Serves the page and streams state messages to it (Server-Sent Events). Standard library only.

GET /        the page
GET /events  stream of state messages, see state.py
GET /state   the latest messages as one JSON document
POST /range  {"method": "raw" | "calibrated"}
GET /arena-form   the values of the setup form
POST /arena       the same shape: use these values (a live map also saves them to its arena file)

There is no login: serve it on an address that only you can reach.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import queue
import socketserver
import threading
import time

PAGE = Path(__file__).resolve().parent / 'index.html'
STATUS_PERIOD_S = 0.5
SWITCHABLE = ('raw', 'calibrated')


class Hub:
    """Hands every published message to every connected browser."""

    def __init__(self):
        self.lock = threading.Lock()
        self.clients, self.latest = set(), {}

    def publish(self, message):
        with self.lock:
            self.latest[message['source']] = message
            for client in self.clients:
                if client.full():  # a stalled browser: drop its oldest message
                    try:
                        client.get_nowait()
                    except queue.Empty:
                        pass
                client.put_nowait(message)

    def restart(self, arena):
        """A new arena: forget the old poses and tell every browser."""
        with self.lock:
            self.latest.clear()
            for client in self.clients:
                while not client.empty():
                    try:
                        client.get_nowait()
                    except queue.Empty:
                        break
                client.put_nowait(arena)

    def subscribe(self):
        client = queue.Queue(maxsize=50)
        with self.lock:
            for message in self.latest.values():
                client.put_nowait(message)
            self.clients.add(client)
        return client

    def unsubscribe(self, client):
        with self.lock:
            self.clients.discard(client)

    def snapshot(self):
        with self.lock:
            return list(self.latest.values())


class MapServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != 'nt'  # on Windows this would let two servers share one port

    def __init__(self, address, app):
        self.app, self.stopping = app, threading.Event()
        super().__init__(address, Handler)

    def server_bind(self):  # without the standard reverse DNS lookup, which can hang without internet
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request, client_address):
        pass  # a browser that went away

    def start(self):
        threading.Thread(target=self.serve_forever, kwargs={'poll_interval': 0.1}, daemon=True).start()

    def stop(self):
        self.stopping.set()
        self.shutdown()
        self.server_close()


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    timeout = 20  # a browser that stopped reading must not hold its thread for ever

    def log_message(self, *args):
        pass

    def _headers(self, status, kind, length=None):
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; "
                         "script-src 'unsafe-inline'; connect-src 'self'; img-src data:; frame-ancestors 'none'")
        if length is None:
            self.send_header('Connection', 'close')
            self.close_connection = True
        else:
            self.send_header('Content-Length', str(length))
        self.end_headers()

    def _json(self, status, document):
        self._send(status, 'application/json', json.dumps(document).encode())

    def _send(self, status, kind, body):
        self._headers(status, kind, len(body))
        self.wfile.write(body)

    def do_GET(self):
        path, app = self.path.split('?')[0], self.server.app
        if path == '/':
            self._send(200, 'text/html; charset=utf-8', PAGE.read_bytes())
        elif path == '/state':
            self._json(200, {'arena': app.arena(), 'status': app.status(), 'poses': app.hub.snapshot()})
        elif path == '/arena-form':
            self._json(200, app.form())
        elif path == '/events':
            self._stream(app)
        else:
            self._json(404, {'error': 'not found'})

    def _stream(self, app):
        self._headers(200, 'text/event-stream')
        client = app.hub.subscribe()
        try:
            self.wfile.write(b'retry: 1000\n')
            self._event(app.arena())
            status_at = float('-inf')
            while not self.server.stopping.is_set():
                if time.monotonic() - status_at >= STATUS_PERIOD_S:
                    status_at = time.monotonic()
                    self._event(app.status())
                try:
                    self._event(client.get(timeout=max(0.01, status_at + STATUS_PERIOD_S - time.monotonic())))
                except queue.Empty:
                    pass
        finally:
            app.hub.unsubscribe(client)

    def _event(self, message):
        self.wfile.write(b'data: ' + json.dumps(message, separators=(',', ':')).encode() + b'\n\n')
        self.wfile.flush()

    def do_POST(self):
        self.close_connection = True
        # Another website cannot send this content type without a preflight, which is never answered.
        if self.path not in ('/range', '/arena') or self.headers.get('Content-Type') != 'application/json':
            return self._json(404, {'error': 'not found'})
        try:
            length = int(self.headers.get('Content-Length', 0))
            if not 0 < length <= (200 if self.path == '/range' else 2000):
                raise ValueError('bad request size')
            request = json.loads(self.rfile.read(length))
            if self.path == '/arena':
                return self._json(200, self.server.app.set_arena(request))
            method = request['method']
            if method not in SWITCHABLE:
                raise ValueError(f'method must be one of {", ".join(SWITCHABLE)}')
            self.server.app.set_method(method)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            return self._json(400, {'error': str(exc)})
        self._json(200, {'method': method})
