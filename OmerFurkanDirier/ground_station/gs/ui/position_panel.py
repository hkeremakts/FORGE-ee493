"""Position tab: Mehmet Ali's UWB / IMU / fusion page in three sub-tabs (Live, Recording Review, Demo).

His page is shown unchanged in an embedded browser; translate.js puts it into English on display.
Live runs only after Start (it copies his program to the Pi and reads the UWB tag and the IMU there).
Recording Review and Demo run on this PC only and start when their tab is first opened.
"""
import os

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineScript
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QStackedWidget, QTabWidget, QVBoxLayout, QWidget

from ..position import i18n
from ..position.host import FusionUnavailable, PageServer, load
from .common import run_task


class _Page(QWebEnginePage):
    def __init__(self, profile, parent, log):
        super().__init__(profile, parent)
        self._log = log

    def javaScriptConsoleMessage(self, level, message, line, source):  # noqa: N802 - Qt name
        if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            self._log("Position page error: %s (line %d)" % (message, line), "warn")


class SubPage(QWidget):
    """Control row + his page (or a message while it is not running)."""

    def __init__(self, kind, profile, log, intro, status=""):
        super().__init__()
        self.kind = kind
        self.server = PageServer(kind)
        self.busy = False
        self.status = QLabel(status)
        self.status.setWordWrap(True)
        self.button = QPushButton()
        self.button.setMinimumWidth(110)
        row = QHBoxLayout()
        row.setContentsMargins(4, 4, 4, 2)
        row.addWidget(self.status, 1)
        row.addWidget(self.button)
        self.message = QLabel(intro)
        self.message.setAlignment(Qt.AlignCenter)
        self.message.setWordWrap(True)
        self.message.setStyleSheet("color:#aaa; font-size:15px;")
        self.view = QWebEngineView()
        self.view.setPage(_Page(profile, self.view, log))
        self.stack = QStackedWidget()
        self.stack.addWidget(self.message)
        self.stack.addWidget(self.view)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(row)
        lay.addWidget(self.stack, 1)

    def show_page(self, url):
        self.view.load(QUrl(url))
        self.stack.setCurrentWidget(self.view)

    def show_message(self, text):
        self.view.setUrl(QUrl("about:blank"))
        self.message.setText(text)
        self.stack.setCurrentWidget(self.message)


