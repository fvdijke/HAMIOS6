"""python tools/render_ft950.py [folder]: the pictures of the FT-950 window, as in a photo studio (numpy only).

The front is a height and a material for every point. A camera that looks a little from above sees it, under a large
soft lamp above, a white wall at either side and a narrow light strip below. For every point: how much of the sky is
free (soft shadows, dark gaps), what the lamps give, and what the surface mirrors. The places of the keys and knobs
come from hud/ft950_draw.py; run this again after changing them. About a quarter of an hour on four cores.

    front            the radio with everything at rest, knobs included
    lit down downlit only the keys, in that state
    knob_…           what turns, in a few positions (see TURNS)
    cup              the finger hollow of the dial

QUICK=1: half size, for trying. ONLY=x,y,w,h: one piece of the front as piece.png."""

import math
import os
import sys
import time
from multiprocessing import Pool

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen

from hud import ft950_draw as D

f4 = np.float32
QUICK = bool(os.environ.get("QUICK"))
OUT = 1 if QUICK else 2                                      # pixels of the picture in one unit
SS = 2                                                       # points in one pixel, each way
RES = OUT * SS
T = D.TILT
W, H, TOTAL = D.W, D.H, D.TOTAL_H
D.SANS[:] = ["Helvetica Neue", "Helvetica", "Arial"]
INK = (.44, .455, .45)


# ── small tools ──────────────────────────────────────────────────────────────
def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def box(a, n, ax):
    a = np.moveaxis(a, ax, 0)
    q = np.concatenate([np.repeat(a[:1], n + 1, 0), a, np.repeat(a[-1:], n, 0)]).astype(np.float64).cumsum(0)
    return np.moveaxis(((q[2 * n + 1:] - q[:-2 * n - 1]) / (2 * n + 1)).astype(f4), 0, ax)


def blur(a, r):
    n = max(1, round(r * .62))
    for _ in range(3):
        a = box(box(a, n, 0), n, 1)
    return a


def noise(seed, size, n=1024):
    z = np.random.default_rng(seed).normal(size=(n, n)).astype(f4)
    z = np.tile(z, (2, 2))[: n + 64, : n + 64]
    z = blur(z, size)[32:n + 32, 32:n + 32]
    return z / z.std()


FINE, COARSE = noise(3, .3 * RES), noise(4, .8 * RES)


def rbox(x, y, x0, y0, x1, y1, r):
    """Distance to a rounded box (negative inside)."""
    cx, cy, a, b = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 - r, (y1 - y0) / 2 - r
    u, v = np.abs(x - cx) - a, np.abs(y - cy) - b
    return np.hypot(np.maximum(u, 0), np.maximum(v, 0)) + np.minimum(np.maximum(u, v), 0) - r


def rpoly(x, y, pts, r):
    """Distance to a convex shape with rounded corners."""
    k, s, n = 2.2 / max(r, .3), 0.0, len(pts)
    for i in range(n):
        (ax, ay), (bx, by) = pts[i], pts[(i + 1) % n]
        m = math.hypot(bx - ax, by - ay)
        s = s + np.exp(np.minimum(40, k * ((x - ax) * (by - ay) - (y - ay) * (bx - ax)) / m))
    return np.log(np.maximum(s, 1e-9)) / k


def corners(q, g=0.0):
    x0, x1, y0, y1 = q.x - q.w / 2, q.x + q.w / 2, q.y - q.h / 2, q.y + q.h / 2
    a, b, c, d = q.cut
    return [(x0 + a - g, y0 - g), (x1 - b + g, y0 - g), (x1 - c + g, y1 + g), (x0 + d - g, y1 + g)]


# ── light ────────────────────────────────────────────────────────────────────
#         where (x right, y down, z to you)   half width, height   strength
LAMPS = (((-.10, -.80, .60), (.95, .42), 9),               # the large lamp above
         ((-.93, -.10, .42), (.30, .80), 1.5),              # white walls
         ((.93, -.05, .42), (.30, .80), 1.1),
         ((-.05, .52, .85), (1.6, .11), 22))               # strip below: the bright lines on the keys
SKY = .05


def _frame(c):
    c = np.array(c, f4) / np.linalg.norm(c)
    a = np.cross((0, 1, 0), c)
    a /= np.linalg.norm(a)
    return c, a.astype(f4), np.cross(c, a).astype(f4)


FRAMES = [(_frame(c), w, k) for c, w, k in LAMPS]


def seen(dx, dy, dz, wide):
    """What a surface of this roughness mirrors from direction d."""
    out = SKY * (.5 + .5 * np.clip(-dy, -1, 1)) + 0 * dx
    for (c, a, b), (wa, wb), k in FRAMES:
        q = dx * c[0] + dy * c[1] + dz * c[2]
        ok = q > .05
        q = np.maximum(q, .05)
        u, v = (dx * a[0] + dy * a[1] + dz * a[2]) / q, (dx * b[0] + dy * b[1] + dz * b[2]) / q
        e = k * ok
        if wb < .2:                                          # the strip only shows in what is smooth
            e = e * step(.40, .16, wide)
        for t, w in ((u, wa), (v, wb)):
            e = e * .5 * (np.tanh((t + w) / wide) - np.tanh((t - w) / wide))
        out = out + e
    return out


# directions for the diffuse light
AZ = 16
AZS = [(math.cos(2 * math.pi * (i + .5) / AZ), math.sin(2 * math.pi * (i + .5) / AZ)) for i in range(AZ)]
ELS = (.13, .4, .68, .92)                                    # sine of the height above the front


