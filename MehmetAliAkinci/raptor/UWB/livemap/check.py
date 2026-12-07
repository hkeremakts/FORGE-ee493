"""Plain-language problems in an arena file, found before the map starts."""
from itertools import combinations
import math

from localization.coordinate_system import from_metres
from localization.geometry_analysis import anchor_geometry

SAME_PLACE_M = 0.10
WEAK_GEOMETRY = 0.02  # spread ratio; 0.02 means about 7 times longer than wide


def _names(ids):
    return ', '.join(f'A{i}' for i in ids)


def check_arena(config, mode='live'):
    """Return (errors, warnings). Errors stop the map; warnings stay on screen."""
    errors, warnings = [], []
    units = config.units

    def show(value_m):
        return f'{from_metres(value_m, units):g}'

    if mode == 'live' and config.source.get('synthetic_only'):
        errors.append('This file holds invented anchor positions for the demo. Use config/arena_live.yaml.')
    for anchor_id in range(4 * config.set_id - 3, 4 * config.set_id + 1):
        if anchor_id not in config.anchors and anchor_id not in config.unmeasured:
            errors.append(f'A{anchor_id} is missing under anchors. Add its x, y, z; or TODO if it is not measured yet.')
    active = [a for _, a in sorted(config.anchors.items()) if a.enabled]
    x0, y0 = config.origin
    x1, y1 = x0 + config.width, y0 + config.height
    for a in active:
        if not (x0 <= a.x <= x1 and y0 <= a.y <= y1):
            errors.append(f'A{a.anchor_id} at x = {show(a.x)}, y = {show(a.y)} {units} is outside the arena '
                          f'(x {show(x0)} to {show(x1)}, y {show(y0)} to {show(y1)}).')
    same = [(a, b) for a, b in combinations(active, 2) if math.hypot(a.x - b.x, a.y - b.y) < SAME_PLACE_M]
    for a, b in same:
        errors.append(f'A{a.anchor_id} and A{b.anchor_id} are at the same place '
                      f'(x = {show(a.x)}, y = {show(a.y)} {units}).')
    if config.unmeasured:
        warnings.append(f'{_names(config.unmeasured)}: position is still TODO in the arena file, so '
                        f'{"it is" if len(config.unmeasured) == 1 else "they are"} not used.')
    if len(active) < 3:
        warnings.append(f'A position needs 3 anchors, but only {len(active)} can be used. The map will show NO FIX.')
    elif not same:
        def spread(group):
            return anchor_geometry([(a.x, a.y, a.z) for a in group], config.min_geometry_ratio)
        whole = spread(active)
        if not whole['ok']:
            errors.append(f'{_names(a.anchor_id for a in active)} are almost on one straight line, so no position '
                          'can be calculated. Move one of them off the line.')
        elif whole['ratio'] < WEAK_GEOMETRY:
            warnings.append(f'{_names(a.anchor_id for a in active)} are close to one straight line. '
                            'Expect large errors across that line.')
        elif len(active) > 3:
            for left_out in active:
                if spread([a for a in active if a is not left_out])['ratio'] < WEAK_GEOMETRY:
                    warnings.append(f'Without A{left_out.anchor_id}, the other anchors are close to one straight line: '
                                    'expect large errors or NO FIX whenever it times out.')
    specs = {int(k): v for k, v in config.source['anchors'].items()}
    without = [a.anchor_id for a in active if 'z' not in specs[a.anchor_id]]
    if without and len(without) < len(active):
        warnings.append(f'{_names(without)}: height z is missing and counts as 0. The other anchors have one.')
    return errors, warnings
