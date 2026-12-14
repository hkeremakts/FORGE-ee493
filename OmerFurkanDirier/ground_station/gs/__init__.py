"""RAPTOR ground station (Windows app): Pi connection, drive, camera + YOLO, Pi Wi-Fi."""
import os
import sys

APP_NAME = "RAPTOR Ground Station"
APP_VERSION = "0.4.0"


def resource_path(*parts):
    """Path of a file shipped with the app: inside the PyInstaller bundle, or next to the source code."""
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)
