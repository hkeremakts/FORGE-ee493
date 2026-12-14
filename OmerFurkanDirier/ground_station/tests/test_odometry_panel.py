"""The odometry panel shows what telemetry.parse_esp32 gives for a Test 9 line and draws the path."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from gs.telemetry import parse_esp32  # noqa: E402
from gs.ui.odometry import OdometryPanel  # noqa: E402

LINE = ("ILERI | SOL    75/  74.2 rpm  31.5%% | SAG    75/  73.9 rpm  30.8%% | "
        "x    %s cm  y     0.4 cm  aci    1.2  yol    %s cm | wifi 0")


def test_panel_follows_test9_lines():
    app = QApplication.instance() or QApplication([])
    panel = OdometryPanel()
    resets = []
    panel.reset_requested.connect(lambda: resets.append(1))
    for x in ("0.0", "0.5", "12.3", "250.0"):
        panel.update_from(parse_esp32(LINE % (x, x)))
    assert panel._val["x"].text() == "250.0 cm"
    assert panel._val["a"].text() == "1.2°"
    assert panel._val["left"].text() == "+75 / +74.2 rpm"
    assert len(panel.map.path) == 3          # 0.5 cm step is below the 1 cm minimum
    panel.resize(360, 400)
    panel.grab()                             # paints the map (large path -> zoomed out) without error
    panel.reset_btn.click()
    assert resets == [1] and panel.map.path == []
    # earlier sketch: wheel speeds only, no position
    panel.update_from(parse_esp32("ILERI | SOL hedef    75  olcum   74.2 rpm  pwm  31.5% | "
                                  "SAG hedef    75  olcum   73.9 rpm  pwm  30.8%"))
    assert panel.map.path == []
    app.processEvents()
