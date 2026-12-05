"""Versioned range-calibration profiles keyed by (tag_id, anchor_id).

A profile is an editable JSON file (see config/calibration/profiles/). All lengths are
metres (``"units": "m"``). Each pair entry may hold an ``offset`` model, an ``affine`` model
or both; a model whose ``status`` is not ``"ok"`` is never applied. A pair without an entry
is *uncalibrated*: calibrated range methods pass its value through unchanged and mark it
``calibration = "none"``.

Model definitions (raw = firmware range, ref = true range):
- offset: corrected = raw - bias_m
- affine: raw = scale * ref + offset_m, so corrected = (raw - offset_m) / scale
"""
import json
import math
from pathlib import Path

SCHEMA = 'raptor-uwb-range-calibration/1'
WORKSPACE = Path(__file__).resolve().parents[1]
PROFILE_DIR = WORKSPACE / 'config' / 'calibration' / 'profiles'
ACTIVE_POINTER = WORKSPACE / 'config' / 'calibration' / 'ACTIVE_PROFILE'


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


class CalibrationProfile:
    def __init__(self, document, path=None):
        self.document = document
        self.path = Path(path) if path else None
        self.profile_id = document['profile_id']
        self.version = document['version']
        self.status = document.get('status', 'provisional')
        self.pairs = {}
        for entry in document['pairs']:
            key = (entry['tag_id'], entry['anchor_id'])
            if key in self.pairs:
                raise ValueError(f'duplicate calibration entry for T{key[0]}-A{key[1]}')
            self.pairs[key] = entry

    def model(self, kind, tag_id, anchor_id):
        """Return the usable model dict for a pair, or None when not calibrated."""
        entry = self.pairs.get((tag_id, anchor_id))
        if entry is None:
            return None
        model = entry.get(kind)
        if not model or model.get('status') != 'ok':
            return None
        return dict(model, interval_m=entry.get('fitted_interval_m'))

    def source_runs(self, tag_id=None, anchor_id=None):
        runs = set()
        for (tag, anchor), entry in self.pairs.items():
            if (tag_id is None or tag == tag_id) and (anchor_id is None or anchor == anchor_id):
                runs.update(entry.get('source_runs', []))
        return runs

    def summary(self):
        return {'profile_id': self.profile_id, 'version': self.version, 'status': self.status,
                'path': str(self.path) if self.path else None,
                'pairs': sorted(f'T{t}-A{a}' for t, a in self.pairs)}


def validate(document):
    if not isinstance(document, dict) or document.get('schema') != SCHEMA:
        raise ValueError(f'calibration profile must declare schema {SCHEMA!r}')
    if document.get('units') != 'm':
        raise ValueError('calibration profile units must be "m"')
    if not isinstance(document.get('profile_id'), str) or type(document.get('version')) is not int:
        raise ValueError('profile_id (string) and version (integer) are required')
    if not isinstance(document.get('pairs'), list):
        raise ValueError('pairs must be a list')
    for entry in document['pairs']:
        for key in ('tag_id', 'anchor_id'):
            if type(entry.get(key)) is not int or not 1 <= entry[key] <= 8:
                raise ValueError(f'{key} must be an integer 1-8')
        interval = entry.get('fitted_interval_m')
        if interval is not None and (len(interval) != 2 or not all(map(_finite, interval))
                                     or interval[0] > interval[1]):
            raise ValueError('fitted_interval_m must be [low, high] in metres')
        offset = entry.get('offset')
        if offset and offset.get('status') == 'ok' and not _finite(offset.get('bias_m')):
            raise ValueError('offset.bias_m must be finite')
        affine = entry.get('affine')
        if affine and affine.get('status') == 'ok':
            if not (_finite(affine.get('scale')) and _finite(affine.get('offset_m'))):
                raise ValueError('affine scale/offset_m must be finite')
            if affine['scale'] <= 0:
                raise ValueError('affine scale must be positive')
    return document


def load_profile(path):
    path = Path(path)
    return CalibrationProfile(validate(json.loads(path.read_text(encoding='utf-8'))), path)


def save_profile(document, path):
    validate(document)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8', newline='\n') as output:  # never overwrite a version
        json.dump(document, output, indent=2)
        output.write('\n')
    return path


def next_version(directory=PROFILE_DIR):
    versions = []
    for path in Path(directory).glob('profile_v*.json'):
        try:
            versions.append(int(path.stem.split('_v')[-1]))
        except ValueError:
            continue
    return max(versions, default=0) + 1


def resolve_profile_path(value, base=WORKSPACE):
    """Resolve a profile reference: a path, 'active' (pointer file) or 'none'/None."""
    if value in (None, '', 'none', 'null'):
        return None
    if value == 'active':
        if not ACTIVE_POINTER.is_file():
            return None
        target = ACTIVE_POINTER.read_text(encoding='utf-8').strip()
        if target in ('', 'none'):
            return None
        value = target
    path = Path(value)
    return path if path.is_absolute() else (base / path)


def set_active(path):
    """Point ACTIVE_PROFILE at ``path`` (validated) or clear it with None."""
    if path is None:
        ACTIVE_POINTER.write_text('none\n', encoding='utf-8')
        return None
    profile = load_profile(path)
    try:
        relative = Path(path).resolve().relative_to(WORKSPACE).as_posix()
    except ValueError:
        relative = str(Path(path).resolve())
    ACTIVE_POINTER.write_text(relative + '\n', encoding='utf-8')
    return profile
