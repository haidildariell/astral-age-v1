#!/usr/bin/env python3
"""Astral Age Sprint - programmatic pilot for an 80s New Age space-magic series.

Renders a 64 second vertical video (720x1280, 24 fps) entirely from code:
nebula skies, chrome geometry, glowing sigils and one hooded traveller who
opens and closes the film. Frames are drawn with numpy + Pillow and piped to
ffmpeg; the synth-pad score is synthesised with numpy and muxed in as AAC.

Everything is original and deterministic (fixed seeds). No stock, no clips,
no borrowed art or music. Run:  python3 make_video.py [out.mp4]
"""
import math
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 720, 1280
FPS = 24
DURATION = 64.0
NFRAMES = int(FPS * DURATION)
SEED = 20261208

# ---------------------------------------------------------------- palette ---
INDIGO = (11, 6, 32)
VIOLET = (42, 16, 82)
MAGENTA = (255, 79, 216)
PINK = (255, 140, 210)
TEAL = (45, 226, 230)
GOLD = (255, 217, 122)
CREAM = (255, 244, 214)
SILHOUETTE = (8, 5, 20)

_rng = np.random.default_rng(SEED)


def lerp(a, b, t):
    return a + (b - a) * t


def clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


def smooth(t):
    return t * t * (3.0 - 2.0 * t)


def ease_inout(t):
    return smooth(clamp(t))


# ------------------------------------------------------------- backgrounds --
def vgrad(stops, w=W, h=H):
    """Vertical gradient from (pos, rgb) stops -> float array h x w x 3."""
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)
    cols = np.zeros((h, 3), dtype=np.float32)
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        m = (ys >= p0) & (ys <= p1)
        t = (ys[m] - p0) / max(p1 - p0, 1e-6)
        for ch in range(3):
            cols[m, ch] = lerp(c0[ch], c1[ch], t)
    cols[ys < stops[0][0]] = stops[0][1]
    cols[ys > stops[-1][0]] = stops[-1][1]
    return np.repeat(cols[:, None, :], w, axis=1) / 255.0


_Y, _X = np.mgrid[0:H, 0:W].astype(np.float32)
_XN, _YN = _X / W, _Y / H


def add_nebula(img, blobs):
    """Add soft gaussian colour clouds. blobs: (cx, cy, rx, ry, rgb, amp)."""
    for cx, cy, rx, ry, rgb, amp in blobs:
        g = np.exp(-((( _XN - cx) / rx) ** 2 + ((_YN - cy) / ry) ** 2))
        for ch in range(3):
            img[:, :, ch] += g * (rgb[ch] / 255.0) * amp
    return img


def add_vignette(img, strength=0.42):
    d = np.sqrt((_XN - 0.5) ** 2 + (_YN - 0.47) ** 2)
    v = 1.0 - strength * np.clip(d - 0.35, 0.0, None) ** 1.5
    return img * v[:, :, None]


class Starfield:
    """One fixed star map for the whole film; only the twinkle moves."""

    def __init__(self, n=430, seed=SEED):
        rng = np.random.default_rng(seed)
        self.x = rng.uniform(0, W, n)
        self.y = rng.uniform(0, H, n) ** 1.25 / H * H  # denser near the top
        self.r = rng.uniform(0.7, 2.1, n)
        self.phase = rng.uniform(0, 2 * math.pi, n)
        self.speed = rng.uniform(0.4, 1.6, n)
        self.tint = rng.choice([0, 1, 2], n, p=[0.62, 0.2, 0.18])

    def draw(self, pil_img, t, glow_layer):
        d = ImageDraw.Draw(pil_img)
        gd = ImageDraw.Draw(glow_layer)
        cols = [(235, 240, 255), (170, 240, 255), (255, 220, 170)]
        for i in range(len(self.x)):
            b = 0.55 + 0.45 * math.sin(t * self.speed[i] + self.phase[i])
            if b < 0.18:
                continue
            c = cols[self.tint[i]]
            cc = tuple(int(v * b) for v in c)
            x, y, r = self.x[i], self.y[i], self.r[i]
            d.ellipse([x - r, y - r, x + r, y + r], fill=cc)
            if r > 1.7:
                gd.ellipse([x - r * 3, y - r * 3, x + r * 3, y + r * 3],
                           fill=tuple(int(v * 0.5 * b) for v in c))


STARS = Starfield()


def new_glow():
    return Image.new("RGB", (W // 2, H // 2), (0, 0, 0))


def apply_glow(base, glow_small, blur=9):
    glow = glow_small.resize((W, H), Image.BILINEAR).filter(
        ImageFilter.GaussianBlur(blur))
    arr = np.asarray(base).astype(np.float32) / 255.0
    g = np.asarray(glow).astype(np.float32) / 255.0
    out = 1.0 - (1.0 - arr) * (1.0 - g)  # screen blend
    return Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8))


