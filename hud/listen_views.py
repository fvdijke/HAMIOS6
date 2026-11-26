"""
HAMIOS 6 — Listen view: tabbladen Numbers stations en Digital modes, in
dezelfde stijl als Broadcast (EiBi): filters, tabel met Tune per regel en het
gedeelde rechterpaneel (detail, Tune, ♡ favorieten).

De gegevens komen uit de v5-modules spy_dialog/spy_en (stations, NL/EN) en
ft8_dialog (frequenties per digitale mode en band).
"""

from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QTableView, QVBoxLayout, QWidget

from . import style as S
from .glass import label
from .listen_common import FIELD_QSS, MODE_COLORS, on_tune_button, pill, setup_table
from .strings import t


def _khz(freq: str) -> float | None:
    """'4625 kHz' / '5.4 MHz' → kHz."""
    s = freq.lower().replace(",", ".")
    try:
        if "mhz" in s:
            return float(s.replace("mhz", "").strip()) * 1000
        return float(s.replace("khz", "").strip())
    except ValueError:
        return None


def _radio_mode(mode: str) -> str:
    """Mode-tekst van een nummerstation ('AM/USB') → mode voor de radio (zoals v5)."""
    m = (mode or "").upper()
    if "AM" in m:
        return "AM"
    if "CW" in m:
        return "CW"
    if "FM" in m:
        return "FM"
    return "USB"


class _Model(QAbstractTableModel):
    """Eenvoudig tabelmodel: rijen zijn dicts, kolommen (sleutel, soort)."""

    def __init__(self, cols: list[str], headers: dict, parent=None):
        super().__init__(parent)
        self.cols, self.headers = cols, headers
        self.rows: list[dict] = []

    def set_rows(self, rows: list[dict]):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def kind(self, col: int) -> str:
        return self.cols[col]

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.cols)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.headers.get(self.cols[section], "").upper()
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        row = self.rows[index.row()]
        k = self.cols[index.column()]
        cell = row.get(k, "")
        if role == Qt.ItemDataRole.DisplayRole:
            return "" if k == "tune" else cell
        if role == Qt.ItemDataRole.ForegroundRole:
            col = row.get(f"_{k}_color")
            if col:
                return QColor(col)
            if k in ("freqs", "mhz"):
                return QColor(S.CYAN_LIGHT)
            if k in ("country", "band", "region"):
                return QColor(S.TEXT_2)
            if k in ("note",):
                return QColor(S.MUTED)
        if role == Qt.ItemDataRole.FontRole:
            if k in ("freqs", "mhz"):
                return S.mono_font(12, QFont.Weight.DemiBold)
            if k == "mode":
                return S.ui_font(12, QFont.Weight.DemiBold)
        if role == Qt.ItemDataRole.ToolTipRole and k in ("name", "note"):
            return row.get("_tip") or cell
        if role == Qt.ItemDataRole.TextAlignmentRole and k == "dot":
            return int(Qt.AlignmentFlag.AlignCenter)
        return None


class _ListBase(QWidget):
    """Filterrij + tabel; subklassen leveren rijen, filter en detail."""

    picked = Signal(dict)
    tune = Signal(int, str, str)
    COLS: list[str] = []
    WIDTHS: dict = {}
    STRETCH = ""
    STORE = ""

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core = core
        self.setStyleSheet(FIELD_QSS)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        self.flt = QHBoxLayout()
        self.flt.setSpacing(8)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(320)
        self.flt.addWidget(self.search)
        v.addLayout(self.flt)
        self.model = _Model(self.COLS, self.headers(), self)
        self.table = QTableView()
        setup_table(self.table, self.model, self.WIDTHS, self.COLS, self.STRETCH, core.cfg, self.STORE)
        self.table.clicked.connect(self._clicked)
        v.addWidget(self.table, 1)
        self.status = label("", S.ui_font(12), S.MUTED)
        v.addWidget(self.status)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(150)
        self._debounce.timeout.connect(self.apply_filter)
        self.search.textChanged.connect(lambda _s: self._debounce.start())

    def combo(self, title: str, values: list[tuple[str, object]]) -> QComboBox:
        cb = QComboBox()
        cb.addItem(t("listen.all"), None)
        for text, data in values:
            cb.addItem(text, data)
        cb.setMinimumWidth(130)
        cb.currentIndexChanged.connect(lambda _i: self.apply_filter())
        self.flt.addWidget(label(title, S.ui_font(12), S.MUTED))
        self.flt.addWidget(cb)
        return cb

    def headers(self) -> dict:
        return {}

    def _clicked(self, index):
        row = self.model.rows[index.row()]
        d = self.detail(row)
        self.picked.emit(d)
        from .listen_common import tune_allowed
        if (self.COLS[index.column()] == "tune" and d.get("tunes") and tune_allowed()
                and on_tune_button(self.table, index)):
            _txt, hz, mode = d["tunes"][0]
            self.tune.emit(hz, mode, d.get("name", ""))

    def select_row(self, row: dict):
        for i, r in enumerate(self.model.rows):
            if r is row:
                self.table.selectRow(i)
                self.table.scrollTo(self.model.index(i, 0))
                return


