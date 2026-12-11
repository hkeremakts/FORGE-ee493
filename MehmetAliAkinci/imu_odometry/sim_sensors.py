"""Simulated MPU6500 and LIS2DW12 on a simulated I2C bus, for tests and for a rehearsal without hardware.

SYNTHETIC. The register behaviour that the drivers depend on is imitated (identity, read-back, FIFO, overrun); the
noise, offsets and delays are chosen, not measured. Success here shows that the software works, not the sensors.
Time is virtual: Rig.wait() runs the readers cycle by cycle, so that a six-minute session takes seconds.
"""
import bisect
import math
import random
import struct
import sys
import time
import types

import accel_profile
import lis2dw12

FACE_UP = {"+x": (1, 0, 0), "-x": (-1, 0, 0), "+y": (0, 1, 0), "-y": (0, -1, 0), "+z": (0, 0, 1), "-z": (0, 0, -1)}


class Carrier:
    """What both sensors feel, in the axes of the MPU: g(t_s) -> (ax, ay, az in g), gyro(t_s) -> deg/s."""

    def __init__(self, up=(0, 0, 1)):
        self.place(up)
        self.shake = self.turn = None         # functions of t in s, added to the still carrier

    def place(self, up):
        norm = math.sqrt(sum(v * v for v in up))
        self.up = tuple(v / norm for v in up)

    def g(self, t):
        return tuple(u + s for u, s in zip(self.up, self.shake(t))) if self.shake else self.up

    def gyro(self, t):
        return self.turn(t) if self.turn else (0.0, 0.0, 0.0)


class Device:
    """Common part: registers, faults. dead: no answer (OSError 121). ignored: registers that do not keep a value."""

    def __init__(self, clock, carrier, seed, bias=(0, 0, 0), scale=(1, 1, 1), noise_g=0.0015):
        self.clock, self.carrier, self.rng = clock, carrier, random.Random(seed)
        self.bias, self.scale, self.noise_g = bias, scale, noise_g
        self.registers, self.writes, self.dead, self.ignored = {}, [], False, set()
        self.fail_next = 0                    # so many data reads fail

    def write(self, register, value):
        self.writes.append((register, value))
        if register not in self.ignored:
            self.registers[register] = value

    def read(self, register):
        return self.registers.get(register, 0)

    def _failing(self):
        if self.fail_next:
            self.fail_next -= 1
            raise OSError(121, "Remote I/O error (simulated)")

    def _reading(self, t_s, axes=accel_profile.IDENTITY):
        acc = accel_profile.axis_map(axes)(self.carrier.g(t_s))
        return [a * k + b + self.rng.gauss(0, self.noise_g) for a, k, b in zip(acc, self.scale, self.bias)]


class SimMpu(Device):
    """MPU6500: samples by itself at 1 kHz, filter delay 11.8 ms (acceleration) and 5.9 ms (gyro)."""

    def __init__(self, *args, gyro_bias=(0.97, 0.08, -1.0), who_am_i=0x70, factory=(0x12, 0x34, 0xE0, 0x56, 0x21, 0x78), **kw):
        super().__init__(*args, **kw)
        self.gyro_bias = gyro_bias
        self.registers[0x75] = who_am_i
        self.registers.update(zip((0x77, 0x78, 0x7A, 0x7B, 0x7D, 0x7E), factory))

    def block(self, register, length):
        assert (register, length) == (0x3B, 14)
        self._failing()
        t = self.clock() // 1_000_000 / 1e3
        acc = [round(v * 16384) for v in self._reading(t - 0.0118)]
        gyro = [round((v + b + self.rng.gauss(0, 0.07)) * 131) for v, b in zip(self.carrier.gyro(t - 0.0059), self.gyro_bias)]
        values = [max(-32768, min(32767, v)) for v in (*acc, 1000, *gyro)]
        return list(struct.pack(">7h", *values))


