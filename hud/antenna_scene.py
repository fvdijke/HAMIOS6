"""Antenna Designer — one antenna drawn in its surroundings: masts, wires with their current, radials, the
radiation as a body around it, and labels with the lengths."""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QLinearGradient, QPainter, QPen, QPolygonF

from . import antenna_garden as N
from . import antenna_paint as G
from . import style as S
from .antenna_model import far, length
from .strings import t

ROLE = {"radiator": S.ACCENT, "radial": G.COPPER, "counterpoise": G.COPPER, "reflector": S.CYAN, "director": S.GREEN}
VIEW = {"yagi": 128, "moxon": 128, "quad": 132, "loop": 150, "log": 150, "beverage": 118, "smallloop": 118}
TILT = {"yagi": 12, "moxon": 13, "quad": 11}


def lobe_size(d):
    """(centre, length) of the radiation body in the scene."""
    P = np.array([q for w in d.wires for q in w.pts], float)
    ant = max(float(np.linalg.norm(P.max(0) - P.min(0))), .15)
    z = 0. if d.on_ground or d.kind == "log" else float(P[:, 2].mean())
    return np.array((0, 0, z)), max(.75 * ant, .28 * z)


def camera(rect, res, az=None, el=None, zoom=1.0, room=.80, body=False):
    """A camera that shows the whole antenna, and closer to the antenna itself when zoomed in."""
    d = res.d
    P = np.array([q for w in d.wires for q in w.pts] + [(x, y, 0) for x, y, _h in d.masts] + [(0, 0, 0)], float)
    lo, hi = P.min(0), P.max(0)
    W = np.array([q for w in d.wires for q in w.pts], float)
    if body:
        c0, L = lobe_size(d)
        lo, hi = np.minimum(lo, c0 - (L, L, 0)), np.maximum(hi, c0 + (L, L, .9 * L))
        P = np.vstack([P, c0 + (0, 0, .9 * L), c0 + (.8 * L, 0, 0), c0 - (.8 * L, 0, 0)])
    c, c2 = (lo + hi) / 2, (W.min(0) + W.max(0)) / 2
    ant = max(float(np.linalg.norm(W.max(0) - W.min(0))), .2)
    if body:
        c2 = c2 + (0, 0, .3 * lobe_size(d)[1])
        ant = 2.2 * lobe_size(d)[1]
    zoom = zoom * min(max(.42 * float(np.linalg.norm(hi - lo)) / ant, 1), 12)      # a small antenna on a high mast: closer
    size = max(float(np.linalg.norm(hi - lo)), 2.)
    az = VIEW.get(d.kind, 203) if az is None else az
    el = TILT.get(d.kind, 9) if el is None else el
    dist = size * 2
    for _ in range(4):
        cam = G.Cam(rect, c, az, el, dist)
        q, _z = cam(P)
        k = max(np.abs(q[:, 0] - rect.center().x()).max() / (rect.width() / 2), np.abs(q[:, 1] - rect.center().y()).max() / (rect.height() / 2))
        dist *= k / room
    m = 1 - 1 / max(zoom, 1)
    return G.Cam(rect, c * (1 - m) + c2 * m, az, el, max(dist, 1.) / zoom), size


