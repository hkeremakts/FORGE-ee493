"""Generate the lab textures (deterministic, no downloads): worlds/textures/*.png. Run by build_worlds.py."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parents[1] / 'worlds' / 'textures'
INK, RED, AMBER, TEAL, PAPER = (28, 38, 52), (190, 48, 42), (222, 160, 52), (38, 122, 128), (240, 238, 230)


def noise(rng, size, blur):
    raw = Image.fromarray((rng.random((size, size)) * 255).astype('uint8'))
    big = Image.new('L', (3 * size, 3 * size))             # wrap before the blur, so the tile has no seam
    for i in range(3):
        for j in range(3):
            big.paste(raw, (i * size, j * size))
    a = np.asarray(big.filter(ImageFilter.GaussianBlur(blur)).crop((size, size, 2 * size, 2 * size)), float)
    return (a - a.mean()) / (a.std() + 1e-9)


def save(array, name):
    Image.fromarray(np.clip(array, 0, 255).astype('uint8')).save(OUT / name, optimize=True)


def font(size, bold=True):
    for name in ('arialbd.ttf' if bold else 'arial.ttf', 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def centred(draw, box, text, size, fill):
    f = font(size)
    l, t, r, b = draw.textbbox((0, 0), text, font=f)
    draw.text(((box[0] + box[2] - r - l) / 2, (box[1] + box[3] - b - t) / 2), text, font=f, fill=fill)


def floor(rng):
    """Four different 0.6 m vinyl tiles (1.2 m repeat): mottling, speckle, thin joints."""
    n = 1024
    base = np.full((n, n), 152.0) + 5 * noise(rng, n, 40) + 3 * noise(rng, n, 6)
    base += np.kron(np.array([[3, -4], [-2, 4]]), np.ones((n // 2, n // 2)))
    rgb = np.stack([base * 1.00, base * 1.005, base * 0.99], -1)
    for shade, count, radius in ((95, 1500, 1.3), (205, 1300, 1.2), (70, 160, 2.4)):
        mask = Image.new('L', (n, n))
        d = ImageDraw.Draw(mask)
        for x, y, k in zip(rng.integers(4, n - 4, count), rng.integers(4, n - 4, count), rng.random(count)):
            r = radius * (0.6 + 0.9 * k)
            d.ellipse((x - r, y - r, x + r, y + r), fill=150)
        a = np.asarray(mask, float)[..., None] / 255
        rgb = rgb * (1 - a) + shade * a
    for k in (0, n // 2):
        rgb[k:k + 3, :] *= 0.72
        rgb[:, k:k + 3] *= 0.72
    save(rgb, 'floor.png')


def wall(rng):
    n = 512
    grain = 1.6 * noise(rng, n, 2) + 2.0 * noise(rng, n, 30)
    save(np.stack([c + grain for c in (222, 223, 219)], -1), 'wall.png')


def ceiling(rng):
    n = 512
    a = np.stack([c + 2 * noise(rng, n, 2) for c in (206, 208, 208)], -1)
    a[:4], a[:, :4], a[254:258], a[:, 254:258] = 150, 150, 150, 150
    a[276:494, 20:238] = 250                                  # one light panel in four tiles
    save(a, 'ceiling.png')


def wood(rng):
    n = 512
    y = np.linspace(0, 1, n)[:, None]
    grain = np.sin(60 * y + 1.2 * noise(rng, n, 50)) * 7 + noise(rng, n, 1.2) * 3
    save(np.stack([c + grain * k for c, k in ((186, 1), (150, .9), (108, .7))], -1), 'wood.png')


def carton(rng):
    n = 512
    g = 4 * noise(rng, n, 3) + 3 * np.sin(np.arange(n) * 0.9)[None, :]
    im = Image.fromarray(np.clip(np.stack([c + g for c in (178, 138, 92)], -1), 0, 255).astype('uint8'))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 226, n, 286), fill=(205, 178, 132))
    d.rectangle((40, 330, 220, 470), fill=PAPER)
    for k, x in enumerate(range(54, 206, 8)):
        d.rectangle((x, 345, x + 2 + (k * 7) % 5, 415), fill=INK)
    centred(d, (40, 418, 220, 468), 'FORGE 493', 26, INK)
    d.polygon([(370, 340), (410, 390), (385, 390), (385, 460), (355, 460), (355, 390), (330, 390)], fill=(90, 62, 38))
    im.save(OUT / 'carton.png', optimize=True)


def hazard():
    im = Image.new('RGB', (512, 128), AMBER)
    d = ImageDraw.Draw(im)
    for x in range(-128, 640, 128):
        d.polygon([(x, 128), (x + 64, 128), (x + 192, 0), (x + 128, 0)], fill=(25, 25, 25))
    im.save(OUT / 'hazard.png', optimize=True)


def posters(rng):
    """Six different posters: distinct corners and blobs for later visual work, no logos of real organisations."""
    titles = ('ROBOTICS LAB', 'LOCALIZATION', 'SAFETY FIRST', 'UWB RANGING', 'KINEMATICS', 'TEST AREA')
    colours = (TEAL, RED, AMBER, (58, 74, 128), (74, 116, 66), (120, 66, 110))
    for i, (title, c) in enumerate(zip(titles, colours)):
        im = Image.new('RGB', (512, 720), PAPER)
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 512, 118), fill=c)
        centred(d, (0, 0, 512, 118), title, 50, PAPER)
        if i == 0:
            for k in range(7):
                for m in range(7):
                    if (k * 3 + m * 5 + k * m) % 4 < 2:
                        d.rectangle((60 + k * 56, 160 + m * 56, 112 + k * 56, 212 + m * 56), fill=INK if k % 2 else c)
        elif i in (1, 3):
            pts = [(110, 200), (400, 230), (380, 540), (130, 510)]
            for k, p in enumerate(pts):
                for r in (150, 100, 50):
                    d.ellipse((p[0] - r, p[1] - r, p[0] + r, p[1] + r), outline=c if i == 1 else INK, width=4)
                d.rectangle((p[0] - 14, p[1] - 14, p[0] + 14, p[1] + 14), fill=INK)
            d.ellipse((236, 356, 276, 396), fill=RED)
        elif i == 2:
            d.polygon([(256, 170), (450, 500), (62, 500)], fill=c)
            d.polygon([(256, 225), (405, 475), (107, 475)], fill=PAPER)
            centred(d, (156, 270, 356, 500), '!', 190, INK)
        else:
            last = None
            for k in range(26):
                x, y = 50 + k * 16.5, 360 + 130 * np.sin(k * 0.33 + i) * np.cos(k * 0.11)
                if last:
                    d.line((*last, x, y), fill=c, width=9)
                last = (x, y)
            for x in range(50, 480, 60):
                d.line((x, 180, x, 540), fill=(200, 198, 190), width=2)
        for k in range(5):
            w = 200 + int(rng.integers(0, 210))
            d.rectangle((50, 580 + k * 24, 50 + w, 590 + k * 24), fill=(120, 124, 130))
        im.resize((512, 1024), Image.LANCZOS).save(OUT / f'poster_{i + 1}.png', optimize=True)   # power of two for Webots


def labels():
    for k in range(1, 5):
        im = Image.new('RGB', (256, 160), INK)
        d = ImageDraw.Draw(im)
        d.rectangle((6, 6, 249, 153), outline=PAPER, width=5)
        centred(d, (0, 0, 256, 160), f'A{k}', 110, PAPER)
        im.resize((256, 128), Image.LANCZOS).save(OUT / f'label_a{k}.png', optimize=True)
    for k in range(1, 7):
        im = Image.new('RGB', (256, 256), (30, 92, 168))
        d = ImageDraw.Draw(im)
        d.ellipse((14, 14, 242, 242), outline=PAPER, width=10)
        centred(d, (0, 0, 256, 256), str(k), 150, PAPER)
        im.save(OUT / f'waypoint_{k}.png', optimize=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(493)
    floor(rng), wall(rng), ceiling(rng), wood(rng), carton(rng), hazard(), posters(rng), labels()


if __name__ == '__main__':
    main()
