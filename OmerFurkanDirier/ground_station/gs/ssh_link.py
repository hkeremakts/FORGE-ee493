"""SSH connection to the Pi (paramiko): upload the Pi scripts, start/stop programs, run commands, sudo.

Programs run in their own SSH channel with a pseudo-terminal. Their output is streamed to the app, and when
the app closes the channel (or dies, or the network drops for good) the Pi sends them SIGHUP, so nothing
is left running. Stopping first sends Ctrl+C so they shut down cleanly (the bridge sends "S" to the ESP32).
"""
import os
import posixpath
import queue
import re
import shlex
import socket
import threading
import time

import paramiko

from . import resource_path
from .config import KNOWN_HOSTS_FILE

_known_hosts_lock = threading.Lock()

PI_FILES = ("pi_bridge.py", "start_stream.sh", "wifi_helper.py")
# USB serial adapters used on ESP32 boards; the UWB board's J-Link (SEGGER) must never be picked.
ESP32_HINTS = ("cp210", "silicon_labs", "1a86", "ch340", "ch910", "ch9102", "wch", "ftdi", "espressif", "usb_single_serial")
NOT_ESP32 = ("segger", "j-link", "jlink")


class SSHError(Exception):
    pass


class SudoPasswordError(SSHError):
    pass


def classify_ports(paths):
    """Split serial device paths into (likely ESP32, others), never offering a J-Link as ESP32."""
    likely, other = [], []
    for p in paths:
        name = p.lower()
        if any(h in name for h in NOT_ESP32):
            continue
        (likely if any(h in name for h in ESP32_HINTS) else other).append(p)
    return likely, other


def connect_any(settings, hosts, passphrase=None, timeout=6.0):
    """Try all addresses at the same time and return the first PiConnection that logs in."""
    hosts = list(dict.fromkeys(h for h in hosts if h))
    if not hosts:
        raise SSHError("No Pi address given.")
    results = queue.Queue()

    def attempt(h):
        c = PiConnection(settings)
        try:
            c.connect(h, passphrase=passphrase, timeout=timeout)
            results.put((h, c, None))
        except Exception as e:  # noqa: BLE001 - collected and reported together
            results.put((h, None, e))

    for h in hosts:
        threading.Thread(target=attempt, args=(h,), daemon=True).start()
    errors = []
    for n in range(len(hosts)):
        h, c, e = results.get()
        if c is not None:
            left = len(hosts) - n - 1

            def drain():                       # close connections that succeed later
                for _ in range(left):
                    _, c2, _ = results.get()
                    if c2 is not None:
                        c2.close()
            threading.Thread(target=drain, daemon=True).start()
            return c
        errors.append(e)
    for e in errors:
        if isinstance(e, paramiko.PasswordRequiredException):
            raise e
    raise SSHError("Could not reach the Pi:\n" + "\n".join("  - %s" % e for e in errors))


class RemoteProcess:
    def __init__(self, conn, name, command, on_line, on_exit):
        self.name = name
        self._on_line = on_line
        self._on_exit = on_exit
        self._stopping = False
        self.exit_code = None
        self.chan = conn.transport.open_session()
        self.chan.get_pty(term="dumb", width=250, height=50)
        self.chan.exec_command(command)
        self._thread = threading.Thread(target=self._read, name="pi-" + name, daemon=True)
        self._thread.start()

    @property
    def alive(self):
        return self.exit_code is None and not self.chan.closed

    def _read(self):
        buf = b""
        try:
            while True:
                data = self.chan.recv(4096)
                if not data:
                    break
                buf += data
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    text = line.decode(errors="replace").rstrip("\r")
                    if text:
                        self._on_line(self.name, text)
        except (OSError, EOFError, paramiko.SSHException):
            pass
        if buf.strip():
            self._on_line(self.name, buf.decode(errors="replace").rstrip())
        try:
            self.exit_code = self.chan.recv_exit_status() if self.chan.exit_status_ready() else -1
        except Exception:
            self.exit_code = -1
        self._on_exit(self.name, self.exit_code, self._stopping)

    def stop(self, timeout=3.0):
        self._stopping = True
        if self.chan.closed:
            return
        try:
            self.chan.send(b"\x03")         # Ctrl+C through the pseudo-terminal
        except (OSError, EOFError, paramiko.SSHException):
            pass
        self._thread.join(timeout)
        try:
            self.chan.close()               # SIGHUP to anything still running
        except Exception:
            pass
        self._thread.join(1.0)


