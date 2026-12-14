#!/usr/bin/env python3
"""RAPTOR ground station: Wi-Fi helper. Runs on the Raspberry Pi; the app starts it over SSH with sudo.

It talks to the running wpa_supplicant with wpa_cli and prints ONE JSON object on stdout
({"ok": true, ...} or {"ok": false, "error": "...", "code": "..."}).

    status                                   current network, IP address and signal
    list                                     networks saved in wpa_supplicant
    scan                                     networks in range (strongest access point per name)
    setup-check                              is the hotspots file wired into the Wi-Fi service?
    add --ssid-hex H --psk-hex P [--prefer] [--runtime-only]
    remove --ssid-hex H
    switch --id N --state-file F --confirm-file F --timeout S [--owner-uid U]

Where hotspots are kept
    The Pi's Wi-Fi is wpa_supplicant started by a systemd drop-in override (Mehmet Ali's setup) with the
    main file /etc/wpa_supplicant/raptor-wlan0.conf. This helper NEVER writes that file. Hotspots added
    from the app go to HOTSPOTS_FILE, which wpa_supplicant reads as an additional configuration file:
    the first "add" appends "-I HOTSPOTS_FILE" to ExecStart in the override (backup first, in BACKUP_DIR).
    The file always exists before -I is added, so wpa_supplicant can always start. SSIDs are stored in hex
    and passwords as the 64-hex WPA key (computed on the laptop), so nothing needs quoting.

Switching networks safely ("switch")
    The app runs this detached (systemd-run), because the SSH session dies when the Pi changes network.
    1. select the new network, wait up to JOIN_TIMEOUT s until it is connected and has an IP address;
    2. wait until --timeout s (counted from the start) for the app to create --confirm-file, which it does
       as soon as it can log in again;
    3. no IP or no confirmation -> select the previous network again ("reverted").
    Progress is written to --state-file as JSON, so the app can follow it after it reconnects.

Standard library only (Python 3.8+).
"""
import argparse
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time

HOTSPOTS_FILE = "/etc/wpa_supplicant/raptor-hotspots.conf"
BACKUP_DIR = "/var/backups/raptor-app"
JOIN_TIMEOUT = 30.0
HEADER = ("# RAPTOR ground station: phone hotspots added from the app (OmerFurkanDirier/ground_station).\n"
          "# Read by wpa_supplicant as an additional configuration file (-I). Managed by wifi_helper.py:\n"
          "# edit with the app, and do not delete this file while -I points to it.\n")


class HelperError(Exception):
    def __init__(self, message, code="error"):
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------- small utilities

def run(cmd, timeout=10.0):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise HelperError("%s is not installed on the Pi" % cmd[0], "missing_tool")
    except subprocess.TimeoutExpired:
        raise HelperError("%s did not answer within %.0f s" % (" ".join(cmd), timeout), "timeout")
    return p.returncode, p.stdout, p.stderr


def printf_decode(text):
    """Undo wpa_supplicant's printf_encode() (used for SSIDs in wpa_cli output) and return bytes."""
    out = bytearray()
    i = 0
    simple = {"\\": 0x5C, '"': 0x22, "n": 0x0A, "r": 0x0D, "t": 0x09, "e": 0x1B}
    while i < len(text):
        c = text[i]
        if c == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            if nxt == "x" and i + 3 < len(text) + 1 and re.match(r"[0-9a-fA-F]{2}", text[i + 2:i + 4]):
                out.append(int(text[i + 2:i + 4], 16))
                i += 4
                continue
            if nxt in simple:
                out.append(simple[nxt])
                i += 2
                continue
        out.extend(c.encode("utf-8"))
        i += 1
    return bytes(out)


def ssid_text(raw):
    return raw.decode("utf-8", errors="replace")


def check_hex(value, name, min_len, max_len):
    if not re.fullmatch(r"[0-9a-fA-F]+", value or "") or len(value) % 2 or not min_len <= len(value) <= max_len:
        raise HelperError("invalid %s" % name, "bad_argument")
    return value.lower()


# ---------------------------------------------------------------- service / config discovery

OVERRIDE_PATTERNS = ["/etc/systemd/system/netplan-wpa-{iface}.service.d/*.conf",
                     "/etc/systemd/system/wpa_supplicant*.service.d/*.conf"]