def chrome_strip(h=256):
    """Classic 80s chrome: sky bands, bright horizon line, dark under-band."""
    stops = [(0.00, (24, 16, 64)), (0.30, (86, 60, 160)),
             (0.46, (196, 220, 255)), (0.52, (255, 255, 255)),
             (0.56, (30, 24, 70)), (0.66, (38, 120, 150)),
             (0.82, (18, 40, 90)), (1.00, (10, 10, 34))]
    col = np.zeros((h, 3), dtype=np.float32)
    ys = np.linspace(0, 1, h, dtype=np.float32)
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        m = (ys >= p0) & (ys <= p1)
        t = (ys[m] - p0) / max(p1 - p0, 1e-6)
        for ch in range(3):
            col[m, ch] = lerp(c0[ch], c1[ch], t)
    col[ys < stops[0][0]] = stops[0][1]
    col[ys > stops[-1][0]] = stops[-1][1]
    return Image.fromarray(col.astype(np.uint8)[:, None, :].repeat(4, axis=1))


CHROME = chrome_strip()


def chrome_fill(base, mask, y0, y1):
    """Fill an L-mode mask region of base with the chrome gradient strip."""
    strip = CHROME.resize((W, max(2, y1 - y0)))
    base.paste(strip, (0, y0), mask.crop((0, y0, W, y1)))


# ------------------------------------------------------------ characters ----
def _poly(draw, pts, fill=None, outline=None, width=1):
    draw.polygon(pts, fill=fill, outline=outline)
    if outline and width > 1:
        draw.line(pts + [pts[0]], fill=outline, width=width, joint="curve")


def traveller(draw, glow_draw, cx, base_y, s, rim=GOLD, staff_side=1,
              raise_staff=False):
    """The hooded traveller, drawn from behind/side as a dark silhouette.

    (cx, base_y) is the ground point between the feet; s is the height in
    pixels. Same proportions every scene so the character reads as one
    person across the whole pilot.
    """
    def P(dx, dy):
        return (cx + dx * s, base_y + dy * s)

    cloak = [P(-0.34, 0.0), P(-0.27, -0.34), P(-0.185, -0.68),
             P(-0.10, -0.80), P(0.10, -0.80), P(0.185, -0.68),
             P(0.27, -0.34), P(0.34, 0.0)]
    _poly(draw, cloak, fill=SILHOUETTE)
    # hood: a smooth tall dome above the shoulders, no peak
    hx, hy = cx, base_y - 0.865 * s
    hrx, hry = 0.125 * s, 0.155 * s
    draw.ellipse([hx - hrx, hy - hry, hx + hrx, hy + hry], fill=SILHOUETTE)
    # rim light down both edges of the cloak and around the hood
    draw.line([P(-0.34, 0.0), P(-0.27, -0.34), P(-0.185, -0.68),
               P(-0.10, -0.80)], fill=rim, width=max(2, int(0.012 * s)))
    draw.line([P(0.34, 0.0), P(0.27, -0.34), P(0.185, -0.68),
               P(0.10, -0.80)], fill=TEAL, width=max(2, int(0.012 * s)))
    draw.arc([hx - hrx, hy - hry, hx + hrx, hy + hry], start=155, end=25,
             fill=rim, width=max(2, int(0.014 * s)))
    # staff with a glowing crystal, planted or raised
    top = -1.24 if raise_staff else -1.06
    sx = cx + staff_side * 0.40 * s
    draw.line([sx, base_y + 0.02 * s, sx, base_y + top * s], fill=(52, 38, 22),
              width=max(3, int(0.02 * s)))
    cy = base_y + top * s
    r = 0.052 * s
    diamond = [(sx, cy - r * 1.5), (sx + r, cy), (sx, cy + r * 1.5),
               (sx - r, cy)]
    _poly(draw, diamond, fill=TEAL)
    _poly(glow_draw, [(sx * 0.5, (cy - r * 1.5) * 0.5),
                      ((sx + r) * 0.5, cy * 0.5), (sx * 0.5, (cy + r * 1.5) * 0.5),
                      ((sx - r) * 0.5, cy * 0.5)], fill=(30, 120, 120))


