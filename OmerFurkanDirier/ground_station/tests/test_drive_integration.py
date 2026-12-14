"""DriveLink (app) <-> the real pi/pi_bridge.py (subprocess) <-> fake ESP32 (tests/fakes/serial).

Checks timing of text commands, E-STOP, keyboard heartbeat, app freeze and app death (Pi watchdog).
"""
import os
import socket
import subprocess
import sys
import threading
import time

import pytest

from gs.commands import Step
from gs.drive_link import DriveLink

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def free_udp_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Esp32Log:
    def __init__(self, path):
        self.path = path

    def lines(self, since=0.0):
        out = []
        if os.path.exists(self.path):
            with open(self.path) as f:
                for line in f:
                    t, cmd = line.rstrip("\n").split(" ", 1)
                    if float(t) >= since:
                        out.append((float(t), cmd))
        return out

    def first(self, cmd, since):
        for t, c in self.lines(since):
            if c == cmd:
                return t
        return None


@pytest.fixture
def bridge(tmp_path):
    log = tmp_path / "esp32.log"
    port = free_udp_port()
    env = dict(os.environ, PYTHONPATH=os.path.join(HERE, "fakes"), FAKE_ESP32_LOG=str(log), PYTHONUNBUFFERED="1")
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, "pi", "pi_bridge.py"), "--port", "FAKE",
                          "--boot-wait", "0", "--udp-port", str(port), "--quiet",
                          "--esp", "pct",   # the fake ESP32 is the first bts7960_test sketch
                          "--ramp", "0"],   # timing tests below expect the command at once (ramp: own test)
                         env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    time.sleep(0.8)
    yield port, Esp32Log(str(log)), p
    p.terminate()
    p.wait(5)


class Gui:
    """Stands in for the window: calls heartbeat_gui 20x/s with the 'keyboard' command."""

    def __init__(self, link):
        self.link = link
        self.manual = (0, 0)
        self.frozen = False
        self.running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.running:
            if not self.frozen:
                self.link.heartbeat_gui(self.manual)
            time.sleep(0.05)


def make_link(port):
    events = []
    link = DriveLink(lambda k, d: events.append((time.time(), k, d)))
    link.start("127.0.0.1", port)
    gui = Gui(link)
    deadline = time.time() + 3
    while not link.link_ok and time.time() < deadline:
        time.sleep(0.05)
    assert link.link_ok, "no PONG from the bridge"
    return link, gui, events


def test_timed_commands_and_queue(bridge):
    port, esp, _ = bridge
    link, gui, events = make_link(port)
    t0 = time.time()
    link.enqueue([Step(1.0, "f", 30), Step(0.5, "b", 20)])
    time.sleep(2.0)
    fwd = esp.first("B 30", t0)
    back = esp.first("B -20", t0)
    stop = esp.first("S", fwd or t0)
    assert fwd is not None and back is not None and stop is not None, esp.lines(t0)
    assert fwd - t0 < 0.15
    assert abs((back - fwd) - 1.0) < 0.1, back - fwd
    assert abs((stop - back) - 0.5) < 0.1, stop - back
    kinds = [k for _, k, _ in events]
    assert kinds.count("step") == 2 and "queue_done" in kinds
    assert any(k == "telemetry" and "SOL pwm" in d for _, k, d in events)
    assert link.rtts and max(link.rtts) < 50
    gui.running = False
    link.stop()


def test_estop_cancels_queue(bridge):
    port, esp, _ = bridge
    link, gui, events = make_link(port)
    t0 = time.time()
    link.enqueue([Step(3.0, "f", 40), Step(3.0, "b", 40)])
    time.sleep(0.5)
    t_stop = time.time()
    link.estop()
    time.sleep(0.5)
    s = esp.first("S", t_stop)
    assert s is not None and s - t_stop < 0.1, esp.lines(t0)
    assert esp.first("B -40", t0) is None, "the second step must never start"
    assert any(k == "queue_cancelled" and d == "E-STOP" for _, k, d in events)
    # while E-STOP is latched, keyboard commands are ignored
    gui.manual = (30, 30)
    time.sleep(0.4)
    assert esp.first("B 30", t_stop) is None
    link.release()
    time.sleep(0.3)
    assert esp.first("B 30", t_stop) is not None, "after release the keyboard drives again"
    gui.running = False
    link.stop()


def test_keyboard_and_app_freeze(bridge):
    port, esp, _ = bridge
    link, gui, events = make_link(port)
    t0 = time.time()
    gui.manual = (30, 10)
    time.sleep(0.4)
    assert esp.first("L 30", t0) is not None and esp.first("R 10", t0) is not None
    t_freeze = time.time()
    gui.frozen = True                     # window hangs while a key is held
    time.sleep(1.0)
    s = esp.first("S", t_freeze)
    assert s is not None and s - t_freeze < 0.6, "frozen window must stop the robot (%s)" % (s and s - t_freeze)
    gui.running = False
    link.stop()


