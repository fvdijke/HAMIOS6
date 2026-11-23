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
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QPushButton, QStyledItemDelegate,
                               QVBoxLayout, QWidget)

from modules.config import save_config

from . import style as S
from .glass import GlassPanel, caps_label, label
from .strings import t

TABLE_QSS = (
    "QTableView { background: transparent; border: none; gridline-color: transparent;"
    f" color: {S.TEXT}; selection-background-color: rgba(63,208,255,0.10); selection-color: {S.TEXT};"
    " outline: none; }"
    "QTableView::item { padding: 0 6px; border: none; }"
    "QTableView::item:hover { background: rgba(255,255,255,0.04); }"
    f"QHeaderView::section {{ background: transparent; color: {S.MUTED}; border: none;"
    " border-bottom: 1px solid rgba(255,255,255,0.08); padding: 6px; font-size: 11px;"
    " letter-spacing: 1px; }"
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
               "MSK144": "#c084fc", "Q65": "#80cbc4", "JT65": "#a5d6a7", "JT9": S.AMBER}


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


def setup_table(table, model, widths: dict, cols: list[str], stretch: str):
    """Tabel in de stijl van de mock-up: rijen van 44 px, geen raster, kolombreedtes vast."""
    from PySide6.QtWidgets import QAbstractItemView, QHeaderView
    table.setModel(model)
    table.setItemDelegate(ListDelegate(table))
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
    for i, k in enumerate(cols):
        if k == stretch:
            hh.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
        else:
            hh.setSectionResizeMode(i, QHeaderView.ResizeMode.Fixed)
            hh.resizeSection(i, widths.get(k, 100))


class ListDelegate(QStyledItemDelegate):
    """Kolommen met soort 'today' (tijdbalk + nu-streep) en 'tune' (knop); de rest gewoon.
    Het model levert kind(col) en voor 'today' segments(row) → [(van, tot)] in 0..1."""

    def paint(self, p: QPainter, opt, index):
        model = index.model()
        kind = model.kind(index.column()) if hasattr(model, "kind") else ""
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
            btn = QRectF(r.left() + 6, r.center().y() - 14, r.width() - 12, 28)
            p.setPen(QPen(QColor(255, 154, 31, 140), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(btn, 8, 8)
            p.setPen(QColor(S.ACCENT))
            p.setFont(S.ui_font(12, QFont.Weight.DemiBold))
            p.drawText(btn, Qt.AlignmentFlag.AlignCenter, t("con.tune"))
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
            "QPushButton:disabled { background: rgba(255,154,31,0.25); color: rgba(26,15,0,0.6); }")
        self.tune_btn.clicked.connect(lambda: self._tune(0))
        row.addWidget(self.tune_btn, 1)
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
        self.msg = label("", S.ui_font(12), S.MUTED)
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)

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
        self.tune_btn.setEnabled(bool(d and d.get("tunes")))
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
                            "QPushButton:hover { background: rgba(255,154,31,0.12); }")
            b.clicked.connect(lambda _=False, n=i: self._tune(n))
            self.more.addWidget(b)
        if tunes[1:]:
            self.more.addStretch(1)
        self._style_fav(self._is_fav(d.get("fav")))

    def _tune(self, i: int):
        tunes = (self.detail or {}).get("tunes", [])
        if i < len(tunes):
            txt, hz, mode = tunes[i]
            self.tune.emit(int(hz), mode or "", self.detail.get("name", ""))

    def say(self, text: str, color: str = S.MUTED):
        self.msg.setText(text)
        self.msg.setStyleSheet(f"color: {color}; background: transparent;")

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