# ── the model ────────────────────────────────────────────────────────────────
class Piece:
    """Heights and materials on a grid; x0…y1 in units."""

    def __init__(self, x0, y0, x1, y1, res, state="", turn=None, cup=False):
        self.res, self.state, self.turn, self.cup = res, state, turn or {}, cup
        self.x0, self.y0 = x0, y0
        self.w, self.h = round((x1 - x0) * res), round((y1 - y0) * res)
        self.X = (x0 + (np.arange(self.w, dtype=f4) + .5) / res)[None, :]
        self.Y = (y0 + (np.arange(self.h, dtype=f4) + .5) / res)[:, None]
        z = (self.h, self.w)
        self.z = np.zeros(z, f4)
        self.col = np.zeros((*z, 3), f4)
        self.rough, self.metal, self.grain = np.full(z, .5, f4), np.zeros(z, f4), np.zeros(z, f4)
        self.emit = np.zeros((*z, 3), f4)
        self.id = np.zeros(z, np.uint8)
        self.solid = np.zeros(z, f4)
        self.dull = np.ones(z, f4)                           # below 1: a pit that mirrors nothing
        self.build()

    def win(self, x0, y0, x1, y1):
        """The part of the grid in this box, or None."""
        a, b = max(0, math.floor((x0 - self.x0) * self.res)), min(self.w, math.ceil((x1 - self.x0) * self.res))
        c, d = max(0, math.floor((y0 - self.y0) * self.res)), min(self.h, math.ceil((y1 - self.y0) * self.res))
        if a >= b or c >= d:
            return None
        s = (slice(c, d), slice(a, b))
        return s, self.X[:, a:b], self.Y[c:d]

    def aa(self, d):
        """Distance → how much of the point is inside."""
        return np.clip(.5 - d * self.res, 0, 1).astype(f4)

    def paint(self, s, m, c=None, rough=None, metal=None, grain=None):
        if c is not None:
            k = m[..., None]
            self.col[s] = self.col[s] * (1 - k) + np.asarray(c, f4) * k
        for a, v in ((self.rough, rough), (self.metal, metal), (self.grain, grain)):
            if v is not None:
                a[s] += (v - a[s]) * m

    def drawn(self, draw, s=None):
        """How much of every point a drawing covers; s: only this part of the grid."""
        s = s or (slice(0, self.h), slice(0, self.w))
        w, h = s[1].stop - s[1].start, s[0].stop - s[0].start
        im = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        im.fill(0)
        p = QPainter(im)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self.res, self.res)
        p.translate(-self.x0 - s[1].start / self.res, -self.y0 - s[0].start / self.res)
        draw(p)
        p.end()
        return np.frombuffer(im.constBits(), np.uint8).reshape(h, w, 4)[:, :, 3].astype(f4) / 255

    def ink(self, draw, c=INK, rough=.55, s=None):
        """Print: a drawing with QPainter, thick enough to hide the grain."""
        self.paint(s or np.s_[:], self.drawn(draw, s), c, rough, 0, .25)

    # ── parts of the case ──
    def build(self):
        s, X, Y = np.s_[:], self.X, self.Y
        self.feet()
        body = rbox(X, Y, 0, 0, W, H, 15)
        m = self.aa(body)
        self.solid = np.maximum(self.solid, m)
        self.z += (40 - self.z) * m                          # the front lies 40 before the feet
        self.z -= m * 12 * step(-9, 0, body) ** 2            # its rounded border
        self.paint(s, m, (.030, .031, .032), .46, 0, 1)
        # two steps of the cover along the top
        for y, d in ((3.5, 1.6), (10.5, 1.5)):
            self.z -= m * d * np.exp(-((Y - y) / 1.1) ** 2)
        # the sunken part with the display, and below it the raised plates
        d = rbox(X, Y, 151, 38, 1808, 212, 6)
        self.z -= m * 6 * step(1.4, -1.6, d)
        for x0, y0, x1, y1 in ((7, 234, 520, 570), (528, 234, 746, 570), (754, 234, 1317, 570), (1326, 234, 1540, 570),
                               (1549, 234, 1832, 570)):
            d = rbox(X, Y, x0, y0, x1, y1, 5)
            self.z += m * 2.6 * step(.5, -1.7, d)
        # frames round groups of keys: an engraved line
        for x0, y0, x1, y1, r in ((12, 236.5, 514, 312, 5), (142, 333, 230, 420, 7)):
            d = np.abs(rbox(X, Y, x0, y0, x1, y1, r))
            self.z -= m * 3 * step(2.2, .6, d)
        for x0, x1 in ((531, 743), (1329, 1537)):            # a step above the round part of the lower knobs
            self.z -= m * 1.5 * step(396, 398, Y) * step(x0 - 1, x0, X) * step(x1 + 1, x1, X)
        self.window()
        self.power()
        for q in D.KEYS:
            if q.kind != "power":
                self.key(q)
        self.posts()
        self.sockets()
        self.ink(prints)
        self.ink(lambda p: brand(p), (.26, .172, .064), .4)
        self.ink(dim_prints, (.12, .125, .13))
        for q in D.KNOBS:
            self.knob(q)

    def feet(self):
        for x0 in (127, 1487):
            g = self.win(x0 - 4, 540, x0 + 229, TOTAL)
            if g is None:
                continue
            s, X, Y = g
            d = rbox(X, Y, x0, 500, x0 + 225, 664, 13)
            m = self.aa(d)
            u = (X - x0 - 112.5) / 112.5
            self.z[s] += m * (30 * np.sqrt(np.clip(1 - u * u, 0, 1)) - 14 * step(640, 664, Y) ** 2)
            self.z[s] -= m * 2 * np.exp(-((Y - 648) / 1.2) ** 2)
            self.solid[s] = np.maximum(self.solid[s], m)
            self.paint(s, m, (.012, .012, .0125), .34, 0, .12)

    def window(self):
        """Walls at both sides, the edge of the glass, and the dark glass itself (the display is drawn live)."""
        g = self.win(310, 34, 1360, 216)
        if g is None:
            return
        s, X, Y = g
        r = D.GLASS
        inside = self.aa(rbox(X, Y, 317, 41, 1352, 211, 1))
        slope = np.minimum(step(317, 355, X), step(1352, 1315, X))
        self.z[s] -= inside * (15 * np.minimum((X - 317) / 38, np.minimum((1352 - X) / 37, 1)).clip(0, 1))
        lip = np.minimum((Y - 41) / 3, (211 - Y) / 4).clip(0, 1)
        self.z[s] -= inside * 5 * lip * slope
        m = self.aa(rbox(X, Y, r.left(), r.top(), r.right(), r.bottom(), 1.5))
        self.paint(s, m, (.0015, .0016, .002), .06, 0, 0)

    def pocket(self, d, s, depth=13, soft=1.2):
        """A hole with a rounded border; its walls are black."""
        self.z[s] -= 1.6 * step(3.2, 0, d) * step(-1, 1, d + 1)
        m = self.aa(d)
        self.z[s] -= depth * step(.4, -soft, d)
        self.paint(s, m, (.006, .006, .0065), .5, 0, .3)

    def power(self):
        q = D.BY_NAME["POWER"]
        g = self.win(20, 66, 136, 200)
        if g is None:
            return
        s, X, Y = g
        for x in (30.5, 124.5):                              # a guard at either side
            d = rbox(X, Y, x - 5, 81, x + 5, 184, 2)
            self.z[s] += 9 * step(.4, -2.6, d)
            self.paint(s, self.aa(d), rough=.33, grain=.5)
        self.pocket(rbox(X, Y, 42, 72, 113, 193, 10), s, 15)
        d = rbox(X, Y, q.x - 27.5, 84, q.x + 27.5, 185, 5)
        m = self.aa(d)
        t = (Y - 84) / 101
        lean = 11 - 15 * t if self.state.startswith("down") else 5 + 10 * (t - .5) ** 2 * 4 - 6 * t      # a hollow rocker
        self.z[s] += m * (17 + lean - 5 * step(-5, 0, d) ** 2)
        self.paint(s, m, (.020, .020, .021), .27, 0, .3)

        def sign(p):
            c = QPen(Qt.GlobalColor.white, 3.4)
            c.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(c)
            p.setBrush(Qt.BrushStyle.NoBrush)
            b = QRectF(q.x - 11.5, 124, 23, 23)
            a = QPainterPath()
            a.arcMoveTo(b, 52)
            a.arcTo(b, 52, -284)
            p.drawPath(a)
            p.drawLine(QPointF(q.x, 121), QPointF(q.x, 134))
        lit = "lit" in self.state
        self.ink(sign, (.60, .075, .045) if lit else (.16, .03, .025), .4, s)
        if lit:
            self.shine(sign, (.62, .05, .02), s)

    def shine(self, draw, c, s):
        self.emit[s] += self.drawn(draw, s)[..., None] * np.array(c, f4)

    # ── keys ──
    def lamp(self, s, d, c, lit, strong=1.0):
        """A little window of coloured plastic, a bit sunk; lit it shines, with hardly any glow round it."""
        m = self.aa(d)
        self.z[s] -= 1.1 * step(.8, -.4, d)
        q = QColor(c)
        rgb = np.array([q.redF(), q.greenF(), q.blueF()], f4) ** 2.2
        self.paint(s, m, rgb * .5 if lit else (.10, .105, .135), .2, 0, 0)
        if lit:
            core = .72 + .28 * step(0, -4, d)
            self.emit[s] += (m * core * strong)[..., None] * (rgb * .95 + .02)
            self.emit[s] += (.05 * np.exp(-np.maximum(d, 0) / 1.8) * (1 - m))[..., None] * rgb

    def key(self, q):
        g = self.win(q.x - q.w / 2 - 16, q.y - q.h / 2 - 16, q.x + q.w / 2 + 16, q.y + q.h / 2 + 16)
        if g is None:
            return
        s, X, Y = g
        lit = "lit" in self.state and bool(q.lamp)
        push = 5.5 if self.state.startswith("down") else 0
        x0, x1, y0, y1 = q.x - q.w / 2, q.x + q.w / 2, q.y - q.h / 2, q.y + q.h / 2
        if q.kind == "slot":
            self.pocket(rbox(X, Y, x0 - 6, y0 - 7, x1 + 6, y1 + 8, 7), s)
            d = rbox(X, Y, x0, y0, x1, y1, 2.2)
            m = self.aa(d)
            v = Y - q.y
            fold = q.h * .14                                 # the top leans back, then folds down towards you
            up, line = 21 + .10 * v, 21 + .10 * fold - .21 * (v - fold)            # the line mirrors the light strip
            down = 21 + .10 * fold - .21 * 2.8 - .95 * (v - fold - 2.8)
            top = -np.logaddexp(np.logaddexp(-up * 5, -line * 5), -down * 5) / 5
            self.z[s] += m * (np.maximum(top, 12) - push - 2.2 * step(-1.8, .2, d) ** 2)
            self.paint(s, m, (.036, .037, .041), .25, 0, .28)
            if q.lamp:
                w = 5.2 if q.w < 40 else 7.8
                self.lamp(s, rbox(X, Y, q.x - w, q.y - 5.6, q.x + w, q.y + .8, .8), q.lamp, lit, 1.1)
        elif q.kind == "text":
            blue = q.fill == "blue"
            self.pocket(rpoly(X, Y, corners(q, 4.5), 6), s)
            d = rpoly(X, Y, corners(q), 2.4)
            m = self.aa(d)
            v = (Y - q.y) / q.h
            self.z[s] += m * (20 - push + 2.6 * (1 - 4 * v * v) + 1.5 * v - 3.4 * step(-3, .3, d) ** 2)
            self.paint(s, m, (.030, .098, .34) if blue else (.017, .0172, .018), .2 if blue else .3, 0, .06 if blue else .3)
            if q.name == "C.S":                              # with a white plate for your own function
                e = rpoly(X, Y, [(x0 + 9, y0 + 5), (x1 - 13, y0 + 5), (x1 - 8, y1 - 5), (x0 + 9, y1 - 5)], 2)
                self.paint(s, self.aa(e), (.19, .235, .25), .35, 0, 0)
        elif q.kind == "round":
            r = np.hypot(X - q.x, Y - q.y)
            self.pocket(r - 24, s)
            m = self.aa(r - 19)
            self.z[s] += m * (21 - push - 2.4 * np.clip(1 - (r / 17) ** 2, 0, 1) - 3 * step(16, 19.4, r) ** 2)
            self.paint(s, m, (.017, .0172, .018), .33, 0, .45)
            if q.lamp:
                self.lamp(s, rbox(X, Y, q.x - 4.8, q.y - 4.8, q.x + 4.8, q.y + 4.8, 1), q.lamp, lit, 1.1)
        elif q.kind == "bar":
            self.pocket(rbox(X, Y, x0 - 3.5, y0 - 3.5, x1 + 3.5, y1 + 3.5, 5), s, 9)
            d = rbox(X, Y, x0, y0, x1, y1, 2.6)
            m = self.aa(d)
            v = (Y - q.y) / q.h
            self.z[s] += m * (15 - push * .6 - 5 * v * v * 2 - 2 * step(-2.4, .2, d) ** 2)
            c = QColor(q.lamp)
            rgb = np.array([c.redF(), c.greenF(), c.blueF()], f4) ** 2.2
            self.paint(s, m, rgb * .55 if lit else (.10, .15, .23), .22, 0, .05)
            if lit:
                self.emit[s] += (m * (.62 + .25 * step(0, -6, d)))[..., None] * (rgb * .8 + .02)
                self.emit[s] += (.05 * np.exp(-np.maximum(d, 0) / 2) * (1 - m))[..., None] * rgb
        elif q.kind == "band":
            self.pocket(rbox(X, Y, x0 - 6, y0 - 5.5, x1 + 6, y1 + 6, 6), s)
            d = rbox(X, Y, x0, y0, x1, y1, 4)
            m = self.aa(d)
            v = (Y - q.y) / q.h
            self.z[s] += m * (19 - push - 2.2 * (1 - 4 * v * v) - 2.6 * step(-2.6, .3, d) ** 2)      # a slightly hollow face
            self.paint(s, m, (.014, .0142, .015), .26, 0, .22)
        if q.kind in ("text", "band"):
            self.ink(lambda p: key_text(p, q), (.50, .58, .68) if q.fill == "blue" else
                     (.018, .02, .022) if q.name == "C.S" else INK, s=s)
            if q.kind == "band":
                self.ink(lambda p: key_figure(p, q), (.62, .06, .035), s=s)

    def posts(self):
        """The small bars between the keys."""
        bars = [(1464 + 94.5 * i, 55 + 41.5 * j, 4.5, 19) for i in range(2) for j in range(4)]
        bars += [(1724.8, 87, 4.5, 58), (1724.8, 169, 4.5, 58), (1692.5, 126.5, 40, 5), (1757, 126.5, 40, 5),
                 (826, 298, 4, 28), (1247, 298, 4, 28)]
        bars = [(x - w / 2, y if h == 19 else y - h / 2, x + w / 2, (y if h == 19 else y - h / 2) + h) for x, y, w, h in bars]
        bars += [(792, 369, 850, 375), (792, 415.5, 846, 421.5), (792, 466, 856, 475), (792, 515, 881, 523),
                 (1222, 369, 1281, 375), (1226, 415.5, 1281, 421.5), (1214, 463.5, 1281, 469.5), (1194, 511.5, 1281, 518.5)]
        for x0, y0, x1, y1 in bars:
            g = self.win(x0 - 4, y0 - 4, x1 + 4, y1 + 4)
            if g is None:
                continue
            s, X, Y = g
            d = rbox(X, Y, x0, y0, x1, y1, 1.4)
            m = self.aa(d)
            base = 40 + 2.6 - 3
            self.z[s] += m * (base - self.z[s] - 2.5 * step(-2, .2, d))
            self.paint(s, m, (.022, .0225, .023), .34, 0, .5)

    # ── sockets ──
    def sockets(self):
        for x, y in ((69, 379), (197, 517)):
            g = self.win(x - 40, y - 40, x + 40, y + 40)
            if g is None:
                continue
            s, X, Y = g
            r = np.hypot(X - x, Y - y)
            self.z[s] += 2.5 * step(34.5, 33, r) - 3.4 * np.exp(-((r - 30) / 1.3) ** 2)
            self.paint(s, self.aa(r - 33), (.012, .012, .0125), .3, 0, .3)
            self.z[s] += 7 * step(21.5, 19.5, r) - 1.5 * step(18.6, 16, r) - 60 * step(15.6, 15, r)
            self.paint(s, self.aa(r - 21), (.60, .59, .57), .17, 1, 0)
            self.z[s] -= .7 * np.exp(-((r - 19) / .5) ** 2)
            self.paint(s, self.aa(r - 15.2), (.006, .005, .005), .3, 0, 0)
            e = np.abs(np.hypot(X - x, Y - y - 1.5) - 12.2)              # the spring deep inside
            self.paint(s, self.aa(e - .9) * (Y > y + 4), (.20, .13, .055), .3, 1, 0)
        x, y = 68, 512
        g = self.win(x - 62, y - 62, x + 62, y + 62)
        if g is None:
            return
        s, X, Y = g
        r, a = np.hypot(X - x, Y - y), np.degrees(np.arctan2(X - x, y - Y))
        self.z[s] -= 7 * step(54, 52.5, r)
        self.paint(s, self.aa(r - 53), (.005, .005, .0055), .4, 0, .3)
        self.z[s] += 24 * step(47, 45.5, r) - 1.6 * step(43.5, 46.5, r) * step(47, 45.5, r) - 2.2 * step(41, 38.8, r) - 34 * step(35.2, 34, r)
        for v in (42.6, 40.6):                                           # screw thread
            self.z[s] -= .55 * np.exp(-((r - v) / .6) ** 2)
        m = self.aa(r - 46.5)
        self.paint(s, m, (.62, .60, .565), .2, 1, 0)
        for t in (-42, 68, 140):                                          # the notches of the ring
            e = np.maximum(np.abs((a - t + 180) % 360 - 180) * r * math.pi / 180 - 3.4, 38.5 - r)
            self.z[s] -= 7 * step(.6, -.6, e) * m
            self.paint(s, self.aa(e) * m, (.10, .095, .09), .4, 1, 0)
        self.paint(s, self.aa(r - 34.8), (.0075, .0075, .008), .3, 0, .15)
        e = rbox(X, Y, x - 5, y - 36, x + 5, y - 29, 2)                    # the key at the top
        self.z[s] += 26 * step(.5, -1, e)
        self.paint(s, self.aa(e), (.45, .44, .42), .25, 1, 0)
        for px, py in [D.polar(20.5, 25.7 + i * 360 / 7) for i in range(7)] + [(0, 0)]:
            e = np.hypot(X - x - px, Y - y - py)
            self.z[s] += 19 * np.sqrt(np.clip(1 - (e / 3.5) ** 2, 0, 1)) - 2 * step(6.2, 5.6, e)
            self.paint(s, self.aa(e - 3.3), (.70, .66, .58), .18, 1, 0)

    # ── knobs ──
    def collar(self, s, r, R, width=9):
        """The ring round a large knob, and the dark groove in which it turns."""
        t = (R - r) / width                                                # 0 outside … 1 inside
        inside = self.aa(r - R)
        self.z[s] += inside * (47 - self.z[s])
        self.z[s] += inside * (4.5 * np.sqrt(np.clip(1 - (2 * t - 1) ** 2, 0, 1)) * (t < 1) - 17 * step(.95, 1.25, t))
        self.paint(s, inside, (.026, .027, .028), .36, 0, .55)
        self.paint(s, self.aa(r - R + width + .5), (.005, .005, .0055), .45, 0, .2)

    def turned(self, s, r, rows, col=(.021, .0212, .022), rough=.38, grain=.5, no=0):
        """A round body: rows of (radius, height) from outside to inside."""
        rs, zs = zip(*rows)
        m = self.aa(r - rs[0])
        self.z[s] += m * (40 + np.interp(-r, [-v for v in rs], zs) - self.z[s])
        self.paint(s, m, col, rough, 0, grain)
        self.id[s] = np.where(m > .5, no, self.id[s])
        return m

    def knob(self, q):
        kind = "SMALL" if q.name in D.SMALL else q.name
        g = self.win(q.x - 180 if kind == "DIAL" else q.x - 116, q.y - 180 if kind == "DIAL" else q.y - 116,
                     q.x + 180 if kind == "DIAL" else q.x + 116, q.y + 180 if kind == "DIAL" else q.y + 116)
        if g is None or kind == "RF GAIN":
            return
        s, X, Y = g
        x, y = X - q.x, Y - q.y
        r = np.hypot(x, y)
        no = 1 + D.KNOBS.index(q)

        def wave(n, turn, sharp=1.0):
            """0…1…0, n times round."""
            p = np.abs((((np.arctan2(x, -y) * (180 / math.pi) - turn) * (n / 360)) % 1) * 2 - 1).astype(f4)
            return step(.5 - .5 * sharp, .5 + .5 * sharp, p)

        def slots(n, turn, at, long, deep, wide):
            """Little square pits in a ring; one straight above at turn 0."""
            p = ((np.arctan2(x, -y) * (180 / math.pi) - turn) * (n / 360) + .5) % 1 - .5
            e = np.maximum(np.abs(p) * 2 * math.pi / n * r - wide, np.abs(r - at) - long)
            self.z[s] -= deep * step(.45, -.45, e)
            self.paint(s, self.aa(e), (.006, .006, .0065), .5)
            self.dull[s] *= 1 - .85 * self.aa(e)
        turn = self.turn.get(kind, 0.0)
        if kind == "DIAL":
            self.collar(s, r, 177, 11)
            self.turned(s, r, [(148.5, 8), (148, 26), (146.5, 29), (138.5, 32.5), (137, 32), (136.6, 58), (127.8, 111), (127, 115),
                               (125, 117.5), (114.6, 118.5), (113.8, 117), (113, 118), (111.6, 128), (110, 129.6), (107, 130), (0, 130)], no=no)
            self.paint(s, step(147.5, 146, r) * step(137, 138.5, r), (.034, .035, .036), .33, 0, .35)
            slots(36, turn, 144.4, 3.6, 5, 4.6)
            rib = step(137.2, 136.2, r) * step(127.6, 128.8, r)
            self.paint(s, rib, (.060, .061, .064), .30, 0, .2)
            self.z[s] -= rib * 15 * wave(144, turn, .8)
            self.paint(s, rib * wave(144, turn, .6), (.008, .008, .0085))
            self.dull[s] *= 1 - .7 * rib * wave(144, turn, .6)
            self.paint(s, step(127.5, 126.5, r) * step(113.5, 114.5, r), (.034, .035, .036), .33, 0, .3)
            slots(36, turn, 120, 2.6, 5, 2.5)
            self.paint(s, step(110.5, 109, r), (.0165, .0168, .0175), .55, 0, 1.7)
            self.id[s] = np.where(r < 110.6, 100, self.id[s])              # the flat front stays as it is
            if self.cup:
                e = np.hypot(x, y - D.CUP_AT)
                self.z[s] -= 3.2 * np.exp(-((e - 35.5) / 1.3) ** 2)
                self.z[s] += 2.6 * np.exp(-((e - 32) / 1.8) ** 2)
                self.z[s] -= 15 * np.sqrt(np.clip(1 - (e / 31) ** 2, 0, 1)) ** 1.1
                self.paint(s, self.aa(e - 34.5), (.010, .010, .0105), .13, 0, .04)
                self.id[s] = np.where(e < 40, 200, self.id[s])
        elif kind == "SUB":
            self.collar(s, r, 108.5, 9)
            self.turned(s, r, [(95.5, 8), (95, 18), (94.6, 40), (85, 94), (84, 99), (82.6, 101.6), (74.6, 102.4), (73.9, 101),
                               (73.3, 102), (72, 111), (70.6, 113.4), (68, 114), (0, 114)], no=no)
            rib = step(95.6, 94, r) * step(84.6, 85.8, r)
            self.paint(s, rib, (.060, .061, .064), .30, 0, .2)
            self.z[s] -= rib * 15 * wave(112, turn, .8)
            self.paint(s, rib * wave(112, turn, .6), (.008, .008, .0085))
            self.dull[s] *= 1 - .7 * rib * wave(112, turn, .6)
            self.paint(s, step(84.5, 83.5, r) * step(73.6, 74.6, r), (.034, .035, .036), .33, 0, .3)
            slots(28, turn, 78.8, 2.2, 5, 2.4)
            self.paint(s, step(71, 69.6, r), (.0165, .0168, .0175), .55, 0, 1.7)
            self.id[s] = np.where(r < 71, 100, self.id[s])
        elif kind == "SELECT":
            self.collar(s, r, 85, 8)
            self.turned(s, r, [(67.5, 6), (67, 18), (65.5, 20.5), (58, 23), (56.8, 22), (56.4, 40), (46.2, 84), (45, 89), (43, 92),
                               (40, 92.4), (0, 92.4)], no=no)
            slots(24, turn, 63.4, 4, 4, 5)
            rib = step(56.6, 55.6, r) * step(45, 46.4, r)
            self.paint(s, rib, (.060, .061, .064), .30, 0, .2)
            self.z[s] -= rib * 11 * wave(72, turn, .8)
            self.paint(s, rib * wave(72, turn, .6), (.008, .008, .0085))
            self.dull[s] *= 1 - .7 * rib * wave(72, turn, .6)
            self.paint(s, step(43.5, 42, r), (.0165, .0168, .0175), .55, 0, 1.7)
            self.id[s] = np.where(r < 43.4, 100, self.id[s])
        elif kind == "AF GAIN":
            self.collar(s, r, 85, 8)
            t = self.turn.get("RF GAIN", 0.0)
            self.turned(s, r, [(69, 6), (68.5, 17), (67, 19.5), (57.5, 25), (56.4, 23)], no=no - 1)
            slots(24, t, 65.4, 4, 4, 4.6)
            self.turned(s, r, [(55.4, 24), (54.6, 34), (45, 86), (43.6, 90), (41.6, 92), (39, 92.4), (0, 92.4)], no=no)
            rib = step(55, 54, r) * step(43.5, 44.8, r)
            self.paint(s, rib, (.060, .061, .064), .30, 0, .2)
            self.z[s] -= rib * 10 * wave(72, turn, .8)
            self.paint(s, rib * wave(72, turn, .6), (.008, .008, .0085))
            self.dull[s] *= 1 - .7 * rib * wave(72, turn, .6)
            self.paint(s, step(42, 40.6, r), (.0165, .0168, .0175), .55, 0, 1.7)
            self.id[s] = np.where(r < 42, 100, self.id[s])
        else:
            self.turned(s, r, [(46.5, 0), (46, 9), (44.6, 11.5), (42.8, 14), (39.8, 30), (32, 56), (30.6, 59), (28.8, 60.6), (26, 61),
                               (0, 61)], no=no)
            rib = step(44, 42.8, r) * step(31, 33, r)
            self.paint(s, rib, (.060, .061, .064), .30, 0, .2)
            self.z[s] -= rib * 6 * wave(48, turn, .8)
            self.paint(s, rib * wave(48, turn, .6), (.009, .009, .0095))
            self.dull[s] *= 1 - .7 * rib * wave(48, turn, .6)
            self.paint(s, step(29.4, 28.2, r), (.0165, .0168, .0175), .55, 0, 1.7)
            self.id[s] = np.where(r < 29, 100, self.id[s])


