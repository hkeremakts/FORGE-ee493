"""python -m final_fusion <command>   (run from the MehmetAliAkinci folder, on the PC or the Pi)

    live     sensors on the Pi: MPU6500 (I2C) + UWB tag (serial) -> map page; records every run
    replay   a recorded final_fusion session, or an Imu_locations IMU recording (IMU only)
    sim      SIMULATED sensors (no hardware), labelled as such everywhere
    doctor   checks what the live command needs, without opening any sensor
"""
import argparse
import json
import math
import sys
import threading
import time
from pathlib import Path

from . import VERSION, paths
from .config import Config

DEFAULT_SERIAL = '/dev/serial/by-id/usb-SEGGER_J-Link_000760231265-if00'   # as raptor/UWB/uwb_cli.py
DEFAULT_PORT = 8095


def build_config(args):
    config = Config()
    for text in args.set or ():
        config.set(text)
    return config


def make_engine(args, config, simulated=False):
    from .engine import Engine
    origin = None if args.x0 is None or args.y0 is None else (args.x0, args.y0)
    return Engine(config, origin, args.yaw0, simulated)


# ---------------------------------------------------------------------------------------------- live
def cmd_live(args):
    from .app import make_app, serve
    from .offline import Recorder
    config = build_config(args)
    engine = make_engine(args, config)
    recorder = None
    if not args.no_record:
        recorder = Recorder(args.sessions, args.label, {'argv': sys.argv, 'command': 'live', 'settings': config.as_dict(),
                                                        'start': {'x0': args.x0, 'y0': args.y0, 'yaw0_deg': args.yaw0}},
                            args.config)
    app = make_app(args.config, 'live', engine, recorder, method=args.range, solver=args.solver)
    sampler = claim = None
    if not args.no_imu:
        sampler, claim = open_imu(app, config)
    if recorder is not None:
        recorder.meta['imu'] = None if sampler is None else sampler.description()
        recorder._write_meta()

    def imu_loop():
        try:
            for sample in sampler.samples():
                app.on_imu(sample.t_ns / 1e9 - app.start, sample.raw, sample.flags)
        except Exception as exc:          # never let the reader die silently
            app.on_imu_event(app.now(), 'link_down', {'error': f'{type(exc).__name__}: {exc}'})
            print(f'IMU reader stopped: {exc}', file=sys.stderr, flush=True)

    def body(expired):
        if sampler is not None:
            threading.Thread(target=imu_loop, name='imu-reader', daemon=True).start()
        if args.no_uwb:
            while not expired():
                time.sleep(0.2)
            return
        from communication.capture import CaptureStats
        from communication.serial_source import SerialSource
        try:
            source = SerialSource(args.serial, CaptureStats(), app.estimator.reset, None,
                                  recorder.raw_path if recorder else None, app.link_down)
        except (ImportError, OSError) as exc:
            text = f'UWB okuyucusu başlamadı ({type(exc).__name__}: {exc}); yalnız IMU çalışıyor.'
            print('WARNING ' + text, file=sys.stderr, flush=True)
            app.link_down(text)
            with app.lock:
                app.engine.warn(app.now(), text)
            while not expired():
                time.sleep(0.2)
            return
        try:
            for packet, time_utc in source.packets():
                app.handle(packet, time_utc)
                if expired():
                    break
        finally:
            source.close()

    if recorder is not None:
        print(f'  Saving  {recorder.folder}', flush=True)
    try:
        summary = serve(app, args.host, args.port, body, args.seconds)
    finally:
        if sampler is not None:
            sampler.stop()
            time.sleep(0.05)
            sampler.close()
        if claim is not None:
            claim.release()
        if recorder is not None:
            recorder.close(app.engine.summary())
    print('\nStopped. ' + json.dumps(summary, ensure_ascii=False), flush=True)
    return 0


def open_imu(app, config):
    """The MPU6500 driver of Imu_locations (WHO_AM_I check, read-back, register watchdog, I2C recovery)."""
    t = app.now()
    try:
        import i2c_lock
        import imu_driver
        others = i2c_lock.other_readers()
        if others:
            raise OSError('another program reads the IMU: ' + '; '.join(others))
        claim = i2c_lock.Claim(imu_driver.BUS, imu_driver.ADDRESS)
        plan = imu_driver.register_plan(config.imu.gyro_dlpf, config.imu.accel_dlpf)
        sampler = imu_driver.Sampler(imu_driver.open_smbus, plan,
                                     lambda t_ns, kind, detail: app.on_imu_event(t_ns / 1e9 - app.start, kind, detail),
                                     rate_hz=config.imu.rate_hz)
        try:
            sampler.open()
        except BaseException:
            claim.release()
            raise
    except (OSError, ImportError, RuntimeError, ValueError, Exception) as exc:   # noqa: B014 (SensorError too)
        text = f'{type(exc).__name__}: {exc}'
        print(f'WARNING IMU not started: {text}. Running UWB only.', file=sys.stderr, flush=True)
        app.on_imu_event(t, 'link_down', {'error': text})
        app.engine.warn(t, f'IMU açılamadı ({text}); füzyon yalnız UWB ile çalışıyor.')
        return None, None
    print('  IMU     ' + json.dumps(sampler.description()), flush=True)
    return sampler, claim


