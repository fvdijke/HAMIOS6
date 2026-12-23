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


def _band(khz: float) -> str:
    """Amateur band of a frequency ('' outside the bands)."""
    from modules.digi.map_layer import band_of
    return band_of(khz * 1000)


def _band_col(band: str):
    from modules.band_colors import band_color
    return band_color(band) if band else None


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

    def tune_hz(self, row: int) -> int | None:
        r = self.rows[row]
        if r.get("_user"):
            return int(round(r["_user"]["khz"] * 1000))
        if "_dial" in r:                                  # picture modes: where the radio goes (WEFAX 1.9 kHz lower)
            return int(round(r["_dial"] * 1000))
        if "_khz" in r:
            return int(round(r["_khz"] * 1000))
        k = _khz(r["_freqs"][0]) if r.get("_freqs") else None
        return int(round(k * 1000)) if k else None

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
            if k == "band" and cell:
                from modules.band_colors import band_color
                return QColor(band_color(cell))           # the band's own colour, as everywhere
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
        from .listen_common import all_source_buttons
        self.flt.addWidget(all_source_buttons(self.model))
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
        # own frequencies (modules/user_freqs): on top of every list
        from .qtutil import on
        from .user_freqs_ui import UserFreqBar, attach, notifier
        self.own_bar = UserFreqBar(self, self._prefill)
        self.own_bar.toggled.connect(lambda _on: self.apply_filter())
        attach(self.table, lambda i: self.model.rows[i].get("_user"),
               lambda i: self._prefill(self.model.rows[i]))
        self.own: list[dict] = []
        self.load_own()
        on(self, notifier().changed, self._own_changed)

    # ── own frequencies ──────────────────────────────────────────────────────
    def load_own(self):
        from modules import user_freqs as UF
        self.own = [self.own_row(e) for e in UF.load() if UF.shown_in(e, self.STORE)]

    def _own_changed(self, entry_id: str = ""):
        self.load_own()
        self.apply_filter()
        if entry_id and self.isVisible():            # new/edited: at its place, selected, in view
            from .user_freqs_ui import reveal
            if reveal(self.table, lambda i: (self.model.rows[i].get("_user") or {}).get("id"), entry_id,
                      self.status):
                r = next(r for r in self.model.rows if (r.get("_user") or {}).get("id") == entry_id)
                self.picked.emit(self.own_detail(r))

    def own_row(self, e: dict) -> dict:
        """Own entry as a row of this list (subclasses fill their columns)."""
        return {"_user": e}

    def own_rows(self) -> list[dict]:
        from .user_freqs_ui import matches
        q = self.search.text()
        return [r for r in self.own if matches(r["_user"], q)]

    def only_own(self) -> bool:
        return self.own_bar.only.isChecked()

    def _prefill(self, r: dict | None = None) -> dict | None:
        """Selected row as a start for a new own frequency."""
        if r is None:
            sel = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
            r = self.model.rows[sel[0].row()] if sel else None
        if r is None or r.get("_user"):
            return None
        hz = self.model.tune_hz(self.model.rows.index(r)) if r in self.model.rows else None
        if not hz:
            return None
        d = self.detail(r)
        mode = d["tunes"][0][2] if d.get("tunes") else ""
        return {"khz": hz / 1000, "name": d.get("name", ""), "mode": mode, "note": d.get("info", "")}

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
        d = self.own_detail(row) if row.get("_user") else self.detail(row)
        self.picked.emit(d)
        from .listen_common import on_src_switch, row_tune_allowed
        if self.COLS[index.column()] != "tune" or not d.get("tunes"):
            return
        _txt, hz, mode = d["tunes"][0]
        if on_src_switch(self.table, index):              # TRX | SDR for this frequency
            from . import listen_source as LS
            LS.toggle(int(hz))
            self.picked.emit(d)                           # the side panel shows the new choice
        elif row_tune_allowed(hz) and on_tune_button(self.table, index):
            self.tune.emit(hz, mode, d.get("name", ""))

    def own_detail(self, row: dict) -> dict:
        from .user_freqs_ui import detail
        return detail(row["_user"], self.STORE)

    def find_own(self, fav: dict) -> dict | None:
        uid = fav.get("user")
        return next((r for r in self.own if r["_user"]["id"] == uid), None) if uid else None

    def show_fav(self, fav: dict) -> dict | None:
        r = self.find(fav)
        if r is None:
            return None
        self.select_row(r)
        return self.own_detail(r) if r.get("_user") else self.detail(r)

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
        self.flt.addWidget(self.own_bar)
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

    def own_row(self, e: dict) -> dict:
        from .user_freqs_ui import STAR, active
        on = active(e)
        return {"_user": e, "dot": STAR, "_dot_color": S.ACCENT, "name": e["name"] or t("listen.own"),
                "_name_color": S.ACCENT, "country": e.get("note", ""), "freqs": f"{e['khz']:g}",
                "_freqs_color": S.ACCENT, "mode": e.get("mode", ""), "_active": on, "_tip": e.get("note", "")}

    def apply_filter(self):
        q = self.search.text().strip().lower()
        country, mode = self.country.currentData(), self.mode.currentData()
        only = self.active_only.isChecked()
        own = [r for r in self.own_rows() if not only or r["_active"]]
        if self.only_own():
            self.model.set_rows(own)
            self.status.setText(t("listen.spy_count", n=len(own), total=len(self.all) + len(self.own)))
            return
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
        rows = own + rows                                # own stations at their place (active, name)
        rows.sort(key=lambda r: (not r["_active"], r["name"].lower()))
        self.model.set_rows(rows)
        self.status.setText(t("listen.spy_count", n=len(rows), total=len(self.all) + len(self.own)))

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
        if fav.get("user"):
            return self.find_own(fav)
        return next((r for r in self.all if r["_s"].get("name") == fav.get("name")), None)

    def status_for(self, fav: dict):
        r = self.find(fav)
        if r is None:
            return None
        return (t("listen.active"), S.GREEN) if r["_active"] else (t("listen.inactive"), S.MUTED)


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
        self.flt.addWidget(self.own_bar)
        self.flt.addStretch(1)
        self.flt.addWidget(label(t("listen.dig_src"), S.ui_font(12), S.MUTED))
        self.apply_filter()

    def headers(self) -> dict:
        return {"mhz": "MHz", "mode": t("listen.col.mode"), "band": t("listen.band"),
                "region": t("listen.col.region"), "note": t("listen.col.note")}

    def own_row(self, e: dict) -> dict:
        from .user_freqs_ui import STAR
        m = e.get("mode", "")
        return {"_user": e, "mhz": f"{STAR} {e['khz'] / 1000:.4f}", "_mhz_color": S.ACCENT, "mode": m,
                "_mode_color": MODE_COLORS.get(m, S.TEXT), "band": _band(e["khz"]), "region": t("listen.own"),
                "_region_color": S.ACCENT, "note": " · ".join(x for x in (e["name"], e.get("note", "")) if x)}

    def apply_filter(self):
        q = self.search.text().strip().lower().replace(",", ".")
        band, mode = self.band.currentData(), self.mode.currentData()
        own = [r for r in self.own_rows() if (not mode or r["mode"] == mode) and (not band or r["band"] == band)]
        if self.only_own():
            self.model.set_rows(own)
            self.status.setText(t("listen.dig_count", n=len(own), total=len(self.all) + len(self.own)))
            return
        rows = []
        for r in self.all:
            if band and r["band"] != band:
                continue
            if mode and r["mode"] != mode:
                continue
            if q and q not in f"{r['_khz']:g} {r['mhz']} {r['mode']} {r['band']} {r['region']} {r['note']}".lower():
                continue
            rows.append(r)
        rows = own + rows                                # own frequencies at their place (kHz)
        rows.sort(key=lambda r: r["_user"]["khz"] if r.get("_user") else r["_khz"])
        self.model.set_rows(rows)
        self.status.setText(t("listen.dig_count", n=len(rows), total=len(self.all) + len(self.own)))

    def detail(self, r: dict) -> dict:
        mhz = f"{r['_khz'] / 1000:.3f}"
        return {
            "big": f"{mhz} MHz", "name": f"{r['mode']} · {r['band']}",
            "info": " · ".join(x for x in (r["region"], r["note"]) if x),
            "facts": [(t("listen.fact.mode"), r["mode"], r["_mode_color"]),
                      (t("listen.band"), r["band"], _band_col(r["band"])),
                      (t("listen.col.region"), r["region"] or "—", None),
                      (t("listen.fact.dial"), f"{r['_khz']:g} kHz", None)],
            "tunes": [(t("listen.tune_mhz", mhz=mhz, mode=r["mode"]), int(round(r["_khz"] * 1000)), r["mode"])],
            "fav": {"khz": r["_khz"], "name": f"{r['mode']} {r['band']}", "mode": r["mode"], "tab": "digital"},
        }

    def find(self, fav: dict) -> dict | None:
        if fav.get("user"):
            return self.find_own(fav)
        k = float(fav.get("khz", 0))
        return next((r for r in self.all if abs(r["_khz"] - k) < 0.01), None)

    def status_for(self, fav: dict):
        r = self.find(fav)
        if r is not None and r.get("_user"):
            return (t("listen.own"), S.ACCENT)
        return (t("listen.digital_mode"), S.CYAN) if r else None


