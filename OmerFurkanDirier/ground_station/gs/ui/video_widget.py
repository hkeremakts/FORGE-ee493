"""Shows the camera picture, scaled to fit, with an info line. Clicking it gives the keyboard to driving.
When not connected it shows the start-up guide instead."""
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

GUIDE_TITLE = "Not connected"
GUIDE_STEPS = [
    ("1", "Choose the Pi address above", "“Auto (try all)” tries every saved address at once"),
    ("2", "Press Connect", "or Ctrl+K. The app starts the camera and the drive bridge on the Pi"),
    ("3", "Click this video, then drive", "W/A/S/D drive · Space = E-STOP · F1 shows all keys"),
]
GUIDE_FOOT = "First time on this PC?  Pi › Set up key login…  (once, with the Pi password)"


class VideoWidget(QWidget):
    def __init__(self):
        super().__init__()
        self._img = None
        self.info = ""
        self.message = ""
        self.guide = True                    # show the start-up guide (not connected)
        self.recording = False
        self.drive_active = False
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(480, 360)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setToolTip("Click here to drive with W/A/S/D")

    def set_frame(self, rgb):
        h, w = rgb.shape[:2]
        self._img = QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy()
        self.guide = False
        self.update()

    def clear(self, message):
        self._img = None
        self.message = message
        self.guide = False
        self.update()

    def show_guide(self):
        self._img = None
        self.guide = True
        self.update()

    def _paint_guide(self, p):
        title = QFont(self.font())
        title.setPointSize(16)
        title.setBold(True)
        step = QFont(self.font())
        step.setPointSize(12)
        step.setBold(True)
        small = QFont(self.font())
        small.setPointSize(10)
        box_w, row_h = 560, 58
        h = 60 + row_h * len(GUIDE_STEPS) + 40
        x0 = max(10, (self.width() - box_w) // 2)
        y = max(10, (self.height() - h) // 2)
        p.setPen(QColor(230, 230, 230))
        p.setFont(title)
        p.drawText(QRect(x0, y, box_w, 34), Qt.AlignLeft | Qt.AlignVCenter, GUIDE_TITLE)
        y += 52
        for num, head, sub in GUIDE_STEPS:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(47, 111, 181))
            p.drawEllipse(x0, y + 4, 30, 30)
            p.setPen(QColor(255, 255, 255))
            p.setFont(step)
            p.drawText(QRect(x0, y + 4, 30, 30), Qt.AlignCenter, num)
            p.setPen(QColor(235, 235, 235))
            p.drawText(QRect(x0 + 44, y, box_w - 44, 22), Qt.AlignLeft | Qt.AlignVCenter, head)
            p.setPen(QColor(160, 160, 160))
            p.setFont(small)
            p.drawText(QRect(x0 + 44, y + 22, box_w - 44, 20), Qt.AlignLeft | Qt.AlignVCenter, sub)
            y += row_h
        p.setPen(QColor(140, 140, 140))
        p.setFont(small)
        p.drawText(QRect(x0, y + 6, box_w, 20), Qt.AlignLeft | Qt.AlignVCenter, GUIDE_FOOT)
        p.setBrush(Qt.NoBrush)               # or the frame drawn next would be filled blue

    def mousePressEvent(self, ev):
        self.setFocus(Qt.MouseFocusReason)
        super().mousePressEvent(ev)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(12, 12, 14))
        if self._img is not None:
            iw, ih = self._img.width(), self._img.height()
            scale = min(self.width() / iw, self.height() / ih)
            w, h = int(iw * scale), int(ih * scale)
            target = QRect((self.width() - w) // 2, (self.height() - h) // 2, w, h)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(target, self._img)
        elif self.guide:
            self._paint_guide(p)
        else:
            p.setPen(QColor(170, 170, 170))
            f = QFont(self.font())
            f.setPointSize(14)
            p.setFont(f)
            p.drawText(self.rect(), Qt.AlignCenter, self.message)
        f = QFont("Consolas")
        f.setPointSize(10)
        f.setBold(True)
        p.setFont(f)
        if self.info:
            p.fillRect(QRect(6, 6, p.fontMetrics().horizontalAdvance(self.info) + 12, 22), QColor(0, 0, 0, 150))
            p.setPen(QColor(255, 230, 80))
            p.drawText(12, 22, self.info)
        if self.recording:
            p.setPen(QColor(255, 70, 70))
            p.drawText(self.width() - 70, 22, "● REC")
        # border: green while W/A/S/D drive this window
        pen = QPen(QColor(62, 196, 109) if self.drive_active else QColor(60, 60, 66))
        pen.setWidth(3 if self.drive_active else 1)
        p.setPen(pen)
        p.drawRect(self.rect().adjusted(1, 1, -2, -2))
        p.end()
