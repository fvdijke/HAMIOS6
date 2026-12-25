"""
HAMIOS 6 — draws the FT-950 front panel with QPainter (no images, no web engine).

Everything is in panel units: the front is 1840 × 580 (about 5 a millimetre), (0, 0) top left;
the feet reach down to TOTAL_H. The caller scales the painter.

    paint_static(p)              what never changes: front, lettering, keys at rest, knob seats
    paint_key(p, part, …)        one key again, pressed and/or lit
    KnobArt(part)                a knob: turning grip and fixed light
    paint_display(p, control)    the display
    PARTS                        every key and knob with its place (also for the mouse)
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QRadialGradient)

from modules import ft950 as F

W, H = 1840, 580
TOTAL_H = 672                                       # with the feet

INK, GOLD = "#d6d8d4", "#d2b77e"
BLUE, WHITE, GREEN, RED, OFF = "#7db4ff", "#e6f6f4", "#3fb23c", "#ef2f26", "#0c0e10"
SANS = ["Eurostile", "Helvetica Neue", "Arial", "Liberation Sans", "DejaVu Sans"]
SLAB = ["Rockwell", "Clarendon", "Roboto Slab", "Georgia", "DejaVu Serif"]
NOPEN = Qt.PenStyle.NoPen


# ── colours, gradients, shapes ───────────────────────────────────────────────
def col(c: str, a: float = 1.0) -> QColor:
    q = QColor(c)
    q.setAlphaF(a)
    return q


def _stops(g, stops):
    g.setCoordinateMode(g.CoordinateMode.ObjectMode)         # 0…1 over the shape it fills
    for s in stops:
        g.setColorAt(s[0], col(*s[1:]))
    return QBrush(g)


def lin(*stops, d=(0, 0, 0, 1)) -> QBrush:
    return _stops(QLinearGradient(*d), stops)


def rad(*stops, f=(.5, .5)) -> QBrush:
    return _stops(QRadialGradient(QPointF(.5, .5), .5, QPointF(*f)), stops)


G = dict(
    panel=lin((0, "#3a3d40"), (.1, "#2e3133"), (.55, "#26282a"), (1, "#1b1d1e")),
    lower=lin((0, "#36393b"), (.12, "#2b2d2f"), (.7, "#232527"), (1, "#191a1c")),
    strip=lin((0, "#8d9195"), (.08, "#55595c"), (.2, "#3b3e41"), (.85, "#2f3234"), (1, "#17181a")),
    metal=lin((0, "#c3c7ca"), (.5, "#777b7f"), (1, "#393c3f")),
    edge=lin((0, "#8a8e92"), (.5, "#5c6063"), (1, "#2a2c2e")),
    key=lin((0, "#5e6266"), (.14, "#44474a"), (.55, "#303335"), (1, "#1e2022")),
    dark=lin((0, "#3d4043"), (.15, "#2a2c2e"), (.8, "#1a1b1d"), (1, "#111213")),
    blue=lin((0, "#b9cdfa"), (.3, "#7f9ff0"), (1, "#4a69c8")),
    recess=lin((0, "#050505"), (.3, "#151617"), (1, "#2a2c2e")),
    bevel_l=lin((0, "#17181a"), (1, "#4a4e51"), d=(0, 0, 1, 0)),
    bevel_r=lin((0, "#5a5e61"), (1, "#1c1d1f"), d=(0, 0, 1, 0)),
    foot=lin((0, "#0a0a0b"), (.18, "#3e4144"), (.32, "#232527"), (.75, "#131415"), (1, "#050505"), d=(0, 0, 1, 0)),
    foot_v=lin((0, "#000000", .85), (.35, "#000000", 0), (.9, "#000000", 0), (1, "#000000", .6)),
    light=lin((0, "#ffffff", .34), (.35, "#ffffff", .05), (.6, "#000000", .1), (1, "#000000", .6), d=(.2, 0, .8, 1)),
    light_inv=lin((0, "#000000", .7), (.5, "#000000", .15), (1, "#ffffff", .28), d=(.2, 0, .8, 1)),
    face=rad((0, "#34373a"), (.7, "#292b2d"), (.95, "#1d1f20"), (1, "#101112"), f=(.4, .3)),
    cap=rad((0, "#3f4245"), (.65, "#2b2d30"), (1, "#141516"), f=(.36, .26)),
    skirt=rad((0, "#1a1b1c"), (.75, "#1f2123"), (.92, "#34373a"), (1, "#0a0a0b")),
    dimple=rad((0, "#050506"), (.55, "#141516"), (.85, "#2f3235"), (1, "#4b4f52"), f=(.42, .3)),
    hole=rad((0, "#000000"), (.7, "#080808"), (1, "#2a2a2a")),
    shadow=rad((0, "#000000", .62), (.7, "#000000", .3), (1, "#000000", 0)),
    shine=lin((0, "#ffffff", .085), (.45, "#ffffff", .02), (.46, "#ffffff", 0), (1, "#ffffff", 0), d=(0, 0, .35, 1)),
)


def _fill(b) -> QBrush:
    return b if isinstance(b, QBrush) else QBrush(b if isinstance(b, QColor) else QColor(b))


def rect(p, x, y, w, h, r=0.0, fill=None, stroke=None, sw=1.0):
    p.setPen(QPen(_c(stroke), sw) if stroke is not None else NOPEN)
    p.setBrush(_fill(fill) if fill is not None else Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(x, y, w, h), r, r) if r else p.drawRect(QRectF(x, y, w, h))


def circle(p, x, y, r, fill=None, stroke=None, sw=1.0, ry=None):
    p.setPen(QPen(_c(stroke), sw) if stroke is not None else NOPEN)
    p.setBrush(_fill(fill) if fill is not None else Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(x, y), r, ry if ry is not None else r)


def line(p, x1, y1, x2, y2, c, sw=1.0):
    p.setPen(QPen(_c(c), sw))
    p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def shape(p, path, fill=None, stroke=None, sw=1.0):
    pen = NOPEN
    if stroke is not None:
        pen = QPen(_c(stroke), sw)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(_fill(fill) if fill is not None else Qt.BrushStyle.NoBrush)
    p.drawPath(path)


def _c(c) -> QColor:
    return c if isinstance(c, QColor) else QColor(c)


def poly(*pts, close=True) -> QPainterPath:
    q = QPainterPath(QPointF(*pts[0]))
    for a in pts[1:]:
        q.lineTo(*a)
    if close:
        q.closeSubpath()
    return q


def polar(r, deg):
    a = math.radians(deg - 90)
    return r * math.cos(a), r * math.sin(a)


@lru_cache(maxsize=512)
def _glyphs(s: str, slab: bool, italic: bool, spacing: float) -> tuple[QPainterPath, float]:
    f = QFont()
    f.setFamilies(SLAB if slab else SANS)
    f.setPixelSize(100)
    f.setWeight(QFont.Weight.Bold)
    f.setItalic(italic)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    q = QPainterPath()
    q.addText(0, 0, f, s)
    return q, QFontMetricsF(f).horizontalAdvance(s) - spacing


def text(p, x, y, s, size=13.5, c=INK, width=0.0, align="c", fit=0.0, slab=False, italic=False, spacing=3.0):
    """Text as shapes (the same on every system and scale). width: stretch to it; fit: never wider."""
    q, w = _glyphs(s, slab, italic, spacing)
    k = size / 100
    kx = width / w if width else k
    if fit and w * kx > fit:
        kx = fit / w
    x -= w * kx * {"c": .5, "l": 0, "r": 1}[align]
    p.save()
    p.translate(x, y)
    p.scale(kx, k)
    shape(p, q, c)
    p.restore()


def glow(p, x, y, rx, ry, c, a=.55):
    g = QRadialGradient(QPointF(.5, .5), .5)
    circle(p, x, y, rx, _stops(g, ((0, c, a), (.45, c, a * .55), (1, c, 0))), ry=ry)


def brushed(p, r, strength):
    """Light on a turned surface: thin sectors whose brightness follows the angle."""
    n = 96
    for i in range(n):
        a = i * 360 / n
        t = math.radians(a + 180 / n)
        v = (abs(math.cos(t + .62)) ** 9 + .35 * abs(math.sin(t + .45)) ** 14) * strength
        if v < .006:
            continue
        q = QPainterPath(QPointF(0, 0))
        q.arcTo(QRectF(-r, -r, 2 * r, 2 * r), 90 - a, -(360 / n + .5))
        q.closeSubpath()
        shape(p, q, col("#ffffff", min(1, v)))


# ── the parts and their places ───────────────────────────────────────────────
@dataclass(frozen=True)
class Part:
    name: str
    kind: str                       # slot | text | round | bar | band | power | knob
    x: float
    y: float
    w: float
    h: float
    label: tuple = ()
    lamp: str = ""                  # colour when lit
    skew: int = 0
    fill: str = "dark"
    size: float = 13.5
    r: float = 0                    # knobs
    teeth: int = 0
    r_in: float = 0                 # knob ring: only outside this radius

    def bounds(self) -> QRectF:
        m = self.r if self.kind == "knob" else 0
        if m:
            return QRectF(self.x - m - 2, self.y - m - 2, 2 * m + 4, 2 * m + 4)
        g = 16 if self.lamp else 6 + abs(self.skew)
        return QRectF(self.x - self.w / 2 - g, self.y - self.h / 2 - g, self.w + 2 * g, self.h + 2 * g)

    def hit(self, x: float, y: float) -> bool:
        if self.kind == "knob":
            return self.r_in <= math.hypot(x - self.x, y - self.y) <= self.r
        return abs(x - self.x) <= self.w / 2 + 3 and abs(y - self.y) <= self.h / 2 + 3


ORANGE, LIME, TXRED = "#ff6a1c", "#8fe32c", "#ff3126"
PARTS: list[Part] = []


def _build():
    add = PARTS.append

    def slot(name, x, y, w=52, h=28, lamp=ORANGE):
        add(Part(name, "slot", x, y, w, h, lamp=lamp))

    add(Part("POWER", "power", 80, 139, 84, 118))
    for n, x, y, lamp in (("ANT 1-2", 201, 95, ""), ("MOX", 280, 95, TXRED), ("TUNE", 201, 181, ""),
                          ("VOX", 280, 181, TXRED)):
        add(Part(n, "round", x, y, 54, 54, lamp=lamp))
    for i, n in enumerate(F.BANDS):
        add(Part(n, "band", 1431 + i % 3 * 91, 71 + i // 3 * 41, 82, 32, (n, F.ENTRY_KEY.get(n, ""))))
    for n, x, y, lab, sz in (("SSB", 1702, 91, ("SSB",), 15), ("AM/FM", 1766, 91, ("AM", "/FM"), 14),
                             ("CW", 1702, 174, ("CW",), 15), ("RTTY/PKT", 1766, 174, ("RTTY", "/PKT"), 13)):
        add(Part(n, "text", x, y, 50, 70, lab, size=sz))
    for i, n in enumerate(("MONI", "PROC", "SPOT", "BK-IN", "KEYER", "AGC")):
        slot(n, 68 + i * 81, 290)
    slot("METER", 195, 394)
    for i, n in enumerate(("SHIFT", "WIDTH", "CONT")):
        slot(n, 584 + i * 70, 284, 46)
    for i, n in enumerate(("NOTCH", "\u00b5-TUNE", "CLEAR")):
        slot(n, 584 + i * 70, 353, 46)
    add(Part("A RX", "bar", 884, 253, 62, 15, lamp=LIME))
    add(Part("A TX", "bar", 1238, 253, 62, 15, lamp=TXRED))
    add(Part("B RX", "bar", 1600, 338, 42, 13, lamp=LIME))
    add(Part("B TX", "bar", 1804, 338, 42, 13, lamp=TXRED))
    for n, x, fill in (("STO", 812, "blue"), ("RCL", 873, "blue"), ("FAST", 1241, "dark"), ("LOCK", 1302, "dark")):
        add(Part(n, "text", x, 299, 52, 36, (n,), fill=fill, size=14.5 if fill == "blue" else 13))
    for i, (left, right) in enumerate((("NAR", "A>B"), ("SPLIT", "A<>B"), ("TXW", "V/M"), ("C.S", "M>A"),
                                       ("MENU", "A>M"))):
        w, y, sk = (62, 56, 56, 62, 78)[i], 349 + 48 * i, (0, 0, 0, 8, 14)[i]
        add(Part(left, "text", 786 + w / 2, y, w, 33, (left,), skew=sk, size=14))
        add(Part(right, "text", 1328 - w / 2, y, w, 33, (right,), skew=-sk, size=14))
    for n, x, y in (("ATT", 1398, 285), ("IPO", 1500, 285), ("R.FLT", 1398, 352), ("NB", 1500, 352)):
        slot(n, x, y, 70)
    for n, x in (("RX CLAR", 1614), ("TX CLAR", 1702), ("CLAR CLEAR", 1788)):
        slot(n, x, 288, 60)
    for n, x, y in (("BAND", 1589, 394), ("GRP", 1813, 394), ("MHz", 1589, 543), ("MCH", 1813, 543)):
        slot(n, x, y, 30)

    def knob(name, x, y, r, teeth, r_in=0.0):
        add(Part(name, "knob", x, y, 2 * r, 2 * r, r=r, teeth=teeth, r_in=r_in))
    knob("DIAL", 1057, 402, 157, 132)
    knob("SELECT", 654, 487, 76, 84)
    knob("SUB", 1701, 460, 103, 104)
    knob("MIC GAIN", 326, 390, 43, 44)
    knob("SPEED", 462, 390, 43, 44)
    knob("MONI LEVEL", 326, 524, 43, 44)
    knob("SQL", 462, 524, 43, 44)
    knob("RF GAIN", 1449, 490, 77, 90, 56)
    knob("AF GAIN", 1449, 490, 55, 64)


_build()
BY_NAME = {q.name: q for q in PARTS}
KNOBS = [q for q in PARTS if q.kind == "knob"]
KEYS = [q for q in PARTS if q.kind != "knob"]
GLASS = QRectF(360, 54, 970, 154)


def part_at(x: float, y: float) -> Part | None:
    for q in reversed(PARTS):                       # knobs last added: on top
        if q.hit(x, y):
            return q
    return None


# ── keys ─────────────────────────────────────────────────────────────────────
def _arrow_label(p, name, size, c):
    """A ▸ B and A ⇄ B: the arrows drawn, not every font has them."""
    a, b = name[0], name[-1]
    both = "<" in name
    d = 16 if both else 12
    text(p, -d, size * .36, a, size, c)
    text(p, d, size * .36, b, size, c)
    if both:
        for y, s in ((-3, 1), (3, -1)):
            line(p, -5, y, 5, y, c, 1.2)
            shape(p, poly((5 * s, y), (1.5 * s, y - 2.6), (1.5 * s, y + 2.6)), c)
    else:
        shape(p, poly((-3, -4.5), (3.5, 0), (-3, 4.5)), c)


def _skewed(w, h, skew, inset):
    a, b, s = w / 2 - inset, h / 2 - inset, skew
    return poly((-a, -b), (a, -b), (a + max(s, 0), b), (-a + min(s, 0), b))


def paint_key(p: QPainter, q: Part, down=False, lit=False):
    p.save()
    p.translate(q.x, q.y)
    w, h = q.w, q.h
    dy = 1.6 if down else 0.0
    if q.kind == "slot":
        rect(p, -w / 2 - 4, -h / 2 - 4, w + 8, h + 8, 5, G["recess"], col("#4b4e51", .7), .8)
        p.translate(0, dy)
        rect(p, -w / 2, -h / 2, w, h, 3, G["edge"])
        rect(p, -w / 2 + 2, -h / 2 + 2, w - 4, h - 4, 2, G["key"])
        line(p, -w / 2 + 3, -h / 2 + 1.4, w / 2 - 3, -h / 2 + 1.4, col("#e4e7e9", .75), 1.2)
        s = min(26, w - 12)
        if lit:
            glow(p, 0, 0, s * .72, 9, q.lamp, .3)
        rect(p, -s / 2, -4.5, s, 9, 1.5, "#0d0e0f")
        rect(p, -s / 2 + 1.2, -3.3, s - 2.4, 6.6, 1, q.lamp if lit else "#565a5d")
        line(p, -s / 2 + 2, -2.2, s / 2 - 2, -2.2, col("#ffffff", .3), .8)
    elif q.kind == "text":
        shape(p, _skewed(w, h, q.skew, -3), "#070708", "#45484b", .8)
        p.translate(0, dy)
        shape(p, _skewed(w, h, q.skew, 0), G["edge"])
        shape(p, _skewed(w, h, q.skew, 1.6), G[q.fill])
        line(p, -w / 2 + 3, -h / 2 + 1, w / 2 - 3, -h / 2 + 1, col("#ffffff", .45), 1)
        c = "#f6f9ff" if q.fill == "blue" else INK
        if ">" in q.name:
            _arrow_label(p, q.name, q.size, c)
        else:
            n = len(q.label)
            for i, s in enumerate(q.label):
                text(p, 0, (i - (n - 1) / 2) * (q.size + 1.5) + q.size * .36, s, q.size, c, fit=w - 7)
    elif q.kind == "round":
        circle(p, 0, 0, 27, G["recess"], "#54575a", .9)
        p.translate(0, dy)
        circle(p, 0, 1, 22.5, "#000000")
        circle(p, 0, 0, 22, G["cap"], col("#85898c", .55), .9)
        circle(p, 0, 0, 17, None, col("#000000", .5), .8)
        circle(p, -5, -9, 10, col("#ffffff", .1), ry=5)
        if q.lamp:
            if lit:
                glow(p, 0, 0, 10, 10, q.lamp, .35)
            rect(p, -5, -5, 10, 10, 2, "#0a0a0a")
            rect(p, -3.6, -3.6, 7.2, 7.2, 1.2, "#ff4030" if lit else "#4e4142")
    elif q.kind == "bar":
        rect(p, -w / 2 - 3, -h / 2 - 3, w + 6, h + 6, 4, G["recess"], "#4a4d50", .7)
        if lit:
            glow(p, 0, 0, w * .58, h * .85, q.lamp, .3)
        p.translate(0, dy)
        rect(p, -w / 2, -h / 2, w, h, 2.5, q.lamp if lit else "#8d92a3")
        rect(p, -w / 2 + 2, -h / 2 + 1.5, w - 4, h * .32, 1.5, col("#ffffff", .38))
        rect(p, -w / 2, h / 2 - 3.5, w, 3.5, 2, col("#000000", .25))
    elif q.kind == "band":
        rect(p, -41, -16, 82, 32, 5, "#040405", "#75797c", 1)
        p.translate(0, dy)
        rect(p, -38, -13, 76, 26, 3.5, G["edge"])
        rect(p, -36.6, -11.6, 73.2, 23.2, 2.6, G["dark"])
        line(p, -34, -12, 34, -12, col("#ffffff", .5), 1)
        name, fig = q.label
        text(p, -9 if fig else 0, 5, name, 14, fit=46, spacing=0)
        if fig == ".":
            circle(p, 27, 0, 2, "#e8483a")
        elif fig:
            text(p, 27, 5, fig, 13.5, "#e8483a")
    elif q.kind == "power":
        p.translate(-42, -59)
        rect(p, 0, 0, 84, 118, 8, G["recess"], "#64686b", 1)
        rect(p, 7, 7, 70, 104, 5, "#020202")
        p.translate(0, dy)
        rect(p, 11, 10, 62, 97, 4, G["dark"])
        k = QPainterPath(QPointF(11, 14))
        k.quadTo(11, 10, 15, 10)
        k.lineTo(69, 10)
        k.quadTo(73, 10, 73, 14)
        k.lineTo(73, 22)
        k.quadTo(42, 29, 11, 22)
        shape(p, k, col("#ffffff", .13))
        rect(p, 13, 86, 58, 19, 2, col("#54585b", .5))
        for i in range(4):
            line(p, 20, 89 + i * 4, 64, 89 + i * 4, col("#000000", .55), 1.1)
        c = "#f0412f" if lit else "#7a3a33"
        if lit:
            glow(p, 42, 56, 18, 18, "#ff3a2a", .2)
        ring = QPainterPath()
        ring.arcMoveTo(QRectF(30.5, 45.8, 23, 23), 47)
        ring.arcTo(QRectF(30.5, 45.8, 23, 23), 47, -274)
        shape(p, ring, None, c, 3)
        shape(p, poly((42, 41), (42, 54), close=False), None, c, 3)
    p.restore()


# ── knobs ────────────────────────────────────────────────────────────────────
def _knurl(r0, r1, n) -> tuple[QPainterPath, QPainterPath]:
    hi, lo = QPainterPath(), QPainterPath()
    s = 360 / n
    for i in range(n):
        for q, b, c in ((hi, i * s, (i + .34) * s), (lo, (i + .56) * s, (i + 1) * s)):
            q.addPath(poly(polar(r0, b), polar(r1, b), polar(r1, c), polar(r0, c)))
    return hi, lo


class KnobArt:
    """The grip turns, the light on it stays. The fixed part is kept as a picture per scale."""

    def __init__(self, q: Part):
        self.q = q
        r = q.r
        self.r1 = {"DIAL": r, "RF GAIN": 73, "AF GAIN": 55}.get(q.name, r * .93 if q.name in ("SELECT", "SUB") else 37)
        self.r0 = {"DIAL": 136, "RF GAIN": 61, "AF GAIN": 44}.get(q.name, r * .74 if q.name in ("SELECT", "SUB")
                                                                  else 28.5)
        self.hi, self.lo = _knurl(self.r0, self.r1, q.teeth)
        self.pointer = {"RF GAIN": (57, 73), "AF GAIN": (24, 53)}.get(
            q.name, None if q.name in ("DIAL", "SELECT", "SUB") else (11, 36))
        self._pix: QPixmap | None = None
        self._k = 0.0

    def _top(self, p):
        """Light, cap and rings: everything that does not turn."""
        n, r0, r1 = self.q.name, self.r0, self.r1
        circle(p, 0, 0, r1, G["light"])
        if n == "DIAL":
            circle(p, 0, 0, 157, None, col("#5b5f62", .6), .9)
            circle(p, 0, 0, 137, "#020202")
            circle(p, 0, 0, 135, G["metal"])
            circle(p, 0, 0, 135, col("#000000", .4))
            circle(p, 0, 0, 132.5, G["face"])
            r, i = 127.0, 0
            while r > 6:
                circle(p, 0, 0, r, None, col("#ffffff" if i % 2 else "#000000", .06), .5)
                r, i = r - 3.1, i + 1
            brushed(p, 131, .12)
            circle(p, 0, 0, 124, None, col("#000000", .6), 1.6)
            circle(p, 0, 0, 122.4, None, col("#93979a", .35), .8)
        elif n in ("SELECT", "SUB"):
            circle(p, 0, 0, r0 + 1.5, "#040405")
            circle(p, 0, 0, r0, G["metal"])
            circle(p, 0, 0, r0, col("#000000", .45))
            circle(p, 0, 0, r0 - 2, G["face"])
            brushed(p, r0 - 2, .13)
            circle(p, 0, 0, r0 - 7, None, col("#000000", .55), 1.2)
            circle(p, 0, 0, r0 - 8.2, None, col("#8b8f92", .4), .7)
        elif n == "RF GAIN":
            circle(p, 0, 0, 61, "#1d1f21", "#73777a", .9)
        else:
            circle(p, 0, 0, r0 + .5, "#050505")
            circle(p, 0, 0, r0 - .5, G["cap"])
            brushed(p, r0 - 1, .15)
            circle(p, 0, 0, r0 - 1.4, None, col("#a0a4a7", .5), .8)

    def paint(self, p: QPainter, angle: float, scale: float):
        r = self.q.r
        if self._pix is None or self._k != scale:
            n = max(8, math.ceil((2 * r + 4) * scale))
            self._pix, self._k = QPixmap(n, n), scale
            self._pix.fill(Qt.GlobalColor.transparent)
            w = QPainter(self._pix)
            w.setRenderHint(QPainter.RenderHint.Antialiasing)
            w.translate(n / 2, n / 2)
            w.scale(scale, scale)
            self._top(w)
            w.end()
        p.save()
        p.translate(self.q.x, self.q.y)
        if self.q.name == "AF GAIN":
            circle(p, 3, 5, 57, col("#000000", .45))
        circle(p, 0, 0, self.r1, "#1b1d1e")
        p.save()
        p.rotate(angle)
        shape(p, self.hi, col("#7d8185", .62))
        shape(p, self.lo, col("#000000", .85))
        p.restore()
        half = self._pix.width() / scale / 2
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(QRectF(-half, -half, 2 * half, 2 * half), self._pix, QRectF(self._pix.rect()))
        if self.pointer:
            a, b = self.pointer
            p.rotate(angle)
            rect(p, -2.3, -b - .8, 4.6, b - a + 1.6, 1, col("#000000", .6))
            rect(p, -1.5, -b, 3, b - a, .8, "#f0efe9")
            rect(p, -1.5, -b, 3, (b - a) * .45, .8, "#e5402f")
        elif self.q.name == "DIAL":                         # finger dimple: moves, but its light stays
            p.translate(*polar(84, angle + 161))
            circle(p, 0, 0, 34, G["light_inv"])
            circle(p, 0, 0, 32, "#060607")
            circle(p, 0, 0, 30.5, G["dimple"])
            circle(p, 0, 0, 20, None, col("#000000", .5), 1)
            glow(p, 6, 15, 16, 8, "#ffffff", .2)
            circle(p, 0, 0, 32.6, None, col("#9a9ea1", .55), .9)
        p.restore()


# ── what never changes ───────────────────────────────────────────────────────
def _scale_marks(p, x, y, r0, r1):
    for i in range(11):
        a = -140 + 28 * i
        (x0, y0), (x1, y1) = polar(r0, a), polar(r1 if i % 5 else r1 + 2, a)
        line(p, x + x0, y + y0, x + x1, y + y1, col(INK, .85), 1.2 if i % 5 else 1.9)


def _jack(p, x, y, r):
    p.save()
    p.translate(x, y)
    circle(p, 2, 5, r * 1.25, G["shadow"])
    circle(p, 0, 0, r, G["dark"], "#686c6f", 1)
    circle(p, 0, 0, r * .8, G["metal"], col("#e8ebec", .7), .8)
    circle(p, 0, 0, r * .66, "#3a3d40")
    circle(p, 0, 0, r * .58, G["hole"])
    q = QPainterPath()
    b = QRectF(-r * .46, -r * .46, r * .92, r * .92)
    q.arcMoveTo(b, 215)
    q.arcTo(b, 215, 110)
    shape(p, q, None, col("#c9a75c", .75), 2)
    shape(p, poly((-r * .2, -r * .34), (0, -r * .16), (r * .2, -r * .34), close=False), None, col("#8d9093", .7), 1.5)
    p.restore()


def _mic(p, x, y):
    p.save()
    p.translate(x, y)
    circle(p, 3, 8, 56, G["shadow"], ry=53)
    circle(p, 0, 0, 46, "#0b0b0c", "#5b5e61", 1)
    circle(p, 0, 0, 43, G["metal"])
    for i in range(4):
        circle(p, 0, 0, 42 - 1.6 * i, None, col("#1b1c1d", .7), .6)
    brushed(p, 43, .55)
    for r, c in ((35.5, "#d5d9db"), (34, "#4a4d50"), (32.5, "#0d0e0f")):
        circle(p, 0, 0, r, c)
    circle(p, 0, 0, 29, G["face"])
    rect(p, -5, -34, 10, 9, 1.5, "#c8cccf", "#2a2c2e", .8)
    for px, py in [polar(19, 25.7 + i * 360 / 7) for i in range(7)] + [(0, 0)]:
        circle(p, px, py, 4.6, "#000000")
        circle(p, px, py, 3.5, G["metal"])
        circle(p, px - .8, py - 1, 1.2, "#ffffff")
    p.restore()


def _feet(p):
    for x in (96, 1516):
        p.save()
        p.translate(x, 566)
        q = QPainterPath()
        q.addRoundedRect(QRectF(0, -20, 228, 116), 13, 13)
        shape(p, q, G["foot"])
        shape(p, q, G["foot_v"])
        line(p, 4, 76, 224, 76, col("#000000", .7), 1.6)
        line(p, 4, 77.6, 224, 77.6, col("#6e7275", .5), .8)
        p.restore()


def _grain(p):
    """Fine texture of the paint."""
    import random
    rnd = random.Random(7)
    img = QImage(128, 128, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    for y in range(128):
        for x in range(128):
            v = rnd.random()
            if v > .5:
                img.setPixelColor(x, y, QColor(255, 255, 255, int((v - .5) * 34)))
    p.fillRect(QRectF(0, 0, W, H), QBrush(QPixmap.fromImage(img)))


def paint_static(p: QPainter):
    _feet(p)
    rect(p, -2, -2, W + 4, H + 5, 17, "#060607")
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, W, H), 15, 15)
    p.save()
    p.setClipPath(clip)
    rect(p, 0, 0, W, H, 0, G["panel"])
    rect(p, 0, 0, W, 43, 0, G["strip"])
    for y, c, a in ((3, "#eff2f3", .75), (6, "#0a0a0b", .8), (7.4, "#a3a8ab", .7), (10.4, "#0a0a0b", .8),
                    (11.8, "#83888b", .6)):
        line(p, 0, y, W, y, col(c, a), 1.2)
    line(p, 0, 42, W, 42, "#000000", 2)
    line(p, 0, 44, W, 44, col("#6b6f72", .6), .9)
    rect(p, 0, 224, W, H - 224, 0, G["lower"])
    rect(p, 0, 219, W, 5, 0, "#0a0b0b")
    line(p, 0, 225, W, 225, col("#aeb3b6", .8), 1.6)
    line(p, 0, 228, W, 228, col("#5c6063", .6), 1)
    for x in (540, 768, 1338, 1560):
        line(p, x, 226, x, H, "#040404", 2.6)
        line(p, x + 2, 228, x + 2, H, col("#74787b", .55), .9)
    rect(p, 0, H - 9, W, 9, 0, col("#000000", .4))
    line(p, 10, H - 2, W - 10, H - 2, col("#5b5f62", .5), 1.2)
    _grain(p)
    rect(p, .8, .8, W - 1.6, H - 1.6, 14.5, None, col("#7d8184", .55), 1.2)

    text(p, 472, 36, "YAESU", 23, GOLD, width=114, align="l", slab=True)
    text(p, 957, 34, "HF/50MHz  TRANSCEIVER", 14.5, GOLD, width=226, align="l")
    text(p, 1210, 35, "FT-950", 21, GOLD, width=92, align="l")
    text(p, 1731, 35, "MODE", 14)

    # top left
    text(p, 80, 68, "ON/OFF")
    rect(p, 152, 50, 178, 163, 9, col("#000000", .22), "#5a5e61", .9)
    for s, x, y in (("ANT 1-2", 201, 64), ("MOX", 280, 64), ("TUNE", 201, 143), ("VOX", 280, 143)):
        text(p, x, y, s)
    # window
    rect(p, 338, 48, 1028, 168, 0, "#0c0d0e")
    shape(p, poly((338, 48), (360, 54), (360, 208), (338, 216)), G["bevel_l"])
    shape(p, poly((1366, 48), (1330, 54), (1330, 208), (1366, 216)), G["bevel_r"])
    shape(p, poly((338, 48), (1366, 48), (1330, 54), (360, 54)), "#050506")
    shape(p, poly((338, 216), (1366, 216), (1330, 208), (360, 208)), "#7d8285")
    line(p, 338, 216, 1366, 216, col("#c4c9cc", .7), 1.4)
    rect(p, 1382, 50, 280, 164, 7, col("#000000", .3), "#54585b", .9)

    # lower left
    rect(p, 16, 238, 508, 76, 7, col("#000000", .17), "#6a6e71", 1)
    for i, s in enumerate(("MONI", "PROC", "SPOT", "BK-IN", "KEYER", "AGC")):
        text(p, 68 + i * 81, 262, s)
    q = QPainterPath(QPointF(17, 350))
    q.lineTo(17, 345)
    q.arcTo(QRectF(17, 338, 14, 14), 180, -180)
    q.lineTo(31, 350)
    shape(p, q, None, INK, 1.8)
    rect(p, 15, 347, 4, 8, 1, INK)
    rect(p, 29, 347, 4, 8, 1, INK)
    text(p, 75, 351, "PHONES")
    _jack(p, 69, 392, 29)
    q = QPainterPath(QPointF(30, 446))
    q.lineTo(30, 461)
    q.lineTo(33, 461)
    q.arcTo(QRectF(25.5, 446, 15, 15), -90, 180)
    q.closeSubpath()
    shape(p, q, None, INK, 1.8)
    text(p, 66, 459, "MIC", 14)
    _mic(p, 67, 519)
    rect(p, 150, 340, 90, 84, 6, col("#000000", .25), "#75797c", 1)
    text(p, 195, 366, "METER")
    shape(p, poly((166, 484), (182, 484), close=False), None, INK, 1.8)
    shape(p, poly((169, 484), (182, 475), close=False), None, INK, 1.8)
    text(p, 206, 485, "KEY", 14)
    _jack(p, 197, 524, 25)
    for s, x, y in (("MIC GAIN", 326, 332), ("SPEED", 462, 332), ("MONI", 326, 465), ("SQL", 462, 465)):
        text(p, x, y, s)
    # select
    for i, s in enumerate(("SHIFT", "WIDTH", "CONT")):
        text(p, 584 + i * 70, 257, s)
    for i, s in enumerate(("NOTCH", "\u00b5-TUNE", "CLEAR")):
        text(p, 584 + i * 70, 326, s)
    text(p, 654, 396, "SELECT", 14)
    # VFO-A
    for s, x, sz in (("VFO-A", 802, 10.5), ("RX", 840, 11), ("TX", 1191, 11), ("VFO-A", 1298, 10.5)):
        text(p, x, 257, s, sz)
    # gain
    for s, x, y in (("ATT", 1398, 257), ("IPO", 1500, 257), ("R.FLT", 1398, 324), ("NB", 1500, 324)):
        text(p, x, y, s)
    text(p, 1396, 396, "AF GAIN", 13)
    text(p, 1503, 396, "RF GAIN", 13)
    circle(p, 1449, 391.5, 6.5, None, INK, 1.5)
    circle(p, 1449, 391.5, 2.4, INK)
    line(p, 1434, 391.5, 1439, 391.5, INK, 1.4)
    line(p, 1459, 391.5, 1464, 391.5, INK, 1.4)
    # VFO-B
    shape(p, poly((1572, 266), (1572, 318), (1826, 318), (1826, 266), close=False), None, "#6f7376", 1.1)
    for s, x in (("RX CLAR", 1614), ("TX CLAR", 1702), ("CLEAR", 1788)):
        text(p, x, 260, s, 12.5)
    text(p, 1637, 335, "RX", 11)
    text(p, 1767, 335, "TX", 11)
    text(p, 1702, 347, "CLAR/VFO-B", 12.5, fit=92)
    for s, x, y in (("BAND", 1589, 370), ("GRP", 1813, 370), ("MHz", 1589, 519), ("MCH", 1813, 519)):
        text(p, x, y, s, 12)

    # seats of the knobs
    circle(p, 1063, 422, 186, G["shadow"], ry=180)
    circle(p, 1057, 402, 170, G["edge"])
    circle(p, 1057, 402, 168, "#17181a")
    p.setOpacity(.55)
    circle(p, 1057, 402, 168, G["light_inv"])
    p.setOpacity(1)
    circle(p, 1057, 402, 160, "#030303")
    for k in KNOBS:
        if k.name in ("DIAL", "AF GAIN"):
            continue
        circle(p, k.x + k.r * .1, k.y + k.r * .22, k.r * 1.2, G["shadow"], ry=k.r * 1.18)
        if k.r == 43:
            _scale_marks(p, k.x, k.y, 48, 54)
        elif k.name == "RF GAIN":
            _scale_marks(p, k.x, k.y, 80, 86)
        circle(p, k.x, k.y, k.r, G["skirt"], "#000000", 1)
        circle(p, k.x, k.y, k.r - 1.6, None, col("#6b6f72", .6), .8)
    for k in KEYS:
        paint_key(p, k)
    p.restore()


# ── display (own units 940 × 170, as on the glass) ───────────────────────────
SEG = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc",
       "8": "abcdefg", "9": "abcdfg", "-": "g", " ": "", "P": "abefg", "L": "def", "U": "bcdef"}


@lru_cache(maxsize=16)
def _segments(w, h, t) -> dict:
    m, q, e = h / 2, t / 2, .9

    def hz(y):
        return poly((q + e, y), (t + e, y - q), (w - t - e, y - q), (w - q - e, y), (w - t - e, y + q), (t + e, y + q))

    def vt(x, y0, y1):
        return poly((x, y0 + e), (x + q, y0 + q + e), (x + q, y1 - q - e), (x, y1 - e), (x - q, y1 - q - e),
                    (x - q, y0 + q + e))
    return {"a": hz(q), "g": hz(m), "d": hz(h - q), "f": vt(q, q, m), "b": vt(w - q, q, m), "e": vt(q, m, h - q),
            "c": vt(w - q, m, h - q)}


def _digit(p, x, y, w, h, t, ch, c):
    p.save()
    p.translate(x, y)
    p.shear(-.123, 0)
    for s, q in _segments(w, h, t).items():
        shape(p, q, c if s in SEG.get(ch, "") else OFF)
    p.restore()


def _tag(p, x, y, s, c, on=True, w=0.0, h=12.5):
    w = w or len(s) * 7.2 + 8
    rect(p, x - w / 2, y - h / 2, w, h, 1.2, c if on else OFF)
    text(p, x, y + 3.6, s, 10, "#050607" if on else "#15181b", fit=w - 5, spacing=0)


def _box(p, x, y, s, w, h=12.5):
    rect(p, x - w / 2, y - h / 2, w, h, 2, None, BLUE, 1.1)
    text(p, x, y + 3.5, s, 9.6, BLUE, fit=w - 4, spacing=0)


def s_segments(raw: int) -> int:
    """S-meter 0…255 → lit bars of 52; S9 (about 128) is bar 29."""
    return round(raw / 128 * 29) if raw <= 128 else round(29 + (raw - 128) / 127 * 23)


def paint_display(p: QPainter, c: F.Ft950Control):
    st = c.st
    if not st["on"]:
        return
    tx = bool(st["tx"])

    def tags(rows):
        for x, y, s, cl, on, w in rows:
            _tag(p, x, y, s, cl, on, w)
    tags(((42, 35, "PROC", RED, st["proc"] == 1, 38), (86, 35, "MONI", RED, st["moni"], 38),
          (133, 35, "KEYER", GREEN, st["keyer"], 44), (180, 35, "BK-IN", GREEN, st["bkin"], 40),
          (223, 35, "NB", GREEN, st["nb"], 25), (256, 35, "NAR", GREEN, st["nar"], 30),
          (45, 160, "TUNER", RED, st["tuner"], 46), (103, 160, "SPOT", GREEN, st["spot"], 38),
          (160, 160, "MIC EQ", RED, st["proc"] in (1, 2), 46), (213, 160, "TXW", RED, st["txw"], 32),
          (253, 160, "WIDE", GREEN, st["nb"] == 2, 34)))
    # S / PO meter
    text(p, 31, 61, "S", 16, WHITE, italic=True)
    for s, x in (("1", 64), ("3", 92.5), ("5", 121), ("7", 149.5), ("9", 178)):
        text(p, x, 61, s, 15.5, WHITE, italic=True)
    for s, x in (("+20", 206), ("+40", 240), ("+60", 274)):
        text(p, x, 61, s, 13.5, RED, italic=True, spacing=0)
    text(p, 279, 48, "dB", 9, RED, italic=True)
    for i in range(27):
        x, big = 49.5 + i * 8.9, i % 3 == 0
        rect(p, x, 63 if big else 64, 2.4 if big else 1.7, 3 if big else 2, 0, WHITE if x < 180 else RED)
    lit = round(st["po"] / 255 * 52) if tx else s_segments(st["s"])
    for i in range(52):
        rect(p, 48 + i * 4.55, 68, 3.3, 11, 0, (WHITE if i < 29 else RED) if i < lit else OFF)
    text(p, 106, 114, F.METERS.get(st["meter"], "PO"), 12, BLUE)
    rect(p, 48, 120, 110, 3.2, 0, BLUE)
    if tx:
        rect(p, 48, 126, 110 * st["tx_meter"] / 255, 7, 0, WHITE)

    # receiver path
    cols = (("ANT", 304, 28), ("ATT", 342, 32), ("FLT", 387, 32), ("IPO", 432, 30), ("R.FLT", 476, 33),
            ("AGC", 521, 31))
    for s, x, w in cols:
        _box(p, x, 35, s, w)
    ys = (51.5, 63.5, 75.5, 87.5)

    def val(x, i, s, w):
        _tag(p, x, ys[i], s, GREEN, True, w, 11)
    val(304, 1 if st["ant"] == 1 else 2, str(st["ant"]), 15)
    val(342, min(3, st["att"]), ("OFF", "-6dB", "-12dB", "-18dB")[min(3, st["att"])], 31)
    val(387, 2, "THRU", 30)
    val(432, {1: 0, 2: 1}.get(st["ipo"], 2), {1: "AMP1", 2: "AMP2"}.get(st["ipo"], "ON"), 30)
    if st["rflt"] in (0, 4, 5, 6):
        val(476, 0, "AUTO", 31)
    rf = {3: (1, "3kHz"), 6: (1, "3kHz"), 2: (2, "6kHz"), 5: (2, "6kHz"), 1: (3, "15kHz"), 4: (3, "15kHz")}.get(st["rflt"])
    if rf:
        val(476, *rf, 31)
    ag = st["agc"]
    if ag >= 4:
        val(521, 0, "AUTO", 29)
    speed = {1: 1, 4: 1, 2: 2, 5: 2, 3: 3, 6: 3}.get(ag)
    if speed and not (ag == 4):
        val(521, speed, ("", "FAST", "MID", "SLOW")[speed], 29)
    if ag == 4:
        val(521, 1, "FAST", 29)
    for i, (_s, x, _w) in enumerate(cols):
        a, b = (x - 18.5, x + 18.5) if i else (x - 12, x + 12)
        y0, y1 = (46, 95) if i else (54, 82)
        shape(p, poly((a + 3, y0), (a, y0), (a, y1), (a + 3, y1), close=False), None, BLUE, 1.3)
        shape(p, poly((b - 3, y0), (b, y0), (b, y1), (b - 3, y1), close=False), None, BLUE, 1.3)
        if i < 5:
            e = cols[i + 1][1] - 18.5
            line(p, b, 68, e, 68, BLUE, 1.2)
            shape(p, poly((e - 5, 64.5), (e, 68), (e - 5, 71.5)), BLUE)

    # DSP: contour, notch, width, shift
    _box(p, 305, 119, "DSP", 24, 14)
    for s, y, on in (("DNR", 139, st["dnr"]), ("DNF", 155, st["dnf"])):
        _tag(p, 305, y, s, BLUE, True, 24, 13) if on else _box(p, 305, y, s, 24, 13)
    line(p, 320, 132, 320, 162, BLUE, 1.2)
    for s, y in (("CONTOUR", 115.5), ("NOTCH", 130.5), ("WIDTH", 145.5), ("SHIFT", 160)):
        _tag(p, 347, y, s, BLUE, True, 45, 13)
    mid = 459.5
    for y in (109, 124, 139, 153.5):
        shape(p, poly((379, y + 13), (379, y), (540, y), (540, y + 13), close=False), None, BLUE, 1.2)
        rect(p, mid - 1.6, y - 1.6, 3.2, 3.6, 0, RED)

    def cell(i, y, on):
        rect(p, mid + (i - 5) * 14.4 - 6.3, y, 12.6, 3.6, 0, GREEN if on else OFF)
    ci = max(0, min(10, round(st["cont_f"] / 300))) if st["cont"] else 99
    ni = max(0, min(10, round(st["notch_f"] / 300))) if st["notch"] else 99
    si = max(0, min(10, 5 + round(st["shift"] / 200)))
    hz = c.width_hz() or 3000
    half = max(0, min(5, round(hz / 3000 * 5)))
    for i in range(11):
        cell(i, 113, st["cont"] and abs(i - ci) > 1)
        cell(i, 118, st["cont"] and i != ci)
        cell(i, 128, abs(i - ni) == 1)
        cell(i, 133, abs(i - ni) == 1)
        cell(i, 143, abs(i - 5) <= half)
        cell(i, 158, i == si)

    # status, mode, frequency
    busy = not tx and st["s"] > 0 and st["s"] >= st["sql"]
    tags(((589, 38, "TX", RED, tx, 31), (589, 57, "BUSY", GREEN, busy, 31), (589, 76, "FAST", BLUE, st["fast"], 31),
          (589, 95, "LOCK", RED, st["lock"], 31)))
    m = st["mode"]
    for s, x, on in (("LSB", 640, m in ("LSB", "RTTY-L", "DATA-L", "CW-R")),
                     ("USB", 682, m in ("USB", "RTTY-U", "DATA-U")), ("CW", 720, m.startswith("CW")),
                     ("AM", 754, m.startswith("AM")), ("FM", 788, m.startswith("FM") or m == "DATA-FM"),
                     ("RTTY", 827, m.startswith("RTTY")), ("PKT", 868, m.startswith("DATA"))):
        _tag(p, x, 31, s, BLUE, on, 36 if len(s) > 3 else 26)
    slots = (620, 662, 704, 746, 788, 830, 872)
    if c.entry is not None:                                     # being typed
        figs = c.entry.replace(".", "")[:7].rjust(7)
        dot = len(figs) - (len(c.entry) - c.entry.find(".") - 1) if "." in c.entry else 0
        dots = [slots[dot - 1] + 29] if dot else []
    else:
        figs = str(st["freq"] // 10).rjust(7)
        dots = [691, 817]
    for x, ch in zip(slots, figs):
        _digit(p, x + 5, 51, 29, 60, 5, ch, BLUE)
    for x in dots:
        shape(p, poly((x + 1, 105), (x + 6, 105), (x + 5.2, 111), (x + .2, 111)), BLUE)

    # tuning scale and the small window
    rect(p, 573, 131, 143, 30, 3, None, BLUE, 1.3)
    line(p, 596, 140, 696, 140, BLUE, 1.3)
    for i in range(11):
        end = i % 10 == 0
        line(p, 596 + i * 10, 136 if end else 141, 596 + i * 10, 146 if end else 145, BLUE, 2 if end else 1.5)
    x = 646 + max(-50, min(50, st["offset"] / 9999 * 50))
    rect(p, x - 1.4, 134, 2.8, 13, 0, RED)
    rect(p, x - 1.4, 150, 2.8, 7, 0, RED)
    clar = st["rx_clar"] or st["tx_clar"]
    _tag(p, 757, 136, "MR" if st["vfo_mem"] else "CLAR", GREEN, clar or st["vfo_mem"], 40, 13)
    _tag(p, 757, 154, "SPLIT", RED, bool(st["ft"]) != (st["fr"] >= 4), 40, 13)
    rect(p, 795, 129, 110, 32, 3, None, BLUE, 1.3)
    if c.sub == "mch" or (st["vfo_mem"] and not clar):
        text(p, 800, 155, "MCH", 10, GREEN, align="l")
        n = st["mem"]
        lab = f"{n:3d}" if n < 100 else f"P{(n - 100) // 2 + 1}{'LU'[n % 2]}"
        for x, ch in zip((856, 871, 886), lab):
            _digit(p, x, 134, 12, 22, 2.6, ch, GREEN)
    elif clar:
        text(p, 811, 155, "RX" if st["rx_clar"] else "TX", 11, GREEN)
        if st["offset"] < 0:
            _digit(p, 822, 134, 9, 22, 2.6, "-", GREEN)
        for x, ch in zip((837, 856, 871, 886), f"{abs(st['offset']):04d}"):
            _digit(p, x, 134, 12, 22, 2.6, ch, GREEN)
        rect(p, 850.5, 153, 2.8, 3, 0, GREEN)
    else:                                                       # VFO-B, in kHz with two decimals
        for x, ch in zip((799, 813, 829, 843, 857, 875, 889), str(st["freq_b"] // 10).rjust(7)):
            _digit(p, x, 134, 11, 22, 2.4, ch, GREEN)
        rect(p, 825, 153, 2.4, 3, 0, GREEN)
        rect(p, 870, 153, 2.4, 3, 0, GREEN)


def display_image(c: F.Ft950Control, scale: float) -> QImage:
    """The glass with its display, with a soft glow round the lit parts."""
    w, h = max(8, round(GLASS.width() * scale)), max(8, round(GLASS.height() * scale))
    lit = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    lit.fill(Qt.GlobalColor.transparent)
    p = QPainter(lit)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(scale, scale)
    p.translate(0, -9)
    p.scale(1.032, .955)
    paint_display(p, c)
    p.end()
    out = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(QColor("#020304"))
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    n = max(2, round(5 * scale))
    smooth = Qt.TransformationMode.SmoothTransformation
    small = lit.scaled(max(1, w // n), max(1, h // n), Qt.AspectRatioMode.IgnoreAspectRatio, smooth)
    p.setOpacity(.5)
    p.drawImage(QRectF(0, 0, w, h), small)
    p.setOpacity(1)
    p.drawImage(0, 0, lit)
    p.fillRect(QRectF(0, 0, w, h), G["shine"])
    p.setPen(QPen(QColor("#000000"), 2 * scale))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRect(QRectF(0, 0, w, h))
    p.end()
    return out
