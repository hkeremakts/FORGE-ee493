"""Polls the MPU FIFO and turns complete packets into rows. Detects and accounts for every way data can be lost.

One poll:
  1. read INT_STATUS (clears it) and FIFO_COUNT;
  2. overflow flag set, or count at the FIFO size -> the FIFO lost its oldest bytes and packet alignment
     with them: reset the FIFO and record a gap (nothing is read from a FIFO that overflowed);
  3. a count that is not a multiple of 14 in three polls in a row -> misaligned FIFO: reset, gap;
  4. read the complete packets in blocks of at most 2 packets (SMBus block limit 32 bytes);
     an I2C error inside the data read -> the packets of the blocks already read are kept, the FIFO is
     reset, gap (bytes of the failed block may have been consumed);
  5. a temperature step of more than `temp_jump_counts` between consecutive samples is physically impossible
     for the die (it would be several degC in 10 ms) and means the packet boundaries are wrong: that packet
     and the rest of the block are discarded and counted, the FIFO is reset, gap;
  6. no data for `stall_timeout_s` -> registers are read back; a sensor that lost its configuration
     (supply glitch) is configured again, otherwise the FIFO is reset; either way a gap.
Nothing is ever filled in or repeated. Every discarded or missing sample is counted and reported.
"""
from dataclasses import dataclass, field
import time

from drivers import mpu6050 as reg


@dataclass
class ReaderStats:
    polls: int = 0
    polls_with_data: int = 0
    packets: int = 0
    overflows: int = 0
    overflow_flag_seen: int = 0
    overflow_count_full: int = 0
    fifo_resets: dict = field(default_factory=dict)
    i2c_errors: dict = field(default_factory=dict)
    i2c_error_total: int = 0
    partial_count_observations: int = 0
    misaligned_resets: int = 0
    temperature_jump_resets: int = 0
    discarded_packets: int = 0
    stalls: int = 0
    sensor_reconfigurations: int = 0
    register_mismatch_events: int = 0
    fifo_max_bytes: int = 0
    fifo_sum_bytes: int = 0
    fifo_count_samples: int = 0
    fifo_hist_packets: list = field(default_factory=list)
    saturation: dict = field(default_factory=lambda: {k: 0 for k in reg.PACKET_FIELDS if k != "temp"})
    max_consecutive_i2c_failures: int = 0

    def as_dict(self, fifo_bytes):
        mean = self.fifo_sum_bytes / self.fifo_count_samples if self.fifo_count_samples else None
        hist = {str(i): n for i, n in enumerate(self.fifo_hist_packets) if n}
        return {
            "polls": self.polls, "polls_with_data": self.polls_with_data, "packets_received": self.packets,
            "fifo_overflows": self.overflows, "overflow_flag_seen": self.overflow_flag_seen,
            "overflow_count_at_capacity": self.overflow_count_full, "fifo_resets": self.fifo_resets,
            "i2c_errors": self.i2c_error_total, "i2c_errors_by_operation": self.i2c_errors,
            "max_consecutive_i2c_failures": self.max_consecutive_i2c_failures,
            "partial_packet_count_observations": self.partial_count_observations,
            "misaligned_fifo_resets": self.misaligned_resets,
            "temperature_jump_resets": self.temperature_jump_resets,
            "discarded_packets": self.discarded_packets, "stalls": self.stalls,
            "sensor_reconfigurations": self.sensor_reconfigurations,
            "register_mismatch_events": self.register_mismatch_events,
            "fifo_capacity_bytes": fifo_bytes,
            "fifo_occupancy_max_bytes": self.fifo_max_bytes,
            "fifo_occupancy_max_fraction": self.fifo_max_bytes / fifo_bytes if fifo_bytes else None,
            "fifo_occupancy_mean_bytes": mean,
            "fifo_occupancy_histogram_packets": hist,
            "saturated_samples_by_axis": self.saturation,
        }


