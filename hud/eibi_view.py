"""
HAMIOS 6 — Listen view, tabblad Broadcast (EiBi), zoals de mock-up.

Zoeken, filters (band, taal, doelgebied, "Nu in de lucht") en de tabel
kHz · Station · Taal · Doel · UTC · Dagen · Vandaag (tijdbalk met nu-streep)
· Tune. Het gekozen station gaat als 'detail' naar het gedeelde rechterpaneel
(hud/listen_common.SelectedPanel).

De gegevens (cache, download van eibispace.de, namen van talen/gebieden/landen)
komen uit de v5-modules eibi_dialog en eibi_codes.
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QPushButton, QTableView, QVBoxLayout, QWidget

from modules import qtime as _QT
from modules.config import save_config

from . import style as S
from .glass import label
from .listen_common import FIELD_QSS, on_tune_button, pill, setup_table
from .strings import t

BANDS = [  # (label, van kHz, tot kHz) — zelfde indeling als v5
    ("LF/MF", 0, 1600), ("60m", 4000, 5000), ("49m", 5700, 6300), ("41m", 7100, 7500),
    ("31m", 9300, 10000), ("25m", 11500, 12200), ("22m", 13500, 13900), ("19m", 15100, 15800),
    ("16m", 17400, 17900), ("15m", 18900, 19000), ("13m", 21400, 21900), ("11m", 25600, 26100),
]
COLS = ["khz", "station", "lang", "target", "utc", "days", "today", "tune"]
WIDTHS = {"khz": 90, "lang": 130, "target": 130, "utc": 120, "days": 80, "today": 170, "tune": 90}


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
    user: dict | None = field(default=None, compare=False)     # own frequency (user_freqs)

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
        if b.strip() == "2400":
            end = 1440
        n = enrich_row(row)
        out.append(Rec(khz, start, end, f[2].strip(), f[3].strip(), f[4].strip(), f[5].strip(),
                       f[6].strip(), n["lang_full"] or f[5].strip(), n["target_full"] or f[6].strip(),
                       n["itu_full"] or f[3].strip(), f[1].strip()))
    return out


def own_rec(e: dict) -> Rec:
    """Own frequency -> Rec, so it sits in the same table."""
    from .user_freqs_ui import minutes
    mm = minutes(e) or (0, 1440)
    return Rec(e["khz"], mm[0], mm[1], e.get("days", ""), "", e.get("name") or t("listen.own"),
               e.get("mode", ""), e.get("note", ""), e.get("mode", ""), e.get("note", ""), t("listen.own"),
               e.get("utc") or "0000-2400", user=e)


def status_text(r: Rec, now: _dt.datetime) -> tuple[str, str]:
    """(tekst, kleur) voor de status van een station."""
    if r.active(now):
        return t("listen.on_air_now"), S.GREEN
    if r.on_day(now.weekday()):
        m = now.hour * 60 + now.minute
        if r.start > m:
            return t("listen.starts", t=f"{r.start // 60:02d}:{r.start % 60:02d}"), S.AMBER
    return t("listen.off_today"), S.MUTED


def detail_for(r: Rec) -> dict:
    """Gekozen uitzending → detail voor het rechterpaneel."""
    if r.user:
        from .user_freqs_ui import detail
        return detail(r.user, "eibi")
    now = _dt.datetime.now(_dt.timezone.utc)
    txt, col = status_text(r, now)
    return {
        "big": f"{r.khz:g} kHz", "name": r.name,
        "info": " · ".join(x for x in (r.itu_full, r.lang_full) if x),
        "facts": [(_QT.zone_label(), _QT.from_utc_range(r.time_raw), None),
                  (t("listen.fact.days"), r.days or t("listen.daily"), None),
                  (t("listen.fact.target"), r.target_full or "—", None),
                  (t("listen.fact.status"), txt, col)],
        "tunes": [(t("listen.tune_to", khz=f"{r.khz:g}"), int(round(r.khz * 1000)), "AM")],
        "fav": {"khz": r.khz, "name": r.name, "mode": "AM", "tab": "eibi"},
    }


# ── tabel ───────────────────────────────────────────────────────────────────
class EibiModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.recs: list[Rec] = []

    def set_recs(self, recs: list[Rec]):
        self.beginResetModel()
        self.recs = recs
        self.endResetModel()

    def kind(self, col: int) -> str:
        return COLS[col]

    def segments(self, row: int):
        return self.recs[row].segments()

    def tune_hz(self, row: int) -> int:
        return int(round(self.recs[row].khz * 1000))

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.recs)

    def columnCount(self, parent=QModelIndex()):
        return len(COLS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            k = COLS[section]
            if k == "utc":
                return _QT.zone_label().upper()          # QTH-tijd of UTC (instellingen)
            return "" if k == "tune" else t(f"listen.col.{k}").upper()
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        r = self.recs[index.row()]
        k = COLS[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            if r.user:
                from .user_freqs_ui import STAR
                return {"khz": f"{r.khz:g}", "station": f"{STAR} {r.name}", "lang": r.lang_full,
                        "target": r.target_full, "utc": _QT.from_utc_range(r.time_raw) if r.user.get("utc") else "",
                        "days": r.days or (t("listen.daily") if r.user.get("utc") else ""),
                        "today": "", "tune": ""}[k]
            return {
                "khz": f"{r.khz:g}", "station": r.name, "lang": r.lang_full, "target": r.target_full,
                "utc": _QT.from_utc_range(r.time_raw),
                "days": r.days or t("listen.daily"), "today": "", "tune": "",
            }[k]
        if role == Qt.ItemDataRole.ToolTipRole:
            if k == "station":
                return f"{r.name} · {r.itu_full}"
            if k in ("lang", "target"):
                v = r.lang_full if k == "lang" else r.target_full
                return f"{v}\n{t('listen.click_filter')}" if v and not r.user else v
        if role == Qt.ItemDataRole.ForegroundRole:
            if r.user and k in ("khz", "station"):
                return QColor(S.ACCENT)
            if k == "khz":
                return QColor(S.CYAN_LIGHT)
            if k in ("lang", "target", "utc"):
                return QColor(S.TEXT_2)
            if k == "days":
                return QColor(S.MUTED)
        if role == Qt.ItemDataRole.FontRole and k in ("khz", "utc", "days"):
            return S.mono_font(12, QFont.Weight.DemiBold if k == "khz" else QFont.Weight.Normal)
        return None


class EibiView(QWidget):
    """Tabblad Broadcast (EiBi): filters + tabel. Kiezen/afstemmen gaat via signalen."""

    picked = Signal(dict)              # detail voor het rechterpaneel
    tune = Signal(int, str, str)       # hz, mode, omschrijving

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
        self.search.setMinimumWidth(160)            # flexibel: past ook bij 1440×900
        self.search.setMaximumWidth(320)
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
            cb.setMinimumWidth(120 if cb is self.band else 100)   # 'Alle banden' past
            flt.addWidget(cb)
        self.on_air = pill(t("listen.on_air"))
        self.on_air.setChecked(bool(getattr(core.cfg, "listen_on_air", True)))
        flt.addWidget(self.on_air)
        from .user_freqs_ui import UserFreqBar, attach, notifier
        self.own_bar = UserFreqBar(self, self._prefill)
        self.own_bar.toggled.connect(lambda _on: self.apply_filter())
        flt.addWidget(self.own_bar)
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
        from .listen_common import all_source_buttons
        flt.insertWidget(1, all_source_buttons(self.model))      # beside the search field
        self.table = QTableView()
        setup_table(self.table, self.model, WIDTHS, COLS, "station", core.cfg, "eibi")
        self.table.clicked.connect(self._clicked)
        attach(self.table, lambda i: self.model.recs[i].user, lambda i: self._prefill(self.model.recs[i]))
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
        self.own: list[Rec] = []
        self.load_own()
        self.load_cache()
        from .qtutil import on
        on(self, notifier().changed, self.load_own)      # own list changed (any tab)
        on(self, core.eibi_updated, self.load_cache)    # automatisch ververst (Core)

    # ── gegevens ──────────────────────────────────────────────────────────────
    def load_own(self, entry_id: str = ""):
        from modules import user_freqs as UF
        self.own = [own_rec(e) for e in UF.load() if UF.shown_in(e, "eibi")]
        if hasattr(self, "model"):
            self.apply_filter()
            if entry_id and self.isVisible():        # new/edited: at its place, selected, in view
                from .user_freqs_ui import reveal
                if reveal(self.table, lambda i: (self.model.recs[i].user or {}).get("id"), entry_id,
                          self.status):
                    r = next(r for r in self.model.recs if (r.user or {}).get("id") == entry_id)
                    self.picked.emit(detail_for(r))

    def _prefill(self, r: Rec | None = None) -> dict | None:
        """Current (or given) broadcast as a start for a new own frequency."""
        if r is None:
            sel = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
            r = self.model.recs[sel[0].row()] if sel else None
        if r is None or r.user:
            return None
        return {"khz": r.khz, "name": r.name, "mode": "AM", "utc": r.time_raw.replace(" ", ""),
                "days": r.days, "note": " · ".join(x for x in (r.itu_full, r.lang_full) if x)}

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
        from modules.qthreads import keep_thread_alive
        keep_thread_alive(self._thread)              # mag niet met de eigenaar mee verdwijnen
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
        cb.setCurrentIndex(max(0, cb.findData(cur)))
        cb.blockSignals(False)

    # ── filteren ──────────────────────────────────────────────────────────────
    def filtered(self) -> list[Rec]:
        q = self.search.text().strip().lower()
        band = self.band.currentData()
        lang, target = self.lang.currentData(), self.target.currentData()
        on_air = self.on_air.isChecked()
        now = _dt.datetime.now(_dt.timezone.utc)
        own = []
        for r in self.own:                               # own frequencies: on top, fewer filters
            if band and not (band[0] <= r.khz < band[1]):
                continue
            if on_air and not r.active(now):
                continue
            if q and q not in f"{r.khz:g} {r.station} {r.lang} {r.target} {r.itu_full}".lower():
                continue
            own.append(r)
        own.sort(key=lambda r: r.khz)
        if self.own_bar.only.isChecked():
            return own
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
        out = own + out                                  # own frequencies at their place (kHz, time)
        out.sort(key=lambda r: (r.khz, r.start))
        return out

    def apply_filter(self):
        recs = self.filtered()
        self.model.set_recs(recs)
        if self.all:
            self.status.setText(t("listen.count", n=f"{len(recs):,}".replace(",", " "),
                                  total=f"{len(self.all) + len(self.own):,}".replace(",", " ")))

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
        d = detail_for(r)
        col = COLS[index.column()]
        if col in ("lang", "target") and not r.user:       # click a language/target: filter on it (again: all)
            cb, val = (self.lang, r.lang_full) if col == "lang" else (self.target, r.target_full)
            i = cb.findData(val) if val else -1
            if i >= 0:
                cb.setCurrentIndex(0 if cb.currentIndex() == i else i)
        self.picked.emit(d)
        from .listen_common import on_src_switch, row_tune_allowed
        if COLS[index.column()] != "tune" or not d.get("tunes"):
            return
        txt, hz, mode = d["tunes"][0]
        if on_src_switch(self.table, index):              # TRX | SDR for this frequency
            from . import listen_source as LS
            LS.toggle(int(hz))
            self.picked.emit(d)
        elif row_tune_allowed(hz) and on_tune_button(self.table, index):
            self.tune.emit(hz, mode, r.name)

    # ── favorieten ────────────────────────────────────────────────────────────
    def find(self, fav: dict) -> Rec | None:
        if fav.get("user"):
            return next((r for r in self.own if r.user["id"] == fav["user"]), None)
        khz, name = float(fav.get("khz", 0)), fav.get("name", "")
        for r in self.all:
            if abs(r.khz - khz) < 0.01 and (not name or r.name == name):
                return r
        return None

    def status_for(self, fav: dict):
        r = self.find(fav)
        return status_text(r, _dt.datetime.now(_dt.timezone.utc)) if r else None

    def show_fav(self, fav: dict) -> dict | None:
        """Favoriet aanklikken: in de lijst kiezen (als hij erin staat) en het detail geven."""
        r = self.find(fav)
        if r is None:
            return None
        for i, x in enumerate(self.model.recs):
            if x is r:
                self.table.selectRow(i)
                self.table.scrollTo(self.model.index(i, 0))
                break
        return detail_for(r)
