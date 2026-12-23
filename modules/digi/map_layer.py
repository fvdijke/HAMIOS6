"""
Map layer of the digital-mode decoder: the stations heard, as dots with a
great-circle line from the QTH. Stations stay for the keep time (cfg.digi_map_keep_min, 0 = for
good): full until 80 % of it, then fading; the callsign goes at 90 %, the path at 95 %, the station at
100 %. The station picked in the
decoder window gets a solid line in the accent colour and a ring.
"""

from __future__ import annotations

import math
import time
from html import escape

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QGraphicsItem

from ..layers import MAP_H, MAP_W, FitText, _path_polylines, _xy, zoom_k
from ..fonts import MONO as FONT_MONO, UI as FONT_UI

KEEP_S = 15 * 60          # default: stations stay on the map this long after the last decode
# Steps over the keep time: full until 80 %, then fading; callsign gone at 90 %, path at 95 %, all at 100 %
FADE_AT, LABEL_OFF_AT, PATH_OFF_AT = 0.80, 0.90, 0.95
_keep = {"s": float(KEEP_S), "since": 0.0}


def set_keep_minutes(minutes: float, rebase: bool = True, now: float | None = None):
    """Keep time for every decoder-map layer; 0 = for good. rebase: a changed keep time counts from
    now, so nothing disappears because of the change itself (everything stays until it has run)."""
    _keep["s"] = max(0.0, float(minutes or 0)) * 60.0
    if rebase:
        _keep["since"] = now or time.time()


def age_frac(t: float, now: float) -> float:
    """How far through its keep time a station heard at t is (0 … 1 and beyond); 0 for good."""
    if not _keep["s"]:
        return 0.0
    return max(0.0, (now - max(t, _keep["since"])) / _keep["s"])


def fade(a: float) -> float:
    """0 (full) until FADE_AT, then up to 1 (gone) at the end of the keep time."""
    return 0.0 if a < FADE_AT else min(1.0, (a - FADE_AT) / (1.0 - FADE_AT))

KIND_COLORS = {"cq": "#6fe3a1", "me": "#ff9a1f", "": "#9be7ff"}
NO_BAND = "#9be7ff"       # dial frequency unknown

BANDS = [  # (name, from kHz, to kHz) — amateur bands with digital-mode activity
    ("2200m", 135, 138), ("630m", 472, 479), ("160m", 1800, 2000), ("80m", 3500, 4000), ("60m", 5250, 5450),
    ("40m", 7000, 7300), ("30m", 10100, 10150), ("20m", 14000, 14350), ("17m", 18068, 18168),
    ("15m", 21000, 21450), ("12m", 24890, 24990), ("10m", 28000, 29700), ("6m", 50000, 54000),
    ("4m", 70000, 70500), ("2m", 144000, 148000), ("70cm", 430000, 440000),
]


def _spots(right, left):
    """Where a column of callsigns may go, nearest first: right of its dot (or a line lower or higher), then left
    of it, then further away on either side — so a column stays next to its own dot."""
    steps = [0] + [d for k in range(1, 13) for d in (k, -k)]
    near, far = steps[:3], steps[3:]                    # a line away at most, else the other side first
    return ([(d, right) for d in near] + [(d, left) for d in near]
            + [(d, side) for d in far for side in (right, left)])


