"""RAPTOR Ground Station: start the app.

    python raptor_gs.py                        # normal start
    python raptor_gs.py --video-url URL        # test: take the video from URL instead of the Pi stream
    RAPTOR.exe --selftest                      # check the bundle (YOLO, recorder, SSH library); result in the log
"""
import argparse
import os
import sys
import time
import traceback


def selftest():
    """Check that the packaged app has everything it needs. Prints PASS/FAIL lines, returns the exit code."""
    from gs import resource_path
    from gs.config import APP_DIR
    os.makedirs(APP_DIR, exist_ok=True)
    ok = True

    def report(name, passed, detail=""):
        nonlocal ok
        ok &= bool(passed)
        print("%s %s %s" % ("PASS" if passed else "FAIL", name, detail), flush=True)

    for name in ("pi_bridge.py", "start_stream.sh", "wifi_helper.py"):
        report("bundled " + name, os.path.exists(resource_path("pi", name)))
    try:
        import paramiko
        report("paramiko", True, paramiko.__version__)
    except Exception as e:  # noqa: BLE001
        report("paramiko", False, e)
    try:
        import cv2
        import numpy as np
        from gs.video import Recorder
        path = os.path.join(APP_DIR, "selftest.mp4")
        rec = Recorder(path, (640, 480))
        t0 = time.monotonic()
        while time.monotonic() - t0 < 0.5:
            rec.write(np.zeros((480, 640, 3), np.uint8))
            time.sleep(0.03)
        code, err = rec.close()
        report("recorder (ffmpeg H.264)", code == 0 and os.path.getsize(path) > 0, err)
        os.remove(path)
    except Exception as e:  # noqa: BLE001
        report("recorder (ffmpeg H.264)", False, e)
    try:
        import torch
        from ultralytics.utils import ASSETS
        from gs.yolo_engine import YoloEngine, default_weights
        report("weights", os.path.exists(default_weights()), default_weights())
        report("torch", True, "%s, CUDA available: %s" % (torch.__version__, torch.cuda.is_available()))
        eng = YoloEngine(default_weights(), "auto", 0.4, "botsort.yaml")
        img = cv2.imread(str(ASSETS / "bus.jpg"))
        _, n, ms, dets = eng.process(img)
        report("YOLO + tracker on bus.jpg", any(d[0] == "person" for d in dets),
               "%s, %d objects, %.0f ms: %s" % (eng.device_name, n, ms, sorted({d[0] for d in dets})))
    except Exception as e:  # noqa: BLE001
        report("YOLO", False, "%s: %s" % (type(e).__name__, e))
    # Position tab: Mehmet Ali's fusion code, the English table, his demo page server, the browser engine
    try:
        import glob
        import tempfile
        import urllib.request
        from gs.position import host, i18n
        host.load()
        report("position: Mehmet Ali's fusion code", True, host.mehmet_root())
        script = i18n.page_script()
        report("position: English table", len(i18n.pairs()) > 400 and "__PAIRS__" not in script,
               "%d phrases" % len(i18n.pairs()))
        report("position: arena file", os.path.exists(host.arena_file()), host.arena_file())
        srv = host.PageServer("demo")
        url = srv.start_local(os.path.join(tempfile.gettempdir(), "raptor_selftest_sessions"))
        page = urllib.request.urlopen(url, timeout=10).read().decode("utf-8", "replace")
        srv.stop()
        report("position: demo page served", "<canvas" in page and i18n.translate("Haritaya sığdır") == "Fit map", url)
        import PySide6.QtWebEngineWidgets  # noqa: F401
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        proc = glob.glob(os.path.join(base, "**", "QtWebEngineProcess.exe"), recursive=True)
        if not proc:
            import PySide6
            proc = glob.glob(os.path.join(os.path.dirname(PySide6.__file__), "**", "QtWebEngineProcess.exe"),
                             recursive=True)
        report("position: browser engine (QtWebEngine)", bool(proc), proc[0] if proc else "QtWebEngineProcess.exe missing")
    except Exception as e:  # noqa: BLE001
        report("position", False, "%s: %s" % (type(e).__name__, e))
    print("SELFTEST %s" % ("PASSED" if ok else "FAILED"), flush=True)
    return 0 if ok else 1


def _setup_output():
    """The windowed exe has no console: send print/tracebacks to %APPDATA%\\RAPTOR\\last_session.log."""
    from gs.config import APP_DIR
    if sys.stdout is None or sys.stderr is None or getattr(sys, "frozen", False):
        os.makedirs(APP_DIR, exist_ok=True)
        f = open(os.path.join(APP_DIR, "last_session.log"), "w", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = f


def main():
    ap = argparse.ArgumentParser(description="RAPTOR Ground Station")
    ap.add_argument("--video-url", help="take the video from this URL (testing without the Pi camera)")
    ap.add_argument("--selftest", action="store_true", help="check the bundle and exit (result in the log file)")
    args, _ = ap.parse_known_args()

    _setup_output()
    if args.selftest:
        sys.exit(selftest())
    from PySide6.QtCore import QCoreApplication, Qt
    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)      # needed by the Position tab's web view
    try:
        import PySide6.QtWebEngineWidgets  # noqa: F401  (must be loaded before the QApplication exists)
    except ImportError:
        pass                                                        # Position tab then shows why it cannot start
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QApplication, QMessageBox

    from gs import APP_NAME
    from gs.config import APP_DIR, Settings
    from gs.ui.common import init_gui_bridge
    from gs.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    pal = QPalette()
    for role, color in ((QPalette.Window, "#23262c"), (QPalette.WindowText, "#e0e0e0"), (QPalette.Base, "#1b1d22"),
                        (QPalette.AlternateBase, "#2a2d34"), (QPalette.Text, "#e0e0e0"), (QPalette.Button, "#30343c"),
                        (QPalette.ButtonText, "#e0e0e0"), (QPalette.Highlight, "#2f6fb5"),
                        (QPalette.HighlightedText, "#ffffff"), (QPalette.ToolTipBase, "#30343c"),
                        (QPalette.ToolTipText, "#e0e0e0"), (QPalette.PlaceholderText, "#8a8a8a")):
        pal.setColor(role, QColor(color))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#777777"))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor("#777777"))
    app.setPalette(pal)
    init_gui_bridge()

    def excepthook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        print(text, flush=True)
        try:
            QMessageBox.critical(None, APP_NAME, "Unexpected error (the app keeps running):\n\n%s\n\nDetails are in %s"
                                 % (exc, os.path.join(APP_DIR, "last_session.log")))
        except Exception:
            pass
    sys.excepthook = excepthook

    win = MainWindow(Settings.load(), video_url=args.video_url)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
