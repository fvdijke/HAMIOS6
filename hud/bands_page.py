"""
HAMIOS 6 — Bands view.

Links de band radar: elke ring is een band (binnen 160 m, buiten 10 m), elk
vakje een UTC-uur van vandaag, de kleur de kans uit het centrale model. In de
opening bovenaan staan de bandnamen; de wijzer is nu. In het midden MUF en LUF.

Rechts drie kaartjes (oordeel · let op · volgende wissel) en de bandlijst:
status, activiteit van het laatste uur (DX-cluster), aantal spots, beste
richting, frequentie om te proberen (klik = afstemmen) en de modelkans.
"""

from __future__ import annotations

import math
import datetime as _dt

from PySide6.QtCore import Qt, QRectF, QPointF, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
                               QPushButton, QButtonGroup, QToolTip, QFrame)

from modules.i18n import tr

from .qtutil import on, when_visible
from . import bands_model as BM
from . import style as S
from .glass import GlassPanel, caps_label, label
from .strings import t

GAP_DEG = 36.0                     # opening bovenaan voor de bandnamen


def _ang(hour: float) -> float:
    """Uur (0–24) → hoek in graden, 0 = boven, met de klok mee, na de opening."""
    return GAP_DEG / 2 + hour * (360 - GAP_DEG) / 24


def qth_tz(cfg):
    """Tijdzone van de weergave (modules/qtime): QTH-tijd (met/zonder zomertijd) of UTC."""
    from modules import qtime as QT
    return QT.local(_dt.datetime.now(_dt.timezone.utc)).tzinfo


