"""wifi_helper.py logic that does not need a real wpa_supplicant (file handling, parsing, the one-time setup)."""
import os

import pytest

import wifi_helper as wh


def test_printf_decode():
    assert wh.printf_decode("meturoam") == b"meturoam"
    assert wh.printf_decode(r"caf\xc3\xa9") == "café".encode()
    assert wh.printf_decode(r'a\"b\\c') == b'a"b\\c'


def test_option_values():
    args = wh.exec_args("ExecStart=/sbin/wpa_supplicant -c /etc/wpa_supplicant/raptor-wlan0.conf -iwlan0 -Dnl80211")
    assert wh.option_value(args, "-c") == "/etc/wpa_supplicant/raptor-wlan0.conf"
    assert wh.option_value(args, "-i") == "wlan0"
    assert wh.all_option_values(args + ["-I/x.conf"], "-I") == ["/x.conf"]


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    # forward slashes: the helper parses ExecStart with shlex, where a backslash is an escape (Pi paths have none)
    tmp = str(tmp_path).replace("\\", "/")
    hot = tmp + "/raptor-hotspots.conf"
    os.mkdir(tmp + "/netplan-wpa-wlan0.service.d")
    override = tmp + "/netplan-wpa-wlan0.service.d/override.conf"
    with open(override, "w") as f:
        f.write("[Service]\nExecStart=\nExecStart=/sbin/wpa_supplicant -c /etc/wpa_supplicant/raptor-wlan0.conf "
                "-i wlan0 -D nl80211,wext\n")
    monkeypatch.setattr(wh, "HOTSPOTS_FILE", hot)
    monkeypatch.setattr(wh, "BACKUP_DIR", tmp + "/backup")
    monkeypatch.setattr(wh, "OVERRIDE_PATTERNS", [tmp + "/netplan-wpa-{iface}.service.d/*.conf"])
    calls = []
    monkeypatch.setattr(wh, "run", lambda cmd, timeout=10.0: (calls.append(cmd), (0, "", ""))[1])
    return hot, override, calls


def test_hotspots_roundtrip(sandbox):
    hot, _, _ = sandbox
    entries = [("50686f6e65", "a" * 64, 0), ("4d79205370c3a163", "b" * 64, 3)]
    wh.write_hotspots(entries)
    assert wh.read_hotspots() == entries
    text = open(hot).read()
    assert "# Phone" in text and "ssid=50686f6e65" in text and "key_mgmt=WPA-PSK" in text


def test_ensure_setup(sandbox):
    hot, override, calls = sandbox
    info = wh.setup_info("wlan0")
    assert os.path.normpath(info["override"]) == os.path.normpath(override) and not info["has_hotspots_file"]
    msg = wh.ensure_setup("wlan0")
    assert "added -I" in msg
    assert os.path.exists(hot), "the hotspots file must exist before -I points to it"
    lines = open(override).read().splitlines()
    assert lines[1] == "ExecStart="                       # the reset line is untouched
    assert lines[2].endswith("-I" + hot)
    assert calls == [["systemctl", "daemon-reload"]]
    assert len(os.listdir(wh.BACKUP_DIR)) == 1
    assert wh.ensure_setup("wlan0") is None                # second time: nothing to do
    assert wh.setup_info("wlan0")["has_hotspots_file"]


def test_ensure_setup_without_override(sandbox, monkeypatch, tmp_path):
    monkeypatch.setattr(wh, "OVERRIDE_PATTERNS", [str(tmp_path / "nothing" / "*.conf")])
    with pytest.raises(wh.HelperError) as e:
        wh.ensure_setup("wlan0")
    assert e.value.code == "no_override"
