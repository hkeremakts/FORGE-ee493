"""Classical quaternion strapdown INS baseline (RESEARCH.md stage S1). Unaided: no ZUPT, ZARU, NHC or aiding.

    from calibration import load_profile
    from algorithms.baseline_ins import NavigationPipeline
    pipe = NavigationPipeline(load_profile())          # profile B, assumed identity mounting, configs/ins/baseline_ins.yaml
    for raw in stream:                                 # calibration.RawImuSample
        out = pipe.process(raw)                        # None during the startup window, then NavOutput per sample
    meta = pipe.metadata()                             # calibration + navigation metadata, store with every result

Navigation (mechanization, initialization, integrity handling) is pure Python and runs on the Raspberry Pi; the
15-state covariance propagation needs numpy and is optional. See algorithms/baseline_ins/README.md.
"""
from algorithms.baseline_ins.config import InsConfig, InsConfigError, load_config  # noqa: F401
from algorithms.baseline_ins.navigator import (CONVENTIONS, NavigationPipeline, StrapdownNavigator,  # noqa: F401
                                               load_default_mounting, load_mounting, numpy_available)
from algorithms.baseline_ins.state import (InsFlag, NavOutput, NavState, NavStatus, OUTPUT_HEADER,  # noqa: F401
                                           Step)

__version__ = "1.0.0"