# ── Numbers stations ────────────────────────────────────────────────────────
class SpyView(_ListBase):
    COLS = ["dot", "name", "country", "freqs", "mode", "tune"]
    WIDTHS = {"dot": 34, "country": 150, "freqs": 240, "mode": 90, "tune": 90}
    STRETCH = "name"
    STORE = "spy"

    def __init__(self, core, parent=None):
        super().__init__(core, parent)
        self._picked_row = None
        self.load()
        self.search.setPlaceholderText(t("listen.spy_search"))
        self.country = self.combo(t("listen.country"),
                                  [(c, c) for c in sorted({r["country"] for r in self.all if r["country"]})])
        self.mode = self.combo(t("listen.mode"),
                               [(m, m) for m in sorted({r["mode"] for r in self.all if r["mode"]})])
        self.active_only = pill(t("listen.active_only"))
        self.active_only.toggled.connect(lambda _on: self.apply_filter())
        self.flt.addWidget(self.active_only)
        self.flt.addStretch(1)
        from PySide6.QtWidgets import QPushButton
        self.add_btn = QPushButton("+ " + t("spyed.station"))
        self.del_btn = QPushButton(t("spyed.remove"))
        for b in (self.add_btn, self.del_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(f"QPushButton {{ color: {S.TEXT}; background: rgba(255,255,255,0.05); border: 1px solid"
                            f" rgba(255,255,255,0.12); border-radius: 10px; padding: 7px 12px; }}"
                            f"QPushButton:hover {{ border-color: {S.ACCENT}; }}"
                            "QPushButton:disabled { color: rgba(255,255,255,0.25); }")
        self.add_btn.setToolTip(t("spyed.add_tip"))
        self.del_btn.setToolTip(t("spyed.remove_tip"))
        self.del_btn.setEnabled(False)
        self.add_btn.clicked.connect(self.open_editor)
        self.del_btn.clicked.connect(self.remove_selected)
        self.flt.addWidget(self.add_btn)
        self.flt.addWidget(self.del_btn)
        self.apply_filter()

    # ── eigen stations ───────────────────────────────────────────────────────
    def load(self):
        from modules.spy_dialog import _load_stations
        from modules.spy_en import localize
        self.all = [self._row(s) for s in localize(_load_stations())]

    def reload(self):
        self.load()
        self.apply_filter()

    def open_editor(self):
        from .sheet import open_sheet
        from .spy_editor import SpyEditor
        dlg = SpyEditor()
        dlg.accepted.connect(self.reload)
        open_sheet(self, dlg, t("spyed.title"), size=(620, 560))

    def remove_selected(self):
        from .spy_editor import remove_station
        r = self._picked_row
        if r and r["_s"].get("custom") and remove_station(r["_s"].get("name", "")):
            self._picked_row = None
            self.del_btn.setEnabled(False)
            self.reload()

    def detail(self, r: dict) -> dict:
        self._picked_row = r
        self.del_btn.setEnabled(bool(r["_s"].get("custom")))
        return self._detail(r)

    def headers(self) -> dict:
        return {"dot": "", "name": t("listen.col.name"), "country": t("listen.col.country"),
                "freqs": t("listen.col.freqs"), "mode": t("listen.col.mode")}

    @staticmethod
    def _row(s: dict) -> dict:
        active = bool(s.get("active"))
        freqs = [f for f in s.get("frequencies", []) if _khz(f) is not None]
        return {"_s": s, "dot": "●" if active else "○", "_dot_color": S.GREEN if active else S.MUTED,
                "name": s.get("name", "") + ("  ✎" if s.get("custom") else ""), "country": s.get("country", ""),
                "freqs": "  ".join(f.replace(" kHz", "") for f in freqs), "_freqs": freqs,
                "mode": s.get("mode", ""), "_active": active, "_tip": s.get("info", "")}

    def apply_filter(self):
        q = self.search.text().strip().lower()
        country, mode = self.country.currentData(), self.mode.currentData()
        only = self.active_only.isChecked()
        rows = []
        for r in self.all:
            if country and r["country"] != country:
                continue
            if mode and r["mode"] != mode:
                continue
            if only and not r["_active"]:
                continue
            if q and q not in f"{r['name']} {r['country']} {r['freqs']} {r['mode']}".lower():
                continue
            rows.append(r)
        rows.sort(key=lambda r: (not r["_active"], r["name"].lower()))
        self.model.set_rows(rows)
        self.status.setText(t("listen.spy_count", n=len(rows), total=len(self.all)))

    def _detail(self, r: dict) -> dict:
        s = r["_s"]
        mode = _radio_mode(r["mode"])
        freqs = r["_freqs"]
        first = _khz(freqs[0]) if freqs else None
        tunes = []
        for i, f in enumerate(freqs):
            k = _khz(f)
            txt = t("listen.tune_khz", khz=f"{k:g}", mode=mode) if i == 0 else f"{k:g}"
            tunes.append((txt, int(round(k * 1000)), mode))
        note = "\n\n".join(x for x in (s.get("schedule", ""), s.get("info", "")) if x)
        return {
            "big": f"{first:g} kHz" if first else "—", "name": s.get("name", ""),
            "info": " · ".join(x for x in (r["country"], r["mode"]) if x),
            "facts": [(t("listen.fact.status"), t("listen.active") if r["_active"] else t("listen.inactive"),
                       S.GREEN if r["_active"] else S.MUTED),
                      (t("listen.fact.mode"), r["mode"] or "—", None),
                      (t("listen.fact.country"), r["country"] or "—", None),
                      (t("listen.fact.freqs"), str(len(freqs)), None)],
            "note": note, "tunes": tunes,
            "fav": {"khz": first, "name": s.get("name", ""), "mode": mode, "tab": "spy"} if first else None,
        }

    def find(self, fav: dict) -> dict | None:
        return next((r for r in self.all if r["_s"].get("name") == fav.get("name")), None)

    def status_for(self, fav: dict):
        r = self.find(fav)
        if r is None:
            return None
        return (t("listen.active"), S.GREEN) if r["_active"] else (t("listen.inactive"), S.MUTED)

    def show_fav(self, fav: dict) -> dict | None:
        r = self.find(fav)
        if r is None:
            return None
        self.select_row(r)
        return self.detail(r)


# ── Digital modes ───────────────────────────────────────────────────────────
class DigitalView(_ListBase):
    COLS = ["mhz", "mode", "band", "region", "note", "tune"]
    WIDTHS = {"mhz": 120, "mode": 100, "band": 80, "region": 140, "tune": 90}
    STRETCH = "note"
    STORE = "digital"

    def __init__(self, core, parent=None):
        super().__init__(core, parent)
        from modules import ft8_dialog as FD
        self.all = []
        for khz, m, b, reg, note in FD._FREQS:
            reg, note = FD._loc(reg, FD._REGION_EN), FD._loc(note, FD._NOTE_EN)
            self.all.append({"_khz": khz, "mhz": f"{khz / 1000:.4f}", "mode": m,
                             "_mode_color": MODE_COLORS.get(m, S.TEXT), "band": b, "region": reg,
                             "note": note})
        self.search.setPlaceholderText(t("listen.dig_search"))
        bands = []
        for r in sorted(self.all, key=lambda r: r["_khz"]):
            if r["band"] not in bands:
                bands.append(r["band"])
        self.band = self.combo(t("listen.band"), [(b, b) for b in bands])
        modes = []
        for r in self.all:
            if r["mode"] not in modes:
                modes.append(r["mode"])
        self.mode = self.combo(t("listen.mode"), [(m, m) for m in modes])
        self.flt.addStretch(1)
        self.flt.addWidget(label(t("listen.dig_src"), S.ui_font(12), S.MUTED))
        self.apply_filter()

    def headers(self) -> dict:
        return {"mhz": "MHz", "mode": t("listen.col.mode"), "band": t("listen.band"),
                "region": t("listen.col.region"), "note": t("listen.col.note")}

    def apply_filter(self):
        q = self.search.text().strip().lower().replace(",", ".")
        band, mode = self.band.currentData(), self.mode.currentData()
        rows = []
        for r in self.all:
            if band and r["band"] != band:
                continue
            if mode and r["mode"] != mode:
                continue
            if q and q not in f"{r['_khz']:g} {r['mhz']} {r['mode']} {r['band']} {r['region']} {r['note']}".lower():
                continue
            rows.append(r)
        rows.sort(key=lambda r: r["_khz"])
        self.model.set_rows(rows)
        self.status.setText(t("listen.dig_count", n=len(rows), total=len(self.all)))

    def detail(self, r: dict) -> dict:
        mhz = f"{r['_khz'] / 1000:.3f}"
        return {
            "big": f"{mhz} MHz", "name": f"{r['mode']} · {r['band']}",
            "info": " · ".join(x for x in (r["region"], r["note"]) if x),
            "facts": [(t("listen.fact.mode"), r["mode"], r["_mode_color"]),
                      (t("listen.band"), r["band"], None),
                      (t("listen.col.region"), r["region"] or "—", None),
                      (t("listen.fact.dial"), f"{r['_khz']:g} kHz", None)],
            "tunes": [(t("listen.tune_mhz", mhz=mhz, mode=r["mode"]), int(round(r["_khz"] * 1000)), r["mode"])],
            "fav": {"khz": r["_khz"], "name": f"{r['mode']} {r['band']}", "mode": r["mode"], "tab": "digital"},
        }

    def find(self, fav: dict) -> dict | None:
        k = float(fav.get("khz", 0))
        return next((r for r in self.all if abs(r["_khz"] - k) < 0.01), None)

    def status_for(self, fav: dict):
        return (t("listen.digital_mode"), S.CYAN) if self.find(fav) else None

    def show_fav(self, fav: dict) -> dict | None:
        r = self.find(fav)
        if r is None:
            return None
        self.select_row(r)
        return self.detail(r)
