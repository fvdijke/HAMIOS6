"""
HAMIOS 6.0.12 — raketlanceringen op de kaart.

Getoond worden:
  - gevolgde lanceringen van T-60 min tot T+45 min;
  - de lancering die in het paneel Lanceringen gekozen is (ook verder weg in de tijd).

Per lancering: een raketje op de lanceerplaats met de naam, een pulserende ring rond
T-0 (T-10 … T+15 min) en vanaf T-0 de geschatte grondbaan (gestippeld) met de
geschatte plek van de raket. Die baan is een schatting (modules/launch_track.py):
er bestaat geen vrije live-telemetrie van raketten. Bij een gekozen lancering die
nog moet komen staat de geplande baan er dun gestippeld bij.

Het item tekent zonder cache en ververst alleen het eigen gebied, en alleen als er
iets te tonen is (elke 0,5 s rond T-0, anders elke 5 s).
"""

from __future__ import annotations

import datetime as dt
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsObject

from modules import launch_track as LT
from modules import launches as LS
from modules.layers import MAP_W, MAP_H, _xy

from .strings import t
from modules.fonts import UI as FONT_UI

SHOW_BEFORE_S = 60 * 60
SHOW_AFTER_S = LT.TRACK_S
PULSE_FROM_S, PULSE_TO_S = -10 * 60, 15 * 60
ROCKET = QColor(255, 120, 60)
TRACK = QColor(255, 170, 90)


