"""Interface for future temperature-dependent compensation. No model is enabled or validated.

The thermal models of the 5 h recording (warm-up and steady-state regressions) did not beat a fresh standstill bias on
held-out data (LOG maa-2026-12-12-mpu6500-characterization), so every profile has temperature_compensation disabled.
A model class may be implemented here later; profiles.py refuses to enable any model in a validated or baseline
profile, and refuses unknown model names everywhere.
"""
from calibration.errors import CalibrationConfigError


class TemperatureModel:
    """Base class: additive offsets (sensor frame, SI) to subtract from the raw measurement at a die temperature."""
    name = "abstract"
    validated = False

    def gyro_offset_rad_s(self, temperature_c):
        raise NotImplementedError

    def accel_offset_m_s2(self, temperature_c):
        raise NotImplementedError

    def metadata(self):
        return {"model": self.name, "validated": self.validated}


class NoTemperatureCompensation(TemperatureModel):
    name = "none"
    validated = True   # "no correction" needs no validation

    def gyro_offset_rad_s(self, temperature_c):
        return (0.0, 0.0, 0.0)

    def accel_offset_m_s2(self, temperature_c):
        return (0.0, 0.0, 0.0)


class LinearTemperatureModel(TemperatureModel):
    """offset(T) = slope * (T - reference_c), per axis. Exists for EXPERIMENTAL profiles only; never validated."""
    name = "linear"
    validated = False

    def __init__(self, reference_c, gyro_slope_rad_s_per_c=(0.0, 0.0, 0.0), accel_slope_m_s2_per_c=(0.0, 0.0, 0.0)):
        self.reference_c = float(reference_c)
        self.gyro_slope = tuple(float(x) for x in gyro_slope_rad_s_per_c)
        self.accel_slope = tuple(float(x) for x in accel_slope_m_s2_per_c)
        if len(self.gyro_slope) != 3 or len(self.accel_slope) != 3:
            raise CalibrationConfigError("linear temperature model needs three slopes per sensor")

    def gyro_offset_rad_s(self, temperature_c):
        d = temperature_c - self.reference_c
        return tuple(s * d for s in self.gyro_slope)

    def accel_offset_m_s2(self, temperature_c):
        d = temperature_c - self.reference_c
        return tuple(s * d for s in self.accel_slope)

    def metadata(self):
        return {"model": self.name, "validated": False, "reference_c": self.reference_c,
                "gyro_slope_rad_s_per_c": list(self.gyro_slope), "accel_slope_m_s2_per_c": list(self.accel_slope)}


MODELS = {"none": NoTemperatureCompensation, "linear": LinearTemperatureModel}


def build(config, profile_status):
    """Temperature model of a profile's temperature_compensation section."""
    config = config or {"enabled": False, "model": "none"}
    if not isinstance(config, dict):
        raise CalibrationConfigError("temperature_compensation must be a mapping")
    enabled = config.get("enabled", False)
    if enabled not in (True, False):
        raise CalibrationConfigError("temperature_compensation.enabled must be true or false")
    model = config.get("model", "none")
    if model not in MODELS:
        raise CalibrationConfigError(f"unknown temperature model {model!r} (known: {sorted(MODELS)})")
    if not enabled:
        if model != "none":
            raise CalibrationConfigError("temperature_compensation: a model is named but enabled is false")
        return NoTemperatureCompensation()
    if profile_status != "experimental":
        raise CalibrationConfigError(
            f"temperature compensation cannot be enabled in a {profile_status} profile: no temperature model has been "
            "validated (it may only be tried in an experimental profile)")
    if model == "none":
        raise CalibrationConfigError("temperature_compensation enabled without a model")
    parameters = config.get("parameters") or {}
    try:
        return MODELS[model](**parameters)
    except TypeError as error:
        raise CalibrationConfigError(f"temperature model {model}: {error}") from None
