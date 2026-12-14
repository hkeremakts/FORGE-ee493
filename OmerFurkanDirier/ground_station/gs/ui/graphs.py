"""Live graphs of the last minute: wheel rpm, round-trip time, video frame rate."""
import time
from collections import deque

import pyqtgraph as pg
from PySide6.QtWidgets import QHBoxLayout, QWidget

WINDOW_S = 60.0

pg.setConfigOptions(antialias=True, background="#1b1d22", foreground="#c8c8c8")


class Graphs(QWidget):
    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self._data = {}
        self._curves = {}
        specs = [
            ("Wheel speed (rpm)", [("left_rpm", "left", "#4fc3f7"), ("right_rpm", "right", "#ffb74d")]),
            ("Round-trip time (ms)", [("rtt", "RTT", "#81c784")]),
            ("Video (frames/s)", [("stream_fps", "stream", "#ba68c8"), ("proc_fps", "shown", "#e57373")]),
        ]
        for title, series in specs:
            w = pg.PlotWidget()
            w.setTitle(title, size="9pt")
            w.showGrid(x=True, y=True, alpha=0.25)
            w.setXRange(-WINDOW_S, 0, padding=0)
            w.setMouseEnabled(x=False, y=False)
            w.setMenuEnabled(False)
            w.getAxis("bottom").setLabel("s")
            w.addLegend(offset=(5, 5), labelTextSize="8pt")
            for key, label, color in series:
                self._data[key] = deque()
                self._curves[key] = w.plot([], [], name=label, pen=pg.mkPen(color, width=2))
            lay.addWidget(w)

    def add(self, key, value, t=None):
        d = self._data.get(key)
        if d is None:
            return
        d.append((t or time.monotonic(), value))

    def refresh(self):
        now = time.monotonic()
        for key, d in self._data.items():
            while d and now - d[0][0] > WINDOW_S:
                d.popleft()
            if d:
                self._curves[key].setData([t - now for t, _ in d], [v for _, v in d])
            else:
                self._curves[key].setData([], [])

    def clear(self):
        for d in self._data.values():
            d.clear()
        self.refresh()
