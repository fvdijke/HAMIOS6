"""
HAMIOS 6 — gedeelde onderdelen van de Listen view (EiBi, nummerstations, digitaal).

  TABLE_QSS / FIELD_QSS / pill()   uiterlijk van tabel en filters (zoals de mock-up)
  ListDelegate                     tekent per kolomsoort: tijdbalk 'Vandaag', Tune-knop
  SelectedPanel                    rechterpaneel: gekozen regel, Tune, ♡ en favorieten

Een tabblad geeft voor de gekozen regel een 'detail' door (dict):
  big      grote regel bovenaan ("5000 kHz")
  name     naam (station, mode/band)
  info     regel eronder (land · taal …)
  facts    [(label, waarde, kleur|None)] — 2 × 2 vakjes
  note     langere tekst (schema, beschrijving), optioneel
  tunes    [(knoptekst, hz, mode)] — de eerste is de grote knop
  fav      {"khz", "name", "mode", "tab"} — voor de favorietenlijst
"""

from __future__ import annotations

import datetime as _dt

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QProxyStyle, QPushButton, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
                               QVBoxLayout, QWidget)

from modules.config import save_config

from . import style as S
from .glass import GlassPanel, caps_label, label
from .strings import t

SELECTED_ROW = QColor(255, 154, 31, 46)        # dark amber behind the selected row

TABLE_QSS = (
    "QTableView { background: transparent; border: none; gridline-color: transparent;"
    f" color: {S.TEXT}; selection-background-color: transparent; selection-color: {S.TEXT};"
    " outline: none; }"
    "QTableView::item { padding: 0 6px; border: none; }"
    "QTableView::item:hover { background: rgba(255,255,255,0.04); }"
    # selected row: dark amber across the whole row (Windows 11 otherwise draws a blue bar in every cell)
    f"QTableView::item:selected {{ background: transparent; color: {S.TEXT}; border: none; }}"
    f"QHeaderView::section {{ background: transparent; color: {S.MUTED}; border: none;"
    " border-bottom: 1px solid rgba(255,255,255,0.08); border-right: 1px solid rgba(255,255,255,0.20);"
    " padding: 6px 8px; font-size: 11px; letter-spacing: 1px; }"
    f"QHeaderView::section:hover {{ color: {S.TEXT}; background: rgba(255,255,255,0.05); }}"
    "QScrollBar:vertical { width: 8px; background: transparent; }"
    "QScrollBar::handle:vertical { background: rgba(255,255,255,0.18); border-radius: 4px; min-height: 24px; }"
    "QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }"
)

FIELD_QSS = (
    "QLineEdit, QComboBox { color: %(t)s; background: rgba(255,255,255,0.05);"
    " border: 1px solid rgba(255,255,255,0.10); border-radius: 10px; padding: 0 10px; min-height: 34px; }"
    "QLineEdit:focus, QComboBox:focus { border-color: %(a)s; }"
    "QComboBox QAbstractItemView { background: #0d141b; color: %(t)s; selection-background-color: rgba(255,154,31,0.25); }"
    "QLabel { color: %(m)s; background: transparent; }"
) % {"t": S.TEXT, "a": S.ACCENT, "m": S.MUTED}

# Kleur per digitale mode (HUD-palet)
MODE_COLORS = {"FT8": S.ACCENT, "FT4": S.GREEN, "WSPR": S.CYAN, "JS8Call": "#ff8a65",
               "MSK144": "#c084fc", "Q65": "#80cbc4", "JT65": "#a5d6a7", "JT9": S.AMBER,
               "SSTV": "#ffd08a", "WEFAX": S.CYAN_LIGHT}


def pill(text: str) -> QPushButton:
    """Aan/uit-knop in de filterrij (zoals 'Nu in de lucht')."""
    b = QPushButton(text)
    b.setCheckable(True)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFixedHeight(36)
    b.setFont(S.ui_font(13, QFont.Weight.DemiBold))
    b.setStyleSheet(
        f"QPushButton {{ color: {S.TEXT_2}; background: rgba(255,255,255,0.05);"
        " border: 1px solid rgba(255,255,255,0.10); border-radius: 10px; padding: 0 14px; }"
        f"QPushButton:checked {{ color: {S.ACCENT}; background: rgba(255,154,31,0.12);"
        " border-color: rgba(255,154,31,0.4); }")
    return b