def sigil(draw, cx, cy, r, rot, color=GOLD, inner=True):
    """A rotating magic circle: rings, rune ticks, hexagram, inner ring."""
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color,
                 width=max(2, int(r * 0.035)))
    r2 = r * 0.86
    draw.ellipse([cx - r2, cy - r2, cx + r2, cy + r2], outline=color,
                 width=max(1, int(r * 0.016)))
    for i in range(24):  # rune ticks around the band
        a = rot + i * math.pi / 12
        c, s = math.cos(a), math.sin(a)
        rr0, rr1 = r * 0.90, r * (0.97 if i % 2 == 0 else 0.94)
        draw.line([cx + c * rr0, cy + s * rr0, cx + c * rr1, cy + s * rr1],
                  fill=color, width=max(1, int(r * 0.014)))
        if i % 3 == 0:
            px, py = cx + c * r * 0.79, cy + s * r * 0.79
            draw.ellipse([px - 2, py - 2, px + 2, py + 2], fill=color)
    if inner:
        for k in range(2):  # hexagram
            pts = []
            for i in range(3):
                a = rot * (1 if k == 0 else -1) + k * math.pi / 3 \
                    + i * 2 * math.pi / 3 - math.pi / 2
                pts.append((cx + math.cos(a) * r * 0.68,
                            cy + math.sin(a) * r * 0.68))
            _poly(draw, pts, outline=color, width=max(1, int(r * 0.02)))
        r3 = r * 0.30
        draw.ellipse([cx - r3, cy - r3, cx + r3, cy + r3], outline=color,
                     width=max(1, int(r * 0.018)))


def ring_portal(draw, glow_draw, cx, cy, r, t, radiant=False):
    """A great chrome ring standing in the sky, gold-lit, slowly turning."""
    lw = max(4, int(r * 0.075))
    bbox = [cx - r, cy - r, cx + r, cy + r]
    draw.ellipse(bbox, outline=(226, 232, 255), width=lw)
    draw.ellipse(bbox, outline=GOLD, width=max(2, lw // 3))
    for i in range(12):  # gems / rivets of light around the ring
        a = t * 0.05 + i * math.pi / 6
        x, y = cx + math.cos(a) * r, cy + math.sin(a) * r
        gr = r * (0.045 + 0.012 * math.sin(t * 0.8 + i))
        col = TEAL if i % 2 == 0 else MAGENTA
        draw.ellipse([x - gr, y - gr, x + gr, y + gr], fill=col)
    glow_draw.ellipse([bbox[0] / 2, bbox[1] / 2, bbox[2] / 2, bbox[3] / 2],
                      outline=(90, 80, 30), width=lw)
    if radiant:  # mandala rays for the finale
        for i in range(24):
            a = i * math.pi / 12 + t * 0.02
            r0, r1 = r * 1.10, r * (1.34 if i % 2 == 0 else 1.22)
            draw.line([cx + math.cos(a) * r0, cy + math.sin(a) * r0,
                       cx + math.cos(a) * r1, cy + math.sin(a) * r1],
                      fill=GOLD, width=max(2, int(r * 0.02)))


def _shade(base, pts, rgba):
    """Alpha-blend one polygon over base, working only inside its bbox."""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, y0 = max(0, int(min(xs)) - 2), max(0, int(min(ys)) - 2)
    x1, y1 = min(W, int(max(xs)) + 3), min(H, int(max(ys)) + 3)
    if x1 <= x0 or y1 <= y0:
        return
    layer = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
    ImageDraw.Draw(layer).polygon([(x - x0, y - y0) for x, y in pts],
                                  fill=rgba)
    region = base.crop((x0, y0, x1, y1)).convert("RGBA")
    base.paste(Image.alpha_composite(region, layer).convert("RGB"), (x0, y0))


def chrome_tetra(base, cx, cy, s, hue_shift=0):
    """A floating chrome tetrahedron: chrome-gradient body + facet shading."""
    top = (cx, cy - s)
    left = (cx - s * 0.92, cy + s * 0.72)
    right = (cx + s * 0.92, cy + s * 0.72)
    mid = (cx + s * 0.10, cy + s * 0.30)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon([top, left, right], fill=255)
    chrome_fill(base, mask, int(cy - s), int(cy + s * 0.72))
    _shade(base, [top, left, mid], (26, 12, 52, 118))
    _shade(base, [top, mid, right], (255, 240, 255, 30))
    _shade(base, [left, right, mid], (8, 6, 24, 120))
    draw = ImageDraw.Draw(base)
    draw.line([top, left, right, top], fill=(226, 234, 255), width=3)
    draw.line([top, mid], fill=(226, 234, 255), width=2)
    draw.line([left, mid, right], fill=(190, 200, 240), width=2)


# ---------------------------------------------------------------- scenes ----
def sky(stops, blobs, t):
    img = vgrad(stops)
    add_nebula(img, blobs)
    return Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))


def mist(draw, y, h, color=(190, 170, 255), alpha=90):
    layer = Image.new("RGBA", (W, h), color + (0,))
    ld = ImageDraw.Draw(layer)
    for i in range(h):
        a = int(alpha * math.sin(math.pi * i / h) ** 2)
        ld.line([0, i, W, i], fill=color + (a,))
    return layer, y


def paste_mist(base, y, h, **kw):
    layer, _ = mist(None, y, h, **kw)
    base.paste(Image.alpha_composite(base.crop((0, y, W, y + h)).convert("RGBA"),
                                     layer).convert("RGB"), (0, y))


