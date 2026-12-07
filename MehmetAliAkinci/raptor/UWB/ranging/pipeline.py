"""Select and compose range algorithms by name.

Method names (``--range`` on the CLI, ``processing.range_method`` in the arena config):

==================  =========================================================
raw                 firmware range, mm -> m only (default)
median              causal 3-sample median per pair, no calibration
offset              constant per-pair offset from the calibration profile
affine              per-pair affine model from the calibration profile
offset+median       offset, then median
affine+median       affine, then median
calibrated          each link's own selected model from a link profile
calibrated+median   calibrated, then median
==================  =========================================================

Calibration runs before the median. For a fixed offset or a positive-scale affine model the
order does not change the result (median commutes with increasing maps); it matters only
when a profile changes inside the 3-sample window, which the live path never does.
"""
from .affine import AffineCalibration
from .base import RangeMeasurement, measurements_from_packet
from .median import MedianFilter
from .offset import OffsetCalibration
from .per_link import LinkCalibration
from .raw import RawStage

FITTED_METHODS = ('raw', 'median', 'offset', 'affine', 'offset+median', 'affine+median')
METHODS = FITTED_METHODS + ('calibrated', 'calibrated+median')  # these two need a link profile
CALIBRATED = {'offset': OffsetCalibration, 'affine': AffineCalibration, 'calibrated': LinkCalibration}


def needs_profile(method):
    return method.split('+')[0] in CALIBRATED


def needs_link_profile(method):
    return method.split('+')[0] == 'calibrated'


def check_profile(method, profile):
    """Reject a pair profile where the method needs a per-link selection."""
    if needs_link_profile(method) and not getattr(profile, 'per_link', False):
        raise ValueError(f'range method {method!r} needs a link profile such as '
                         'config/calibration/profiles/deployment.yaml; '
                         f'got {profile.profile_id if profile else None!r}')
    return profile


class RangePipeline:
    def __init__(self, method, stages):
        self.method = method
        self.stages = stages

    def reset(self):
        for stage in self.stages:
            stage.reset()

    def process(self, measurements):
        for measurement in measurements:
            for stage in self.stages:
                stage.process(measurement)
        return measurements

    def process_packet(self, packet):
        return self.process(measurements_from_packet(packet))

    def process_value(self, raw_mm, set_id, tag_id, anchor_id):
        """One firmware range in mm, outside any packet, through the same stages."""
        return self.process([RangeMeasurement(tag_id, anchor_id, 0, 0, None, 'OK', raw_mm, set_id=set_id)])[0]

    def describe(self):
        return {'method': self.method, 'stages': [stage.describe() for stage in self.stages]}

    @property
    def profile(self):
        for stage in self.stages:
            if hasattr(stage, 'profile'):
                return stage.profile
        return None


def build_pipeline(method='raw', profile=None, median_max_gap_s=0.5, extrapolation='flag',
                   extrapolation_margin_m=0.10):
    if method not in METHODS:
        raise ValueError(f'unknown range method {method!r}; choose one of {", ".join(METHODS)}')
    stages = [RawStage()]
    for part in method.split('+'):
        if part in CALIBRATED:
            stages.append(CALIBRATED[part](profile, extrapolation, extrapolation_margin_m))
        elif part == 'median':
            stages.append(MedianFilter(3, median_max_gap_s))
    return RangePipeline(method, stages)
