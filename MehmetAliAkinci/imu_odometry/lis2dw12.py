"""LIS2DW12 three-axis accelerometer on I2C: raw data only. It has no gyro. NOT YET RUN ON HARDWARE.

Sources: ST datasheet DS11811 Rev 9 (September 2024) and application note AN5038 Rev 6 (September 2023), both
downloaded from st.com on 2026-12-11; register addresses and bit fields compared with ST's own driver (lis2dw12-pid,
lis2dw12_reg.h). Sections are given next to each value.

Same shape as live.MPU (description(), close(), set-up with read-back), but deliberately without read(): that method
promises three gyro values, and fusion.sensors.ImuReader feeds it to the position filters. poll() returns raw samples.

Samples come from the sensor's FIFO in continuous mode (DS 5.3.3). Each poll asks how many samples are unread and
reads exactly that many, so a sample is never stored twice and a late poll loses nothing until 32 samples are waiting.
An overrun is reported by the sensor (FIFO_OVR) and stored with the data. The other way, polling DRDY, loses samples
silently whenever the program is late by more than one sample period.

Time: the sensor gives none. Stored is when the number of unread samples was read: the newest of them was taken at
most one sample period before that, the others earlier. sample_times() estimates the sampling times afterwards.
"""
import struct
import time

from i2c_guard import Claim

# Registers: DS table 21.
OUT_T_L, WHO_AM_I, CTRL1, CTRL2, CTRL3, CTRL4, CTRL5, CTRL6 = 0x0D, 0x0F, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25
STATUS, OUT_X_L, FIFO_CTRL, FIFO_SAMPLES = 0x27, 0x28, 0x2E, 0x2F
X_OFS_USR, Y_OFS_USR, Z_OFS_USR, CTRL7 = 0x3C, 0x3D, 0x3E, 0x3F
NAMES = {CTRL1: "CTRL1", CTRL2: "CTRL2", CTRL3: "CTRL3", CTRL4: "CTRL4_INT1_PAD_CTRL", CTRL5: "CTRL5_INT2_PAD_CTRL",
         CTRL6: "CTRL6", FIFO_CTRL: "FIFO_CTRL", X_OFS_USR: "X_OFS_USR", Y_OFS_USR: "Y_OFS_USR", Z_OFS_USR: "Z_OFS_USR",
         CTRL7: "CTRL7"}
CHIP_ID = 0x44                        # DS 8.3
ADDRESSES = (0x18, 0x19)              # DS 6.1.1: SA0/SDO low, high (it has an internal pull-up)
SOFT_RESET, BDU, IF_ADD_INC = 0x40, 0x08, 0x04     # CTRL2, DS 8.5
HIGH_PERFORMANCE = 0b01 << 2          # CTRL1 MODE[1:0], DS table 30: 14 bit
LOW_NOISE = 0x04                      # CTRL6, DS 8.9
CONTINUOUS = 0b110 << 5               # FIFO_CTRL FMode[2:0], DS table 55
FIFO_OVR, FIFO_UNREAD = 0x40, 0x3F    # FIFO_SAMPLES, DS table 57
FIFO_SIZE = 32

ODR_BITS = {12.5: 0b0010, 25: 0b0011, 50: 0b0100, 100: 0b0101, 200: 0b0110, 400: 0b0111}     # DS table 29
FS_BITS = {2: 0b00, 4: 0b01, 8: 0b10, 16: 0b11}                                              # DS table 42
BANDWIDTH = {2: 0b00, 4: 0b01, 10: 0b10, 20: 0b11}     # cut-off = ODR / key, DS table 41
SETTLING = {2: 1, 4: 2, 10: 5, 20: 11}                 # samples, largest for ODR <= 800 Hz, AN5038 tables 12 and 13
MG_PER_DIGIT = {2: 0.244, 4: 0.488, 8: 0.976, 16: 1.952}      # 14-bit digits, DS table 3 (typical values)
DIGIT_MIN, DIGIT_MAX = -8192, 8191                     # 14-bit two's complement
G = 9.80665