def setup_table(table, model, widths: dict, cols: list[str], stretch: str,
                cfg=None, store: str = ""):
    """Tabel in de stijl van de mock-up: rijen van 44 px, geen raster.

    Kolommen werken zoals in Verkenner/Excel: de rand van een kop verslepen = die
    kolom breder of smaller (de kolommen rechts schuiven mee), een kop verslepen =
    de kolom verplaatsen. Alleen de laatste kolom vult de rest van de breedte.
    Met cfg en store worden breedte en volgorde onthouden in
    cfg.listen_col_widths[store] (breedtes) en [store + ':order'] (volgorde)."""
    from PySide6.QtWidgets import QAbstractItemView, QHeaderView
    table.setModel(model)
    table.setItemDelegate(ListDelegate(table))
    RowStyle.apply(table)
    table.setStyleSheet(TABLE_QSS)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setShowGrid(False)
    table.setMouseTracking(True)
    table.setFont(S.ui_font(13))
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(44)
    table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    hh = table.horizontalHeader()
    hh.setHighlightSections(False)
    hh.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    allw = dict((getattr(cfg, "listen_col_widths", {}) or {})) if cfg is not None and store else {}
    saved = dict(allw.get(store, {}))
    order = [k for k in allw.get(store + ":order", []) if k in cols]
    if order:                                      # new columns since: at their own place, rest as saved
        for k in cols:
            if k not in order:
                i = cols.index(k)
                before = next((order.index(c) + 1 for c in reversed(cols[:i]) if c in order), 0)
                order.insert(before, k)
    hh.setMinimumSectionSize(40)
    hh.setSectionsMovable(True)                    # kop verslepen = kolom verplaatsen
    hh.setStretchLastSection(True)                 # alleen de laatste kolom vult de rest
    hh.setToolTip(t("listen.cols_tip"))
    for i, k in enumerate(cols):
        hh.setSectionResizeMode(i, QHeaderView.ResizeMode.Interactive)
        default = widths.get(k, 320 if k == stretch else 100)
        w = int(saved.get(k, default))
        if k == "tune":
            w = max(w, TUNE_COL_W)                 # room for Tune and the TRX | SDR switch
        hh.resizeSection(i, w)
    if sorted(order) == sorted(cols):              # opgeslagen volgorde terugzetten
        for target, k in enumerate(order):
            hh.moveSection(hh.visualIndex(cols.index(k)), target)
    for k in allw.get(store + ":hidden", []):      # verborgen kolommen
        if k in cols:
            hh.setSectionHidden(cols.index(k), True)
    changed = lambda: None                         # noqa: E731 (zonder cfg niets bewaren)
    if cfg is not None and store:
        from PySide6.QtCore import QTimer
        timer = QTimer(table)
        timer.setSingleShot(True)
        timer.setInterval(600)

        def remember():
            last = hh.logicalIndex(hh.count() - 1)       # vult de rest: breedte niet bewaren
            data = dict(getattr(cfg, "listen_col_widths", {}) or {})
            data[store] = {k: hh.sectionSize(i) for i, k in enumerate(cols)
                           if i != last and not hh.isSectionHidden(i)}
            data[store + ":order"] = [cols[hh.logicalIndex(v)] for v in range(hh.count())]
            data[store + ":hidden"] = [k for i, k in enumerate(cols) if hh.isSectionHidden(i)]
            cfg.listen_col_widths = data
            save_config(cfg)
        timer.timeout.connect(remember)
        hh.sectionResized.connect(lambda *_a: timer.start())
        hh.sectionMoved.connect(lambda *_a: timer.start())
        table._width_timer = timer
        changed = timer.start

    # rechtsklik op de koppen: kolommen aan/uit en de standaardindeling terug
    def reset():
        for i, k in enumerate(cols):
            hh.setSectionHidden(i, False)
            hh.moveSection(hh.visualIndex(i), i)
            hh.resizeSection(i, int(widths.get(k, 320 if k == stretch else 100)))
        changed()

    def toggle(i: int, on: bool):
        if not on and sum(not hh.isSectionHidden(j) for j in range(hh.count())) <= 1:
            return                                     # er blijft altijd een kolom over
        hh.setSectionHidden(i, not on)
        changed()

    def menu(pos):
        from PySide6.QtWidgets import QMenu
        m = QMenu(hh)
        for i, k in enumerate(cols):
            name = model.headerData(i, Qt.Orientation.Horizontal) or k.title()
            a = m.addAction(str(name))
            a.setCheckable(True)
            a.setChecked(not hh.isSectionHidden(i))
            a.toggled.connect(lambda on, i=i: toggle(i, on))
        m.addSeparator()
        m.addAction(t("listen.cols_reset")).triggered.connect(reset)
        m.exec(hh.mapToGlobal(pos))

    hh.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    hh.customContextMenuRequested.connect(menu)
    table._cols_reset, table._cols_toggle = reset, toggle


SRC_LABEL = {"cat": "TRX", "sdr": "SDR"}   # on the switch and the All buttons (TRX = the radio over CAT)
SRC_W = 62                          # TRX | SDR switch beside the Tune button
TUNE_COL_W = 6 + 78 + 6 + SRC_W + 8


