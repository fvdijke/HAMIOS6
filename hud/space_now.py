"""
HAMIOS 6 — Space view: space weather now, what it does at the QTH, and the latest NOAA messages.

  scales    NOAA R (radio blackout), S (radiation storm), G (geomagnetic storm): now, the worst of the
            last 24 hours and the forecast for three days (a level for G, a chance for R and S)
  facts     HF absorption (D-RAP) and aurora (OVATION) at the QTH, strongest flare, highest Kp and
            lowest Bz of the last 24 hours, and a jump in the solar wind (shock front)
  messages  the latest NOAA watches, warnings and alerts (NOAA's own English text)

Nothing extra is downloaded: it all comes from what NoaaDataManager fetches for the map and the charts.
"""

from __future__ import annotations

import datetime as dt
import re
from html import escape

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QGridLayout, QLabel, QVBoxLayout

from modules import qtime as QT

from . import style as S
from .glass import GlassPanel, caps_label, label
from .qtutil import on
from .strings import t

SCALE_COLOR = (S.GREEN, "#FFF176", S.AMBER, S.ACCENT, S.RED, S.RED)      # level 0 … 5
MESSAGES = 3
_HEAD = re.compile(r"^(?:EXTENDED |CONTINUED |CANCEL )?(?:WATCH|WARNING|ALERT|SUMMARY)\b.*", re.M)


def drap_at(drap: dict, lat: float, lon: float) -> float | None:
    """Highest frequency (MHz) with 1 dB absorption at this place; 0 = none."""
    try:
        i = min(range(len(drap["lats"])), key=lambda n: abs(drap["lats"][n] - lat))
        j = min(range(len(drap["lons"])), key=lambda n: abs((drap["lons"][n] - lon + 180) % 360 - 180))
        return float(drap["grid"][i][j])
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def aurora_at(grid: bytes, lat: float, lon: float) -> tuple[int, int | None]:
    """(chance in % at this place, latitude from which it is 10 % or more along this meridian, towards
    the nearest pole; None = nowhere). grid: charts.ovation_grid (360 × 181, column 0 = −180°, row 0 = +90°)."""
    x = int(round(lon + 180)) % 360
    row = max(0, min(180, int(round(90 - lat))))
    pct = [grid[y * 360 + x] / 2.55 for y in range(181)]
    way = range(row, -1, -1) if lat >= 0 else range(row, 181)
    return round(pct[row]), next((90 - y for y in way if pct[y] >= 10), None)


def headline(message: str) -> str:
    """The line of a NOAA message that says what it is about ('WATCH: Geomagnetic Storm …')."""
    m = _HEAD.search(message.replace("\r", ""))
    return re.sub(r"\s+", " ", m[0]).strip() if m else ""