NO_DATA_S = 0.5                       # s without a new sample: the sensor is not measuring any more


class SetupError(RuntimeError):
    """Not the expected chip, or a register did not keep the value written to it."""


def to_digits(counts):
    """Output registers (16 bit, left-aligned, DS 8.12) to the 14-bit value."""
    return counts >> 2


def to_g(counts, range_g):
    return to_digits(counts) * MG_PER_DIGIT[range_g] / 1000


def to_ms2(counts, range_g):
    return to_g(counts, range_g) * G


class LIS2DW12:
    kind = "lis"
    columns = ("seq", "batch_start_ns", "batch_end_ns", "unread", "index", "discontinuity", "ax", "ay", "az")
    # 200 Hz gives 4 or 5 samples per poll. Not a multiple of the sample period, so that the polls fall on all
    # phases of it and sample_times() gets narrow bounds.
    period_s = 0.023

    def __init__(self, bus=1, address=0x19, range_g=2, odr_hz=200, bandwidth=4, open_bus=None,
                 clock=time.monotonic_ns, sleep=time.sleep):
        """bandwidth: cut-off = odr_hz / bandwidth. 200 Hz / 4 = 50 Hz is the closest to the 41 Hz of the MPU6500."""
        for value, allowed in ((address, ADDRESSES), (range_g, FS_BITS), (odr_hz, ODR_BITS), (bandwidth, BANDWIDTH)):
            if value not in allowed:
                raise ValueError(f"LIS2DW12: {value} is not one of {', '.join(map(str, allowed))}")
        self.bus_number, self.address, self.range_g, self.odr_hz = bus, address, range_g, odr_hz
        self.bandwidth, self.clock, self.sleep = bandwidth, clock, sleep
        if open_bus is None:
            from smbus import SMBus as open_bus      # python3-smbus, as live.MPU
        self.claim = Claim(bus, address)             # before any write: one program per sensor
        self.bus = None
        try:
            self.bus = open_bus(bus)
            self._configure()
        except BaseException:
            self.close()
            raise

    # ---- set-up
    def _read(self, register):
        return self.bus.read_byte_data(self.address, register)

    def _write(self, register, value):
        self.bus.write_byte_data(self.address, register, value)

    def _configure(self):
        self.who_am_i = self._read(WHO_AM_I)
        if self.who_am_i != CHIP_ID:
            raise SetupError(f"{self.address:#04x} adresindeki çip LIS2DW12 değil (WHO_AM_I {self.who_am_i:#04x}, "
                             f"beklenen {CHIP_ID:#04x}); hiçbir yazmaç yazılmadı")
        self._write(CTRL2, SOFT_RESET | IF_ADD_INC)         # no setting of an earlier program is left over
        for _ in range(50):
            if not self._read(CTRL2) & SOFT_RESET:          # takes 5 us, AN5038 5.9
                break
            self.sleep(0.001)
        else:
            raise SetupError("LIS2DW12 sıfırlanamadı (SOFT_RESET biti silinmiyor)")
        self.written = {
            CTRL2: BDU | IF_ADD_INC,                        # both bytes of a value from the same sample
            CTRL3: 0x00, CTRL4: 0x00, CTRL5: 0x00,          # no self-test, no interrupt pins
            CTRL6: BANDWIDTH[self.bandwidth] << 6 | FS_BITS[self.range_g] << 4 | LOW_NOISE,    # low-pass path
            X_OFS_USR: 0x00, Y_OFS_USR: 0x00, Z_OFS_USR: 0x00, CTRL7: 0x00,                    # no user offset
            CTRL1: ODR_BITS[self.odr_hz] << 4 | HIGH_PERFORMANCE,                              # starts measuring
            FIFO_CTRL: CONTINUOUS,
        }
        for register, value in self.written.items():
            self._write(register, value)
        self.readback = self._readback()
        wrong = self._differences(self.readback)
        if wrong:
            raise SetupError("LIS2DW12 ayarı tutmadı: " + ", ".join(wrong))
        self.discard = SETTLING[self.bandwidth] + 1         # + the first one after switching the FIFO on, DS 5.3
        self.discontinuity = "start"
        self.last_sample_ns = self.clock()

    def _readback(self):
        return {register: self._read(register) for register in self.written}

    def _differences(self, values):
        return [f"{NAMES[r]} yazılan {self.written[r]:#04x}, okunan {v:#04x}" for r, v in values.items()
                if v != self.written[r]]

    def description(self):
        def registers(values):
            return {NAMES[r]: f"{v:#04x}" for r, v in values.items()}

        return {
            "kind": self.kind, "model": "LIS2DW12", "who_am_i": f"{self.who_am_i:#04x}", "bus": self.bus_number,
            "address": hex(self.address), "written": registers(self.written), "readback": registers(self.readback),
            "setup_warnings": [], "factory_offsets": None, "mode": "high-performance, 14 bit, low noise",
            "range_g": self.range_g, "acc_g_per_count": MG_PER_DIGIT[self.range_g] / 1000, "count_shift": 2,
            "acc_rail_counts": [DIGIT_MIN, DIGIT_MAX], "nominal_rate_hz": self.odr_hz,
            "accel_bandwidth_hz": self.odr_hz / self.bandwidth, "accel_delay_ms": None,
            "discarded_at_start": SETTLING[self.bandwidth] + 1,
            "time_source": "pi_monotonic_fifo_count: when the number of unread samples was read, NOT the sampling time; "
                           "the filter delay is not given in the datasheet",
        }

    # ---- data
    def poll(self):
        """New samples as rows of ``columns`` without seq; empty if there is none. Raises OSError if reading fails."""
        start = self.clock()
        fifo = self._read(FIFO_SAMPLES)
        end = self.clock()
        unread = fifo & FIFO_UNREAD
        if unread > FIFO_SIZE:
            raise OSError(f"LIS2DW12: anlamsız FIFO doluluğu {unread}")
        if fifo & FIFO_OVR:
            self._break("overrun")
        elif unread == FIFO_SIZE:
            self._break("fifo_full")          # the oldest may be overwritten between this and the next read
        if not unread and end - self.last_sample_ns > NO_DATA_S * 1e9:
            raise OSError(f"LIS2DW12 {NO_DATA_S} s boyunca yeni örnek üretmedi")
        rows = []
        for index in range(unread):
            try:
                data = self.bus.read_i2c_block_data(self.address, OUT_X_L, 6)
            except OSError:
                self._break("read_error")     # the sample may have left the FIFO without reaching this program
                if rows:
                    break                     # what was read is good; the next poll meets the fault again if it stays
                raise
            self.last_sample_ns = end
            if self.discard:
                self.discard -= 1
                continue
            rows.append((start, end, unread, index, self.discontinuity, *struct.unpack("<3h", bytes(data))))
            self.discontinuity = ""
        return rows

    def _break(self, why):
        """Samples are missing before the next one; nothing is filled in."""
        known = [w for w in self.discontinuity.split("+") if w]
        if why not in known:
            self.discontinuity = "+".join(known + [why])

    def check(self):
        """State for the event log. Raises SetupError if the sensor lost its set-up (for example a power dip)."""
        wrong = self._differences(self._readback())
        if wrong:
            raise SetupError("LIS2DW12 ayarını kaybetti (besleme kesintisi?): " + ", ".join(wrong))
        raw, = struct.unpack("<h", bytes(self.bus.read_i2c_block_data(self.address, OUT_T_L, 2)))
        return {"status": self._read(STATUS), "temp_raw": raw, "temp_c": round(raw / 256 + 25, 2)}    # DS 8.1

    def close(self):
        if self.bus is not None:
            self.bus.close()
        self.claim.release()


