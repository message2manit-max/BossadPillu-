#!/usr/bin/env python3
"""Pixel-art intro video: "November : Blessed by Foundation".

Renders november_intro.mp4 (1920x1080, 30 fps, ~21 s) next to this script.
Everything (art, font, sound effects) is generated here; only numpy, Pillow
and ffmpeg are needed.

    python3 make_intro.py
"""
import math
import os
import random
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw

W, H, S, FPS, SR = 320, 180, 6, 30, 44100  # 320x180 canvas, scaled x6 -> 1080p
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "november_intro.mp4")

# --------------------------------------------------------------------------
# Pixel helpers
# --------------------------------------------------------------------------
BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16 + 1 / 32
BAY = np.tile(BAYER, (H // 4 + 1, W // 4 + 1))[:H, :W]
YY, XX = np.mgrid[0:H, 0:W]


def gradient(a, colors, y0, y1, sharp=3.0):
    """Ordered-dither vertical gradient into rows y0..y1 of float array a."""
    cols = np.array(colors, np.float32)
    n = len(cols)
    for y in range(y0, y1):
        p = (y - y0) / max(1, y1 - y0 - 1) * (n - 1)
        i = min(int(p), n - 2)
        f = np.clip((p - i - 0.5) * sharp + 0.5, 0, 1)
        a[y] = np.where((f > BAY[y])[:, None], cols[i + 1], cols[i])


def glow(a, cx, cy, r, color, strength=1.0, mix=0.35):
    """Dithered radial glow (stays pixel-crisp)."""
    y0, y1 = max(0, int(cy - r)), min(H, int(cy + r) + 1)
    x0, x1 = max(0, int(cx - r)), min(W, int(cx + r) + 1)
    if y0 >= y1 or x0 >= x1 or strength <= 0:
        return
    d = np.sqrt((XX[y0:y1, x0:x1] - cx) ** 2 + (YY[y0:y1, x0:x1] - cy) ** 2) / r
    m = strength * (1 - d) > BAY[y0:y1, x0:x1]
    sub = a[y0:y1, x0:x1]
    sub[m] = sub[m] * (1 - mix) + np.array(color, np.float32) * mix


def to_img(a):
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def mosaic(a, b):
    if b <= 1:
        return a
    p = np.pad(a, ((0, (-H) % b), (0, (-W) % b), (0, 0)), mode="edge")
    hh, ww = p.shape[0] // b, p.shape[1] // b
    m = p.reshape(hh, b, ww, b, 3).mean(axis=(1, 3))
    return np.repeat(np.repeat(m, b, 0), b, 1)[:H, :W]


def mix(c1, c2, f):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * f) for i in range(3))


def rect(d, x, y, w, h, c):
    d.rectangle([x, y, x + w - 1, y + h - 1], fill=c)


