"""Command line of the fusion workspace. Run ``python fusion_cli.py <command> -h`` for the options."""
import argparse
import json
from pathlib import Path
import signal
import sys
import time

from . import paths
from .config import load as load_config


class Stop(Exception):
    """SIGTERM or SIGHUP (the SSH connection that started the program is gone)."""


def _stop(signum, _frame):
    raise Stop(signal.Signals(signum).name)


def _params(parser):
    parser.add_argument('--params', help='JSON file with parameters (same sections as session.json "params")')
    parser.add_argument('--set', action='append', default=[], metavar='SECTION.NAME=VALUE',
                        help='change one parameter, e.g. --set timing.reorder_hold_s=0.2 (repeatable)')


def _profile_option(parser):
    parser.add_argument('--accel-range-g', type=int, choices=(2, 4), default=2,
                        help='MPU accelerometer full scale in g (default 2)')
    parser.add_argument('--imu-profile', metavar='FILE',
                        help='accelerometer calibration profile of this very sensor (imu_odometry/calibrate_faces.py); '
                             'used by the experimental strapdown only, never chosen by itself')


def _test_fields(parser):
    parser.add_argument('--test', required=True, help='test name, e.g. static, straight, lturn, rotate360')
    parser.add_argument('--repeat', type=int, required=True, help='repeat number 1, 2, 3 ...')
    parser.add_argument('--location', default='', help='room / place')
    parser.add_argument('--floor', default='', help='floor surface')
    parser.add_argument('--mount-note', default='', help='how the IMU and the tag are mounted')
    parser.add_argument('--note', default='')
    parser.add_argument('--start', choices=('none', 'manual', 'uwb'), default='none',
                        help='start IMU-only and fused: manual = typed --x0 --y0 --yaw0; uwb = x0, y0 from the UWB '
                             'mean during the 5 s calibration, typed --yaw0; none = record only (default)')
    parser.add_argument('--x0', type=float, help='start x of the IMU, m, arena frame (--start manual)')
    parser.add_argument('--y0', type=float, help='start y of the IMU, m, arena frame (--start manual)')
    parser.add_argument('--yaw0', type=float, help='start heading, deg, 0 = arena +x, counter-clockwise positive')


def init_request(args):
    """The start request of the record command, or None. Missing values stop the program before it records."""
    if args.start == 'none':
        return None
    needed = ('x0', 'y0', 'yaw0') if args.start == 'manual' else ('yaw0',)
    missing = [f'--{name}' for name in needed if getattr(args, name) is None]
    if missing:
        raise SystemExit(f'--start {args.start} needs {" ".join(missing)}')
    init = {'mode': args.start, 'yaw0_deg': args.yaw0}
    if args.start == 'manual':
        init.update(x0_m=args.x0, y0_m=args.y0)
    return init


def _imu_profile(args):
    from .imu_profile import notice, select
    config, profile = select(args.imu_profile, args.params, args.set)
    if profile is not None:
        print(notice(profile, config), flush=True)
    return config, profile


def cmd_record(args):
    """Terminal-only recording of IMU + UWB (no browser). A fallback when the map page is not wanted."""
    from livemap.server import Hub
    from .acquisition import LiveAcquisition, mpu_opener
    from .runtime import Runtime

    config, profile = _imu_profile(args)
    init = init_request(args)
    runtime = Runtime(config, args.arena, 'live', Hub(), sessions_root=args.sessions)
    acquisition = LiveAcquisition(runtime, None if args.no_imu else mpu_opener(args.accel_dlpf, profile, args.accel_range_g),
                                  None if args.no_uwb else args.serial, imu_profile=profile)
    for name in ('SIGTERM', 'SIGHUP'):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _stop)
    acquisition.start()
    runtime.start()
    time.sleep(1.0)                          # let the readers report their state first
    runtime.control('session_start', {'name': args.test, 'repeat': args.repeat, 'location': args.location,
                                      'floor': args.floor, 'mount_note': args.mount_note, 'note': args.note,
                                      'init': init},
                    origin='terminal')
    if init:
        print('Keep the robot still: 5 s IMU calibration starts now.', flush=True)
    started = time.monotonic()
    reason, complete = 'stopped with Ctrl+C', True
    try:
        while args.seconds is None or time.monotonic() - started < args.seconds:
            time.sleep(2.0)
            print(_status_line(runtime, acquisition), flush=True)
        reason = f'--seconds {args.seconds:g} reached'
    except KeyboardInterrupt:
        pass
    except Stop as exc:
        reason, complete = f'stopped by {exc}', False
    runtime.control('session_stop', {'reason': reason}, origin='terminal')
    for _ in range(100):
        if runtime.session is None and runtime.inbox.queue.empty():
            break
        time.sleep(0.1)
    acquisition.stop()
    runtime.stop(reason, complete=complete)
    print(f'\nSession saved: {runtime.last_session_folder}')
    return 0


