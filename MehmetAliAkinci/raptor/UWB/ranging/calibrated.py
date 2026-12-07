"""Shared behaviour of the profile-based calibration stages (offset and affine).

- Invalid firmware results stay invalid; only ``value_m`` of valid results is changed.
- A pair without a usable model passes through unchanged with ``calibration = "none"``
  and the ``uncalibrated`` flag: an uncalibrated anchor stays usable.
- ``calibration_status`` says what happened to a result: ``applied``; ``raw_selected`` (the
  link's model keeps raw); ``raw_no_model``, ``raw_model_disabled`` and
  ``raw_outside_supported_range`` (raw value passed through); ``rejected_nonpositive`` (the
  correction gave an impossible distance, value withheld); ``unavailable`` (no firmware range).
- A result can be corrected only once: a second calibration stage raises an error.
- The fitted reference interval of the pair is checked against the corrected value. Outside
  ``[low - margin, high + margin]`` the result is flagged ``extrapolated``. Policy ``flag``
  (default) still applies the model; policy ``raw`` passes the uncorrected value instead.
"""
import math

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
        if measurement.calibration_status is not None:
            raise ValueError(f'{measurement.link}: range was already processed by a calibration stage')
        if not measurement.valid:
            measurement.calibration_status = 'unavailable'
            return measurement
        link = measurement.tag_id, measurement.anchor_id, measurement.set_id
        model = self.profile.model(self.kind, *link)
        if model is None:
            disabled = not (self.profile.entry(*link) or {}).get('enabled', True)
            measurement.calibration_status = 'raw_model_disabled' if disabled else 'raw_no_model'
            measurement.calibration = 'none'
            measurement.flag('uncalibrated')
            return measurement
        corrected = self.correct(model, measurement.value_m)
        source = model['model_id'] or self.profile.profile_id
        label = f"{model['kind']} T{measurement.tag_id}-A{measurement.anchor_id} {source}"
        interval = model.get('interval_m')
        if interval and not (interval[0] - self.margin_m <= corrected <= interval[1] + self.margin_m):
            measurement.flag('extrapolated')
            if self.extrapolation == 'raw':
                measurement.calibration = label + ' (skipped: outside fitted interval)'
                measurement.calibration_status = 'raw_outside_supported_range'
                return measurement
        measurement.calibration, measurement.model_id = label, source
        if not math.isfinite(corrected) or corrected <= 0:
            measurement.calibration_status = 'rejected_nonpositive'
            measurement.flag('calibration_nonpositive')
            measurement.value_m = None
            return measurement
        measurement.calibration_status = 'raw_selected' if model['kind'] == 'raw' else 'applied'
        measurement.value_m = corrected
        return measurement

    def describe(self):
        return {'name': self.name, 'profile_id': self.profile.profile_id,
                'extrapolation': self.extrapolation, 'margin_m': self.margin_m}
