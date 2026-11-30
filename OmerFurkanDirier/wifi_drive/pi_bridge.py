#!/usr/bin/env python3
"""RAPTOR Wi-Fi drive bridge. Runs on the Raspberry Pi 4.

    laptop --(UDP over Wi-Fi or cable)--> this script --(USB serial)--> ESP32 --> BTS7960 --> motors

The ESP32 runs Sevval's test sketch (SevvalNidaSagir/firmware/bts7960_test). It accepts text lines
at 115200 baud: "L <pct>", "R <pct>", "B <pct>", "S" (stop). This script only forwards commands to it.

Packets from the laptop (plain text, one per UDP datagram):
    D,<seq>,<left>,<right>   drive command, wheel power in percent (-100..100)
    X,<seq>                  emergency stop
    P,<seq>,<t_ms>           ping, answered at once with PONG,<seq>,<t_ms> (round-trip time)
Packets back to the laptop:
    PONG,<seq>,<t_ms>        ping answer
    T,<line>                 one text line from the ESP32 (wheel rpm, encoder counts)
    W,<message>              bridge status (watchdog stop, emergency stop, link OK)

Safety:
    * No valid drive command for --timeout seconds (default 0.5 s) -> "S" to the ESP32 (watchdog).
    * Commands are clamped to +/- --max percent (default 60, the same limit as the sketch).
    * Ctrl+C, an error or any other exit -> "S" to the ESP32.
    * The ESP32 sketch also stops by itself when no command arrives for 5 s (backup if this script dies).

Usage (on the Pi):
    python3 pi_bridge.py                       # finds the ESP32 under /dev/serial/by-id/
    python3 pi_bridge.py --port /dev/ttyUSB0   # or name the port yourself
    python3 pi_bridge.py --help

Needs pyserial: sudo apt install python3-serial
"""
import argparse
import glob
import os
import socket
import sys
import time

try:
    import serial  # pyserial
except ImportError:
    sys.exit("pyserial is missing. Install it with: sudo apt install python3-serial")


def log(msg):
    t = time.time()
    print(time.strftime("%H:%M:%S", time.localtime(t)) + ".%03d %s" % (int((t % 1) * 1000), msg), flush=True)


def find_port():
    """First device under /dev/serial/by-id/ (a fixed name), else the usual USB serial names."""
    ids = sorted(glob.glob("/dev/serial/by-id/*"))
    if ids:
        return ids[0]
    for p in ("/dev/ttyUSB0", "/dev/ttyACM0"):
        if os.path.exists(p):
            return p
    return None


class Esp32:
    def __init__(self, port, baud, boot_wait):
        self.ser = serial.Serial(port, baud, timeout=0)
        # Opening the port toggles DTR/RTS, which restarts an ESP32 DevKit (that is how the Arduino IDE
        # uploads without pressing buttons). Wait until the sketch is running again.
        log("opened %s at %d baud, waiting %.1f s for the ESP32 to restart ..." % (port, baud, boot_wait))
        time.sleep(boot_wait)
        self.ser.reset_input_buffer()
        self.buf = b""

    def send(self, line):
        self.ser.write((line + "\n").encode())

    def read_lines(self):
        n = self.ser.in_waiting
        if n:
            self.buf += self.ser.read(n)
        lines = []
        while b"\n" in self.buf:
            raw, self.buf = self.buf.split(b"\n", 1)
            line = raw.decode(errors="replace").strip()
            if line:
                lines.append(line)
        return lines

    def close(self):
        self.ser.close()


