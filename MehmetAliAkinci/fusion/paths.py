"""Where the reused code lives, relative to this package. Import this module before the UWB or IMU code.

The same relative layout is kept on the Raspberry Pi (fusion_live.ps1 copies it), so the paths hold there too:
    <root>/fusion/              this package
    <root>/imu_odometry/        odometry.py, recording.py, live.py (MPU driver)
    <root>/raptor/UWB/          communication, localization, ranging, livemap, config
"""
from pathlib import Path
import sys

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parent
UWB = ROOT / 'raptor' / 'UWB'
IMU = ROOT / 'imu_odometry'
DATA = PACKAGE / 'data'
SESSIONS = DATA / 'sessions'
LIVE_ARENA = UWB / 'config' / 'arena_live.yaml'
DEMO_ARENA = PACKAGE / 'config' / 'arena_demo_corners.yaml'
WEB = PACKAGE / 'web'

for folder in (IMU, UWB):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
