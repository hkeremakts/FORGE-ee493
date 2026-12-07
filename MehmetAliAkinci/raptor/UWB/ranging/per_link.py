"""Per-link calibration: each set-tag-anchor link uses the model selected for it.

The formulas are those of the offset and affine stages; only the choice is per link. Links
are listed in a link profile (:mod:`ranging.link_models`), so calibrating another anchor means
adding an entry there.
"""
from .affine import AffineCalibration
from .calibrated import CalibrationStage
from .offset import OffsetCalibration

FORMULAS = {'raw': lambda stage, model, raw_m: raw_m,
            'offset': OffsetCalibration.correct, 'affine': AffineCalibration.correct}


class LinkCalibration(CalibrationStage):
    kind = 'calibrated'

    def correct(self, model, raw_m):
        return FORMULAS[model['kind']](self, model, raw_m)

    def describe(self):
        return dict(super().describe(), links=self.profile.summary()['pairs'])