class PositionPanel(QWidget):
    def __init__(self, settings, log, pi_target):
        """log(text, level); pi_target() -> (address or None, [addresses to try]) for the Live start."""
        super().__init__()
        self.s = settings
        self.log = log
        self.pi_target = pi_target
        # named profile: keeps the page's view choices. Parented at the end of __init__, so Qt deletes it after
        # the pages that use it (otherwise: "Release of profile requested but WebEnginePage still not deleted").
        self.profile = QWebEngineProfile("raptor-position")
        script = QWebEngineScript()
        script.setName("raptor-english")
        script.setSourceCode(i18n.page_script())
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setRunsOnSubFrames(False)
        self.profile.scripts().insert(script)

        self.live = SubPage("live", self.profile, log,
                            "Live position from the Pi: UWB, IMU and fusion. Press Start: this copies Mehmet Ali's "
                            "fusion program to the Pi and runs it there (it reads the UWB tag and the IMU). "
                            "Do not start it while Mehmet Ali runs his own copy.", "Not running.")
        self.review = SubPage("review", self.profile, log, "Recorded position sessions (on this PC, not live).")
        self.demo = SubPage("demo", self.profile, log, "Synthetic demo data (no Pi, no sensors).")
        self.live.button.clicked.connect(self._live_clicked)
        for page in (self.review, self.demo):
            page.button.clicked.connect(lambda _=False, p=page: self._restart_local(p))
        self._set_live_state("stopped")
        self.review.button.setText("Restart")
        self.demo.button.setText("Restart")

        self.tabs = QTabWidget()
        self.tabs.addTab(self.live, "Live")
        self.tabs.addTab(self.review, "Recording Review")
        self.tabs.addTab(self.demo, "Demo")
        self.tabs.currentChanged.connect(self._tab_changed)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.tabs)
        self.profile.setParent(self)              # last child of this panel: deleted after the pages

        self._info_timer = QTimer(self)
        self._info_timer.timeout.connect(self._live_info)
        self._info_timer.start(1000)
        try:
            load()
        except FusionUnavailable as e:
            for p in (self.live, self.review, self.demo):
                p.show_message(str(e))
                p.button.setEnabled(False)

    @property
    def sessions_dir(self):
        return os.path.join(self.s.record_dir, "position_sessions")

    # ------------------------------------------------------------ Live
    def _set_live_state(self, state, text=None):
        self.live_state = state
        b = self.live.button
        b.setText({"stopped": "Start", "starting": "Starting…", "running": "Stop", "stopping": "Stopping…"}[state])
        b.setEnabled(state in ("stopped", "running"))
        b.setStyleSheet("QPushButton{background:#2e7d32;color:white;font-weight:bold;}" if state == "stopped" else
                        "QPushButton{background:#8e2a2a;color:white;font-weight:bold;}" if state == "running" else "")
        if text:
            self.live.status.setText(text)

    def _live_clicked(self):
        if self.live_state == "stopped":
            self.start_live()
        elif self.live_state == "running":
            self.stop_live()

    def start_live(self):
        key = self.s.ssh_key
        if not key or not os.path.exists(key):
            self.live.status.setText("No SSH key file (%s). Use Pi > Set up key login... first." % key)
            return
        address, candidates = self.pi_target()
        self._set_live_state("starting", "Finding the Pi ..." if not address else "Starting on %s ..." % address)

        def work():
            host = address
            if not host:                     # not connected in the Drive tab: find a reachable address
                from ..ssh_link import connect_any
                probe = connect_any(self.s, candidates)
                host = probe.peer_ip
                probe.close()
            url = self.live.server.start_live(host, self.s.ssh_user, key, self.sessions_dir)
            return host, url

        def done(r):
            host, url = r
            self._set_live_state("running", "Running: Pi %s · recordings are copied to %s" % (host, self.sessions_dir))
            self.live.show_page(url)
            self.log("Position (Live) started for the Pi at %s." % host, "ok")

        def fail(e):
            self._set_live_state("stopped", "Could not start: %s" % i18n.translate(str(e)))
            self.log("Position (Live) could not start: %s" % i18n.translate(str(e)), "error")
        run_task(work, done, fail)

    def stop_live(self, on_done=None):
        self._set_live_state("stopping", "Stopping the program on the Pi and copying new recordings ...")

        def done(lines):
            self._set_live_state("stopped", "Stopped. Press Start to run it again.")
            self.live.show_message("Stopped.")
            for line in lines:
                self.log("Position: " + i18n.translate(line))
            if on_done:
                on_done()

        def fail(e):
            self._set_live_state("stopped", "Stop failed: %s" % i18n.translate(str(e)))
            self.log("Position (Live) stop failed: %s" % e, "error")
            if on_done:
                on_done()
        run_task(self.live.server.stop, done, fail)

    def _live_info(self):
        if self.live_state == "running":
            text = i18n.translate(self.live.server.info())
            if text:
                self.live.status.setText(text)

    # ------------------------------------------------------------ Recording Review, Demo
    def _tab_changed(self, i):
        page = self.tabs.widget(i)
        if page in (self.review, self.demo) and not page.server.running and not page.busy:
            self._start_local(page)

    def _start_local(self, page):
        page.busy = True
        page.status.setText("Starting ...")

        def done(url):
            page.busy = False
            page.status.setText({"review": "Recordings from %s (not live)." % self.sessions_dir,
                                 "demo": "Synthetic demo (no Pi, invented sensors and anchors)."}[page.kind])
            page.show_page(url)

        def fail(e):
            page.busy = False
            page.status.setText("Could not start: %s" % e)
        run_task(lambda: page.server.start_local(self.sessions_dir), done, fail)

    def _restart_local(self, page):
        if page.busy:
            return
        page.busy = True

        def done(_):
            page.busy = False
            self._start_local(page)
        run_task(page.server.stop, done, lambda e: done(None))

    # ------------------------------------------------------------ app closing
    @property
    def live_running(self):
        return self.live_state in ("running", "starting")

    def shutdown_local(self):
        """Stop Recording Review and Demo (quick, nothing on the Pi)."""
        for p in (self.review, self.demo):
            try:
                p.server.stop()
            except Exception:  # noqa: BLE001 - closing anyway
                pass
