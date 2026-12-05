"""Affine calibration per tag-anchor pair.

Model fitted on line-of-sight training runs: raw = scale * reference + offset_m.
Applied as corrected = (raw - offset_m) / scale. Fits with fewer than two distinct
reference distances, non-finite values or an implausible scale are rejected at fit time
(:func:`ranging.fitting.fit_affine`) and stored with a non-"ok" status, so they are never
applied. Results outside the fitted distance interval are flagged ``extrapolated``.
"""
from .calibrated import CalibrationStage


class AffineCalibration(CalibrationStage):
    kind = 'affine'

    def correct(self, model, raw_m):
        return (raw_m - model['offset_m']) / model['scale']
