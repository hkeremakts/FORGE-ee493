"""Shared behaviour of the profile-based calibration stages (offset and affine).

- Invalid firmware results stay invalid; only ``value_m`` of valid results is changed.
- A pair without a usable model passes through unchanged with ``calibration = "none"``
  and the ``uncalibrated`` flag: an uncalibrated anchor stays usable.
- The fitted reference interval of the pair is checked against the corrected value. Outside
  ``[low - margin, high + margin]`` the result is flagged ``extrapolated``. Policy ``flag``
  (default) still applies the model; policy ``raw`` passes the uncorrected value instead.
"""
from .base import RangeStage

EXTRAPOLATION_POLICIES = ('flag', 'raw')


class CalibrationStage(RangeStage):
    kind = None  # 'offset' or 'affine'

    def __init__(self, profile, extrapolation='flag', margin_m=0.10):
        if profile is None:
            raise ValueError(f'range method {self.kind!r} needs a calibration profile '
                             '(use --profile, calibration_profile in the config, or --range raw)')
        if extrapolation not in EXTRAPOLATION_POLICIES:
            raise ValueError(f'extrapolation policy must be one of {EXTRAPOLATION_POLICIES}')
        if margin_m < 0:
            raise ValueError('extrapolation margin must be non-negative')
        self.profile = profile
        self.extrapolation = extrapolation
        self.margin_m = margin_m
        self.name = self.kind

    def correct(self, model, raw_m):  # pragma: no cover - interface
        raise NotImplementedError

    def process(self, measurement):
        if not measurement.valid:
            return measurement
        model = self.profile.model(self.kind, measurement.tag_id, measurement.anchor_id)
        if model is None:
            measurement.calibration = 'none'
            measurement.flag('uncalibrated')
            return measurement
        corrected = self.correct(model, measurement.value_m)
        label = f'{self.kind} T{measurement.tag_id}-A{measurement.anchor_id} {self.profile.profile_id}'
        interval = model.get('interval_m')
        if interval and not (interval[0] - self.margin_m <= corrected <= interval[1] + self.margin_m):
            measurement.flag('extrapolated')
            if self.extrapolation == 'raw':
                measurement.calibration = label + ' (skipped: outside fitted interval)'
                return measurement
        measurement.value_m = corrected
        measurement.calibration = label
        return measurement

    def describe(self):
        return {'name': self.name, 'profile_id': self.profile.profile_id,
                'extrapolation': self.extrapolation, 'margin_m': self.margin_m}