def find_override(iface):
    """Drop-in file of the Wi-Fi service whose ExecStart starts wpa_supplicant with -c (Mehmet Ali's setup)."""
    for pattern in OVERRIDE_PATTERNS:
        for path in sorted(glob.glob(pattern.format(iface=iface))):
            try:
                with open(path) as f:
                    lines = f.read().splitlines()
            except OSError:
                continue
            for n, line in enumerate(lines):
                s = line.strip()
                if s.startswith("ExecStart=") and "wpa_supplicant" in s and len(s) > len("ExecStart="):
                    return path, n, lines
    return None, None, None


def exec_args(line):
    try:
        return shlex.split(line.strip()[len("ExecStart="):].lstrip("-@+!:"))
    except ValueError:
        return []


def option_value(args, flag):
    """Value of a wpa_supplicant option given as '-c PATH' or '-cPATH'."""
    for i, a in enumerate(args):
        if a == flag and i + 1 < len(args):
            return args[i + 1]
        if a.startswith(flag) and len(a) > len(flag):
            return a[len(flag):]
    return None


def all_option_values(args, flag):
    vals = []
    for i, a in enumerate(args):
        if a == flag and i + 1 < len(args):
            vals.append(args[i + 1])
        elif a.startswith(flag) and len(a) > len(flag):
            vals.append(a[len(flag):])
    return vals


def setup_info(iface):
    path, n, lines = find_override(iface)
    info = {"override": path, "exec_start": None, "main_conf": None, "has_hotspots_file": False,
            "hotspots_file": HOTSPOTS_FILE, "hotspots_file_exists": os.path.exists(HOTSPOTS_FILE)}
    if path:
        line = lines[n].strip()
        args = exec_args(line)
        info["exec_start"] = line
        info["main_conf"] = option_value(args, "-c")
        info["has_hotspots_file"] = HOTSPOTS_FILE in all_option_values(args, "-I")
    return info


def ctrl_dir(iface):
    """wpa_cli's control directory, read from the main config's ctrl_interface (None = wpa_cli default)."""
    for d in ("/run/wpa_supplicant", "/var/run/wpa_supplicant"):
        if os.path.exists(os.path.join(d, iface)):
            return d
    conf = setup_info(iface).get("main_conf")
    if conf:
        try:
            with open(conf) as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("ctrl_interface="):
                        val = line.split("=", 1)[1].strip()
                        m = re.search(r"DIR=(\S+)", val)
                        return m.group(1) if m else val
        except OSError:
            pass
    return None


class Wpa:
    def __init__(self, iface):
        self.iface = iface
        self.ctrl = ctrl_dir(iface)

    def cmd(self, *args, timeout=10.0):
        cmd = ["wpa_cli", "-i", self.iface]
        if self.ctrl:
            cmd += ["-p", self.ctrl]
        code, out, err = run(cmd + [str(a) for a in args], timeout)
        text = (out or "").strip()
        if code != 0 or "Failed to connect" in text or "Failed to connect" in (err or ""):
            raise HelperError("wpa_cli %s failed: %s" % (args[0], (text or err or "").strip()[:200]), "wpa_cli")
        return text

    def ok(self, *args):
        text = self.cmd(*args)
        if text.splitlines()[-1:] != ["OK"]:
            raise HelperError("wpa_cli %s answered %r" % (" ".join(map(str, args)), text[:200]), "wpa_cli")

    def status(self):
        st = {}
        for line in self.cmd("status").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                st[k] = v
        return st

    def networks(self):
        nets = []
        for line in self.cmd("list_networks").splitlines()[1:]:
            parts = line.split("\t")
            if len(parts) < 2 or not parts[0].strip().isdigit():
                continue
            raw = printf_decode(parts[1])
            flags = parts[3] if len(parts) > 3 else ""
            nets.append({"id": int(parts[0]), "ssid": ssid_text(raw), "ssid_hex": raw.hex(), "flags": flags,
                         "current": "[CURRENT]" in flags, "disabled": "[DISABLED]" in flags})
        return nets

    def priority(self, net_id):
        try:
            return int(self.cmd("get_network", net_id, "priority"))
        except (HelperError, ValueError):
            return 0


