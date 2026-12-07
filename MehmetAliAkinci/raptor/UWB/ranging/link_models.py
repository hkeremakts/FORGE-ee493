"""One model file per calibrated link, and the link profile that selects them.

Model file (JSON, schema ``raptor-uwb-link-model/1``): written by ``calib train-link``, never
edited or overwritten. It holds one link's method and coefficients with their provenance.

Link profile (YAML, schema ``raptor-uwb-link-profile/1``): edited by the operator. It names
one mounting setup and lists the links that have a model::

    schema: raptor-uwb-link-profile/1
    profile_id: deployment
    setup: deployment
    links:
      - {set_id: 1, tag_id: 2, anchor_id: 1, enabled: true,
         model: config/calibration/models/S1-T2-A1-deployment-v001.json}

Model paths are relative to raptor/UWB. A link that is absent or disabled passes its raw range
through. Loading fails when a model belongs to a different link or setup than the profile says.
"""
import json
from pathlib import Path

from .profiles import WORKSPACE, CalibrationProfile, _finite

LINK_MODEL_SCHEMA = 'raptor-uwb-link-model/1'
LINK_PROFILE_SCHEMA = 'raptor-uwb-link-profile/1'
MODEL_DIR = WORKSPACE / 'config' / 'calibration' / 'models'
COEFFICIENTS = {'raw': (), 'offset': ('bias_m',), 'affine': ('scale', 'offset_m')}


def link_name(set_id, tag_id, anchor_id):
    return f'S{set_id}-T{tag_id}-A{anchor_id}'


def validate_link(item, name):
    for key, low, high in (('set_id', 1, 2), ('tag_id', 1, 8), ('anchor_id', 1, 8)):
        if type(item.get(key)) is not int or not low <= item[key] <= high:
            raise ValueError(f'{name}: {key} must be an integer {low}-{high}')
    if (item['anchor_id'] - 1) // 4 + 1 != item['set_id']:
        raise ValueError(f"{name}: anchor A{item['anchor_id']} is not part of set {item['set_id']}")
    return item['set_id'], item['tag_id'], item['anchor_id']


def validate_model(document, name='link model'):
    if not isinstance(document, dict) or document.get('schema') != LINK_MODEL_SCHEMA:
        raise ValueError(f'{name}: schema must be {LINK_MODEL_SCHEMA!r}')
    validate_link(document, name)
    if document.get('units') != 'm':
        raise ValueError(f'{name}: units must be "m"')
    for key in ('model_id', 'setup'):
        if not isinstance(document.get(key), str) or not document[key]:
            raise ValueError(f'{name}: {key} is required')
    if type(document.get('version')) is not int:
        raise ValueError(f'{name}: version must be an integer')
    method, coefficients = document.get('method'), document.get('coefficients')
    if method not in COEFFICIENTS or not isinstance(coefficients, dict):
        raise ValueError(f'{name}: method must be one of {sorted(COEFFICIENTS)} with coefficients')
    for key in COEFFICIENTS[method]:
        if not _finite(coefficients.get(key)):
            raise ValueError(f'{name}: coefficient {key} must be finite')
    if method == 'affine' and coefficients['scale'] <= 0:
        raise ValueError(f'{name}: scale must be positive')
    interval = document.get('supported_range_m')
    if (not isinstance(interval, list) or len(interval) != 2 or not all(map(_finite, interval))
            or interval[0] > interval[1]):
        raise ValueError(f'{name}: supported_range_m must be [low, high] in metres')
    return document


def load_model(path):
    path = Path(path)
    path = path if path.is_absolute() else WORKSPACE / path
    return validate_model(json.loads(path.read_text(encoding='utf-8')), path.name)


def next_model_version(link, setup, directory=MODEL_DIR):
    prefix = f'{link}-{setup}-v'
    versions = [path.stem[len(prefix):] for path in Path(directory).glob(prefix + '*.json')]
    return max((int(v) for v in versions if v.isdigit()), default=0) + 1