def ground_shadow(draw, cx, base_y, s):
    draw.ellipse([cx - 0.42 * s, base_y - 0.03 * s, cx + 0.42 * s,
                  base_y + 0.035 * s], fill=(4, 2, 10))


DEEP = [(0.0, (8, 4, 24)), (0.45, (26, 10, 54)), (0.75, (48, 18, 84)),
        (1.0, (16, 8, 36))]


def scene1(tl, t):
    img = sky(DEEP, [(0.72, 0.30, 0.42, 0.20, MAGENTA, 0.30),
                     (0.24, 0.22, 0.36, 0.18, TEAL, 0.20),
                     (0.50, 0.78, 0.55, 0.16, GOLD, 0.13)], t)
    glow = new_glow()
    gd = ImageDraw.Draw(glow)
    d = ImageDraw.Draw(img)
    z = 1.0 + 0.05 * (tl / 8.0)
    rcx, rcy, rr = W * 0.5, H * 0.395, 178 * z
    ring_portal(d, gd, rcx, rcy, rr, t)
    sigil(d, rcx, rcy, rr * 0.55, t * 0.05, color=(255, 226, 150))
    paste_mist(img, int(H * 0.66), int(H * 0.16))
    d = ImageDraw.Draw(img)
    # path of light from the traveller to the ring
    d.polygon([(W * 0.44, H * 0.99), (W * 0.56, H * 0.99),
               (W * 0.515, H * 0.70), (W * 0.485, H * 0.70)],
              fill=(104, 80, 28))
    ground_shadow(d, W * 0.5, H * 0.985, 440)
    traveller(d, gd, W * 0.5, H * 0.985, 440, staff_side=1)
    STARS.draw(img, t, glow)
    return add_vignette(np.asarray(apply_glow(img, glow)).astype(np.float32)
                        / 255.0)


def scene2(tl, t):
    stops = [(0.0, (10, 6, 30)), (0.5, (38, 16, 74)), (0.8, (66, 26, 96)),
             (1.0, (20, 10, 44))]
    img = sky(stops, [(0.30, 0.55, 0.60, 0.14, MAGENTA, 0.22),
                      (0.75, 0.40, 0.50, 0.16, (90, 60, 200), 0.25),
                      (0.55, 0.15, 0.40, 0.12, TEAL, 0.16)], t)
    glow = new_glow()
    gd = ImageDraw.Draw(glow)
    d = ImageDraw.Draw(img)
    for cx, cy, s, ph in [(0.27, 0.30, 96, 0.0), (0.70, 0.20, 60, 1.7),
                          (0.56, 0.52, 164, 3.4), (0.16, 0.64, 46, 5.1),
                          (0.86, 0.44, 38, 2.6)]:
        bob = math.sin(t * 0.5 + ph) * 10
        chrome_tetra(img, W * cx, H * cy + bob, s)
        gd.ellipse([(W * cx - 6) / 2, (H * cy + bob - 6) / 2,
                    (W * cx + 6) / 2, (H * cy + bob + 6) / 2],
                   fill=(40, 40, 60))
    d = ImageDraw.Draw(img)
    sigil(d, W * 0.84, H * 0.68, 66, -t * 0.07, color=(150, 240, 240))
    rng = np.random.default_rng(5)
    for i in range(16):
        x, y = rng.uniform(0, W), rng.uniform(H * 0.55, H * 0.95)
        if 0.5 + 0.5 * math.sin(t * 1.8 + i * 2.1) > 0.6:
            d.line([x - 4, y, x + 4, y], fill=(255, 240, 190), width=2)
            d.line([x, y - 4, x, y + 4], fill=(255, 240, 190), width=2)
    paste_mist(img, int(H * 0.82), int(H * 0.13))
    STARS.draw(img, t, glow)
    return add_vignette(np.asarray(apply_glow(img, glow)).astype(np.float32)
                        / 255.0)


def scene3(tl, t):
    img = sky(DEEP, [(0.5, 0.40, 0.5, 0.24, VIOLET, 0.34),
                     (0.5, 0.42, 0.30, 0.14, GOLD, 0.16)], t)
    glow = new_glow()
    gd = ImageDraw.Draw(glow)
    d = ImageDraw.Draw(img)
    cx, cy, r = W * 0.5, H * 0.40, 238
    sigil(d, cx, cy, r, t * 0.06, color=GOLD)
    sigil(gd, cx / 2, cy / 2, r / 2, t * 0.06, color=(80, 64, 16))
    d.ellipse([cx - 26, cy - 26, cx + 26, cy + 26], fill=CREAM)
    gd.ellipse([(cx - 30) / 2, (cy - 30) / 2, (cx + 30) / 2, (cy + 30) / 2],
               fill=(120, 110, 60))
    paste_mist(img, int(H * 0.74), int(H * 0.15))
    d = ImageDraw.Draw(img)
    ground_shadow(d, W * 0.5, H * 0.94, 215)
    traveller(d, gd, W * 0.5, H * 0.94, 215, staff_side=-1, raise_staff=True)
    STARS.draw(img, t, glow)
    return add_vignette(np.asarray(apply_glow(img, glow)).astype(np.float32)
                        / 255.0)