def probe(bus, open_bus=None):
    """{address: WHO_AM_I or None} of both possible addresses. Reads one register each, writes nothing."""
    if open_bus is None:
        from smbus import SMBus as open_bus
    handle, found = open_bus(bus), {}
    try:
        for address in ADDRESSES:
            try:
                found[address] = handle.read_byte_data(address, WHO_AM_I)
            except OSError:
                found[address] = None
    finally:
        handle.close()
    return found


# ---- sampling times, afterwards
BLOCK_S = 10.0            # s, the sensor's clock is taken as constant over this long


def sample_times(rows, nominal_hz):
    """Estimated sampling times (ns) of the rows of one recording and how good they are.

    Between two discontinuities the samples are equally spaced. Every poll bounds them: the newest unread sample
    existed at batch_end, the one after it did not exist at batch_start. Each block of BLOCK_S gets a straight
    line through the middle of these bounds. The delay of the sensor's filter is not known and not removed.
    Returns (times, {"rate_hz", "half_width_ms"}); half_width_ms: largest half distance between the bounds.
    """
    times, periods, widths = [], [], []
    start = 0
    for i in range(1, len(rows) + 1):
        if i == len(rows) or rows[i][4]:
            part, period, width = _segment_times(rows[start:i], 1e9 / nominal_hz)
            times += part
            if period:
                periods.append((i - start, period))
            widths.append(width)
            start = i
    total = sum(n for n, _ in periods)
    return times, {"rate_hz": 1e9 * total / sum(n * p for n, p in periods) if total else None,
                   "half_width_ms": max(widths) / 1e6 if widths else None}