class SimLis(Device):
    """LIS2DW12 with its 32-sample FIFO. axes: which signed axis of this sensor is x, y, z of the carrier."""

    def __init__(self, *args, axes=accel_profile.IDENTITY, clock_error=0.012, delay_s=0.008, who_am_i=0x44, **kw):
        super().__init__(*args, **kw)
        self.own_axes = accel_profile.inverse_axes(axes)
        self.clock_error, self.delay_s = clock_error, delay_s
        self.registers[lis2dw12.WHO_AM_I] = who_am_i
        self.registers[lis2dw12.CTRL2] = 0x04
        self.fifo, self.overrun, self.next_ns, self.stopped, self.last = [], False, None, False, [0] * 6
        self.true_times = []                  # when each sample that was read out was taken

    def write(self, register, value):
        if register == lis2dw12.CTRL2 and value & lis2dw12.SOFT_RESET:
            self.writes.append((register, value))
            for r in (*range(0x20, 0x26), 0x2E, *range(0x30, 0x37), 0x3C, 0x3D, 0x3E, 0x3F):
                self.registers[r] = 0x04 if r == lis2dw12.CTRL2 else 0x00
            self.fifo, self.next_ns = [], None
            return
        super().write(register, value)
        if register == lis2dw12.FIFO_CTRL:
            self.fifo, self.overrun = [], False
        if register == lis2dw12.CTRL1:
            self.next_ns = self.clock() + self._period() if self.registers.get(register, 0) >> 4 else None

    def power_cycle(self):
        for r in (*range(0x20, 0x26), 0x2E):
            self.registers[r] = 0x04 if r == lis2dw12.CTRL2 else 0x00
        self.fifo, self.next_ns = [], None

    def _period(self):
        rates = {bits: hz for hz, bits in lis2dw12.ODR_BITS.items()}
        return int(1e9 / (rates[self.registers[lis2dw12.CTRL1] >> 4] * (1 + self.clock_error)))

    def _sample(self):
        """Take the samples that are due by now."""
        while self.next_ns is not None and not self.stopped and self.next_ns <= self.clock():
            if self.registers.get(lis2dw12.FIFO_CTRL, 0) >> 5 == 0b110:
                if len(self.fifo) == lis2dw12.FIFO_SIZE:
                    self.fifo.pop(0)
                    self.overrun = True
                self.fifo.append((self.next_ns, self._counts(self.next_ns / 1e9 - self.delay_s)))
            self.next_ns += self._period()

    def _counts(self, t_s):
        range_g = {bits: g for g, bits in lis2dw12.FS_BITS.items()}[self.registers[lis2dw12.CTRL6] >> 4 & 3]
        mg = lis2dw12.MG_PER_DIGIT[range_g]
        digits = [round(v * 1000 / mg) for v in self._reading(t_s, self.own_axes)]
        return [max(lis2dw12.DIGIT_MIN, min(lis2dw12.DIGIT_MAX, v)) << 2 for v in digits]

    def read(self, register):
        self._sample()
        if register == lis2dw12.FIFO_SAMPLES:
            return len(self.fifo) | (lis2dw12.FIFO_OVR if self.overrun else 0)
        return super().read(register)

    def block(self, register, length):
        if register == lis2dw12.OUT_T_L:
            return [0x00, 0x02][:length]                # 27 deg C
        assert (register, length) == (lis2dw12.OUT_X_L, 6)
        self._failing()
        if self.fifo:
            t_ns, counts = self.fifo.pop(0)
            self.overrun = False
            self.last = list(struct.pack("<3h", *counts))
            self.true_times.append(t_ns)
        return self.last                                # an empty FIFO repeats the last sample, AN5038 9.4


class Rig:
    """Both sensors on one carrier and one bus, with a virtual clock that also serves time.sleep of the drivers."""

    def __init__(self, lis_address=0x19, mpu=None, lis=None, step_ns=100_000, realtime=False):
        """mpu, lis: options of SimMpu and SimLis; lis=False: no such sensor. realtime: the clock of
        this computer, for reader threads, instead of wait()."""
        self.now, self.step_ns, self.realtime = 10**12, step_ns, realtime
        self.carrier = Carrier()
        self.devices = {0x68: SimMpu(self.clock, self.carrier, 1, **dict(
            {"bias": (0.041, -0.028, 0.055), "scale": (1.004, 0.996, 1.012)}, **(mpu or {})))}
        if lis is not False:
            self.devices[lis_address] = SimLis(self.clock, self.carrier, 2, **dict(
                {"bias": (-0.012, 0.018, 0.009), "scale": (0.994, 1.006, 1.003)}, **(lis or {})))
        self.mpu, self.lis = self.devices[0x68], self.devices.get(lis_address)
        self.opened, self.schedule, self.planned = 0, [], 0

    def clock(self):
        return time.monotonic_ns() if self.realtime else self.now

    def sleep(self, seconds):
        if self.realtime:
            time.sleep(seconds)
        else:
            self.now += max(0, round(seconds * 1e9))

    # ---- smbus.SMBus
    def SMBus(self, number):
        self.opened += 1
        return self

    def _device(self, address):
        self.now += self.step_ns                        # a transfer takes time
        device = self.devices.get(address)
        if device is None or device.dead:
            raise OSError(121, "Remote I/O error (simulated)")
        return device

    def write_byte_data(self, address, register, value):
        self._device(address).write(register, value)

    def read_byte_data(self, address, register):
        return self._device(address).read(register)

    def read_i2c_block_data(self, address, register, length):
        return list(self._device(address).block(register, length))

    def close(self):
        pass

    # ---- running
    def install(self):
        """Use this bus as the module ``smbus`` and this clock in live.py. Returns a function that undoes it."""
        import live
        old_bus, old_time = sys.modules.get("smbus"), live.time
        sys.modules["smbus"] = types.SimpleNamespace(SMBus=self.SMBus)
        live.time = types.SimpleNamespace(sleep=self.sleep, monotonic=lambda: self.clock() / 1e9, strftime=old_time.strftime)

        def undo():
            live.time = old_time
            if old_bus is None:
                sys.modules.pop("smbus", None)
            else:
                sys.modules["smbus"] = old_bus
        return undo

    def at(self, after_s, action):
        """Call ``action`` at a later virtual time."""
        self.planned += 1
        bisect.insort(self.schedule, (self.now + round(after_s * 1e9), self.planned, action))

    def wait(self, seconds, readers=()):
        """Run the cycles of the readers for so long, each when it is due."""
        end = self.now + round(seconds * 1e9)
        due = {id(r): self.now for r in readers}
        while True:
            reader = min(readers, key=lambda r: due[id(r)], default=None)
            t = min(end, due[id(reader)] if reader else end)
            if self.schedule and self.schedule[0][0] <= t:
                at, _, action = self.schedule.pop(0)
                self.now = max(self.now, at)
                action()
                continue
            self.now = max(self.now, t)
            if reader is None or t >= end:
                return
            due[id(reader)] = reader.step()
