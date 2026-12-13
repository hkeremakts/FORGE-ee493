"""NHC-aided error-state INS (RESEARCH.md stage S3, PARTIAL - S3.1 core): S2 ZUPT/ZARU ESKF plus a non-holonomic
constraint update (body-frame lateral / vertical velocity of the constraint point approximately zero).

    from calibration import load_profile
    from algorithms.nhc_ins import NhcNavigationPipeline, load_config
    pipe = NhcNavigationPipeline(load_profile(), config=load_config(mode="nhc_zupt_zaru"))
    for raw in stream:                       # calibration.RawImuSample
        out = pipe.process(raw)              # None during the startup window, then NhcNavOutput per sample

Modes: nhc | nhc_zupt | nhc_zaru | nhc_zupt_zaru, and the S2 modes baseline | zupt | zaru | combined (NHC off).
Needs numpy. See HANDOFF.md for the implementation status and the remaining S3.2 work.
"""
from algorithms.nhc_ins.config import (DEFAULT_CONFIG, MODES, NHC_MODES, NhcConfig, NhcInsConfig,  # noqa: F401
                                       load_config)
from algorithms.nhc_ins.navigator import (NHC_COLUMNS, NHC_HEADER, NhcNavigationPipeline, NhcNavigator,  # noqa: F401
                                          NhcNavOutput, constant_covariance)

__version__ = "0.1.0"
