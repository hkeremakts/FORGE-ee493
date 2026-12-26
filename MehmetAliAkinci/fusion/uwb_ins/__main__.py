"""Command line of the UWB + IMU fusion. Run from MehmetAliAkinci/ (PC) or from the deployed root (Pi):

    python -m fusion.uwb_ins params   [--config FILE] [--set section.name=value ...]
    python -m fusion.uwb_ins replay   SESSION_DIR [--mode fused|imu_only|uwb_only] [--start ...] [--out FILE]
    python -m fusion.uwb_ins simulate SCENARIO [--trajectory N] [--speed 1.0]     (simulated live, synthetic)
    python -m fusion.uwb_ins live     [--arena FILE] [--serial PORT] [--no-imu] [--no-uwb] --start manual --x0 ...
    python -m fusion.uwb_ins evaluate [--count 12] [--workers 4]
    python -m fusion.uwb_ins deploy-list | pack [OUT.tar.gz]

Every command uses UwbInsEngine on the same input event format as fusion/ (inputs.jsonl). Output: one JSON line per
record (estimate / uwb / event) and a status line per second: mode, algorithm, status and the reasons.
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

from .. import paths
from .config import MODES, load


def _config(args):
    sets = list(args.set or [])
    if getattr(args, 'mode', None):
        sets.append(f'mode={args.mode}')
    return load(args.config, sets)


def _start(args, init=None):
    """Start spec from the command line, else from the session's recorded init (fusion session_begin)."""
    if args.start:
        s = {'source': args.start, 'yaw_deg': args.yaw0}
        if args.start == 'manual':
            if args.x0 is None or args.y0 is None:
                raise SystemExit('--start manual needs --x0 and --y0 (tag antenna position, m, arena frame)')
            s.update(x=args.x0, y=args.y0)
        if args.yaw_sigma is not None:
            s['yaw_sigma_deg'] = args.yaw_sigma
        return s
    if init:
        if isinstance(init.get('uwb_ins_start'), dict):   # recorded by `live`: the exact start spec
            return dict(init['uwb_ins_start'])
        if init.get('mode') == 'manual':
            return {'source': 'manual', 'x': init['x0_m'], 'y': init['y0_m'], 'yaw_deg': init.get('yaw0_deg', 0.0)}
        if init.get('mode') == 'uwb':
            return {'source': 'uwb', 'yaw_deg': init.get('yaw0_deg', 0.0)}
    raise SystemExit('no start pose: give --start manual --x0 X --y0 Y --yaw0 DEG (or --start uwb --yaw0 DEG)')


def _add_start(p):
    p.add_argument('--start', choices=('manual', 'uwb', 'unknown'))
    p.add_argument('--x0', type=float)
    p.add_argument('--y0', type=float)
    p.add_argument('--yaw0', type=float, default=0.0, help='initial heading, deg (arena frame)')
    p.add_argument('--yaw-sigma', type=float, help='initial heading 1-sigma, deg (default init.yaw_sigma_deg)')


def _common(p):
    p.add_argument('--config', help='YAML parameter file (default: built-in defaults, see params)')
    p.add_argument('--set', action='append', metavar='section.name=value')


class StatusLine:
    """One terminal line per second of data time: what is estimated, and whether it may be trusted."""

    def __init__(self, stream=sys.stdout, period_s=1.0):
        self.stream, self.period_s, self.next = stream, period_s, None

    def __call__(self, rec):
        if rec['type'] == 'event':
            print(f"[{rec['t_s']:8.2f} s] EVENT {rec['name']}: {rec['text']}", file=self.stream, flush=True)
            return
        if rec['type'] != 'estimate' or (self.next is not None and rec['t_s'] < self.next):
            return
        self.next = rec['t_s'] + self.period_s
        where = ''
        if 'tag_x' in rec:
            where = f" tag ({rec['tag_x']:7.3f}, {rec['tag_y']:7.3f}) m"
            if 'yaw_deg' in rec:
                where += f" yaw {rec['yaw_deg']:7.1f} deg"
            if 'sigma_h_m' in rec:
                where += f" sigma {rec['sigma_h_m']:.3f} m"
        why = '; '.join(rec['reasons'][:3])
        print(f"[{rec['t_s']:8.2f} s] {rec['mode']:<8} {rec['status']:<8}{where}{'  -- ' + why if why else ''}",
              file=self.stream, flush=True)


