"""station.py, the real system from the PC: link states, SSH failures, deploy, the stream from the Pi
program, reconnection and the arena save. The "Pi" here is a local LiveApp with fake sensors and a fake
SSH transport (tests only); the real ssh/scp/setsid path is not exercised here."""
import json
from pathlib import Path
import socket
import tarfile
import tempfile
import threading
import time
import unittest
import urllib.request

from fusion import config as fconfig
from fusion.acquisition import LiveAcquisition
from fusion.runtime import Runtime
from fusion.station import (BLOCKED, Station, fetch_sessions, pack, probe_command, ssh_problem, start_command,
                            stop_pi)
from fusion.web import FusionServer, LiveApp, TrailHub
from localization.coordinate_system import load_config

from .helpers import FakeImu, fake_serial, live_arena
from .test_web import wait_for

UNREACHABLE = (255, '', 'ssh: connect to host 100.67.246.121 port 22: Connection timed out\r\n')


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class FakePi:
    """The program fusion_cli.py live would run on the Pi: fake IMU and tag, on 127.0.0.1:port."""

    def __init__(self, folder, port, imu=True):
        self.folder, self.port, self.imu = Path(folder), port, imu
        self.folder.mkdir(parents=True, exist_ok=True)
        self.arena = live_arena(self.folder)
        self.server = None

    def start(self):
        config = fconfig.apply_overrides(fconfig.FusionConfig(), ['init.calibration_s=2.0'])
        self.runtime = Runtime(config, self.arena, 'live', TrailHub(), sessions_root=self.folder / 'sessions',
                               live_ticks=True)
        self.acquisition = LiveAcquisition(self.runtime, imu_opener=FakeImu if self.imu else None, serial=fake_serial())
        self.app = LiveApp(self.runtime, self.acquisition)
        self.server = FusionServer(('127.0.0.1', self.port), self.app)
        self.acquisition.start()
        self.runtime.start()
        self.server.start()

    def stop(self):
        if self.server is not None:
            self.server.stop()
            self.acquisition.stop()
            self.runtime.stop()
            self.server = None

    @property
    def running(self):
        return self.server is not None


class FakeTransport:
    """Answers the station's SSH commands. pi: a FakePi started by the start command (None: unreachable)."""

    def __init__(self, pi=None, probe=''):
        self.pi, self.probe, self.calls = pi, probe, []
        self.reachable = pi is not None
        self.start_output = None

    def run(self, command, timeout=30):
        self.calls.append(command)
        if not self.reachable:
            return UNREACHABLE
        if command.startswith('pgrep'):
            return 0, self.probe + ('FUSION\n' if self.pi.running else ''), ''
        if 'setsid nohup' in command:
            if self.start_output is not None:
                return 0, self.start_output, ''
            self.pi.start()
            return 0, 'STARTED\n', ''
        if command.startswith('pkill'):
            self.pi.stop()
            return 0, '', ''
        if command.startswith('tail'):
            return 0, 'Traceback: something\n', ''
        if 'ls -1' in command:
            return 0, '', ''
        return 0, '', ''

    def copy_to(self, local, remote, timeout=180):
        self.calls.append(f'scp {local} {remote}')
        with tarfile.open(local) as archive:
            self.archive = archive.getnames()
        return (0, '') if self.reachable else (255, UNREACHABLE[2])

    def copy_from(self, remote, local, timeout=600):
        self.calls.append(f'scp-from {remote}')
        return 0, ''


class StationRig:
    def __init__(self, test, transport_pi=True, probe='', retry_s=(0.2,), imu=True):
        folder = tempfile.TemporaryDirectory()
        test.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.port = free_port()
        self.pi = FakePi(self.root / 'pi', self.port, imu) if transport_pi else None
        if self.pi:
            test.addCleanup(self.pi.stop)
        self.transport = FakeTransport(self.pi, probe)
        self.pc_arena = live_arena(self.root)                  # the PC copy (raptor/UWB/config/arena_live.yaml)
        self.station = Station('100.67.246.121', self.port, self.pc_arena, ['init.calibration_s=2.0'],
                               transport=self.transport,
                               sessions_dir=self.root / 'pc_sessions', base_url=f'http://127.0.0.1:{self.port}',
                               retry_s=retry_s, blocked_retry_s=0.2)
        self.station.start()
        test.addCleanup(lambda: (self.station.stopping.set(), self.station.wake.set()))

    def rows(self):
        return {r['key']: r for r in self.station.status()['conditions']}


