"""Recording, loading and offline running. Standard library only (the Pi needs nothing extra).

Session folder (written by the live command, read by replay):
    data/sessions/<YYYYmmdd_HHMMSS>_<label>/
        meta.json         command, settings, arena file name, software version, start time, 'complete'
        arena.yaml        copy of the arena file used
        inputs.jsonl      every raw input in arrival order, t = seconds on the program's monotonic clock:
                          {"k":"imu","t":..,"raw":[ax,ay,az,temp,gx,gy,gz],"f":flags}
                          {"k":"uwb","t":..,"p":packet,"u":host_time_utc}
                          {"k":"ev","t":..,"kind":..,"detail":{..}}      (IMU driver events)
        uwb_serial_raw.log  the tag's serial bytes, unchanged (from SerialSource)
"""
from datetime import datetime
import csv
import json
import math
from pathlib import Path
import shutil
import threading

from . import VERSION, paths  # noqa: F401
from .engine import Engine


class Recorder:
    def __init__(self, root, label, meta, arena_path):
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        safe = ''.join(ch if ch.isalnum() or ch in '-_' else '_' for ch in label)[:40] or 'run'
        self.folder = Path(root) / f'{stamp}_{safe}'
        self.folder.mkdir(parents=True, exist_ok=False)
        self.lock = threading.Lock()
        self.meta = dict(meta, version=VERSION, created_local=datetime.now().isoformat(timespec='seconds'),
                         format='final_fusion.session/1', complete=False)
        if arena_path:
            shutil.copyfile(arena_path, self.folder / 'arena.yaml')
            self.meta['arena_source'] = str(arena_path)
        self._write_meta()
        self.inputs = open(self.folder / 'inputs.jsonl', 'x', encoding='utf-8', newline='\n')
        self.lines = 0

    @property
    def raw_path(self):
        return str(self.folder / 'uwb_serial_raw.log')

    def _write_meta(self):
        (self.folder / 'meta.json').write_text(json.dumps(self.meta, indent=2, ensure_ascii=False), encoding='utf-8')

    def write(self, entry):
        line = json.dumps(entry, separators=(',', ':'), ensure_ascii=False) + '\n'
        with self.lock:
            if self.inputs is None:
                return
            self.inputs.write(line)
            self.lines += 1
            if self.lines % 200 == 0:
                self.inputs.flush()

    def imu(self, t, raw, flags):
        self.write({'k': 'imu', 't': round(t, 6), 'raw': list(raw), 'f': flags})

    def uwb(self, t, packet, time_utc):
        self.write({'k': 'uwb', 't': round(t, 6), 'p': packet, 'u': time_utc})

    def event(self, t, kind, detail):
        self.write({'k': 'ev', 't': round(t, 6), 'kind': kind, 'detail': detail})

    def close(self, summary):
        with self.lock:
            if self.inputs is not None:
                self.inputs.close()
                self.inputs = None
        self.meta.update(complete=True, summary=summary, input_lines=self.lines)
        self._write_meta()


def load_session(folder):
    """Events of a final_fusion session: ('imu', t, raw, flags) / ('uwb', t, packet) / ('imu_event', t, kind, detail)."""
    path = Path(folder) / 'inputs.jsonl'
    with open(path, encoding='utf-8') as handle:
        for number, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue          # last line of a session that was cut off
            if e['k'] == 'imu':
                yield ('imu', e['t'], tuple(e['raw']), e.get('f', 0))
            elif e['k'] == 'uwb':
                yield ('uwb', e['t'], e['p'])
            elif e['k'] == 'ev':
                yield ('imu_event', e['t'], e['kind'], e.get('detail'))


