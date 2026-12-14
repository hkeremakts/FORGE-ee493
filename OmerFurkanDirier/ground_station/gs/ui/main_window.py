"""Main window: one dashboard with video, drive controls, text-command queue, YOLO panel, log and graphs."""
import html
import os
import re
import time
from collections import deque

import paramiko
from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QAction, QFont, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSlider,
                               QSplitter, QTabWidget, QTextEdit, QVBoxLayout, QWidget)

from .. import APP_NAME, APP_VERSION
from ..commands import CommandError, parse_line, parse_text
from ..config import AUTO_ADDRESS
from ..drive_link import DriveLink
from ..ssh_link import classify_ports, connect_any
from ..telemetry import parse_esp32
from ..video import VideoPipeline
from ..wifi import read_state, start_switch
from ..yolo_engine import DEFAULT_WEIGHTS_NAME, default_weights
from .common import gui, run_task
from .dialogs import HelpDialog, SettingsDialog, install_key
from .graphs import Graphs
from .odometry import OdometryPanel
from .video_widget import VideoWidget
from .widgets import CollapsibleSection, ProblemBar, ToggleDot
from .wifi_dialog import WifiDialog

CAMERA_BUSY = re.compile(r"failed to acquire camera|in use by another process|device or resource busy", re.I)
CAMERA_OFF_TEXT = "Camera is off.\nClick “Camera” in the top bar to start it."

DRIVE_KEYS = (Qt.Key_W, Qt.Key_A, Qt.Key_S, Qt.Key_D)
ACTIVATE_LOCK_S = 1.0     # after an E-STOP, the ACTIVATE button ignores clicks this long (double-click guard)
LOG_COLORS = {"info": "#d0d0d0", "ok": "#7bd88f", "warn": "#f0c060", "error": "#ff7070"}


class KeyFilter(QObject):
    """W/A/S/D, Space (E-STOP), R (activate), Up/Down for the main window. Esc keeps its normal meaning."""

    def __init__(self, win):
        super().__init__()
        self.win = win

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t not in (QEvent.KeyPress, QEvent.KeyRelease):
            return False
        if QApplication.activeWindow() is not self.win:
            return False
        key, press = ev.key(), t == QEvent.KeyPress
        if ev.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier):
            return False
        if self.win.main_tabs.currentIndex() != 0 or self.win.typing():
            return False                  # other tabs (e.g. the Position page) keep their keys

        if key in DRIVE_KEYS:
            if not ev.isAutoRepeat():
                if press:
                    self.win.pressed.add(key)
                else:
                    self.win.pressed.discard(key)
            return True
        if key == Qt.Key_Space:
            if press and not ev.isAutoRepeat():
                self.win.estop("Space")
            return True
        if key == Qt.Key_R:
            if press and not ev.isAutoRepeat():
                self.win.release()
            return True
        if key in (Qt.Key_Up, Qt.Key_Down):
            if isinstance(QApplication.focusWidget(), (QComboBox, QAbstractItemView)):
                return False              # let lists and drop-downs use the arrow keys
            if press:
                self.win.power_slider.setValue(self.win.power_slider.value() + (5 if key == Qt.Key_Up else -5))
            return True
        return False