def _status_line(runtime, acquisition):
    doc = runtime.status_doc or {}
    timing, recording = doc.get('timing', {}), doc.get('recording') or {}
    readers = acquisition.status()
    imu, uwb = readers.get('imu') or {}, readers.get('uwb') or {}
    return (f"IMU {timing.get('imu_rate_hz', 0):5.1f} Hz ({imu.get('state', 'off')}, errors {imu.get('read_errors', 0)}) | "
            f"UWB {timing.get('uwb_rate_hz', 0):4.1f} Hz ({uwb.get('state', 'off')}) | "
            f"dropped {sum(doc.get('inbox', {}).get('dropped', {}).values())} | "
            f"{(doc.get('experiment') or {}).get('phase', '-')} {(doc.get('experiment') or {}).get('text', '')} | "
            f"saving {recording.get('name', '-')}")


def cmd_live(args):
    """The map page with the sensors, on the Pi. Recordings are started and stopped on the page."""
    from .acquisition import LiveAcquisition, mpu_opener
    from .runtime import Runtime
    from .web import FusionServer, LiveApp, TrailHub

    config, profile = _imu_profile(args)
    runtime = Runtime(config, args.arena, 'live', TrailHub(), sessions_root=args.sessions)
    acquisition = LiveAcquisition(runtime, None if args.no_imu else mpu_opener(args.accel_dlpf, profile, args.accel_range_g),
                                  None if args.no_uwb else args.serial, imu_profile=profile)
    app = LiveApp(runtime, acquisition)
    server = FusionServer((args.host, args.port), app)
    for name in ('SIGTERM', 'SIGHUP'):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _stop)
    acquisition.start()
    runtime.start()
    server.start()
    print(f'Fusion map: http://{args.host}:{args.port}/   Ctrl+C stops the program '
          f'(a recording still running is then closed as INCOMPLETE: stop it on the page first).', flush=True)
    for text in runtime.core.uwb_map.warnings:
        print('WARNING', text, flush=True)
    reason = 'program stopped while recording'
    try:
        while True:
            time.sleep(5.0)
            print(_status_line(runtime, acquisition), flush=True)
    except KeyboardInterrupt:
        reason = 'Ctrl+C while recording'
    except Stop as exc:
        reason = f'{exc} while recording (connection lost?)'
    acquisition.stop()
    runtime.stop(reason, complete=False)
    server.stop()
    if runtime.last_session_folder is not None:
        print(f'\nLast session: {runtime.last_session_folder}')
    return 0


def _serve_forever(server, title, open_browser, on_stop=None, tick=None, note=''):
    """Serve until Ctrl+C, then call on_stop."""
    host, port = server.server_address[:2]
    url = f'http://{host}:{port}/'
    server.start()
    print(f'{title}: {url}   {note or "Ctrl+C stops."}', flush=True)
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        while True:
            time.sleep(1.0)
            if tick is not None:
                tick()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
        if on_stop is not None:
            on_stop()
    return 0


def _bind(server_class, address, app):
    try:
        return server_class(address, app)
    except OSError as exc:
        raise ValueError(f'cannot serve on {address[0]}:{address[1]} ({exc.strerror or exc}): is this page already '
                         'open in another terminal? Close it, or choose another --page-port / --port.') from None


