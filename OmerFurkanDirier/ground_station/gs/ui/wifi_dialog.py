"""Pi Wi-Fi dialog: saved networks, networks in range, add/remove hotspots, switch (with automatic switch-back).

The sudo password is asked the first time it is needed and kept only while this dialog is open.
"""
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from ..ssh_link import SudoPasswordError
from ..wifi import helper, wpa_psk
from .common import run_task
from .dialogs import AddHotspotDialog


def _table(headers):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.verticalHeader().setVisible(False)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    return t


class WifiDialog(QDialog):
    def __init__(self, parent, conn, settings, on_switch):
        super().__init__(parent)
        self.setWindowTitle("Pi Wi-Fi")
        self.resize(720, 620)
        self.conn = conn
        self.s = settings
        self.on_switch = on_switch
        self._pw = None
        self._busy = False
        self._saved = []
        self._scan = []
        self._status = {}

        self.status = QLabel("Current network: -")
        self.status.setStyleSheet("font-weight:bold")
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.refresh)
        top = QHBoxLayout()
        top.addWidget(self.status, 1)
        top.addWidget(self.refresh_btn)

        self.saved = _table(["ID", "Name", "Saved in", "Priority", "State"])
        self.switch_btn = QPushButton("Switch the Pi to selected network...")
        self.switch_btn.clicked.connect(self._switch)
        self.remove_btn = QPushButton("Remove hotspot")
        self.remove_btn.clicked.connect(self._remove)
        row1 = QHBoxLayout()
        row1.addWidget(self.switch_btn)
        row1.addWidget(self.remove_btn)
        row1.addStretch(1)

        self.inrange = _table(["Name", "Signal", "Band", "Security"])
        self.add_sel_btn = QPushButton("Add selected as hotspot...")
        self.add_sel_btn.clicked.connect(lambda: self._add(selected=True))
        self.add_btn = QPushButton("Add hotspot by name...")
        self.add_btn.clicked.connect(lambda: self._add(selected=False))
        row2 = QHBoxLayout()
        row2.addWidget(self.add_sel_btn)
        row2.addWidget(self.add_btn)
        row2.addStretch(1)

        self.progress = QLabel("")
        self.progress.setStyleSheet("color:#bbb")
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        bottom = QHBoxLayout()
        bottom.addWidget(self.progress, 1)
        bottom.addWidget(close)

        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(QLabel("Networks saved on the Pi"))
        lay.addWidget(self.saved, 1)
        lay.addLayout(row1)
        lay.addWidget(QLabel("Networks the Pi can see"))
        lay.addWidget(self.inrange, 1)
        lay.addLayout(row2)
        lay.addLayout(bottom)
        self._buttons = [self.refresh_btn, self.switch_btn, self.remove_btn, self.add_sel_btn, self.add_btn]

    def showEvent(self, ev):
        super().showEvent(ev)
        if not self._saved and not self._busy:
            self.refresh()

    def closeEvent(self, ev):
        self._pw = None
        super().closeEvent(ev)

    def reject(self):
        self._pw = None
        super().reject()

    # ------------------------------------------------------------ helpers
    def _password(self):
        if self._pw is None:
            pw, ok = QInputDialog.getText(self, "sudo password",
                                          "sudo password of %s on the Pi\n(used only while this window is open, "
                                          "never saved):" % self.s.ssh_user, QLineEdit.Password)
            if not ok:
                return None
            self._pw = pw
        return self._pw

    def _set_busy(self, text):
        self._busy = bool(text)
        self.progress.setText(text or "")
        for b in self._buttons:
            b.setEnabled(not self._busy)

    def _run(self, text, fn, on_done):
        pw = self._password()
        if pw is None:
            return
        self._set_busy(text)

        def done(result):
            self._set_busy(None)
            on_done(result)

        def fail(e):
            self._set_busy(None)
            if isinstance(e, SudoPasswordError):
                self._pw = None
                QMessageBox.warning(self, "Pi Wi-Fi", "Wrong sudo password. Try again.")
            else:
                QMessageBox.warning(self, "Pi Wi-Fi", str(e))
        run_task(lambda: fn(pw), done, fail)

    # ------------------------------------------------------------ refresh
    def refresh(self):
        def work(pw):
            st = helper(self.conn, pw, "status")
            lst = helper(self.conn, pw, "list")
            scan = helper(self.conn, pw, "scan", timeout=60)
            return st, lst, scan
        self._run("Reading networks (scan takes about 5 s) ...", work, self._fill)

    def _fill(self, result):
        st, lst, scan = result
        self._status = st
        sig = ("%d dBm" % st["signal_dbm"]) if st.get("signal_dbm") is not None else "-"
        self.status.setText("Current network: %s   (IP %s, signal %s, state %s)"
                            % (st.get("ssid") or "-", st.get("ip") or "-", sig, st.get("wpa_state") or "-"))
        self._saved = lst["networks"]
        self.saved.setRowCount(len(self._saved))
        for r, n in enumerate(self._saved):
            state = "connected" if n["current"] else ("disabled" if n["disabled"] else "")
            for c, v in enumerate([str(n["id"]), n["ssid"], n["source"], str(n.get("priority", 0)), state]):
                it = QTableWidgetItem(v)
                if n["current"]:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                self.saved.setItem(r, c, it)
        self._scan = scan["networks"]
        self.inrange.setRowCount(len(self._scan))
        for r, n in enumerate(self._scan):
            for c, v in enumerate([n["ssid"], "%d dBm" % n["signal_dbm"], n["band"], n["security"]]):
                self.inrange.setItem(r, c, QTableWidgetItem(v))

    def _selected(self, table, rows):
        sel = table.selectionModel().selectedRows()
        if not sel:
            return None
        i = sel[0].row()
        return rows[i] if i < len(rows) else None

    # ------------------------------------------------------------ actions
    def _switch(self):
        net = self._selected(self.saved, self._saved)
        if not net:
            QMessageBox.information(self, "Switch", "Select a network in the upper list first.")
            return
        if net["current"]:
            QMessageBox.information(self, "Switch", "The Pi is already on %s." % net["ssid"])
            return
        old = self._status.get("ssid") or "the current network"
        msg = ("The Pi will leave <b>%s</b> and join <b>%s</b>.<ul>"
               "<li>Connect this laptop to <b>%s</b> too (or keep the Ethernet cable plugged in), "
               "so the app can reach the Pi again.</li>"
               "<li>The app stops driving and the camera, then reconnects by itself.</li>"
               "<li>If the app cannot reach the Pi within %d s, the Pi switches back to <b>%s</b> by itself.</li>"
               "</ul>Continue?" % (old, net["ssid"], net["ssid"], self.s.wifi_revert_s, old))
        if QMessageBox.question(self, "Switch the Pi's Wi-Fi", msg) != QMessageBox.Yes:
            return
        pw = self._password()
        if pw is None:
            return
        self.on_switch(net["id"], net["ssid"], old, pw)
        self._pw = None
        self.accept()

    def _remove(self):
        net = self._selected(self.saved, self._saved)
        if not net:
            QMessageBox.information(self, "Remove", "Select a network in the upper list first.")
            return
        if net["source"] != "app hotspot":
            QMessageBox.information(self, "Remove", "Only hotspots added from this app can be removed here. "
                                    "%s is in the Pi's main Wi-Fi configuration." % net["ssid"])
            return
        if net["current"]:
            QMessageBox.information(self, "Remove", "The Pi is connected to %s now. Switch to another network "
                                    "first." % net["ssid"])
            return
        if QMessageBox.question(self, "Remove", "Remove the hotspot %s from the Pi?" % net["ssid"]) != QMessageBox.Yes:
            return
        self._run("Removing ...", lambda pw: helper(self.conn, pw, "remove", "--ssid-hex", net["ssid_hex"]),
                  lambda r: self.refresh())

    def _add(self, selected):
        ssid = ""
        if selected:
            net = self._selected(self.inrange, self._scan)
            if not net:
                QMessageBox.information(self, "Add hotspot", "Select a network in the lower list first.")
                return
            if net["security"] in ("enterprise", "open", "WEP"):
                QMessageBox.information(self, "Add hotspot", "%s uses %s security. Only password (WPA2/WPA3) "
                                        "networks can be added here." % (net["ssid"], net["security"]))
                return
            ssid = net["ssid"]
        dlg = AddHotspotDialog(self, ssid)
        if dlg.exec() != QDialog.Accepted:
            return
        ssid, passphrase, prefer = dlg.ssid.text(), dlg.pw.text(), dlg.prefer.isChecked()
        psk = wpa_psk(ssid, passphrase)
        self._run("Checking the Pi's Wi-Fi setup ...", lambda pw: helper(self.conn, pw, "setup-check"),
                  lambda info: self._add_after_check(info, ssid, psk, prefer))

    def _add_after_check(self, info, ssid, psk, prefer):
        runtime_only = False
        if not info.get("override"):
            if QMessageBox.question(
                    self, "Add hotspot",
                    "The Pi's Wi-Fi service has no drop-in override with wpa_supplicant (the setup this app expects), "
                    "so the hotspot cannot be saved for the next boot.\n\nAdd it only until the Pi restarts?") \
                    != QMessageBox.Yes:
                return
            runtime_only = True
        elif info.get("needs_setup"):
            msg = ("<p>The first hotspot needs a <b>one-time change</b> to the Pi's Wi-Fi service "
                   "(Mehmet Ali's setup):</p><p><code>-I%s</code> is added to ExecStart in<br><code>%s</code></p>"
                   "<p>Current line:<br><code>%s</code></p>"
                   "<p>A backup is made in /var/backups/raptor-app/ first. Hotspots then go to %s; "
                   "the main file %s is never written. Tell Mehmet Ali about it.</p><p>Continue?</p>"
                   % (info["hotspots_file"], info["override"], (info.get("exec_start") or "").replace("<", "&lt;"),
                      info["hotspots_file"], info.get("main_conf") or "-"))
            if QMessageBox.question(self, "One-time change on the Pi", msg) != QMessageBox.Yes:
                return
        args = ["add", "--ssid-hex", ssid.encode("utf-8").hex(), "--psk-hex", psk]
        if prefer:
            args.append("--prefer")
        if runtime_only:
            args.append("--runtime-only")

        def done(r):
            text = "%s was added (network ID %s)." % (ssid, r.get("id"))
            if r.get("setup_change"):
                text += "\n\nOne-time change: " + r["setup_change"]
            if not r.get("saved"):
                text += "\n\nIt is not saved: it is gone after the Pi restarts."
            QMessageBox.information(self, "Add hotspot", text)
            self.refresh()
        self._run("Adding %s ..." % ssid, lambda pw: helper(self.conn, pw, *args), done)