class FifoReader:
    def __init__(self, driver, settings, timestamps, events, clock=time.monotonic_ns,
                 stall_timeout_s=0.5, temp_jump_counts=500, packets_per_block=2):
        self.driver = driver
        self.model = driver.model
        self.settings = settings
        self.ts = timestamps
        self.events = events
        self.clock = clock
        self.stall_ns = int(stall_timeout_s * 1e9)
        self.temp_jump = temp_jump_counts
        self.per_block = max(1, min(packets_per_block, reg.SMBUS_BLOCK_MAX // reg.PACKET_BYTES))
        self.stats = ReaderStats(fifo_hist_packets=[0] * (self.model.fifo_bytes // reg.PACKET_BYTES + 2))
        self.last_temp = None
        self.partial_streak = 0
        self.consecutive_failures = 0
        self.reset_pending = None
        self.last_data_ns = None
        self.saturation_reported = set()

    # -- helpers --
    def _i2c_error(self, op, error):
        self.stats.i2c_error_total += 1
        self.stats.i2c_errors[op] = self.stats.i2c_errors.get(op, 0) + 1
        self.events.emit("i2c_error", level="warning", operation=op, error=str(error),
                         total=self.stats.i2c_error_total)

    def _reset(self, reason, now, **detail):
        """Reset the FIFO and mark a discontinuity. If the bus fails, retried at the next poll."""
        self.stats.fifo_resets[reason] = self.stats.fifo_resets.get(reason, 0) + 1
        self.ts.mark_discontinuity(reason, now, detail or None)
        self.events.emit("fifo_reset", level="warning", reason=reason, sample_id_next=self.ts.next_sample_id,
                         **detail)
        self.partial_streak = 0
        try:
            self.driver.reset_fifo()
            self.reset_pending = None
        except OSError as error:
            self._i2c_error("fifo_reset", error)
            self.reset_pending = reason

    def start(self):
        self.driver.start_fifo()
        self.last_data_ns = self.clock()
        self.events.emit("fifo_started", fifo_en=f"{self.settings.fifo_en_value:#04x}",
                         fifo_bytes=self.model.fifo_bytes)

    def stop(self):
        try:
            self.driver.stop_fifo()
        except OSError as error:
            self._i2c_error("fifo_stop", error)

    def reconfigure(self, reason, now):
        """Configure the sensor again (it lost its registers) and restart streaming."""
        self.stats.sensor_reconfigurations += 1
        self.ts.mark_discontinuity(reason, now)
        result = self.driver.configure(self.settings)
        self.events.emit("sensor_reconfigured", level="error", reason=reason,
                         readback={k: f"{v:#04x}" for k, v in result.readback.items()},
                         mismatches=result.mismatches)
        if result.mismatches:
            raise reg.SensorError("register readback mismatch after reconfiguration: " + "; ".join(result.mismatches))
        self.driver.start_fifo()
        self.last_data_ns = self.clock()
        self.partial_streak = 0
        self.reset_pending = None

    def check_registers(self):
        """Periodic read-back. Returns the mismatches (and reconfigures) or []."""
        now = self.clock()
        try:
            mismatches = self.driver.verify_streaming()
        except OSError as error:
            self._i2c_error("register_check", error)
            return []
        if mismatches:
            self.stats.register_mismatch_events += 1
            self.events.emit("register_mismatch", level="error", mismatches=mismatches)
            self.reconfigure("register_mismatch", now)
        return mismatches

    # -- the poll --
    def poll(self):
        """One FIFO poll. Returns the new rows (possibly empty)."""
        self.stats.polls += 1
        now = self.clock()
        if self.reset_pending:
            self._reset(self.reset_pending + "_retry", now)
            if self.reset_pending:
                return []
        try:
            status = self.driver.int_status()
            count = self.driver.fifo_count()
        except OSError as error:
            self._i2c_error("status_count", error)
            self._failure()
            self._check_stall(now)
            return []
        count_ns = self.clock()
        self.consecutive_failures = 0
        s = self.stats
        s.fifo_max_bytes = max(s.fifo_max_bytes, count)
        s.fifo_sum_bytes += count
        s.fifo_count_samples += 1
        s.fifo_hist_packets[min(count // reg.PACKET_BYTES, len(s.fifo_hist_packets) - 1)] += 1

        if status & reg.INT_FIFO_OFLOW or count >= self.model.fifo_bytes:
            s.overflows += 1
            s.overflow_flag_seen += bool(status & reg.INT_FIFO_OFLOW)
            s.overflow_count_full += count >= self.model.fifo_bytes
            self._reset("fifo_overflow", count_ns, fifo_count=count, int_status=f"{status:#04x}")
            return []
        if count % reg.PACKET_BYTES:
            s.partial_count_observations += 1
            self.partial_streak += 1
            if self.partial_streak >= 3:
                s.misaligned_resets += 1
                self._reset("misaligned_fifo_count", count_ns, fifo_count=count)
                return []
        else:
            self.partial_streak = 0
        n = count // reg.PACKET_BYTES
        if n == 0:
            self._check_stall(count_ns)
            return []

        packets, times, failed = [], [], False
        left = n
        while left:
            k = min(self.per_block, left)
            try:
                data = self.driver.read_fifo(k * reg.PACKET_BYTES)
            except OSError as error:
                self._i2c_error("fifo_read", error)
                failed = True
                break
            end_ns = self.clock()
            if len(data) != k * reg.PACKET_BYTES:
                self._i2c_error("fifo_read_short", f"{len(data)} of {k * reg.PACKET_BYTES} bytes")
                failed = True
                break
            block = reg.parse_packets(data)
            packets += block
            times += [end_ns] * k
            left -= k

        good, bad_at = self._alignment_check(packets)
        if bad_at is not None:
            s.temperature_jump_resets += 1
            s.discarded_packets += len(packets) - bad_at
            self.events.emit("temperature_jump", level="error", discarded_packets=len(packets) - bad_at,
                             previous_temp_raw=self.last_temp if bad_at == 0 else packets[bad_at - 1][3],
                             temp_raw=packets[bad_at][3])
        rows = self.ts.assign(good, times[:len(good)], count_ns, n) if good else []
        if good:
            self.last_temp = good[-1][3]
            s.packets += len(good)
            s.polls_with_data += 1
            self.last_data_ns = count_ns
            self._saturation(good)
        if bad_at is not None:
            self._reset("temperature_jump", self.clock())
        elif failed:
            self._reset("i2c_error_during_fifo_read", self.clock(), packets_kept=len(good), packets_expected=n)
        return rows

    def _alignment_check(self, packets):
        last = self.last_temp
        for i, packet in enumerate(packets):
            if last is not None and abs(packet[3] - last) > self.temp_jump:
                return packets[:i], i
            last = packet[3]
        return packets, None

    def _saturation(self, packets):
        sat = self.stats.saturation
        lo, hi = reg.RAIL_COUNTS
        for packet in packets:
            for name, value in zip(reg.PACKET_FIELDS, packet):
                if name != "temp" and (value == lo or value == hi):
                    sat[name] += 1
                    if name not in self.saturation_reported:
                        self.saturation_reported.add(name)
                        self.events.emit("saturation", level="warning", axis=name, value=value,
                                         sample_id=self.ts.next_sample_id)

    def _failure(self):
        self.consecutive_failures += 1
        self.stats.max_consecutive_i2c_failures = max(self.stats.max_consecutive_i2c_failures,
                                                      self.consecutive_failures)

    def _check_stall(self, now):
        if self.last_data_ns is None or now - self.last_data_ns < self.stall_ns:
            return
        self.stats.stalls += 1
        self.last_data_ns = now          # next check after another timeout
        try:
            mismatches = self.driver.verify_streaming()
        except OSError as error:
            self._i2c_error("stall_check", error)
            self.events.emit("stall", level="error", registers="unreadable", consecutive_failures=self.consecutive_failures)
            self.ts.mark_discontinuity("stall_sensor_unreachable", now)
            return
        self.events.emit("stall", level="error", registers_ok=not mismatches, mismatches=mismatches)
        try:
            if mismatches:
                self.reconfigure("sensor_lost_configuration", now)
            else:
                self._reset("stall_no_data", now)
        except OSError as error:
            self._i2c_error("stall_recovery", error)
            self.ts.mark_discontinuity("stall_recovery_failed", now)