def _src_rect(r: QRectF) -> QRectF | None:
    """Where the TRX | SDR switch sits in a Tune cell (None: column too narrow)."""
    if r.width() < TUNE_COL_W - 4:
        return None
    return QRectF(r.left() + 6 + 78 + 6, r.center().y() - 11, SRC_W, 22)


def on_src_switch(table, index) -> bool:
    """Click in the Tune column on the TRX | SDR switch."""
    from PySide6.QtGui import QCursor
    pos = table.viewport().mapFromGlobal(QCursor.pos())
    rr = _src_rect(QRectF(table.visualRect(index)))
    return rr is not None and rr.adjusted(-3, -6, 3, 6).contains(float(pos.x()), float(pos.y()))


def row_tune_allowed(hz: int | None) -> bool:
    """Tune possible for this frequency: through the SDR always, through CAT only with a radio."""
    from . import listen_source as LS
    return LS.source_for(hz) == LS.SDR or tune_allowed()


def on_tune_button(table, index) -> bool:
    """Klik in de Tune-kolom: alleen afstemmen als de muis op de knop zelf staat."""
    from PySide6.QtGui import QCursor
    x = table.viewport().mapFromGlobal(QCursor.pos()).x()
    left = table.columnViewportPosition(index.column())
    if x < left or x > left + table.columnWidth(index.column()):
        hit = True                                      # (geen muis, b.v. toetsenbord of test)
    else:
        hit = x <= left + 6 + 78
    if hit:                                             # this row, not every row of the same kHz, says 'Tuned'
        m = table.model()
        hz = m.tune_hz(index.row()) if hasattr(m, "tune_hz") else None
        _TUNED_ROW[0] = (int(hz), row_key(m, index.row())) if hz else None
    return hit


def row_is_tuned(model, row: int, hz) -> bool:
    """The radio is on this row's frequency, and (when tuned from a list row) this is that row."""
    if hz is None or hz != _TUNED[0]:
        return False
    return _TUNED_ROW[0] is None or row_key(model, row) == _TUNED_ROW[0][1]


def row_key(model, row: int) -> tuple:
    """What a list row shows (station, times, target …): tells rows of the same frequency apart."""
    return tuple(model.index(row, c).data() for c in range(model.columnCount()))


_TUNE_OK = [lambda: True]          # gezet door ListenPage (CAT-status)
_TUNED = [None]                    # hz waarop het laatst is afgestemd: die knop staat 'aan'
_TUNED_ROW = [None]                # (hz, row_key) of the list row tuned from, or None (tuned elsewhere)


def set_tuned(hz: int | None):
    _TUNED[0] = int(hz) if hz else None
    if _TUNED_ROW[0] is not None and _TUNED_ROW[0][0] != _TUNED[0]:
        _TUNED_ROW[0] = None                       # tuned from somewhere else: no particular row
    from .tuned import BUS
    BUS.changed.emit()                             # every Tune button of this frequency: green


def tuned_hz() -> int | None:
    return _TUNED[0]


def set_tune_check(fn):
    _TUNE_OK[0] = fn


def tune_allowed() -> bool:
    try:
        return bool(_TUNE_OK[0]())
    except Exception:
        return True


def all_source_buttons(model) -> QWidget:
    """'All TRX' / 'All SDR' beside a list's search field: every frequency shown in the list at once."""
    from . import listen_source as LS
    box = QWidget()
    h = QHBoxLayout(box)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(4)
    for src, col in ((LS.CAT, S.ACCENT), (LS.SDR, S.CYAN)):
        b = QPushButton(t("listen.all_src", src=SRC_LABEL[src]))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setToolTip(t("listen.all_src_tip", src=SRC_LABEL[src]))
        b.setFont(S.ui_font(11, QFont.Weight.Bold))
        b.setStyleSheet(f"QPushButton {{ color: {col}; background: transparent; padding: 0 10px; min-height: 30px;"
                        " border: 1px solid rgba(255,255,255,0.14); border-radius: 8px; }"
                        f"QPushButton:hover {{ border-color: {col}; }}")
        b.clicked.connect(lambda _=False, s=src: LS.set_all(
            [model.tune_hz(r) for r in range(model.rowCount())], s))
        h.addWidget(b)
    return box


class RowStyle(QProxyStyle):
    """Windows 11 marks a selected row with a blue bar in every cell (PE_PanelItemViewRow);
    the delegate paints the selected row dark amber instead."""

    def drawPrimitive(self, pe, opt, p, w=None):
        if pe == QStyle.PrimitiveElement.PE_PanelItemViewRow and opt.state & QStyle.StateFlag.State_Selected:
            return
        super().drawPrimitive(pe, opt, p, w)

    @staticmethod
    def apply(table):
        st = RowStyle()
        st.setParent(table)              # lives as long as the table (setStyle does not take ownership)
        table._row_style = st
        table.setStyle(st)


