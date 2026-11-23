"""
HAMIOS 6 — Listen view, tabblad Broadcast (EiBi), zoals de mock-up.

Links: zoeken, filters (band, taal, doelgebied, "Nu in de lucht") en de tabel
kHz · Station · Taal · Doel · UTC · Dagen · Vandaag (tijdbalk met nu-streep)
· Tune. Rechts: het gekozen station (frequentie, station, feiten, Tune met AM)
met een hartje voor favorieten en de favorietenlijst.

De gegevens (cache, download van eibispace.de, namen van talen/gebieden/landen)
komen uit de v5-modules eibi_dialog en eibi_codes.
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass

from PySide6.QtCore import (QAbstractTableModel, QModelIndex, QRectF, QSize, Qt, QTimer,
                            Signal)
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QGridLayout, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QPushButton, QStyledItemDelegate, QTableView,
                               QVBoxLayout, QWidget)

from modules.config import save_config

from . import style as S
from .glass import GlassPanel, caps_label, label
from .strings import t

BANDS = [  # (label, van kHz, tot kHz) — zelfde indeling als v5
    ("LF/MF", 0, 1600), ("60m", 4000, 5000), ("49m", 5700, 6300), ("41m", 7100, 7500),
    ("31m", 9300, 10000), ("25m", 11500, 12200), ("22m", 13500, 13900), ("19m", 15100, 15800),
    ("16m", 17400, 17900), ("15m", 18900, 19000), ("13m", 21400, 21900), ("11m", 25600, 26100),
]
COLS = ["khz", "station", "lang", "target", "utc", "days", "today", "tune"]


@dataclass
class Rec:
    khz: float
    start: int          # minuten na 00:00 UTC
    end: int            # 1440 = middernacht
    days: str
    itu: str
    station: str
    lang: str
    target: str
    lang_full: str
    target_full: str
    itu_full: str
    time_raw: str

    @property
    def name(self) -> str:
        return self.station or "—"

    def on_day(self, weekday: int) -> bool:
        """EiBi-dagen: leeg = dagelijks, cijfers 1..7 = ma..zo; andere notaties: aannemen dat het klopt."""
        d = self.days.strip()
        if not d or not d.isdigit():
            return True
        return str(weekday + 1) in d

    def active(self, now: _dt.datetime) -> bool:
        if not self.on_day(now.weekday()):
            return False
        m = now.hour * 60 + now.minute
        if self.end > self.start:
            return self.start <= m < self.end
        return m >= self.start or m < self.end        # over middernacht

    def segments(self) -> list[tuple[float, float]]:
        """Delen van de dag (0..1) waarin het station uitzendt."""
        a, b = self.start / 1440, self.end / 1440
        if self.end > self.start:
            return [(a, b)]
        return [(a, 1.0), (0.0, b)] if self.end else [(a, 1.0)]


def _hhmm(s: str) -> int:
    s = s.strip()
    return int(s[:2]) * 60 + int(s[2:4])


def parse_rows(rows: list) -> list[Rec]:
    from modules.eibi_codes import enrich_row
    out = []
    for row in rows:
        f = (list(row) + [""] * 8)[:8]
        try:
            khz = float(f[0].strip())
            a, b = f[1].strip().split("-")
            start, end = _hhmm(a), _hhmm(b)
        except (ValueError, IndexError):
            continue                               # kopregel of rare tijd
        if end == 0 and b.strip() in ("2400", "0000") and start == 0:
            end = 1440
        elif b.strip() == "2400":
            end = 1440
        n = enrich_row(row)
        out.append(Rec(khz, start, end, f[2].strip(), f[3].strip(), f[4].strip(), f[5].strip(),
                       f[6].strip(), n["lang_full"] or f[5].strip(), n["target_full"] or f[6].strip(),
                       n["itu_full"] or f[3].strip(), f[1].strip()))
    return out


def status_text(r: Rec, now: _dt.datetime) -> tuple[str, str]:
    """(tekst, kleur) voor de status van een station."""
    if r.active(now):
        return t("listen.on_air_now"), S.GREEN
    if r.on_day(now.weekday()):
        m = now.hour * 60 + now.minute
        if r.start > m:
            return t("listen.starts", t=f"{r.start // 60:02d}:{r.start % 60:02d}"), S.AMBER
    return t("listen.off_today"), S.MUTED


# ── tabel ───────────────────────────────────────────────────────────────────
class EibiModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.recs: list[Rec] = []

    def set_recs(self, recs: list[Rec]):
        self.beginResetModel()
        self.recs = recs
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.recs)

    def columnCount(self, parent=QModelIndex()):
        return len(COLS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            k = COLS[section]
            return "" if k == "tune" else t(f"listen.col.{k}").upper()
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        r = self.recs[index.row()]
        k = COLS[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            return {
                "khz": f"{r.khz:g}", "station": r.name, "lang": r.lang_full, "target": r.target_full,
                "utc": r.time_raw.replace("-", "–"),
                "days": r.days or t("listen.daily"), "today": "", "tune": "",
            }[k]
        if role == Qt.ItemDataRole.ToolTipRole:
            if k == "station":
                return f"{r.name} · {r.itu_full}"
            if k in ("lang", "target"):
                return r.lang_full if k == "lang" else r.target_full
        if role == Qt.ItemDataRole.ForegroundRole:
            if k == "khz":
                return QColor(S.CYAN_LIGHT)
            if k in ("lang", "target", "utc"):
                return QColor(S.TEXT_2)
            if k == "days":
                return QColor(S.MUTED)
        if role == Qt.ItemDataRole.FontRole and k in ("khz", "utc", "days"):
            f = S.mono_font(12, QFont.Weight.DemiBold if k == "khz" else QFont.Weight.Normal)
            return f
        return None


class _Delegate(QStyledItemDelegate):
    """Tijdbalk 'Vandaag' (met nu-streep) en de Tune-knop."""

    def paint(self, p: QPainter, opt, index):
        k = COLS[index.column()]
        if k not in ("today", "tune"):
            return super().paint(p, opt, index)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(opt.rect)
        if k == "today":
            rec: Rec = index.model().recs[index.row()]
            track = QRectF(r.left() + 4, r.center().y() - 4, r.width() - 8, 8)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 16))
            p.drawRoundedRect(track, 4, 4)
            p.setBrush(QColor(S.CYAN))
            for a, b in rec.segments():
                p.drawRoundedRect(QRectF(track.left() + a * track.width(), track.top(),
                                         max(2.0, (b - a) * track.width()), track.height()), 4, 4)
            now = _dt.datetime.now(_dt.timezone.utc)
            x = track.left() + (now.hour * 60 + now.minute) / 1440 * track.width()
            p.setBrush(QColor(S.ACCENT))
            p.drawRect(QRectF(x - 1, track.top() - 4, 2, track.height() + 8))
        else:
            btn = QRectF(r.left() + 6, r.center().y() - 14, r.width() - 12, 28)
            hover = bool(opt.state & opt.state.State_MouseOver) if hasattr(opt.state, "State_MouseOver") else False
            p.setPen(QPen(QColor(255, 154, 31, 140), 1))
            p.setBrush(QColor(255, 154, 31, 40 if hover else 0))
            p.drawRoundedRect(btn, 8, 8)
            p.setPen(QColor(S.ACCENT))
            p.setFont(S.ui_font(12, QFont.Weight.DemiBold))
            p.drawText(btn, Qt.AlignmentFlag.AlignCenter, t("con.tune"))
        p.restore()

    def sizeHint(self, opt, index):
        s = super().sizeHint(opt, index)
        return QSize(s.width(), 40)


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


def _pill(text: str) -> QPushButton:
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


class EibiList(QWidget):
    """Linkerdeel: filters + tabel."""

    picked = Signal(object)        # Rec
    tune = Signal(object)          # Rec

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core = core
        self.all: list[Rec] = []
        self.setStyleSheet(FIELD_QSS)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)

        flt = QHBoxLayout()
        flt.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("listen.search"))
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(320)
        flt.addWidget(self.search)
        self.band = QComboBox()
        self.band.addItem(t("listen.all_bands"), None)
        for name, a, b in BANDS:
            self.band.addItem(f"{name}  ({a / 1000:g}–{b / 1000:g} MHz)" if a else f"{name}  (< 1.6 MHz)", (a, b))
        self.lang = QComboBox()
        self.target = QComboBox()
        for lbl, cb in ((t("listen.band"), self.band), (t("listen.lang"), self.lang),
                        (t("listen.target"), self.target)):
            flt.addWidget(label(lbl, S.ui_font(12), S.MUTED))
            cb.setMinimumWidth(130)
            flt.addWidget(cb)
        self.on_air = _pill(t("listen.on_air"))
        self.on_air.setChecked(bool(getattr(core.cfg, "listen_on_air", True)))
        flt.addWidget(self.on_air)
        flt.addStretch(1)
        self.src = label("", S.ui_font(12), S.MUTED)
        flt.addWidget(self.src)
        self.update_btn = QPushButton(t("listen.update"))
        self.update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_btn.setStyleSheet(
            f"QPushButton {{ color: {S.TEXT}; background: rgba(255,255,255,0.05); border: 1px solid"
            f" rgba(255,255,255,0.12); border-radius: 10px; padding: 7px 12px; }}"
            f"QPushButton:hover {{ border-color: {S.ACCENT}; }}")
        self.update_btn.clicked.connect(self.download)
        flt.addWidget(self.update_btn)
        v.addLayout(flt)

        self.model = EibiModel(self)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setItemDelegate(_Delegate(self.table))
        self.table.setStyleSheet(TABLE_QSS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setMouseTracking(True)
        self.table.setFont(S.ui_font(13))
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        hh = self.table.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        widths = {"khz": 90, "lang": 130, "target": 130, "utc": 120, "days": 80, "today": 170, "tune": 90}
        for i, k in enumerate(COLS):
            if k == "station":
                hh.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
            else:
                hh.setSectionResizeMode(i, QHeaderView.ResizeMode.Fixed)
                hh.resizeSection(i, widths[k])
        self.table.clicked.connect(self._clicked)
        v.addWidget(self.table, 1)

        self.status = label("", S.ui_font(12), S.MUTED)
        v.addWidget(self.status)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(200)
        self._debounce.timeout.connect(self.apply_filter)
        self.search.textChanged.connect(lambda _s: self._debounce.start())
        for cb in (self.band, self.lang, self.target):
            cb.currentIndexChanged.connect(lambda _i: self.apply_filter())
        self.on_air.toggled.connect(self._on_air_toggled)
        self._clock = QTimer(self)                     # nu-streep en "in de lucht" lopen mee
        self._clock.timeout.connect(self._tick)
        self._clock.start(60_000)
        self._thread = None
        self.load_cache()

    # ── gegevens ──────────────────────────────────────────────────────────────
    def load_cache(self):
        from modules import eibi_dialog as ED
        self.set_rows(ED._load_cache())
        meta = ED._load_meta()
        self.src.setText(t("listen.source", d=meta.get("updated", "—")))
        if not self.all:
            self.status.setText(t("listen.no_data"))

    def download(self):
        from modules import eibi_dialog as ED
        if self._thread is not None and self._thread.isRunning():
            return
        self._thread = ED._EibiDownloadThread(self)
        self._thread.progress.connect(self.status.setText)
        self._thread.done.connect(lambda rows: (self.set_rows(rows), self.load_cache()))
        self._thread.error.connect(lambda e: self.status.setText(t("listen.dl_failed", e=e)))
        self.update_btn.setEnabled(False)
        self._thread.finished.connect(lambda: self.update_btn.setEnabled(True))
        self.status.setText(t("listen.updating"))
        self._thread.start()

    def set_rows(self, rows: list):
        self.all = parse_rows(rows)
        self._fill_combo(self.lang, {r.lang_full for r in self.all if r.lang_full}, t("listen.all"))
        self._fill_combo(self.target, {r.target_full for r in self.all if r.target_full}, t("listen.all"))
        self.apply_filter()

    @staticmethod
    def _fill_combo(cb: QComboBox, values: set, all_text: str):
        cur = cb.currentData()
        cb.blockSignals(True)
        cb.clear()
        cb.addItem(all_text, None)
        for v in sorted(values, key=str.lower):
            cb.addItem(v, v)
        i = cb.findData(cur)
        cb.setCurrentIndex(max(0, i))
        cb.blockSignals(False)

    # ── filteren ──────────────────────────────────────────────────────────────
    def filtered(self) -> list[Rec]:
        q = self.search.text().strip().lower()
        band = self.band.currentData()
        lang, target = self.lang.currentData(), self.target.currentData()
        on_air = self.on_air.isChecked()
        now = _dt.datetime.now(_dt.timezone.utc)
        out = []
        for r in self.all:
            if band and not (band[0] <= r.khz < band[1]):
                continue
            if lang and r.lang_full != lang:
                continue
            if target and r.target_full != target:
                continue
            if on_air and not r.active(now):
                continue
            if q and q not in f"{r.khz:g} {r.station} {r.lang_full} {r.target_full} {r.itu_full} {r.lang} {r.target}".lower():
                continue
            out.append(r)
        out.sort(key=lambda r: (r.khz, r.start))
        return out

    def apply_filter(self):
        recs = self.filtered()
        self.model.set_recs(recs)
        if self.all:
            self.status.setText(t("listen.count", n=f"{len(recs):,}".replace(",", " "),
                                  total=f"{len(self.all):,}".replace(",", " ")))

    def _on_air_toggled(self, on: bool):
        self._core.cfg.listen_on_air = on
        save_config(self._core.cfg)
        self.apply_filter()

    def _tick(self):
        if self.on_air.isChecked():
            self.apply_filter()
        else:
            self.table.viewport().update()

    def _clicked(self, index):
        r = self.model.recs[index.row()]
        self.picked.emit(r)
        if COLS[index.column()] == "tune":
            self.tune.emit(r)

    def select_khz(self, khz: float, name: str) -> Rec | None:
        """Favoriet aanklikken: dat station in de lijst kiezen (als het erin staat)."""
        for i, r in enumerate(self.model.recs):
            if abs(r.khz - khz) < 0.01 and (not name or r.name == name):
                self.table.selectRow(i)
                self.table.scrollTo(self.model.index(i, 0))
                return r
        for r in self.all:
            if abs(r.khz - khz) < 0.01 and (not name or r.name == name):
                return r
        return None


# ── rechterpaneel ───────────────────────────────────────────────────────────
class SelectedPanel(GlassPanel):
    tune = Signal(object)          # Rec
    fav_picked = Signal(float, str)

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core = core
        self.rec: Rec | None = None
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)
        v.addWidget(caps_label(t("con.selected")))
        self.khz = label("—", S.mono_font(28, QFont.Weight.Bold), S.CYAN_LIGHT)
        self.name = label(t("listen.pick"), S.ui_font(15, QFont.Weight.DemiBold), S.TEXT)
        self.name.setWordWrap(True)
        self.info = label("", S.ui_font(13), S.TEXT_2)
        self.info.setWordWrap(True)
        for w in (self.khz, self.name, self.info):
            v.addWidget(w)

        grid = QGridLayout()
        grid.setSpacing(8)
        self.facts: dict[str, QLabel] = {}
        for i, key in enumerate(("utc", "days", "target", "status")):
            box = QWidget()
            box.setObjectName("fact")
            box.setStyleSheet("QWidget#fact { background: rgba(255,255,255,0.04);"
                              " border: 1px solid rgba(255,255,255,0.06); border-radius: 10px; }")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(12, 8, 12, 8)
            bl.setSpacing(2)
            bl.addWidget(label(t(f"listen.fact.{key}"), S.ui_font(11), S.MUTED))
            val = label("—", S.mono_font(13, QFont.Weight.DemiBold), S.TEXT)
            val.setWordWrap(True)
            bl.addWidget(val)
            self.facts[key] = val
            grid.addWidget(box, i // 2, i % 2)
        v.addLayout(grid)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.tune_btn = QPushButton(t("con.tune"))
        self.tune_btn.setFixedHeight(42)
        self.tune_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tune_btn.setFont(S.ui_font(13, QFont.Weight.Bold))
        self.tune_btn.setStyleSheet(
            f"QPushButton {{ color: {S.ACCENT_INK}; background: {S.ACCENT}; border: none; border-radius: 10px; }}"
            "QPushButton:disabled { background: rgba(255,154,31,0.25); color: rgba(26,15,0,0.6); }")
        self.tune_btn.clicked.connect(lambda: self.rec and self.tune.emit(self.rec))
        row.addWidget(self.tune_btn, 1)
        self.fav_btn = QPushButton("♡")
        self.fav_btn.setFixedSize(42, 42)
        self.fav_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fav_btn.setToolTip(t("listen.fav"))
        self.fav_btn.setFont(S.ui_font(17))
        self.fav_btn.clicked.connect(self._toggle_fav)
        row.addWidget(self.fav_btn)
        v.addLayout(row)
        self.msg = label("", S.ui_font(12), S.MUTED)
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)

        v.addSpacing(6)
        v.addWidget(caps_label(t("listen.favs")))
        self.favs_box = QVBoxLayout()
        self.favs_box.setSpacing(4)
        v.addLayout(self.favs_box)
        v.addStretch(1)
        self._recs_lookup = None
        self.set_rec(None)
        self.refresh_favs()

    # ── station ───────────────────────────────────────────────────────────────
    def set_rec(self, r: Rec | None):
        self.rec = r
        self.tune_btn.setEnabled(r is not None)
        self.fav_btn.setEnabled(r is not None)
        if r is None:
            self.khz.setText("—")
            self.name.setText(t("listen.pick"))
            self.info.setText("")
            for f in self.facts.values():
                f.setText("—")
            self._style_fav(False)
            return
        now = _dt.datetime.now(_dt.timezone.utc)
        self.khz.setText(f"{r.khz:g} kHz")
        self.name.setText(r.name)
        self.info.setText(" · ".join(x for x in (r.itu_full, r.lang_full) if x))
        self.facts["utc"].setText(r.time_raw.replace("-", "–"))
        self.facts["days"].setText(r.days or t("listen.daily"))
        self.facts["target"].setText(r.target_full or "—")
        txt, col = status_text(r, now)
        self.facts["status"].setText(txt)
        self.facts["status"].setStyleSheet(f"color: {col}; background: transparent;")
        self.tune_btn.setText(t("listen.tune_to", khz=f"{r.khz:g}"))
        self._style_fav(self._is_fav(r))

    def say(self, text: str, color: str = S.MUTED):
        self.msg.setText(text)
        self.msg.setStyleSheet(f"color: {color}; background: transparent;")

    # ── favorieten ────────────────────────────────────────────────────────────
    def _favs(self) -> list:
        return list(getattr(self._core.cfg, "listen_favorites", []) or [])

    def _is_fav(self, r: Rec) -> bool:
        return any(abs(f.get("khz", 0) - r.khz) < 0.01 and f.get("name") == r.name for f in self._favs())

    def _style_fav(self, on: bool):
        self.fav_btn.setText("♥" if on else "♡")
        col = S.ACCENT if on else S.TEXT
        self.fav_btn.setStyleSheet(
            f"QPushButton {{ color: {col}; background: transparent; border: 1px solid rgba(255,255,255,0.12);"
            " border-radius: 10px; } QPushButton:hover { border-color: %s; }" % S.ACCENT)

    def _toggle_fav(self):
        r = self.rec
        if r is None:
            return
        favs = self._favs()
        if self._is_fav(r):
            favs = [f for f in favs if not (abs(f.get("khz", 0) - r.khz) < 0.01 and f.get("name") == r.name)]
        else:
            favs.append({"khz": r.khz, "name": r.name, "mode": "AM"})
        self._core.cfg.listen_favorites = favs
        save_config(self._core.cfg)
        self._style_fav(self._is_fav(r))
        self.refresh_favs()

    def set_lookup(self, fn):
        """fn(khz, name) → Rec | None, voor de status (in de lucht) van favorieten."""
        self._recs_lookup = fn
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
        now = _dt.datetime.now(_dt.timezone.utc)
        for f in favs[:12]:
            rec = self._recs_lookup(f["khz"], f.get("name", "")) if self._recs_lookup else None
            txt, col = status_text(rec, now) if rec else ("", S.MUTED)
            b = QPushButton()
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(40)
            b.setStyleSheet("QPushButton { background: rgba(255,255,255,0.03); border: none; border-radius: 8px; }"
                            "QPushButton:hover { background: rgba(255,255,255,0.07); }")
            h = QHBoxLayout(b)
            h.setContentsMargins(10, 0, 10, 0)
            h.setSpacing(8)
            k = label(f"{f['khz']:g}", S.mono_font(12), S.CYAN_LIGHT)
            k.setFixedWidth(64)
            n = label(f.get("name", ""), S.ui_font(13), S.TEXT)
            s = label(txt, S.ui_font(11), col)
            for w in (k, n, s):
                w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            h.addWidget(k)
            h.addWidget(n, 1)
            h.addWidget(s)
            b.clicked.connect(lambda _=False, ff=f: self.fav_picked.emit(float(ff["khz"]), ff.get("name", "")))
            self.favs_box.addWidget(b)


class EibiView(QWidget):
    """Lijst (in het linkerpaneel van Listen) + rechterpaneel met het gekozen station."""

    def __init__(self, core, side_parent: QWidget, parent=None):
        super().__init__(parent)
        self._core = core
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.list = EibiList(core)
        v.addWidget(self.list)
        self.side = SelectedPanel(core, side_parent)
        self.side.set_lookup(self._lookup)
        self.list.picked.connect(self.side.set_rec)
        self.list.tune.connect(self._tune)
        self.side.tune.connect(self._tune)
        self.side.fav_picked.connect(self._fav)

    def _lookup(self, khz: float, name: str):
        for r in self.list.all:
            if abs(r.khz - khz) < 0.01 and (not name or r.name == name):
                return r
        return None

    def _fav(self, khz: float, name: str):
        r = self.list.select_khz(khz, name)
        if r is not None:
            self.side.set_rec(r)

    def _tune(self, r: Rec):
        self.side.set_rec(r)
        ok, msg = self._core.tune(int(round(r.khz * 1000)), "AM")
        if ok is None:
            self.side.say(t("bands.no_cat"), S.AMBER)
        elif ok:
            self.side.say(t("listen.tuned", khz=f"{r.khz:g}"), S.GREEN)
        else:
            self.side.say(t("con.tune_failed") + (f": {msg}" if msg else ""), S.RED)