# ── print ────────────────────────────────────────────────────────────────────
def _tick(p, x, y, r0, r1, a, w):
    (u, v), (m, n) = D.polar(r0, a), D.polar(r1, a)
    D.line(p, x + u, y + v, x + m, y + n, "#ffffff", w)


def prints(p):
    t = lambda x, y, s, z=15.4, **k: D.text(p, x, y, s, z, "#ffffff", spacing=k.pop("spacing", 7), **k)
    t(1722, 30, "MODE", 15)
    t(77, 67, "ON/OFF", 15.6)
    for s, x, y in (("ANT 1-2", 199, 63), ("MOX", 271, 63), ("TUNE", 199, 147), ("VOX", 271, 147)):
        t(x, y, s, 15.8)
    for i, s in enumerate(("MONI", "PROC", "SPOT", "BK-IN", "KEYER", "AGC")):
        t(65 + i * 79.4, 263, s, 15.6)
    t(75, 338, "PHONES", 15.6, fit=64)
    q = QPainterPath(QPointF(24.4, 340))                                       # headphones
    q.arcTo(QRectF(24.4, 326, 12.4, 14), 180, -180)
    q.lineTo(36.8, 340)
    D.shape(p, q, None, "#ffffff", 1.7)
    D.rect(p, 23.4, 338, 4.6, 8, 1.6, "#ffffff")
    D.rect(p, 33.2, 338, 4.6, 8, 1.6, "#ffffff")
    t(186, 367.5, "METER", 15.6)
    for s, x, y in (("MIC GAIN", 316, 331), ("SPEED", 457, 331), ("MONI", 315, 464), ("SQL", 458, 464)):
        t(x, y, s, 15.6, fit=74)
    for q in D.KNOBS:
        if q.name in D.SMALL:
            for i in range(11):
                _tick(p, q.x, q.y + 2, 47.5, 54.5 if i != 5 else 50.5, -150 + 30 * i, 2.1)
    t(75, 448, "MIC", 15.6)
    q = QPainterPath(QPointF(46, 436.5))
    q.lineTo(46, 448)
    q.lineTo(48.5, 448)
    q.arcTo(QRectF(42.6, 436.5, 11.5, 11.5), -90, 180)
    q.closeSubpath()
    D.shape(p, q, None, "#ffffff", 1.4)
    D.line(p, 48.6, 437, 48.6, 447.6, "#ffffff", 1.1)
    t(207, 478, "KEY", 15.6)
    D.line(p, 171, 477, 184, 477, "#ffffff", 1.6)                              # Morse key
    D.line(p, 172, 474, 184, 468.5, "#ffffff", 1.7)
    D.circle(p, 182, 467.6, 2.1, "#ffffff")
    for i, s in enumerate(("SHIFT", "WIDTH", "CONT")):
        t(565 + i * 70, 261, s, 15.6)
    for i, s in enumerate(("NOTCH", "\u00b5-TUNE", "CLEAR")):
        t(565 + i * 70, 326, s, 15.6, fit=61)
    t(637, 391.5, "SELECT", 15.6)
    for s, x, y in (("ATT", 1379, 264), ("IPO", 1487, 264), ("R.FLT", 1379, 329), ("N B", 1487, 329)):
        t(x, y, s, 15.6)
    t(1388, 390, "AF GAIN", 15.2, fit=61)
    t(1479, 390, "RF GAIN", 15.2, fit=61)
    D.circle(p, 1434, 385.5, 6, None, "#ffffff", 1.8)
    D.circle(p, 1434, 385.5, 2.8, "#ffffff")
    D.line(p, 1422, 385.5, 1428, 385.5, "#ffffff", 1.6)
    D.line(p, 1440, 385.5, 1446, 385.5, "#ffffff", 1.6)
    for s, x, w in (("RX CLAR", 1602, 65), ("TX CLAR", 1694, 64), ("CLEAR", 1788, 50)):
        t(x, 263, s, 14.8, width=w)
    q = QPainterPath(QPointF(1566, 258.5))                                    # the line round the clarifier keys
    q.lineTo(1562, 258.5)
    q.quadTo(1557, 258.5, 1557, 263.5)
    q.lineTo(1557, 312)
    q.quadTo(1557, 317, 1562, 317)
    q.lineTo(1822, 317)
    q.quadTo(1827, 317, 1827, 312)
    q.lineTo(1827, 263.5)
    q.quadTo(1827, 258.5, 1822, 258.5)
    q.lineTo(1816, 258.5)
    D.shape(p, q, None, "#ffffff", 1.5)
    D.line(p, 1638, 258.5, 1658, 258.5, "#ffffff", 1.5)
    D.line(p, 1730, 258.5, 1759, 258.5, "#ffffff", 1.5)
    t(1647, 334, "RX", 12.8)
    t(1737, 334, "TX", 12.8)
    t(1691, 347, "CLAR/VFO-B", 12.8, width=92)
    for s, x, y in (("BAND", 1579, 364), ("GRP", 1804, 364), ("MHz", 1569, 515), ("MCH", 1809, 515)):
        t(x, y, s, 14)