def _writer(path):
    if not path:
        return None, lambda rec: None
    fh = open(path, 'w', encoding='utf-8')
    return fh, lambda rec: fh.write(json.dumps(rec, separators=(',', ':')) + '\n')


def _arena(path):
    from localization.coordinate_system import load_config
    return load_config(str(path))


def cmd_params(args):
    print(json.dumps(_config(args).as_dict(), indent=1))


def read_session(folder):
    folder = Path(folder)
    events, init = [], None
    with open(folder / 'inputs.jsonl', encoding='utf-8') as fh:
        for line in fh:
            try:
                e = json.loads(line)
            except ValueError:
                continue   # a truncated last line of an incomplete session
            if e.get('kind') == 'control' and e.get('name') == 'session_begin' and init is None:
                init = (e.get('value') or {}).get('init')
            events.append(e)
    return events, init


def read_imu_recording(folder):
    """A raptor/IMU raw recording (imu_raw.csv, e.g. IMUSTATICV1) as IMU events on its sensor-time grid. IMU only:
    use with --mode imu_only and an --arena file (frame only; no UWB is in these recordings)."""
    from . import inertial  # noqa: F401  (puts raptor/IMU on sys.path)
    from calibration import replay
    from ..frames import G
    events = []
    for raw in replay.iter_raw_samples(Path(folder)):
        events.append({'kind': 'imu', 'seq': raw.sample_id, 't_ns': 10**12 + raw.t_sensor_ns,
                       'acc_g': [a / G for a in raw.accel_m_s2],
                       'gyro_dps': [math.degrees(w) for w in raw.gyro_rad_s]})
    return events, None


def cmd_replay(args):
    from .config import from_dict
    from .engine import UwbInsEngine
    folder = Path(args.session)
    cfg = _config(args)
    recorded = folder / 'config.json'      # written by `live`: replay with the same parameters unless --config given
    if not args.config and recorded.exists():
        sets = list(args.set or []) + ([f'mode={args.mode}'] if args.mode else [])
        cfg = from_dict(json.loads(recorded.read_text(encoding='utf-8'))['config']).with_set(sets)
    if (folder / 'imu_raw.csv').exists():
        if not args.arena:
            raise SystemExit('a raptor/IMU recording has no arena: pass --arena (frame only)')
        events, init = read_imu_recording(folder)
    else:
        events, init = read_session(folder)
    arena = _arena(args.arena or folder / 'arena.yaml')
    fh, write = _writer(args.out)
    status = StatusLine() if not args.quiet else (lambda rec: None)
    eng = UwbInsEngine(cfg, arena, _start(args, init), emit=lambda r: (write(r), status(r)))
    for e in events:
        eng.submit(e)
    eng.finish()
    summary = eng.summary()
    if fh:
        fh.write(json.dumps({'type': 'summary', **summary}, separators=(',', ':')) + '\n')
        fh.close()
    print(json.dumps({k: summary[k] for k in ('mode', 'counts', 'filter_counts', 'failed', 'latency')}))


def cmd_simulate(args):
    """Simulated live: a synthetic scenario fed in real time (scaled by --speed) through the same engine."""
    from . import scenarios
    from .engine import UwbInsEngine
    from .evaluate import config_for
    case = scenarios.build(args.scenario, args.trajectory)
    cfg = config_for(case, [f'mode={args.mode}'] + list(args.set or []))
    fh, write = _writer(args.out)
    status = StatusLine()
    eng = UwbInsEngine(cfg, case.arena, case.start, case.period_ns, emit=lambda r: (write(r), status(r)))
    t_wall0, t_data0 = time.perf_counter(), case.events[0]['t_ns']
    try:
        for e in case.events:
            due = (e.get('t_recv_ns', e['t_ns']) - t_data0) * 1e-9 / args.speed
            wait = due - (time.perf_counter() - t_wall0)
            if wait > 0:
                time.sleep(wait)
            eng.submit(e)
        eng.finish()
    except KeyboardInterrupt:
        print('stopped')
    if fh:
        fh.close()
    print(json.dumps({k: eng.summary()[k] for k in ('mode', 'filter_counts', 'latency')}))


