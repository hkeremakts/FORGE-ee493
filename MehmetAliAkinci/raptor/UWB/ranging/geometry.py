"""Slant and horizontal distance between a tag and an anchor antenna.

The firmware range, the calibration target and the position solvers all use the slant
(antenna-to-antenna) distance. Horizontal distance is needed only to compare with a tape
measure on the floor.
"""
import math


def slant_m(horizontal_cm, anchor_height_cm, tag_height_cm):
    """Reference slant range in metres from tape measurements in centimetres."""
    values = (horizontal_cm, anchor_height_cm, tag_height_cm)
    if not all(math.isfinite(value) and value >= 0 for value in values):
        raise ValueError('horizontal separation and antenna heights must be finite and >= 0 cm')
    return math.hypot(horizontal_cm, anchor_height_cm - tag_height_cm) / 100.0


def horizontal_m(slant, anchor_height_cm, tag_height_cm):
    """Horizontal distance in metres, or None when the slant is shorter than the height difference."""
    height = abs(anchor_height_cm - tag_height_cm) / 100.0
    return None if slant < height else math.sqrt(slant * slant - height * height)
