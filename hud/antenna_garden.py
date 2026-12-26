"""Antenna Designer — what stands round the antenna: the house, trees, the lawn, and the hardware on masts.

All in metres in the 3D scene of hud/antenna_paint.py. `fine` False: while turning the picture, without the smallest
details. How much is drawn also depends on how large it is on the screen."""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QLineF, QPointF, Qt
from PySide6.QtGui import QBrush, QLinearGradient, QPainterPath, QPen, QPolygonF, QRadialGradient

from . import antenna_paint as G

qc = G.qc
MOON = np.array((-.5, .3, .81))                                     # where the cool light comes from
BRICK, TILE, FRAME = (92, 58, 50), (44, 52, 62), (176, 190, 200)


def tone(c):
    """The colours of the house are those of the evening; by day everything is lighter."""
    return np.minimum(np.asarray(c, float) if not isinstance(c, str) else np.array(G.rgb(c), float), 255) if not G.DAY else \
        np.minimum((np.array(G.rgb(c), float) if isinstance(c, str) else np.asarray(c, float)) * 1.85, 250)


class Flat:
    """Straight from the front, without perspective: the house in a side view. x, z in metres to the point X(x), Z(z)."""

    def __init__(self, X, Z, k, x):
        self.X, self.Z, self.k = X, Z, k
        self.eye, self.f, self.r = np.array((x, -1e4, 0)), np.array((0, 1., 0)), np.array((1., 0, 0))

    def __call__(self, q):
        q = np.asarray(q, float)
        return np.stack([self.X(q[..., 0]), self.Z(q[..., 2])], -1), np.ones(q.shape[:-1])

    def pt(self, q):
        return QPointF(self.X(float(q[0])), self.Z(float(q[2]))), 1.

    def ahead(self, _q):
        return True


class Face:
    """A flat wall or roof in the scene; a: along it, b: up it. Everything on it is drawn in perspective."""

    def __init__(self, p, cam, o, u, v):
        self.p, self.cam = p, cam
        self.o, self.u, self.v = (np.array(q, float) for q in (o, u, v))
        n = np.cross(self.u, self.v)
        self.n = n / np.linalg.norm(n)
        self.seen = float((cam.eye - self.o) @ self.n) > 0
        self.light = .62 + .5 * max(0., float(self.n @ MOON))

    def at(self, ab):
        ab = np.asarray(ab, float)
        return self.cam(self.o + ab[..., :1] * self.u + ab[..., 1:] * self.v)[0]

    def points(self, *ab):
        return [QPointF(*q) for q in self.at(ab)]

    def poly(self, c, *ab, a=1.0, edge=None):
        """c: a colour, or a brush."""
        self.p.setPen(edge or G.NOPEN)
        self.p.setBrush(c if isinstance(c, QBrush) else qc(tone(c), a))
        self.p.drawPolygon(QPolygonF(self.points(*ab)))

    def rect(self, c, a0, b0, a1, b1, a=1.0):
        self.poly(c, (a0, b0), (a1, b0), (a1, b1), (a0, b1), a=a)

    def fade(self, a, b, *stops):
        """A gradient from point a to point b of the face."""
        A, B = self.points(a, b)
        g = QLinearGradient(A, B)
        for s, c, k in stops:
            g.setColorAt(s, qc(tone(c), k))
        return QBrush(g)

    def lines(self, c, w, S, a=1.0):
        """Many lines at once: rows of (a0, b0, a1, b1)."""
        S = np.asarray(S, float)
        if not len(S):
            return
        A, B = self.at(S[:, :2]), self.at(S[:, 2:])
        pen = QPen(qc(tone(c), a), w)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        self.p.setPen(pen)
        self.p.drawLines([QLineF(*q, *r) for q, r in zip(A.tolist(), B.tolist())])

    def path(self, *ab):
        q = QPainterPath()
        q.addPolygon(QPolygonF(self.points(*ab)))
        q.closeSubpath()
        return q


