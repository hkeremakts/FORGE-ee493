"""PiConnection.pi_status parsing, with the output the real Pi gave on 2026-12-12 (Ubuntu 26.04, Pi 4)."""
from gs.config import Settings
from gs.ssh_link import PiConnection

REAL = """#link
Connected to 34:3a:20:25:68:41 (on wlan0)
	SSID: meturoam
	freq: 5680.0
	signal: -47 dBm
Inter-| sta-|   Quality        |   Discarded packets               | Missed | WE
 face | tus | link level noise |  nwid  crypt   frag  retry   misc | beacon | 22
 wlan0: 0000   63.  -47.  -256        0      0      0      0      0        0
#addr
1: lo    inet 127.0.0.1/8 scope host lo\\       valid_lft forever preferred_lft forever
3: wlan0    inet 144.122.86.172/22 metric 600 brd 144.122.87.255 scope global dynamic wlan0\\       valid_lft 3000sec
4: tailscale0    inet 100.67.246.121/32 scope global tailscale0\\       valid_lft forever preferred_lft forever
#temp
38946
#volt
0
#load
0.15 0.39 0.54 1/223 6388
#serial
/dev/serial/by-id/usb-SEGGER_J-Link_000123456789-if00
/dev/ttyACM0
"""


def fake(output):
    c = PiConnection(Settings())
    c.run = lambda command, timeout=15.0, stdin_data=None: (0, output, "")
    return c


def test_real_output():
    st = fake(REAL).pi_status("wlan0")
    assert st["ssid"] == "meturoam" and st["dbm"] == -47
    assert st["addrs"] == {"wlan0": "144.122.86.172", "tailscale0": "100.67.246.121"}
    assert abs(st["temp_c"] - 38.946) < 1e-6
    assert st["undervoltage"] is False
    assert st["load"] == 0.15
    assert st["serial"] == ["/dev/serial/by-id/usb-SEGGER_J-Link_000123456789-if00", "/dev/ttyACM0"]


def test_missing_everything():
    st = fake("#link\n#addr\n#temp\n#volt\n#load\n#serial\n").pi_status("wlan0")
    assert st == {"ssid": None, "dbm": None, "addrs": {}, "temp_c": None, "undervoltage": None, "load": None,
                  "serial": []}


def test_undervoltage():
    st = fake(REAL.replace("#volt\n0", "#volt\n1")).pi_status("wlan0")
    assert st["undervoltage"] is True