class LaunchLayer(QGraphicsObject):
    def __init__(self, core):
        super().__init__()
        self._core = core
        self.selected_id = ""
        self.visible_on = bool(getattr(core.cfg, "launch_map", True))
        self.items: list[dict] = []              # wat nu getekend wordt (voor tests en de tijdstap)
        self.setZValue(7)
        self.setCacheMode(QGraphicsObject.CacheMode.NoCache)
        self._area = QRectF()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(5000)
        core.launches_updated.connect(self.refresh)

    # ── wat tonen ────────────────────────────────────────────────────────────
    def set_selected(self, launch_id: str):
        self.selected_id = launch_id or ""
        self.refresh()

    def set_on(self, on: bool):
        self.visible_on = bool(on)
        self.refresh()

    def collect(self, now: dt.datetime | None = None) -> list[dict]:
        now = now or dt.datetime.now(dt.timezone.utc)
        if not self.visible_on:
            return []
        c = self._core.cfg
        ids, provs = getattr(c, "launch_follow", []) or [], getattr(c, "launch_follow_prov", []) or []
        cache = self._core.launches or {}
        out, seen = [], set()
        for x in LS.upcoming(cache) + LS.recent(cache):
            if x.get("id") in seen:
                continue
            net = LS.parse_iso(x.get("net"))
            geo = LT.for_launch(x)
            if net is None or geo is None:
                continue
            ts = (now - net).total_seconds()         # seconden na T-0 (negatief = nog niet)
            chosen = x.get("id") == self.selected_id
            active = LS.is_followed(x, ids, provs) and -SHOW_BEFORE_S <= ts <= SHOW_AFTER_S
            if not (chosen or active):
                continue
            seen.add(x["id"])
            flying = 0 <= ts <= SHOW_AFTER_S and x.get("status") in LS.LIFTOFF_STATUS
            out.append({"x": x, "geo": geo, "ts": ts, "chosen": chosen, "flying": flying,
                        "pulse": PULSE_FROM_S <= ts <= PULSE_TO_S and x.get("status") in LS.LIFTOFF_STATUS + ("TBC",)})
        return out

    def refresh(self):
        old = self._area
        self.items = self.collect()
        fast = any(it["pulse"] or it["flying"] for it in self.items)
        self._timer.setInterval(500 if fast else 5000)
        self._area = self._area_of(self.items)
        if not old.isEmpty():
            self.update(old)
        if not self._area.isEmpty():
            self.update(self._area)

    def _area_of(self, items) -> QRectF:
        r = QRectF()
        for it in items:                             # ruim: label in schermgrootte, ook bij de hele kaart
            g = it["geo"]
            p = _xy(g["lat"], g["lon"])
            r = r.united(QRectF(p.x() - 450, p.y() - 150, 900, 300))
            if it["flying"]:                         # label reist mee met het raketje
                q = _xy(*LT.position(g["lat"], g["lon"], g["az"], it["ts"]))
                r = r.united(QRectF(q.x() - 450, q.y() - 150, 900, 300))
            if it["flying"] or it["chosen"]:
                for la, lo in LT.track(g["lat"], g["lon"], g["az"], step_s=60):
                    q = _xy(la, lo)
                    r = r.united(QRectF(q.x() - 60, q.y() - 60, 120, 120))
        return r

    # ── tekenen ──────────────────────────────────────────────────────────────
    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, MAP_W, MAP_H)

    def paint(self, painter: QPainter, option, widget=None):
        if not self.items:
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = painter.worldTransform().m11() or 1.0     # scène → schermpixels
        self._labels: list[QRectF] = []               # al getekende labels (in pixels)
        for it in self.items:
            self._paint_one(painter, it, s)

    def _paint_one(self, p: QPainter, it: dict, s: float):
        """Banen in scène-coördinaten; ringen, raketjes en tekst in vaste schermpixels."""
        g, x, ts = it["geo"], it["x"], it["ts"]
        pad = _xy(g["lat"], g["lon"])
        px = 1.0 / s                                  # één schermpixel in scène-eenheden
        if it["flying"]:                              # geschatte baan tot nu, daarna dun
            done = LT.track(g["lat"], g["lon"], g["az"], until_s=ts, step_s=20)
            rest = [LT.position(g["lat"], g["lon"], g["az"], sec)
                    for sec in range(int(ts), int(LT.TRACK_S) + 1, 30)]
            self._polyline(p, done, QPen(TRACK, 2.4 * px, Qt.PenStyle.DashLine))
            self._polyline(p, rest, QPen(QColor(TRACK.red(), TRACK.green(), TRACK.blue(), 110),
                                         1.4 * px, Qt.PenStyle.DotLine))
        elif it["chosen"] and x.get("status") in LS.LIFTOFF_STATUS + ("TBC", "TBD", "Hold"):
            plan = LT.track(g["lat"], g["lon"], g["az"], step_s=30)
            self._polyline(p, plan, QPen(QColor(TRACK.red(), TRACK.green(), TRACK.blue(), 120),
                                         1.4 * px, Qt.PenStyle.DotLine))
        T = p.worldTransform()
        dpad = T.map(pad)
        p.save()
        p.resetTransform()                            # vanaf hier: schermpixels
        if it["pulse"] and not it["flying"]:          # pulserende ring rond T-0 (niet meer als hij vliegt)
            ph = (dt.datetime.now().timestamp() % 1.6) / 1.6
            p.setBrush(Qt.BrushStyle.NoBrush)
            for j in (0, 0.5):
                f = (ph + j) % 1.0
                p.setPen(QPen(QColor(ROCKET.red(), ROCKET.green(), ROCKET.blue(), int(230 * (1 - f))), 2.4))
                p.drawEllipse(dpad, 12 + 30 * f, 12 + 30 * f)
        if it["flying"]:                              # onderweg: alleen het raketje op de baan, met de info
            la, lo = LT.position(g["lat"], g["lon"], g["az"], ts)
            here = T.map(_xy(la, lo))
            nxt = T.map(_xy(*LT.position(g["lat"], g["lon"], g["az"], ts + 30)))
            ang = math.degrees(math.atan2(nxt.x() - here.x(), -(nxt.y() - here.y())))
            self._rocket(p, here, ang)
            self._label(p, here, it)
        else:                                         # nog op de grond: raketje op de lanceerplaats
            self._rocket(p, dpad, 0.0)
            self._label(p, dpad, it)
        p.restore()

    def _polyline(self, p: QPainter, pts, pen: QPen):
        if len(pts) < 2:
            return
        path = QPainterPath()
        prev = None
        for la, lo in pts:
            q = _xy(la, lo)
            if prev is None or abs(lo - prev) > 180:   # datumgrens: nieuw stuk
                path.moveTo(q)
            else:
                path.lineTo(q)
            prev = lo
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

    @staticmethod
    def _rocket(p: QPainter, c: QPointF, angle: float):
        """Raketje van ~22 px (punt omhoog, gedraaid naar de vliegrichting)."""
        p.save()
        p.translate(c)
        p.rotate(angle)
        body = QPainterPath()
        body.moveTo(0, -11)
        body.cubicTo(4.5, -6, 4.5, 3, 3.5, 6)
        body.lineTo(-3.5, 6)
        body.cubicTo(-4.5, 3, -4.5, -6, 0, -11)
        fins = QPainterPath()
        fins.moveTo(-3.5, 2)
        fins.lineTo(-7, 9)
        fins.lineTo(-3.2, 7)
        fins.moveTo(3.5, 2)
        fins.lineTo(7, 9)
        fins.lineTo(3.2, 7)
        p.setPen(QPen(QColor(20, 20, 30, 200), 1.2))
        p.setBrush(ROCKET)
        p.drawPath(fins)
        p.setBrush(QColor(245, 245, 250))
        p.drawPath(body)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 200, 60, 220))         # vlammetje
        p.drawEllipse(QPointF(0, 9), 2.2, 3.2)
        p.restore()

    def _label(self, p: QPainter, c: QPointF, it: dict):
        """Twee regels onder het raketje; botst het met een eerder label, dan eronder."""
        x = it["x"]
        net = LS.parse_iso(x["net"])
        line1 = f"{x.get('rocket', '')} · {x.get('mission', '')}"[:44]
        line2 = LS.countdown(net) if net else ""
        if it["flying"]:
            line2 += "  ·  " + t("launch.map_estimate")
        f = QFont(FONT_UI, 9)
        f.setBold(True)
        p.setFont(f)
        fm = p.fontMetrics()
        w = max(fm.horizontalAdvance(line1), fm.horizontalAdvance(line2)) + 8
        h = 2 * fm.height() + 4
        box = QRectF(c.x() - w / 2, c.y() + 14, w, h)
        labels = getattr(self, "_labels", [])
        while any(box.intersects(b) for b in labels):
            box.translate(0, h + 2)
        labels.append(QRectF(box))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(10, 14, 28, 170))           # leesbaar op elke kaart
        p.drawRoundedRect(box, 5, 5)
        for i, (txt, col) in enumerate(((line1, QColor(255, 225, 200)), (line2, QColor(255, 170, 90)))):
            tw = fm.horizontalAdvance(txt)
            p.setPen(col)
            p.drawText(QPointF(c.x() - tw / 2, box.top() + 2 + fm.ascent() + i * fm.height()), txt)