def ip_address(iface):
    try:
        code, out, _ = run(["ip", "-4", "-o", "addr", "show", "dev", iface], 5)
    except HelperError:
        return None
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", out or "")
    return m.group(1) if m else None


def signal_dbm(iface):
    try:
        code, out, _ = run(["iw", "dev", iface, "link"], 5)
        m = re.search(r"signal:\s*(-?\d+)", out or "")
        if m:
            return int(m.group(1))
    except HelperError:
        pass
    try:
        with open("/proc/net/wireless") as f:
            for line in f:
                if line.strip().startswith(iface + ":"):
                    return int(float(line.split()[3]))
    except (OSError, ValueError, IndexError):
        pass
    return None


# ---------------------------------------------------------------- hotspots file

def read_hotspots():
    """[(ssid_hex, psk_hex, priority)] from HOTSPOTS_FILE (only this helper's own format)."""
    entries = []
    try:
        with open(HOTSPOTS_FILE) as f:
            text = f.read()
    except FileNotFoundError:
        return entries
    for block in re.findall(r"network=\{(.*?)\}", text, re.S):
        vals = {}
        for line in block.splitlines():
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip()
        if re.fullmatch(r"[0-9a-f]+", vals.get("ssid", "")) and re.fullmatch(r"[0-9a-f]{64}", vals.get("psk", "")):
            try:
                prio = int(vals.get("priority", "0"))
            except ValueError:
                prio = 0
            entries.append((vals["ssid"], vals["psk"], prio))
    return entries


def write_hotspots(entries):
    parts = [HEADER]
    for ssid_hex, psk_hex, prio in entries:
        name = ssid_text(bytes.fromhex(ssid_hex))
        name = "".join(ch if ch.isprintable() else "?" for ch in name)
        parts.append("\n# %s\nnetwork={\n\tssid=%s\n\tpsk=%s\n\tkey_mgmt=WPA-PSK\n\tpriority=%d\n}\n"
                     % (name, ssid_hex, psk_hex, prio))
    tmp = HOTSPOTS_FILE + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("".join(parts))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, HOTSPOTS_FILE)


def backup(path):
    os.makedirs(BACKUP_DIR, mode=0o700, exist_ok=True)
    dest = os.path.join(BACKUP_DIR, "%s.%s" % (os.path.basename(path), time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())))
    shutil.copy2(path, dest)
    return dest


def ensure_setup(iface):
    """Make wpa_supplicant read HOTSPOTS_FILE at its next start. Returns a description of what changed."""
    if not os.path.exists(HOTSPOTS_FILE):
        write_hotspots([])          # must exist BEFORE -I points to it, or wpa_supplicant cannot start
    path, n, lines = find_override(iface)
    if not path:
        raise HelperError("No drop-in override with a wpa_supplicant ExecStart was found for %s, so the hotspot "
                          "cannot be saved for the next boot." % iface, "no_override")
    args = exec_args(lines[n])
    if HOTSPOTS_FILE in all_option_values(args, "-I"):
        return None
    if " -N " in " %s " % lines[n] or not option_value(args, "-c"):
        raise HelperError("The Wi-Fi service's ExecStart has an unexpected form; not changed: %s" % lines[n].strip(),
                          "unexpected_exec_start")
    saved = backup(path)
    lines[n] = lines[n].rstrip() + " -I" + HOTSPOTS_FILE
    tmp = path + ".raptor-tmp"
    with open(tmp, "w") as f:
        f.write("\n".join(lines) + "\n")
    shutil.copymode(path, tmp)
    os.replace(tmp, path)
    run(["systemctl", "daemon-reload"], 30)
    return "added -I%s to %s (backup: %s); takes effect at the next start of wpa_supplicant" % (
        HOTSPOTS_FILE, path, saved)


# ---------------------------------------------------------------- commands

def cmd_status(a):
    wpa = Wpa(a.iface)
    st = wpa.status()
    return {"interface": a.iface, "wpa_state": st.get("wpa_state"), "ssid": ssid_text(printf_decode(st.get("ssid", ""))),
            "id": int(st["id"]) if st.get("id", "").isdigit() else None, "freq": st.get("freq"),
            "ip": ip_address(a.iface) or st.get("ip_address"), "signal_dbm": signal_dbm(a.iface)}


