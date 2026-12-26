"""The real system from the PC: the map page on this computer, the sensors and estimators on the Pi.

    browser --http--> station (this PC, 127.0.0.1:8090)
                         |--ssh/scp--> Pi: check what runs there, copy the code, start, stop, fetch sessions
                         |--http-----> Pi program (fusion_cli.py live, port 8090): /events, /control, /arena

The Pi program reads the IMU and the tag's serial port (the only reader of it) and runs the estimators,
exactly as before. The station only shows and forwards: it reads no sensor, estimates nothing and never
plays recorded or synthetic data. If the Pi cannot be reached, the page still opens here and says what
failed (SSH, copying, starting, the stream), and the station tries again at growing intervals (RETRY_S).

It never stops another program: if the old UWB live map (or the IMU recorder live.py) runs on the Pi, it
says so and waits. The Pi program runs detached from SSH (setsid nohup), so a lost network does not stop a
recording; the station reconnects to it. Ctrl+C here stops it (SIGTERM: a running recording is closed as
incomplete) and copies the new sessions to fusion/data/sessions.

Arena: the PC file raptor/UWB/config/arena_live.yaml is the one copied to the Pi at every start. Saving on
the page applies the values to the running Pi program (which saves its copy) and then writes the PC file;
without the Pi it writes the PC file only. Never while recording.

The SSH key stays in this process: the browser never sees it. There is no password anywhere.
"""
from collections import deque
import io
import json
import re
import subprocess
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import arena_edit, estimator_ui, paths
from livemap.state import SCHEMA, arena_message
from localization.coordinate_system import load_config

from .imu_profile import packed, select
from .runtime import RECORDING_REFUSES_ARENA
from .status import ORDER, TITLES, unknown_rows
from .web import GAP_S, TrailHub, empty_arena, params_sha

RETRY_S = (2, 4, 8, 15, 30)          # seconds between attempts; the last one repeats
BLOCKED_RETRY_S = 10                 # another program holds a sensor: look again this often
STREAM_TIMEOUT_S = 5.0               # the Pi sends a status twice a second: silence this long = lost
REMOTE = 'raptor/fusion_root'        # on the Pi, separate from raptor/uwb_cal and raptor/imu_odometry
SSH_OPTIONS = ['-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
               '-o', 'ServerAliveInterval=5', '-o', 'ServerAliveCountMax=3']
CODE = ['fusion', 'imu_odometry/odometry.py', 'imu_odometry/recording.py', 'imu_odometry/live.py',
        'imu_odometry/i2c_guard.py', 'imu_odometry/accel_profile.py', 'imu_odometry/simulate.py', 'raptor/UWB/communication', 'raptor/UWB/localization', 'raptor/UWB/ranging',
        'raptor/UWB/livemap', 'raptor/UWB/uwb_cli.py', 'raptor/UWB/config/calibration/ACTIVE_PROFILE',
        'raptor/UWB/config/calibration/models', 'raptor/UWB/config/calibration/profiles',
        # fusion/uwb_ins (default engine): the reused IMU stages S0-S3/S6, their configs and imports
        'raptor/IMU/algorithms', 'raptor/IMU/calibration', 'raptor/IMU/acquisition', 'raptor/IMU/configs',
        'raptor/IMU/analysis/__init__.py', 'raptor/IMU/analysis/validate_dataset.py']
PI_PROFILE = 'fusion/imu_profile.json'   # the profile chosen with --imu-profile, as copied to the Pi
SAFE_NAME = re.compile(r'^[A-Za-z0-9_.-]+$')
SAFE_SET = re.compile(r"^[A-Za-z0-9_.]+=[^'\\\n\r]*$")      # goes into the Pi's shell inside single quotes

BLOCKED = {
    'MAP': ('Pi’de eski UWB canlı haritası (uwb_cli.py map live) çalışıyor ve etiketin seri portunu tutuyor; '
            'aynı portu iki program okuyamaz. Bu program onu kapatmaz. Kapatmak için PC’de: '
            '..\\raptor\\UWB\\live_map.ps1 -Stop (haritanın sayfasında girilen alan değerlerini de PC’ye kopyalar). '
            'Sonra “Yeniden dene” (ya da 10 s bekleyin).'),
    'PAGE': ('Eski UWB haritasının sayfasında girilen alan değerleri henüz PC’ye kopyalanmadı '
             '(Pi’de raptor/uwb_cal/config/{name}.page). Önce PC’de: ..\\raptor\\UWB\\live_map.ps1 -Stop, '
             'sonra “Yeniden dene”.'),
    'IMUREC': ('Pi’de IMU kayıt ya da kalibrasyon programı (imu_odometry: live.py, calibrate_record.py, '
               'record_sensors.py) çalışıyor; IMU’yu iki program aynı anda okumamalı. '
               'Onu kendi terminalinde Ctrl+C ile durdurun, sonra “Yeniden dene”.'),
}


