# PyInstaller spec for the RAPTOR Ground Station (one folder: RAPTOR\RAPTOR.exe + libraries).
# Build with packaging\build_exe.ps1, which sets RAPTOR_WEIGHTS to Kerem's model file.
import ast
import glob
import os
import sys

import torchvision
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

GS = os.path.dirname(os.path.abspath(SPECPATH))     # SPECPATH = folder of this file (packaging\)
REPO = os.path.dirname(os.path.dirname(GS))
WEIGHTS = os.environ["RAPTOR_WEIGHTS"]

datas = [
    (os.path.join(GS, "pi", "pi_bridge.py"), "pi"),
    (os.path.join(GS, "pi", "start_stream.sh"), "pi"),
    (os.path.join(GS, "pi", "wifi_helper.py"), "pi"),
    (os.path.join(GS, "gs", "position", "translate.js"), os.path.join("gs", "position")),
    (os.path.join(GS, "gs", "position", "translations_en.json"), os.path.join("gs", "position")),
    (WEIGHTS, "weights"),
]
datas += collect_data_files("ultralytics")          # model/tracker yaml files, sample images (self-test)
datas += collect_data_files("imageio_ffmpeg")       # ffmpeg.exe for MP4 recording

# torchvision >= 0.29 loads its operators (nms, ...) from _C_stable.pyd with torch.ops.load_library, found by file
# name in the torchvision folder. PyInstaller's hook still looks for the old "torchvision._C" module and misses it
# ("operator torchvision::nms does not exist" at runtime), so ship the .pyd files and their DLLs explicitly.
TV = os.path.dirname(torchvision.__file__)
binaries = [(p, "torchvision") for p in glob.glob(os.path.join(TV, "*.pyd")) + glob.glob(os.path.join(TV, "*.dll"))]

hiddenimports = ["lap", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineCore"]
# model classes are found by unpickling the .pt file, which static analysis cannot see
for pkg in ("ultralytics.nn", "ultralytics.trackers", "ultralytics.engine", "ultralytics.models.yolo",
            "ultralytics.utils", "ultralytics.data", "ultralytics.cfg"):
    hiddenimports += collect_submodules(pkg)

# --- Position tab: Mehmet Ali's fusion code, shipped as plain source files (not compiled into the archive), because
# his station copies these files to the Pi and finds its folders relative to fusion/paths.py.
MEHMET = os.path.join(REPO, "MehmetAliAkinci")
MEHMET_PARTS = ["fusion", "imu_odometry", os.path.join("raptor", "UWB", "communication"),
                os.path.join("raptor", "UWB", "localization"), os.path.join("raptor", "UWB", "ranging"),
                os.path.join("raptor", "UWB", "livemap"), os.path.join("raptor", "UWB", "config"),
                os.path.join("raptor", "UWB", "uwb_cli.py")]
SKIP_DIRS = {"__pycache__", "tests", "data", "eski", ".pytest_cache"}
mehmet_py = []
for part in MEHMET_PARTS:
    src = os.path.join(MEHMET, part)
    if os.path.isfile(src):
        datas.append((src, os.path.dirname(os.path.join("MehmetAliAkinci", part))))
        mehmet_py.append(src)
        continue
    for folder, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        rel = os.path.relpath(folder, MEHMET)
        for f in files:
            if f.endswith((".pyc", ".tmp", ".csv", ".jsonl", ".bin", ".log")):
                continue
            datas.append((os.path.join(folder, f), os.path.join("MehmetAliAkinci", rel)))
            if f.endswith(".py"):
                mehmet_py.append(os.path.join(folder, f))
# The standard-library modules his code imports must be in the exe too (static analysis does not see his files).
for path in mehmet_py:
    try:
        tree = ast.parse(open(path, encoding="utf-8").read())
    except (SyntaxError, UnicodeDecodeError):
        continue
    for node in ast.walk(tree):
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) and node.module and not node.level else []
        for name in names:
            if name.split(".")[0] in sys.stdlib_module_names or name.split(".")[0] in ("yaml", "numpy"):
                hiddenimports.append(name)
hiddenimports = sorted(set(hiddenimports) - {"tkinter", "msvcrt", "fcntl", "termios"}) + ["msvcrt"]

excludes = ["tkinter", "IPython", "jupyter", "notebook", "pytest", "tensorboard",
            "PySide6.QtQuick3D", "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtCharts",
            "PySide6.QtDataVisualization", "PySide6.QtGraphs", "PySide6.QtPdfWidgets", "PySide6.QtBluetooth",
            "PySide6.QtLocation", "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtDesigner"]

a = Analysis([os.path.join(GS, "raptor_gs.py")], pathex=[GS], binaries=binaries, datas=datas,
             hiddenimports=hiddenimports, excludes=excludes, noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="RAPTOR", console=False, upx=False,
          version=None, icon=None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="RAPTOR")