def _box(p, cam, lo, hi, colour, a=1.0):
    """An upright box; returns its visible faces."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    out = []
    for o, u, v, w, h in (((x0, y0, z0), (1, 0, 0), (0, 0, 1), x1 - x0, z1 - z0), ((x1, y0, z0), (0, 1, 0), (0, 0, 1), y1 - y0, z1 - z0),
                          ((x1, y1, z0), (-1, 0, 0), (0, 0, 1), x1 - x0, z1 - z0), ((x0, y1, z0), (0, -1, 0), (0, 0, 1), y1 - y0, z1 - z0),
                          ((x0, y0, z1), (1, 0, 0), (0, 1, 0), x1 - x0, y1 - y0)):
        f = Face(p, cam, o, u, v)
        if f.seen:
            f.rect(np.array(G.rgb(colour)) * f.light, 0, 0, w, h, a=a)
            out.append((f, w, h))
    return out


# ── bricks and tiles ─────────────────────────────────────────────────────────
def _bricks(f, w, h, shape, colour, px, seed=1, fine=True):
    """Courses with their joints, and bricks of slightly different colours."""
    c = np.array(colour, float) * f.light
    p = f.p
    p.save()
    p.setClipPath(f.path(*shape), Qt.ClipOperation.IntersectClip)
    f.poly(f.fade((0, h), (0, 0), (0, c * .78, 1), (.6, c, 1), (1, c * .72, 1)), *shape)
    ch, cw = .1, .3                                                 # a little larger than real, to be seen
    rows, n = int(h / ch) + 1, int(w / cw) + 2
    if fine and px * ch > 1.6:
        rng = np.random.default_rng(seed)
        for tint, part in ((1.32, .13), (.68, .16), (1.14, .16)):
            for i, j in zip(*np.nonzero(rng.random((rows, n)) < part)):
                a = (j - .5 * (i % 2)) * cw
                f.rect(np.clip(c * tint, 0, 255), a, i * ch, a + cw, (i + 1) * ch, a=.5)
        i, j = np.mgrid[0:rows, 0:n]
        a = ((j - .5 * (i % 2)) * cw).ravel()
        b = (i * ch).ravel()
        f.lines(c * .42, max(.35, px * .011), np.stack([a, b, a, b + ch], 1), .75)
    if px * ch > .8:
        b = np.arange(rows) * ch
        f.lines(c * .42, max(.35, px * .012), np.stack([0 * b, b, 0 * b + w, b], 1), .75 if px * ch > 1.6 else .4)
    p.restore()


def _tiles(f, w, h, px, seed=2, fine=True):
    """Rows of roof tiles: each row a shadow at its lower edge, each tile a round top that catches the light."""
    c = np.array(TILE, float) * f.light
    f.rect(f.fade((0, 0), (0, h), (0, c * .82, 1), (1, c * 1.2, 1)), 0, 0, w, h)
    th, tw = .34, .30
    rows, n = max(1, round(h / th)), max(1, round(w / tw))
    th, tw = h / rows, w / n
    if fine and px * th > 3:
        rng = np.random.default_rng(seed)
        for tint, part in ((1.3, .12), (.74, .16)):
            for i, j in zip(*np.nonzero(rng.random((rows, n)) < part)):
                f.rect(np.clip(c * tint, 0, 255), j * tw, i * th, (j + 1) * tw, (i + 1) * th, a=.55)
        i, j = np.mgrid[0:rows, 0:n]
        a, b = (j * tw).ravel(), (i * th).ravel()
        f.lines(c * .45, max(.4, px * .03), np.stack([a, b, a, b + th], 1), .7)
        f.lines(np.clip(c * 1.75, 0, 255), max(.4, px * .035), np.stack([a + tw * .42, b + th * .08, a + tw * .42, b + th * .86], 1), .38)
        f.lines(np.clip(c * 1.6, 0, 255), max(.4, px * .02), np.stack([a + tw * .12, b + th * .06, a + tw * .9, b + th * .06], 1), .45)
    if px * th > 1.5:
        b = np.arange(1, rows) * th
        f.lines(c * .32, max(.5, px * .035), np.stack([0 * b, b, 0 * b + w, b], 1), .85)


# ── windows and doors ────────────────────────────────────────────────────────
def _halo(f, a, b, r, px, k=.2):
    if G.DAY:
        return
    G.glow(f.p, f.points((a, b))[0], r * px, "#ffb65c", k)


def _window(f, a0, b0, a1, b1, px, lit=True, bars=(1, 1), thing="", fine=True):
    """A wooden window: stone sill, brick arch, frame, bars, curtains and what stands behind the glass."""
    w, h = a1 - a0, b1 - b0
    m = (a0 + a1) / 2
    lit = lit and not G.DAY
    if lit:
        _halo(f, m, (b0 + b1) / 2, 1.5 * max(w, h), px, .2)
    k = f.light
    if fine and px > 14:                                             # upright bricks above
        n = max(3, round((w + .3) / .11))
        s = (w + .3) / n
        for i in range(n):
            f.rect(np.array(BRICK) * k * (1.25 if i % 2 else 1.02), a0 - .15 + i * s, b1 + .02, a0 - .15 + (i + .86) * s, b1 + .25)
    f.rect(np.array((8, 12, 18)), a0 - .05, b0 - .03, a1 + .05, b1 + .05)      # the depth of the opening
    fr = np.array(FRAME) * (.62 + .25 * k)
    f.rect(fr, a0, b0, a1, b1)
    t = .07
    gx0, gx1, gy0, gy1 = a0 + t, a1 - t, b0 + t, b1 - t
    if lit:
        f.rect(f.fade((m, gy1), (m, gy0), (0, "#ffe3a8", 1), (.35, "#ffcf82", 1), (.8, "#e79a4b", 1), (1, "#a9622e", 1)), gx0, gy0, gx1, gy1)
    else:
        f.rect(f.fade((gx0, gy1), (gx1, gy0), (0, "#3b5d78", 1), (.45, "#152738", 1), (.5, "#24425a", 1), (1, "#0a141e", 1)), gx0, gy0, gx1, gy1)
    if fine and px > 12 and lit:
        q = (gy1 - gy0)
        if thing == "lamp":
            f.lines("#3a2413", max(.5, .02 * px), [(m, gy1, m, gy1 - .3 * q)])
            f.poly("#7a3d1c", (m - .17, gy1 - .44 * q), (m + .17, gy1 - .44 * q), (m + .07, gy1 - .29 * q), (m - .07, gy1 - .29 * q))
            _halo(f, m, gy1 - .5 * q, .4, px, .5)
        elif thing == "plant":
            f.poly("#5a2f1a", (m - .1, gy0), (m + .1, gy0), (m + .13, gy0 + .2), (m - .13, gy0 + .2))
            for d in (-.24, -.13, 0, .12, .25):
                f.poly("#33401f", (m - .02, gy0 + .18), (m + .03, gy0 + .18), (m + d + .05, gy0 + .55 - abs(d) * .5), (m + d - .03, gy0 + .6 - abs(d) * .5))
        elif thing == "shack":                                      # the radio amateur at the set
            f.rect("#4a2b17", gx0, gy0, gx1, gy0 + .16 * q)
            f.rect("#1b2430", m + .06, gy0 + .16 * q, m + .5, gy0 + .4 * q)
            f.rect("#54d0ff", m + .11, gy0 + .24 * q, m + .33, gy0 + .35 * q)
            f.poly("#2a1a12", (m - .5, gy0 + .1 * q), (m - .06, gy0 + .1 * q), (m - .1, gy0 + .42 * q), (m - .2, gy0 + .5 * q), (m - .36, gy0 + .5 * q),
                   (m - .46, gy0 + .42 * q))
            C, D = f.points((m - .28, gy0 + .64 * q), (m - .28, gy0 + .5 * q))
            r = abs(D.y() - C.y()) + .3
            f.p.setPen(G.NOPEN)
            f.p.setBrush(qc("#2a1a12"))
            f.p.drawEllipse(C, r * .8, r)
        for s0, s1, e in ((gx0, gx0 + .17 * w, .07), (gx1, gx1 - .17 * w, -.07)):       # curtains, tied back
            f.poly("#a8532f", (s0, gy0), (s0 + e * w, gy0), (s0 + (s1 - s0) * .55, gy0 + .4 * q), (s1, gy1), (s0, gy1), a=.8)
            for u in (.3, .62):
                f.lines("#6f3018", max(.4, .02 * px), [(s0 + (s1 - s0) * u, gy1, s0 + (s1 - s0) * u * .55, gy0)], .7)
    bar = max(.6, .045 * px)
    if px > 7:
        f.lines(fr, bar, [(a0 + w * i / (bars[0] + 1), b0, a0 + w * i / (bars[0] + 1), b1) for i in range(1, bars[0] + 1)]
                + [(a0, b0 + h * i / (bars[1] + 1), a1, b0 + h * i / (bars[1] + 1)) for i in range(1, bars[1] + 1)])
    if fine and px > 12:
        f.lines(np.clip(fr * 1.3, 0, 255), max(.4, .015 * px), [(a0, b1, a1, b1), (a0, b0, a0, b1)], .8)
    f.rect(np.array((150, 162, 170)) * k, a0 - .12, b0 - .11, a1 + .12, b0 - .01)          # sill and its shadow
    f.rect("#000000", a0 - .1, b0 - .18, a1 + .1, b0 - .11, a=.35)


def _door(f, a0, a1, px, fine=True):
    b0, b1, w = .12, 2.2, a1 - a0
    m = (a0 + a1) / 2
    _halo(f, a1 + .35, 2.0, 1.6, px, .42)
    f.rect((8, 12, 18), a0 - .1, 0, a1 + .1, b1 + .12)
    f.rect(np.array(FRAME) * .8, a0 - .07, b0, a1 + .07, b1 + .08)
    f.rect(f.fade((m, b1), (m, b0), (0, "#2f6a5c", 1), (1, "#17382f", 1)), a0, b0, a1, b1)
    if fine and px > 10:
        for x0, x1, y0, y1 in ((.12, .46, .3, .95), (.54, .88, .3, .95)):                 # panels
            f.rect("#12302a", a0 + x0 * w, b0 + y0 * .8, a0 + x1 * w, b0 + y1, a=.9)
            f.lines("#5fa08d", max(.4, .015 * px), [(a0 + x0 * w, b0 + y0 * .8, a0 + x1 * w, b0 + y0 * .8)], .8)
        f.rect("#ffcf82" if not G.DAY else "#2d4a60", a0 + .14 * w, b0 + 1.2, a0 + .86 * w, b0 + 1.82)
        f.lines("#2f6a5c", max(.5, .035 * px), [(m, b0 + 1.2, m, b0 + 1.82), (a0 + .14 * w, b0 + 1.51, a0 + .86 * w, b0 + 1.51)])
        f.rect("#d9b25c", a0 + .84 * w, b0 + .98, a0 + .93 * w, b0 + 1.1)
        f.rect("#c79c49", a0 + .32 * w, b0 + 1.0, a0 + .68 * w, b0 + 1.06)                 # letter box
    f.rect("#1a222b", a1 + .28, 1.85, a1 + .42, 2.12)                                     # the lantern
    f.rect("#fff0c4" if not G.DAY else "#7b8a94", a1 + .305, 1.88, a1 + .395, 2.07)


# ── the house ────────────────────────────────────────────────────────────────
def house(p, cam, x, y, w=7.4, dp=9.6, h=3., top=6.7, fine=True):
    """A brick house with a tiled roof, seen from any side: gables at both ends, the front door in a long wall."""
    corners = [(x + a * (w / 2 + 1), y + b * (dp / 2 + 1), 0) for a in (-1, 1) for b in (-1, 1)]
    if not all(cam.ahead(q) for q in corners):
        return
    px = cam.k / cam.pt((x, y, h / 2))[1]                            # pixels in a metre
    px_ = px * p.device().devicePixelRatioF()
    w2, d2 = w / 2, dp / 2
    sl = math.hypot(w2, top - h)                                     # length of the slope
    # the shadow on the grass, and light that falls out of the windows
    ground = Face(p, cam, (x, y, .01), (1, 0, 0), (0, 1, 0))
    s = .5
    ground.poly("#000000", (-w2 - .3, -d2 - .3), (w2 + s * h, -d2 - .4 * h), (w2 + s * h + .8, d2 - .3 * h), (w2 + .3, d2 + .3), (-w2 - .3, d2 + .3), a=.4)
    # terrace along the garden side and a path to the door
    for sx in (-1, 1):
        a, b = sorted((sx * w2, sx * (w2 + 1.5)))
        ground.rect("#2b3540", a, -2.4, b, 1.6, a=.95)
        if fine and px_ > 12:
            ground.lines("#11181f", max(.4, .03 * px), [(a, k, b, k) for k in np.arange(-2.4, 1.7, .5)] + [(a + k * (b - a), -2.4, a + k * (b - a), 1.6) for k in (.33, .66)], .8)
    walls = {"south": Face(p, cam, (x - w2, y - d2, 0), (1, 0, 0), (0, 0, 1)), "north": Face(p, cam, (x + w2, y + d2, 0), (-1, 0, 0), (0, 0, 1)),
             "east": Face(p, cam, (x + w2, y - d2, 0), (0, 1, 0), (0, 0, 1)), "west": Face(p, cam, (x - w2, y + d2, 0), (0, -1, 0), (0, 0, 1))}
    for name, f in walls.items():
        if not f.seen:
            continue
        gable = name in ("south", "north")
        W = w if gable else dp
        shape = [(0, 0), (W, 0), (W, h), (0, h)] if not gable else [(0, 0), (W, 0), (W, h), (W / 2, top), (0, h)]
        _bricks(f, W, top if gable else h, shape, BRICK, px_, 3 + len(name), fine)
        f.rect(np.array((78, 86, 92)) * f.light, 0, 0, W, .32)                              # plinth
        f.lines("#0c1218", max(.4, .03 * px), [(0, .32, W, .32)], .8)
        if gable:
            _window(f, .8, .95, 2.55, 2.35, px, True, (1, 1), "plant" if name == "south" else "lamp", fine)
            _window(f, W - 2.55, .95, W - .8, 2.35, px, True, (1, 1), "shack" if name == "south" else "plant", fine)
            _window(f, W / 2 - .65, 3.55, W / 2 + .65, 4.75, px, name == "south", (1, 1), "lamp", fine)
            f.rect("#0a1118", W / 2 - .16, 5.5, W / 2 + .16, 5.85)                          # air grille under the ridge
            if fine and px_ > 14:
                f.lines("#7b8894", max(.4, .02 * px), [(W / 2 - .14, k, W / 2 + .14, k) for k in (5.57, 5.67, 5.77)])
            for a, b in (((0, h), (W / 2, top)), ((W, h), (W / 2, top))):                    # shade of the roof
                f.poly("#000000", a, b, (b[0], b[1] - .5), (a[0], a[1] - .5), a=.32)
        else:
            _door(f, W / 2 - .55, W / 2 + .5, px, fine)
            _window(f, .9, .95, 2.9, 2.35, px, True, (2, 1), "lamp", fine)
            _window(f, W - 2.7, .95, W - 1.2, 2.35, px, name == "west", (1, 1), "plant", fine)
            f.rect(f.fade((0, h), (0, h - .7), (0, "#000000", .55), (1, "#000000", 0)), 0, h - .7, W, h)
            # the door light on the path
            sx = 1 if name == "east" else -1
            q = cam.pt((x + sx * (w2 + 1), y - (.8 if sx > 0 else -.8), 0))[0]
            p.save()
            p.translate(q)
            p.scale(1, .3)
            if not G.DAY:
                G.glow(p, QPointF(0, 0), 2.2 * px, "#ffb65c", .3)
            p.restore()
        f.lines(np.array(BRICK) * 1.5, max(.4, .02 * px), [(0, 0, 0, h)], .35)              # lit corner
    # the roof: two slopes with an overhang
    o, e = .45, .35
    k = (top - h) / w2
    n = np.array((k, 0, 1.)) / math.hypot(k, 1)
    ze, up = h - k * o + .12, .12
    slopes = {}
    for sx in (-1, 1):
        L = math.hypot(w2 + o, top + up - ze)
        a, b = (y - d2 - e, y + d2 + e) if sx > 0 else (y + d2 + e, y - d2 - e)
        f = Face(p, cam, (x + sx * (w2 + o), a, ze), (0, 1 if sx > 0 else -1, 0), (-sx * (w2 + o) / L, 0, (top + up - ze) / L))
        slopes[sx] = (f, abs(b - a), L)
    p.setPen(G.NOPEN)
    for name, sy in (("south", -1), ("north", 1)):                   # the underside of the overhang
        if walls[name].seen:
            for sx in (-1, 1):
                yb, yw = y + sy * (d2 + e), y + sy * d2
                p.setBrush(qc("#2a2420" if sx * (cam.eye[0] - x) < 0 else "#1a1715"))
                p.drawPolygon(QPolygonF([cam.pt(q)[0] for q in ((x + sx * (w2 + o), yb, ze), (x, yb, top + up), (x, yw, top + up), (x + sx * (w2 + o), yw, ze))]))
    for sx, (f, D, L) in slopes.items():
        if not f.seen:
            continue
        _tiles(f, D, L, px_, 5 + sx, fine)
        if sx < 0:                                                  # roof windows
            for a0 in (2.2, 6.2):
                f.rect("#0d141b", a0 - .08, 1.72, a0 + 1.0, 3.12)
                f.rect("#59656f", a0 - .03, 1.77, a0 + .95, 3.07)
                f.rect(f.fade((a0, 3), (a0, 1.8), (0, "#ffe0a0", 1), (1, "#dd9448", 1)) if a0 < 4 and not G.DAY else
                       f.fade((a0, 3), (a0 + .8, 1.8), (0, "#4b7391", 1), (.5, "#1a2f42", 1), (1, "#0f1d2a", 1)), a0 + .06, 1.86, a0 + .86, 2.98)
    # white boards along the slopes, gutters and pipes
    for name, sy in (("south", -1), ("north", 1)):
        if not walls[name].seen:
            continue
        f = Face(p, cam, (x - sy * -1 * w2, y + sy * (d2 + e), 0), (-sy, 0, 0), (0, 0, 1))
        c = np.array(FRAME) * .78 * f.light
        for a in (-o, w + o):
            t = (w / 2, top + up)
            f.poly(c, (a, ze), t, (t[0], t[1] - .26), (a, ze - .24))
            f.lines(np.clip(c * 1.35, 0, 255), max(.5, .03 * px), [(a, ze, *t)], .9)
            f.lines("#0a0f14", max(.4, .025 * px), [(a, ze - .24, t[0], t[1] - .26)], .7)
    for sx in (-1, 1):
        if not walls["east" if sx > 0 else "west"].seen:
            continue
        gx = x + sx * (w2 + o + .06)
        G.tube(p, cam, (gx, y - d2 - e, ze - .05), (gx, y + d2 + e, ze - .05), .075, "#8b98a3", .8)
        cy = min((y - d2 + .15, y + d2 - .15), key=lambda q: -abs(q - cam.eye[1]))
        G.tube(p, cam, (gx, cy, ze - .1), (x + sx * (w2 + .08), cy, ze - .5), .045, "#8b98a3", .7)
        G.tube(p, cam, (x + sx * (w2 + .08), cy, ze - .5), (x + sx * (w2 + .08), cy, .05), .045, "#8b98a3", .7)
    # ridge tiles
    m = 26 if fine else 1
    ys = np.linspace(y - d2 - e, y + d2 + e, m + 1)
    if cam.eye[1] > y:
        ys = ys
    else:
        ys = ys[::-1]
    for a, b in zip(ys, ys[1:]):
        G.tube(p, cam, (x, a, top + up + .02), (x, a + (b - a) * (.93 if fine else 1), top + up + .02), .11, "#56626e", 1.)
    _chimney(p, cam, x, y + d2 * .45, top + up, k, px, px_, fine)


def _chimney(p, cam, x, y, z, k, px, px_, fine):
    """On the ridge, so its foot follows both slopes."""
    a, t = .42, z + 1.15
    for o, u, foot in (((x - a, y - a), (1, 0, 0), 1), ((x + a, y - a), (0, 1, 0), 0), ((x + a, y + a), (-1, 0, 0), 1), ((x - a, y + a), (0, -1, 0), 0)):
        f = Face(p, cam, (*o, z - k * a), u, (0, 0, 1))
        if not f.seen:
            continue
        H = t - z + k * a
        shape = [(0, 0), (a, k * a), (2 * a, 0), (2 * a, H), (0, H)] if foot else [(0, 0), (2 * a, 0), (2 * a, H), (0, H)]
        _bricks(f, 2 * a, H, shape, (104, 62, 52), px_, 9, fine)
        f.lines("#8c98a3", max(.6, .05 * px), [(0, 0, a, k * a), (a, k * a, 2 * a, 0)] if foot else [(0, 0, 2 * a, 0)], .7)     # lead
    _box(p, cam, (x - a - .08, y - a - .08, t), (x + a + .08, y + a + .08, t + .13), "#77838d")
    for d in (-.17, .17):
        G.tube(p, cam, (x, y + d, t + .1), (x, y + d, t + .48), .1, "#9a5a42", 1.2)
    if fine:                                                        # a little smoke
        rng = np.random.default_rng(8)
        for i in range(16):
            q = i / 16
            A = cam.pt((x + .3 * q + .9 * q * q + rng.normal(0, .06), y + .17, t + .55 + 2.6 * q))[0]
            r = (.13 + .5 * q) * px
            g = QRadialGradient(A, r)
            c = "#ffffff" if G.DAY else "#b9cad8"
            g.setColorAt(0, qc(c, (.3 if G.DAY else .13) * (1 - q)))
            g.setColorAt(1, qc(c, 0))
            p.setPen(G.NOPEN)
            p.setBrush(QBrush(g))
            p.drawEllipse(A, r, r)


# ── trees, grass, hedge ──────────────────────────────────────────────────────
def _leaves(p, cam, C, R, rng, n, size, tone=(26, 62, 44)):
    """Foliage: bunches of leaves on balls (centre C, radius R), far ones first; the moon lights the upper left."""
    order = np.argsort((C - cam.eye) @ cam.f)[::-1]
    base = np.array(tone, float) * ((2.1, 1.75, 1.05) if G.DAY else 1)
    lo, hi = C[:, 2].min(), C[:, 2].max()
    p.setPen(G.NOPEN)
    for i in order:
        A, z = cam.pt(C[i])
        k = cam.k / z
        r = R[i] * k
        up = (C[i, 2] - lo) / (hi - lo + 1e-6)
        c = base * (.42 + .5 * up)
        g = QRadialGradient(A.x() - r * .35, A.y() - r * .45, r * 1.5)
        g.setColorAt(0, qc(c * 1.25))
        g.setColorAt(1, qc(c * .45))
        p.setBrush(QBrush(g))
        p.drawEllipse(A, r, r * .92)
        a, q = rng.uniform(0, 6.283, n), np.sqrt(rng.uniform(0, 1, n)) * 1.08
        X, Y, v = np.cos(a) * q, np.sin(a) * q, rng.uniform(.7, 1.3, n)
        lit = np.clip(.55 - .5 * Y - .32 * X, .1, 1.25)
        s = max(.45, size * k)
        for x, y, l, u in zip((A.x() + X * r).tolist(), (A.y() + Y * r).tolist(), lit.tolist(), v.tolist()):
            p.setBrush(qc(np.minimum(c * (.55 + 1.25 * l * u) + ((14, 14, 0) if G.DAY else (4, 12, 14)), 255), .92))
            p.drawEllipse(QPointF(x, y), s * u * 1.15, s * u * .75)


def tree(p, cam, x, y, h, fine=True):
    if not cam.ahead((x, y, 0)):
        return
    rng = np.random.default_rng(int(abs(h * 100)))
    k = cam.k / cam.pt((x, y, 0))[1]
    A = cam.pt((x + .1 * h, y, 0))[0]
    p.save()                                                        # its shade on the grass
    p.translate(A)
    p.scale(1, .22)
    G.glow(p, QPointF(0, 0), .5 * h * k, "#000000", .55)
    p.restore()
    bark = "#4b3f34"
    G.tube(p, cam, (x, y, 0), (x + .05, y, h * .3), h * .028, bark, 1.4)
    G.tube(p, cam, (x + .05, y, h * .28), (x, y, h * .62), h * .02, bark, 1.1)
    for a, z0, z1, l in ((.4, .3, .5, .2), (2.3, .33, .56, .22), (4.1, .36, .52, .2), (5.4, .42, .66, .17)):
        G.tube(p, cam, (x, y, h * z0), (x + math.cos(a) * h * l, y + math.sin(a) * h * l, h * z1), h * .011, bark, .8)
    m = 34 if fine else 20
    q = rng.normal(size=(m, 3))
    q /= np.linalg.norm(q, axis=1)[:, None]
    r = rng.uniform(.25, 1, m) ** .45
    C = np.array((x, y, h * .66)) + q * r[:, None] * np.array((.29, .29, .3)) * h
    C[:, 2] = np.maximum(C[:, 2], h * .36)
    _leaves(p, cam, C, rng.uniform(.085, .13, m) * h, rng, min(120, int(30 + h * k / 3)) if fine else 8, h * (.0075 if fine else .012))


def lawn(p, cam, R):
    """Grass: a faint green on the ground and blades that catch the light, dense near you."""
    r, hz = cam.rect, cam.horizon()
    g = QLinearGradient(0, hz, 0, r.bottom())
    for s, a in ((0, 0), (.12, .30), (.6, .22), (1, .10)):
        g.setColorAt(max(0, min(1, s)), qc("#1c4a38", a))
    if not G.DAY:
        p.fillRect(r.left(), max(r.top(), hz), r.width(), r.bottom() - max(r.top(), hz) + 1, QBrush(g))
    rng = np.random.default_rng(11)
    n = 14000
    a, d = rng.uniform(0, 6.283, n), rng.uniform(0, 1, n) ** .62 * R
    P = np.stack([np.cos(a) * d, np.sin(a) * d, 0 * a], 1)
    P = P[(P - cam.eye) @ cam.f > cam.near * 3]
    h = min(.22, R * .0032) * rng.uniform(.5, 1.5, len(P))
    T = P + np.stack([h * rng.normal(0, .25, len(P)), h * rng.normal(0, .25, len(P)), h], 1)
    A, B = cam(P)[0], cam(T)[0]
    for i, (c, al) in enumerate((("#3f7436", .5), ("#8dbb6c", .5), ("#2f5e2c", .5)) if G.DAY else (("#2f6b4c", .34), ("#4b8f68", .2), ("#122e23", .6))):
        p.setPen(QPen(qc(c, al), .8))
        p.drawLines([QLineF(*q, *s) for q, s in zip(A[i::3].tolist(), B[i::3].tolist())])


# ── on the masts and wires ───────────────────────────────────────────────────
def mast(p, cam, x, y, h, thin=False, fine=True, r=.055):
    """A guyed tube mast: concrete foot, telescoping sections with clamps, guys with insulators and tighteners."""
    if h < .4:
        return
    r = r if h > 3 else min(r, .03)
    G.shadow(p, cam, (x, y, 0), (x, y, h), r)
    guyed = not thin and h > 5
    ends = [(x + .42 * h * math.sin(math.radians(a)), y + .42 * h * math.cos(math.radians(a)), 0) for a in (45, 165, 285)] if guyed else []
    back = [e for e in ends if (np.array(e) - (x, y, 0)) @ cam.f > 0]
    k = cam.k / cam.pt((x, y, h / 2))[1]

    def guys(which):
        for e in which:
            e = np.array(e)
            for z in ((.8, .45) if h > 8 else (.8,)):
                t = np.array((x, y, h * z))
                G.seg(p, cam, t, e, "#33434f" if G.DAY else "#a9bdcd", .8, .6 if G.DAY else .5)
                if fine:
                    for q in (.12, .5):
                        G.ball(p, cam, t + (e - t) * q, r * .6, "#e8edf0", 1.1)               # egg insulators
                    G.tube(p, cam, e + (t - e) * .035, e + (t - e) * .1, .025, "#c3ced6", 1.1)  # tightener
            G.tube(p, cam, e + np.array((0, 0, -.05)), e + np.array((0, 0, .22)), .03, "#7b8791", 1.4)
    if fine and not thin and h > 2.5:
        _box(p, cam, (x - .28, y - .28, 0), (x + .28, y + .28, .12), "#6f7b85")
        _box(p, cam, (x - .15, y - .15, .12), (x + .15, y + .15, .16), "#a7b3bc")
    guys(back)
    parts = [(0, h, r)] if thin or h < 4 else [(0, h * .36, r * 1.3), (h * .34, h * .7, r * 1.08), (h * .68, h, r * .85)]
    for a, b, q in parts:
        G.tube(p, cam, (x, y, a), (x, y, b), q, "#9aa8b4", 1.4)
    if len(parts) > 1:
        for _a, b, q in parts[:-1]:                                  # clamps with a bolt
            G.tube(p, cam, (x, y, b - .1), (x, y, b + .06), q * 1.6, "#cdd7de", 2.2)
            if fine and k > 14:
                G.tube(p, cam, np.array((x, y, b - .02)) - cam.r * .13, np.array((x, y, b - .02)) + cam.r * .13, .015, "#5f6b75", .9)
    if guyed:
        for z in ((.8, .45) if h > 8 else (.8,)):
            G.tube(p, cam, (x, y, h * z - .05), (x, y, h * z + .05), r * 2.3, "#b9c5ce", 2.4)   # ring for the guys
        guys([e for e in ends if e not in back])
    G.ball(p, cam, (x, y, h), r * .9, "#3a444d", 1.2)                                       # cap


def insulator(p, cam, a, out, colour="#f2f5f7", rope=None):
    """A ribbed end insulator from a outwards, and the rope to the mast (rope: where it ends)."""
    a, out = np.array(a, float), np.array(out, float)
    out = out / (np.linalg.norm(out) + 1e-9)
    z = cam.pt(a)[1]
    long = max(.16, 9 * z / cam.k)                                   # never too small to be seen
    b = a + out * long
    if rope is not None:
        rope = np.array(rope, float)
        n, sag = 8, .04 * np.linalg.norm(rope - b)
        Q = [b + (rope - b) * t - (0, 0, sag * 4 * t * (1 - t)) for t in np.linspace(0, 1, n)]
        for q, s in zip(Q, Q[1:]):
            G.seg(p, cam, q, s, "#d9c59a", 1.1, .9)
        G.ball(p, cam, rope, .05, "#8d99a4", 2.0)                       # pulley
    G.tube(p, cam, a, b, long * .1, colour, 1.6)
    for t in (.14, .38, .62, .86):
        q = a + out * long * t
        G.tube(p, cam, q - out * long * .05, q + out * long * .05, long * .22, colour, 3.4)


def feed_box(p, cam, a, size=.075, least=5.):
    """The box with the balun at the feed point: lid, screws, a gland with the cable and two eyes for the wire."""
    a = np.array(a, float)
    z = cam.pt(a)[1]
    s = max(size, least * z / cam.k)
    lo, hi = a - np.array((.8, .8, 1.2)) * s, a + np.array((.8, .8, .5)) * s
    G.tube(p, cam, a - (0, 0, 1.75 * s), a - (0, 0, 1.1 * s), s * .24, "#20272e", 2)
    for f, w, h in _box(p, cam, lo, hi, "#8996a1"):
        f.rect(np.array((160, 174, 186)) * f.light, w * .1, h * .1, w * .9, h * .9, a=.55)
        for u in (.13, .87):
            for v in (.13, .87):
                A = f.points((w * u, h * v))[0]
                p.setPen(G.NOPEN)
                p.setBrush(qc("#2a333b"))
                p.drawEllipse(A, .8, .8)


def boom(p, cam, a, b, d, fine=True):
    """The tube that carries the elements: clamped on the mast, with a rotator below and ropes when it is long."""
    a, b = np.array(a, float), np.array(b, float)
    L = np.linalg.norm(b - a)
    c = np.array((0, d.masts[0][1], a[2]))
    r = min(.04, .012 * L)
    k = cam.k / cam.pt(c)[1]
    if d.h > 2.5:
        G.tube(p, cam, c - (0, 0, 1.0), c - (0, 0, .62), .13, "#4a555f", 5)                # rotator
        G.tube(p, cam, c - (0, 0, .7), c - (0, 0, .62), .15, "#7d8994", 6)
    if L > 5.5 and d.kind == "yagi":
        top = c + (0, 0, min(1.4, .12 * L))
        G.tube(p, cam, c, top, .03, "#9aa8b4", 1.6)
        for e in (a + (b - a) * .1, a + (b - a) * .9):
            G.seg(p, cam, top, e, "#3a4954" if G.DAY else "#c4d2dd", .9, .7)
    G.tube(p, cam, a, b, r, "#b4c0ca", 3.4)
    if fine and L * k > 60:                                          # joints of the sections
        for t in np.arange(1, max(2, round(L / 3))) / max(2, round(L / 3)):
            q = a + (b - a) * t
            u = (b - a) / L * max(.05, 1.5 / k)
            G.tube(p, cam, q - u, q + u, r * 1.4, "#dbe3e9", 4.6)
    G.tube(p, cam, c - (b - a) / L * max(.1, 3 / k), c + (b - a) / L * max(.1, 3 / k), r * 2.2, "#7d8a95", 7)      # mast clamp


def element(p, cam, w, fine=True):
    """An element of telescoping aluminium tube, on its clamp on the boom; the driven one is insulated in the middle."""
    a, b = np.array(w.pts[0], float), np.array(w.pts[-1], float)
    m, h = (a + b) / 2, (b - a) / 2
    k = cam.k / cam.pt(m)[1]
    for t0, t1, r, least in ((.62, 1, .7, 2.0), (.3, .64, 1., 2.8), (0, .32, 1.3, 3.6)):
        for s in (-1, 1):
            G.tube(p, cam, m + s * h * t0, m + s * h * t1, w.r * r, "#aebbc6", least)
            if fine and t0:
                q, u = m + s * h * t0, s * h / np.linalg.norm(h) * max(.02, 1.3 / k)
                G.tube(p, cam, q - u, q + u, w.r * 2, "#e3eaef", least + 1.8)
    u = h / np.linalg.norm(h) * max(.03, 4 / k)
    G.tube(p, cam, m - u, m + u, w.r * 3, "#20272e" if w.role == "radiator" else "#8794a0", 6)