def _wire(p, cam, X, I, w=2.2, band=0., side=None, light=1.):
    """A wire that glows where much current flows; band: height of the curtain of current in metres."""
    q, _z = cam(X)
    ok = ((X - cam.eye) @ cam.f) > cam.near * 2
    c = G.heat(.12 + .88 * I)
    n = len(X) - 1
    if band:
        u, _z = cam(X + side * (I * band)[:, None])
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setPen(G.NOPEN)
        for i in range(n):
            if ok[i] and ok[i + 1]:
                g = QLinearGradient(QPointF(*q[i]), QPointF(*u[i]))
                g.setColorAt(0, G.qc(c[i], .72))
                g.setColorAt(1, G.qc(c[i], .14))
                p.setBrush(QBrush(g))
                p.drawPolygon(QPolygonF([QPointF(*q[i]), QPointF(*q[i + 1]), QPointF(*u[i + 1]), QPointF(*u[i])]))
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for i in range(n):
            if ok[i] and ok[i + 1]:
                p.setPen(QPen(G.qc(c[i], .95), 1.6))
                p.drawLine(QPointF(*u[i]), QPointF(*u[i + 1]))
    if G.DAY:                                                       # a dark edge, so that it stands out against the sky
        for i in range(n):
            if ok[i] and ok[i + 1]:
                pen = QPen(G.qc(c[i] * .5, .9), w + 2.2)
                pen.setCapStyle(G.ROUND)
                p.setPen(pen)
                p.drawLine(QPointF(*q[i]), QPointF(*q[i + 1]))
    for i in range(n):
        if ok[i] and ok[i + 1]:
            a, b = QPointF(*q[i]), QPointF(*q[i + 1])
            for col, ww, al in (((c[i] * .75 + 64, w, 1),) if G.DAY else
                               ((c[i], w * (1.8 + 2.6 * I[i]), .24 * light), (c[i] * .5 + 126, w, 1))):
                pen = QPen(G.qc(col, al), ww)
                pen.setCapStyle(G.ROUND)
                p.setPen(pen)
                p.drawLine(a, b)


def _end(p, cam, d, w, q):
    """What is at the end of a wire: an insulator, with a rope when a mast is near; on a yagi a cap."""
    q = np.array(q, float)
    if d.kind == "yagi":
        G.ball(p, cam, q, w.r * 2.2, ROLE[w.role], 2.8)
        return
    P = [np.array(a, float) for a in w.pts]
    out = q - (P[1] if np.allclose(q, P[0]) else P[-2])
    if abs(out[2]) > .9 * np.linalg.norm(out):                     # an upright rod: just its tip
        G.ball(p, cam, q, min(.07, w.r * 2.5) if w.r > .002 else .05, "#f0f3f5", 2.6)
        return
    rope = None
    for x, y, h in d.masts:
        m = np.array((x, y, min(h, q[2] + .3)))
        if .3 < np.linalg.norm(m - q) < .35 * max(d.size()) + 1 and (m - q) @ out > 0 and h > q[2] - .6:
            rope = m
    N.insulator(p, cam, q, out if rope is None else rope - q, rope=rope)


def _coax(p, cam, d):
    """The feeder: from the feed point down to the ground."""
    x, y, z = d.feed if d.kind != "jpole" else (0, 0, d.h)
    if z < .4:
        return
    m = min(d.masts, key=lambda q: math.hypot(q[0] - x, q[1] - y)) if d.masts else None
    k = .035 if max(d.size()[:2]) < 1.2 else .1
    if m and d.boom and abs(m[1] - y) > .05:                        # along the boom to the mast
        pts = [(x, y, z - .1), (m[0], m[1], z - .1), (m[0] + .1, m[1], z - .5), (m[0] + .1, m[1], .05)]
    elif m and math.hypot(m[0] - x, m[1] - y) < 1.5:
        pts = [(x, y, z), (m[0] + k, m[1], z - min(.8, z * .2)), (m[0] + k, m[1], .05)]
    else:
        pts = [(x, y, z), (x, y, .05)]
    for a, b in zip(pts, pts[1:]):
        G.seg(p, cam, a, b, "#ffb457", 1.6, .85)


