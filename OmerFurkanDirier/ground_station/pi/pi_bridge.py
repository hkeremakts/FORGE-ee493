#!/usr/bin/env python3
"""RAPTOR Wi-Fi drive bridge. Runs on the Raspberry Pi 4.

Ground-station copy: the RAPTOR app uploads this file to ~/raptor_app/ and starts it over SSH.
Same as ../../wifi_drive/pi_bridge.py, plus: SIGTERM and SIGHUP (app closed, SSH session lost) also
send "S" to the ESP32 before exiting. Keep both files in step when the protocol changes.

    laptop --(UDP over Wi-Fi or cable)--> this script --(USB serial)--> ESP32 --> BTS7960 --> motors

The ESP32 takes text lines at 115200 baud. Three sketches are supported (--esp):
    rpm        (default) the motor team's speed-control sketch Test 9 (test9_odometri.ino, Dec 2026):
               "I <rpm>" forward, "G <rpm>" backward, "L <h>" / "R <h>" spin in place (each wheel
               at h/2), "S" stop. There is no separate left/right wheel command and no curve: a curve
               from the laptop (W+A, W+D, S+A, S+D) is sent as straight forward/backward.
    rpm-curve  the earlier version that was on the robot on 2026-12-14: same, but "L/R <h>" is a
               forward curve (outer wheel h, inner wheel h/2). No backward curve: sent as straight back.
    pct        Sevval's first test sketch (SevvalNidaSagir/firmware/bts7960_test):
               "L <pct>", "R <pct>", "B <pct>", "S".
For rpm sketches the laptop's percent is turned into rpm with --rpm-per-pct
(default 4.5: 100 % -> 450 rpm, the limit of the 450 rpm Test 9 build; 30 % -> 135 rpm).
The original Test 9 build stops at 150 rpm by itself (from 33 % up). --max defaults to 100 %
for rpm sketches (the sketch has its own rpm and PWM limits) and 60 % for pct.
This script only forwards commands to it.

Packets from the laptop (plain text, one per UDP datagram):
    D,<seq>,<left>,<right>   drive command, wheel power in percent (-100..100)
    X,<seq>                  emergency stop
    O,<seq>                  reset the position estimate (Test 9 only: sends O to the ESP32)
    P,<seq>,<t_ms>           ping, answered at once with PONG,<seq>,<t_ms> (round-trip time)
Packets back to the laptop:
    PONG,<seq>,<t_ms>        ping answer
    T,<line>                 one text line from the ESP32 (wheel rpm, encoder counts)
    W,<message>              bridge status (watchdog stop, emergency stop, link OK)

Safety:
    * No valid drive command for --timeout seconds (default 0.5 s) -> "S" to the ESP32 (watchdog).
    * Start ramp (--ramp, default 1.5 s from 0 to 100 %): starting, speeding up and changing direction follow a
      ramp so the wheels do not spin on the floor; a direction change first ramps down to 0. Stops (0), slowing
      down in the same direction, E-STOP, watchdog and exit are immediate.
    * Commands are clamped to +/- --max percent (default 100 for rpm sketches, 60 for pct).
    * Ctrl+C, an error or any other exit -> "S" to the ESP32.
    * The ESP32 sketch also stops by itself when no command arrives for 5 s (backup if this script dies).
    * rpm sketches: "I 0" would mean 60 rpm there (0 = default speed), so a non-zero command is
      always sent as at least 1 rpm.

Usage (on the Pi):
    python3 pi_bridge.py                       # finds the ESP32 under /dev/serial/by-id/
    python3 pi_bridge.py --port /dev/ttyUSB0   # or name the port yourself
    python3 pi_bridge.py --help

Needs pyserial: sudo apt install python3-serial
"""
import argparse
import glob
import os
import signal
import socket
import sys
import time

try:
    import serial  # pyserial
except ImportError:
    sys.exit("pyserial is missing. Install it with: sudo apt install python3-serial")