def dim_prints(p):
    """The grey words next to the lamps of VFO-A."""
    for s, x, y in (("QMB", 785, 270), ("RX", 897, 264), ("TX", 1172, 264)):
        D.text(p, x, y, s, 15.4, "#ffffff", spacing=12)


def brand(p):
    D.text(p, 460, 33, "YAESU", 23, "#ffffff", width=110, align="l", slab=True)
    D.text(p, 937, 33, "HF/50MHz  TRANSCEIVER", 14.4, "#ffffff", width=228, align="l")
    D.text(p, 1194, 33, "FT-950", 21, "#ffffff", width=89, align="l")


def arrow_label(p, name, size, c):
    """A ▸ B and A ⇄ B: the arrows drawn, not every font has them."""
    a, b = name[0], name[-1]
    both = "<" in name
    d = 17
    D.text(p, -d, size * .36, a, size, c)
    D.text(p, d, size * .36, b, size, c)
    if both:
        D.shape(p, D.poly((-6, -5.5), (6, -2.4), (-6, -.6)), c)
        D.shape(p, D.poly((6, 5.5), (-6, 2.4), (6, .6)), c)
    else:
        D.shape(p, D.poly((-6, -3.6), (6.5, 0), (-6, 3.6)), c)


def key_text(p, q):
    c = "#ffffff"
    p.save()
    a, b, e, d = q.cut
    p.translate(q.x + (a + d - b - e) / 4, q.y)
    if q.kind == "band":
        name = q.label[0]
        D.text(p, -q.w / 2 + 9, 4.4, name, 13.8 if len(name) < 5 else 12.6, c, align="l", spacing=3)
    elif ">" in q.name:
        arrow_label(p, q.name, 15.6, c)
    else:
        n = len(q.label)
        for i, s in enumerate(q.label):
            s = "C . S" if s == "C.S" else s
            D.text(p, 0, (i - (n - 1) / 2) * (q.size + 1.2) + q.size * .36, s, q.size, c, fit=q.w - 7, spacing=6)
    p.restore()


