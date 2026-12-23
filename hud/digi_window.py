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
Clicking a line picks that station: its path is drawn on the decoder's own map
(hud/digi_map.py, button ◱ Map), which has its own layers, apart from the main map.
"""

from __future__ import annotations

import collections
import datetime as _dt
import time

import numpy as np
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLineEdit, QPushButton, QSizePolicy, QTableView, QVBoxLayout,
                               QWidget)

from modules.config import save_config
from modules.digi import stations as ST
from modules.digi.modes import SPECS, spec as mode_spec
from modules.digi.receiver import DigiReceiver, input_devices

from . import style as S
from .glass import GlassPanel, caps_label, label
from .image_pane import ImagePane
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
        # picture modes: where the signal belongs (band + labelled lines) and where it was found
        self.band: tuple[float, float] | None = None
        self.guides: list[tuple[float, str]] = []        # (Hz, label)
        self.found: list[float] = []                     # Hz where black/white actually sit
        self.found_label = ""
        self.rig: dict | None = None                     # the radio's receive filter (CAT): lo/hi, notch, contour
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

    def set_guides(self, band=None, guides=(), found=(), found_label: str = ""):
        """Picture modes: shade the band the signal belongs in, mark its tones, and mark where the
        decoder actually finds black and white (so a tuning error shows at a glance)."""
        self.band, self.guides = band, list(guides)
        self.found, self.found_label = [f for f in found if f], found_label
        self.update()

    def set_rig(self, rig: dict | None):
        """The radio's receive filter as it lands in the audio (see modules.cat_status.read_yaesu_filter)."""
        if rig != self.rig:
            self.rig = rig
            self.update()

    def _paint_rig(self, p: QPainter, r: QRectF):
        """Outside the passband dimmed, its edges as lines with the width; the notch red, the contour violet."""
        g = self.rig or {}
        X = lambda hz: r.left() + r.width() * max(0.0, min(3000.0, hz)) / 3000.0     # noqa: E731
        p.setFont(S.mono_font(9, QFont.Weight.DemiBold))
        lo, hi = g.get("lo"), g.get("hi")
        if lo is not None and hi is not None and hi > lo:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 120))
            p.drawRect(QRectF(r.left(), r.top() + 1, X(lo) - r.left(), r.height() - 2))
            p.drawRect(QRectF(X(hi), r.top() + 1, r.right() - X(hi), r.height() - 2))
            p.setPen(QPen(QColor(255, 255, 255, 150), 1))
            for hz in (lo, hi):
                p.drawLine(QPointF(X(hz), r.top() + 2), QPointF(X(hz), r.bottom() - 2))
            txt = f"{g.get('width')} Hz" + (f"  {g['shift']:+d}" if g.get("shift") else "")
            p.setPen(QColor(255, 255, 255, 190))
            p.drawText(QRectF(X(lo), r.bottom() - 16, X(hi) - X(lo), 14),
                       Qt.AlignmentFlag.AlignCenter, txt)
        if g.get("contour"):
            x = X(g["contour"])
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(190, 120, 255, 45))
            p.drawRect(QRectF(x - r.width() * 100 / 3000, r.top() + 1, r.width() * 200 / 3000, r.height() - 2))
            p.setPen(QPen(QColor(200, 140, 255), 1.5))
            p.drawLine(QPointF(x, r.top() + 2), QPointF(x, r.bottom() - 2))
            p.drawText(QPointF(x + 4, r.top() + 24), "CONT")
        if g.get("notch"):
            x = X(g["notch"])
            p.setPen(QPen(QColor(255, 80, 80), 2))
            p.drawLine(QPointF(x, r.top() + 2), QPointF(x, r.bottom() - 2))
            p.setPen(QColor(255, 110, 110))
            p.drawText(QPointF(x + 4, r.top() + 36), "NOTCH")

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
        if self.rig and not self.notice:
            self._paint_rig(p, r)
        if self.band and not self.notice:
            x0 = r.left() + r.width() * self.band[0] / 3000.0
            x1 = r.left() + r.width() * self.band[1] / 3000.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 154, 31, 22))
            p.drawRect(QRectF(x0, r.top() + 1, x1 - x0, r.height() - 2))
            p.setFont(S.mono_font(9, QFont.Weight.DemiBold))
            for hz, lab in self.guides:
                x = r.left() + r.width() * hz / 3000.0
                pen = QPen(QColor(255, 154, 31, 170), 1, Qt.PenStyle.DashLine)
                p.setPen(pen)
                p.drawLine(int(x), int(r.top() + 2), int(x), int(r.bottom() - 2))
                p.setPen(QColor(255, 178, 77))
                p.drawText(int(x) + 3, int(r.bottom() - 4), lab)
            for i, hz in enumerate(self.found):
                x = r.left() + r.width() * hz / 3000.0
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(S.GREEN))
                tri = [QPointF(x - 5, r.top() + 1), QPointF(x + 5, r.top() + 1), QPointF(x, r.top() + 9)]
                p.drawPolygon(tri)
                if i == len(self.found) - 1 and self.found_label:
                    p.setPen(QColor(S.GREEN))
                    p.drawText(int(x) + 7, int(r.top() + 10), self.found_label)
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
    map_toggle = Signal()             # the decoder's own map: open / close
    bands_changed = Signal()          # band chips toggled: the map's legend follows
    _file_done = Signal(object, str)  # recording decoded in a thread: (result, name)

    def __init__(self, core, cat=None, parent=None):
        # dicht glas: de panelen eronder mogen niet door de tabel heen te lezen zijn
        super().__init__(parent, fill=S.FLOAT_FILL, stroke=S.FLOAT_STROKE)   # opaque, a little lighter; thin edge
        self.core, self.cat, self.cfg = core, cat, core.cfg
        self.rx = DigiReceiver(self)
        sp = mode_spec(self.cfg.digi_mode)
        self.rx.set_mode(sp.name if sp is not None and sp.ready else "FT8")
        self._sel_hz = 0                  # frequency picked in Listen › Digital modes
        self.setStyleSheet(FIELD_QSS)
        self._filter = "all"
        from modules.digi.map_layer import DigiStationsLayer, set_keep_minutes
        set_keep_minutes(getattr(self.cfg, "digi_map_keep_min", 15), rebase=False)
        self._dial_log = collections.deque(maxlen=50)     # (since when, dial Hz)
        self._layer = DigiStationsLayer()   # on the decoder's own map (hud/digi_map.py)
        self._main_layer = None             # a twin on the main map: same stations, own item
        m = getattr(core, "map", None)
        if m is not None and hasattr(m, "scene"):
            self._main_layer = DigiStationsLayer()
            m.scene().addItem(self._main_layer)
            if hasattr(m, "add_hover_layer"):
                m.add_hover_layer(self._main_layer)      # mouse over a station: what was received
        for lay in self._layers():
            lay.set_qth(self.cfg.qth_lat, self.cfg.qth_lon)
        self._picked = ""
        self._dts: list[float] = []

        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(10)
        self.title = label("", S.display_font(18), S.TEXT)
        head.addWidget(self.title)
        from .glass import beta_badge
        head.addWidget(beta_badge(), 0, Qt.AlignmentFlag.AlignVCenter)      # all decoders are beta
        self.chip = label("", S.ui_font(12, QFont.Weight.DemiBold), S.GREEN)
        head.addWidget(self.chip)
        head.addStretch(1)
        self.dial = label("", S.mono_font(13, QFont.Weight.DemiBold), S.CYAN_LIGHT)
        head.addWidget(self.dial)
        self.soon = label("", S.ui_font(12, QFont.Weight.DemiBold), S.AMBER)
        self.soon.hide()
        head.addWidget(self.soon)
        self.mode = QComboBox(self)               # backing store of the digital mode (the buttons drive it)
        self.mode.hide()
        for name, sp in SPECS.items():            # modes without a decoder yet: listed, greyed out
            self.mode.addItem(name if sp.ready else f"{name} · {t('digi.soon')}", name)
            if not sp.ready:
                self.mode.model().item(self.mode.count() - 1).setEnabled(False)
        self.mode.setCurrentIndex(self.mode.findData(self.rx.mode))
        self.mode.setToolTip(t("digi.mode_tip"))
        self.mode.currentIndexChanged.connect(lambda i: self._mode_changed(self.mode.itemData(i)))
        head.addWidget(label(t("digi.input"), S.ui_font(12), S.MUTED))
        self.src_chip = label("", S.ui_font(11, QFont.Weight.Bold), S.ACCENT)   # which input: SDR or sound card
        head.addWidget(self.src_chip)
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

        # mode buttons: digital modes | picture modes
        from modules.imaging.live import KINDS
        mrow = QHBoxLayout()
        mrow.setSpacing(6)
        self._mode_btns: dict[str, QPushButton] = {}

        def group(caption, names):
            mrow.addWidget(label(caption, S.ui_font(10, QFont.Weight.DemiBold), S.MUTED))
            for name in names:
                b = pill(name)
                b.setFixedHeight(32)
                b.setToolTip(t(f"img.tip.{name}") if name in KINDS else t("img.tip.digital", mode=name))
                b.clicked.connect(lambda _c=False, n=name: self._mode_btn(n))
                mrow.addWidget(b)
                self._mode_btns[name] = b
        group(t("img.digital"), [n for n, sp in SPECS.items() if sp.ready])
        mrow.addSpacing(10)
        group(t("img.pictures"), list(KINDS))
        mrow.addStretch(1)
        v.addLayout(mrow)
        self._pic = ""                    # "" = digital modes, else SSTV / WEFAX
        self._imager = None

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
        self._digi_tiles = [w]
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
        self.sync_btn = QPushButton(t("digi.clock_sync"))      # clock off: let the system set it right
        self.sync_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sync_btn.setToolTip(t("digi.clock_sync_tip"))
        self.sync_btn.setStyleSheet(f"QPushButton {{ color: {S.ACCENT}; background: transparent; border: 1px solid"
                                    " rgba(255,154,31,0.5); border-radius: 6px; padding: 2px 8px; font-size: 11px; }"
                                    f"QPushButton:hover {{ background: {S.ACCENT}; color: {S.ACCENT_INK}; }}")
        self.sync_btn.clicked.connect(self._sync_clock)
        self.sync_btn.hide()
        tv.addWidget(self.sync_btn)
        tiles.addWidget(w, 3)
        self._digi_tiles.append(w)
        w, tv = _tile()
        tv.addWidget(label(t("digi.last"), S.ui_font(11), S.MUTED))
        self.last_lbl = label("—", S.mono_font(12, QFont.Weight.DemiBold))
        tv.addWidget(self.last_lbl)
        tiles.addWidget(w, 6)
        self._digi_tiles.append(w)
        # the decoder's own map: open / close (cyan, as big as a tile)
        self.view_btn = QPushButton(t("digi.to_map"))
        self.view_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.view_btn.setFont(S.ui_font(13, QFont.Weight.DemiBold))
        self.view_btn.setFixedWidth(112)
        self.view_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.view_btn.setStyleSheet(
            f"QPushButton {{ color: {S.CYAN}; background: rgba(63,208,255,0.1);"
            " border: 1px solid rgba(63,208,255,0.55); border-radius: 12px; padding: 0 10px; }"
            "QPushButton:hover { background: rgba(63,208,255,0.2); }")
        self.view_btn.setToolTip(t("digi.to_map_tip"))
        self.view_btn.clicked.connect(self.map_toggle.emit)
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

        self.digi_box = QWidget()          # list, filters and footer of the digital modes
        dv = QVBoxLayout(self.digi_box)
        dv.setContentsMargins(0, 0, 0, 0)
        dv.setSpacing(10)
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
        dv.addLayout(flt)

        self.model = _Model(self)
        self.table = QTableView()
        setup_table(self.table, self.model,
                    {"utc": 74, "db": 50, "dt": 50, "hz": 60, "band": 70, "mode": 74, "msg": 230, "country": 130, "km": 70},
                    _Model.COLS, "msg", self.cfg, "digi")
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.clicked.connect(self._row_clicked)
        dv.addWidget(self.table, 1)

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
        self._hidden_bands: set[str] = set(getattr(self.cfg, "digi_hidden_bands", None) or ())   # kept between runs
        for lay in self._layers():
            lay.set_hidden_bands(self._hidden_bands)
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
        dv.addLayout(foot)
        v.addWidget(self.digi_box, 1)
        self.pic = ImagePane()             # SSTV / WEFAX
        self.pic.hide()
        self.pic.save_clicked.connect(self._save_pic)
        self.pic.restart_clicked.connect(self._restart_pic)
        self.pic.start_clicked.connect(self._force_pic)
        self.pic.stop_clicked.connect(self._stop_force_pic)
        self.pic.open_clicked.connect(self._open_recording)
        self.pic.folder_clicked.connect(self._open_pic_folder)
        self.pic.lpm_changed.connect(self._lpm_chosen)
        v.addWidget(self.pic, 1)
        self._file_done.connect(self._on_file_done)

        self.rx.decoded.connect(self._on_decoded)
        self.rx.level.connect(self._on_level)
        self.rx.level.connect(self.pic.set_level)
        self.rx.spectrum.connect(self.fall.add_line)
        self.rx.state.connect(self._on_state)
        if cat is not None and hasattr(cat, "freq_changed"):
            cat.freq_changed.connect(lambda _hz: self._show_dial())
        if cat is not None and hasattr(cat, "state_changed"):
            cat.state_changed.connect(lambda _st: self._sync_fall())
        if cat is not None and hasattr(cat, "meters_changed"):          # radio's filter, notch, contour
            cat.meters_changed.connect(self._rig_filter)
        from . import listen_source as LS
        from .qtutil import on
        on(self, LS.BUS.active, self._source_changed)    # tuned through CAT or SDR: the input follows
        on(self, LS.BUS.engine, self._source_changed)    # SDR receiver started or stopped
        self._clock = QTimer(self)
        self._clock.setInterval(250)
        self._clock.timeout.connect(self._tick)
        self._prune = QTimer(self)
        self._prune.setInterval(10_000)          # also redraws the fading (a keep time can be 5 minutes)
        self._prune.timeout.connect(lambda: [lay.prune() for lay in self._layers()])
        self._update_title()
        self._on_state("off")
        self._set_pic(getattr(self.cfg, "digi_pic_mode", "") or "", save=False)
        self.hide()

    # ── open / close ──
    def _rig_filter(self, m: dict):
        """CAT readout: the radio's receive filter in the waterfall — only while the decoder hears the radio
        (from the SDR the radio's filter means nothing)."""
        rig = (m or {}).get("filter")
        st = getattr(self.cat, "state", "off") if self.cat is not None else "off"
        self.fall.set_rig(rig if rig and st == "online" and not self.rx.from_sdr else None)

    def _sync_fall(self):
        """No radio, no waterfall: grey notice when CAT is off or the radio does not answer."""
        st = getattr(self.cat, "state", "off") if self.cat is not None else "off"
        if self.rx.from_sdr or st != "online":
            self.fall.set_rig(None)
        if st == "online" or self.rx.from_sdr:        # listening to the SDR: no radio needed
            self.fall.set_notice("")
        elif st == "off" or not getattr(self.cfg, "cat_enabled", False):
            self.fall.set_notice(t("digi.fall_cat_off"))
        else:
            self.fall.set_notice(t("digi.fall_offline"))

    def open(self):
        self._fill_inputs()
        self._show_dial()
        self._sync_fall()
        for lay in self._layers():
            lay.set_qth(self.cfg.qth_lat, self.cfg.qth_lon)
        self._start_input()
        self._clock.start()
        self._prune.start()
        self._tick()
        self.show()

    def hide_window(self):
        self._stop_imager()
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
            self._start_input()

    def _start_input(self):
        """The input follows how was last tuned (TRX | SDR switch in the lists): the SDR's audio
        while its receiver runs, else the sound card (line-in)."""
        from . import listen_source as LS
        eng = LS.engine()
        if LS.active() == LS.SDR and eng is not None:
            self.rx.start_sdr(eng)
        else:
            self.rx.start(self.cfg.digi_audio_device)
        self._start_imager()
        self._show_src()
        self._sync_fall()
        self._show_dial()

    def _source_changed(self, *_a):
        from . import listen_source as LS
        want_sdr = LS.active() == LS.SDR and LS.engine() is not None
        if not self.isHidden() and want_sdr != self.rx.from_sdr:
            self.fall.clear()
            self._start_input()

    def _show_src(self):
        sdr = self.rx.from_sdr
        col = S.CYAN if sdr else S.ACCENT
        self.src_chip.setText("SDR" if sdr else t("digi.src_line"))
        self.src_chip.setToolTip(t("digi.src_sdr_tip") if sdr else t("digi.src_line_tip"))
        self.src_chip.setStyleSheet(f"color: {col}; background: transparent; border: 1px solid {col};"
                                    " border-radius: 6px; padding: 1px 6px;")

    def _layers(self) -> list:
        """The stations layer of the decoder map and its twin on the main map."""
        return [lay for lay in (self._layer, self._main_layer) if lay is not None]

    def set_map_open(self, is_open: bool):
        """The decoder map opened or closed: the button offers the other one."""
        self.view_btn.setText(t("digi.map_close") if is_open else t("digi.to_map"))
        self.view_btn.setToolTip(t("digi.map_close_tip") if is_open else t("digi.to_map_tip"))

    def pick_call(self, call: str):
        """Station clicked on the decoder map: picked as if clicked in the list."""
        self._picked = call or ""
        for lay in self._layers():
            lay.set_selected(self._picked)
        self.station_picked.emit(self._picked)

    def set_station(self, hz: int, mode: str):
        """Frequency and mode picked in Listen › Digital modes: the decoder follows."""
        self._sel_hz = int(hz or 0)
        from modules.imaging.live import KINDS
        if mode in KINDS:                       # a picture-mode frequency: that decoder
            self.soon.hide()
            if self._pic != mode:
                self._set_pic(mode)
            self._show_dial()
            return
        sp = mode_spec(mode)
        if sp is not None and sp.ready:
            self.soon.hide()
            if self._pic:
                self._set_pic("")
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
        self._sync_mode_btns()
        self._tick()

    # ── picture modes (SSTV / WEFAX) ──
    def _mode_btn(self, name: str):
        from modules.imaging.live import KINDS
        if name in KINDS:
            self._set_pic(name)
            return
        if self._pic:
            self._set_pic("")
        i = self.mode.findData(name)
        if i >= 0 and i != self.mode.currentIndex():
            self.mode.setCurrentIndex(i)
        self._sync_mode_btns()

    def _sync_mode_btns(self):
        cur = self._pic or self.rx.mode
        for n, b in self._mode_btns.items():
            b.setChecked(n == cur)

    def _set_pic(self, kind: str, save: bool = True):
        """Switch between the digital modes ("") and a picture mode."""
        self._stop_imager()
        self._pic = kind
        if save:
            self.cfg.digi_pic_mode = kind
            save_config(self.cfg)
        self.rx.decode_enabled = not kind
        self.digi_box.setVisible(not kind)
        for w in self._digi_tiles:
            w.setVisible(not kind)
        self.view_btn.setVisible(not kind)
        self.pic.setVisible(bool(kind))
        self._pic_guides()
        if kind:
            self.pic.set_kind(kind, getattr(self.cfg, "digi_wefax_lpm", 0))
            if self.rx.is_running():
                self._start_imager()
        self._update_title()
        self._sync_mode_btns()

    def _start_imager(self):
        self._stop_imager()
        if not self._pic or not self.rx.rate:
            return
        from modules.imaging.live import LiveImager
        lpm = getattr(self.cfg, "digi_wefax_lpm", 0) or None
        self._imager = LiveImager(self._pic, self.rx.rate, lpm, self)
        self._imager.update.connect(self.pic.show_snapshot)
        self._imager.update.connect(self._pic_status)
        self._imager.done.connect(self._pic_done)
        self.rx.taps[:] = [self._imager.feed]
        self._imager.start()

    def _stop_imager(self):
        self.rx.taps.clear()
        if self._imager is not None:
            self._imager.stop()
            self._imager = None

    @staticmethod
    def pic_dir() -> str:
        import os
        from modules._appdir import APP_DIR
        d = os.path.join(APP_DIR, "images")
        os.makedirs(d, exist_ok=True)
        return d

    def _write_pic(self, kind: str, res, started: float = 0.0) -> str:
        import os
        from modules.imaging.files import write_png
        from modules.imaging.live import image_of
        img = image_of(kind, res)
        if kind == self.pic.kind:
            img = self.pic.shifted(img)                # the line start the user clicked (WEFAX)
        if img is None:
            return ""
        when = _dt.datetime.fromtimestamp(started or time.time(), _dt.timezone.utc).strftime("%Y%m%d_%H%M%S")
        extra = ""
        if kind == "SSTV":
            extra = "_" + res.mode.name.replace(" ", "")
        elif kind == "WEFAX":
            extra = f"_{res.lpm}lpm"
        name = f"{kind.lower()}_{when}{extra}.png"
        write_png(os.path.join(self.pic_dir(), name), img)
        return name

    def _pic_done(self, snap):
        try:
            name = self._write_pic(snap.kind, snap.result, snap.started)
        except OSError:
            name = ""
        self.pic.show_done(snap, name)

    def _save_pic(self):
        res = self.pic.current_result()
        if res is None:
            return
        try:
            name = self._write_pic(self.pic.kind, res)
        except OSError:
            return
        self.pic.saved.setText(t("img.saved", name=name))

    def set_keep_minutes(self, minutes: int):
        """Decoder map › Keep: how long stations stay (0 = for good). Counts from now: nothing goes
        because of the change itself."""
        from modules.digi.map_layer import set_keep_minutes
        self.cfg.digi_map_keep_min = int(minutes)
        save_config(self.cfg)
        set_keep_minutes(minutes, rebase=True)
        for lay in self._layers():
            lay.update()

    def _pic_guides(self, status: dict | None = None):
        """Waterfall: the band a picture signal belongs in (black 1500 … white 2300 Hz, SSTV sync
        1200 Hz) and, for WEFAX, where black and white actually are."""
        kind = self._pic
        if not kind:
            self.fall.set_guides()
            return
        guides = [(1500.0, t("img.fall.black")), (2300.0, t("img.fall.white"))]
        if kind == "SSTV":
            guides.insert(0, (1200.0, t("img.fall.sync")))
        found = ()
        st = status or {}
        if kind == "WEFAX" and st.get("fax", 0) >= 0.5:
            found = (st.get("black"), st.get("white"))
        elif kind == "SSTV":
            if st.get("tone") == "header" and st.get("offset") is not None:
                found = (1900.0 + st["offset"],)              # the VIS leader
            elif st.get("sstv", 0) >= 0.5:
                found = (st.get("sync"), st.get("black"), st.get("white"))
        self.fall.set_guides((1200.0 if kind == "SSTV" else 1500.0, 2300.0), guides, found, t("img.fall.found"))

    def _pic_status(self, snap):
        if snap.kind == self._pic:
            self._pic_guides(getattr(snap, "status", None))

    def _force_pic(self):
        """Start: decode from now, without the start tone and phasing lines (WEFAX) or the VIS code (SSTV)."""
        if self._imager is None:
            return
        self._imager.force_start()
        self.pic.clear()
        self.pic._expect_forced = True                  # until the decoder reports it: no flicker back
        self.pic.set_forced(True)
        self.pic._show(None, 0.0)

    def _stop_force_pic(self):
        """Stop (after Start): save the picture so far and listen for a start tone or VIS code again."""
        self.pic.set_forced(False)
        self.pic._expect_forced = False                 # until the decoder has stopped
        if self._imager is not None:
            self._imager.finish()

    def _restart_pic(self):
        if self._imager is not None:
            self._imager.reset()
        self.pic.clear()
        self.pic.set_forced(False)

    def _lpm_chosen(self, lpm: int):
        self.cfg.digi_wefax_lpm = int(lpm or 0)
        save_config(self.cfg)
        if self._imager is not None:
            self._imager.set_lpm(lpm or None)
        self.pic.clear()

    def _open_pic_folder(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.pic_dir()))

    def _open_recording(self):
        from PySide6.QtWidgets import QFileDialog
        path, _f = QFileDialog.getOpenFileName(self, t("img.open"), "", "WAV (*.wav)")
        if path:
            self.decode_recording(path)

    def decode_recording(self, path: str, wait: bool = False):
        """Decode a WAV recording in the current picture mode (in a thread)."""
        import os
        import threading
        from modules.imaging.files import read_wav
        from modules.imaging.live import decode_file
        kind, name = self._pic or "SSTV", os.path.basename(path)
        lpm = getattr(self.cfg, "digi_wefax_lpm", 0) or None
        self.pic.show_decoding(name)

        def work():
            try:
                x, rate = read_wav(path)
                res = decode_file(kind, x, rate, lpm)
            except Exception:
                res = None
            self._file_done.emit(res, name)
        th = threading.Thread(target=work, daemon=True, name="imaging-file")
        th.start()
        if wait:
            th.join()

    def _on_file_done(self, res, name: str):
        self.pic.show_file(res, name)

    def _nr_changed(self, level: int):
        self.fall.set_filter(level)
        self.cfg.digi_wf_filter = self.fall.filter
        save_config(self.cfg)

    def _pause_toggled(self, on: bool):
        self.rx.set_paused(on)
        self.pause.setText(t("digi.resume") if on else t("digi.pause"))

    def _update_title(self):
        self.title.setText(t("digi.title", mode=self._pic or self.rx.mode))

    def _dial_hz(self) -> int:
        """Dial frequency: from the SDR (when the decoder listens to it), from the radio (CAT online),
        else the one picked in the list (0 = unknown)."""
        if self.rx.from_sdr:
            from . import listen_source as LS
            eng = LS.engine()
            if eng is not None and eng.vfo:
                return int(eng.vfo)
        hz = getattr(self.cat, "freq", 0) if self.cat is not None else 0
        hz = hz() if callable(hz) else hz
        online = getattr(self.cat, "state", "off") == "online"
        return int(hz) if (online and hz) else int(self._sel_hz or 0)

    def _note_dial(self):
        """Remember when the dial changed: a slot is decoded seconds after it was received."""
        hz = self._dial_hz()
        if not self._dial_log or self._dial_log[-1][1] != hz:
            self._dial_log.append((time.time(), hz))

    def _dial_at(self, ts: float) -> int:
        """The dial frequency at that moment (before the first note: the current one)."""
        self._note_dial()
        for t0, hz in reversed(self._dial_log):
            if t0 <= ts:
                return hz
        return self._dial_hz()

    def _show_dial(self):
        self._note_dial()
        online = getattr(self.cat, "state", "off") == "online"
        hz = self._dial_hz()
        self.dial.setToolTip(t("digi.dial_sdr") if self.rx.from_sdr else
                             t("digi.dial_cat") if online else (t("digi.dial_list") if hz else ""))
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
        self._note_dial()
        if self.rx.from_sdr:
            self._show_dial()                           # the SDR may be retuned in its own window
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
        for lay in self._layers():
            lay.clear()
            lay.set_hidden_bands(())
        self._hidden_bands.clear()
        self._save_hidden_bands()
        self._refresh_bands()

    def _band_toggled(self, band: str, on: bool):
        (self._hidden_bands.discard if on else self._hidden_bands.add)(band)
        for lay in self._layers():
            lay.set_hidden_bands(self._hidden_bands)
        self._save_hidden_bands()
        self.bands_changed.emit()

    def _save_hidden_bands(self):
        want = sorted(self._hidden_bands)
        if want != sorted(getattr(self.cfg, "digi_hidden_bands", None) or []):
            self.cfg.digi_hidden_bands = want
            save_config(self.cfg)

    def set_band_shown(self, band: str, on: bool):
        """A legend chip on the decoder map was clicked: same band here."""
        btn = self._band_btns.get(band)
        if btn is not None and btn.isChecked() != on:
            btn.setChecked(on)                    # → _band_toggled
        elif btn is None:
            self._band_toggled(band, on)

    def _set_filter(self, key: str):
        self._filter = key
        self._refilter()

    # ── decodes ──
    def _on_decoded(self, res):
        mycall = (self.cfg.callsign or "").upper()
        utc = _dt.datetime.fromtimestamp(res.slot_start, _dt.timezone.utc).strftime("%H%M%S")
        new, countries, marks = [], set(), []
        from modules.digi.map_layer import band_of
        dial = self._dial_at(res.slot_start + SPECS[res.mode].period / 2)   # not what the radio is on now
        for d in sorted(res.decodes, key=lambda d: -d.snr):
            h = ST.who(d.text, mycall)
            country, km, pos = "", "", None
            if h.call:
                pos = ST.locate(h.call, h.grid)
            if pos is not None:
                lat, lon, country = pos
                dist, brg = ST.distance_bearing(self.cfg.qth_lat, self.cfg.qth_lon, lat, lon)
                km = f"{dist:,.0f}".replace(",", " ")
                for lay in self._layers():
                    lay.add(h.call, lat, lon, h.kind, res.slot_start,
                                    {"country": country, "grid": h.grid, "km": km, "bearing": brg,
                                     "snr": d.snr, "freq": d.freq, "msg": d.text, "mode": res.mode,
                                     "dial_hz": dial})
            if country:
                countries.add(country)
            new.append({"utc": utc, "db": f"{d.snr:+d}", "snr": d.snr, "dt": f"{d.dt:.1f}",
                        "hz": str(int(d.freq)), "msg": t("digi.js8_jsc") if d.text == "[JSC]" else d.text, "country": country, "km": km,
                        "band": band_of(dial + d.freq) if dial else "",
                        "mode": res.mode,                         # the mode it was received in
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
        self.sync_btn.setVisible(abs(med) > 0.5)

    def _sync_clock(self):
        """Clock button: the system synchronises with its time server (asks permission first)."""
        from modules import clock_sync
        ok = clock_sync.sync()
        self._dts.clear()                                 # measure again from the next decodes
        self.sync_btn.hide()
        self.clock_lbl.setText(t("digi.clock_synced") if ok else t("digi.clock_sync_fail"))
        self.clock_lbl.setStyleSheet(f"color: {S.MUTED if ok else S.RED}; background: transparent;")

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
        for lay in self._layers():
            lay.set_selected(self._picked)
        self.station_picked.emit(self._picked)
