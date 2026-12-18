"""
HAMIOS 6 — FT8/FT4 decoder window (receive only).

Opens from Listen › Digital modes (button "Decoder") and floats above every
view, like the propagation overview: a movable, resizable glass panel. While
it is open the chosen sound input is decoded slot by slot; closing it stops
listening and frees the sound card.

  head     title, state, dial frequency (CAT), mode FT8/FT4, sound input, pause
  tiles    cycle with countdown · audio level · PC clock (from the median DT) · last cycle
  fall     waterfall 0–3000 Hz with the decodes of the last cycle marked
  table    UTC · dB · DT · Hz · message · country · km  (CQ green, calls you orange)
Clicking a line picks that station: its path is drawn on the map.
"""

from __future__ import annotations

import datetime as _dt
import time

import numpy as np
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLineEdit, QPushButton, QSizePolicy, QTableView, QVBoxLayout,
                               QWidget)

from modules.config import save_config
from modules.digi import stations as ST
from modules.digi.modes import SPECS, spec as mode_spec
from modules.digi.receiver import DigiReceiver, input_devices

from . import style as S
from .glass import GlassPanel, caps_label, label
from .listen_common import FIELD_QSS, pill, setup_table
from .strings import t

MAX_ROWS = 500
KIND_COLOR = {"cq": S.GREEN, "me": S.ACCENT}


def _tile() -> tuple[QWidget, QVBoxLayout]:
    w = QWidget()
    w.setObjectName("tile")
    w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    w.setStyleSheet("QWidget#tile { background: rgba(255,255,255,0.04);"
                    " border: 1px solid rgba(255,255,255,0.06); border-radius: 10px; }")
    v = QVBoxLayout(w)
    v.setContentsMargins(12, 8, 12, 8)
    v.setSpacing(2)
    return w, v


class CycleRing(QWidget):
    """Ring that fills during the slot."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(38, 38)
        self.frac = 0.0

    def set_frac(self, f: float):
        self.frac = max(0.0, min(1.0, f))
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(4, 4, 30, 30)
        p.setPen(QPen(QColor(255, 255, 255, 26), 4))
        p.drawEllipse(r)
        pen = QPen(QColor(S.ACCENT), 4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(r, 90 * 16, int(-self.frac * 360 * 16))


class LevelBar(QWidget):
    """Audio level: green in the good range (-40…-10 dBFS), amber when too low or high."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(8)
        self.db = -120.0

    def set_db(self, db: float):
        self.db = db
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 20))
        p.drawRoundedRect(r, 4, 4)
        f = max(0.0, min(1.0, (self.db + 80.0) / 80.0))
        ok = -45.0 <= self.db <= -8.0
        p.setBrush(QColor(S.GREEN if ok else S.AMBER))
        p.drawRoundedRect(QRectF(0, 0, r.width() * f, r.height()), 4, 4)


