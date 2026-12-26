"""Antenna Designer — the screens: choose, design, graphs, cables, map, connecting and safety.
Every screen is painted; a small window shows the same picture a little smaller."""

from __future__ import annotations

import math
import os

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient
from PySide6.QtWidgets import QScrollArea, QWidget

from modules._appdir import APP_DIR
from modules.antenna import analysis as A
from modules.antenna import cables as CB
from modules.antenna import designs as D

from . import antenna_paint as G
from . import style as S
from .antenna_model import far, kind_name, length, num
from .antenna_garden import Flat, house
from .antenna_scene import scene
from .strings import t

SCROLL_QSS = ("QScrollArea { background: transparent; border: none; }"
              "QScrollBar:vertical { width: 8px; background: transparent; }"
              "QScrollBar::handle:vertical { background: rgba(255,255,255,0.22); border-radius: 4px; min-height: 30px; }"
              "QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }")


class Canvas(QWidget):
    """paint(p, w, h) in at least MIN pixels; smaller widgets show it scaled."""
    MIN = (900, 560)

    def __init__(self, model, parent=None):
        super().__init__(parent)
        self.m = model
        self.hot: list = []                         # (QRectF, what) for clicks, filled while painting
        self.setMouseTracking(True)
        model.changed.connect(self.update)
        model.ready.connect(self.update)

    def scale(self):
        return min(1., self.width() / self.MIN[0], self.height() / self.MIN[1])

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = self.scale()
        p.scale(k, k)
        self.hot = []
        self.paint(p, self.width() / k, self.height() / k)
        p.end()

    def at(self, ev):
        q = ev.position() / self.scale()
        return next((what for r, what in reversed(self.hot) if r.contains(q)), None)

    def mouseMoveEvent(self, ev):
        self.setCursor(Qt.CursorShape.PointingHandCursor if self.at(ev) is not None else Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, ev):
        what = self.at(ev)
        if what is not None and ev.button() == Qt.MouseButton.LeftButton:
            self.hit(what)

    def hit(self, what):
        pass

    def paint(self, p, w, h):
        pass

    def waiting(self, p, w, h):
        G.panel(p, 0, 0, w, h)
        G.text(p, w / 2, h / 2, t("ant.busy"), G.ui(14), S.MUTED, "c")


def reach(res):
    """What the elevation angle is good for."""
    if res.d.f > 45:
        return t("ant.reach.local"), S.CYAN_LIGHT
    return (t("ant.reach.dx"), S.ACCENT) if res.el < 26 else (t("ant.reach.mid"), S.GREEN) if res.el < 50 else (t("ant.reach.nvis"), S.CYAN_LIGHT)


def z_text(z):
    return f"{z.real:.0f}" if abs(z.imag) < max(3, .08 * abs(z)) else f"{z.real:.0f}{'+' if z.imag > 0 else '−'}j{abs(z.imag):.0f}"


def values(p, r, items):
    """A row of large numbers: (name, value, unit, colour)."""
    need = [max(5, len(v) + (2 if u else 0)) for _n, v, u, _c in items]      # a long impedance gets more room
    if max(need) < 9:
        need = [1] * len(items)
    x = r.left()
    for (n, v, u, c), q in zip(items, need):
        w = r.width() * q / sum(need)
        G.text(p, x, r.top() + 8, n, G.ui(11), S.MUTED, fit=w - 6)
        k = G.text(p, x, r.top() + 32, v, G.mono(21, G.BOLD), c, fit=w - (28 if u else 6))
        if u:
            G.text(p, x + k + 4, r.top() + 36, u, G.ui(11), S.MUTED)
        x += w


