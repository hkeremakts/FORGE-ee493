"""The setup form of the page: arena limits, tag height and anchor positions <-> the arena file.

Values are in the units of the arena file. Other settings of the file are kept.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile

from localization.coordinate_system import from_metres, load_config
from .check import check_arena


def anchor_ids(config):
    return range(4 * config.set_id - 3, 4 * config.set_id + 1)


def form_values(config):
    def show(value_m):
        return round(from_metres(value_m, config.units), 4)

    anchors = {}
    for i in anchor_ids(config):
        a = config.anchors.get(i)
        anchors[str(i)] = None if a is None else {'x': show(a.x), 'y': show(a.y), 'z': show(a.z)}
    return {'units': config.units, 'x_min': show(config.origin[0]), 'x_max': show(config.origin[0] + config.width),
            'y_min': show(config.origin[1]), 'y_max': show(config.origin[1] + config.height),
            'tag_z': show(config.tag_z), 'anchors': anchors}


def _number(value, name):
    if type(value) not in (int, float) or not math.isfinite(value) or abs(value) > 1e6:
        raise ValueError(f'{name} must be a number')
    return f'{round(float(value), 4):.10g}'


def render(config, form):
    """The text of an arena file with the values of the form. An anchor left empty becomes TODO."""
    if not isinstance(form, dict) or not isinstance(form.get('anchors'), dict):
        raise ValueError('the form is incomplete')
    x_min, x_max, y_min, y_max = (_number(form.get(k), k.replace('_', ' ')) for k in ('x_min', 'x_max', 'y_min', 'y_max'))
    if float(x_max) <= float(x_min) or float(y_max) <= float(y_min):
        raise ValueError('each "to" value must be larger than its "from" value')
    source = config.source
    system = dict(source['coordinate_system'], origin=None,
                  width=float(x_max) - float(x_min), height=float(y_max) - float(y_min))
    system.pop('origin')
    lines = ['# Arena of the live map. Lengths are in coordinate_system.units. Saved from the map page.',
             '# x, y: position of the antenna from the (0, 0) point. z: its height above the floor.',
             '', 'coordinate_system:', f'  origin: [{x_min}, {y_min}]    # smallest x, smallest y']
    for key, value in system.items():
        text = _number(value, key) if type(value) in (int, float) else json.dumps(value)
        lines.append(f'  {key}: {text}')
    lines += ['', f'tag_id: {config.tag_id}', f'set_id: {config.set_id}',
              f"tag_z: {_number(form.get('tag_z'), 'tag height')}", '', 'anchors:']
    old = {int(k): v for k, v in source['anchors'].items()}
    for i in anchor_ids(config):
        entry = form['anchors'].get(str(i)) or {}
        values = [entry.get(axis) for axis in 'xyz']
        extra = ', enabled: false' if old.get(i, {}).get('enabled') is False else ''
        if all(v is None for v in values):
            lines.append(f'  {i}: {{x: TODO, y: TODO, z: TODO{extra}}}')
            continue
        x, y, z = (_number(v, f'A{i} {axis} (fill x, y and z, or leave all three empty)')
                   for v, axis in zip(values, 'xyz'))
        lines.append(f'  {i}: {{x: {x}, y: {y}, z: {z}{extra}}}')
    for key, value in source.items():
        if key not in ('coordinate_system', 'tag_id', 'set_id', 'tag_z', 'anchors'):
            lines += ['', f'{key}: {json.dumps(value)}']
    return '\n'.join(lines) + '\n'


def build(config, form, mode):
    """(text, new config, warnings). Raises ValueError, with every problem, if it cannot be used."""
    text = render(config, form)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'arena.yaml'
        path.write_text(text, encoding='utf-8', newline='\n')
        new = load_config(path)
    errors, warnings = check_arena(new, mode)
    if errors:
        raise ValueError('\n'.join(errors))
    new.path = config.path
    return text, new, warnings


def marker_of(path):
    """Present while the file holds changes from the page that live_map.ps1 has not fetched yet."""
    return Path(str(path) + '.page')


def save(path, text):
    path = Path(path)
    if path.suffix.lower() == '.json':
        raise ValueError('the page can only save a YAML arena file')
    marker = marker_of(path)
    if not marker.exists():  # the hash of the version that came from the PC
        marker.write_text(hashlib.sha256(path.read_bytes()).hexdigest() + '\n', encoding='ascii')
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(text, encoding='utf-8', newline='\n')
    os.replace(temporary, path)
