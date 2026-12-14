"""Settings, help, add-hotspot and key-login dialogs."""
import os
import shlex
import shutil
import subprocess

import paramiko
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox,
                               QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from .. import APP_NAME, APP_VERSION
from ..ssh_link import PiConnection, SSHError
from ..wifi import validate_hotspot


def _browse_row(edit, on_click):
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(edit, 1)
    b = QPushButton("...")
    b.setFixedWidth(32)
    b.clicked.connect(on_click)
    lay.addWidget(b)
    return w


class SettingsDialog(QDialog):
    def __init__(self, parent, s, on_key_setup):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(560)
        self.s = s
        tabs = QTabWidget()

        def page(title):
            w = QWidget()
            form = QFormLayout(w)
            form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
            tabs.addTab(w, title)
            return form

        def row(form, label, widget, tip):
            widget.setToolTip(tip)
            lbl = QLabel(label)
            lbl.setToolTip(tip)
            form.addRow(lbl, widget)

        # ---- Connection
        f = page("Connection")
        self.addresses = QPlainTextEdit("\n".join(s.pi_addresses))
        self.addresses.setFixedHeight(90)
        row(f, "Pi addresses", self.addresses,
            "One per line. 'Auto (try all)' tries all of them at the same time. After connecting, the app adds the "
            "Pi's current Wi-Fi and Tailscale addresses at the top by itself.")
        self.user = QLineEdit(s.ssh_user)
        row(f, "SSH user", self.user, "User name on the Pi (raptor)")
        self.key = QLineEdit(s.ssh_key)
        row(f, "SSH key file", _browse_row(self.key, self._pick_key),
            "Your private SSH key. 'Set up key login' creates one and authorises it on the Pi.")
        kb = QPushButton("Set up key login on the Pi...")
        kb.setToolTip("Once per PC: log in with the Pi password and authorise this PC's key (password not saved)")
        kb.clicked.connect(lambda: on_key_setup(self))
        f.addRow("", kb)
        self.ssh_port = self._spin(s.ssh_port, 1, 65535)
        row(f, "SSH port", self.ssh_port, "Normally 22")
        self.remote_dir = QLineEdit(s.remote_dir)
        row(f, "Folder on the Pi (in home)", self.remote_dir,
            "Where the app copies its Pi scripts (pi_bridge.py, start_stream.sh, wifi_helper.py)")

        # ---- Driving
        f = page("Driving")
        self.start_bridge = QCheckBox("Start the drive bridge at Connect")
        self.start_bridge.setChecked(s.start_bridge)
        self.start_bridge.setToolTip("Same as the 'Bridge' toggle in the top bar")
        f.addRow(self.start_bridge)
        self.esp32 = QLineEdit(s.esp32_port)
        self.esp32.setPlaceholderText("automatic (never the UWB J-Link)")
        row(f, "ESP32 serial port", self.esp32,
            "Leave empty: the app picks the ESP32's USB serial device itself and never the UWB board's J-Link")
        self.udp_port = self._spin(s.udp_port, 1, 65535)
        row(f, "Drive UDP port", self.udp_port, "Port of pi_bridge.py on the Pi (5005)")
        self.watchdog = QDoubleSpinBox()
        self.watchdog.setRange(0.2, 2.0)
        self.watchdog.setSingleStep(0.1)
        self.watchdog.setSuffix(" s")
        self.watchdog.setValue(s.watchdog_s)
        row(f, "Watchdog", self.watchdog, "The Pi stops the motors when no command arrives for this long")
        self.max_power = self._spin(s.max_power, 5, 100, " %")
        row(f, "Max wheel power", self.max_power,
            "Upper limit for the power slider and text commands (Test 9: 1 % = 4.5 rpm; 60 % = 270 rpm).")
        self.ramp = QDoubleSpinBox()
        self.ramp.setRange(0.0, 5.0)
        self.ramp.setSingleStep(0.25)
        self.ramp.setDecimals(2)
        self.ramp.setSuffix(" s")
        self.ramp.setSpecialValueText("off")
        self.ramp.setValue(s.start_ramp_s)
        row(f, "Start ramp (0 → 100 %)", self.ramp,
            "Against wheel spin: starting, speeding up and changing direction rise to the new power over this time\n"
            "(1.5 s: 0 → 30 % in 0.45 s). A direction change ramps down to 0 first. Stops are always immediate.\n"
            "0 = off. The bridge on the Pi uses it after Pi > Restart Pi programs.")
        self.cmd_max = QDoubleSpinBox()
        self.cmd_max.setRange(1, 600)
        self.cmd_max.setSuffix(" s")
        self.cmd_max.setValue(s.command_max_s)
        row(f, "Longest text command", self.cmd_max, "A text command such as '5 f30' may last at most this long")

        # ---- Video
        f = page("Video")
        self.start_camera = QCheckBox("Start the camera at Connect")
        self.start_camera.setChecked(s.start_camera)
        self.start_camera.setToolTip("Same as the 'Camera' toggle in the top bar")
        f.addRow(self.start_camera)
        self.stream_port = self._spin(s.stream_port, 1, 65535)
        row(f, "Camera TCP port", self.stream_port, "Port of start_stream.sh on the Pi (8888)")
        self.bitrate = QDoubleSpinBox()
        self.bitrate.setRange(0.5, 8.0)
        self.bitrate.setSingleStep(0.5)
        self.bitrate.setSuffix(" Mbit/s")
        self.bitrate.setValue(s.stream_bitrate / 1e6)
        row(f, "Camera bitrate", self.bitrate, "H.264 bitrate. meturoam limits each device to about 8 Mbit/s.")
        self.record_dir = QLineEdit(s.record_dir)
        row(f, "Recordings folder", _browse_row(self.record_dir, self._pick_dir),
            "MP4 recordings (F9), screenshots (F12) and position recordings go here")

        # ---- Pi Wi-Fi
        f = page("Pi Wi-Fi")
        self.iface = QLineEdit(s.wifi_interface)
        row(f, "Pi Wi-Fi interface", self.iface, "Normally wlan0")
        self.revert = self._spin(s.wifi_revert_s, 30, 600, " s")
        row(f, "Switch-back after", self.revert,
            "After a Wi-Fi switch, the Pi goes back to the old network if the app has not reconnected within this time")

        note = QLabel("Port, folder and watchdog changes apply at the next Connect.")
        note.setStyleSheet("color:#999")
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addWidget(note)
        lay.addWidget(bb)

    @staticmethod
    def _spin(value, lo, hi, suffix=""):
        sp = QSpinBox()
        sp.setRange(lo, hi)
        sp.setValue(value)
        if suffix:
            sp.setSuffix(suffix)
        return sp

    def _pick_key(self):
        path, _ = QFileDialog.getOpenFileName(self, "SSH private key", os.path.dirname(self.key.text()) or
                                              os.path.expanduser("~/.ssh"))
        if path:
            self.key.setText(os.path.normpath(path))

    def _pick_dir(self):
        path = QFileDialog.getExistingDirectory(self, "Recordings folder", self.record_dir.text())
        if path:
            self.record_dir.setText(os.path.normpath(path))

    def _accept(self):
        addrs = [a.strip() for a in self.addresses.toPlainText().splitlines() if a.strip()]
        if not addrs:
            QMessageBox.warning(self, "Settings", "Enter at least one Pi address.")
            return
        s = self.s
        s.pi_addresses = addrs
        s.ssh_user = self.user.text().strip() or "raptor"
        s.ssh_key = self.key.text().strip()
        s.ssh_port = self.ssh_port.value()
        s.remote_dir = self.remote_dir.text().strip().strip("/") or "raptor_app"
        s.udp_port = self.udp_port.value()
        s.stream_port = self.stream_port.value()
        s.stream_bitrate = int(self.bitrate.value() * 1e6)
        s.esp32_port = self.esp32.text().strip()
        s.start_bridge = self.start_bridge.isChecked()
        s.start_camera = self.start_camera.isChecked()
        s.watchdog_s = self.watchdog.value()
        s.max_power = self.max_power.value()
        s.start_ramp_s = self.ramp.value()
        s.drive_power = min(s.drive_power, s.max_power)
        s.command_max_s = self.cmd_max.value()
        s.record_dir = self.record_dir.text().strip()
        s.wifi_interface = self.iface.text().strip() or "wlan0"
        s.wifi_revert_s = self.revert.value()
        s.save()
        self.accept()


