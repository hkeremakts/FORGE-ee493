"""Helpers shared by the windows: run work in a background thread, call back into the GUI thread, status dots."""
import threading
import traceback

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QLabel

COLORS = {"off": "#777777", "ok": "#3ec46d", "wait": "#e8b93c", "bad": "#ef5350"}


class _Invoker(QObject):
    call = Signal(object)

    def __init__(self):
        super().__init__()
        self.call.connect(self._run, Qt.QueuedConnection)

    def _run(self, fn):
        try:
            fn()
        except Exception:
            traceback.print_exc()


_invoker = None


def init_gui_bridge():
    """Create the invoker in the GUI thread (call once after QApplication exists)."""
    global _invoker
    _invoker = _Invoker()


def gui(fn):
    """Run fn() in the GUI thread (safe to call from any thread)."""
    _invoker.call.emit(fn)


def run_task(fn, on_done=None, on_fail=None):
    """Run fn() in a background thread; on_done(result) / on_fail(exception) run in the GUI thread."""
    def worker():
        try:
            result = fn()
        except BaseException as e:  # noqa: BLE001 - reported to the window
            traceback.print_exc()
            if on_fail:
                gui(lambda e=e: on_fail(e))
            return
        if on_done:
            gui(lambda: on_done(result))
    t = threading.Thread(target=worker, daemon=True)
    t.start()
    return t


class StatusDot(QLabel):
    def __init__(self, name):
        super().__init__()
        self.name = name
        self.state = None
        self.set("off")

    def set(self, state, tooltip=None):
        if state != self.state:
            self.state = state
            self.setText('<span style="color:%s; font-size:15pt;">&#9679;</span>&nbsp;%s' % (COLORS[state], self.name))
        if tooltip is not None:
            self.setToolTip(tooltip)
