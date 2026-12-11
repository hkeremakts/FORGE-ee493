"""Facts about the computer, the software build and the clocks, for metadata.json. Standard library only.

Everything here is read-only and best effort: a value that cannot be read is null, never guessed.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIRS = ("acquisition", "drivers", "analysis", "configs", "scripts")
BUILD_INFO = ROOT / "BUILD_INFO.json"


def _read(path, binary=False):
    try:
        return Path(path).read_bytes() if binary else Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def source_digest():
    """SHA-256 over the deployed source files (names and contents), so a recording names its exact code."""
    digest = hashlib.sha256()
    files = []
    for folder in SOURCE_DIRS:
        base = ROOT / folder
        if base.is_dir():
            files += [p for p in base.rglob("*") if p.is_file() and p.suffix in (".py", ".sh", ".yaml", ".ps1")
                      and "__pycache__" not in p.parts]
    for path in sorted(files):
        rel = path.relative_to(ROOT).as_posix()
        digest.update(rel.encode() + b"\0")
        digest.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return {"sha256": digest.hexdigest(), "files": len(files)}


def git_info():
    """Commit of the deployed code: BUILD_INFO.json written at deploy time, else git, else unknown."""
    text = _read(BUILD_INFO)
    if text:
        try:
            info = json.loads(text)
            info["source"] = "BUILD_INFO.json (written by scripts/deploy.ps1)"
            return info
        except ValueError:
            pass
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                                timeout=5).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=ROOT, capture_output=True,
                               text=True, timeout=5).stdout.strip()
        if commit:
            return {"commit": commit, "dirty": bool(dirty), "source": "git in the working copy"}
    except (OSError, subprocess.SubprocessError):
        pass
    return {"commit": "unknown", "dirty": None, "source": "no BUILD_INFO.json and no git"}


def clock_anchor():
    """Pairs CLOCK_MONOTONIC with CLOCK_REALTIME (read back-to-back, the midpoint of two monotonic reads)."""
    m0 = time.monotonic_ns()
    r = time.time_ns()
    m1 = time.monotonic_ns()
    return {"monotonic_ns": (m0 + m1) // 2, "realtime_ns": r, "uncertainty_ns": m1 - m0,
            "utc": datetime.fromtimestamp(r / 1e9, timezone.utc).isoformat(timespec="microseconds")}


def clock_status():
    out = {"timezone": time.strftime("%Z"), "utc_offset": time.strftime("%z")}
    try:
        text = subprocess.run(["timedatectl", "show"], capture_output=True, text=True, timeout=5).stdout
        values = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
        out["ntp_synchronized"] = values.get("NTPSynchronized") == "yes"
        out["ntp_service"] = values.get("NTP")
        out["timezone"] = values.get("Timezone", out["timezone"])
    except (OSError, subprocess.SubprocessError, ValueError):
        out["ntp_synchronized"] = None
    return out


def recorder_running(root=None):
    """(running, info) from run/current.json, checked against /proc, the command line and the boot id.

    A pid from an earlier boot (power cut) or reused by another program does not count as running."""
    path = Path(root or ROOT) / "run" / "current.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False, None
    pid = data.get("pid")
    alive = bool(pid) and data.get("boot_id") == boot_id() and Path(f"/proc/{pid}").exists()
    if alive:
        try:
            alive = "acquisition.recorder" in Path(f"/proc/{pid}/cmdline").read_bytes().decode(errors="replace")
        except OSError:
            alive = False
    return alive, data


def active_recording_dir(root=None):
    """Folder of the recording being written right now, or None."""
    running, data = recorder_running(root)
    return data.get("dir") if running and data else None


def same_path(a, b):
    if a is None or b is None:
        return False
    return os.path.realpath(str(a)) == os.path.realpath(str(b))


def boot_id():
    text = _read("/proc/sys/kernel/random/boot_id")
    return text.strip() if text else None


def uptime_s():
    text = _read("/proc/uptime")
    return float(text.split()[0]) if text else None


def cpu_temperature_c():
    text = _read("/sys/class/thermal/thermal_zone0/temp")
    try:
        return int(text) / 1000.0 if text else None
    except ValueError:
        return None


def throttled():
    """Under-voltage / throttling flags. Raspberry Pi OS: firmware get_throttled; Ubuntu: hwmon rpi_volt alarm."""
    for path in ("/sys/devices/platform/soc/soc:firmware/get_throttled",
                 "/sys/devices/platform/soc/soc:firmware/raspberrypi-hwmon/get_throttled"):
        text = _read(path)
        if text:
            try:
                value = int(text.strip(), 16)
                return {"raw": hex(value), "under_voltage_now": bool(value & 1),
                        "under_voltage_occurred": bool(value & 0x10000), "throttled_now": bool(value & 4),
                        "source": path}
            except ValueError:
                pass
    for name_file in Path("/sys/class/hwmon").glob("hwmon*/name") if Path("/sys/class/hwmon").is_dir() else []:
        if (_read(name_file) or "").strip() == "rpi_volt":
            alarm = _read(name_file.parent / "in0_lcrit_alarm")
            if alarm is not None:
                return {"raw": alarm.strip(), "under_voltage_now": alarm.strip() == "1",
                        "under_voltage_occurred": None, "throttled_now": None,
                        "source": str(name_file.parent / "in0_lcrit_alarm")}
    return None


I2C_DT_NODES = {1: "/proc/device-tree/soc/i2c@7e804000"}     # Raspberry Pi 4 i2c1 (GPIO2/GPIO3)


def i2c_bus_info(bus):
    candidates = [f"/sys/bus/i2c/devices/i2c-{bus}/of_node/clock-frequency",
                  f"/sys/class/i2c-adapter/i2c-{bus}/of_node/clock-frequency"]
    if bus in I2C_DT_NODES:
        candidates.append(I2C_DT_NODES[bus] + "/clock-frequency")
    freq, source = None, "not readable"
    for path in candidates:
        raw = _read(path, binary=True)
        if raw and len(raw) >= 4:
            freq, source = int.from_bytes(raw[:4], "big"), path
            break
    name = _read(f"/sys/bus/i2c/devices/i2c-{bus}/name")
    return {"bus": bus, "device": f"/dev/i2c-{bus}", "adapter": name.strip() if name else None,
            "clock_frequency_hz": freq, "clock_frequency_source": source}


def disk_free_bytes(path):
    return shutil.disk_usage(path).free


def host_info(bus=1):
    os_release = {}
    text = _read("/etc/os-release")
    if text:
        for line in text.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                os_release[k] = v.strip('"')
    model = _read("/proc/device-tree/model")
    serial = None
    cpuinfo = _read("/proc/cpuinfo")
    if cpuinfo:
        for line in cpuinfo.splitlines():
            if line.lower().startswith("serial"):
                serial = line.split(":", 1)[1].strip()
    mem = None
    meminfo = _read("/proc/meminfo")
    if meminfo:
        for line in meminfo.splitlines():
            if line.startswith("MemTotal:"):
                mem = int(line.split()[1]) * 1024
    return {
        "hostname": socket.gethostname(),
        "model": model.strip("\x00\n ") if model else None,
        "cpu_serial": serial,
        "os": os_release.get("PRETTY_NAME"),
        "kernel": platform.release(),
        "machine": platform.machine(),
        "python": sys.version.split()[0],
        "python_executable": sys.executable,
        "memory_total_bytes": mem,
        "boot_id": boot_id(),
        "uptime_s": uptime_s(),
        "cpu_temperature_c": cpu_temperature_c(),
        "throttled": throttled(),
        "i2c": i2c_bus_info(bus),
    }


def utc_now():
    return datetime.now(timezone.utc)


def local_now():
    return datetime.now().astimezone()