def cmd_list(a):
    wpa = Wpa(a.iface)
    mine = {s for s, _, _ in read_hotspots()}
    nets = wpa.networks()
    for net in nets:
        net["source"] = "app hotspot" if net["ssid_hex"] in mine else "main config"
        net["priority"] = wpa.priority(net["id"])
    return {"networks": nets}


def cmd_scan(a):
    wpa = Wpa(a.iface)
    for _ in range(10):                      # FAIL-BUSY while a scan is already running
        text = wpa.cmd("scan")
        if text.endswith("OK"):
            break
        time.sleep(0.5)
    time.sleep(4.0)
    best = {}
    for line in wpa.cmd("scan_results").splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) < 5:
            continue
        raw = printf_decode(parts[4])
        if not raw.strip(b"\x00"):
            continue                         # hidden network
        try:
            freq, level = int(parts[1]), int(parts[2])
        except ValueError:
            continue
        key = raw.hex()
        if key not in best or level > best[key]["signal_dbm"]:
            flags = parts[3]
            if "SAE" in flags and "PSK" not in flags:
                security = "WPA3"
            elif "EAP" in flags:
                security = "enterprise"
            elif "PSK" in flags or "SAE" in flags:
                security = "WPA2"
            elif "WEP" in flags:
                security = "WEP"
            else:
                security = "open"
            best[key] = {"ssid": ssid_text(raw), "ssid_hex": key, "signal_dbm": level, "freq": freq,
                         "band": "5 GHz" if freq > 4000 else "2.4 GHz", "security": security, "flags": flags}
    return {"networks": sorted(best.values(), key=lambda n: -n["signal_dbm"])}


def cmd_setup_check(a):
    info = setup_info(a.iface)
    info["needs_setup"] = not info["has_hotspots_file"]
    return info


def cmd_add(a):
    ssid_hex = check_hex(a.ssid_hex, "SSID", 2, 64)
    psk_hex = check_hex(a.psk_hex, "key", 64, 64)
    wpa = Wpa(a.iface)
    nets = wpa.networks()
    mine = {s for s, _, _ in read_hotspots()}
    if any(n["ssid_hex"] == ssid_hex for n in nets) and ssid_hex not in mine:
        raise HelperError("This network is already saved in the Pi's main Wi-Fi configuration; "
                          "it was not changed.", "exists_in_main")
    prio = 0
    if a.prefer:
        prio = max([wpa.priority(n["id"]) for n in nets] + [0]) + 1
    changed = None
    if not a.runtime_only:
        changed = ensure_setup(a.iface)
        entries = [e for e in read_hotspots() if e[0] != ssid_hex]
        entries.append((ssid_hex, psk_hex, prio))
        write_hotspots(entries)
    # make it usable now, without restarting wpa_supplicant (that would drop the current connection)
    existing = [n for n in nets if n["ssid_hex"] == ssid_hex]
    if existing:
        net_id = existing[0]["id"]
    else:
        net_id = int(wpa.cmd("add_network").splitlines()[-1])
        wpa.ok("set_network", net_id, "ssid", ssid_hex)
    wpa.ok("set_network", net_id, "psk", psk_hex)
    wpa.ok("set_network", net_id, "key_mgmt", "WPA-PSK")
    wpa.ok("set_network", net_id, "priority", prio)
    wpa.ok("enable_network", net_id)
    return {"id": net_id, "priority": prio, "saved": not a.runtime_only, "setup_change": changed}


def cmd_remove(a):
    ssid_hex = check_hex(a.ssid_hex, "SSID", 2, 64)
    entries = read_hotspots()
    if ssid_hex not in [e[0] for e in entries]:
        raise HelperError("Only hotspots added from the app can be removed here.", "not_app_hotspot")
    write_hotspots([e for e in entries if e[0] != ssid_hex])
    wpa = Wpa(a.iface)
    removed = []
    for net in wpa.networks():
        if net["ssid_hex"] == ssid_hex and not net["current"]:
            wpa.ok("remove_network", net["id"])
            removed.append(net["id"])
    return {"removed_runtime_ids": removed}