def cmd_station(args):
    """The real system, run on the PC: the page here, the sensors and the estimators on the Pi (station.py).
    It never plays demo or recorded data. Without the Pi the page still opens and says what failed."""
    from .station import SshTransport, Station, fetch_sessions, stop_pi
    from .web import FusionServer
    if args.stop or args.fetch:
        transport = SshTransport(args.pi, key=args.key)
        lines = stop_pi(transport, args.key) if args.stop else fetch_sessions(transport, args.sessions, args.key)
        print('\n'.join(lines))
        return 0
    station = Station(args.pi, args.port, args.arena, args.set, no_imu=args.no_imu, no_uwb=args.no_uwb,
                      key=args.key, sessions_dir=args.sessions, imu_profile=args.imu_profile, accel_range_g=args.accel_range_g)
    server = _bind(FusionServer, ('127.0.0.1', args.page_port), station)
    station.start()
    last = [None]

    def tick():                                   # the link's state in the terminal too, when it changes
        info = station.station_info()
        if info['text'] != last[0]:
            last[0] = info['text']
            print(time.strftime('%H:%M:%S'), info['text'], flush=True)
            if info['log_tail']:
                print('    ' + info['log_tail'].replace('\n', '\n    '), flush=True)

    def finish():
        print('\nStopping: the program on the Pi is stopped and new sessions are copied here...', flush=True)
        for line in station.shutdown():
            print(line, flush=True)

    return _serve_forever(server, f'Fusion map (real system, Pi {args.pi})', not args.no_browser, finish, tick,
                          'Ctrl+C stops the program on the Pi too (stop a recording on the page first).')


def cmd_review(args):
    """Recorded sessions and IMU-only recordings, on the PC. Nothing plays until one is opened on the page."""
    from .web import FusionServer, ServeApp
    load_config(args.params, args.set)                 # refuse bad parameters before starting
    app = ServeApp(load_config(args.params, []), sessions_root=args.sessions, assignments=args.set, purpose='review')
    if args.session:
        app.load_session(args.session)
    server = _bind(FusionServer, (args.host, args.port), app)
    app.start()
    return _serve_forever(server, 'Fusion map, RECORDING REVIEW (not live)', not args.no_browser, app.stop)


def cmd_demo(args):
    """Developer tool: synthetic scenarios (invented sensors and anchors). Never part of the field flow."""
    from .synthetic import SCENARIOS
    from .web import SPEEDS, FusionServer, ServeApp
    load_config(args.params, args.set)
    if args.speed not in SPEEDS:
        raise ValueError(f'--speed must be one of {SPEEDS}')
    if args.scenario not in SCENARIOS:
        raise ValueError(f'--scenario must be one of {", ".join(SCENARIOS)}')
    app = ServeApp(load_config(args.params, []), sessions_root=args.sessions, assignments=args.set, purpose='demo')
    app.speed = args.speed
    app.load_demo(args.scenario)
    server = _bind(FusionServer, (args.host, args.port), app)
    app.start()
    return _serve_forever(server, 'Fusion map, SYNTHETIC DEMO (no sensor, invented data)', not args.no_browser, app.stop)


def cmd_params(args):
    """Print every parameter that would be used, after --params and --set (a bad value is refused here)."""
    print(json.dumps(load_config(args.params, args.set).as_dict(), indent=2, ensure_ascii=False))
    return 0


def cmd_report(args):
    """Errors against measured references and the campaign summary; written to fusion/data/analysis/."""
    from .report import run
    excluded = {}
    for item in args.exclude or ():
        name, sep, reason = item.partition('=')
        if not sep or not reason.strip():
            raise ValueError('--exclude needs SESSION=REASON')
        excluded[name.strip()] = reason.strip()
    load_config(None, args.set)                        # refuse bad parameters early
    text, out, _ = run(args.sessions, args.set, args.end_window, args.point_window, args.include_incomplete,
                       args.include_synthetic, excluded, args.out)
    print(text)
    print(f'\nWritten: {out}')
    return 0


def cmd_check(args):
    """Replay a session and compare with the outputs recorded live: they must be identical."""
    from .runtime import compare_outputs, replay_session
    outputs, _, data = replay_session(args.session)
    for text in data.problems:
        print('NOTE', text)
    difference = compare_outputs(data.outputs, outputs)
    if difference is None:
        print(f'{data.folder.name}: replay reproduces all {len(outputs)} recorded output lines exactly.')
        return 0
    print(f'{data.folder.name}: replay DIFFERS from the recording.\n{difference}')
    return 1