def cmd_live(args):
    """Pi: the existing fusion sensor readers (fusion/acquisition.py) -> bounded inbox -> UwbInsEngine.
    Records the raw input events (replayable with `replay`) and the outputs in data/uwb_ins/<time>/."""
    import queue
    from types import SimpleNamespace
    from ..acquisition import DEFAULT_SERIAL, LiveAcquisition, mpu_opener
    from ..config import FusionConfig
    from ..runtime import Inbox
    from .engine import UwbInsEngine
    cfg = _config(args)
    arena_path = Path(args.arena or paths.LIVE_ARENA)
    arena = _arena(arena_path)
    start = _start(args)
    folder = Path(args.out_dir) / time.strftime('%Y%m%d_%H%M%S')
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'arena.yaml').write_bytes(arena_path.read_bytes())
    (folder / 'config.json').write_text(json.dumps({'config': cfg.as_dict(), 'start': start}, indent=1))
    inputs = open(folder / 'inputs.jsonl', 'w', encoding='utf-8')
    fh, write = _writer(folder / 'outputs.jsonl')
    status = StatusLine()
    timing = FusionConfig().timing
    shim = SimpleNamespace(config=SimpleNamespace(timing=timing), inbox=Inbox(20000), on_session=[],
                           info_provider=None)
    init = {'mode': start['source'], 'x0_m': start.get('x'), 'y0_m': start.get('y'), 'yaw0_deg': start['yaw_deg'],
            'uwb_ins_start': start}
    begin = {'kind': 'control', 'name': 'session_begin', 't_ns': time.monotonic_ns(),
             'value': {'init': init, 'software': 'fusion.uwb_ins'}}
    inputs.write(json.dumps(begin) + '\n')
    acq = LiveAcquisition(shim, None if args.no_imu else mpu_opener(accel_range_g=args.accel_range_g),
                          None if args.no_uwb else (args.serial or DEFAULT_SERIAL))
    eng = UwbInsEngine(cfg, arena, start, emit=lambda r: (write(r), status(r)))
    eng.submit(begin)     # same event stream as a later `replay` of this folder (same time origin)
    print(f'recording to {folder}; keep the robot still until the EVENT started line (IMU startup window). Ctrl+C stops.')
    acq.start()
    try:
        while True:
            try:
                e = shim.inbox.get(timeout=1.0)
            except queue.Empty:
                print('no sensor input for 1 s: check the IMU / UWB readers', flush=True)
                continue
            inputs.write(json.dumps(e, separators=(',', ':')) + '\n')
            eng.submit(e)
    except KeyboardInterrupt:
        pass
    finally:
        acq.stop()
        eng.finish()
        summary = eng.summary()
        summary['inbox_dropped'] = dict(shim.inbox.dropped)
        fh.write(json.dumps({'type': 'summary', **summary}, separators=(',', ':')) + '\n')
        fh.close()
        inputs.close()
        print(json.dumps({k: summary[k] for k in ('counts', 'filter_counts', 'failed', 'latency', 'inbox_dropped')}))


DEPLOY = ['fusion/__init__.py', 'fusion/paths.py', 'fusion/frames.py', 'fusion/reorder.py', 'fusion/timebase.py',
          'fusion/config.py', 'fusion/runtime.py', 'fusion/sensors.py', 'fusion/acquisition.py', 'fusion/uwb_adapter.py',
          'fusion/uwb_ins', 'imu_odometry/live.py', 'imu_odometry/odometry.py', 'imu_odometry/recording.py',
          'raptor/UWB/communication', 'raptor/UWB/localization', 'raptor/UWB/ranging', 'raptor/UWB/livemap',
          'raptor/UWB/config', 'raptor/IMU/algorithms', 'raptor/IMU/calibration', 'raptor/IMU/acquisition', 'raptor/IMU/configs',
          'raptor/IMU/analysis/__init__.py', 'raptor/IMU/analysis/validate_dataset.py']