def log(msg):
    t = time.time()
    try:
        print(time.strftime("%H:%M:%S", time.localtime(t)) + ".%03d %s" % (int((t % 1) * 1000), msg), flush=True)
    except OSError:
        pass  # the SSH terminal is already gone (app closed): keep going, the motors matter more


def _exit_on_signal(signum, frame):
    # SystemExit runs the finally block in main(), which sends "S" to the ESP32.
    raise SystemExit("signal %d" % signum)


def find_port():
    """First device under /dev/serial/by-id/ (a fixed name), else the usual USB serial names."""
    ids = sorted(glob.glob("/dev/serial/by-id/*"))
    if ids:
        return ids[0]
    for p in ("/dev/ttyUSB0", "/dev/ttyACM0"):
        if os.path.exists(p):
            return p
    return None


def esp_lines(left, right, esp="rpm", rpm_per_pct=4.5):
    """Serial lines for one wheel command (left/right in percent, already clamped)."""
    if left == 0 and right == 0:
        return ["S"]
    if esp == "pct":
        if left == right:
            return ["B %d" % left]
        return ["L %d" % left, "R %d" % right]

    def rpm(pct):
        return max(1, int(round(abs(pct) * rpm_per_pct)))   # never 0: "I 0" means 60 rpm in the sketch

    if left == right:
        return ["%s %d" % ("I" if left > 0 else "G", rpm(left))]
    if esp == "rpm":
        # Test 9: "L/R <h>" spins in place, each wheel at h/2. No curve command, so a curve drives straight.
        if (left > 0) != (right > 0):
            return ["%s %d" % ("L" if right > left else "R", rpm(abs(left) + abs(right)))]
        return ["%s %d" % ("I" if left > 0 else "G", rpm((left + right) / 2.0))]
    # rpm-curve (the earlier version on the robot on 2026-12-14): "L/R <h>" = forward curve, outer wheel at h.
    if left + right < 0:                                       # backward curve: no such command
        return ["G %d" % rpm((left + right) / 2.0)]
    return ["%s %d" % ("L" if right > left else "R", rpm(max(abs(left), abs(right))))]


RAMP_SEND = 0.05   # while ramping, send a new value to the ESP32 at most every 50 ms (its control loop is 20 Hz)


def ramp_toward(cur, want, step):
    """One ramp step for one wheel, in percent. Speeding up (also from 0) and the slowing-down half of a direction
    change move at most `step`; a stop or slowing down in the same direction is immediate."""
    if want == 0:
        return 0.0
    if cur != 0 and (cur > 0) != (want > 0):     # direction change: down to 0 at the ramp rate first
        return max(0.0, cur - step) if cur > 0 else min(0.0, cur + step)
    if abs(want) <= abs(cur):
        return float(want)
    return min(float(want), cur + step) if want > 0 else max(float(want), cur - step)


