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


def cmd_record(args):
    """Terminal-only recording of IMU + UWB (no browser). A fallback when the map page is not wanted."""
    from livemap.server import Hub
    from .acquisition import LiveAcquisition, mpu_opener
    from .runtime import Runtime

    config = load_config(args.params, args.set)
    init = init_request(args)
    runtime = Runtime(config, args.arena, 'live', Hub(), sessions_root=args.sessions)
    acquisition = LiveAcquisition(runtime, None if args.no_imu else mpu_opener(args.accel_dlpf),
                                  None if args.no_uwb else args.serial)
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


def _measured(value):
    return value is not None


def cmd_reference(args):
    """Enter the measured end pose (and labelled points) after a test. Only what is given counts as measured."""
    from .session import save_reference
    folder = Path(args.session)
    meta = json.loads((folder / 'session.json').read_text(encoding='utf-8'))
    reference = dict(meta.get('reference') or {})
    end = {'x_m': args.x, 'y_m': args.y, 'yaw_deg': args.yaw}
    if any(_measured(v) for v in end.values()):
        reference['end'] = dict(end, measured=[k for k, v in end.items() if _measured(v)], point='imu',
                                how=args.how)
    points = dict(reference.get('points') or {})
    for label, x, y in args.point or ():
        points[label] = {'x_m': float(x), 'y_m': float(y), 'measured': True, 'point': args.point_type}
    reference['points'] = points
    save_reference(folder, reference)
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
    _params(p)
    p.set_defaults(func=cmd_record)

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
    p.add_argument('--yaw', type=float, help='measured end yaw, deg (left/counter-clockwise positive, total turn)')
    p.add_argument('--how', default='', help='how it was measured (tape, floor marks ...)')
    p.add_argument('--point', nargs=3, action='append', metavar=('LABEL', 'X', 'Y'),
                   help='a measured floor point visited during the test, e.g. --point K1 1.20 0.50')
    p.add_argument('--point-type', choices=('imu', 'tag'), default='imu',
                   help='which point of the robot was over the marked points (default imu)')
    p.set_defaults(func=cmd_reference)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if getattr(args, 'serial', 1) is None:
        from .acquisition import DEFAULT_SERIAL
        args.serial = DEFAULT_SERIAL
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError) as exc:
        print(f'ERROR {exc}', file=sys.stderr)
        return 2
