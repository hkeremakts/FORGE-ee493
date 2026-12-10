"""What the review page can open ("Kayıt Aç"). Nothing is played until the user opens one; nothing is live.

- Fusion sessions (fusion/data/sessions): IMU and UWB on one Pi clock, replayed through the same core.
- IMU-only recordings of imu_odometry (imu_odometry/data/*.csv with *.json), read with its own reader
  (recording.load). They contain no UWB at all: they are replayed through the same core for IMU-only, and
  UWB-only and fused are not shown. No UWB data is invented, and such a recording is never combined with
  live UWB or with a UWB recording of another time.
"""
from pathlib import Path

from . import paths
from .timebase import NS_PER_S, control_event, imu_event, to_ns

IMU_DATA = paths.IMU / 'data'
T0_NS = 10**12               # an arbitrary origin: the recording only has seconds from its own start


def list_imu_recordings(folder=IMU_DATA):
    """[{'name', 'test', 'run', 'old', 'truth'}], newest first. 'old': in data/eski (not comparable, see
    imu_odometry/README.md). Only files with the CSV header of imu_odometry are listed."""
    from recording import COLUMNS
    import json
    folder = Path(folder)
    rows = []
    for path in sorted(folder.rglob('*.csv')):
        try:
            with open(path, encoding='utf-8') as f:
                if tuple(f.readline().strip().split(',')) != COLUMNS:
                    continue
        except OSError:
            continue
        meta = {}
        meta_path = path.with_suffix('.json')
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding='utf-8'))
            except ValueError:
                meta = {}
        rows.append({'name': path.relative_to(folder).as_posix(), 'test': meta.get('test'), 'run': meta.get('run'),
                     'started': meta.get('started'), 'old': 'eski' in path.relative_to(folder).parts[:-1],
                     'truth': meta.get('truth'), 'mtime': path.stat().st_mtime})
    rows.sort(key=lambda r: r['mtime'], reverse=True)
    return rows


def imu_recording_path(name, folder=IMU_DATA):
    """Only a name from list_imu_recordings() can be opened."""
    for row in list_imu_recordings(folder):
        if row['name'] == name:
            return Path(folder) / name
    raise ValueError('no such IMU recording')


def imu_recording_events(path):
    """(events, calibration_s, info) of an imu_odometry recording.

    Events: the experiment start (manual, x0 = y0 = 0, yaw0 = 0: the recording's own frame, where its
    measured end pose is given), then every calibration and run sample as an IMU event in the sensor frame,
    unchanged. calibration_s is set so that exactly the recording's calibration samples calibrate."""
    from recording import load
    recording = load(path)
    cal, run = recording.calibration, recording.samples
    t_start = cal[0].t
    calibration_s = (cal[-1].t + run[0].t) / 2 - t_start
    start_ns = T0_NS + to_ns(t_start) - 1
    events = [control_event(1, start_ns, 'experiment_start',
                            {'mode': 'manual', 'x0_m': 0.0, 'y0_m': 0.0, 'yaw0_deg': 0.0}, origin='review')]
    for seq, s in enumerate(cal + run, start=1):
        t = T0_NS + to_ns(s.t)
        events.append(imu_event(seq, t, t, (s.ax, s.ay, s.az), (s.gx, s.gy, s.gz)))
    meta = recording.meta
    info = {'test': meta.get('test'), 'run': meta.get('run'), 'started': meta.get('started'),
            'truth': meta.get('truth'), 'samples': len(cal) + len(run),
            'duration_s': round((run[-1].t - cal[0].t), 2), 'frame': 'the recording\'s own start frame (0, 0, yaw 0)'}
    return events, round(calibration_s, 6), info


def seconds(ns):
    return ns / NS_PER_S