class Esp32:
    def __init__(self, port, baud, boot_wait):
        self.ser = serial.Serial(port, baud, timeout=0)
        # After a Pi reboot the CP2102 can run at another speed although Linux reports 115200
        # (2026-12-14: 170 kB/s of garbage, no line ends). Setting another speed and back makes the
        # driver program the chip again.
        self.ser.baudrate = 9600
        self.ser.baudrate = baud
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
    ap.add_argument("--max", type=int, default=None,
                    help="largest allowed command in percent (default 100 for rpm sketches, 60 for pct)")
    ap.add_argument("--keepalive", type=float, default=0.25,
                    help="resend the current command to the ESP32 at least this often, in s (default 0.25)")
    ap.add_argument("--boot-wait", type=float, default=2.5, help="seconds to wait after opening the port")
    ap.add_argument("--quiet", action="store_true", help="do not print the ESP32 lines on the Pi screen")
    ap.add_argument("--esp", choices=("rpm", "rpm-curve", "pct"), default="rpm",
                    help="ESP32 sketch: rpm = Test 9, I/G <rpm>, L/R spin (default); rpm-curve = earlier "
                         "version, L/R forward curve; pct = first bts7960_test sketch, L/R/B <percent>")
    ap.add_argument("--ramp", type=float, default=1.5,
                    help="start ramp: seconds from 0 to 100 %% when starting, speeding up or changing direction "
                         "(default 1.5; 0 = off). Stops are always immediate")
    ap.add_argument("--rpm-per-pct", type=float, default=4.5,
                    help="rpm sketch: wheel rpm for 1 %% from the laptop (default 4.5: 100 %% -> 450 rpm)")
    args = ap.parse_args()
    if args.max is None:
        args.max = 60 if args.esp == "pct" else 100

    for sig in (signal.SIGTERM, getattr(signal, "SIGHUP", None)):   # no SIGHUP on Windows (local tests)
        if sig is not None:
            signal.signal(sig, _exit_on_signal)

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
    last_reset = 0.0       # time of the last odometry reset sent to the ESP32 (O comes twice)
    want = (0, 0)          # what the laptop asks for (clamped)
    out = [0.0, 0.0]       # ramped command per wheel, follows `want` (see ramp_toward)
    target = (0, 0)        # what the ESP32 was last told
    last_sent = 0.0
    last_ramp = time.monotonic()
    running = False        # False = stopped (at start, after the watchdog or after an emergency stop)
    stop_reason = "start"  # "start", "watchdog" or "estop"

    def notify(msg):
        log(msg)
        if laptop:
            sock.sendto(("W," + msg).encode(), laptop)

    def esp_set(left, right):
        for line in esp_lines(left, right, args.esp, args.rpm_per_pct):
            esp.send(line)

    mode = ("ESP32 sketch: %s (1 %% = %g rpm)" % (args.esp, args.rpm_per_pct) if args.esp != "pct"
            else "ESP32 sketch: pct (L/R/B <percent>)")
    log("listening for drive commands on UDP port %d (watchdog %.2f s, max %d %%, start ramp %s, %s)"
        % (args.udp_port, args.timeout, args.max, ("%g s to 100 %%" % args.ramp) if args.ramp > 0 else "off", mode))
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
                elif kind == "O":
                    # odometry reset; only Test 9 knows "O" (the older sketches ignore or misread it)
                    if args.esp == "rpm" and now - last_reset > 0.5:
                        esp.send("O")
                        last_reset = now
                        notify("position reset (O sent to the ESP32)")
                elif kind == "X":
                    esp.send("S")
                    target, last_sent, running, stop_reason = (0, 0), now, False, "estop"
                    want, out = (0, 0), [0.0, 0.0]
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
                            notify("link OK, accepting drive commands"
                                   + (" (1 %% = %g rpm)" % args.rpm_per_pct if args.esp != "pct" else ""))
                    want = (left, right)

            # 2) watchdog
            if running and now - last_rx > args.timeout:
                esp.send("S")
                target, last_sent, running, stop_reason = (0, 0), now, False, "watchdog"
                want, out = (0, 0), [0.0, 0.0]
                notify("WATCHDOG: no command for %.2f s -> motors stopped" % args.timeout)

            # 3) ramp toward the laptop's command and send it (changes at most every RAMP_SEND while ramping,
            #    stops at once, the same command again every --keepalive)
            dt, last_ramp = min(now - last_ramp, 0.1), now
            if running:
                for i in (0, 1):
                    out[i] = (float(want[i]) if args.ramp <= 0
                              else ramp_toward(out[i], want[i], 100.0 / args.ramp * dt))
                cmd = (int(round(out[0])), int(round(out[1])))
                if ((cmd != target and (cmd == want or cmd == (0, 0) or now - last_sent >= RAMP_SEND))
                        or now - last_sent >= args.keepalive):
                    esp_set(*cmd)
                    target, last_sent = cmd, now

            # 4) forward ESP32 lines (rpm, counts) to the laptop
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
