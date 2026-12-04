"""
HAMIOS 6.0.11 — Sats: paneel met raketlanceringen (Launch Library 2).

  boven    Komend / Recent, filter op aanbieder (of alleen gevolgde), en de
           aftelling naar de eerstvolgende gevolgde lancering
  midden   lijst: ★ (volgen), wanneer, raket · missie, aanbieder, status
  onder    details van de gekozen lancering, met 'volg deze' en 'volg alle <aanbieder>'

Volgen = meldingen 60 en 10 minuten voor T-0 en zodra de uitslag bekend is
(Core._check_launches). De gegevens haalt Core op (bron 'launches' in Resources).
"""

from __future__ import annotations

import datetime as dt

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QComboBox, QFrame, QHBoxLayout, QHeaderView,
                               QLabel, QPushButton, QScrollArea, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from modules import launches as LS
from modules import qtime as QT

from . import style as S
from .strings import t

MAX_ROWS = 12
STAR_ON, STAR_OFF = "★", "☆"
ALL, FOLLOWED = "__all__", "__followed__"


def short_provider(name: str, abbr: str) -> str:
    return name if len(name) <= 14 or not abbr else abbr


def when_text(net: dt.datetime, now: dt.datetime | None = None) -> str:
    """Binnen 24 uur een aftelling, anders dag en lokale tijd."""
    now = now or dt.datetime.now(dt.timezone.utc)
    secs = (net - now).total_seconds()
    if -3600 < secs < 86400:
        return LS.countdown(net, now)
    loc = QT.local(net)                          # QTH-tijd of UTC (instellingen)
    return f"{loc:%a %d %b %H:%M}" if secs > 0 else f"{loc:%d %b %H:%M}"


