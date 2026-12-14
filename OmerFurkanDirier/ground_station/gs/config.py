"""Settings, stored per Windows user in %APPDATA%\\RAPTOR\\settings.json (nothing secret is stored)."""
import dataclasses
import json
import os
from dataclasses import dataclass, field

APP_DIR = os.environ.get("RAPTOR_APP_DIR") or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "RAPTOR")
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")
KNOWN_HOSTS_FILE = os.path.join(APP_DIR, "known_hosts")
AUTO_ADDRESS = "Auto (try all)"


def default_key():
    for name in ("id_ed25519", "id_ecdsa", "id_rsa"):
        p = os.path.join(os.path.expanduser("~"), ".ssh", name)
        if os.path.exists(p):
            return p
    return os.path.join(os.path.expanduser("~"), ".ssh", "id_ed25519")


def default_record_dir():
    docs = os.path.join(os.path.expanduser("~"), "Documents")
    return os.path.join(docs if os.path.isdir(docs) else os.path.expanduser("~"), "RAPTOR")


@dataclass
class Settings:
    # Pi connection. Addresses are tried in this order by "Auto (try all)".
    pi_addresses: list = field(default_factory=lambda: [
        "144.122.247.148",    # meturoam (2026-12-03)
        "forge-pi.local",     # mDNS name, works on any network the laptop shares with the Pi
        "192.168.77.2",       # Ethernet cable (laptop must be 192.168.77.1)
        "100.67.246.121",     # Tailscale (forge-pi)
    ])
    pi_address: str = AUTO_ADDRESS
    ssh_user: str = "raptor"
    ssh_key: str = field(default_factory=default_key)
    ssh_port: int = 22
    remote_dir: str = "raptor_app"            # folder in the Pi user's home
    learned_addresses: list = field(default_factory=list)   # the Pi's own addresses, read after connecting
    # Pi programs
    start_bridge: bool = True                 # top-bar toggles: started at Connect, switchable while connected
    start_camera: bool = True
    udp_port: int = 5005
    stream_port: int = 8888
    stream_bitrate: int = 3000000
    esp32_port: str = ""                      # "" = choose automatically (never the J-Link)
    watchdog_s: float = 0.5
    # driving
    max_power: int = 60
    start_ramp_s: float = 1.5                 # bridge --ramp: s from 0 to 100 % (0 = off)
    drive_power: int = 30
    command_max_s: float = 60.0
    # YOLO
    yolo_enabled: bool = False
    yolo_weights: str = ""                    # "" = model shipped with the app
    yolo_conf: float = 0.4
    yolo_tracker: str = "botsort.yaml"
    yolo_device: str = "auto"                 # auto, gpu, cpu
    # recording
    record_dir: str = field(default_factory=default_record_dir)
    record_with_boxes: bool = True
    # Pi Wi-Fi
    wifi_interface: str = "wlan0"
    wifi_revert_s: int = 90
    # window
    folded_sections: list = field(default_factory=list)

    @classmethod
    def load(cls):
        s = cls()
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return s
        for f_ in dataclasses.fields(cls):
            if f_.name in data:
                cur = getattr(s, f_.name)
                val = data[f_.name]
                try:
                    if isinstance(cur, bool):
                        val = bool(val)
                    elif isinstance(cur, int):
                        val = int(val)
                    elif isinstance(cur, float):
                        val = float(val)
                    elif isinstance(cur, list):
                        val = [str(v) for v in val] if isinstance(val, list) else cur
                    else:
                        val = str(val)
                except (TypeError, ValueError):
                    continue
                setattr(s, f_.name, val)
        s.max_power = max(5, min(100, s.max_power))
        s.drive_power = max(5, min(s.max_power, s.drive_power))
        s.start_ramp_s = max(0.0, min(5.0, s.start_ramp_s))
        return s

    def save(self):
        os.makedirs(APP_DIR, exist_ok=True)
        tmp = SETTINGS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dataclasses.asdict(self), f, indent=2)
        os.replace(tmp, SETTINGS_FILE)