def _segment_times(rows, nominal):
    """(times, measured period or None, half width) in ns, for rows without a discontinuity."""
    newest = {}                                   # last sample of each poll: index -> (start, end)
    for i, row in enumerate(rows):
        if row[3] == row[2] - 1:                  # incomplete polls say nothing about the newest sample
            newest[i] = (row[0], row[1])
    polls = [(i, *bounds) for i, bounds in newest.items()]
    if not polls:
        return [rows[-1][1] - nominal * (rows[-1][2] - row[3] - 0.5) for row in rows], None, nominal
    span = polls[-1][2] - polls[0][1]
    blocks = max(1, round(span / (BLOCK_S * 1e9)))
    anchors = []
    for k in range(blocks):
        part = polls[len(polls) * k // blocks:len(polls) * (k + 1) // blocks]
        anchors.append(_line(part, nominal))
    measured = [a[1] for a in anchors if a[3]]
    times = []
    for i in range(len(rows)):
        after = next((k for k, a in enumerate(anchors) if a[0] >= i), len(anchors))
        if 0 < after < len(anchors):              # between two block centres
            (i0, _, t0, _, _), (i1, _, t1, _, _) = anchors[after - 1], anchors[after]
            times.append(t0 + (t1 - t0) * (i - i0) / (i1 - i0))
        else:
            centre, period, t, _, _ = anchors[0 if after == 0 else -1]
            times.append(t + period * (i - centre))
    return times, sum(measured) / len(measured) if measured else None, max(a[4] for a in anchors)


def _line(polls, nominal):
    """(centre index, period, time at the centre, period was measured, half width) through the bounds of some polls."""
    centre = sum(p[0] for p in polls) / len(polls)
    middle = [(p[1] + p[2]) / 2 for p in polls]
    mean = sum(middle) / len(middle)
    spread = sum((p[0] - centre) ** 2 for p in polls)
    measured = len(polls) >= 10 and polls[-1][2] - polls[0][1] > 0.5e9
    period = sum((p[0] - centre) * (m - mean) for p, m in zip(polls, middle)) / spread if measured else nominal
    upper = min(end - period * (i - centre) for i, _, end in polls)
    lower = max(start - period * (i + 1 - centre) for i, start, _ in polls)
    return centre, period, (upper + lower) / 2, measured, abs(upper - lower) / 2