class LaunchesWidget(QWidget):
    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core = core
        self.mode = "upcoming"
        self.rows: list[dict] = []
        self.selected_id = ""
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(6)
        self._grp = QButtonGroup(self)
        self.btn_up = QPushButton(t("launch.upcoming"))
        self.btn_prev = QPushButton(t("launch.recent"))
        for b, m in ((self.btn_up, "upcoming"), (self.btn_prev, "recent")):
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, m=m: self.set_mode(m))
            self._grp.addButton(b)
            top.addWidget(b)
        self.btn_up.setChecked(True)
        top.addStretch(1)
        self.filter = QComboBox()
        self.filter.setMinimumWidth(150)
        self.filter.currentIndexChanged.connect(lambda _i: self.refresh())
        top.addWidget(self.filter)
        v.addLayout(top)

        self.next_lbl = QLabel("")
        self.next_lbl.setFont(S.mono_font(12))
        self.next_lbl.setStyleSheet(f"color: {S.ACCENT}; background: transparent;")
        self.next_lbl.setWordWrap(True)
        v.addWidget(self.next_lbl)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["", t("launch.col.when"), t("launch.col.what"),
                                              t("launch.col.prov"), t("launch.col.status")])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(False)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setStyleSheet(                # geen blauwe streepjes per cel bij de gekozen rij
            "QTableView::item { border: none; padding-left: 4px; }"
            f"QTableView::item:selected {{ background: rgba(255,154,31,0.18); color: {S.TEXT}; border: none; }}")
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 26)
        for c in (1, 3, 4):
            h.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.table.cellClicked.connect(self._clicked)
        self.table.itemSelectionChanged.connect(self._selection)
        v.addWidget(self.table, 3)
        self._min_rows(4)

        line = QFrame()                          # streep tussen de lijst en de details
        line.setFixedHeight(1)
        line.setStyleSheet("background: rgba(255,255,255,0.14); border: none;")
        v.addSpacing(2)
        v.addWidget(line)
        v.addSpacing(2)

        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        self.detail.setTextFormat(Qt.TextFormat.RichText)
        self.detail.setFont(S.ui_font(12))
        self.detail.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.detail.setStyleSheet(f"color: {S.TEXT_2}; background: transparent;")
        self.detail_area = QScrollArea()         # lange beschrijving: scrollen, of het paneel groter maken
        self.detail_area.setWidget(self.detail)
        self.detail_area.setWidgetResizable(True)
        self.detail_area.setFrameShape(QFrame.Shape.NoFrame)
        self.detail_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.detail_area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.detail_area.viewport().setAutoFillBackground(False)
        self.detail_area.setMinimumHeight(90)
        v.addWidget(self.detail_area, 2)
        btns = QHBoxLayout()
        btns.setSpacing(6)
        self.btn_follow = QPushButton("")
        self.btn_prov = QPushButton("")
        for b in (self.btn_follow, self.btn_prov):
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            btns.addWidget(b)
        btns.addStretch(1)
        from PySide6.QtWidgets import QCheckBox
        self.on_map = QCheckBox(t("launch.on_map"))
        self.on_map.setToolTip(t("launch.on_map_tip"))
        self.on_map.setChecked(bool(getattr(core.cfg, "launch_map", True)))
        self.on_map.toggled.connect(self._set_on_map)
        btns.addWidget(self.on_map)
        self.btn_follow.clicked.connect(self._follow_launch)
        self.btn_prov.clicked.connect(self._follow_prov)
        v.addLayout(btns)

        core.launches_updated.connect(self.refresh)
        core.intervals_changed.connect(self.refresh)
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._tick_now)
        self._tick.start(1000)
        self.refresh()

    def _min_rows(self, n: int):
        """De lijst toont altijd minstens n rijen (de details eronder nemen anders alles)."""
        rh = self.table.verticalHeader().defaultSectionSize()
        self.table.setMinimumHeight(self.table.horizontalHeader().sizeHint().height() + n * rh + 4)

    # ── gegevens ────────────────────────────────────────────────────────────
    def _cfg_lists(self):
        c = self._core.cfg
        return list(getattr(c, "launch_follow", []) or []), list(getattr(c, "launch_follow_prov", []) or [])

    def all_rows(self) -> list[dict]:
        cache = self._core.launches or {}
        return LS.upcoming(cache) if self.mode == "upcoming" else LS.recent(cache)

    def set_mode(self, mode: str):
        self.mode = mode
        (self.btn_up if mode == "upcoming" else self.btn_prev).setChecked(True)
        self.refresh()

    def _fill_filter(self, rows: list[dict]):
        cur = self.filter.currentData() or ALL
        provs = LS.providers((self._core.launches or {}).get("upcoming", []) +
                             (self._core.launches or {}).get("previous", []))
        items = [(t("launch.all"), ALL), (t("launch.followed"), FOLLOWED)] + [(p, p) for p in provs]
        if [self.filter.itemData(i) for i in range(self.filter.count())] == [d for _n, d in items]:
            return
        self.filter.blockSignals(True)
        self.filter.clear()
        for n, d in items:
            self.filter.addItem(n, d)
        i = self.filter.findData(cur)
        self.filter.setCurrentIndex(max(0, i))
        self.filter.blockSignals(False)

    def refresh(self):
        rows = self.all_rows()
        self._fill_filter(rows)
        ids, provs = self._cfg_lists()
        f = self.filter.currentData() or ALL
        if f == FOLLOWED:
            rows = [x for x in rows if LS.is_followed(x, ids, provs)]
        elif f != ALL:
            rows = [x for x in rows if x.get("provider") == f]
        self.rows = rows[:MAX_ROWS]
        now = dt.datetime.now(dt.timezone.utc)
        tb = self.table
        tb.blockSignals(True)
        tb.setRowCount(len(self.rows))
        for r, x in enumerate(self.rows):
            fol = LS.is_followed(x, ids, provs)
            star = QTableWidgetItem(STAR_ON if fol else STAR_OFF)
            star.setForeground(QColor(S.ACCENT if fol else S.MUTED))
            star.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            star.setToolTip(t("launch.star_tip"))
            tb.setItem(r, 0, star)
            when = QTableWidgetItem(when_text(LS.parse_iso(x["net"]), now))
            when.setFont(S.mono_font(11))
            tb.setItem(r, 1, when)
            what = QTableWidgetItem(f"{x.get('rocket', '')} · {x.get('mission', '')}")
            what.setToolTip(x.get("name", ""))
            tb.setItem(r, 2, what)
            tb.setItem(r, 3, QTableWidgetItem(short_provider(x.get("provider", ""), x.get("prov_abbr", ""))))
            st = QTableWidgetItem(x.get("status", ""))
            st.setToolTip(x.get("status_name", ""))
            st.setForeground(QColor(LS.STATUS_COLOR.get(x.get("status", ""), S.TEXT_2)))
            tb.setItem(r, 4, st)
            if x.get("id") == self.selected_id:
                tb.selectRow(r)
        tb.blockSignals(False)
        self._show_detail()
        self._tick_now()

    # ── klikken en volgen ───────────────────────────────────────────────────
    def _clicked(self, row: int, col: int):
        if 0 <= row < len(self.rows):
            self.selected_id = self.rows[row]["id"]
            if col == 0:
                x = self.rows[row]
                ids, provs = self._cfg_lists()
                self._core.follow_launch(launch_id=x["id"], on=x["id"] not in ids)
                return
        self._show_detail()

    def _selection(self):
        r = self.table.currentRow()
        if 0 <= r < len(self.rows):
            self.selected_id = self.rows[r]["id"]
        self._show_detail()

    def current(self) -> dict | None:
        for x in self.rows:
            if x.get("id") == self.selected_id:
                return x
        return None

    def _layer(self):
        return getattr(self._core, "launch_layer", None)

    def _set_on_map(self, on: bool):
        self._core.cfg.launch_map = bool(on)
        try:
            from modules.config import save_config
            save_config(self._core.cfg)
        except Exception:                       # noqa: BLE001 — niet bewaren is geen ramp
            pass
        if self._layer() is not None:
            self._layer().set_on(on)

    def _follow_launch(self):
        x = self.current()
        if x:
            self._core.follow_launch(launch_id=x["id"], on=self.btn_follow.isChecked())

    def _follow_prov(self):
        x = self.current()
        if x and x.get("provider"):
            self._core.follow_launch(provider=x["provider"], on=self.btn_prov.isChecked())

    def _show_detail(self):
        x = self.current()
        lay = self._layer()
        if lay is not None and lay.selected_id != (x or {}).get("id", ""):
            lay.set_selected((x or {}).get("id", ""))      # gekozen lancering ook op de kaart
        for b in (self.btn_follow, self.btn_prov):
            b.setVisible(x is not None)
        if x is None:
            self.detail.setText(self._empty_text())
            self.detail.setToolTip("")
            return
        ids, provs = self._cfg_lists()
        net = LS.parse_iso(x["net"])
        loc = QT.local(net) if net else None
        bits = [f"<b style='color:{S.TEXT}'>{_esc(x.get('name', ''))}</b>",
                f"{_esc(x.get('provider', ''))} · {_esc(x.get('status_name', ''))}"]
        if loc:
            bits.append(f"T-0 {loc:%a %d %b %Y %H:%M} {QT.zone_label(net)}" +
                        (f" · {t('launch.prec')} {x['precision']}" if x.get("precision") not in ("", "MIN", "SEC") else ""))
        place = ", ".join(p for p in (x.get("pad"), x.get("location")) if p)
        if place:
            bits.append(f"{t('launch.pad')}: {_esc(place)}")
        if x.get("webcast"):
            bits.append(f"<span style='color:#FF5C5C'>● {t('launch.webcast')}</span>")
        if x.get("fail"):
            bits.append(f"<span style='color:#FF5C5C'>{_esc(x['fail'])}</span>")
        # Payload: LL2 vult de payloadlijst zelden; de missie is in de praktijk de payload
        pay = [f"<span style='color:{S.MUTED}'>{t('launch.payload').upper()}</span>",
               f"<b style='color:{S.TEXT}'>{_esc(x.get('mission', ''))}</b>"]
        kind = " · ".join(p for p in (x.get("mtype"), x.get("orbit_name") or x.get("orbit")) if p)
        if kind:
            pay.append(_esc(kind))
        if x.get("customers"):
            pay.append(f"{t('launch.customer')}: {_esc(x['customers'])}")
        html = "<br>".join(bits) + "<p style='margin-top:10px'>" + "<br>".join(pay) + "</p>"
        if x.get("desc"):
            html += "<p style='margin-top:6px'>" + _desc_html(x["desc"]) + "</p>"
        self.detail.setText(html)
        self.detail.setToolTip("")
        self.detail_area.verticalScrollBar().setValue(0)
        on_l, on_p = x["id"] in ids, x.get("provider") in provs
        self.btn_follow.setChecked(on_l)
        self.btn_follow.setText(t("launch.unfollow") if on_l else t("launch.follow"))
        prov = short_provider(x.get("provider", ""), x.get("prov_abbr", ""))
        self.btn_prov.setChecked(on_p)
        self.btn_prov.setText(t("launch.unfollow_prov", prov=prov) if on_p else t("launch.follow_prov", prov=prov))
        self.btn_prov.setVisible(bool(x.get("provider")))

    def _empty_text(self) -> str:
        from . import sources as SRC
        if SRC.minutes(self._core.cfg, "launches") <= 0:
            return t("launch.off")
        cache = self._core.launches or {}
        wait = LS.seconds_until_allowed(cache) if cache.get("error") else 0
        if wait > 0:
            at = QT.local(dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=wait))
            if cache["error"] == "limit":
                return t("launch.limit", at=f"{at:%H:%M}")
            return t("launch.error", e=cache["error"], at=f"{at:%H:%M}")
        if not (cache.get("upcoming") or cache.get("previous")):
            return t("launch.none")
        return t("launch.pick")

    def _tick_now(self):
        if not self.isVisible():
            return
        now = dt.datetime.now(dt.timezone.utc)
        ids, provs = self._cfg_lists()
        nxt = LS.next_followed(self._core.launches or {}, ids, provs, now)
        if nxt:
            self.next_lbl.setText(t("launch.next", name=f"{nxt.get('rocket', '')} · {nxt.get('mission', '')}",
                                    cd=LS.countdown(LS.parse_iso(nxt["net"]), now)))
        else:
            self.next_lbl.setText(t("launch.next_none"))
        for r, x in enumerate(self.rows):
            it = self.table.item(r, 1)
            net = LS.parse_iso(x["net"])
            if it is not None and net and -3600 < (net - now).total_seconds() < 86400:
                it.setText(when_text(net, now))


def _desc_html(s: str) -> str:
    """Beschrijving als HTML: alinea's blijven alinea's."""
    nl = chr(10)
    txt = _esc(s).replace(chr(13), "")
    return txt.replace(nl + nl, "<br><br>").replace(nl, "<br>")


def _wrap(s: str, width: int = 70) -> str:
    """Lange tekst voor een tooltip (Qt breekt platte tooltips niet af)."""
    import textwrap
    return chr(10).join(textwrap.wrap(s or "", width))


def _esc(s: str) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

