"""Hybrid IMU-only error-state INS (RESEARCH.md stage S6): the S3 NHC/ZUPT/ZARU ESKF with independently gated
constraints, a covariance-aware ZUPT stop-consistency guard, and optional bounded learned components (S5 NHC
covariance scale, S4 zero-velocity veto) with deterministic fallbacks. Interface for the later UWB/VIO fusion:
HybridNavigationPipeline.fusion_state(out) -> FusionState (interface.py).

    from calibration import load_profile
    from algorithms.hybrid_ins import HybridNavigationPipeline, load_config
    pipe = HybridNavigationPipeline(load_profile(), config=load_config())
    for raw in stream:                       # calibration.RawImuSample
        out = pipe.process(raw)              # None during the startup window, then HybridNavOutput per sample
        if out is not None:
            state = pipe.fusion_state(out)   # p, v, q, biases, 15x15 P, validity, constraint status, timestamps

Needs numpy (and PyYAML for the configuration). See README.md and HANDOFF.md.
"""
from algorithms.hybrid_ins.config import DEFAULT_CONFIG, HybridInsConfig, load_config, s3_mode  # noqa: F401
from algorithms.hybrid_ins.interface import STATE_ORDER, FusionState, fusion_state  # noqa: F401
from algorithms.hybrid_ins.navigator import (HYBRID_COLUMNS, HYBRID_HEADER, HybridNavigationPipeline,  # noqa: F401
                                             HybridNavigator, HybridNavOutput)

__version__ = "0.1.0"
