"""
RandBosara Presidential House  (est. MDCCCXLVII / 1847)
=======================================================

An original 19th-century Neoclassical presidential palace with a front garden,
generated entirely by this script. Palette: weathered ivory limestone, royal-blue
glazed-tile domes, gilded ribs and lettering, black wrought iron.

Works with Blender 4.2+ and 5.x (tested on 5.2 LTS).

Use it inside Blender
    Scripting workspace -> Open -> this file -> Run Script.
    The scene is built (takes ~1-2 min). Press F12 to render the active camera.
    Cameras: CAM_Hero, CAM_Gate, CAM_Aerial, CAM_Portico.

Use it headless
    blender -b -P randbosara_presidential_house.py -- \
        --save randbosara.blend --render renders/ --samples 128 --res 1920x1080 \
        --cams hero,gate,aerial,portico
"""

import bpy
import bmesh
import math
import os
import random
import sys
from math import sin, cos, pi, radians, atan2, hypot, sqrt, tan
from mathutils import Matrix, Vector, noise as mnoise

NAME = "RANDBOSARA PRESIDENTIAL HOUSE"
YEAR = "MDCCCXLVII"
SUN_ELEVATION = 9.0    # degrees above horizon (golden hour)
SUN_ROTATION = 128.0   # sky sun azimuth: direction (sin r, cos r) -> low sun in front-right of the palace
RNG = random.Random(1847)


# =============================================================================
#  Command line
# =============================================================================
def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    opts = {"render": None, "samples": "128", "res": "1920x1080", "save": None,
            "cams": "hero,gate,aerial,portico"}
    i = 0
    while i < len(argv):
        key = argv[i].lstrip("-")
        if key in opts and i + 1 < len(argv):
            opts[key] = argv[i + 1]
            i += 2
        else:
            i += 1
    return opts


# =============================================================================
#  Lightweight geometry container + primitives
# =============================================================================
class Geo:
    __slots__ = ("v", "f")

    def __init__(self, v=None, f=None):
        self.v = v if v is not None else []
        self.f = f if f is not None else []

    def add(self, other, m=None):
        o = len(self.v)
        if m is None:
            self.v.extend(other.v)
        else:
            self.v.extend([(m @ Vector(p))[:] for p in other.v])
        self.f.extend([tuple(i + o for i in face) for face in other.f])
        return self


def Tm(x, y, z):
    return Matrix.Translation((x, y, z))


def RZ(a):
    return Matrix.Rotation(a, 4, 'Z')


def RX(a):
    return Matrix.Rotation(a, 4, 'X')


def RY(a):
    return Matrix.Rotation(a, 4, 'Y')


def Sc(x, y=None, z=None):
    return Matrix.Diagonal((x, x if y is None else y, x if z is None else z, 1.0))


def box(x0, y0, z0, x1, y1, z1):
    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)
    z0, z1 = min(z0, z1), max(z0, z1)
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return Geo(v, f)


def boxc(cx, cy, z0, sx, sy, h):
    return box(cx - sx / 2, cy - sy / 2, z0, cx + sx / 2, cy + sy / 2, z0 + h)


def lathe(prof, seg=32, phase=0.0, flutes=0, flute_depth=0.0):
    """Revolve a profile [(r, z[, flute_weight])] around Z. Traverse the profile
    counter-clockwise in the (r, z) plane for outward normals."""
    v, f, rings = [], [], []
    for p in prof:
        r, z = p[0], p[1]
        w = p[2] if len(p) > 2 else 0.0
        if r < 1e-7:
            rings.append([len(v)] * seg)
            v.append((0.0, 0.0, z))
            continue
        idx = []
        for k in range(seg):
            a = phase + 2 * pi * k / seg
            rr = r
            if flutes and w > 0:
                s = abs(sin(a * flutes / 2))
                rr = r * (1 - flute_depth * w * (s ** 0.6))
            idx.append(len(v))
            v.append((rr * cos(a), rr * sin(a), z))
        rings.append(idx)
    for i in range(len(rings) - 1):
        A, B = rings[i], rings[i + 1]
        for k in range(seg):
            k1 = (k + 1) % seg
            q = []
            for x in (A[k], A[k1], B[k1], B[k]):
                if x not in q:
                    q.append(x)
            if len(q) >= 3:
                f.append(tuple(q))
    return Geo(v, f)


def cyl(r, z0, z1, seg=32):
    return lathe([(0, z0), (r, z0), (r, z1), (0, z1)], seg)


def sphere(r, seg=16, rings=10):
    prof = [(r * sin(pi * i / rings), -r * cos(pi * i / rings)) for i in range(rings + 1)]
    return lathe(prof, seg)


def ring(r_in, r_out, z0, z1, seg=64):
    return lathe([(r_in, z0), (r_out, z0), (r_out, z1), (r_in, z1), (r_in, z0)], seg)


def prism(pts, y0, y1):
    """Extrude a polygon [(x, z)] (CCW seen from -Y) between y0 (front) and y1."""
    n = len(pts)
    v = [(x, y0, z) for x, z in pts] + [(x, y1, z) for x, z in pts]
    f = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    for k in range(n):
        k1 = (k + 1) % n
        f.append((k, n + k, n + k1, k1))
    return Geo(v, f)


def arc(cx, cz, r, a0, a1, n):
    return [(cx + r * cos(a0 + (a1 - a0) * i / n), cz + r * sin(a0 + (a1 - a0) * i / n))
            for i in range(n + 1)]


def rib(prof, phi, w, h):
    """Rectangular rib swept along a (r, z) profile at azimuth phi."""
    v, f = [], []
    B = Vector((-sin(phi), cos(phi), 0))
    n = len(prof)
    for i, (r, z) in enumerate(prof):
        a, b = prof[max(i - 1, 0)], prof[min(i + 1, n - 1)]
        tr, tz = b[0] - a[0], b[1] - a[1]
        L = hypot(tr, tz) or 1.0
        tr, tz = tr / L, tz / L
        nr, nz = tz, -tr
        P = Vector((r * cos(phi), r * sin(phi), z))
        N = Vector((nr * cos(phi), nr * sin(phi), nz))
        for s, t in ((-1, 0), (1, 0), (1, 1), (-1, 1)):
            v.append((P + B * (s * w / 2) + N * (t * h))[:])
    for i in range(n - 1):
        a, b = 4 * i, 4 * (i + 1)
        for k in range(4):
            k1 = (k + 1) % 4
            f.append((a + k, b + k, b + k1, a + k1))
    f.append((0, 1, 2, 3))
    e = 4 * (n - 1)
    f.append((e + 3, e + 2, e + 1, e))
    return Geo(v, f)


def noisy(geo, amp, freq, seed=0.0):
    """Displace vertices radially from their centroid using multi-octave noise."""
    if not geo.v:
        return geo
    c = Vector((sum(p[0] for p in geo.v), sum(p[1] for p in geo.v),
                sum(p[2] for p in geo.v))) / len(geo.v)
    off = Vector((seed * 13.1, seed * 7.7, seed * 3.3))
    out = []
    for p in geo.v:
        P = Vector(p)
        d = P - c
        L = d.length or 1.0
        q = P * freq + off
        n = mnoise.noise(q) * 0.65 + mnoise.noise(q * 2.7) * 0.25 + mnoise.noise(q * 7.1) * 0.1
        out.append((P + d / L * (n * amp))[:])
    geo.v = out
    return geo


# reusable profiles ------------------------------------------------------------
BALUSTER = [(0, 0), (0.075, 0), (0.075, 0.07), (0.06, 0.09), (0.05, 0.12), (0.085, 0.25),
            (0.097, 0.32), (0.083, 0.40), (0.046, 0.50), (0.036, 0.56), (0.05, 0.60),
            (0.062, 0.625), (0.078, 0.65), (0.078, 0.72), (0, 0.72)]
URN = [(0, 0), (0.2, 0), (0.2, 0.08), (0.12, 0.12), (0.09, 0.2), (0.14, 0.28), (0.26, 0.42),
       (0.3, 0.55), (0.27, 0.68), (0.18, 0.75), (0.2, 0.8), (0.23, 0.83), (0.12, 0.88),
       (0.08, 0.95), (0.1, 1.0), (0.06, 1.05), (0, 1.1)]
BALUSTER_GEO = lathe(BALUSTER, 12)
URN_GEO = lathe(URN, 24)
LEAF_GEO = sphere(1.0, 8, 6)


# =============================================================================
#  Builder: merges geometry per material/object; walls with window cutters
# =============================================================================
class Builder:
    def __init__(self):
        self.geo, self.attr, self.mat, self.origin = {}, {}, {}, {}

    def add(self, mat, geo, m=None, wid=0.0, obj=None, origin=None):
        key = obj or mat
        if key not in self.geo:
            self.geo[key], self.attr[key], self.mat[key] = Geo(), [], mat
            self.origin[key] = origin or (0, 0, 0)
        self.geo[key].add(geo, m)
        self.attr[key].extend([wid] * len(geo.f))


class Wall:
    def __init__(self, name, mat, geo, smooth=False):
        self.name, self.mat, self.geo, self.cut, self.smooth = name, mat, geo, Geo(), smooth


B = Builder()
WALLS = []


def wall(name, mat, geo, smooth=False):
    w = Wall(name, mat, geo, smooth)
    WALLS.append(w)
    return w