def key_figure(p, q):
    fig = q.label[1]
    if fig == ".":
        D.circle(p, q.x + 27, q.y + 4, 2, "#ffffff")
    elif fig:
        D.text(p, q.x + 27, q.y + 5.6, fig, 14.6, "#ffffff")


# ── from heights to a picture ────────────────────────────────────────────────
PAD, HIGH = 14, 172                                          # units round a tile; the highest point (40 + 130)


def shift(a, dx, dy):
    """a[y + dy, x + dx], the border repeated."""
    h, w = a.shape
    ys, xs = np.clip(np.arange(h) + dy, 0, h - 1), np.clip(np.arange(w) + dx, 0, w - 1)
    return a[ys[0]:ys[-1] + 1][ys - ys[0]][:, xs]


def shade(c: Piece, far):
    """The colour of every point of the piece, light added up linearly. far: heights of the whole front, 2 a unit."""
    r = c.res
    j, i = np.mgrid[0:c.h, 0:c.w]
    a, b = (j + round(c.y0 * r)) % FINE.shape[0], (i + round(c.x0 * r)) % FINE.shape[1]
    z = c.z
    bump = (FINE[a, b] * .075 + COARSE[a, b] * .017) * c.grain
    gy, gx = np.gradient(z + bump, 1 / r)
    k = 1 / np.sqrt(gx * gx + gy * gy + 1)
    n = -gx * k, -gy * k, k
    del a, b, i, j, bump, gx, gy
    # how high does something stand in every direction?
    sky = np.zeros((AZ, c.h, c.w), f4)
    fx = np.clip(((c.X[0] + 40) * 2).astype(int), 0, far.shape[1] - 1)
    fy = np.clip(((c.Y[:, 0] + 40) * 2).astype(int), 0, far.shape[0] - 1)
    for q, (ux, uy) in enumerate(AZS):
        t = np.zeros_like(z)
        for d in (.6, 1.3, 2.4, 4.2, 7, 11):
            t = np.maximum(t, (shift(z, round(ux * d * r), round(uy * d * r)) - z) / d)
        for d in (16, 23, 33, 47, 66, 92, 125):
            v = far[np.clip(fy + round(uy * d * 2), 0, far.shape[0] - 1)][:, np.clip(fx + round(ux * d * 2), 0, far.shape[1] - 1)]
            t = np.maximum(t, (v - z) / d)
        sky[q] = t / np.sqrt(1 + t * t)
    dif = np.zeros_like(z)
    free = np.zeros_like(z)
    for q, (ux, uy) in enumerate(AZS):
        for e in ELS:
            h = math.sqrt(1 - e * e)
            v = step(-.14, .14, e - sky[q])
            free += v * e
            light = float(seen(np.float32(ux * h), np.float32(uy * h), np.float32(e), .25))
            dif += light * v * np.maximum(0, n[0] * ux * h + n[1] * uy * h + n[2] * e)
    m = 1 / (AZ * len(ELS))
    dif *= 2 * m
    free *= 2 * m
    # the mirror image; the eye is at (0, -T, 1)
    ev = np.array((0, -T, 1)) / math.hypot(T, 1)
    nv = np.maximum(.02, n[1] * f4(ev[1]) + n[2] * f4(ev[2]))
    rx, ry, rz = 2 * nv * n[0], 2 * nv * n[1] - f4(ev[1]), 2 * nv * n[2] - f4(ev[2])
    w = (np.arctan2(ry, rx) / (2 * math.pi) * AZ - .5) % AZ
    q = w.astype(int)
    f = (w - q)[None]
    block = np.take_along_axis(sky, (q % AZ)[None], 0) * (1 - f) + np.take_along_axis(sky, ((q + 1) % AZ)[None], 0) * f
    spec_free = c.dull
    wide = .05 + 1.15 * c.rough ** 1.6
    spec = seen(rx, ry, rz, wide) * step(-1, 1, (rz - block[0]) / (.10 + .5 * c.rough))
    fr = (1 - np.minimum(nv, 1)) ** 5 * (1 - .75 * c.rough)
    f0 = .045 + .955 * fr
    out = np.empty_like(c.col)
    for u in range(3):
        g = c.metal * c.col[..., u] + (1 - c.metal) * f0
        out[..., u] = c.col[..., u] * (1 - c.metal) * (dif + .05 * free) + g * spec * spec_free
    return out * np.interp(c.Y, (0, 250, 470, 600), (1.18, 1.05, .86, .66))[..., None].astype(f4)


