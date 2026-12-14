"""Odometry panel: the robot's position from the wheel encoders, as the ESP32 (Test 9 sketch) reports it.

The ESP32 does the encoder maths itself and prints x / y / angle / path in its status line every 500 ms;
pi_bridge.py forwards that line (T,<line>) and gs/telemetry.py parses it. This panel only shows the numbers
and draws the path, the same way the phone page in test9_odometri.ino does:
x = forward, y = left (cm), angle 0 = the way the robot faced at the last reset, positive = turned left.
Grid square = 50 cm, + = start point, yellow triangle = robot. The view zooms out as the path grows.
"""
import math

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

MAX_POINTS = 3000      # same limit as the phone page
MIN_STEP_CM = 1.0      # store a new path point only after the robot moved this far
GRID_CM = 50.0


class OdometryMap(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.path = []                 # [(x_cm, y_cm), ...]
        self.pose = None               # (x_cm, y_cm, heading_deg)
        self.setMinimumSize(200, 200)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(230)
        self.setToolTip("Path from the wheel encoders. Square = 50 cm, + = start, triangle = robot (points forward).\n"
                        "Up = forward (x), left = y. Wheel slip is not seen, so the error grows with distance.")

    def add(self, x, y, heading):
        self.pose = (x, y, heading)
        if not self.path or math.hypot(self.path[-1][0] - x, self.path[-1][1] - y) > MIN_STEP_CM:
            self.path.append((x, y))
            if len(self.path) > MAX_POINTS:
                del self.path[0]
        self.update()

    def clear(self):
        self.path = []
        self.pose = None
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        side = min(self.width(), self.height())
        ox, oy = (self.width() - side) / 2.0, (self.height() - side) / 2.0
        p.fillRect(int(ox), int(oy), side, side, QColor("#11161b"))
        m = side / 2.0
        r = 100.0                                          # cm shown from the centre to the edge, at least
        pts = self.path + ([self.pose[:2]] if self.pose else [])
        for px, py in pts:
            r = max(r, abs(px) + 30, abs(py) + 30)
        k = (m - 7) / r                                    # pixels per cm

        def to_screen(px, py):                             # x forward = up, y left = left
            return QPointF(ox + m - py * k, oy + m - px * k)

        # grid, centred on the start point
        p.setPen(QPen(QColor("#243039"), 1))
        step = GRID_CM * k
        g = m % step
        while g < side:
            p.drawLine(QPointF(ox + g, oy), QPointF(ox + g, oy + side))
            p.drawLine(QPointF(ox, oy + g), QPointF(ox + side, oy + g))
            g += step
        # start mark
        p.setPen(QPen(QColor("#8b96a3"), 2))
        c = QPointF(ox + m, oy + m)
        p.drawLine(c + QPointF(-6, 0), c + QPointF(6, 0))
        p.drawLine(c + QPointF(0, -6), c + QPointF(0, 6))
        # path
        if len(self.path) > 1:
            p.setPen(QPen(QColor("#2f7de1"), 2))
            p.drawPolyline(QPolygonF([to_screen(px, py) for px, py in self.path]))
        # robot
        if self.pose:
            q = to_screen(self.pose[0], self.pose[1])
            a = math.radians(self.pose[2])
            fx, fy = -math.sin(a), -math.cos(a)            # forward direction on the screen
            tri = QPolygonF([q + QPointF(fx * 11, fy * 11),
                             q + QPointF(-fx * 6 - fy * 6, -fy * 6 + fx * 6),
                             q + QPointF(-fx * 6 + fy * 6, -fy * 6 - fx * 6)])
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#f2b134"))
            p.drawPolygon(tri)
        # scale note
        p.setPen(QColor("#5c6773"))
        p.setFont(QFont("Segoe UI", 7))
        p.drawText(int(ox + 4), int(oy + side - 4), "square = 50 cm")
        p.end()


class OdometryPanel(QWidget):
    """Numbers + map. reset_requested is emitted when the user presses Reset position."""
    reset_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 2, 2, 6)
        mono = QFont("Consolas", 9)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(1)
        self._val = {}
        rows = (("x", "x (forward)"), ("y", "y (left)"), ("a", "Angle"), ("path", "Path"),
                ("left", "Left wheel"), ("right", "Right wheel"))
        for i, (key, name) in enumerate(rows):
            lab = QLabel(name)
            lab.setStyleSheet("color:#aaa")
            val = QLabel("-")
            val.setFont(mono)
            val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            grid.addWidget(lab, i % 3, (i // 3) * 2)
            grid.addWidget(val, i % 3, (i // 3) * 2 + 1)
            self._val[key] = val
        self._val["left"].setToolTip("target / measured rpm")
        self._val["right"].setToolTip("target / measured rpm")
        lay.addLayout(grid)
        self.map = OdometryMap()
        lay.addWidget(self.map)
        row = QHBoxLayout()
        self.state_label = QLabel("No position yet (needs the Test 9 ESP32 program)")
        self.state_label.setStyleSheet("color:#999")
        self.state_label.setWordWrap(True)
        self.reset_btn = QPushButton("Reset position")
        self.reset_btn.setFocusPolicy(Qt.NoFocus)
        self.reset_btn.setToolTip("Set x, y, angle and path to 0 on the ESP32 (sends O) and clear the drawing.\n"
                                  "Do it with the robot standing at the start point, facing forward.")
        self.reset_btn.clicked.connect(self._reset_clicked)
        row.addWidget(self.state_label, 1)
        row.addWidget(self.reset_btn)
        lay.addLayout(row)

    def update_from(self, t):
        """t = dict from telemetry.parse_esp32(). Wheel values always; position only from Test 9."""
        for side in ("left", "right"):
            if side + "_rpm" in t:
                tgt = t.get(side + "_target")
                self._val[side].setText(("%+.0f / " % tgt if tgt is not None else "") + "%+.1f rpm" % t[side + "_rpm"])
        if "x_cm" not in t:
            return
        self._val["x"].setText("%.1f cm" % t["x_cm"])
        self._val["y"].setText("%.1f cm" % t["y_cm"])
        self._val["a"].setText("%.1f°" % t["heading_deg"])
        self._val["path"].setText("%.0f cm" % t["path_cm"])
        self.map.add(t["x_cm"], t["y_cm"], t["heading_deg"])
        self.state_label.setText("From the wheel encoders (ESP32)")

    def _reset_clicked(self):
        self.map.clear()
        self.reset_requested.emit()
