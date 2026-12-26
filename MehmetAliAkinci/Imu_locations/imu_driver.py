"""MPU6500 driver for the Imu_locations heading module (Raspberry Pi 4, I2C bus 1, address 0x68).

Hardware side only: register set-up with read-back, the 14-byte data read, and Sampler, the fixed-rate polling
loop with a register watchdog and I2C error recovery. Standard library + python3-smbus; nothing is estimated here.

Register values (part A specification): PWR_MGMT_1 0x01 (wake, gyro PLL clock), SMPLRT_DIV (default 0x09),
CONFIG DLPF_CFG (default 4), GYRO_CONFIG 0x00 (+-250 deg/s, FCHOICE_B 00), ACCEL_CONFIG 0x00 (+-2 g),
ACCEL_CONFIG2 A_DLPF_CFG (default 4, ACCEL_FCHOICE_B 0).

SMPLRT_DIV 9 gives a 100 Hz sensor output, the same as the 100 Hz polling: the two clocks beat and about 0.06 % of
the reads return the previous sample again (measured, part A, 2026-12-14). SMPLRT_DIV 4 (200 Hz output) is the
option against that; the default stays 9 until the owner approves a change.

Sources and their status:
- Register addresses, ACCEL_CONFIG2 bit layout and the accelerometer DLPF table: as documented in
  imu_odometry/live.py (MPU-9255 register map RM-000008 rev 1.0; MPU-6500 product specification rev 1.3).
- Gyro DLPF table and the SMPLRT_DIV rule (output rate = 1 kHz / (1 + SMPLRT_DIV), effective only when
  FCHOICE_B = 00 and 0 < DLPF_CFG < 7): transcribed from the MPU-9250 register map (CONFIG and SMPLRT_DIV
  sections); not re-downloaded on 2026-12-14. Entry 3 agrees with imu_odometry/live.py. Expected consequence,
  to be checked with the DLPF 0 / DLPF 4 recordings: with DLPF_CFG 0 the gyro registers update at 8 kHz,
  SMPLRT_DIV has no effect, and 100 Hz polling aliases gyro noise of up to 250 Hz bandwidth.
"""
from collections import namedtuple
import struct
import time

BUS, ADDRESS = 1, 0x68
EXPECTED_WHO_AM_I = 0x70            # MPU6500
WHO_AM_I = 0x75
DATA_START = 0x3B                   # ACCEL_XOUT_H .. GYRO_ZOUT_L: ax ay az temp gx gy gz, big-endian int16
SMPLRT_DIV, CONFIG, GYRO_CONFIG, ACCEL_CONFIG, ACCEL_CONFIG2 = 0x19, 0x1A, 0x1B, 0x1C, 0x1D
PWR_MGMT_1 = 0x6B
NAMES = {PWR_MGMT_1: "PWR_MGMT_1", SMPLRT_DIV: "SMPLRT_DIV", CONFIG: "CONFIG", GYRO_CONFIG: "GYRO_CONFIG",
         ACCEL_CONFIG: "ACCEL_CONFIG", ACCEL_CONFIG2: "ACCEL_CONFIG2"}

# (3 dB bandwidth Hz, delay ms, internal rate Hz) per DLPF setting 0-7; see the module docstring for sources.
GYRO_DLPF = {0: (250, 0.97, 8000), 1: (184, 2.9, 1000), 2: (92, 3.9, 1000), 3: (41, 5.9, 1000),
             4: (20, 9.9, 1000), 5: (10, 17.85, 1000), 6: (5, 33.48, 1000), 7: (3600, 0.17, 8000)}
ACCEL_DLPF = {0: (460, 1.94, 1000), 1: (184, 5.80, 1000), 2: (92, 7.80, 1000), 3: (41, 11.80, 1000),
              4: (20, 19.80, 1000), 5: (10, 35.70, 1000), 6: (5, 66.96, 1000), 7: (460, 1.94, 1000)}

