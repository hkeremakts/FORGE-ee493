"""Parse the ESP32 telemetry lines that pi_bridge.py forwards (T,<line>).

Three sketch formats (SOL = left, SAG = right; other lines are only shown in the log):

Test 9 (test9_odometri.ino, every 500 ms): target / measured rpm, pwm %, encoder position estimate
    ILERI | SOL    75/  74.2 rpm  31.5% | SAG    75/  73.9 rpm  30.8% | x    12.3 cm  y     0.4 cm  aci    1.2  yol    12.3 cm | wifi 0
Earlier speed-control version (on the robot on 2026-12-14, every 250 ms):
    ILERI | SOL hedef    75  olcum   74.2 rpm  pwm  31.5% | SAG hedef    75  olcum   73.9 rpm  pwm  30.8%
Sevval's first bts7960_test sketch (every 200 ms):
    SOL pwm   30%  sayim    12345  teker    80.0 rpm | SAG pwm   30%  sayim    12001  teker    79.1 rpm |
"""
import re

_NUM = r"(-?\d+(?:\.\d+)?)"
_OLD = re.compile(r"(SOL|SAG)\s+pwm\s+(-?\d+)%\s+sayim\s+(-?\d+)\s+teker\s+" + _NUM + r"\s*rpm")
_T9 = re.compile(r"(SOL|SAG)\s+" + _NUM + r"\s*/\s*" + _NUM + r"\s*rpm\s+" + _NUM + "%")
_T8 = re.compile(r"(SOL|SAG)\s+hedef\s+" + _NUM + r"\s+olcum\s+" + _NUM + r"\s*rpm\s+pwm\s+" + _NUM + "%")
_POSE = re.compile(r"x\s+" + _NUM + r"\s*cm\s+y\s+" + _NUM + r"\s*cm\s+aci\s+" + _NUM + r"\s+yol\s+" + _NUM)


def parse_esp32(line):
    """Dict with left_/right_ rpm (measured) and pwm; target or count when the sketch sends them;
    x_cm, y_cm, heading_deg, path_cm for Test 9. None for any other line."""
    out = {}
    for side, pwm, count, rpm in _OLD.findall(line):
        key = "left" if side == "SOL" else "right"
        out[key + "_pwm"] = int(pwm)
        out[key + "_count"] = int(count)
        out[key + "_rpm"] = float(rpm)
    for rx in (_T9, _T8):
        for side, target, rpm, pwm in rx.findall(line):
            key = "left" if side == "SOL" else "right"
            out[key + "_target"] = float(target)
            out[key + "_rpm"] = float(rpm)
            out[key + "_pwm"] = float(pwm)
    m = _POSE.search(line)
    if m and out:
        out.update(zip(("x_cm", "y_cm", "heading_deg", "path_cm"), map(float, m.groups())))
    return out or None
