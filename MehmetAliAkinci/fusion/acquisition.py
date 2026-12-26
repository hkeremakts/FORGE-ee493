"""Live acquisition on the Pi: the IMU and UWB reader threads feeding a Runtime's inbox.

The tag's serial port is opened once, by communication.serial_source.SerialSource (exclusive on Linux), so the
UWB live map and this program cannot both run: stop the map first (live_map.ps1 -Stop).
"""
from . import paths  # noqa: F401
from .imu_profile import checked, summary
from .sensors import ImuReader, UwbReader
from .timebase import to_ns

DEFAULT_SERIAL = '/dev/serial/by-id/usb-SEGGER_J-Link_000760231265-if00'   # as uwb_cli.py


def mpu_opener(accel_dlpf=3, profile=None, accel_range_g=2):
    """The MPU6500/MPU6050 driver of imu_odometry/live.py, with its register set-up and read-back.

    profile: the calibration profile in use, if any; another sensor than its own is refused.
    """
    def open_mpu():
        from live import MPU   # imu_odometry/live.py; needs python3-smbus (only on the Pi)
        return MPU(accel_dlpf, accel_range_g)
    return checked(open_mpu, profile)


def serial_opener(port, stats):
    def open_serial(on_reconnect, on_error):
        from communication.serial_source import SerialSource
        return SerialSource(port, stats, on_reconnect, None, None, on_error)
    return open_serial


class LiveAcquisition:
    def __init__(self, runtime, imu_opener=None, serial=None, capture_stats=None, imu_profile=None):
        """imu_opener None: no IMU reader. serial None: no UWB reader."""
        from communication.capture import CaptureStats
        timing = runtime.config.timing
        self.runtime = runtime
        self.imu_profile = imu_profile
        self.capture = capture_stats or CaptureStats()
        self.imu = None if imu_opener is None else ImuReader(
            imu_opener, runtime.inbox.emit, timing.imu_period_s, latency_ns=to_ns(timing.imu_latency_s))
        self.uwb = None if serial is None else UwbReader(
            serial_opener(serial, self.capture) if isinstance(serial, str) else serial,
            runtime.inbox.emit, latency_ns=to_ns(timing.uwb_latency_s))
        self.serial = serial if isinstance(serial, str) else None
        runtime.on_session.append(self._session_changed)
        runtime.info_provider = self.info

    def _session_changed(self, session):
        if self.uwb is not None:
            self.uwb.tap.sink = None if session is None else session.raw

    def info(self):
        return {'imu_sensor': None if self.imu is None else self.imu.description,
                'imu_profile': summary(self.imu_profile),
                'imu_reader': None if self.imu is None else {'period_s': self.imu.period_s},
                'uwb_serial_port': self.serial, 'uwb_reader': self.uwb is not None, 'readers_at_start': self.status()}

    def status(self):
        return {'imu': None if self.imu is None else dict(self.imu.stats),
                'uwb': None if self.uwb is None else dict(self.uwb.stats, serial=self.capture.as_dict(),
                                                         raw_bytes=self.uwb.tap.bytes)}

    def start(self):
        for reader in (self.imu, self.uwb):
            if reader is not None:
                reader.start()

    def stop(self):
        for reader in (self.imu, self.uwb):
            if reader is not None:
                reader.stop()
        for reader in (self.imu, self.uwb):
            if reader is not None:
                reader.join(timeout=3)