# ---- the Pi's shell
def probe_command(arena_name):
    # [x] keeps pgrep from matching the shell that runs this very command.
    return ("pgrep -f '[u]wb_cli.py map live' >/dev/null && echo MAP; "
            f"test -f raptor/uwb_cal/config/{arena_name}.page && echo PAGE; "
            "pgrep -f '[l]ive[.]py|[c]alibrate_record[.]py|[r]ecord_sensors[.]py' >/dev/null && echo IMUREC; "
            "pgrep -f '[f]usion_cli.py live' >/dev/null && echo FUSION; true")


def start_command(arena_name, host, port, assignments=(), no_imu=False, no_uwb=False, imu_profile=False,
                  accel_range_g=2):
    """Unpack the copied code and start the program detached from this SSH session (it keeps running, and
    recording, if the network drops). Prints STARTED, or EXITED and the end of its log."""
    args = ['python3', '-u', 'fusion/fusion_cli.py', 'live', '--host', host, '--port', str(int(port)),
            '--arena', f'raptor/UWB/config/{arena_name}']
    for item in assignments:
        args += ['--set', f"'{item}'"]
    if no_imu:
        args.append('--no-imu')
    elif accel_range_g in (2, 4):
        args += ['--accel-range-g', str(int(accel_range_g))]
    else:
        raise ValueError('Invalid accelerometer range')
    if no_uwb:
        args.append('--no-uwb')
    if imu_profile:
        args += ['--imu-profile', PI_PROFILE]
    return (f'mkdir -p {REMOTE} && cd {REMOTE} && tar xmf ~/fusion_live.tar && rm ~/fusion_live.tar && '
            'mkdir -p fusion/data && echo "=== start $(date -Is)" >> fusion/data/live.log && '
            f"(setsid nohup {' '.join(args)} >> fusion/data/live.log 2>&1 < /dev/null &) ; sleep 4; "
            "if pgrep -f '[f]usion_cli.py live' >/dev/null; then echo STARTED; "
            'else echo EXITED; tail -n 25 fusion/data/live.log; fi')


STOP_COMMAND = "pkill -TERM -f '[f]usion_cli.py live' && sleep 3; ! pgrep -f '[f]usion_cli.py live'"
LOG_COMMAND = f'tail -n 25 {REMOTE}/fusion/data/live.log 2>/dev/null || true'
SESSIONS_COMMAND = f'test -d {REMOTE}/fusion/data/sessions && ls -1 {REMOTE}/fusion/data/sessions || true'


class SshTransport:
    """ssh and scp of this computer (Windows OpenSSH or Git's), with the key file and batch mode."""

    def __init__(self, address, user='raptor', key=None):
        self.address, self.key = address, key
        self.target = f'{user}@{address}'
        self.options = (['-i', str(key)] if key else []) + SSH_OPTIONS

    def _call(self, argv, timeout):
        try:
            done = subprocess.run(argv, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL, check=False)
        except FileNotFoundError:
            return 127, '', f'{argv[0]}: command not found on this computer'
        except subprocess.TimeoutExpired:
            return 124, '', f'{argv[0]} did not finish within {timeout} s'
        return done.returncode, done.stdout.decode('utf-8', 'replace'), done.stderr.decode('utf-8', 'replace')

    def run(self, command, timeout=30):
        return self._call(['ssh', *self.options, self.target, command], timeout)

    def copy_to(self, local, remote, timeout=180):
        code, _, err = self._call(['scp', '-q', *self.options, str(local), f'{self.target}:{remote}'], timeout)
        return code, err

    def copy_from(self, remote, local, timeout=600):
        code, _, err = self._call(['scp', '-q', '-r', *self.options, f'{self.target}:{remote}', str(local)], timeout)
        return code, err