def project(c, colour, y0, y1):
    """What the camera sees between the rows y0 and y1 (units): colour, id, how solid."""
    r = c.res
    h = round((y1 - y0) * r)
    rows = np.arange(h) + round((y0 - c.y0) * r)
    top, low = float(c.z.max()), float(max(c.z.min(), -20))
    n = max(2, math.ceil((top - low) * T * r) + 2)
    zs = np.linspace(top, low, n)
    src = np.full((h, c.w), -1.0, f4)
    before = None
    for i, z in enumerate(zs):
        at = rows - z * T * r + 40 * T * r                      # the plane of the front (40) stays in its place
        a = np.floor(at).astype(int)
        f = (at - a)[:, None].astype(f4)
        diff = c.z[np.clip(a, 0, c.h - 1)] * (1 - f) + c.z[np.clip(a + 1, 0, c.h - 1)] * f - z
        hit = (diff >= 0) & (src < 0)
        if before is not None:
            t = np.clip(before / (before - diff + 1e-6), 0, 1)
            pos = at[:, None] - (1 - t) * (zs[i] - zs[i - 1]) * -T * r
        else:
            pos = np.broadcast_to(at[:, None], src.shape)
        src = np.where(hit, pos, src)
        before = diff
    src = np.where(src < 0, at[:, None], src)
    src = np.clip(src, 0, c.h - 1.001)
    a = src.astype(int)
    f = (src - a)[..., None]
    i = np.arange(c.w)[None, :]
    rgb = colour[a, i] * (1 - f) + colour[a + 1, i] * f
    return rgb, c.id[a, i], c.solid[a, i]


