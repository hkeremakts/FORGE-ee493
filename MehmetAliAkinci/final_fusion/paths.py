"""Where the reused code lives. Import this module before any UWB or IMU driver code.

The same relative layout is used on the Raspberry Pi (final_fusion.ps1 copies it):
    <root>/final_fusion/      this package
    <root>/raptor/UWB/        communication, localization, ranging, livemap, config
    <root>/Imu_locations/     imu_driver.py, i2c_lock.py (MPU6500 driver with register watchdog)
"""
from pathlib import Path
import sys

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parent
UWB = ROOT / 'raptor' / 'UWB'
IMU_DRIVER = ROOT / 'Imu_locations'
LIVE_ARENA = UWB / 'config' / 'arena_live.yaml'
DEMO_ARENA = UWB / 'config' / 'arena_demo.yaml'
PAGE = UWB / 'livemap' / 'index.html'
SESSIONS = PACKAGE / 'data' / 'sessions'

for folder in (UWB, IMU_DRIVER):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