# ── Picture modes: SSTV, WEFAX ──────────────────────────────────────────
class PictureView(_ListBase):
    """Frequencies for the picture decoders (modules/image_freqs). WEFAX is listed by its carrier;
    Tune puts the radio 1.9 kHz lower on USB."""
    COLS = ["mhz", "mode", "station", "radio", "region", "note", "tune"]
    WIDTHS = {"mhz": 120, "mode": 90, "station": 170, "radio": 70, "region": 140, "tune": 90}
    STRETCH = "note"
    STORE = "image"

    def __init__(self, core, parent=None):
        super().__init__(core, parent)
        self._fill()
        self.search.setPlaceholderText(t("listen.pic_search"))
        self.mode = self.combo(t("listen.mode"), [(m, m) for m in ("SSTV", "WEFAX")])
        self.flt.addWidget(self.own_bar)
        self.flt.addStretch(1)
        self.flt.addWidget(label(t("listen.pic_src"), S.ui_font(12), S.MUTED))
        self.apply_filter()
        if hasattr(core, "sstv_updated"):
            core.sstv_updated.connect(self._on_sstv)

    def _fill(self):
        """The ISS stands at the frequency of the SSTV panel in Sats: the last announcement."""
        from modules import image_freqs as IF, sstv_events as SE
        self._iss = SE.iss_mhz(getattr(self._core, "sstv", None) or {})
        self.all = []
        for khz, m, radio, station, reg, note in IF.FREQS:
            if station == IF.ISS_STATION:
                khz = self._iss * 1000
            self.all.append({"_khz": khz, "_dial": IF.dial_khz(khz, m), "mhz": f"{khz / 1000:.4f}", "mode": m,
                             "_mode_color": MODE_COLORS.get(m, S.TEXT), "station": station, "radio": radio,
                             "region": t(f"listen.pic.r.{reg}") if reg else "",
                             "note": t(f"listen.pic.n.{note}") if note else "", "band": _band(khz)})

    def _on_sstv(self):
        from modules import sstv_events as SE
        if SE.iss_mhz(self._core.sstv) != self._iss:
            self._fill()
            self.apply_filter()

    def headers(self) -> dict:
        return {"mhz": "MHz", "mode": t("listen.col.mode"), "station": t("listen.col.station"),
                "radio": t("listen.col.radio"), "region": t("listen.col.region"), "note": t("listen.col.note")}

    def own_row(self, e: dict) -> dict:
        from .user_freqs_ui import STAR
        m = e.get("mode", "")
        return {"_user": e, "mhz": f"{STAR} {e['khz'] / 1000:.4f}", "_mhz_color": S.ACCENT, "mode": m,
                "_mode_color": MODE_COLORS.get(m, S.TEXT), "station": e["name"] or t("listen.own"),
                "radio": m, "region": t("listen.own"), "_region_color": S.ACCENT, "note": e.get("note", "")}

    def apply_filter(self):
        q = self.search.text().strip().lower().replace(",", ".")
        mode = self.mode.currentData()
        own = self.own_rows()
        if self.only_own():
            self.model.set_rows(own)
            self.status.setText(t("listen.dig_count", n=len(own), total=len(self.all) + len(self.own)))
            return
        rows = [r for r in self.all if (not mode or r["mode"] == mode) and
                (not q or q in f"{r['_khz']:g} {r['mhz']} {r['mode']} {r['station']} {r['region']} {r['note']}".lower())]
        rows = own + rows
        rows.sort(key=lambda r: r["_user"]["khz"] if r.get("_user") else r["_khz"])
        self.model.set_rows(rows)
        self.status.setText(t("listen.pic_count", n=len(rows), total=len(self.all) + len(self.own)))

    def detail(self, r: dict) -> dict:
        mhz = f"{r['_khz'] / 1000:.4f}".rstrip("0").rstrip(".")
        dial = r["_dial"]
        facts = [(t("listen.fact.mode"), r["mode"], r["_mode_color"]),
                 (t("listen.col.radio"), r["radio"], None),
                 (t("listen.col.region"), r["region"] or "—", None),
                 (t("listen.fact.dial"), f"{dial:g} kHz", None)]
        if r["mode"] == "WEFAX":
            facts.insert(3, (t("listen.pic.carrier"), f"{r['_khz']:g} kHz", None))
        hz = int(round(dial * 1000))
        return {
            "big": f"{mhz} MHz", "name": f"{r['station']} · {r['mode']}",
            "info": " · ".join(x for x in (r["region"], r["note"], t(f"listen.pic.how.{r['mode']}")) if x),
            "facts": facts,
            "tunes": [(t("listen.tune_mhz", mhz=f"{dial / 1000:.4f}", mode=r["radio"]), hz, r["radio"])],
            "fav": {"khz": r["_khz"], "name": f"{r['station']} {r['mode']}", "mode": r["mode"], "tab": "image",
                    "dial_hz": hz, "radio": r["radio"]},
        }

    def find(self, fav: dict) -> dict | None:
        if fav.get("user"):
            return self.find_own(fav)
        k = float(fav.get("khz", 0))
        return next((r for r in self.all if abs(r["_khz"] - k) < 0.01), None)

    def status_for(self, fav: dict):
        r = self.find(fav)
        if r is not None and r.get("_user"):
            return (t("listen.own"), S.ACCENT)
        return (r["mode"], MODE_COLORS.get(r["mode"], S.CYAN)) if r else None


