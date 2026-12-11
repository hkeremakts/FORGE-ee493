"""A register-level MPU6050/MPU6500 stand-in for tests and dry runs without hardware. Standard library only.

It behaves like the parts in the ways the recorder depends on: reset values, DEVICE_RESET, the sample-rate
divider, a FIFO of the model's size that is filled in register order at the sample rate, overflow that drops
the OLDEST BYTES (so packet alignment is lost, as on the real FIFO whose size is not a multiple of 14),
INT_STATUS cleared on read, FIFO_RESET only while USER_CTRL.FIFO_EN = 0, and an empty FIFO returning the
last byte again. Faults can be injected: I2C errors, a stalled reader, a power glitch that resets registers.
It is NOT a model of the sensor's noise; values are a simple deterministic static scene.
"""
import math
import random
import struct
import threading
import time

from drivers import mpu6050 as reg


class SimulatedMPU:
    def __init__(self, who_am_i=0x70, clock=time.monotonic_ns, rate_error=0.0, seed=1,
                 gravity_axis=2, temp_raw=2000):
        self.model = reg.MODELS[who_am_i]
        self.who = who_am_i
        self.clock = clock
        self.rate_error = rate_error              # e.g. +0.004: the sensor clock runs 0.4 % fast
        self.rng = random.Random(seed)
        self.gravity_axis = gravity_axis
        self.temp_raw = temp_raw
        self.lock = threading.Lock()
        self.transactions = 0
        self.fail_transactions = set()           # transaction numbers that raise OSError
        self.fail_hook = None                     # callable(op, register) -> bool (raise when True)
        self.misaligned_reads = 0
        self.samples_generated = 0
        self._power_on_reset()

    # -- model --
    def _power_on_reset(self):
        self.regs = {r: 0 for r in range(128)}
        self.regs[reg.PWR_MGMT_1] = self.model.pwr_mgmt_1_reset
        self.regs[reg.WHO_AM_I] = self.who
        for i, r in enumerate(self.model.fingerprint_registers):
            self.regs[r] = (0x40 + 7 * i) & 0xFF
        self.fifo = bytearray()
        self.last_byte = 0
        self.next_sample_ns = None
        self.overflowed = False

    def power_glitch(self):
        """Supply dropout: every register back to its reset value, FIFO empty."""
        with self.lock:
            self._power_on_reset()

    def _period_ns(self):
        if not 1 <= self.regs[reg.CONFIG] & 0x07 <= 6:
            base = 8000.0
        else:
            base = 1000.0
        return 1e9 * (1 + self.regs[reg.SMPLRT_DIV]) / base / (1 + self.rate_error)

    def _sampling(self):
        return not (self.regs[reg.PWR_MGMT_1] & reg.PWR_SLEEP)

    def _sample(self):
        n = self.samples_generated
        a = [int(self.rng.gauss(0, 4)) + 37, int(self.rng.gauss(0, 4)) - 120, int(self.rng.gauss(0, 5)) + 90]
        a[self.gravity_axis] += 16384 >> (self.regs[reg.ACCEL_CONFIG] >> 3 & 3)
        temp = self.temp_raw + int(10 * math.log1p(n / 1000.0)) + int(self.rng.gauss(0, 2))
        g = [int(self.rng.gauss(0, 3)) + b for b in (-45, 23, 8)]
        values = [max(-32768, min(32767, v)) for v in (*a, temp, *g)]
        return values

    def _advance(self):
        """Generate the samples due by now into the FIFO."""
        now = self.clock()
        if not self._sampling():
            self.next_sample_ns = None
            return
        period = self._period_ns()
        if self.next_sample_ns is None:
            self.next_sample_ns = now + period
            return
        fifo_on = self.regs[reg.USER_CTRL] & reg.USER_CTRL_FIFO_EN
        enabled = self.regs[reg.FIFO_EN]
        while self.next_sample_ns <= now:
            values = self._sample()
            self.samples_generated += 1
            self.next_sample_ns += period
            if not fifo_on or not enabled:
                continue
            packet = b""
            if enabled & reg.FIFO_EN_ACCEL:
                packet += struct.pack(">3h", *values[0:3])
            if enabled & reg.FIFO_EN_TEMP:
                packet += struct.pack(">h", values[3])
            for bit, v in zip((reg.FIFO_EN_XG, reg.FIFO_EN_YG, reg.FIFO_EN_ZG), values[4:7]):
                if enabled & bit:
                    packet += struct.pack(">h", v)
            self.fifo += packet
            excess = len(self.fifo) - self.model.fifo_bytes
            if excess > 0:
                del self.fifo[:excess]            # oldest bytes lost: alignment is gone
                self.overflowed = True

    def _transaction(self, op, register):
        self.transactions += 1
        if self.transactions in self.fail_transactions or (self.fail_hook and self.fail_hook(op, register)):
            raise OSError(121, "Remote I/O error (simulated)")

    # -- smbus API --
    def read_byte_data(self, address, register):
        with self.lock:
            self._transaction("read", register)
            self._advance()
            return self._read_one(register)

    def _read_one(self, register):
        if register == reg.INT_STATUS:
            value = reg.INT_FIFO_OFLOW if self.overflowed else 0
            self.overflowed = False
            return value | 0x01
        if register == reg.FIFO_R_W:
            if self.fifo:
                self.last_byte = self.fifo.pop(0)
            return self.last_byte
        if register == reg.FIFO_COUNT_H:
            return (len(self.fifo) >> 8) & 0xFF
        if register == reg.FIFO_COUNT_H + 1:
            return len(self.fifo) & 0xFF
        if register == reg.ACCEL_CONFIG2 and not self.model.has_accel_config2:
            return 0
        return self.regs[register]

    def write_byte_data(self, address, register, value):
        with self.lock:
            self._transaction("write", register)
            self._advance()
            if register == reg.PWR_MGMT_1 and value & reg.PWR_DEVICE_RESET:
                self._power_on_reset()
                return
            if register == reg.USER_CTRL:
                if value & reg.USER_CTRL_FIFO_RESET and not self.regs[reg.USER_CTRL] & reg.USER_CTRL_FIFO_EN \
                        and not value & reg.USER_CTRL_FIFO_EN:
                    self.fifo.clear()
                value &= ~(reg.USER_CTRL_FIFO_RESET | 0x01 | 0x02)     # reset bits clear themselves
            if register == reg.SIGNAL_PATH_RESET:
                return
            if register == reg.ACCEL_CONFIG2 and not self.model.has_accel_config2:
                return
            if register == reg.PWR_MGMT_1 and not value & reg.PWR_SLEEP and self.regs[register] & reg.PWR_SLEEP:
                self.next_sample_ns = None
            self.regs[register] = value & 0xFF

    def read_i2c_block_data(self, address, register, length):
        if length > reg.SMBUS_BLOCK_MAX:
            raise ValueError("SMBus block read longer than 32 bytes")
        with self.lock:
            self._transaction("block", register)
            self._advance()
            if register == reg.FIFO_R_W:
                return [self._read_one(reg.FIFO_R_W) for _ in range(length)]
            if register == reg.FIFO_COUNT_H and length == 2:
                n = len(self.fifo)
                return [(n >> 8) & 0xFF, n & 0xFF]
            return [self._read_one(register + i) for i in range(length)]

    def close(self):
        pass