def scene4(tl, t):
    stops = [(0.0, (16, 8, 40)), (0.42, (74, 30, 110)), (0.62, (150, 60, 130)),
             (1.0, (12, 6, 28))]
    img = sky(stops, [(0.5, 0.34, 0.44, 0.2, PINK, 0.30)], t)
    glow = new_glow()
    gd = ImageDraw.Draw(glow)
    d = ImageDraw.Draw(img)
    # great gradient sun
    sx, sy, sr = W * 0.5, H * 0.335, 168
    for i in range(26, 0, -1):
        f = i / 26
        col = tuple(int(lerp(GOLD[c], (200, 60, 140)[c], f ** 1.4))
                    for c in range(3))
        d.ellipse([sx - sr * f, sy - sr * f, sx + sr * f, sy + sr * f],
                  fill=col)
    gd.ellipse([(sx - sr) / 2, (sy - sr) / 2, (sx + sr) / 2, (sy + sr) / 2],
               fill=(70, 40, 30))
    # mirror floor with a pastel grid
    fy = int(H * 0.66)
    d.rectangle([0, fy, W, H], fill=(10, 6, 26))
    for i in range(9):
        y = fy + (H - fy) * (i / 8) ** 1.6
        d.line([0, y, W, y], fill=(58, 40, 96), width=2)
    for i in range(-6, 7):
        d.line([W * 0.5 + i * 26, fy, W * 0.5 + i * 150, H],
               fill=(58, 40, 96), width=2)
    # row of chrome spheres with reflections
    for k, (fx, fr) in enumerate([(0.10, 34), (0.28, 52), (0.5, 74),
                                  (0.72, 52), (0.90, 34)]):
        cx, cy = W * fx, fy - fr - 6 + math.sin(t * 0.6 + k * 1.3) * 4
        mask = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask).ellipse([cx - fr, cy - fr, cx + fr, cy + fr],
                                     fill=255)
        chrome_fill(img, mask, int(cy - fr), int(cy + fr))
        d = ImageDraw.Draw(img)
        d.ellipse([cx - fr, cy - fr, cx + fr, cy + fr],
                  outline=(225, 232, 255), width=2)
        d.ellipse([cx - fr * 0.9, fy + 8, cx + fr * 0.9, fy + 8 + fr * 0.5],
                  outline=(40, 30, 70))
    STARS.draw(img, t * 0.4, glow)
    return add_vignette(np.asarray(apply_glow(img, glow)).astype(np.float32)
                        / 255.0)


def scene5(tl, t):
    stops = [(0.0, (6, 10, 30)), (0.5, (14, 26, 60)), (0.8, (30, 20, 66)),
             (1.0, (10, 6, 26))]
    img = sky(stops, [(0.3, 0.2, 0.5, 0.2, TEAL, 0.14),
                      (0.8, 0.3, 0.4, 0.2, MAGENTA, 0.16)], t)
    # aurora ribbons on their own soft layer
    aur = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ad = ImageDraw.Draw(aur)
    for base_y, amp, col, wd, sp in [(0.16, 26, TEAL, 40, 0.24),
                                     (0.27, 34, MAGENTA, 30, 0.17),
                                     (0.38, 22, (120, 255, 190), 20, 0.3)]:
        pts = [(x, H * base_y + amp * math.sin(x / W * 5.1 + t * sp))
               for x in range(0, W + 16, 16)]
        ad.line(pts, fill=col + (175,), width=wd)
    aur = aur.filter(ImageFilter.GaussianBlur(12))
    img = Image.alpha_composite(img.convert("RGBA"), aur).convert("RGB")
    glow = new_glow()
    gd = ImageDraw.Draw(glow)
    d = ImageDraw.Draw(img)
    # distant pillar silhouettes with a teal rim
    for px, ph in [(0.05, 300), (0.89, 350), (0.70, 210)]:
        x = W * px
        d.rectangle([x, H * 0.80 - ph, x + 34, H * 0.80], fill=(14, 10, 34))
        d.line([x + 34, H * 0.80 - ph, x + 34, H * 0.80], fill=TEAL, width=2)
        d.ellipse([x + 13, H * 0.80 - ph - 10, x + 21, H * 0.80 - ph - 2],
                  fill=GOLD)
    # crystal bridge: a band of shards under the traveller's feet
    by = H * 0.80
    rng = np.random.default_rng(99)
    for i in range(24):
        x = i * (W / 23) + rng.uniform(-4, 4)
        hh = rng.uniform(28, 74)
        col = TEAL if i % 3 else GOLD
        d.polygon([(x, by + 30), (x + 15, by - hh), (x + 30, by + 30)],
                  fill=(16, 30, 44), outline=col)
    d.line([0, by + 27, W, by + 27], fill=(90, 80, 140), width=3)
    bob = math.sin(t * 1.7) * 5
    ground_shadow(d, W * 0.42, by + 24, 300)
    traveller(d, gd, W * 0.42, by + 24 + bob, 300, staff_side=1)
    STARS.draw(img, t, glow)
    return add_vignette(np.asarray(apply_glow(img, glow)).astype(np.float32)
                        / 255.0)


