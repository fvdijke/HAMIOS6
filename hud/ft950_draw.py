"""
HAMIOS 6 — the picture of the FT-950 front panel.

The case, keys and knobs are pictures in hud/ft950, made by tools/render_ft950.py from a model of the radio. The
display is drawn live. Everything is in panel units: the front is 1840 × 580 (about 5 a millimetre), (0, 0) top left;
the feet reach down to TOTAL_H. The caller scales the painter.

    PARTS                every key and knob with its place (for the mouse, and for the renderer)
    Art                  the pictures at the size of the window: front, a key pressed or lit, a knob at an angle
    display_image(c, k)  the display
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap)

from modules import ft950 as F

PICS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ft950")

W, H = 1840, 580
TOTAL_H = 672                                       # with the feet

INK = "#d6d8d4"
BLUE, WHITE, GREEN, RED, OFF = "#6fb9ea", "#dcf1f5", "#4db445", "#ea2f34", "#040606"
SANS = ["Eurostile", "Helvetica Neue", "Arial", "Liberation Sans", "DejaVu Sans"]
SLAB = ["Rockwell", "Clarendon", "Roboto Slab", "Georgia", "DejaVu Serif"]
NOPEN = Qt.PenStyle.NoPen


# ── colours, gradients, shapes ───────────────────────────────────────────────
def col(c: str, a: float = 1.0) -> QColor:
    q = QColor(c)
    q.setAlphaF(a)
    return q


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


# ── the parts and their places (measured on a photo of the radio) ─────────────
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
    fill: str = "dark"
    size: float = 15
    r: float = 0                    # knobs: what the mouse can grab
    r_in: float = 0                 # knob ring: only outside this radius
    cut: tuple = (0, 0, 0, 0)       # slanted sides: left top, right top, right bottom, left bottom moved in

    def bounds(self) -> QRectF:
        if self.kind == "knob":
            m = self.r + 14
            return QRectF(self.x - m, self.y - m, 2 * m, 2 * m)
        g = 11
        return QRectF(self.x - self.w / 2 - g, self.y - self.h / 2 - g, self.w + 2 * g, self.h + 2 * g)

    def hit(self, x: float, y: float) -> bool:
        if self.kind == "knob":
            return self.r_in <= math.hypot(x - self.x, y - self.y) <= self.r
        return abs(x - self.x) <= self.w / 2 + 3 and abs(y - self.y) <= self.h / 2 + 3


ORANGE, LIME, TXRED = "#ff6a1c", "#a8e82c", "#ff3126"
PARTS: list[Part] = []


def _build():
    add = PARTS.append

    def slot(name, x, y, w=45, h=24, lamp=ORANGE):
        add(Part(name, "slot", x, y, w, h, lamp=lamp))

    def text_key(n, x0, x1, y0, y1, fill="dark", size=14.5, cut=(0, 0, 0, 0)):
        add(Part(n, "text", (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0, (n,), fill=fill, size=size, cut=cut))

    add(Part("POWER", "power", 78, 134.5, 55, 101))
    for n, x, y, lamp in (("ANT 1-2", 199, 91, ""), ("MOX", 271, 91, TXRED), ("TUNE", 199, 175, ""),
                          ("VOX", 271, 175, TXRED)):
        add(Part(n, "round", x, y, 38, 38, lamp=lamp))
    for i, n in enumerate(F.BANDS):
        add(Part(n, "band", 1416.5 + i % 3 * 94.5, 64.5 + i // 3 * 41.5, 73, 22, (n, F.ENTRY_KEY.get(n, ""))))
    for n, x, y, lab, sz in (("SSB", 1692.5, 87, ("SSB",), 17), ("AM/FM", 1757, 87, ("AM", "/FM"), 16),
                             ("CW", 1692.5, 169, ("CW",), 17), ("RTTY/PKT", 1757, 169, ("RTTY", "/PKT"), 15)):
        add(Part(n, "text", x, y, 42, 60, lab, size=sz))
    for i, n in enumerate(("MONI", "PROC", "SPOT", "BK-IN", "KEYER", "AGC")):
        slot(n, 65 + i * 79.4, 286)
    slot("METER", 185, 388.5, lamp="")
    for i, n in enumerate(("SHIFT", "WIDTH", "CONT")):
        slot(n, 565 + i * 70, 286)
    for i, n in enumerate(("NOTCH", "\u00b5-TUNE", "CLEAR")):
        slot(n, 565 + i * 70, 352, lamp="" if n == "CLEAR" else ORANGE)
    add(Part("A RX", "bar", 844, 257, 63, 17, lamp=LIME))
    add(Part("A TX", "bar", 1229, 257, 61, 17, lamp=TXRED))
    add(Part("B RX", "bar", 1603, 338.5, 47, 16, lamp=LIME))
    add(Part("B TX", "bar", 1778, 338.5, 49, 16, lamp=TXRED))
    text_key("STO", 770, 818, 283, 313, "blue", 15.5)
    text_key("RCL", 833, 889, 283, 313, "blue", 15.5, (0, 0, 17, 0))
    text_key("FAST", 1187, 1239, 283, 313, cut=(0, 0, 0, 14))
    text_key("LOCK", 1255, 1302, 283, 313)
    for n, x0, x1, y0, y1, c in (("NAR", 792, 860, 334, 365, (0, 0, 9, 0)), ("SPLIT", 792, 846, 380, 411, (0, 0, 0, 0)),
                                 ("TXW", 792, 852, 427, 458, (0, 5, 0, 0)), ("C.S", 792, 870, 482, 507, (0, 10, 0, 0)),
                                 ("MENU", 792, 898, 531, 556, (0, 12, 0, 0))):
        text_key(n, x0, x1, y0, y1, cut=c)
    for n, x0, x1, y0, y1, c in (("A>B", 1213, 1281, 334, 365, (0, 0, 0, 7)), ("A<>B", 1227, 1281, 380, 411, (0, 0, 0, 0)),
                                 ("V/M", 1221, 1281, 427, 458, (5, 0, 0, 0)), ("M>A", 1202, 1281, 475, 506, (12, 0, 0, 0)),
                                 ("A>M", 1176, 1281, 525, 556, (14, 0, 0, 0))):
        text_key(n, x0, x1, y0, y1, cut=c)
    for n, x, y in (("ATT", 1379, 286), ("IPO", 1487, 286), ("R.FLT", 1379, 352), ("NB", 1487, 352)):
        slot(n, x, y, 68)
    for n, x in (("RX CLAR", 1600), ("TX CLAR", 1692), ("CLAR CLEAR", 1785)):
        slot(n, x, 286, 53, lamp="" if n == "CLAR CLEAR" else ORANGE)
    for n, x, y in (("BAND", 1579, 388), ("GRP", 1804, 388), ("MHz", 1579, 540), ("MCH", 1804, 540)):
        slot(n, x, y, 28, 27)

    def knob(name, x, y, r, r_in=0.0):
        add(Part(name, "knob", x, y, 2 * r, 2 * r, r=r, r_in=r_in))
    knob("DIAL", 1040, 400, 152)
    knob("SELECT", 636, 487, 68)
    knob("SUB", 1693, 464, 97)
    knob("MIC GAIN", 314, 384, 47)
    knob("SPEED", 458, 384, 47)
    knob("MONI LEVEL", 314, 518, 47)
    knob("SQL", 458, 518, 47)
    knob("RF GAIN", 1433, 488, 74, 55)
    knob("AF GAIN", 1433, 488, 55)


_build()
BY_NAME = {q.name: q for q in PARTS}
KNOBS = [q for q in PARTS if q.kind == "knob"]
KEYS = [q for q in PARTS if q.kind != "knob"]
GLASS = QRectF(355, 44, 960, 163)
SMALL = ("MIC GAIN", "SPEED", "MONI LEVEL", "SQL")


def part_at(x: float, y: float) -> Part | None:
    for q in reversed(PARTS):                       # knobs last added: on top
        if q.hit(x, y):
            return q
    return None


# ── the pictures (made by tools/render_ft950.py) ─────────────────────────────
TILT = .13                                          # the camera looks a little from above: z high = TILT·z lower
SWEEP = F.SWEEP
#            repeats in a turn, pictures within one repeat
TURNS = {"DIAL": (36, 4), "SUB": (28, 4), "SELECT": (24, 4), "RF GAIN": (24, 4), "AF GAIN": (72, 2), "SMALL": (48, 2)}
#          pointer: radius and height at the foot and at the front
MARKS = {"SMALL": (42.5, 20, 30.5, 57), "AF GAIN": (52.5, 42, 43.5, 88), "RF GAIN": (66, 21, 58, 25)}
CUP_AT, CUP_Z, CUP_R = 61, 130, 38                  # finger hollow of the dial


def area(q: Part) -> QRectF:
    """Square round a knob, as it is in the pictures."""
    m = q.r + 14
    return QRectF(q.x - m, q.y - m + 5, 2 * m, 2 * m)


def picture(name: str) -> QImage:
    im = QImage(os.path.join(PICS, name + ".webp"))
    if im.isNull():
        raise FileNotFoundError(name)
    return im.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


class Art:
    """The pictures at the size of the window. Front and keys are scaled as a whole: every pixel fits."""

    def __init__(self):
        self.k = None
        self.dpr = 1.0
        self._full = {n: picture(n) for n in ("front", "lit", "down", "downlit")}
        self._knob = {n: picture("knob_" + n.split()[0].lower()) for n in TURNS}
        self._cup = picture("cup")
        self.pix: dict = {}

    def fit(self, k: float, fast=False, dpr=1.0):
        """k: pixels of the screen in one panel unit; dpr: pixels in one unit of the window."""
        if (k, fast) == self.k:
            return
        self.k, self.dpr = (k, fast), dpr
        how = Qt.TransformationMode.FastTransformation if fast else Qt.TransformationMode.SmoothTransformation
        keep = Qt.AspectRatioMode.IgnoreAspectRatio

        def scaled(im, w, h):
            return QPixmap.fromImage(im.scaled(max(2, round(w * k)), max(2, round(h * k)), keep, how))
        self.pix = {n: scaled(im, W, TOTAL_H) for n, im in self._full.items()}
        for n, im in self._knob.items():
            m, a = TURNS[n][1], area(BY_NAME["SQL" if n == "SMALL" else n]).width()
            self.pix[n] = [scaled(im.copy(i * im.height(), 0, im.height(), im.height()), a, a) for i in range(m)]
        self.pix["cup"] = scaled(self._cup, 2 * CUP_R + 4, 2 * CUP_R + 4)

    def full(self, p: QPainter, name: str, x: float, y: float, r: QRectF | None = None):
        """The front, or one key of another state (r: its place), pixel for pixel; x, y: corner of the panel
        in the window. p is not scaled."""
        im, k, d = self.pix[name], self.k[0], self.dpr
        q = im.rect() if r is None else QRectF(r.x() * k, r.y() * k, r.width() * k, r.height() * k)\
            .toAlignedRect().intersected(im.rect())
        p.drawPixmap(QRectF(x + q.x() / d, y + q.y() / d, q.width() / d, q.height() / d), im, QRectF(q))

    def key(self, p: QPainter, q: Part, down: bool, lit: bool, x: float, y: float):
        self.full(p, "downlit" if down and lit else "down" if down else "lit", x, y, q.bounds())

    def knob(self, p: QPainter, q: Part, angle: float):
        """The picture with the ribs nearest to this angle, turned the last bit. The light stays."""
        kind = "SMALL" if q.name in SMALL else q.name
        n, m = TURNS[kind]
        step = 360 / n / m
        i = round(angle / step)
        a = area(q)
        z = {"DIAL": 60, "SUB": 55, "SELECT": 50, "AF GAIN": 70, "RF GAIN": 22, "SMALL": 35}[kind] * TILT
        p.save()
        p.translate(q.x, q.y + z)
        p.rotate(angle - i * step)
        p.translate(-q.x, -q.y - z)
        im = self.pix[kind][i % m]
        p.drawPixmap(a, im, QRectF(im.rect()))
        p.restore()
        if q.name == "DIAL":
            x, y = polar(CUP_AT, angle + 180)
            im, b = self.pix["cup"], CUP_R + 2
            p.drawPixmap(QRectF(q.x + x - b, q.y + y + CUP_Z * TILT - b, 2 * b, 2 * b), im, QRectF(im.rect()))
        elif kind in MARKS:
            self._mark(p, q, kind, angle)

    @staticmethod
    def _mark(p, q, kind, angle):
        """The red and white line on the side of a knob; at the bottom it is in the shade."""
        r0, z0, r1, z1 = MARKS[kind]
        up = .5 + .5 * math.cos(math.radians(angle))
        light = .42 + .58 * up
        (x0, y0), (x1, y1) = polar(r0, angle), polar(r1, angle)
        a = QPointF(q.x + x0, q.y + y0 + z0 * TILT)
        b = QPointF(q.x + x1, q.y + y1 + z1 * TILT)
        cut = a + (b - a) * (0 if kind == "RF GAIN" else .72)

        def bar(u, v, c, w):
            c = QColor(c)
            pen = QPen(QColor(round(c.red() * light), round(c.green() * light), round(c.blue() * light)), w)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(pen)
            p.drawLine(u, v)
        bar(a, b, "#0a0a0b", 5.6)
        if kind != "RF GAIN":
            bar(a, cut, "#e23a3c", 3.8)
        bar(cut, b, "#d9d9d4", 3.8)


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
    text(p, x, y + 3.6, s, 10, "#050607" if on else "#0a0c0d", fit=w - 5, spacing=0)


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
    """The glass with its display: phosphor behind smoked glass, with a very soft glow."""
    w, h = max(8, round(GLASS.width() * scale)), max(8, round(GLASS.height() * scale))
    lit = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    lit.fill(Qt.GlobalColor.transparent)
    p = QPainter(lit)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(scale, scale)
    p.translate(8, -13)
    p.scale(1.012, 1.0)
    paint_display(p, c)
    p.end()
    p = QPainter(lit)                                       # the fine grid in front of the phosphor
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
    n = GLASS.width() / 1.6
    if scale > 1.2:
        pen = QPen(QColor(0, 0, 0, 34), .55 * scale)
        p.setPen(pen)
        for i in range(int(n)):
            p.drawLine(QPointF(i * 1.6 * scale, 0), QPointF(i * 1.6 * scale, h))
    p.end()
    out = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(QColor("#020303"))
    p = QPainter(out)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    n = max(2, round(4 * scale))
    smooth = Qt.TransformationMode.SmoothTransformation
    small = lit.scaled(max(1, w // n), max(1, h // n), Qt.AspectRatioMode.IgnoreAspectRatio, smooth)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    p.setOpacity(.28)
    p.drawImage(QRectF(0, 0, w, h), small)
    p.setOpacity(1)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    p.drawImage(0, 0, lit)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    g = QLinearGradient(0, 0, 0, h)                          # the lamp above, faint in the glass
    for t, a in ((0, 15), (.22, 6), (.5, 1), (1, 0)):
        g.setColorAt(t, QColor(a, a, round(a * 1.1)))
    p.fillRect(QRectF(0, 0, w, h), g)
    p.end()
    return out