class Waterfall(QWidget):
    """Scrolling waterfall, newest line on top, 0–3000 Hz."""

    LINES = 140
    HISTORY = 300               # lines (~30 s) for the noise floor per frequency
    FILTERS = (0, 1, 2)         # off, light, strong

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(96)
        self._img: QImage | None = None
        self._buf: np.ndarray | None = None
        # noise filter (display only; the decoder always gets the untouched audio)
        self.filter = 1
        self._hist: np.ndarray | None = None              # recent raw lines (dB)
        self._hist_n = 0
        self._floor: np.ndarray | None = None             # noise floor per bin
        self.marks: list[tuple[float, str, str]] = []    # (Hz, call, colour)
        self.notice = ""                                 # CAT off / radio offline: grey text, no waterfall
        self._lut = self._make_lut()

    @staticmethod
    def _make_lut() -> np.ndarray:
        stops = [(0.0, (6, 14, 24)), (0.35, (10, 40, 70)), (0.6, (30, 120, 170)),
                 (0.8, (63, 208, 255)), (1.0, (235, 250, 255))]
        lut = np.zeros((256, 4), dtype=np.uint8)
        for i in range(256):
            x = i / 255
            for (x0, c0), (x1, c1) in zip(stops, stops[1:]):
                if x0 <= x <= x1:
                    f = (x - x0) / (x1 - x0)
                    rgb = [int(a + (b - a) * f) for a, b in zip(c0, c1)]
                    break
            lut[i] = [rgb[2], rgb[1], rgb[0], 255]          # BGRA (Format_RGB32)
        return lut

    def set_notice(self, text: str):
        if text == self.notice:
            return
        self.notice = text
        if text:
            self._buf, self._img = None, None
        self.update()

    def set_filter(self, level: int):
        self.filter = level if level in self.FILTERS else 1

    def _noise_floor(self, rel: np.ndarray) -> np.ndarray:
        """Per-bin noise shape from the low percentiles of the last ~30 s of lines, each line first taken
        relative to its own median (so silence, AGC and retuning do not upset it). A signal that
        comes and goes (FT8, JS8, even every slot) leaves it alone; a steady carrier or hum and the
        slope of the radio's filter become floor."""
        n = len(rel)
        if self._hist is None or self._hist.shape[1] != n:
            self._hist = np.zeros((self.HISTORY, n), dtype=np.float32)
            self._hist_n, self._floor = 0, None
        self._hist[self._hist_n % self.HISTORY] = rel
        self._hist_n += 1
        if self._floor is None or self._hist_n % 10 == 0:
            rows = self._hist[:min(self._hist_n, self.HISTORY)]
            if len(rows) < 20:
                self._floor = np.full(n, -4.0)
            else:                       # the steadier 25th percentile, but never above the 5th + its usual gap
                p5, p25 = np.percentile(rows, (5, 25), axis=0)
                self._floor = np.minimum(p25, p5 + float(np.median(p25 - p5)))
        return self._floor

    def filtered(self, db: np.ndarray) -> np.ndarray:
        """One waterfall line as 0..1 brightness, with the chosen noise filter."""
        db = np.asarray(db, dtype=np.float64)
        rel = db - float(np.median(db))
        if self.filter == 0:
            return np.clip((rel + 3.0) / 30.0, 0.0, 1.0)
        rel = rel - self._noise_floor(rel)                # flat background, carriers and hum gone
        if self.filter == 1:
            return np.clip((rel + 1.5) / 24.0, 0.0, 1.0)
        rel = np.convolve(rel, (0.25, 0.5, 0.25), mode="same")   # strong: less speckle
        return np.clip((rel - 2.5) / 18.0, 0.0, 1.0)              # and a noise gate

    def add_line(self, db: np.ndarray):
        if self.notice:
            return
        n = len(db)
        if self._buf is None or self._buf.shape[1] != n:
            self._buf = np.zeros((self.LINES, n), dtype=np.uint8)
        v = self.filtered(db)
        self._buf = np.roll(self._buf, 1, axis=0)
        self._buf[0] = (v * 255).astype(np.uint8)
        rgba = np.ascontiguousarray(self._lut[self._buf])
        self._img = QImage(rgba.data, n, self.LINES, n * 4, QImage.Format.Format_RGB32).copy()
        self.update()

    def clear(self):
        self._buf, self._img, self.marks = None, None, []
        self._hist, self._floor = None, None
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(6, 14, 24))
        p.drawRoundedRect(r, 10, 10)
        if self.notice:
            p.setPen(QColor(S.MUTED))
            p.setFont(S.ui_font(13))
            p.drawText(r.adjusted(16, 8, -16, -8), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                       self.notice)
        elif self._img is not None:
            p.save()
            from PySide6.QtGui import QPainterPath
            clip = QPainterPath()
            clip.addRoundedRect(r, 10, 10)
            p.setClipPath(clip)
            p.drawImage(r, self._img)
            p.restore()
        p.setFont(S.mono_font(10, QFont.Weight.DemiBold))
        for hz, call, col in self.marks:
            x = r.left() + r.width() * hz / 3000.0
            p.setPen(QPen(QColor(col), 1.5))
            p.drawLine(int(x), int(r.top() + 2), int(x), int(r.top() + 10))
            p.drawText(int(x) + 3, int(r.top() + 12), call)
        p.setPen(QPen(QColor(255, 255, 255, 25), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 10, 10)


class _Model(QAbstractTableModel):
    COLS = ["utc", "db", "dt", "hz", "band", "mode", "msg", "country", "km"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.all: list[dict] = []
        self.rows: list[dict] = []

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.COLS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return t(f"digi.col.{self.COLS[section]}").upper()
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        r = self.rows[index.row()]
        k = self.COLS[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            if k == "band":
                return f"● {r['band']}" if r.get("band") else "—"
            return r.get(k, "")
        if role == Qt.ItemDataRole.ForegroundRole:
            if k == "msg":
                return QColor(KIND_COLOR.get(r["kind"], S.TEXT))
            if k == "band":
                from modules.digi.map_layer import band_color
                return QColor(band_color(r.get("band", "")))
            if k == "db":
                return QColor(S.TEXT if r["snr"] > -10 else S.MUTED)
            if k in ("utc", "dt"):
                return QColor(S.MUTED)
            return QColor(S.TEXT_2)
        if role == Qt.ItemDataRole.FontRole:
            if k == "country":
                return S.ui_font(13)
            if k == "band":
                return S.mono_font(12, QFont.Weight.DemiBold)
            if k == "mode":
                return S.mono_font(12)
            return S.mono_font(12, QFont.Weight.DemiBold if k == "msg" else QFont.Weight.Normal)
        if role == Qt.ItemDataRole.TextAlignmentRole:          # everything left, under its header
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.BackgroundRole:
            if r["kind"] == "me":
                return QColor(255, 154, 31, 30)
            if r.get("first"):
                return QColor(255, 255, 255, 8)
        return None


class DigiWindow(GlassPanel):
    closed = Signal()
    station_picked = Signal(str)
    view_toggle = Signal()            # main screen: map <-> Listen › Digital modes

    def __init__(self, core, cat=None, parent=None):
        # dicht glas: de panelen eronder mogen niet door de tabel heen te lezen zijn
        super().__init__(parent, fill=QColor(9, 13, 19), stroke=QColor(255, 255, 255, 56))   # dunne, zichtbare rand
        self.core, self.cat, self.cfg = core, cat, core.cfg
        self.rx = DigiReceiver(self)
        sp = mode_spec(self.cfg.digi_mode)
        self.rx.set_mode(sp.name if sp is not None and sp.ready else "FT8")
        self._sel_hz = 0                  # frequency picked in Listen › Digital modes
        self.setStyleSheet(FIELD_QSS)
        self._filter = "all"
        self._layer = None
        self._picked = ""
        self._dts: list[float] = []

        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(10)
        self.title = label("", S.display_font(18), S.TEXT)
        head.addWidget(self.title)
        self.chip = label("", S.ui_font(12, QFont.Weight.DemiBold), S.GREEN)
        head.addWidget(self.chip)
        head.addStretch(1)
        self.dial = label("", S.mono_font(13, QFont.Weight.DemiBold), S.CYAN_LIGHT)
        head.addWidget(self.dial)
        self.soon = label("", S.ui_font(12, QFont.Weight.DemiBold), S.AMBER)
        self.soon.hide()
        head.addWidget(self.soon)
        self.mode = QComboBox()
        for name, sp in SPECS.items():            # modes without a decoder yet: listed, greyed out
            self.mode.addItem(name if sp.ready else f"{name} · {t('digi.soon')}", name)
            if not sp.ready:
                self.mode.model().item(self.mode.count() - 1).setEnabled(False)
        self.mode.setCurrentIndex(self.mode.findData(self.rx.mode))
        self.mode.setToolTip(t("digi.mode_tip"))
        self.mode.currentIndexChanged.connect(lambda i: self._mode_changed(self.mode.itemData(i)))
        head.addWidget(self.mode)
        head.addWidget(label(t("digi.input"), S.ui_font(12), S.MUTED))
        self.input = QComboBox()
        self.input.setMinimumWidth(200)
        self.input.setToolTip(t("digi.input_tip"))
        self.input.activated.connect(self._input_chosen)
        head.addWidget(self.input)
        head.addWidget(label(t("digi.nr"), S.ui_font(12), S.MUTED))
        self.nr = QComboBox()
        for lvl in Waterfall.FILTERS:
            self.nr.addItem(t(f"digi.nr.{lvl}"), lvl)
        self.nr.setToolTip(t("digi.nr_tip"))
        head.addWidget(self.nr)
        self.pause = pill(t("digi.pause"))
        self.pause.setFixedHeight(34)
        self.pause.toggled.connect(self._pause_toggled)
        head.addWidget(self.pause)
        v.addLayout(head)

        tiles = QHBoxLayout()
        tiles.setSpacing(8)
        w, tv = _tile()
        row = QHBoxLayout()
        row.setSpacing(10)
        self.ring = CycleRing()
        row.addWidget(self.ring)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.cycle_lbl = label("", S.ui_font(11), S.MUTED)
        self.left_lbl = label("", S.mono_font(14, QFont.Weight.DemiBold))
        col.addWidget(self.cycle_lbl)
        col.addWidget(self.left_lbl)
        row.addLayout(col)
        row.addStretch(1)
        tv.addLayout(row)
        tiles.addWidget(w, 3)
        w, tv = _tile()
        self.audio_lbl = label(t("digi.audio"), S.ui_font(11), S.MUTED)
        tv.addWidget(self.audio_lbl)
        lr = QHBoxLayout()
        self.level = LevelBar()
        lr.addWidget(self.level, 1)
        self.level_lbl = label("—", S.mono_font(12))
        self.level_lbl.setMinimumWidth(64)
        lr.addWidget(self.level_lbl)
        tv.addLayout(lr)
        tiles.addWidget(w, 5)
        w, tv = _tile()
        tv.addWidget(label(t("digi.clock"), S.ui_font(11), S.MUTED))
        self.clock_lbl = label(t("digi.clock_wait"), S.mono_font(13, QFont.Weight.DemiBold), S.MUTED)
        tv.addWidget(self.clock_lbl)
        tiles.addWidget(w, 3)
        w, tv = _tile()
        tv.addWidget(label(t("digi.last"), S.ui_font(11), S.MUTED))
        self.last_lbl = label("—", S.mono_font(12, QFont.Weight.DemiBold))
        tv.addWidget(self.last_lbl)
        tiles.addWidget(w, 6)
        # main screen behind the decoder: map <-> mode list (cyan, as big as a tile)
        self.view_btn = QPushButton(t("digi.to_list"))
        self.view_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.view_btn.setFont(S.ui_font(13, QFont.Weight.DemiBold))
        self.view_btn.setFixedWidth(112)
        self.view_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.view_btn.setStyleSheet(
            f"QPushButton {{ color: {S.CYAN}; background: rgba(63,208,255,0.1);"
            " border: 1px solid rgba(63,208,255,0.55); border-radius: 12px; padding: 0 10px; }"
            "QPushButton:hover { background: rgba(63,208,255,0.2); }")
        self.view_btn.clicked.connect(self.view_toggle.emit)
        tiles.addWidget(self.view_btn)
        v.addLayout(tiles)

        self.fall = Waterfall()
        lvl = getattr(self.cfg, "digi_wf_filter", 1)
        self.fall.set_filter(lvl)
        self.nr.setCurrentIndex(max(0, self.nr.findData(self.fall.filter)))
        self.nr.currentIndexChanged.connect(lambda i: self._nr_changed(self.nr.itemData(i)))
        v.addWidget(self.fall)
        axis = QHBoxLayout()
        axis.setContentsMargins(0, 0, 0, 0)
        for i, hz in enumerate(range(0, 3001, 500)):
            if i:
                axis.addStretch(1)
            axis.addWidget(label(str(hz) + (" Hz" if hz == 0 else ""), S.mono_font(10), S.MUTED))
        v.addLayout(axis)

        flt = QHBoxLayout()
        flt.setSpacing(6)
        self._fbtns = {}
        for key in ("all", "cq", "me"):
            b = pill(t(f"digi.f.{key}"))
            b.setFixedHeight(32)
            b.setAutoExclusive(True)
            b.setChecked(key == "all")
            b.clicked.connect(lambda _c=False, k=key: self._set_filter(k))
            flt.addWidget(b)
            self._fbtns[key] = b
        flt.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("digi.search"))
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(220)
        self.search.textChanged.connect(lambda _s: self._refilter())
        flt.addWidget(self.search)
        v.addLayout(flt)

        self.model = _Model(self)
        self.table = QTableView()
        setup_table(self.table, self.model,
                    {"utc": 74, "db": 50, "dt": 50, "hz": 60, "band": 70, "mode": 74, "msg": 230, "country": 130, "km": 70},
                    _Model.COLS, "msg", self.cfg, "digi")
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.clicked.connect(self._row_clicked)
        v.addWidget(self.table, 1)

        foot = QHBoxLayout()
        foot.setSpacing(14)
        for key, colr in (("cq", S.GREEN), ("me", S.ACCENT)):
            dot = label("◯", S.ui_font(11), colr)
            foot.addWidget(dot)
            foot.addWidget(label(t("digi.legend." + key), S.ui_font(12), S.MUTED))
        # bands heard (colours as on the map); click = band on/off on the map
        self._band_box = QHBoxLayout()
        self._band_box.setSpacing(4)
        self._band_btns: dict[str, QPushButton] = {}
        self._hidden_bands: set[str] = set()
        foot.addSpacing(8)
        foot.addLayout(self._band_box)
        self.clear_btn = QPushButton(t("digi.clear_map"))
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.setToolTip(t("digi.clear_map_tip"))
        self.clear_btn.setStyleSheet(f"QPushButton {{ color: {S.TEXT_2}; background: transparent; border: 1px solid"
                                     " rgba(255,255,255,0.14); border-radius: 8px; padding: 2px 9px; font-size: 11px; }"
                                     f"QPushButton:hover {{ color: {S.TEXT}; border-color: {S.CYAN}; }}")
        self.clear_btn.clicked.connect(self.clear_map)
        foot.addWidget(self.clear_btn)
        foot.addStretch(1)
        self.foot = label(t("digi.foot"), S.ui_font(12), S.MUTED)
        foot.addWidget(self.foot)
        v.addLayout(foot)

        self.rx.decoded.connect(self._on_decoded)
        self.rx.level.connect(self._on_level)
        self.rx.spectrum.connect(self.fall.add_line)
        self.rx.state.connect(self._on_state)
        if cat is not None and hasattr(cat, "freq_changed"):
            cat.freq_changed.connect(lambda _hz: self._show_dial())
        if cat is not None and hasattr(cat, "state_changed"):
            cat.state_changed.connect(lambda _st: self._sync_fall())
        self._clock = QTimer(self)
        self._clock.setInterval(250)
        self._clock.timeout.connect(self._tick)
        self._prune = QTimer(self)
        self._prune.setInterval(60_000)
        self._prune.timeout.connect(lambda: self._layer and self._layer.prune())
        self._update_title()
        self._on_state("off")
        self.hide()

    # ── open / close ──
    def _sync_fall(self):
        """No radio, no waterfall: grey notice when CAT is off or the radio does not answer."""
        st = getattr(self.cat, "state", "off") if self.cat is not None else "off"
        if st == "online":
            self.fall.set_notice("")
        elif st == "off" or not getattr(self.cfg, "cat_enabled", False):
            self.fall.set_notice(t("digi.fall_cat_off"))
        else:
            self.fall.set_notice(t("digi.fall_offline"))

    def open(self):
        self._fill_inputs()
        self._show_dial()
        self._sync_fall()
        self._ensure_layer()
        self.rx.start(self.cfg.digi_audio_device)
        self._clock.start()
        self._prune.start()
        self._tick()
        self.show()

    def hide_window(self):
        self.rx.stop()
        self._clock.stop()
        self._prune.stop()
        self.fall.clear()
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.hide_window()
            return
        super().keyPressEvent(ev)

    # ── map ──
    def _ensure_layer(self):
        m = getattr(self.core, "map", None)
        if m is None or self._layer is not None:
            if self._layer is not None:
                self._layer.set_qth(self.cfg.qth_lat, self.cfg.qth_lon)
            return
        from modules.digi.map_layer import DigiStationsLayer
        self._layer = DigiStationsLayer()
        self._layer.set_qth(self.cfg.qth_lat, self.cfg.qth_lon)
        m._scene.addItem(self._layer)
        if hasattr(m, "add_hover_layer"):
            m.add_hover_layer(self._layer)              # mouse over a station: what was received

    # ── controls ──
    def _fill_inputs(self):
        self.input.blockSignals(True)
        self.input.clear()
        devs = input_devices()
        for dev_id, name in devs:
            self.input.addItem(name, dev_id)
        i = self.input.findData(self.cfg.digi_audio_device)
        if i < 0 and devs:
            i = 0
        self.input.setCurrentIndex(i)
        self.input.blockSignals(False)

    def _input_chosen(self, _i: int):
        dev = self.input.currentData() or ""
        self.cfg.digi_audio_device = dev
        save_config(self.cfg)
        if not self.isHidden():
            self.fall.clear()
            self.rx.start(dev)

    def set_on_map(self, on_map: bool):
        """The main screen behind the decoder changed: the button offers the other one."""
        self.view_btn.setText(t("digi.to_list") if on_map else t("digi.to_map"))
        self.view_btn.setToolTip(t("digi.to_list_tip") if on_map else t("digi.to_map_tip"))

    def set_station(self, hz: int, mode: str):
        """Frequency and mode picked in Listen › Digital modes: the decoder follows."""
        self._sel_hz = int(hz or 0)
        sp = mode_spec(mode)
        if sp is not None and sp.ready:
            self.soon.hide()
            i = self.mode.findData(sp.name)
            if i >= 0 and i != self.mode.currentIndex():
                self.mode.setCurrentIndex(i)
        elif mode:
            self.soon.setText(t("digi.not_yet", mode=sp.name if sp else mode))
            self.soon.show()
        self._show_dial()

    def _mode_changed(self, mode: str):
        if not mode:
            return
        self.soon.hide()
        self.rx.set_mode(mode)
        self.cfg.digi_mode = mode
        save_config(self.cfg)
        self._update_title()
        self._tick()

    def _nr_changed(self, level: int):
        self.fall.set_filter(level)
        self.cfg.digi_wf_filter = self.fall.filter
        save_config(self.cfg)

    def _pause_toggled(self, on: bool):
        self.rx.set_paused(on)
        self.pause.setText(t("digi.resume") if on else t("digi.pause"))

    def _update_title(self):
        self.title.setText(t("digi.title", mode=self.rx.mode))

    def _dial_hz(self) -> int:
        """Dial frequency: from the radio (CAT online), else the one picked in the list (0 = unknown)."""
        hz = getattr(self.cat, "freq", 0) if self.cat is not None else 0
        hz = hz() if callable(hz) else hz
        online = getattr(self.cat, "state", "off") == "online"
        return int(hz) if (online and hz) else int(self._sel_hz or 0)

    def _show_dial(self):
        online = getattr(self.cat, "state", "off") == "online"
        hz = self._dial_hz()
        self.dial.setToolTip(t("digi.dial_cat") if online else (t("digi.dial_list") if hz else ""))
        self.dial.setText(f"{hz / 1e6:.4f} MHz" if hz else t("digi.dial_unknown"))
        self.dial.setStyleSheet(f"color: {S.CYAN_LIGHT if hz else S.MUTED}; background: transparent;")

    def _on_state(self, st: str):
        col = {"listening": S.GREEN, "paused": S.AMBER}.get(st, S.RED if st in ("no_device", "error") else S.MUTED)
        self.chip.setText(t(f"digi.state.{st}"))
        self.chip.setStyleSheet(f"color: {col}; background: transparent;")
        if self.rx.device_name:
            self.audio_lbl.setText(f"{t('digi.audio')} · {self.rx.device_name}")

    def _on_level(self, db: float):
        self.level.set_db(db)
        self.level_lbl.setText(f"{db:.0f} dB")

    def _tick(self):
        slot = SPECS[self.rx.mode].period
        now = time.time()
        start = (now // slot) * slot
        self.ring.set_frac((now - start) / slot)
        self.cycle_lbl.setText(t("digi.cycle", t=_dt.datetime.fromtimestamp(start, _dt.timezone.utc).strftime("%H:%M:%S")))
        self.left_lbl.setText(t("digi.left", s=int(start + slot - now) + 1))

    def _refresh_bands(self):
        """Band chips in the footer: one per band heard, in the band colour."""
        if self._layer is None:
            return
        from modules.digi.map_layer import BANDS, band_color
        heard = self._layer.bands_heard()
        order = [n for n, _a, _b in BANDS if n in heard] + ([""] if "" in heard else [])
        if list(self._band_btns) == order:
            for b, btn in self._band_btns.items():
                btn.setToolTip(t("digi.band_tip", n=heard.get(b, 0)))
            return
        while self._band_box.count():
            w = self._band_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        self._band_btns = {}
        for b in order:
            col = band_color(b)
            btn = QPushButton(f"● {b or '?'}")
            btn.setCheckable(True)
            btn.setChecked(b not in self._hidden_bands)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(t("digi.band_tip", n=heard.get(b, 0)))
            btn.setStyleSheet(f"QPushButton {{ color: {S.MUTED}; background: transparent; border: 1px solid"
                              " rgba(255,255,255,0.08); border-radius: 8px; padding: 2px 7px; font-size: 11px; }"
                              f"QPushButton:checked {{ color: {col}; border-color: {col}; }}")
            btn.toggled.connect(lambda on, b=b: self._band_toggled(b, on))
            self._band_box.addWidget(btn)
            self._band_btns[b] = btn

    def clear_map(self):
        """Stations and paths off the map (the list of messages stays)."""
        if self._layer is not None:
            self._layer.clear()
        self._hidden_bands.clear()
        if self._layer is not None:
            self._layer.set_hidden_bands(())
        self._refresh_bands()

    def _band_toggled(self, band: str, on: bool):
        (self._hidden_bands.discard if on else self._hidden_bands.add)(band)
        if self._layer is not None:
            self._layer.set_hidden_bands(self._hidden_bands)

    def _set_filter(self, key: str):
        self._filter = key
        self._refilter()

    # ── decodes ──
    def _on_decoded(self, res):
        mycall = (self.cfg.callsign or "").upper()
        utc = _dt.datetime.fromtimestamp(res.slot_start, _dt.timezone.utc).strftime("%H%M%S")
        new, countries, marks = [], set(), []
        from modules.digi.map_layer import band_of
        dial = self._dial_hz()
        for d in sorted(res.decodes, key=lambda d: -d.snr):
            h = ST.who(d.text, mycall)
            country, km, pos = "", "", None
            if h.call:
                pos = ST.locate(h.call, h.grid)
            if pos is not None:
                lat, lon, country = pos
                dist, brg = ST.distance_bearing(self.cfg.qth_lat, self.cfg.qth_lon, lat, lon)
                km = f"{dist:,.0f}".replace(",", " ")
                if self._layer is not None:
                    self._layer.add(h.call, lat, lon, h.kind, res.slot_start,
                                    {"country": country, "grid": h.grid, "km": km, "bearing": brg,
                                     "snr": d.snr, "freq": d.freq, "msg": d.text, "mode": self.rx.mode,
                                     "dial_hz": self._dial_hz()})
            if country:
                countries.add(country)
            new.append({"utc": utc, "db": f"{d.snr:+d}", "snr": d.snr, "dt": f"{d.dt:.1f}",
                        "hz": str(int(d.freq)), "msg": t("digi.js8_jsc") if d.text == "[JSC]" else d.text, "country": country, "km": km,
                        "band": band_of(dial + d.freq) if dial else "",
                        "mode": self.rx.mode,                     # the mode it was received in
                        "kind": h.kind, "call": h.call, "first": False})
            marks.append((d.freq, h.call, KIND_COLOR.get(h.kind, S.CYAN_LIGHT)))
            self._dts.append(d.dt)
        if new:
            new[0]["first"] = True
        self._dts = self._dts[-60:]
        self.model.all = (new + self.model.all)[:MAX_ROWS]
        self.fall.marks = marks
        self.fall.update()
        self.last_lbl.setText(t("digi.last_val", n=len(res.decodes), c=len(countries)))
        self._refresh_bands()
        self._update_clock()
        self._refilter()

    def _update_clock(self):
        if len(self._dts) < 3:
            return
        med = float(np.median(self._dts))
        txt = f"{med:+.1f}"
        if abs(med) <= 0.5:
            self.clock_lbl.setText(t("digi.clock_ok", dt=txt))
            col = S.GREEN
        else:
            self.clock_lbl.setText(t("digi.clock_bad", dt=txt))
            col = S.AMBER if abs(med) <= 1.5 else S.RED
        self.clock_lbl.setStyleSheet(f"color: {col}; background: transparent;")

    def _refilter(self):
        q = self.search.text().strip().upper()
        rows = []
        for r in self.model.all:
            if self._filter == "cq" and r["kind"] != "cq":
                continue
            if self._filter == "me" and r["kind"] != "me":
                continue
            if q and q not in r["msg"] and q not in r["country"].upper():
                continue
            rows.append(r)
        self.model.set_rows(rows)

    def _row_clicked(self, index):
        r = self.model.rows[index.row()]
        self._picked = r.get("call", "")
        if self._layer is not None:
            self._layer.set_selected(self._picked)
        self.station_picked.emit(self._picked)
