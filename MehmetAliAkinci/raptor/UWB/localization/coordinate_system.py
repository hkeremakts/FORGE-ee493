"""Arena configuration: the single boundary where configured lengths become metres.

Frame (2D, viewed from above, right-handed): ``origin`` is the arena's lower-left corner
expressed in the same frame as the anchors; +x runs along ``width``, +y along ``height``,
+z is up. Every length in the file (origin, width, height, anchor x/y/z, tag_z, solver
thresholds) uses ``coordinate_system.units`` (m, cm or mm). Internally everything is metres;
output is converted back to ``display_units`` (default: the config units).

Antenna heights: the basic model assumes the tag and all anchors have equal antenna height
(z omitted -> 0). If heights are known, give anchor ``z`` and ``tag_z``; the solvers then use
r_i = sqrt((x - x_i)^2 + (y - y_i)^2 + (z_i - tag_z)^2) with the vertical offset known and
only x, y unknown.

An anchor that is installed but not measured yet is written with ``TODO`` for x, y or z. It is
listed in ``unmeasured`` and never used for a position.
"""
from dataclasses import dataclass, field
import hashlib
import json
import math
from pathlib import Path
from typing import Dict, Optional

UNIT_SCALE = {'m': 1.0, 'cm': 0.01, 'mm': 0.001}
SOLVERS = ('linear', 'nls', 'robust')


def to_metres(value, units):
    return value * UNIT_SCALE[units]


def from_metres(value_m, units):
    return None if value_m is None else value_m / UNIT_SCALE[units]


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _length(value, units, name, positive=False, allow_none=False):
    if value is None and allow_none:
        return None
    if not _finite(value):
        raise ValueError(f'{name} must be a number, got {value!r}' + (
            ' (write decimals with a dot)' if isinstance(value, str) and ',' in value else ''))
    if positive and value <= 0:
        raise ValueError(f'{name} must be positive')
    return to_metres(float(value), units)


def is_todo(value):
    return isinstance(value, str) and value.strip().upper() == 'TODO'


@dataclass
class Anchor:
    anchor_id: int
    x: float
    y: float
    z: float = 0.0
    enabled: bool = True


@dataclass
class ArenaConfig:
    units: str
    display_units: str
    origin: tuple
    width: float
    height: float
    tag_id: int
    set_id: int
    tag_z: float
    anchors: Dict[int, Anchor]
    range_method: str = 'raw'
    calibration_profile: Optional[str] = None
    median_max_gap_s: float = 0.5
    extrapolation: str = 'flag'
    extrapolation_margin: float = 0.10
    solver: str = 'nls'
    residual_limit: float = 0.15
    huber_threshold: float = 0.10
    max_iterations: int = 100
    min_geometry_ratio: float = 1e-3
    bounds_margin: float = 0.0
    path: Optional[str] = None
    version: str = ''
    unmeasured: tuple = ()  # IDs of anchors whose position is still TODO
    source: dict = field(default_factory=dict)

    def in_bounds(self, x, y):
        m = self.bounds_margin
        return (self.origin[0] - m <= x <= self.origin[0] + self.width + m
                and self.origin[1] - m <= y <= self.origin[1] + self.height + m)

    def display(self, value_m, digits=4):
        value = from_metres(value_m, self.display_units)
        return None if value is None else round(value, digits)