class UnreachableTests(unittest.TestCase):
    def test_the_page_opens_and_explains_without_the_pi(self):
        rig = StationRig(self, transport_pi=False, retry_s=(0.05,))
        self.assertTrue(wait_for(lambda: rig.station.state == 'unreachable', 5))
        server = FusionServer(('127.0.0.1', 0), rig.station)
        server.start()
        self.addCleanup(server.stop)
        base = f'http://127.0.0.1:{server.server_port}'
        with urllib.request.urlopen(base + '/', timeout=5) as response:
            self.assertEqual(response.status, 200)                # not "this site can't be reached"
        with urllib.request.urlopen(base + '/state', timeout=5) as response:
            state = json.loads(response.read())
        status = state['status']
        self.assertEqual((status['mode'], status['purpose'], status['synthetic']), ('live', 'live', False))
        self.assertEqual(state['poses'], [])                      # no measurement, no (0, 0)
        link = status['conditions'][0]
        self.assertEqual(link['level'], 'error')
        self.assertTrue(link['text'].startswith('Raspberry Pi’ye bağlanılamıyor'))
        self.assertIn('zaman aşımı', link['text'])
        self.assertNotIn('kapalı', link['text'])
        self.assertTrue(all(r['level'] == 'unknown' for r in status['conditions'][1:]))
        self.assertEqual(status['alerts'][0]['action'], 'retry')
        arena = state['arena']                                    # the real arena from the PC file, never demo anchors
        self.assertEqual(arena['fusion']['arena_from'], 'pc_file')
        self.assertFalse(arena['fusion']['synthetic'])
        self.assertEqual(len([a for a in arena['anchors'] if a['state'] == 'measured']), 4)
        self.assertTrue(wait_for(lambda: rig.transport.calls.count(rig.transport.calls[0]) >= 3, 5))   # tries again
        self.assertFalse(any('setsid' in c or c.startswith('scp') for c in rig.transport.calls))
        with self.assertRaises(ValueError):
            rig.station.control('session_start', {'name': 'x', 'repeat': 1})
        self.assertIn('hiç ulaşılamadı', rig.station.shutdown()[0])

    def test_ssh_failures_in_words_never_pi_off(self):
        cases = [((255, 'ssh: connect to host x port 22: Connection timed out'), 'zaman aşımı'),
                 ((255, 'ssh: connect to host x port 22: No route to host'), 'yol yok'),
                 ((255, 'ssh: connect to host x port 22: Connection refused'), 'reddetti'),
                 ((255, 'raptor@x: Permission denied (publickey).'), 'anahtarı kabul edilmedi'),
                 ((255, 'ssh: Could not resolve hostname x: No such host is known.'), 'çözülemedi'),
                 ((255, 'Host key verification failed.'), 'known_hosts'),
                 ((127, ''), 'ssh/scp komutu bulunamadı'),
                 ((124, ''), 'zaman aşımı')]
        for (code, err), words in cases:
            text = ssh_problem(code, err, 'C:/key')
            self.assertIn(words, text)
            self.assertNotIn('kapalı', text)


class BlockedTests(unittest.TestCase):
    def test_the_old_map_holding_the_port_is_reported_and_left_alone(self):
        rig = StationRig(self, probe='MAP\n')
        self.assertTrue(wait_for(lambda: rig.station.state == 'blocked', 5))
        self.assertEqual(rig.station.text, BLOCKED['MAP'])
        self.assertIn('live_map.ps1 -Stop', rig.station.text)
        time.sleep(0.5)
        self.assertFalse(any(c.startswith(('pkill', 'scp')) or 'setsid' in c for c in rig.transport.calls))
        self.assertFalse(rig.pi.running)                          # no second reader was started
        rig.transport.probe = ''                                 # the user stopped the old map
        self.assertTrue(wait_for(lambda: rig.station.connected, 15), rig.station.text)

    def test_imu_recorder_and_unfetched_page_values_block_too(self):
        for probe, key in (('IMUREC\n', 'IMUREC'), ('PAGE\n', 'PAGE')):
            rig = StationRig(self, probe=probe)
            self.assertTrue(wait_for(lambda: rig.station.state == 'blocked', 5))
            self.assertEqual(rig.station.text, BLOCKED[key].format(name=rig.pc_arena.name))