class AddHotspotDialog(QDialog):
    def __init__(self, parent, ssid=""):
        super().__init__(parent)
        self.setWindowTitle("Add a hotspot to the Pi")
        form = QFormLayout()
        self.ssid = QLineEdit(ssid)
        form.addRow("Network name (SSID)", self.ssid)
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        form.addRow("Password", self.pw)
        show = QCheckBox("Show password")
        show.toggled.connect(lambda on: self.pw.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
        form.addRow("", show)
        self.prefer = QCheckBox("Prefer this network over the others when the Pi starts")
        form.addRow("", self.prefer)
        info = QLabel("WPA2/WPA3 password networks (phone hotspots). The Pi stores only the derived WPA key, "
                      "not the password. Adding does not switch: use Switch afterwards.")
        info.setWordWrap(True)
        info.setStyleSheet("color:#999")
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(info)
        lay.addWidget(bb)

    def _accept(self):
        err = validate_hotspot(self.ssid.text(), self.pw.text())
        if err:
            QMessageBox.warning(self, "Add hotspot", err)
            return
        self.accept()


HELP_HTML = """
<h3>Driving</h3>
<table cellspacing=4>
<tr><td><b>W / S</b></td><td>forward / backward (hold)</td></tr>
<tr><td><b>A / D</b></td><td>turn left / right; alone: spin in place</td></tr>
<tr><td><b>Up / Down</b></td><td>W/A/S/D power +5 % / -5 % (or the slider)</td></tr>
<tr><td><b>Space</b></td><td><b>E-STOP</b> (latched; Space only ever stops)</td></tr>
<tr><td><b>R</b></td><td>activate again after an E-STOP</td></tr>
</table>
<p>The big button is <b>E-STOP</b> (red) while the robot may drive and <b>ACTIVATE</b> (green) while it is stopped.
After an E-STOP, ACTIVATE ignores clicks for 1 s, so a double-click cannot restart the robot.</p>
<p>W/A/S/D work when the video has the keyboard (green frame). Click the video to give it the keyboard;
while you type in a text box they are off. The robot stops when you release the keys, when the window loses
focus, when the app freezes, and (on the Pi) 0.5 s after the last command.</p>
<h3>Text commands</h3>
<p><code>&lt;seconds&gt; &lt;f|b&gt;&lt;power&gt;</code> &mdash; e.g. <code>5 f30</code> = 5 s forward at 30 %,
<code>3 b20</code> = 3 s backward at 20 %. Several in one line: <code>5 f30, 2 b20</code>.
Commands queue up and run in order. A .txt file can hold one or more commands per line; <code>#</code> starts
a comment. Turns (r/l) are not supported yet.</p>
<p>W/A/S/D, Stop, E-STOP or a lost link cancel the running command and empty the queue.</p>
<h3>Other keys</h3>
<p>F9 record video &middot; F12 screenshot &middot; Ctrl+K connect &middot; F1 this help</p>
"""


class HelpDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Keys and commands")
        self.resize(560, 520)
        tb = QTextBrowser()
        tb.setHtml(HELP_HTML + "<p style='color:#888'>%s %s</p>" % (APP_NAME, APP_VERSION))
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(tb)
        lay.addWidget(bb)


# ---------------------------------------------------------------- key login setup

def ensure_key(path):
    """Create an SSH key pair at path if there is none. Returns the public key line."""
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        keygen = shutil.which("ssh-keygen") or r"C:\Windows\System32\OpenSSH\ssh-keygen.exe"
        comment = "raptor-ground-station@%s" % os.environ.get("COMPUTERNAME", "pc")
        if os.path.exists(keygen):
            subprocess.run([keygen, "-q", "-t", "ed25519", "-N", "", "-C", comment, "-f", path], check=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            key = paramiko.RSAKey.generate(3072)
            key.write_private_key_file(path)
            with open(path + ".pub", "w") as f:
                f.write("%s %s %s\n" % (key.get_name(), key.get_base64(), comment))
    pub = path + ".pub"
    if os.path.exists(pub):
        with open(pub, encoding="utf-8") as f:
            return f.read().strip()
    key = paramiko.PKey.from_path(path)
    return "%s %s raptor-ground-station" % (key.get_name(), key.get_base64())


def install_key(settings, host, password):
    """Log in with the password once and add this PC's public key to ~/.ssh/authorized_keys on the Pi."""
    pub = ensure_key(settings.ssh_key)
    conn = PiConnection(settings)
    saved_key, settings.ssh_key = settings.ssh_key, ""
    try:
        conn.connect(host, password=password)
    finally:
        settings.ssh_key = saved_key
    try:
        q = shlex.quote(pub)
        code, out, err = conn.run("umask 077; mkdir -p ~/.ssh && touch ~/.ssh/authorized_keys && "
                                  "(grep -qxF %s ~/.ssh/authorized_keys || echo %s >> ~/.ssh/authorized_keys)" % (q, q))
        if code != 0:
            raise SSHError("Could not add the key: %s" % (err or out))
    finally:
        conn.close()
    test = PiConnection(settings)
    test.connect(host)          # must work with the key now
    test.close()
    return pub
