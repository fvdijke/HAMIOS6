"""
HAMIOS 6.2 — meteoren op de kaart.

MskLayer       live meteor scatter: MSK144-verbindingen van het afgelopen uur
               (PSK Reporter). Een lijn per pad, en een vonkje halverwege: daar,
               op ~100 km hoogte, zat het meteoorspoor dat het signaal weerkaatste.
               Nieuwe paden (< 3 min) pulseren; oudere vervagen.
FireballLayer  vuurbollen (bolides) van de laatste twee jaar, NASA CNEOS. Grootte =
               geschatte inslagenergie; recente vuurbollen helderder. Bij de
               grootste kunnen meteorieten zijn gevallen. NASA meldt ze pas na
               enkele weken.

Beide tekenen hun stippen en vonkjes in vaste schermpixels (zoals de lanceerlaag)
en geven bij een klik een kaartje (tooltip_at).
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import threading
import time
import urllib.request

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsObject

from modules import meteors as MT
from modules.layers import MAP_W, MAP_H, _maidenhead_to_latlon, _on_screen, _xy

from .strings import t

MSK_URL = ("https://pskreporter.info/cgi-bin/pskquery5.pl"
           "?encap=0&callback=_&statistics=0&noactive=1&nolocator=1"
           "&lastseenminutes=60&rronly=1&flowstart=0&mode=MSK144&appcontact=HAMIOS6")
FIREBALL_URL = "https://ssd-api.jpl.nasa.gov/fireball.api?req-loc=true&date-min={d}"
FIREBALL_DAYS = 730

from modules.band_colors import BAND_COLORS as _BC   # one palette for the whole app
BAND_COLORS = {b: QColor(c) for b, c in _BC.items()}
FIRE = QColor(255, 122, 60)


def _offline() -> bool:
    return os.environ.get("HAMIOS_OFFLINE") == "1"


def _ua() -> str:
    from modules.version import USER_AGENT
    return USER_AGENT


def _get_json(url: str, timeout: int = 25):
    req = urllib.request.Request(url, headers={"User-Agent": _ua()})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))


def _fmt_time(ts: float) -> str:
    from modules import qtime as QT
    d = QT.local(dt.datetime.fromtimestamp(ts, dt.timezone.utc))
    return d.strftime("%H:%M")


class _Fetched(QObject):
    done = Signal(object)            # data of None bij een fout


# ══════════════════════════════════════════════════════════════════════════════
class MskLayer(QGraphicsObject):
    updated = Signal(list)           # [rapport-dicts], nieuwste eerst

    FRESH_S = 180
    PULSE_R = 21.0                   # px: grootste pulsring + lijn
    FADE_EVERY = 10.0                # s: paden en vonkjes vervagen in een uur; vaker hertekenen is niet te zien
    MAX_AGE_S = 3600

    def __init__(self, core):
        super().__init__()
        self._core = core
        self.reports: list[dict] = []
        self.fetched_at = 0.0
        self.setZValue(6.2)
        self.setCacheMode(QGraphicsObject.CacheMode.NoCache)
        self._busy = False
        self._sig = _Fetched()
        self._sig.done.connect(self._on_data)
        self.timer = QTimer(self)                  # interval: Core.apply_intervals (bron 'msk')
        self.timer.timeout.connect(self.fetch)
        self.timer.start(5 * 60_000)
        self._pulse = QTimer(self)                 # alleen als er verse paden zijn
        self._pulse.timeout.connect(self._pulse_step)
        self._last_rects: list = []                # gebieden van de vorige pulsringen
        self._drawn = 0.0                          # laatste keer dat de laag zelf getekend is (monotonic)
        QTimer.singleShot(9000, self, self.fetch)

    # ── ophalen ──────────────────────────────────────────────────────────────
    def fetch(self):
        if self._busy or _offline():
            return
        self._busy = True
        sig = self._sig

        def run():
            try:
                data = MT.parse_msk(_get_json(MSK_URL), _maidenhead_to_latlon)
            except Exception:
                data = None
            try:
                sig.done.emit(data)
            except RuntimeError:                    # laag al opgeruimd
                pass
        threading.Thread(target=run, daemon=True, name="msk144").start()

    def _on_data(self, data):
        self._busy = False
        if data is None:
            self._core.mark_source("msk", False)
            return                                  # laatste goede paden blijven staan
        self.set_reports(data)
        self._core.mark_source("msk", True)

    def set_reports(self, reports: list[dict], now: float | None = None):
        self.reports = list(reports)
        self.fetched_at = now or time.time()
        self._tick()
        self.updated.emit(list(self.reports))

    def _tick(self):
        fresh = any(time.time() - r["t"] < self.FRESH_S for r in self.reports)
        if fresh and self.isVisible():
            if not self._pulse.isActive():
                self._pulse.start(120)
        else:
            self._pulse.stop()
        self.update()

    def _views(self) -> list:
        """Kaarten die de bewegende ringen zelf boven een beeldbuffer tekenen (StyledMapView)."""
        sc = self.scene()
        return [v for v in sc.views() if getattr(v, "draws_rings", False)] if sc is not None else []

    def _pulse_step(self):
        """Eén beeld van de pulserende ringen. Alleen hun eigen gebied: de hele laag (en dus de
        hele kaart) acht keer per seconde hertekenen kostte een volle processorkern."""
        now = time.time()
        fresh = [r for r in self.reports if now - r["t"] < self.FRESH_S]
        views = self._views()
        if not fresh or not self.isVisible() or not views or time.monotonic() - self._drawn > self.FADE_EVERY:
            self._tick()
            return
        if not _on_screen(self):
            return
        pts = [_xy(*self.midpoint(r)) for r in fresh]
        for v in views:
            h = self.PULSE_R / (v.viewportTransform().m11() or 1.0)
            rects = [QRectF(q.x() - h, q.y() - h, 2 * h, 2 * h) for q in pts]
            v.ring_update(rects + self._last_rects)
            self._last_rects = rects

    # ── tekenen ──────────────────────────────────────────────────────────────
    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, MAP_W, MAP_H)

    @staticmethod
    def midpoint(r: dict) -> tuple[float, float]:
        (la1, lo1), (la2, lo2) = r["tx_ll"], r["rx_ll"]
        if abs(lo2 - lo1) > 180:                    # over de datumgrens: de korte kant
            lo2 += 360 if lo2 < lo1 else -360
        lo = (lo1 + lo2) / 2
        return (la1 + la2) / 2, ((lo + 180) % 360) - 180

    def paint(self, p: QPainter, option, widget=None):
        if not self.reports:
            return
        self._drawn = time.monotonic()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        now = time.time()
        T = p.worldTransform()
        s = T.m11() or 1.0
        for r in sorted(self.reports, key=lambda r: r["t"]):           # nieuwste bovenop
            age = max(0.0, now - r["t"])
            f = max(0.0, 1.0 - age / self.MAX_AGE_S)
            col = BAND_COLORS.get(r["band"], QColor(200, 220, 255))
            a, b = _xy(*r["tx_ll"]), _xy(*r["rx_ll"])
            if abs(r["tx_ll"][1] - r["rx_ll"][1]) <= 180:
                c = QColor(col)
                c.setAlpha(int(40 + 120 * f))
                p.setPen(QPen(c, (0.8 + 0.8 * f) / s))
                p.drawLine(a, b)
            p.save()
            p.resetTransform()
            for q in (a, b):                        # stations
                c = QColor(col)
                c.setAlpha(int(90 + 120 * f))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(c)
                p.drawEllipse(T.map(q), 2.2, 2.2)
            m = T.map(_xy(*self.midpoint(r)))       # het meteoorspoor
            self._spark(p, m, col, f)
            p.restore()
        if not self._views():
            self.paint_pulses(p)

    def paint_pulses(self, p: QPainter):
        """De uitdijende ringen om verse vonkjes (< 3 min); de kaart roept dit aan."""
        now = time.time()
        fresh = [r for r in self.reports if now - r["t"] < self.FRESH_S]
        if not fresh:
            return
        T = p.worldTransform()
        ph = (now % 1.4) / 1.4
        p.save()
        p.resetTransform()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for r in fresh:
            c = QColor(BAND_COLORS.get(r["band"], QColor(200, 220, 255)))
            c.setAlpha(int(200 * (1 - ph)))
            p.setPen(QPen(c, 1.6))
            p.drawEllipse(T.map(_xy(*self.midpoint(r))), 5 + 14 * ph, 5 + 14 * ph)
        p.restore()

    @staticmethod
    def _spark(p: QPainter, c: QPointF, col: QColor, f: float):
        """Vonkje van vier punten met een kern: het weerkaatsende meteoorspoor."""
        r = 4.5 + 2.5 * f
        path = QPainterPath()
        path.moveTo(c.x(), c.y() - r)
        for dx, dy in ((1, -1), (r, 0), (1, 1), (0, r), (-1, 1), (-r, 0), (-1, -1)):
            if abs(dx) == 1:
                path.lineTo(c.x() + dx * r * 0.22, c.y() + dy * r * 0.22)
            else:
                path.lineTo(c.x() + dx, c.y() + dy)
        path.lineTo(c.x(), c.y() - r)
        glow = QColor(col)
        glow.setAlpha(int(40 + 60 * f))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(c, r * 1.1, r * 1.1)
        core = QColor(255, 255, 255, int(120 + 135 * f))
        p.setBrush(core)
        p.drawPath(path)

    # ── klikken ──────────────────────────────────────────────────────────────
    def tooltip_at(self, x: float, y: float, radius: float) -> list[str] | None:
        best, bd = None, radius * radius
        for r in self.reports:
            for ll in (self.midpoint(r), r["tx_ll"], r["rx_ll"]):
                q = _xy(*ll)
                d = (q.x() - x) ** 2 + (q.y() - y) ** 2
                if d < bd:
                    best, bd = r, d
        if best is None:
            return None
        r = best
        ago = max(0, int((time.time() - r["t"]) / 60))
        return [f"<b style='color:#8fe8ff;font-size:10pt;'>{r['tx']}</b>"
                f"  <span style='color:#7080A0;'>→</span>  <b style='color:#c9e7ff;'>{r['rx']}</b>",
                f"<span style='color:#FFF176;'>{r['hz'] / 1e6:.3f} MHz</span>  {r['band']}  <b>MSK144</b>"
                f"  SNR {r['snr']:+d} dB",
                t("meteor.tip_path", km=f"{r['km']:,}".replace(",", "."), t=_fmt_time(r["t"]), ago=ago)]


# ══════════════════════════════════════════════════════════════════════════════
class FireballLayer(QGraphicsObject):
    updated = Signal(list)

    def __init__(self, core):
        super().__init__()
        self._core = core
        self.fireballs: list[dict] = []
        self.setZValue(6.1)
        self.setCacheMode(QGraphicsObject.CacheMode.NoCache)
        self._busy = False
        self._sig = _Fetched()
        self._sig.done.connect(self._on_data)
        self._load_cache()
        self.timer = QTimer(self)                   # elk uur kijken of de cache oud is
        self.timer.timeout.connect(self.auto)
        self.timer.start(3_600_000)
        QTimer.singleShot(15_000, self, self.auto)

    # ── cache ────────────────────────────────────────────────────────────────
    @staticmethod
    def cache_file() -> str:
        from modules._appdir import APP_DIR
        return os.path.join(APP_DIR, "config", "hamios_fireballs.json")

    def _load_cache(self):
        try:
            with open(self.cache_file(), encoding="utf-8") as f:
                c = json.load(f)
            self.fetched_at = float(c.get("fetched", 0))
            self.fireballs = MT.parse_fireballs(c.get("data") or {})
        except (OSError, ValueError, TypeError):
            self.fetched_at = 0.0

    def _save_cache(self, raw: dict):
        try:
            os.makedirs(os.path.dirname(self.cache_file()), exist_ok=True)
            tmp = self.cache_file() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"fetched": time.time(), "data": raw}, f)
            os.replace(tmp, self.cache_file())
        except OSError:
            pass

    # ── ophalen ──────────────────────────────────────────────────────────────
    def auto(self, force: bool = False):
        from . import sources as SRC
        mins = SRC.minutes(self._core.cfg, "fireballs")
        if not force and (mins <= 0 or time.time() - self.fetched_at < mins * 60 - 30):
            return
        self.fetch()

    def fetch(self):
        if self._busy or _offline():
            return
        self._busy = True
        sig = self._sig
        since = (dt.date.today() - dt.timedelta(days=FIREBALL_DAYS)).isoformat()

        def run():
            try:
                raw = _get_json(FIREBALL_URL.format(d=since))
                if "fields" not in raw:
                    raw = None
            except Exception:
                raw = None
            try:
                sig.done.emit(raw)
            except RuntimeError:
                pass
        threading.Thread(target=run, daemon=True, name="fireballs").start()

    def _on_data(self, raw):
        self._busy = False
        if raw is None:
            self._core.mark_source("fireballs", False)
            return
        self._save_cache(raw)
        self.fetched_at = time.time()
        self.set_fireballs(MT.parse_fireballs(raw))
        self._core.mark_source("fireballs", True)

    def set_fireballs(self, fb: list[dict]):
        self.fireballs = list(fb)
        self.update()
        self.updated.emit(list(self.fireballs))

    # ── tekenen ──────────────────────────────────────────────────────────────
    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, MAP_W, MAP_H)

    @staticmethod
    def radius_px(fb: dict) -> float:
        kt = fb.get("kt") or 0.05
        return 3.0 + 3.2 * math.log10(1 + 10 * kt)

    def paint(self, p: QPainter, option, widget=None):
        if not self.fireballs:
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        T = p.worldTransform()
        now = dt.datetime.now(dt.timezone.utc)
        p.save()
        p.resetTransform()
        for fb in sorted(self.fireballs, key=lambda f: f["t"]):          # nieuwste bovenop
            days = (now - fb["t"]).total_seconds() / 86400
            f = max(0.25, 1.0 - days / FIREBALL_DAYS)
            c = T.map(_xy(fb["lat"], fb["lon"]))
            r = self.radius_px(fb)
            glow = QColor(FIRE)
            glow.setAlpha(int(70 * f))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(c, r * 1.9, r * 1.9)
            body = QColor(FIRE)
            body.setAlpha(int(110 + 130 * f))
            p.setBrush(body)
            p.setPen(QPen(QColor(255, 230, 190, int(140 + 100 * f)), 1.0))
            p.drawEllipse(c, r, r)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 250, 230, int(160 + 90 * f)))
            p.drawEllipse(c, r * 0.35, r * 0.35)
            if days < 60:                           # recent: een ring eromheen
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(255, 200, 120, 200), 1.2))
                p.drawEllipse(c, r + 4, r + 4)
        p.restore()

    # ── klikken ──────────────────────────────────────────────────────────────
    def tooltip_at(self, x: float, y: float, radius: float) -> list[str] | None:
        best, bd = None, radius * radius
        for fb in self.fireballs:
            q = _xy(fb["lat"], fb["lon"])
            d = (q.x() - x) ** 2 + (q.y() - y) ** 2
            if d < bd:
                best, bd = fb, d
        if best is None:
            return None
        fb = best
        from modules import qtime as QT
        when = QT.local(fb["t"]).strftime("%Y-%m-%d %H:%M")
        rows = [f"<b style='color:#ff9a5c;font-size:10pt;'>{t('meteor.fireball')}</b>"
                f"  <span style='color:#7080A0;'>{when}</span>"]
        bits = []
        if fb.get("kt") is not None:
            bits.append(t("meteor.tip_kt", kt=f"{fb['kt']:g}"))
        if fb.get("energy_j"):
            bits.append(t("meteor.tip_energy", e=f"{fb['energy_j'] / 1e10:g}"))
        if bits:
            rows.append("  ·  ".join(bits))
        bits = []
        if fb.get("alt_km") is not None:
            bits.append(t("meteor.tip_alt", km=f"{fb['alt_km']:g}"))
        if fb.get("vel") is not None:
            bits.append(t("meteor.tip_vel", v=f"{fb['vel']:g}"))
        if bits:
            rows.append("  ·  ".join(bits))
        rows.append(f"<span style='color:#7080A0;'>{abs(fb['lat']):.1f}°{'N' if fb['lat'] >= 0 else 'S'}"
                    f" {abs(fb['lon']):.1f}°{'E' if fb['lon'] >= 0 else 'W'} · NASA CNEOS</span>")
        return rows