# ── Own list: all your own frequencies on one tab ────────────────────────────
class UserView(_ListBase):
    """Every own frequency that is set to show in the Own list (modules/user_freqs)."""
    COLS = ["khz", "name", "mode", "utc", "days", "lists", "note", "tune"]
    WIDTHS = {"khz": 110, "name": 240, "mode": 90, "utc": 120, "days": 90, "lists": 200, "tune": 90}
    STRETCH = "note"
    STORE = "user"

    def __init__(self, core, parent=None):
        super().__init__(core, parent)
        self.search.setPlaceholderText(t("listen.user_search"))
        from modules import user_freqs as UF
        self.mode = self.combo(t("listen.mode"), [(m, m) for m in UF.MODES])
        self.active_only = pill(t("listen.active_only"))
        self.active_only.toggled.connect(lambda _on: self.apply_filter())
        self.flt.addWidget(self.active_only)
        self.own_bar.only.hide()                          # this list is own frequencies only
        self.flt.addWidget(self.own_bar)
        self.flt.addStretch(1)
        self.empty = label(t("listen.user_empty"), S.ui_font(13), S.MUTED)
        self.empty.setWordWrap(True)
        self.layout().insertWidget(2, self.empty)
        self.apply_filter()

    def headers(self) -> dict:
        return {"khz": "kHz", "name": t("ufreq.name"), "mode": t("listen.col.mode"), "utc": "UTC",
                "days": t("ufreq.days"), "lists": t("ufreq.lists"), "note": t("listen.col.note")}

    def own_row(self, e: dict) -> dict:
        from .user_freqs_ui import STAR, active, radio_mode
        on = active(e)
        names = [t(f"ufreq.list.{k}") for k in e.get("lists", []) if k != "user"]
        return {"_user": e, "_active": on, "khz": f"{STAR} {e['khz']:g}", "_khz_color": S.ACCENT,
                "name": e["name"] or t("listen.own"), "_name_color": S.TEXT if on else S.MUTED,
                "mode": radio_mode(e), "_mode_color": MODE_COLORS.get(radio_mode(e), S.TEXT),
                "utc": e.get("utc") or t("listen.own_always"), "days": e.get("days") or t("listen.daily"),
                "lists": " · ".join(names) or "—", "_lists_color": S.TEXT_2, "note": e.get("note", "")}

    def apply_filter(self):
        mode = self.mode.currentData()
        rows = [r for r in self.own_rows() if (not mode or r["mode"] == mode)
                and (not self.active_only.isChecked() or r["_active"])]
        rows.sort(key=lambda r: r["_user"]["khz"])
        self.model.set_rows(rows)
        self.empty.setVisible(not self.own)
        self.table.setVisible(bool(self.own))
        self.status.setText(t("listen.user_count", n=len(rows), total=len(self.own)))

    def detail(self, r: dict) -> dict:
        return self.own_detail(r)

    def find(self, fav: dict) -> dict | None:
        return self.find_own(fav)

    def status_for(self, fav: dict):
        return (t("listen.own"), S.ACCENT) if self.find(fav) else None

    def show_fav(self, fav: dict) -> dict | None:
        r = self.find(fav)
        if r is None:
            return None
        self.select_row(r)
        return self.own_detail(r)