def scene(p, rect, res, az=None, el=None, zoom=1.0, mode="current", unit="m", labels=True, thumb=False, fast=False, thick=1.0, day=False):
    """mode: "current" | "radiation"; day: in daylight, otherwise in the evening."""
    G.light(day)
    d = res.d
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    body = mode == "radiation" or thumb
    cam, size = camera(rect, res, az, el, zoom, .74 if body else .70, body)
    G.sky(p, cam)
    if not fast and not thumb:
        N.lawn(p, cam, size * 2.2 + 8)
    step = next(s for s in (1, 2.5, 5, 10, 20, 50) if size / s < 9 or s == 50)
    if not fast:
        G.grid(p, cam, step * (5 if thumb else 8), step, .17)
    side = max(d.size()[:2]) / 2
    if not thumb and size > 5:
        back = cam.dir[:2] / (np.linalg.norm(cam.dir[:2]) + 1e-9)
        right = cam.r[:2]
        far_ = -back * (.55 * size + 5 + 60 / size)
        N.tree(p, cam, *(far_ * 1.4 - right * (side * .8 + 7)), 9, not fast)
        N.tree(p, cam, *(far_ + right * (side + 5)), 7.5, not fast)
        if d.kind not in ("beverage",):
            out = side * .35 + 7.5
            while zoom <= 1 and out > 2:                            # a narrow picture: closer to the middle, whole in view
                c = far_ * 1.15 - right * out
                if cam([(c[0] + i * 4.2, c[1] + j * 5.3, 3.) for i in (-1, 1) for j in (-1, 1)])[0][:, 0].min() > rect.left() + 6:
                    break
                out -= .5
            N.house(p, cam, *(far_ * 1.15 - right * out), fine=not fast)
    for w in d.wires:
        X = np.array(w.pts + ([w.pts[0]] if w.closed else []), float)
        for a, b in zip(X, X[1:]):
            if max(a[2], b[2]) > .3 and not thumb:
                G.shadow(p, cam, a, b, .02, .4)
    for x, y, h in d.masts:
        N.mast(p, cam, x, y, h, thumb, not fast, .025 if d.kind in ("jpole", "discone", "miniwhip", "smallloop") else .055)
    if d.boom:
        a, b = (np.array(q, float) for q in d.boom)
        u = (b - a) / np.linalg.norm(b - a) * .15
        if thumb:
            G.tube(p, cam, a - u, b + u, .035, "#aab6c0", 2.2 * thick)
        else:
            N.boom(p, cam, a - u, b + u, d, not fast)
    if d.kind in ("moxon", "quad"):                                 # the arms that carry the wire
        for w in d.wires:
            Q = np.array(w.pts, float)
            c = Q.mean(0) if d.kind == "quad" else np.array((0, 0, d.h))
            c = np.array((0, Q[1][1] if d.kind == "quad" else 0, d.h))
            for q in (Q[1:5] if d.kind == "quad" else (Q[1], Q[-2])):
                G.seg(p, cam, c, q, "#c9d4dc", 1.1, .6)
    if d.kind == "jpole" and not thumb:                             # the quarter-wave stub below the radiator
        st = d.wires[0].pts[0][2] - d.h
        w = .02 * st + .008
        for x in (-w, w):
            G.tube(p, cam, (x, 0, d.h), (x, 0, d.h + st * (1 if x > 0 else .985)), .006, "#c98a5a", 2.6)
        G.tube(p, cam, (-w, 0, d.h), (w, 0, d.h), .006, "#c98a5a", 2.6)
    if d.kind == "miniwhip":
        G.tube(p, cam, d.wires[0].pts[0], (0, 0, d.h + .3), .035, "#dfe5ea", 6 * thick)
    if mode == "radiation" or thumb:
        c0, L = lobe_size(d)
        G.lobe(p, cam, res, c0, L, opacity=.72 if day else .55, steps=(3, 6) if thumb else (5, 10) if fast else (2, 4), lines=not fast)
    band = .16 * size if mode == "current" and not thumb else 0.
    for i, w in enumerate(d.wires):
        if d.kind == "discone" and w.role == "director" or w.role in ("radial",) and d.on_ground:
            continue
        n = 12 if d.kind == "discone" else 24 if thumb or fast else 60
        X, I = res.current_at(i, n)
        t_ = X[-1] - X[0]
        up = abs(t_[2]) < .6 * (np.linalg.norm(t_) + 1e-9)
        if w.closed or up:
            sd = np.array((0, 0, 1.))
            if w.closed and d.kind in ("quad", "delta", "smallloop"):
                sd = X - X.mean(0)
                sd = sd / (np.linalg.norm(sd, axis=1, keepdims=True) + 1e-9)
        else:
            sd = cam.r
        role = w.role in ("radiator", "reflector", "director")
        if d.kind == "yagi" and not thumb:
            N.element(p, cam, w, not fast)
        _wire(p, cam, X, I, (1.3 if d.kind == "yagi" and not thumb else 2.6 if role else 2.0) * thick * (.8 if thumb else 1), band * (1 if w.role == "radiator" else .7) if role and d.kind not in ("discone", "miniwhip", "smallloop") else 0, sd)
        if role and not w.closed and not thumb and d.kind not in ("discone", "miniwhip"):
            for q in (w.pts[0], w.pts[-1]):
                if np.linalg.norm(np.array(q) - d.feed) > .2:
                    _end(p, cam, d, w, q)
        if w.role in ("radial", "counterpoise"):
            G.ball(p, cam, w.pts[0], .06, G.COPPER, 2.4)
    if d.kind in ("discone",):
        for w in d.wires:
            if w.role == "director":
                G.seg(p, cam, *w.pts, S.GREEN, 2, .9)
    if d.radials and d.radials[2] == "ground":
        n, L, _k = d.radials
        for k in range(min(n, 64)):
            a = (k + .5) * 2 * math.pi / n
            X = np.linspace((0, 0, .02), (L * math.sin(a), L * math.cos(a), .02), 7)
            _wire(p, cam, X, np.cos(np.linspace(0, math.pi / 2, 7)) * .75 + .1, 1.6 * thick)
            if not thumb:
                G.ball(p, cam, X[-1], .05, G.COPPER, 2)
    if d.kind in ("efhw", "longwire") or d.kind in ("vertical12", "vertical1"):
        if d.kind == "longwire":
            x, y, z = d.feed
            G.seg(p, cam, (x, y, z), (x, y, max(z - d.radials[1], .1)), G.COPPER, 2, .95)
    if d.kind == "beverage":
        for q in d.wires[0].pts:
            G.tube(p, cam, (q[0], q[1], 0), q, .04, "#7a5a3c", 2)
        n = max(2, int(abs(d.wires[0].pts[1][1] - d.wires[0].pts[0][1]) // 20))
        for y in np.linspace(d.wires[0].pts[0][1], d.wires[0].pts[1][1], n + 1)[1:-1]:
            G.tube(p, cam, (0, y, 0), (0, y, d.h), .03, "#7a5a3c", 1.2)
    if d.kind == "inverted_v" and not thumb:                        # ropes from the ends to the ground
        for q in (d.wires[0].pts[0], d.wires[0].pts[-1]):
            q = np.array(q, float)
            u = q - np.array(d.feed)
            if u[2] < -.1:
                G.seg(p, cam, q, q + u / -u[2] * q[2], "#d9c59a", 1.2, .8)
    if not thumb:
        _coax(p, cam, d)
    if d.kind != "discone":
        at = (0, 0, d.h + .1 * (d.wires[0].pts[0][2] - d.h)) if d.kind == "jpole" else d.feed
        F = cam.pt(at)[0]
        G.glow(p, F, 13 if thumb else 24, S.ACCENT, .4 if day else .7)
        if thumb:
            G.ball(p, cam, at, .06, "#2b333b", 2.4)
        else:
            N.feed_box(p, cam, at, .075 if max(d.size()[:2]) > 1.2 else .035)
    if labels:
        g = QLinearGradient(0, rect.top(), 0, rect.top() + 78)
        g.setColorAt(0, G.qc("#12395c" if day else S.BG, .42 if day else .6))
        g.setColorAt(1, G.qc("#12395c" if day else S.BG, 0))
        p.fillRect(QRectF(rect.left(), rect.top(), rect.width(), 78), g)
        if day:                                                     # the hint at the bottom stays readable on grass
            g = QLinearGradient(0, rect.bottom() - 46, 0, rect.bottom())
            g.setColorAt(0, G.qc("#10240f", 0))
            g.setColorAt(1, G.qc("#10240f", .62))
            p.fillRect(QRectF(rect.left(), rect.bottom() - 46, rect.width(), 46), g)
        _labels(p, rect, cam, d, unit)
    return cam


def spots(d):
    """Where the label of every part belongs: (point, part)."""
    W, by = d.wires, {q.key: q for q in d.parts}
    mid = lambda a, b, k=.5: tuple(np.array(a, float) * (1 - k) + np.array(b, float) * k)
    P = W[0].pts
    out = []
    add = lambda pt, key: out.append((pt, by[key])) if key in by else None
    k = d.kind
    if k in ("dipole", "inverted_v", "edz"):
        add(mid(P[0], P[1]), "leg")
        add(mid(P[1], P[2]), "leg")
    elif k == "efhw":
        add(mid(P[1], P[2]), "radiator")
        add(P[0], "counterpoise")
    elif k == "ocf":
        add(mid(P[0], P[1]), "leg_short")
        add(mid(P[1], P[2]), "leg_long")
    elif k in ("loop", "delta", "log"):
        add(mid(P[1], P[2]), "side")
    elif k in ("vertical", "vertical58"):
        r = W[-1].pts
        add(mid(r[0], r[1], .6), "radiator")
        n, L, _ = d.radials
        add((L * .7, -L * .7, 0) if d.on_ground else W[0].pts[0], "radial")
    elif k in ("vertical12", "vertical1"):
        add(mid(P[1], P[2], .6), "radiator")
        add(P[0], "counterpoise")
    elif k == "jpole":
        add(mid(P[0], P[1], .6), "radiator")
        add((0, 0, d.h + by["stub"].m / 2), "stub")
    elif k == "yagi":
        add(mid(P[1], P[2], .6), "driven")
        add(mid(*W[1].pts, .85), "reflector")
        add(mid(*W[-1].pts, .15), "director")
    elif k == "moxon":
        add(mid(P[1], P[3], .3), "width")
        add(P[0], "tail_driven")
        add(W[1].pts[-1], "tail_reflector")
    elif k == "quad":
        add(mid(P[1], P[2]), "side")
        add(mid(W[1].pts[3], W[1].pts[4]), "side_reflector")
    elif k in ("longwire", "beverage"):
        add(mid(P[0], P[-1]), "radiator")
        if k == "longwire":
            add((d.feed[0], 0, max(d.feed[2] - d.radials[1], .1)), "counterpoise")
    elif k == "smallloop":
        add(P[4], "diameter")
    elif k == "miniwhip":
        add(P[1], "probe")
    elif k == "discone":
        add(P[1], "cone")
        add(W[12].pts[1], "disc")
    return out


def _labels(p, rect, cam, d, unit):
    area = rect.adjusted(12, 48, -12, -40)
    taken = []
    feed = cam.pt(d.feed)[0]
    taken.append(QRectF(feed.x() - 16, feed.y() - 16, 32, 32))
    c = rect.center()
    for pt, q in spots(d):
        A = cam.pt(pt)[0]
        dx, dy = A.x() - c.x(), A.y() - c.y()
        ox = 0 if abs(dx) < 40 else 46 * (1 if dx > 0 else -1)
        big = (f"{q.n} × " if q.n > 1 else "") + length(q.m, unit)
        G.tag(p, A.x() + ox, A.y() + (-46 if dy <= 0 else 44), big, t(f"ant.part.{q.key}"), ROLE.get(q.role, S.TEXT_2), lead=A, taken=taken, area=area)
    if d.h >= 1 and d.kind != "miniwhip":
        x, y, _h = min(d.masts, key=lambda q: q[0] ** 2 + q[1] ** 2) if d.masts else (d.feed[0], d.feed[1], 0)
        s = -1 if d.kind in ("efhw", "longwire") else 1
        off = cam.r * max(.05 * max(d.size()), .5) * s
        a, b = np.array((x, y, 0)) + off, np.array((x, y, d.h)) + off
        c = "#12283a" if G.DAY else "#cfe0ec"
        G.seg(p, cam, a, b, c, 1.1, .7)
        for q in (a, b):
            Q = cam.pt(q)[0]
            p.setPen(QPen(G.qc(c, .8), 1.1))
            p.drawLine(QPointF(Q.x() - 5, Q.y()), QPointF(Q.x() + 5, Q.y()))
        M = cam.pt((a + b) / 2)[0]
        G.tag(p, M.x(), M.y() + 20, far(d.h, unit), t("ant.height"), "#cfe0ec", taken=taken, area=area)