# ---------------------------------------------------------------------------------------------- replay
def _session_arena(folder, args):
    if args.config:
        return args.config
    saved = Path(folder) / 'arena.yaml'
    return str(saved) if saved.exists() else None


def cmd_replay(args):
    from .offline import is_imu_dataset, load_imu_dataset, load_session, run_offline, stats
    folder = Path(args.folder)
    config = build_config(args)
    dataset = is_imu_dataset(folder)
    events = load_imu_dataset(folder) if dataset else list(load_session(folder))
    arena = None if dataset and not args.config else _session_arena(folder, args)
    if args.fast:
        from .engine import Engine
        engine = make_engine(args, config)
        uwb = None
        if arena:
            from livemap.uwb import UwbEstimator
            from localization.coordinate_system import load_config
            uwb = UwbEstimator(load_config(arena))
        result = run_offline(events, engine, uwb)
        report = {'folder': str(folder), 'kind': 'imu_locations dataset (IMU only)' if dataset else 'final_fusion session',
                  'duration_s': round(result['duration_s'], 2), 'summary': result['summary']}
        for source, track in result['tracks'].items():
            if track:
                x0, y0 = track[0][1], track[0][2]
                report[source] = {'points': len(track), 'first': [round(x0, 3), round(y0, 3)],
                                  'last': [round(track[-1][1], 3), round(track[-1][2], 3)],
                                  'max_distance_from_first_m': round(max(math.hypot(x - x0, y - y0) for _, x, y in track), 4)}
        report['imu_still_at_end'] = engine.imu.still
        report['imu_yaw_deg_at_end'] = round(math.degrees(engine.imu.yaw), 3)
        report['warnings'] = result['warnings'][-20:]
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    from .app import make_app, serve
    if arena is None:
        arena = str(paths.LIVE_ARENA)
    now = [events[0][1] if events else 0.0]
    engine = make_engine(args, config)
    app = make_app(arena, 'replay', engine, clock=lambda: now[0])

    def body(expired):
        _play(app, events, now, args.speed, expired, dataset)

    summary = serve(app, args.host, args.port, body, args.seconds, hold=True)
    print('\nStopped. ' + json.dumps(summary, ensure_ascii=False), flush=True)
    return 0


def _play(app, events, now, speed, expired, no_uwb=False):
    if not events:
        return
    t0, wall0 = events[0][1], time.monotonic()
    for event in events:
        kind, t = event[0], event[1]
        delay = wall0 + (t - t0) / speed - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        now[0] = t
        if kind == 'imu':
            app.on_imu(t, event[2], event[3])
        elif kind == 'imu_event':
            app.on_imu_event(t, event[2], event[3])
        elif kind == 'uwb' and not no_uwb:
            app.handle(event[2], None)
        if expired():
            break


# ---------------------------------------------------------------------------------------------- sim
def _sim_args(args):
    out = {'seed': args.seed, 'laps': args.laps}
    if args.dropout:
        out['uwb_dropout'] = tuple(args.dropout)
    if args.reset_at is not None:
        out['reset_at'] = args.reset_at
    if args.no_vibration:
        out['vibration'] = (0.0, 0.0)
    return out


def cmd_sim(args):
    from localization.coordinate_system import load_config
    config = build_config(args)
    arena = args.config or str(paths.DEMO_ARENA)
    arena_config = load_config(arena)
    sim = _sim_args(args)
    if args.fast:
        from .offline import evaluate_sim
        seed = sim.pop('seed')
        result, sensors, _ = evaluate_sim(arena_config, config, seed=seed, yaw0_deg=args.yaw0, **sim)
        print(json.dumps({'SIMULATED': True, 'duration_s': round(sensors.duration, 1),
                          'position_error_m': result['metrics'], 'summary': result['summary'],
                          'warnings': result['warnings'][-10:]}, indent=2, ensure_ascii=False))
        return 0
    from .app import make_app, serve
    from .sim import SimSensors
    seed = sim.pop('seed')
    sensors = SimSensors(arena_config, seed=seed, **sim)
    events = list(sensors.events())
    now = [0.0]
    engine = make_engine(args, config, simulated=True)
    app = make_app(arena, 'demo', engine, clock=lambda: now[0])

    def body(expired):
        _play(app, events, now, args.speed, expired)

    summary = serve(app, args.host, args.port, body, args.seconds, hold=True)
    print('\nStopped (SIMULATED). ' + json.dumps(summary, ensure_ascii=False), flush=True)
    return 0


