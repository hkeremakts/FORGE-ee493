#!/usr/bin/env python3
"""Millisecond clock for measuring camera delay ("glass-to-glass" latency). Runs on the laptop.

1. Run this clock on the laptop and point the Pi camera at the laptop screen.
2. Open the video (ffplay or demo.py) next to the clock on the same screen.
3. Take a screenshot (Win+Shift+S). The screenshot shows two times: the live clock and the clock as seen
   through the camera. Live minus filmed = total delay (camera + encoding + network + decoding + display).
4. Repeat 5 times and write down every value.

Resolution: one screen refresh (about 17 ms at 60 Hz).
Needs pygame: pip install pygame   (or: pip install pygame-ce)
"""
import time

import pygame


def main():
    pygame.init()
    font = pygame.font.SysFont("consolas", 84, bold=True)
    small = pygame.font.SysFont("consolas", 18)
    w, h = font.size("00:00:00.000")
    screen = pygame.display.set_mode((w + 40, h + 90))  # window sized to fit the text on any font
    pygame.display.set_caption("RAPTOR ms clock")
    frames = 0
    running = True
    while running:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
                running = False
        t = time.time()
        text = time.strftime("%H:%M:%S", time.localtime(t)) + ".%03d" % int((t % 1) * 1000)
        screen.fill((255, 255, 255))
        screen.blit(font.render(text, True, (0, 0, 0)), (20, 20))
        frames += 1
        screen.blit(small.render("frame %d   Esc quits" % frames, True, (90, 90, 90)), (20, h + 50))
        pygame.display.flip()
    pygame.quit()


if __name__ == "__main__":
    main()