def save_model(document, directory=MODEL_DIR):
    validate_model(document)
    path = Path(directory) / f"{document['model_id']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8', newline='\n') as output:  # never overwrite a version
        json.dump(document, output, indent=2)
        output.write('\n')
    return path


def pair_entry(model, enabled=True):
    """A model document as the entry format shared with CalibrationProfile."""
    training = model.get('training') or {}
    return {'set_id': model['set_id'], 'tag_id': model['tag_id'], 'anchor_id': model['anchor_id'],
            'enabled': enabled, 'method': model['method'], 'model_id': model['model_id'],
            model['method']: dict(model['coefficients'], status='ok'),
            'fitted_interval_m': model['supported_range_m'],
            'source_runs': training.get('runs', []), 'geometry': training.get('geometry')}


class LinkProfile(CalibrationProfile):
    per_link = True

    def __init__(self, document, path=None):
        if document.get('schema') != LINK_PROFILE_SCHEMA:
            raise ValueError(f'link profile must declare schema {LINK_PROFILE_SCHEMA!r}')
        setup = document.get('setup')
        if not isinstance(document.get('profile_id'), str) or not isinstance(setup, str):
            raise ValueError('link profile needs profile_id and setup')
        pairs = []
        for index, link in enumerate(document.get('links') or [], 1):
            name = f"{document['profile_id']} link {index}"
            if not isinstance(link, dict):
                raise ValueError(f'{name} must be a mapping')
            identity = validate_link(link, name)
            enabled = link.get('enabled', True)
            if type(enabled) is not bool:
                raise ValueError(f'{name}: enabled must be true or false')
            if not isinstance(link.get('model'), str):
                raise ValueError(f'{name}: model must be the path of a model file')
            model = load_model(link['model'])
            if (model['set_id'], model['tag_id'], model['anchor_id']) != identity:
                raise ValueError(f"{name} is {link_name(*identity)} but {model['model_id']} was trained for "
                                 f"{link_name(model['set_id'], model['tag_id'], model['anchor_id'])}")
            if model['setup'] != setup:
                raise ValueError(f"{name}: model {model['model_id']} was trained for setup {model['setup']!r}, "
                                 f'the profile is for {setup!r}')
            pairs.append(pair_entry(model, enabled))
        super().__init__(dict(document, pairs=pairs, version=document.get('version', 1),
                              status=document.get('status', 'selected')), path)

    @classmethod
    def from_models(cls, models, setup):
        """In-memory profile, used to evaluate candidate models through the runtime code path."""
        profile = cls({'schema': LINK_PROFILE_SCHEMA, 'profile_id': f'{setup}-candidate', 'setup': setup})
        for model in models:
            validate_model(model)
            profile.pairs[model['tag_id'], model['anchor_id']] = pair_entry(model)
        return profile

    def summary(self):
        pairs = [f"{link_name(e['set_id'], e['tag_id'], e['anchor_id'])}: {e['model_id']}"
                 f" ({e['method']}{'' if e['enabled'] else ', disabled'})" for e in self.pairs.values()]
        return dict(super().summary(), pairs=sorted(pairs))

    def height_warnings(self, config, tolerance_m=0.10):
        """Links whose arena heights differ from the heights their model was trained at."""
        warnings = []
        for entry in self.pairs.values():
            anchor, geometry = config.anchors.get(entry['anchor_id']), entry['geometry']
            if (not entry['enabled'] or not geometry or anchor is None or not anchor.enabled
                    or (entry['set_id'], entry['tag_id']) != (config.set_id, config.tag_id)):
                continue
            trained = abs(geometry['anchor_height_cm'] - geometry['tag_height_cm']) / 100.0
            arena = abs(anchor.z - config.tag_z)
            if abs(trained - arena) > tolerance_m:
                warnings.append(f"A{entry['anchor_id']}: arena height difference {arena:.2f} m, but "
                                f"{entry['model_id']} was trained at {trained:.2f} m. Check anchor z and tag_z.")
        return warnings