def parse_config(document, path=None):
    if not isinstance(document, dict):
        raise ValueError('arena config must be a mapping')
    for section in ('coordinate_system', 'processing', 'solver'):
        if not isinstance(document.get(section) or {}, dict):
            raise ValueError(f'{section} must be a mapping')
    cs = document.get('coordinate_system') or {}
    units = cs.get('units')
    if units not in UNIT_SCALE:
        raise ValueError('coordinate_system.units must be m, cm or mm')
    display = document.get('display_units', units)
    if display not in UNIT_SCALE:
        raise ValueError('display_units must be m, cm or mm')
    origin = cs.get('origin', [0, 0])
    if not isinstance(origin, (list, tuple)) or len(origin) != 2:
        raise ValueError('coordinate_system.origin must be [x, y]')
    origin = (_length(origin[0], units, 'origin x'), _length(origin[1], units, 'origin y'))
    width = _length(cs.get('width'), units, 'coordinate_system.width', positive=True)
    height = _length(cs.get('height'), units, 'coordinate_system.height', positive=True)
    tag_id, set_id = document.get('tag_id'), document.get('set_id')
    if type(tag_id) is not int or not 1 <= tag_id <= 8:
        raise ValueError('tag_id must be an integer 1-8')
    if set_id not in (1, 2):
        raise ValueError('set_id must be 1 or 2')
    set_anchors = range(4 * set_id - 3, 4 * set_id + 1)
    raw_anchors = document.get('anchors')
    if not isinstance(raw_anchors, dict) or not raw_anchors:
        raise ValueError('anchors must map anchor IDs to {x, y[, z, enabled]}')
    anchors, unmeasured = {}, []
    for key, spec in raw_anchors.items():
        try:
            anchor_id = int(key)
        except (TypeError, ValueError):
            raise ValueError(f'anchor ID {key!r} is not an integer') from None
        if anchor_id not in set_anchors:
            raise ValueError(f'anchor {anchor_id} is not part of set {set_id} ({list(set_anchors)})')
        if anchor_id in anchors or anchor_id in unmeasured:
            raise ValueError(f'duplicate anchor {anchor_id}')
        if not isinstance(spec, dict):
            raise ValueError(f'anchor {anchor_id} must be a mapping with x and y')
        unknown = sorted(str(k) for k in set(spec) - {'x', 'y', 'z', 'enabled'})
        if unknown:
            raise ValueError(f'anchor {anchor_id}: unknown field {", ".join(unknown)} '
                             '(use x, y, z, enabled; write decimals with a dot)')
        if any(is_todo(spec.get(axis)) for axis in 'xyz'):
            unmeasured.append(anchor_id)
            continue
        enabled = spec.get('enabled', True)
        if type(enabled) is not bool:
            raise ValueError(f'anchor {anchor_id}: enabled must be true or false')
        anchors[anchor_id] = Anchor(anchor_id, _length(spec.get('x'), units, f'anchor {anchor_id} x'),
                                    _length(spec.get('y'), units, f'anchor {anchor_id} y'),
                                    _length(spec.get('z', 0), units, f'anchor {anchor_id} z'), enabled)
    processing = document.get('processing') or {}
    solver = document.get('solver') or {}
    config = ArenaConfig(
        units=units, display_units=display, origin=origin, width=width, height=height,
        tag_id=tag_id, set_id=set_id,
        tag_z=_length(document.get('tag_z', 0), units, 'tag_z'), anchors=anchors,
        range_method=processing.get('range_method', 'raw'),
        calibration_profile=processing.get('calibration_profile'),
        median_max_gap_s=float(processing.get('median_max_gap_s', 0.5)),
        extrapolation=processing.get('extrapolation', 'flag'),
        solver=solver.get('name', 'nls'),
        path=str(path) if path else None, unmeasured=tuple(sorted(unmeasured)), source=document)
    if 'extrapolation_margin' in processing:
        config.extrapolation_margin = _length(processing['extrapolation_margin'], units, 'extrapolation_margin')
    for key in ('residual_limit', 'huber_threshold'):
        if key in solver:
            setattr(config, key, _length(solver[key], units, f'solver.{key}', positive=True))
    if 'bounds_margin' in document.get('coordinate_system', {}):
        config.bounds_margin = _length(cs['bounds_margin'], units, 'bounds_margin')
    if 'max_iterations' in solver:
        if type(solver['max_iterations']) is not int or not 1 <= solver['max_iterations'] <= 500:
            raise ValueError('solver.max_iterations must be an integer 1-500')
        config.max_iterations = solver['max_iterations']
    if 'min_geometry_ratio' in solver:
        if not _finite(solver['min_geometry_ratio']) or not 0 < solver['min_geometry_ratio'] < 1:
            raise ValueError('solver.min_geometry_ratio must be between 0 and 1')
        config.min_geometry_ratio = float(solver['min_geometry_ratio'])
    if config.solver not in SOLVERS:
        raise ValueError(f'solver.name must be one of {SOLVERS}')
    if not config.median_max_gap_s > 0:
        raise ValueError('processing.median_max_gap_s must be positive')
    config.version = hashlib.sha256(json.dumps(document, sort_keys=True, default=str).encode()).hexdigest()[:12]
    return config


def load_config(path):
    path = Path(path)
    text = path.read_text(encoding='utf-8')
    if path.suffix.lower() == '.json':
        document = json.loads(text)
    else:
        try:
            import yaml
        except ImportError as exc:  # pragma: no cover - depends on host packages
            raise ValueError('YAML config needs PyYAML (python3-yaml); or write the same structure as .json') from exc

        class Loader(yaml.SafeLoader):
            def construct_mapping(self, node, deep=False):  # plain YAML silently keeps the last duplicate
                keys = [self.construct_object(key, deep=True) for key, _ in node.value]
                for key in keys:
                    if keys.count(key) > 1:
                        raise ValueError(f'{path.name} line {node.start_mark.line + 1}: {key!r} is given twice')
                return super().construct_mapping(node, deep)
        try:
            document = yaml.load(text, Loader)
        except yaml.YAMLError as exc:
            raise ValueError(f'{path.name} is not valid YAML: {exc}') from None
    return parse_config(document, path)
