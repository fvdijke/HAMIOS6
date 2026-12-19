"""
Map layer of the digital-mode decoder: the stations heard, as dots with a
great-circle line from the QTH. Older stations fade; the station picked in the
decoder window gets a solid line in the accent colour and a ring.
"""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QGraphicsItem

from ..layers import MAP_H, MAP_W, FitText, _path_polylines, _xy, zoom_k

KEEP_S = 15 * 60          # stations stay on the map this long after the last decode
KIND_COLORS = {"cq": "#6fe3a1", "me": "#ff9a1f", "": "#9be7ff"}
NO_BAND = "#9be7ff"       # dial frequency unknown

BANDS = [  # (name, from kHz, to kHz) — amateur bands with digital-mode activity
    ("2200m", 135, 138), ("630m", 472, 479), ("160m", 1800, 2000), ("80m", 3500, 4000), ("60m", 5250, 5450),
    ("40m", 7000, 7300), ("30m", 10100, 10150), ("20m", 14000, 14350), ("17m", 18068, 18168),
    ("15m", 21000, 21450), ("12m", 24890, 24990), ("10m", 28000, 29700), ("6m", 50000, 54000),
    ("4m", 70000, 70500), ("2m", 144000, 148000), ("70cm", 430000, 440000),
]


def band_of(hz: float) -> str:
    khz = (hz or 0) / 1000
    return next((n for n, a, b in BANDS if a <= khz <= b), "")


# One colour per band for the whole app (modules/band_colors.py)
from ..band_colors import BAND_COLORS  # noqa: E402,F401


def band_color(band: str) -> str:
    """The band's colour: decoder band column, band chips, decoder map dots, paths and legend."""
    from ..band_colors import band_color as _bc
    return _bc(band) if band else NO_BAND


def great_circle(lat1, lon1, lat2, lon2, steps: int = 64) -> list:
    """Points along the great circle, with None where the line crosses the date line."""
    p1, l1, p2, l2 = map(math.radians, (lat1, lon1, lat2, lon2))
    d = 2 * math.asin(math.sqrt(math.sin((p2 - p1) / 2) ** 2
                                + math.cos(p1) * math.cos(p2) * math.sin((l2 - l1) / 2) ** 2))
    if d < 1e-9:
        return [(lat1, lon1), (lat2, lon2)]
    pts, prev = [], None
    for i in range(steps + 1):
        f = i / steps
        a = math.sin((1 - f) * d) / math.sin(d)
        b = math.sin(f * d) / math.sin(d)
        x = a * math.cos(p1) * math.cos(l1) + b * math.cos(p2) * math.cos(l2)
        y = a * math.cos(p1) * math.sin(l1) + b * math.cos(p2) * math.sin(l2)
        z = a * math.sin(p1) + b * math.sin(p2)
        lat = math.degrees(math.atan2(z, math.hypot(x, y)))
        lon = math.degrees(math.atan2(y, x))
        if prev is not None and abs(lon - prev) > 180:
            pts.append(None)
        pts.append((lat, lon))
        prev = lon
    return pts