FAR = {}


def far_map(state=""):
    """Heights of everything, two a unit, 40 units wider at every side."""
    if state not in FAR:
        FAR[state] = Piece(-40, -40, W + 40, TOTAL + 40, 2, state).z
    return FAR[state]


def tone(x):
    """Light → what the eye sees on a screen, with a soft shoulder."""
    x = 1.28 * x ** 1.36
    x = np.where(x < .6, x, .6 + .4 * np.tanh((x - .6) / .4 * .7) / 1.0)
    return np.clip(np.where(x < .0031308, 12.92 * x, 1.055 * np.maximum(x, 1e-6) ** (1 / 2.4) - .055), 0, 1)


def small(a):
    h, w = a.shape[0] // SS, a.shape[1] // SS
    return a[:h * SS, :w * SS].reshape(h, SS, w, SS, *a.shape[2:]).mean((1, 3))


def view(x0, y0, w, h, state="", turn=None, cup=False, ids=None):
    """A piece of the picture: colours (0…1) and alpha; ids: only the parts with these numbers."""
    c = Piece(x0 - PAD, y0 - PAD - (HIGH - 40) * T, x0 + w + PAD, y0 + h + PAD + 8, RES, state, turn, cup)
    light = shade(c, far_map(state)) + c.emit
    rgb, no, solid = project(c, light, y0, y0 + h)
    cut = slice(PAD * RES, PAD * RES + round(w * RES))
    rgb, no, solid = rgb[:, cut], no[:, cut], solid[:, cut]
    a = solid if ids is None else solid * np.isin(no, ids)
    k = small(a)
    rgb = small(tone(rgb) * a[..., None]) / np.maximum(k, 1e-3)[..., None]
    return rgb.astype(f4), k.astype(f4)