# =============================================================================
#  Architectural elements (local facade frame: x along wall, +y INTO the wall,
#  z up; the wall face is the plane y = 0)
# =============================================================================
class Facade:
    def __init__(self, frame, wall_obj):
        self.F = frame
        self.w = wall_obj

    def put(self, mat, geo, wid=0.0):
        B.add(mat, geo, self.F, wid)

    def cut(self, geo):
        self.w.cut.add(geo, self.F)

    def _glazing(self, x0, x1, z0, z1, arch_r=0.0, cols=3, rows=4):
        wid = RNG.random()
        w, h = x1 - x0, z1 - z0
        if arch_r > 0:
            pts = [(x0, z0), (x1, z0)] + arc((x0 + x1) / 2, z1 - arch_r, arch_r, 0, pi, 14)[0:]
            self.put("glass", prism(pts[:2] + pts[2:], 0.28, 0.30), wid)
        else:
            self.put("glass", box(x0, 0.28, z0, x1, 0.30, z1), wid)
        t = 0.07
        rect_top = z1 - arch_r if arch_r > 0 else z1
        # frame
        self.put("sash", box(x0, 0.2, z0, x0 + t, 0.28, rect_top))
        self.put("sash", box(x1 - t, 0.2, z0, x1, 0.28, rect_top))
        self.put("sash", box(x0, 0.2, z0, x1, 0.28, z0 + t))
        if arch_r <= 0:
            self.put("sash", box(x0, 0.2, z1 - t, x1, 0.28, z1))
        # glazing bars (6-over-6 / 9-over-9 Georgian sashes)
        for c in range(1, cols):
            xx = x0 + w * c / cols
            self.put("sash", box(xx - 0.022, 0.24, z0, xx + 0.022, 0.28, rect_top))
        for r in range(1, rows):
            zz = z0 + (rect_top - z0) * r / rows
            th = 0.05 if r == rows // 2 else 0.022
            self.put("sash", box(x0, 0.24, zz - th, x1, 0.28, zz + th))
        if arch_r > 0:
            cx, cz = (x0 + x1) / 2, rect_top
            self.put("sash", box(x0, 0.24, cz - 0.04, x1, 0.28, cz + 0.04))
            for k in range(1, 4):
                a = pi * k / 4
                m = Tm(cx, 0, cz) @ RY(-(a - pi / 2)) @ Tm(0, 0, arch_r / 2)
                B.add("sash", box(-0.02, 0.24, -arch_r / 2, 0.02, 0.28, arch_r / 2), self.F @ m)

    def rect_window(self, u, sill, w, h, hood="tri", surround=True, apron=False, rows=4):
        x0, x1, z0, z1 = u - w / 2, u + w / 2, sill, sill + h
        self.cut(box(x0, -0.6, z0, x1, 0.32, z1))
        self._glazing(x0, x1, z0, z1, rows=rows)
        s = 0.26
        if surround:
            self.put("trim", box(x0 - s, -0.12, z0, x0, 0, z1 + s))
            self.put("trim", box(x1, -0.12, z0, x1 + s, 0, z1 + s))
            self.put("trim", box(x0 - s, -0.12, z1, x1 + s, 0, z1 + s))
            # inner fillet of the architrave
            self.put("trim", box(x0 - 0.06, -0.16, z0, x0, 0, z1 + 0.06))
            self.put("trim", box(x1, -0.16, z0, x1 + 0.06, 0, z1 + 0.06))
            self.put("trim", box(x0 - 0.06, -0.16, z1, x1 + 0.06, 0, z1 + 0.06))
        # sill with small consoles
        self.put("trim", box(x0 - s - 0.12, -0.24, z0 - 0.16, x1 + s + 0.12, 0, z0))
        for xx in (x0 - s + 0.02, x1 + s - 0.18):
            self.put("trim", box(xx, -0.18, z0 - 0.42, xx + 0.16, 0, z0 - 0.16))
        if apron:
            self.put("trim", box(x0, -0.06, z0 - 0.95, x1, 0, z0 - 0.2))
            for k in range(5):
                bx = x0 + 0.18 + (w - 0.36) * k / 4
                B.add("trim", BALUSTER_GEO, self.F @ Tm(bx, -0.1, z0 - 0.92) @ Sc(0.8, 0.8, 0.95))
        zt = z1 + (s if surround else 0)
        if hood in ("tri", "seg", "cornice"):
            # frieze + cornice
            self.put("trim", box(x0 - s, -0.08, zt, x1 + s, 0, zt + 0.3))
            self.put("trim", box(x0 - s - 0.16, -0.36, zt + 0.3, x1 + s + 0.16, 0, zt + 0.44))
            # console brackets
            for xx in (x0 - s - 0.12, x1 + s - 0.06):
                self.put("trim", box(xx, -0.3, zt - 0.55, xx + 0.18, 0, zt + 0.3))
            if hood == "tri":
                hw = w / 2 + s + 0.16
                pts = [(u - hw, zt + 0.44), (u + hw, zt + 0.44), (u, zt + 0.44 + hw * 0.36)]
                self.put("trim", prism(pts, -0.34, 0))
            elif hood == "seg":
                hw = w / 2 + s + 0.16
                rise = hw * 0.32
                R = (hw * hw + rise * rise) / (2 * rise)
                a0 = math.asin(hw / R)
                pts = arc(u, zt + 0.44 + rise - R, R, pi / 2 - a0, pi / 2 + a0, 12)
                pts = [(u + hw, zt + 0.44)] + pts[1:-1] + [(u - hw, zt + 0.44)]
                self.put("trim", prism(pts, -0.34, 0))

    def arch_window(self, u, sill, w, h, archivolt=True, keystone=True, depth=0.32, glaze=True):
        x0, x1, z0, z1 = u - w / 2, u + w / 2, sill, sill + h
        r = w / 2
        zc = z1 - r
        self.cut(box(x0, -0.6, z0, x1, depth, zc))
        self.cut(Geo().add(cyl(r, -0.6, depth, 28), Tm(u, 0, zc) @ RX(-pi / 2)))
        if glaze:
            self._glazing(x0, x1, z0, z1, arch_r=r, cols=2, rows=4)
        if archivolt:
            R2 = r + 0.32
            pts = arc(u, zc, R2, 0, pi, 18) + arc(u, zc, r, pi, 0, 18)
            self.put("trim", prism(pts, -0.12, 0))
            self.put("trim", box(x0 - 0.32, -0.14, zc - 0.12, x0, 0, zc))
            self.put("trim", box(x1, -0.14, zc - 0.12, x1 + 0.32, 0, zc))
        if keystone:
            kp = [(u - 0.2, z1 - 0.08), (u + 0.2, z1 - 0.08), (u + 0.3, z1 + 0.5), (u - 0.3, z1 + 0.5)]
            self.put("trim", prism(kp, -0.22, 0))
        self.put("trim", box(x0 - 0.25, -0.22, z0 - 0.14, x1 + 0.25, 0, z0))

    def door(self, u, w, h, z0):
        r = w / 2
        zc = z0 + h - r
        self.cut(box(u - r, -0.6, z0, u + r, 0.85, zc))
        self.cut(Geo().add(cyl(r, -0.6, 0.85, 32), Tm(u, 0, zc) @ RX(-pi / 2)))
        # double doors (painted panelled oak) + fanlight
        for side in (-1, 1):
            xa, xb = (u - r, u - 0.01) if side < 0 else (u + 0.01, u + r)
            self.put("door", box(xa, 0.78, z0, xb, 0.84, zc - 0.25))
            for pz0, pz1 in ((z0 + 0.3, z0 + 1.6), (z0 + 1.9, zc - 0.55)):
                self.put("door", box(xa + 0.18, 0.73, pz0, xb - 0.18, 0.78, pz1))
            self.put("gold", Geo().add(sphere(0.06, 10, 6), Tm(u + side * 0.22, 0.7, z0 + 1.75)))
        self.put("door", box(u - r, 0.7, zc - 0.25, u + r, 0.84, zc - 0.05))
        pts = [(u - r, zc - 0.05), (u + r, zc - 0.05)] + arc(u, zc - 0.05, r, 0, pi, 18)[1:-1]
        self.put("glass", prism(pts, 0.8, 0.82), 0.9)
        for k in range(1, 8):
            a = pi * k / 8
            m = Tm(u, 0, zc - 0.05) @ RY(-(a - pi / 2)) @ Tm(0, 0, r / 2)
            B.add("gold", box(-0.025, 0.76, -r / 2, 0.025, 0.8, r / 2), self.F @ m)
        # surround: archivolt, keystone, entablature hood on consoles
        pts = arc(u, zc, r + 0.45, 0, pi, 22) + arc(u, zc, r, pi, 0, 22)
        self.put("trim", prism(pts, -0.16, 0))
        for xs in (u - r - 0.45, u + r):
            self.put("trim", box(xs, -0.16, z0, xs + 0.45, 0, zc))
            self.put("trim", box(xs - 0.05, -0.22, z0, xs + 0.5, 0, z0 + 0.4))
        kp = [(u - 0.28, z0 + h - 0.1), (u + 0.28, z0 + h - 0.1), (u + 0.4, z0 + h + 0.7), (u - 0.4, z0 + h + 0.7)]
        self.put("trim", prism(kp, -0.3, 0))

    def pilaster(self, u, z0, z1, w=0.8, d=0.18, capital=True):
        self.put("trim", box(u - w / 2, -d, z0, u + w / 2, 0, z1))
        self.put("trim", box(u - w / 2 - 0.08, -d - 0.08, z0, u + w / 2 + 0.08, 0, z0 + 0.35))
        if capital:
            self.put("trim", box(u - w / 2 - 0.06, -d - 0.06, z1 - 0.5, u + w / 2 + 0.06, 0, z1 - 0.38))
            self.put("trim", box(u - w / 2 - 0.12, -d - 0.12, z1 - 0.16, u + w / 2 + 0.12, 0, z1))
            # stylised acanthus band
            for k in range(3):
                lx = u - w / 2 + w * (k + 0.5) / 3
                B.add("trim", LEAF_GEO, self.F @ Tm(lx, -d - 0.02, z1 - 0.3) @ RX(0.25) @ Sc(0.11, 0.05, 0.2))

    def balustrade(self, u0, u1, z0, h=1.1, urns=True, pitch=3.4, urn_mat="trim"):
        L = u1 - u0
        self.put("trim", box(u0, -0.28, z0, u1, 0.28, z0 + 0.18))
        self.put("trim", box(u0, -0.3, z0 + h - 0.16, u1, 0.3, z0 + h))
        self.put("trim", box(u0, -0.26, z0 + h - 0.2, u1, 0.26, z0 + h - 0.16))
        n_ped = max(1, round(L / pitch))
        peds = [u0 + 0.3 + (L - 0.6) * i / n_ped for i in range(n_ped + 1)]
        for p in peds:
            self.put("trim", box(p - 0.3, -0.32, z0, p + 0.3, 0.32, z0 + h + 0.06))
            self.put("trim", box(p - 0.34, -0.36, z0 + h - 0.04, p + 0.34, 0.36, z0 + h + 0.1))
            if urns:
                B.add(urn_mat, URN_GEO, self.F @ Tm(p, 0, z0 + h + 0.1) @ Sc(0.9))
        for a, b in zip(peds[:-1], peds[1:]):
            span = (b - 0.3) - (a + 0.3)
            n = max(1, int(span / 0.3))
            for i in range(n):
                bx = a + 0.3 + span * (i + 0.5) / n
                self.put("trim", box(bx - 0.08, -0.08, z0 + 0.18, bx + 0.08, 0.08, z0 + 0.22))
                B.add("trim", BALUSTER_GEO, self.F @ Tm(bx, 0, z0 + 0.2) @ Sc(1, 1, (h - 0.4) / 0.72))


def frame_for(face, coord):
    """Facade frame. face: '-y' (front), '+x', '-x'. coord: plane offset."""
    if face == "-y":
        return Tm(0, coord, 0)
    if face == "+x":
        return Tm(coord, 0, 0) @ RZ(pi / 2)
    if face == "-x":
        return Tm(coord, 0, 0) @ RZ(-pi / 2)
    if face == "+y":
        return Tm(0, coord, 0) @ RZ(pi)
    raise ValueError(face)


def u_of(face, x, y):
    return {"-y": x, "+x": y, "-x": -y, "+y": -x}[face]


def column(x, y, z0, H, D, seg=96, flutes=20, mat="trim", leaves=True):
    r = D / 2
    pl = 0.16 * D
    cap_h = 1.05 * D
    shaft0, shaft1 = pl + 0.4 * D, H - cap_h
    rt = r * 0.84
    prof = [(0, pl), (0.62 * D, pl)]
    prof += [(0.6 * D + 0.09 * D * cos(t), pl + 0.09 * D + 0.09 * D * sin(t))
             for t in [(-pi / 2) + pi * i / 6 for i in range(7)]]
    prof += [(0.54 * D, pl + 0.2 * D), (0.52 * D, pl + 0.25 * D), (0.56 * D, pl + 0.28 * D),
             (0.56 * D, pl + 0.32 * D), (0.51 * D, pl + 0.35 * D)]
    n = 26
    for i in range(n + 1):
        t = i / n
        z = shaft0 + (shaft1 - shaft0) * t
        e = r * (1 - 0.16 * max(0.0, (t - 0.3) / 0.7) ** 1.4)
        fw = min(1.0, t / 0.04, (1 - t) / 0.04) if 0 < t < 1 else 0.0
        prof.append((e, z, max(0.0, fw)))
    prof += [(rt + 0.05 * D, shaft1 + 0.03 * D), (rt + 0.05 * D, shaft1 + 0.08 * D), (rt, shaft1 + 0.1 * D)]
    for i in range(1, 9):
        t = i / 8
        prof.append((rt + (0.64 * D - rt) * t ** 2.2, shaft1 + 0.1 * D + (cap_h - 0.28 * D) * t))
    prof.append((0, H - 0.18 * D))
    g = Geo()
    g.add(lathe(prof, seg, flutes=flutes, flute_depth=0.045))
    g.add(box(-0.7 * D, -0.7 * D, 0, 0.7 * D, 0.7 * D, pl))
    g.add(box(-0.72 * D, -0.72 * D, H - 0.18 * D, 0.72 * D, 0.72 * D, H - 0.04 * D))
    g.add(box(-0.66 * D, -0.66 * D, H - 0.04 * D, 0.66 * D, 0.66 * D, H))
    if leaves:
        for row, (zf, hh, tilt, rad) in enumerate(((0.32, 0.26, 0.35, 0.92), (0.55, 0.3, 0.45, 1.05))):
            for k in range(8):
                a = 2 * pi * (k + 0.5 * row) / 8
                m = RZ(a) @ Tm(rt * rad, 0, shaft1 + cap_h * zf) @ RY(tilt) @ Sc(0.07 * D, 0.13 * D, hh * D)
                g.add(LEAF_GEO, m)
        for k in range(4):
            a = pi / 4 + k * pi / 2
            g.add(sphere(0.12 * D, 10, 6), RZ(a) @ Tm(0.78 * D, 0, H - 0.3 * D))
    B.add(mat, g, Tm(x, y, z0))


def entablature(x0, x1, y0, y1, z0, faces=("-y", "+x", "-x"), dentils=True):
    layers = [(0.0, 0.22, 0.04), (0.22, 0.45, 0.08), (0.45, 0.5, 0.12), (0.5, 1.2, 0.02),
              (1.2, 1.32, 0.18), (1.32, 1.5, 0.2), (1.5, 1.58, 0.5), (1.58, 1.72, 0.95),
              (1.72, 1.8, 1.0)]
    for a, b, e in layers:
        B.add("trim", box(x0 - e, y0 - e, z0 + a, x1 + e, y1 + e, z0 + b))
    if not dentils:
        return
    for face in faces:
        if face == "-y":
            n = int((x1 - x0 + 0.4) / 0.3)
            for i in range(n):
                x = x0 - 0.2 + 0.15 + i * 0.3
                B.add("trim", box(x - 0.07, y0 - 0.42, z0 + 1.32, x + 0.07, y0, z0 + 1.5))
        else:
            n = int((y1 - y0 + 0.4) / 0.3)
            xs = x1 if face == "+x" else x0
            sgn = 1 if face == "+x" else -1
            for i in range(n):
                y = y0 - 0.2 + 0.15 + i * 0.3
                B.add("trim", box(xs, y - 0.07, z0 + 1.32, xs + sgn * 0.42, y + 0.07, z0 + 1.5))


def quoins(X, Y, sx, sy, z0, z1):
    z, i = z0, 0
    while z + 0.5 <= z1:
        lf, ls = (1.1, 0.6) if i % 2 == 0 else (0.6, 1.1)
        B.add("trim", box(X - sx * lf, Y + sy * 0.07, z, X + sx * 0.07, Y - sy * ls, z + 0.52))
        z += 0.6
        i += 1


def chimney(x, y, z0, h=3.2):
    B.add("ashlar", box(x - 0.6, y - 1.1, z0, x + 0.6, y + 1.1, z0 + h))
    B.add("trim", box(x - 0.72, y - 1.22, z0 + h - 0.35, x + 0.72, y + 1.22, z0 + h - 0.15))
    B.add("trim", box(x - 0.66, y - 1.16, z0 + h - 0.15, x + 0.66, y + 1.16, z0 + h))
    for k in (-0.65, 0, 0.65):
        B.add("terracotta", lathe([(0, 0), (0.17, 0), (0.15, 0.5), (0.18, 0.62), (0.13, 0.66),
                                   (0.13, 0.6), (0, 0.6)], 12), Tm(x, y + k, z0 + h))


def urn(x, y, z, s=1.0, mat="trim"):
    B.add(mat, URN_GEO, Tm(x, y, z) @ Sc(s))


# =============================================================================
#  The palace
# =============================================================================
PL, G_TOP, PN0, PN_TOP, ENT_TOP = 2.0, 7.5, 7.9, 14.5, 16.3
MAIN_TOP = 19.0
PAV_TOP = 18.5


def podium(x0, x1, y0, y1):
    B.add("trim", box(x0 - 0.45, y0 - 0.45, 0, x1 + 0.45, y1 + 0.45, 0.35))
    B.add("trim", box(x0 - 0.3, y0 - 0.3, 0.35, x1 + 0.3, y1 + 0.3, 1.75))
    B.add("trim", box(x0 - 0.42, y0 - 0.42, 1.75, x1 + 0.42, y1 + 0.42, 1.88))
    B.add("trim", box(x0 - 0.36, y0 - 0.36, 1.88, x1 + 0.36, y1 + 0.36, 2.0))


