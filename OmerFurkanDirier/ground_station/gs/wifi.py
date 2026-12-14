"""App side of the Pi Wi-Fi functions: calls pi/wifi_helper.py on the Pi with sudo and reads its JSON."""
import hashlib
import json
import posixpath
import time

from .ssh_link import SSHError


class WifiError(Exception):
    def __init__(self, message, code="error"):
        super().__init__(message)
        self.code = code


def wpa_psk(ssid, passphrase):
    """The 64-hex WPA2 key (same as wpa_passphrase), so the password itself is never stored on the Pi."""
    return hashlib.pbkdf2_hmac("sha1", passphrase.encode("utf-8"), ssid.encode("utf-8"), 4096, 32).hex()


def validate_hotspot(ssid, passphrase):
    """Error message, or None if the SSID and password are usable for WPA2-Personal."""
    if not ssid or len(ssid.encode("utf-8")) > 32:
        return "The network name must be 1 to 32 bytes long."
    if not 8 <= len(passphrase) <= 63:
        return "The password must be 8 to 63 characters long."
    if any(not (32 <= ord(c) <= 126) for c in passphrase):
        return "The password may contain only plain ASCII characters (no Turkish letters or emoji)."
    return None


def _parse(out):
    for line in reversed(out.strip().splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                break
    raise WifiError("Unexpected answer from the Wi-Fi helper: %r" % out[-300:])


def helper(conn, password, *args, timeout=40.0):
    code, out, err = conn.run_sudo(conn.helper_command(*args), password, timeout=timeout)
    if not out.strip() and err.strip():
        raise WifiError(err.strip()[-300:])
    data = _parse(out)
    if not data.get("ok"):
        raise WifiError(data.get("error", "unknown error"), data.get("code", "error"))
    return data


def start_switch(conn, password, net_id, timeout_s):
    """Start a detached switch on the Pi. Returns (state file, confirm file) paths on the Pi."""
    run_dir = posixpath.join(conn.remote_dir, "run")
    state = posixpath.join(run_dir, "wifi_state.json")
    confirm = posixpath.join(run_dir, "wifi_confirm")
    conn.run("mkdir -p %s && rm -f %s %s" % (run_dir, state, confirm), timeout=8)
    unit = "raptor-wifi-switch-%d" % int(time.time())
    helper_cmd = conn.helper_command("switch", "--id", net_id, "--state-file", state, "--confirm-file", confirm,
                                     "--timeout", timeout_s, "--owner-uid", conn.uid)
    # systemd-run: keeps running when this SSH session dies (which it will, when the Pi leaves the network)
    cmd = "systemd-run --unit=%s --collect --quiet %s" % (unit, helper_cmd.replace("python3 ", "/usr/bin/python3 ", 1))
    code, out, err = conn.run_sudo(cmd, password, timeout=20)
    if code != 0:
        raise WifiError("Could not start the switch on the Pi: %s" % (err.strip() or out.strip())[-300:])
    return state, confirm


def read_state(conn, state_file):
    try:
        return json.loads(conn.read_file(state_file))
    except (IOError, OSError, ValueError, SSHError):
        return None