def ssh_problem(code, err, key=None):
    """What an SSH failure means, from its own text. It never says "the Pi is off": that is not observable."""
    text = (err or '').strip()
    low = text.lower()
    last = text.splitlines()[-1] if text else ''
    if code == 127:
        return 'bu bilgisayarda ssh/scp komutu bulunamadı (Windows OpenSSH istemcisi kurulu mu?).'
    if code == 124:
        return 'SSH yanıt vermedi (zaman aşımı).'
    if 'permission denied' in low:
        return f'SSH anahtarı kabul edilmedi ({key}).'
    if 'identity file' in low or ('no such file' in low and key and str(key) in text):
        return f'SSH anahtar dosyası bulunamadı ya da okunamadı: {key}.'
    if 'could not resolve' in low:
        return 'Pi’nin adresi çözülemedi.'
    if 'host key verification failed' in low:
        return 'Pi’nin SSH kimliği bilinenle uyuşmuyor (known_hosts).'
    if 'timed out' in low:
        return 'ağ üzerinden yanıt gelmedi (zaman aşımı). Pi açık mı, Tailscale bu bilgisayarda ve Pi’de bağlı mı?'
    if 'no route to host' in low or 'network is unreachable' in low:
        return 'ağda Pi’ye giden yol yok. Tailscale bağlı mı?'
    if 'connection refused' in low:
        return 'Pi’nin adresine ulaşıldı ama SSH bağlantıyı reddetti.'
    if 'closed' in low or 'reset' in low:
        return 'SSH bağlantısı kurulurken koptu.'
    return f'SSH başarısız (çıkış kodu {code}): {last or "ayrıntı yok"}'


def http_problem(exc):
    reason = getattr(exc, 'reason', exc)
    if isinstance(reason, ConnectionRefusedError):
        return 'Pi’ye ulaşılıyor ama füzyon programı bu portta yanıt vermiyor'
    if isinstance(reason, (TimeoutError,)) or 'timed out' in str(reason).lower():
        return 'Pi’deki programdan yanıt gelmedi (zaman aşımı)'
    return f'Pi’deki programa bağlanılamadı ({reason})'