def cmd_switch(a):
    owner = a.owner_uid

    def state(phase, **extra):
        data = {"phase": phase, "time": time.time(), "target_id": a.id}
        data.update(extra)
        tmp = a.state_file + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f)
        if owner is not None:
            os.chown(tmp, owner, -1)
        os.replace(tmp, a.state_file)

    def wait_connected(net_id, limit):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            try:
                st = wpa.status()
                ip = ip_address(a.iface)
                if st.get("wpa_state") == "COMPLETED" and st.get("id") == str(net_id) and ip:
                    return st, ip
            except HelperError:
                pass
            time.sleep(1.0)
        return None, None

    def revert(reason):
        state("reverting", reason=reason, previous_id=old_id, previous_ssid=old_ssid)
        if old_id is not None:
            try:
                wpa.ok("select_network", old_id)
                _, ip = wait_connected(old_id, JOIN_TIMEOUT)
            except HelperError:
                ip = None
        else:
            ip = None
        try:
            wpa.ok("enable_network", "all")
        except HelperError:
            pass
        state("reverted", reason=reason, previous_id=old_id, previous_ssid=old_ssid, ip=ip)

    start = time.monotonic()
    wpa = Wpa(a.iface)
    old = wpa.status()
    old_id = int(old["id"]) if old.get("id", "").isdigit() else None
    old_ssid = ssid_text(printf_decode(old.get("ssid", "")))
    if os.path.exists(a.confirm_file):
        os.remove(a.confirm_file)
    state("joining", previous_id=old_id, previous_ssid=old_ssid)
    try:
        wpa.ok("select_network", a.id)
    except HelperError as e:
        revert("could not select the network: %s" % e)
        return {"phase": "reverted"}
    st, ip = wait_connected(a.id, JOIN_TIMEOUT)
    if not ip:
        revert("could not connect to the new network within %.0f s (wrong password or out of range?)" % JOIN_TIMEOUT)
        return {"phase": "reverted"}
    state("waiting_confirm", ip=ip, ssid=ssid_text(printf_decode(st.get("ssid", ""))),
          previous_id=old_id, previous_ssid=old_ssid, deadline_s=a.timeout - (time.monotonic() - start))
    while time.monotonic() - start < a.timeout:
        if os.path.exists(a.confirm_file):
            try:
                wpa.ok("enable_network", "all")   # select_network disabled the others; allow fallback again
            except HelperError:
                pass
            state("done", ip=ip, ssid=ssid_text(printf_decode(st.get("ssid", ""))))
            return {"phase": "done"}
        time.sleep(0.5)
    revert("the app did not reconnect within %.0f s" % a.timeout)
    return {"phase": "reverted"}


def main():
    ap = argparse.ArgumentParser(description="RAPTOR ground station Wi-Fi helper (run as root)")
    ap.add_argument("--iface", default="wlan0")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    sub.add_parser("list")
    sub.add_parser("scan")
    sub.add_parser("setup-check")
    p = sub.add_parser("add")
    p.add_argument("--ssid-hex", required=True)
    p.add_argument("--psk-hex", required=True)
    p.add_argument("--prefer", action="store_true")
    p.add_argument("--runtime-only", action="store_true")
    p = sub.add_parser("remove")
    p.add_argument("--ssid-hex", required=True)
    p = sub.add_parser("switch")
    p.add_argument("--id", type=int, required=True)
    p.add_argument("--state-file", required=True)
    p.add_argument("--confirm-file", required=True)
    p.add_argument("--timeout", type=float, default=90.0)
    p.add_argument("--owner-uid", type=int)
    a = ap.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", a.iface):
        print(json.dumps({"ok": False, "error": "invalid interface name", "code": "bad_argument"}))
        return 2
    handlers = {"status": cmd_status, "list": cmd_list, "scan": cmd_scan, "setup-check": cmd_setup_check,
                "add": cmd_add, "remove": cmd_remove, "switch": cmd_switch}
    try:
        result = handlers[a.command](a)
        result["ok"] = True
        print(json.dumps(result))
        return 0
    except HelperError as e:
        print(json.dumps({"ok": False, "error": str(e), "code": e.code}))
        return 1
    except Exception as e:  # report instead of a bare traceback, so the app can show it
        print(json.dumps({"ok": False, "error": "%s: %s" % (type(e).__name__, e), "code": "exception"}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