# ── choose ─────────────────────────────────────────────────────────────────────
class PickGrid(Canvas):
    MIN = (10, 10)
    chosen = Signal(str)
    CARD_H = 214

    def __init__(self, model, parent=None):
        super().__init__(model, parent)
        self.group = "all"
        self._thumbs: dict = {}
        self._sig = None
        model.picks_changed.connect(lambda _k: self.update())
        model.changed.connect(self._changed)

    def kinds(self):
        b = self.m["band"]
        return [k for k in D.KINDS if (not k.bands or b in k.bands) and self.group in ("all", k.group)]

    def cols(self):
        return max(2, int(self.width() // 250))

    def fit(self):
        rows = math.ceil(len(self.kinds()) / self.cols())
        self.setFixedHeight(max(100, rows * (self.CARD_H + 12)))

    def _changed(self):
        if self.isVisible():
            self.m.load_picks()
        self.fit()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.m.load_picks()
        self.fit()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit()

    def thumb(self, k, res, w, h):
        sig = (self.m._pick_sig, int(w), int(h), self.m["sky"])
        if sig != self._sig:
            self._sig, self._thumbs = sig, {}
        if k not in self._thumbs:
            dpr = self.devicePixelRatioF()
            pm = QPixmap(int(w * dpr), int(h * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            r = QRectF(0, 0, w, h)
            G.clip(p, r, 10)
            scene(p, r, res, thumb=True, labels=False, day=self.m["sky"] == "day")
            p.end()
            self._thumbs[k] = pm
            return pm, True
        return self._thumbs[k], False

    def paint(self, p, w, h):
        n = self.cols()
        cw = (w - 12 * (n - 1)) / n
        gx, gy = sorted((self.m["garden_l"], self.m["garden_w"]), reverse=True)
        fresh = 0
        for i, k in enumerate(self.kinds()):
            r = QRectF(i % n * (cw + 12), i // n * (self.CARD_H + 12), cw, self.CARD_H)
            on = k.key == self.m["kind"]
            G.box(p, r.adjusted(.5, .5, -.5, -.5), 14, S.GLASS_FILL, G.qc(S.ACCENT, .85) if on else S.GLASS_STROKE, 1.6 if on else 1)
            self.hot.append((r, k.key))
            res = self.m.picks.get(k.key)
            q = QRectF(r.left() + 7, r.top() + 7, cw - 14, self.CARD_H - 62)
            if res is None or (fresh >= 1 and k.key not in self._thumbs):
                G.box(p, q, 10, G.qc("#0c1c30", .5))
                G.text(p, q.center().x(), q.center().y(), "…", G.ui(18), S.MUTED, "c")
                if res is not None:
                    self.update()
            else:
                pm, new = self.thumb(k.key, res, q.width(), q.height())
                fresh += new
                p.drawPixmap(q.topLeft(), pm)
                G.box(p, q, 10, None, G.qc("#ffffff", .1))
            y = r.bottom() - 38
            nw = QFontMetricsF(G.mono(13, G.BOLD)).horizontalAdvance("−10,0 dBi")
            G.text(p, r.left() + 12, y, kind_name(k.key, self.m["elements"]), G.disp(15), S.ACCENT if on else S.TEXT, fit=cw - nw - 30)
            G.text(p, r.left() + 12, y + 20, t(f"ant.w.{k.key}"), G.ui(11), S.MUTED, fit=cw - 24 - (92 if res else 0))
            if res:
                sx, sy, sz = res.d.size()
                fits = max(sx, sy) <= gx and min(sx, sy) <= gy
                G.text(p, r.right() - 12, y, num(res.gain) + " dBi", G.mono(13, G.BOLD), S.ACCENT, "r")
                big = max(sx, sy)
                G.text(p, r.right() - 12, y + 20, f"{res.el}° · " + (far(big, self.m["unit"]) if big > .8 or sz < 2 else far(sz - res.d.h, self.m["unit"])), G.mono(11), S.TEXT_2, "r")
                if not fits:
                    G.pill(p, q.right() - 7, q.top() + 15, t("ant.big"), S.AMBER, "r", G.ui(10, G.DEMI), .24, 17)
                cp = res.d.radials
                if cp:
                    key = "ant.radials" if cp[0] > 1 and cp[2] != "rod" else "ant.rods" if cp[2] == "rod" else "ant.cpoise"
                    G.pill(p, q.left() + 7, q.bottom() - 14, f"{cp[0]} × {length(cp[1], self.m['unit'], 1)} {t(key)}", G.COPPER, font=G.ui(10, G.DEMI), bg=.24, h=17)

    def hit(self, what):
        self.m.set(kind=what)
        self.chosen.emit(what)


# ── design ─────────────────────────────────────────────────────────────────────
def sky_switch(view, p, x, y):
    """Two buttons, moon and sun: the light in the pictures. Returns where they end."""
    for m in ("night", "day"):
        s, on = t(f"ant.sky.{m}"), view.m["sky"] == m
        n = QFontMetricsF(G.ui(12, G.MED)).horizontalAdvance(s) + 42
        c = QRectF(x, y, n, 26)
        G.box(p, c, 8, G.qc("#3a2408" if on else "#090d13", .85 if on else .6), G.qc(S.ACCENT, .8) if on else S.FIELD_STROKE)
        col, A = G.qc(S.ACCENT if on else S.TEXT_2), QPointF(x + 17, y + 13)
        if m == "day":
            p.setPen(G.NOPEN)
            p.setBrush(col)
            p.drawEllipse(A, 3.4, 3.4)
            p.setPen(QPen(col, 1.4))
            for i in range(8):
                u = QPointF(math.cos(i * math.pi / 4), math.sin(i * math.pi / 4))
                p.drawLine(A + u * 5.2, A + u * 7.2)
        else:
            a, b = QPainterPath(), QPainterPath()
            a.addEllipse(A, 6, 6)
            b.addEllipse(A + QPointF(3.2, -2.2), 5.4, 5.4)
            p.fillPath(a.subtracted(b), col)
        G.text(p, x + 30, c.center().y(), s, G.ui(12, G.MED), S.ACCENT if on else S.TEXT_2)
        view.hot.append((c, m))
        x += n + 6
    return x


def band_pill(p, x, y, m, al="l", when="", back=False):
    """How this band usually is at this time of the day."""
    st = A.band_state(m["f"], m["sky"])
    c = {"open": S.GREEN, "fair": S.AMBER, "damped": S.AMBER, "closed": S.RED}[st]
    s = f"{m['band']} · {when + ': ' if when else ''}{t('ant.st.' + st)}"
    if back:                                                        # on a picture: dark behind it, readable by day too
        G.box(p, QRectF(x, y - 10, QFontMetricsF(G.ui(11, G.DEMI)).horizontalAdvance(s) + 18, 20), 10, G.qc("#090d13", .85))
    G.pill(p, x, y, s, c, al, G.ui(11, G.DEMI), .3)


class SceneView(Canvas):
    """The antenna in 3D: drag to turn, scroll to come closer, double-click to start again."""
    MIN = (460, 360)

    def __init__(self, model, parent=None):
        super().__init__(model, parent)
        self.az = self.el = None
        self.zoom = 1.
        self._drag = None
        self._pm = self._key = None
        self.setMinimumSize(200, 200)
        self.setToolTip("")
        model.changed.connect(self._kind)
        self._last = model["kind"]
        self._settle = QTimer(self)                                 # all details once you stop turning or moving a slider
        self._settle.setSingleShot(True)
        self._settle.setInterval(180)
        self._settle.timeout.connect(self._finish)
        self._rough = False

    def _kind(self):
        if self.m["kind"] != self._last:
            self._last = self.m["kind"]
            self.reset()

    def _finish(self):
        self._rough = False
        self.update()

    def reset(self):
        self.az = self.el = None
        self.zoom = 1.
        self.update()

    def paint(self, p, w, h):
        o = self.m.out
        r = QRectF(0, 0, w, h)
        if o is None:
            return self.waiting(p, w, h)
        now = (id(o), w, h, self.az, self.el, self.zoom, self.m["mode"], self.m["unit"], self.m["sky"])
        fast = self._drag is not None
        if not fast and self._key is not None and now != self._key[:-1] and self.isVisible():
            self._rough = True
            self._settle.start()
        fast = fast or self._rough
        key = (*now, fast)
        if key != self._key:
            dpr = self.devicePixelRatioF() * self.scale()
            pm = QPixmap(int(w * dpr), int(h * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            q = QPainter(pm)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            G.clip(q, r, S.RADIUS)
            scene(q, r, o.res, self.az, self.el, self.zoom, self.m["mode"], self.m["unit"], fast=fast, day=self.m["sky"] == "day")
            q.end()
            self._pm, self._key = pm, key
        p.drawPixmap(QPointF(0, 0), self._pm)
        G.box(p, r.adjusted(.5, .5, -.5, -.5), S.RADIUS, None, S.GLASS_STROKE)
        x = 14.
        for m in ("current", "radiation"):
            s, on = t(f"ant.mode.{m}"), self.m["mode"] == m
            n = QFontMetricsF(G.ui(12, G.MED)).horizontalAdvance(s) + 22
            c = QRectF(x, 12, n, 26)
            G.box(p, c, 8, G.qc("#3a2408" if on else "#090d13", .85 if on else .6), G.qc(S.ACCENT, .8) if on else S.FIELD_STROKE)
            G.text(p, c.center().x(), c.center().y(), s, G.ui(12, G.MED), S.ACCENT if on else S.TEXT_2, "c")
            self.hot.append((c, m))
            x += n + 6
        x = sky_switch(self, p, x + 8, 12)
        if o.d.f < 45:
            band_pill(p, 14, 54, self.m, when=t(f"ant.sky.{self.m['sky']}"), back=True)
        soft = "#ffffff" if self.m["sky"] == "day" else S.TEXT_2
        G.text(p, w - 16, 25, t(f"ant.hint.{self.m['mode']}"), G.ui(11), soft, "r", fit=max(60, w - x - 30))
        if self.m.busy or not self.m.current():
            G.pill(p, w - 16, 52, t("ant.busy"), S.CYAN_LIGHT, "r", G.ui(11, G.DEMI))
        G.text(p, 16, h - 18, t("ant.hint.view"), G.ui(11), soft if self.m["sky"] == "day" else S.MUTED, fit=w - 32)

    def hit(self, what):
        self.m.set(**({"sky": what} if what in ("day", "night") else {"mode": what}))

    def mousePressEvent(self, ev):
        if self.at(ev) is not None:
            return super().mousePressEvent(ev)
        if ev.button() == Qt.MouseButton.LeftButton and self.m.out:
            from .antenna_scene import TILT, VIEW
            self._drag = (ev.position(), VIEW.get(self.m.out.d.kind, 203) if self.az is None else self.az, TILT.get(self.m.out.d.kind, 9) if self.el is None else self.el)

    def mouseMoveEvent(self, ev):
        if self._drag is None:
            return super().mouseMoveEvent(ev)
        q, az, el = self._drag
        d = ev.position() - q
        self.az, self.el = (az + d.x() * .4) % 360, min(max(el + d.y() * .3, 1.5), 80)
        self.update()

    def mouseReleaseEvent(self, _ev):
        if self._drag is not None:
            self._drag = None
            self.update()

    def mouseDoubleClickEvent(self, ev):
        if self.at(ev) is None:
            self.reset()

    def wheelEvent(self, ev):
        self.zoom = min(max(self.zoom * 1.0015 ** ev.angleDelta().y(), .6), 14)
        self.update()
        ev.accept()


def cut_list(o, unit):
    """(name, amount and length, remark, colour) of everything to cut."""
    d = o.d
    out = []
    many, k = sum(q.key == "director" for q in d.parts) > 1, 0
    for q in d.parts:
        c = {"radial": G.COPPER, "counterpoise": G.COPPER, "reflector": S.CYAN, "director": S.GREEN, "radiator": S.ACCENT}.get(q.role, "#a9b6c1")
        note = ""
        if q.role == "radiator" and d.tuned and q.key not in ("stub", "tap"):
            note = t("ant.cut.trim")
        elif q.role == "radial":
            note = t("ant.cut.ground" if d.on_ground else "ant.cut.exact")
        if q.at is not None:
            note = " · ".join(([t("ant.cut.at", m=length(q.at, unit))] if q.at else []) + ([note] if note else []))
        name = t(f"ant.part.{q.key}")
        if many and q.key == "director":
            k += 1
            name += f" {k}"
        out.append((name, (f"{q.n} × " if q.n > 1 else "") + length(q.m, unit), note, c))
    return out


class ResultView(Canvas):
    """Right of the drawing: the numbers, the elevation diagram, the first hop and the cutting list."""
    MIN = (330, 560)

    def paint(self, p, w, h):
        o = self.m.out
        if o is None:
            return self.waiting(p, w, h)
        res, d, u, g = o.res, o.d, self.m["unit"], 12
        parts = cut_list(o, u)
        row = 23. if len(parts) < 8 else max(15.5, min(23., (h - 440) / len(parts)))
        h1, h4 = 98, 50 + row * len(parts) + 22
        hf = 2 < d.f < 45 and h - h1 - h4 > 280
        rest = h - h1 - h4 - (3 if hf else 2) * g
        h2 = rest * .53 if hf else rest
        r = G.panel(p, 0, 0, w, h1, t("ant.result"))
        s, c = reach(res)
        G.pill(p, w - 14, 21, s, c, "r")
        sw = o.swr_now()
        if d.rx:
            items = [(t("ant.directivity"), num(res.gain), "dBi", S.ACCENT), (t("ant.elev"), f"{res.el}°", "", S.TEXT), (t("ant.fb"), f"{res.front_back():.0f}", "dB", S.TEXT)]
        else:
            items = [(t("ant.gain"), num(res.gain), "dBi", S.ACCENT), (t("ant.elev"), f"{res.el}°", "", S.TEXT), (t("ant.imp"), z_text(res.z), "Ω", S.TEXT),
                     ("SWR", num(sw) if sw else t("ant.tuner"), "", S.GREEN if sw and sw < 1.6 else S.AMBER)]
        values(p, r, items)
        y = h1 + g
        r = G.panel(p, 0, y, w, h2, t("ant.elev"), t("ant.elev_sub"))
        R = min(r.width() / 2 - 16, r.height() - 14)
        cx, cy = w / 2, y + h2 - 22
        G.polar(p, cx, cy, R, True)
        G.trace(p, cx, cy, R, res.elevation(), res.gain, True)
        y += h2 + g
        if hf:
            h3 = rest - h2
            self.hop(p, y, w, h3, res)
            y += h3 + g
        G.panel(p, 0, y, w, h4, t("ant.cutlist"))
        for i, (a, b, n, c) in enumerate(parts):
            Y = y + 48 + i * row
            if i % 2 == 0:
                G.box(p, QRectF(10, Y - row / 2 - .5, w - 20, row + 1), 6, G.qc("#ffffff", .035))
            p.setPen(QPen(G.qc(c), 3))
            p.drawLine(QPointF(20, Y), QPointF(34, Y))
            nw = G.text(p, w * .66, Y, b, G.mono(12, G.BOLD), S.TEXT, "r")
            G.text(p, 44, Y, a, G.ui(12, G.MED), fit=w * .66 - nw - 52)
            G.text(p, w * .66 + 10, Y, n, G.ui(11), S.MUTED, fit=w * .34 - 26)
        G.text(p, 16, y + h4 - 15, t("ant.cut.place") if d.kind == "yagi" else t("ant.cut.note") if d.tuned else t("ant.cut.total", m=far(sum(q.n * q.m for q in d.parts if q.role != "boom"), u)), G.ui(11), S.MUTED, fit=w - 32)

    def hop(self, p, y, w, h, res):
        """dBi against the distance of the first hop: what is left after the D layer, by day or at night."""
        G.panel(p, 0, y, w, h, t("ant.hop"), t("ant.hop_sub"))
        f, now = res.d.f, self.m["sky"]
        other = "night" if now == "day" else "day"
        band_pill(p, w - 14, y + 21, self.m, "r", t(f"ant.sky.{now}"))
        gx, gy, gw, gh = 44, y + 56, w - 62, h - 82
        e = np.linspace(1, 88, 500)
        km = np.array([A.hop_km(a) for a in e])
        X = np.linspace(80, 3400, 200)
        el = np.interp(X, km[::-1], e[::-1])
        v = res.dbi(el, res.az)
        lo, hi = -20, max(6, math.ceil(v.max() / 5) * 5)
        Y = lambda q: gy + gh - np.clip((q - lo) / (hi - lo), 0, 1) * gh
        for q in range(-20 if gh > 70 else -10, hi + 1, 5 if gh > 110 else 10):
            p.setPen(QPen(G.qc(S.CYAN_LIGHT, .13), .8))
            p.drawLine(QPointF(gx, Y(q)), QPointF(gx + gw, Y(q)))
            G.text(p, gx - 6, Y(q), num(q, 0), G.mono(9), S.MUTED, "r")
        left = {k: v - A.d_loss(f, el, k) for k in (now, other)}
        ok = {k: A.max_freq(el, k) >= f for k in (now, other)}
        px = gx + X / 3400 * gw
        if ok[other].sum() > 1:
            G.curve(p, px[ok[other]], Y(left[other][ok[other]]), S.CYAN_LIGHT, 1.3, 0, dash=[4, 3])
        i = np.nonzero(ok[now])[0]
        skip = X[i[0]] if len(i) else 3400.
        if skip > 90:                                                # too steep: goes through the layer into space
            z = QRectF(gx, gy, skip / 3400 * gw, gh)
            p.fillRect(z, G.qc("#0b1016", .55))
            p.save()
            p.setClipRect(z)
            p.setPen(QPen(G.qc(S.RED, .28), 1))
            for x in np.arange(gx - gh, z.right(), 9):
                p.drawLine(QPointF(x, gy + gh), QPointF(x + gh, gy))
            p.restore()
        if len(i) > 1:
            c = left[now]
            g = QLinearGradient(gx, 0, gx + gw, 0)
            for a in np.linspace(0, 1, 20):
                g.setColorAt(a, G.qc(G.heat((np.interp(a * 3400, X, c) + 12) / (hi + 10)), 1))
            q = G.curve(p, px[i], Y(c[i]), S.ACCENT, 2.2, 0, brush=QBrush(g))
            q.lineTo(px[i[-1]], gy + gh)
            q.lineTo(px[i[0]], gy + gh)
            q.closeSubpath()
            p.setOpacity(.35)
            p.fillPath(q, QBrush(g))
            p.setOpacity(1)
        dist = lambda k: f"{k:.0f} km" if self.m["unit"] == "m" else f"{k / 1.609:.0f} mi"
        note = [t("ant.hop_other", when=t(f"ant.sky.{other}").lower())]
        if skip > 90 and len(i):
            note.insert(0, t("ant.hop_skip", km=dist(round(skip, -2))))
        if now == "day":
            note.insert(0, t("ant.hop_loss", db=num(float(A.d_loss(f, max(res.el, 5), now)), 0 if f < 10 else 1)))
        G.text(p, 16, y + 42, " · ".join(note), G.ui(11), S.TEXT_2, fit=w - 32)
        for k in (500, 1000, 2000, 3000):
            G.text(p, gx + k / 3400 * gw, gy + gh + 11, dist(k), G.mono(9), S.MUTED, "c")


# ── graphs ─────────────────────────────────────────────────────────────────────
class GraphView(Canvas):
    MIN = (980, 580)

    def paint(self, p, w, h):
        o = self.m.out
        if o is None:
            return self.waiting(p, w, h)
        g = 12
        h1 = (h - g) * .57
        h2 = h - g - h1
        a, c = w * .31, w * .29
        b = w - a - c - 2 * g
        self.direction(p, QRectF(0, 0, a, h1), o)
        self.height_(p, QRectF(a + g, 0, b, h1), o)
        x = a + b + 2 * g
        if o.d.rx:
            self.noise(p, QRectF(x, 0, c, h1), o)
            self.listen(p, QRectF(0, h1 + g, w - c - g, h2), o)
        else:
            self.smith(p, QRectF(x, 0, c, h1), o)
            d1 = (w - c - 2 * g) * .56
            self.swr(p, QRectF(0, h1 + g, d1, h2), o)
            self.imp(p, QRectF(d1 + g, h1 + g, w - c - 2 * g - d1, h2), o)
        self.power(p, QRectF(x, h1 + g, c, h2), o)

    def direction(self, p, r, o):
        res = o.res
        G.panel(p, r.x(), r.y(), r.width(), r.height(), t("ant.dir"), t("ant.dir_sub", el=res.el))
        R = min(r.width() / 2 - 34, (r.height() - 112) / 2)
        cx, cy = r.center().x(), r.y() + 60 + R
        G.polar(p, cx, cy, R)
        db = res.azimuth()
        turn = -res.az
        if o.ref:
            G.trace(p, cx, cy, R, o.ref.dbi(res.el, np.arange(361)), max(res.gain, o.ref.gain), colour=S.CYAN_LIGHT, w=1.4, fill=False, dash=[4, 3])
        G.trace(p, cx, cy, R, db, max(res.gain, o.ref.gain if o.ref else -99), turn=turn)
        n = np.nonzero(np.roll(db[:-1], -res.az) < res.gain - 3)[0]
        width = int(n[0] + 360 - n[-1]) if len(n) else 360
        x0, x1 = r.x() + 14, r.right() - 14
        G.text(p, x0, r.y() + 46, f"{width}°" if width < 360 else t("ant.round"), G.mono(16, G.BOLD), S.ACCENT)
        G.text(p, x0, r.y() + 62, t("ant.beam3"), G.ui(10), S.MUTED, fit=r.width() * .2)
        if res.front_back() > 1:
            G.text(p, x1, r.y() + 46, f"{res.front_back():.0f} dB", G.mono(16, G.BOLD), S.TEXT, "r")
            G.text(p, x1, r.y() + 62, t("ant.fb"), G.ui(10), S.MUTED, "r")
        x, y = r.x() + 16, r.bottom() - 16
        for s, c in ((f"{kind_name(o.d.kind, self.m['elements'])} {num(res.gain)} dBi", S.ACCENT),) + (((f"{t('ant.k.dipole')} {num(o.ref.gain)} dBi", S.CYAN_LIGHT),) if o.ref else ()):
            p.setPen(QPen(G.qc(c), 3))
            p.drawLine(QPointF(x, y), QPointF(x + 12, y))
            x += 18 + G.text(p, x + 18, y, s, G.ui(11, G.MED), c, fit=r.width() * .56) + 14

    def height_(self, p, r, o):
        if o.radials:
            return self.radials(p, r, o)
        rr = G.panel(p, r.x(), r.y(), r.width(), r.height(), t("ant.heightmap"), t("ant.heightmap_sub"))
        gx, gy, gw, gh = r.x() + 44, r.y() + 40, r.width() - 60, r.height() - 98
        if o.maps is None:
            G.text(p, r.center().x(), r.center().y(), t("ant.no_height") if o.d.kind == "log" else t("ant.busy"), G.ui(13), S.MUTED, "c", fit=rr.width())
            return
        M, hs, u = o.maps, o.heights, self.m["unit"]
        top = float(M.max())
        fine = np.linspace(0, len(hs) - 1, 90)
        i = np.minimum(fine.astype(int), len(hs) - 2)
        k = fine - i
        F = M[:, i] * (1 - k) + M[:, i + 1] * k
        im = G.numpy_image(G.heat(np.clip((F[::-1] - top + 18) / 18, 0, 1) ** 1.3))
        q = QRectF(gx, gy, gw, gh)
        p.save()
        G.clip(p, q, 8)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(q, im)
        p.restore()
        G.box(p, q, 8, None, G.qc("#ffffff", .16))
        X = lambda v: gx + (v - hs[0]) / (hs[-1] - hs[0]) * gw
        Y = lambda e: gy + gh - e / 60 * gh
        for e in (0, 15, 30, 45, 60):
            G.text(p, gx - 7, min(max(Y(e), gy + 5), gy + gh - 4), f"{e}°", G.mono(10), S.MUTED, "r")
        for v in np.linspace(hs[0], hs[-1], 6):
            G.text(p, X(v), gy + gh + 13, far(v, u), G.mono(10), S.MUTED, "c")
        best = [int(M[:, j].argmax()) for j in range(len(hs))]
        G.curve(p, [X(v) for v in hs], [Y(e) for e in best], "#ffffff", 1.4, 0, [4, 3])
        if hs[0] <= o.d.h <= hs[-1] and o.res.el <= 60:
            c = QPointF(X(o.d.h), Y(o.res.el))
            p.setPen(QPen(G.qc("#ffffff", .8), 1, G.DASH))
            p.drawLine(QPointF(c.x(), gy), QPointF(c.x(), gy + gh))
            G.dot(p, c, 6, "#ffffff")
            G.tag(p, c.x(), c.y() - 32, f"{far(o.d.h, u)} → {o.res.el}°", colour="#ffffff", area=q.adjusted(6, 6, -6, -6))
        j = int(np.abs(hs - min(1.5 * max(o.d.h, 1), hs[-1])).argmin())
        G.text(p, r.x() + 16, r.bottom() - 18, t("ant.higher", h=far(hs[j], u), el=best[j], g=num(float(M[:, j].max()))), G.ui(12), S.TEXT_2, fit=r.width() - 32)

    def radials(self, p, r, o):
        G.panel(p, r.x(), r.y(), r.width(), r.height(), t("ant.radgraph"), t("ant.radgraph_sub"))
        gx, gy, gw, gh = r.x() + 48, r.y() + 44, r.width() - 66, r.height() - 104
        ns, data = o.radials
        X = lambda n: gx + np.log2(1 + np.asarray(n, float)) / math.log2(121) * gw
        Y = lambda e: gy + gh - np.asarray(e, float) * gh
        n0, L0, _ = o.d.radials
        for e in (0, .25, .5, .75, 1):
            p.setPen(QPen(G.qc(S.CYAN_LIGHT, .13), .8))
            p.drawLine(QPointF(gx, Y(e)), QPointF(gx + gw, Y(e)))
            G.text(p, gx - 7, float(Y(e)), f"{e * 100:.0f}%", G.mono(10), S.MUTED, "r")
        for n in (0, 2, 4, 8, 16, 32, 64, 120):
            G.text(p, float(X(n)), gy + gh + 13, str(n), G.mono(10), S.MUTED, "c")
        nn = np.linspace(0, 120, 300)
        lx = r.x() + 16
        for L, c in zip(sorted(data, reverse=True), (S.CYAN, S.GREEN, S.RED) if len(data) == 3 else (S.CYAN, S.RED)):
            on = abs(L - L0) < .01
            c = S.ACCENT if on else c
            v = np.interp(np.log2(1 + nn), np.log2(1 + np.array(ns)), data[L])
            G.curve(p, X(nn), Y(v), c, 2.6 if on else 1.6)
            lx += G.text(p, lx, r.bottom() - 18, "▬ " + length(L, self.m["unit"], 1), G.ui(11, G.MED), c) + 14
            if on:
                e = float(np.interp(math.log2(1 + n0), np.log2(1 + np.array(ns)), data[L]))
                G.dot(p, QPointF(float(X(n0)), float(Y(e))), 6)
                G.tag(p, float(X(n0)), float(Y(e)) + 34, f"{n0} → {e * 100:.0f}%", area=QRectF(gx, gy, gw, gh))
        G.text(p, r.right() - 16, r.bottom() - 18, t("ant.radials_axis"), G.ui(11), S.MUTED, "r")

    def match(self, o):
        """Impedance at the coax side of the matching over the band."""
        d = o.d
        if o.swr is None:
            return None
        zc = complex(np.interp(d.f, o.f, o.z.real), np.interp(d.f, o.f, o.z.imag))
        return A.after_match(d.match, o.z, o.f, d.f, zc, d.ratio)

    def smith(self, p, r, o):
        G.panel(p, r.x(), r.y(), r.width(), r.height(), t("ant.smith"), f"{num(o.f0, 2)} – {num(o.f1, 2)} MHz")
        R = min(r.width() / 2 - 22, (r.height() - 86) / 2)
        cx, cy = r.center().x(), r.y() + 44 + R
        q = QPainterPath()
        q.addEllipse(QPointF(cx, cy), R, R)
        g = QRadialGradient(cx, cy, R)
        g.setColorAt(0, G.qc(S.GREEN, .16))
        g.setColorAt(.34, G.qc(S.CYAN, .09))
        g.setColorAt(1, G.qc(S.CYAN, .02))
        p.fillPath(q, QBrush(g))
        p.save()
        p.setClipPath(q, Qt.ClipOperation.IntersectClip)
        p.setBrush(G.NOBRUSH)
        for v in (.2, .5, 1, 2, 5):
            p.setPen(QPen(G.qc(S.CYAN_LIGHT, .34 if v == 1 else .16), .9))
            p.drawEllipse(QPointF(cx + v / (1 + v) * R, cy), R / (1 + v), R / (1 + v))
            p.setPen(QPen(G.qc(S.CYAN_LIGHT, .16), .9))
            for s in (-1, 1):
                p.drawEllipse(QPointF(cx + R, cy - s * R / v), R / v, R / v)
        p.drawLine(QPointF(cx - R, cy), QPointF(cx + R, cy))
        p.restore()
        p.setBrush(G.NOBRUSH)
        p.setPen(QPen(G.qc(S.CYAN_LIGHT, .5), 1.2))
        p.drawEllipse(QPointF(cx, cy), R, R)
        p.setPen(QPen(G.qc(S.AMBER, .8), 1.2, G.DASH))
        p.drawEllipse(QPointF(cx, cy), R / 3, R / 3)
        for v, n in ((.2, "10"), (.5, "25"), (1, "50"), (2, "100"), (5, "250")):
            G.text(p, cx + (v - 1) / (v + 1) * R + 3, cy + 8, n, G.mono(9), S.MUTED)
        z = self.match(o)
        if z is None:
            z = o.z
        k = (z / 50 - 1) / (z / 50 + 1)
        P = [QPointF(cx + v.real * R, cy - v.imag * R) for v in k]
        for i in range(len(P) - 1):
            s = A.swr(z[i])
            c = S.GREEN if s < 1.5 else S.AMBER if s < 2 else S.RED
            for ww, a in ((8, .18), (2.4, 1)):
                p.setPen(QPen(G.qc(c, a), ww))
                p.drawLine(P[i], P[i + 1])
        for v in (o.lo, o.d.f, o.hi):
            i = int(np.abs(o.f - v).argmin())
            left = P[i].x() > cx + .2 * R
            G.dot(p, P[i], 4, "#ffffff", "#0b1016")
            G.text(p, P[i].x() + (-8 if left else 8), P[i].y() + (-10 if v != o.lo else 10), num(v, 2), G.mono(10, G.BOLD), S.TEXT, "r" if left else "l")
        G.text(p, r.x() + 16, r.bottom() - 18, t("ant.smith_note"), G.ui(12), S.TEXT_2, fit=r.width() - 32)

    def swr(self, p, r, o):
        G.panel(p, r.x(), r.y(), r.width(), r.height(), t("ant.swr"), f"{self.m['band']} · {match_name(o.d)}")
        if o.swr is None:
            G.wrap(p, r.x() + 20, r.y() + 56, r.width() - 40, t("ant.swr_tuner"), G.ui(13))
            return
        x, y, w, h = r.x() + 42, r.y() + 42, r.width() - 60, r.height() - 92
        lim = 3.
        X = lambda f: x + (f - o.f0) / (o.f1 - o.f0) * w
        Y = lambda s: y + h - (np.minimum(s, lim) - 1) / (lim - 1) * h
        p.fillRect(QRectF(X(o.lo), y, X(o.hi) - X(o.lo), h), G.qc(S.GREEN, .07))
        for s in (1, 1.5, 2, 3):
            p.setPen(QPen(G.qc(S.AMBER if s == 2 else S.CYAN_LIGHT, .55 if s == 2 else .13), 1, G.DASH if s == 2 else Qt.PenStyle.SolidLine))
            p.drawLine(QPointF(x, Y(s)), QPointF(x + w, Y(s)))
            G.text(p, x - 7, float(Y(s)), num(s, 1 if s == 1.5 else 0), G.mono(10), S.AMBER if s == 2 else S.MUTED, "r")
        g = QLinearGradient(0, y, 0, y + h)
        for a, c in ((.1, S.RED), (.6, S.AMBER), (.8, S.GREEN)):
            g.setColorAt(a, G.qc(c))
        q = G.curve(p, X(o.f), Y(o.swr), S.AMBER, 2.4, .12, brush=QBrush(g))
        q.lineTo(x + w, y + h)
        q.lineTo(x, y + h)
        q.closeSubpath()
        p.setOpacity(.2)
        p.fillPath(q, QBrush(g))
        p.setOpacity(1)
        for f in np.linspace(o.f0, o.f1, 6):
            G.text(p, X(f), y + h + 12, num(f, 2), G.mono(10), S.MUTED, "c")
        i = int(np.abs(o.f - o.d.f).argmin())
        a = b = i
        if o.swr[i] < 2:
            while a > 0 and o.swr[a - 1] < 2:
                a -= 1
            while b < len(o.f) - 1 and o.swr[b + 1] < 2:
                b += 1
            open_ = a == 0 or b == len(o.f) - 1
            G.tag(p, X((o.f[a] + o.f[b]) / 2), float(Y(2)) - 14, ("> " if open_ else "") + t("ant.swr_width", k=f"{(o.f[b] - o.f[a]) * 1000:.0f}"), colour=S.AMBER, area=QRectF(x, y, w, h))
        G.dot(p, QPointF(X(o.d.f), float(Y(o.swr[i]))), 5, "#ffffff", "#0b1016")
        e = [float(np.interp(v, o.f, o.swr)) for v in (o.lo, o.hi)]
        G.text(p, r.x() + 16, r.bottom() - 17, t("ant.swr_edges", a=num(e[0]) if e[0] < 20 else "> 20", b=num(e[1]) if e[1] < 20 else "> 20", lo=num(o.lo, 3), hi=num(o.hi, 3)), G.ui(12), S.TEXT_2, fit=r.width() - 32)

    def imp(self, p, r, o):
        G.panel(p, r.x(), r.y(), r.width(), r.height(), t("ant.impedance"), t("ant.imp_sub"))
        x, y, w, h = r.x() + 50, r.y() + 42, r.width() - 66, r.height() - 92
        v = np.concatenate([o.z.real, o.z.imag])
        top = max(1., float(np.abs(v).max()) * 1.1)
        s = 10 ** math.floor(math.log10(top))
        s = next(q * s for q in (.2, .5, 1, 2, 5) if top / (q * s) <= 4)
        lo, hi = math.floor(min(v.min(), 0) / s) * s, math.ceil(max(v.max(), 0) / s) * s
        X = lambda f: x + (f - o.f0) / (o.f1 - o.f0) * w
        Y = lambda q: y + h - (q - lo) / (hi - lo) * h
        q = lo
        while q <= hi + 1e-6:
            p.setPen(QPen(G.qc(S.CYAN_LIGHT, .35 if abs(q) < 1e-6 else .13), 1))
            p.drawLine(QPointF(x, Y(q)), QPointF(x + w, Y(q)))
            G.text(p, x - 7, Y(q), num(q, 0), G.mono(10), S.MUTED, "r")
            q += s
        G.curve(p, X(o.f), Y(o.z.imag), S.CYAN, 2.2)
        G.curve(p, X(o.f), Y(o.z.real), S.ACCENT, 2.2)
        i = len(o.f) // 5
        G.text(p, X(o.f[i]), Y(o.z.real[i]) - 11, "R", G.mono(12, G.BOLD), S.ACCENT, "c")
        G.text(p, X(o.f[-i]), Y(o.z.imag[-i]) + 13, "X", G.mono(12, G.BOLD), S.CYAN, "c")
        for f in (o.lo, o.d.f, o.hi):
            G.text(p, X(f), y + h + 12, num(f, 2), G.mono(10), S.MUTED, "c")
        G.text(p, r.x() + 16, r.bottom() - 17, t("ant.imp_note", z=z_text(o.res.z), f=num(o.d.f, 3)), G.ui(12), S.TEXT_2, fit=r.width() - 32)

    def power(self, p, r, o):
        s = self.m.st
        G.panel(p, r.x(), r.y(), r.width(), r.height(), t("ant.power"), f"{far(s['run'], s['unit'])} {s['cable']}")
        c, m, tot, Pa = self.m.line(self.m.coax_swr())
        P = s["power"]
        if o.d.rx:
            G.text(p, r.x() + 16, r.y() + 74, num(m, 2) + " dB", G.mono(22, G.BOLD), S.ACCENT)
            G.wrap(p, r.x() + 16, r.y() + 98, r.width() - 32, t("ant.rx_loss"), G.ui(12))
            return
        x0, x1 = r.x() + 18, r.right() - 62
        H = min(66, r.height() * .28)
        y = r.y() + 46
        k = max(H * Pa / P, 3)
        g = QLinearGradient(x0, 0, x1, 0)
        g.setColorAt(0, G.qc(S.CYAN, .55))
        g.setColorAt(1, G.qc(S.ACCENT, .8))
        p.fillRect(QRectF(x0, y, x1 - x0, k), QBrush(g))
        q = QPainterPath(QPointF(x0, y + k))
        q.lineTo(x0 + 70, y + k)
        q.cubicTo(x0 + 120, y + k, x0 + 112, y + H + 16, x0 + 122, y + H + 26)
        q.lineTo(x0 + 122 - (H - k), y + H + 26)
        q.cubicTo(x0 + 104, y + H + 8, x0 + 104, y + H, x0 + 60, y + H)
        q.lineTo(x0, y + H)
        q.closeSubpath()
        p.fillPath(q, G.qc(S.RED, .75))
        a = QPainterPath(QPointF(x1, y - 9))
        a.lineTo(x1 + 30, y + k / 2)
        a.lineTo(x1, y + k + 9)
        a.closeSubpath()
        p.fillPath(a, G.qc(S.ACCENT, .9))
        G.text(p, x0 + 8, y + H / 2 - 8, f"{P:.0f} W", G.mono(14, G.BOLD))
        G.text(p, x0 + 8, y + H / 2 + 9, t("ant.tx"), G.ui(10), S.TEXT_2)
        if k > 24:
            G.text(p, x1 - 8, y + k / 2, f"{Pa:.0f} W", G.mono(14, G.BOLD), S.TEXT, "r")
        G.text(p, x0 + 132, y + H + 12, t("ant.heat", w=f"{P - Pa:.0f}"), G.mono(12, G.BOLD), S.RED, fit=r.width() - 160)
        G.text(p, x0 + 132, y + H + 28, t("ant.lineloss", db=num(tot, 2)), G.ui(11), S.MUTED, fit=r.width() - 160)
        e = Pa * 10 ** (o.res.gain / 10)
        yy = r.bottom() - 42
        n = G.text(p, r.x() + 16, yy, f"{num(e / 1000, 1)} kW" if e >= 1000 else f"{e:.0f} W", G.mono(20, G.BOLD), S.ACCENT)
        G.text(p, r.x() + 26 + n, yy + 2, t("ant.eirp"), G.ui(12), S.TEXT_2, fit=r.width() - n - 40)
        if c.name != "RG-58/U":
            b = P * 10 ** (-CB.total_loss(CB.pick("RG-58/U").loss100(s["f"]) * s["run"] / 100, self.m.coax_swr()) / 10)
            G.text(p, r.x() + 16, r.bottom() - 17, t("ant.rg58", w=f"{b:.0f}"), G.ui(11), S.MUTED, fit=r.width() - 32)

    def noise(self, p, r, o):
        """Receive antennas: man-made noise on the bands."""
        G.panel(p, r.x(), r.y(), r.width(), r.height(), t("ant.noise"), "ITU-R P.372")
        x, y, w, h = r.x() + 50, r.y() + 44, r.width() - 66, r.height() - 118
        f = np.geomspace(1.8, 60, 50)
        lo, hi = -130, -60
        X = lambda v: x + np.log(np.asarray(v) / 1.8) / math.log(60 / 1.8) * w
        Y = lambda v: y + h - (np.asarray(v) - lo) / (hi - lo) * h
        for v in range(lo, hi + 1, 10):
            p.setPen(QPen(G.qc(S.CYAN_LIGHT, .13), .8))
            p.drawLine(QPointF(x, float(Y(v))), QPointF(x + w, float(Y(v))))
            G.text(p, x - 7, float(Y(v)), num(v, 0), G.mono(10), S.MUTED, "r")
        for v in (1.8, 3.6, 7, 14, 28, 50):
            G.text(p, float(X(v)), y + h + 12, num(v, 1 if v < 5 else 0), G.mono(10), S.MUTED, "c")
        lx = r.x() + 16
        for k, c in (("city", S.RED), ("residential", S.AMBER), ("rural", S.GREEN)):
            v = np.array([A.noise_dbm(q, k) for q in f])
            G.curve(p, X(f), Y(v), c, 2)
            lx += G.text(p, lx, r.bottom() - 40, "▬ " + t(f"ant.noise.{k}"), G.ui(11, G.MED), c) + 12
        if 1.8 <= o.d.f <= 60:
            p.setPen(QPen(G.qc("#ffffff", .5), 1, G.DASH))
            p.drawLine(QPointF(float(X(o.d.f)), y), QPointF(float(X(o.d.f)), y + h))
        G.text(p, r.x() + 16, r.bottom() - 18, t("ant.noise_note"), G.ui(11), S.MUTED, fit=r.width() - 32)

    def listen(self, p, r, o):
        rr = G.panel(p, r.x(), r.y(), r.width(), r.height(), t("ant.listen"), kind_name(o.d.kind, self.m["elements"]))
        G.wrap(p, rr.x(), rr.y() + 6, rr.width(), t(f"ant.rx.{o.d.kind}"), G.ui(14), S.TEXT_2)


# ── cables ─────────────────────────────────────────────────────────────────────
class CableTable(Canvas):
    MIN = (10, 10)
    ROW = 27
    BANDS = (("80m", 3.65), ("40m", 7.1), ("20m", 14.2), ("10m", 28.4), ("6m", 50.1), ("2m", 145.), ("70cm", 435.))
    MARK = {"ok": ("✓", S.GREEN), "part": ("~", S.AMBER), "no": ("?", S.RED)}

    def __init__(self, model, parent=None):
        super().__init__(model, parent)
        self.setFixedHeight(30 + self.ROW * len(CB.CABLES) + 8)

    def paint(self, p, w, h):
        s = self.m.st
        k = 1 if s["unit"] == "m" else .3048
        xv = max(w * .325, 196.)
        xz, x0, xp = xv - 38, xv + 12, w * .84
        cw = (xp - x0) / len(self.BANDS)
        for a, b, c in ((t("ant.cable"), 14, "l"), ("Ω", xz, "r"), ("VF", xv, "r"), (t("ant.of", w=s["power"], m=far(s["run"], s["unit"])), w - 12, "r")):
            G.caps(p, b, 14, a, size=9, al=c, fit=w - 22 - xp if b == w - 12 else 0.)
        for i, (n, _f) in enumerate(self.BANDS):
            G.text(p, x0 + cw * (i + .5), 14, n, G.mono(10, G.BOLD), S.ACCENT if n == s["band"] else S.MUTED, "c")
        for i, c in enumerate(sorted(CB.CABLES, key=lambda q: q.loss100(s["f"]))):
            y = 30 + self.ROW * (i + .5)
            r = QRectF(2, y - 13, w - 4, 26)
            on = c.name == s["cable"]
            if on:
                G.box(p, r, 7, G.qc(S.ACCENT, .14), G.qc(S.ACCENT, .7))
            elif i % 2 == 0:
                G.box(p, r, 7, G.qc("#ffffff", .03))
            self.hot.append((r, c.name))
            G.text(p, 14, y, c.name, G.ui(12, G.DEMI if on else G.MED), S.ACCENT if on else S.TEXT, fit=xz - 62)
            m, mc = self.MARK[c.checked]
            G.text(p, xz - 34, y, m, G.ui(12, G.BOLD), mc, "c")
            G.text(p, xz, y, str(c.z0), G.mono(11), S.TEXT_2, "r")
            G.text(p, xv, y, num(c.vf, 2), G.mono(11), S.TEXT_2, "r")
            for j, (_n, f) in enumerate(self.BANDS):
                v = c.loss100(f)
                q = min(max(math.log10(max(v, .01) / .1) / math.log10(300), 0), 1)
                col = G.rgb("#3aaa78") * (1 - q) + G.rgb("#f0963c") * q if q < .7 else np.array((240, 150 - 260 * (q - .7), 60 + 60 * (q - .7)))
                X = x0 + cw * (j + .5)
                G.box(p, QRectF(X - cw / 2 + 2, y - 10, cw - 4, 20), 5, G.qc(col, .24))
                G.text(p, X, y, num(v * k, 1 if v * k >= .95 else 2), G.mono(11), G.qc(col * .4 + 150).name(), "c")
            P = s["power"] * 10 ** (-c.loss100(s["f"]) * s["run"] / 1000)
            q = P / s["power"]
            bw = max(20, w - 12 - xp - 62)
            G.box(p, QRectF(xp + 10, y - 2.5, bw, 5), 2.5, G.qc("#ffffff", .1))
            G.box(p, QRectF(xp + 10, y - 2.5, max(2, bw * q), 5), 2.5, G.qc(S.GREEN if q > .9 else S.AMBER if q > .78 else S.RED))
            G.text(p, w - 12, y, f"{P:.0f} W", G.mono(11, G.BOLD), S.TEXT, "r")

    def hit(self, what):
        self.m.set(cable=what)


class CableInfo(Canvas):
    MIN = (380, 560)

    def paint(self, p, w, h):
        s, u = self.m.st, self.m["unit"]
        c, m, tot, Pa = self.m.line(1.5)
        k = 1 if u == "m" else .3048
        h1 = 300
        G.panel(p, 0, 0, w, h1, t("ant.cable_sel"))
        mk, col = CableTable.MARK[c.checked]
        G.pill(p, w - 14, 21, f"{mk} {t('ant.chk.' + c.checked)}", col, "r")
        G.cutaway(p, QRectF(14, 40, w - 28, 134), c, {q: t(f"ant.layer.{q}") for q in ("jacket", "braid", "foil", "foam", "solid", "ptfe", "air", "core", "open")})
        values(p, QRectF(16, 186, w - 28, 50), [(t("ant.loss"), num(m, 2), "dB", S.TEXT), (t("ant.loss15"), num(tot, 2), "dB", S.TEXT),
                                               (t("ant.at_ant"), f"{Pa:.0f}", "W", S.ACCENT), (t("ant.vf"), num(c.vf, 2), "", S.TEXT)])
        G.text(p, 16, 256, t("ant.cable_line", m=far(s["run"], u), w=s["power"], f=num(s["f"], 3)), G.ui(11), S.MUTED, fit=w - 32)
        G.text(p, 16, 278, t("ant.cable_src", s=c.source) if c.source else t("ant.cable_nosrc"), G.ui(11), S.MUTED, fit=w - 32)
        y = h1 + 12
        G.panel(p, 0, y, w, h - y, t("ant.loss_f"), "dB / 100 m" if u == "m" else "dB / 100 ft")
        gx, gy, gw, gh = 48, y + 44, w - 150, h - y - 78
        f0, f1, v0, v1 = 1.8, 450., .1, 80.
        X = lambda f: gx + np.log(np.asarray(f, float) / f0) / math.log(f1 / f0) * gw
        Y = lambda v: gy + gh - np.log(np.maximum(v, v0) / v0) / math.log(v1 / v0) * gh
        for v in (.1, .3, 1, 3, 10, 30):
            p.setPen(QPen(G.qc(S.CYAN_LIGHT, .13), .8))
            p.drawLine(QPointF(gx, float(Y(v))), QPointF(gx + gw, float(Y(v))))
            G.text(p, gx - 7, float(Y(v)), num(v * k, 0 if v * k >= 3 else 1 if v * k >= .1 else 2), G.mono(10), S.MUTED, "r")
        for f in (1.8, 7, 28, 145, 432):
            G.text(p, float(X(f)), gy + gh + 13, num(f, 1 if f < 3 else 0), G.mono(10), S.MUTED, "c")
        fs = np.geomspace(f0, f1, 60)
        ends = []
        for n, cc in (("RG-174", S.RED), ("RG-58/U", S.AMBER), ("RG-213/U", "#c9a4ff"), ("LMR-400", S.GREEN), ("Ladder line 450 Ω", S.CYAN), (c.name, S.ACCENT)):
            if n == c.name and cc != S.ACCENT:
                continue
            v = np.array([CB.pick(n).loss100(q) for q in fs])
            G.curve(p, X(fs), Y(v), cc, 2.6 if n == c.name else 1.5, .2 if n == c.name else 0)
            ends.append([float(Y(v[-1])), n, cc])
        ends.sort()
        for a, b in zip(ends, ends[1:]):
            b[0] = max(b[0], a[0] + 14)
        for yy, n, cc in ends:
            G.text(p, gx + gw + 8, yy, n, G.ui(11, G.DEMI if n == c.name else G.MED), cc, fit=w - gx - gw - 18)
        G.dot(p, QPointF(float(X(s["f"])), float(Y(c.loss100(s["f"])))), 5)


# ── map ────────────────────────────────────────────────────────────────────────
_land = None


def land():
    """(grey picture, land mask) of the bundled world map."""
    global _land
    if _land is None:
        for n in ("worldmap_eq_hires.jpg", "worldmap_eq.jpg"):
            q = QImage(os.path.join(APP_DIR, n))
            if not q.isNull():
                break
        else:
            _land = (np.zeros((180, 360)), np.zeros((180, 360)))
            return _land
        q = q.convertToFormat(QImage.Format.Format_RGB888)
        a = np.frombuffer(q.constBits(), np.uint8, q.sizeInBytes()).reshape(q.height(), q.bytesPerLine())[:, :q.width() * 3].reshape(q.height(), q.width(), 3).astype(np.float32)
        L = np.clip((np.abs(a - np.array((10, 10, 48))).sum(2) - 40) / 40, 0, 1)
        L[:, :6], L[:, -6:], L[:3] = L[:, 6:7], L[:, -7:-6], 0
        _land = (a.mean(2) / 255, L)
    return _land


KM = 20015.
PLACES = [("New York", 40.7, -74), ("San Francisco", 37.8, -122.4), ("Buenos Aires", -34.6, -58.4), ("Tokyo", 35.7, 139.7), ("Sydney", -33.9, 151.2),
          ("Cape Town", -33.9, 18.4), ("New Delhi", 28.6, 77.2), ("Caracas", 10.5, -66.9), ("Honolulu", 21.3, -157.9), ("Auckland", -36.9, 174.8), ("Nairobi", -1.3, 36.8), ("London", 51.5, -.1)]


def where(la0, lo0, la, lo):
    a, b, d = math.radians(la0), math.radians(la), math.radians(lo - lo0)
    c = math.acos(max(-1, min(1, math.sin(a) * math.sin(b) + math.cos(a) * math.cos(b) * math.cos(d))))
    return c * 6371, math.degrees(math.atan2(math.sin(d) * math.cos(b), math.cos(a) * math.sin(b) - math.sin(a) * math.cos(b) * math.cos(d))) % 360


class MapView(Canvas):
    """The world around the QTH, with the radiation of the antenna on it. Drag the arrow to turn the antenna."""
    MIN = (860, 560)

    def __init__(self, model, qth, parent=None):
        super().__init__(model, parent)
        self.qth = qth                                     # () -> (lat, lon)
        self._base = self._base_key = self._im = self._im_key = None
        self._c = (0, 0, 1)
        self._turn = False

    def _picture(self, o, n):
        q = tuple(round(v, 1) for v in self.qth())
        if self._base_key != (q, n):
            tex, L = land()
            h, w = L.shape
            y, x = np.mgrid[0:n, 0:n].astype(np.float32)
            x, y = (x + .5) / n * 2 - 1, 1 - (y + .5) / n * 2
            r = np.hypot(x, y)
            c, az, a0 = r * np.pi, np.arctan2(x, y), math.radians(q[0])
            la = np.arcsin(np.clip(np.cos(c) * math.sin(a0) + np.sin(c) * math.cos(a0) * np.cos(az), -1, 1))
            lo = math.radians(q[1]) + np.arctan2(np.sin(az) * np.sin(c) * math.cos(a0), np.cos(c) - math.sin(a0) * np.sin(la))
            X = ((np.degrees(lo) + 180) / 360 * w).astype(int) % w
            Y = np.clip((90 - np.degrees(la)) / 180 * h, 0, h - 1).astype(int)
            M = L[Y, X][..., None]
            col = np.array((22, 50, 84)) * (1 - M) + np.array((52, 112, 142)) * M * (.82 + .4 * tex[Y, X][..., None])
            gy, gx = np.gradient(L[Y, X])
            e = np.clip(np.hypot(gx, gy) * 1.5, 0, 1)[..., None]
            col = col * (1 - e * .7) + np.array((150, 214, 232)) * e * .7
            self._base = (col, r, np.degrees(az), np.clip((1 - r) * n / 2, 0, 1))
            self._base_key = (q, n)
        key = (id(o), self.m["heading"], self._base_key)
        if self._im_key != key:
            col, r, az, al = self._base
            g = np.interp((az - self.m["heading"] + o.res.az) % 360, np.arange(361), o.res.azimuth()) - o.res.gain
            v = np.clip(1 + g / 22, 0, 1)
            k = (v ** 1.7 * np.clip(1.08 - r * .55, 0, 1) * np.clip(r / .05, 0, 1) * .62)[..., None]
            c = col * (.62 + .1 * v[..., None]) * (1 - k) + G.heat(v ** 1.25) * k
            self._im = G.numpy_image(np.concatenate([c, al[..., None] * 255], 2))
            self._im_key = key
        return self._im

    def paint(self, p, w, h):
        o = self.m.out
        if o is None:
            return self.waiting(p, w, h)
        res, H, u = o.res, self.m["heading"], self.m["unit"]
        side = 330
        W = w - side - 12
        G.panel(p, 0, 0, W, h, t("ant.map"), t("ant.map_sub"))
        R = min(W / 2 - 50, (h - 138) / 2)
        cx, cy = W / 2, 74 + R + (h - 138 - 2 * R) / 2
        self._c = (cx, cy, R)
        G.glow(p, QPointF(cx, cy), R + 40, S.CYAN, .10)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(QRectF(cx - R, cy - R, 2 * R, 2 * R), self._picture(o, 360 if self._turn else 720))
        p.setBrush(G.NOBRUSH)
        p.setPen(QPen(G.qc(S.CYAN_LIGHT, .55), 1.4))
        p.drawEllipse(QPointF(cx, cy), R, R)
        for km in (5000, 10000, 15000):
            r = R * km / KM
            p.setPen(QPen(G.qc("#ffffff", .2), 1, G.DASH))
            p.setBrush(G.NOBRUSH)
            p.drawEllipse(QPointF(cx, cy), r, r)
            G.text(p, cx + r * .643 + 4, cy + r * .766 + 4, f"{km} km" if u == "m" else f"{km / 1.609:.0f} mi", G.mono(9), "#dbe9f2")
        for a in range(0, 360, 10):
            k = a % 30 == 0
            q = math.radians(a)
            v = (math.sin(q), -math.cos(q))
            p.setPen(QPen(G.qc(S.CYAN_LIGHT, .6 if k else .3), 1))
            p.drawLine(QPointF(cx + v[0] * (R + 4), cy + v[1] * (R + 4)), QPointF(cx + v[0] * (R + (14 if k else 9)), cy + v[1] * (R + (14 if k else 9))))
            if k:
                G.text(p, cx + v[0] * (R + 27), cy + v[1] * (R + 24), t("ant.compass").split()[a // 90] if a % 90 == 0 else str(a), G.mono(12 if a % 90 == 0 else 10, G.BOLD if a % 90 == 0 else G.NORMAL), S.TEXT if a % 90 == 0 else S.MUTED, "c")
        db = res.azimuth()
        G.trace(p, cx, cy, R, db, res.gain, turn=H - res.az, fill=False)
        rows = []
        for n, la, lo in PLACES:
            km, az = where(*self.qth(), la, lo)
            if km < 700:
                continue
            g = float(np.interp((az - H + res.az) % 360, np.arange(361), db)) - res.gain
            rows.append((n, km, az, g))
            q = math.radians(az)
            Q = QPointF(cx + math.sin(q) * km / KM * R, cy - math.cos(q) * km / KM * R)
            G.dot(p, Q, 4.4, G.qc(G.heat(np.clip(1 + g / 22, 0, 1) ** 1.25)).name(), "#0b1016")
            f = G.ui(11, G.DEMI)
            m = QFontMetricsF(f).horizontalAdvance(n)
            X = Q.x() - m - 12 if Q.x() + m + 14 > cx + R else Q.x() + 8
            G.box(p, QRectF(X - 3, Q.y() - 9, m + 8, 18), 5, G.qc(S.BG, .55))
            G.text(p, X + 1, Q.y(), n, f)
        G.dot(p, QPointF(cx, cy), 4.5, "#ffffff")
        q = math.radians(H)
        E = QPointF(cx + math.sin(q) * (R + 4), cy - math.cos(q) * (R + 4))
        p.setPen(QPen(G.qc(S.ACCENT), 1.6))
        p.drawLine(QPointF(cx, cy), E)
        G.dot(p, E, 10)
        G.tag(p, E.x() + (-46 if E.x() > cx else 46), E.y() + (-28 if E.y() < cy else 28), f"{H}°", colour=S.ACCENT)
        self.hot.append((QRectF(cx - R - 20, cy - R - 20, 2 * R + 40, 2 * R + 40), "turn"))
        G.text(p, 16, h - 18, t("ant.map_hint"), G.ui(11), S.MUTED, fit=W - 32)
        x = W + 12
        G.panel(p, x, 0, side, h, t("ant.places"), t("ant.places_sub"))
        k = min(38., (h - 110) / max(len(rows), 1))
        for i, (n, km, az, g) in enumerate(sorted(rows, key=lambda q: -q[3])):
            Y = 60 + (i + .5) * k
            r = QRectF(x + 10, Y - k / 2, side - 20, k)
            if i % 2 == 0:
                G.box(p, r, 8, G.qc("#ffffff", .035))
            self.hot.append((r, int(round(az)) % 360))
            G.text(p, x + 18, Y, n, G.ui(13, G.MED), fit=104)
            G.text(p, x + 166, Y, f"{az:.0f}°", G.mono(12), S.TEXT_2, "r")
            G.text(p, x + 226, Y, f"{num(km / (1000 if u == 'm' else 1609), 1)}k", G.mono(12), S.TEXT_2, "r")
            G.box(p, QRectF(x + 238, Y - 3, 34, 6), 3, G.qc("#ffffff", .1))
            G.box(p, QRectF(x + 238, Y - 3, max(3, 34 * min(max(1 + g / 22, 0), 1)), 6), 3, G.qc(G.heat(np.clip(1 + g / 22, 0, 1) ** 1.25)))
            G.text(p, x + side - 16, Y, num(g, 0) if g < -.5 else "0", G.mono(11, G.BOLD), S.TEXT, "r")
        for q, s, al in ((166, "ant.col.az", "r"), (226, "km" if u == "m" else "mi", "r"), (side - 16, "dB", "r")):
            G.caps(p, x + q, 48, t(s) if s.startswith("ant.") else s, size=9, al=al)
        G.wrap(p, x + 18, h - 40, side - 36, t("ant.places_note"), G.ui(11), S.MUTED)

    def hit(self, what):
        if isinstance(what, int):
            self.m.set(heading=what)

    def _aim(self, ev):
        q = ev.position() / self.scale()
        cx, cy, _R = self._c
        self.m.set(heading=int(round(math.degrees(math.atan2(q.x() - cx, cy - q.y())))) % 360)

    def mousePressEvent(self, ev):
        if self.at(ev) == "turn" and ev.button() == Qt.MouseButton.LeftButton:
            self._turn = True
            self._aim(ev)
        else:
            super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        if self._turn:
            self._aim(ev)
        else:
            super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, _ev):
        if self._turn:
            self._turn = False
            self.update()


# ── connecting: balun, unun and choke ──────────────────────────────────────────
def match_name(d) -> str:
    return t(f"ant.m.{d.match}", n=d.transformer)


def choke(d):
    """(needed: "yes" | "in" | "advised", text, place)"""
    w = D.MATCH[d.match][1]
    return ({"in": "in", "house": "advised"}.get(w, "yes"), t(f"ant.c.{w}"))


class ConnectView(Canvas):
    MIN = (1010, 570)

    def __init__(self, model, parent=None):
        super().__init__(model, parent)
        model.picks_changed.connect(lambda _k: self.update())

    def showEvent(self, ev):
        super().showEvent(ev)
        self.m.load_picks()

    def place(self, d):
        cp = next((q.m for q in d.parts if q.role == "counterpoise"), .05 * A.C / d.f)
        return t(f"ant.p.{d.match}", cp=length(cp, self.m["unit"], 1))

    def paint(self, p, w, h):
        o = self.m.out
        if o is None:
            return self.waiting(p, w, h)
        W = w * .56
        G.panel(p, 0, 0, W, h, t("ant.connect"), t("ant.connect_sub", b=self.m["band"]))
        xs = [16, W * .335, W * .355, W * .575, W * .60]
        for x, s, al in ((xs[0], "ant.antenna", "l"), (xs[1], "Ω", "r"), (xs[2], "ant.balun", "l"), (xs[4], "ant.choke", "l")):
            G.caps(p, x, 48, t(s) if s.startswith("ant.") else s, size=9, al=al)
        kinds = [k.key for k in D.KINDS]
        k = min(34., (h - 92) / len(kinds))
        for i, key in enumerate(kinds):
            Y = 62 + (i + .5) * k
            r = QRectF(8, Y - k / 2 + 1, W - 16, k - 2)
            on = key == self.m["kind"]
            res = o.res if on else self.m.picks.get(key)
            if on:
                G.box(p, r, 7, G.qc(S.ACCENT, .14), G.qc(S.ACCENT, .7))
            elif i % 2 == 0:
                G.box(p, r, 7, G.qc("#ffffff", .03))
            self.hot.append((r, key))
            G.text(p, xs[0], Y, kind_name(key, self.m["elements"]), G.ui(12, G.DEMI if on else G.MED), S.ACCENT if on else S.TEXT, fit=xs[1] - xs[0] - 62)
            d = res.d if res else D.make(key, self._f(key), D.default_height(key, self._f(key)))
            G.text(p, xs[1], Y, z_text(res.z) if res else "–", G.mono(11), S.TEXT_2, "r")
            none = d.match in ("direct", "none")
            G.text(p, xs[2], Y, match_name(d), G.ui(12, G.DEMI), S.GREEN if none else S.CYAN, fit=xs[3] - xs[2])
            need, s = choke(d)
            p.setPen(G.NOPEN)
            p.setBrush(G.qc({"in": S.GREEN, "advised": S.AMBER, "yes": G.COPPER}[need]))
            p.drawEllipse(QPointF(xs[4] + 3, Y), 3.2, 3.2)
            G.text(p, xs[4] + 13, Y, self.place(d) if need != "in" else s, G.ui(11), S.TEXT_2, fit=W - xs[4] - 30)
        G.text(p, 16, h - 16, t("ant.connect_note"), G.ui(11), S.MUTED, fit=W - 32)
        x = W + 12
        self.picture(p, x, w - x, h, o)

    def _f(self, key):
        b = self.m["band"] if self.m["band"] in (D.BY_KEY[key].bands or D.BANDS) else D.BY_KEY[key].bands[0]
        return sum(D.BANDS[b]) / 2

    def picture(self, p, x, w, h, o):
        d, u = o.d, self.m["unit"]
        h1 = h - 196
        G.panel(p, x, 0, w, h1, kind_name(d.kind, self.m["elements"]), t("ant.what_where"))
        r = QRectF(x + 12, 40, w - 24, h1 - 52)
        p.save()
        G.clip(p, r, 12)
        g = QLinearGradient(0, r.top(), 0, r.bottom())
        for s, c in ((0, "#0a1626"), (.7, "#15324d"), (.85, "#1d4560"), (.855, "#0e2130"), (1, "#08121b")):
            g.setColorAt(s, G.qc(c))
        p.fillRect(r, g)
        need, ctext = choke(d)
        wire, coax = "#d98a4c", "#2a3036"
        ux, uy = r.left() + r.width() * .36, r.top() + 44
        ub = QRectF(ux - 56, uy, 112, 104)
        two = d.kind in ("dipole", "inverted_v", "ocf", "edz", "yagi", "moxon", "loop", "delta", "quad")
        up = d.kind in ("vertical", "vertical58", "vertical12", "vertical1", "jpole", "miniwhip", "discone")
        if two:
            G.cord(p, [(ub.left(), uy + 36), (r.left() - 10, uy + (56 if d.kind == "inverted_v" else 20))], 4, wire)
            G.cord(p, [(ub.right(), uy + 36), (r.right() + 10, uy + (76 if d.kind == "inverted_v" else 20))], 4, wire)
        elif up:
            G.cord(p, [(ux, uy), (ux, r.top() - 10)], 6, wire)
        else:
            G.cord(p, [(ub.right(), uy + 36), (ux + 180, uy + 26), (r.right() + 10, uy + 8)], 4, wire)
        sep = need == "yes" and D.MATCH[d.match][1] == "after"
        cy = min(r.bottom() - 116, ub.bottom() + (92 if sep else 34))
        cb = QRectF(ux - 20, cy, 124, 100)
        single = need == "in" or d.match in ("active",)
        if single:
            G.cord(p, [(ux, ub.bottom()), (ux, r.bottom() - 40), (ux + 20, r.bottom() - 22), (ux + 70, r.bottom() - 22), (r.right() + 10, r.bottom() - 26)], 8, coax)
        else:
            if D.MATCH[d.match][1] in ("house", "tuner"):
                cb.moveLeft(r.right() - 150)
                G.cord(p, [(ux, ub.bottom()), (ux, cy + 20), (ux + 14, cy + 54), (ux + 50, cy + 60), (cb.left(), cy + 60)], 8 if d.match != "openline" else 3, coax if d.match != "openline" else wire)
                if d.match == "openline":
                    G.cord(p, [(ux + 9, ub.bottom()), (ux + 9, cy + 14), (ux + 22, cy + 42), (ux + 52, cy + 48), (cb.left(), cy + 48)], 3, wire)
            else:
                G.cord(p, [(ux, ub.bottom()), (ux, cy)], 8, coax)
            G.cord(p, [(cb.right(), cy + 60), (cb.right() + 40, cy + 66), (r.right() + 10, cy + 62)], 8, coax)
        cps = [q for q in d.parts if q.role in ("counterpoise", "radial")]
        if cps:
            q = cps[0]
            for i in range(1 if q.n == 1 else 4):
                e = (r.left() + 14 + i * 16, ub.bottom() + 26 + i * 14)
                G.cord(p, [(ub.left() + 16, ub.bottom() - 4), (ub.left() - 18, ub.bottom() + 12 + 5 * i), e], 3, "#e0a060")
            G.tag(p, r.left() + 10, ub.bottom() + (60 if q.n == 1 else 96), f"{q.n} × {length(q.m, u, 1)}", t(f"ant.part.{q.key}"), G.COPPER, "l", area=r.adjusted(6, 6, -6, -6))
        G.glow(p, QPointF(ux, uy + 30), 60, S.ACCENT, .12)
        G.housing(p, ub.x(), ub.y(), ub.width(), ub.height())
        k = D.MATCH[d.match][0]
        red = (268, 372, 2, 5, "#c0392b")
        if d.match in ("direct", "none", "tap"):
            G.toroid(p, ux, uy + 46, 13, 8, ())
            G.box(p, QRectF(ux - 26, uy + 40, 52, 12), 5, G.qc("#c7ced4"), None)
        elif d.match == "coil":
            for i in range(7):
                G.cord(p, [(ux - 24, uy + 22 + i * 7), (ux + 24, uy + 26 + i * 7)], 4, wire)
        elif d.match == "qwave75":
            for i in range(3):
                p.setPen(QPen(G.qc("#4a545d"), 6))
                p.setBrush(G.NOBRUSH)
                p.drawEllipse(QPointF(ux, uy + 46), 32 - i * 8, 24 - i * 6)
                p.setPen(QPen(G.qc("#8b98a4", .6), 1.4))
                p.drawEllipse(QPointF(ux, uy + 45), 32 - i * 8, 24 - i * 6)
        elif d.match == "openline":
            for i in range(5):
                G.box(p, QRectF(ux - 20, uy + 18 + i * 13, 40, 5), 2, G.qc("#dfe5ea"), None)
        elif d.match == "active":
            G.box(p, QRectF(ux - 26, uy + 30, 52, 34), 4, G.qc("#1d5f46"), G.qc("#6fe3a1", .6))
            G.box(p, QRectF(ux - 10, uy + 40, 20, 14), 2, G.qc("#14181c"), None)
        else:
            turns = 14 if k >= 49 else 9 if k >= 9 else 6
            G.toroid(p, ux, uy + 48, 32, 17, ((25, 250, turns, 3.2 if turns > 10 else 4.4, wire), red) if k and k != 1 else ((20, 160, 6, 6, "#30373e"), (200, 340, 6, 6, "#30373e")))
        lab = match_name(d)
        G.text(p, ux, ub.bottom() - 13, lab, G.ui(9, G.BOLD), "#dfe6eb", "c", fit=98)
        if not single:
            G.housing(p, cb.x(), cb.y(), cb.width(), cb.height())
            G.toroid(p, cb.center().x(), cb.y() + 44, 30, 16, ((20, 160, 6, 6, "#30373e"), (200, 340, 6, 6, "#30373e")))
            G.text(p, cb.center().x(), cb.bottom() - 13, "1:1 CHOKE", G.ui(9, G.BOLD), "#dfe6eb", "c")
        if sep:
            X = ux + 30
            p.setPen(QPen(G.qc(S.CYAN, .85), 1.1))
            p.drawLine(QPointF(X, ub.bottom() + 4), QPointF(X, cy - 4))
            G.tag(p, X + 8, (ub.bottom() + cy) / 2, length(d.radials[1], u, 1), "coax", S.CYAN, "l")
        if abs(o.res.z) > 600 and not d.rx:
            V = A.peak_volts(self.m["power"], abs(o.res.z) ** 2 / max(o.res.z.real, 1))
            G.volt(p, ub.right() + 22, uy + 72, 11)
            G.text(p, ub.right() + 40, uy + 66, t("ant.hv"), G.ui(11, G.DEMI), G.VOLT, fit=r.right() - ub.right() - 46)
            G.text(p, ub.right() + 40, uy + 83, t("ant.vpeak", v=f"{V:.0f}", w=self.m["power"]), G.mono(11, G.BOLD), S.TEXT, fit=r.right() - ub.right() - 46)
        G.text(p, r.right() - 12, r.bottom() - 14, t("ant.to_shack"), G.ui(11), S.TEXT_2, "r")
        p.restore()
        G.box(p, r, 12, None, G.qc("#ffffff", .1))
        y, c = h1 + 12, (w - 12) / 2
        k = d.transformer
        rows = {True: [("ant.r.core", "FT240-43"), ("ant.r.turns", f"2 : {round(2 * math.sqrt(k))}"), ("ant.r.cap", "± 100 pF, 3 kV"), ("ant.r.power", "± 100 W SSB")]}.get(d.match in ("unun49", "unun64"))
        if rows is None and k == 9:
            rows = [("ant.r.core", "FT140-43" if d.match == "trafo9" else "T130-2 / FT140-43"), ("ant.r.turns", "2 : 6" if d.match == "trafo9" else "3 × 9 trifilar"), ("ant.r.power", t("ant.r.rx"))]
        if rows is None and d.match == "qwave75":
            vf = CB.pick("RG-59").vf
            rows = [("ant.r.cable", "RG-59 / RG-11, 75 Ω"), ("ant.r.length", length(A.C / d.f / 4 * vf, u)), ("ant.vf", num(vf, 2)), ("ant.r.makes", f"{t_ohm(o)} → {num(75 ** 2 / max(o.res.z.real, 1), 0)} Ω")]
        if rows is None:
            rows = [("ant.balun", match_name(d)), ("ant.imp", f"{z_text(o.res.z)} Ω")] + ([("ant.r.ratio", f"{k}:1")] if k > 1 else [])
        self.recipe(p, x, y, c, h - y, match_name(d), rows, t("ant.recipe_note"))
        self.recipe(p, x + c + 12, y, c, h - y, "1:1 choke", [("ant.r.core", "FT240-31" if d.f < 12 else "FT240-43"), ("ant.r.turns", "± 12, coax" if d.f < 40 else "± 4, coax"), ("ant.r.cable", "RG-316 / RG-142"), ("ant.r.resist", "≥ 1000 Ω")],
                    t("ant.choke_note") if need != "in" else ctext)

    def recipe(self, p, x, y, w, h, title, rows, note):
        G.panel(p, x, y, w, h, title)
        for i, (a, b) in enumerate(rows):
            Y = y + 48 + i * 24
            n = G.text(p, x + w - 14, Y, b, G.mono(11, G.BOLD), S.TEXT, "r", fit=w * .62)
            G.text(p, x + 16, Y, t(a), G.ui(12), S.TEXT_2, fit=w - n - 40)
        G.wrap(p, x + 16, y + h - 42, w - 30, note, G.ui(11), S.MUTED)

    def hit(self, what):
        self.m.set(kind=what)


def t_ohm(o):
    return f"{o.res.z.real:.0f} Ω"


# ── safety ─────────────────────────────────────────────────────────────────────
class SafetyView(Canvas):
    MIN = (980, 570)

    def numbers(self, o):
        """Mean watts at the antenna, distances for the careful and the official limit, room above a person's head."""
        s = self.m.st
        *_x, Pa = self.m.line(self.m.coax_swr())
        P = Pa * A.DUTY[s["duty"]]
        e = A.e_limit(o.d.f)
        lim = min(A.CAREFUL, e)
        low = min(q[2] for w in o.d.wires for q in w.pts)
        return P, float(A.safe_distance(P, o.res.gain, lim)), float(A.safe_distance(P, o.res.gain, e)), max(low - 1.8, 0.), lim, e

    def paint(self, p, w, h):
        o = self.m.out
        if o is None:
            return self.waiting(p, w, h)
        if o.d.rx:
            G.panel(p, 0, 0, w, h, t("ant.safety"))
            G.text(p, w / 2, h / 2 - 12, t("ant.safe_rx"), G.disp(20), S.GREEN, "c")
            G.text(p, w / 2, h / 2 + 18, t("ant.safe_rx2"), G.ui(14), S.TEXT_2, "c")
            return
        W = w - 372
        P, far1, far2, room, lim, e = self.numbers(o)
        self.side(p, W, h, o, P, far1, room, lim)
        self.right(p, W + 12, 360, h, o, P, far1, far2, room, lim, e)

    def side(self, p, W, h, o, P, dist, room, lim):
        d, res, u = o.d, o.res, self.m["unit"]
        r = QRectF(.5, .5, W - 1, h - 1)
        p.save()
        G.clip(p, r)
        gy = h - 92
        day = self.m["sky"] == "day"
        G.light(day)
        g = QLinearGradient(0, 0, 0, gy)
        for s, c in ((0, "#1f5f99"), (.6, "#5b9fd2"), (1, "#bcdaea")) if day else ((0, "#07101c"), (.6, "#10283f"), (1, "#1f4a66")):
            g.setColorAt(s, G.qc(c))
        p.fillRect(r, g)
        zc = float(np.mean([q[2] for w in d.wires if w.role == "radiator" for q in w.pts]))
        top = max(q[2] for w in d.wires for q in w.pts)
        horizontal = d.kind not in ("vertical", "vertical58", "vertical12", "vertical1", "jpole", "delta", "quad", "inverted_v")
        span = max(dist * 2.35, 26, d.size()[1] * 1.6 if horizontal else d.size()[0] * 1.3)
        K = min((W - 40) / span, (gy - 60) / max(top + 1.5, zc + dist * .55, 9))
        ox = W * .40
        X, Z = (lambda m: ox + m * K), (lambda m: gy - m * K)
        g = QLinearGradient(0, gy, 0, h)
        g.setColorAt(0, G.qc("#4d8045" if day else "#17342f"))
        g.setColorAt(1, G.qc("#1d3a1c" if day else "#0a1518"))
        p.fillRect(QRectF(0, gy, W, h - gy), g)
        hx = max(dist * 1.12 + 1.5, 9)
        house(p, Flat(X, Z, K, hx + 3.7), hx + 3.7, 0)
        O = QPointF(X(0), Z(zc))
        dd = A.safe_distance(P, res.elevation(), lim) * K
        a = np.radians(np.arange(181))
        up = [QPointF(O.x() + math.cos(q) * v, O.y() - math.sin(q) * v) for q, v in zip(a, dd)]
        g = QRadialGradient(O, max(dist * K, 1))
        g.setColorAt(0, G.qc("#ff6b6b", .55))
        g.setColorAt(.6, G.qc("#ff9a4a", .3))
        g.setColorAt(1, G.qc(G.VOLT, .12))
        p.setBrush(QBrush(g))
        p.setPen(QPen(G.qc("#ff8a5a", .95), 1.8))
        p.drawPolygon(QPolygonF(up + [QPointF(q.x(), 2 * O.y() - q.y()) for q in reversed(up)]))
        p.setBrush(G.NOBRUSH)
        p.setPen(QPen(G.qc(G.VOLT, .75), 1.4, G.DASH))
        p.drawEllipse(O, dist * K, dist * K)

        def person(m):
            x = X(m)
            p.setPen(G.NOPEN)
            p.setBrush(G.qc("#1f2d39" if day else "#d6e2ec"))
            p.drawEllipse(QPointF(x, Z(1.62)), .15 * K, .16 * K)
            p.drawRoundedRect(QRectF(x - .2 * K, Z(1.42), .4 * K, .72 * K), 3, 3)
            for s in (-.17, .03):
                p.drawRoundedRect(QRectF(x + s * K, Z(.75), .14 * K, .75 * K), 2, 2)
        person(max(4., .25 * dist))
        person(max(dist * 1.05, 6.5))
        base = 0 if d.h < .3 else min(d.h, zc if d.kind not in ("jpole",) else d.h)
        if d.h >= .3 and d.kind != "loop":
            for ww, c, off in ((6, "#5d6a75", 0), (2, "#cfd9e1", -1)):
                p.setPen(QPen(G.qc(c), ww))
                mx = X(d.masts[0][1] if d.boom and d.masts else 0) + off
                p.drawLine(QPointF(mx, gy), QPointF(mx, Z(d.h if d.kind != "delta" else top)))
        del base
        for wr in d.wires:                                              # beams from the side, wires from the front
            c = {"reflector": S.CYAN, "director": S.GREEN, "radial": G.COPPER}.get(wr.role, S.ACCENT)
            i = 1 if d.boom else 0
            Q = [QPointF(X(q[i]), Z(q[2])) for q in wr.pts]
            if d.boom and d.kind != "quad":
                G.dot(p, Q[0], 4.5, c, "#0b1016")
            else:
                for m, n in zip(Q, Q[1:] + ([Q[0]] if wr.closed else [])):
                    p.setPen(QPen(G.qc(c), 2.6))
                    p.drawLine(m, n)
        if d.boom:
            p.setPen(QPen(G.qc("#aab6c0"), 3))
            p.drawLine(QPointF(X(d.boom[0][1]), Z(d.h)), QPointF(X(d.boom[1][1]), Z(d.h)))
        step = next((s for s in (1, 2, 5, 10, 20, 50, 100) if s * K > 46), 200)
        m = 0
        while X(m) < W - 20:
            p.setPen(QPen(G.qc(S.CYAN_LIGHT, .25), 1))
            p.drawLine(QPointF(X(m), gy), QPointF(X(m), gy + 7))
            G.text(p, X(m), gy + 18, far(m, u), G.mono(10), "#ffffff" if day else S.MUTED, "c")
            m += step
        area = QRectF(14, 46, W - 28, gy - 56)
        q = math.radians(min(res.el, 60))
        E = O + QPointF(math.cos(q) * dist * K, -math.sin(q) * dist * K)
        p.setPen(QPen(G.qc(G.VOLT), 1.4))
        p.drawLine(O, E)
        G.tag(p, E.x() + 20, E.y() - 30, far(math.ceil(dist * 10) / 10, u), t("ant.safe_d"), G.VOLT, "l", area=area)
        if room > .3:
            G.tag(p, X(max(4., .25 * dist)) + 40, Z(1.8) - 34, far(room, u), t("ant.above"), S.GREEN if room > dist else S.AMBER, lead=QPointF(X(max(4., .25 * dist)), Z(1.9)), area=area)
        G.volt(p, X(0) - 30, Z(top) - 20 if Z(top) > 70 else 70, 11)
        G.text(p, X(0) - 46, (Z(top) - 20 if Z(top) > 70 else 70), t("ant.hv_ends"), G.ui(11, G.DEMI), "#2b1c00" if day else G.VOLT, "r", fit=X(0) - 60)
        p.restore()
        G.box(p, r, S.RADIUS, None, S.GLASS_STROKE)
        G.caps(p, 16, 21, t("ant.safety"), "#ffffff" if day else S.MUTED)
        sky_switch(self, p, W - 190, 9)
        G.wrap(p, 16, h - 52, W - 32, t("ant.safe_legend"), G.ui(11), S.TEXT_2)

    def right(self, p, x, w, h, o, P, far1, far2, room, lim, e):
        s, u = self.m.st, self.m["unit"]
        r = G.panel(p, x, 0, w, 98, t("ant.result"))
        ok = room > far1
        G.pill(p, x + w - 14, 21, t("ant.safe_ok") if ok else t("ant.safe_no"), S.GREEN if ok else S.AMBER, "r")
        k = 1 if u == "m" else 1 / .3048
        uu = "m" if u == "m" else "ft"
        values(p, r, [(t("ant.careful"), num(math.ceil(far1 * k * 10) / 10), uu, G.VOLT), (t("ant.official"), num(math.ceil(far2 * k * 10) / 10), uu, S.TEXT), (t("ant.above"), num(room * k), uu, S.GREEN if ok else S.AMBER)])
        y, h2 = 110, 116
        G.panel(p, x, y, w, h2, t("ant.formula"))
        G.text(p, x + 18, y + 62, "d =", G.mono(15, G.BOLD))
        G.text(p, x + 108, y + 52, "√(30 · P · G)", G.mono(13, G.BOLD), S.ACCENT, "c")
        p.setPen(QPen(G.qc(S.TEXT), 1.2))
        p.drawLine(QPointF(x + 54, y + 63), QPointF(x + 162, y + 63))
        G.text(p, x + 108, y + 76, "E", G.mono(13, G.BOLD), S.ACCENT, "c")
        for i, q in enumerate((f"P = {P:.0f} W ({t('ant.duty.' + s['duty'])})", f"G = {num(10 ** (o.res.gain / 10), 1)} ({num(o.res.gain)} dBi)", f"E = {num(lim, 0)} V/m")):
            G.text(p, x + 184, y + 46 + i * 18, q, G.mono(11), S.TEXT_2, fit=w - 198)
        G.text(p, x + 18, y + h2 - 14, t("ant.formula_note", e=num(e, 0), b=s["band"]), G.ui(11), S.MUTED, fit=w - 34)
        y += h2 + 12
        h3 = h - y - 188
        G.panel(p, x, y, w, h3, t("ant.dist_power"))
        gx, gy, gw, gh = x + 46, y + 40, w - 64, h3 - 84
        top = max(200, s["power"] * 1.5)
        q = np.linspace(0, top, 80)
        f = far1 / math.sqrt(max(P, 1e-6)) * math.sqrt(P / A.DUTY[s["duty"]] / s["power"])           # metres for 1 W mean out of the radio
        hi = f * math.sqrt(top) * 1.08
        X, Y = (lambda v: gx + np.asarray(v) / top * gw), (lambda v: gy + gh - np.asarray(v) / hi * gh)
        for v in np.linspace(0, hi, 4):
            p.setPen(QPen(G.qc(S.CYAN_LIGHT, .13), .8))
            p.drawLine(QPointF(gx, float(Y(v))), QPointF(gx + gw, float(Y(v))))
            G.text(p, gx - 7, float(Y(v)), far(v, u) if v else "0", G.mono(10), S.MUTED, "r")
        for v in (.25, .5, .75, 1):
            G.text(p, float(X(v * top)) - (10 if v == 1 else 0), gy + gh + 12, f"{v * top:.0f} W", G.mono(10), S.MUTED, "c")
        lx = x + 16
        for k_, c in (("ssb", S.ACCENT), ("digi", S.AMBER), ("fm", S.RED)):
            G.curve(p, X(q), Y(f * np.sqrt(q * A.DUTY[k_])), c, 2.4 if k_ == s["duty"] else 1.5, .15 if k_ == s["duty"] else 0)
            lx += G.text(p, lx, y + h3 - 16, "▬ " + t(f"ant.duty.{k_}"), G.ui(11, G.MED), c) + 10
        G.dot(p, QPointF(float(X(s["power"])), float(Y(far1))), 5)
        y += h3 + 12
        G.panel(p, x, y, w, h - y, t("ant.dangers"))
        for i, (a, b) in enumerate((("touch", "touch2"), ("line", "line2"), ("storm", "storm2"))):
            Y0 = y + 48 + i * 42
            G.volt(p, x + 25, Y0 + 8, 9)
            G.text(p, x + 44, Y0, t(f"ant.dg.{a}"), G.ui(12, G.DEMI), S.TEXT, fit=w - 58)
            G.text(p, x + 44, Y0 + 17, t(f"ant.dg.{b}"), G.ui(11), S.TEXT_2, fit=w - 58)


def scroll(widget, parent=None) -> QScrollArea:
    sc = QScrollArea(parent)
    sc.setWidget(widget)
    sc.setWidgetResizable(True)
    sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    sc.setStyleSheet(SCROLL_QSS)
    sc.viewport().setAutoFillBackground(False)
    sc.viewport().setObjectName("scrollview")             # only itself: without a name the lists of the dropdowns inside go see-through too
    sc.viewport().setStyleSheet("QWidget#scrollview { background: transparent; }")
    return sc