def image(rgb, alpha) -> QImage:
    h, w = alpha.shape
    out = np.empty((h, w, 4), np.uint8)
    out[:, :, :3] = np.round(np.clip(rgb, 0, 1)[:, :, ::-1] * alpha[:, :, None] * 255)
    out[:, :, 3] = np.round(alpha * 255)
    return QImage(out.tobytes(), w, h, 4 * w, QImage.Format.Format_ARGB32_Premultiplied).copy()


def _job(a):
    if QGuiApplication.instance() is None:
        _job.app = QGuiApplication([])
    return view(*a)


def main(folder):
    os.makedirs(folder, exist_ok=True)
    t0 = time.time()
    if os.environ.get("ONLY"):
        _job.app = QGuiApplication([])
        x, y, w, h = map(int, os.environ["ONLY"].split(","))
        image(*view(x, y, w, h, os.environ.get("STATE", ""), cup=True)).save(os.path.join(folder, "piece.png"))
        print(round(time.time() - t0, 1), "s")
        return

    def save(name, im):
        f = os.path.join(folder, name + ".webp")
        im.save(f, quality=90)
        print(f, im.width(), im.height(), os.path.getsize(f) // 1024, "kB", round(time.time() - t0), "s", flush=True)
    want = sys.argv[2:] or ["front", "lit", "down", "downlit", "knobs", "cup"]
    tw, th = 230, 168
    tiles = [(x, y, tw, th) for y in range(0, TOTAL, th) for x in range(0, W, tw)]
    with Pool(3) as pool:
        for state in ("front", "lit", "down", "downlit"):
            if state not in want:
                continue
            rgb, a = np.zeros((TOTAL * OUT, W * OUT, 3), f4), np.zeros((TOTAL * OUT, W * OUT), f4)
            keys = [q for q in D.KEYS if q.lamp or q.name == "POWER" or "lit" not in state]
            todo = tiles if state == "front" else [t for t in tiles if any(
                QRectF(*t).intersects(q.bounds()) for q in keys)]
            for (x, y, w, h), (c, m) in zip(todo, pool.imap(_job, [(*t, "" if state == "front" else state) for t in todo])):
                s = slice(y * OUT, (y + h) * OUT), slice(x * OUT, (x + w) * OUT)
                rgb[s], a[s] = c, m
            if state != "front":                             # only the keys that have this state
                keep = np.zeros_like(a)
                for q in keys:
                    b = q.bounds()
                    keep[max(0, round(b.top() * OUT)):round(b.bottom() * OUT), max(0, round(b.left() * OUT)):round(b.right() * OUT)] = 1
                a *= keep
            save(state, image(rgb, a))
        if "knobs" in want:
            jobs, names = [], []
            for kind, (n, m) in D.TURNS.items():
                q = D.BY_NAME["SQL" if kind == "SMALL" else kind]
                b = D.area(q)
                for i in range(m):
                    names.append(kind)
                    jobs.append((round(b.x()), round(b.y()), round(b.width()), round(b.height()), "", {kind: i * 360 / n / m}, False,
                                 [1 + D.KNOBS.index(q)]))
            got = {}
            for kind, r in zip(names, pool.imap(_job, jobs)):
                got.setdefault(kind, []).append(r)
            for kind, rs in got.items():
                save("knob_" + kind.split()[0].lower(), image(np.concatenate([r[0] for r in rs], 1), np.concatenate([r[1] for r in rs], 1)))
        if "cup" in want:
            q, r = D.BY_NAME["DIAL"], D.CUP_R + 2
            x, y = q.x - r, round(q.y + D.CUP_AT + D.CUP_Z * T - r)
            rgb, a = pool.apply(_job, ((x, y, 2 * r, 2 * r, "", None, True),))
            v = (np.arange(2 * r * OUT) + .5) / OUT - r
            d = np.hypot(v[None, :], v[:, None])
            save("cup", image(rgb, a * step(D.CUP_R + .5, D.CUP_R - 1.5, d).astype(f4)))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else D.PICS)