class PiConnection:
    def __init__(self, settings):
        self.s = settings
        self.client = None
        self.transport = None
        self.host = None          # address as typed
        self.peer_ip = None       # resolved IP actually connected to
        self.home = None
        self.uid = None
        self.remote_dir = None    # absolute
        self.procs = {}

    # ------------------------------------------------------------ connect
    def connect(self, host, passphrase=None, password=None, timeout=6.0):
        client = paramiko.SSHClient()
        try:
            if os.path.exists(KNOWN_HOSTS_FILE):
                client.load_host_keys(KNOWN_HOSTS_FILE)
        except (OSError, paramiko.SSHException):
            pass
        # First connection to an address: trust and remember its key (like answering "yes" in ssh).
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        key = self.s.ssh_key if self.s.ssh_key and os.path.exists(self.s.ssh_key) else None
        try:
            client.connect(host, port=self.s.ssh_port, username=self.s.ssh_user, key_filename=key,
                           passphrase=passphrase, password=password, look_for_keys=key is None and password is None,
                           allow_agent=False, timeout=timeout, banner_timeout=timeout + 4, auth_timeout=timeout + 4)
        except paramiko.PasswordRequiredException:
            raise
        except paramiko.BadHostKeyException:
            raise SSHError("The Pi at %s shows a different host key than last time. If the Pi was reinstalled, "
                           "delete %s and connect again." % (host, KNOWN_HOSTS_FILE))
        except paramiko.AuthenticationException:
            raise SSHError("Login to %s@%s refused. Is your SSH key (%s) authorised on the Pi? "
                           "Use Pi > Set up key login... once with the Pi password."
                           % (self.s.ssh_user, host, key or "none found"))
        except (socket.timeout, TimeoutError):
            raise SSHError("%s did not answer (timeout)." % host)
        except socket.gaierror:
            raise SSHError("Cannot resolve %s." % host)
        except (OSError, paramiko.SSHException, EOFError) as e:
            raise SSHError("Cannot connect to %s: %s" % (host, e))
        try:
            with _known_hosts_lock:
                os.makedirs(os.path.dirname(KNOWN_HOSTS_FILE), exist_ok=True)
                client.save_host_keys(KNOWN_HOSTS_FILE)
        except OSError:
            pass
        self.client = client
        self.transport = client.get_transport()
        self.transport.set_keepalive(2)
        self.host = host
        self.peer_ip = self.transport.getpeername()[0]
        code, out, _ = self.run("echo $HOME; id -u", timeout=8)
        lines = out.split()
        if code != 0 or len(lines) < 2:
            raise SSHError("Unexpected answer from the Pi: %r" % out)
        self.home, self.uid = lines[0], int(lines[1])
        self.remote_dir = posixpath.join(self.home, self.s.remote_dir)

    @property
    def connected(self):
        return self.transport is not None and self.transport.is_active()

    def close(self):
        for p in list(self.procs.values()):
            p.stop()
        self.procs.clear()
        if self.client:
            try:
                self.client.close()
            except Exception:
                pass
        self.client = self.transport = None

    # ------------------------------------------------------------ commands
    def run(self, command, timeout=15.0, stdin_data=None):
        """Run a command, return (exit code, stdout, stderr)."""
        if not self.connected:
            raise SSHError("Not connected to the Pi.")
        try:
            chan = self.transport.open_session(timeout=timeout)
            chan.settimeout(timeout)
            chan.exec_command(command)
            if stdin_data is not None:
                chan.sendall(stdin_data.encode())
            chan.shutdown_write()
            out, err = b"", b""
            end = time.monotonic() + timeout
            while True:
                if chan.recv_ready():
                    out += chan.recv(65536)
                elif chan.recv_stderr_ready():
                    err += chan.recv_stderr(65536)
                elif chan.exit_status_ready():
                    while chan.recv_ready():
                        out += chan.recv(65536)
                    while chan.recv_stderr_ready():
                        err += chan.recv_stderr(65536)
                    break
                elif time.monotonic() > end:
                    chan.close()
                    raise SSHError("The Pi did not finish %r within %.0f s." % (command[:60], timeout))
                else:
                    time.sleep(0.02)
            code = chan.recv_exit_status()
            chan.close()
            return code, out.decode(errors="replace"), err.decode(errors="replace")
        except (OSError, EOFError, paramiko.SSHException) as e:
            raise SSHError("SSH command failed: %s" % e)

    def run_sudo(self, command, password, timeout=30.0):
        """Run a command with sudo. The password goes to sudo's stdin and is never stored."""
        full = "sudo -S -k -p '' " + command
        code, out, err = self.run(full, timeout=timeout, stdin_data=(password or "") + "\n")
        low = err.lower()
        if code != 0 and ("incorrect password" in low or "sorry, try again" in low or "no password was provided" in low):
            raise SudoPasswordError("Wrong sudo password.")
        if code != 0 and "not in the sudoers" in low:
            raise SSHError("User %s may not use sudo on the Pi." % self.s.ssh_user)
        return code, out, err

    # ------------------------------------------------------------ files
    def upload_pi_files(self):
        sftp = self.client.open_sftp()
        try:
            try:
                sftp.mkdir(self.remote_dir)
            except IOError:
                pass
            try:
                sftp.mkdir(posixpath.join(self.remote_dir, "run"))
            except IOError:
                pass
            for name in PI_FILES:
                with open(resource_path("pi", name), "rb") as f:
                    data = f.read().replace(b"\r\n", b"\n")   # bash and python on the Pi need LF
                remote = posixpath.join(self.remote_dir, name)
                with sftp.open(remote, "wb") as rf:
                    rf.write(data)
                sftp.chmod(remote, 0o755)
        finally:
            sftp.close()

    def read_file(self, path):
        sftp = self.client.open_sftp()
        try:
            with sftp.open(path, "rb") as f:
                return f.read().decode(errors="replace")
        finally:
            sftp.close()

    def write_file(self, path, text):
        sftp = self.client.open_sftp()
        try:
            with sftp.open(path, "wb") as f:
                f.write(text.encode())
        finally:
            sftp.close()

    def remove_file(self, path):
        sftp = self.client.open_sftp()
        try:
            sftp.remove(path)
        except IOError:
            pass
        finally:
            sftp.close()

    # ------------------------------------------------------------ Pi inspection
    def serial_ports(self):
        code, out, _ = self.run("ls -1 /dev/serial/by-id/ 2>/dev/null | sed 's#^#/dev/serial/by-id/#'; "
                                "ls -1 /dev/ttyUSB* /dev/ttyACM* 2>/dev/null", timeout=15)
        return [l.strip() for l in out.splitlines() if l.strip()]

    def find_conflicts(self):
        """Pi programs that would block ours: (own stale processes, foreign processes) as (pid, args)."""
        code, out, _ = self.run("ps -eo pid=,ppid=,args=", timeout=8)
        procs = []
        for line in out.splitlines():
            parts = line.strip().split(None, 2)
            if len(parts) == 3 and parts[0].isdigit():
                procs.append((int(parts[0]), int(parts[1]), parts[2]))
        mine = {pid for pid, _, args in procs if self.remote_dir + "/" in args}
        own, foreign = [], []
        for pid, ppid, args in procs:
            is_relevant = re.search(r"pi_bridge\.py|start_stream\.sh|rpicam-(vid|hello|still)|libcamera-vid", args)
            if not is_relevant or "ps -eo" in args:
                continue
            if pid in mine or ppid in mine:
                own.append((pid, args))
            else:
                foreign.append((pid, args))
        return own, foreign

    def kill(self, pids):
        if pids:
            self.run("kill %s 2>/dev/null; sleep 1; kill -9 %s 2>/dev/null; true"
                     % (" ".join(map(str, pids)), " ".join(map(str, pids))), timeout=10)

    def pi_status(self, iface):
        """One SSH call every few seconds: Wi-Fi link, the Pi's addresses, temperature, undervoltage, load and the
        USB serial devices (for noticing a newly plugged-in ESP32). Missing values are None."""
        q = shlex.quote(iface)
        code, out, _ = self.run(
            "echo '#link'; iw dev %s link 2>/dev/null; cat /proc/net/wireless 2>/dev/null; "
            "echo '#addr'; ip -4 -o addr show 2>/dev/null; "
            "echo '#temp'; cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null; "
            "echo '#volt'; for h in /sys/class/hwmon/hwmon*; do [ \"$(cat $h/name 2>/dev/null)\" = rpi_volt ] "
            "&& cat $h/in0_lcrit_alarm 2>/dev/null; done; "
            "echo '#load'; cat /proc/loadavg; "
            "echo '#serial'; ls -1 /dev/serial/by-id/ 2>/dev/null | sed 's#^#/dev/serial/by-id/#'; "
            "ls -1 /dev/ttyUSB* /dev/ttyACM* 2>/dev/null" % q, timeout=8)
        parts = {}
        for block in out.split("#")[1:]:
            name, _, body = block.partition("\n")
            parts[name.strip()] = body
        link = parts.get("link", "")
        ssid = re.search(r"SSID:\s*(.+)", link)
        sig = re.search(r"signal:\s*(-?\d+)", link)
        dbm = int(sig.group(1)) if sig else None
        if dbm is None:
            m = re.search(r"%s:\s+\S+\s+\S+\s+(-?\d+)" % re.escape(iface), link)
            dbm = int(m.group(1)) if m else None
        addrs = {}
        for line in parts.get("addr", "").splitlines():
            m = re.match(r"\d+:\s+(\S+)\s+inet\s+(\d+\.\d+\.\d+\.\d+)", line)
            if m and m.group(1) != "lo":
                addrs[m.group(1)] = m.group(2)
        try:
            temp = int(parts.get("temp", "").split()[0]) / 1000.0
        except (IndexError, ValueError):
            temp = None
        volt = parts.get("volt", "").split()
        try:
            load = float(parts.get("load", "").split()[0])
        except (IndexError, ValueError):
            load = None
        serial = [l.strip() for l in parts.get("serial", "").splitlines() if l.strip().startswith("/dev/")]
        return {"ssid": ssid.group(1).strip() if ssid else None, "dbm": dbm, "addrs": addrs, "temp_c": temp,
                "undervoltage": (volt[0] == "1") if volt else None, "load": load, "serial": serial}

    def wifi_link(self, iface):
        """(ssid, signal dBm, ip) without sudo, from iw and ip."""
        q = shlex.quote(iface)
        code, out, _ = self.run("iw dev %s link 2>/dev/null; echo ---; ip -4 -o addr show dev %s 2>/dev/null; "
                                "echo ---; cat /proc/net/wireless 2>/dev/null" % (q, q), timeout=6)
        link, ipinfo, wireless = (out.split("---") + ["", "", ""])[:3]
        ssid = re.search(r"SSID:\s*(.+)", link)
        sig = re.search(r"signal:\s*(-?\d+)", link)
        ip = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", ipinfo)
        dbm = int(sig.group(1)) if sig else None
        if dbm is None:
            m = re.search(r"%s:\s+\S+\s+\S+\s+(-?\d+)" % re.escape(iface), wireless)
            dbm = int(m.group(1)) if m else None
        return (ssid.group(1).strip() if ssid else None), dbm, (ip.group(1) if ip else None)

    # ------------------------------------------------------------ programs
    def start_process(self, name, command, on_line, on_exit):
        old = self.procs.pop(name, None)
        if old:
            old.stop()
        p = RemoteProcess(self, name, command, on_line, on_exit)
        self.procs[name] = p
        return p

    def stop_process(self, name):
        p = self.procs.pop(name, None)
        if p:
            p.stop()

    def bridge_command(self, esp32_port):
        s = self.s
        # --quiet: telemetry already reaches the app over UDP; printing it 5x/s through the SSH terminal could
        # block the bridge whenever the app reads slowly
        cmd = "exec python3 -u %s --quiet --udp-port %d --timeout %g --max %d --ramp %g" % (
            shlex.quote(posixpath.join(self.remote_dir, "pi_bridge.py")), s.udp_port, s.watchdog_s, s.max_power,
            s.start_ramp_s)
        if esp32_port:
            cmd += " --port " + shlex.quote(esp32_port)
        return "cd %s && %s" % (shlex.quote(self.remote_dir), cmd)

    def stream_command(self):
        s = self.s
        return "cd %s && PORT=%d BITRATE=%d exec bash %s" % (
            shlex.quote(self.remote_dir), s.stream_port, s.stream_bitrate,
            shlex.quote(posixpath.join(self.remote_dir, "start_stream.sh")))

    def helper_command(self, *args):
        return "python3 %s --iface %s %s" % (shlex.quote(posixpath.join(self.remote_dir, "wifi_helper.py")),
                                             shlex.quote(self.s.wifi_interface),
                                             " ".join(shlex.quote(str(a)) for a in args))
