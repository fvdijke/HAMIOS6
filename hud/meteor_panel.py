"""
HAMIOS 6.2 — paneel Meteor scatter (Space-scherm).

  - de actieve zwerm (ZHR nu, piek, hoogte van de radiant boven je QTH) of
    'alleen sporadische meteoren'
  - 24 uur vooruit: per uur de MS-index (balkjes) en de hoogte van de radiant
    (lijn), met het beste venster gemarkeerd
  - live: hoeveel MSK144-paden er het afgelopen uur gemeld zijn, en hoeveel daarvan
    binnen meteor-scatter-bereik van je QTH
  - de MSK144-aanroepfrequenties van je regio (klik = afstemmen via CAT)
  - de volgende zwermen

Rekenwerk: modules/meteors.py. Live gegevens: Core.msk_layer (PSK Reporter).
"""

from __future__ import annotations

import datetime as dt

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSizePolicy, QToolTip, QVBoxLayout, QWidget

from modules import meteors as MT

from . import style as S
from .glass import GlassPanel, caps_label, label
from .strings import t

LEVEL_COLOR = {"low": "#3a4756", "moderate": "#2fa6c9", "good": "#8fe8ff", "excellent": S.GREEN}


def _name(sid: str) -> str:
    from modules.i18n import tr
    return tr(f"meteor.{sid}")


def _local(d: dt.datetime) -> dt.datetime:
    from modules import qtime as QT
    return QT.local(d)


def _date(d: dt.datetime) -> str:
    d = _local(d)
    months = t("meteor.months").split()
    return f"{d.day} {months[d.month - 1]}"


def _when(peak: dt.datetime, now: dt.datetime) -> str:
    days = (_local(peak).date() - _local(now).date()).days
    if days == 0:
        return t("meteor.today")
    return t("meteor.in_days", d=days) if days > 0 else t("meteor.days_ago", d=-days)


# ══════════════════════════════════════════════════════════════════════════════
CHART_MIN = 90           # px: normale minimale grafiekhoogte
CHART_MIN_SMALL = 40     # px: uiterste bij een heel klein paneel