# Bits of the flags column.
FLAG_GAP = 1        # time since the previous sample > 1.5 nominal periods
FLAG_REINIT = 2     # within reinit_s after the sensor was (re)configured during the run
FLAG_RETRY = 4      # the read succeeded only after an I2C retry
GAP_FACTOR = 1.5
LONG_GAP_NS = 50_000_000    # gaps from 50 ms on are also written to events.csv

Sample = namedtuple("Sample", "t_ns raw flags")     # raw: (ax, ay, az, temp, gx, gy, gz) int16 counts
STATS = ("samples", "gaps", "long_gaps", "late_cycles", "read_errors", "retried_samples", "failed_cycles",
         "outages", "reopen_attempts", "reopens", "watchdog_checks", "watchdog_read_errors", "register_changes",
         "reconfigures", "reconfigure_failures", "max_dt_ns")


class SensorError(Exception):
    """Wrong sensor, or a register that does not keep the written value."""


def register_plan(gyro_dlpf=4, accel_dlpf=4, smplrt_div=9):
    """((register, value), ...) in write order. PWR_MGMT_1 first: the sensor must be awake for the rest."""
    for name, value, allowed in (("gyro_dlpf", gyro_dlpf, range(8)), ("accel_dlpf", accel_dlpf, range(8)),
                                 ("smplrt_div", smplrt_div, range(256))):
        if value not in allowed:
            raise ValueError(f"{name} must be {allowed.start}-{allowed.stop - 1}, got {value!r}")
    return ((PWR_MGMT_1, 0x01), (SMPLRT_DIV, smplrt_div), (CONFIG, gyro_dlpf), (GYRO_CONFIG, 0x00),
            (ACCEL_CONFIG, 0x00), (ACCEL_CONFIG2, accel_dlpf))


def gyro_output_rate_hz(gyro_dlpf, smplrt_div):
    """Expected gyro data rate from the register-map rule (see the module docstring); not measured."""
    internal = GYRO_DLPF[gyro_dlpf][2]
    return internal / (1 + smplrt_div) if 0 < gyro_dlpf < 7 else internal


def hex_registers(values):
    return {NAMES[register]: f"{value:#04x}" for register, value in values.items()}


def open_smbus(number=BUS):
    from smbus import SMBus     # python3-smbus; smbus2 0.5.0 crashed on this Pi (imu_odometry/live.py)
    return SMBus(number)


class Mpu6500:
    """One configured sensor on an smbus-like object (read_byte_data, write_byte_data, read_i2c_block_data)."""

    def __init__(self, bus, plan, address=ADDRESS, attempts=3, sleep=time.sleep):
        self.bus, self.plan, self.address, self.attempts, self.sleep = bus, plan, address, attempts, sleep
        self.who_am_i = None
        self.readback = {}

    def configure(self):
        """Check WHO_AM_I before any write, then write each register and read it back (up to ``attempts``)."""
        self.who_am_i = self.bus.read_byte_data(self.address, WHO_AM_I)
        if self.who_am_i != EXPECTED_WHO_AM_I:
            raise SensorError(f"WHO_AM_I {self.who_am_i:#04x}, expected {EXPECTED_WHO_AM_I:#04x} (MPU6500); "
                              "nothing was written")
        was_awake = self.bus.read_byte_data(self.address, PWR_MGMT_1) == 0x01
        readback = {}
        for register, value in self.plan:
            for _ in range(self.attempts):
                self.bus.write_byte_data(self.address, register, value)
                if register == PWR_MGMT_1 and not was_awake:
                    self.sleep(0.05)        # wake-up and clock switch; skipped when already awake on the PLL
                got = self.bus.read_byte_data(self.address, register)
                if got == value:
                    break
            else:
                raise SensorError(f"{NAMES[register]} written {value:#04x}, read back {got:#04x} "
                                  f"({self.attempts} attempts)")
            readback[register] = got
        self.readback = readback

    def read_config(self):
        """Current values of the six configured registers (two I2C transactions)."""
        block = self.bus.read_i2c_block_data(self.address, SMPLRT_DIV, 5)
        values = dict(zip((SMPLRT_DIV, CONFIG, GYRO_CONFIG, ACCEL_CONFIG, ACCEL_CONFIG2), block))
        values[PWR_MGMT_1] = self.bus.read_byte_data(self.address, PWR_MGMT_1)
        return values

    def changed(self, values):
        """{name: (written, read)} of the registers that no longer hold the written value."""
        return {NAMES[r]: (want, values.get(r)) for r, want in self.plan if values.get(r) != want}

    def read_raw(self):
        """ax, ay, az, temp, gx, gy, gz as signed 16-bit counts (one 14-byte burst read)."""
        return struct.unpack(">7h", bytes(self.bus.read_i2c_block_data(self.address, DATA_START, 14)))


