import pytest

from gs.commands import CommandError, Step, parse_line, parse_text
from gs.ssh_link import classify_ports
from gs.telemetry import parse_esp32
from gs.wifi import validate_hotspot, wpa_psk


@pytest.mark.parametrize("text,expected", [
    ("5 f30", [Step(5.0, "f", 30)]),
    ("5 f 30", [Step(5.0, "f", 30)]),
    ("5f30", [Step(5.0, "f", 30)]),
    ("2.5 B20%", [Step(2.5, "b", 20)]),
    ("5s f30", [Step(5.0, "f", 30)]),
    ("5 f30, 2 b20; 1 f10", [Step(5.0, "f", 30), Step(2.0, "b", 20), Step(1.0, "f", 10)]),
    ("  # only a comment", []),
    ("3 b15  # back off", [Step(3.0, "b", 15)]),
])
def test_parse_ok(text, expected):
    assert parse_line(text, 60, 60) == expected


@pytest.mark.parametrize("text,fragment", [
    ("5 r30", "turns"),
    ("5 l30", "turns"),
    ("5 x30", "unknown direction"),
    ("5 f70", "1 to 60"),
    ("5 f0", "1 to 60"),
    ("0 f30", "more than 0"),
    ("61 f30", "at most 60"),
    ("f30", "not a command"),
    ("5,5 f30", "not a command"),
])
def test_parse_errors(text, fragment):
    with pytest.raises(CommandError) as e:
        parse_line(text, 60, 60)
    assert fragment in str(e.value)


def test_parse_text_names_line():
    with pytest.raises(CommandError) as e:
        parse_text("5 f30\n\n2 q10\n", 60, 60)
    assert str(e.value).startswith("line 3:")
    assert parse_text("# test\n5 f30\n2 b20, 1 f10\n", 60, 60) == [Step(5, "f", 30), Step(2, "b", 20), Step(1, "f", 10)]


def test_step_wheels():
    assert Step(1, "f", 30).wheels == (30, 30)
    assert Step(1, "b", 30).wheels == (-30, -30)


def test_telemetry():
    line = "SOL pwm   30%  sayim    12345  teker    80.0 rpm | SAG pwm  -30%  sayim   -12001  teker   -79.1 rpm | "
    t = parse_esp32(line)
    assert t == {"left_pwm": 30, "left_count": 12345, "left_rpm": 80.0,
                 "right_pwm": -30, "right_count": -12001, "right_rpm": -79.1}
    assert parse_esp32(">> hedef SOL 30%  SAG 30%") is None


def test_telemetry_test9():
    line = ("ILERI | SOL    75/  74.2 rpm  31.5% | SAG    75/ -73.9 rpm  30.8% | x    12.3 cm  y    -0.4 cm  "
            "aci    1.2  yol    12.3 cm | wifi 0")
    t = parse_esp32(line)
    assert t == {"left_target": 75.0, "left_rpm": 74.2, "left_pwm": 31.5,
                 "right_target": 75.0, "right_rpm": -73.9, "right_pwm": 30.8,
                 "x_cm": 12.3, "y_cm": -0.4, "heading_deg": 1.2, "path_cm": 12.3}
    assert parse_esp32(">> ILERI   hedef SOL 75   SAG 75 rpm") is None
    assert parse_esp32("RAPTOR Test 9 - Wi-Fi surus + odometri hazir") is None


def test_telemetry_earlier_speed_sketch():
    line = "ILERI | SOL hedef    75  olcum   74.2 rpm  pwm  31.5% | SAG hedef    75  olcum    0.0 rpm  pwm  60.0%"
    t = parse_esp32(line)
    assert t == {"left_target": 75.0, "left_rpm": 74.2, "left_pwm": 31.5,
                 "right_target": 75.0, "right_rpm": 0.0, "right_pwm": 60.0}
    assert parse_esp32(">> DUR   hedef SOL 0 rpm   SAG 0 rpm") is None


def test_bridge_commands_for_each_sketch():
    import importlib.util
    import os
    import sys
    fakes = os.path.join(os.path.dirname(__file__), "fakes")
    sys.path.insert(0, fakes)   # pi_bridge imports pyserial at the top
    try:
        spec = importlib.util.spec_from_file_location(
            "pi_bridge", os.path.join(os.path.dirname(__file__), "..", "pi", "pi_bridge.py"))
        b = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(b)
    finally:
        sys.path.remove(fakes)
    lines = b.esp_lines
    assert lines(0, 0) == ["S"]
    assert lines(30, 30) == ["I 135"] and lines(100, 100) == ["I 450"]     # default 4.5 rpm per %
    k = 2.5
    assert lines(30, 30, rpm_per_pct=k) == ["I 75"] and lines(-30, -30, rpm_per_pct=k) == ["G 75"]
    assert lines(-30, 30, rpm_per_pct=k) == ["L 150"] and lines(30, -30, rpm_per_pct=k) == ["R 150"]  # spin
    assert lines(15, 45, rpm_per_pct=k) == ["I 75"]                        # no curve in Test 9
    assert lines(1, 1, rpm_per_pct=0.1) == ["I 1"]                         # never "I 0" (= 60 rpm)
    assert lines(15, 45, "rpm-curve", k) == ["L 112"] and lines(-30, 30, "rpm-curve", k) == ["L 75"]
    assert lines(30, 30, "pct") == ["B 30"] and lines(30, 10, "pct") == ["L 30", "R 10"]

    r = b.ramp_toward
    assert r(0, 30, 5) == 5 and r(25, 30, 10) == 30 and r(0, -30, 5) == -5          # speeding up: ramp
    assert r(40, 0, 5) == 0 and r(-40, 0, 5) == 0                                     # stop: at once
    assert r(40, 20, 5) == 20                                                         # slower, same way: at once
    assert r(30, -30, 10) == 20 and r(5, -30, 10) == 0 and r(0, -30, 10) == -10       # reverse: via 0
    assert r(-30, 30, 10) == -20


def test_wpa_psk_vector():
    # IEEE 802.11i test vector (same as: wpa_passphrase IEEE password)
    assert wpa_psk("IEEE", "password") == "f42c6fc52df0ebef9ebb4b90b38a5f902e83fe1b135a70e23aed762e9710a12e"


def test_validate_hotspot():
    assert validate_hotspot("Phone", "12345678") is None
    assert "8 to 63" in validate_hotspot("Phone", "short")
    assert "ASCII" in validate_hotspot("Phone", "şifre1234")
    assert "1 to 32" in validate_hotspot("", "12345678")


def test_classify_ports():
    ports = ["/dev/serial/by-id/usb-SEGGER_J-Link_000123-if00",
             "/dev/serial/by-id/usb-Silicon_Labs_CP2102_USB_to_UART_Bridge_Controller_0001-if00-port0",
             "/dev/serial/by-id/usb-Unknown_Device-if00"]
    likely, other = classify_ports(ports)
    assert likely == [ports[1]]
    assert other == [ports[2]]