def test_app_death_pi_watchdog(bridge):
    port, esp, _ = bridge
    link, gui, events = make_link(port)
    t0 = time.time()
    gui.manual = (25, 25)
    time.sleep(0.4)
    assert esp.first("B 25", t0) is not None
    # app dies: no stop packet, packets just end
    link._running = False
    link._thread.join(1)
    t_dead = time.time()
    time.sleep(1.0)
    s = esp.first("S", t_dead)
    assert s is not None and 0.4 < s - t_dead < 0.75, "Pi watchdog must stop after ~0.5 s (%s)" % (s and s - t_dead)
    gui.running = False


@pytest.mark.parametrize("esp_mode, expect", [("rpm", 1), ("pct", 0)])
def test_reset_odometry(tmp_path, esp_mode, expect):
    """Reset position -> exactly one O to a Test 9 ESP32 (the link sends it twice); never to the old sketch."""
    log = tmp_path / "esp32.log"
    port = free_udp_port()
    env = dict(os.environ, PYTHONPATH=os.path.join(HERE, "fakes"), FAKE_ESP32_LOG=str(log), PYTHONUNBUFFERED="1")
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, "pi", "pi_bridge.py"), "--port", "FAKE",
                          "--boot-wait", "0", "--udp-port", str(port), "--quiet", "--esp", esp_mode],
                         env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        time.sleep(0.8)
        esp = Esp32Log(str(log))
        link, gui, events = make_link(port)
        t0 = time.time()
        link.reset_odometry()
        time.sleep(0.5)
        assert [c for _, c in esp.lines(t0)].count("O") == expect, esp.lines(t0)
        assert any(k == "bridge" and "position reset" in d for _, k, d in events) == bool(expect)
        gui.running = False
        link.stop()
    finally:
        p.terminate()
        p.wait(5)


def test_start_ramp(tmp_path):
    """--ramp 1: 0 -> 30 % in about 0.3 s in steps, a direction change goes through 0, E-STOP and stop are at once."""
    log = tmp_path / "esp32.log"
    port = free_udp_port()
    env = dict(os.environ, PYTHONPATH=os.path.join(HERE, "fakes"), FAKE_ESP32_LOG=str(log), PYTHONUNBUFFERED="1")
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, "pi", "pi_bridge.py"), "--port", "FAKE",
                          "--boot-wait", "0", "--udp-port", str(port), "--quiet", "--esp", "pct", "--ramp", "1"],
                         env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        time.sleep(0.8)
        esp = Esp32Log(str(log))
        link, gui, events = make_link(port)

        def values(since):
            return [(t, int(c.split()[1]) if c.startswith("B") else 0) for t, c in esp.lines(since)
                    if c.startswith("B") or c == "S"]

        # start: rises in steps, reaches 30 % after ~0.3 s, never jumps more than ~10 % in one line
        t0 = time.time()
        gui.manual = (30, 30)
        time.sleep(0.7)
        v = values(t0)
        rising = [x for t, x in v if x > 0]
        assert rising[0] <= 10 and len(rising) >= 4, v
        t_full = next(t for t, x in v if x == 30)
        assert 0.2 < t_full - t0 < 0.5, t_full - t0
        assert all(b - a <= 10 for a, b in zip(rising, rising[1:])), v

        # direction change: down through 0, then up to -30 (about 0.6 s in all), no jump from + to -
        t1 = time.time()
        gui.manual = (-30, -30)
        time.sleep(0.9)
        v = [x for _, x in values(t1)]
        assert v[-1] == -30, v
        first_neg = next(i for i, x in enumerate(v) if x < 0)
        assert first_neg > 0 and v[first_neg - 1] >= 0 and v[first_neg] >= -10, v

        # stop (keys released): at once
        t2 = time.time()
        gui.manual = (0, 0)
        time.sleep(0.3)
        stop = esp.first("S", t2)
        assert stop is not None and stop - t2 < 0.15, esp.lines(t2)

        # E-STOP in the middle of a ramp: S at once, no more B afterwards
        gui.manual = (30, 30)
        time.sleep(0.15)
        t3 = time.time()
        link.estop()
        time.sleep(0.4)
        after = esp.lines(t3)
        assert after and after[0][1] == "S" and after[0][0] - t3 < 0.1, after
        assert not any(c.startswith("B") for _, c in after), after
        gui.running = False
        link.stop()
    finally:
        p.terminate()
        p.wait(5)