class SpaceNowPanel(GlassPanel):
    FACTS = ("absorption", "aurora", "flare", "kp", "bz", "wind")

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core = core
        self._drap = self._aurora = None
        self._last: dict = {}                    # what depends on the clock: setter → last data
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 12)
        v.setSpacing(8)
        v.addWidget(caps_label(t("now.title")))
        g = QGridLayout()
        g.setHorizontalSpacing(6)
        g.setVerticalSpacing(4)
        self.heads, self.cells = [], {}
        for c in range(5):
            h = label("", S.ui_font(11), S.MUTED)
            h.setAlignment(Qt.AlignmentFlag.AlignCenter)
            g.addWidget(h, 0, c + 1)
            self.heads.append(h)
        for r, k in enumerate("RSG", start=1):
            name = label(t(f"now.{k}"), S.ui_font(12), S.TEXT_2)
            name.setToolTip(t(f"now.{k}_tip"))
            g.addWidget(name, r, 0)
            for c in range(5):
                x = QLabel("—")
                x.setFont(S.mono_font(12, QFont.Weight.Bold))
                x.setAlignment(Qt.AlignmentFlag.AlignCenter)
                x.setToolTip(t(f"now.{k}_tip"))
                g.addWidget(x, r, c + 1)
                self.cells[k, c] = x
        g.setColumnStretch(0, 1)
        v.addLayout(g)
        f = QGridLayout()
        f.setHorizontalSpacing(10)
        f.setVerticalSpacing(3)
        self.facts = {}
        for r, k in enumerate(self.FACTS):
            name = label(t(f"now.{k}"), S.ui_font(12), S.TEXT_2)
            val = label("—", S.ui_font(12, QFont.Weight.DemiBold), S.TEXT)
            val.setWordWrap(True)
            val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            for w in (name, val):
                w.setToolTip(t(f"now.{k}_tip"))
            f.addWidget(name, r, 0)
            f.addWidget(val, r, 1)
            self.facts[k] = val
        f.setColumnStretch(1, 1)
        v.addLayout(f)
        v.addWidget(caps_label(t("now.messages")))
        self.msgs = label(t("now.waiting"), S.ui_font(12), S.TEXT_2)
        self.msgs.setTextFormat(Qt.TextFormat.RichText)
        self.msgs.setWordWrap(True)
        v.addWidget(self.msgs)
        v.addStretch(1)

        dm = core.data_mgr
        on(self, core.solar_updated, self.set_solar)
        on(self, dm.drap_ready, self.set_drap)
        on(self, dm.aurora_ready, self.set_aurora)
        on(self, dm.xray_ready, self.set_xray)
        on(self, dm.kp_ready, self.set_kp)
        on(self, dm.bz_ready, self.set_bz)
        on(self, dm.alerts_ready, self.set_alerts)
        on(self, core.qth_changed, lambda *_a: self._at_qth())
        self.set_solar(core.solar or {})
        self._tick = QTimer(self)                # 'last 24 hours', and the time zone of the QTH once it is known
        self._tick.timeout.connect(lambda: self.isVisible() and self._times())
        self._tick.start(60_000)

    def showEvent(self, ev):
        super().showEvent(ev)
        self._times()

    def _times(self):
        for fn, (t0, data) in list(self._last.items()):
            fn(data, t0)

    # ── content ──
    def _fact(self, key: str, text: str, color: str = S.TEXT):
        self.facts[key].setText(text)
        self.facts[key].setStyleSheet(f"color: {color}; background: transparent;")

    def _cell(self, k: str, c: int, text: str, level: int | None):
        x = self.cells[k, c]
        x.setText(text)
        col = S.MUTED if level is None else SCALE_COLOR[max(0, min(5, level))]
        bg = "rgba(255,255,255,0.05)" if not level else "rgba(255,154,31,0.14)"
        x.setStyleSheet(f"color: {col}; background: {bg}; border-radius: 5px; padding: 2px 3px;")

    def set_solar(self, d: dict):
        table = d.get("noaa_table") or {}
        for c, key in enumerate(("0", "-1", "1", "2", "3")):
            day = table.get(key) or {}
            if c < 2:
                self.heads[c].setText(t("now.now") if c == 0 else t("now.h24"))
            else:
                try:
                    self.heads[c].setText(f"{dt.date.fromisoformat(day.get('date', '')):%d-%m}")
                except ValueError:
                    self.heads[c].setText(f"+{c - 1}")
            for k in "RSG":
                level, chance = day.get(k), day.get(k + "_prob")
                if level is not None:
                    self._cell(k, c, f"{k}{level}", level)
                elif chance is not None:                          # forecast for R and S: a chance
                    self._cell(k, c, f"{chance}%", 0 if chance < 10 else 1 if chance < 25 else 3 if chance < 50 else 4)
                else:
                    self._cell(k, c, "—", None)
        jump = d.get("sw_speed_jump")
        if jump is None:
            self._fact("wind", "—")
        elif jump >= 100:
            self._fact("wind", t("now.wind_jump", v=jump), S.RED)
        else:
            self._fact("wind", t("now.wind_steady"), S.GREEN)

    def set_drap(self, d: dict):
        self._drap = d
        self._at_qth()

    def set_aurora(self, payload):
        self._aurora = payload[0]
        self._at_qth()

    def _at_qth(self):
        c = self._core.cfg
        if self._drap is not None:
            mhz = drap_at(self._drap, c.qth_lat, c.qth_lon)
            if mhz is not None:
                self._fact("absorption", t("now.abs_none") if mhz < 1 else t("now.abs_to", mhz=f"{mhz:.0f}"),
                           S.GREEN if mhz < 1 else S.AMBER if mhz < 10 else S.RED)
        if self._aurora is not None:
            pct, lat = aurora_at(self._aurora, c.qth_lat, c.qth_lon)
            where = "" if lat is None else " · " + t("now.aurora_from", lat=f"{abs(lat)}° {'N' if lat >= 0 else 'S'}")
            self._fact("aurora", f"{pct}%{where}", S.GREEN if pct >= 10 else S.TEXT)

    def _keep(self, fn, data, t0):
        """(moment the data came in); the points are 'hours ago' seen from then."""
        t0 = t0 or dt.datetime.now(dt.timezone.utc)
        self._last[fn] = (t0, data)
        return t0

    @staticmethod
    def _ago(hours: float, t0: dt.datetime) -> str:
        ts = t0 - dt.timedelta(hours=hours)
        return f"{QT.fmt(ts)} {QT.zone_label(ts)}"

    def set_xray(self, pts: list, t0=None):
        t0 = self._keep(self.set_xray, pts, t0)
        if pts:
            from modules.charts import _xray_class
            ha, flux = max(pts, key=lambda p: p[1])
            name = _xray_class(flux)[0]
            self._fact("flare", f"{name} · {self._ago(ha, t0)}",
                       S.RED if name[0] == "X" else S.AMBER if name[0] == "M" else S.TEXT)

    def set_kp(self, pts: list, t0=None):
        t0 = self._keep(self.set_kp, pts, t0)
        day = [p for p in pts if p[0] <= 24]
        if day:
            ha, kp = max(day, key=lambda p: p[1])
            self._fact("kp", f"{kp:.1f} · {self._ago(ha, t0)}", S.RED if kp >= 5 else S.AMBER if kp >= 4 else S.TEXT)

    def set_bz(self, pts: list, t0=None):
        t0 = self._keep(self.set_bz, pts, t0)
        if pts:
            ha, bz = min(pts, key=lambda p: p[1])
            self._fact("bz", f"{bz:+.1f} nT · {self._ago(ha, t0)}", S.RED if bz <= -10 else S.AMBER if bz <= -5 else S.TEXT)

    def set_alerts(self, alerts: list, t0=None):
        self._keep(self.set_alerts, alerts, t0)
        rows = []
        for a in alerts:
            head = headline(a.get("message", ""))
            if not head or head.startswith("CANCEL"):
                continue
            when = str(a.get("issued", ""))
            try:
                ts = dt.datetime.strptime(when, "%Y-%m-%d %H:%M").replace(tzinfo=dt.timezone.utc)
                when = f"{QT.local(ts):%d-%m %H:%M} {QT.zone_label(ts)}"
            except ValueError:
                pass
            rows.append(f"<span style='color:{S.CYAN_LIGHT}'>{escape(when)}</span> {escape(head)}")
            if len(rows) == MESSAGES:
                break
        self.msgs.setText("<br>".join(rows) or escape(t("now.no_messages")))
        self.updateGeometry()
