"""Local control page: GET / , /state, /camera.jpg; POST /cmd. Binds to 127.0.0.1 only.

Handlers never touch the simulator: commands go through a queue to the controller loop, which answers them.
"""
import json
import queue
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import settings as S

MAX_BODY = 65536


class Page:
    def __init__(self, port):
        self.commands, self.state, self.jpeg, self.static = queue.Queue(maxsize=200), {}, None, {}
        page = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def reply(self, code, body, kind='application/json; charset=utf-8'):
                if not isinstance(body, bytes):
                    body = json.dumps(body, ensure_ascii=False, default=str).encode()
                self.send_response(code)
                for k, v in (('Content-Type', kind), ('Content-Length', len(body)), ('Cache-Control', 'no-store'),
                             ('X-Content-Type-Options', 'nosniff')):
                    self.send_header(k, str(v))
                self.end_headers()
                self.wfile.write(body)

            def local(self):
                """Refuse other sites' pages and DNS rebinding."""
                names = {f'127.0.0.1:{page.port}', f'localhost:{page.port}'}
                origin = self.headers.get('Origin')
                return self.headers.get('Host') in names and (origin is None or origin.split('://')[-1] in names)

            def do_GET(self):
                path = self.path.split('?')[0]
                if not self.local():
                    return self.reply(403, {'error': 'forbidden'})
                if path == '/':
                    return self.reply(200, (S.SIM / 'web' / 'index.html').read_bytes(), 'text/html; charset=utf-8')
                if path == '/state':
                    return self.reply(200, page.state)
                if path == '/static':
                    return self.reply(200, page.static)
                if path == '/camera.jpg':
                    return self.reply(200, page.jpeg, 'image/jpeg') if page.jpeg else self.reply(404, {'error': 'no frame'})
                self.reply(404, {'error': 'not found'})

            def do_POST(self):
                if not self.local() or self.path != '/cmd' or not (self.headers.get('Content-Type') or '').startswith('application/json'):
                    return self.reply(403, {'error': 'forbidden'})
                try:
                    size = int(self.headers.get('Content-Length', 0))
                    command = json.loads(self.rfile.read(size)) if 0 < size <= MAX_BODY else None
                except ValueError:
                    command = None
                if not isinstance(command, dict) or not isinstance(command.get('cmd'), str):
                    return self.reply(400, {'error': 'bad command'})
                box = {'command': command, 'done': threading.Event(), 'result': None}
                try:
                    page.commands.put_nowait(box)
                except queue.Full:
                    return self.reply(503, {'ok': False, 'error': 'komut kuyruğu dolu'})
                if not box['done'].wait(15):
                    return self.reply(504, {'ok': False, 'error': 'simülatör yanıt vermedi'})
                self.reply(200, box['result'])

        self.server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def handle(self, execute):
        """Run the waiting commands in the caller's thread."""
        while True:
            try:
                box = self.commands.get_nowait()
            except queue.Empty:
                return
            try:
                box['result'] = {'ok': True, **(execute(dict(box['command'])) or {})}
            except (ValueError, KeyError, TypeError, OSError) as exc:
                box['result'] = {'ok': False, 'error': str(exc) or type(exc).__name__}
            box['done'].set()
