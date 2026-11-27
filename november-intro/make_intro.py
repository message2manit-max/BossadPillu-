#!/usr/bin/env python3
"""Pixel-art intro video: "November : Blessed by Foundation" (v2, calm edition).

Renders november_intro.mp4 (1920x1080, 30 fps, ~32 s) next to this script.
Everything (art, font, pixel character, kalimba sound effects) is generated
here; only numpy, Pillow and ffmpeg are needed.

    python3 make_intro.py                      # full video
    python3 make_intro.py --preview 5,9,30 out.png   # contact sheet of frames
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

# ==========================================================================
# Pixel helpers
# ==========================================================================
YY, XX = np.mgrid[0:H, 0:W]


def bayer(n):
    m = np.array([[0]])
    while m.shape[0] < n:
        m = np.block([[4 * m, 4 * m + 2], [4 * m + 3, 4 * m + 1]])
    return (m + 0.5) / m.size


BAY = np.tile(bayer(4), (H // 4 + 1, W // 4 + 1))[:H, :W]
_b = np.repeat(np.repeat(np.tile(bayer(8), (H // 16 + 1, W // 16 + 1)), 2, 0), 2, 1)[:H, :W]
TH = 0.5 * _b + 0.5 * (XX / W * 0.85 + YY / H * 0.15)  # dissolve order: dithered soft left->right sweep
TH = (TH - TH.min()) / (TH.max() - TH.min())
_r2 = ((XX - 160) / 160) ** 2 + ((YY - 90) / 90) ** 2
VIG = (1 - 0.2 * np.clip(_r2 - 0.35, 0, 1))[..., None].astype(np.float32)


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def ease_out(u):
    u = clamp(u)
    return 1 - (1 - u) ** 2


def gradient(a, colors, y0, y1, sharp=3.0):
    """Ordered-dither vertical gradient into rows y0..y1 of float array a."""
    cols = np.array(colors, np.float32)
    n = len(cols)
    for y in range(y0, y1):
        p = (y - y0) / max(1, y1 - y0 - 1) * (n - 1)
        i = min(int(p), n - 2)
        f = np.clip((p - i - 0.5) * sharp + 0.5, 0, 1)
        a[y] = np.where((f > BAY[y])[:, None], cols[i + 1], cols[i])


def glow(a, cx, cy, r, color, strength=1.0, mix_=0.35):
    """Dithered radial glow (stays pixel-crisp)."""
    y0, y1 = max(0, int(cy - r)), min(H, int(cy + r) + 1)
    x0, x1 = max(0, int(cx - r)), min(W, int(cx + r) + 1)
    if y0 >= y1 or x0 >= x1 or strength <= 0:
        return
    d = np.sqrt((XX[y0:y1, x0:x1] - cx) ** 2 + (YY[y0:y1, x0:x1] - cy) ** 2) / r
    m = strength * (1 - d) > BAY[y0:y1, x0:x1]
    sub = a[y0:y1, x0:x1]
    sub[m] = sub[m] * (1 - mix_) + np.array(color, np.float32) * mix_


def to_img(a):
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def to_arr(img):
    return np.asarray(img, dtype=np.float32).copy()


def mix(c1, c2, f):
    f = clamp(f)
    return tuple(int(c1[i] + (c2[i] - c1[i]) * f) for i in range(3))


def rect(d, x, y, w, h, c):
    d.rectangle([x, y, x + w - 1, y + h - 1], fill=c)


# ==========================================================================
# Proportional pixel font (caps 7px, x-height 5px, descenders 2px)
# ==========================================================================
GLYPHS = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": ["###", ".#.", ".#.", ".#.", ".#.", ".#.", "###"],
    "J": ["..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "##..#", "#.#.#", "#..##", "#..##", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "V": ["#...#", "#...#", "#...#", "#...#", ".#.#.", ".#.#.", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "a": [".....", ".....", ".###.", "....#", ".####", "#...#", ".####"],
    "b": ["#....", "#....", "####.", "#...#", "#...#", "#...#", "####."],
    "c": ["....", "....", ".###", "#...", "#...", "#...", ".###"],
    "d": ["....#", "....#", ".####", "#...#", "#...#", "#...#", ".####"],
    "e": [".....", ".....", ".###.", "#...#", "#####", "#....", ".###."],
    "f": ["..##", ".#..", "####", ".#..", ".#..", ".#..", ".#.."],
    "g": [".....", ".....", ".####", "#...#", "#...#", "#...#", ".####", "....#", ".###."],
    "h": ["#....", "#....", "####.", "#...#", "#...#", "#...#", "#...#"],
    "i": [".#.", "...", "##.", ".#.", ".#.", ".#.", "###"],
    "j": ["..#", "...", ".##", "..#", "..#", "..#", "..#", "#.#", ".#."],
    "k": ["#...", "#...", "#..#", "#.#.", "##..", "#.#.", "#..#"],
    "l": ["##.", ".#.", ".#.", ".#.", ".#.", ".#.", "###"],
    "m": [".....", ".....", "##.#.", "#.#.#", "#.#.#", "#.#.#", "#.#.#"],
    "n": [".....", ".....", "####.", "#...#", "#...#", "#...#", "#...#"],
    "o": [".....", ".....", ".###.", "#...#", "#...#", "#...#", ".###."],
    "p": [".....", ".....", "####.", "#...#", "#...#", "#...#", "####.", "#....", "#...."],
    "r": ["....", "....", "#.##", "##..", "#...", "#...", "#..."],
    "s": [".....", ".....", ".####", "#....", ".###.", "....#", "####."],
    "t": ["....", ".#..", "####", ".#..", ".#..", ".#..", "..##"],
    "u": [".....", ".....", "#...#", "#...#", "#...#", "#...#", ".####"],
    "v": [".....", ".....", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "w": [".....", ".....", "#...#", "#...#", "#.#.#", "#.#.#", ".#.#."],
    "y": [".....", ".....", "#...#", "#...#", "#...#", "#...#", ".####", "....#", ".###."],
    "1": [".#.", "##.", ".#.", ".#.", ".#.", ".#.", "###"],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    "3": ["####.", "....#", "....#", ".###.", "....#", "....#", "####."],
    ".": [".", ".", ".", ".", ".", ".", "#"],
    ",": ["..", "..", "..", "..", "..", "..", ".#", "#."],
    "'": ["#", "#", ".", ".", ".", ".", "."],
    ":": [".", ".", "#", ".", ".", "#", "."],
    "&": [".##..", "#..#.", ".##..", ".#...", "#.#.#", "#..#.", ".##.#"],
    " ": ["..."],
}


def _prep_font():
    font = {}
    for ch, rows in GLYPHS.items():
        w = len(rows[0])
        assert all(len(r) == w for r in rows), ch
        font[ch] = (w, [(x, y) for y, row in enumerate(rows) for x, c in enumerate(row) if c == "#"])
    return font


FONT = _prep_font()


def text_w(s, sc):
    return (sum(FONT[c][0] + 1 for c in s) - 1) * sc if s else 0


def draw_text(d, s, x, y, sc, color, shadow=(10, 10, 30), sweep=None):
    """sweep=(pos, color): a diagonal shine band at canvas x=pos."""
    for pass_ in (0, 1):
        if pass_ == 0 and shadow is None:
            continue
        cx = x
        for ch in s:
            w, pix = FONT[ch]
            for gx, gy in pix:
                X, Y = cx + gx * sc, y + gy * sc
                if pass_ == 0:
                    rect(d, X + 1, Y + 1, sc, sc, shadow)
                else:
                    col = color
                    if sweep and 0 <= (X + (Y - y) * 0.6) - sweep[0] < 7:
                        col = sweep[1]
                    rect(d, X, Y, sc, sc, col)
            cx += (w + 1) * sc


def typed(text, t, start, cps):
    return 0 if t < start else min(len(text), int((t - start) / cps) + 1)


def type_times(text, start, cps):
    return [start + i * cps for i, ch in enumerate(text) if ch != " "]


CREAM, GOLD, SUBGOLD, PANEL = (255, 248, 230), (255, 204, 84), (236, 206, 150), (14, 16, 42)

# ==========================================================================
# Lower-third caption (slides in, title types, subtitle fades)
# ==========================================================================
CAP_T0, CAP_CPS = 0.7, 0.075
CAPTIONS = {
    "diwali": ("Diwali Week", "Diyas, rangoli & family time"),
    "kids": ("Children's Day", "Balloons, kites & smiles"),
    "chhath": ("Chhath Puja", "Prayers to the rising sun"),
    "guru": ("Guru Nanak Jayanti", "Celebrating Guru Nanak Dev Ji"),
    "sport": ("Sports Week Off", "A week to rest & recharge"),
}


def lower_third(img, name, t):
    if t < CAP_T0:
        return img
    title, sub = CAPTIONS[name]
    pw, x1, y0, ph = max(text_w(title, 2), text_w(sub, 1)) + 22, 310, 133, 37
    u = 1 - (1 - clamp((t - CAP_T0) / 0.35)) ** 3
    xs = int(x1 - pw * u)
    a = to_arr(img)
    a[y0:y0 + ph, xs:x1] = a[y0:y0 + ph, xs:x1] * 0.2 + np.array(PANEL, np.float32) * 0.8
    img = to_img(a)
    d = ImageDraw.Draw(img)
    rect(d, xs, y0, 2, ph, GOLD)
    d.line([(xs + 2, y0), (x1 - 1, y0)], fill=(120, 100, 70))
    if u >= 1:
        t_type = CAP_T0 + 0.4
        draw_text(d, title[:typed(title, t, t_type, CAP_CPS)], xs + 10, y0 + 5, 2, CREAM, shadow=(6, 6, 20))
        t_sub = t_type + len(title) * CAP_CPS + 0.1
        f = clamp((t - t_sub) / 0.5)
        if f > 0:
            draw_text(d, sub, xs + 10, y0 + 25, 1, mix(PANEL, SUBGOLD, f), shadow=None)
    return img


# ==========================================================================
# The pixel "me": short hair, festive mustard kurta with maroon trim
# ==========================================================================
KID_PAL = {"o": (42, 26, 34), "H": (30, 22, 28), "h": (78, 62, 70), "S": (204, 146, 104), "s": (170, 112, 80),
           "E": (34, 22, 28), "m": (160, 74, 66), "K": (238, 178, 54), "k": (202, 138, 38), "T": (178, 42, 66),
           "G": (255, 232, 140), "P": (244, 238, 226), "p": (206, 198, 186), "B": (122, 68, 38),
           "O": (242, 130, 34), "Q": (255, 172, 74)}
HEAD = ["...oooooo...", "..oHHHHhHo..", ".oHHHhhHHHo.", ".oHHHHHHHHo.", ".oHSSHSSSHo.",
        ".oSSESSESSo.", ".oSSSSSSSSo.", ".osSSmmSSso.", "..osSSSSso..", "...ooSSoo..."]
BODY = {
    "side": ["..oKKTTKKo..", ".oKKKTGKKKo.", "oKoKKTTKKoKo", "oKoKKTGKKoKo", "oSoKKKTKKoSo",
             ".ooKKKKKKoo.", "..oKKKKKKo..", "..okKKKKko..", "..oTTTTTTo.."],
    "fold": ["..oKKTTKKo..", ".oKKKTGKKKo.", ".oKKKSSKKKo.", ".oKKKssKKKo.", ".oKKKTTKKKo.",
             "..oKKKKKKo..", "..oKKKKKKo..", "..okKKKKko..", "..oTTTTTTo.."],
    "up": ["..oKKTTKKo..", ".oKKKTGKKKo.", "..oKKTTKKo..", "..oKKTGKKo..", "..oKKKTKKo..",
           "..oKKKKKKo..", "..oKKKKKKo..", "..okKKKKko..", "..oTTTTTTo.."],
}
LEGS = {"idle": ["..oPPooPPo..", "..oPPooPPo..", "..oPpooPpo..", "..oBBooBBo..", "..oooooooo.."],
        "walk": ["..oPPooPPo..", ".oPPo..oPPo.", ".oPpo..oPpo.", ".oBBo..oBBo.", ".oooo..oooo."]}
ARM_UP = [  # (pixels K, pixels S, outline) in padded 14-wide coords, right arm; two wave frames
    ([(11, 10), (12, 9)], [(12, 8), (12, 7)], [(13, 9), (13, 8), (13, 7), (12, 6)]),
    ([(11, 10), (12, 9)], [(13, 8), (13, 7)], [(14, 8), (14, 7), (13, 6), (12, 8)]),
]


def kid_walk(t, x_end=52, t0=-0.3, dur=2.0):
    u = clamp((t - t0) / dur)
    return -16 + (x_end + 16) * ease_out(u), u < 1


def draw_kid(d, cx, feet, t, pose="side", walking=False, patka=False, medal=False):
    """Draws the character; returns (x0, y0) of its 14x24 sprite box."""
    step = int(t / 0.16) % 2 if walking else 0
    hop = -2 if (pose == "cheer" and int(t / 0.35) % 2) else 0
    x0, y0 = int(cx) - 7, int(feet) - 24 - step + hop
    blink = (t % 2.9) < 0.12
    body = BODY["fold" if pose == "fold" else "up" if pose in ("up_r", "wave", "cheer") else "side"]
    for ry, row in enumerate(HEAD + body + LEGS["walk" if step else "idle"]):
        for rx, c in enumerate("." + row + "."):
            if c == ".":
                continue
            if patka and ry <= 4 and c in "Hh":
                c = "O" if c == "H" else "Q"
            if blink and c == "E":
                c = "s"
            d.point((x0 + rx, y0 + ry), fill=KID_PAL[c])
    if pose in ("up_r", "wave", "cheer"):
        frame = int(t / 0.22) % 2 if pose in ("wave", "cheer") else 0
        sides = (1, -1) if pose == "cheer" else (1,)
        for side in sides:
            fr = ARM_UP[frame if side == 1 else 1 - frame]
            for pts, col in ((fr[2], "o"), (fr[0], "K"), (fr[1], "S")):
                for px, py in pts:
                    px = px if side == 1 else 13 - px
                    d.point((x0 + px, y0 + py), fill=KID_PAL[col])
    if medal:
        for (px, py), c in (((5, 11), (220, 50, 70)), ((6, 12), (220, 50, 70)), ((9, 11), (60, 100, 220)), ((8, 12), (60, 100, 220))):
            d.point((x0 + px, y0 + py), fill=c)
        rect(d, x0 + 6, y0 + 13, 3, 3, (255, 206, 60))
        d.point((x0 + 6, y0 + 13), fill=(255, 246, 180))
    return x0, y0


# ==========================================================================
# Shared scenery bits
# ==========================================================================
def make_stars(n, ymax, seed, avoid=None):
    r = random.Random(seed)
    out = []
    while len(out) < n:
        s = (r.randrange(W), r.randrange(ymax), r.uniform(0, 6.28), r.random() < 0.2)
        if avoid and avoid[0] < s[0] < avoid[2] and avoid[1] < s[1] < avoid[3]:
            continue
        out.append(s)
    return out


def draw_stars(d, stars, t, base=(225, 225, 255)):
    for x, y, ph, big in stars:
        b = 0.5 + 0.5 * math.sin(t * 2.2 + ph)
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
    D, C, L = (115, 45, 22), (195, 92, 38), (232, 140, 62)
    rect(d, x - 5, y, 11, 1, L)
    rect(d, x - 5, y + 1, 11, 1, C)
    rect(d, x - 4, y + 2, 9, 1, C)
    rect(d, x - 3, y + 3, 7, 1, D)
    d.point((x - 3, y + 1), fill=L)
    d.point((x + 4, y), fill=(255, 210, 90))
    h = 3 + int(1.5 + 1.5 * math.sin(t * 9 + ph)) % 3
    flame(d, x + 4, y - 1, h, 1 if math.sin(t * 6 + ph) > 0.3 else 0)


def small_diya(d, x, y, t, ph=0.0):
    rect(d, x - 3, y, 7, 1, (232, 140, 62))
    rect(d, x - 2, y + 1, 5, 1, (180, 80, 35))
    flame(d, x, y - 1, 3 + int(1 + math.sin(t * 8 + ph)) % 2)


def confetti(d, t, seed, n=30, ymax=150):
    r = random.Random(seed)
    cols = [(255, 120, 140), (255, 214, 90), (110, 200, 250), (140, 225, 140), (200, 150, 250), (255, 170, 90)]
    for _ in range(n):
        x0, y0, sp, ph = r.uniform(0, W), r.uniform(-20, ymax), r.uniform(10, 18), r.uniform(0, 6.28)
        c = r.choice(cols)
        y = (y0 + sp * t) % (ymax + 20) - 10
        x = x0 + 4 * math.sin(t * 1.6 + ph)
        if int(t * 4 + ph) % 2:
            rect(d, int(x), int(y), 2, 1, c)
        else:
            rect(d, int(x), int(y), 1, 2, c)


def motes(a, t, seed, n, color, y_lo, y_hi, x_lo=0, x_hi=W, period=8.0):
    """Slow rising glowing dots (fireflies / embers). Returns pixel list to draw."""
    r = random.Random(seed)
    pts = []
    for _ in range(n):
        x0, ph, sp = r.uniform(x_lo, x_hi), r.uniform(0, period), r.uniform(0.7, 1.3)
        u = ((t * sp + ph) % period) / period
        x, y = x0 + 4 * math.sin(t * 0.8 + ph * 3), y_hi - (y_hi - y_lo) * u
        b = math.sin(u * math.pi)
        if b > 0.2:
            glow(a, x, y, 4, color, b, 0.35)
            pts.append((int(x), int(y), b))
    return pts


# ==========================================================================
# Scene 0: loading screen (character walks along the loading bar)
# ==========================================================================
BOOT_TXT = "Loading November..."
BAR_X, BAR_Y, BAR_W = 100, 104, 120
BAR_T = [0.55 + i * 0.17 for i in range(8)]
BAR_STOPS = [(240, 120, 150), (255, 200, 96), (96, 206, 196)]
BG_BOOT = np.zeros((H, W, 3), np.float32)
gradient(BG_BOOT, [(8, 8, 22), (18, 16, 42)], 0, H)
STARS_BOOT = make_stars(45, H, 3)


def bar_progress(t):
    return sum(ease_out((t - bt) / 0.14) for bt in BAR_T) / len(BAR_T)


def scene_boot(t):
    img = to_img(BG_BOOT)
    d = ImageDraw.Draw(img)
    draw_stars(d, STARS_BOOT, t, (130, 130, 180))
    f = clamp((t - 0.1) / 0.5)
    draw_text(d, BOOT_TXT, (W - text_w(BOOT_TXT, 2)) // 2, 44, 2, mix((18, 16, 42), CREAM, f), shadow=None)
    d.rectangle([BAR_X + 1, BAR_Y, BAR_X + BAR_W - 2, BAR_Y + 4], fill=(40, 40, 74))
    d.rectangle([BAR_X, BAR_Y + 1, BAR_X + BAR_W - 1, BAR_Y + 3], fill=(40, 40, 74))
    p = bar_progress(t)
    fill = int(p * BAR_W)
    for x in range(fill):
        u = x / BAR_W * 2
        c = mix(BAR_STOPS[0], BAR_STOPS[1], u) if u < 1 else mix(BAR_STOPS[1], BAR_STOPS[2], u - 1)
        top, bot = (BAR_Y, BAR_Y + 4) if 0 < x < BAR_W - 1 else (BAR_Y + 1, BAR_Y + 3)
        d.line([(BAR_X + x, top), (BAR_X + x, bot)], fill=c)
        d.point((BAR_X + x, top), fill=mix(c, (255, 255, 255), 0.4))
    done = t > BAR_T[-1] + 0.15
    if done:  # glint
        gx = BAR_X + int((t - BAR_T[-1] - 0.15) * 260)
        for k in range(3):
            if BAR_X <= gx - k < BAR_X + BAR_W:
                d.line([(gx - k, BAR_Y + 1), (gx - k, BAR_Y + 3)], fill=(255, 250, 230))
    walking = BAR_T[0] - 0.05 < t < BAR_T[-1] + 0.12
    draw_kid(d, max(BAR_X + 6, BAR_X + fill - 5), BAR_Y, t, "wave" if done else "side", walking)
    return to_arr(img)


# ==========================================================================
# Scene 1: Diwali week
# ==========================================================================
BG_DIWALI = np.zeros((H, W, 3), np.float32)
gradient(BG_DIWALI, [(12, 8, 36), (26, 16, 64), (50, 26, 92), (84, 40, 108)], 0, 113)
BG_DIWALI[113:124] = (130, 45, 45)
BG_DIWALI[113:115] = (178, 82, 60)
BG_DIWALI[119] = (98, 30, 34)
for _x in range(0, W, 8):
    BG_DIWALI[115:119, _x] = (98, 30, 34)
    BG_DIWALI[120:124, (_x + 4) % W] = (98, 30, 34)
gradient(BG_DIWALI, [(72, 46, 62), (44, 30, 46)], 124, H)
STARS_D = make_stars(55, 85, 11)
DIYA_X = [20, 67, 113, 160, 207, 253, 300]
_r = random.Random(5)
HOUSES = []
_x = -6
while _x < W:
    w, h = _r.randint(18, 34), _r.randint(10, 27)
    col = _r.choice([(34, 22, 58), (42, 27, 70), (28, 18, 50)])
    wins = [(wx, wy, _r.choice([(190, 140, 80), (170, 120, 70), (210, 165, 100)]))
            for wy in range(113 - h + 4, 106, 5) for wx in range(_x + 3, _x + w - 3, 5) if _r.random() < 0.4]
    HOUSES.append((_x, w, h, col, wins, _r.random() < 0.5))
    _x += w + _r.randint(-3, 2)
LANTERNS = [(40, 108, 5.0, 0.0), (128, 96, 4.0, 1.1), (196, 112, 5.5, 2.2), (282, 100, 4.5, 3.3), (236, 80, 3.5, 4.4)]
RANGOLI = (108, 136)


class Burst:
    def __init__(self, t0, x, y, main, light, seed):
        r = random.Random(seed)
        self.t0, self.x, self.y, self.main, self.light, self.seed = t0, x, y, main, light, seed
        n = 30
        self.parts = [(2 * math.pi * i / n + r.uniform(-0.1, 0.1), r.uniform(56, 70)) for i in range(n)]

    def pos(self, a, v, dt):
        disp = v * (1 - math.exp(-1.8 * dt)) / 1.8
        return self.x + math.cos(a) * disp, self.y + math.sin(a) * disp + 8 * dt * dt

    def draw(self, d, t):
        dt = t - self.t0
        if -0.6 <= dt < 0:
            p = (dt + 0.6) / 0.6
            y = 112 - (112 - self.y) * (1 - (1 - p) ** 2)
            for k in range(5):
                d.point((int(self.x), int(y + k * 2)), fill=mix((255, 230, 180), (90, 50, 60), k / 5))
            return
        if not 0 <= dt < 1.6:
            return
        fade = max(0, (dt - 0.9) / 0.7)
        sky = (40, 24, 70)
        for i, (a, v) in enumerate(self.parts):
            if dt > 1.1 and (i * 7 + int(t * 20) + self.seed) % 3 == 0:
                continue
            for back, f in ((0.14, 0.55), (0.07, 0.3), (0.0, 0.0)):
                if dt - back < 0:
                    continue
                x, y = self.pos(a, v, dt - back)
                base = self.light if dt < 0.4 else self.main
                d.point((int(x), int(y)), fill=mix(mix(base, sky, f), sky, fade))


BURSTS = [Burst(0.9, 74, 46, (255, 190, 60), (255, 245, 190), 1),
          Burst(2.0, 252, 42, (255, 110, 170), (255, 215, 235), 2),
          Burst(3.0, 176, 40, (110, 220, 255), (225, 250, 255), 3)]


def rangoli(d, cx, cy):
    for rx, ry, c in ((40, 10, (220, 50, 110)), (34, 8, (250, 190, 40)), (27, 6, (40, 170, 200)),
                      (19, 4, (90, 190, 80)), (11, 2, (250, 120, 40))):
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=c)
    for k in range(16):
        a = k * math.pi / 8
        d.point((int(cx + 37 * math.cos(a)), int(cy + 9 * math.sin(a))), fill=(255, 255, 255))
        if k % 2 == 0:
            d.point((int(cx + 23 * math.cos(a)), int(cy + 5 * math.sin(a))), fill=(255, 230, 90))


def scene_diwali(t):
    a = BG_DIWALI.copy()
    kx, walking = kid_walk(t)
    tip = (int(kx) - 7 + 14, 170 - 24 - 1)
    for x in DIYA_X:
        glow(a, x + 4, 104, 15, (255, 170, 70), 1.0, 0.45)
    glow(a, RANGOLI[0] + 4, 128, 13, (255, 160, 60), 0.9, 0.3)
    glow(a, tip[0], tip[1], 11, (255, 230, 150), 0.9, 0.4)
    lanterns = []
    for lx, ly, sp, ph in LANTERNS:
        x, y = lx + 3 * math.sin(t * 0.7 + ph), ly - sp * t
        glow(a, x + 1, y + 2, 9, (255, 170, 80), 0.9, 0.4)
        lanterns.append((int(x), int(y)))
    for b in BURSTS:
        dt = t - b.t0
        if 0 <= dt < 0.35:
            glow(a, b.x, b.y, 34, b.light, 1 - dt / 0.35, 0.25)
    img = to_img(a)
    d = ImageDraw.Draw(img)
    draw_stars(d, STARS_D, t)
    for b in BURSTS:
        b.draw(d, t)
    for x, y in lanterns:
        rect(d, x, y, 3, 4, (255, 150, 60))
        rect(d, x, y, 3, 1, (255, 200, 120))
        d.point((x + 1, y + 3), fill=(255, 245, 190))
    for i, (x, w, h, col, wins, lights) in enumerate(HOUSES):
        d.rectangle([x, 113 - h, x + w - 1, 112], fill=col)
        for wx, wy, wc in wins:
            rect(d, wx, wy, 2, 2, wc)
        if lights:
            for k, lx in enumerate(range(x + 1, x + w - 1, 3)):
                d.point((lx, 113 - h), fill=[(255, 110, 110), (255, 220, 110), (120, 220, 255)][(k + int(t * 3) + i) % 3])
    for x in range(W):  # marigold toran
        y = int(3 + 12 * (1 - ((x - 160) / 160) ** 2))
        rect(d, x, y, 1, 2, (250, 140, 20) if (x // 2) % 2 else (255, 205, 40))
    for hx in range(16, W, 32):
        hy = int(3 + 12 * (1 - ((hx - 160) / 160) ** 2)) + 2
        for k in range(0, 8, 2):
            rect(d, hx, hy + k, 2, 2, (250, 140, 20) if k % 4 else (255, 205, 40))
        rect(d, hx - 1, hy + 8, 4, 2, (60, 160, 70))
    for i, x in enumerate(DIYA_X):
        diya(d, x, 109, t, i * 1.7)
    rangoli(d, *RANGOLI)
    diya(d, RANGOLI[0], 132, t, 9)
    x0, y0 = draw_kid(d, kx, 170, t, "up_r", walking)
    d.line([(x0 + 12, y0 + 6), (x0 + 14, y0)], fill=(150, 150, 160))  # sparkler stick
    rr = random.Random(int(t * 30))
    for _ in range(14):
        ang, rad = rr.uniform(0, 6.28), rr.uniform(1, 6)
        d.point((int(tip[0] + math.cos(ang) * rad), int(tip[1] + math.sin(ang) * rad)),
                fill=rr.choice([(255, 255, 240), (255, 230, 120), (255, 180, 80)]))
    return to_arr(lower_third(img, "diwali", t))


# ==========================================================================
# Scene 2: Children's Day
# ==========================================================================
BG_KIDS = np.zeros((H, W, 3), np.float32)
gradient(BG_KIDS, [(80, 150, 235), (110, 180, 245), (150, 210, 250), (195, 232, 252)], 0, 120)
for _x in range(W):
    yb = int(98 + 6 * math.sin(_x * 0.03 + 1) + 3 * math.sin(_x * 0.07))
    BG_KIDS[yb:, _x] = (120, 196, 105)
    BG_KIDS[yb, _x] = (160, 220, 130)
    yf = int(116 + 5 * math.sin(_x * 0.025 + 3))
    BG_KIDS[yf:, _x] = (72, 160, 82)
    BG_KIDS[yf, _x] = (110, 190, 100)
gradient(BG_KIDS, [(72, 160, 82), (56, 136, 66)], 130, H)
_r = random.Random(8)
for _ in range(80):
    BG_KIDS[_r.randrange(122, 178), _r.randrange(W)] = _r.choice([(255, 255, 255), (255, 220, 60), (255, 120, 160)])
for _ in range(30):  # grass tufts
    gx, gy = _r.randrange(W), _r.randrange(128, 178)
    BG_KIDS[gy, gx] = (96, 180, 96)
    BG_KIDS[gy - 1, gx] = (96, 180, 96)
BALLOONS = [(30, 120, 12, (235, 70, 80), 0.0), (96, 150, 14, (255, 200, 60), 1.0), (132, 95, 10, (80, 150, 240), 2.1),
            (206, 135, 13, (120, 210, 100), 0.7), (240, 100, 11, (240, 120, 200), 1.6), (300, 80, 9, (160, 120, 240), 3.3)]
BUTTERFLIES = [(150, 120, 0.0, (255, 170, 60)), (250, 110, 2.0, (140, 200, 255))]


def balloon(d, x, y, col, t, ph, string=14):
    for k in range(string):
        d.point((int(x + math.sin(t * 2 + ph + k * 0.5) * 1.2), y + 7 + k), fill=(245, 245, 250))
    dark = mix(col, (0, 0, 0), 0.4)
    d.ellipse([x - 5, y - 6, x + 5, y + 6], fill=col, outline=dark)
    light = mix(col, (255, 255, 255), 0.6)
    rect(d, x - 3, y - 4, 2, 3, light)
    d.line([(x - 1, y + 7), (x + 1, y + 7)], fill=dark)


def cloud(d, x, y, sc=1.0):
    Wc, Sh = (255, 255, 255), (214, 230, 246)
    s = lambda v: int(v * sc)
    d.ellipse([x - s(14), y - s(4), x - s(2), y + s(6)], fill=Wc)
    d.ellipse([x - s(6), y - s(9), x + s(8), y + s(5)], fill=Wc)
    d.ellipse([x + s(2), y - s(5), x + s(14), y + s(6)], fill=Wc)
    d.rectangle([x - s(11), y + s(2), x + s(11), y + s(6)], fill=Wc)
    d.rectangle([x - s(10), y + s(5), x + s(10), y + s(6)], fill=Sh)


def scene_kids(t):
    img = to_img(BG_KIDS)
    d = ImageDraw.Draw(img)
    sx, sy, r = 276, 28, 12
    for k in range(8):
        ang = k * math.pi / 4 + t * 0.3
        d.line([(sx + math.cos(ang) * (r + 3), sy + math.sin(ang) * (r + 3)),
                (sx + math.cos(ang) * (r + 7), sy + math.sin(ang) * (r + 7))], fill=(255, 235, 130))
    d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(255, 210, 70), outline=(250, 170, 50))
    d.ellipse([sx - r + 3, sy - r + 3, sx + 2, sy + 2], fill=(255, 236, 145))
    for cx, cy, sp, sc in ((70, 48, 1.5, 0.7), (200, 56, 1.2, 0.6), (30, 22, 3.5, 1.0), (150, 14, 2.5, 1.0), (225, 34, 3.0, 0.9)):
        cloud(d, int((cx + sp * t) % (W + 40) - 20), cy, sc)
    for bx, by, ph in ((60, 40, 0.0), (72, 44, 1.0)):  # distant birds
        x, y = int(bx + 10 * t), int(by + math.sin(t * 2 + ph))
        up = int(t * 4 + ph) % 2
        for px, py in ((-2, -1 if up else 1), (-1, 0), (0, 0), (1, 0), (2, -1 if up else 1)):
            d.point((x + px, y + py), fill=(60, 80, 130))
    kx, ky = int(160 + 3 * math.sin(t * 1.0)), int(42 + 2 * math.sin(t * 1.5))
    d.line([(kx, ky + 2), (230, 150)], fill=(250, 250, 250))
    for k in range(1, 7):
        tx, ty = kx + int(math.sin(t * 3 - k * 0.9) * 3), ky + 11 + k * 4
        d.point((tx, ty), fill=(255, 255, 255))
        if k % 2 == 0:
            d.line([(tx - 1, ty), (tx + 1, ty)], fill=(80, 200, 255))
    d.polygon([(kx, ky - 9), (kx + 7, ky), (kx, ky + 11), (kx - 7, ky)], fill=(240, 60, 90), outline=(140, 20, 50))
    d.polygon([(kx, ky - 9), (kx + 7, ky), (kx, ky)], fill=(255, 200, 60))
    d.polygon([(kx, ky), (kx - 7, ky), (kx, ky + 11)], fill=(255, 200, 60))
    d.line([(kx, ky - 9), (kx, ky + 11)], fill=(140, 20, 50))
    d.line([(kx - 7, ky), (kx + 7, ky)], fill=(140, 20, 50))
    for x0, y0, sp, col, ph in BALLOONS:
        balloon(d, int(x0 + 3 * math.sin(t * 1.2 + ph)), int(y0 - sp * t), col, t, ph)
    for bx, by, ph, col in BUTTERFLIES:
        x, y = int(bx + 10 * math.sin(t * 0.6 + ph) + 5 * t), int(by + 6 * math.sin(t * 1.1 + ph))
        d.point((x, y), fill=(60, 40, 40))
        if int(t * 8 + ph) % 2:
            for px, py in ((-1, -1), (1, -1), (-1, 0), (1, 0), (-2, -1), (2, -1)):
                d.point((x + px, y + py), fill=col)
        else:
            d.point((x, y - 1), fill=col)
            d.point((x, y - 2), fill=col)
    confetti(d, t, 21, 26)
    kxp, walking = kid_walk(t)
    x0, y0 = draw_kid(d, kxp, 170, t, "side", walking)
    sway = int(round(math.sin(t * 1.5) * 1.5))
    bx, by = x0 + 18 + sway, y0 - 12
    d.line([(x0 + 11, y0 + 14), (bx, by + 7)], fill=(245, 245, 250))
    balloon(d, bx, by, (235, 60, 70), t, 0, string=0)
    return to_arr(lower_third(img, "kids", t))


# ==========================================================================
# Scene 3: Chhath Puja (sunrise over water)
# ==========================================================================
BG_CHHATH = np.zeros((H, W, 3), np.float32)
gradient(BG_CHHATH, [(70, 30, 90), (150, 50, 100), (222, 92, 90), (246, 150, 72), (252, 206, 112)], 0, 92)
gradient(BG_CHHATH, [(200, 100, 100), (110, 56, 104), (46, 40, 92)], 92, 137)
gradient(BG_CHHATH, [(160, 124, 100), (120, 92, 80)], 137, H)
BG_CHHATH[137:139] = (196, 164, 130)
BG_CHHATH[158, :] = (140, 108, 90)
FLOATERS = [(150, 116, 0.0), (236, 122, 1.4), (190, 128, 2.6), (262, 110, 3.7)]
BIRDS = [(30, 30, 0.0), (44, 36, 1.3), (20, 40, 2.4)]
SOOP_X = 110
_ang = np.arctan2(YY - 86.0, XX - 160.0)
RAYS = (np.sin(_ang * 11) > 0.55) & (YY < 92)


def sugarcane(d, x, top, lean):
    for y in range(H, top, -1):
        xx = int(x + lean * (H - y) / (H - top))
        joint = (y % 9) == 0
        rect(d, xx, y, 3, 1, (52, 92, 40) if joint else (96, 156, 62))
        d.point((xx, y), fill=(52, 92, 40) if joint else (140, 196, 90))
    tx = int(x + lean)
    for dx, dy, c in ((-14, 10, (70, 160, 60)), (12, 12, (110, 190, 70)), (-8, 16, (110, 190, 70)), (18, 6, (70, 160, 60))):
        d.line([(tx + 1, top), (tx + 1 + dx // 2, top - 4), (tx + 1 + dx, top + dy)], fill=c)


def scene_chhath(t):
    a = BG_CHHATH.copy()
    sx, sy, r = 160, 86 - 8 * t / 4.0, 20
    dist = np.sqrt((XX - sx) ** 2 + (YY - sy) ** 2)
    rays = RAYS & (BAY < 0.3 * np.clip(1 - dist / 130, 0, 1) * (0.8 + 0.2 * math.sin(t * 1.2)))
    a[rays] = a[rays] * 0.75 + np.array((255, 225, 160), np.float32) * 0.25
    glow(a, sx, sy, 52, (255, 210, 120), 0.9, 0.3)
    a[92:] = BG_CHHATH[92:]
    sky = YY < 92
    a[(dist <= r) & sky] = (255, 140, 45)
    a[(dist <= r - 3) & sky] = (255, 180, 70)
    a[(dist <= r - 8) & sky] = (255, 226, 140)
    for fx, fy, ph in FLOATERS:
        glow(a, fx + 2 * t, fy - 3 + math.sin(t * 1.4 + ph), 9, (255, 170, 70), 0.8, 0.35)
    glow(a, SOOP_X, 138, 12, (255, 170, 70), 0.85, 0.3)
    img = to_img(a)
    d = ImageDraw.Draw(img)
    for y in range(93, 136, 2):  # sun reflection shimmer
        rel = (y - 93) / 43
        hw = int(10 + rel * 14)
        rr = random.Random(y * 131 + int(t * 5))
        for sx2 in range(-hw, hw, 4):
            if rr.random() < 0.65 - abs(sx2) / hw * 0.4:
                xx = 160 + sx2 + int(2 * math.sin(t * 3 + y * 0.9))
                rect(d, xx, y, 3, 1, (255, 224, 140) if rel < 0.4 else (250, 165, 85))
    for k in range(10):
        rr = random.Random(k * 17)
        rx, ry = rr.randrange(30, 290), rr.randrange(98, 134)
        rect(d, int(rx + 6 * math.sin(t * 0.8 + k)), ry, rr.randint(3, 6), 1, (210, 150, 170) if ry < 112 else (130, 100, 160))
    for bx, by, ph in BIRDS:
        x, y = int(bx + 16 * t), int(by + math.sin(t * 2 + ph))
        up = int(t * 4 + ph) % 2
        for px, py in ((-2, -1 if up else 1), (-1, 0), (0, 0), (1, 0), (2, -1 if up else 1)):
            d.point((x + px, y + py), fill=(70, 25, 60))
    for fx, fy, ph in FLOATERS:
        x, y = int(fx + 2 * t), int(fy + math.sin(t * 1.4 + ph))
        small_diya(d, x, y, t, ph)
        rect(d, x - 2, y + 3, 5, 1, (240, 150, 70))
        rect(d, x - 1, y + 5, 3, 1, (200, 110, 70))
    for x, lean in ((10, 6), (18, 10), (26, 14)):
        sugarcane(d, x, 34, lean)
    for x, lean in ((308, -6), (300, -10), (292, -14)):
        sugarcane(d, x, 34, lean)
    c = SOOP_X  # soop (bamboo winnowing basket) with offerings
    d.polygon([(c - 26, 150), (c + 26, 150), (c + 20, 138), (c - 20, 138)], fill=(214, 166, 78))
    for yy in range(139, 150, 2):
        for xx in range(c - 24 + (yy % 4), c + 25, 4):
            d.point((xx, yy), fill=(176, 128, 56))
    d.line([(c - 20, 137), (c + 20, 137)], fill=(236, 196, 110))
    d.ellipse([c - 16, 129, c - 8, 137], fill=(112, 70, 40), outline=(80, 48, 28))
    for k in range(9):
        d.point((c - 6 + k, 135 - int(3 * math.sin(k / 8 * math.pi))), fill=(245, 214, 60))
        d.point((c - 6 + k, 136 - int(3 * math.sin(k / 8 * math.pi))), fill=(214, 178, 40))
    d.ellipse([c + 7, 131, c + 13, 137], fill=(212, 40, 40))
    d.point((c + 10, 130), fill=(80, 170, 60))
    small_diya(d, c, 146, t, 0.5)
    kx, walking = kid_walk(t)
    draw_kid(d, kx, 170, t, "side" if walking else "fold", walking)
    return to_arr(lower_third(img, "chhath", t))


# ==========================================================================
# Scene 4: Guru Nanak Jayanti (Gurpurab on the full moon)
# ==========================================================================
BG_GURU = np.zeros((H, W, 3), np.float32)
gradient(BG_GURU, [(8, 10, 35), (18, 22, 60), (30, 35, 86), (46, 50, 106)], 0, 118)
STARS_G = make_stars(60, 100, 23, avoid=(40, 12, 82, 54))
WATER = np.zeros((H, W, 3), np.float32)
gradient(WATER, [(22, 32, 76), (10, 16, 46)], 122, 158)
FLOOR_G = np.zeros((H, W, 3), np.float32)
gradient(FLOOR_G, [(214, 206, 192), (176, 168, 158)], 158, H)
FLOOR_G[158] = (236, 232, 222)
for _x in range(0, W, 16):
    FLOOR_G[166:H, _x] = (160, 150, 140)
FLOOR_G[166] = (160, 150, 140)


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
    flies = motes(a, t, 77, 12, (255, 220, 140), 30, 118, period=7.0)
    img = to_img(a)
    d = ImageDraw.Draw(img)
    draw_stars(d, STARS_G, t)
    d.ellipse([49, 21, 71, 43], fill=(250, 245, 215))
    for cx, cy in ((55, 28), (64, 35), (58, 38), (66, 27)):
        rect(d, cx, cy, 2, 1, (222, 216, 186))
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
    for cx in (140, 180):
        d.ellipse([cx - 3, 66, cx + 3, 72], fill=gold)
        d.point((cx, 65), fill=gold_l)
    d.rectangle([150, 68, 170, 72], fill=gold_d)
    d.ellipse([147, 47, 173, 73], fill=gold)
    d.polygon([(150, 53), (170, 53), (160, 38)], fill=gold)
    d.arc([147, 47, 173, 73], -70, 70, fill=gold_d, width=2)
    d.ellipse([151, 51, 156, 64], fill=gold_l)
    d.line([(160, 30), (160, 38)], fill=gold_l)
    d.ellipse([158, 33, 162, 37], fill=gold)
    d.point((160, 29), fill=(255, 245, 200))
    for cx in (116, 204):
        d.rectangle([cx - 4, 70, cx - 3, 79], fill=cream)
        d.rectangle([cx + 3, 70, cx + 4, 79], fill=cream)
        d.rectangle([cx - 6, 68, cx + 6, 70], fill=cream)
        d.ellipse([cx - 5, 60, cx + 5, 70], fill=gold)
        d.polygon([(cx - 3, 63), (cx + 3, 63), (cx, 56)], fill=gold)
        d.point((cx, 55), fill=gold_l)
    for si, pts in enumerate(LIGHT_STRINGS):  # gently chasing fairy lights
        for i, (x, y) in enumerate(pts):
            d.point((int(x), int(y)), fill=BULBS[(i + si + int(t * 3)) % 3])
    for i, x in enumerate(range(111, 210, 3)):
        d.point((x, 79), fill=BULBS[(i + int(t * 3)) % 3])
    d.rectangle([245, 34, 246, 117], fill=(196, 196, 214))  # Nishan Sahib
    d.polygon([(243, 34), (248, 34), (245, 28)], fill=gold)
    L, ty = 22 + 2 * math.sin(t * 2), 43 + 2 * math.sin(t * 2.5)
    d.polygon([(247, 36), (247 + L * 0.5, 37 + 2 * math.sin(t * 3)), (247 + L, ty),
               (247 + L * 0.5, 49 + 2 * math.sin(t * 3 + 1)), (247, 50)], fill=(250, 140, 30))
    d.line([(247, 43), (247 + L, ty)], fill=(220, 108, 20))
    d.rectangle([0, 118, W, 121], fill=(205, 200, 190))
    d.line([(0, 118), (W, 118)], fill=(232, 228, 220))
    for i, x in enumerate(range(20, W, 30)):
        small_diya(d, x, 116, t, i * 1.3)
    for x, y, b in flies:
        d.point((x, y), fill=mix((120, 100, 60), (255, 240, 180), b))
    a = to_arr(img)
    for y in range(122, 158):  # reflection in the sarovar
        shift = int(round(1.5 * math.sin(y * 0.8 + t * 3)))
        a[y] = np.roll(a[243 - y], shift, axis=0) * 0.5 + WATER[y] * 0.5
    for k in range(12):
        rr = random.Random(k * 29)
        rx, ry = int(rr.randrange(0, W) + 5 * math.sin(t * 0.6 + k)), rr.randrange(124, 156)
        a[ry, max(0, rx):min(W, rx + rr.randint(3, 7))] = (90, 110, 170)
    a[158:] = FLOOR_G[158:]
    img = to_img(a)
    d = ImageDraw.Draw(img)
    kx, walking = kid_walk(t)
    draw_kid(d, kx, 172, t, "side" if walking else "fold", walking, patka=True)
    return to_arr(lower_third(img, "guru", t))


# ==========================================================================
# Scene 5: Sports week off
# ==========================================================================
BG_SPORT = np.zeros((H, W, 3), np.float32)
gradient(BG_SPORT, [(90, 168, 240), (140, 205, 250)], 0, 47)
BG_SPORT[47:50] = (212, 212, 222)
for _y in range(50, 100):
    BG_SPORT[_y] = (78, 80, 104) if (_y // 4) % 2 else (64, 66, 88)
gradient(BG_SPORT, [(206, 86, 60), (184, 70, 50)], 100, H)
for _y in (104, 112, 124, 140, 162):
    BG_SPORT[_y] = (236, 236, 236)
_r = random.Random(31)
CROWD = [(x, 52 + row * 4, _r.choice([(255, 90, 90), (255, 210, 80), (90, 180, 255), (240, 240, 240), (120, 220, 120),
                                       (255, 150, 200), (250, 140, 60)]), _r.random() < 0.3, _r.uniform(0, 6.28))
         for row in range(12) for x in range(1 + (row % 2), W, 3)]
TROPHY_X = 140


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
    for k in range(-2, 3):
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
        dy = (int(t * 4 + ph) % 2) if jumper else 0
        a[y - dy, x] = c
        a[y + 1 - dy, x] = mix(c, (0, 0, 0), 0.45)
    glow(a, TROPHY_X, 70, 40, (255, 220, 120), 0.85, 0.3)
    img = to_img(a)
    d = ImageDraw.Draw(img)
    for fx, col in ((24, (240, 90, 90)), (296, (80, 150, 240))):  # flags on the stand roof
        d.line([(fx, 24), (fx, 47)], fill=(230, 230, 236))
        for k in range(12):
            off = int(round(math.sin(t * 3 - k * 0.6) * 1.2))
            d.line([(fx + 1 + k, 25 + off), (fx + 1 + k, 31 + off)], fill=col if k % 4 else mix(col, (255, 255, 255), 0.3))
    for x in range(0, W, 10):
        y = int(4 + 10 * (1 - ((x - 160) / 160) ** 2) + math.sin(t * 1.5 + x * 0.1))
        c = [(240, 70, 70), (255, 210, 60), (70, 140, 240), (90, 200, 100)][(x // 10) % 4]
        d.polygon([(x, y), (x + 6, y), (x + 3, y + 6)], fill=c)
    d.line([(x, int(4 + 10 * (1 - ((x - 160) / 160) ** 2))) for x in range(0, W, 4)], fill=(240, 240, 240))
    for x0, y0, w, num in ((TROPHY_X - 64, 106, 40, "2"), (TROPHY_X - 24, 94, 48, "1"), (TROPHY_X + 24, 112, 40, "3")):
        d.rectangle([x0, y0, x0 + w - 1, H], fill=(64, 104, 206))
        d.rectangle([x0, y0, x0 + w - 1, y0 + 2], fill=(116, 156, 244))
        d.line([(x0 + w - 1, y0), (x0 + w - 1, H)], fill=(44, 76, 160))
        draw_text(d, num, x0 + (w - text_w(num, 2)) // 2, y0 + 5, 2, CREAM, shadow=(30, 50, 120))
    trophy(d, TROPHY_X, 56)
    medal(d, TROPHY_X - 44, 98, (210, 214, 226))
    medal(d, TROPHY_X + 44, 104, (205, 130, 70))
    for i, (sx, sy) in enumerate(((-32, 54), (34, 60), (-20, 82), (26, 88), (0, 42), (-40, 74), (40, 78))):
        sparkle(d, TROPHY_X + sx, sy, int(3.4 * max(0, math.sin(t * 2.5 + i * 1.9))))
    confetti(d, t, 41, 34)
    kx, walking = kid_walk(t, x_end=40)
    draw_kid(d, kx, 172, t, "side" if walking else "cheer", walking, medal=True)
    return to_arr(lower_third(img, "sport", t))


# ==========================================================================
# Scene 6: Title "November : Blessed by Foundation"
# ==========================================================================
BG_TITLE = np.zeros((H, W, 3), np.float32)
gradient(BG_TITLE, [(8, 10, 32), (18, 20, 56), (34, 26, 76), (54, 32, 88)], 0, H)
STARS_T = make_stars(70, H, 44)
L1, L2 = "November :", "Blessed by Foundation"
L1_X, L2_X = (W - text_w(L1, 3)) // 2, (W - text_w(L2, 2)) // 2
L1_T, L1_CPS, L2_T, L2_CPS, CHIME_T = 0.6, 0.09, 1.7, 0.06, 3.1
TITLE_SPARKS = [(36, 72), (286, 70), (98, 58), (224, 58), (20, 106), (300, 106), (80, 134), (240, 134)]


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


def night_base(t, pulse=0.0, book_glow=True):
    a = BG_TITLE.copy()
    if book_glow:
        glow(a, 160, 34, 36 + 14 * pulse, (255, 200, 100), 0.75 + 0.25 * pulse, 0.28)
    pts = motes(a, t, 91, 10, (255, 210, 130), 20, 170, period=9.0)
    img = to_img(a)
    d = ImageDraw.Draw(img)
    draw_stars(d, STARS_T, t)
    for x, y, b in pts:
        d.point((x, y), fill=mix((120, 100, 70), (255, 240, 190), b))
    return img, d


def scene_title(t):
    pulse = max(0.0, 1 - (t - CHIME_T) / 1.5) if t >= CHIME_T else 0.0
    img, d = night_base(t, pulse)
    book(d, 160, 36)
    for i in range(12):  # sparkles rising from the book
        r = random.Random(i * 7 + 1)
        ox, ph = r.uniform(-28, 28), r.uniform(0, 2.4)
        u = ((t + ph) % 2.4) / 2.4
        if u < 0.9:
            d.point((int(160 + ox + math.sin(u * 6 + ph) * 2), int(24 - u * 22)), fill=mix((255, 210, 90), (255, 255, 240), u))
    sweep = None
    if CHIME_T <= t < CHIME_T + 1.1:
        sweep = (L1_X - 20 + (t - CHIME_T) / 1.1 * (text_w(L1, 3) + 40), (255, 246, 205))
    draw_text(d, L1[:typed(L1, t, L1_T, L1_CPS)], L1_X, 64, 3, GOLD, shadow=(90, 36, 22), sweep=sweep)
    draw_text(d, L2[:typed(L2, t, L2_T, L2_CPS)], L2_X, 98, 2, CREAM, shadow=(16, 12, 40))
    if t >= CHIME_T:
        for i, (sx, sy) in enumerate(TITLE_SPARKS):
            tt = t - CHIME_T - i * 0.1
            if tt > 0:
                s = int(3.4 * max(0, math.sin(tt * 2.2 + 1.2))) if tt > 0.6 else min(3, int(tt * 8))
                sparkle(d, sx, sy, s)
        hw = int(text_w(L2, 2) / 2 * ease_out((t - CHIME_T - 0.2) / 0.7))
        for x in range(160 - hw, 160 + hw, 2):
            d.point((x, 123), fill=GOLD if (x // 2) % 2 else (255, 150, 90))
    draw_kid(d, 160, 174, t, "fold")
    return to_arr(img)


# ==========================================================================
# Scene 7: Ending card "Let's see my progress"
# ==========================================================================
END_TXT, END_T, END_CPS = "Let's see my progress", 0.55, 0.06
ICON_T = [2.0, 2.3, 2.6]


def icon_book(d, x, y):
    d.rectangle([x - 9, y - 6, x + 9, y + 7], fill=(150, 45, 65))
    d.rectangle([x - 8, y - 7, x - 1, y + 5], fill=(252, 246, 230))
    d.rectangle([x + 1, y - 7, x + 8, y + 5], fill=(244, 236, 218))
    for k in range(4):
        d.line([(x - 7, y - 4 + 3 * k), (x - 2, y - 4 + 3 * k)], fill=(186, 176, 160))
        d.line([(x + 2, y - 4 + 3 * k), (x + 7, y - 4 + 3 * k)], fill=(186, 176, 160))


def icon_pencil(d, x, y):
    for k in range(-6, 6):
        d.point((x + k, y - k), fill=(255, 200, 60))
        d.point((x + k + 1, y - k), fill=(236, 170, 40))
        d.point((x + k, y - k - 1), fill=(255, 220, 110))
    for k in range(6, 8):
        d.point((x + k, y - k), fill=(170, 170, 180))
        d.point((x + k + 1, y - k), fill=(170, 170, 180))
    for k in range(8, 10):
        d.point((x + k, y - k), fill=(240, 130, 150))
        d.point((x + k + 1, y - k), fill=(240, 130, 150))
        d.point((x + k, y - k - 1), fill=(240, 130, 150))
    d.point((x - 7, y + 7), fill=(230, 200, 160))
    d.point((x - 7, y + 6), fill=(230, 200, 160))
    d.point((x - 6, y + 7), fill=(230, 200, 160))
    d.point((x - 8, y + 8), fill=(60, 50, 60))


def icon_chart(d, x, y):
    d.line([(x - 10, y + 8), (x + 10, y + 8)], fill=(200, 200, 220))
    for k, (hh, c) in enumerate(((5, (90, 200, 190)), (9, (120, 210, 120)), (13, (255, 204, 84)))):
        rect(d, x - 8 + k * 6, y + 8 - hh, 4, hh, c)
    d.line([(x - 9, y - 2), (x - 2, y - 6), (x + 2, y - 4), (x + 9, y - 10)], fill=(255, 246, 220))
    d.line([(x + 6, y - 10), (x + 9, y - 10), (x + 9, y - 7)], fill=(255, 246, 220))


def scene_end(t):
    img, d = night_base(t, book_glow=False)
    tw = text_w(END_TXT, 2)
    draw_text(d, END_TXT[:typed(END_TXT, t, END_T, END_CPS)], (W - tw) // 2, 52, 2, CREAM, shadow=(16, 12, 40))
    for i, (fn, x) in enumerate(((icon_book, 120), (icon_pencil, 160), (icon_chart, 200))):
        dt = t - ICON_T[i]
        if dt >= 0:
            fn(d, x, 96 - int(3 * max(0, 1 - dt / 0.25)))
            if dt < 0.6:
                s = 3 - int(dt / 0.2)
                for sx, sy in ((-13, -10), (13, -8), (0, 14)):
                    sparkle(d, x + sx, 96 + sy, s)
    draw_kid(d, 160, 172, t, "wave")
    return to_arr(img)


# ==========================================================================
# Timeline
# ==========================================================================
SEGS = []
_f = 0
for _name, _dur, _fn in (("boot", 2.6, scene_boot), ("diwali", 4.0, scene_diwali), ("kids", 4.0, scene_kids),
                         ("chhath", 4.0, scene_chhath), ("guru", 4.0, scene_guru), ("sport", 4.0, scene_sport),
                         ("title", 5.0, scene_title), ("end", 4.6, scene_end)):
    _nf = round(_dur * FPS)
    SEGS.append(dict(name=_name, sf=_f, nf=_nf, fn=_fn, start=_f / FPS, dur=_nf / FPS))
    _f += _nf
NFR = _f
TOTAL = NFR / FPS
XF = 0.4  # half-length of each dissolve, seconds


def render(f):
    T = f / FPS
    i = next(k for k, s in enumerate(SEGS) if s["sf"] <= f < s["sf"] + s["nf"])
    s = SEGS[i]
    end = s["start"] + s["dur"]
    pair = None
    if i + 1 < len(SEGS) and T >= end - XF:
        pair, B = (s, SEGS[i + 1]), end
    elif i > 0 and T < s["start"] + XF:
        pair, B = (SEGS[i - 1], s), s["start"]
    if pair:
        A = pair[0]["fn"](T - pair[0]["start"])
        Bf = pair[1]["fn"](T - pair[1]["start"])
        p = (T - (B - XF)) / (2 * XF)
        a = np.where((TH < p)[..., None], Bf, A)
    else:
        a = s["fn"](T - s["start"])
    a = a * VIG
    a *= clamp(T / 0.5) * clamp((TOTAL - T) / 1.0)  # fade in from / out to black
    return np.clip(a, 0, 255).astype(np.uint8)


# ==========================================================================
# Sound: soft kalimba notes, wooden taps, gentle room echo
# ==========================================================================
NOTE = {"F3": 174.61, "G3": 196.00, "A3": 220.00, "B3": 246.94, "C3": 130.81, "C4": 261.63, "D4": 293.66,
        "E4": 329.63, "F4": 349.23, "G4": 392.00, "A4": 440.00, "C5": 523.25, "D5": 587.33, "E5": 659.25}
CHORDS = {"diwali": ["C4", "E4", "G4", "C5"], "kids": ["A3", "C4", "E4", "A4"], "chhath": ["F3", "A3", "C4", "F4"],
          "guru": ["G3", "B3", "D4", "G4"], "sport": ["C4", "E4", "G4", "C5"], "title": ["F3", "A3", "C4", "E4", "G4"],
          "end": ["C4", "G4", "E4"]}
BAR_NOTES = ["C4", "D4", "E4", "G4", "A4", "C5", "D5", "E5"]
TAP_NOTES = [349.23, 392.0, 440.0]


def kalimba(f, vol, dur=2.2):
    n = int(SR * dur)
    tt = np.arange(n) / SR
    s = (np.sin(2 * np.pi * f * tt) + 0.16 * np.sin(2 * np.pi * 2 * f * tt) * np.exp(-tt * 5)
         + 0.07 * np.sin(2 * np.pi * 5.4 * f * tt) * np.exp(-tt * 25))
    env = np.minimum(1, tt / 0.003) * np.exp(-tt * 2.6)
    env[-int(0.05 * SR):] *= np.linspace(1, 0, int(0.05 * SR))
    return (s * env * vol).astype(np.float32)


def tap(f, vol, seed):
    n = int(SR * 0.09)
    tt = np.arange(n) / SR
    s = np.sin(2 * np.pi * f * tt) * np.exp(-tt * 55) + 0.4 * np.sin(2 * np.pi * 1.5 * f * tt) * np.exp(-tt * 80)
    nz = np.convolve(np.random.default_rng(seed).standard_normal(n), np.ones(14) / 14, mode="same")
    s += 0.5 * nz * np.exp(-tt * 260)
    return (s * np.minimum(1, tt / 0.001) * vol).astype(np.float32)


def thump(vol, seed):
    n = int(SR * 0.6)
    tt = np.arange(n) / SR
    nz = np.convolve(np.random.default_rng(seed).standard_normal(n), np.ones(90) / 90, mode="same") * 6
    s = np.sin(2 * np.pi * (70 - 30 * tt) * tt) * np.exp(-tt * 9) + nz * np.exp(-tt * 7)
    return (s * np.minimum(1, tt / 0.004) * vol).astype(np.float32)


def comb(x, d, g):
    y = x.copy()
    for k in range(d, len(y), d):
        seg = y[k - d:k]
        y[k:k + d] += g * seg[:len(y[k:k + d])]
    return y


def build_audio():
    audio = np.zeros(int(SR * (TOTAL + 3)), np.float32)

    def add(t, sig):
        i = int(t * SR)
        if 0 <= i < len(audio):
            sig = sig[: len(audio) - i]
            audio[i:i + len(sig)] += sig

    rnd = random.Random(4)
    seed = 0
    for i, s in enumerate(SEGS):
        T0, name = s["start"], s["name"]
        if i > 0:  # pixels dissolving in: a soft rising arpeggio
            for k, nm in enumerate(CHORDS[name]):
                add(T0 - 0.36 + k * 0.13, kalimba(NOTE[nm], 0.30 - 0.03 * k))
        texts = []
        if name == "boot":
            for k, bt in enumerate(BAR_T):
                add(T0 + bt, kalimba(NOTE[BAR_NOTES[k]], 0.24))
        elif name in CAPTIONS:
            texts.append((CAPTIONS[name][0], CAP_T0 + 0.4, CAP_CPS))
            if name == "diwali":
                for b in BURSTS:
                    seed += 1
                    add(T0 + b.t0, thump(0.16, seed))
        elif name == "title":
            texts += [(L1, L1_T, L1_CPS), (L2, L2_T, L2_CPS)]
            for k, nm in enumerate(["C4", "E4", "G4", "C5", "E5"]):
                add(T0 + CHIME_T + k * 0.1, kalimba(NOTE[nm], 0.26, 3.0))
            for k, nm in enumerate(["G4", "E4", "C5", "G4"]):
                add(T0 + CHIME_T + 0.9 + k * 0.35, kalimba(NOTE[nm], 0.07))
        elif name == "end":
            texts.append((END_TXT, END_T, END_CPS))
            for k, nm in enumerate(["G4", "A4", "C5"]):
                add(T0 + ICON_T[k], kalimba(NOTE[nm], 0.22))
            for nm in ("C3", "G3", "C4", "E4"):
                add(T0 + 3.0, kalimba(NOTE[nm], 0.16, 3.5))
        for text, start, cps in texts:
            for bt in type_times(text, start, cps):
                seed += 1
                add(T0 + bt, tap(rnd.choice(TAP_NOTES), 0.17, seed))

    wet = sum(comb(audio, int(SR * dt), 0.7) for dt in (0.0297, 0.0371, 0.0411, 0.0437)) / 4
    out = audio + 0.35 * np.convolve(wet, np.ones(8) / 8, mode="same")
    n = np.arange(-50, 51)
    fc = 5000 / SR
    h = 2 * fc * np.sinc(2 * fc * n) * np.hamming(len(n))
    out = np.convolve(out, h / h.sum(), mode="same")[: int(SR * TOTAL)]
    out *= 0.8 / max(1e-6, np.abs(out).max())
    fi, fo = int(0.3 * SR), int(1.0 * SR)
    out[:fi] *= np.linspace(0, 1, fi)
    out[-fo:] *= np.linspace(1, 0, fo)
    return out


def write_wav(path, mono):
    pcm = (np.clip(mono, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(np.stack([pcm, pcm], axis=1).tobytes())


# ==========================================================================
# Main
# ==========================================================================
def main():
    if "--preview" in sys.argv:
        i = sys.argv.index("--preview")
        shots = [render(min(NFR - 1, round(float(x) * FPS))) for x in sys.argv[i + 1].split(",")]
        cols = 3
        sheet = Image.new("RGB", (cols * W * 2, math.ceil(len(shots) / cols) * H * 2))
        for k, fr in enumerate(shots):
            sheet.paste(Image.fromarray(fr).resize((W * 2, H * 2), Image.NEAREST), ((k % cols) * W * 2, (k // cols) * H * 2))
        sheet.save(sys.argv[i + 2])
        print("preview ->", sys.argv[i + 2])
        return
    if "--wav" in sys.argv:
        write_wav(sys.argv[sys.argv.index("--wav") + 1], build_audio())
        return
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "sfx.wav")
        write_wav(wav, build_audio())
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W * S}x{H * S}",
               "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "slow", "-crf", "18",
               "-tune", "animation", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
               "-movflags", "+faststart", OUT]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for f in range(NFR):
            p.stdin.write(np.repeat(np.repeat(render(f), S, 0), S, 1).tobytes())
            if f % 120 == 0:
                print(f"frame {f}/{NFR}", flush=True)
        p.stdin.close()
        if p.wait() != 0:
            sys.exit("ffmpeg failed")
    print("wrote", OUT, f"({TOTAL:.1f}s)")


if __name__ == "__main__":
    main()