# ══════════════════════════════════════════════════════════════════════════════
class BandRadar(QWidget):
    """Banden × 24 uur in de tijd van je QTH: de wijzer staat op je eigen klok."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.tz = _dt.timezone.utc
        self.off = 0                                  # uren QTH-tijd − UTC (afgerond)
        self.grid: dict[str, list[int]] = {}
        self.now = _dt.datetime.now(_dt.timezone.utc)
        self.muf = self.luf = None
        self.highlight = ""
        self.setMouseTracking(True)
        self.setMinimumSize(320, 320)

    qth = ""

    def set_data(self, grid, now, muf, luf, highlight="", qth: str = ""):
        self.grid, self.now, self.muf, self.luf, self.highlight = grid, now, muf, luf, highlight
        self.qth = qth
        self.update()

    # geometrie: ringen tussen r_in en r_out
    def _geom(self):
        side = min(self.width(), self.height())
        c = QPointF(self.width() / 2, self.height() / 2)
        r_out = side / 2 - 22
        r_in = r_out * 0.32
        ring = (r_out - r_in) / len(BM.RADAR_BANDS)
        return c, r_in, r_out, ring

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c, r_in, r_out, ring = self._geom()
        p.drawPixmap(0, 0, self._rings_pixmap(c, r_in, ring))   # the 240 segments: redrawn only on a change
        # bandnamen in de opening
        f = S.mono_font(max(9, int(ring * 0.62)), QFont.Weight.Bold)
        p.setFont(f)
        for bi, band in enumerate(BM.RADAR_BANDS):
            rm = r_in + (bi + 0.5) * ring
            from modules.band_colors import band_color
            p.setPen(QColor(band_color(band)))            # every band in its own colour
            box = QRectF(c.x() - 30, c.y() - rm - ring / 2, 60, ring)
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, band)
            if band == self.highlight:                    # the advised band: orange underline
                w_ = p.fontMetrics().horizontalAdvance(band)
                p.fillRect(QRectF(c.x() - w_ / 2, box.bottom() - 2, w_, 2), QColor(S.ACCENT))
        # uurlabels
        p.setFont(S.mono_font(11))
        p.setPen(QColor(S.MUTED))
        for h in range(0, 24, 3):
            x, y = _polar(c, r_out + 12, _ang(h))
            p.drawText(QRectF(x - 14, y - 8, 28, 16), Qt.AlignmentFlag.AlignCenter, f"{h:02d}")
        # wijzer = nu
        now = self.now.astimezone(self.tz)              # wijzer = klok van de QTH
        hour = now.hour + now.minute / 60
        x, y = _polar(c, r_out + 2, _ang(hour))
        pen = QPen(QColor(S.ACCENT), 3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        x0, y0 = _polar(c, r_in * 0.92, _ang(hour))
        p.drawLine(QPointF(x0, y0), QPointF(x, y))
        p.setBrush(QColor(S.ACCENT))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(x, y), 5, 5)
        # midden: MUF / LUF
        p.setBrush(QColor(6, 9, 13, 235))
        p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        p.drawEllipse(c, r_in * 0.9, r_in * 0.9)
        p.setPen(QColor(S.MUTED))
        p.setFont(S.ui_font(11))
        p.drawText(QRectF(c.x() - 60, c.y() - r_in * 0.55, 120, 16), Qt.AlignmentFlag.AlignCenter,
                   t("radar.muf_now"))
        p.setPen(QColor(S.ACCENT))
        p.setFont(S.mono_font(int(r_in * 0.36), QFont.Weight.DemiBold))
        p.drawText(QRectF(c.x() - 80, c.y() - r_in * 0.35, 160, r_in * 0.55),
                   Qt.AlignmentFlag.AlignCenter, "—" if self.muf is None else f"{self.muf:.1f}")
        p.setPen(QColor(S.TEXT_2))
        p.setFont(S.ui_font(12))
        luf = "—" if self.luf is None else f"{self.luf:.1f}"
        p.drawText(QRectF(c.x() - 80, c.y() + r_in * 0.22, 160, 18), Qt.AlignmentFlag.AlignCenter,
                   t("radar.mhz_luf", luf=luf))
        if self.qth:                                   # voor welke QTH de radar geldt
            p.setPen(QColor(S.CYAN_LIGHT))
            p.setFont(S.mono_font(11, QFont.Weight.DemiBold))
            p.drawText(QRectF(c.x() - 80, c.y() + r_in * 0.47, 160, 16), Qt.AlignmentFlag.AlignCenter,
                       f"QTH {self.qth}")

    _rings_key = None
    _rings_pix = None

    def _rings_pixmap(self, c, r_in, ring) -> QPixmap:
        """Band rings × 24 hours as one picture; made again only when size, data or time offset change."""
        dpr = self.devicePixelRatioF()
        key = (self.width(), self.height(), dpr, self.off,
               tuple(tuple(self.grid.get(b, ())) for b in BM.RADAR_BANDS))
        if key == self._rings_key and self._rings_pix is not None:
            return self._rings_pix
        pix = QPixmap(max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr)))
        pix.setDevicePixelRatio(dpr)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = []
        for col, a in zip(S.LEVEL_COLORS, S.LEVEL_ALPHA):         # zelfde kleuren als 'Banden nu'
            q = QColor(col)
            q.setAlpha(a)
            pal.append(q)
        for bi, band in enumerate(BM.RADAR_BANDS):
            r0, r1 = r_in + bi * ring + 1, r_in + (bi + 1) * ring - 1
            vals = self.grid.get(band, [0] * 24)       # per UTC-uur
            for h in range(24):                         # h = uur in QTH-tijd
                a0, a1 = _ang(h) + 0.6, _ang(h + 1) - 0.6
                p.fillPath(_segment(c, r0, r1, a0, a1), pal[BM.level_for(vals[(h - self.off) % 24])])
        p.end()
        self._rings_key, self._rings_pix = key, pix
        return pix

    def mouseMoveEvent(self, ev):
        c, r_in, r_out, ring = self._geom()
        dx, dy = ev.position().x() - c.x(), ev.position().y() - c.y()
        r = math.hypot(dx, dy)
        a = (math.degrees(math.atan2(dx, -dy)) + 360) % 360
        if r_in <= r <= r_out and GAP_DEG / 2 <= a <= 360 - GAP_DEG / 2:
            bi = min(len(BM.RADAR_BANDS) - 1, int((r - r_in) // ring))
            h = min(23, int((a - GAP_DEG / 2) / ((360 - GAP_DEG) / 24)))
            band = BM.RADAR_BANDS[bi]
            utc = (h - self.off) % 24
            pct = self.grid.get(band, [0] * 24)[utc]
            QToolTip.showText(ev.globalPosition().toPoint(),
                              t("radar.tip_tz", band=band, h=f"{h:02d}", utc=f"{utc:02d}", pct=pct), self)
        else:
            QToolTip.hideText()


def _polar(c: QPointF, r: float, deg: float) -> tuple[float, float]:
    t_ = math.radians(deg - 90)
    return c.x() + r * math.cos(t_), c.y() + r * math.sin(t_)


def _segment(c: QPointF, r0: float, r1: float, a0: float, a1: float) -> QPainterPath:
    """Ringsegment tussen straal r0..r1 en hoek a0..a1 (0 = boven, met de klok mee)."""
    path = QPainterPath()
    rect_o = QRectF(c.x() - r1, c.y() - r1, 2 * r1, 2 * r1)
    rect_i = QRectF(c.x() - r0, c.y() - r0, 2 * r0, 2 * r0)
    qa0 = 90 - a0                        # Qt: 0 = rechts, tegen de klok in
    span = -(a1 - a0)
    path.arcMoveTo(rect_o, qa0)
    path.arcTo(rect_o, qa0, span)
    path.arcTo(rect_i, qa0 + span, -span)
    path.closeSubpath()
    return path


# ══════════════════════════════════════════════════════════════════════════════
def _hud_sched_class():
    """De v5-24-uursgrafiek met dezelfde kleuren en drempels als de radar en 'Banden nu'."""
    from modules.panels5 import BandSchedWidget

    class _HudBandSched(BandSchedWidget):
        @staticmethod
        def cell_color(pct):
            q = QColor(S.LEVEL_COLORS[BM.level_for(pct)])
            q.setAlpha(S.LEVEL_ALPHA[BM.level_for(pct)])
            bg = QColor(9, 13, 19)                      # op een donkere ondergrond mengen (opaak tekenen)
            a = q.alphaF()
            return QColor(int(q.red() * a + bg.red() * (1 - a)), int(q.green() * a + bg.green() * (1 - a)),
                          int(q.blue() * a + bg.blue() * (1 - a)))
    return _HudBandSched


def HudBandSched(cfg=None, parent=None):
    return _hud_sched_class()(cfg=cfg, parent=parent)


class _TimeAxis(QWidget):
    """Tijd-as onder de kop 'Activiteit': begin · midden · nu van het gekozen venster."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.start = self.mid = self.end = ""
        self.setFixedHeight(16)

    def set_window(self, minutes: int, now):
        start = now - _dt.timedelta(minutes=minutes)
        mid = now - _dt.timedelta(minutes=minutes / 2)
        fmt = "%H:%M" if minutes <= 1440 else ("%d %b" if minutes <= 90 * 1440 else "%b %Y")
        self.start, self.mid = start.strftime(fmt), mid.strftime(fmt)
        self.end = t("bands.axis_now")
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setFont(S.mono_font(9))
        p.setPen(QColor(S.MUTED))
        w, h = self.width(), self.height()
        p.drawText(QRectF(0, 0, w / 3, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.start)
        p.drawText(QRectF(w / 3, 0, w / 3, h), Qt.AlignmentFlag.AlignCenter, self.mid)
        p.drawText(QRectF(2 * w / 3, 0, w / 3, h), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.end)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        for x in (1, w / 2, w - 1):
            p.drawLine(QPointF(x, h - 3), QPointF(x, h))


class Sparkline(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.values: list[int] = []
        self.color = QColor(S.CYAN)
        self.setMinimumHeight(26)

    def set_values(self, values, color: str):
        self.values, self.color = list(values), QColor(color)
        self.update()

    def paintEvent(self, _ev):
        if not self.values or max(self.values) == 0:
            p = QPainter(self)
            p.setPen(QPen(QColor(255, 255, 255, 30), 1, Qt.PenStyle.DashLine))
            p.drawLine(0, self.height() - 4, self.width(), self.height() - 4)
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h, n, top = self.width(), self.height() - 3, len(self.values), max(self.values)
        pts = [QPointF(i * w / (n - 1), h - (v / top) * (h - 4)) for i, v in enumerate(self.values)]
        area = QPainterPath(QPointF(0, h))
        for pt in pts:
            area.lineTo(pt)
        area.lineTo(QPointF(w, h))
        fill = QColor(self.color)
        fill.setAlpha(40)
        p.fillPath(area, fill)
        line = QPainterPath(pts[0])
        for pt in pts[1:]:
            line.lineTo(pt)
        p.setPen(QPen(self.color, 1.6))
        p.drawPath(line)


class _PctBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pct, self.color = 0, QColor(S.CYAN)
        self.setFixedHeight(6)

    def set_value(self, pct: int, color: str):
        self.pct, self.color = pct, QColor(color)
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 20))
        p.drawRoundedRect(self.rect(), 3, 3)
        p.setBrush(self.color)
        p.drawRoundedRect(0, 0, int(self.width() * self.pct / 100), self.height(), 3, 3)