def main():
    ap = argparse.ArgumentParser(description="RAPTOR Wi-Fi drive bridge (Pi side)")
    ap.add_argument("--port", help="ESP32 serial port (default: first device in /dev/serial/by-id/)")
    ap.add_argument("--baud", type=int, default=115200, help="serial speed (default 115200, as in the sketch)")
    ap.add_argument("--udp-port", type=int, default=5005, help="UDP port for laptop commands (default 5005)")
    ap.add_argument("--timeout", type=float, default=0.5, help="watchdog: stop after this many s without a command")
    ap.add_argument("--max", type=int, default=60, help="largest allowed wheel power in percent (default 60)")
    ap.add_argument("--keepalive", type=float, default=0.25,
                    help="resend the current command to the ESP32 at least this often, in s (default 0.25)")
    ap.add_argument("--boot-wait", type=float, default=2.5, help="seconds to wait after opening the port")
    ap.add_argument("--quiet", action="store_true", help="do not print the ESP32 lines on the Pi screen")
    args = ap.parse_args()

    port = args.port or find_port()
    if not port:
        sys.exit("No ESP32 serial port found. Is the USB cable plugged in? Check with: ls -l /dev/serial/by-id/")

    esp = Esp32(port, args.baud, args.boot_wait)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", args.udp_port))
    sock.settimeout(0.02)  # loop runs at about 50 Hz when no packets arrive

    laptop = None          # address of the laptop that last sent a packet
    last_rx = 0.0          # time of the last valid drive command
    last_seq = -1
    target = (0, 0)        # what the ESP32 was last told
    last_sent = 0.0
    running = False        # False = stopped (at start, after the watchdog or after an emergency stop)
    stop_reason = "start"  # "start", "watchdog" or "estop"

    def notify(msg):
        log(msg)
        if laptop:
            sock.sendto(("W," + msg).encode(), laptop)

    def esp_set(left, right):
        if left == 0 and right == 0:
            esp.send("S")
        elif left == right:
            esp.send("B %d" % left)
        else:
            esp.send("L %d" % left)
            esp.send("R %d" % right)

    log("listening for drive commands on UDP port %d (watchdog %.2f s, max %d %%)"
        % (args.udp_port, args.timeout, args.max))
    try:
        esp.send("S")
        while True:
            now = time.monotonic()

            # 1) one packet from the laptop, if any
            try:
                data, addr = sock.recvfrom(256)
            except socket.timeout:
                data = None
            if data:
                parts = data.decode(errors="replace").strip().split(",")
                try:
                    kind, seq = parts[0], int(parts[1])
                except (IndexError, ValueError):
                    kind, seq = None, None
                if kind is not None and addr != laptop:
                    laptop = addr
                    log("laptop is %s:%d" % addr)
                if kind == "P" and len(parts) >= 3:
                    sock.sendto(("PONG,%d,%s" % (seq, parts[2])).encode(), addr)
                elif kind == "X":
                    esp.send("S")
                    target, last_sent, running, stop_reason = (0, 0), now, False, "estop"
                    notify("emergency stop from laptop")
                elif kind == "D" and len(parts) >= 4:
                    # UDP can deliver late or twice: ignore anything older than the newest command,
                    # but accept a restarted laptop program (sequence starts again) after 1 s of silence.
                    if seq <= last_seq and now - last_rx < 1.0:
                        continue
                    try:
                        left, right = int(parts[2]), int(parts[3])
                    except ValueError:
                        continue
                    last_seq, last_rx = seq, now
                    left = max(-args.max, min(args.max, left))
                    right = max(-args.max, min(args.max, right))
                    if not running:
                        running = True
                        if stop_reason != "estop" or (left, right) != (0, 0):
                            notify("link OK, accepting drive commands")
                    if (left, right) != target or now - last_sent >= args.keepalive:
                        esp_set(left, right)
                        target, last_sent = (left, right), now

            # 2) watchdog
            if running and now - last_rx > args.timeout:
                esp.send("S")
                target, last_sent, running, stop_reason = (0, 0), now, False, "watchdog"
                notify("WATCHDOG: no command for %.2f s -> motors stopped" % args.timeout)

            # 3) forward ESP32 lines (rpm, counts) to the laptop
            for line in esp.read_lines():
                if not args.quiet:
                    log("ESP32: " + line)
                if laptop:
                    sock.sendto(("T," + line).encode(), laptop)
    except KeyboardInterrupt:
        log("Ctrl+C")
    except serial.SerialException as e:
        log("serial error: %s (USB cable unplugged?)" % e)
    finally:
        try:
            esp.send("S")
            time.sleep(0.05)
        except Exception:
            pass
        esp.close()
        sock.close()
        log("sent S to the ESP32, bridge stopped")


if __name__ == "__main__":
    main()
