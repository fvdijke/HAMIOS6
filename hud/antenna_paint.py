"""Antenna Designer — painting: text and cards in the HAMIOS look, polar diagrams, a small 3D scene painter,
cables, ferrite rings. Everything here paints on a QPainter; nothing knows about widgets."""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPolygonF, QRadialGradient)

from . import style as S

BOLD, DEMI, MED, NORMAL = QFont.Weight.Bold, QFont.Weight.DemiBold, QFont.Weight.Medium, QFont.Weight.Normal
ui, mono, disp = S.ui_font, S.mono_font, S.display_font
COPPER = "#ffb457"                      # radials and counterpoises
VOLT = "#ffc42e"
NOPEN, NOBRUSH, DASH = Qt.PenStyle.NoPen, Qt.BrushStyle.NoBrush, Qt.PenStyle.DashLine
ROUND = Qt.PenCapStyle.RoundCap
STOPS = ((0, (24, 44, 92)), (.3, (33, 104, 168)), (.52, (63, 208, 255)), (.7, (111, 227, 161)), (.86, (255, 208, 110)), (1, (255, 140, 26)))


DAY = False                             # the light in the pictures: set by scene() and the safety picture


def light(day: bool):
    global DAY
    DAY = bool(day)


def heat(t):
    t = np.clip(t, 0, 1)
    x = [s[0] for s in STOPS]
    return np.stack([np.interp(t, x, [s[1][i] for s in STOPS]) for i in range(3)], -1)


def qc(c, a=1.0):
    q = QColor(c) if isinstance(c, str) else QColor(*(int(max(0, min(255, v))) for v in c))
    q.setAlphaF(max(0., min(1., float(a))))
    return q


def rgb(c):
    return np.array(QColor(c).getRgb()[:3], float)


def text(p, x, y, s, font=None, colour=S.TEXT, al="l", a=1.0, fit=0.):
    """y: the middle of the line; fit: at most this wide (the letter gets smaller, then the text is cut)."""
    f = font or ui(13)
    m = QFontMetricsF(f)
    w = m.horizontalAdvance(s)
    if fit and w > fit:
        f = QFont(f)
        while w > fit and f.pixelSize() > 9:
            f.setPixelSize(f.pixelSize() - 1)
            m = QFontMetricsF(f)
            w = m.horizontalAdvance(s)
        if w > fit:
            s = m.elidedText(s, Qt.TextElideMode.ElideRight, fit)
            w = m.horizontalAdvance(s)
    p.setFont(f)
    x0 = x if al == "l" else x - w / 2 if al == "c" else x - w
    p.setPen(qc(colour, a))
    p.drawText(QPointF(x0, y + (m.ascent() - m.descent()) / 2), s)
    return w


def wrap(p, x, y, w, s, font=None, colour=S.TEXT_2, line=0.):
    """Text over more lines from y (top); returns the height."""
    f = font or ui(12)
    p.setFont(f)
    p.setPen(qc(colour))
    fl = Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap
    r = p.boundingRect(QRectF(x, y, w, 2000), fl, s)
    p.drawText(QRectF(x, y, w, r.height() + 4), fl, s)
    return r.height()


def caps(p, x, y, s, colour=S.MUTED, size=11, al="l", fit=0.):
    f = ui(size, DEMI)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.1)
    return text(p, x, y, s.upper(), f, colour, al, fit=fit)


def box(p, r, rad=16, fill=None, stroke=None, w=1.0):
    q = QPainterPath()
    q.addRoundedRect(r, rad, rad)
    if fill is not None:
        p.fillPath(q, fill)
    if stroke is not None:
        p.setPen(QPen(stroke, w))
        p.setBrush(NOBRUSH)
        p.drawPath(q)
    return q


def panel(p, x, y, w, h, title=None, sub=None):
    """A glass panel; returns the rectangle under its heading."""
    box(p, QRectF(x + .5, y + .5, w - 1, h - 1), S.RADIUS, S.GLASS_FILL, S.GLASS_STROKE)
    if title:
        n = caps(p, x + 16, y + 21, title, fit=w - 32)
        if sub and w - n - 50 > 60:
            text(p, x + 16 + n + 10, y + 21, sub, ui(11), S.MUTED, fit=w - n - 42)
    return QRectF(x + 16, y + 38, w - 32, h - 50)


def pill(p, x, y, s, colour=S.GREEN, al="l", font=None, bg=.16, h=20):
    f = font or ui(12, DEMI)
    n = QFontMetricsF(f).horizontalAdvance(s) + 18
    x0 = x if al == "l" else x - n if al == "r" else x - n / 2
    box(p, QRectF(x0, y - h / 2, n, h), h / 2, qc(colour, bg))
    text(p, x0 + n / 2, y, s, f, colour, "c")
    return n


