# Copied from MehmetAliAkinci/imu_odometry/i2c_guard.py (Git commit c2df793), 2026-12-14, for Imu_locations.
# Changes: this header; PROGRAMS also lists record.py and live_heading.py of Imu_locations. Everything else is
# unchanged, so the lock file (/tmp/raptor-i2c-1-0x68.lock) is the SAME one the fusion program and live.py take:
# Imu_locations and the existing programs exclude each other on the sensor. The original is not modified.
"""One program per sensor: an advisory lock per I2C bus and address. Standard library only.

The drivers (live.MPU, lis2dw12.LIS2DW12) take the lock before their first register write, so the fusion program,
live.py, calibrate_record.py and record_sensors.py cannot read or configure the same sensor at the same time. The
kernel drops the lock when the program ends, however it ends. Two sensors on one bus do not exclude each other.
A program started from an older copy of the code does not take the lock; other_readers() finds it by its name.
"""
import os
from pathlib import Path
import sys
import tempfile

try:
    import fcntl
except ImportError:          # Windows: no sensor there, but the tests check the same behaviour
    fcntl = None
    import msvcrt

FOLDER = Path("/tmp") if os.name == "posix" else Path(tempfile.gettempdir())
INFO_AT = 16                 # byte 0 is the locked one
PROGRAMS = ("live.py", "imu_odom.py", "calibrate_record.py", "record_sensors.py", "record.py", "live_heading.py")
FUSION_COMMANDS = ("live", "record")


class SensorBusy(OSError):
    pass


def _lock(fd):
    if fcntl is not None:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    else:
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)


class Claim:
    """Holds the sensor until release() or the end of the process. Raises SensorBusy if another one has it."""

    def __init__(self, bus, address):
        self.path = FOLDER / f"raptor-i2c-{bus}-{address:#04x}.lock"
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o666)
        try:
            _lock(self.fd)
        except OSError:
            holder = self._holder()
            self.release()
            raise SensorBusy(f"sensör (bus {bus}, {address:#04x}) başka bir programda açık ({holder}); "
                             "iki program aynı sensörü okuyamaz ve ayarlayamaz") from None
        os.lseek(self.fd, INFO_AT, os.SEEK_SET)
        os.write(self.fd, f"pid {os.getpid()} {Path(sys.argv[0]).name}".encode()[:80].ljust(80))

    def _holder(self):
        try:
            os.lseek(self.fd, INFO_AT, os.SEEK_SET)
            return os.read(self.fd, 80).decode("utf-8", "replace").strip() or "bilinmiyor"
        except OSError:
            return "bilinmiyor"

    def release(self):
        if self.fd is not None:
            os.close(self.fd)        # closing drops the lock
            self.fd = None


def is_reader(argv):
    """Whether a command line is a program of this project that reads the IMU."""
    if not argv or not Path(argv[0]).name.startswith("python"):
        return False                 # a shell that only carries the command as text
    for i, word in enumerate(argv[1:], start=1):
        name = Path(word).name
        if name in PROGRAMS:
            return True
        if name == "fusion_cli.py":
            return any(a in FUSION_COMMANDS for a in argv[i + 1:i + 2])
    return False


def other_readers(proc="/proc"):
    """["pid: command line"] of other running programs that read the IMU (Linux; elsewhere always empty)."""
    found = []
    for path in Path(proc).glob("[0-9]*/cmdline"):
        try:
            argv = path.read_bytes().decode("utf-8", "replace").split("\0")[:-1]
        except OSError:              # it has just ended
            continue
        if int(path.parent.name) != os.getpid() and is_reader(argv):
            found.append(f"{path.parent.name}: {' '.join(argv)}")
    return sorted(found)