class MainWindow(QMainWindow):
    def __init__(self, settings, video_url=None):
        super().__init__()
        self.s = settings
        self.video_url_override = video_url
        self.conn = None
        self.state = "disconnected"       # disconnected, connecting, connected, lost, switching
        self.esp32_port = None
        self._passphrase = None
        self._last_host = None
        self._wifi_busy = False
        self._switch = None
        self._teardown = None
        self._lost_attempts = 0
        self._gen = 0                     # connect attempt counter
        self._last_telemetry = 0.0
        self._stream_msg = ""
        self._yolo_state = "off"
        self._queue_view = None
        self._keyboard_active = None
        self.pressed = set()
        # Pi programs and health (top-bar toggles, problem bar)
        self._proc_lines = {"bridge": deque(maxlen=6), "stream": deque(maxlen=6)}
        self._proc_failed = {}            # name -> last output line, when it stopped by itself
        self._proc_started = {}           # name -> time.monotonic() of the last start
        self._camera_busy_t = 0.0         # last time the camera reported "in use by another program"
        self._bridge_busy = False
        self._camera_busy = False
        self._pi_health = {}
        self._undervolt_events = 0
        self._seen_ports = None           # USB serial devices at the last check (to notice a new ESP32)

        self.drive = DriveLink(lambda k, d: gui(lambda: self._on_drive_event(k, d)))
        self.drive.max_power = self.s.max_power
        self.video = VideoPipeline(on_frame=lambda: gui(self._show_frame),
                                   on_status=lambda k, t: gui(lambda: self._on_video_status(k, t)))

        self.setWindowTitle("%s %s" % (APP_NAME, APP_VERSION))
        self.resize(1400, 900)
        self._build_ui()
        self._build_menus()

        self._key_filter = KeyFilter(self)
        QApplication.instance().installEventFilter(self._key_filter)
        QApplication.instance().focusChanged.connect(self._focus_changed)

        self._timers = []
        for ms, fn in ((50, self._drive_tick), (500, self._status_tick), (250, self._graph_tick),
                       (3000, self._pi_poll)):
            tm = QTimer(self)
            tm.timeout.connect(fn)
            tm.start(ms)
            self._timers.append(tm)
        self._reconnect_timer = QTimer(self)
        self._reconnect_timer.setSingleShot(True)
        self._reconnect_timer.timeout.connect(self._try_reconnect)
        self._switch_timer = QTimer(self)
        self._switch_timer.timeout.connect(self._switch_tick)

        if self.s.yolo_enabled:
            self.video.set_yolo(self._yolo_cfg())
        self.log("Ready. Choose the Pi address and press Connect (Ctrl+K). F1 shows the keys.")

    # ================================================================ UI
    def _build_ui(self):
        # ---- top bar
        self.connect_btn = QPushButton("Connect")
        self.connect_btn.setMinimumWidth(110)
        self.connect_btn.setToolTip("Connect to the Pi: start the camera and the drive bridge there (Ctrl+K)")
        self.connect_btn.clicked.connect(self._connect_clicked)
        self.addr = QComboBox()
        self.addr.setEditable(True)
        self.addr.setMinimumWidth(220)
        self.addr.setToolTip("Pi address. 'Auto (try all)' tries every saved address at once; you can also type one.\n"
                             "After connecting, the app remembers the Pi's current Wi-Fi and Tailscale addresses.")
        self._fill_addresses()
        # top-bar toggles: the dot shows the real state, the pressed look shows what you asked for
        self.dots = {}
        for name, handler in (("SSH", self._connect_clicked), ("Bridge", self._toggle_bridge),
                              ("ESP32", None), ("Camera", self._toggle_camera), ("YOLO", self._toggle_yolo_bar)):
            if handler is None:
                d = ToggleDot(name, clickable=False)   # the ESP32 can't be switched by the app: indicator only
            else:
                d = ToggleDot(name)
                d.clicked.connect(handler)
            self.dots[name] = d
        self.rtt_label = QLabel("RTT -")
        self.rtt_label.setToolTip("Round-trip time of the drive link (laptop → Pi → laptop)")
        self.wifi_label = QLabel("Wi-Fi -")
        self.wifi_label.setToolTip("The Pi's Wi-Fi network and signal strength (above −67 dBm is good)")
        self.health_label = QLabel("Pi -")
        self.health_label.setToolTip("Pi CPU temperature and power (undervoltage) state")
        top = QHBoxLayout()
        top.addWidget(self.connect_btn)
        top.addWidget(QLabel("Pi:"))
        top.addWidget(self.addr)
        top.addSpacing(16)
        for d in self.dots.values():
            top.addWidget(d)
            top.addSpacing(2)
        top.addStretch(1)
        top.addWidget(self.health_label)
        top.addSpacing(16)
        top.addWidget(self.rtt_label)
        top.addSpacing(16)
        top.addWidget(self.wifi_label)
        self.top_estop = QPushButton()             # shown on the tabs other than Drive & Camera
        self.top_estop.setFocusPolicy(Qt.NoFocus)
        self.top_estop.setMinimumWidth(150)
        self.top_estop.clicked.connect(self._estop_button_clicked)
        self.top_estop.setVisible(False)
        top.addSpacing(12)
        top.addWidget(self.top_estop)

        # ---- video
        self.video_widget = VideoWidget()

        # ---- bottom: log tabs + graphs
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(3000)
        self.pi_view = QPlainTextEdit()
        self.pi_view.setReadOnly(True)
        self.pi_view.setMaximumBlockCount(5000)
        self.pi_view.setFont(QFont("Consolas", 9))
        tabs = QTabWidget()
        tabs.addTab(self.log_view, "Log")
        tabs.addTab(self.pi_view, "Pi programs")
        self.graphs = Graphs()
        bottom = QSplitter(Qt.Horizontal)
        bottom.addWidget(tabs)
        bottom.addWidget(self.graphs)
        bottom.setSizes([450, 650])

        left = QSplitter(Qt.Vertical)
        left.addWidget(self.video_widget)
        left.addWidget(bottom)
        left.setSizes([620, 230])

        # ---- right column
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(4, 0, 4, 0)

        self.estop_btn = QPushButton()
        self.estop_btn.setMinimumHeight(74)
        self.estop_btn.setFocusPolicy(Qt.NoFocus)
        self.estop_btn.setToolTip("E-STOP: stops the motors at once and keeps them stopped (Space).\n"
                                  "While stopped it becomes ACTIVATE (or press R) to drive again.")
        self.estop_btn.clicked.connect(self._estop_button_clicked)
        self._activate_lock = QTimer(self)
        self._activate_lock.setSingleShot(True)
        self._activate_lock.timeout.connect(lambda: self._set_estop_enabled(True))
        rl.addWidget(self.estop_btn)
        self._update_estop_ui()

        g = QWidget()
        gl = QVBoxLayout(g)
        gl.setContentsMargins(6, 2, 2, 6)
        self.kb_label = QLabel()
        self.kb_label.setToolTip("W/A/S/D work while the video has the keyboard (green frame): click the video")
        self.power_slider = QSlider(Qt.Horizontal)
        self.power_slider.setRange(5, self.s.max_power)
        self.power_slider.setSingleStep(5)
        self.power_slider.setPageStep(5)
        self.power_slider.setTickInterval(5)
        self.power_slider.setTickPosition(QSlider.TicksBelow)
        self.power_slider.setFocusPolicy(Qt.NoFocus)
        self.power_slider.setValue(self.s.drive_power)
        self.power_slider.setToolTip("Wheel power for W/A/S/D (Up/Down keys change it in 5 % steps)")
        self.power_label = QLabel()
        self.power_slider.valueChanged.connect(self._power_changed)
        self._power_changed(self.power_slider.value())
        self.cmd_label = QLabel("Command: left +0 %   right +0 %")
        self.cmd_label.setFont(QFont("Consolas", 10))
        self.cmd_label.setToolTip("Wheel power the app is sending now (20 times per second)")
        self.telemetry_label = QLabel("ESP32: -")
        self.telemetry_label.setFont(QFont("Consolas", 9))
        self.telemetry_label.setToolTip("Wheel speeds reported by the ESP32 (encoders)")
        prow = QHBoxLayout()
        prow.addWidget(QLabel("Power"))
        prow.addWidget(self.power_slider, 1)
        prow.addWidget(self.power_label)
        gl.addWidget(self.kb_label)
        gl.addLayout(prow)
        gl.addWidget(self.cmd_label)
        gl.addWidget(self.telemetry_label)
        rl.addWidget(self._section("Keyboard drive (W/A/S/D)", g, "Drive with the keyboard; fold to save space"))

        self.odometry = OdometryPanel()
        self.odometry.reset_requested.connect(self._reset_odometry)
        rl.addWidget(self._section("Odometry (encoders)", self.odometry,
                                   "Position and path from the wheel encoders (ESP32 Test 9); fold to save space"))

        g = QWidget()
        gl = QVBoxLayout(g)
        gl.setContentsMargins(6, 2, 2, 6)
        self.cmd_edit = QLineEdit()
        self.cmd_edit.setPlaceholderText("e.g. 5 f30, 3 b20   (Enter)")
        self.cmd_edit.setToolTip("<seconds> <f|b><power>: '5 f30' = 5 s forward at 30 %, '3 b20' = 3 s backward.\n"
                                 "Several in one line with commas. Enter adds them to the queue.")
        self.cmd_edit.returnPressed.connect(self._submit_command)
        add_btn = QPushButton("Add")
        add_btn.setToolTip("Add the commands to the queue; they run in order")
        add_btn.clicked.connect(self._submit_command)
        crow = QHBoxLayout()
        crow.addWidget(self.cmd_edit, 1)
        crow.addWidget(add_btn)
        self.cmd_error = QLabel("")
        self.cmd_error.setWordWrap(True)
        self.cmd_error.setStyleSheet("color:#ff7070")
        hint = QLabel("<seconds> <f|b><power>: 5 f30 = 5 s forward at 30 %")
        hint.setStyleSheet("color:#999")
        self.queue_list = QListWidget()
        self.queue_list.setFocusPolicy(Qt.NoFocus)
        self.queue_list.setMinimumHeight(70)
        self.queue_list.setMaximumHeight(150)
        self.queue_list.setToolTip("The running command (▶, with the time left) and the ones waiting")
        load_btn = QPushButton("Load .txt...")
        load_btn.setToolTip("Run commands from a text file (one or more per line, # = comment)")
        load_btn.clicked.connect(self._load_commands)
        stop_btn = QPushButton("Stop && clear")
        stop_btn.setToolTip("Stop the running command and empty the queue (the robot stops)")
        stop_btn.clicked.connect(lambda: self.drive.cancel_queue("Stop button"))
        brow = QHBoxLayout()
        brow.addWidget(load_btn)
        brow.addWidget(stop_btn)
        gl.addLayout(crow)
        gl.addWidget(self.cmd_error)
        gl.addWidget(hint)
        gl.addWidget(self.queue_list)
        gl.addLayout(brow)
        rl.addWidget(self._section("Text commands", g, "Timed drive commands such as '5 f30'; fold to save space"))

        g = QWidget()
        form = QFormLayout(g)
        form.setContentsMargins(6, 2, 2, 6)
        self.yolo_check = QCheckBox("Detect objects")
        self.yolo_check.setChecked(self.s.yolo_enabled)
        self.yolo_check.setToolTip("Run YOLO on the video (same as the 'YOLO' toggle in the top bar)")
        self.yolo_check.toggled.connect(self._yolo_toggled)
        form.addRow(self.yolo_check)
        self.weights_edit = QLineEdit(self.s.yolo_weights)
        self.weights_edit.setReadOnly(True)
        self.weights_edit.setPlaceholderText("built in: " + DEFAULT_WEIGHTS_NAME)
        self.weights_edit.setToolTip("YOLO model file (.pt). Empty = Kerem's current model, built into the app.")
        wb = QPushButton("...")
        wb.setFixedWidth(30)
        wb.setToolTip("Choose another model file (.pt)")
        wb.clicked.connect(self._pick_weights)
        wd = QPushButton("Default")
        wd.setToolTip("Use the built-in model again")
        wd.clicked.connect(lambda: self._set_weights(""))
        wrow = QHBoxLayout()
        wrow.addWidget(self.weights_edit, 1)
        wrow.addWidget(wb)
        wrow.addWidget(wd)
        form.addRow("Weights", wrow)
        self.conf_spin = QDoubleSpinBox()
        self.conf_spin.setRange(0.05, 0.95)
        self.conf_spin.setSingleStep(0.05)
        self.conf_spin.setValue(self.s.yolo_conf)
        self.conf_spin.valueChanged.connect(self._conf_changed)
        self.conf_spin.setToolTip("Boxes below this confidence are not shown (0.4 = Kerem's setting)")
        form.addRow("Confidence", self.conf_spin)
        self.tracker_combo = QComboBox()
        self.tracker_combo.addItems(["botsort.yaml", "bytetrack.yaml"])
        self.tracker_combo.setCurrentText(self.s.yolo_tracker)
        self.tracker_combo.setToolTip("Tracker that keeps an ID per object across frames")
        self.tracker_combo.currentTextChanged.connect(self._yolo_option_changed)
        form.addRow("Tracker", self.tracker_combo)
        self.device_combo = QComboBox()
        self.device_combo.addItems(["auto", "gpu", "cpu"])
        self.device_combo.setCurrentText(self.s.yolo_device)
        self.device_combo.setToolTip("auto = NVIDIA GPU if there is one, else CPU")
        self.device_combo.currentTextChanged.connect(self._yolo_option_changed)
        form.addRow("Device", self.device_combo)
        self.yolo_info = QLabel("off")
        self.yolo_info.setWordWrap(True)
        form.addRow(self.yolo_info)
        rl.addWidget(self._section("YOLO detection", g, "Object detection on the video; fold to save space"))
        rl.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidget(right)
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(380)
        scroll.setMaximumWidth(460)

        main = QSplitter(Qt.Horizontal)
        main.addWidget(left)
        main.addWidget(scroll)
        main.setStretchFactor(0, 1)
        main.setStretchFactor(1, 0)

        # ---- top-level tabs: Drive & Camera | Position (Mehmet Ali's fusion page, created on first use)
        self.main_tabs = QTabWidget()
        self.main_tabs.addTab(main, "Drive && Camera")
        self._position_holder = QWidget()
        QVBoxLayout(self._position_holder).setContentsMargins(0, 0, 0, 0)
        self.main_tabs.addTab(self._position_holder, "Position")
        self.position = None
        self.main_tabs.currentChanged.connect(self._main_tab_changed)

        self.problem_bar = ProblemBar()

        central = QWidget()
        cl = QVBoxLayout(central)
        cl.addLayout(top)
        cl.addWidget(self.problem_bar)
        cl.addWidget(self.main_tabs, 1)
        self.setCentralWidget(central)

    def _section(self, title, widget, tip):
        sec = CollapsibleSection(title, widget, expanded=title not in self.s.folded_sections, tooltip=tip)
        sec.toggled.connect(self._section_toggled)
        return sec

    def _section_toggled(self, title, expanded):
        folded = [t for t in self.s.folded_sections if t != title]
        if not expanded:
            folded.append(title)
        self.s.folded_sections = folded
        self.s.save()

    def _main_tab_changed(self, i):
        self.pressed.clear()                       # W/A/S/D and Space drive only in the Drive tab
        self.top_estop.setVisible(i != 0)          # an E-STOP stays one click away on the other tabs
        if i == 1 and self.position is None:
            try:
                from .position_panel import PositionPanel
                self.position = PositionPanel(self.s, self.log, self._position_pi_target)
            except Exception as e:  # noqa: BLE001 - e.g. the browser engine is missing
                self.position = False
                lbl = QLabel("The Position tab could not start: %s" % e)
                lbl.setWordWrap(True)
                self._position_holder.layout().addWidget(lbl)
                self.log("Position tab could not start: %s" % e, "error")
                return
            self._position_holder.layout().addWidget(self.position)

    def _position_pi_target(self):
        """(address of the connected Pi or None, addresses to try) for the Position tab's Live start."""
        if self.state == "connected" and self.conn is not None:
            return self.conn.peer_ip, []
        return None, self._candidates(include_last=True)

    def _build_menus(self):
        mb = self.menuBar()

        def act(menu, text, fn, shortcut=None, checkable=False, tip=None):
            a = QAction(text, self)
            if shortcut:
                a.setShortcut(QKeySequence(shortcut))
            a.setCheckable(checkable)
            if tip:
                a.setToolTip(tip)
            a.triggered.connect(fn)
            menu.addAction(a)
            menu.setToolTipsVisible(True)
            return a

        m = mb.addMenu("&RAPTOR")
        act(m, "Connect / Disconnect", self._connect_clicked, "Ctrl+K")
        act(m, "Settings...", self._open_settings, "Ctrl+,", tip="Pi addresses, SSH key, ports, limits, folders")
        m.addSeparator()
        act(m, "Quit", self.close, "Ctrl+Q")
        m = mb.addMenu("&Pi")
        act(m, "Wi-Fi networks...", self._open_wifi,
            tip="See the Pi's networks, add a phone hotspot, switch the Pi to another network")
        act(m, "Restart Pi programs", self._restart_programs,
            tip="Stop and start the drive bridge and the camera on the Pi")
        act(m, "Choose ESP32 port...", self._choose_port_again,
            tip="Pick the ESP32's USB device on the Pi again and restart the drive bridge")
        m.addSeparator()
        act(m, "Set up key login...", lambda: self._key_setup(self),
            tip="Once per PC: authorise this PC's SSH key on the Pi with the Pi password")
        m = mb.addMenu("&Video")
        self.record_action = act(m, "Record video", self._toggle_record, "F9", checkable=True,
                                 tip="Record the video as MP4 into the recordings folder")
        act(m, "Screenshot", self._screenshot, "F12", tip="Save the current picture as PNG")
        self.boxes_action = act(m, "Include YOLO boxes in recordings and screenshots", self._boxes_toggled,
                                checkable=True)
        self.boxes_action.setChecked(self.s.record_with_boxes)
        act(m, "Open recordings folder", self._open_record_dir)
        m = mb.addMenu("&Help")
        act(m, "Keys and commands", lambda: HelpDialog(self).exec(), "F1")

    def _fill_addresses(self):
        cur = self.s.pi_address
        self.addr.blockSignals(True)
        self.addr.clear()
        self.addr.addItems([AUTO_ADDRESS] + list(self.s.pi_addresses))
        self.addr.setCurrentText(cur or AUTO_ADDRESS)
        self.addr.blockSignals(False)

    # ================================================================ logging
    def log(self, text, level="info"):
        ts = time.strftime("%H:%M:%S")
        color = LOG_COLORS.get(level, LOG_COLORS["info"])
        body = html.escape(text).replace("\n", "<br>&nbsp;&nbsp;&nbsp;&nbsp;")
        self.log_view.appendHtml('<span style="color:#888">%s</span> <span style="color:%s">%s</span>'
                                 % (ts, color, body))
        if level in ("warn", "error", "ok"):
            self.statusBar().showMessage(text.splitlines()[0], 8000)

    # ================================================================ connect / disconnect
    def _set_state(self, state):
        self.state = state
        self.connect_btn.setEnabled(state != "switching")
        self.connect_btn.setText({"disconnected": "Connect", "connecting": "Cancel", "connected": "Disconnect",
                                  "lost": "Disconnect", "switching": "Switching..."}[state])
        self.addr.setEnabled(state in ("disconnected", "switching"))

    def _candidates(self, include_last=False):
        a = self.addr.currentText().strip()
        hosts = list(self.s.pi_addresses) if (not a or a == AUTO_ADDRESS) else [a]
        if include_last and self._last_host:
            hosts = [self._last_host] + hosts
        return list(dict.fromkeys(hosts))

    def _connect_clicked(self):
        if self.state in ("connected", "lost"):
            self.disconnect()
        elif self.state == "connecting":
            self._abort_connect()
            self.log("Connect cancelled.", "warn")
        elif self.state == "disconnected":
            a = self.addr.currentText().strip()
            self.s.pi_address = a
            if a and a != AUTO_ADDRESS and a not in self.s.pi_addresses:
                self.s.pi_addresses.append(a)
            self.s.save()
            self.start_connect()

    def _abort_connect(self):
        self._gen += 1                    # results of the running attempt are thrown away
        self._reconnect_timer.stop()
        conn, self.conn = self.conn, None
        self._set_state("disconnected")
        if conn:
            self._teardown = run_task(conn.close)

    def _run_connect(self, work, silent):
        """Run the background part of a connect; only the newest attempt may continue."""
        self._gen += 1
        gen = self._gen
        self._set_state("connecting")
        run_task(work, lambda r: self._connect_stage2(r, silent, gen), lambda e: self._connect_failed(e, silent, gen))

    def start_connect(self, silent=False, candidates=None):
        hosts = candidates or self._candidates()
        if not silent:
            self.log("Connecting to %s ..." % ", ".join(hosts))
        passphrase, teardown = self._passphrase, self._teardown

        def work():
            if teardown:
                teardown.join(10)
            conn = connect_any(self.s, hosts, passphrase)
            try:
                return self._prepare(conn)
            except Exception:
                conn.close()
                raise
        self._run_connect(work, silent)

    @staticmethod
    def _prepare(conn):
        """Background part of connecting: upload scripts, list serial ports, stop leftovers."""
        conn.upload_pi_files()
        ports = conn.serial_ports()
        own, foreign = conn.find_conflicts()
        conn.kill([pid for pid, _ in own])
        return conn, ports, own, foreign

    def _connect_failed(self, e, silent=False, gen=None):
        if gen is not None and gen != self._gen:
            return                        # an older, cancelled attempt
        if isinstance(e, paramiko.PasswordRequiredException):
            pw, ok = QInputDialog.getText(self, "SSH key passphrase", "Passphrase of your SSH key\n%s\n(not saved):"
                                          % self.s.ssh_key, QLineEdit.Password)
            if ok:
                self._passphrase = pw
                self.start_connect(silent)
                return
        if self.state not in ("connecting", "lost"):
            return                        # cancelled meanwhile
        conn, self.conn = self.conn, None
        if conn:
            run_task(conn.close)
        if silent:
            self._lost_attempts += 1
            if self._lost_attempts % 5 == 1:
                self.log("Still trying to reach the Pi ... (%s)" % str(e).splitlines()[-1].strip(), "warn")
            self._set_state("lost")
            self._reconnect_timer.start(3000)
            return
        self._set_state("disconnected")
        self.log("Connect failed: %s" % e, "error")
        QMessageBox.warning(self, "Connect", str(e))

    def _connect_stage2(self, result, silent, gen):
        conn, ports, own, foreign = result
        if gen != self._gen or self.state != "connecting":
            run_task(conn.close)
            return
        self.conn = conn
        self._last_host = conn.host
        self._lost_attempts = 0
        self.log("SSH connected to %s (%s@%s). Pi scripts uploaded to %s."
                 % (conn.host, self.s.ssh_user, conn.peer_ip, conn.remote_dir), "ok")
        if own:
            self.log("Stopped %d leftover process(es) of an earlier app session on the Pi." % len(own))
        kill = []
        if foreign:
            listing = "\n".join("  %d  %s" % (pid, args[:110]) for pid, args in foreign)
            if silent:
                self.log("Other programs are using the camera or drive bridge on the Pi:\n" + listing, "warn")
            elif QMessageBox.question(
                    self, "Programs already running on the Pi",
                    "These programs are already running on the Pi and would block the app's camera stream or "
                    "drive bridge (maybe started by hand or by a teammate):\n\n%s\n\nStop them?" % listing) \
                    == QMessageBox.Yes:
                kill = [pid for pid, _ in foreign]
        port = self._choose_esp32_port(ports, silent)

        def work():
            if kill:
                conn.kill(kill)
            self._start_pi_programs(conn, port)
        run_task(work, lambda _: self._connected(port, gen), lambda e: self._connect_failed(e, silent, gen))

    def _choose_esp32_port(self, ports, silent):
        by_id = [p for p in ports if p.startswith("/dev/serial/by-id/")]
        pool = by_id or ports
        for wanted in (self.s.esp32_port, self.esp32_port):
            if wanted and wanted in ports:
                return wanted
        if self.s.esp32_port:
            self.log("The ESP32 port from Settings (%s) is not on the Pi now; choosing again." % self.s.esp32_port,
                     "warn")
        likely, other = classify_ports(pool)
        if len(likely) == 1:
            return likely[0]
        choices = likely + other
        if not choices:
            self.log("No USB serial device (ESP32) found on the Pi: driving is off. Plug in the ESP32; the drive "
                     "bridge then starts by itself.", "warn")
            return None
        if silent:
            return choices[0] if len(choices) == 1 else None
        none = "(none: camera only, no driving)"
        item, ok = QInputDialog.getItem(self, "ESP32 port", "Which USB serial device on the Pi is the ESP32?\n"
                                        "(The UWB board's J-Link is hidden.)", choices + [none], 0, False)
        if not ok or item == none:
            return None
        self.s.esp32_port = item
        self.s.save()
        return item

    def _proc_callbacks(self):
        on_line = lambda name, text: gui(lambda: self._on_pi_line(name, text))  # noqa: E731
        on_exit = lambda name, code, stopping: gui(lambda: self._on_pi_exit(name, code, stopping))  # noqa: E731
        return on_line, on_exit

    def _start_proc(self, conn, name, command):
        """Background: (re)start one Pi program."""
        on_line, on_exit = self._proc_callbacks()
        conn.stop_process(name)
        conn.start_process(name, command, on_line, on_exit)

    def _start_pi_programs(self, conn, port):
        """Background: start what the top-bar toggles ask for: the drive bridge (needs an ESP32), the camera."""
        if port and self.s.start_bridge:
            self._start_proc(conn, "bridge", conn.bridge_command(port))
        if self.s.start_camera:
            self._start_proc(conn, "stream", conn.stream_command())

    def _bridge_up(self, port):
        """GUI: the bridge process runs; start the drive link to it."""
        self.esp32_port = port
        self._proc_failed.pop("bridge", None)
        self._proc_started["bridge"] = time.monotonic()
        self.drive.max_power = self.s.max_power
        self.drive.start(self.conn.peer_ip, self.s.udp_port)
        self.log("Drive bridge started (ESP32 on %s)." % port, "ok")

    def _video_url(self):
        return self.video_url_override or "tcp://%s:%d" % (self.conn.peer_ip, self.s.stream_port)

    def _video_up(self):
        """GUI: the camera stream runs on the Pi; receive it."""
        self._proc_failed.pop("stream", None)
        self._proc_started["stream"] = time.monotonic()
        self._camera_busy_t = 0.0
        self.video.start(self._video_url())
        self.video_widget.clear("Waiting for the camera ...")
        self.log("Camera stream started; video from %s." % self._video_url(), "ok")

    def _connected(self, port, gen):
        if gen != self._gen or self.state != "connecting" or self.conn is None:
            return                        # cancelled: whoever cancelled closed the connection
        self._set_state("connected")
        self.esp32_port = port
        self._proc_failed.clear()
        self._seen_ports = None
        self._pi_health = {}
        self._undervolt_events = 0
        if port and self.s.start_bridge:
            self._bridge_up(port)
        if self.s.start_camera:
            self._video_up()
        else:
            self.video_widget.clear(CAMERA_OFF_TEXT)
        self._pi_poll()

    # ---------------------------------------------------------------- top-bar toggles
    def _connected_now(self):
        return self.state == "connected" and self.conn is not None

    def _proc_alive(self, name):
        p = self.conn.procs.get(name) if self.conn else None
        return p is not None and p.alive

    def _toggle_bridge(self):
        self.s.start_bridge = not self.s.start_bridge
        self.s.save()
        self.dots["Bridge"].setChecked(self.s.start_bridge)
        if not self._connected_now():
            self.log("The drive bridge will %s at the next Connect." % ("start" if self.s.start_bridge else
                                                                        "not start"))
            return
        self._settle_bridge()

    def _settle_bridge(self):
        """Make the bridge match the toggle. A click during a start/stop is carried out when that one ends."""
        if not self._connected_now() or self._bridge_busy:
            return
        running = self._proc_alive("bridge")
        if self.s.start_bridge and not running:
            self._start_bridge(interactive=True)
        elif not self.s.start_bridge and running:
            self._stop_bridge()

    def _stop_bridge(self):
        conn = self.conn
        self.drive.stop()                 # stop packets to the Pi first; the bridge sends S to the ESP32 on exit
        self._proc_failed.pop("bridge", None)
        self._bridge_busy = True

        def done(_):
            self._bridge_busy = False
            self.log("Drive bridge stopped (motors stopped first). The ESP32's USB port is free now.", "ok")
            if self.s.start_bridge:       # switched on again meanwhile
                self._settle_bridge()

        def fail(e):
            self._bridge_busy = False
            self.log("Could not stop the drive bridge: %s" % e, "error")
        run_task(lambda: conn.stop_process("bridge"), done, fail)

    def _start_bridge(self, interactive, port=None):
        """Start (or restart) the bridge. port=None: list the Pi's USB serial devices and choose."""
        if not self._connected_now() or self._bridge_busy:
            return
        conn = self.conn
        self._bridge_busy = True

        def fail(e):
            self._bridge_busy = False
            self.log("Could not start the drive bridge: %s" % e, "error")

        def with_port(p):
            if not p:
                self._bridge_busy = False
                return

            def done(_):
                self._bridge_busy = False
                if self.conn is conn and self.state == "connected":
                    self._bridge_up(p)
                    if not self.s.start_bridge:   # switched off again meanwhile
                        self._settle_bridge()
            run_task(lambda: self._start_proc(conn, "bridge", conn.bridge_command(p)), done, fail)

        if port:
            with_port(port)
        else:
            run_task(conn.serial_ports, lambda ports: with_port(self._choose_esp32_port(ports, not interactive)),
                     fail)

    def _toggle_camera(self):
        self.s.start_camera = not self.s.start_camera
        self.s.save()
        self.dots["Camera"].setChecked(self.s.start_camera)
        if not self._connected_now():
            self.log("The camera will %s at the next Connect." % ("start" if self.s.start_camera else "not start"))
            return
        self._settle_camera()

    def _settle_camera(self):
        """Make the camera match the toggle. A click during a start/stop is carried out when that one ends."""
        if not self._connected_now() or self._camera_busy:
            return
        running = self._proc_alive("stream") or self.video.active
        if self.s.start_camera and not running:
            self._start_camera()
        elif not self.s.start_camera and running:
            self._stop_camera()

    def _stop_camera(self):
        conn = self.conn
        self._camera_busy = True
        self._proc_failed.pop("stream", None)
        if self.video.recording:
            self.record_action.setChecked(False)
            self._toggle_record(False)
        self.video_widget.clear(CAMERA_OFF_TEXT)

        def work():
            self.video.stop()
            conn.stop_process("stream")

        def done(_):
            self._camera_busy = False
            self.log("Camera stopped on the Pi (free for other programs).", "ok")
            if self.s.start_camera:       # switched on again meanwhile
                self._settle_camera()

        def fail(e):
            self._camera_busy = False
            self.log("Could not stop the camera: %s" % e, "error")
        run_task(work, done, fail)

    def _start_camera(self):
        if not self._connected_now() or self._camera_busy:
            return
        conn = self.conn
        self._camera_busy = True

        def done(_):
            self._camera_busy = False
            if self.conn is conn and self.state == "connected":
                self._video_up()
                if not self.s.start_camera:   # switched off again meanwhile
                    self._settle_camera()

        def fail(e):
            self._camera_busy = False
            self.log("Could not start the camera: %s" % e, "error")
        run_task(lambda: self._start_proc(conn, "stream", conn.stream_command()), done, fail)

    def _free_camera(self):
        """Problem-bar fix: stop other programs that hold the Pi camera (after asking)."""
        if not self._connected_now():
            return
        conn = self.conn

        def got(result):
            _, foreign = result
            cams = [(pid, args) for pid, args in foreign if re.search(r"rpicam|libcamera", args)]
            if not cams:
                QMessageBox.information(self, "Camera", "No other camera program is running on the Pi now.")
                return
            listing = "\n".join("  %d  %s" % (pid, args[:110]) for pid, args in cams)
            if QMessageBox.question(self, "Camera in use",
                                    "These programs on the Pi are using the camera (maybe a teammate's):\n\n%s\n\n"
                                    "Stop them?" % listing) != QMessageBox.Yes:
                return
            run_task(lambda: conn.kill([pid for pid, _ in cams]),
                     lambda _: self.log("Stopped the other camera program(s); the camera stream retries by itself.",
                                        "ok"),
                     lambda e: self.log("Could not stop them: %s" % e, "error"))
        run_task(conn.find_conflicts, got, lambda e: self.log("Could not list the Pi's programs: %s" % e, "error"))

    def _toggle_yolo_bar(self):
        self.yolo_check.setChecked(not self.yolo_check.isChecked())
        self.dots["YOLO"].setChecked(self.yolo_check.isChecked())

    def disconnect(self, reason=None):
        self._gen += 1
        self._reconnect_timer.stop()
        self._set_state("disconnected")
        self.drive.stop()
        self.pressed.clear()
        conn, self.conn = self.conn, None
        self.video_widget.show_guide()
        self.video_widget.recording = False
        self.record_action.setChecked(False)

        def work():
            self.video.stop()
            if conn:
                conn.close()
        self._teardown = run_task(work, lambda _: self.log(reason or "Disconnected. Pi programs stopped."))

    def _ssh_lost(self):
        self.log("SSH connection to the Pi lost. Driving stopped; the Pi's watchdog stops the motors. "
                 "Reconnecting ...", "error")
        self.drive.stop()
        self.pressed.clear()
        conn, self.conn = self.conn, None

        def work():
            self.video.stop()
            if conn:
                conn.close()
        self._teardown = run_task(work)
        self._set_state("lost")
        self._lost_attempts = 0
        self._reconnect_timer.start(2000)

    def _try_reconnect(self):
        if self.state == "lost":
            self.start_connect(silent=True, candidates=self._candidates(include_last=True))

    # ================================================================ Pi programs
    def _on_pi_line(self, name, text):
        self.pi_view.appendPlainText("[%s] %s" % (name, text))
        if self.conn is None or name not in self.conn.procs:
            return                        # being stopped by the app: its shutdown messages are not problems
        if name in self._proc_lines:
            self._proc_lines[name].append(text)
        if name == "stream" and CAMERA_BUSY.search(text):
            self._camera_busy_t = time.monotonic()
            return                        # shown in the problem bar (it repeats every second)
        low = text.lower()
        if any(k in low for k in ("error", "no esp32", "no camera", "traceback", "not found",
                                  "address already in use", "missing")):
            self.log("Pi %s: %s" % (name, text), "warn")

    def _on_pi_exit(self, name, code, stopping):
        if stopping or self.state != "connected":
            return
        lines = [l for l in self._proc_lines.get(name, []) if l.strip()]
        self._proc_failed[name] = lines[-1] if lines else "exit code %s" % code
        if name == "bridge":
            self.drive.stop()
        self.log("Pi program '%s' stopped (exit code %s): %s" % (name, code, self._proc_failed[name]), "error")

    def _restart_programs(self):
        if self.state != "connected" or not self.conn:
            QMessageBox.information(self, "Restart", "Connect to the Pi first.")
            return
        conn = self.conn
        self.log("Restarting the Pi programs ...")

        def work():
            conn.stop_process("bridge")
            conn.stop_process("stream")
            own, _ = conn.find_conflicts()
            conn.kill([pid for pid, _ in own])
            return conn.serial_ports()

        def restart(ports):
            port = self._choose_esp32_port(ports, silent=False)
            run_task(lambda: self._start_pi_programs(conn, port), lambda _: self._programs_restarted(port),
                     lambda e: self.log("Restart failed: %s" % e, "error"))
        run_task(work, restart, lambda e: self.log("Restart failed: %s" % e, "error"))

    def _programs_restarted(self, port):
        if not self._connected_now():
            return
        self.esp32_port = port
        if port and self.s.start_bridge:
            self._bridge_up(port)
        else:
            self.drive.stop()
        if self.s.start_camera:
            if self.video.active:             # the receiver reconnects to the new stream by itself
                self._proc_failed.pop("stream", None)
                self._proc_started["stream"] = time.monotonic()
            else:
                self._video_up()
        self.log("Pi programs restarted.", "ok")

    def _choose_port_again(self):
        self.s.esp32_port = ""
        self.esp32_port = None
        self.s.save()
        if not self._connected_now():
            QMessageBox.information(self, "ESP32 port", "Connect to the Pi first.")
            return
        self.s.start_bridge = True
        self._start_bridge(interactive=True)

    # ================================================================ driving
    def typing(self):
        w = QApplication.focusWidget()
        if isinstance(w, (QLineEdit, QAbstractSpinBox)):
            return True
        if isinstance(w, (QPlainTextEdit, QTextEdit)) and not w.isReadOnly():
            return True
        return False

    def _focus_changed(self, old, new):
        if self.typing():
            self.pressed.clear()

    def changeEvent(self, ev):
        if ev.type() == QEvent.ActivationChange and not self.isActiveWindow():
            self.pressed.clear()        # key releases are lost when the window loses focus
        super().changeEvent(ev)

    def _power_changed(self, v):
        v = max(5, min(self.s.max_power, int(round(v / 5.0) * 5)))
        if v != self.power_slider.value():
            self.power_slider.setValue(v)
            return
        self.s.drive_power = v
        self.power_label.setText("%d %%" % v)

    def _estop_button_clicked(self):
        """One button: E-STOP while driving is allowed, ACTIVATE while stopped."""
        if self.drive.estopped:
            self.release()
        else:
            self.estop("button")

    def estop(self, source):
        already = self.drive.estopped
        self.drive.estop()                  # sends the stop again even if already stopped
        self.pressed.clear()
        if not already:
            # a double-click on E-STOP must not re-activate at once: ACTIVATE is greyed out for a moment
            self._set_estop_enabled(False)
            self._activate_lock.start(int(ACTIVATE_LOCK_S * 1000))
            self.log("E-STOP (%s). Press ACTIVATE or R to drive again." % source, "error")
        self._update_estop_ui()

    def release(self):
        if not self.drive.estopped:
            return
        self._activate_lock.stop()
        self._set_estop_enabled(True)       # the E-STOP button must never stay disabled while driving is possible
        self.pressed.clear()
        self.drive.release()
        self._update_estop_ui()
        self.log("E-STOP released: driving is allowed again.", "ok")

    def _set_estop_enabled(self, on):
        self.estop_btn.setEnabled(on)
        self.top_estop.setEnabled(on)

    def _update_estop_ui(self):
        stopped = self.drive.estopped
        if stopped:
            text, bg, border = "ACTIVATE  (R)\nrobot is stopped", "#2e7d32", "#1b5e20"
        else:
            text, bg, border = "E-STOP\n(Space)", "#c62828", "#8e0000"
        disabled = "QPushButton:disabled{background:#4a4d52;color:#9a9a9a;border-color:#3a3d42;}"
        self.estop_btn.setText(text)
        self.estop_btn.setStyleSheet(
            "QPushButton{background:%s;color:white;font-size:20px;font-weight:bold;border-radius:8px;"
            "border:3px solid %s;} %s" % (bg, border, disabled))
        self.top_estop.setText("ACTIVATE" if stopped else "E-STOP")
        self.top_estop.setStyleSheet(
            "QPushButton{background:%s;color:white;font-size:14px;font-weight:bold;border-radius:6px;"
            "border:2px solid %s;padding:4px 10px;} %s" % (bg, border, disabled))

    def _drive_tick(self):
        active = self.isActiveWindow() and self.main_tabs.currentIndex() == 0 and not self.typing()
        if active != self._keyboard_active:
            self._keyboard_active = active
            self.video_widget.drive_active = active
            self.video_widget.update()
            self.kb_label.setText("Keyboard: <b style='color:#7bd88f'>ACTIVE</b>" if active else
                                  "Keyboard: <b style='color:#f0c060'>off</b> - click the video to drive")
        p = self.s.drive_power
        fwd = int(Qt.Key_W in self.pressed) - int(Qt.Key_S in self.pressed)
        turn = int(Qt.Key_D in self.pressed) - int(Qt.Key_A in self.pressed)
        if self.drive.estopped or (fwd == 0 and turn == 0):
            left = right = 0
        elif fwd == 0:                      # spin in place
            left, right = turn * p, -turn * p
        else:                               # drive and curve: the inner wheel gets less power
            f, t = fwd * p, turn * p // 2
            left, right = f + t, f - t
        if self.drive.active:
            step, remaining, waiting = self.drive.queue_snapshot()
            if (left or right) and (step or waiting):
                self.drive.cancel_queue("keyboard")
            self.drive.heartbeat_gui((left, right))
            l, r = self.drive.command
        else:
            step, remaining, waiting = None, 0.0, []
            l = r = 0
        self.cmd_label.setText("Command: left %+d %%   right %+d %%" % (l, r))
        view = []
        if step:
            view.append("▶ %s   (%.1f s left)" % (step.describe(), remaining))
        view += ["    " + s.describe() for s in waiting]
        if view != self._queue_view:
            self._queue_view = view
            self.queue_list.clear()
            self.queue_list.addItems(view or ["(queue empty)"])

    def _can_drive(self):
        if not self.drive.active:
            msg = "Not connected to the drive bridge."
        elif not self.drive.link_ok:
            msg = "No reply from the drive bridge on the Pi."
        elif self.drive.estopped:
            msg = "E-STOP is active. Release it first (R or the Release button)."
        else:
            return True
        self.cmd_error.setText(msg)
        return False

    def _submit_command(self):
        text = self.cmd_edit.text().strip()
        if not text:
            return
        try:
            steps = parse_line(text, self.s.max_power, self.s.command_max_s)
        except CommandError as e:
            self.cmd_error.setText(str(e))
            return
        if not steps or not self._can_drive():
            return
        self.drive.enqueue(steps)
        self.cmd_edit.clear()
        self.cmd_error.setText("")
        self.log("Queued: " + ", ".join(str(s) for s in steps))

    def _load_commands(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load drive commands", "", "Text files (*.txt);;All files (*)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                steps = parse_text(f.read(), self.s.max_power, self.s.command_max_s)
        except (OSError, CommandError) as e:
            self.cmd_error.setText("%s: %s" % (os.path.basename(path), e))
            return
        if not steps:
            self.cmd_error.setText("%s has no commands." % os.path.basename(path))
            return
        total = sum(s.seconds for s in steps)
        preview = "\n".join(s.describe() for s in steps[:12]) + ("\n..." if len(steps) > 12 else "")
        if QMessageBox.question(self, "Run commands", "Run %d commands from %s (%.1f s in total)?\n\n%s"
                                % (len(steps), os.path.basename(path), total, preview)) != QMessageBox.Yes:
            return
        if self._can_drive():
            self.drive.enqueue(steps)
            self.cmd_error.setText("")
            self.log("Queued %d commands from %s (%.1f s)." % (len(steps), os.path.basename(path), total))

    def _reset_odometry(self):
        if not self.drive.active:
            self.log("Reset position: not connected to the drive bridge; only the drawing was cleared.")
            return
        self.drive.reset_odometry()
        self.log("Reset position: sent O to the ESP32 (x, y, angle, path -> 0).")

    def _on_drive_event(self, kind, data):
        if kind == "pong":
            self.graphs.add("rtt", data)
        elif kind == "telemetry":
            t = parse_esp32(data)
            if t:
                if "left_rpm" in t:
                    self.graphs.add("left_rpm", t["left_rpm"])
                if "right_rpm" in t:
                    self.graphs.add("right_rpm", t["right_rpm"])
                self.telemetry_label.setText("ESP32: L %+6.1f rpm  R %+6.1f rpm" % (t.get("left_rpm", 0),
                                                                                    t.get("right_rpm", 0)))
                self.odometry.update_from(t)
                self._last_telemetry = time.monotonic()
            else:
                self.pi_view.appendPlainText("[esp32] " + data)
                self._last_telemetry = time.monotonic()
        elif kind == "bridge":
            now = time.monotonic()
            if data == getattr(self, "_last_bridge_msg", (None, 0))[0] and now - self._last_bridge_msg[1] < 1.0:
                return                    # E-STOP is sent 3 times; the bridge answers each one
            self._last_bridge_msg = (data, now)
            self.log("Bridge: " + data, "warn" if "WATCHDOG" in data or "emergency" in data else "info")
        elif kind == "link":
            self.log("Drive link OK." if data else "No reply from the drive bridge.", "ok" if data else "warn")
        elif kind == "step":
            self.log("▶ Command %d: %s" % (data["index"], data["step"].describe()))
        elif kind == "queue_done":
            self.log("Commands finished.", "ok")
        elif kind == "queue_cancelled":
            self.log("Commands cancelled: %s." % data, "warn")

    # ================================================================ status / graphs / Wi-Fi label
    def _status_tick(self):
        if self.state == "connected" and self.conn is not None and not self.conn.connected:
            self._ssh_lost()
        st = self.state
        now = time.monotonic()
        connected = st == "connected" and self.conn is not None
        host = self.conn.host if self.conn else ""
        # --- SSH
        ssh_state = {"connected": "ok", "connecting": "wait", "lost": "bad", "switching": "wait"}.get(st, "off")
        self.dots["SSH"].setChecked(st != "disconnected")
        self.dots["SSH"].set(ssh_state, {
            "connected": "Connected to the Pi at %s. Click to disconnect." % host,
            "connecting": "Connecting … Click to cancel.",
            "lost": "Connection lost, reconnecting … Click to stop.",
            "switching": "The Pi is switching Wi-Fi networks …",
        }.get(st, "Not connected. Click to connect (same as the Connect button)."))
        # --- Bridge
        bridge = self.conn.procs.get("bridge") if self.conn else None
        self.dots["Bridge"].setChecked(self.s.start_bridge)
        if not connected or not self.s.start_bridge:
            b, tip = "off", "Drive bridge off."
        elif self._bridge_busy:
            b, tip = "wait", "Starting/stopping the drive bridge …"
        elif bridge is None or not bridge.alive:
            b, tip = "bad", "Drive bridge not running: %s" % (self._proc_failed.get("bridge") or "no ESP32 found")
        elif self.drive.link_ok:
            b, tip = "ok", "Drive bridge running (ESP32 on %s)." % (self.esp32_port or "?")
        else:
            b, tip = "wait", "Drive bridge running, waiting for its reply …"
        action = ("Click to stop it (motors stop first; frees the ESP32's USB port)." if self.s.start_bridge else
                  "Click to start it.")
        self.dots["Bridge"].set(b, "%s\n%s%s" % (tip, action, "" if connected else " Applies at the next Connect."))
        tel = getattr(self, "_last_telemetry", 0)
        self.dots["ESP32"].set("ok" if b == "ok" and now - tel < 1.5 else ("wait" if b == "ok" else "off"),
                               "ESP32 telemetry (wheel speeds) arriving: green = yes. Indicator only.")
        # --- Camera
        age = self.video.last_frame_age
        stream = self.conn.procs.get("stream") if self.conn else None
        camera_busy = now - self._camera_busy_t < 5.0
        self.dots["Camera"].setChecked(self.s.start_camera)
        if not connected or not self.s.start_camera:
            c, tip = "off", "Camera off."
        elif camera_busy:
            c, tip = "bad", "The camera is used by another program on the Pi."
        elif age is not None and age < 2.0:
            c, tip = "ok", "Camera running (%s)." % self._stream_msg
        elif (stream is not None and not stream.alive) or "stream" in self._proc_failed:
            c, tip = "bad", "Camera stream stopped: %s" % self._proc_failed.get("stream", "")
        else:
            c, tip = "wait", "Waiting for the camera: %s" % self._stream_msg
        action = "Click to stop it (frees the camera for other programs)." if self.s.start_camera else \
            "Click to start it."
        self.dots["Camera"].set(c, "%s\n%s%s" % (tip, action, "" if connected else " Applies at the next Connect."))
        # --- YOLO
        self.dots["YOLO"].setChecked(self.s.yolo_enabled)
        self.dots["YOLO"].set(self._yolo_state, "YOLO: %s\nClick to turn it %s." % (
            self.yolo_info.text(), "off" if self.s.yolo_enabled else "on"))
        rtts = list(self.drive.rtts)
        if self.drive.active and rtts and self.drive.link_ok:
            self.rtt_label.setText("RTT %.0f ms (mean %.0f)" % (rtts[-1], sum(rtts) / len(rtts)))
        else:
            self.rtt_label.setText("RTT -")
        if not connected:
            self.wifi_label.setText("Wi-Fi -")
            self.health_label.setText("Pi -")
            self.health_label.setStyleSheet("")
        # --- video area
        if connected:
            info = "camera %.1f fps | shown %.1f fps" % (self.video.stream_fps, self.video.processed_fps)
            if self.video._engine is not None:
                info += " | YOLO %.0f ms, %d objects" % (self.video.inference_ms, self.video.objects)
            self.video_widget.info = info if self.s.start_camera else ""
            if not self.s.start_camera:
                if self.video_widget.message != CAMERA_OFF_TEXT:
                    self.video_widget.clear(CAMERA_OFF_TEXT)
            elif age is None or age > 2.0:
                self.video_widget.clear("No video: %s" % ("the camera is used by another program on the Pi"
                                                          if camera_busy else
                                                          self._stream_msg or "waiting for the camera"))
        else:
            self.video_widget.info = ""
            if st == "disconnected" and not self.video_widget.guide:
                self.video_widget.show_guide()
        self.video_widget.update()
        self.problem_bar.set_problems(self._problems(now, connected, bridge, stream, age, camera_busy))

    def _problems(self, now, connected, bridge, stream, age, camera_busy):
        """What is wrong right now, in plain words, with the fix: [(level, text, button, callback)]."""
        p = []
        st = self.state
        if st == "lost":
            p.append(("error", "Connection to the Pi lost. Driving stopped (the Pi's watchdog stopped the motors). "
                      "Reconnecting …", "Stop trying", lambda: self.disconnect()))
        if self.drive.estopped:
            p.append(("warn", "E-STOP is on: the robot will not move.",
                      "ACTIVATE" if self.estop_btn.isEnabled() else None, self.release))
        if connected:
            h = self._pi_health
            if h.get("undervoltage"):
                p.append(("error", "Pi undervoltage right now: the power supply or battery is too weak. Wi-Fi, USB "
                          "and the camera may drop out.", None, None))
            elif self._undervolt_events:
                p.append(("warn", "The Pi had undervoltage %d time(s) since connecting: check its power supply or "
                          "battery." % self._undervolt_events, "OK", self._clear_undervolt))
            temp = h.get("temp_c")
            if temp is not None and temp >= 80:
                p.append(("error", "The Pi is hot (%.0f °C): it slows itself down. Give it air or a fan." % temp,
                          None, None))
            if self.s.start_bridge and not self._bridge_busy:
                failed = self._proc_failed.get("bridge")
                if failed:
                    p.append(("error", "Drive bridge stopped: %s" % failed, "Restart bridge",
                              lambda: self._start_bridge(True)))
                elif bridge is None:
                    p.append(("warn", "No ESP32 found on the Pi: driving is off. Plug the ESP32 into the Pi; the drive "
                              "bridge then starts by itself.", "Choose port…", self._choose_port_again))
                elif bridge.alive and self.drive.active and not self.drive.link_ok and \
                        now - self._proc_started.get("bridge", now) > 5:
                    p.append(("warn", "No reply from the drive bridge on the Pi (network?).", None, None))
            if self.s.start_camera and not self._camera_busy:
                if camera_busy:
                    p.append(("error", "The camera is used by another program on the Pi (maybe a teammate's).",
                              "Stop the other program…", self._free_camera))
                elif "stream" in self._proc_failed:
                    p.append(("error", "Camera stopped: %s" % self._proc_failed["stream"], "Restart camera",
                              self._start_camera))
                elif (age is None or age > 3) and now - self._proc_started.get("stream", now) > 8:
                    p.append(("warn", "No video from the camera yet: %s" % (self._stream_msg or "waiting"), None, None))
        if self._yolo_state == "bad":
            p.append(("error", "YOLO could not run: %s" % self.yolo_info.text()[:160], "Try again",
                      lambda: self.yolo_check.setChecked(True)))
        return p

    def _clear_undervolt(self):
        self._undervolt_events = 0

    def _graph_tick(self):
        if self.state == "connected":
            self.graphs.add("stream_fps", self.video.stream_fps)
            self.graphs.add("proc_fps", self.video.processed_fps)
        self.graphs.refresh()

    def _pi_poll(self):
        """Every 3 s while connected: Wi-Fi, health, the Pi's addresses and its USB serial devices (one SSH call)."""
        if self.state != "connected" or self.conn is None or self._wifi_busy:
            return
        self._wifi_busy = True
        conn = self.conn

        def done(st):
            self._wifi_busy = False
            if conn is self.conn and self.state == "connected":
                self._on_pi_status(st)

        def fail(e):
            self._wifi_busy = False
        run_task(lambda: conn.pi_status(self.s.wifi_interface), done, fail)

    def _on_pi_status(self, st):
        if st["ssid"]:
            self.wifi_label.setText("Pi Wi-Fi: %s  %s" % (st["ssid"], "%d dBm" % st["dbm"] if st["dbm"] is not None
                                                          else ""))
        else:
            self.wifi_label.setText("Pi Wi-Fi: not connected (via %s)" % self.conn.host)
        # health
        if st["undervoltage"] and not self._pi_health.get("undervoltage"):
            self._undervolt_events += 1
            self.log("Pi undervoltage detected: its power supply or battery is too weak.", "error")
        self._pi_health = st
        temp = st["temp_c"]
        text = "Pi %s" % ("%.0f °C" % temp if temp is not None else "-")
        color = ""
        if st["undervoltage"]:
            text += "  ⚡ undervoltage"
            color = "color:#ff7070;font-weight:bold"
        elif temp is not None and temp >= 80:
            color = "color:#ff7070;font-weight:bold"
        elif temp is not None and temp >= 70:
            color = "color:#f0c060"
        self.health_label.setText(text)
        self.health_label.setStyleSheet(color)
        self.health_label.setToolTip("Pi CPU temperature (it slows itself down above about 80 °C), load %s.\n"
                                     "Undervoltage now: %s; seen %d time(s) since connecting." % (
                                         st["load"] if st["load"] is not None else "-",
                                         {True: "yes", False: "no", None: "unknown"}[st["undervoltage"]],
                                         self._undervolt_events))
        self._learn_addresses(st["addrs"])
        self._check_new_esp32(st["serial"])

    def _learn_addresses(self, addrs):
        """Put the Pi's current Wi-Fi and Tailscale addresses first in the list (the Wi-Fi one changes with DHCP)."""
        new = [a for a in (addrs.get(self.s.wifi_interface), addrs.get("tailscale0")) if a]
        if not new:
            return
        stale = set(self.s.learned_addresses) - set(new)
        merged = new + [a for a in self.s.pi_addresses if a not in new and a not in stale]
        if merged == self.s.pi_addresses and new == self.s.learned_addresses:
            return
        added = [a for a in new if a not in self.s.pi_addresses]
        self.s.pi_addresses = merged
        self.s.learned_addresses = new
        self.s.save()
        current = self.addr.currentText()
        self._fill_addresses()
        self.addr.setCurrentText(current)
        if added:
            self.log("Saved the Pi's current address %s for the next Connect." % ", ".join(added))

    def _check_new_esp32(self, ports):
        """A newly plugged-in ESP32 starts the drive bridge by itself (when the Bridge toggle is on)."""
        current = set(ports)
        previous, self._seen_ports = self._seen_ports, current
        if previous is None or not self.s.start_bridge or self._bridge_busy:
            return
        bridge = self.conn.procs.get("bridge")
        if bridge is not None and bridge.alive:
            return
        new = current - previous
        if not new:
            return
        by_id = [p for p in ports if p.startswith("/dev/serial/by-id/")]
        likely, _ = classify_ports(by_id or ports)
        found = [p for p in likely if p in new] or ([self.s.esp32_port] if self.s.esp32_port in new else [])
        if len(found) == 1:
            self.log("ESP32 plugged in (%s): starting the drive bridge." % found[0], "ok")
            self._start_bridge(interactive=False, port=found[0])
        else:
            self.log("A USB device was plugged into the Pi: %s. Use 'Choose port…' if it is the ESP32."
                     % ", ".join(sorted(new)), "warn")

    # ================================================================ video / YOLO
    def _show_frame(self):
        rgb, _ = self.video.latest()
        if rgb is not None and self.state == "connected":
            self.video_widget.set_frame(rgb)

    def _on_video_status(self, kind, text):
        if kind == "stream":
            self._stream_msg = text
        elif kind == "yolo":
            self._yolo_state = "off" if text == "off" else ("wait" if "loading" in text else "ok")
            self.yolo_info.setStyleSheet("")
            self.yolo_info.setText(text)
            if self._yolo_state == "ok":
                self.log("YOLO " + text, "ok")
        elif kind == "yolo_error":
            self._yolo_state = "bad"
            self.yolo_info.setStyleSheet("color:#ff7070")
            self.yolo_info.setText(text)
            self.log("YOLO error: " + text, "error")
            self.yolo_check.blockSignals(True)
            self.yolo_check.setChecked(False)
            self.yolo_check.blockSignals(False)
            self.s.yolo_enabled = False
            self.video.set_yolo(None)
        elif kind == "record":
            self.log(text, "ok" if text.startswith("Recording saved") else "error")

    def _yolo_cfg(self):
        return {"weights": self.s.yolo_weights or default_weights(), "device": self.s.yolo_device,
                "conf": self.s.yolo_conf, "tracker": self.s.yolo_tracker}

    def _yolo_toggled(self, on):
        self.s.yolo_enabled = on
        self.s.save()
        if on:
            self._yolo_state = "wait"
            self.yolo_info.setStyleSheet("")
            self.yolo_info.setText("starts with the video" if self.state != "connected" else "loading model ...")
        self.video.set_yolo(self._yolo_cfg() if on else None)

    def _yolo_option_changed(self, _=None):
        self.s.yolo_tracker = self.tracker_combo.currentText()
        self.s.yolo_device = self.device_combo.currentText()
        self.s.save()
        if self.s.yolo_enabled:
            self.video.set_yolo(self._yolo_cfg())

    def _conf_changed(self, v):
        self.s.yolo_conf = round(v, 2)
        self.s.save()
        self.video.set_conf(self.s.yolo_conf)

    def _pick_weights(self):
        path, _ = QFileDialog.getOpenFileName(self, "YOLO weights", os.path.dirname(self.s.yolo_weights or ""),
                                              "PyTorch weights (*.pt);;All files (*)")
        if path:
            self._set_weights(os.path.normpath(path))

    def _set_weights(self, path):
        self.s.yolo_weights = path
        self.weights_edit.setText(path)
        self.s.save()
        if self.s.yolo_enabled:
            self.video.set_yolo(self._yolo_cfg())

    def _boxes_toggled(self, on):
        self.s.record_with_boxes = on
        self.s.save()

    def _media_path(self, ext):
        os.makedirs(self.s.record_dir, exist_ok=True)
        return os.path.join(self.s.record_dir, "RAPTOR_%s.%s" % (time.strftime("%Y%m%d_%H%M%S"), ext))

    def _toggle_record(self, on):
        if on:
            try:
                path = self._media_path("mp4")
                self.video.start_recording(path, self.s.record_with_boxes)
            except Exception as e:  # noqa: BLE001
                self.record_action.setChecked(False)
                QMessageBox.warning(self, "Record", "Cannot record: %s" % e)
                return
            self.video_widget.recording = True
            self.log("Recording to %s" % path)
        else:
            self.video_widget.recording = False
            run_task(self.video.stop_recording)

    def _screenshot(self):
        try:
            path = self._media_path("png")
            self.video.screenshot(path, self.s.record_with_boxes)
            self.log("Screenshot saved: %s" % path, "ok")
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Screenshot", "Cannot save a screenshot: %s" % e)

    def _open_record_dir(self):
        os.makedirs(self.s.record_dir, exist_ok=True)
        os.startfile(self.s.record_dir)

    # ================================================================ settings / key login
    def _open_settings(self):
        old = (self.s.max_power, self.s.start_ramp_s)
        dlg = SettingsDialog(self, self.s, self._key_setup)
        if dlg.exec():
            self._fill_addresses()
            self.power_slider.setRange(5, self.s.max_power)
            self.drive.max_power = self.s.max_power
            if (self.s.max_power, self.s.start_ramp_s) != old:
                self.log("Max wheel power %d %%, start ramp %s. The bridge on the Pi uses them after Pi > Restart Pi "
                         "programs." % (self.s.max_power, "%g s" % self.s.start_ramp_s if self.s.start_ramp_s else "off"))
            self.log("Settings saved.")

    def _key_setup(self, parent):
        if isinstance(parent, SettingsDialog):
            self.s.ssh_key = parent.key.text().strip()
        hosts = self._candidates()
        host, ok = QInputDialog.getItem(parent, "Set up key login", "Which Pi address can you reach now?",
                                        hosts, 0, True)
        if not ok or not host.strip():
            return
        pw, ok = QInputDialog.getText(
            parent, "Set up key login",
            "This creates an SSH key on this PC if there is none (%s),\nlogs in to %s@%s once with the Pi "
            "password and authorises the key.\nThe password is not saved.\n\nPi password:"
            % (self.s.ssh_key, self.s.ssh_user, host), QLineEdit.Password)
        if not ok:
            return
        self.log("Setting up key login on %s ..." % host)

        def done(pub):
            self.s.save()
            self.log("Key login works for %s@%s." % (self.s.ssh_user, host), "ok")
            QMessageBox.information(parent, "Set up key login", "Done: this PC can now log in to the Pi with its key.")

        def fail(e):
            self.log("Key setup failed: %s" % e, "error")
            QMessageBox.warning(parent, "Set up key login", str(e))
        run_task(lambda: install_key(self.s, host.strip(), pw), done, fail)

    # ================================================================ Pi Wi-Fi
    def _open_wifi(self):
        if self.state != "connected" or not self.conn:
            QMessageBox.information(self, "Pi Wi-Fi", "Connect to the Pi first.")
            return
        WifiDialog(self, self.conn, self.s, self._begin_wifi_switch).exec()

    def _begin_wifi_switch(self, net_id, ssid, old_ssid, password):
        conn = self.conn
        self.log("Switching the Pi's Wi-Fi from %s to %s ..." % (old_ssid, ssid))
        self._set_state("switching")
        self.drive.stop()
        self.pressed.clear()

        def work():
            self.video.stop()
            conn.stop_process("bridge")
            conn.stop_process("stream")
            files = start_switch(conn, password, net_id, self.s.wifi_revert_s)
            host = conn.host
            conn.close()
            return files, host
        run_task(work, lambda r: self._switch_started(r, ssid, old_ssid), self._switch_failed)

    def _switch_failed(self, e):
        self.log("Wi-Fi switch failed: %s" % e, "error")
        QMessageBox.warning(self, "Pi Wi-Fi", str(e))
        conn, self.conn = self.conn, None
        if conn and conn.connected:
            self._run_connect(lambda: self._prepare(conn), silent=True)
        else:
            self._set_state("lost")
            self._reconnect_timer.start(2000)

    def _switch_started(self, result, ssid, old_ssid):
        (state_file, confirm_file), host = result
        self.conn = None
        self._switch = {"state_file": state_file, "confirm_file": confirm_file, "ssid": ssid, "old": old_ssid,
                        "host": host, "deadline": time.monotonic() + self.s.wifi_revert_s + 45, "conn": None,
                        "busy": False, "confirmed": False, "phase": "joining"}
        self.log("The Pi is joining %s. Connect this laptop to %s too (or keep the Ethernet cable plugged in). "
                 "If the Pi's new address is not in the list, type it into the Pi address box." % (ssid, ssid), "warn")
        self._switch_timer.start(2000)
        self._switch_tick()

    def _switch_hosts(self):
        sw = self._switch
        a = self.addr.currentText().strip()
        typed = [a] if a and a != AUTO_ADDRESS else []
        return list(dict.fromkeys(typed + [sw["host"]] + list(self.s.pi_addresses)))

    def _switch_tick(self):
        sw = self._switch
        if sw is None:
            self._switch_timer.stop()
            return
        left = sw["deadline"] - time.monotonic()
        self.video_widget.clear("The Pi is switching to %s (%s)\n\nConnect this laptop to %s, or use the cable.\n"
                                "Giving up in %d s." % (sw["ssid"], sw["phase"], sw["ssid"], max(0, left)))
        if left <= 0:
            self._switch_finish(None, timeout=True)
            return
        if sw["busy"]:
            return
        sw["busy"] = True
        hosts = self._switch_hosts()

        def work():
            conn = sw["conn"]
            if conn is None or not conn.connected:
                sw["conn"] = None
                conn = connect_any(self.s, hosts, self._passphrase, timeout=3.0)
                sw["conn"] = conn
            st = read_state(conn, sw["state_file"])
            if st and st.get("phase") == "waiting_confirm" and not sw["confirmed"]:
                conn.write_file(sw["confirm_file"], "ok\n")
                sw["confirmed"] = True
            return st

        def done(st):
            sw["busy"] = False
            if self._switch is not sw:
                return
            phase = (st or {}).get("phase", "joining")
            sw["phase"] = phase
            if phase == "done":
                self._switch_finish(st)
            elif phase == "reverted":
                self._switch_finish(st)

        def fail(e):
            sw["busy"] = False
        run_task(work, done, fail)

    def _switch_finish(self, st, timeout=False):
        sw, self._switch = self._switch, None
        self._switch_timer.stop()
        conn = sw.get("conn") if sw else None
        if timeout:
            if conn:
                conn.close()
            self._set_state("disconnected")
            self.video_widget.show_guide()
            msg = ("Could not reach the Pi after the switch to %s. If the app did not confirm, the Pi goes back to "
                   "%s by itself. Connect again once this laptop is on the same network as the Pi."
                   % (sw["ssid"], sw["old"]))
            self.log(msg, "error")
            QMessageBox.warning(self, "Pi Wi-Fi", msg)
            return
        if st.get("phase") == "done":
            self.log("The Pi is now on %s (IP %s), reached via %s." % (st.get("ssid"), st.get("ip"), conn.host), "ok")
        else:
            self.log("The Pi went back to %s: %s" % (st.get("previous_ssid") or sw["old"], st.get("reason")), "warn")
            QMessageBox.warning(self, "Pi Wi-Fi", "The Pi went back to %s.\n\nReason: %s"
                                % (st.get("previous_ssid") or sw["old"], st.get("reason")))
        self._run_connect(lambda: self._prepare(conn), silent=True)

    # ================================================================ close
    def closeEvent(self, ev):
        pos = self.position or None
        if pos is not None and pos.live_running and not getattr(self, "_closing_position", False):
            # Mehmet Ali's program on the Pi reads the UWB tag and the IMU: stop it (and copy new recordings) first
            if QMessageBox.question(
                    self, "Close", "The position system is running on the Pi. Stop it and copy new recordings, "
                    "then close?\n(A recording still running is closed as incomplete.)") != QMessageBox.Yes:
                ev.ignore()
                return
            self._closing_position = True
            self.setEnabled(False)
            self.statusBar().showMessage("Stopping the position system on the Pi ...")
            pos.stop_live(on_done=self.close)
            ev.ignore()
            return
        if pos is not None:
            pos.shutdown_local()
        self.s.pi_address = self.addr.currentText().strip() or AUTO_ADDRESS
        self.s.save()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.drive.stop()
            for tm in self._timers:
                tm.stop()
            if self.video.recording:
                self.video.stop_recording()
            self.video.stop()
            if self.conn:
                self.conn.close()
            if self._switch and self._switch.get("conn"):
                self._switch["conn"].close()
        finally:
            QApplication.restoreOverrideCursor()
        ev.accept()