def cmd_sessions(args):
    from .session import list_sessions
    rows = list_sessions(args.sessions)
    if not rows:
        print(f'No sessions in {args.sessions}')
    for row in rows:
        flags = ('' if row['complete'] else ' INCOMPLETE') + (' synthetic' if row['synthetic'] else '')
        print(f"{row['name']:45s} {row['test'] or '-':12s} r{row['repeat'] or '-'}{flags}")
    return 0


def cmd_reference(args):
    """Enter the measured end pose (and labelled points) after a test. Only what is given counts as measured."""
    from .session import update_reference
    reference = update_reference(args.session, {'x_m': args.x, 'y_m': args.y, 'yaw_deg': args.yaw},
                                 [(label, x, y) for label, x, y in args.point or ()], args.point_type, args.how,
                                 args.end_point)
    print(json.dumps(reference, indent=2))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog='fusion_cli.py', description='UWB + IMU recording, replay and fusion.')
    commands = parser.add_subparsers(dest='command', required=True)

    p = commands.add_parser('record', help='record IMU + UWB on the Pi, terminal only (no map page)')
    _test_fields(p)
    p.add_argument('--seconds', type=float, help='stop by itself after this long (default: Ctrl+C)')
    p.add_argument('--arena', default=str(paths.LIVE_ARENA), help='UWB arena file (default: raptor/UWB/config/arena_live.yaml)')
    p.add_argument('--serial', default=None, help='serial port of the tag (default: the J-Link of T2)')
    p.add_argument('--no-imu', action='store_true')
    p.add_argument('--no-uwb', action='store_true')
    p.add_argument('--accel-dlpf', type=int, default=3, choices=range(8), help='MPU6500 A_DLPF_CFG (default 3, as imu_odometry)')
    p.add_argument('--sessions', default=str(paths.SESSIONS))
    _profile_option(p)
    _params(p)
    p.set_defaults(func=cmd_record)

    p = commands.add_parser('live', help='map page + sensors + recording, on the Pi')
    p.add_argument('--host', default='127.0.0.1', help="address to serve on (the Pi's Tailscale address; default 127.0.0.1)")
    p.add_argument('--port', type=int, default=8090)
    p.add_argument('--arena', default=str(paths.LIVE_ARENA), help='UWB arena file (default: raptor/UWB/config/arena_live.yaml)')
    p.add_argument('--serial', default=None, help='serial port of the tag (default: the J-Link of T2)')
    p.add_argument('--no-imu', action='store_true')
    p.add_argument('--no-uwb', action='store_true')
    p.add_argument('--accel-dlpf', type=int, default=3, choices=range(8), help='MPU6500 A_DLPF_CFG (default 3, as imu_odometry)')
    p.add_argument('--sessions', default=str(paths.SESSIONS))
    _profile_option(p)
    _params(p)
    p.set_defaults(func=cmd_live)

    p = commands.add_parser('station', help='THE REAL SYSTEM, on the PC: page here, sensors and estimators on the Pi')
    p.add_argument('--pi', default='100.67.246.121', help="the Pi's address (Tailscale; default 100.67.246.121)")
    p.add_argument('--key', default=str(Path.home() / '.ssh' / 'raptor_logger'), help='SSH key file (never sent to the page)')
    p.add_argument('--port', type=int, default=8090, help='port of the program on the Pi (default 8090)')
    p.add_argument('--page-port', type=int, default=8090, help='port of the page on this PC, 127.0.0.1 only (default 8090)')
    p.add_argument('--arena', default=str(paths.LIVE_ARENA),
                   help='UWB arena file on the PC, copied to the Pi (default raptor/UWB/config/arena_live.yaml)')
    p.add_argument('--no-imu', action='store_true', help='start the Pi program without the IMU reader')
    p.add_argument('--no-uwb', action='store_true', help='start the Pi program without the UWB reader')
    p.add_argument('--sessions', default=str(paths.SESSIONS), help='where sessions are copied on this PC')
    _profile_option(p)
    p.add_argument('--no-browser', action='store_true')
    p.add_argument('--stop', action='store_true', help='only stop the program on the Pi (SIGTERM) and exit')
    p.add_argument('--fetch', action='store_true', help='only copy new sessions from the Pi and exit')
    p.add_argument('--set', action='append', default=[], metavar='SECTION.NAME=VALUE',
                   help='change one parameter of the Pi program (repeatable)')
    p.set_defaults(func=cmd_station)

    p = commands.add_parser('review', help='open recorded sessions or IMU-only recordings on the PC (review, never live)')
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=8091)
    p.add_argument('--session', help='open this session folder at once (otherwise choose on the page)')
    p.add_argument('--sessions', default=str(paths.SESSIONS), help='folder listed on the page')
    p.add_argument('--no-browser', action='store_true')
    _params(p)
    p.set_defaults(func=cmd_review)

    p = commands.add_parser('demo', help='DEVELOPER ONLY: synthetic scenarios, invented sensors and anchors')
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=8092)
    p.add_argument('--scenario', default='tour', help='synthetic scenario (default tour)')
    p.add_argument('--speed', type=float, default=1.0)
    p.add_argument('--sessions', default=str(paths.SESSIONS))
    p.add_argument('--no-browser', action='store_true')
    _params(p)
    p.set_defaults(func=cmd_demo)

    p = commands.add_parser('params', help='print the parameters that would be used (checks --set values)')
    _params(p)
    p.set_defaults(func=cmd_params)

    p = commands.add_parser('report', help='errors against measured references; campaign summary')
    p.add_argument('sessions', nargs='+', help='session folders, or folders of sessions (e.g. data/sessions)')
    p.add_argument('--end-window', type=float, default=2.0, help='seconds averaged at the end (default 2)')
    p.add_argument('--point-window', type=float, default=1.0, help='seconds averaged after a marker (default 1)')
    p.add_argument('--include-incomplete', action='store_true')
    p.add_argument('--include-synthetic', action='store_true')
    p.add_argument('--exclude', action='append', metavar='SESSION=REASON', help='leave a session out, with the reason')
    p.add_argument('--set', action='append', default=[], metavar='SECTION.NAME=VALUE',
                   help='replay with changed parameters (a new analysis; the raw data is not changed)')
    p.add_argument('--out', help='output folder (default fusion/data/analysis/report_<time>)')
    p.set_defaults(func=cmd_report)

    p = commands.add_parser('check', help='replay a session and verify it reproduces the recorded outputs')
    p.add_argument('session')
    p.set_defaults(func=cmd_check)

    p = commands.add_parser('sessions', help='list recorded sessions')
    p.add_argument('--sessions', default=str(paths.SESSIONS))
    p.set_defaults(func=cmd_sessions)

    p = commands.add_parser('reference', help='store measured references in a session (never the nominal plan)')
    p.add_argument('session')
    p.add_argument('--x', type=float, help='measured end x of the IMU, m (arena frame)')
    p.add_argument('--y', type=float, help='measured end y of the IMU, m')
    p.add_argument('--yaw', type=float, help='measured end yaw, deg: yaw0 + the total turn, left/counter-clockwise positive')
    p.add_argument('--end-point', choices=('imu', 'tag'), default='imu',
                   help='which point of the robot is at --x --y: the IMU (default) or the tag antenna')
    p.add_argument('--how', default='', help='how it was measured (tape, floor marks ...)')
    p.add_argument('--point', nargs=3, action='append', metavar=('LABEL', 'X', 'Y'),
                   help='a measured floor point visited during the test, e.g. --point K1 1.20 0.50')
    p.add_argument('--point-type', choices=('imu', 'tag'), default='imu',
                   help='which point of the robot was over the marked points (default imu)')
    p.set_defaults(func=cmd_reference)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command in ('live', 'station', 'record'):   # demo scenarios rest 5 s; S0 needs 30 s: demo keeps planar
        args.set = ['ekf.engine=uwb_ins'] + list(args.set)   # fusion/uwb_ins by default; --set ekf.engine=planar for the old EKF
    if getattr(args, 'serial', 1) is None:
        from .acquisition import DEFAULT_SERIAL
        args.serial = DEFAULT_SERIAL
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError) as exc:
        print(f'ERROR {exc}', file=sys.stderr)
        return 2