class Sampler:
    """Polls the sensor every 1/rate_hz s on the monotonic clock; a late cycle is not caught up.

    samples() yields Sample(t_ns, raw, flags); t_ns is the midpoint of the 14-byte read. I2C errors never end
    the loop: a read is retried ``retries`` times at once, a failed cycle is counted, and after ``reopen_s`` of
    failures the bus is re-opened and the sensor fully re-configured every ``reopen_s`` until it answers.
    Every ``watchdog_s`` the configured registers are read back; a changed register is reported with
    the time of the last good check (the change happened in between), the sensor is re-configured, and the
    samples of the next ``reinit_s`` carry FLAG_REINIT. on_event(t_ns, kind, detail) receives every event.
    """

    def __init__(self, open_bus, plan, on_event, rate_hz=100.0, watchdog_s=1.0, reinit_s=1.0, retries=2,
                 reopen_s=0.5, settle_s=0.5, clock=time.monotonic_ns, sleep=time.sleep):
        self.open_bus, self.plan, self.on_event = open_bus, plan, on_event
        self.period_ns = round(1e9 / rate_hz)
        self.watchdog_ns, self.reinit_ns = round(watchdog_s * 1e9), round(reinit_s * 1e9)
        self.reopen_ns, self.retries, self.settle_s = round(reopen_s * 1e9), retries, settle_s
        self.clock, self.sleep = clock, sleep
        self.stats = dict.fromkeys(STATS, 0)
        self.bus = self.mpu = None
        self.last_error = ""
        self._reopen_error = None
        self._stopping = False

    # ----------------------------------------------------------------- set-up
    def open(self):
        """Open and configure; start-up errors (OSError, SensorError) are raised to the caller."""
        self.bus = self.open_bus()
        try:
            self.mpu = Mpu6500(self.bus, self.plan, sleep=self.sleep)
            self.mpu.configure()
        except BaseException:
            self.close()
            raise
        self.sleep(self.settle_s)

    def description(self):
        return {"bus": BUS, "address": f"{ADDRESS:#04x}", "who_am_i": f"{self.mpu.who_am_i:#04x}",
                "written": hex_registers(dict(self.plan)), "readback": hex_registers(self.mpu.readback)}

    def close(self):
        if self.bus is not None and hasattr(self.bus, "close"):
            try:
                self.bus.close()
            except OSError:
                pass
        self.bus = None

    def stop(self):
        """Safe from a signal handler: the loop ends after the current cycle."""
        self._stopping = True

    # ----------------------------------------------------------------- loop
    def _event(self, kind, detail=None, t_ns=None):
        self.on_event(self.clock() if t_ns is None else t_ns, kind, detail or {})

    def _read(self):
        """(raw or None, attempts used)."""
        if self.mpu is None:
            return None, 0
        for attempt in range(1, self.retries + 2):
            try:
                return self.mpu.read_raw(), attempt
            except OSError as error:
                self.stats["read_errors"] += 1
                self.last_error = f"{type(error).__name__}: {error}"
        return None, self.retries + 1

    def _reopen(self):
        self.stats["reopen_attempts"] += 1
        self.close()
        self.mpu = None
        try:
            self.bus = self.open_bus()
            mpu = Mpu6500(self.bus, self.plan, sleep=self.sleep)
            mpu.configure()
        except (OSError, SensorError) as error:
            text = f"{type(error).__name__}: {error}"
            if text != self._reopen_error:          # one event per new error text, not one per attempt
                self._event("reopen_failed", {"error": text})
                self._reopen_error = text
            return False
        self.mpu, self._reopen_error = mpu, None
        self.stats["reopens"] += 1
        self._event("reopened", {"readback": hex_registers(mpu.readback)})
        return True

    def _watchdog(self, last_ok_ns):
        """'ok', 'fixed' (changed, re-configured), 'broken' (changed, re-configuration failed) or 'unread'."""
        self.stats["watchdog_checks"] += 1
        try:
            values = self.mpu.read_config()
        except OSError as error:
            self.stats["watchdog_read_errors"] += 1
            self._event("watchdog_read_failed", {"error": f"{type(error).__name__}: {error}"})
            return "unread"
        changed = self.mpu.changed(values)
        if not changed:
            return "ok"
        self.stats["register_changes"] += 1
        self._event("register_changed", {
            "changed": {name: [f"{want:#04x}", None if got is None else f"{got:#04x}"]
                        for name, (want, got) in changed.items()},
            "all_read": hex_registers(values), "last_ok_check_ns": last_ok_ns})
        try:
            self.mpu.configure()
        except (OSError, SensorError) as error:
            self.stats["reconfigure_failures"] += 1
            self._event("reconfigure_failed", {"error": f"{type(error).__name__}: {error}"})
            return "broken"
        self.stats["reconfigures"] += 1
        self._event("reconfigured", {"readback": hex_registers(self.mpu.readback)})
        return "fixed"

    def samples(self):
        stats, period = self.stats, self.period_ns
        due = last_ok_check = self.clock()
        next_check = due + self.watchdog_ns
        last_t = None
        reinit_until = 0
        outage_start = last_reopen = None
        failed_in_outage = 0
        while not self._stopping:
            start = self.clock()
            raw, attempts = self._read()
            if raw is not None:
                end = self.clock()
                t = (start + end) // 2
                flags = 0
                if attempts > 1:
                    flags |= FLAG_RETRY
                    stats["retried_samples"] += 1
                if outage_start is not None:
                    self._event("i2c_recovered", {"outage_s": round((t - outage_start) / 1e9, 3),
                                                  "failed_cycles": failed_in_outage, "last_error": self.last_error})
                    outage_start = None
                if last_t is not None:
                    dt = t - last_t
                    stats["max_dt_ns"] = max(stats["max_dt_ns"], dt)
                    if dt > GAP_FACTOR * period:
                        flags |= FLAG_GAP
                        stats["gaps"] += 1
                        if dt >= LONG_GAP_NS:
                            stats["long_gaps"] += 1
                            self._event("long_gap", {"dt_ms": round(dt / 1e6, 2)}, t)
                if t < reinit_until:
                    flags |= FLAG_REINIT
                last_t = t
                stats["samples"] += 1
                yield Sample(t, raw, flags)
            else:
                now = self.clock()
                stats["failed_cycles"] += 1
                if outage_start is None:
                    outage_start, last_reopen, failed_in_outage = now, now, 0
                    stats["outages"] += 1
                    self._event("i2c_error", {"error": self.last_error})
                failed_in_outage += 1
                if now - last_reopen >= self.reopen_ns:
                    last_reopen = now
                    if self._reopen():
                        reinit_until = self.clock() + self.reinit_ns
            now = self.clock()
            if outage_start is not None or self.mpu is None:
                next_check = now + self.watchdog_ns
            elif now >= next_check:
                result = self._watchdog(last_ok_check)
                now = self.clock()
                if result in ("fixed", "broken"):
                    reinit_until = now + self.reinit_ns
                if result in ("ok", "fixed"):
                    last_ok_check = now     # "fixed": the registers were just written and read back
                next_check = now + self.watchdog_ns
            due += period
            delay = due - self.clock()
            if delay > 0:
                self.sleep(delay / 1e9)
            else:
                stats["late_cycles"] += 1
                due = self.clock()