# --------------------------------------------------------------------------
# 5x7 pixel font
# --------------------------------------------------------------------------
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".####"],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "J": ["..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "Q": [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."],
    "X": ["#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    "3": ["####.", "....#", "....#", ".###.", "....#", "....#", "####."],
    ":": [".....", "..#..", "..#..", ".....", "..#..", "..#..", "....."],
    "'": ["..#..", "..#..", ".#...", ".....", ".....", ".....", "....."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    ".": [".....", ".....", ".....", ".....", ".....", ".....", "..#.."],
    " ": ["....."] * 7,
}


def text_w(s, sc):
    return (len(s) * 6 - 1) * sc


def draw_text(d, s, x, y, sc, color, shadow=(10, 10, 30), sweep=None):
    """sweep=(pos, color): a diagonal shine band at canvas x=pos."""
    for pass_ in (0, 1):
        if pass_ == 0 and shadow is None:
            continue
        for i, ch in enumerate(s):
            g = FONT.get(ch.upper())
            if not g:
                continue
            for ry, row in enumerate(g):
                for rx, c in enumerate(row):
                    if c != "#":
                        continue
                    X, Y = x + (i * 6 + rx) * sc, y + ry * sc
                    if pass_ == 0:
                        rect(d, X + 1, Y + 1, sc, sc, shadow)
                    else:
                        col = color
                        if sweep and 0 <= (X + (Y - y) * 0.6) - sweep[0] < 7:
                            col = sweep[1]
                        rect(d, X, Y, sc, sc, col)


CREAM = (255, 248, 228)


def dialog(d, text, t, start=0.5, cps=0.045, appear=0.4):
    """RPG-style dialog box at the bottom, typing `text` from t=start."""
    if t < appear:
        return
    tw = text_w(text, 2)
    bw, bh = max(168, tw + 30), 26
    x0, y0 = (W - bw) // 2, 148
    x1, y1 = x0 + bw - 1, y0 + bh - 1
    for inset, col in ((0, (16, 14, 36)), (1, CREAM), (3, (24, 30, 74))):
        a, b, c, e = x0 + inset, y0 + inset, x1 - inset, y1 - inset
        d.rectangle([a + 1, b, c - 1, e], fill=col)
        d.rectangle([a, b + 1, c, e - 1], fill=col)
    n = 0 if t < start else min(len(text), int((t - start) / cps) + 1)
    draw_text(d, text[:n], (W - tw) // 2, y0 + 6, 2, CREAM, shadow=(8, 8, 24))
    if n == len(text) and int(t * 3) % 2 == 0:  # blinking "next" arrow
        ax, ay = x1 - 9, y1 - 6
        d.line([(ax - 2, ay), (ax + 2, ay)], fill=(255, 210, 90))
        d.line([(ax - 1, ay + 1), (ax + 1, ay + 1)], fill=(255, 210, 90))
        d.point((ax, ay + 2), fill=(255, 210, 90))


def caption_beeps(text, start, cps=0.045):
    return [start + i * cps for i, ch in enumerate(text) if ch != " "]


def make_stars(n, ymax, seed):
    r = random.Random(seed)
    return [(r.randrange(W), r.randrange(ymax), r.uniform(0, 6.28), r.random() < 0.2) for _ in range(n)]


def draw_stars(d, stars, t, base=(225, 225, 255)):
    for x, y, ph, big in stars:
        b = 0.5 + 0.5 * math.sin(t * 4 + ph)
        if b < 0.15:
            continue
        c = tuple(int(v * (0.4 + 0.6 * b)) for v in base)
        d.point((x, y), fill=c)
        if big and b > 0.7:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                d.point((x + dx, y + dy), fill=tuple(int(v * 0.55) for v in c))


def sparkle(d, x, y, s, col=(255, 220, 120)):
    if s <= 0:
        return
    d.point((x, y), fill=(255, 255, 255))
    for k in range(1, s + 1):
        c = col if k == s else (255, 252, 230)
        for dx, dy in ((k, 0), (-k, 0), (0, k), (0, -k)):
            d.point((x + dx, y + dy), fill=c)


def flame(d, x, yb, h, sway=0):
    rect(d, x - 1, yb, 3, 1, (255, 120, 20))
    rect(d, x - 1, yb - 1, 3, 1, (255, 170, 40))
    d.point((x, yb - 1), fill=(255, 235, 140))
    for k in range(2, h):
        d.point((x + (sway if k >= h - 1 else 0), yb - k), fill=(255, 210, 80) if k < h - 1 else (255, 246, 205))


def diya(d, x, y, t, ph=0.0):
    """Clay lamp; (x, y) = centre of rim."""
    D, C, L = (115, 45, 22), (195, 92, 38), (232, 140, 62)
    rect(d, x - 5, y, 11, 1, L)
    rect(d, x - 5, y + 1, 11, 1, C)
    rect(d, x - 4, y + 2, 9, 1, C)
    rect(d, x - 3, y + 3, 7, 1, D)
    d.point((x - 3, y + 1), fill=L)
    d.point((x + 4, y), fill=(255, 210, 90))  # wick
    h = 3 + int(1.5 + 1.5 * math.sin(t * 13 + ph)) % 3
    flame(d, x + 4, y - 1, h, 1 if math.sin(t * 9 + ph) > 0.3 else 0)


def small_diya(d, x, y, t, ph=0.0):
    rect(d, x - 3, y, 7, 1, (232, 140, 62))
    rect(d, x - 2, y + 1, 5, 1, (180, 80, 35))
    h = 3 + int(1 + math.sin(t * 12 + ph)) % 2
    flame(d, x, y - 1, h)


def confetti(d, t, seed, n=40, ymax=146):
    r = random.Random(seed)
    cols = [(255, 90, 120), (255, 210, 60), (80, 200, 255), (120, 230, 120), (200, 120, 255), (255, 150, 60)]
    for _ in range(n):
        x0, y0, sp, ph = r.uniform(0, W), r.uniform(-20, ymax), r.uniform(16, 30), r.uniform(0, 6.28)
        c = r.choice(cols)
        y = (y0 + sp * t) % (ymax + 20) - 10
        x = x0 + 4 * math.sin(t * 3 + ph)
        if int(t * 8 + ph) % 2:
            rect(d, int(x), int(y), 2, 1, c)
        else:
            rect(d, int(x), int(y), 1, 2, c)


# --------------------------------------------------------------------------
# Scene 0: boot / loading screen
# --------------------------------------------------------------------------
BOOT_TXT = "LOADING NOVEMBER..."
BAR_COLS = [(240, 80, 120), (250, 120, 90), (255, 170, 60), (255, 210, 70), (200, 220, 80),
            (110, 210, 120), (70, 200, 190), (80, 160, 240), (140, 120, 240), (200, 110, 230)]
BG_BOOT = np.zeros((H, W, 3), np.float32)
gradient(BG_BOOT, [(6, 6, 18), (14, 12, 34)], 0, H)
STARS_BOOT = make_stars(40, H, 3)


def scene_boot(t):
    img = to_img(BG_BOOT)
    d = ImageDraw.Draw(img)
    draw_stars(d, STARS_BOOT, t, (120, 120, 170))
    n = 0 if t < 0.12 else min(len(BOOT_TXT), int((t - 0.12) / 0.04) + 1)
    draw_text(d, BOOT_TXT[:n], (W - text_w(BOOT_TXT, 2)) // 2, 68, 2, CREAM)
    d.rectangle([99, 96, 221, 110], outline=CREAM)
    for i in range(10):
        if t >= 0.95 + i * 0.055:
            rect(d, 101 + i * 12, 98, 11, 11, BAR_COLS[i])
            rect(d, 101 + i * 12, 98, 11, 2, mix(BAR_COLS[i], (255, 255, 255), 0.45))
    if t >= 1.5:
        draw_text(d, "READY!", (W - text_w("READY!", 1)) // 2, 118, 1, (255, 215, 90))
    return img


# --------------------------------------------------------------------------
# Scene 1: Diwali week
# --------------------------------------------------------------------------
BG_DIWALI = np.zeros((H, W, 3), np.float32)
gradient(BG_DIWALI, [(12, 8, 36), (26, 16, 64), (50, 26, 92), (84, 40, 108)], 0, 113)
BG_DIWALI[113:124] = (130, 45, 45)
BG_DIWALI[113:115] = (178, 82, 60)
BG_DIWALI[119] = (98, 30, 34)
for x in range(0, W, 8):
    BG_DIWALI[115:119, x] = (98, 30, 34)
    BG_DIWALI[120:124, (x + 4) % W] = (98, 30, 34)
gradient(BG_DIWALI, [(72, 46, 62), (44, 30, 46)], 124, H)
STARS_D = make_stars(55, 85, 11)
DIYA_X = [20, 67, 113, 160, 207, 253, 300]

_r = random.Random(5)
HOUSES = []
x = -6
while x < W:
    w, h = _r.randint(18, 34), _r.randint(10, 27)
    col = _r.choice([(34, 22, 58), (42, 27, 70), (28, 18, 50)])
    wins = [(wx, wy, _r.choice([(190, 140, 80), (170, 120, 70), (210, 165, 100)]))
            for wy in range(113 - h + 4, 106, 5) for wx in range(x + 3, x + w - 3, 5) if _r.random() < 0.4]
    HOUSES.append((x, w, h, col, wins, _r.random() < 0.5))
    x += w + _r.randint(-3, 2)


class Burst:
    def __init__(self, t0, x, y, main, light, seed):
        r = random.Random(seed)
        self.t0, self.x, self.y, self.main, self.light = t0, x, y, main, light
        n = 30
        self.parts = [(2 * math.pi * i / n + r.uniform(-0.1, 0.1), r.uniform(58, 72)) for i in range(n)]
        self.seed = seed

    def pos(self, a, v, dt):
        disp = v * (1 - math.exp(-1.8 * dt)) / 1.8
        return self.x + math.cos(a) * disp, self.y + math.sin(a) * disp + 9 * dt * dt

    def draw(self, d, t):
        dt = t - self.t0
        if -0.45 <= dt < 0:  # rocket going up
            p = (dt + 0.45) / 0.45
            y = 112 - (112 - self.y) * (1 - (1 - p) ** 2)
            x = self.x + math.sin(p * 9) * 0.8
            for k in range(5):
                d.point((int(x), int(y + k * 2)), fill=mix((255, 230, 180), (120, 60, 40), k / 5))
            return
        if not 0 <= dt < 1.25:
            return
        fade = max(0, (dt - 0.7) / 0.55)
        for i, (a, v) in enumerate(self.parts):
            if dt > 0.85 and (i * 7 + int(t * 30) + self.seed) % 3 == 0:
                continue
            for back, f in ((0.12, 0.55), (0.06, 0.3), (0.0, 0.0)):
                if dt - back < 0:
                    continue
                x, y = self.pos(a, v, dt - back)
                base = self.light if dt < 0.35 else self.main
                c = mix(mix(base, (40, 24, 70), f), (40, 24, 70), fade)
                d.point((int(x), int(y)), fill=c)


BURSTS = [Burst(0.55, 72, 46, (255, 190, 60), (255, 245, 190), 1),
          Burst(1.05, 252, 42, (255, 90, 160), (255, 210, 235), 2),
          Burst(1.50, 158, 52, (90, 220, 255), (220, 250, 255), 3),
          Burst(1.95, 110, 34, (140, 255, 120), (230, 255, 210), 4)]


def rangoli(d, cx, cy, t):
    for rx, ry, c in ((44, 10, (220, 50, 110)), (38, 8, (250, 190, 40)), (30, 6, (40, 170, 200)),
                      (21, 4, (90, 190, 80)), (12, 2, (250, 120, 40))):
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=c)
    for k in range(16):
        a = k * math.pi / 8
        d.point((int(cx + 41 * math.cos(a)), int(cy + 9 * math.sin(a))), fill=(255, 255, 255))
        if k % 2 == 0:
            d.point((int(cx + 26 * math.cos(a)), int(cy + 5 * math.sin(a))), fill=(255, 230, 90))


def scene_diwali(t):
    a = BG_DIWALI.copy()
    for x in DIYA_X:
        glow(a, x + 4, 104, 15, (255, 170, 70), 1.0, 0.45)
    glow(a, 164, 128, 13, (255, 160, 60), 0.9, 0.3)
    for b in BURSTS:
        dt = t - b.t0
        if 0 <= dt < 0.3:
            glow(a, b.x, b.y, 34, b.light, 1 - dt / 0.3, 0.3)
    img = to_img(a)
    d = ImageDraw.Draw(img)
    draw_stars(d, STARS_D, t)
    for b in BURSTS:
        b.draw(d, t)
    for i, (x, w, h, col, wins, lights) in enumerate(HOUSES):
        d.rectangle([x, 113 - h, x + w - 1, 112], fill=col)
        for wx, wy, wc in wins:
            rect(d, wx, wy, 2, 2, wc)
        if lights:
            for k, lx in enumerate(range(x + 1, x + w - 1, 3)):
                on = (k + int(t * 6) + i) % 3
                d.point((lx, 113 - h), fill=[(255, 80, 80), (255, 220, 80), (90, 220, 255)][on])
    # marigold toran across the top
    for x in range(0, W):
        y = int(3 + 12 * (1 - ((x - 160) / 160) ** 2))
        c = (250, 140, 20) if (x // 2) % 2 else (255, 205, 40)
        rect(d, x, y, 1, 2, c)
    for hx in range(16, W, 32):
        hy = int(3 + 12 * (1 - ((hx - 160) / 160) ** 2)) + 2
        for k in range(0, 8, 2):
            rect(d, hx, hy + k, 2, 2, (250, 140, 20) if k % 4 else (255, 205, 40))
        rect(d, hx - 1, hy + 8, 4, 2, (60, 160, 70))  # mango leaf
    for i, x in enumerate(DIYA_X):
        diya(d, x, 109, t, i * 1.7)
    rangoli(d, 160, 136, t)
    diya(d, 160, 132, t, 9)
    dialog(d, "DIWALI WEEK", t)
    return img


# --------------------------------------------------------------------------
# Scene 2: Children's Day
# --------------------------------------------------------------------------
BG_KIDS = np.zeros((H, W, 3), np.float32)
gradient(BG_KIDS, [(80, 150, 235), (110, 180, 245), (150, 210, 250), (195, 232, 252)], 0, 120)
for x in range(W):
    yb = int(98 + 6 * math.sin(x * 0.03 + 1) + 3 * math.sin(x * 0.07))
    BG_KIDS[yb:, x] = (120, 196, 105)
    BG_KIDS[yb, x] = (160, 220, 130)
    yf = int(116 + 5 * math.sin(x * 0.025 + 3))
    BG_KIDS[yf:, x] = (72, 160, 82)
    BG_KIDS[yf, x] = (110, 190, 100)
gradient(BG_KIDS, [(72, 160, 82), (56, 136, 66)], 130, H)
_r = random.Random(8)
for _ in range(70):
    fx, fy = _r.randrange(W), _r.randrange(122, 146)
    BG_KIDS[fy, fx] = _r.choice([(255, 255, 255), (255, 220, 60), (255, 120, 160)])
BALLOONS = [(40, 120, 22, (235, 60, 70), 0.0), (78, 150, 26, (255, 200, 50), 1.0),
            (118, 95, 18, (70, 140, 240), 2.1), (205, 135, 24, (120, 210, 90), 0.7),
            (238, 100, 20, (240, 110, 200), 1.6), (272, 155, 28, (255, 140, 50), 2.6),
            (300, 80, 16, (160, 110, 240), 3.3)]


def balloon(d, x, y, col, t, ph):
    for k in range(14):
        d.point((int(x + math.sin(t * 3 + ph + k * 0.5) * 1.2), y + 7 + k), fill=(245, 245, 250))
    dark = mix(col, (0, 0, 0), 0.4)
    d.ellipse([x - 5, y - 6, x + 5, y + 6], fill=col, outline=dark)
    light = mix(col, (255, 255, 255), 0.6)
    rect(d, x - 3, y - 4, 2, 3, light)
    d.point((x - 1, y - 4), fill=light)
    d.line([(x - 1, y + 7), (x + 1, y + 7)], fill=dark)


def cloud(d, x, y):
    Wc, Sh = (255, 255, 255), (214, 230, 246)
    d.ellipse([x - 14, y - 4, x - 2, y + 6], fill=Wc)
    d.ellipse([x - 6, y - 9, x + 8, y + 5], fill=Wc)
    d.ellipse([x + 2, y - 5, x + 14, y + 6], fill=Wc)
    rect(d, x - 11, y + 2, 23, 4, Wc)
    rect(d, x - 10, y + 5, 21, 2, Sh)


def scene_kids(t):
    img = to_img(BG_KIDS)
    d = ImageDraw.Draw(img)
    sx, sy, r = 276, 28, 12
    for k in range(8):
        ang = k * math.pi / 4 + t * 0.6
        d.line([(sx + math.cos(ang) * (r + 3), sy + math.sin(ang) * (r + 3)),
                (sx + math.cos(ang) * (r + 7), sy + math.sin(ang) * (r + 7))], fill=(255, 235, 130))
    d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(255, 210, 70), outline=(250, 170, 50))
    d.ellipse([sx - r + 3, sy - r + 3, sx + 2, sy + 2], fill=(255, 236, 145))
    for cx, cy, sp in ((40, 24, 5), (150, 16, 3.5), (215, 40, 4.5)):
        cloud(d, int((cx + sp * t) % (W + 40) - 20), cy)
    # kite with tail
    kx, ky = 96 + 3 * math.sin(t * 1.5), 46 + 2 * math.sin(t * 2.3)
    kx, ky = int(kx), int(ky)
    d.line([(kx, ky + 2), (0, 140)], fill=(250, 250, 250))
    for k in range(1, 7):
        tx, ty = kx + int(math.sin(t * 5 - k * 0.9) * 3), ky + 11 + k * 4
        d.point((tx, ty), fill=(255, 255, 255))
        if k % 2 == 0:
            d.line([(tx - 1, ty), (tx + 1, ty)], fill=(80, 200, 255))
    d.polygon([(kx, ky - 9), (kx + 7, ky), (kx, ky + 11), (kx - 7, ky)], fill=(240, 60, 90), outline=(140, 20, 50))
    d.polygon([(kx, ky - 9), (kx + 7, ky), (kx, ky)], fill=(255, 200, 60))
    d.polygon([(kx, ky), (kx - 7, ky), (kx, ky + 11)], fill=(255, 200, 60))
    d.line([(kx, ky - 9), (kx, ky + 11)], fill=(140, 20, 50))
    d.line([(kx - 7, ky), (kx + 7, ky)], fill=(140, 20, 50))
    for x0, y0, sp, col, ph in BALLOONS:
        balloon(d, int(x0 + 3 * math.sin(t * 1.8 + ph)), int(y0 - sp * t), col, t, ph)
    confetti(d, t, 21, 45)
    dialog(d, "CHILDREN'S DAY", t)
    return img


# --------------------------------------------------------------------------
# Scene 3: Chhath Puja (sunrise over water)
# --------------------------------------------------------------------------
BG_CHHATH = np.zeros((H, W, 3), np.float32)
gradient(BG_CHHATH, [(70, 30, 90), (150, 50, 100), (222, 92, 90), (246, 150, 72), (252, 206, 112)], 0, 92)
gradient(BG_CHHATH, [(200, 100, 100), (110, 56, 104), (46, 40, 92)], 92, 137)
gradient(BG_CHHATH, [(160, 124, 100), (120, 92, 80)], 137, H)
BG_CHHATH[137:139] = (196, 164, 130)
FLOATERS = [(88, 116, 0.0), (226, 122, 1.4), (124, 128, 2.6), (196, 110, 3.7)]
BIRDS = [(30, 30, 0.0), (44, 36, 1.3), (20, 40, 2.4)]


def sugarcane(d, x, top, lean):
    for k, y in enumerate(range(H, top, -1)):
        xx = int(x + lean * (H - y) / (H - top))
        joint = (y % 9) == 0
        rect(d, xx, y, 3, 1, (52, 92, 40) if joint else (96, 156, 62))
        d.point((xx, y), fill=(52, 92, 40) if joint else (140, 196, 90))
    tx = int(x + lean)
    for dx, dy, c in ((-14, 10, (70, 160, 60)), (12, 12, (110, 190, 70)), (-8, 16, (110, 190, 70)), (18, 6, (70, 160, 60))):
        d.line([(tx + 1, top), (tx + 1 + dx // 2, top - 4), (tx + 1 + dx, top + dy)], fill=c)


def scene_chhath(t):
    a = BG_CHHATH.copy()
    sx, sy, r = 160, 86 - 8 * t / 2.8, 20
    glow(a, sx, sy, 52, (255, 210, 120), 0.9, 0.3)
    a[92:] = BG_CHHATH[92:]
    dist = np.sqrt((XX - sx) ** 2 + (YY - sy) ** 2)
    sky = YY < 92
    a[(dist <= r) & sky] = (255, 140, 45)
    a[(dist <= r - 3) & sky] = (255, 180, 70)
    a[(dist <= r - 8) & sky] = (255, 226, 140)
    for i, (fx, fy, ph) in enumerate(FLOATERS):
        glow(a, fx + 3 * t, fy - 3 + math.sin(t * 2 + ph), 9, (255, 170, 70), 0.8, 0.35)
    glow(a, 160, 138, 12, (255, 170, 70), 0.85, 0.3)
    img = to_img(a)
    d = ImageDraw.Draw(img)
    # sun reflection shimmer
    for y in range(93, 136, 2):
        rel = (y - 93) / 43
        hw = int(10 + rel * 14)
        rr = random.Random(y * 131 + int(t * 8))
        for sx2 in range(-hw, hw, 4):
            if rr.random() < 0.65 - abs(sx2) / hw * 0.4:
                c = (255, 224, 140) if rel < 0.4 else (250, 165, 85)
                xx = 160 + sx2 + int(2 * math.sin(t * 6 + y * 0.9))
                rect(d, xx, y, 3, 1, c)
    for k in range(10):  # ripples
        rr = random.Random(k * 17)
        rx, ry = rr.randrange(30, 290), rr.randrange(98, 134)
        rx = int(rx + 6 * math.sin(t * 1.3 + k))
        rect(d, rx, ry, rr.randint(3, 6), 1, (210, 150, 170) if ry < 112 else (130, 100, 160))
    for bx, by, ph in BIRDS:
        x, y = int(bx + 24 * t), int(by + math.sin(t * 2 + ph))
        up = int(t * 6 + ph) % 2
        for px, py in ((-2, -1 if up else 1), (-1, 0), (0, 0), (1, 0), (2, -1 if up else 1)):
            d.point((x + px, y + py), fill=(70, 25, 60))
    for i, (fx, fy, ph) in enumerate(FLOATERS):
        x, y = int(fx + 3 * t), int(fy + math.sin(t * 2 + ph))
        small_diya(d, x, y, t, ph)
        rect(d, x - 2, y + 3, 5, 1, (240, 150, 70))
        rect(d, x - 1, y + 5, 3, 1, (200, 110, 70))
    for x, lean in ((10, 6), (18, 10), (26, 14)):
        sugarcane(d, x, 34, lean)
    for x, lean in ((308, -6), (300, -10), (292, -14)):
        sugarcane(d, x, 34, lean)
    # soop (bamboo winnowing basket) with offerings
    d.polygon([(134, 146), (186, 146), (180, 134), (140, 134)], fill=(214, 166, 78))
    for yy in range(135, 146, 2):
        for xx in range(136 + (yy % 4), 185, 4):
            d.point((xx, yy), fill=(176, 128, 56))
    d.line([(140, 133), (180, 133)], fill=(236, 196, 110))
    d.ellipse([144, 125, 152, 133], fill=(112, 70, 40), outline=(80, 48, 28))
    for k in range(9):
        d.point((154 + k, 131 - int(3 * math.sin(k / 8 * math.pi))), fill=(245, 214, 60))
        d.point((154 + k, 132 - int(3 * math.sin(k / 8 * math.pi))), fill=(214, 178, 40))
    d.ellipse([167, 127, 173, 133], fill=(212, 40, 40))
    d.point((170, 126), fill=(80, 170, 60))
    small_diya(d, 160, 140, t, 0.5)
    dialog(d, "CHHATH PUJA", t)
    return img


# --------------------------------------------------------------------------
# Scene 4: Guru Nanak Jayanti (Gurpurab on the full moon)
# --------------------------------------------------------------------------
BG_GURU = np.zeros((H, W, 3), np.float32)
gradient(BG_GURU, [(8, 10, 35), (18, 22, 60), (30, 35, 86), (46, 50, 106)], 0, 118)
STARS_G = [s for s in make_stars(60, 100, 23) if not (40 < s[0] < 82 and 12 < s[1] < 54)]
WATER = np.zeros((H, W, 3), np.float32)
gradient(WATER, [(22, 32, 76), (10, 16, 46)], 122, H)


def bezier(p0, p1, p2, n):
    return [((1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * p1[0] + u * u * p2[0],
             (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * p1[1] + u * u * p2[1]) for u in np.linspace(0, 1, n)]


LIGHT_STRINGS = [bezier((160, 40), (138, 62), (116, 55), 10), bezier((160, 40), (182, 62), (204, 55), 10),
                 bezier((116, 55), (104, 96), (104, 112), 12), bezier((204, 55), (216, 96), (216, 112), 12)]
BULBS = [(255, 220, 100), (255, 150, 50), (255, 250, 222)]


def scene_guru(t):
    a = BG_GURU.copy()
    glow(a, 60, 32, 28, (230, 230, 200), 0.8, 0.22)
    glow(a, 160, 96, 60, (255, 190, 100), 0.55, 0.18)
    for x in range(20, W, 30):
        glow(a, x, 113, 8, (255, 170, 70), 0.8, 0.35)
    img = to_img(a)
    d = ImageDraw.Draw(img)
    draw_stars(d, STARS_G, t)
    d.ellipse([49, 21, 71, 43], fill=(250, 245, 215))
    for cx, cy in ((55, 28), (64, 35), (58, 38), (66, 27)):
        d.point((cx, cy), fill=(222, 216, 186))
        d.point((cx + 1, cy), fill=(222, 216, 186))
    cream, cream_d, gold, gold_l, gold_d = (238, 228, 204), (214, 204, 182), (230, 180, 60), (255, 222, 125), (186, 132, 40)
    lit = (255, 190, 90)
    d.rectangle([104, 112, 216, 117], fill=cream_d)
    d.line([(104, 112), (216, 112)], fill=(246, 240, 224))
    d.rectangle([112, 84, 208, 111], fill=cream)
    d.rectangle([110, 80, 210, 84], fill=gold)
    d.line([(110, 80), (210, 80)], fill=gold_l)
    for cx in (124, 142, 160, 178, 196):
        hw, top = (5, 90) if cx == 160 else (4, 93)
        d.rectangle([cx - hw, top + hw, cx + hw, 111], fill=lit, outline=(170, 120, 60))
        d.ellipse([cx - hw, top, cx + hw, top + 2 * hw], fill=lit, outline=(170, 120, 60))
        d.rectangle([cx - hw + 1, top + hw, cx + hw - 1, 110], fill=lit)
        d.point((cx, top - 1), fill=gold)
    d.rectangle([138, 72, 182, 79], fill=cream)
    for cx in (148, 160, 172):
        d.rectangle([cx - 2, 74, cx + 2, 79], fill=lit)
    for cx in (140, 180):  # little domes on the upper storey
        d.ellipse([cx - 3, 66, cx + 3, 72], fill=gold)
        d.point((cx, 65), fill=gold_l)
    # central golden dome
    d.rectangle([150, 68, 170, 72], fill=gold_d)
    d.ellipse([147, 47, 173, 73], fill=gold)
    d.polygon([(150, 53), (170, 53), (160, 38)], fill=gold)
    d.arc([147, 47, 173, 73], -70, 70, fill=gold_d, width=2)
    d.ellipse([151, 51, 156, 64], fill=gold_l)
    d.line([(160, 30), (160, 38)], fill=gold_l)
    d.ellipse([158, 33, 162, 37], fill=gold)
    d.point((160, 29), fill=(255, 245, 200))
    for cx in (116, 204):  # corner kiosks
        d.rectangle([cx - 4, 70, cx - 3, 79], fill=cream)
        d.rectangle([cx + 3, 70, cx + 4, 79], fill=cream)
        d.rectangle([cx - 6, 68, cx + 6, 70], fill=cream)
        d.ellipse([cx - 5, 60, cx + 5, 70], fill=gold)
        d.polygon([(cx - 3, 63), (cx + 3, 63), (cx, 56)], fill=gold)
        d.point((cx, 55), fill=gold_l)
    # chasing fairy lights
    for si, pts in enumerate(LIGHT_STRINGS):
        for i, (x, y) in enumerate(pts):
            d.point((int(x), int(y)), fill=BULBS[(i + si + int(t * 7)) % 3])
    for i, x in enumerate(range(111, 210, 3)):
        d.point((x, 79), fill=BULBS[(i + int(t * 7)) % 3])
    # Nishan Sahib
    d.rectangle([245, 34, 246, 117], fill=(196, 196, 214))
    d.polygon([(243, 34), (248, 34), (245, 28)], fill=gold)
    L = 22 + 2 * math.sin(t * 4)
    ty = 43 + 2 * math.sin(t * 5)
    d.polygon([(247, 36), (247 + L * 0.5, 37 + 2 * math.sin(t * 6)), (247 + L, ty), (247 + L * 0.5, 49 + 2 * math.sin(t * 6 + 1)), (247, 50)], fill=(250, 140, 30))
    d.line([(247, 43), (247 + L, ty)], fill=(220, 108, 20))
    # walkway + diyas
    d.rectangle([0, 118, W, 121], fill=(205, 200, 190))
    d.line([(0, 118), (W, 118)], fill=(232, 228, 220))
    for i, x in enumerate(range(20, W, 30)):
        small_diya(d, x, 116, t, i * 1.3)
    # reflection in the sarovar
    a = np.asarray(img, dtype=np.float32).copy()
    for y in range(122, H):
        src = 243 - y
        shift = int(round(1.5 * math.sin(y * 0.8 + t * 6)))
        a[y] = np.roll(a[src], shift, axis=0) * 0.5 + WATER[y] * 0.5
    for k in range(12):
        rr = random.Random(k * 29)
        rx, ry = int(rr.randrange(0, W) + 5 * math.sin(t + k)), rr.randrange(124, 146)
        a[ry, max(0, rx):min(W, rx + rr.randint(3, 7))] = (90, 110, 170)
    img = to_img(a)
    d = ImageDraw.Draw(img)
    dialog(d, "GURU NANAK JAYANTI", t)
    return img


# --------------------------------------------------------------------------
# Scene 5: Sports week off
# --------------------------------------------------------------------------
BG_SPORT = np.zeros((H, W, 3), np.float32)
gradient(BG_SPORT, [(90, 168, 240), (140, 205, 250)], 0, 47)
BG_SPORT[47:50] = (212, 212, 222)
for y in range(50, 100):
    BG_SPORT[y] = (78, 80, 104) if (y // 4) % 2 else (64, 66, 88)
gradient(BG_SPORT, [(206, 86, 60), (184, 70, 50)], 100, H)
for y in (104, 112, 124, 140, 162):
    BG_SPORT[y] = (236, 236, 236)
_r = random.Random(31)
CROWD = []
for row in range(12):
    for x in range(1 + (row % 2), W, 3):
        CROWD.append((x, 52 + row * 4, _r.choice([(255, 90, 90), (255, 210, 80), (90, 180, 255), (240, 240, 240),
                                                 (120, 220, 120), (255, 150, 200), (250, 140, 60)]),
                      _r.random() < 0.35, _r.uniform(0, 6.28)))


def trophy(d, cx, top):
    g, gl, gd, gw = (232, 182, 40), (255, 228, 120), (170, 112, 22), (255, 250, 220)
    d.ellipse([cx - 22, top + 2, cx - 8, top + 18], outline=gd, width=2)
    d.ellipse([cx + 8, top + 2, cx + 22, top + 18], outline=gd, width=2)
    h = 24
    for r in range(h + 1):
        hw = int(14 * math.sqrt(max(0, 1 - (r / h) ** 2)))
        for x in range(cx - hw, cx + hw + 1):
            u = (x - cx) / max(hw, 1)
            c = gl if u < -0.45 else (gd if u > 0.5 else g)
            if -0.62 < u < -0.42 and 2 < r < h - 6:
                c = gw
            d.point((x, top + r), fill=c)
    rect(d, cx - 15, top - 1, 31, 2, gl)
    for k in range(-2, 3):  # star emblem
        d.point((cx + k, top + 8), fill=gw)
        d.point((cx, top + 8 + k), fill=gw)
    rect(d, cx - 2, top + h, 4, 10, g)
    rect(d, cx + 1, top + h, 1, 10, gd)
    rect(d, cx - 4, top + h + 5, 8, 2, gl)
    rect(d, cx - 10, top + h + 10, 20, 4, g)
    rect(d, cx - 10, top + h + 10, 20, 1, gl)
    rect(d, cx - 12, top + h + 14, 24, 8, (110, 60, 30))
    rect(d, cx - 6, top + h + 16, 12, 4, gl)


def medal(d, x, y, col):
    d.line([(x - 4, y - 9), (x, y - 2)], fill=(220, 40, 60), width=2)
    d.line([(x + 4, y - 9), (x, y - 2)], fill=(40, 90, 220), width=2)
    d.ellipse([x - 4, y - 3, x + 4, y + 5], fill=col, outline=mix(col, (0, 0, 0), 0.4))
    d.point((x - 1, y), fill=(255, 255, 255))


def scene_sport(t):
    a = BG_SPORT.copy()
    for x, y, c, jumper, ph in CROWD:
        dy = (int(t * 8 + ph) % 2) if jumper else 0
        a[y - dy, x] = c
        a[y + 1 - dy, x] = mix(c, (0, 0, 0), 0.45)
    glow(a, 160, 80, 40, (255, 220, 120), 0.85, 0.3)
    img = to_img(a)
    d = ImageDraw.Draw(img)
    for x in range(0, W, 10):  # bunting
        y = int(4 + 10 * (1 - ((x - 160) / 160) ** 2) + math.sin(t * 3 + x * 0.1))
        c = [(240, 70, 70), (255, 210, 60), (70, 140, 240), (90, 200, 100)][(x // 10) % 4]
        d.polygon([(x, y), (x + 6, y), (x + 3, y + 6)], fill=c)
    d.line([(x, int(4 + 10 * (1 - ((x - 160) / 160) ** 2))) for x in range(0, W, 4)], fill=(240, 240, 240))
    for x0, y0, w, num in ((96, 116, 40, "2"), (136, 104, 48, "1"), (184, 124, 40, "3")):
        d.rectangle([x0, y0, x0 + w - 1, H], fill=(64, 104, 206))
        d.rectangle([x0, y0, x0 + w - 1, y0 + 2], fill=(116, 156, 244))
        d.line([(x0 + w - 1, y0), (x0 + w - 1, H)], fill=(44, 76, 160))
        draw_text(d, num, x0 + (w - text_w(num, 2)) // 2, y0 + 8, 2, CREAM, shadow=(30, 50, 120))
    trophy(d, 160, 66)
    medal(d, 116, 108, (210, 214, 226))
    medal(d, 204, 116, (205, 130, 70))
    for i, (sx, sy) in enumerate(((128, 64), (194, 70), (140, 92), (186, 98), (160, 52), (120, 84), (200, 88))):
        sparkle(d, sx, sy, int(3.4 * max(0, math.sin(t * 5 + i * 1.9))))
    confetti(d, t, 41, 50)
    dialog(d, "SPORTS WEEK OFF!", t)
    return img


# --------------------------------------------------------------------------
# Scene 6: Title "November : Blessed by Foundation"
# --------------------------------------------------------------------------
BG_TITLE = np.zeros((H, W, 3), np.float32)
gradient(BG_TITLE, [(8, 10, 32), (18, 20, 56), (34, 26, 76), (54, 32, 88)], 0, H)
STARS_T = make_stars(70, H, 44)
L1, L2 = "NOVEMBER :", "BLESSED BY FOUNDATION"
L1_X, L2_X = (W - text_w(L1, 3)) // 2, (W - text_w(L2, 2)) // 2
L1_T, L1_CPS, L2_T, L2_CPS, CHIME_T = 0.85, 0.07, 1.65, 0.05, 2.8
GOLD = (255, 204, 78)
TITLE_SPARKS = [(36, 78), (286, 74), (98, 62), (224, 62), (20, 113), (300, 113), (84, 142), (238, 142), (160, 146)]


def book(d, cx, cy):
    d.polygon([(cx - 36, cy - 13), (cx, cy - 8), (cx + 36, cy - 13), (cx + 36, cy + 14), (cx, cy + 19), (cx - 36, cy + 14)],
              fill=(150, 45, 65))
    d.polygon([(cx - 33, cy - 13), (cx - 1, cy - 9), (cx - 1, cy + 16), (cx - 33, cy + 12)], fill=(222, 212, 192))
    d.polygon([(cx + 1, cy - 9), (cx + 33, cy - 13), (cx + 33, cy + 12), (cx + 1, cy + 16)], fill=(222, 212, 192))
    d.polygon([(cx - 33, cy - 15), (cx - 1, cy - 10), (cx - 1, cy + 14), (cx - 33, cy + 10)], fill=(252, 246, 230))
    d.polygon([(cx + 1, cy - 10), (cx + 33, cy - 15), (cx + 33, cy + 10), (cx + 1, cy + 14)], fill=(244, 236, 218))
    for k in range(5):
        d.line([(cx - 29, cy - 9 + 4 * k), (cx - 5, cy - 6 + 4 * k)], fill=(186, 176, 160))
        d.line([(cx + 5, cy - 6 + 4 * k), (cx + 29, cy - 9 + 4 * k)], fill=(186, 176, 160))
    d.line([(cx, cy - 9), (cx, cy + 16)], fill=(196, 182, 160))


def scene_title(t):
    a = BG_TITLE.copy()
    pulse = max(0.0, 1 - (t - CHIME_T) / 1.2) if t >= CHIME_T else 0.0
    glow(a, 160, 40, 36 + 14 * pulse, (255, 200, 100), 0.75 + 0.25 * pulse, 0.28)
    img = to_img(a)
    d = ImageDraw.Draw(img)
    draw_stars(d, STARS_T, t)
    book(d, 160, 42)
    for i in range(12):  # sparkles rising from the book
        r = random.Random(i * 7 + 1)
        ox, ph = r.uniform(-28, 28), r.uniform(0, 1.6)
        u = ((t + ph) % 1.6) / 1.6
        if u < 0.9:
            x, y = int(160 + ox + math.sin(u * 6 + ph) * 2), int(30 - u * 26)
            d.point((x, y), fill=mix((255, 210, 90), (255, 255, 240), u))
    n1 = 0 if t < L1_T else min(len(L1), int((t - L1_T) / L1_CPS) + 1)
    n2 = 0 if t < L2_T else min(len(L2), int((t - L2_T) / L2_CPS) + 1)
    sweep = None
    if CHIME_T <= t < CHIME_T + 0.8:
        sweep = (L1_X - 20 + (t - CHIME_T) / 0.8 * (text_w(L1, 3) + 40), (255, 246, 205))
    draw_text(d, L1[:n1], L1_X, 72, 3, GOLD, shadow=(90, 36, 22), sweep=sweep)
    draw_text(d, L2[:n2], L2_X, 106, 2, CREAM, shadow=(16, 12, 40))
    if t >= CHIME_T:
        for i, (sx, sy) in enumerate(TITLE_SPARKS):
            tt = t - CHIME_T - i * 0.07
            if tt > 0:
                s = int(3.4 * max(0, math.sin(tt * 4 + 1.2))) if tt > 0.6 else min(3, int(tt * 12))
                sparkle(d, sx, sy, s)
        if t >= CHIME_T + 0.3:
            w = min(1.0, (t - CHIME_T - 0.3) / 0.4)
            hw = int(text_w(L2, 2) / 2 * w)
            for x in range(160 - hw, 160 + hw, 2):
                d.point((x, 127), fill=(255, 204, 78) if (x // 2) % 2 else (255, 150, 90))
    return img


# --------------------------------------------------------------------------
# Timeline
# --------------------------------------------------------------------------
MOS = [32, 16, 8, 4, 2]
SEGS = []
_f = 0
for name, dur, fn, cap in (("boot", 1.9, scene_boot, None), ("diwali", 2.8, scene_diwali, "DIWALI WEEK"),
                           ("kids", 2.8, scene_kids, "CHILDREN'S DAY"), ("chhath", 2.8, scene_chhath, "CHHATH PUJA"),
                           ("guru", 2.8, scene_guru, "GURU NANAK JAYANTI"), ("sport", 2.8, scene_sport, "SPORTS WEEK OFF!"),
                           ("title", 5.1, scene_title, None)):
    nf = round(dur * FPS)
    SEGS.append(dict(name=name, sf=_f, nf=nf, fn=fn, cap=cap, start=_f / FPS, dur=nf / FPS))
    _f += nf
NFR = _f
TOTAL = NFR / FPS

_rr = np.random.default_rng(9)
RANK = np.repeat(np.repeat(_rr.random((H // 2, W // 2)), 2, 0), 2, 1)  # 2x2-pixel dissolve order


# --------------------------------------------------------------------------
# Sound effects
# --------------------------------------------------------------------------
def tone(freq, dur, vol, wave_="sq", duty=0.5, slide=0.0, decay=8.0, attack=0.003):
    n = int(SR * dur)
    tt = np.arange(n) / SR
    f = freq * (1 + slide * tt / dur)
    ph = np.cumsum(f) / SR % 1.0
    if wave_ == "sq":
        s = np.where(ph < duty, 1.0, -1.0)
    elif wave_ == "tri":
        s = 2 * np.abs(2 * ph - 1) - 1
    else:
        s = np.sin(2 * np.pi * ph)
    env = np.minimum(1, tt / attack) * np.exp(-decay * tt)
    rel = min(n, int(0.006 * SR))
    env[-rel:] *= np.linspace(1, 0, rel)
    return (s * env * vol).astype(np.float32)


def noise(dur, vol, decay, seed, smooth=8):
    n = int(SR * dur)
    x = np.random.default_rng(seed).standard_normal(n)
    if smooth > 1:
        x = np.convolve(x, np.ones(smooth) / smooth, mode="same")
    tt = np.arange(n) / SR
    return (x * np.exp(-decay * tt) * np.minimum(1, tt / 0.002) * vol).astype(np.float32)


def build_audio():
    audio = np.zeros(int(SR * (TOTAL + 1)), np.float32)

    def add(t, *sigs):
        i = int(t * SR)
        for sig in sigs:
            if i >= len(audio):
                return
            sig = sig[: len(audio) - i]
            audio[i:i + len(sig)] += sig

    def pixel_blip(t, f, vol=0.2):
        add(t, tone(f, 0.08, vol, "sq", 0.25, decay=24), tone(f * 2, 0.06, vol * 0.25, "tri", decay=30))

    def beep(t, f, vol=0.11):
        add(t, tone(f, 0.04, vol, "sq", 0.5, decay=35), tone(f / 2, 0.04, vol * 0.5, "tri", decay=35))

    rnd = random.Random(4)
    for s in SEGS:
        T0, T1 = s["start"], s["start"] + s["dur"]
        if s["name"] == "boot":
            for i, bt in enumerate(caption_beeps(BOOT_TXT, 0.12, 0.04)):
                beep(T0 + bt, rnd.choice([880, 988]), 0.09)
            notes = [523, 587, 659, 784, 880, 1047, 1175, 1319, 1568, 1760]
            for i in range(10):
                pixel_blip(T0 + 0.95 + i * 0.055, notes[i], 0.15)
            add(T0 + 1.5, tone(1047, 0.5, 0.18, "tri", decay=6), tone(1568, 0.5, 0.1, "tri", decay=6))
        elif s["name"] == "title":
            pent = [523, 587, 659, 784, 880, 1047, 1175, 1319, 1568, 1760, 2093, 2349, 2637, 3136]
            for i, f in enumerate(pent):
                pixel_blip(T0 + i * 0.05, f * 0.75, 0.12)
            for bt in caption_beeps(L1, L1_T, L1_CPS):
                beep(T0 + bt, rnd.choice([587, 659]), 0.13)
            for bt in caption_beeps(L2, L2_T, L2_CPS):
                beep(T0 + bt, rnd.choice([880, 988]), 0.1)
            for i, f in enumerate([523.25, 659.25, 783.99, 1046.5]):
                add(T0 + CHIME_T + i * 0.08, tone(f, 1.8, 0.2, "tri", decay=2.2), tone(f * 2, 0.8, 0.03, "sq", 0.25, decay=5))
            for k in range(10):
                add(T0 + CHIME_T + 0.1 + k * 0.11, tone(rnd.uniform(2200, 3200), 0.06, 0.035, "sin", decay=40))
        else:
            for k, f in enumerate([392, 523, 659, 784, 1047]):
                pixel_blip(T0 + 2 * k / FPS, f)
            for bt in caption_beeps(s["cap"], 0.5):
                beep(T0 + bt, rnd.choice([880, 988, 1047]))
            if s["name"] == "diwali":
                for i, b in enumerate(BURSTS):
                    add(T0 + b.t0 - 0.45, tone(900, 0.42, 0.025, "sin", slide=0.8, decay=1.5))
                    add(T0 + b.t0, noise(0.4, 0.3, 12, i, 10), tone(110, 0.25, 0.14, "sin", slide=-0.5, decay=14))
                    for c in range(9):
                        add(T0 + b.t0 + 0.15 + rnd.random() * 0.6, noise(0.012, 0.07, 250, 100 + i * 10 + c, 2))
        if s["name"] != "title":  # soft swoosh as the scene pixelates away
            add(T1 - 10 / FPS, tone(700, 0.2, 0.06, "sq", 0.125, slide=-0.6, decay=9))

    audio = np.convolve(audio, np.ones(4) / 4, mode="same")  # gentle low-pass: soften 8-bit edges
    out = audio.copy()
    for delay, g in ((0.09, 0.16), (0.19, 0.07)):
        k = int(delay * SR)
        out[k:] += audio[:-k] * g
    out = out[: int(SR * TOTAL)]
    out *= 0.8 / max(1e-6, np.abs(out).max())
    fade = int(0.6 * SR)
    out[-fade:] *= np.linspace(1, 0, fade)
    return out


def write_wav(path, mono):
    pcm = (np.clip(mono, -1, 1) * 32767).astype(np.int16)
    st = np.stack([pcm, pcm], axis=1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(st.tobytes())


# --------------------------------------------------------------------------
# Render
# --------------------------------------------------------------------------
def frames():
    base = None
    prev = None
    for f in range(NFR):
        s = next(s for s in SEGS if s["sf"] <= f < s["sf"] + s["nf"])
        k, j = f - s["sf"], s["sf"] + s["nf"] - 1 - f
        a = np.asarray(s["fn"](k / FPS), dtype=np.float32)
        if s["name"] == "title":
            if k == 0:
                base = prev
            if k < 21 and base is not None:
                a = np.where((RANK < (k + 1) / 21)[..., None], a, base)
            if j < 21:
                a = a * (0.0 if j == 0 else math.ceil((j + 1) / 21 * 5) / 5)
        else:
            if s["name"] != "boot" and k < 10:
                a = mosaic(a, MOS[k // 2])
            if j < 10:
                a = mosaic(a, MOS[j // 2])
        prev = a
        yield np.clip(a, 0, 255).astype(np.uint8)


def main():
    preview = "--preview" in sys.argv
    if preview:  # contact sheet of key frames for a quick look
        times = [float(x) for x in sys.argv[sys.argv.index("--preview") + 1].split(",")]
        want = {round(tm * FPS) for tm in times}
        shots = [fr for i, fr in enumerate(frames()) if i in want]
        cols = 3
        rows = math.ceil(len(shots) / cols)
        sheet = Image.new("RGB", (cols * W * 2, rows * H * 2), (0, 0, 0))
        for i, fr in enumerate(shots):
            sheet.paste(Image.fromarray(fr).resize((W * 2, H * 2), Image.NEAREST), ((i % cols) * W * 2, (i // cols) * H * 2))
        out = sys.argv[sys.argv.index("--preview") + 2]
        sheet.save(out)
        print("preview ->", out)
        return
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "sfx.wav")
        write_wav(wav, build_audio())
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W * S}x{H * S}",
               "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "slow", "-crf", "18",
               "-tune", "animation", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
               "-movflags", "+faststart", OUT]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for i, fr in enumerate(frames()):
            p.stdin.write(np.repeat(np.repeat(fr, S, 0), S, 1).tobytes())
            if i % 60 == 0:
                print(f"frame {i}/{NFR}", flush=True)
        p.stdin.close()
        if p.wait() != 0:
            sys.exit("ffmpeg failed")
    print("wrote", OUT, f"({TOTAL:.1f}s)")


if __name__ == "__main__":
    main()
