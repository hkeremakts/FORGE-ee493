"""One recording session on disk, and reading it back.

Folder ``<root>/<test>_r<repeat>_<YYYYmmdd_HHMMSS>[_n]/`` (never reused, never overwritten):

    session.json            metadata (schema, software, test, arena, parameters, sensor, reference, end state).
                            Rewritten atomically; ``complete`` stays false until a clean stop.
    inputs.jsonl            every input event in the order the estimator thread received it (see timebase.py).
                            This is what replay feeds back. Raw sensor values are stored unchanged.
    outputs.jsonl           estimates, decisions and events of the estimators (replay recomputes them).
    uwb_serial_raw.log      the tag's serial bytes exactly as received (live only), including lines
                            the parser rejected.
    arena.<ext>             copy of the UWB arena file used.

Lines are written by one thread from a bounded queue, so a slow SD card never blocks a sensor reader or
the estimator. A full queue drops the line and counts it (``dropped`` in session.json, and on the page).
Each line is flushed within ``flush_period_s``. After a crash, every flushed line stays readable; the
reader accepts a cut last line and reports it.
"""
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import queue
import re
import shutil
import threading
import time
import uuid

SCHEMA = 'raptor-fusion-session/1'
FILES = {'inputs': 'inputs.jsonl', 'outputs': 'outputs.jsonl', 'raw': 'uwb_serial_raw.log'}


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def safe_name(text):
    text = re.sub(r'[^A-Za-z0-9_-]+', '_', str(text or '').strip())[:40].strip('_')
    return text or 'session'


def _dump(record):
    return json.dumps(record, separators=(',', ':'), allow_nan=False) + '\n'


class SessionWriter:
    def __init__(self, root, test='session', repeat=None, meta=None, arena_path=None, max_queue=200_000,
                 flush_period_s=0.25, raw=True):
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        name = safe_name(test) + (f'_r{int(repeat)}' if repeat not in (None, '') else '') + '_' + stamp
        number = 1
        while True:
            self.folder = Path(root) / (name if number == 1 else f'{name}_{number}')
            try:
                self.folder.mkdir(parents=True)
                break
            except FileExistsError:
                number += 1
        self.session_id = uuid.uuid4().hex[:8]
        self.meta = dict(meta or {}, schema=SCHEMA, session_id=self.session_id, name=self.folder.name,
                         started_utc=utc_now(), complete=False, end_reason=None)
        if arena_path:
            arena_path = Path(arena_path)
            target = self.folder / ('arena' + arena_path.suffix)
            shutil.copyfile(arena_path, target)
            self.meta.setdefault('arena', {})['file'] = target.name
        self.files = {key: (self.folder / FILES[key]).open('xb') for key in ('inputs', 'outputs')}
        if raw:
            self.files['raw'] = (self.folder / FILES['raw']).open('xb')
        self.queue = queue.Queue(maxsize=max_queue)
        self.dropped = {'inputs': 0, 'outputs': 0, 'raw': 0}
        self.written = {'inputs': 0, 'outputs': 0, 'raw': 0}
        self.errors = []
        self.flush_period_s = flush_period_s
        self.lock = threading.Lock()
        self.closed = False
        self.save_meta()
        self.thread = threading.Thread(target=self._run, name='session-writer', daemon=True)
        self.thread.start()

    # ---- producers (any thread, never blocking)
    def _put(self, key, data):
        if self.closed:
            return False
        try:
            self.queue.put_nowait((key, data))
            return True
        except queue.Full:
            self.dropped[key] += 1
            return False

    def input(self, event):
        return self._put('inputs', _dump(event).encode('utf-8'))

    def output(self, record):
        return self._put('outputs', _dump(record).encode('utf-8'))

    def raw(self, chunk):
        return 'raw' in self.files and self._put('raw', bytes(chunk))

    # ---- writer thread
    def _run(self):
        last_flush = time.monotonic()
        while True:
            try:
                item = self.queue.get(timeout=self.flush_period_s)
            except queue.Empty:
                item = None
            if item is not None:
                if item[0] is None:          # close marker
                    break
                key, data = item
                try:
                    self.files[key].write(data)
                    self.written[key] += 1
                except (OSError, ValueError) as exc:
                    self.dropped[key] += 1
                    if len(self.errors) < 20:
                        self.errors.append(f'{key}: {exc}')
            if time.monotonic() - last_flush >= self.flush_period_s:
                self._flush()
                last_flush = time.monotonic()
        self._flush()

    def _flush(self):
        for handle in self.files.values():
            try:
                handle.flush()
            except (OSError, ValueError):
                pass

    def pending(self):
        return self.queue.qsize()

    # ---- metadata
    def update_meta(self, **fields):
        with self.lock:
            self.meta.update(fields)
        self.save_meta()

    def save_meta(self):
        with self.lock:
            document = dict(self.meta, dropped_lines=dict(self.dropped), written_lines=dict(self.written),
                            write_errors=list(self.errors))
            text = json.dumps(document, indent=2, ensure_ascii=False, default=str) + '\n'
            temporary = self.folder / 'session.json.tmp'
            temporary.write_text(text, encoding='utf-8')
            os.replace(temporary, self.folder / 'session.json')

    def close(self, end_reason='stopped', complete=True, **fields):
        """Write everything queued, then mark the end. complete=False: stopped by an interrupt or a failure."""
        if self.closed:
            return
        self.closed = True
        try:
            self.queue.put((None, None), timeout=30)   # the writer thread drains everything before it
        except queue.Full:
            self.errors.append('writer thread stopped answering; queued lines lost')
        self.thread.join(timeout=30)
        for handle in self.files.values():
            try:
                handle.flush()
                os.fsync(handle.fileno())
            except (OSError, ValueError):
                pass
            handle.close()
        self.update_meta(complete=complete, end_reason=end_reason, ended_utc=utc_now(), **fields)