def _window_label(minutes: int) -> str:
    """15 → '15 min', 180 → '3 h', 10080 → '7 d', 129600 → '3 mo', 525600 → '1 yr'."""
    if minutes < 60:
        return t("bands.win.min", n=minutes)
    if minutes < 1440:
        return t("bands.win.h", n=minutes // 60)
    d = minutes // 1440
    if d >= 365:
        return t("bands.win.yr", n=d // 365)
    if d >= 90:
        return t("bands.win.mo", n=d // 30)
    return t("bands.win.d", n=d)


_STATUS = {0: ("band.closed", S.LEVEL_COLORS[0], "rgba(255,93,93,0.14)"),
           1: ("band.fair", S.LEVEL_COLORS[1], "rgba(255,197,66,0.14)"),
           2: ("band.good", S.LEVEL_COLORS[2], "rgba(63,208,255,0.14)"),
           3: ("band.excellent", S.LEVEL_COLORS[3], "rgba(61,220,132,0.14)")}
_COLS = (54, 98, 0, 52, 112, 118, 100)        # 0 = rekt mee


class BandRow(QFrame):
    tune = Signal(str, float)                    # mode, kHz

    def __init__(self, band: str, parent=None):
        super().__init__(parent)
        self.band = band
        self._try = ("FT8", 0.0)
        self.setObjectName("bandrow")
        self.setFixedHeight(46)
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 0, 12, 0)
        h.setSpacing(12)
        from modules.band_colors import band_color
        self.name = label(band, S.mono_font(15, QFont.Weight.DemiBold), band_color(band))   # band colour
        self.chip = label("", S.ui_font(12, QFont.Weight.DemiBold), S.MUTED)
        self.spark = Sparkline()
        self.spots = label("0", S.mono_font(14), S.TEXT)
        self.dir = label("—", S.ui_font(13), S.TEXT_2)
        self.try_btn = QPushButton("")
        self.try_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.try_btn.setFont(S.mono_font(12))
        self.try_btn.setStyleSheet(f"QPushButton {{ color: {S.CYAN_LIGHT}; background: transparent;"
                                   f" border: none; text-align: left; }}"
                                   f"QPushButton:hover {{ color: {S.ACCENT}; }}"
                                   f"QPushButton:disabled {{ color: {S.MUTED}; }}")
        self.try_btn.clicked.connect(lambda: self.tune.emit(*self._try))
        from . import tuned as TU
        TU.mark(self.try_btn, lambda: int(round(self._try[1] * 1000)) if self._try[1] else None)
        pct_box = QHBoxLayout()
        pct_box.setSpacing(6)
        self.bar = _PctBar()
        self.pct = label("", S.mono_font(12), S.TEXT)
        self.pct.setFixedWidth(38)
        pct_box.addWidget(self.bar, 1)
        pct_box.addWidget(self.pct)
        holder = QWidget()
        holder.setLayout(pct_box)
        widgets = [self.name, self.chip, self.spark, self.spots, self.dir, self.try_btn, holder]
        for w_, cw in zip(widgets, _COLS):
            if cw:
                w_.setFixedWidth(cw)
            h.addWidget(w_, 0 if cw else 1, Qt.AlignmentFlag.AlignVCenter)

    def set_row(self, pct: int, activity: list[int], spots: int, direction: str,
                try_mode: str, try_khz: float, highlight: bool, trend: int):
        lvl = BM.level_for(pct)
        key, fg, bg = _STATUS[lvl]
        arrow = " ▲" if trend > 0 else (" ▼" if trend < 0 else "")
        self.chip.setText(tr(key) if key.startswith("adv.") else t(key) + arrow)
        self.chip.setStyleSheet(f"color: {fg}; background: {bg}; border-radius: 10px; padding: 3px 9px;")
        color = S.ACCENT if highlight else (fg if lvl < 2 else S.CYAN)
        self.spark.set_values(activity or [0] * 12, color)
        self.spots.setText(str(spots))
        self.dir.setText(direction)
        self._try = (try_mode, try_khz)
        self.try_btn.setText(f"{try_khz / 1000:.3f} {try_mode}" if try_khz else "—")
        self.try_btn.setToolTip(t("bands.try_tip"))
        from . import tuned as TU
        TU.refresh(self.try_btn)
        self.bar.set_value(pct, color)
        self.pct.setText(f"{pct}%")
        self.name.setStyleSheet(f"color: {S.ACCENT if highlight else S.TEXT}; background: transparent;")
        self.setStyleSheet("QFrame#bandrow { background: %s; border-radius: 8px; }"
                           % ("rgba(255,154,31,0.08)" if highlight else "transparent"))


class _InfoBlock(QWidget):
    """Kopje + regels rijke tekst (Openingen vandaag, Spots per continent)."""

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("info")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QWidget#info { background: rgba(255,255,255,0.04);"
                           " border: 1px solid rgba(255,255,255,0.06); border-radius: 12px; }")
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(6)
        self.title = caps_label(title)
        v.addWidget(self.title)
        self.body = label("", S.mono_font(12), S.TEXT_2)
        self.body.setTextFormat(Qt.TextFormat.RichText)
        self.body.setWordWrap(True)
        v.addWidget(self.body)
        v.addStretch(1)

    def set_html(self, html: str):
        self.body.setText(html)


def shift_grid(grid: dict, off: int) -> dict:
    """Uurwaarden (index = UTC-uur) naar een andere tijdzone: index = UTC-uur + off."""
    out = {}
    for b, vals in grid.items():
        vals = list(vals)
        n = len(vals)
        out[b] = [vals[(h - off) % n] for h in range(n)] if n == 24 else vals
    return out


def openings_today(grid: dict, bands: list) -> dict:
    """band → [(van_uur, tot_uur)] (in de tijd van de grid-index) waarin de band open is (≥ 50 %), vandaag."""
    out = {}
    for b in bands:
        vals = grid.get(b, [])
        wins, start = [], None
        for h, v in enumerate(list(vals) + [0]):
            if v >= 50 and start is None:
                start = h
            elif v < 50 and start is not None:
                wins.append((start, h))
                start = None
        out[b] = wins
    return out


class _InfoCard(QWidget):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("info")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QWidget#info { background: rgba(255,255,255,0.04);"
                           " border: 1px solid rgba(255,255,255,0.06); border-radius: 12px; }")
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(3)
        v.addWidget(caps_label(title))
        self.main = label("—", S.display_font(18), S.TEXT)
        self.main.setWordWrap(True)
        self.sub = label("", S.ui_font(12), S.TEXT_2)
        self.sub.setWordWrap(True)
        self.setMinimumHeight(96)
        v.addWidget(self.main)
        v.addWidget(self.sub)

    def set(self, main: str, sub: str, color: str = S.TEXT):
        self.main.setText(main)
        self.main.setStyleSheet(f"color: {color}; background: transparent;")
        self.sub.setText(sub)