def _petal(draw, bx, by, ang, length, width, fill):
    ca, sa = math.cos(ang), math.sin(ang)
    px, py = -sa, ca  # perpendicular
    pts = []
    for f, wmul in [(0.0, 0.0), (0.35, 1.0), (0.75, 0.72), (1.0, 0.0)]:
        cxp, cyp = bx + ca * length * f, by + sa * length * f
        pts.append((cxp + px * width * wmul, cyp + py * width * wmul))
    for f, wmul in [(0.75, -0.72), (0.35, -1.0), (0.0, 0.0)]:
        cxp, cyp = bx + ca * length * f, by + sa * length * f
        pts.append((cxp + px * width * wmul, cyp + py * width * wmul))
    draw.polygon(pts, fill=fill, outline=(255, 230, 250))
    tip = (bx + ca * length * 0.94, by + sa * length * 0.94)
    vein = tuple(min(255, c + 46) for c in fill)
    draw.line([(bx, by), tip], fill=vein, width=2)


def scene6(tl, t):
    img = sky(DEEP, [(0.5, 0.58, 0.46, 0.26, MAGENTA, 0.26),
                     (0.5, 0.30, 0.4, 0.2, TEAL, 0.15)], t)
    glow = new_glow()
    gd = ImageDraw.Draw(glow)
    d = ImageDraw.Draw(img)
    cx, cy = W * 0.5, H * 0.60
    p = ease_inout(tl / 8.0)  # the bloom opens across the whole shot
    for i in range(12):  # rays behind the bloom
        a = i * math.pi / 6 + 0.13
        r1 = 120 + 260 * p
        d.line([cx, cy, cx + math.cos(a) * r1, cy + math.sin(a) * r1],
               fill=(120, 96, 40), width=3)
    petal_cols = [(236, 150, 220), (196, 120, 230), (150, 110, 235)]
    for ring, (n, length, width, spread) in enumerate(
            [(5, 215, 34, 0.95), (7, 305, 44, 1.25), (9, 385, 52, 1.5)]):
        open_a = spread * (0.25 + 0.75 * p)
        for i in range(n):
            f = i / (n - 1) - 0.5 if n > 1 else 0
            ang = -math.pi / 2 + f * 2 * open_a + math.sin(t * 0.3 + i) * 0.01
            jitter = 0.92 + 0.13 * ((i * 37 + ring * 11) % 10) / 10
            _petal(d, cx, cy, ang, length * (0.8 + 0.2 * p) * jitter, width,
                   petal_cols[ring])
    d.ellipse([cx - 34, cy - 20, cx + 34, cy + 20], fill=GOLD)
    gd.ellipse([(cx - 60) / 2, (cy - 40) / 2, (cx + 60) / 2, (cy + 40) / 2],
               fill=(110, 84, 20))
    rng = np.random.default_rng(7)  # rising motes of light
    for i in range(42):
        ox, oy, sp = rng.uniform(0, W), rng.uniform(0, 1), rng.uniform(14, 40)
        y = H * 0.92 - ((oy * H * 0.6 + t * sp) % (H * 0.62))
        x = ox + math.sin(t * 0.7 + i) * 8
        d.ellipse([x - 2.4, y - 2.4, x + 2.4, y + 2.4], fill=(255, 230, 160))
    paste_mist(img, int(H * 0.86), int(H * 0.12))
    STARS.draw(img, t, glow)
    return add_vignette(np.asarray(apply_glow(img, glow)).astype(np.float32)
                        / 255.0)