def block(name, x0, x1, y0, y1, top, attic=False):
    podium(x0, x1, y0, y1)
    g = wall(name + "_ground", "rustic", box(x0, y0, PL, x1, y1, G_TOP))
    u = wall(name + "_upper", "ashlar", box(x0, y0, G_TOP, x1, y1, top))
    B.add("trim", box(x0 - 0.16, y0 - 0.16, G_TOP, x1 + 0.16, y1 + 0.16, PN0 - 0.08))
    B.add("trim", box(x0 - 0.24, y0 - 0.24, PN0 - 0.08, x1 + 0.24, y1 + 0.24, PN0))
    entablature(x0, x1, y0, y1, PN_TOP)
    return g, u


def build_palace():
    # ---------------------------------------------------------------- main block
    mg, mu = block("Main", -24, 24, -14, 14, MAIN_TOP)
    fg, fu = Facade(frame_for("-y", -14), mg), Facade(frame_for("-y", -14), mu)
    for s in (-1, 1):
        for i, x in enumerate((14.5, 18.0, 21.5)):
            u = s * x
            fg.arch_window(u, 3.0, 1.7, 3.7)
            fu.rect_window(u, 8.75, 1.8, 3.7, hood="tri" if i == 1 else "seg", apron=True)
            fu.rect_window(u, 17.0, 1.35, 1.2, hood=None, rows=2)
        for x in (12.75, 16.25, 19.75):
            fu.pilaster(s * x, PN0, PN_TOP, w=0.85)
            fu.pilaster(s * x, ENT_TOP, MAIN_TOP, w=0.7, d=0.1, capital=False)
        fu.pilaster(s * 23.55, PN0, PN_TOP, w=0.9)
        # under the portico
        for x in (4.0, 8.0):
            fg.arch_window(s * x, 3.0, 1.6, 3.5)
            fu.rect_window(s * x, 8.75, 1.7, 3.6, hood="tri")
        for x in (2.0, 6.0, 10.0):
            fu.pilaster(s * x, PN0, PN_TOP, w=0.9, d=0.2)
            fg.pilaster(s * x, PL, G_TOP, w=0.9, d=0.2, capital=False)
        quoins(s * 24, -14, s, -1, ENT_TOP + 0.05, MAIN_TOP - 0.1)
        # sides of the main block (front part, visible beside the wings)
        face = "+x" if s > 0 else "-x"
        sg, su = Facade(frame_for(face, s * 24), mg), Facade(frame_for(face, s * 24), mu)
        uu = u_of(face, s * 24, -11.5)
        sg.arch_window(uu, 3.0, 1.6, 3.6)
        su.rect_window(uu, 8.75, 1.7, 3.6, hood="seg")
        su.rect_window(uu, 17.0, 1.3, 1.2, hood=None, rows=2)
    fg.door(0, 3.0, 5.2, PL)
    fu.rect_window(0, 8.85, 2.3, 4.0, hood="seg", apron=False)
    # attic cornice, balustrade, lead roof
    B.add("trim", box(-24.35, -14.35, MAIN_TOP, 24.35, 14.35, MAIN_TOP + 0.35))
    B.add("lead", box(-23.8, -13.8, MAIN_TOP + 0.35, 23.8, 13.8, MAIN_TOP + 0.4))
    top = MAIN_TOP + 0.35
    Facade(frame_for("-y", -14), mu).balustrade(-24, -11.8, top)
    Facade(frame_for("-y", -14), mu).balustrade(11.8, 24, top)
    for s in (-1, 1):
        face = "+x" if s > 0 else "-x"
        Facade(frame_for(face, s * 24), mu).balustrade(-14, 14, top, urns=True)
    for (x, y) in ((-16, 8), (16, 8), (-16, -8), (16, -8), (-8, 11), (8, 11)):
        chimney(x, y, top + 0.05)

    # ---------------------------------------------------------------- portico
    B.add("trim", box(-11.8, -22.9, 0, 11.8, -14, 1.88))
    B.add("trim", box(-12.0, -23.1, 0, 12.0, -14, 0.35))
    B.add("trim", box(-11.95, -23.05, 1.75, 11.95, -14, 1.88))
    B.add("trim", box(-11.9, -23.0, 1.88, 11.9, -14, PL))
    nst, rise = 12, PL / 12
    for j in range(nst - 1):
        B.add("trim", box(-10.8, -23.0 - (nst - 1 - j) * 0.42, 0, 10.8, -22.9, (j + 1) * rise))
    stair_front = -23.0 - (nst - 1) * 0.42
    for s in (-1, 1):
        B.add("trim", box(s * 10.8, stair_front - 0.2, 0, s * 12.2, -22.9, 2.3))
        B.add("trim", box(s * 10.7, stair_front - 0.3, 2.3, s * 12.3, -22.8, 2.45))
        B.add("trim", box(s * 10.55, stair_front - 0.6, 0, s * 12.45, stair_front + 1.3, 2.9))
        B.add("trim", box(s * 10.45, stair_front - 0.7, 2.9, s * 12.55, stair_front + 1.4, 3.1))
        candelabra(s * 11.5, stair_front + 0.35, 3.1)
    H, D = PN_TOP - PL, 1.3
    for x in (-10, -6, -2, 2, 6, 10):
        column(x, -21.6, PL, H, D, seg=160, flutes=20)
    for s in (-1, 1):
        column(s * 10, -17.8, PL, H, D, seg=160, flutes=20)
    entablature(-10.6, 10.6, -22.2, -14.0, PN_TOP, faces=("-y", "+x", "-x"))
    # coffered ceiling
    for k in range(11):
        x = -10.2 + k * 2.04
        B.add("trim", box(x - 0.14, -21.9, PN_TOP - 0.32, x + 0.14, -14.0, PN_TOP))
    for k in range(5):
        y = -21.9 + k * 1.97
        B.add("trim", box(-10.3, y - 0.14, PN_TOP - 0.32, 10.3, y + 0.14, PN_TOP))
    # pediment
    ta = 0.29
    zb = ENT_TOP
    apex_b = zb + 11.6 * ta
    B.add("ashlar", prism([(-11.6, zb), (11.6, zb), (0, apex_b)], -21.95, -14.0))
    t = 0.66
    left = [(-11.6, zb - 0.02), (0, apex_b - 0.02), (0, apex_b + t), (-11.6, zb + t)]
    right = [(0, apex_b - 0.02), (11.6, zb - 0.02), (11.6, zb + t), (0, apex_b + t)]
    B.add("trim", prism(left, -23.2, -14.0))
    B.add("trim", prism(right, -23.2, -14.0))
    # dentils along the rakes
    for i in range(36):
        x = -11.2 + i * (11.0 / 36)
        z = zb + (11.6 - abs(x)) * ta
        for sx in (1, -1):
            B.add("trim", box(sx * x - 0.06, -22.5, z - 0.14, sx * x + 0.06, -21.95, z))
    rt = 0.22
    B.add("roof_blue", prism([(-11.75, zb + t), (0, apex_b + t), (0, apex_b + t + rt), (-11.75, zb + t + rt)],
                             -23.15, -14.0), obj="PorticoRoof")
    B.add("roof_blue", prism([(0, apex_b + t), (11.75, zb + t), (11.75, zb + t + rt), (0, apex_b + t + rt)],
                             -23.15, -14.0), obj="PorticoRoof")
    # tympanum emblem: gilded sunburst with laurel
    ex, ey, ez = 0, -22.0, zb + 1.55
    B.add("gold", Geo().add(lathe([(0, 0), (0.9, 0), (0.95, 0.06), (0.9, 0.14), (0.4, 0.2), (0, 0.22)], 48),
                            Tm(ex, ey, ez) @ RX(pi / 2)))
    for k in range(32):
        a = 2 * pi * k / 32
        L = 0.5 if k % 2 == 0 else 0.3
        m = Tm(ex, ey + 0.02, ez) @ RY(-a) @ Tm(1.0 + L / 2, 0, 0)
        B.add("gold", box(-L / 2, -0.06, -0.035, L / 2, 0.0, 0.035), m)
    for sx in (-1, 1):
        for i in range(16):
            t2 = i / 15
            x = sx * (1.3 + 4.6 * t2)
            z = ez - 0.85 + 0.75 * sin(t2 * pi * 0.85) - 0.25 * t2
            for side in (-1, 1):
                ang = sx * (0.6 + 0.4 * side)
                B.add("trim", LEAF_GEO, Tm(x, ey - 0.05, z + side * 0.16) @ RY(ang) @ Sc(0.26, 0.07, 0.1))
    # acroteria
    urn(0, -22.9, apex_b + t + rt - 0.05, 1.6, "gold")
    for sx in (-1, 1):
        B.add("trim", box(sx * 11.6 - 0.45, -23.1, zb + t, sx * 11.6 + 0.45, -22.2, zb + t + 0.5))
        urn(sx * 11.6, -22.65, zb + t + 0.5, 1.3, "gold")
    # hanging portico lantern
    B.add("iron", cyl(0.025, 11.6, PN_TOP - 0.32, 8), Tm(0, -18.0, 0))
    lantern(0, -18.0, 10.2, 1.4)

    # ---------------------------------------------------------------- dome
    build_dome(0, 2.0, MAIN_TOP + 0.4)

    # ---------------------------------------------------------------- wings
    for s in (-1, 1):
        x0, x1 = (24, 46) if s > 0 else (-46, -24)
        wg, wu = block("Wing%+d" % s, x0, x1, -9, 9, ENT_TOP)
        fg2, fu2 = Facade(frame_for("-y", -9), wg), Facade(frame_for("-y", -9), wu)
        for k in range(6):
            u = s * (25.75 + 3.5 * k)
            fg2.arch_window(u, 3.0, 1.6, 3.5)
            fu2.rect_window(u, 8.8, 1.7, 3.5, hood="cornice" if k % 2 == 0 else "tri", apron=False)
        for k in range(5):
            fu2.pilaster(s * (27.5 + 3.5 * k), PN0, PN_TOP, w=0.75)
        Facade(frame_for("-y", -9), wu).balustrade(min(x0, x1), max(x0, x1), ENT_TOP, pitch=3.5)
        hip_roof(min(x0, x1) + 0.6, max(x0, x1) - 0.6, -8.4, 8.4, ENT_TOP, 2.6, "WingRoof%+d" % s)
        for xx in (30, 40):
            chimney(s * xx, 2.5, ENT_TOP + 1.2, 3.2)

    # ---------------------------------------------------------------- pavilions
    for s in (-1, 1):
        x0, x1 = (46, 58) if s > 0 else (-58, -46)
        pg, pu = block("Pavilion%+d" % s, x0, x1, -13, 9, PAV_TOP)
        fg3, fu3 = Facade(frame_for("-y", -13), pg), Facade(frame_for("-y", -13), pu)
        for x, kind in ((48.3, "w"), (52, "d"), (55.7, "w")):
            u = s * x
            if kind == "d":
                fg3.arch_window(u, PL + 0.02, 2.2, 4.5, depth=0.6)
                fu3.arch_window(u, 8.7, 2.0, 4.6)
                fu3.balustrade(u - 1.5, u + 1.5, 8.0, h=0.62, urns=False, pitch=3.0)
            else:
                fg3.arch_window(u, 3.0, 1.6, 3.6)
                fu3.rect_window(u, 8.8, 1.6, 3.6, hood="tri")
            fu3.rect_window(u, 16.95, 1.3, 1.0, hood=None, rows=2)
        for x in (50.2, 53.8):
            column(s * x, -13.25, PN0, PN_TOP - PN0, 0.85, seg=96, flutes=20)
        for x in (46.5, 57.5):
            fu3.pilaster(s * x, PN0, PN_TOP, w=0.8, d=0.2)
        for X in (x0, x1):
            sx = 1 if X == max(x0, x1) else -1
            quoins(X, -13, sx, -1, ENT_TOP + 0.05, PAV_TOP - 0.1)
        # outer side facade
        face = "+x" if s > 0 else "-x"
        X = s * 58
        sg3, su3 = Facade(frame_for(face, X), pg), Facade(frame_for(face, X), pu)
        for yy in (-10, -6, -2, 2, 6):
            u = u_of(face, X, yy)
            sg3.arch_window(u, 3.0, 1.6, 3.5)
            su3.rect_window(u, 8.8, 1.7, 3.5, hood="tri" if yy in (-6, 2) else "cornice")
            su3.rect_window(u, 16.95, 1.3, 1.0, hood=None, rows=2)
        quoins(X, 9, s, 1, PN0, PN_TOP - 0.1)
        # attic cornice + balustrade + imperial dome
        B.add("trim", box(min(x0, x1) - 0.35, -13.35, PAV_TOP, max(x0, x1) + 0.35, 9.35, PAV_TOP + 0.35))
        B.add("lead", box(min(x0, x1) - 0.1, -13.1, PAV_TOP + 0.35, max(x0, x1) + 0.1, 9.1, PAV_TOP + 0.4))
        zt = PAV_TOP + 0.35
        Facade(frame_for("-y", -13), pu).balustrade(min(x0, x1), max(x0, x1), zt, pitch=3.0)
        ua, ub = sorted((u_of(face, X, -13), u_of(face, X, 9)))
        Facade(frame_for(face, X), pu).balustrade(ua, ub, zt, pitch=3.6)
        imperial_dome(s * 52, -2.0, zt + 0.05, s)
        chimney(s * 56, 6.0, zt + 0.05, 2.6)