# ---- what is copied to the Pi
def deploy_stamp(root=paths.ROOT):
    def git(*args):
        try:
            done = subprocess.run(['git', '-C', str(root), *args], capture_output=True, timeout=5, check=False)
        except (OSError, subprocess.SubprocessError):
            return None
        return done.stdout.decode('utf-8', 'replace').strip() if done.returncode == 0 else None
    status = git('status', '--porcelain', '--', 'fusion', 'imu_odometry', 'raptor/UWB/communication',
                 'raptor/UWB/localization', 'raptor/UWB/ranging', 'raptor/UWB/livemap')
    return {'git_commit': git('rev-parse', 'HEAD'), 'git_dirty': bool(status),
            'deployed_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'from': 'station.py'}


def pack(archive, arena_path, root=paths.ROOT, stamp=None, imu_profile=None):
    """The code only (no data, no caches), in the same relative layout, so fusion/paths.py holds on the Pi."""
    def keep(info):
        parts = info.name.split('/')
        if ('__pycache__' in parts or parts[:2] == ['fusion', 'data'] or parts[:2] == ['fusion', 'tests']
                or parts[:2] == ['fusion', 'analysis'] or parts[:3] == ['fusion', 'uwb_ins', 'results']
                or parts[:2] == ['fusion', 'imu_research']          # offline research harness, never needed live
                or info.name.endswith(('.pyc', '.tmp'))):
            return None
        info.uid = info.gid = 0
        info.uname = info.gname = ''
        return info

    with tarfile.open(archive, 'w') as tar:
        for name in CODE:
            tar.add(Path(root) / name, arcname=name, filter=keep)
        tar.add(arena_path, arcname=f'raptor/UWB/config/{Path(arena_path).name}', filter=keep)
        made = {'fusion/DEPLOYED_VERSION.json': json.dumps(stamp or deploy_stamp(root), indent=2).encode()}
        if imu_profile:
            made[PI_PROFILE] = packed(imu_profile)
        for name, data in made.items():
            info = tarfile.TarInfo(name)
            info.size, info.mtime = len(data), int(time.time())
            tar.addfile(info, io.BytesIO(data))


class Station:
    """The page's app (web.FusionHandler talks to it) and the link to the Pi (one thread)."""
    mode = 'live'
    purpose = 'live'

    def __init__(self, pi_address, port=8090, arena_path=paths.LIVE_ARENA, assignments=(), transport=None,
                 no_imu=False, no_uwb=False, key=None, sessions_dir=paths.SESSIONS, base_url=None,
                 retry_s=RETRY_S, blocked_retry_s=BLOCKED_RETRY_S, clock=time.monotonic, imu_profile=None,
                 accel_range_g=2):
        self.accel_range_g = accel_range_g
        self.address, self.port = pi_address, int(port)
        self.arena_path = Path(arena_path)
        if not SAFE_NAME.match(self.arena_path.name):
            raise ValueError(f'arena file name {self.arena_path.name!r}: use letters, digits, _ . - only')
        self.assignments = list(assignments)
        for item in self.assignments:
            if not SAFE_SET.match(item):
                raise ValueError(f'--set {item!r}: NAME=VALUE without quotes or backslashes')
        self.imu_profile = imu_profile
        # also refuses a bad --set and an unusable profile
        self.expected_sha = params_sha(select(imu_profile, None, self.assignments)[0])
        self.transport = transport or SshTransport(pi_address, key=key)
        self.no_imu, self.no_uwb, self.key = no_imu, no_uwb, key
        self.sessions_dir = Path(sessions_dir)
        self.base_url = base_url or f'http://{pi_address}:{self.port}'
        self.retry_s, self.blocked_retry_s, self.clock = tuple(retry_s), blocked_retry_s, clock
        self.hub = TrailHub()
        self.notices = deque(maxlen=8)
        self.lock = threading.RLock()
        self.wake, self.stopping = threading.Event(), threading.Event()
        self.thread = None
        self.state, self.level, self.text = 'starting', 'wait', 'Başlatılıyor…'
        self.attempt, self.retry_at, self.log_tail = 0, None, ''
        self.reached = False                 # an SSH command has worked at least once
        self.ours = False                    # this station started (or attached to) the Pi program
        self.pi_arena = self.pi_status = None
        self.pi_status_at = self.connected_at = self.lost_at = None
        self.local = None                    # arena message from the PC file (before the Pi answers)
        self._load_local()

    # ---- states
    def _set(self, state, level, text, log_tail=None):
        with self.lock:
            self.state, self.level, self.text = state, level, text
            if log_tail is not None:
                self.log_tail = log_tail

    def notice(self, message):
        self.notices.append({'at': time.strftime('%H:%M:%S'), 'text': message})

    @property
    def connected(self):
        return self.state == 'connected'

    # ---- the link thread
    def start(self):
        self.thread = threading.Thread(target=self.run, name='pi-link', daemon=True)
        self.thread.start()

    def retry(self):
        with self.lock:
            self.attempt = 0
            if self.state in ('exited', 'start_failed'):
                self.ours = False                # start it again
        self.wake.set()

    def _sleep(self, seconds):
        with self.lock:
            self.retry_at = None if seconds is None else self.clock() + seconds
        self.wake.wait(seconds)
        self.wake.clear()
        with self.lock:
            self.retry_at = None

    def run(self):
        while not self.stopping.is_set():
            try:
                outcome = self._attempt()
            except Exception as exc:     # noqa: BLE001 - shown on the page, then tried again
                self._set('error', 'error', f'Beklenmeyen hata: {type(exc).__name__}: {exc}')
                outcome = 'retry'
            if self.stopping.is_set():
                break
            if outcome == 'retry':
                delay = self.retry_s[min(self.attempt, len(self.retry_s) - 1)]
                self.attempt += 1
                self._sleep(delay)
            elif outcome == 'blocked':
                self._sleep(self.blocked_retry_s)
            elif outcome == 'manual':
                self._sleep(None)            # until "Yeniden dene"
            else:                            # 'lost': reconnect at once once, then back off
                self._sleep(self.retry_s[0])

    def _attempt(self):
        self._set('checking', 'wait', 'Pi kontrol ediliyor (SSH)…')
        code, out, err = self.transport.run(probe_command(self.arena_path.name), timeout=25)
        if code != 0:
            self._set('unreachable', 'error', 'Raspberry Pi’ye bağlanılamıyor: ' + ssh_problem(code, err, self.key))
            return 'retry'
        self.reached = True
        found = set(out.split())
        for key in ('MAP', 'PAGE', 'IMUREC'):
            if key in found:
                self._set('blocked', 'error', BLOCKED[key].format(name=self.arena_path.name))
                return 'blocked'
        if 'FUSION' in found:
            attached = not self.ours
            self.ours = True
        else:
            if self.ours:                      # it ran and is gone: say so, do not hide it by restarting
                _, tail, _ = self.transport.run(LOG_COMMAND, timeout=20)
                self._set('exited', 'error', 'Pi’deki füzyon programı durdu. Son satırları aşağıda; '
                          '“Yeniden dene” onu yeniden kopyalayıp başlatır.', tail.strip())
                return 'manual'
            problem = self._arena_problem()
            if problem:
                self._set('arena_invalid', 'error', problem)
                return 'manual'                      # until the panel saves valid values, or "Yeniden dene"
            outcome = self._deploy_and_start()
            if outcome:
                return outcome
            attached = False
        return self._follow(attached)

    def _arena_problem(self):
        """The check the live map and the Pi program make at start (livemap.check), before copying: a file
        it would refuse is reported here instead of as a program that exits on the Pi."""
        try:
            config = load_config(self.arena_path)
        except (OSError, ValueError) as exc:
            return f'PC’deki alan dosyası ({arena_edit.describe(self.arena_path)}) okunamadı: ' + arena_edit.turkish_all(exc)
        errors, _ = arena_edit.warnings_of(config, 'live')
        if errors:
            return ('Alan dosyasında hata var, program başlatılmadı: ' + ' '.join(errors) +
                    ' “Alan ve Anchor Ayarları”ndan düzeltip kaydedin.')
        return None

    def _deploy_and_start(self):
        self._set('deploying', 'wait', 'Program Pi’ye kopyalanıyor…')
        with tempfile.TemporaryDirectory(prefix='fusion_station_') as folder:
            archive = Path(folder) / 'fusion_live.tar'
            pack(archive, self.arena_path, imu_profile=self.imu_profile)
            code, err = self.transport.copy_to(archive, 'fusion_live.tar')
        if code != 0:
            self._set('deploy_failed', 'error', 'Program Pi’ye kopyalanamadı: ' + ssh_problem(code, err, self.key))
            return 'retry'
        self._set('starting', 'wait', 'Program Pi’de başlatılıyor…')
        code, out, err = self.transport.run(start_command(self.arena_path.name, self.address, self.port,
                                                          self.assignments, self.no_imu, self.no_uwb,
                                                          bool(self.imu_profile), self.accel_range_g), timeout=90)
        if code != 0:
            self._set('start_failed', 'error', 'Pi’de başlatma komutu çalışmadı: ' + ssh_problem(code, err, self.key))
            return 'retry'
        words = out.split()
        if 'STARTED' not in words:
            tail = out.split('EXITED', 1)[-1].strip()
            self._set('start_failed', 'error', 'Program Pi’de başladı ama hemen durdu. Pi’deki son satırlar aşağıda; '
                      'düzeltip “Yeniden dene”.', tail)
            return 'manual'
        self.ours = True
        self.notice('Program Pi’de başlatıldı.')
        return None

    def _follow(self, attached):
        """Wait for the program's page, then follow its stream until it breaks. Returns 'lost' or 'retry'."""
        deadline = self.clock() + 20.0
        while True:
            try:
                state = self._get('/state', timeout=5)
                break
            except (OSError, ValueError) as exc:
                if self.stopping.is_set():
                    return 'retry'
                if self.clock() > deadline:
                    self._set('http_failed', 'error', http_problem(exc) + f' ({self.base_url}).')
                    return 'retry'
                self._set('connecting', 'wait', 'Pi’deki programa bağlanılıyor…')
                time.sleep(1.0)
        try:
            trails = self._get('/trails', timeout=5)
        except (OSError, ValueError):
            trails = {}
        with self.lock:
            self._take(state['arena'])
            self.hub.replace_history(trails)
            self._take(state['status'])
            for pose in state.get('poses') or ():
                self.hub.publish(pose)
            was_lost = self.lost_at
            self.connected_at, self.lost_at, self.attempt = self.clock(), None, 0
            self.log_tail = ''
            how = 'zaten çalışan programa bağlanıldı' if attached else 'program bu oturumda başlatıldı'
            self._set('connected', 'ok', f'Bağlı: {self.address} ({how}).')
        if was_lost is not None:
            self.notice(f'Bağlantı yeniden kuruldu ({self.clock() - was_lost:.0f} s kesikti); '
                        'kesik sürede Pi hesaplamaya ve kayda devam etti.')
        try:
            with urllib.request.urlopen(self.base_url + '/events', timeout=STREAM_TIMEOUT_S) as stream:
                for line in stream:
                    if self.stopping.is_set():
                        return 'retry'
                    if line.startswith(b'data: '):
                        with self.lock:
                            self._take(json.loads(line[6:]))
        except (OSError, ValueError) as exc:
            why = http_problem(exc)
        else:
            why = 'Pi’deki program akışı kapattı'
        with self.lock:
            self.lost_at = self.clock()
            self._set('lost', 'error', f'Bağlantı kesildi ({why}); son konum güncel değil. Yeniden deneniyor.')
        return 'lost'

    def _take(self, message):
        kind = message.get('type')
        if kind == 'arena':
            if self.pi_arena is None or self.pi_arena.get('session') != message.get('session'):
                self.pi_arena = message
                self.hub.restart(self.arena())
            else:
                self.pi_arena = message
        elif kind == 'status':
            self.pi_status, self.pi_status_at = message, self.clock()
        elif kind == 'pose':
            self.hub.publish(message)

    # ---- HTTP to the Pi program
    def _get(self, path, timeout=5):
        with urllib.request.urlopen(self.base_url + path, timeout=timeout) as response:
            return json.loads(response.read())

    def _post(self, path, document, timeout=8):
        request = urllib.request.Request(self.base_url + path, data=json.dumps(document).encode(), method='POST',
                                         headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as exc:
            try:
                error = json.loads(exc.read()).get('error')
            except ValueError:
                error = None
            raise ValueError(error or f'Pi’deki program isteği reddetti (HTTP {exc.code})') from None
        except (OSError, ValueError) as exc:
            raise ValueError('Pi’deki programa ulaşılamadı: ' + http_problem(exc)) from None

    # ---- page documents
    def _load_local(self):
        try:
            config = load_config(self.arena_path)
        except (OSError, ValueError) as exc:
            message = empty_arena('live', 'pc-unreadable')
            error = arena_edit.turkish_all(exc)
        else:
            message = arena_message(config, 'pc-' + config.version, 'live', arena_edit.STALE_AFTER_S)
            error = None
        message['fusion'] = {'mode': 'live', 'purpose': 'live', 'synthetic': False, 'gap_s': GAP_S,
                             'stale_s': {'uwb': 1.0, 'imu': 0.5, 'fused': 0.5}, 'no_uwb': False,
                             'arena_file': arena_edit.describe(self.arena_path), 'arena_from': 'pc_file',
                             'arena_error': error}
        self.local = message

    def arena(self):
        with self.lock:
            message = dict(self.pi_arena) if self.pi_arena is not None else dict(self.local)
        message['fusion'] = dict(message.get('fusion') or {}, station=True, pi=self.address)
        return message

    def station_info(self):
        with self.lock:
            now = self.clock()
            return {'state': self.state, 'level': self.level, 'text': self.text, 'address': self.address,
                    'connected': self.connected, 'log_tail': self.log_tail,
                    'retry_in_s': None if self.retry_at is None else round(max(0.0, self.retry_at - now), 1),
                    'lost_for_s': None if self.lost_at is None else round(now - self.lost_at, 1),
                    'arena_file': arena_edit.describe(self.arena_path)}

    def _link_row(self, info):
        text, level = info['text'], info['level']
        if info['connected']:
            fusion = (self.pi_arena or {}).get('fusion') or {}
            reader = ((self.pi_status or {}).get('readers') or {}).get('imu') or {}
            actual = reader.get('range_g')
            if not self.no_imu and actual != self.accel_range_g and (actual is not None or self.accel_range_g == 4):
                level = 'warn'
                text += (f" IMU ±{self.accel_range_g} g ayarı doğrulanamadı. "
                         "Kayıt bittikten sonra fusion_live.ps1 -Stop ile durdurup yeniden başlatın.")
            if fusion.get('params_sha') and fusion['params_sha'] != self.expected_sha:
                level = 'warn'
                text += (' Pi’deki program başka parametrelerle başlatılmış (-Set farklı); yenileri için '
                         'fusion_live.ps1 -Stop ile durdurup yeniden başlatın.')
            if self.local and (self.local.get('fusion') or {}).get('arena_error') is None:
                pc_version = self.local['session'][3:]
                if fusion.get('config_version') and fusion['config_version'] != pc_version:
                    level = 'warn'
                    text += ' Pi’deki alan ayarları PC’deki dosyadan farklı.'
        else:
            if info['lost_for_s'] is not None:
                text += f" (kesik: {info['lost_for_s']:.0f} s)"
            if info['retry_in_s'] is not None:
                text += f" Yeniden deneme {info['retry_in_s']:.0f} s sonra."
        return {'key': 'link', 'title': TITLES['link'], 'level': level, 'text': text,
                'action': None if info['connected'] else 'retry'}

    def status(self):
        info = self.station_info()
        with self.lock:
            doc = dict(self.pi_status or {})
            age = None if self.pi_status_at is None else self.clock() - self.pi_status_at
        if doc.get('now') is not None and age is not None:          # the Pi's clock now, as far as known here
            doc['now'] = doc['t'] = round(doc['now'] + age, 4)
        doc.update(schema=SCHEMA, type='status', mode='live', purpose='live', synthetic=False, rate=1.0,
                   station=info, notices=list(doc.get('notices') or []) + list(self.notices))
        link = self._link_row(info)
        if info['connected']:
            rows = [link] + [row for row in doc.get('conditions') or () if row.get('key') != 'link']
            pi_alerts = list(doc.get('alerts') or ())
            if 'imu_estimator_view' not in doc:          # a Pi program older than the S1-S6 view
                doc['imu_estimator_view'] = estimator_ui.view(doc.get('imu_estimator'), None, True)
            doc['alerts'] = ([{'text': link['text'], 'action': 'advanced'}] if link['level'] == 'warn' else []) + pi_alerts
        else:
            template = [{'key': key, 'title': TITLES[key], 'level': 'unknown', 'text': '', 'action': None}
                        for key in ORDER[1:]]
            rows = unknown_rows([link] + template, 'Bilinmiyor: Pi’ye bağlı değil.')
            doc['alerts'] = [{'text': link['text'], 'action': 'retry'}]
            doc['readers'] = None
            doc['imu_estimator_view'] = estimator_ui.unknown_view('Pi’ye bağlı değil; çalışan IMU kestiricisi bilinmiyor.')
            local = (self.local or {}).get('fusion') or {}
            if local.get('arena_error'):
                doc['alerts'].append({'text': 'PC’deki alan dosyası okunamadı: ' + local['arena_error'], 'action': 'arena'})
            elif self.pi_arena is None:
                todo = [a['id'] for a in self.local['anchors'] if a['state'] == 'todo']
                if todo:
                    doc['alerts'].append({'text': 'Alan ayarları eksik: ' + ', '.join(f'A{i}' for i in todo) +
                                          ' ölçülmedi. “Alan ve Anchor Ayarları”ndan girin.', 'action': 'arena'})
        doc['conditions'] = rows
        return doc

    def sessions(self):
        return {'sessions': [], 'imu_recordings': [], 'scenarios': []}

    # ---- "Alan ve Anchor Ayarları": the PC file is the one copied to the Pi; the Pi applies it at once
    def arena_lock(self):
        with self.lock:
            recording = self.connected and (self.pi_status or {}).get('recording')
        return RECORDING_REFUSES_ARENA if recording else None

    def arena_form(self, source=None):
        config = load_config(self.arena_path)
        label = arena_edit.describe(self.arena_path)
        lock = self.arena_lock()
        target = ('Kaydedince: Pi’deki UWB konum çözücüsü bu değerleri hemen kullanır ve PC’deki dosya güncellenir.'
                  if self.connected else
                  'Pi bağlı değil: kaydedince yalnız PC’deki dosya değişir; Pi programı başlatılınca onu kullanır.')
        if source:
            loaded = load_config(arena_edit.source_path(source))
            notes = [f'Önceki bir oturumun dosyasından yüklendi: {source}. Sahada kontrol edilmedi; '
                     'şerit metreyle doğrulayın. Kaydedene kadar hiçbir şey değişmez.', target]
            document = arena_edit.form_document(loaded, label, lock is None, notes, units=config.units)
        else:
            notes = [f'Bu değerler {label} dosyasından okundu; sahada bugün kontrol edildikleri anlamına gelmez. '
                     'Şerit metreyle kontrol edin.', target]
            document = arena_edit.form_document(config, label, lock is None, notes)
        with self.lock:
            phase = ((((self.pi_status or {}).get('facts') or {}).get('experiment') or {}).get('phase')
                     if self.connected else None)
        document['lock'] = lock
        document['experiment_running'] = phase in ('calibrating', 'running')
        return document

    def arena_preview(self, form):
        return arena_edit.preview(load_config(self.arena_path), form, 'live')

    def set_arena(self, form):
        lock = self.arena_lock()
        if lock:
            raise ValueError(lock)
        text_, _, warnings = arena_edit.checked(load_config(self.arena_path), form, 'live')
        label = arena_edit.describe(self.arena_path)
        if self.connected:
            result = self._post('/arena', {'form': form})       # the Pi checks, applies and saves its copy
            arena_edit.write_atomic(self.arena_path, text_)
            message = (f'Kaydedildi: Pi’deki UWB konum çözücüsü bu değerleri kullanıyor; PC’deki {label} de '
                       'güncellendi.')
            if result.get('stopped_experiment'):
                message += ' Çalışan IMU/füzyon deneyi durduruldu: yeni başlangıç gerekli.'
            stopped = bool(result.get('stopped_experiment'))
        else:
            arena_edit.write_atomic(self.arena_path, text_)
            message = (f'Pi bağlı değil: değerler yalnız PC’deki {label} dosyasına kaydedildi. Pi programı '
                       'başlatılınca bunları kullanır.')
            stopped = False
        with self.lock:
            self._load_local()
            if self.pi_arena is None:
                self.hub.restart(self.arena())
            waiting = self.state == 'arena_invalid'
        if waiting:
            self.retry()                             # the file the start was waiting for is valid now
        self.notice(message)
        return {'ok': True, 'saved': True, 'file': label, 'text': message, 'warnings': warnings,
                'stopped_experiment': stopped}

    def arena_sources(self):
        return arena_edit.arena_sources()

    # ---- page actions: forwarded to the Pi program
    def control(self, name, value):
        if name == 'retry':
            self.retry()
            return {'ok': True, 'text': 'Yeniden deneniyor…'}
        if not self.connected:
            raise ValueError('Pi’ye bağlı değil, işlem yapılamadı: ' + self.text)
        result = self._post('/control', {'name': name, 'value': value})
        if name == 'clear_trails':
            self.hub.clear_trails()
        elif name == 'experiment_start':
            self.hub.clear_trails(('imu', 'fused'))
        return result

    # ---- end
    def shutdown(self):
        """Ctrl+C: stop the link, stop the Pi program (a running recording closes as incomplete), fetch sessions.
        Returns lines for the terminal."""
        self.stopping.set()
        self.wake.set()
        if self.thread is not None:
            self.thread.join(timeout=8)
        lines = []
        if not self.reached:
            return ['Pi’ye hiç ulaşılamadı: Pi’de bir şey durdurulmadı, oturum kopyalanmadı.']
        recording = (self.pi_status or {}).get('recording') if self.connected or self.pi_status else None
        if recording:
            lines.append(f"UYARI: kayıt sürerken durduruluyor; {recording.get('name')} EKSİK olarak kapanır.")
        lines += stop_pi(self.transport, self.key)
        lines += fetch_sessions(self.transport, self.sessions_dir, self.key)
        return lines


def stop_pi(transport, key=None):
    code, _, err = transport.run(STOP_COMMAND, timeout=30)
    if code == 0:
        return ['Pi’de füzyon programı çalışmıyor (durduruldu ya da zaten yoktu).']
    if code == 255:
        return ['Pi’ye ulaşılamadı: ' + ssh_problem(code, err, key) + ' Program Pi’de çalışmaya devam ediyor olabilir; '
                'ulaşınca: .\\fusion_live.ps1 -Stop']
    return ['Füzyon programı Pi’de hâlâ çalışıyor: .\\fusion_live.ps1 -Stop ile yeniden deneyin.']


def fetch_sessions(transport, local_root=paths.SESSIONS, key=None):
    """Copy the sessions that are not on this PC yet (a reference entered on the PC is never overwritten)."""
    local_root = Path(local_root)
    code, out, err = transport.run(SESSIONS_COMMAND, timeout=30)
    if code != 0:
        return ['Oturumlar kopyalanamadı: ' + ssh_problem(code, err, key) + ' Sonra: .\\fusion_live.ps1 -Fetch']
    names = [n.strip() for n in out.splitlines() if n.strip() and SAFE_NAME.match(n.strip())]
    new = [n for n in names if not (local_root / n).exists()]
    if not new:
        return ['Pi’de yeni oturum yok.']
    local_root.mkdir(parents=True, exist_ok=True)
    lines = []
    for name in new:
        code, err = transport.copy_from(f'{REMOTE}/fusion/data/sessions/{name}', local_root)
        lines.append(f'Kopyalandı: fusion/data/sessions/{name}' if code == 0 else
                     f'Kopyalanamadı: {name} ({ssh_problem(code, err, key)})')
    return lines
