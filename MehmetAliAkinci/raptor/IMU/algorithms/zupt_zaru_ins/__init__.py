"""ZUPT/ZARU error-state INS (RESEARCH.md stage S2): S1 strapdown propagation + causal stationary detector + Kalman
zero-velocity and zero-angular-rate updates on the 15-state error covariance.

    from calibration import load_profile
    from algorithms.zupt_zaru_ins import AidedNavigationPipeline, load_config
    pipe = AidedNavigationPipeline(load_profile(), config=load_config(mode="combined"))
    for raw in stream:                       # calibration.RawImuSample
        out = pipe.process(raw)              # None during the startup window, then AidedNavOutput per sample

The detector is pure Python; the measurement updates need numpy (as the S1 covariance does). See README.md.
"""
from algorithms.zupt_zaru_ins.config import (AidedConfig, DEFAULT_CONFIG, MODES, load_config)  # noqa: F401
from algorithms.zupt_zaru_ins.detector import StationaryDetector  # noqa: F401
from algorithms.zupt_zaru_ins.navigator import (AIDED_HEADER, AidedNavigationPipeline, AidedNavigator,  # noqa: F401
                                                AidedNavOutput)

__version__ = "1.0.0"
