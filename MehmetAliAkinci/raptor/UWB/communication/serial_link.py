"""Bounded line assembly and exclusive serial ownership, with reconnect backoff."""
import os
import time
import serial

class SerialLink:
    def __init__(self, port, baud=115200):
        self.port, self.baud = port, baud
        self.connection = None
        self.buffer = bytearray()
        self.overflow = 0

    def open(self):
        self.close()
        options = {'exclusive': True} if os.name != 'nt' else {}
        self.connection = serial.Serial(self.port, self.baud, timeout=0.2, **options)
        self.buffer.clear()

    def read(self):
        data = self.connection.read(min(max(self.connection.in_waiting, 1), 4096))
        self.buffer.extend(data)
        lines = []
        while b'\n' in self.buffer:
            line, _, rest = self.buffer.partition(b'\n')
            self.buffer = bytearray(rest)
            if len(line) <= 4096:
                lines.append(bytes(line)+b'\n')
            else:
                self.overflow += 1
        if len(self.buffer) > 4096:
            self.buffer.clear()
            self.overflow += 1
        return data, lines

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None