def clip(p, r, rad=16):
    q = QPainterPath()
    q.addRoundedRect(r, rad, rad)
    p.setClipPath(q, Qt.ClipOperation.IntersectClip)


def curve(p, X, Y, colour, w=2., glow_=.16, dash=None, brush=None):
    q = QPainterPath(QPointF(float(X[0]), float(Y[0])))
    for a, b in zip(X[1:], Y[1:]):
        q.lineTo(float(a), float(b))
    p.setBrush(NOBRUSH)
    if glow_:
        p.setPen(QPen(qc(colour, glow_), w * 3.2))
        p.drawPath(q)
    pen = QPen(brush or QBrush(qc(colour)), w)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    if dash:
        pen.setDashPattern(dash)
    p.setPen(pen)
    p.drawPath(q)
    return q


def dot(p, A, r=5., colour=S.ACCENT, edge="#1a0f00"):
    p.setPen(QPen(qc(edge), 1.4))
    p.setBrush(qc(colour))
    p.drawEllipse(A, r, r)


def numpy_image(a):
    a = np.clip(a, 0, 255).astype(np.uint8)
    h, w = a.shape[:2]
    if a.shape[2] == 3:
        a = np.concatenate([a, np.full((h, w, 1), 255, np.uint8)], 2)
    a = np.ascontiguousarray(a)
    return QImage(a.data, w, h, w * 4, QImage.Format.Format_RGBA8888).copy()


# ── polar diagrams ─────────────────────────────────────────────────────────────
def rad(db, top=0.0):
    """The scale of the ARRL polar diagram: 2 dB is 11 % further in."""
    return .89 ** (np.maximum(0, top - np.asarray(db, float)) / 2)