def load_imu_dataset(folder):
    """An Imu_locations recording (imu_raw.csv, events.csv): IMU only, no UWB. t relative to the first sample."""
    folder = Path(folder)
    events = []
    t0 = None
    with open(folder / 'imu_raw.csv', encoding='utf-8') as handle:
        reader = csv.reader(handle)
        header = next(reader)
        if header[:8] != ['t_mono_ns', 'ax', 'ay', 'az', 'temp', 'gx', 'gy', 'gz']:
            raise ValueError(f'{folder}: not an Imu_locations imu_raw.csv')
        for row in reader:
            t_ns = int(row[0])
            t0 = t_ns if t0 is None else t0
            events.append(('imu', (t_ns - t0) / 1e9, tuple(int(v) for v in row[1:8]), int(row[8]) if len(row) > 8 else 0))
    extra = folder / 'events.csv'
    if extra.exists() and t0 is not None:
        with open(extra, encoding='utf-8') as handle:
            for row in csv.DictReader(handle):
                if row['kind'] in ('start', 'stop'):
                    continue
                try:
                    detail = json.loads(row['detail'])
                except (ValueError, TypeError):
                    detail = {'text': row['detail']}
                events.append(('imu_event', (int(row['t_mono_ns']) - t0) / 1e9, row['kind'], detail))
        events.sort(key=lambda e: e[1])
    return events


def is_imu_dataset(folder):
    return (Path(folder) / 'imu_raw.csv').exists() and not (Path(folder) / 'inputs.jsonl').exists()


def run_offline(events, engine, uwb_estimator=None, truth=None, keep_every=1):
    """Runs events through the engine as fast as possible.

    Returns {'tracks': {source: [(t, x, y)]}, 'errors': {source: [error m]}, 'summary': ...}.
    truth(t) -> (x, y, yaw) enables the error lists.
    """
    tracks = {'uwb': [], 'imu': [], 'fused': []}
    errors = {'uwb': [], 'imu': [], 'fused': []}
    last_t = 0.0
    count = 0

    def note(source, t, x, y):
        tracks[source].append((t, x, y))
        if truth is not None:
            tx, ty, _ = truth(t)
            errors[source].append(math.hypot(x - tx, y - ty))

    for event in events:
        kind, t = event[0], event[1]
        last_t = t
        messages = []
        if kind == 'imu':
            messages = engine.imu_sample(t, event[2], event[3])
        elif kind == 'imu_event':
            engine.imu_event(t, event[2], event[3])
        elif kind == 'uwb' and uwb_estimator is not None:
            record = uwb_estimator.process(event[2], 'replay')
            if record is not None and record.get('x') is not None and record['fix_status'] in ('FIX', 'DEGRADED'):
                from localization.coordinate_system import to_metres
                note('uwb', t, to_metres(record['x'], record['units']), to_metres(record['y'], record['units']))
            messages = engine.uwb_record(t, record)
        for m in messages:
            if m['pose'] is not None:
                count += 1
                if count % keep_every == 0:
                    note(m['source'], m['t'], m['pose']['x'], m['pose']['y'])
    return {'tracks': tracks, 'errors': errors, 'summary': engine.summary(), 'duration_s': last_t,
            'warnings': [text for _, text in engine.events]}


def rms(values):
    return math.sqrt(sum(v * v for v in values) / len(values)) if values else None


def stats(values):
    if not values:
        return {'n': 0, 'rms': None, 'median': None, 'p95': None, 'max': None}
    s = sorted(values)
    return {'n': len(s), 'rms': round(rms(s), 4), 'median': round(s[len(s) // 2], 4),
            'p95': round(s[min(len(s) - 1, int(0.95 * len(s)))], 4), 'max': round(s[-1], 4)}


def evaluate_sim(arena_config, config=None, seed=1, yaw0_deg=0.0, **sim_args):
    """SIMULATED end-to-end run: synthetic sensors -> real UWB solver + this engine. Errors vs the true path."""
    from livemap.uwb import UwbEstimator
    from .sim import SimSensors
    sensors = SimSensors(arena_config, seed=seed, **sim_args)
    engine = Engine(config, yaw0_deg=yaw0_deg, simulated=True)
    result = run_offline(sensors.events(), engine, UwbEstimator(arena_config), sensors.truth)
    result['metrics'] = {source: stats(errs) for source, errs in result['errors'].items()}
    return result, sensors, engine
