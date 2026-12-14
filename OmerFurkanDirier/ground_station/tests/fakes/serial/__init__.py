"""Fake pyserial for local tests: an ESP32 running Sevval's bts7960_test sketch.

Every line written to it is logged with a timestamp to $FAKE_ESP32_LOG; every 200 ms it "prints" a telemetry
line in the sketch's format.
"""
import os
import time


class SerialException(Exception):
    pass


class Serial:
    def __init__(self, port, baud=115200, timeout=0):
        self._log = open(os.environ["FAKE_ESP32_LOG"], "a", buffering=1)
        self._out = b""
        self._last_print = 0.0
        self.left = self.right = 0
        self.count_l = self.count_r = 0

    @property
    def in_waiting(self):
        now = time.time()
        if now - self._last_print >= 0.2:
            self._last_print = now
            self.count_l += self.left * 3
            self.count_r += self.right * 3
            self._out += ("SOL pwm %4d%%  sayim %8d  teker %7.1f rpm | SAG pwm %4d%%  sayim %8d  teker %7.1f rpm | \n"
                          % (self.left, self.count_l, self.left * 2.5, self.right, self.count_r, self.right * 2.5)).encode()
        return len(self._out)

    def read(self, n):
        data, self._out = self._out[:n], self._out[n:]
        return data

    def write(self, data):
        for line in data.decode().splitlines():
            self._log.write("%.6f %s\n" % (time.time(), line))
            parts = line.split()
            if parts[0] == "S":
                self.left = self.right = 0
            elif parts[0] == "B":
                self.left = self.right = int(parts[1])
            elif parts[0] == "L":
                self.left = int(parts[1])
            elif parts[0] == "R":
                self.right = int(parts[1])

    def reset_input_buffer(self):
        self._out = b""

    def close(self):
        self._log.close()
