"""Shared MPU6500 calibration stage for every RAPTOR IMU algorithm (standard library + PyYAML; runs on Pi and PC).

    from calibration import load_profile, ImuCalibrator, RawImuSample, MountingTransform
    cal = ImuCalibrator(load_profile())              # profile B, validated default
    out = cal.process(RawImuSample(...))             # CalibratedImuSample; check out.ready before navigation use

See calibration/README.md for profiles, frames, timestamps and the startup procedure.
"""
from calibration.calibrator import CalibrationStatus, ImuCalibrator, READY_STATUSES  # noqa: F401
from calibration.errors import (CalibrationConfigError, CalibrationError, CalibrationNotReadyError,  # noqa: F401
                                DatasetLeakageError, ExperimentalProfileError, MountingError,
                                RawDataProtectionError, StartupCalibrationError, UnknownProfileError)
from calibration.frames import MountingTransform  # noqa: F401
from calibration.interface import CalibratedImuSample, RawImuSample, SampleQuality  # noqa: F401
from calibration.noise import NoiseModel  # noqa: F401
from calibration.profiles import CalibrationProfile, default_profile, load_profile, registry  # noqa: F401
from calibration.startup import StartupBiasEstimator, StartupResult  # noqa: F401

__version__ = "1.0.0"