class DigiStationsLayer(QGraphicsItem):
    def __init__(self):
        super().__init__()
        self.setZValue(7)
        self._qth = (52.0, 5.0)
        self._stations: dict[str, dict] = {}       # call -> {lat, lon, kind, t}
        self._selected = ""
        self._font_size = 9
        self._hidden: set[str] = set()             # bands switched off in the decoder legend
        self.show_paths = True                     # layers of the decoder map
        self.show_labels = True
        self.size_k = 1.0                          # >1 on a smaller map: dots and labels keep their screen size

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, MAP_W, MAP_H)

    def set_qth(self, lat: float, lon: float):
        self._qth = (lat, lon)
        self.update()

    def add(self, call: str, lat: float, lon: float, kind: str, when: float | None = None,
            info: dict | None = None):
        """info (for the hover card): country, grid, km, bearing, snr, freq, msg, mode, dial_hz."""
        if not call:
            return
        old = self._stations.get(call)
        if old and old["kind"] in ("me",) and kind != "me" and (when or time.time()) - old["t"] < 120:
            kind = old["kind"]                      # keep "calls you" visible for a while
        n = (old.get("n", 0) if old else 0) + 1
        info = dict(info or {})
        dial = info.get("dial_hz") or 0
        band = band_of(dial + (info.get("freq") or 0)) if dial else ""
        self._stations[call] = {"lat": lat, "lon": lon, "kind": kind, "t": when or time.time(), "n": n,
                                "info": info, "band": band,
                                "path": _path_polylines(great_circle(*self._qth, lat, lon))}
        self.update()

    def set_font_size(self, size: int):
        self._font_size = max(6, int(size))
        self.update()

    def set_hidden_bands(self, bands):
        self._hidden = set(bands or ())
        self.update()

    def bands_heard(self) -> dict:
        """{band: number of stations} ('' = band unknown)."""
        out: dict[str, int] = {}
        for s in self._stations.values():
            out[s.get("band", "")] = out.get(s.get("band", ""), 0) + 1
        return out

    def _shown(self) -> dict:
        return {c: s for c, s in self._stations.items() if s.get("band", "") not in self._hidden}

    def station_at(self, x: float, y: float, radius: float) -> str:
        best, bd = "", radius * radius
        for call, s in self._shown().items():
            q = _xy(s["lat"], s["lon"])
            d = (q.x() - x) ** 2 + (q.y() - y) ** 2
            if d < bd:
                best, bd = call, d
        return best

    def tooltip_at(self, x: float, y: float, radius: float) -> list[str] | None:
        """Hover card: what was received from this station."""
        call = self.station_at(x, y, radius)
        if not call:
            return None
        s = self._stations[call]
        i = s.get("info", {})
        col = KIND_COLORS.get(s["kind"], KIND_COLORS[""])
        head = f"<b style='color:{col};font-size:10pt;'>{call}</b>"
        if i.get("country"):
            head += f"  <span style='color:#C8D0DC;'>{i['country']}</span>"
        rows = [head]
        where = []
        if i.get("grid"):
            where.append(f"<b>{i['grid']}</b>")
        if i.get("km"):
            where.append(f"{i['km']} km")
        if i.get("bearing") is not None:
            where.append(f"{i['bearing']:.0f}°")
        if where:
            rows.append("  ·  ".join(where))
        sig = []
        if i.get("snr") is not None:
            sig.append(f"<span style='color:#FFF176;'>{i['snr']:+d} dB</span>")
        if i.get("mode"):
            sig.append(f"<b>{i['mode']}</b>")
        if s.get("band"):
            sig.append(f"<b style='color:{band_color(s['band'])};'>{s['band']}</b>")
        if i.get("freq"):
            hz = i["freq"]
            dial = i.get("dial_hz") or 0
            sig.append(f"{(dial + hz) / 1e6:.6f} MHz" if dial else f"{hz:.0f} Hz")
        if sig:
            rows.append("  ".join(sig))
        if i.get("msg"):
            rows.append(f"<span style='color:#9be7ff;font-family:Consolas,monospace;'>{i['msg']}</span>")
        ago = max(0, int((time.time() - s["t"]) / 60))
        when = time.strftime("%H:%M:%S", time.gmtime(s["t"]))
        more = f" · {s.get('n', 1)}×" if s.get("n", 1) > 1 else ""
        rows.append(f"<span style='color:#7080A0;'>{when} UTC · {ago} min{more}</span>")
        return rows

    def set_selected(self, call: str):
        self._selected = call or ""
        self.update()

    def clear(self):
        self._stations.clear()
        self._selected = ""
        self.update()

    def stations(self) -> dict:
        return self._stations

    def prune(self, now: float | None = None):
        now = now or time.time()
        for c in [c for c, s in self._stations.items() if now - s["t"] > KEEP_S and c != self._selected]:
            del self._stations[c]
        self.update()

    def paint(self, painter: QPainter, option, widget=None):
        shown = self._shown()
        if not shown:
            return
        now = time.time()
        k = zoom_k(self, painter) * self.size_k
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        order = sorted(shown.items(), key=lambda cs: (cs[0] == self._selected, cs[1]["t"]))
        for call, s in order:                                   # lines: band colour
            if not self.show_paths and call != self._selected:
                continue
            sel = call == self._selected
            age = max(0.0, min(1.0, (now - s["t"]) / KEEP_S))
            col = QColor("#ff9a1f" if sel else band_color(s.get("band", "")))
            col.setAlphaF(1.0 if sel else 0.65 - 0.45 * age)
            pen = QPen(col, 2.4 if sel else 1.1)
            pen.setCosmetic(True)
            if not sel:
                pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            for poly in s["path"]:
                painter.drawPolyline(poly)
        ring = QPen(QColor(4, 6, 10, 220), 1.5 * k)
        for call, s in order:                                   # dots: band colour, ring = CQ / calls you
            sel = call == self._selected
            age = max(0.0, min(1.0, (now - s["t"]) / KEEP_S))
            col = QColor(band_color(s.get("band", "")))
            col.setAlphaF(1.0 - 0.6 * age)
            r = (7 if sel else 5) * k
            if s["kind"] in ("cq", "me"):
                kc = QColor(KIND_COLORS[s["kind"]])
                kc.setAlphaF(1.0 - 0.5 * age)
                painter.setPen(QPen(kc, 2.2 * k))
                r += 1 * k
            else:
                painter.setPen(ring)
            painter.setBrush(col)
            painter.drawEllipse(_xy(s["lat"], s["lon"]), r, r)
            if sel:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor("#ff9a1f"), 2 * k))
                painter.drawEllipse(_xy(s["lat"], s["lon"]), 11 * k, 11 * k)
        qp = _xy(*self._qth)                                    # QTH
        painter.setPen(QPen(QColor("#ff9a1f"), 2 * k))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(qp, 9 * k, 9 * k)
        painter.setBrush(QColor("#ff9a1f"))
        painter.drawEllipse(qp, 3.5 * k, 3.5 * k)
        if not self.show_labels:
            return
        ft = FitText(painter, k)                                # labels
        f = QFont("Segoe UI", self._font_size)
        f.setBold(True)
        painter.setFont(f)
        for call, s in order:
            age = (now - s["t"]) / KEEP_S
            if age > 0.5 and call != self._selected:
                continue
            col = QColor(KIND_COLORS[s["kind"]] if s["kind"] in ("cq", "me") else band_color(s.get("band", "")))
            if call == self._selected:
                col = QColor("#ff9a1f")
            pt = ft.at(_xy(s["lat"], s["lon"]), 9, -7)
            painter.setPen(QColor(4, 6, 10, 200))
            painter.drawText(pt + QPointF(1, 1), call)
            painter.setPen(col)
            painter.drawText(pt, call)
        ft.end()
