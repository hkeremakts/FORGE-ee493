#!/usr/bin/env python3
"""RAPTOR keyboard drive. Runs on the Windows laptop, talks to pi_bridge.py on the Raspberry Pi.

Keys (the pygame window must have focus):
    W / S        forward / backward          A / D      turn left / right (alone: spin in place)
    Up / Down    speed +5 % / -5 %           SPACE      EMERGENCY STOP (latched)
    R            release the emergency stop  Esc        quit (sends stop first)

The current command is sent 20 times per second even when nothing changes. That is the heartbeat:
if it stops arriving for 0.5 s, the Pi stops the motors.

Usage:
    python laptop_drive.py                      # Pi on Wi-Fi as raptor.local
    python laptop_drive.py --pi 192.168.77.2    # Pi on the Ethernet cable (backup)
    python laptop_drive.py --help

Needs pygame: pip install pygame   (if that fails on a new Python version: pip install pygame-ce)
"""
import argparse
import socket
import sys
import time
from collections import deque

try:
    import pygame
except ImportError:
    sys.exit("pygame is missing. Install it with: pip install pygame   (or: pip install pygame-ce)")


def main():
    ap = argparse.ArgumentParser(description="RAPTOR keyboard drive (laptop side)")
    ap.add_argument("--pi", default="raptor.local",
                    help="Pi address: raptor.local (Wi-Fi) or 192.168.77.2 (Ethernet cable)")
    ap.add_argument("--port", type=int, default=5005, help="UDP port of pi_bridge.py (default 5005)")
    ap.add_argument("--speed", type=int, default=30, help="starting wheel power in percent (default 30)")
    ap.add_argument("--max", type=int, default=60, help="largest wheel power in percent (default 60)")
    ap.add_argument("--rate", type=float, default=20.0, help="commands per second (default 20)")
    args = ap.parse_args()

    try:
        pi_ip = socket.gethostbyname(args.pi)
    except socket.gaierror:
        sys.exit("Cannot find %s. Try the Pi's IP address instead, e.g. --pi 192.168.77.2" % args.pi)
    pi = (pi_ip, args.port)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setblocking(False)
    if hasattr(socket, "SIO_UDP_CONNRESET"):
        # Windows: without this, a reply "port unreachable" (bridge not running yet) breaks recvfrom.
        sock.ioctl(socket.SIO_UDP_CONNRESET, False)

    pygame.init()
    screen = pygame.display.set_mode((800, 460))
    pygame.display.set_caption("RAPTOR drive -> %s:%d" % pi)
    font = pygame.font.SysFont("consolas", 18)
    big = pygame.font.SysFont("consolas", 30, bold=True)
    clock = pygame.time.Clock()

    seq = 0
    speed = max(5, min(args.max, args.speed))
    estop = False
    next_send = next_ping = 0.0
    rtts = deque(maxlen=40)       # round-trip times in ms
    telemetry = deque(maxlen=8)   # last ESP32 lines
    status = "waiting for the Pi ..."
    last_rx = None
    left = right = 0

    def send(text):
        try:
            sock.sendto(text.encode(), pi)
        except OSError:
            pass  # network down for a moment: the Pi's watchdog handles it

    running = True
    while running:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_SPACE:
                    estop = True
                    seq += 1
                    send("X,%d" % seq)
                elif ev.key == pygame.K_r:
                    estop = False
                elif ev.key == pygame.K_UP:
                    speed = min(args.max, speed + 5)
                elif ev.key == pygame.K_DOWN:
                    speed = max(5, speed - 5)
                elif ev.key == pygame.K_ESCAPE:
                    running = False

        keys = pygame.key.get_pressed()
        fwd = int(keys[pygame.K_w]) - int(keys[pygame.K_s])
        turn = int(keys[pygame.K_d]) - int(keys[pygame.K_a])
        if estop or (fwd == 0 and turn == 0):
            left = right = 0
        elif fwd == 0:                      # spin in place
            left, right = turn * speed, -turn * speed
        else:                               # drive and curve: the inner wheel gets less power
            f, t = fwd * speed, turn * speed // 2
            left, right = f + t, f - t
        left = max(-args.max, min(args.max, left))
        right = max(-args.max, min(args.max, right))

        now = time.monotonic()
        if now >= next_send:
            seq += 1
            send("D,%d,%d,%d" % (seq, left, right))
            next_send = now + 1.0 / args.rate
        if now >= next_ping:
            seq += 1
            send("P,%d,%d" % (seq, int(time.perf_counter() * 1000)))
            next_ping = now + 0.5

        while True:
            try:
                data, _ = sock.recvfrom(512)
            except (BlockingIOError, ConnectionResetError):
                break
            msg = data.decode(errors="replace").strip()
            last_rx = now
            if msg.startswith("PONG,"):
                try:
                    rtts.append(time.perf_counter() * 1000 - int(msg.split(",")[2]))
                except (IndexError, ValueError):
                    pass
            elif msg.startswith("T,"):
                telemetry.append(msg[2:])
            elif msg.startswith("W,"):
                status = msg[2:]

        # ---- draw ----
        screen.fill((20, 22, 26))
        y = 12
        link_ok = last_rx is not None and now - last_rx < 1.0
        line = "LINK OK" if link_ok else "NO REPLY FROM PI"
        screen.blit(big.render(line, True, (80, 220, 120) if link_ok else (240, 80, 80)), (14, y))
        if estop:
            screen.blit(big.render("E-STOP (press R)", True, (240, 80, 80)), (360, y))
        y += 46
        rtt = ("round trip: last %.0f ms, mean %.0f ms, max %.0f ms (last %d pings)"
               % (rtts[-1], sum(rtts) / len(rtts), max(rtts), len(rtts))) if rtts else "round trip: -"
        rows = ["Pi: %s:%d" % pi, rtt,
                "speed setting: %d %%   command: left %+d %%  right %+d %%" % (speed, left, right),
                "bridge: " + status, "", "ESP32:"] + list(telemetry)
        for r in rows:
            screen.blit(font.render(r[:78], True, (220, 220, 220)), (14, y))
            y += 24
        screen.blit(font.render("W/A/S/D drive  Up/Down speed  SPACE stop  R release  Esc quit",
                                True, (150, 150, 150)), (14, 430))
        pygame.display.flip()
        clock.tick(60)

    for _ in range(3):  # make sure the stop arrives
        seq += 1
        send("X,%d" % seq)
        time.sleep(0.02)
    pygame.quit()


if __name__ == "__main__":
    main()
