"""Small widgets: top-bar toggle buttons with a status dot, foldable sections, the problem bar."""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from .common import COLORS

_icons = {}


def dot_icon(state):
    if state not in _icons:
        pm = QPixmap(14, 14)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(COLORS[state]))
        p.setPen(Qt.NoPen)
        p.drawEllipse(1, 1, 12, 12)
        p.end()
        _icons[state] = QIcon(pm)
    return _icons[state]


class ToggleDot(QToolButton):
    """Top-bar toggle. The dot shows the REAL state (green running, yellow starting/waiting, red failed, grey off);
    the pressed look shows what the user ASKED for. Use clicked (user only); set checked with setChecked."""

    def __init__(self, name, clickable=True):
        super().__init__()
        self.name = name
        self.state = None
        self.setText(name)
        self.setCheckable(clickable)
        self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.setIconSize(QSize(14, 14))
        self.setFocusPolicy(Qt.NoFocus)
        if clickable:
            self.setCursor(Qt.PointingHandCursor)
            self.setStyleSheet(
                "QToolButton{border:1px solid transparent;border-radius:5px;padding:3px 8px;color:#d8d8d8;}"
                "QToolButton:hover{border-color:#5a5f68;background:#2c3038;}"
                "QToolButton:checked{border-color:#4d78b0;background:#263447;}"
                "QToolButton:checked:hover{background:#2d3d54;}")
        else:                                # indicator only: same look, no button behaviour
            self.setStyleSheet("QToolButton{border:1px solid transparent;padding:3px 8px;color:#d8d8d8;}")
        self.set("off")

    def set(self, state, tooltip=None):
        if state != self.state:
            self.state = state
            self.setIcon(dot_icon(state))
        if tooltip is not None and tooltip != self.toolTip():
            self.setToolTip(tooltip)


class CollapsibleSection(QWidget):
    """A titled section whose content can be folded away by clicking the title."""
    toggled = Signal(str, bool)          # title, expanded

    def __init__(self, title, content, expanded=True, tooltip=""):
        super().__init__()
        self.title = title
        self.header = QToolButton()
        self.header.setText(title)
        self.header.setCheckable(True)
        self.header.setChecked(expanded)
        self.header.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.header.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)
        self.header.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.header.setFocusPolicy(Qt.NoFocus)
        self.header.setToolTip(tooltip or "Click to fold or unfold")
        self.header.setStyleSheet("QToolButton{border:none;border-bottom:1px solid #3a3e46;padding:4px 2px;"
                                  "font-weight:bold;color:#e0e0e0;text-align:left;}"
                                  "QToolButton:hover{color:#ffffff;}")
        self.content = content
        self.content.setVisible(expanded)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(2)
        lay.addWidget(self.header)
        lay.addWidget(self.content)
        self.header.toggled.connect(self._toggle)

    def _toggle(self, on):
        self.header.setArrowType(Qt.DownArrow if on else Qt.RightArrow)
        self.content.setVisible(on)
        self.toggled.emit(self.title, on)


class ProblemBar(QWidget):
    """Rows of 'what is wrong + the fix' under the top bar. Hidden when there is nothing to say."""
    LEVEL = {"error": ("#4a1c1c", "#ef5350"), "warn": ("#45391a", "#e8b93c"), "info": ("#1c3247", "#4fa3e0")}

    def __init__(self):
        super().__init__()
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(3)
        self._shown = None
        self.setVisible(False)

    def set_problems(self, problems):
        """problems: [(level, text, button_label or None, callback or None)], most important first."""
        key = tuple((lvl, text, label) for lvl, text, label, _ in problems)
        if key == self._shown:
            return
        self._shown = key
        while self._lay.count():
            w = self._lay.takeAt(0).widget()
            if w:
                w.deleteLater()
        for lvl, text, label, cb in problems[:4]:
            bg, edge = self.LEVEL[lvl]
            row = QWidget()
            row.setObjectName("prow")
            row.setStyleSheet("#prow{background:%s;border-left:4px solid %s;border-radius:3px;}" % (bg, edge))
            rl = QHBoxLayout(row)
            rl.setContentsMargins(8, 3, 4, 3)
            lbl = QLabel(text)
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color:#f0f0f0;")
            rl.addWidget(lbl, 1)
            if label and cb:
                b = QPushButton(label)
                b.setFocusPolicy(Qt.NoFocus)
                b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(cb)
                rl.addWidget(b)
            self._lay.addWidget(row)
        self.setVisible(bool(problems))
