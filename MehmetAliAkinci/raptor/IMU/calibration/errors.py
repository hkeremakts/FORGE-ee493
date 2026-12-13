"""Exceptions of the calibration package. All derive from CalibrationError."""


class CalibrationError(Exception):
    """Base class of every calibration error."""


class CalibrationConfigError(CalibrationError):
    """A profile, mounting or noise configuration is malformed or violates a rule."""


class UnknownProfileError(CalibrationConfigError):
    """No profile with the requested id exists."""


class ExperimentalProfileError(CalibrationConfigError):
    """An experimental profile was requested without the explicit opt-in."""


class MountingError(CalibrationConfigError):
    """A mounting rotation is not a proper rotation (orthonormal, det +1) or a quaternion is not unit norm."""


class CalibrationNotReadyError(CalibrationError):
    """A calibrated sample was required, but the session calibration (startup bias) is not available."""


class StartupCalibrationError(CalibrationError):
    """The startup bias estimation was used in a way its state does not allow."""


class TimestampError(CalibrationError):
    """A timestamp is invalid where the caller asked for strict handling."""


class RawDataProtectionError(CalibrationError):
    """An operation would write into, or has changed, a raw recording folder."""


class DatasetLeakageError(CalibrationError):
    """A recording was used in a role (fit / validation) that its registry entry does not allow."""
