"""Common evaluation of IMU navigation algorithms (RESEARCH.md: the same metrics for every stage S1-S7).

    synthetic_suite   deterministic synthetic scenarios with known truth (pure Python; also used by the tests)
    metrics           error metrics against a stationary or synthetic reference (numpy)
    figures           evaluation plots (matplotlib)
    study             IMUSTATICV1 profile comparison, rotation-recording replays, report (numpy, PC only)
    benchmark         per-sample processing time of the navigation pipeline (pure Python)

Importing the package needs nothing beyond the standard library; numpy/matplotlib are imported by the modules that
need them. Ground truth is used only here, never inside a navigation algorithm.
"""
