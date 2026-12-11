"""One program per sensor. Compatible with imu_odometry/i2c_guard.py (same lock file, same protocol), so this
recorder, the fusion program, live.py, calibrate_record.py and record_sensors.py exclude each other.

The lock is an advisory flock on /tmp/raptor-i2c-<bus>-<address>.lock taken before the first register access;
the kernel drops it when the process ends, however it ends. Older scripts that do not take the lock are found
by name in /proc (Linux only).
"""
import os
from pathlib import Path
import sys
import tempfile

try:
    import fcntl
except ImportError:              # Windows: no sensor, but the tests exercise the same logic
    fcntl = None
    import msvcrt

FOLDER = Path("/tmp") if os.name == "posix" else Path(tempfile.gettempdir())
INFO_AT = 16
# Programs that read the IMU at 0x68. imu_test.py / imu_calib.py are old scripts in the Pi's home folder.
PROGRAMS = ("live.py", "imu_odom.py", "calibrate_record.py", "record_sensors.py", "imu_test.py", "imu_calib.py")
FUSION_COMMANDS = ("live", "record")
MODULES = ("acquisition.recorder", "acquisition.hw_check")


class SensorBusy(OSError):
    pass


def lock_path(bus, address):
    return FOLDER / f"raptor-i2c-{bus}-{address:#04x}.lock"


def _lock(fd):
    if fcntl is not None:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    else:
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)


class SensorLock:
    """Held until release() or the end of the process. Raises SensorBusy if another program holds it."""

    def __init__(self, bus, address, label=None):
        self.path = lock_path(bus, address)
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o666)
        try:
            _lock(self.fd)
        except OSError:
            holder = self.holder()
            self.release()
            raise SensorBusy(f"sensor (bus {bus}, {address:#04x}) is in use by another program ({holder})") from None
        os.lseek(self.fd, INFO_AT, os.SEEK_SET)
        name = label or Path(sys.argv[0]).name
        os.write(self.fd, f"pid {os.getpid()} {name}".encode()[:80].ljust(80))

    def holder(self):
        try:
            os.lseek(self.fd, INFO_AT, os.SEEK_SET)
            return os.read(self.fd, 80).decode("utf-8", "replace").strip() or "unknown"
        except OSError:
            return "unknown"

    def release(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


def probe(bus, address):
    """(free, holder text). Takes and releases the lock without touching the sensor."""
    try:
        lock = SensorLock(bus, address, label="preflight-probe")
    except SensorBusy as busy:
        return False, str(busy)
    lock.release()
    return True, ""


def is_reader(argv):
    if not argv or not Path(argv[0]).name.startswith("python"):
        return False
    words = argv[1:]
    for i, word in enumerate(words):
        name = Path(word).name
        if name in PROGRAMS:
            return True
        if name == "fusion_cli.py":
            return any(a in FUSION_COMMANDS for a in words[i + 1:i + 2])
        if word == "-m" and i + 1 < len(words) and words[i + 1] in MODULES:
            return True
    return False


def other_readers(proc="/proc"):
    """["pid: command line"] of other running programs that read the IMU (Linux; elsewhere empty)."""
    found = []
    for path in Path(proc).glob("[0-9]*/cmdline"):
        try:
            argv = path.read_bytes().decode("utf-8", "replace").split("\0")[:-1]
        except OSError:
            continue
        if int(path.parent.name) != os.getpid() and is_reader(argv):
            found.append(f"{path.parent.name}: {' '.join(argv)}")
    return sorted(found)
