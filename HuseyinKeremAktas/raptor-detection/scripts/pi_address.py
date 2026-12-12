"""Find the Raspberry Pi's current Wi-Fi address and point the SSH name `pi` at it.

meturoam gives the Pi a new address from time to time, sometimes in another subnet, so a fixed address does not work
there. The Tailscale address never changes: this script asks the Pi over Tailscale (SSH name `pi-ts`) for its Wi-Fi
address and writes it into the `Host pi` block of ~/.ssh/config. Video and SSH then use the direct Wi-Fi route.

Usage:
    python scripts/pi_address.py
"""
import re
import subprocess
import sys
from pathlib import Path

CONFIG = Path.home() / ".ssh" / "config"
STREAM_PORT = 8888    # OmerFurkanDirier/camera_stream/start_stream.sh


def ssh(host, command):
    return subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", host, command],
                          capture_output=True, text=True, stdin=subprocess.DEVNULL)


def main():
    r = ssh("pi-ts", "ip -4 -o addr show wlan0")
    if r.returncode != 0:
        sys.exit(f"Cannot reach the Pi over Tailscale. Is it on, and is Tailscale connected here?\n{r.stderr.strip()}")
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)/", r.stdout)
    if not m:
        sys.exit("The Pi has no Wi-Fi address.")
    address = m.group(1)

    text = CONFIG.read_text(encoding="utf-8")
    new, n = re.subn(r"(?m)^(Host pi\n\s+HostName )\S+", rf"\g<1>{address}", text)
    if n != 1:
        sys.exit(f"No 'Host pi' block with a HostName line in {CONFIG}. The Pi's address is {address}.")
    if new != text:
        CONFIG.write_text(new, encoding="utf-8")

    direct = ssh("pi", "true").returncode == 0
    print(f"Pi Wi-Fi address: {address} ({'changed' if new != text else 'unchanged'})")
    print("Direct connection: " + ("OK" if direct else "FAILED, use the Tailscale address instead"))
    print(f"Video stream:      tcp://{address}:{STREAM_PORT}")
    sys.exit(0 if direct else 1)


if __name__ == "__main__":
    main()
