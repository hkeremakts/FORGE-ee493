"""RINS-W (RESEARCH.md stage S4, PARTIAL - S4.1 integration): the upstream RINS-W invariant EKF and zero-velocity
network (github.com/mbrossar/RINS-W, MIT, vendored in upstream/) on the RAPTOR calibrated MPU6500 stream.

    from calibration import load_profile
    from algorithms.rins_w import RinsWPipeline, load_config
    pipe = RinsWPipeline(load_profile(), config=load_config())
    for raw in stream:                      # calibration.RawImuSample, 100 Hz
        out = pipe.process(raw)             # None during calibration/alignment, then RinsWOutput per sample

Needs torch (CPU). Without a RAPTOR-trained network the zero-velocity decisions come from the LABELLED heuristic
fallback (the S2 detector); outputs and metadata say so. See README.md, PROVENANCE.md and HANDOFF.md.
"""
from algorithms.rins_w.config import DEFAULT_CONFIG, RinsWConfig, load_config  # noqa: F401
from algorithms.rins_w.navigator import HEADER, RINS_W_VERSION, RinsWOutput, RinsWPipeline, Status  # noqa: F401

__version__ = RINS_W_VERSION