class ListDelegate(QStyledItemDelegate):
    """Kolommen met soort 'today' (tijdbalk + nu-streep) en 'tune' (knop); de rest gewoon.
    Het model levert kind(col) en voor 'today' segments(row) → [(van, tot)] in 0..1."""

    def paint(self, p: QPainter, opt, index):
        model = index.model()
        kind = model.kind(index.column()) if hasattr(model, "kind") else ""
        if opt.state & QStyle.StateFlag.State_Selected:
            # selected row: our own dark amber over the whole row; Windows 11 would draw a blue bar in every cell
            p.fillRect(opt.rect, SELECTED_ROW)
            opt = QStyleOptionViewItem(opt)
            opt.state &= ~(QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_HasFocus)
        if kind not in ("today", "tune"):
            return super().paint(p, opt, index)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(opt.rect)
        if kind == "today":
            track = QRectF(r.left() + 4, r.center().y() - 4, r.width() - 8, 8)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 16))
            p.drawRoundedRect(track, 4, 4)
            p.setBrush(QColor(S.CYAN))
            for a, b in model.segments(index.row()):
                p.drawRoundedRect(QRectF(track.left() + a * track.width(), track.top(),
                                         max(2.0, (b - a) * track.width()), track.height()), 4, 4)
            now = _dt.datetime.now(_dt.timezone.utc)
            x = track.left() + (now.hour * 60 + now.minute) / 1440 * track.width()
            p.setBrush(QColor(S.ACCENT))
            p.drawRect(QRectF(x - 1, track.top() - 4, 2, track.height() + 8))
        else:
            bw = min(r.width() - 12, 78)               # knop houdt zijn maat, ook in een brede kolom
            btn = QRectF(r.left() + 6, r.center().y() - 14, bw, 28)
            hz = model.tune_hz(index.row()) if hasattr(model, "tune_hz") else None
            from . import listen_source as LS
            src = LS.source_for(hz)
            ok = src == LS.SDR or tune_allowed()       # CAT zonder radio: grijs
            sr = _src_rect(r) if hz else None
            if sr is not None:                         # TRX | SDR: the active half filled
                p.setPen(QPen(QColor(255, 255, 255, 50), 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(sr, 6, 6)
                half = QRectF(sr.left(), sr.top(), sr.width() / 2, sr.height())
                p.setFont(S.ui_font(10, QFont.Weight.Bold))
                for i, (key, txt, col) in enumerate(((LS.CAT, "TRX", S.ACCENT), (LS.SDR, "SDR", S.CYAN))):
                    hr = half.translated(i * half.width(), 0)
                    if key == src:
                        c = QColor(col)
                        c.setAlpha(60)
                        p.setPen(Qt.PenStyle.NoPen)
                        p.setBrush(c)
                        p.drawRoundedRect(hr.adjusted(1, 1, -1, -1), 5, 5)
                        p.setPen(QColor(col))
                    else:
                        p.setPen(QColor(255, 255, 255, 80))
                    p.drawText(hr, Qt.AlignmentFlag.AlignCenter, txt)
            on = ok and row_is_tuned(model, index.row(), hz)        # hierop afgestemd: omgekeerd
            edge = QColor(S.GREEN) if on else (QColor(255, 154, 31, 140) if ok else QColor(255, 255, 255, 30))
            p.setPen(QPen(edge, 1))
            p.setBrush(QColor(S.GREEN) if on else Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(btn, 8, 8)
            p.setPen(QColor(S.ACCENT_INK) if on else (QColor(S.ACCENT) if ok else QColor(255, 255, 255, 75)))
            p.setFont(S.ui_font(12, QFont.Weight.DemiBold))
            p.drawText(btn, Qt.AlignmentFlag.AlignCenter, t("con.tuned") if on else t("con.tune"))
        p.restore()

    def sizeHint(self, opt, index):
        s = super().sizeHint(opt, index)
        return QSize(s.width(), 40)


def fav_key(f: dict) -> tuple:
    return (round(float(f.get("khz", 0)), 2), f.get("name", ""))


class SelectedPanel(GlassPanel):
    """Rechterpaneel van Listen: gekozen regel, Tune-knop(pen), ♡ en favorietenlijst."""

    tune = Signal(int, str, str)       # hz, mode, omschrijving
    fav_picked = Signal(dict)

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core = core
        self.detail: dict | None = None
        self._status_fn = None
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)
        v.addWidget(caps_label(t("con.selected")))
        self.big = label("—", S.mono_font(28, QFont.Weight.Bold), S.CYAN_LIGHT)
        self.name = label(t("listen.pick"), S.ui_font(15, QFont.Weight.DemiBold), S.TEXT)
        self.name.setWordWrap(True)
        self.info = label("", S.ui_font(13), S.TEXT_2)
        self.info.setWordWrap(True)
        for w in (self.big, self.name, self.info):
            v.addWidget(w)

        grid = QGridLayout()
        grid.setSpacing(8)
        self.fact_boxes: list[tuple[QLabel, QLabel]] = []
        for i in range(4):
            box = QWidget()
            box.setObjectName("fact")
            box.setStyleSheet("QWidget#fact { background: rgba(255,255,255,0.04);"
                              " border: 1px solid rgba(255,255,255,0.06); border-radius: 10px; }")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(12, 8, 12, 8)
            bl.setSpacing(2)
            k = label("", S.ui_font(11), S.MUTED)
            val = label("—", S.mono_font(13, QFont.Weight.DemiBold), S.TEXT)
            val.setWordWrap(True)
            bl.addWidget(k)
            bl.addWidget(val)
            self.fact_boxes.append((k, val))
            grid.addWidget(box, i // 2, i % 2)
        v.addLayout(grid)
        self.note = label("", S.ui_font(12), S.TEXT_2)
        self.note.setWordWrap(True)
        v.addWidget(self.note)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.tune_btn = QPushButton(t("con.tune"))
        self.tune_btn.setFixedHeight(42)
        self.tune_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tune_btn.setFont(S.ui_font(13, QFont.Weight.Bold))
        self.tune_btn.setStyleSheet(
            f"QPushButton {{ color: {S.ACCENT_INK}; background: {S.ACCENT}; border: none; border-radius: 10px; }}"
            "QPushButton:disabled { background: rgba(255,255,255,0.08); color: rgba(255,255,255,0.35); }")
        self.tune_btn.clicked.connect(lambda: self._tune(0))
        from . import tuned as TU
        TU.mark(self.tune_btn, lambda: self._tune_hz(0))  # tuned to: green, "Tuned …"
        row.addWidget(self.tune_btn, 1)
        from .tune_gate import tune_gate
        self._gate = tune_gate(core.cat)
        self._gate.want(self.tune_btn, False)            # nog niets gekozen; grijs zonder radio
        # TRX | SDR for the picked frequency (the same switch as in the list)
        from . import listen_source as LS
        self.src_btns = {}
        for key, txt, col in ((LS.CAT, "TRX", S.ACCENT), (LS.SDR, "SDR", S.CYAN)):
            b = QPushButton(txt)
            b.setCheckable(True)
            b.setFixedSize(46, 42)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(t("listen.src_tip"))
            b.setFont(S.ui_font(11, QFont.Weight.Bold))
            b.setStyleSheet(f"QPushButton {{ color: rgba(255,255,255,0.45); background: transparent;"
                            " border: 1px solid rgba(255,255,255,0.12); border-radius: 10px; }"
                            f"QPushButton:checked {{ color: {col}; border-color: {col}; }}")
            b.clicked.connect(lambda _=False, k=key: self._set_src(k))
            self.src_btns[key] = b
            row.addWidget(b)
        LS.BUS.changed.connect(self._show_src)
        self._gate.allow(self.tune_btn, lambda: LS.source_for(self._tune_hz(0)) == LS.SDR)
        self.fav_btn = QPushButton("♡")
        self.fav_btn.setFixedSize(42, 42)
        self.fav_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fav_btn.setToolTip(t("listen.fav"))
        self.fav_btn.setFont(S.ui_font(17))
        self.fav_btn.clicked.connect(self._toggle_fav)
        row.addWidget(self.fav_btn)
        v.addLayout(row)
        self.more = QHBoxLayout()                 # extra frequenties (nummerstations)
        self.more.setSpacing(6)
        v.addLayout(self.more)
        # antenna port of the radio (CAT only): switch it here; warning when the band belongs on the other
        self.ant_row = QWidget()
        ar = QHBoxLayout(self.ant_row)
        ar.setContentsMargins(0, 0, 0, 0)
        ar.setSpacing(6)
        self.ant_btns = {}
        from modules.antenna_map import PORTS
        for port in PORTS:
            b = QPushButton(f"ANT {port}")
            b.setCheckable(True)
            b.setFixedHeight(30)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(t("ant.btn_tip"))
            b.setFont(S.ui_font(11, QFont.Weight.Bold))
            b.setStyleSheet(f"QPushButton {{ color: rgba(255,255,255,0.45); background: transparent; padding: 0 12px;"
                            " border: 1px solid rgba(255,255,255,0.12); border-radius: 8px; }"
                            f"QPushButton:checked {{ color: {S.ACCENT}; border-color: {S.ACCENT}; }}"
                            "QPushButton:disabled { color: rgba(255,255,255,0.2); }")
            b.clicked.connect(lambda _=False, p=port: self._set_ant(p))
            self.ant_btns[port] = b
            ar.addWidget(b)
        self.ant_msg = label("", S.ui_font(12), S.AMBER)
        self.ant_msg.setWordWrap(True)
        ar.addWidget(self.ant_msg, 1)
        v.addWidget(self.ant_row)
        core.antenna_changed.connect(lambda _p: self._show_ant())
        LS.BUS.changed.connect(self._show_ant)
        self.msg = label("", S.ui_font(12), S.MUTED)
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)

        # Notities (bv. wat je hoorde, wanneer) — per frequentie, automatisch bewaard;
        # zonder gekozen regel het algemene notitieblok (cfg.listen_notes)
        v.addSpacing(6)
        self.notes_cap = caps_label(t("listen.notes"))
        v.addWidget(self.notes_cap)
        self._notes_key: str | None = None
        from PySide6.QtWidgets import QPlainTextEdit
        from PySide6.QtCore import QTimer
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText(t("listen.notes_ph"))
        self.notes.setPlainText(getattr(core.cfg, "listen_notes", "") or "")
        self.notes.setFixedHeight(120)
        self.notes.setFont(S.ui_font(12))
        self.notes.setStyleSheet(f"QPlainTextEdit {{ color: {S.TEXT}; background: rgba(255,255,255,0.04);"
                                 " border: 1px solid rgba(255,255,255,0.08); border-radius: 10px; padding: 6px; }"
                                 f"QPlainTextEdit:focus {{ border-color: {S.ACCENT}; }}")
        self._notes_timer = QTimer(self)
        self._notes_timer.setSingleShot(True)
        self._notes_timer.setInterval(800)
        self._notes_timer.timeout.connect(self._save_notes)
        self.notes.textChanged.connect(self._notes_timer.start)
        v.addWidget(self.notes)
        self.stamp = QPushButton(t("listen.notes_stamp"))
        self.stamp.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stamp.setToolTip(t("listen.notes_stamp_tip"))
        self.stamp.setStyleSheet(f"QPushButton {{ color: {S.TEXT_2}; background: transparent; border: none;"
                                 " text-align: left; padding: 0; }"
                                 f"QPushButton:hover {{ color: {S.ACCENT}; }}")
        self.stamp.clicked.connect(self._stamp)
        v.addWidget(self.stamp)

        v.addSpacing(6)
        v.addWidget(caps_label(t("listen.favs")))
        self.favs_box = QVBoxLayout()
        self.favs_box.setSpacing(4)
        v.addLayout(self.favs_box)
        v.addStretch(1)
        self.set_detail(None)

    # ── gekozen regel ────────────────────────────────────────────────────────
    def set_detail(self, d: dict | None):
        self.detail = d
        self._load_notes(d)
        from .tune_gate import tune_gate
        self._gate = tune_gate(self._core.cat)
        self._gate.want(self.tune_btn, bool(d and d.get("tunes")))
        self._show_src()
        self._show_ant()
        hz0 = self._tune_hz(0)
        if hz0 and self._cat_online():
            from . import listen_source as LS
            if LS.source_for(hz0) == LS.CAT:
                self._core.read_antenna(hz0)           # the radio's port now (it may have been switched by hand)
        self.fav_btn.setEnabled(bool(d and d.get("fav")))
        while self.more.count():
            w = self.more.takeAt(0).widget()
            if w:
                w.deleteLater()
        if d is None:
            self.big.setText("—")
            self.name.setText(t("listen.pick"))
            self.info.setText("")
            self.note.setText("")
            self.note.hide()
            for k, val in self.fact_boxes:
                k.setText("")
                val.setText("—")
            self.tune_btn.setText(t("con.tune"))
            self._style_fav(False)
            from . import tuned as TU
            TU.refresh(self.tune_btn)
            return
        self.big.setText(d.get("big", "—"))
        self.name.setText(d.get("name", ""))
        self.info.setText(d.get("info", ""))
        note = d.get("note", "")
        self.note.setText(note)
        self.note.setVisible(bool(note))
        facts = list(d.get("facts", []))[:4] + [("", "—", None)] * 4
        for (k, val), (fk, fv, fc) in zip(self.fact_boxes, facts):
            k.setText(fk)
            val.setText(fv or "—")
            val.setStyleSheet(f"color: {fc or S.TEXT}; background: transparent;")
        tunes = d.get("tunes", [])
        self.tune_btn.setText(tunes[0][0] if tunes else t("con.tune"))
        for i, (txt, _hz, _m) in enumerate(tunes[1:6], start=1):
            b = QPushButton(txt)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFont(S.mono_font(11, QFont.Weight.DemiBold))
            b.setStyleSheet(f"QPushButton {{ color: {S.ACCENT}; background: transparent;"
                            " border: 1px solid rgba(255,154,31,0.45); border-radius: 8px; padding: 5px 8px; }"
                            "QPushButton:hover { background: rgba(255,154,31,0.12); }"
                            "QPushButton:disabled { color: rgba(255,255,255,0.28); border-color: rgba(255,255,255,0.10); }")
            b.clicked.connect(lambda _=False, n=i: self._tune(n))
            from . import tuned as TU
            TU.mark(b, lambda n=i: self._tune_hz(n))
            self._gate.bind(b)
            from . import listen_source as LS
            self._gate.allow(b, lambda n=i: LS.source_for(self._tune_hz(n)) == LS.SDR)
            self.more.addWidget(b)
        if d.get("user"):                               # own frequency: edit it right here
            from . import user_freqs_ui as UFI
            ed = QPushButton("✎  " + t("ufreq.edit"))
            ed.setCursor(Qt.CursorShape.PointingHandCursor)
            ed.setStyleSheet(f"QPushButton {{ color: {S.ACCENT}; background: transparent;"
                             " border: 1px solid rgba(255,154,31,0.45); border-radius: 8px; padding: 5px 10px; }"
                             "QPushButton:hover { background: rgba(255,154,31,0.12); }")
            ed.clicked.connect(lambda _=False, e=d["user"]: UFI.open_editor(self, e))
            self.edit_btn = ed
            self.more.addWidget(ed)
        if tunes[1:] or d.get("user"):
            self.more.addStretch(1)
        self._style_fav(self._is_fav(d.get("fav")))
        from . import tuned as TU
        TU.refresh(self.tune_btn)

    def _show_src(self):
        from . import listen_source as LS
        hz = self._tune_hz(0)
        src = LS.source_for(hz)
        for k, b in self.src_btns.items():
            b.setEnabled(bool(hz))
            b.setChecked(bool(hz) and k == src)

    def _set_src(self, src: str):
        from . import listen_source as LS
        hz = self._tune_hz(0)
        if hz:
            LS.set_source(hz, src)                     # lists repaint, Tune buttons re-gate
        self._show_src()

    @staticmethod
    def _cat_online() -> bool:
        from modules import cat_interface as _cat_mod
        cat = _cat_mod.get_instance()
        return bool(cat is not None and getattr(cat, "connected", False))

    def _show_ant(self):
        from . import listen_source as LS
        hz = self._tune_hz(0)
        cat_row = bool(hz) and LS.source_for(hz) == LS.CAT
        self.ant_row.setVisible(cat_row)
        if not cat_row:
            return
        online = self._cat_online()
        have = getattr(self._core, "antenna", 0)
        have = have if isinstance(have, int) else 0
        for port, b in self.ant_btns.items():
            b.setEnabled(online)
            b.setChecked(online and port == have)
        txt = self._core.antenna_text(hz) if online and hasattr(self._core, "antenna_text") else ""
        self.ant_msg.setText(txt if isinstance(txt, str) else "")

    def _set_ant(self, port: int):
        """ANT 1/2: switch the radio, and keep that port for this frequency (switched to again on tuning)."""
        ok, msg = self._core.set_antenna(port)
        if not ok:
            self.say(t("ant.set_failed") + (f": {msg}" if msg else ""), S.RED)
        else:
            hz = self._tune_hz(0)
            if hz:
                from modules import antenna_map as AM
                from modules.config import save_config
                AM.remember(self._core.cfg, hz, port)
                save_config(self._core.cfg)
                self.say(t("ant.saved", port=port), S.GREEN)
        self._show_ant()

    def _tune_hz(self, i: int):
        tunes = (self.detail or {}).get("tunes", [])
        return int(tunes[i][1]) if i < len(tunes) and tunes[i][1] else None

    def _tune(self, i: int):
        tunes = (self.detail or {}).get("tunes", [])
        if i < len(tunes):
            txt, hz, mode = tunes[i]
            self.tune.emit(int(hz), mode or "", self.detail.get("name", ""))

    def say(self, text: str, color: str = S.MUTED):
        self.msg.setText(text)
        self.msg.setStyleSheet(f"color: {color}; background: transparent;")

    # ── notities ─────────────────────────────────────────────────────────────
    @staticmethod
    def notes_key(d: dict | None) -> tuple[str | None, str]:
        """(key, label) of the notes for a picked row: its (first) frequency in kHz.
        None = no row picked: the general notes."""
        if not d:
            return None, ""
        tunes = d.get("tunes") or []
        if tunes and tunes[0][1]:
            khz = f"{int(tunes[0][1]) / 1000:.1f}".rstrip("0").rstrip(".")
            return khz, f"{khz} kHz"
        big = (d.get("big") or "").strip()
        return (big or None), big

    def _load_notes(self, d: dict | None):
        """Show the notes that belong to this frequency (first save what was typed for the previous one)."""
        key, lbl = self.notes_key(d)
        if key == self._notes_key and getattr(self, "_notes_loaded", False):
            return                                      # same frequency (list refresh): keep typing
        if self._notes_timer.isActive():
            self._notes_timer.stop()
            self._save_notes()
        self._notes_key = key
        self._notes_loaded = True
        if key is None:
            text = getattr(self._core.cfg, "listen_notes", "") or ""
        else:
            text = (getattr(self._core.cfg, "listen_notes_by", None) or {}).get(key, "")
        self.notes_cap.setText((t("listen.notes") + (f" · {lbl}" if lbl else "")).upper())
        self.notes.blockSignals(True)
        self.notes.setPlainText(text)
        self.notes.blockSignals(False)

    def _save_notes(self):
        cfg, text = self._core.cfg, self.notes.toPlainText()
        if self._notes_key is None:
            cfg.listen_notes = text
        else:
            by = dict(getattr(cfg, "listen_notes_by", None) or {})
            if text.strip():
                by[self._notes_key] = text
            else:
                by.pop(self._notes_key, None)
            cfg.listen_notes_by = by
        save_config(cfg)

    def _stamp(self):
        """Regel met UTC-tijd en de gekozen regel (frequentie · naam) in de notities zetten."""
        now = _dt.datetime.now(_dt.timezone.utc)
        what = ""
        if self.detail:
            what = f"  {self.detail.get('big', '')} · {self.detail.get('name', '')}"
        line = f"{now:%Y-%m-%d %H:%M} UTC{what} — "
        cur = self.notes.textCursor()
        cur.movePosition(cur.MoveOperation.End)
        if self.notes.toPlainText() and not self.notes.toPlainText().endswith("\n"):
            cur.insertText("\n")
        cur.insertText(line)
        self.notes.setTextCursor(cur)
        self.notes.setFocus()

    # ── favorieten ───────────────────────────────────────────────────────────
    def _favs(self) -> list:
        return list(getattr(self._core.cfg, "listen_favorites", []) or [])

    def _is_fav(self, fav: dict | None) -> bool:
        return bool(fav) and any(fav_key(f) == fav_key(fav) for f in self._favs())

    def _style_fav(self, on: bool):
        self.fav_btn.setText("♥" if on else "♡")
        col = S.ACCENT if on else S.TEXT
        self.fav_btn.setStyleSheet(
            f"QPushButton {{ color: {col}; background: transparent; border: 1px solid rgba(255,255,255,0.12);"
            " border-radius: 10px; } QPushButton:hover { border-color: %s; }" % S.ACCENT)

    def _toggle_fav(self):
        fav = (self.detail or {}).get("fav")
        if not fav:
            return
        favs = self._favs()
        if self._is_fav(fav):
            favs = [f for f in favs if fav_key(f) != fav_key(fav)]
        else:
            favs.append(dict(fav))
        self._core.cfg.listen_favorites = favs
        save_config(self._core.cfg)
        self._style_fav(self._is_fav(fav))
        self.refresh_favs()

    def set_status_fn(self, fn):
        """fn(fav) → (tekst, kleur) | None: of een favoriet nu uitzendt."""
        self._status_fn = fn
        self.refresh_favs()

    def refresh_favs(self):
        while self.favs_box.count():
            w = self.favs_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        favs = self._favs()
        if not favs:
            self.favs_box.addWidget(label(t("listen.favs_none"), S.ui_font(12), S.MUTED))
            return
        for f in favs[:12]:
            st = self._status_fn(f) if self._status_fn else None
            txt, col = st if st else ("", S.MUTED)
            b = QPushButton()
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(40)
            b.setStyleSheet("QPushButton { background: rgba(255,255,255,0.03); border: none; border-radius: 8px; }"
                            "QPushButton:hover { background: rgba(255,255,255,0.07); }")
            h = QHBoxLayout(b)
            h.setContentsMargins(10, 0, 10, 0)
            h.setSpacing(8)
            k = label(f"{float(f['khz']):g}", S.mono_font(12), S.CYAN_LIGHT)
            k.setFixedWidth(64)
            n = label(f.get("name", ""), S.ui_font(13), S.TEXT)
            s = label(txt, S.ui_font(11), col)
            for w in (k, n, s):
                w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            h.addWidget(k)
            h.addWidget(n, 1)
            h.addWidget(s)
            b.clicked.connect(lambda _=False, ff=f: self.fav_picked.emit(dict(ff)))
            self.favs_box.addWidget(b)
