"""
HAMIOS 6 — Sats: paneel met SSTV-uitzendingen vanuit de ruimte (ARISS: het ISS, soms een satelliet).

  boven    lijst: periode, satelliet, frequentie · mode, en of het nu loopt, komt of voorbij is
  onder    de gekozen uitzending met de eerstvolgende overkomsten boven de QTH in die periode

De gegevens haalt Core op (bron 'sstv' in Resources); meldingen: Core._check_sstv.
"""

from __future__ import annotations

import datetime as dt
from html import escape

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QHeaderView, QLabel, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from modules import qtime as QT
from modules import sstv_events as SE
from modules.sat_passes import compass

from . import style as S
from .strings import t

MAX_ROWS = 4
COLOR = {"now": S.GREEN, "soon": S.AMBER, "past": S.MUTED}


def period(ev: dict) -> str:
    a, z = (QT.local(SE.parse_iso(ev[k])) for k in ("start", "end"))
    return f"{a:%d %b %H:%M} – {z:%d %b %H:%M}"


class SstvWidget(QWidget):
    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core = core
        self.rows: list[dict] = []
        self.selected = ""
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        self.table = tb = QTableWidget(0, 4)
        tb.setHorizontalHeaderLabels([t("sstv.col.when"), t("sstv.col.sat"), t("sstv.col.freq"), t("sstv.col.state")])
        tb.verticalHeader().setVisible(False)
        tb.setShowGrid(False)
        tb.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        tb.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        tb.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        tb.setWordWrap(False)
        tb.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        tb.setStyleSheet("QTableView::item { border: none; padding-left: 4px; }"
                         f"QTableView::item:selected {{ background: rgba(255,154,31,0.18); color: {S.TEXT}; border: none; }}")
        h = tb.horizontalHeader()
        for c in (0, 1, 3):
            h.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        tb.cellClicked.connect(self._clicked)
        v.addWidget(tb)
        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        self.detail.setTextFormat(Qt.TextFormat.RichText)
        self.detail.setOpenExternalLinks(True)
        self.detail.setFont(S.ui_font(12))
        self.detail.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.detail.setStyleSheet(f"color: {S.TEXT_2}; background: transparent;")
        v.addWidget(self.detail)
        self.alerts = QCheckBox(t("sstv.alerts"))
        self.alerts.setToolTip(t("sstv.alerts_tip"))
        self.alerts.setChecked(bool(getattr(core.cfg, "sstv_alerts", True)))
        self.alerts.toggled.connect(self._set_alerts)
        v.addWidget(self.alerts)
        v.addStretch(1)

        core.sstv_updated.connect(self.refresh)
        core.intervals_changed.connect(self.refresh)
        core.sats_changed.connect(self.refresh)
        self._tick = QTimer(self)                        # begin, einde en overkomsten schuiven op
        self._tick.timeout.connect(lambda: self.isVisible() and self.refresh())
        self._tick.start(60_000)
        self.refresh()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.refresh()

    def _set_alerts(self, on: bool):
        from modules.config import save_config
        self._core.cfg.sstv_alerts = bool(on)
        save_config(self._core.cfg)

    def _clicked(self, row: int, _col: int):
        if 0 <= row < len(self.rows):
            self.selected = SE.key(self.rows[row])
        self._show_detail()

    def _off(self) -> bool:
        from . import sources as SRC
        return SRC.minutes(self._core.cfg, "sstv") <= 0

    def refresh(self):
        now = dt.datetime.now(dt.timezone.utc)
        self.rows = [] if self._off() else SE.events(self._core.sstv or {}, now)[:MAX_ROWS]
        if self.rows and self.selected not in [SE.key(e) for e in self.rows]:
            self.selected = SE.key(self.rows[0])
        tb = self.table
        tb.setVisible(bool(self.rows))
        self.alerts.setVisible(not self._off())
        tb.setRowCount(len(self.rows))
        tb.setFixedHeight(tb.horizontalHeader().sizeHint().height() +      # precies zo hoog als de regels
                          len(self.rows) * tb.verticalHeader().defaultSectionSize() + 4)
        for r, ev in enumerate(self.rows):
            st = SE.state(ev, now)
            cells = (period(ev), ev["sat"], f"{ev['mhz']:.3f}" + (f" · {ev['mode']}" if ev["mode"] else ""),
                     t(f"sstv.state.{st}"))
            for c, txt in enumerate(cells):
                it = QTableWidgetItem(txt)
                it.setToolTip(ev["title"])
                if c == 0:
                    it.setFont(S.mono_font(11))
                if st == "past" or c == 3:
                    it.setForeground(QColor(COLOR[st]))
                tb.setItem(r, c, it)
            if SE.key(ev) == self.selected:
                tb.selectRow(r)
        self._show_detail()

    def _show_detail(self):
        ev = next((e for e in self.rows if SE.key(e) == self.selected), None)
        if ev is None:
            self.detail.setText(escape(self._empty_text()))
            return
        now = dt.datetime.now(dt.timezone.utc)
        out = [f"<b style='color:{S.TEXT}'>{escape(ev['title'] or ev['sat'])}</b>",
               f"{escape(period(ev))} {escape(QT.zone_label(SE.parse_iso(ev['start'])))}"]
        if SE.state(ev, now) != "past":
            out.append(f"<span style='color:{S.MUTED}'>{escape(t('sstv.passes')).upper()}</span>")
            ps = self._core.sstv_passes(ev)
            for p in ps:
                a, z = QT.local(p.aos), QT.local(p.los)
                live = p.aos <= now < p.los
                out.append(f"<span style='color:{S.GREEN if live else S.TEXT}'>{a:%a %d %b %H:%M} – {z:%H:%M}</span>"
                           f" · max {p.max_el:.0f}° · {compass(p.az_aos)} → {compass(p.az_los)}")
            if not ps:
                far = SE.parse_iso(ev["start"]) - now > dt.timedelta(days=SE.PASS_DAYS)
                out.append(escape(t("sstv.passes_later", n=SE.PASS_DAYS) if far else t("sstv.no_passes")))
        if ev.get("url"):
            out.append(f"<a style='color:{S.CYAN}' href='{escape(ev['url'], quote=True)}'>{escape(t('sstv.more'))}</a>")
        self.detail.setText("<br>".join(out))

    def _empty_text(self) -> str:
        if self._off():
            return t("sstv.off")
        c = self._core.sstv or {}
        if c.get("error") and not c.get("t"):
            return t("sstv.error", e=c["error"])
        return t("sstv.none") if c.get("t") else t("sstv.waiting")