class StartTests(unittest.TestCase):
    def test_a_start_failure_is_shown_and_not_retried_by_itself(self):
        rig = StationRig(self, retry_s=(0.05,))
        rig.transport.start_output = 'EXITED\n=== start\nERROR arena_live.yaml needs fixing\n'
        self.assertTrue(wait_for(lambda: rig.station.state == 'start_failed', 5))
        self.assertIn('needs fixing', rig.station.station_info()['log_tail'])
        time.sleep(0.5)
        self.assertEqual(sum('setsid' in c for c in rig.transport.calls), 1)
        rig.transport.start_output = None
        rig.station.control('retry', {})
        self.assertTrue(wait_for(lambda: rig.station.connected, 15), rig.station.text)

    def test_an_arena_with_errors_is_not_deployed(self):
        rig = StationRig(self)
        rig.station.stopping.set()
        text = rig.pc_arena.read_text(encoding='utf-8').replace('1: {x: 420, y: 135', '1: {x: 9000, y: 135')
        rig.pc_arena.write_text(text, encoding='utf-8')
        self.assertIn('alanın dışında', rig.station._arena_problem())

    def test_archive_and_commands(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        archive = Path(folder.name) / 'a.tar'
        arena = live_arena(folder.name)
        pack(archive, arena, stamp={'git_commit': 'x'})
        with tarfile.open(archive) as opened:
            names = opened.getnames()
        for name in ('fusion/station.py', 'fusion/web/index.html', 'raptor/UWB/livemap/editor.py',
                     f'raptor/UWB/config/{arena.name}', 'fusion/DEPLOYED_VERSION.json', 'imu_odometry/odometry.py'):
            self.assertIn(name, names)
        self.assertFalse([n for n in names if '__pycache__' in n or n.startswith(('fusion/data', 'fusion/tests'))])
        command = start_command('arena_live.yaml', '100.67.246.121', 8090, ['mount.tag_offset_m=[0.12,0.0]'], no_imu=True)
        self.assertIn('setsid nohup python3 -u fusion/fusion_cli.py live --host 100.67.246.121 --port 8090', command)
        self.assertIn("--set 'mount.tag_offset_m=[0.12,0.0]'", command)
        self.assertIn('--no-imu', command)
        self.assertIn('raptor/uwb_cal/config/arena_live.yaml.page', probe_command('arena_live.yaml'))
        with self.assertRaises(ValueError):
            Station('x', arena_path=arena, assignments=["a.b='; rm -rf ~"], transport=FakeTransport())


class LinkTests(unittest.TestCase):
    def test_follow_lose_and_reconnect_without_hiding_the_gap(self):
        rig = StationRig(self, retry_s=(0.2,))
        self.assertTrue(wait_for(lambda: rig.station.connected, 15), rig.station.text)
        self.assertTrue(any('setsid' in c for c in rig.transport.calls))
        self.assertIn('fusion/station.py', rig.transport.archive)
        self.assertTrue(wait_for(lambda: any(m['source'] == 'uwb' and m['status'] == 'FIX'
                                             for m in rig.station.hub.snapshot()), 10))
        self.assertTrue(wait_for(lambda: rig.rows()['uwb_fix']['level'] == 'ok', 5))   # the Pi's next status
        self.assertEqual(rig.rows()['link']['level'], 'ok')
        rig.station.control('experiment_start', {'mode': 'manual', 'x0_m': 0, 'y0_m': 0, 'yaw0_deg': 0})
        self.assertTrue(wait_for(lambda: rig.pi.runtime.core.phase == 'running', 10))
        # the network to the Pi breaks: the program stops answering
        rig.transport.reachable = False
        rig.pi.stop()
        self.assertTrue(wait_for(lambda: rig.station.state in ('lost', 'unreachable'), 10), rig.station.state)
        last_t = max(m['t'] for m in rig.station.hub.snapshot())
        time.sleep(1.5)
        status = rig.station.status()
        self.assertGreater(status['now'] - last_t, 1.0)          # the ages keep running: nothing looks current
        self.assertTrue(all(r['level'] == 'unknown' for r in status['conditions'][1:]))
        self.assertEqual(status['conditions'][0]['level'], 'error')
        self.assertEqual(status['alerts'][0]['action'], 'retry')
        with self.assertRaises(ValueError):
            rig.station.control('marker', {'label': 'x'})
        # it comes back: the program was still running there (restarted here as the same program)
        rig.pi.start()
        rig.transport.reachable = True
        self.assertTrue(wait_for(lambda: rig.station.connected, 20), rig.station.text)
        self.assertEqual(sum('setsid' in c for c in rig.transport.calls), 1)     # attached, not started again
        self.assertTrue(any('yeniden kuruldu' in n['text'] and 'kesikti' in n['text'] for n in rig.station.notices))

    def test_uwb_only_pi_and_forwarded_controls(self):
        rig = StationRig(self, imu=False)
        self.assertTrue(wait_for(lambda: rig.station.connected, 15), rig.station.text)
        self.assertTrue(wait_for(lambda: rig.rows()['uwb_fix']['level'] == 'ok', 10))
        rows = rig.rows()
        self.assertEqual(rows['imu_data']['level'], 'off')
        self.assertIn('UWB haritası çalışmaya devam ediyor', rows['imu_data']['text'])
        rig.station.expected_sha = 'other'                        # started earlier with other -Set values
        self.assertEqual(rig.rows()['link']['level'], 'warn')
        self.assertIn('başka parametrelerle', rig.rows()['link']['text'])
        self.assertEqual(rig.station.control('show_point', {'source': 'imu', 'on': False}), {'ok': True})
        self.assertTrue(wait_for(lambda: rig.pi.runtime.core.stats['display_events'] == 1, 5))
        result = rig.station.control('session_start', {'name': 'static', 'repeat': 1})
        self.assertIn('Kayıt başlıyor', result['text'])
        self.assertTrue(wait_for(lambda: rig.pi.runtime.session is not None, 5))
        self.assertTrue(wait_for(lambda: rig.station.arena_lock() is not None, 5))
        rig.station.control('session_stop', {})
        self.assertTrue(wait_for(lambda: rig.pi.runtime.session is None, 5))

        def uwb_t():                                              # the recording's fresh core restarted the map
            return max([m['t'] for m in rig.station.hub.snapshot() if m['source'] == 'uwb'] or [None], key=lambda v: v or -1)
        self.assertTrue(wait_for(lambda: uwb_t() is not None, 10))
        t = uwb_t()
        self.assertTrue(wait_for(lambda: (uwb_t() or -1) > t + 0.5, 10))   # still updating after the stop

    def test_arena_saved_on_the_pi_and_on_the_pc(self):
        rig = StationRig(self, imu=False)
        self.assertTrue(wait_for(lambda: rig.station.connected, 15), rig.station.text)
        self.assertTrue(wait_for(lambda: rig.station.arena_lock() is None, 5))
        form = rig.station.arena_form()['form']
        form['tag_z'] = 27
        result = rig.station.set_arena(form)
        self.assertIn('Pi’deki UWB konum çözücüsü', result['text'])
        self.assertAlmostEqual(load_config(rig.pc_arena).tag_z, 0.27)
        self.assertAlmostEqual(load_config(rig.pi.arena).tag_z, 0.27)
        self.assertAlmostEqual(rig.pi.runtime.core.uwb_map.estimator.config.tag_z, 0.27)
        bad = dict(form, x_max=-10000)
        with self.assertRaises(ValueError):
            rig.station.set_arena(bad)
        self.assertAlmostEqual(load_config(rig.pc_arena).tag_z, 0.27)

    def test_arena_saved_on_the_pc_only_when_the_pi_is_unreachable(self):
        rig = StationRig(self, transport_pi=False)
        self.assertTrue(wait_for(lambda: rig.station.state == 'unreachable', 5))
        doc = rig.station.arena_form()
        self.assertIn('Pi bağlı değil', doc['notes'][1])
        form = doc['form']
        form['tag_z'] = 19
        result = rig.station.set_arena(form)
        self.assertIn('yalnız PC’deki', result['text'])
        self.assertAlmostEqual(load_config(rig.pc_arena).tag_z, 0.19)
        self.assertAlmostEqual(rig.station.arena()['tag_z'], 0.19)       # the map shows the saved file


class CommandTests(unittest.TestCase):
    def test_the_normal_start_is_the_real_system(self):
        import contextlib
        import io
        from fusion import paths
        from fusion.cli import build_parser, cmd_station
        args = build_parser().parse_args(['station'])
        self.assertIs(args.func, cmd_station)
        self.assertEqual(args.arena, str(paths.LIVE_ARENA))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            build_parser().parse_args(['serve'])                 # the old demo-first command is gone
        script = (paths.PACKAGE / 'fusion_live.ps1').read_text(encoding='utf-8').split('#>', 1)[1]
        self.assertIn("'station'", script)
        self.assertNotIn('demo', script)
        source = (paths.PACKAGE / 'station.py').read_text(encoding='utf-8')
        self.assertNotRegex(source, r'import .*(synthetic|ServeApp|recordings)')


class EndTests(unittest.TestCase):
    def test_stop_and_fetch_messages(self):
        transport = FakeTransport()
        self.assertIn('ulaşılamadı', stop_pi(transport)[0])
        self.assertIn('kopyalanamadı', fetch_sessions(transport, tempfile.gettempdir())[0])


if __name__ == '__main__':
    unittest.main()