def base_call(c: str) -> str:
    """PA0ABC/P -> PA0ABC; EA8/PA0ABC -> PA0ABC (the longest part with a digit): one key per station."""
    parts = [p for p in (c or "").upper().split("/") if p]
    if not parts:
        return ""
    return max(parts, key=lambda p: (any(ch.isdigit() for ch in p), len(p)))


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
        key = base_call(call)                       # PA0ABC, PA0ABC/P and EA8/PA0ABC: one station, shown once
        old = self._stations.get(key)
        if old and old["kind"] in ("me",) and kind != "me" and (when or time.time()) - old["t"] < 120:
            kind = old["kind"]                      # keep "calls you" visible for a while
        n = (old.get("n", 0) if old else 0) + 1
        info = dict(info or {})
        dial = info.get("dial_hz") or 0
        band = band_of(dial + (info.get("freq") or 0)) if dial else ""
        self._stations[key] = {"call": call, "lat": lat, "lon": lon, "kind": kind, "t": when or time.time(), "n": n,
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

    def _key_at(self, x: float, y: float, radius: float) -> str:
        best, bd = "", radius * radius
        for key, s in self._shown().items():
            q = _xy(s["lat"], s["lon"])
            d = (q.x() - x) ** 2 + (q.y() - y) ** 2
            if d < bd:
                best, bd = key, d
        return best

    def station_at(self, x: float, y: float, radius: float) -> str:
        """The callsign (as last heard) of the station nearest to x, y within radius, or ""."""
        key = self._key_at(x, y, radius)
        return self._stations[key].get("call", key) if key else ""

    def tooltip_at(self, x: float, y: float, radius: float) -> list[str] | None:
        """Hover card: what was received from this station."""
        key = self._key_at(x, y, radius)
        if not key:
            return None
        s = self._stations[key]
        call = s.get("call", key)
        i = s.get("info", {})
        col = band_color(s.get("band", ""))                     # call in the band colour, as on the map
        head = f"<b style='color:{col};font-size:10pt;'>{escape(call)}</b>"
        if i.get("country"):
            head += f"  <span style='color:#C8D0DC;'>{escape(str(i['country']))}</span>"
        rows = [head]
        where = []
        if i.get("grid"):
            where.append(f"<b>{escape(str(i['grid']))}</b>")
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
            rows.append(f"<span style='color:#9be7ff;font-family:{FONT_MONO},monospace;'>{escape(str(i['msg']))}</span>")
        ago = max(0, int((time.time() - s["t"]) / 60))
        when = time.strftime("%H:%M:%S", time.gmtime(s["t"]))
        more = f" · {s.get('n', 1)}×" if s.get("n", 1) > 1 else ""
        rows.append(f"<span style='color:#7080A0;'>{when} UTC · {ago} min{more}</span>")
        return rows

    def set_selected(self, call: str):
        self._selected = base_call(call) if call else ""
        self.update()

    def clear(self):
        self._stations.clear()
        self._selected = ""
        self.update()

    def stations(self) -> dict:
        return self._stations

    def prune(self, now: float | None = None):
        now = now or time.time()
        for c in [c for c, s in self._stations.items() if age_frac(s["t"], now) >= 1.0 and c != self._selected]:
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
            a = age_frac(s["t"], now)
            if a >= PATH_OFF_AT and not sel:
                continue
            col = QColor("#ff9a1f" if sel else band_color(s.get("band", "")))
            col.setAlphaF(1.0 if sel else 0.65 * (1.0 - fade(a)))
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
            age = 0.0 if sel else fade(age_frac(s["t"], now))
            col = QColor(band_color(s.get("band", "")))
            col.setAlphaF(1.0 - 0.9 * age)
            r = (7 if sel else 5) * k
            if s["kind"] in ("cq", "me"):
                kc = QColor(KIND_COLORS[s["kind"]])
                kc.setAlphaF(1.0 - 0.9 * age)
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
        f = QFont(FONT_UI, self._font_size)
        f.setBold(True)
        painter.setFont(f)
        # callsigns that would fall on top of each other go below each other: stations on (nearly) the same point
        # form one column (picked / newest on top); a column that would hit another moves as a whole, to the
        # nearest free line right of its dot, else left of it
        fm = QFontMetricsF(f)
        lh = fm.height()
        groups: list[list] = []                                 # [dot, [(name, colour), …]]
        for call, s in reversed(order):                         # newest first (the picked one is drawn last = newest)
            if age_frac(s["t"], now) >= LABEL_OFF_AT and call != self._selected:
                continue
            dot = ft.at(_xy(s["lat"], s["lon"]))
            g = next((g for g in groups if abs(g[0].x() - dot.x()) < 3 and abs(g[0].y() - dot.y()) < 3), None)
            if g is None:
                g = [dot, []]
                groups.append(g)
            g[1].append((s.get("call", call), QColor(band_color(s.get("band", "")))))
        placed: list[QRectF] = [QRectF(p.x() - 6, p.y() - 6, 12, 12)          # labels never cover a dot
                                for p in [ft.at(_xy(*self._qth))] + [ft.at(_xy(s["lat"], s["lon"])) for _, s in order]]
        labels = []
        for dot, names in groups:
            w = max(fm.horizontalAdvance(n) for n, _ in names) + 2
            right = QRectF(dot.x() + 8, dot.y() - 7 - fm.ascent(), w, lh * len(names))
            left = QRectF(dot.x() - 8 - w, right.top(), w, right.height())
            r = next((c for c in (side.translated(0, k * lh) for k, side in _spots(right, left))
                      if not any(c.intersects(q) for q in placed)), right)
            placed.append(r)
            for i, (name, col) in enumerate(names):
                x = r.left() + 1 if r.left() > dot.x() else r.right() - 1 - fm.horizontalAdvance(name)
                labels.append((name, QPointF(x, r.top() + fm.ascent() + i * lh), col))
        for name, pt, col in labels:                            # text in the band colour; CQ / you: the ring
            painter.setPen(QColor(4, 6, 10, 200))
            painter.drawText(pt + QPointF(1, 1), name)
            painter.setPen(col)
            painter.drawText(pt, name)
        ft.end()