class MeteorChart(QWidget):
    """24 balkjes (MS-index per uur) met de hoogte van de radiant als lijn."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.fc: dict | None = None
        self.extra_tip = ""          # legenda, als het paneel die verbergt
        self.now = dt.datetime.now(dt.timezone.utc)
        self.setMinimumHeight(CHART_MIN)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_forecast(self, fc: dict, now: dt.datetime):
        self.fc, self.now = fc, now
        self.update()

    def _plot(self) -> QRectF:
        return QRectF(30, 8, max(10, self.width() - 60), max(10, self.height() - 30))

    def _scale(self) -> float:
        return max(30.0, max(r["index"] for r in self.fc["rows"]) * 1.1)

    def paintEvent(self, _ev):
        if not self.fc:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rows = self.fc["rows"]
        pr = self._plot()
        n = len(rows)
        bw = pr.width() / n
        top = self._scale()
        small = S.ui_font(10)
        p.setFont(small)
        # hulplijnen: niveaugrenzen
        for lim, name in MT.LEVELS[:-1]:
            if lim < top:
                y = pr.bottom() - lim / top * pr.height()
                p.setPen(QPen(QColor(255, 255, 255, 22), 1, Qt.PenStyle.DashLine))
                p.drawLine(QPointF(pr.left(), y), QPointF(pr.right(), y))
                p.setPen(QColor(S.MUTED))
                p.drawText(QRectF(0, y - 8, pr.left() - 4, 16),
                           Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{lim:g}")
        # beste venster
        b0 = next((i for i, r in enumerate(rows) if r["t"] == self.fc["best_start"]), None)
        if b0 is not None:
            x0 = pr.left() + b0 * bw
            box = QRectF(x0, pr.top(), bw * 3, pr.height())
            p.fillRect(box, QColor(255, 154, 31, 26))
            p.setPen(QPen(QColor(S.ACCENT), 2))
            p.drawLine(box.topLeft(), box.topRight())
        # balkjes
        for i, r in enumerate(rows):
            h = min(1.0, r["index"] / top) * pr.height()
            col = QColor(LEVEL_COLOR[MT.level(r["index"])])
            rect = QRectF(pr.left() + i * bw + 1.5, pr.bottom() - h, bw - 3, h)
            path = QPainterPath()
            path.addRoundedRect(rect, 2.5, 2.5)
            p.fillPath(path, col)
        # radiant (rechteras 0–90°)
        if self.fc.get("main"):
            pts = [QPointF(pr.left() + (i + 0.5) * bw,
                           pr.bottom() - max(0.0, r["alt"]) / 90.0 * pr.height()) for i, r in enumerate(rows)]
            path = QPainterPath(pts[0])
            for q in pts[1:]:
                path.lineTo(q)
            p.setPen(QPen(QColor(S.AMBER), 1.8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            p.setPen(QColor(S.AMBER))
            for a in (45, 90):
                y = pr.bottom() - a / 90 * pr.height()
                p.drawText(QRectF(pr.right() + 4, y - 8, 30, 16),
                           Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, f"{a}°")
        # tijdas (weergavetijd) en 'nu'
        p.setPen(QColor(S.MUTED))
        for i, r in enumerate(rows):
            if i % 3 == 0:
                x = pr.left() + i * bw
                p.drawText(QRectF(x - 20, pr.bottom() + 4, 40, 16), Qt.AlignmentFlag.AlignCenter,
                           _local(r["t"]).strftime("%H"))
        frac = (self.now - rows[0]["t"]).total_seconds() / 3600.0
        if 0 <= frac <= n:
            x = pr.left() + frac * bw
            p.setPen(QPen(QColor(S.ACCENT), 1.4))
            p.drawLine(QPointF(x, pr.top() - 2), QPointF(x, pr.bottom() + 2))
        p.end()

    def mouseMoveEvent(self, ev):
        if not self.fc:
            return
        pr = self._plot()
        rows = self.fc["rows"]
        i = int((ev.position().x() - pr.left()) / (pr.width() / len(rows)))
        if 0 <= i < len(rows):
            r = rows[i]
            alt = "—" if r["alt"] is None else f"{r['alt']:.0f}°"
            tip = t("meteor.chart_tip", t=_local(r["t"]).strftime("%H:%M"), v=f"{r['index']:.0f}",
                    lvl=t(f"meteor.level.{MT.level(r['index'])}"), alt=alt)
            if self.extra_tip:
                tip += "\n\n" + self.extra_tip
            QToolTip.showText(ev.globalPosition().toPoint(), tip, self)


# ══════════════════════════════════════════════════════════════════════════════
class MeteorPanel(GlassPanel):
    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core = core
        self.reports: list[dict] = []
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 12)
        v.setSpacing(6)
        head = QHBoxLayout()
        head.addWidget(caps_label(t("meteor.title")))
        head.addStretch(1)
        self.chip = label("", S.ui_font(11, QFont.Weight.DemiBold), S.TEXT)
        head.addWidget(self.chip)
        v.addLayout(head)

        self.headline = label("", S.ui_font(15, QFont.Weight.DemiBold), S.TEXT)
        self.headline.setWordWrap(True)
        self.sub = label("", S.ui_font(12), S.MUTED)
        self.sub.setWordWrap(True)
        v.addWidget(self.headline)
        v.addWidget(self.sub)

        self.chart = MeteorChart()
        v.addWidget(self.chart, 1)
        legend = label(t("meteor.legend"), S.ui_font(11), S.MUTED)
        legend.setWordWrap(True)
        self.legend = legend
        v.addWidget(legend)

        self.best = label("", S.ui_font(13), S.TEXT)
        self.live = label("", S.ui_font(12), S.TEXT_2)
        self.live.setWordWrap(True)
        v.addWidget(self.best)
        v.addWidget(self.live)

        self.freq_row = QHBoxLayout()
        self.freq_row.setSpacing(6)
        v.addLayout(self.freq_row)
        self.freq_buttons: list[QPushButton] = []
        self._freq_lon = None

        self.next = label("", S.ui_font(12), S.MUTED)
        self.next.setWordWrap(True)
        v.addWidget(self.next)
        self.say = label("", S.ui_font(11), S.MUTED)
        v.addWidget(self.say)
        self._lay = v
        # bij te weinig hoogte verdwijnen eerst de minst belangrijke regels (anders schuiven ze over elkaar)
        self._optional = [self.legend, self.next, self.sub, self.live]

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(60_000)
        lay = getattr(core, "msk_layer", None)
        if lay is not None:
            lay.updated.connect(self.set_reports)
            self.reports = list(lay.reports)
        core.qth_changed.connect(lambda *_: self.refresh())
        self.refresh()

    # ── gegevens ─────────────────────────────────────────────────────────────
    def _qth(self) -> tuple[float, float]:
        c = self._core.cfg
        return float(getattr(c, "qth_lat", 52.0) or 0.0), float(getattr(c, "qth_lon", 5.0) or 0.0)

    def set_reports(self, reports: list):
        self.reports = list(reports)
        self._show_live()
        self._fit()

    def refresh(self, now: dt.datetime | None = None):
        now = now or dt.datetime.now(dt.timezone.utc)
        lat, lon = self._qth()
        fc = MT.forecast(lat, lon, now)
        self.fc = fc
        lvl = fc["level"]
        self.chip.setText(t(f"meteor.level.{lvl}"))
        col = LEVEL_COLOR[lvl] if lvl != "low" else S.MUTED
        self.chip.setStyleSheet(f"color: {col}; background: rgba(255,255,255,0.06);"
                                f" border: 1px solid {col}; border-radius: 9px; padding: 1px 9px;")
        main = fc["main"]
        if main:
            self.headline.setText(t("meteor.shower", name=_name(main["id"]), zhr=f"{main['zhr']:.0f}",
                                    date=_date(main["peak"]), when=_when(main["peak"], now),
                                    zmax=main["zhr_max"]))
            alt = MT.radiant_alt(main["ra"], main["dec"], lat, lon, now)
            sub = (t("meteor.radiant", alt=f"{alt:.0f}", v=main["vel"]) if alt > 0
                   else t("meteor.radiant_below", v=main["vel"]))
            if main["day"]:
                sub += " · " + t("meteor.daytime")
            self.sub.setText(sub)
        else:
            self.headline.setText(t("meteor.none"))
            self.sub.setText(t("meteor.none_sub"))
        self.chart.set_forecast(fc, now)
        a, b = _local(fc["best_start"]).strftime("%H:%M"), _local(fc["best_end"]).strftime("%H:%M")
        self.best.setText(t("meteor.best", a=a, b=b, lvl=t(f"meteor.level.{fc['best_level']}")))
        ups = MT.upcoming(now, 3)
        self.next.setText(t("meteor.next", items=" · ".join(
            f"{_name(u['id'])} {_date(u['peak'])}" for u in ups)))
        if self._freq_lon is None or (self._freq_lon < -25) != (lon < -25):
            self._build_freqs(lon)
        self._show_live()
        self._fit()

    # ── passen ───────────────────────────────────────────────────────────────
    def _needed(self) -> int:
        """Hoogte die de layout minimaal nodig heeft bij de huidige breedte en zichtbare regels."""
        self._lay.invalidate()
        if self._lay.hasHeightForWidth():
            return self._lay.heightForWidth(self.width())
        return self._lay.minimumSize().height()

    def _fit(self):
        if self.height() <= 0 or self.width() <= 0:
            return
        self.chart.setMinimumHeight(CHART_MIN)
        for wid in self._optional:
            wid.setVisible(True)
        for wid in self._optional:
            if self._needed() <= self.height():
                break
            wid.setVisible(False)
        over = self._needed() - self.height()
        if over > 0:                               # nog steeds te krap: de grafiek mag kleiner
            self.chart.setMinimumHeight(max(CHART_MIN_SMALL, CHART_MIN - over))
        # wat de legenda uitlegt blijft als tooltip op de grafiek beschikbaar
        self.chart.extra_tip = "" if self.legend.isVisible() else t("meteor.legend")

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._fit()

    def _show_live(self):
        lay = getattr(self._core, "msk_layer", None)
        if lay is not None and not lay.fetched_at and not self.reports:
            self.live.setText(t("meteor.live_wait"))
            return
        lat, lon = self._qth()
        st = MT.msk_stats(self.reports, lat, lon)
        if not st["total"]:
            self.live.setText(t("meteor.live_none"))
            return
        from modules.band_colors import band_color
        bands = ", ".join(f"<span style='color:{band_color(b)}'>{b}</span> {n}" for b, n in st["bands"].items())
        self.live.setText(t("meteor.live", n=st["total"], near=st["near"], km=f"{MT.MS_RANGE_KM:,}".replace(",", "."),
                            bands=bands))

    def _build_freqs(self, lon: float):
        self._freq_lon = lon
        for b in self.freq_buttons:
            self.freq_row.removeWidget(b)
            b.deleteLater()
        self.freq_buttons = []
        while self.freq_row.count():
            self.freq_row.takeAt(0)
        for band, hz, mode in MT.ms_frequencies(lon):
            mhz = f"{hz / 1e6:.3f}"
            b = QPushButton(f"{band}  {mhz}")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFont(S.mono_font(12))
            b.setFixedHeight(26)
            b.setToolTip(t("meteor.tune_tip", f=mhz))
            b.setStyleSheet(f"QPushButton {{ color: {S.ACCENT}; background: transparent;"
                            f" border: 1px solid rgba(255,154,31,0.5); border-radius: 6px; padding: 0 10px; }}"
                            f"QPushButton:hover {{ background: {S.ACCENT}; color: {S.ACCENT_INK}; }}")
            b.clicked.connect(lambda _=False, h=hz, m=mode: self._tune(h, m))
            from . import tuned as TU
            TU.mark(b, lambda h=hz: h)
            self.freq_row.addWidget(b)
            self.freq_buttons.append(b)
        self.freq_row.addWidget(label("MSK144", S.ui_font(11), S.MUTED))
        self.freq_row.addStretch(1)

    def _tune(self, hz: int, mode: str):
        ok, msg = self._core.tune(int(hz), mode)
        f = f"{hz / 1e6:.3f}"
        if ok is None:
            self.say.setStyleSheet(f"color: {S.AMBER}; background: transparent;")
            self.say.setText(t("meteor.no_cat"))
            self._fit()
        elif ok:
            self.say.setStyleSheet(f"color: {S.GREEN}; background: transparent;")
            self.say.setText(t("meteor.tuned", f=f))
            self._fit()
        else:
            self.say.setStyleSheet(f"color: {S.RED}; background: transparent;")
            self.say.setText(msg or t("meteor.no_cat"))
            self._fit()
