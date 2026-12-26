"""Offline IMU-only localization research: dataset audit, replay benchmark, synthetic suite, optimisation.

Run from MehmetAliAkinci: ``python -m fusion.imu_research --help``. Nothing here runs on the Pi or changes live
defaults. Truth (synthetic) and UWB (real recordings) are evaluation-only inputs; the estimators under test only see
IMU events (checked by tests/test_imu_research.py).
"""