def polar(p, cx, cy, R, half=False, compass=None, small=False):
    """compass: the four letters N E S W, or None for degrees from the main direction."""
    rings = ((0, "0"), (-3, "−3"), (-6, "−6"), (-10, "−10"), (-20, "−20"), (-30, ""))
    g = QRadialGradient(cx, cy, R)
    g.setColorAt(0, qc(S.CYAN, .10))
    g.setColorAt(1, qc(S.CYAN, .02))
    q = QPainterPath()
    if half:
        q.moveTo(cx - R, cy)
        q.arcTo(QRectF(cx - R, cy - R, 2 * R, 2 * R), 180, -180)
        q.closeSubpath()
    else:
        q.addEllipse(QPointF(cx, cy), R, R)
    p.fillPath(q, QBrush(g))
    p.setBrush(NOBRUSH)
    for d, _n in rings:
        r = R * float(rad(d))
        p.setPen(QPen(qc(S.CYAN_LIGHT, .34 if d == 0 else .13), 1.1 if d == 0 else .8))
        p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), 0, (180 if half else 360) * 16)
    for a in range(0, 181 if half else 360, 30 if small or not half else 15):
        t = math.radians(a)
        u = (math.cos(t), -math.sin(t)) if half else (math.sin(t), -math.cos(t))
        p.setPen(QPen(qc(S.CYAN_LIGHT, .1), .8))
        p.drawLine(QPointF(cx + u[0] * R * .12, cy + u[1] * R * .12), QPointF(cx + u[0] * R, cy + u[1] * R))
        if small:
            continue
        if half and a % 30 == 0:
            text(p, cx + u[0] * (R + 14), cy + u[1] * (R + 11) - (3 if a in (0, 180) else 0), f"{a if a <= 90 else 180 - a}°", mono(10), S.MUTED, "c")
        if not half:
            s = compass[a // 90] if compass and a % 90 == 0 else f"{a}°"
            text(p, cx + u[0] * (R + 14), cy + u[1] * (R + 13), s, mono(10, BOLD if compass and a % 90 == 0 else NORMAL), S.TEXT_2 if a % 90 == 0 else S.MUTED, "c")
    if not small:
        for d, n in rings[1:5]:
            r = R * float(rad(d))
            X, Y = (cx + 3, cy - r + 7) if half else (cx - r * .26, cy + r * .966)
            text(p, X, Y, n, mono(9), S.MUTED, "l" if half else "c", .9)


def trace(p, cx, cy, R, db, top, half=False, turn=0., colour=S.ACCENT, w=2.0, fill=True, dash=None):
    r = R * rad(db, top)
    t = np.radians(np.arange(len(r)) + (0 if half else turn))
    X, Y = (cx + np.cos(t) * r, cy - np.sin(t) * r) if half else (cx + np.sin(t) * r, cy - np.cos(t) * r)
    if fill:
        g = QRadialGradient(cx, cy, R)
        for s, c, a in ((0, S.CYAN, .10), (.45, S.CYAN, .30), (.75, S.AMBER, .34), (1, S.ACCENT, .55)):
            g.setColorAt(s, qc(c, a))
        p.setPen(NOPEN)
        p.setBrush(QBrush(g))
        p.drawPolygon(QPolygonF([QPointF(a, b) for a, b in zip(X, Y)]))
    curve(p, X, Y, colour, w, .16 if w > 1.5 else 0, dash)


def tag(p, x, y, big, small=None, colour=S.ACCENT, al="c", lead=None, taken=None, area=None):
    """A label in a drawing; lead: the point it belongs to; taken: labels already there (this one moves aside)."""
    f, g = mono(12, BOLD), ui(10)
    w = max(QFontMetricsF(f).horizontalAdvance(big), QFontMetricsF(g).horizontalAdvance(small) if small else 0) + 18
    h = 34 if small else 22
    x0 = x - w / 2 if al == "c" else x if al == "l" else x - w
    r = QRectF(x0, y - h / 2, w, h)
    if area is not None:
        r.moveLeft(min(max(r.left(), area.left()), area.right() - w))
        r.moveTop(min(max(r.top(), area.top()), area.bottom() - h))
    if taken is not None:
        base = QRectF(r)
        steps = [(0, 0)] + [(a * k * 14, b * k * 12) for k in range(1, 26) for a, b in ((0, -1), (0, 1), (1, 0), (-1, 0), (1, -1), (-1, 1), (1, 1), (-1, -1))]
        for dx, dy in steps:
            c = base.translated(dx, dy)
            if (area is None or area.contains(c)) and not any(c.adjusted(-5, -4, 5, 4).intersects(o) for o in taken):
                r = c
                break
        taken.append(QRectF(r))
    if lead is not None:
        X = min(max(lead.x(), r.left()), r.right())
        Y = r.top() if lead.y() < r.top() else r.bottom() if lead.y() > r.bottom() else r.center().y()
        if r.top() <= lead.y() <= r.bottom():
            X = r.left() if lead.x() < r.left() else r.right()
        p.setPen(QPen(qc(colour, .7), 1))
        p.drawLine(QPointF(X, Y), lead)
        p.setBrush(qc(colour))
        p.setPen(NOPEN)
        p.drawEllipse(lead, 2.6, 2.6)
    box(p, r, 7, qc("#090d13", .86), qc(colour, .55))
    if small:
        text(p, r.left() + 9, r.center().y() - 8, small, g, S.MUTED)
        text(p, r.left() + 9, r.center().y() + 7, big, f, S.TEXT)
    else:
        text(p, r.left() + 9, r.center().y(), big, f, S.TEXT)
    return r


# ── 3D ─────────────────────────────────────────────────────────────────────────
class Cam:
    """Looks at `target` from azimuth az, elevation el, `dist` metres away."""

    def __init__(self, rect, target, az, el, dist, fov=32):
        self.rect = rect
        self.t = np.array(target, float)
        a, e = math.radians(az), math.radians(el)
        self.dir = np.array((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))
        self.eye = self.t + self.dir * dist
        self.f = -self.dir
        self.r = np.cross(self.f, (0, 0, 1))
        self.r /= np.linalg.norm(self.r)
        self.u = np.cross(self.r, self.f)
        self.k = rect.height() / 2 / math.tan(math.radians(fov / 2))
        self.near = dist * .02

    def __call__(self, q):
        d = np.asarray(q, float) - self.eye
        z = np.maximum(d @ self.f, self.near)
        return np.stack([self.rect.center().x() + d @ self.r / z * self.k, self.rect.center().y() - d @ self.u / z * self.k], -1), z

    def pt(self, q):
        a, z = self(q)
        return QPointF(float(a[0]), float(a[1])), float(z)

    def ahead(self, q):
        return float((np.asarray(q, float) - self.eye) @ self.f) > self.near * 2

    def horizon(self):
        return self.pt(self.eye + np.array((self.f[0], self.f[1], 0)) * 1e6)[0].y()


def sky(p, cam):
    """A quiet evening behind the antenna, in the HAMIOS blues, or a clear day."""
    r, h = cam.rect, cam.horizon()
    if DAY:
        return _day(p, cam, r, h)
    g = QLinearGradient(0, r.top(), 0, max(h, r.top() + 1))
    for s, c in ((0, "#060b14"), (.55, "#0c1c30"), (.86, "#16395a"), (1, "#2a5f80")):
        g.setColorAt(s, qc(c))
    p.fillRect(QRectF(r.left(), r.top(), r.width(), max(0, h - r.top()) + 1), g)
    rng = np.random.default_rng(4)
    p.setPen(NOPEN)
    for _ in range(int(r.width() / 8)):
        x, y = rng.uniform(r.left(), r.right()), r.top() + rng.uniform(0, .75) * max(1, h - r.top())
        p.setBrush(qc("#cfe6ff", rng.uniform(.08, .45)))
        s = rng.uniform(.35, .9)
        p.drawEllipse(QPointF(x, y), s, s)
    for k, (amp, c) in enumerate(((16, "#143049"), (10, "#0f2438"))):
        path = QPainterPath(QPointF(r.left(), h + 2))
        for i in range(121):
            path.lineTo(r.left() + r.width() * i / 120,
                        h - amp * r.height() / 640 * (.45 + .3 * math.sin(i * .081 + k * 2) + .2 * math.sin(i * .203 + k) + .08 * math.sin(i * .55)))
        path.lineTo(r.right(), h + 2)
        p.fillPath(path, qc(c))
    g = QLinearGradient(0, h, 0, max(r.bottom(), h + 1))
    for s, c in ((0, "#12283a"), (.12, "#0e2130"), (.5, "#0a1722"), (1, "#070f18")):
        g.setColorAt(s, qc(c))
    p.fillRect(QRectF(r.left(), h, r.width(), max(0, r.bottom() - h) + 1), g)


def _day(p, cam, r, h):
    H = max(h - r.top(), 1)
    g = QLinearGradient(0, min(r.top(), h - .4 * r.height()), 0, max(h, r.top() + 1))
    for s, c in ((0, "#2f78b8"), (.5, "#63a5d8"), (.88, "#a9d0ea"), (1, "#d3e6ef")):
        g.setColorAt(s, qc(c))
    p.fillRect(QRectF(r.left(), r.top(), r.width(), H + 1), g)
    rng = np.random.default_rng(7)
    p.setPen(NOPEN)
    k = r.height() / 620
    for cx, cy, s in ((.16, .62, 1.), (.47, .30, .8), (.80, .55, 1.15), (.95, .25, .6)):         # clouds: white tops, a grey base
        x0, y0 = r.left() + cx * r.width(), h - max(cy * H, 42 * k * s) - 8 * k
        for _ in range(46):
            u = rng.normal(0, .42)
            v = rng.uniform(0, 1) * max(0, 1 - abs(u)) ** 1.2
            R = (13 + 15 * max(0, 1 - abs(u))) * s * k * rng.uniform(.7, 1.1)
            A = QPointF(x0 + u * 105 * s * k, y0 - v * 26 * s * k)
            g = QRadialGradient(A, R)
            c = np.array((206, 219, 230)) + v * np.array((49, 36, 25))
            g.setColorAt(0, qc(c, .36))
            g.setColorAt(.6, qc(c, .2))
            g.setColorAt(1, qc(c, 0))
            p.setBrush(QBrush(g))
            p.drawEllipse(A, R, R * .8)
    for k_, (amp, c) in enumerate(((16, "#86a9b3"), (10, "#6d9583"))):
        path = QPainterPath(QPointF(r.left(), h + 2))
        for i in range(121):
            path.lineTo(r.left() + r.width() * i / 120,
                        h - amp * k * (.45 + .3 * math.sin(i * .081 + k_ * 2) + .2 * math.sin(i * .203 + k_) + .08 * math.sin(i * .55)))
        path.lineTo(r.right(), h + 2)
        p.fillPath(path, qc(c))
    g = QLinearGradient(0, h, 0, max(r.bottom(), h + 1))
    for s, c in ((0, "#7ea67c"), (.12, "#6b9a5f"), (.5, "#568a4b"), (1, "#44763d")):
        g.setColorAt(s, qc(c))
    p.fillRect(QRectF(r.left(), h, r.width(), max(0, r.bottom() - h) + 1), g)


def seg(p, cam, a, b, colour, w, alpha=1.0, dash=None):
    if not (cam.ahead(a) and cam.ahead(b)):
        return
    pen = QPen(qc(colour, alpha), w)
    pen.setCapStyle(ROUND)
    if dash:
        pen.setDashPattern(dash)
    p.setPen(pen)
    p.drawLine(cam.pt(a)[0], cam.pt(b)[0])


def grid(p, cam, R=40., step=5., alpha=.2):
    n = 10
    for i in range(-int(R // step), int(R // step) + 1):
        c = i * step
        for j in range(n):
            t0, t1 = -R + 2 * R * j / n, -R + 2 * R * (j + 1) / n
            a = alpha * max(0, 1 - math.hypot(c, (t0 + t1) / 2) / R) ** 1.3 * (1.7 if i % 2 == 0 else 1)
            if a > .012:
                col = "#e4f4d8" if DAY else S.CYAN
                seg(p, cam, (c, t0, 0), (c, t1, 0), col, .8, a)
                seg(p, cam, (t0, c, 0), (t1, c, 0), col, .8, a)


def tube(p, cam, a, b, r, colour, least=1.3):
    """A round bar with a lit side."""
    if not (cam.ahead(a) and cam.ahead(b)):
        return
    (A, za), (B, zb) = cam.pt(a), cam.pt(b)
    wa, wb = max(least, 2 * r * cam.k / za), max(least, 2 * r * cam.k / zb)
    dx, dy = B.x() - A.x(), B.y() - A.y()
    n = math.hypot(dx, dy) or 1
    nx, ny = -dy / n, dx / n
    if ny > 0 or (abs(ny) < 1e-6 and nx > 0):                      # towards the light, above
        nx, ny = -nx, -ny
    q = QPolygonF([QPointF(A.x() + nx * wa / 2, A.y() + ny * wa / 2), QPointF(B.x() + nx * wb / 2, B.y() + ny * wb / 2),
                   QPointF(B.x() - nx * wb / 2, B.y() - ny * wb / 2), QPointF(A.x() - nx * wa / 2, A.y() - ny * wa / 2)])
    w = max(wa, wb)
    g = QLinearGradient(A.x() + nx * w / 2, A.y() + ny * w / 2, A.x() - nx * w / 2, A.y() - ny * w / 2)
    c = rgb(colour)
    for s, k, add in ((0, .75, 0), (.24, 1.12, 34), (.5, .86, 0), (1, .3, 0)):
        g.setColorAt(s, qc(c * k + add))
    p.setPen(NOPEN)
    p.setBrush(QBrush(g))
    p.drawPolygon(q)


def ball(p, cam, a, r, colour, least=1.6):
    if not cam.ahead(a):
        return
    A, z = cam.pt(a)
    w = max(least, r * cam.k / z)
    c = rgb(colour)
    g = QRadialGradient(A.x(), A.y(), w, A.x() - w * .35, A.y() - w * .4)
    g.setColorAt(0, qc(c * 1.1 + 70))
    g.setColorAt(.5, qc(c))
    g.setColorAt(1, qc(c * .35))
    p.setPen(NOPEN)
    p.setBrush(QBrush(g))
    p.drawEllipse(A, w, w)


def glow(p, A, r, colour, a):
    g = QRadialGradient(A, r)
    g.setColorAt(0, qc(colour, a))
    g.setColorAt(.4, qc(colour, a * .35))
    g.setColorAt(1, qc(colour, 0))
    p.setPen(NOPEN)
    p.setBrush(QBrush(g))
    p.drawEllipse(A, r, r)


def shadow(p, cam, a, b, r=.05, alpha=.4):
    f = lambda q: (q[0] + .35 * q[2], q[1] - .25 * q[2], 0)
    if cam.ahead(f(a)):
        z = cam.pt(f(a))[1]
        for w, k in ((3.2, .3), (1.4, .5)):
            seg(p, cam, f(a), f(b), "#000000", max(1.2, 2 * r * cam.k / z) * w, alpha * k)


def lobe(p, cam, res, centre, size, floor=-24, opacity=.62, steps=(2, 4), lines=True):
    """The radiation of the antenna as a body: how far it reaches in a direction is the gain there (dB)."""
    els, azs = np.arange(0, 90 + steps[0], steps[0]), np.arange(0, 360 + steps[1], steps[1])
    E, A = np.meshgrid(els, azs, indexing="ij")
    g = res.dbi(np.maximum(E, .6), A) - res.gain
    t = np.clip(1 - g / floor, 0, 1)
    e, a = np.radians(E), np.radians(A)
    P = np.stack([np.cos(e) * np.sin(a), np.cos(e) * np.cos(a), np.sin(e)], -1) * (t * size)[..., None] + np.array(centre)
    Q, Z = cam(P)
    m = lambda M: (M[:-1, :-1] + M[1:, :-1] + M[1:, 1:] + M[:-1, 1:]) / 4
    n = np.cross(P[1:, 1:] - P[:-1, :-1], P[:-1, 1:] - P[1:, :-1])
    n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9
    out = np.sign((n * (m(P) - np.array(centre))).sum(-1, keepdims=True))
    view = cam.eye - m(P)
    view /= np.linalg.norm(view, axis=-1, keepdims=True)
    side = np.sign((n * view).sum(-1, keepdims=True))
    n = n * side
    L = np.array((-.45, .25, .85))
    L = L / np.linalg.norm(L)
    hv = view + L
    hv /= np.linalg.norm(hv, axis=-1, keepdims=True)
    col = (heat(m(t) ** 1.25) * (.62 + .46 * np.clip(n @ L, 0, 1))[..., None] + 90 * (np.clip((n * hv).sum(-1), 0, 1) ** 28)[..., None]
           + ((1 - np.abs((n * view).sum(-1))) ** 2.5)[..., None] * np.array((50, 80, 95)))
    zc = m(Z)
    r = cam.rect
    dpr = 1.5
    im = QImage(int(r.width() * dpr), int(r.height() * dpr), QImage.Format.Format_ARGB32_Premultiplied)
    im.fill(0)
    w = QPainter(im)
    w.scale(dpr, dpr)
    w.translate(-r.left(), -r.top())
    for k in np.argsort(-zc, axis=None):
        i, j = divmod(int(k), zc.shape[1])
        c = qc(col[i, j])
        w.setPen(QPen(c, .8))
        w.setBrush(c)
        w.drawPolygon(QPolygonF([QPointF(*Q[i, j]), QPointF(*Q[i + 1, j]), QPointF(*Q[i + 1, j + 1]), QPointF(*Q[i, j + 1])]))
    w.end()
    p.save()
    p.setOpacity(opacity)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.drawImage(r, im)
    p.restore()
    if lines:                                                       # only on the near side
        front = (side * out)[..., 0] > 0
        dl, da = max(1, round(10 / steps[0])), max(1, round(16 / steps[1]))
        for i, j in zip(*np.nonzero(front)):
            if i % dl == 0 and i:
                p.setPen(QPen(qc("#ffffff", .2), .6))
                p.drawLine(QPointF(*Q[i, j]), QPointF(*Q[i, j + 1]))
            if j % da == 0:
                p.setPen(QPen(qc("#ffffff", .17), .6))
                p.drawLine(QPointF(*Q[i, j]), QPointF(*Q[i + 1, j]))


# ── feed point pictures ────────────────────────────────────────────────────────
def cord(p, pts, w, c, a=1.0):
    q = QPainterPath(QPointF(*pts[0]))
    if len(pts) == 2:
        q.lineTo(QPointF(*pts[1]))
    for i in range(1, len(pts) - 1):
        m = pts[i + 1] if i == len(pts) - 2 else ((pts[i][0] + pts[i + 1][0]) / 2, (pts[i][1] + pts[i + 1][1]) / 2)
        q.quadTo(QPointF(*pts[i]), QPointF(*m))
    k = rgb(c)
    p.setBrush(NOBRUSH)
    for ww, m, d, o in ((w + 2, 0, 0, .35), (w, .5, 0, 1), (w * .66, .95, 8, 1), (w * .24, 1.1, 70, .8)):
        pen = QPen(qc(k * m + d, a * o), ww)
        pen.setCapStyle(ROUND)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPath(q)


def toroid(p, cx, cy, R, r, sets):
    """A ferrite ring. sets: (first angle, last angle, turns, width, colour)"""
    p.setPen(NOPEN)
    for i in range(5):
        p.setBrush(qc("#000000", .1))
        p.drawEllipse(QPointF(cx + 3, cy + 6), R + 9 - i * 3, R + 9 - i * 3)
    q, h = QPainterPath(), QPainterPath()
    q.addEllipse(QPointF(cx, cy), R, R)
    h.addEllipse(QPointF(cx, cy), r, r)
    q = q.subtracted(h)
    g = QRadialGradient(cx, cy, R)
    for s, c in ((r / R, "#17191c"), ((r + (R - r) * .25) / R, "#3c4148"), ((r + (R - r) * .5) / R, "#565d66"), ((r + (R - r) * .8) / R, "#33383e"), (1, "#121417")):
        g.setColorAt(s, qc(c))
    p.fillPath(q, QBrush(g))
    g = QLinearGradient(cx - R, cy - R, cx + R, cy + R)
    g.setColorAt(0, qc("#ffffff", .22))
    g.setColorAt(.5, qc("#ffffff", 0))
    g.setColorAt(1, qc("#000000", .4))
    p.fillPath(q, QBrush(g))
    for a0, a1, n, w, c in sets:
        for i in range(n):
            t, d = math.radians(a0 + (a1 - a0) * (i + .5) / n), math.radians(3.5)
            u = lambda a, x: (cx + math.sin(a) * x, cy - math.cos(a) * x)
            cord(p, [u(t - d, r - w * .45), u(t + d, R + w * .45)], w, c)


def housing(p, x, y, w, h):
    b = QRectF(x, y, w, h)
    p.setPen(NOPEN)
    for i in range(4):
        p.setBrush(qc("#000000", .1))
        p.drawRoundedRect(b.adjusted(-6 + i * 2, 0, 6 - i * 2, 10 - i * 2), 12, 12)
    g = QLinearGradient(b.topLeft(), b.bottomRight())
    for s, c in ((0, "#4a555e"), (.4, "#2f383f"), (1, "#181e23")):
        g.setColorAt(s, qc(c))
    box(p, b, 10, QBrush(g), qc("#8fa0ad", .5))
    box(p, b.adjusted(7, 7, -7, -7), 6, qc("#0c1116", .72), qc("#000000", .5))
    for a in (7, w - 7):
        for c in (7, h - 7):
            g = QRadialGradient(QPointF(x + a, y + c), 4)
            g.setColorAt(0, qc("#dfe6eb"))
            g.setColorAt(1, qc("#5a646c"))
            p.setPen(NOPEN)
            p.setBrush(QBrush(g))
            p.drawEllipse(QPointF(x + a, y + c), 3, 3)


def volt(p, x, y, s=15.):
    """The high voltage sign."""
    q = QPainterPath(QPointF(x, y - s))
    q.lineTo(x + s * 1.05, y + s * .8)
    q.lineTo(x - s * 1.05, y + s * .8)
    q.closeSubpath()
    pen = QPen(qc("#1a1300"), s * .16)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(qc(VOLT))
    p.drawPath(q)
    p.setPen(NOPEN)
    p.setBrush(qc("#1a1300"))
    p.drawPolygon(QPolygonF([QPointF(x + a * s, y + c * s) for a, c in ((.1, -.55), (-.28, .2), (0, .16), (-.12, .66), (.3, -.06), (.02, -.02))]))


# ── the inside of a cable: braid and foil per pixel on a cylinder ──────────────
def _img(w, h, z):
    n, m = max(2, int(w * z)), max(2, int(2 * h * z))
    y, x = np.mgrid[0:m, 0:n]
    return (x + .5) / z, np.clip(((y + .5) / z - h) / h, -.999, .999)


def _light(ny, sharp):
    """Studio light: a wide window above, a thin strip below, dark in between."""
    a = np.degrees(np.arcsin(ny))
    g = lambda c, s: np.exp(-((a - c) / s) ** 2)
    return .30 + .42 * np.cos(np.radians(a + 25)).clip(0), g(-33, 11 / sharp) + .55 * g(-12, 5 / sharp) + .38 * g(48, 7 / sharp)


def _put(p, path, x0, cy, rr, w, col):
    p.save()
    p.setClipPath(path, Qt.ClipOperation.IntersectClip)
    p.drawImage(QRectF(x0, cy - rr, w, 2 * rr), numpy_image(col))
    p.restore()


def braid(p, path, x0, x1, cy, rr, z=3):
    """Woven copper."""
    x, ny = _img(x1 - x0, rr, z)
    P = 15.0
    s = np.arcsin(ny) * rr
    u, v = (x + s) / P, (x - s) / P
    over = ((np.floor(u) + np.floor(v)) % 2) == 0
    fu, t = np.where(over, u, v) % 1, np.where(over, v, u) % 1      # across the bundle, along it
    k = (fu * 5) % 1
    wire = np.sqrt(np.clip(1 - (2 * k - 1) ** 2, 0, 1))
    arch = np.sin(np.pi * t) ** .6
    gap = np.clip(np.minimum(fu, 1 - fu) * 16, 0, 1)
    d, sp = _light(np.clip(ny + (.16 * (2 * k - 1) + .10 * (2 * t - 1)) * (1 - ny ** 2), -.999, .999), .75)
    shade = (.35 + .65 * wire) * (.38 + .62 * arch) * (.25 + .75 * gap)
    edge = np.sqrt(1 - ny ** 2) ** .55
    _put(p, path, x0, cy, rr, x1 - x0, np.array((226, 122, 58.)) * (d * 1.45 * shade * edge)[..., None]
         + np.array((255, 214, 170.)) * (sp * shade * wire * edge * 1.05)[..., None] + np.array((26, 9, 3)))


def foil(p, path, x0, x1, cy, rr, z=3):
    """Shiny silver foil with its seam and creases."""
    x, ny = _img(x1 - x0, rr, z)
    rng = np.random.default_rng(5)
    b = np.zeros_like(x)
    for _ in range(26):
        a, f, o, w = rng.uniform(-1.2, 1.2), rng.uniform(.05, .3), rng.uniform(0, 6.28), rng.uniform(.004, .02)
        b += w * np.sin((x * math.cos(a) + ny * rr * math.sin(a)) * f * 2 + o)
    seam = (x - np.arcsin(ny) * rr * .55 - 24) % 44
    b += .10 * np.exp(-(seam / 1.1) ** 2) - .10 * np.exp(-((seam - 2) / 1.1) ** 2)
    n = np.clip(ny + b, -.999, .999)
    d, sp = _light(n, 1.25)
    a = np.degrees(np.arcsin(n))
    dark = 1 - .55 * np.exp(-((a - 14) / 13) ** 2) - .25 * np.exp(-((a + 62) / 12) ** 2)
    e = 1 - .7 * np.abs(ny) ** 7
    _put(p, path, x0, cy, rr, x1 - x0, np.array((214, 221, 228.)) * (d * 1.18 * dark * e)[..., None] + 255. * (sp * .95 * e)[..., None])


def cutaway(p, r, cable, names):
    """The cable stripped in steps, from the outside in. names: the texts of the layers."""
    p.save()
    clip(p, r, 10)
    g = QLinearGradient(0, r.top(), 0, r.bottom())
    g.setColorAt(0, qc("#12263a"))
    g.setColorAt(1, qc("#0a1420"))
    p.fillRect(r, g)
    cy, k = r.top() + r.height() * .45, min(1., r.height() / 134)
    X = lambda t: r.left() + r.width() * t
    p.setPen(NOPEN)
    for i in range(6):
        p.setBrush(qc("#000000", .09))
        p.drawEllipse(QPointF(X(.42), cy + 52 * k), r.width() * .42 - i * 9, 11 - i * 1.5)

    def layer(x0, x1, rr, c, gloss=60, skin=None, face=None):
        e = rr * .3
        q = QPainterPath()
        q.addRect(QRectF(x0, cy - rr, x1 - x0, 2 * rr))
        for x in (x0, x1):
            a = QPainterPath()
            a.addEllipse(QPointF(x, cy), e, rr)
            q = q.united(a)
        cc = rgb(c)
        g = QLinearGradient(0, cy - rr, 0, cy + rr)
        for s, m, d in ((0, .5, 0), (.2, 1, gloss * .4), (.3, 1.05, gloss), (.42, 1, 0), (.8, .45, 0), (1, .22, 0)):
            g.setColorAt(s, qc(cc * m + d))
        p.fillPath(q, QBrush(g))
        if skin:
            skin(p, q, x0 - e, x1 + e, cy, rr)
        g = QLinearGradient(x0 - e, 0, x0 + rr * .9, 0)              # the shade of the layer around it
        g.setColorAt(0, qc("#000000", .55))
        g.setColorAt(1, qc("#000000", 0))
        p.fillPath(q, QBrush(g))
        f = rgb(face) if face else cc * .8 + 10
        g = QLinearGradient(0, cy - rr, 0, cy + rr)
        g.setColorAt(0, qc(f * 1.12 + 10))
        g.setColorAt(1, qc(f * .66))
        p.setBrush(QBrush(g))
        p.setPen(QPen(qc("#000000", .45), .8))
        p.drawEllipse(QPointF(x1, cy), e, rr)
    if cable.inside == "open":
        for s in (-1, 1):
            tube2 = QRectF(r.left() - 10, cy + s * 30 * k - 5, r.width() + 20, 10)
            g = QLinearGradient(0, tube2.top(), 0, tube2.bottom())
            for a, c in ((0, "#8a4f24"), (.3, "#ffdcb8"), (.5, "#d98a4c"), (1, "#4a2810")):
                g.setColorAt(a, qc(c))
            p.fillRect(tube2, g)
        for i in range(9):
            x = r.left() + r.width() * (i + .5) / 9
            box(p, QRectF(x - 5, cy - 40 * k, 10, 80 * k), 4, qc("#2b333b"), qc("#9fb4c6", .35))
        p.restore()
        box(p, r, 10, None, qc("#ffffff", .12))
        text(p, r.center().x(), r.bottom() - 12, names["open"], ui(10), S.TEXT_2, "c")
        return
    has_foil = cable.inside == "foam"
    parts = [("jacket", .25, 41, "#23292e", 55, None, "#343c43"), ("braid", .44, 33, "#b5652e", 40, braid, "#c9793f")]
    if has_foil:
        parts.append(("foil", .58, 29.5, "#c8d0d6", 90, foil, "#dfe5ea"))
    white = {"foam": "#eceff1", "solid": "#dfe7ea", "ptfe": "#f4f1ea", "air": "#dbe9f2"}[cable.inside]
    parts += [(cable.inside, .74, 28, white, 14, None, "#f1f3f4"), ("core", .91, 10.5, "#d98a4c", 90, None, "#e8a56c")]
    x0 = r.left() - 30
    for _n, t, rr, c, gl, skin, face in parts:
        layer(x0, X(t), rr * k, c, gl, skin, face)
        x0 = X(t)
    text(p, r.left() + 14, cy + 2, cable.name, ui(11, BOLD), "#c8d2da", fit=r.width() * .2)
    p.restore()
    box(p, r, 10, None, qc("#ffffff", .12))
    a = 0.
    for n, t, *_ in parts:
        text(p, X((a + t) / 2 + (.02 if a else 0)), r.bottom() - 12, names[n], ui(10), S.TEXT_2, "c", fit=r.width() * (t - a) - 2)
        a = t