# ---- reading
class SessionData:
    def __init__(self, folder, meta, inputs, outputs, problems):
        self.folder, self.meta, self.inputs, self.outputs, self.problems = folder, meta, inputs, outputs, problems

    @property
    def arena_path(self):
        name = (self.meta.get('arena') or {}).get('file')
        if name and (self.folder / name).is_file():
            return self.folder / name
        found = sorted(self.folder.glob('arena.*'))
        return found[0] if found else None


def read_jsonl(path):
    """(records, problems). A cut last line is reported and skipped; a bad line elsewhere too, by number."""
    records, problems = [], []
    path = Path(path)
    if not path.is_file():
        return records, [f'{path.name}: missing']
    with path.open('rb') as handle:
        lines = handle.read().split(b'\n')
    last = len(lines) - 1
    while last >= 0 and not lines[last].strip():
        last -= 1
    for number, line in enumerate(lines[:last + 1], start=1):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except (ValueError, UnicodeDecodeError):
            problems.append(f'{path.name}: line {number} cut off at the end (interrupted recording)'
                            if number == last + 1 else f'{path.name}: line {number} is damaged and was skipped')
    return records, problems


def load_session(folder):
    folder = Path(folder)
    meta_path = folder / 'session.json'
    if not meta_path.is_file():
        raise FileNotFoundError(f'{folder} has no session.json; is it a fusion session folder?')
    meta = json.loads(meta_path.read_text(encoding='utf-8'))
    if meta.get('schema') != SCHEMA:
        raise ValueError(f'{folder.name}: schema {meta.get("schema")!r}, expected {SCHEMA}')
    inputs, problems = read_jsonl(folder / FILES['inputs'])
    outputs, more = read_jsonl(folder / FILES['outputs'])
    problems += more
    if not meta.get('complete'):
        problems.insert(0, 'session did not end cleanly (complete is false): '
                        + str(meta.get('end_reason') or 'no end recorded, probably killed or power lost'))
    return SessionData(folder, meta, inputs, outputs, problems)


def list_sessions(root):
    """Newest first: [{name, test, repeat, complete, synthetic, started_utc}]."""
    out = []
    root = Path(root)
    if not root.is_dir():
        return out
    for meta_path in root.glob('*/session.json'):
        try:
            meta = json.loads(meta_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        test = meta.get('test') or {}
        out.append({'name': meta_path.parent.name, 'test': test.get('name'), 'repeat': test.get('repeat'),
                    'complete': bool(meta.get('complete')), 'synthetic': bool(meta.get('synthetic')),
                    'started_utc': meta.get('started_utc')})
    return sorted(out, key=lambda s: s['started_utc'] or '', reverse=True)


def measured_value(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def update_reference(folder, end=None, points=(), point_type='imu', how='', end_point='imu'):
    """Add measured values to a session's reference. end: {x_m, y_m, yaw_deg}, any of them None = not measured;
    end_point: which point of the robot was measured ('imu' or 'tag' antenna). points: (label, x_m, y_m)
    measured marks. Only what is given is listed as measured."""
    if end_point not in ('imu', 'tag') or point_type not in ('imu', 'tag'):
        raise ValueError("the measured point must be 'imu' or 'tag'")
    meta = json.loads((Path(folder) / 'session.json').read_text(encoding='utf-8'))
    reference = dict(meta.get('reference') or {})
    end = {k: (float(v) if measured_value(v) else None) for k, v in (end or {}).items()
           if k in ('x_m', 'y_m', 'yaw_deg')}
    if any(v is not None for v in end.values()):
        reference['end'] = dict({'x_m': None, 'y_m': None, 'yaw_deg': None}, **end,
                                measured=[k for k, v in end.items() if v is not None], point=end_point, how=how)
    found = dict(reference.get('points') or {})
    for label, x, y in points:
        if not (measured_value(float(x)) and measured_value(float(y))):
            raise ValueError(f'point {label}: x and y must be numbers')
        found[str(label)] = {'x_m': float(x), 'y_m': float(y), 'measured': True, 'point': point_type, 'how': how}
    reference['points'] = found
    save_reference(folder, reference)
    return reference


def save_reference(folder, reference):
    """Store measured references in session.json (atomic). Raw data files are never touched."""
    folder = Path(folder)
    meta = json.loads((folder / 'session.json').read_text(encoding='utf-8'))
    meta['reference'] = reference
    meta.setdefault('reference_history', []).append({'saved_utc': utc_now(), 'reference': reference})
    temporary = folder / 'session.json.tmp'
    temporary.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    os.replace(temporary, folder / 'session.json')
    return meta