def scene7(tl, t):
    stops = [(0.0, (8, 5, 26)), (0.55, (30, 14, 66)), (1.0, (14, 8, 34))]
    img = sky(stops, [(0.5, 0.24, 0.4, 0.2, VIOLET, 0.3),
                      (0.5, 0.8, 0.5, 0.18, TEAL, 0.12)], t)
    glow = new_glow()
    gd = ImageDraw.Draw(glow)
    d = ImageDraw.Draw(img)
    # ring of chrome pillars in a perspective arc
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    base = H * 0.80
    for fx, fw, fh in [(0.03, 44, 300), (0.17, 54, 380), (0.34, 62, 440),
                       (0.66, 62, 440), (0.83, 54, 380), (0.97, 44, 300)]:
        x = W * fx - fw / 2
        md.rectangle([x, base - fh, x + fw, base], fill=255)
        md.ellipse([x, base - fh - fw / 2, x + fw, base - fh + fw / 2],
                   fill=255)
    chrome_fill(img, mask, int(base - 500), int(base))
    d = ImageDraw.Draw(img)
    for fx, fw, fh in [(0.03, 44, 300), (0.17, 54, 380), (0.34, 62, 440),
                       (0.66, 62, 440), (0.83, 54, 380), (0.97, 44, 300)]:
        x = W * fx - fw / 2
        d.line([x, base - fh, x, base], fill=(235, 240, 255), width=2)
        d.ellipse([x + fw / 2 - 4, base - fh - 4, x + fw / 2 + 4,
                   base - fh + 4], fill=GOLD)
    # beam from the raised crystal to the sigil above
    sigil(d, W * 0.5, H * 0.155, 96, t * 0.09, color=(170, 245, 245))
    sigil(gd, W * 0.25, H * 0.0775, 48, t * 0.09, color=(24, 70, 70))
    bx, by = W * 0.5 + 0.40 * 258, H * 0.86 - 1.24 * 258
    d.line([bx, by, W * 0.5, H * 0.155 + 78], fill=(210, 255, 255), width=5)
    gd.line([bx / 2, by / 2, W * 0.25, (H * 0.155 + 78) / 2],
            fill=(40, 110, 110), width=8)
    ground_shadow(d, W * 0.5, H * 0.865, 258)
    traveller(d, gd, W * 0.5, H * 0.865, 258, staff_side=1, raise_staff=True)
    STARS.draw(img, t, glow)
    return add_vignette(np.asarray(apply_glow(img, glow)).astype(np.float32)
                        / 255.0)


def scene8(tl, t):
    stops = [(0.0, (12, 6, 30)), (0.45, (44, 16, 74)), (0.75, (84, 30, 92)),
             (1.0, (26, 10, 40))]
    img = sky(stops, [(0.5, 0.36, 0.5, 0.24, GOLD, 0.20),
                      (0.24, 0.20, 0.38, 0.18, MAGENTA, 0.24),
                      (0.78, 0.26, 0.36, 0.18, TEAL, 0.18)], t)
    glow = new_glow()
    gd = ImageDraw.Draw(glow)
    d = ImageDraw.Draw(img)
    rcx, rcy, rr = W * 0.5, H * 0.375, 172
    ring_portal(d, gd, rcx, rcy, rr, t, radiant=True)
    sigil(d, rcx, rcy, rr * 0.60, -t * 0.04, color=(255, 230, 160))
    d.ellipse([rcx - 20, rcy - 20, rcx + 20, rcy + 20], fill=CREAM)
    paste_mist(img, int(H * 0.64), int(H * 0.16))
    d = ImageDraw.Draw(img)
    d.polygon([(W * 0.43, H * 0.99), (W * 0.57, H * 0.99),
               (W * 0.52, H * 0.68), (W * 0.48, H * 0.68)], fill=(74, 54, 18))
    ground_shadow(d, W * 0.5, H * 0.985, 478)
    traveller(d, gd, W * 0.5, H * 0.985, 478, staff_side=1)
    rng = np.random.default_rng(31)  # celebratory sparkles
    for i in range(30):
        x, y = rng.uniform(0, W), rng.uniform(0, H * 0.7)
        tw = 0.5 + 0.5 * math.sin(t * 2 + i * 1.7)
        if tw > 0.55:
            r = 3 + 3 * tw
            d.line([x - r, y, x + r, y], fill=(255, 240, 190), width=2)
            d.line([x, y - r, x, y + r], fill=(255, 240, 190), width=2)
    STARS.draw(img, t, glow)
    return add_vignette(np.asarray(apply_glow(img, glow)).astype(np.float32)
                        / 255.0)


SCENES = [scene1, scene2, scene3, scene4, scene5, scene6, scene7, scene8]


# ----------------------------------------------------------------- audio ----
SR = 44100


def _pad_chord(freqs, dur, attack=1.6):
    n = int(SR * dur)
    t = np.linspace(0, dur, n, dtype=np.float32)
    env = np.minimum(t / attack, 1.0) * np.minimum((dur - t) / attack, 1.0)
    env = np.clip(env, 0, 1) ** 1.5
    out = np.zeros(n, dtype=np.float32)
    for f in freqs:
        for det in (0.9985, 1.0015):
            ph = 2 * np.pi * f * det * t
            out += np.sin(ph) + 0.32 * np.sin(2 * ph) + 0.10 * np.sin(3 * ph)
    return out * env / (len(freqs) * 2.6)