# ---------------------------------------------------------------------------------------------- doctor
def cmd_doctor(args):
    ok = True

    def line(good, text):
        nonlocal ok
        ok = ok and good
        print(('  ok    ' if good else '  FAIL  ') + text)

    print(f'final_fusion {VERSION}, Python {sys.version.split()[0]}')
    for module, why in (('yaml', 'PyYAML (arena file)'), ('serial', 'pyserial (UWB tag)'), ('smbus', 'python3-smbus (IMU)')):
        try:
            __import__(module)
            line(True, why)
        except ImportError as exc:
            line(False, f'{why}: {exc}')
    try:
        from livemap.check import check_arena
        from localization.coordinate_system import load_config
        errors, warnings = check_arena(load_config(args.config), 'live')
        line(not errors, f'arena {args.config}' + ''.join(f'\n          error: {e}' for e in errors)
             + ''.join(f'\n          warning: {w}' for w in warnings))
    except (OSError, ValueError) as exc:
        line(False, f'arena {args.config}: {exc}')
    line(Path(args.serial).exists(), f'UWB serial port {args.serial}')
    line(Path('/dev/i2c-1').exists(), 'I2C bus /dev/i2c-1')
    try:
        import i2c_lock
        others = i2c_lock.other_readers()
        line(not others, 'no other program reads the IMU' + ''.join(f'\n          {o}' for o in others))
    except ImportError as exc:
        line(False, f'Imu_locations/i2c_lock.py: {exc}')
    print('Ready for: python3 -m final_fusion live' if ok else 'Fix the FAIL lines first (sim and replay work anyway).')
    return 0 if ok else 1


# ---------------------------------------------------------------------------------------------- parser
def parser():
    p = argparse.ArgumentParser(prog='python -m final_fusion', description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='command', required=True)

    def common(q, web=True):
        q.add_argument('--set', action='append', metavar='NAME=VALUE', help='change a setting (config.py), repeatable')
        q.add_argument('--x0', type=float, help='IMU-only start x, m (default: first UWB fix)')
        q.add_argument('--y0', type=float, help='IMU-only start y, m (default: first UWB fix)')
        q.add_argument('--yaw0', type=float, default=0.0, help='start heading, deg, 0 = arena +x, CCW positive')
        if web:
            q.add_argument('--host', default='127.0.0.1', help='address of the page (default: this computer only)')
            q.add_argument('--port', type=int, default=DEFAULT_PORT)
            q.add_argument('--seconds', type=float, help='stop by itself after this long')

    q = sub.add_parser('live', help='sensors on the Pi')
    common(q)
    q.add_argument('--config', default=str(paths.LIVE_ARENA), help='arena file (default raptor/UWB/config/arena_live.yaml)')
    q.add_argument('--serial', default=DEFAULT_SERIAL)
    q.add_argument('--range', choices=('raw', 'calibrated'), help='default: range_method in the arena file')
    q.add_argument('--solver', help='default: solver.name in the arena file')
    q.add_argument('--no-imu', action='store_true')
    q.add_argument('--no-uwb', action='store_true')
    q.add_argument('--no-record', action='store_true')
    q.add_argument('--label', default='run')
    q.add_argument('--sessions', default=str(paths.SESSIONS))
    q.set_defaults(func=cmd_live)

    q = sub.add_parser('replay', help='a final_fusion session or an Imu_locations recording')
    common(q)
    q.add_argument('folder')
    q.add_argument('--config', help='arena file (default: the one saved with the session)')
    q.add_argument('--fast', action='store_true', help='no page: run as fast as possible and print a summary')
    q.add_argument('--speed', type=float, default=1.0)
    q.set_defaults(func=cmd_replay)

    q = sub.add_parser('sim', help='SIMULATED sensors, no hardware')
    common(q)
    q.add_argument('--config', help='arena file (default raptor/UWB/config/arena_demo.yaml)')
    q.add_argument('--fast', action='store_true', help='no page: run and print the errors against the true path')
    q.add_argument('--speed', type=float, default=1.0)
    q.add_argument('--seed', type=int, default=1)
    q.add_argument('--laps', type=int, default=2)
    q.add_argument('--dropout', type=float, nargs=2, metavar=('FROM_S', 'TO_S'), help='no UWB in this time window')
    q.add_argument('--reset-at', type=float, help='simulate an IMU chip reset at this time, s')
    q.add_argument('--no-vibration', action='store_true', help='no extra IMU noise while driving (worst case)')
    q.set_defaults(func=cmd_sim)

    q = sub.add_parser('doctor', help='check the Pi set-up without opening the sensors')
    q.add_argument('--config', default=str(paths.LIVE_ARENA))
    q.add_argument('--serial', default=DEFAULT_SERIAL)
    q.set_defaults(func=cmd_doctor)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return args.func(args)
    except ValueError as exc:
        print(f'ERROR {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