def hip_roof(x0, x1, y0, y1, z0, h, name):
    w, d = x1 - x0, y1 - y0
    inset = min(w, d) / 2
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    if w >= d:
        v += [(x0 + inset, (y0 + y1) / 2, z0 + h), (x1 - inset, (y0 + y1) / 2, z0 + h)]
        f = [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4), (0, 3, 2, 1)]
    else:
        v += [((x0 + x1) / 2, y0 + inset, z0 + h), ((x0 + x1) / 2, y1 - inset, z0 + h)]
        f = [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5), (0, 3, 2, 1)]
    B.add("slate", Geo(v, f), obj=name)
    # lead ridge rolls
    if w >= d:
        B.add("lead", Geo().add(cyl(0.08, 0, w - 2 * inset, 8), Tm(x0 + inset, (y0 + y1) / 2, z0 + h) @ RY(pi / 2)))


def build_dome(cx, cy, z0):
    O = Tm(cx, cy, 0)
    # stepped base
    B.add("trim", Geo().add(lathe([(0, z0), (11.0, z0), (11.0, z0 + 0.5), (10.7, z0 + 0.5), (10.7, z0 + 1.05),
                                   (10.85, z0 + 1.05), (10.85, z0 + 1.2), (0, z0 + 1.2)], 96), O))
    zd = z0 + 1.2
    drum_h = 7.0
    drum = wall("Drum", "ashlar", Geo().add(cyl(8.0, zd, zd + drum_h, 128), O), smooth=True)
    n = 16
    for k in range(n):
        a = 2 * pi * k / n
        column(cx + 9.7 * cos(a), cy + 9.7 * sin(a), zd, drum_h, 0.8, seg=64, flutes=16)
        aw = a + pi / n
        F = Tm(cx + 8.0 * cos(aw), cy + 8.0 * sin(aw), 0) @ RZ(aw + pi / 2)
        Facade(F, drum).arch_window(0, zd + 1.0, 1.3, 3.8)
        B.add("trim", box(-0.42, -0.2, zd, 0.42, 0.02, zd + drum_h), Tm(cx, cy, 0) @ RZ(a + pi / 2) @ Tm(0, -8.0, 0) @ RZ(0))
    ze = zd + drum_h
    B.add("trim", Geo().add(lathe([(7.6, ze), (10.2, ze), (10.2, ze + 0.5), (10.25, ze + 0.5), (10.25, ze + 0.85),
                                   (10.75, ze + 0.85), (10.75, ze + 1.05), (10.85, ze + 1.05), (10.85, ze + 1.2),
                                   (7.6, ze + 1.2), (7.6, ze)], 128), O))
    zb = ze + 1.2
    # circular balustrade
    rr = 10.1
    B.add("trim", Geo().add(ring(rr - 0.28, rr + 0.28, zb, zb + 0.18, 128), O))
    B.add("trim", Geo().add(ring(rr - 0.3, rr + 0.3, zb + 0.9, zb + 1.05, 128), O))
    nb = int(2 * pi * rr / 0.31)
    for k in range(nb):
        a = 2 * pi * k / nb
        if (k % (nb // 16)) == 0:
            continue
        B.add("trim", BALUSTER_GEO, O @ RZ(a) @ Tm(rr, 0, zb + 0.18) @ Sc(1, 1, 0.72 / 0.72 * 0.98))
    for k in range(16):
        a = 2 * pi * k / 16
        B.add("trim", box(-0.3, -0.3, zb, 0.3, 0.3, zb + 1.15), O @ RZ(a) @ Tm(rr, 0, 0))
        B.add("gold", URN_GEO, O @ RZ(a) @ Tm(rr, 0, zb + 1.15) @ Sc(0.7))
    # attic drum with oculi
    za0, za1 = zb, zb + 2.3
    attic = wall("DrumAttic", "ashlar", Geo().add(cyl(8.0, za0, za1, 128), O), smooth=True)
    for k in range(16):
        a = 2 * pi * (k + 0.5) / 16
        F = Tm(cx + 8.0 * cos(a), cy + 8.0 * sin(a), 0) @ RZ(a + pi / 2)
        Facade(F, attic).cut(Geo().add(cyl(0.42, -0.6, 0.25, 20), Tm(0, 0, za0 + 1.15) @ RX(-pi / 2)))
        B.add("glass", Geo().add(cyl(0.42, 0.2, 0.22, 20), Tm(0, 0, za0 + 1.15) @ RX(-pi / 2)), F, wid=RNG.random())
        B.add("trim", Geo().add(ring(0.42, 0.62, -0.1, 0.0, 20), Tm(0, 0, za0 + 1.15) @ RX(-pi / 2)), F)
    B.add("trim", Geo().add(lathe([(7.0, za1), (8.35, za1), (8.35, za1 + 0.3), (8.25, za1 + 0.3), (8.25, za1 + 0.45),
                                   (7.0, za1 + 0.45)], 128), O))
    # dome shell (royal blue tiles) + gilded ribs
    zs = za1 + 0.45
    R, Hd = 8.15, 9.0
    prof = [(0, zs - 0.01), (R, zs - 0.01)]
    tmax = math.acos(1.75 / R)
    dome_rz = [(R * cos(tmax * i / 40), zs + Hd * sin(tmax * i / 40)) for i in range(41)]
    prof += dome_rz + [(0, dome_rz[-1][1])]
    B.add("roof_blue", lathe(prof, 160), O, obj="Dome", origin=(cx, cy, zs))
    for k in range(16):
        a = 2 * pi * k / 16
        B.add("gold", rib(dome_rz, a, 0.32, 0.16), O)
    # little dormers (lucarnes) on the dome
    for k in range(8):
        a = 2 * pi * (k + 0.5) / 8
        t2 = 0.28
        r0 = R * cos(t2 * tmax)
        z_ = zs + Hd * sin(t2 * tmax)
        F = O @ RZ(a + pi / 2) @ Tm(0, -r0 + 0.25, 0)
        B.add("trim", box(-0.7, -0.55, z_ - 0.4, 0.7, 0.6, z_ + 1.3), F)
        B.add("glass", Geo().add(cyl(0.38, -0.57, -0.55, 16), Tm(0, 0, z_ + 0.55) @ RX(-pi / 2)), F, wid=RNG.random())
        B.add("gold", Geo().add(ring(0.38, 0.52, -0.62, -0.55, 20), Tm(0, 0, z_ + 0.55) @ RX(-pi / 2)), F)
        B.add("trim", prism([(-0.85, z_ + 1.3), (0.85, z_ + 1.3), (0, z_ + 1.75)], -0.62, 0.6), F)
    # lantern
    zl = dome_rz[-1][1] - 0.15
    B.add("trim", Geo().add(lathe([(0, zl), (2.15, zl), (2.15, zl + 0.5), (2.0, zl + 0.5), (2.0, zl + 0.62),
                                   (0, zl + 0.62)], 64), O))
    zc = zl + 0.62
    B.add("ashlar", Geo().add(cyl(1.15, zc, zc + 2.9, 48), O))
    for k in range(8):
        a = 2 * pi * k / 8
        column(cx + 1.62 * cos(a), cy + 1.62 * sin(a), zc, 2.9, 0.28, seg=32, flutes=0, leaves=False)
        a2 = a + pi / 8
        F = O @ RZ(a2 + pi / 2) @ Tm(0, -1.16, 0)
        B.add("glass", box(-0.32, -0.01, zc + 0.6, 0.32, 0.01, zc + 2.3), F, wid=0.9)
    zt = zc + 2.9
    B.add("trim", Geo().add(lathe([(0, zt), (1.95, zt), (1.95, zt + 0.25), (2.1, zt + 0.25), (2.1, zt + 0.42),
                                   (0, zt + 0.42)], 64), O))
    zt += 0.42
    small = [(1.85 * cos(pi / 2 * i / 16), zt + 1.7 * sin(pi / 2 * i / 16)) for i in range(17)]
    B.add("roof_blue", lathe([(0, zt)] + small, 64), O, obj="LanternDome", origin=(cx, cy, zt))
    for k in range(8):
        B.add("gold", rib(small[:-2], 2 * pi * k / 8, 0.12, 0.06), O)
    zt += 1.7
    B.add("gold", Geo().add(lathe([(0, zt - 0.05), (0.22, zt - 0.05), (0.18, zt + 0.25), (0.08, zt + 0.35),
                                   (0.08, zt + 0.4)] +
                                  [(0.42 * sin(pi * i / 10), zt + 0.82 - 0.42 * cos(pi * i / 10)) for i in range(11)] +
                                  [(0.06, zt + 1.3), (0.035, zt + 2.4), (0, zt + 2.5)], 24), O))
    pole_top = zt + 8.2
    B.add("iron", cyl(0.045, zt + 2.4, pole_top, 10), O)
    B.add("gold", sphere(0.1, 10, 6), O @ Tm(0, 0, pole_top + 0.08))
    FLAG.update(x=cx, y=cy, z=pole_top - 0.15)


FLAG = {}


def imperial_dome(cx, cy, z0, s):
    O = Tm(cx, cy, 0)
    B.add("ashlar", box(-5.3, -5.3, z0, 5.3, 5.3, z0 + 1.1), O)
    B.add("trim", box(-5.45, -5.45, z0 + 1.1, 5.45, 5.45, z0 + 1.35), O)
    zs = z0 + 1.35
    hw = [(5.1, 0.0), (5.1, 0.3), (4.95, 0.8), (4.7, 1.55), (4.25, 2.45), (3.6, 3.3), (2.75, 4.0),
          (1.8, 4.55), (1.05, 4.85), (0.75, 5.0)]
    prof_rz = [(h * sqrt(2), zs + z) for h, z in hw]
    B.add("roof_blue", lathe([(0, zs)] + prof_rz + [(0, prof_rz[-1][1])], 4, phase=pi / 4), O,
          obj="ImperialDome%+d" % s, origin=(cx, cy, zs))
    for k in range(4):
        B.add("gold", rib(prof_rz, pi / 4 + k * pi / 2, 0.28, 0.14), O)
    # oeil-de-boeuf dormers on three faces
    for face_a in (-pi / 2, 0.0 if s > 0 else pi):
        hz = 1.55
        hx = 4.7 + 0.05
        F = O @ RZ(face_a + pi / 2) @ Tm(0, -hx, zs + hz)
        B.add("trim", box(-0.85, -0.25, -0.7, 0.85, 0.9, 0.9), F)
        B.add("glass", Geo().add(cyl(0.48, -0.28, -0.26, 20), RX(-pi / 2)), F, wid=RNG.random())
        B.add("gold", Geo().add(ring(0.48, 0.66, -0.34, -0.25, 24), RX(-pi / 2)), F)
        B.add("roof_blue", Geo().add(lathe([(0, 0.9), (1.05, 0.9), (0.6, 1.35), (0, 1.5)], 4, phase=pi / 4),
                                     Tm(0, 0.3, 0) @ Sc(1, 0.9, 1)), F, obj="ImperialDome%+d" % s)
    zt = prof_rz[-1][1]
    B.add("gold", Geo().add(lathe([(0, zt), (0.8, zt), (0.8, zt + 0.2), (0.62, zt + 0.25), (0.62, zt + 1.15),
                                   (0.85, zt + 1.2), (0.85, zt + 1.35), (0.45, zt + 1.65), (0.15, zt + 1.9),
                                   (0.22, zt + 2.05), (0.08, zt + 2.2), (0.03, zt + 3.2), (0, zt + 3.25)], 24), O))


def candelabra(x, y, z):
    prof = [(0, 0), (0.45, 0), (0.45, 0.15), (0.3, 0.25), (0.22, 0.5), (0.12, 0.7), (0.1, 1.6),
            (0.16, 1.7), (0.1, 1.8), (0.08, 3.4), (0.14, 3.5), (0.08, 3.6), (0, 3.62)]
    B.add("bronze", lathe(prof, 24), Tm(x, y, z))
    for k in range(4):
        a = pi / 4 + k * pi / 2
        m = Tm(x, y, z + 3.3) @ RZ(a)
        B.add("bronze", box(0, -0.035, -0.035, 0.55, 0.035, 0.035), m)
        B.add("bronze", cyl(0.06, 0, 0.18, 10), m @ Tm(0.55, 0, 0.0))
        B.add("lampglass", sphere(0.17, 14, 8), m @ Tm(0.55, 0, 0.35))
    B.add("lampglass", sphere(0.2, 14, 8), Tm(x, y, z + 3.85))


def lantern(x, y, z, s=1.0):
    m = Tm(x, y, z) @ Sc(s)
    B.add("iron", lathe([(0, 0), (0.18, 0), (0.24, 0.1), (0.26, 0.14), (0, 0.14)], 4, phase=pi / 4), m)
    B.add("lampglass", box(-0.18, -0.18, 0.14, 0.18, 0.18, 0.75), m)
    for sx in (-1, 1):
        for sy in (-1, 1):
            B.add("iron", box(sx * 0.2 - 0.02, sy * 0.2 - 0.02, 0.14, sx * 0.2 + 0.02, sy * 0.2 + 0.02, 0.78), m)
    B.add("iron", lathe([(0, 0.75), (0.32, 0.75), (0.3, 0.82), (0.12, 1.02), (0.05, 1.12), (0.08, 1.18), (0, 1.25)],
                        4, phase=pi / 4), m)


def lamp_post(x, y):
    prof = [(0, 0), (0.28, 0), (0.28, 0.3), (0.22, 0.4), (0.16, 0.75), (0.2, 0.85), (0.1, 1.0), (0.07, 1.2),
            (0.055, 3.2), (0.09, 3.3), (0.09, 3.38), (0, 3.4)]
    B.add("iron", lathe(prof, 16), Tm(x, y, 0))
    B.add("iron", box(-0.4, -0.03, 3.05, 0.4, 0.03, 3.12), Tm(x, y, 0))
    lantern(x, y, 3.38, 0.95)


# =============================================================================
#  Garden, gates and fence
# =============================================================================
FOUNTAIN = (0.0, -68.0)


def hedge_box(x0, y0, x1, y1, h, mat="hedge"):
    B.add(mat, box(x0, y0, 0, x1, y1, h))


def hedge_seg(xa, ya, xb, yb, w, h, mat="hedge"):
    L = hypot(xb - xa, yb - ya)
    a = atan2(yb - ya, xb - xa)
    B.add(mat, box(-L / 2, -w / 2, 0, L / 2, w / 2, h), Tm((xa + xb) / 2, (ya + yb) / 2, 0) @ RZ(a))


def topiary_cone(x, y, h=2.2, r=0.65):
    g = lathe([(0, 0), (r, 0.0), (r * 0.98, 0.15)] + [(r * (1 - t) ** 1.15, 0.15 + (h - 0.15) * t)
                                                     for t in (0.2, 0.4, 0.6, 0.8, 0.95)] + [(0, h)], 20)
    B.add("hedge", noisy(g, 0.03, 3.0, x + y), Tm(x, y, 0))
    B.add("terracotta", lathe([(0, 0), (r * 0.75, 0), (r * 0.85, 0.45), (r * 0.9, 0.5), (0, 0.5)], 16),
          Tm(x, y, -0.35))


def parterre(x0, x1, y0, y1):
    w = 0.5
    hedge_box(x0, y0, x1, y0 + w, 0.6)
    hedge_box(x0, y1 - w, x1, y1, 0.6)
    hedge_box(x0, y0, x0 + w, y1, 0.6)
    hedge_box(x1 - w, y0, x1, y1, 0.6)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    # flower borders inside the hedge
    B.add("flowers", box(x0 + w, y0 + w, 0, x1 - w, y0 + w + 1.0, 0.28))
    B.add("flowers", box(x0 + w, y1 - w - 1.0, 0, x1 - w, y1 - w, 0.28))
    # round centre bed with hedge ring and a topiary
    B.add("flowers", cyl(2.4, 0, 0.3, 40), Tm(cx, cy, 0))
    B.add("hedge", ring(2.4, 2.85, 0, 0.5, 48), Tm(cx, cy, 0))
    topiary_cone(cx, cy, 2.9, 0.7)
    # half-diagonals
    for sx in (-1, 1):
        for sy in (-1, 1):
            ex, ey = (x1 - 1.6 if sx > 0 else x0 + 1.6), (y1 - 1.6 if sy > 0 else y0 + 1.6)
            dx, dy = ex - cx, ey - cy
            L = hypot(dx, dy)
            sxp, syp = cx + dx / L * 3.4, cy + dy / L * 3.4
            hedge_seg(sxp, syp, ex - dx / L * 0.5, ey - dy / L * 0.5, 0.42, 0.45)
            topiary_cone(ex, ey, 2.0, 0.55)


def build_garden():
    # ground plane (lawn) and gravel
    B.add("grass", Geo([(-1500, -1500, 0), (1500, -1500, 0), (1500, 1500, 0), (-1500, 1500, 0)], [(0, 1, 2, 3)]),
          obj="Lawn")
    B.add("gravel", box(-50, -54, 0, 50, -6, 0.03), obj="Gravel")
    B.add("gravel", box(-6.5, -119, 0, 6.5, -54, 0.03), obj="Gravel")
    B.add("gravel", Geo().add(ring(9.7, 15.6, 0, 0.045, 96), Tm(FOUNTAIN[0], FOUNTAIN[1], 0)), obj="Gravel")
    B.add("gravel", box(-52, -88.2, 0, 52, -81.8, 0.035), obj="Gravel")
    for s in (-1, 1):
        B.add("gravel", box(s * 48.5, -112, 0, s * 52.5, -54, 0.036), obj="Gravel")
    B.add("gravel", box(-260, -131, 0, 260, -121, 0.03), obj="Gravel")
    # stone kerbs along the avenue
    for s in (-1, 1):
        B.add("trim", box(s * 6.5, -118, 0, s * 6.66, -83.5, 0.09))
        B.add("trim", box(s * 6.5, -52.5, 0, s * 6.66, -54, 0.09))

    # ---------------------------------------------------------------- fountain
    fx, fy = FOUNTAIN
    O = Tm(fx, fy, 0)
    B.add("trim", Geo().add(ring(9.05, 9.75, 0, 0.06, 96), O))
    B.add("trim", Geo().add(lathe([(8.55, 0.0), (9.15, 0.0), (9.15, 0.5), (9.25, 0.58), (9.25, 0.72), (8.5, 0.72),
                                   (8.5, 0.62), (8.55, 0.55), (8.55, 0.0)], 128), O))
    B.add("pool", cyl(8.56, 0.0, 0.02, 96), O)
    B.add("water", cyl(8.56, 0.02, 0.5, 96), O, obj="FountainWater", origin=(fx, fy, 0))
    # tiered centrepiece
    ped = [(0, 0.0), (1.6, 0.0), (1.6, 0.9), (1.35, 1.05), (1.0, 1.15), (0.7, 1.5), (0.55, 2.2), (0.75, 2.45)]
    bowl1 = [(3.4, 2.55), (3.45, 2.75), (3.2, 2.85), (0.4, 2.8)]
    B.add("trim", lathe(ped + bowl1 + [(0, 2.8)], 64), O)
    B.add("water", cyl(3.2, 2.6, 2.8, 64), O, obj="FountainWater")
    stem2 = [(0, 2.8), (0.5, 2.8), (0.32, 3.2), (0.28, 3.9), (0.42, 4.1), (1.85, 4.2), (1.9, 4.35), (1.7, 4.42),
             (0.3, 4.38), (0, 4.38)]
    B.add("trim", lathe(stem2, 48), O)
    B.add("water", cyl(1.72, 4.25, 4.38, 48), O, obj="FountainWater")
    top = [(0, 4.38), (0.25, 4.38), (0.18, 4.8), (0.3, 5.0), (0.36, 5.3), (0.2, 5.55), (0.1, 5.7), (0, 5.75)]
    B.add("gold", lathe(top, 32), O)
    # water curtains falling from the bowls + central jet
    B.add("foam", lathe([(3.48, 2.8), (3.52, 2.6), (3.62, 1.2), (3.7, 0.5), (3.6, 0.5), (3.52, 1.2),
                          (3.44, 2.6), (3.4, 2.8)], 96), O, obj="FountainFoam")
    B.add("foam", lathe([(1.93, 4.38), (1.97, 4.2), (2.08, 3.4), (2.2, 2.8), (2.12, 2.8), (2.0, 3.4),
                          (1.89, 4.2), (1.85, 4.38)], 64), O, obj="FountainFoam")
    jet = [(0, 5.6), (0.06, 5.6)] + [(0.06 + 0.05 * t, 5.6 + 2.6 * t) for t in (0.3, 0.6, 0.85)] + [(0.0, 8.4)]
    B.add("foam", lathe(jet, 16), O, obj="FountainFoam")
    for k in range(4):
        a = pi / 4 + k * pi / 2
        m = O @ RZ(a) @ Tm(6.8, 0, 0)
        B.add("trim", box(-0.5, -0.5, -0.55, 0.5, 0.5, 0.75), m)
        B.add("trim", URN_GEO, m @ Tm(0, 0, 0.75) @ Sc(1.1))
        B.add("foam", lathe([(0, 0), (0.05, 0)] + [(0.05 + 0.03 * t, -1.9 * t) for t in (0.3, 0.7)] + [(0, -2.0)], 8),
              m @ Tm(-0.1, 0, 1.95) @ RY(0.95), obj="FountainFoam")

    # ---------------------------------------------------------------- parterres
    for sx in (-1, 1):
        for (y0, y1) in ((-110.0, -89.0), (-81.0, -56.0)):
            x0, x1 = (19.0, 47.5) if sx > 0 else (-47.5, -19.0)
            parterre(x0, x1, y0, y1)
    # yew topiaries flanking the avenue and the forecourt
    for s in (-1, 1):
        for y in (-114, -104, -94, -48, -40):
            topiary_cone(s * 9.2, y, 2.6, 0.75)
        B.add("hedge", box(s * 8.2, -54.5, 0, s * 46, -53.6, 1.05))
    # lamp posts
    for s in (-1, 1):
        for y in (-116, -108, -98, -90, -50):
            lamp_post(s * 7.4, y)
        for x in (14, 30, 44):
            lamp_post(s * x, -52.4)
    for k in range(8):
        a = pi / 8 + k * pi / 4
        lamp_post(fx + 16.4 * cos(a), fy + 16.4 * sin(a))

    # ---------------------------------------------------------------- fence + gates
    yF = -118.0
    gate_half = 6.6
    for s in (-1, 1):
        xs, xe = s * (gate_half + 1.0), s * 74.0
        B.add("trim", box(min(xs, xe), yF - 0.32, 0, max(xs, xe), yF + 0.32, 0.65))
        B.add("trim", box(min(xs, xe), yF - 0.38, 0.65, max(xs, xe), yF + 0.38, 0.8))
        npier = 9
        piers = [xs + (xe - xs) * i / npier for i in range(npier + 1)]
        for p in piers[1:]:
            B.add("trim", box(p - 0.45, yF - 0.45, 0, p + 0.45, yF + 0.45, 2.5))
            B.add("trim", box(p - 0.55, yF - 0.55, 2.5, p + 0.55, yF + 0.55, 2.68))
            B.add("trim", sphere(0.32, 16, 10), Tm(p, yF, 3.0))
        for a, b in zip(piers[:-1], piers[1:]):
            lo, hi = min(a, b) + 0.5, max(a, b) - 0.5
            B.add("iron", box(lo, yF - 0.03, 0.95, hi, yF + 0.03, 1.02))
            B.add("iron", box(lo, yF - 0.03, 2.05, hi, yF + 0.03, 2.12))
            nbar = int((hi - lo) / 0.14)
            for i in range(nbar + 1):
                bx = lo + (hi - lo) * i / max(1, nbar)
                B.add("iron", box(bx - 0.014, yF - 0.014, 0.8, bx + 0.014, yF + 0.014, 2.3))
                B.add("gold", lathe([(0, 0), (0.035, 0.0), (0.0, 0.16)], 4), Tm(bx, yF, 2.3))
    # gate piers
    for s in (-1, 1):
        px = s * (gate_half + 0.9)
        B.add("trim", box(px - 1.0, yF - 1.0, 0, px + 1.0, yF + 1.0, 0.5))
        B.add("rustic", box(px - 0.9, yF - 0.9, 0.5, px + 0.9, yF + 0.9, 4.6), obj="GatePiers")
        B.add("trim", box(px - 1.05, yF - 1.05, 4.6, px + 1.05, yF + 1.05, 4.85))
        B.add("trim", box(px - 1.15, yF - 1.15, 4.85, px + 1.15, yF + 1.15, 5.05))
        B.add("trim", box(px - 0.8, yF - 0.8, 5.05, px + 0.8, yF + 0.8, 5.35))
        urn(px, yF, 5.35, 1.7, "trim")
        lantern(px, yF - 1.1, 3.3, 1.0)
        B.add("iron", box(px - 0.04, yF - 1.1, 3.25, px + 0.04, yF - 0.9, 3.33))
        B.add("trim", box(px - 0.75, yF - 0.95, 1.4, px + 0.75, yF - 0.88, 2.4))
    # gate leaves
    gh = 3.7
    for s in (-1, 1):
        x0, x1 = (0.03, gate_half) if s > 0 else (-gate_half, -0.03)
        for zz in (0.12, 0.45, 1.6, gh - 0.5, gh):
            B.add("iron", box(x0, yF - 0.04, zz - 0.04, x1, yF + 0.04, zz + 0.04))
        B.add("iron", box(x0, yF - 0.05, 0.1, x0 + 0.1, yF + 0.05, gh + 0.2))
        B.add("iron", box(x1 - 0.1, yF - 0.05, 0.1, x1, yF + 0.05, gh + 0.2))
        nbar = int((x1 - x0) / 0.15)
        for i in range(1, nbar):
            bx = x0 + (x1 - x0) * i / nbar
            dist = abs(bx)
            top = gh + 0.25 + 0.5 * (1 - (dist / gate_half) ** 2) * 0 + (0.35 if i % 2 == 0 else 0.15)
            B.add("iron", box(bx - 0.016, yF - 0.016, 0.12, bx + 0.016, yF + 0.016, top))
            B.add("gold", lathe([(0, 0), (0.045, 0.0), (0.0, 0.2)], 4), Tm(bx, yF, top))
        # scroll band (rings) between the rails
        n_sc = int((x1 - x0) / 0.62)
        for i in range(n_sc):
            sxp = x0 + (x1 - x0) * (i + 0.5) / n_sc
            B.add("iron", Geo().add(ring(0.2, 0.24, -0.02, 0.02, 20), Tm(sxp, yF, gh - 0.25) @ RX(pi / 2)))
            B.add("gold", sphere(0.05, 8, 6), Tm(sxp, yF, gh - 0.25))
        B.add("gold", Geo().add(ring(0.42, 0.5, -0.03, 0.03, 32), Tm(s * gate_half * 0.5, yF, 2.55) @ RX(pi / 2)))
        B.add("gold", Geo().add(cyl(0.2, -0.04, 0.04, 24), Tm(s * gate_half * 0.5, yF, 2.55) @ RX(pi / 2)))
    # overthrow: segmental iron arch carrying the name plate
    c_half, apex = gate_half, 6.4
    zs = 5.0
    rise_ = apex - zs
    Ra = (c_half ** 2 + rise_ ** 2) / (2 * rise_)
    czc = apex - Ra
    a0 = math.asin(c_half / Ra)
    arch_pts = arc(0, czc, Ra + 0.22, pi / 2 - a0, pi / 2 + a0, 40) + arc(0, czc, Ra, pi / 2 + a0, pi / 2 - a0, 40)
    B.add("iron", prism(arch_pts, yF - 0.05, yF + 0.05))
    B.add("iron", box(-gate_half, yF - 0.05, gh + 0.32, gate_half, yF + 0.05, gh + 0.4))
    nb = 44
    for k in range(1, nb):
        xx = -c_half + 2 * c_half * k / nb
        ztop = czc + sqrt(Ra * Ra - xx * xx)
        B.add("iron", box(xx - 0.016, yF - 0.016, gh + 0.4, xx + 0.016, yF + 0.016, ztop + 0.05))
    B.add("iron", box(-4.9, yF - 0.06, gh + 0.85, 4.9, yF + 0.06, gh + 1.55), obj="NamePlate")
    B.add("gold", box(-4.98, yF - 0.075, gh + 0.8, 4.98, yF - 0.06, gh + 0.85))
    B.add("gold", box(-4.98, yF - 0.075, gh + 1.55, 4.98, yF - 0.06, gh + 1.6))
    cz = apex + 0.22 + 0.55
    B.add("gold", Geo().add(lathe([(0, 0), (0.42, 0), (0.45, 0.04), (0.42, 0.08), (0, 0.1)], 32),
                            Tm(0, yF - 0.05, cz) @ RX(pi / 2)))
    for k in range(16):
        a = 2 * pi * k / 16
        L = 0.4 if k % 2 == 0 else 0.25
        B.add("gold", box(-L / 2, -0.03, -0.02, L / 2, 0.02, 0.02), Tm(0, yF - 0.05, cz) @ RY(-a) @ Tm(0.5 + L / 2, 0, 0))


# =============================================================================
#  Trees
# =============================================================================
def tree_variant(seed, height, crown):
    rnd = random.Random(seed)
    trunk = Geo()
    th = height * 0.4
    prof = [(0, 0), (0.42, 0), (0.33, 0.4)] + [(0.3 - 0.13 * t, th * t) for t in (0.2, 0.5, 0.8, 1.0)] + [(0, th + 0.1)]
    trunk.add(noisy(lathe(prof, 14), 0.06, 1.3, seed))
    for k in range(5):
        a = rnd.uniform(0, 2 * pi)
        tilt = rnd.uniform(0.5, 0.9)
        L = rnd.uniform(2.0, 3.5)
        z = th * rnd.uniform(0.75, 1.0)
        trunk.add(lathe([(0, 0), (0.14, 0), (0.05, L), (0, L)], 8), Tm(0, 0, z) @ RZ(a) @ RY(tilt))
    outer, core = Geo(), Geo()
    blobs = 10 + rnd.randint(0, 4)
    cz = height * 0.64
    for k in range(blobs):
        a = rnd.uniform(0, 2 * pi)
        d = rnd.uniform(0.0, crown * 0.62)
        z = cz + rnd.uniform(-crown * 0.3, crown * 0.45)
        r = crown * rnd.uniform(0.42, 0.66)
        if z - r < th * 0.8:
            z = th * 0.8 + r
        sp = sphere(r, 28, 18)
        g = Geo().add(sp, Tm(d * cos(a), d * sin(a), z) @ Sc(1, 1, rnd.uniform(0.75, 0.95)))
        outer.add(noisy(g, r * 0.32, 1.1 / r * 1.6, seed + k))
        core.add(Geo().add(sphere(r * 0.72, 14, 9), Tm(d * cos(a), d * sin(a), z)))
    return trunk, outer, core


def build_trees(coll, mats):
    variants = []
    for i, (h, c) in enumerate(((13, 5.6), (15, 6.3), (11, 5.0), (17, 6.8))):
        t, o, k = tree_variant(100 + i, h, c)
        meshes = [make_mesh("TreeTrunk%d" % i, t, mats["bark"]),
                  make_mesh("TreeCrown%d" % i, o, mats["foliage"]),
                  make_mesh("TreeCore%d" % i, k, mats["foliage_core"])]
        variants.append(meshes)
    rnd = random.Random(7)
    spots = []
    # allées along the garden
    for s in (-1, 1):
        for xx in (57, 64):
            y = -114
            while y < -20:
                spots.append((s * xx + rnd.uniform(-0.4, 0.4), y + rnd.uniform(-0.6, 0.6), rnd.uniform(0.9, 1.05), 0))
                y += 8.5
    # outside the fence, flanking the road
    for s in (-1, 1):
        for xx in (16, 25, 34, 90, 110):
            spots.append((s * xx, -127.5 + rnd.uniform(-1, 1), rnd.uniform(0.95, 1.2), 1))
    # woodland groves behind and beside the palace (clustered, crowns overlapping)
    clusters = []
    for _ in range(18):
        x, y = rnd.uniform(-150, 150), rnd.uniform(22, 110)
        if abs(x) < 70 and y < 34:
            y += 18
        clusters.append((x, y, rnd.randint(5, 10)))
    for _ in range(10):
        s = rnd.choice((-1, 1))
        clusters.append((s * rnd.uniform(82, 160), rnd.uniform(-120, 20), rnd.randint(4, 8)))
    for cx_, cy_, n in clusters:
        for _ in range(n):
            a, d = rnd.uniform(0, 2 * pi), rnd.uniform(0, 14)
            spots.append((cx_ + d * cos(a), cy_ + d * sin(a), rnd.uniform(1.0, 1.45), 2))
    # distant woodland belt on the horizon
    for _ in range(140):
        a = rnd.uniform(radians(-25), radians(205))
        d = rnd.uniform(240, 520)
        spots.append((d * cos(a), d * sin(a) - 40, rnd.uniform(1.4, 2.4), 3))
    for i, (x, y, sc, kind) in enumerate(spots):
        var = variants[rnd.randrange(len(variants))]
        rot = rnd.uniform(0, 2 * pi)
        for me in var:
            ob = bpy.data.objects.new("Tree_%03d_%s" % (i, me.name[:9]), me)
            ob.location = (x, y, 0)
            ob.rotation_euler = (0, 0, rot)
            ob.scale = (sc, sc, sc)
            coll.objects.link(ob)


# =============================================================================
#  Materials
# =============================================================================
class NT:
    def __init__(self, name):
        self.mat = bpy.data.materials.new(name)
        try:
            self.mat.use_nodes = True
        except Exception:
            pass
        self.nt = self.mat.node_tree
        self.nt.nodes.clear()
        self.out = self.nt.nodes.new("ShaderNodeOutputMaterial")

    def n(self, t, inp=None, **props):
        node = self.nt.nodes.new(t)
        for k, v in props.items():
            setattr(node, k, v)
        for k, v in (inp or {}).items():
            self.feed(node.inputs[k], v)
        return node

    def feed(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.nt.links.new(v, sock)
        elif isinstance(v, bpy.types.Node):
            self.nt.links.new(v.outputs[0], sock)
        else:
            if isinstance(v, (tuple, list)) and len(v) == 3 and len(sock.default_value) == 4:
                v = (v[0], v[1], v[2], 1.0)
            sock.default_value = v

    def coord(self, kind="Object"):
        return self.n("ShaderNodeTexCoord").outputs[kind]

    def sep(self, vec):
        n = self.n("ShaderNodeSeparateXYZ")
        self.feed(n.inputs[0], vec)
        return n.outputs

    def comb(self, x, y, z=0.0):
        n = self.n("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)):
            self.feed(n.inputs[i], v)
        return n.outputs[0]

    def math(self, op, a, b=0.0, clamp=False):
        n = self.n("ShaderNodeMath", operation=op, use_clamp=clamp)
        self.feed(n.inputs[0], a)
        self.feed(n.inputs[1], b)
        return n.outputs[0]

    def noise(self, vec, scale, detail=4.0, rough=0.55, distortion=0.0):
        n = self.n("ShaderNodeTexNoise", inp={"Scale": scale, "Detail": detail, "Roughness": rough,
                                              "Distortion": distortion})
        self.feed(n.inputs["Vector"], vec)
        return n

    def voronoi(self, vec, scale, rand=1.0):
        n = self.n("ShaderNodeTexVoronoi", inp={"Scale": scale, "Randomness": rand})
        self.feed(n.inputs["Vector"], vec)
        return n

    def mapping(self, vec, scale=(1, 1, 1), loc=(0, 0, 0)):
        n = self.n("ShaderNodeMapping", inp={"Scale": scale, "Location": loc})
        self.feed(n.inputs["Vector"], vec)
        return n.outputs[0]

    def ramp(self, fac, stops):
        n = self.n("ShaderNodeValToRGB")
        cr = n.color_ramp
        while len(cr.elements) < len(stops):
            cr.elements.new(0.5)
        for el, (pos, col) in zip(cr.elements, stops):
            el.position = pos
            el.color = col if len(col) == 4 else (col[0], col[1], col[2], 1.0)
        self.feed(n.inputs[0], fac)
        return n.outputs[0]

    def maprange(self, v, a, b, c, d, clamp=True):
        n = self.n("ShaderNodeMapRange", inp={"From Min": a, "From Max": b, "To Min": c, "To Max": d})
        n.clamp = clamp
        self.feed(n.inputs["Value"], v)
        return n.outputs[0]

    def mix(self, fac, a, b, blend="MIX"):
        n = self.n("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = blend
        ins = [s for s in n.inputs if s.type == "RGBA"]
        fs = [s for s in n.inputs if s.name == "Factor" and s.type == "VALUE"][0]
        self.feed(fs, fac)
        self.feed(ins[0], a)
        self.feed(ins[1], b)
        return [s for s in n.outputs if s.type == "RGBA"][0]

    def bump(self, height, strength, distance, normal=None, invert=False):
        n = self.n("ShaderNodeBump", inp={"Strength": strength, "Distance": distance})
        n.invert = invert
        self.feed(n.inputs["Height"], height)
        if normal is not None:
            self.feed(n.inputs["Normal"], normal)
        return n.outputs["Normal"]

    def bevel(self, radius):
        n = self.n("ShaderNodeBevel", inp={"Radius": radius})
        n.samples = 6
        return n.outputs["Normal"]

    def ao(self, dist=0.8):
        n = self.n("ShaderNodeAmbientOcclusion", inp={"Distance": dist})
        n.samples = 8
        return n.outputs["AO"]

    def principled(self, **inp):
        names = {"base": "Base Color", "rough": "Roughness", "metal": "Metallic", "normal": "Normal",
                 "coat": "Coat Weight", "coat_rough": "Coat Roughness", "trans": "Transmission Weight",
                 "ior": "IOR", "emis": "Emission Color", "emis_str": "Emission Strength",
                 "spec": "Specular IOR Level", "sss": "Subsurface Weight", "alpha": "Alpha"}
        n = self.n("ShaderNodeBsdfPrincipled")
        for k, v in inp.items():
            key = names.get(k, k)
            if key in n.inputs:
                self.feed(n.inputs[key], v)
        return n

    def output(self, shader):
        self.feed(self.out.inputs["Surface"], shader)
        return self.mat


def mul(c, f):
    return tuple(min(1.0, x * f) for x in c)


def mat_stone(name, base, kind):
    T = NT(name)
    P = T.coord("Object")
    xyz = T.sep(P)
    n1 = T.noise(P, 0.35, 6, 0.6)
    tone = T.ramp(n1.outputs["Fac"], [(0.32, mul(base, 0.9)), (0.7, mul(base, 1.04))])
    groove = None
    if kind in ("ashlar", "rustic"):
        uv = T.comb(T.math("ADD", xyz[0], xyz[1]), xyz[2])
        if kind == "ashlar":
            br = T.n("ShaderNodeTexBrick", inp={"Color1": (1, 1, 1), "Color2": (0.88, 0.86, 0.82),
                                                "Mortar": (0.72, 0.69, 0.62), "Scale": 1.0, "Mortar Size": 0.007,
                                                "Mortar Smooth": 0.2, "Brick Width": 1.3, "Row Height": 0.5})
        else:
            br = T.n("ShaderNodeTexBrick", inp={"Color1": (1, 1, 1), "Color2": (0.9, 0.88, 0.84),
                                                "Mortar": (0.55, 0.52, 0.46), "Scale": 1.0, "Mortar Size": 0.045,
                                                "Mortar Smooth": 0.55, "Brick Width": 2.3, "Row Height": 0.61})
        br.offset = 0.5
        T.feed(br.inputs["Vector"], uv)
        col = T.mix(1.0, tone, br.outputs["Color"], "MULTIPLY")
        groove = br.outputs["Fac"]
    else:
        col = tone
    # rain streaks + soot + grime in crevices + rising damp near the ground
    streak_n = T.noise(T.mapping(P, (2.5, 2.5, 0.09)), 2.0, 8, 0.62)
    streak = T.ramp(streak_n.outputs["Fac"], [(0.42, (1, 1, 1)), (0.78, (0.74, 0.7, 0.62))])
    col = T.mix(0.75, col, streak, "MULTIPLY")
    dirt = T.ramp(T.ao(0.9), [(0.0, (0.42, 0.38, 0.31)), (0.9, (1, 1, 1))])
    col = T.mix(0.85, col, dirt, "MULTIPLY")
    damp = T.maprange(xyz[2], 0.0, 1.6, 0.55, 0.0)
    col = T.mix(damp, col, mul(base, 0.62), "MIX")
    lich = T.noise(P, 3.0, 6, 0.7)
    lich_f = T.math("MULTIPLY", T.maprange(lich.outputs["Fac"], 0.58, 0.72, 0, 1), damp)
    col = T.mix(lich_f, col, (0.22, 0.24, 0.15))
    rough = T.maprange(streak_n.outputs["Fac"], 0.3, 0.8, 0.52, 0.86)
    nrm = T.bevel(0.014 if kind == "trim" else 0.01)
    if groove is not None:
        nrm = T.bump(groove, 0.9 if kind == "rustic" else 0.35, 0.06 if kind == "rustic" else 0.01, nrm, invert=True)
    fine = T.noise(P, 28.0, 10, 0.6)
    nrm = T.bump(fine.outputs["Fac"], 0.12, 0.008, nrm)
    pits = T.voronoi(P, 55.0)
    nrm = T.bump(T.maprange(pits.outputs["Distance"], 0.0, 0.12, 0, 1), 0.08, 0.004, nrm)
    return T.output(T.principled(base=col, rough=rough, normal=nrm, spec=0.45))


def mat_roof_blue(name):
    T = NT(name)
    P = T.coord("Object")
    xyz = T.sep(P)
    ang = T.math("ARCTAN2", xyz[1], xyz[0])
    rxy = T.n("ShaderNodeVectorMath", operation="LENGTH")
    T.feed(rxy.inputs[0], T.comb(xyz[0], xyz[1], 0.0))
    u = T.math("MULTIPLY", ang, rxy.outputs["Value"])
    uv = T.comb(u, xyz[2])
    royal = (0.010, 0.040, 0.255)
    br = T.n("ShaderNodeTexBrick", inp={"Color1": royal, "Color2": (0.014, 0.05, 0.3),
                                        "Mortar": (0.02, 0.025, 0.06), "Scale": 1.0, "Mortar Size": 0.012,
                                        "Mortar Smooth": 0.4, "Brick Width": 0.42, "Row Height": 0.3, "Bias": 0.0})
    br.offset = 0.5
    T.feed(br.inputs["Vector"], uv)
    var = T.noise(P, 1.2, 5, 0.6)
    col = T.mix(T.maprange(var.outputs["Fac"], 0.35, 0.7, 0, 0.35), br.outputs["Color"], (0.05, 0.09, 0.3))
    streak_n = T.noise(T.mapping(P, (2.2, 2.2, 0.12)), 2.4, 8, 0.6)
    weather = T.maprange(streak_n.outputs["Fac"], 0.5, 0.8, 0, 0.45)
    col = T.mix(weather, col, (0.11, 0.14, 0.24))
    dirt = T.ramp(T.ao(0.6), [(0.0, (0.35, 0.35, 0.4)), (0.9, (1, 1, 1))])
    col = T.mix(0.8, col, dirt, "MULTIPLY")
    nrm = T.bump(br.outputs["Fac"], 0.5, 0.02, None, invert=True)
    tilt = T.noise(T.mapping(uv, (2.4, 3.3, 1.0)), 6.0, 2, 0.5)
    nrm = T.bump(tilt.outputs["Fac"], 0.12, 0.01, nrm)
    rough = T.maprange(streak_n.outputs["Fac"], 0.3, 0.8, 0.18, 0.42)
    return T.output(T.principled(base=col, rough=rough, normal=nrm, coat=0.55, coat_rough=0.12, spec=0.6))


def mat_gold(name="gold"):
    T = NT(name)
    P = T.coord("Object")
    n = T.noise(P, 4.0, 6, 0.6)
    col = T.ramp(n.outputs["Fac"], [(0.3, (0.82, 0.56, 0.22)), (0.7, (1.0, 0.74, 0.34))])
    dirt = T.ramp(T.ao(0.4), [(0.0, (0.35, 0.3, 0.22)), (0.9, (1, 1, 1))])
    col = T.mix(0.8, col, dirt, "MULTIPLY")
    rough = T.maprange(n.outputs["Fac"], 0.3, 0.7, 0.16, 0.34)
    nrm = T.bump(T.noise(P, 40, 4).outputs["Fac"], 0.05, 0.005)
    return T.output(T.principled(base=col, metal=1.0, rough=rough, normal=nrm))


def mat_simple(name, base, rough, metal=0.0, coat=0.0, var=0.15, scale=3.0, bump=0.08, ao=True):
    T = NT(name)
    P = T.coord("Object")
    n = T.noise(P, scale, 6, 0.6)
    col = T.ramp(n.outputs["Fac"], [(0.3, mul(base, 1 - var)), (0.7, mul(base, 1 + var))])
    if ao:
        dirt = T.ramp(T.ao(0.5), [(0.0, (0.4, 0.37, 0.33)), (0.9, (1, 1, 1))])
        col = T.mix(0.8, col, dirt, "MULTIPLY")
    nrm = T.bump(T.noise(P, scale * 12, 6).outputs["Fac"], bump, 0.01)
    r = T.maprange(n.outputs["Fac"], 0.2, 0.8, rough * 0.8, min(1.0, rough * 1.25))
    return T.output(T.principled(base=col, rough=r, metal=metal, coat=coat, normal=nrm))


def mat_glass():
    T = NT("glass")
    wid = T.n("ShaderNodeAttribute", attribute_name="wid", attribute_type="GEOMETRY").outputs["Fac"]
    lit = T.math("GREATER_THAN", wid, 0.74)
    warm = T.mix(T.maprange(wid, 0.74, 1.0, 0, 1), (1.0, 0.62, 0.3), (1.0, 0.78, 0.5))
    inner = T.mix(T.maprange(wid, 0.0, 0.74, 0, 1), (0.012, 0.014, 0.018), (0.035, 0.022, 0.016))
    old = T.noise(T.coord("Object"), 9.0, 3, 0.5)
    nrm = T.bump(old.outputs["Fac"], 0.06, 0.02)
    sh = T.principled(base=inner, rough=0.03, spec=0.85, emis=warm, emis_str=T.math("MULTIPLY", lit, 3.5),
                      normal=nrm)
    return T.output(sh)


def mat_lampglass():
    T = NT("lampglass")
    sh = T.principled(base=(1.0, 0.9, 0.75), rough=0.25, emis=(1.0, 0.68, 0.36), emis_str=9.0)
    return T.output(sh)


def mat_water():
    T = NT("water")
    P = T.coord("Object")
    n = T.noise(T.mapping(P, (1.0, 1.0, 0.25)), 2.2, 6, 0.6)
    nrm = T.bump(n.outputs["Fac"], 0.22, 0.05)
    sh = T.principled(base=(0.7, 0.82, 0.8), rough=0.02, trans=1.0, ior=1.333, normal=nrm, spec=0.6)
    return T.output(sh)


def mat_foam():
    T = NT("foam")
    P = T.coord("Object")
    n = T.noise(T.mapping(P, (3.0, 3.0, 0.4)), 3.0, 8, 0.65)
    streak = T.maprange(n.outputs["Fac"], 0.35, 0.75, 0.0, 1.0)
    nrm = T.bump(n.outputs["Fac"], 0.5, 0.05)
    p = T.principled(base=T.mix(streak, (0.55, 0.62, 0.62), (0.92, 0.95, 0.95)), rough=0.18,
                     trans=T.maprange(n.outputs["Fac"], 0.35, 0.75, 0.85, 0.25), ior=1.333, normal=nrm,
                     sss=0.3)
    tr = T.n("ShaderNodeBsdfTransparent")
    mx = T.n("ShaderNodeMixShader")
    T.feed(mx.inputs[0], T.maprange(n.outputs["Fac"], 0.3, 0.6, 0.55, 0.0))
    T.feed(mx.inputs[1], p)
    T.feed(mx.inputs[2], tr)
    return T.output(mx)


def mat_grass():
    T = NT("grass")
    P = T.coord("Object")
    xyz = T.sep(P)
    n = T.noise(P, 0.08, 8, 0.6)
    col = T.ramp(n.outputs["Fac"], [(0.3, (0.028, 0.055, 0.014)), (0.55, (0.05, 0.085, 0.02)),
                                    (0.75, (0.085, 0.1, 0.035))])
    patch = T.noise(P, 0.6, 6, 0.6)
    col = T.mix(T.maprange(patch.outputs["Fac"], 0.55, 0.75, 0, 0.45), col, (0.13, 0.12, 0.05))
    stripe = T.math("SINE", T.math("MULTIPLY", xyz[0], pi / 4.0))
    sf = T.maprange(stripe, -1, 1, 0.0, 1.0)
    col = T.mix(T.math("MULTIPLY", T.math("GREATER_THAN", sf, 0.5), 0.1), col, (0.09, 0.12, 0.04))
    blades = T.noise(T.mapping(P, (1.0, 1.0, 1.0)), 180.0, 4, 0.7)
    nrm = T.bump(blades.outputs["Fac"], 0.55, 0.02)
    clump = T.voronoi(P, 25.0)
    nrm = T.bump(clump.outputs["Distance"], 0.3, 0.02, nrm)
    col = T.mix(T.maprange(clump.outputs["Distance"], 0.0, 0.6, 0.25, 0.0), col, (0.02, 0.045, 0.01))
    return T.output(T.principled(base=col, rough=0.85, normal=nrm, spec=0.3, sheen=0.0))


def mat_gravel():
    T = NT("gravel")
    P = T.coord("Object")
    v = T.voronoi(P, 45.0)
    col = T.ramp(v.outputs["Color"], [(0.0, (0.17, 0.15, 0.12)), (0.5, (0.27, 0.24, 0.19)), (1.0, (0.35, 0.31, 0.25))])
    big = T.noise(P, 0.25, 6, 0.6)
    col = T.mix(T.maprange(big.outputs["Fac"], 0.35, 0.7, 0.0, 0.4), col, (0.16, 0.13, 0.1))
    tracks = T.noise(T.mapping(P, (0.1, 2.5, 1.0)), 1.0, 4, 0.6)
    col = T.mix(T.maprange(tracks.outputs["Fac"], 0.5, 0.7, 0.0, 0.25), col, (0.25, 0.22, 0.18))
    nrm = T.bump(T.maprange(v.outputs["Distance"], 0.0, 0.5, 1.0, 0.0), 0.7, 0.02)
    return T.output(T.principled(base=col, rough=0.9, normal=nrm))


def mat_foliage(name, base, holes=True):
    T = NT(name)
    P = T.coord("Object")
    rnd = T.n("ShaderNodeObjectInfo").outputs["Random"]
    v = T.voronoi(P, 7.0)
    n = T.noise(P, 1.5, 6, 0.6)
    hue = T.mix(rnd, base, (base[0] * 1.6, base[1] * 1.15, base[2] * 0.8))
    col = T.mix(T.maprange(n.outputs["Fac"], 0.35, 0.7, 0, 1), mul(base, 0.6), hue)
    col = T.mix(T.maprange(v.outputs["Distance"], 0.0, 0.5, 0.0, 0.6), col, mul(base, 0.35))
    lit = T.voronoi(P, 22.0)
    col = T.mix(T.maprange(lit.outputs["Distance"], 0.0, 0.3, 0.3, 0.0), col, (0.16, 0.2, 0.05))
    nrm = T.bump(v.outputs["Distance"], 0.9, 0.15)
    nrm = T.bump(lit.outputs["Distance"], 0.6, 0.05, nrm)
    p = T.principled(base=col, rough=0.6, normal=nrm, spec=0.35)
    tr = T.n("ShaderNodeBsdfTranslucent")
    T.feed(tr.inputs["Color"], T.mix(1.0, col, (1.6, 1.8, 0.8), "MULTIPLY"))
    T.feed(tr.inputs["Normal"], nrm)
    mx = T.n("ShaderNodeMixShader")
    T.feed(mx.inputs[0], 0.28)
    T.feed(mx.inputs[1], p)
    T.feed(mx.inputs[2], tr)
    sh = mx
    if holes:
        gap = T.voronoi(P, 2.6)
        a = T.math("GREATER_THAN", T.math("ADD", gap.outputs["Distance"], T.math("MULTIPLY", n.outputs["Fac"], 0.25)), 0.62)
        mx2 = T.n("ShaderNodeMixShader")
        T.feed(mx2.inputs[0], a)
        T.feed(mx2.inputs[1], sh)
        T.feed(mx2.inputs[2], T.n("ShaderNodeBsdfTransparent"))
        sh = mx2
    return T.output(sh)


def mat_hedge():
    T = NT("hedge")
    P = T.coord("Object")
    v = T.voronoi(P, 16.0)
    n = T.noise(P, 2.0, 6, 0.6)
    col = T.ramp(n.outputs["Fac"], [(0.3, (0.018, 0.05, 0.012)), (0.7, (0.05, 0.1, 0.022))])
    col = T.mix(T.maprange(v.outputs["Distance"], 0.0, 0.5, 0.0, 0.6), col, (0.008, 0.02, 0.006))
    nrm = T.bevel(0.12)
    nrm = T.bump(v.outputs["Distance"], 1.0, 0.06, nrm)
    nrm = T.bump(T.noise(P, 60.0, 4).outputs["Fac"], 0.5, 0.01, nrm)
    return T.output(T.principled(base=col, rough=0.7, normal=nrm, spec=0.3))


def mat_flowers():
    T = NT("flowers")
    P = T.coord("Object")
    v = T.voronoi(P, 22.0)
    petals = T.ramp(v.outputs["Color"], [(0.0, (0.55, 0.02, 0.03)), (0.3, (0.65, 0.04, 0.05)),
                                         (0.55, (0.8, 0.75, 0.68)), (0.75, (0.5, 0.12, 0.3)), (1.0, (0.7, 0.45, 0.04))])
    leaf = (0.03, 0.07, 0.015)
    f = T.math("LESS_THAN", v.outputs["Distance"], 0.32)
    col = T.mix(f, leaf, petals)
    nrm = T.bump(T.maprange(v.outputs["Distance"], 0.0, 0.5, 1.0, 0.0), 0.8, 0.04)
    return T.output(T.principled(base=col, rough=0.6, normal=nrm, sss=0.1))


def mat_flag():
    T = NT("flag")
    g = T.sep(T.coord("Generated"))
    blue = (0.01, 0.035, 0.24)
    ivory = (0.78, 0.72, 0.58)
    band = T.math("MULTIPLY", T.math("GREATER_THAN", g[2], 0.36), T.math("LESS_THAN", g[2], 0.64))
    col = T.mix(band, blue, ivory)
    dx = T.math("SUBTRACT", g[0], 0.5)
    dz = T.math("MULTIPLY", T.math("SUBTRACT", g[2], 0.5), 0.66)
    d = T.math("SQRT", T.math("ADD", T.math("MULTIPLY", dx, dx), T.math("MULTIPLY", dz, dz)))
    disc = T.math("LESS_THAN", d, 0.1)
    col = T.mix(disc, col, (0.85, 0.55, 0.12))
    weave = T.noise(T.coord("Object"), 220.0, 2)
    nrm = T.bump(weave.outputs["Fac"], 0.1, 0.002)
    return T.output(T.principled(base=col, rough=0.75, sss=0.2, normal=nrm, sheen=0.4))


def build_materials():
    M = {}
    ivory = (0.60, 0.53, 0.40)
    M["ashlar"] = mat_stone("ashlar", ivory, "ashlar")
    M["rustic"] = mat_stone("rustic", mul(ivory, 0.97), "rustic")
    M["trim"] = mat_stone("trim", (0.64, 0.57, 0.44), "trim")
    M["roof_blue"] = mat_roof_blue("roof_blue")
    M["gold"] = mat_gold()
    M["glass"] = mat_glass()
    M["lampglass"] = mat_lampglass()
    M["sash"] = mat_simple("sash", (0.72, 0.7, 0.64), 0.45, var=0.06)
    M["door"] = mat_simple("door", (0.018, 0.05, 0.03), 0.35, coat=0.4, var=0.2)
    M["iron"] = mat_simple("iron", (0.016, 0.017, 0.019), 0.42, metal=0.55, var=0.3, scale=5)
    M["bronze"] = mat_simple("bronze", (0.22, 0.13, 0.06), 0.45, metal=1.0, var=0.3)
    M["lead"] = mat_simple("lead", (0.16, 0.17, 0.18), 0.55, metal=0.4, var=0.2, scale=0.8)
    M["slate"] = mat_simple("slate", (0.05, 0.06, 0.08), 0.5, var=0.25, scale=1.5, bump=0.2)
    M["terracotta"] = mat_simple("terracotta", (0.42, 0.16, 0.08), 0.8)
    M["pool"] = mat_simple("pool", (0.04, 0.07, 0.065), 0.6)
    M["water"] = mat_water()
    M["foam"] = mat_foam()
    M["grass"] = mat_grass()
    M["gravel"] = mat_gravel()
    M["hedge"] = mat_hedge()
    M["flowers"] = mat_flowers()
    M["foliage"] = mat_foliage("foliage", (0.06, 0.11, 0.025), True)
    M["foliage_core"] = mat_foliage("foliage_core", (0.02, 0.045, 0.01), False)
    M["bark"] = mat_simple("bark", (0.07, 0.055, 0.04), 0.85, var=0.4, scale=4, bump=0.5)
    M["flag"] = mat_flag()
    return M


# =============================================================================
#  Mesh creation
# =============================================================================
def smooth_by_angle(me, angle=radians(32)):
    bm = bmesh.new()
    bm.from_mesh(me)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        if not e.is_manifold or e.calc_face_angle(pi) > angle:
            e.smooth = False
    bm.to_mesh(me)
    bm.free()


def make_mesh(name, geo, mat, attr=None, origin=(0, 0, 0), smooth=True):
    me = bpy.data.meshes.new(name)
    if origin != (0, 0, 0):
        ox, oy, oz = origin
        verts = [(p[0] - ox, p[1] - oy, p[2] - oz) for p in geo.v]
    else:
        verts = geo.v
    me.from_pydata(verts, [], geo.f)
    if attr is not None and len(attr) == len(me.polygons) and any(attr):
        a = me.attributes.new("wid", 'FLOAT', 'FACE')
        a.data.foreach_set("value", attr)
    me.validate(clean_customdata=False)
    if smooth:
        smooth_by_angle(me)
    if mat is not None:
        me.materials.append(mat)
    return me


def make_obj(name, geo, mat, coll, attr=None, origin=(0, 0, 0), smooth=True):
    me = make_mesh(name, geo, mat, attr, origin, smooth)
    ob = bpy.data.objects.new(name, me)
    ob.location = origin
    coll.objects.link(ob)
    return ob


def bake_walls(coll, M):
    objs = []
    for w in WALLS:
        ob = make_obj("Wall_" + w.name, w.geo, M[w.mat], coll, smooth=False)
        if w.cut.f:
            cut = make_obj("Cut_" + w.name, w.cut, None, coll, smooth=False)
            md = ob.modifiers.new("Openings", 'BOOLEAN')
            md.operation = 'DIFFERENCE'
            md.object = cut
            try:
                md.solver = 'EXACT'
            except Exception:
                pass
            objs.append((ob, cut, w.smooth, w.mat))
        else:
            if w.smooth:
                smooth_by_angle(ob.data)
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    for ob, cut, sm, mname in objs:
        ev = ob.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(ev)
        old = ob.data
        ob.modifiers.clear()
        ob.data = me
        bpy.data.meshes.remove(old)
        if sm:
            smooth_by_angle(me, radians(20))
        while len(me.materials):
            me.materials.pop()
        me.materials.append(M[mname])
        cm = cut.data
        bpy.data.objects.remove(cut)
        bpy.data.meshes.remove(cm)


def build_flag(coll, M):
    if not FLAG:
        return
    W, H, nx, nz = 3.3, 2.1, 36, 22
    v, f = [], []
    for j in range(nz + 1):
        for i in range(nx + 1):
            x = W * i / nx
            z = -H * j / nz
            t = x / W
            y = 0.22 * t * sin(2.4 * x - 0.6 * j / nz) + 0.06 * t * sin(6.0 * x + 1.3)
            zz = z - 0.12 * t * t
            v.append((x + 0.05, y, zz))
    for j in range(nz):
        for i in range(nx):
            a = j * (nx + 1) + i
            f.append((a, a + 1, a + nx + 2, a + nx + 1))
    ob = make_obj("Flag", Geo(v, f), M["flag"], coll)
    ob.location = (FLAG["x"], FLAG["y"], FLAG["z"])
    ob.rotation_euler = (0, 0, radians(-25))
    mod = ob.modifiers.new("Thickness", 'SOLIDIFY')
    mod.thickness = 0.01


def find_font():
    here = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else ""
    cands = [os.path.join(here, "fonts", n) for n in ("Cinzel-Regular.ttf", "Cinzel.ttf", "Trajan.ttf")]
    cands += ["C:/Windows/Fonts/times.ttf", "C:/Windows/Fonts/georgia.ttf",
              "/System/Library/Fonts/Supplemental/Times New Roman.ttf", "/Library/Fonts/Times New Roman.ttf",
              "/System/Library/Fonts/Supplemental/Georgia.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
              "/usr/share/fonts/truetype/freefont/FreeSerif.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"]
    for c in cands:
        if c and os.path.exists(c):
            try:
                return bpy.data.fonts.load(c, check_existing=True)
            except Exception:
                pass
    return None


def text(coll, name, body, size, loc, mat, extrude=0.03, spacing=1.15, rot=(pi / 2, 0, 0)):
    cu = bpy.data.curves.new(name, 'FONT')
    cu.body = body
    cu.size = size
    cu.extrude = extrude
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    cu.space_character = spacing
    cu.bevel_depth = 0.004 * size / 0.5
    font = find_font()
    if font:
        cu.font = font
    ob = bpy.data.objects.new(name, cu)
    ob.location = loc
    ob.rotation_euler = rot
    cu.materials.append(mat)
    coll.objects.link(ob)
    return ob


def build_texts(coll, M):
    # portico frieze inscription (gilded bronze letters)
    text(coll, "Inscription_Frieze", NAME, 0.56, (0, -22.25, PN_TOP + 0.85), M["gold"], 0.03, 1.22)
    # date under the tympanum emblem
    text(coll, "Inscription_Year", YEAR, 0.34, (0, -22.0, ENT_TOP + 0.38), M["gold"], 0.02, 1.4)
    # gate name plate (both sides)
    gh = 3.7
    text(coll, "GateSign_Front", NAME, 0.36, (0, -118.07, gh + 1.2), M["gold"], 0.02, 1.15)
    text(coll, "GateSign_Back", NAME, 0.36, (0, -117.93, gh + 1.2), M["gold"], 0.02, 1.15, rot=(pi / 2, 0, pi))
    for s in (-1, 1):
        text(coll, "PierPlaque%+d" % s, "RANDBOSARA" if s < 0 else YEAR, 0.17,
             (s * 7.5, -118.96, 1.9), M["iron"], 0.01, 1.1)


# =============================================================================
#  World, cameras, render
# =============================================================================
def setup_world(sc):
    w = bpy.data.worlds.new("RB_Sky")
    sc.world = w
    try:
        w.use_nodes = True
    except Exception:
        pass
    nt = w.node_tree
    nt.nodes.clear()
    sky = nt.nodes.new("ShaderNodeTexSky")
    types = sky.bl_rna.properties["sky_type"].enum_items.keys()
    for t in ("MULTIPLE_SCATTERING", "NISHITA", "SINGLE_SCATTERING"):
        if t in types:
            sky.sky_type = t
            break
    sky.sun_elevation = radians(SUN_ELEVATION)
    sky.sun_rotation = radians(SUN_ROTATION)
    sky.sun_disc = True
    for attr, val in (("altitude", 120.0), ("air_density", 1.0), ("aerosol_density", 2.2),
                      ("dust_density", 2.2), ("ozone_density", 1.0), ("sun_intensity", 1.0),
                      ("sun_size", radians(0.6))):
        if hasattr(sky, attr):
            try:
                setattr(sky, attr, val)
            except Exception:
                pass
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.32
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sky.outputs[0], bg.inputs[0])
    nt.links.new(bg.outputs[0], out.inputs[0])


def add_camera(coll, name, loc, look_xy, lens, shift_y=0.0, pitch=0.0, shift_x=0.0):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.shift_y = shift_y
    cd.shift_x = shift_x
    cd.clip_end = 3000
    cd.sensor_width = 36
    ob = bpy.data.objects.new(name, cd)
    ob.location = loc
    yaw = atan2(look_xy[1] - loc[1], look_xy[0] - loc[0]) - pi / 2
    ob.rotation_euler = (pi / 2 + pitch, 0, yaw)
    coll.objects.link(ob)
    return ob


def setup_render(sc, samples, res):
    sc.render.engine = 'CYCLES'
    cy = sc.cycles
    cy.samples = samples
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.02
    cy.use_denoising = True
    try:
        cy.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    cy.max_bounces = 8
    cy.diffuse_bounces = 3
    cy.glossy_bounces = 4
    cy.transmission_bounces = 8
    cy.transparent_max_bounces = 24
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.sample_clamp_indirect = 8.0
    w, h = (int(x) for x in res.lower().split("x"))
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'
    sc.render.film_transparent = False
    vs = sc.view_settings
    for vt in ("AgX", "Filmic"):
        try:
            vs.view_transform = vt
            break
        except Exception:
            pass
    for look in ("AgX - Medium High Contrast", "AgX - Base Contrast", "Medium High Contrast"):
        try:
            vs.look = look
            break
        except Exception:
            pass
    vs.exposure = -0.5


def clear_scene():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.curves, bpy.data.cameras, bpy.data.lights,
                 bpy.data.worlds):
        for d in list(coll):
            try:
                coll.remove(d)
            except Exception:
                pass
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)


def main():
    opts = parse_args()
    clear_scene()
    sc = bpy.context.scene
    root = bpy.data.collections.new("RandBosara Presidential House")
    sc.collection.children.link(root)
    colls = {}
    for n in ("Palace", "Garden", "Trees", "Lettering", "Cameras"):
        colls[n] = bpy.data.collections.new(n)
        root.children.link(colls[n])

    print("[RandBosara] materials")
    M = build_materials()
    print("[RandBosara] palace")
    build_palace()
    print("[RandBosara] garden")
    build_garden()
    print("[RandBosara] meshes")
    garden_keys = {"Lawn", "Gravel", "hedge", "flowers", "water", "pool", "FountainWater", "FountainFoam"}
    for key, geo in B.geo.items():
        coll = colls["Garden"] if key in garden_keys else colls["Palace"]
        make_obj("RB_" + key, geo, M[B.mat[key]], coll, attr=B.attr[key], origin=B.origin[key],
                 smooth=key not in ("Lawn",))
    print("[RandBosara] walls + openings (boolean)")
    bake_walls(colls["Palace"], M)
    build_flag(colls["Palace"], M)
    build_texts(colls["Lettering"], M)
    print("[RandBosara] trees")
    build_trees(colls["Trees"], M)
    setup_world(sc)

    cams = {
        "hero": add_camera(colls["Cameras"], "CAM_Hero", (-16.0, -101.0, 1.7), (-5.0, -14.0), 24, 0.12),
        "gate": add_camera(colls["Cameras"], "CAM_Gate", (0.0, -140.0, 1.65), (0.0, 0.0), 32, 0.16),
        "aerial": add_camera(colls["Cameras"], "CAM_Aerial", (-118.0, -178.0, 72.0), (0.0, -30.0), 38, 0.0,
                             pitch=radians(-22)),
        "fountain": add_camera(colls["Cameras"], "CAM_Fountain", (0.6, -92.5, 1.2), (-0.6, -10.0), 24, 0.2),
        "portico": add_camera(colls["Cameras"], "CAM_Portico", (-15.0, -42.0, 1.7), (-2.0, -18.0), 22, 0.25),
    }
    sc.camera = cams["hero"]
    setup_render(sc, int(opts["samples"]), opts["res"])

    if opts["save"]:
        path = os.path.abspath(opts["save"])
        try:
            bpy.ops.file.pack_all()
        except Exception:
            pass
        bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
        print("[RandBosara] saved", path)
    if opts["render"]:
        outdir = os.path.abspath(opts["render"])
        os.makedirs(outdir, exist_ok=True)
        for key in [c.strip() for c in opts["cams"].split(",") if c.strip()]:
            if key not in cams:
                continue
            sc.camera = cams[key]
            sc.render.filepath = os.path.join(outdir, "randbosara_%s.png" % key)
            print("[RandBosara] rendering", key)
            bpy.ops.render.render(write_still=True)
    print("[RandBosara] done")


if __name__ == "__main__":
    main()
