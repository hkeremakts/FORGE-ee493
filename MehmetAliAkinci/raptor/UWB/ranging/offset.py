"""Constant-offset calibration per tag-anchor pair: corrected = raw - bias_m.

``bias_m`` is fitted by :func:`ranging.fitting.fit_offset` from identified line-of-sight
training runs only (unweighted mean of the per-run mean errors).
"""
from .calibrated import CalibrationStage


class OffsetCalibration(CalibrationStage):
    kind = 'offset'

    def correct(self, model, raw_m):
        return raw_m - model['bias_m']