# ══════════════════════════════════════════════════════════════════════════════
class BandsPage(QWidget):
    backdrop = "blur"
    MODES = ["All", "FT8", "CW", "SSB"]

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self.key = "bands"
        self._core = core
        self._mode = "All"
        self._grid: dict = {}
        self._dirs: dict = {}
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        # links: radar
        self.radar_panel = GlassPanel(self)
        rv = QVBoxLayout(self.radar_panel)
        rv.setContentsMargins(20, 18, 20, 18)
        rv.setSpacing(4)
        self.radar_title = caps_label(t("radar.title"))
        rv.addWidget(self.radar_title)
        self.radar_sub = label(t("radar.sub"), S.ui_font(13), S.TEXT_2)
        self.radar_sub.setWordWrap(True)
        rv.addWidget(self.radar_sub)
        self.radar = BandRadar()
        rv.addWidget(self.radar, 1)
        legend = QHBoxLayout()
        legend.addStretch(1)
        for lvl, key in enumerate(("band.closed", "band.fair", "band.good", "band.excellent")):
            sw = QLabel()
            sw.setFixedSize(12, 12)
            sw.setStyleSheet(f"background: {S.LEVEL_COLORS[lvl]}; border-radius: 3px;")
            legend.addWidget(sw)
            legend.addWidget(label(t(key), S.ui_font(12), S.TEXT_2))
            legend.addSpacing(10)
        legend.addStretch(1)
        rv.addLayout(legend)

        # rechts: kaartjes + lijst
        self.list_panel = GlassPanel(self)
        lv = QVBoxLayout(self.list_panel)
        lv.setContentsMargins(20, 18, 20, 14)
        lv.setSpacing(12)
        head = QHBoxLayout()
        head.addWidget(caps_label(t("bands.title")))
        head.addStretch(1)
        self.mode_group = QButtonGroup(self)
        for m in self.MODES:
            b = QPushButton(t("bands.mode.all") if m == "All" else m)
            b.setCheckable(True)
            b.setChecked(m == "All")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(30)
            b.setFont(S.ui_font(12))
            b.setStyleSheet(f"QPushButton {{ color: {S.TEXT_2}; background: transparent; padding: 0 12px;"
                            f" border: 1px solid rgba(255,255,255,0.10); border-radius: 8px; }}"
                            f"QPushButton:checked {{ color: {S.ACCENT}; border-color: {S.ACCENT};"
                            f" background: rgba(255,154,31,0.12); }}")
            b.clicked.connect(lambda _=False, mm=m: self._set_mode(mm))
            self.mode_group.addButton(b)
            head.addWidget(b)
        lv.addLayout(head)
        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.card_overall = _InfoCard(t("bands.card.overall"))
        self.card_watch = _InfoCard(t("bands.card.watch"))
        self.card_next = _InfoCard(t("bands.card.next"))
        for c in (self.card_overall, self.card_watch, self.card_next):
            cards.addWidget(c, 1)
        lv.addLayout(cards)
        hdr = QHBoxLayout()
        hdr.setContentsMargins(12, 0, 12, 0)
        hdr.setSpacing(12)
        f = S.ui_font(11, QFont.Weight.DemiBold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.8)
        for key, cw in zip(("bands.col.band", "bands.col.status", "bands.col.activity",
                            "bands.col.spots", "bands.col.dir", "bands.col.try", "bands.col.model"), _COLS):
            if key == "bands.col.activity":
                hdr.addWidget(self._activity_header(f), 1)
                continue
            lb = label(t(key).upper(), f, S.MUTED)
            if cw:
                lb.setFixedWidth(cw)
            hdr.addWidget(lb, 0 if cw else 1)
        lv.addLayout(hdr)
        axis = QHBoxLayout()                          # tijd-as van de kolom Activiteit
        axis.setContentsMargins(12, 0, 12, 0)
        axis.setSpacing(12)
        self.time_axis = _TimeAxis()
        for cw in _COLS:
            if cw:
                sp = QWidget()
                sp.setFixedWidth(cw)
                axis.addWidget(sp)
            else:
                axis.addWidget(self.time_axis, 1)
        lv.addLayout(axis)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background: rgba(255,255,255,0.08);")
        lv.addWidget(line)
        self.rows: dict[str, BandRow] = {}
        rows_box = QVBoxLayout()
        rows_box.setSpacing(2)
        from .tune_gate import tune_gate
        gate = tune_gate(core.cat) if getattr(core, "cat", None) is not None else None
        for b in BM.RADAR_BANDS:
            r = BandRow(b)
            if gate is not None:
                gate.bind(r.try_btn)                    # frequentie blijft leesbaar, klikken kan pas met radio
            r.tune.connect(self._tune)
            rows_box.addWidget(r)
            self.rows[b] = r
        lv.addLayout(rows_box)
        self.toast = label("", S.ui_font(12), S.MUTED)
        lv.addWidget(self.toast)
        extra = QHBoxLayout()                        # HAMIOS 6: meer om te lezen onder de lijst
        extra.setSpacing(12)
        self.info_open = _InfoBlock(t("bands.info.openings"))
        self.info_cont = _InfoBlock(t("bands.info.continents"))
        extra.addWidget(self.info_open, 3)
        extra.addWidget(self.info_cont, 2)
        lv.addLayout(extra)
        lv.addStretch(1)

        # ── v5: "Next 24 hours" (heatmap vanaf nu + MUF/LUF-curve) als extra
        #    weergave rechts. Het propagatie-overzicht zit als pop-up in het dock.
        from modules.panels5 import BandSchedWidget
        from .dock import PanelButton
        from .embed import EmbedPanel
        self.sched_w = HudBandSched(cfg=core.cfg)
        if core.solar:
            self.sched_w.set_data(core.solar)
        core.data_mgr.solar_ready.connect(self.sched_w.set_data)
        core.propagation_updated.connect(self.sched_w._recalc)
        self.sched_panel = EmbedPanel(t("bands.view.next24"), self.sched_w, self)
        self.sched_panel.hide()
        self.view_buttons = {}
        for key, ic in (("now", "bands"), ("next24", "console")):
            b = PanelButton(ic, t(f"bands.view.{key}"))
            b.setChecked(key == "now")
            b.clicked.connect(lambda _=False, k=key: self.show_sub(k))
            self.view_buttons[key] = b

        # Verborgen niet rekenen (radar + rijen kosten ~0,2–0,7 s): bij het tonen één keer
        on(self, core.propagation_updated, lambda: when_visible(self, self.recalc))
        on(self, core.solar_updated, lambda _d: when_visible(self, self.recalc))
        on(self, core.advice_updated, lambda _a: when_visible(self, self.refresh_rows))
        on(self, core.spots_updated, lambda _s: when_visible(self, self.refresh_rows))
        self._timer = QTimer(self)
        self._timer.timeout.connect(lambda: when_visible(self, self.recalc))
        self._timer.start(5 * 60_000)
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(lambda: self.toast.setText(""))
        QTimer.singleShot(0, self, lambda: when_visible(self, self.recalc))

    # ── berekenen ─────────────────────────────────────────────────────────────
    def recalc(self):
        c = self._core.cfg
        from modules.propagation import ENGINE
        now = _dt.datetime.now(_dt.timezone.utc)
        snr = self._core.snr_db()
        self._grid = BM.radar_grid(ENGINE, c.qth_lat, c.qth_lon, snr, now)
        self._dirs = BM.best_directions(ENGINE, c.qth_lat, c.qth_lon, snr, now)
        self._cond = ENGINE.conditions(c.qth_lat, c.qth_lon, now, snr)
        self.refresh_rows()

    def _qth_text(self) -> str:
        c = self._core.cfg
        loc = (getattr(c, "qth_locator", "") or "").strip()
        if len(loc) < 4:
            try:
                from modules.settings_dialog import latlon_to_locator
                loc = latlon_to_locator(c.qth_lat, c.qth_lon)
            except Exception:
                loc = ""
        return loc.upper()[:6] or "—"

    def _qth_pos(self) -> str:
        c = self._core.cfg
        lat, lon = float(c.qth_lat), float(c.qth_lon)
        return f"{abs(lat):.2f}°{'N' if lat >= 0 else 'S'} {abs(lon):.2f}°{'E' if lon >= 0 else 'W'}"

    def _activity_header(self, font) -> QWidget:
        """'ACTIVITEIT ·' met een keuzelijst voor het venster (15 min … 1 jaar)."""
        from PySide6.QtWidgets import QComboBox
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        h.addWidget(label(t("bands.col.activity_lbl").upper(), font, S.MUTED))
        cb = QComboBox()
        cb.setFont(S.ui_font(11, QFont.Weight.DemiBold))
        cb.setCursor(Qt.CursorShape.PointingHandCursor)
        cb.setStyleSheet(
            f"QComboBox {{ color: {S.ACCENT}; background: transparent; border: 1px solid rgba(255,154,31,0.35);"
            " border-radius: 6px; padding: 1px 6px; }"
            f"QComboBox QAbstractItemView {{ background: #0d141b; color: {S.TEXT};"
            " selection-background-color: rgba(255,154,31,0.25); }")
        cur = int(getattr(self._core.cfg, "band_activity_min", 60) or 60)
        for m in BM.ACTIVITY_WINDOWS:
            cb.addItem(_window_label(m), m)
        cb.setCurrentIndex(max(0, cb.findData(cur)))
        cb.setToolTip(t("bands.activity_tip"))
        cb.currentIndexChanged.connect(lambda _i: self._set_activity(cb.currentData()))
        self.activity_cb = cb
        h.addWidget(cb)
        h.addStretch(1)
        return box

    def _set_activity(self, minutes: int):
        from modules.config import save_config
        self._core.cfg.band_activity_min = int(minutes)
        save_config(self._core.cfg)
        self.refresh_rows()

    def refresh_rows(self):
        if not self._grid:
            return
        from modules.advice_panel import _region
        now = _dt.datetime.now(_dt.timezone.utc)
        adv = self._core.advice
        top = adv.recs[0].band if adv and adv.recs else ""
        trends = adv.trends if adv else {}
        win = int(getattr(self._core.cfg, "band_activity_min", 60) or 60)
        act = self._core.spot_history.activity(now, win)
        self.time_axis.set_window(win, now.astimezone(qth_tz(self._core.cfg)))
        cond = self._cond
        qth = self._qth_text()
        tz = qth_tz(self._core.cfg)
        self.radar.tz = tz
        self.radar.off = round(now.astimezone(tz).utcoffset().total_seconds() / 3600)
        from modules import qtime as QT
        self.radar_title.setText(t("radar.title_tz", tz=QT.zone_label(now)).upper())
        self.radar.set_data(self._grid, now, cond.muf, cond.luf, top, qth)
        self.radar_sub.setText(t("radar.sub_qth", qth=qth, pos=self._qth_pos()))
        for b, row in self.rows.items():
            region, dpct = self._dirs.get(b, ("", 0))
            pct = max(int(cond.band_pct.get(b, 0)), int(dpct))   # zelfde maat als het advies
            mode, khz = BM.try_freq(b, self._mode, getattr(self._core.cfg, "mode", "SSB"))
            row.set_row(pct, act.get(b), sum(act.get(b, [])), _region(region) if region else "—",
                        mode, khz, b == top, int(trends.get(b, 0)))
        self._cards(adv, now)
        self._info(now)

    def _info(self, now):
        """Openingen vandaag (uit het model) en spots per continent (laatste uur)."""
        m, c2 = S.MUTED, S.TEXT_2
        from modules import qtime as QT
        loc = QT.local(now)                       # QTH-tijd, of UTC als dat is aangevinkt
        off = round(loc.utcoffset().total_seconds() / 3600)
        self.info_open.title.setText(t("bands.info.openings_tz", tz=QT.zone_label(now)).upper())
        wins = openings_today(shift_grid(self._grid, off), BM.RADAR_BANDS)
        cells = []
        for b in BM.RADAR_BANDS:
            ws = wins.get(b) or []
            if ws == [(0, 24)]:
                txt = t("bands.info.all_day")
            else:
                txt = "  ".join(f"{a:02d}–{e:02d}" for a, e in ws[:2]) + (" …" if len(ws) > 2 else "")
            open_now = any(a <= loc.hour < e for a, e in ws)
            from modules.band_colors import band_color
            tc = S.LEVEL_COLORS[3] if open_now else (c2 if ws else m)      # open now: green times
            cells.append(f"<td style='padding:1px 10px 1px 0; color:{band_color(b)}'><b>{b}</b></td>"
                         f"<td style='padding:1px 18px 1px 0; color:{tc}'>{txt or t('bands.info.closed')}</td>")
        rows = ["<tr>" + cells[i] + (cells[i + 1] if i + 1 < len(cells) else "") + "</tr>"
                for i in range(0, len(cells), 2)]
        self.info_open.set_html("<table cellspacing='0'>" + "".join(rows) + "</table>"
                                f"<div style='color:{m}'>{t('bands.info.openings_note')}</div>")
        from modules import cty
        counts: dict = {}
        cut = now - _dt.timedelta(hours=1)
        from .bands_model import _spot_time
        for s in self._core.dx_spots or []:
            if _spot_time(s.get("time", ""), now) < cut:
                continue
            e = cty.lookup(s.get("dx", ""))
            k = (e.cont if e else "") or "?"
            counts[k] = counts.get(k, 0) + 1
        total = sum(counts.values()) or 1
        names = {"EU": t("cont.EU"), "NA": t("cont.NA"), "SA": t("cont.SA"), "AS": t("cont.AS"),
                 "AF": t("cont.AF"), "OC": t("cont.OC"), "AN": t("cont.AN")}
        lines = []
        for k, n in sorted(counts.items(), key=lambda x: -x[1])[:6]:
            w = max(2, int(n / total * 120))
            lines.append(f"<tr><td style='padding:1px 8px 1px 0; color:{S.TEXT}'>{names.get(k, k)}</td>"
                         f"<td style='padding:1px 8px 1px 0'><span style='background:{S.CYAN}'>"
                         f"{'&nbsp;' * max(1, w // 6)}</span></td>"
                         f"<td style='color:{c2}'>{n}</td></tr>")
        self.info_cont.set_html("<table cellspacing='0'>" + "".join(lines) + "</table>" if lines
                                else f"<span style='color:{m}'>{t('bands.info.no_spots')}</span>")

    def _cards(self, adv, now):
        from modules.advice_panel import _region
        s = self._core.solar
        if adv:
            lvl = tr(f"adv.level.{adv.level}")
            col = {0: S.RED, 1: S.AMBER, 2: S.CYAN_LIGHT, 3: S.GREEN}.get(adv.level, S.TEXT)
            self.card_overall.set(lvl, f"SFI {s.get('sfi', '—')} · Kp {s.get('k_index', '—')} · "
                                       f"X-ray {s.get('xray', '—')}", col)
            ev = next((e for e in adv.events if e.level in ("red", "amber")), None) or \
                next((e for e in adv.events if e.level == "green"), None)
            if ev:
                params = dict(ev.params)
                if "sid" in params:
                    params["name"] = tr(f"meteor.{params['sid']}")
                text = tr(ev.key, **params)
                short = text.split("—")[0].split("(")[0].strip()
                self.card_watch.set(short if len(short) <= 30 else short[:29] + "…", text,
                                    S.RED if ev.level == "red" else (S.AMBER if ev.level == "amber" else S.GREEN))
            else:
                self.card_watch.set(t("bands.card.quiet"), t("bands.card.quiet_sub"), S.GREEN)
        nc = BM.next_change(self._grid, now)
        if nc:
            h, band, what = nc
            from modules import qtime as QT
            self.card_next.set(f"{QT.from_utc_hhmm(f'{h:02d}:00', now)} {QT.zone_label(now)}",
                               t(f"bands.next.{what}", band=band), S.CYAN_LIGHT)
        else:
            self.card_next.set("—", t("bands.next.none"), S.TEXT)

    # ── acties ────────────────────────────────────────────────────────────────
    def _set_mode(self, m: str):
        self._mode = m
        self.refresh_rows()

    def _tune(self, mode: str, khz: float):
        ok, msg = self._core.tune(int(khz * 1000), mode)
        if ok is None:
            text, col = t("bands.no_cat"), S.MUTED
        elif ok:
            text, col = f"{khz / 1000:.3f} MHz {mode}", S.GREEN
        else:
            text, col = msg, S.RED
        self.toast.setText(text)
        self.toast.setStyleSheet(f"color: {col}; background: transparent;")
        self._toast_timer.start(5000)

    # ── weergaven rechts: Nu · 24 uur · Overzicht ────────────────────────────
    def dock_buttons(self):
        return dict(self.view_buttons)                  # vakken "now" en "next24"

    def show_sub(self, key: str):
        self.list_panel.setVisible(key == "now")
        self.sched_panel.setVisible(key == "next24")
        for k, b in self.view_buttons.items():
            b.setChecked(k == key)

    # ── indeling ──────────────────────────────────────────────────────────────
    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        w, h, g = self.width(), self.height(), S.GAP
        rw = max(360, min(620, h - 40, int(w * 0.4)))
        self.radar_panel.setGeometry(0, 0, rw, h)
        for p in (self.list_panel, self.sched_panel):
            p.setGeometry(rw + g, 0, w - rw - g, h)