def synth_audio(path):
    """New Age synth pads + pentatonic sparkle, all synthesised, seeded."""
    n = int(SR * DURATION)
    mix = np.zeros((n, 2), dtype=np.float32)
    chords = [  # one chord per scene: D, Bm, G, A, D, Bm, G, D
        [146.83, 220.00, 329.63, 369.99], [123.47, 185.00, 277.18, 293.66],
        [98.00, 196.00, 293.66, 440.00], [110.00, 164.81, 246.94, 277.18],
        [146.83, 220.00, 329.63, 369.99], [123.47, 185.00, 277.18, 293.66],
        [98.00, 196.00, 293.66, 440.00], [146.83, 220.00, 329.63, 369.99],
    ]
    roots = [73.42, 61.74, 49.00, 55.00, 73.42, 61.74, 49.00, 73.42]
    block = int(SR * 8)
    for i, (ch, root) in enumerate(zip(chords, roots)):
        seg = _pad_chord(ch, 9.6)  # longer than the block: overlaps crossfade
        start = i * block
        end = min(n, start + len(seg))
        mix[start:end, 0] += seg[:end - start] * 0.50
        mix[start:end, 1] += seg[:end - start] * 0.46
        tt = np.linspace(0, 9.6, len(seg), dtype=np.float32)
        sub = np.sin(2 * np.pi * root * tt) * np.clip(
            np.minimum(tt / 2, 1) * np.minimum((9.6 - tt) / 2, 1), 0, 1)
        mix[start:end, 0] += sub[:end - start] * 0.16
        mix[start:end, 1] += sub[:end - start] * 0.16
    # pentatonic sparkle arpeggio on a seeded random walk
    rng = np.random.default_rng(1234)
    scale = [587.33, 659.25, 739.99, 880.00, 987.77, 1174.66]
    idx, step = 2, int(SR * 0.5)
    plen = int(SR * 0.9)
    pt = np.linspace(0, 0.9, plen, dtype=np.float32)
    for s0 in range(0, n - plen, step):
        idx = int(np.clip(idx + rng.integers(-2, 3), 0, len(scale) - 1))
        if rng.random() < 0.18:
            continue
        f = scale[idx]
        tone = (np.sin(2 * np.pi * f * pt)
                + 0.25 * np.sin(4 * np.pi * f * pt)) * np.exp(-pt * 5.5)
        mix[s0:s0 + plen, 0] += tone * 0.10
        mix[s0:s0 + plen, 1] += tone * 0.085
        e0 = s0 + int(SR * 0.375)  # one soft echo
        if e0 + plen < n:
            mix[e0:e0 + plen, 0] += tone * 0.045
            mix[e0:e0 + plen, 1] += tone * 0.055
    fade = int(SR * 2)
    mix[:fade] *= np.linspace(0, 1, fade, dtype=np.float32)[:, None]
    mix[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)[:, None]
    mix = np.tanh(mix * 1.1)
    peak = np.max(np.abs(mix))
    if peak > 0:
        mix *= 0.85 / peak
    import wave
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes((mix * 32767).astype(np.int16).tobytes())


# ---------------------------------------------------------------- render ----
def frame_array(idx):
    t = idx / FPS
    scene = min(7, int(t // 8))
    arr = SCENES[scene](t - scene * 8, t)
    if t < 0.7:
        arr = arr * (t / 0.7)
    if t > DURATION - 1.2:
        arr = arr * max(0.0, (DURATION - t) / 1.2)
    return (np.clip(arr, 0, 1) * 255).astype(np.uint8)


def render_stills(outdir):
    import os
    os.makedirs(outdir, exist_ok=True)
    for i in range(8):
        idx = int((i + 0.5) * DURATION / 8 * FPS)
        Image.fromarray(frame_array(idx)).save(
            os.path.join(outdir, f"still-{i}.png"))
        print(f"still {i} done", flush=True)


def render_video(out_path):
    import os
    tmp_v = out_path + ".video.mp4"
    tmp_a = out_path + ".audio.wav"
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt",
           "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
           "-preset", "medium", tmp_v]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for idx in range(NFRAMES):
        proc.stdin.write(frame_array(idx).tobytes())
        if idx % 240 == 0:
            print(f"frame {idx}/{NFRAMES}", flush=True)
    proc.stdin.close()
    proc.wait()
    synth_audio(tmp_a)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp_v, "-i", tmp_a,
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                    "-shortest", out_path], check=True)
    os.remove(tmp_v)
    os.remove(tmp_a)
    print("wrote", out_path)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--stills":
        render_stills(sys.argv[2] if len(sys.argv) > 2 else "/tmp/astral_stills")
    else:
        render_video(sys.argv[1] if len(sys.argv) > 1 else "video.mp4")