def cmd_deploy_list(args):
    """Paths (relative to MehmetAliAkinci/) to copy to the Pi; every one must exist here."""
    missing = [p for p in DEPLOY if not (paths.ROOT / p).exists()]
    for p in DEPLOY:
        print(p)
    if missing:
        raise SystemExit(f'missing: {missing}')


def cmd_pack(args):
    """Bundle the DEPLOY paths into one .tar.gz for the Pi (no __pycache__, no sessions); nothing is sent anywhere."""
    import tarfile
    missing = [p for p in DEPLOY if not (paths.ROOT / p).exists()]
    if missing:
        raise SystemExit(f'missing: {missing}')
    out = Path(args.out)
    count = 0
    with tarfile.open(out, 'w:gz') as tar:
        for rel in DEPLOY:
            src = paths.ROOT / rel
            files = [src] if src.is_file() else sorted(f for f in src.rglob('*') if f.is_file())
            for f in files:
                if '__pycache__' in f.parts or f.suffix == '.pyc':
                    continue
                tar.add(f, arcname=f.relative_to(paths.ROOT).as_posix())
                count += 1
    print(f'{out} ({count} files, {out.stat().st_size / 1e6:.2f} MB). Unpack on the Pi into ~/raptor/uwb_ins_root '
          f'and run "python3 -m fusion.uwb_ins live ..." from there (fusion/uwb_ins/README.md).')


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m fusion.uwb_ins', description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='command', required=True)
    p = sub.add_parser('params', help='show the parameters that would be used')
    _common(p)
    p.add_argument('--mode', choices=MODES)
    p.set_defaults(func=cmd_params)
    p = sub.add_parser('replay', help='replay a recorded session (fusion/data/sessions/... or data/uwb_ins/...)')
    p.add_argument('session')
    p.add_argument('--arena', help="default: the session's arena.yaml")
    p.add_argument('--mode', choices=MODES)
    p.add_argument('--out', help='write the records here (JSON lines)')
    p.add_argument('--quiet', action='store_true')
    _common(p)
    _add_start(p)
    p.set_defaults(func=cmd_replay)
    p = sub.add_parser('simulate', help='simulated live run of a synthetic scenario (developer check, invented data)')
    p.add_argument('scenario')
    p.add_argument('--trajectory', type=int, default=0)
    p.add_argument('--mode', choices=MODES, default='fused')
    p.add_argument('--speed', type=float, default=1.0, help='data seconds per wall second')
    p.add_argument('--out')
    _common(p)
    p.set_defaults(func=cmd_simulate)
    p = sub.add_parser('live', help='Pi only: live fusion from the IMU and the UWB tag (not run yet on hardware)')
    p.add_argument('--arena', help=f'default {paths.LIVE_ARENA}')
    p.add_argument('--serial', default=None, help='UWB tag serial port (default: the fusion default port)')
    p.add_argument('--no-imu', action='store_true')
    p.add_argument('--accel-range-g', type=int, choices=(2, 4), default=2)
    p.add_argument('--no-uwb', action='store_true')
    p.add_argument('--mode', choices=MODES)
    p.add_argument('--out-dir', default=str(paths.ROOT / 'data' / 'uwb_ins'))
    _common(p)
    _add_start(p)
    p.set_defaults(func=cmd_live)
    p = sub.add_parser('evaluate', help='synthetic UWB-only / IMU-only / fused comparison', add_help=False)
    p.set_defaults(func=None)
    p = sub.add_parser('pack', help='bundle the files the Pi needs into one .tar.gz (local only)')
    p.add_argument('out', nargs='?', default='uwb_ins_deploy.tar.gz')
    p.set_defaults(func=cmd_pack)
    p = sub.add_parser('deploy-list', help='files to copy to the Pi')
    p.set_defaults(func=cmd_deploy_list)
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] == 'evaluate':
        from .evaluate import main as evaluate
        return evaluate(argv[1:])
    args = ap.parse_args(argv)
    if args.command == 'live' and args.serial is None and not args.no_uwb:
        from ..acquisition import DEFAULT_SERIAL
        args.serial = DEFAULT_SERIAL
    return args.func(args)


if __name__ == '__main__':
    main()
