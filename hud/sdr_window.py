"""
HAMIOS 6 — SDR window (beta): your own receiver, without external programs.

Opens from Listen (button "SDR") and floats above every view, like the decoder: a movable,
resizable glass panel. Layout "Panorama" (mock-up A):

  head       title · BETA · state · receiver · Search · Start/Stop
  centre     overview strip, spectrum and waterfall (click = tune, wheel = step, right-drag = move)
             contrast · brightness · zoom · FFT · speed            |  My frequencies (search, save, tune)
  cards      Tune (frequency, step, bandwidth, modes) · Receiver (rate, the device's own gain
             controls) · Audio (S-meter, volume, squelch, noise blanker, sound output)

Receivers: SDRplay RSP (API 3), HackRF One, RTL-SDR, and a built-in test signal. The libraries
come from HAMIOS' own SDR folder or from where they are installed (modules/sdr/libs.py).
"""

from __future__ import annotations

import collections
import math
import threading
import time

import numpy as np
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QLineEdit, QMenu, QPushButton, QSizePolicy, QSlider, QSpinBox, QTableView,
                               QVBoxLayout, QWidget)

from modules.config import save_config
from modules.sdr import dsp, freqs as SF
from modules.sdr.devices import POWER_CONTROLS
from modules.sdr.engine import SdrEngine

from . import style as S
from .glass import GlassPanel, beta_badge, caps_label, label
from .listen_common import FIELD_QSS, MODE_COLORS
from .strings import t

STEPS = [10, 100, 500, 1000, 2500, 5000, 9000, 10000, 12500, 25000, 100000]
FFTS = [1024, 2048, 4096, 8192, 16384]
ZOOMS = [1, 2, 4, 8, 16]
SPEEDS = [10, 15, 25, 40]


def _fmt_hz(hz: float) -> str:
    if hz >= 1e9:
        return f"{hz / 1e9:.3f} GHz"
    if hz >= 1e6:
        return f"{hz / 1e6:.3f} MHz"
    return f"{hz / 1e3:.1f} kHz"


def _fmt_bw(hz: int) -> str:
    return f"{hz / 1000:g} kHz".replace(".", ",") if hz >= 1000 else f"{hz} Hz"


def _fmt_bw_short(hz: int) -> str:
    """Bandwidth column: 2700 → '2,7k', 180000 → '180k', 500 → '500', 0 → '—'."""
    if not hz:
        return "—"
    return f"{hz / 1000:g}k".replace(".", ",") if hz >= 1000 else str(hz)


SORT_KEYS = {"name": lambda e: (e["name"].lower(), e["hz"]), "freq": lambda e: e["hz"],
             "mode": lambda e: (e["mode"], e["hz"]), "bw": lambda e: (e.get("bw") or 0, e["hz"])}


def _lut() -> np.ndarray:
    """Waterfall colours (BGRA): the noise stays dark blue, signals go cyan → green → yellow → red → white."""
    stops = [(0.0, (2, 3, 10)), (0.18, (8, 20, 70)), (0.35, (20, 70, 170)), (0.5, (30, 170, 230)),
             (0.62, (60, 220, 140)), (0.75, (240, 230, 60)), (0.88, (255, 120, 30)), (1.0, (255, 255, 255))]
    lut = np.zeros((256, 4), np.uint8)
    for i in range(256):
        x = i / 255
        for (x0, c0), (x1, c1) in zip(stops, stops[1:]):
            if x0 <= x <= x1:
                f = (x - x0) / (x1 - x0)
                rgb = [int(a + (b - a) * f) for a, b in zip(c0, c1)]
                break
        lut[i] = [rgb[2], rgb[1], rgb[0], 255]
    return lut


# ── panorama: overview strip, spectrum, waterfall ─────────────────────────
class Panorama(QWidget):
    tune = Signal(int)            # VFO to this frequency (Hz)
    step = Signal(int)            # wheel: ±1 step
    move_center = Signal(int)     # right-drag: new centre frequency
    marker_clicked = Signal(object)   # a saved frequency's flag was clicked: its entry

    OVERVIEW = 18
    AXIS = 18

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(260)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.center = 7_100_000
        self.rate = 2_000_000
        self.vfo = 7_130_000
        self.mode = "LSB"
        self.bw = 2700
        self.zoom = 1
        self.contrast = 60
        self.floor = -115
        self.spec_frac = 0.30
        self._lut = _lut()
        self._disp_c = None
        self._hist: np.ndarray | None = None     # waterfall rows in dB (H × W)
        self._img: QImage | None = None
        self._buf: np.ndarray | None = None
        self._spec: np.ndarray | None = None     # last line, display width
        self._full: np.ndarray | None = None     # last line, full span (overview)
        self._ov_hist: np.ndarray | None = None
        self._drag_x = None
        self._drag_c = 0
        self._hover_x = None
        self.notice = ""
        self.markers: list[tuple[int, str, str, object]] = []   # saved frequencies: (Hz, name, colour, entry)
        self._flags: list[tuple[QRectF, object]] = []           # where their flags were drawn (for clicks)

    # ── geometry ──
    def _rects(self):
        w, h = self.width(), self.height()
        top = self.OVERVIEW + 4
        avail = h - top - self.AXIS
        sh = int(avail * self.spec_frac)
        return (QRectF(0, 0, w, self.OVERVIEW), QRectF(0, top, w, sh), QRectF(0, top + sh, w, avail - sh),
                QRectF(0, h - self.AXIS, w, self.AXIS))

    def span(self) -> float:
        return self.rate / self.zoom

    def disp_center(self) -> float:
        """Display centre: the band centre at zoom 1; when zoomed it follows the VFO, inside the band."""
        sp = self.span()
        lo, hi = self.center - self.rate / 2 + sp / 2, self.center + self.rate / 2 - sp / 2
        if self.zoom == 1:
            return self.center
        c = self._disp_c if self._disp_c is not None else self.vfo
        if abs(self.vfo - c) > sp * 0.4:              # VFO near the edge: re-centre on it
            c = self.vfo
        return min(max(c, lo), hi)

    def x_of(self, hz: float) -> float:
        return (hz - (self.disp_center() - self.span() / 2)) / self.span() * self.width()

    def hz_of(self, x: float) -> float:
        return self.disp_center() - self.span() / 2 + x / max(1, self.width()) * self.span()

    # ── settings ──
    def set_view(self, center=None, rate=None, vfo=None, mode=None, bw=None, zoom=None):
        reset = False
        if center is not None and center != self.center:
            self.center, reset = center, True
        if rate is not None and rate != self.rate:
            self.rate, reset = rate, True
        if zoom is not None and zoom != self.zoom:
            self.zoom, reset = zoom, True
        if vfo is not None:
            self.vfo = vfo
        if mode is not None:
            self.mode = mode
        if bw is not None:
            self.bw = bw
        dc = self.disp_center()
        if self._disp_c is None or abs(dc - self._disp_c) > 1:
            if self.zoom > 1 and self._disp_c is not None:
                reset = True
            self._disp_c = dc
        if reset:
            self.clear()
        self.update()

    def set_levels(self, contrast: int, floor: int):
        self.contrast, self.floor = contrast, floor
        self._recolour()
        self.update()

    def clear(self):
        self._hist = None
        self._img = None
        self._spec = None
        self._ov_hist = None
        self.update()

    # ── data ──
    def _to_width(self, line: np.ndarray, lo_hz: float, hi_hz: float, w: int) -> np.ndarray:
        n = len(line)
        f0 = self.center - self.rate / 2
        a = (lo_hz - f0) / self.rate * n
        b = (hi_hz - f0) / self.rate * n
        edges = np.linspace(a, b, w + 1)
        if (b - a) / w >= 2:                          # more bins than pixels: strongest bin per pixel
            idx = np.clip(edges.astype(int), 0, n - 1)
            idx[-1] = max(idx[-1], idx[-2] + 1) if w > 1 else idx[-1]
            out = np.maximum.reduceat(line, np.minimum(idx[:-1], n - 1))
            return out[:w].astype(np.float32)
        mid = (edges[:-1] + edges[1:]) / 2
        return np.interp(mid, np.arange(n), line).astype(np.float32)

    def add_lines(self, lines: list[np.ndarray]):
        if not lines:
            return
        w = max(1, self.width())
        _ov, sp, wf, _ax = self._rects()
        h = max(1, int(wf.height()))
        if self._hist is None or self._hist.shape != (h, w):
            self._hist = np.full((h, w), -200.0, np.float32)
            self._img = None
        dc, sp = self.disp_center(), self.span()
        for line in lines[-h:]:
            row = self._to_width(line, dc - sp / 2, dc + sp / 2, w)
            self._hist = np.roll(self._hist, 1, axis=0)
            self._hist[0] = row
            self._spec = row
            self._full = self._to_width(line, self.center - self.rate / 2, self.center + self.rate / 2, w)
            if self._ov_hist is None or self._ov_hist.shape[1] != w:
                self._ov_hist = np.full((self.OVERVIEW, w), -200.0, np.float32)
            self._ov_hist = np.roll(self._ov_hist, 1, axis=0)
            self._ov_hist[0] = self._full
        self._recolour()
        self.update()

    def _colour(self, db: np.ndarray) -> np.ndarray:
        v = np.clip((db - self.floor) / max(1, self.contrast) * 255, 0, 255).astype(np.uint8)
        return self._lut[v]

    def _recolour(self):
        if self._hist is None:
            return
        h, w = self._hist.shape
        self._buf = np.ascontiguousarray(self._colour(self._hist))
        self._img = QImage(self._buf.data, w, h, w * 4, QImage.Format.Format_RGB32)
        if self._ov_hist is not None:
            self._ov_buf = np.ascontiguousarray(self._colour(self._ov_hist))
            oh, ow = self._ov_hist.shape
            self._ov_img = QImage(self._ov_buf.data, ow, oh, ow * 4, QImage.Format.Format_RGB32)

    # ── painting ──
    def paintEvent(self, _ev):
        p = QPainter(self)
        ov, sp, wf, ax = self._rects()
        w = self.width()
        p.fillRect(self.rect(), QColor(5, 10, 20))
        # overview strip with the zoom window
        if getattr(self, "_ov_img", None) is not None and self._ov_hist is not None:
            p.drawImage(ov, self._ov_img)
        else:
            p.fillRect(ov, QColor(10, 18, 30))
        if self.zoom > 1:
            dc, s = self.disp_center(), self.span()
            x0 = (dc - s / 2 - (self.center - self.rate / 2)) / self.rate * w
            r = QRectF(x0, 0, s / self.rate * w, ov.height())
            p.fillRect(r, QColor(255, 154, 31, 40))
            p.setPen(QPen(QColor(S.ACCENT), 1))
            p.drawRect(r.adjusted(0, 0, -1, -1))
        # waterfall; behind the spectrum its newest lines show through, dimmed and mirrored upwards, so the
        # picture runs on without a seam under the curve
        if self._img is not None:
            p.drawImage(wf, self._img)
            n = min(int(sp.height()), self._img.height())
            if n > 0:
                p.drawImage(QRectF(0, sp.bottom() - n, w, n), self._img.copy(0, 0, self._img.width(), n).mirrored(False, True))
            p.fillRect(sp, QColor(7, 16, 30, 175))
        else:
            p.fillRect(sp, QColor(7, 16, 30))
            if self.notice:
                p.setPen(QColor(S.MUTED))
                p.setFont(S.ui_font(13))
                p.drawText(wf, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.notice)
        # spectrum
        p.setPen(QPen(QColor(255, 255, 255, 16), 1))
        for i in range(1, 4):
            y = sp.top() + sp.height() * i / 4
            p.drawLine(QPointF(0, y), QPointF(w, y))
        p.setFont(S.mono_font(10))
        top_db = self.floor + self.contrast
        for i in range(0, 4):
            y = sp.top() + sp.height() * i / 4
            p.setPen(QColor(255, 255, 255, 70))
            p.drawText(QPointF(4, y + 12), f"{top_db - self.contrast * i / 4:.0f}")
        if self._spec is not None and len(self._spec) == w:
            ys = sp.bottom() - np.clip((self._spec - self.floor) / max(1, self.contrast), 0, 1) * (sp.height() - 2)
            pts = [QPointF(x, float(y)) for x, y in zip(range(w), ys)]
            from PySide6.QtGui import QPolygonF
            area = QPolygonF([QPointF(0, sp.bottom())] + pts + [QPointF(w - 1, sp.bottom())])
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(63, 208, 255, 34))              # light fill under the curve
            p.drawPolygon(area)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(S.CYAN), 1.2))
            p.drawPolyline(pts)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.drawLine(QPointF(0, sp.bottom()), QPointF(w, sp.bottom()))
        self._paint_markers(p, sp, wf)
        # passband and VFO
        lo, hi = self._passband()
        xa, xb = self.x_of(lo), self.x_of(hi)
        band = QRectF(min(xa, xb), sp.top(), max(2.0, abs(xb - xa)), wf.bottom() - sp.top())
        p.fillRect(band, QColor(255, 154, 31, 38))
        xv = self.x_of(self.vfo)
        p.setPen(QPen(QColor(S.ACCENT), 2))
        p.drawLine(QPointF(xv, sp.top()), QPointF(xv, wf.bottom()))
        tag = f"{self.vfo / 1000:,.1f}".replace(",", " ").replace(".", ",").replace(" ", ".") + f" {self.mode}"
        p.setFont(S.mono_font(11, QFont.Weight.DemiBold))
        tw = p.fontMetrics().horizontalAdvance(tag) + 12
        tx = xv + 8 if xv + 8 + tw < w else xv - 8 - tw
        p.fillRect(QRectF(tx, sp.top() + 6, tw, 18), QColor(4, 6, 10, 200))
        p.setPen(QColor(S.ACCENT))
        p.drawText(QRectF(tx, sp.top() + 6, tw, 18), Qt.AlignmentFlag.AlignCenter, tag)
        # hover frequency
        if self._hover_x is not None and self._drag_x is None:
            p.setPen(QPen(QColor(255, 255, 255, 60), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(self._hover_x, sp.top()), QPointF(self._hover_x, wf.bottom()))
        # frequency axis
        p.fillRect(ax, QColor(4, 6, 10))
        self._ticks(p, ax)
        p.end()

    def _paint_markers(self, p: QPainter, sp: QRectF, wf: QRectF):
        """Saved frequencies in view: a thin line down the waterfall and a flag with the name at the top of it
        (flags that would overlap go a row lower). Click a flag to tune there."""
        self._flags = []
        if not self.markers:
            return
        lo = self.disp_center() - self.span() / 2
        hi = lo + self.span()
        p.setFont(S.ui_font(10, QFont.Weight.DemiBold))
        fm = p.fontMetrics()
        rows: list[float] = []                        # right edge of the last flag per row
        for hz, name, col, entry in sorted(self.markers, key=lambda m: m[0]):
            if not lo <= hz <= hi:
                continue
            x = self.x_of(hz)
            c = QColor(col)
            line = QColor(c)
            line.setAlpha(110)
            p.setPen(QPen(line, 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(x, wf.top()), QPointF(x, wf.bottom()))
            text = name or _fmt_hz(hz)
            tw = fm.horizontalAdvance(text) + 10
            row = next((i for i, right in enumerate(rows) if right < x - 2), None)
            if row is None:
                if len(rows) >= 3:
                    continue                          # crowded: the line stays, the name is left out
                rows.append(0.0)
                row = len(rows) - 1
            rows[row] = x + tw
            r = QRectF(x, wf.top() + 3 + row * 17, tw, 15)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(4, 6, 10, 190))
            p.drawRoundedRect(r, 3, 3)
            p.setBrush(c)
            p.drawRect(QRectF(x, r.top(), 2, r.height()))
            p.setPen(c)
            p.drawText(r.adjusted(5, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
            p.setBrush(Qt.BrushStyle.NoBrush)
            self._flags.append((r, entry))

    def flag_at(self, pos) -> object:
        return next((e for r, e in self._flags if r.contains(pos)), None)

    def _passband(self) -> tuple[float, float]:
        v, bw = self.vfo, self.bw
        if self.mode == "USB":
            return v + dsp.SSB_LOW, v + max(dsp.SSB_LOW + 300, bw)
        if self.mode == "LSB":
            return v - max(dsp.SSB_LOW + 300, bw), v - dsp.SSB_LOW
        return v - bw / 2, v + bw / 2

    def _ticks(self, p: QPainter, ax: QRectF):
        s = self.span()
        raw = s / 8
        mag = 10 ** math.floor(math.log10(max(raw, 1)))
        step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
        lo = self.disp_center() - s / 2
        f = math.ceil(lo / step) * step
        p.setFont(S.mono_font(10))
        while f < lo + s:
            x = self.x_of(f)
            p.setPen(QColor(255, 255, 255, 40))
            p.drawLine(QPointF(x, ax.top()), QPointF(x, ax.top() + 4))
            p.setPen(QColor(S.MUTED))
            txt = f"{f / 1e6:.3f}" if step >= 1000 else f"{f / 1e6:.4f}"
            p.drawText(QRectF(x - 40, ax.top() + 2, 80, ax.height() - 2), Qt.AlignmentFlag.AlignCenter, txt)
            f += step

    # ── mouse ──
    def mousePressEvent(self, ev):
        x = ev.position().x()
        if ev.position().y() < self.OVERVIEW and self.zoom > 1:      # click in the overview: jump there
            hz = self.center - self.rate / 2 + x / max(1, self.width()) * self.rate
            self.tune.emit(int(hz))
            return
        if ev.button() == Qt.MouseButton.LeftButton:
            hit = self.flag_at(ev.position())
            if hit is not None:                               # a saved frequency's flag: tune to it (mode, bw too)
                self.marker_clicked.emit(hit)
                self._drag_x = None
                return
            self.tune.emit(int(self.hz_of(x)))
            self._drag_x = None
        elif ev.button() == Qt.MouseButton.RightButton:
            self._drag_x = x
            self._drag_c = self.center
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, ev):
        x = ev.position().x()
        self._hover_x = x
        if ev.buttons() & Qt.MouseButton.LeftButton and self._drag_x is None and self.flag_at(ev.position()) is None:
            self.tune.emit(int(self.hz_of(x)))
        elif self._drag_x is not None:
            dhz = (self._drag_x - x) / max(1, self.width()) * self.span()
            self.move_center.emit(int(self._drag_c + dhz))
        hit = self.flag_at(ev.position())
        self.setToolTip(f"{hit.get('name') or ''} · {_fmt_hz(hit['hz'])} · {hit['mode']}" if isinstance(hit, dict)
                        else _fmt_hz(self.hz_of(x)))
        self.update()

    def mouseReleaseEvent(self, ev):
        if self._drag_x is not None:
            self._drag_x = None
            self.setCursor(Qt.CursorShape.CrossCursor)

    def leaveEvent(self, ev):
        self._hover_x = None
        self.update()
        super().leaveEvent(ev)

    def wheelEvent(self, ev):
        d = ev.angleDelta().y()
        if d:
            self.step.emit(1 if d > 0 else -1)

    def resizeEvent(self, ev):
        self._hist = None
        self._img = None
        self._ov_hist = None
        super().resizeEvent(ev)


# ── big frequency display: wheel on a digit, or type ──────────────────────
MENU_QSS = (f"QMenu {{ background: rgba(12,16,22,0.97); color: {S.TEXT};"
            f" border: 1px solid rgba(255,255,255,0.12); border-radius: 10px; padding: 6px; }}"
            f"QMenu::item {{ padding: 8px 22px 8px 14px; border-radius: 6px; }}"
            f"QMenu::item:selected {{ background: rgba(255,154,31,0.18); color: {S.ACCENT}; }}"
            f"QMenu::item:disabled {{ color: {S.MUTED}; }}"
            f"QMenu::separator {{ height: 1px; background: rgba(255,255,255,0.1); margin: 4px 8px; }}")


def _menu(parent) -> QMenu:
    """A menu in the app's dark style (a bare QMenu is a white Windows menu with the app's light text)."""
    m = QMenu(parent)
    m.setStyleSheet(MENU_QSS)
    m.setFont(S.ui_font(13))
    return m


class FreqDisplay(QWidget):
    changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.hz = 7_130_000
        self.setFixedHeight(54)
        self.setMinimumWidth(300)
        self.setCursor(Qt.CursorShape.IBeamCursor)
        self.setToolTip(t("sdr.freq_tip"))
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.edit = QLineEdit(self)
        self.edit.hide()
        self.edit.setFont(S.mono_font(28, QFont.Weight.Bold))
        self.edit.setStyleSheet(f"QLineEdit {{ color: {S.TEXT}; background: #0b1118; border: 1px solid {S.ACCENT};"
                                " border-radius: 8px; padding: 0 8px; }")
        self.edit.setPlaceholderText(t("sdr.freq_type"))
        self.edit.returnPressed.connect(self._typed)
        self.edit.editingFinished.connect(self.edit.hide)
        self._boxes: list[tuple[QRectF, int]] = []

    def set_hz(self, hz: int):
        self.hz = int(hz)
        self.update()

    def _text(self) -> str:
        s = f"{self.hz:,}".replace(",", ".")
        return s.rjust(13)

    def paintEvent(self, _ev):
        p = QPainter(self)
        f = S.mono_font(36, QFont.Weight.Bold)
        p.setFont(f)
        fm = p.fontMetrics()
        x = 0.0
        y = (self.height() + fm.ascent() - fm.descent()) / 2
        txt = self._text()
        digits = sum(c.isdigit() for c in txt)
        self._boxes = []
        place = digits - 1
        lead = True
        for c in txt:
            cw = fm.horizontalAdvance(c if c != " " else "0")
            if c.isdigit():
                if c != "0":
                    lead = False
                p.setPen(QColor(S.MUTED if lead and place > 0 else S.TEXT))
                p.drawText(QPointF(x, y), c)
                self._boxes.append((QRectF(x, 0, cw, self.height()), place))
                place -= 1
            elif c == ".":
                p.setPen(QColor(S.MUTED))
                p.drawText(QPointF(x, y), c)
            x += cw
        p.setFont(S.ui_font(14, QFont.Weight.DemiBold))
        p.setPen(QColor(S.MUTED))
        p.drawText(QPointF(x + 8, y), "Hz")
        p.end()

    def _place_at(self, x: float) -> int | None:
        for r, place in self._boxes:
            if r.left() <= x < r.right():
                return place
        return None

    def wheelEvent(self, ev):
        place = self._place_at(ev.position().x())
        d = ev.angleDelta().y()
        if place is None or not d:
            return
        self.changed.emit(max(0, self.hz + (10 ** place) * (1 if d > 0 else -1)))

    def mousePressEvent(self, ev):
        self.edit.setGeometry(0, 4, min(self.width(), 360), self.height() - 8)
        self.edit.setText(f"{self.hz / 1000:g}")
        self.edit.selectAll()
        self.edit.show()
        self.edit.setFocus()

    def keyPressEvent(self, ev):
        if ev.text() and (ev.text().isdigit() or ev.text() in ".,"):
            self.mousePressEvent(ev)
            self.edit.setText(ev.text())
            return
        super().keyPressEvent(ev)

    def _typed(self):
        hz = parse_freq(self.edit.text())
        self.edit.hide()
        if hz:
            self.changed.emit(hz)


def parse_freq(text: str) -> int | None:
    """'7130' / '7130,5' → kHz; '145.8M' or '145,800 MHz' → MHz; '7130000' (≥ 10 000 000 or 'Hz') → Hz."""
    s = text.strip().lower().replace(" ", "")
    mult = 1000.0
    for suf, m in (("ghz", 1e9), ("mhz", 1e6), ("khz", 1e3), ("hz", 1.0), ("g", 1e9), ("m", 1e6), ("k", 1e3)):
        if s.endswith(suf):
            s, mult = s[: -len(suf)], m
            break
    if s.count(".") > 1 or ("," in s and "." in s):    # '7.130,000' (as shown in the list): dots group thousands
        s = s.replace(".", "")
    s = s.replace(",", ".")
    try:
        v = float(s)
    except ValueError:
        return None
    if mult == 1000.0 and v >= 2_000_000:          # a plain number this big is in Hz
        mult = 1.0
    hz = int(round(v * mult))
    return hz if hz > 0 else None


# S-meter on the signal-to-noise ratio: the receivers are not calibrated in dBm, but the noise floor is known.
# S1 … S9 are 6 dB apart (S9 = 51 dB above the noise), then +10 … +60 dB.
S_STEPS = [3 + 6 * i for i in range(9)] + [51 + 10 * i for i in range(1, 7)]


def s_text(snr: float) -> str:
    if snr < S_STEPS[0]:
        return "S0"
    if snr < S_STEPS[8] + 10:
        return f"S{min(9, 1 + int((snr - S_STEPS[0]) // 6))}"
    return f"S9+{int((snr - S_STEPS[8]) // 10) * 10}"


def radio_to_sdr_mode(mode: str, hz: int) -> str:
    """A list's radio mode ('USB', 'AM/USB', 'FM', 'PKTUSB', 'FT8' …) → a mode of the SDR."""
    m = (mode or "").upper()
    if "FM" in m and "WFM" not in m:
        return "WFM" if 64_000_000 <= int(hz) <= 108_000_000 else "FM"
    for k in ("WFM", "SAM", "AM", "LSB", "USB", "CW", "DSB"):     # AM/USB: AM first, as for the radio
        if k in m:
            return k
    if m:                                    # digital modes (FT8, RTTY, SSTV …): upper sideband
        return "USB"
    return ""


class SMeter(QWidget):
    """Signal above the noise as a bar of 15 segments (S1 … S9 green, then +10 … +60 dB red)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(30)
        self.db = -140.0
        self.snr = 0.0

    def set_db(self, db: float, snr: float | None = None):
        self.db = db
        self.snr = snr if snr is not None else 0.0
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        n = 15
        gap = 2
        sw = (w - gap * (n - 1)) / n
        for i in range(n):
            c = QColor(S.GREEN if i < 9 else S.RED)
            c.setAlphaF(1.0 if self.snr >= S_STEPS[i] else 0.14)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(i * (sw + gap), 0, sw, 10), 2, 2)
        p.setFont(S.mono_font(10))
        p.setPen(QColor(S.MUTED))
        labs = ("S1", "S3", "S5", "S7", "S9", "+20", "+40", "+60")
        segs = (0, 2, 4, 6, 8, 10, 12, 14)                 # label under the middle of its segment
        for i, lab in enumerate(labs):
            x = segs[i] * (sw + gap) + sw / 2
            r = QRectF(min(max(0.0, x - 20), w - 40), 12, 40, 16)
            p.drawText(r, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, lab)
        p.end()


# ── my frequencies ─────────────────────────────────────────────────────────
class FreqModel(QAbstractTableModel):
    COLS = ("name", "freq", "mode", "bw")

    def __init__(self):
        super().__init__()
        self.rows: list[dict] = []
        self.current = 0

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
            return t(f"sdr.col.{self.COLS[section]}").upper()
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.ToolTipRole:
            return t("sdr.sort_tip")
        return None

    def flags(self, index):
        f = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if self.COLS[index.column()] == "name":
            f |= Qt.ItemFlag.ItemIsEditable
        return f

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        e = self.rows[index.row()]
        k = self.COLS[index.column()]
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            if k == "name":
                return e["name"]
            if k == "freq":
                return SF.fmt_khz(e["hz"])
            if k == "bw":
                return _fmt_bw_short(e.get("bw") or 0)
            return e["mode"]
        if role == Qt.ItemDataRole.ForegroundRole:
            if k == "mode":
                return QColor(S.ACCENT)
            if k == "bw":
                return QColor(S.MUTED)
            if k == "freq":
                from modules.band_colors import band_of_khz, band_color
                b = band_of_khz(e["hz"] / 1000)
                return QColor(band_color(b) if b else S.CYAN_LIGHT)
            return QColor(S.TEXT if e["hz"] != self.current else S.ACCENT)
        if role == Qt.ItemDataRole.FontRole:
            if k == "freq":
                return S.mono_font(12)
            return S.ui_font(12, QFont.Weight.DemiBold)
        if role == Qt.ItemDataRole.ToolTipRole:
            parts = [e["name"], f"{SF.fmt_khz(e['hz'])} kHz", e["mode"], _fmt_bw(e["bw"]) if e["bw"] else "",
                     t(f"sdr.group.{e['group']}"), e["note"]]
            return " · ".join(x for x in parts if x)
        return None

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if role == Qt.ItemDataRole.EditRole and self.COLS[index.column()] == "name":
            self.rows[index.row()]["name"] = str(value).strip()
            self.dataChanged.emit(index, index)
            return True
        return False


# ── the window ─────────────────────────────────────────────────────────────
def _slider(lo: int, hi: int, val: int, step: int = 1) -> QSlider:
    s = QSlider(Qt.Orientation.Horizontal)
    s.setRange(lo, hi)
    s.setSingleStep(step)
    s.setPageStep(step * 4)
    s.setValue(val)
    s.setStyleSheet(f"QSlider::groove:horizontal {{ height: 4px; background: rgba(255,255,255,0.12); border-radius: 2px; }}"
                    f"QSlider::sub-page:horizontal {{ background: {S.ACCENT}; border-radius: 2px; }}"
                    f"QSlider::handle:horizontal {{ background: {S.ACCENT}; width: 14px; margin: -6px 0; border-radius: 7px; }}")
    return s


def _btn(text: str, primary=False, h=34) -> QPushButton:
    b = QPushButton(text)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFixedHeight(h)
    b.setFont(S.ui_font(13, QFont.Weight.DemiBold))
    if primary:
        b.setStyleSheet(f"QPushButton {{ color: {S.ACCENT_INK}; background: {S.ACCENT}; border: 1px solid {S.ACCENT};"
                        " border-radius: 9px; padding: 0 14px; } QPushButton:disabled { background: rgba(255,154,31,0.3); }")
    else:
        b.setStyleSheet(f"QPushButton {{ color: {S.TEXT}; background: transparent; border: 1px solid rgba(255,255,255,0.18);"
                        f" border-radius: 9px; padding: 0 14px; }} QPushButton:hover {{ border-color: {S.ACCENT}; }}")
    return b


MODE_QSS = (f"QPushButton {{ color: {S.TEXT_2}; background: transparent; border: 1px solid rgba(255,255,255,0.16);"
            " border-radius: 9px; min-width: 46px; padding: 0 8px; }"
            f"QPushButton:checked {{ color: {S.ACCENT_INK}; background: {S.ACCENT}; border-color: {S.ACCENT}; }}"
            f"QPushButton:hover:!checked {{ border-color: {S.ACCENT}; }}")


def _card(title: str) -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("card")
    f.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    f.setStyleSheet("QFrame#card { background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.10);"
                    " border-radius: 12px; }")
    v = QVBoxLayout(f)
    v.setContentsMargins(14, 12, 14, 12)
    v.setSpacing(8)
    cap = caps_label(title)
    v.addWidget(cap)
    f.cap = cap
    return f, v


def _row_label(text: str, value_lbl: QWidget | None = None) -> QHBoxLayout:
    h = QHBoxLayout()
    h.setSpacing(6)
    h.addWidget(label(text, S.ui_font(12), S.TEXT_2))
    h.addStretch(1)
    if value_lbl is not None:
        h.addWidget(value_lbl)
    return h


def _tr(key: str) -> str:
    """A control label: a string key, or plain text."""
    return t(key) if key.startswith("sdr.") else key


class SdrWindow(GlassPanel):
    closed = Signal()

    def __init__(self, core, parent=None):
        super().__init__(parent, fill=S.FLOAT_FILL, stroke=S.FLOAT_STROKE)   # as the decoder: a little lighter
        self.core, self.cfg = core, core.cfg
        self.eng = SdrEngine()
        self.devices = []
        self.problems: dict = {}
        self._sink = None
        self._io = None
        self.setFont(S.ui_font(13))                     # combos, fields and checkboxes inherit it
        self.setStyleSheet(FIELD_QSS + "QCheckBox { color: %s; spacing: 8px; background: transparent; }"
                           " QSlider { background: transparent; }" % S.TEXT_2)
        self.entries = SF.load()

        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(10)

        # head
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(label("SDR", S.display_font(18), S.TEXT))
        head.addWidget(beta_badge(), 0, Qt.AlignmentFlag.AlignVCenter)
        self.chip = label("", S.ui_font(12, QFont.Weight.DemiBold), S.MUTED)
        head.addWidget(self.chip)
        head.addStretch(1)
        self.dev_cb = QComboBox()
        self.dev_cb.setMinimumWidth(280)
        self.dev_cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.dev_cb.setMinimumContentsLength(26)
        self.dev_cb.setToolTip(t("sdr.device_tip"))
        head.addWidget(self.dev_cb)
        self.scan_btn = _btn(t("sdr.scan"))
        self.scan_btn.setToolTip(t("sdr.scan_tip"))
        self.scan_btn.clicked.connect(self.scan)
        head.addWidget(self.scan_btn)
        self.libs_btn = _btn(t("sdr.libs"))
        self.libs_btn.setToolTip(t("sdr.libs_tip"))
        self.libs_btn.clicked.connect(self._libs_menu)
        head.addWidget(self.libs_btn)
        self.run_btn = _btn(t("sdr.start"), primary=True)
        self.run_btn.setMinimumWidth(96)
        self.run_btn.clicked.connect(self.toggle)
        head.addWidget(self.run_btn)
        v.addLayout(head)

        # centre: panorama + level row | my frequencies
        mid = QHBoxLayout()
        mid.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(8)
        self.pano = Panorama()
        self.pano.tune.connect(self._pano_tune)
        self.pano.step.connect(self._step)
        self.pano.move_center.connect(self._move_center)
        self.pano.marker_clicked.connect(lambda e: self.tune_entry(e))
        left.addWidget(self.pano, 1)
        lv = QHBoxLayout()
        lv.setSpacing(14)
        self.contrast = _slider(20, 120, int(self.cfg.sdr_contrast))
        self.floor = _slider(-150, -40, int(self.cfg.sdr_floor))
        self.contrast_v = label("", S.mono_font(11), S.TEXT)
        self.floor_v = label("", S.mono_font(11), S.TEXT)
        self.auto_lv = QCheckBox(t("sdr.auto"))
        self.auto_lv.setToolTip(t("sdr.auto_tip"))
        self.auto_lv.setChecked(bool(getattr(self.cfg, "sdr_auto_levels", True)))
        self.auto_lv.toggled.connect(self._auto_levels)
        for title, sl, vl in ((t("sdr.contrast"), self.contrast, self.contrast_v),
                              (t("sdr.brightness"), self.floor, self.floor_v)):
            box = QVBoxLayout()
            box.setSpacing(2)
            row = _row_label(title, vl)
            if sl is self.floor:
                row.insertWidget(1, self.auto_lv)
            box.addLayout(row)
            box.addWidget(sl)
            lv.addLayout(box, 1)
            sl.valueChanged.connect(self._levels)
        self.zoom_cb = self._combo(t("sdr.zoom"), [(z, f"{z}×") for z in ZOOMS], int(self.cfg.sdr_zoom), lv)
        self.fft_cb = self._combo(t("sdr.fft"), [(n, f"{n}") for n in FFTS], int(self.cfg.sdr_fft), lv)
        self.speed_cb = self._combo(t("sdr.speed"), [(n, t("sdr.speed_v", n=n)) for n in SPEEDS],
                                    int(self.cfg.sdr_speed), lv)
        self.zoom_cb.currentIndexChanged.connect(self._zoom)
        self.fft_cb.currentIndexChanged.connect(self._fft)
        self.speed_cb.currentIndexChanged.connect(self._speed)
        left.addLayout(lv)
        mid.addLayout(left, 1)

        side = QFrame()
        side.setObjectName("card")
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        side.setStyleSheet("QFrame#card { background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.10);"
                           " border-radius: 12px; }")
        side.setFixedWidth(390)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(12, 12, 12, 12)
        sv.setSpacing(8)
        sh = QHBoxLayout()
        sh.addWidget(caps_label(t("sdr.mine")))
        sh.addStretch(1)
        acts = QHBoxLayout()                                   # under the list: change, delete, flags
        acts.setSpacing(6)
        self.edit_btn = _btn(t("sdr.edit"), h=28)
        self.edit_btn.setToolTip(t("sdr.edit_tip"))
        self.edit_btn.clicked.connect(lambda: self.edit_entry(self._selected()))
        acts.addWidget(self.edit_btn)
        self.del_btn = _btn(t("sdr.del"), h=28)
        self.del_btn.setToolTip(t("sdr.del_tip"))
        self.del_btn.clicked.connect(self._delete_clicked)
        acts.addWidget(self.del_btn)
        self._del_qss = self.del_btn.styleSheet()
        acts.addStretch(1)
        self.marks_btn = QCheckBox(t("sdr.markers"))            # saved frequencies as flags in the waterfall
        self.marks_btn.setChecked(bool(getattr(self.cfg, "sdr_markers", True)))
        self.marks_btn.setToolTip(t("sdr.markers_tip"))
        self.marks_btn.toggled.connect(self._markers_toggled)
        acts.addWidget(self.marks_btn)
        self._del_armed = None                                 # first click arms, second deletes
        self._del_timer = QTimer(self)
        self._del_timer.setSingleShot(True)
        self._del_timer.setInterval(3000)
        self._del_timer.timeout.connect(self._disarm_delete)
        self.save_btn = _btn(t("sdr.save"), h=30)
        self.save_btn.setToolTip(t("sdr.save_tip"))
        self.save_btn.clicked.connect(self.save_current)
        sh.addWidget(self.save_btn)
        sv.addLayout(sh)
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("sdr.search"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        sv.addWidget(self.search)
        self.fmodel = FreqModel()
        self.table = QTableView()
        self.table.setModel(self.fmodel)
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.EditKeyPressed)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSortIndicatorShown(True)                         # click a column title: sort by it (again: reverse)
        hh.setSectionsClickable(True)
        hh.sectionClicked.connect(self._sort_clicked)
        hh.setFont(S.ui_font(11, QFont.Weight.DemiBold))
        self.table.verticalHeader().setDefaultSectionSize(30)
        from .listen_common import TABLE_QSS, RowStyle
        self.table.setStyleSheet(TABLE_QSS + "QHeaderView { background: transparent; }"
                                 "QTableView::item:selected { background: rgba(255,154,31,0.09); }"   # dark amber row
                                 "QLineEdit { min-height: 24px; border-radius: 6px; }")
        RowStyle.apply(self.table)
        hh.setHighlightSections(False)
        hh.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.doubleClicked.connect(lambda ix: self.tune_entry(self._shown[ix.row()]))
        self.table.activated.connect(lambda ix: self.tune_entry(self._shown[ix.row()]))
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._row_menu)
        self.fmodel.dataChanged.connect(lambda *_: (SF.save(self.entries), self._refresh_markers()))
        self.table.selectionModel().selectionChanged.connect(lambda *_: self._sync_row_btns())
        sv.addWidget(self.table, 1)
        sv.addLayout(acts)
        sv.addWidget(self._build_form())
        sv.addWidget(label(t("sdr.list_hint"), S.ui_font(11), S.MUTED))
        mid.addWidget(side)
        v.addLayout(mid, 1)

        # cards
        cards = QHBoxLayout()
        cards.setSpacing(12)
        tune, tv = _card(t("sdr.card.tune"))
        self.freq = FreqDisplay()
        self.freq.changed.connect(self.tune_to)
        tv.addWidget(self.freq)
        # FM broadcast: stereo indicator and RDS (only in WFM)
        self.rds_box = QWidget()
        self.rds_box.setToolTip(t("sdr.rds_tip"))
        rb = QVBoxLayout(self.rds_box)
        rb.setContentsMargins(0, 0, 0, 2)
        rb.setSpacing(2)
        rtop = QHBoxLayout()
        rtop.setSpacing(8)
        self.st_chip = label(t("sdr.st_off"), S.ui_font(10, QFont.Weight.Bold), S.MUTED)
        self.st_chip.setStyleSheet(f"color: {S.MUTED}; border: 1px solid rgba(255,255,255,0.18);"
                                   " border-radius: 4px; padding: 1px 6px;")
        self.rds_ps = label("", S.mono_font(16), S.TEXT)
        self.rds_info = label(t("sdr.rds_wait"), S.ui_font(11), S.MUTED)
        rtop.addWidget(self.st_chip)
        rtop.addWidget(self.rds_ps)
        rtop.addWidget(self.rds_info, 1)
        rb.addLayout(rtop)
        self.rds_rt = label("", S.ui_font(12), S.TEXT_2)
        self.rds_rt.setMinimumWidth(10)
        rb.addWidget(self.rds_rt)
        self.rds_box.hide()
        tv.addWidget(self.rds_box)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.step_cb = self._combo(t("sdr.step"), [(s, _fmt_bw(s)) for s in STEPS], int(self.cfg.sdr_step), row)
        self.bw_cb = self._combo(t("sdr.bw"), [], 0, row)
        self.bw_cb.currentIndexChanged.connect(self._bw)
        row.addStretch(1)
        tv.addLayout(row)
        mg = QGridLayout()
        mg.setSpacing(5)
        self.mode_btns: dict[str, QPushButton] = {}
        for i, m in enumerate(dsp.MODES):
            b = QPushButton(m)
            b.setCheckable(True)
            b.setFixedHeight(32)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFont(S.ui_font(13, QFont.Weight.Bold))
            b.setStyleSheet(MODE_QSS)
            b.setToolTip(t(f"sdr.mode.{m}"))
            b.clicked.connect(lambda _=False, mm=m: self.set_mode(mm))
            mg.addWidget(b, i // 4, i % 4)
            self.mode_btns[m] = b
        tv.addLayout(mg)
        tv.addStretch(1)
        tune.setMinimumWidth(380)
        cards.addWidget(tune, 4)

        rx, self.rx_v = _card(t("sdr.card.rx"))
        self.rx_card = rx
        self.rate_cb = QComboBox()
        self.rate_cb.currentIndexChanged.connect(self._rate)
        self.rx_body = QVBoxLayout()
        self.rx_body.setSpacing(6)
        self.rx_v.addLayout(_row_label(t("sdr.rate"), self.rate_cb))
        self.rx_v.addLayout(self.rx_body)
        self.rx_v.addStretch(1)
        cards.addWidget(rx, 4)

        au, av = _card(t("sdr.card.audio"))
        self.smeter = SMeter()
        av.addWidget(self.smeter)
        self.level_v = label("", S.mono_font(11), S.TEXT_2)
        # its length (S value, warnings) never sets the column width: the panels stay put
        self.level_v.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.level_v.setMinimumWidth(0)
        av.addWidget(self.level_v)
        self.vol = _slider(0, 100, int(self.cfg.sdr_volume))
        self.vol_v = label("", S.mono_font(11), S.TEXT)
        av.addLayout(_row_label(t("sdr.volume"), self.vol_v))
        av.addWidget(self.vol)
        self.sq = _slider(-150, -20, int(self.cfg.sdr_squelch))
        self.sq_v = label("", S.mono_font(11), S.TEXT)
        av.addLayout(_row_label(t("sdr.squelch"), self.sq_v))
        av.addWidget(self.sq)
        hb = QHBoxLayout()
        self.nb = QCheckBox(t("sdr.nb"))
        self.nb.setToolTip(t("sdr.nb_tip"))
        self.nb.setChecked(bool(self.cfg.sdr_nb))
        self.nb.toggled.connect(self._nb)
        hb.addWidget(self.nb)
        self.st_cb = QCheckBox(t("sdr.stereo"))
        self.st_cb.setToolTip(t("sdr.stereo_tip"))
        self.st_cb.setChecked(bool(getattr(self.cfg, "sdr_stereo", True)))
        self.st_cb.toggled.connect(self._stereo)
        hb.addWidget(self.st_cb)
        hb.addStretch(1)
        av.addLayout(hb)
        self.out_cb = QComboBox()
        self.out_cb.setToolTip(t("sdr.out_tip"))
        self.out_cb.currentIndexChanged.connect(self._out_changed)
        av.addLayout(_row_label(t("sdr.out"), self.out_cb))
        self.vol.valueChanged.connect(self._audio_levels)
        self.sq.valueChanged.connect(self._audio_levels)
        self.out_cb.setMaximumWidth(240)
        self.out_cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.out_cb.setMinimumContentsLength(14)
        # second output, e.g. a virtual audio cable to an outside decoder (WSJT-X, fldigi …)
        self.out2_cb = QComboBox()
        self.out2_cb.setToolTip(t("sdr.out2_tip"))
        self.out2_cb.currentIndexChanged.connect(self._out2_changed)
        av.addLayout(_row_label(t("sdr.out2"), self.out2_cb))
        self.out2_cb.setMaximumWidth(240)
        self.out2_cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.out2_cb.setMinimumContentsLength(14)
        cards.addWidget(au, 3)
        v.addLayout(cards)

        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._save_later = QTimer(self)
        self._save_later.setSingleShot(True)
        self._save_later.setInterval(2000)
        self._save_later.timeout.connect(self._save)
        self._timer.timeout.connect(self._tick)
        self._shown: list[dict] = []
        self.mode = self.cfg.sdr_mode if self.cfg.sdr_mode in dsp.MODES else "USB"
        self.eng.vfo = int(self.cfg.sdr_freq or 7_130_000)
        self.eng.fps = int(self.cfg.sdr_speed)
        self.eng.set_fft(int(self.cfg.sdr_fft))
        self.eng.demod.nb = bool(self.cfg.sdr_nb)
        self.eng.demod.stereo = bool(getattr(self.cfg, "sdr_stereo", True))
        self._apply_mode(self.mode, save=False)
        # never disabled: a click on a disabled slider falls through to the window and drags it.
        # Moving it by hand switches Auto off instead.
        self.floor.actionTriggered.connect(lambda _a: self.auto_lv.isChecked() and self.auto_lv.setChecked(False))
        self._fonts()
        self._levels()
        self._audio_levels()
        self._filter()
        self._show_state()

    # ── helpers ──
    def _combo(self, title: str, items, current, layout) -> QComboBox:
        box = QVBoxLayout()
        box.setSpacing(2)
        box.addWidget(label(title, S.ui_font(12), S.TEXT_2))
        cb = QComboBox()
        for val, text in items:
            cb.addItem(text, val)
        i = cb.findData(current)
        if i >= 0:
            cb.setCurrentIndex(i)
        box.addWidget(cb)
        layout.addLayout(box)
        return cb

    def _save(self):
        save_config(self.cfg)

    def _fonts(self):
        """Fields inside the cards: style sheets stop font inheritance, so set it on each."""
        for kind in (QComboBox, QLineEdit, QCheckBox):
            for w in self.findChildren(kind):
                if w is not self.freq.edit:
                    w.setFont(S.ui_font(13))

    # ── open / close ──
    def open(self):
        self._fill_outputs()
        if not self.devices:
            self.scan()
        self.show()
        self._timer.start()

    def hide_window(self):
        self.stop()
        self._timer.stop()
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape and not self.freq.edit.isVisible():
            self.hide_window()
            return
        super().keyPressEvent(ev)

    # ── receivers ──
    def scan(self):
        from modules.sdr.devices import list_devices
        self.devices, self.problems = list_devices()
        self.dev_cb.blockSignals(True)
        self.dev_cb.clear()
        for d in self.devices:
            self.dev_cb.addItem(d.label if d.kind != "test" else t("sdr.test"), d.key)
        i = self.dev_cb.findData(self.cfg.sdr_device)
        if i < 0:
            i = 0 if len(self.devices) > 1 else self.dev_cb.count() - 1
        self.dev_cb.setCurrentIndex(max(0, i))
        self.dev_cb.blockSignals(False)
        self._show_state()

    def _info(self):
        key = self.dev_cb.currentData()
        return next((d for d in self.devices if d.key == key), None)

    def toggle(self):
        if self.eng.running:
            self.stop()
        else:
            self.start()

    def start(self) -> bool:
        info = self._info()
        if info is None:
            return False
        rate = (self.cfg.sdr_rate or {}).get(info.kind)
        try:
            dev = self.eng.start(info, rate)
        except Exception as e:
            self.eng.error = str(e)
            self._show_state()
            return False
        self.cfg.sdr_device = info.key
        allc = self.cfg.sdr_controls or {}
        # 5 V on the antenna can damage what is connected to another receiver: only for this very one
        saved = {k: v for k, v in allc.get(info.kind, {}).items() if k not in POWER_CONTROLS}
        saved.update(allc.get(info.power_key, {}) if info.power_key else {})
        for c in dev.controls:
            if c.key in saved:
                try:
                    dev.set_control(c.key, type(c.value)(saved[c.key]) if c.value is not None else saved[c.key])
                except Exception:
                    pass
        self.eng.tune(self.eng.vfo)
        self._build_rx(dev)
        self._start_audio()
        from . import listen_source as LS
        LS.set_engine(self.eng)                          # the decoders can listen to the SDR
        self.pano.notice = ""
        self._sync_view()
        self._show_state()
        self._save()
        return True

    def stop(self):
        self.remember()
        from . import listen_source as LS
        LS.set_engine(None)
        self.eng.stop()
        self._stop_audio()
        self._build_rx(None)
        self._show_state()

    def remember(self):
        """Keep the last frequency and mode (on stop, on closing the window and when HAMIOS quits)."""
        if hasattr(self, "_save_later"):
            self._save_later.stop()
        if self.eng.vfo:
            self.cfg.sdr_freq = int(self.eng.vfo)
        self.cfg.sdr_mode = self.mode
        self._save()

    def _show_state(self):
        on = self.eng.running
        self.run_btn.setText(t("sdr.stop") if on else t("sdr.start"))
        if self.eng.error:
            self.chip.setText(self.eng.error[:90])
            self.chip.setStyleSheet(f"color: {S.RED};")
            self.chip.setToolTip(self.eng.error)
        elif on:
            self.chip.setText("● " + t("sdr.receiving"))
            self.chip.setStyleSheet(f"color: {S.GREEN};")
            self.chip.setToolTip("")
        else:
            n = len([d for d in self.devices if d.kind != "test"])
            svc_down = self.problems.get("sdrplay") == "service_stopped"
            if svc_down:                              # an RSP is there but invisible: say so, plainly
                self.chip.setText("⚠ " + t("sdr.svc_stopped"))
                self.chip.setStyleSheet(f"color: {S.AMBER};")
            else:
                self.chip.setText(t("sdr.found", n=n) if n else t("sdr.none"))
                self.chip.setStyleSheet(f"color: {S.MUTED};")
            tip = [t("sdr.svc_tip") if v == "service_stopped" else f"{k}: {v}" for k, v in self.problems.items()]
            self.chip.setToolTip("\n".join(tip) if tip else t("sdr.none_tip"))
        if not on:
            self.pano.notice = t("sdr.idle")
            self.pano.clear()

    def _libs_menu(self):
        m = self._make_libs_menu()
        m.exec(self.libs_btn.mapToGlobal(self.libs_btn.rect().bottomLeft()))

    def _make_libs_menu(self) -> QMenu:
        from modules.sdr import libs
        m = _menu(self)
        st = libs.status()
        for kind in libs.KINDS:
            path, where = st[kind]
            name = {"sdrplay": "SDRplay API", "hackrf": "HackRF", "rtlsdr": "RTL-SDR"}[kind]
            txt = (f"{name}: " + (t("sdr.lib_folder") if where == "folder" else t("sdr.lib_installed") if where
                                  else t("sdr.lib_missing")))
            a = m.addAction(txt)
            a.setToolTip(path)
            a.setEnabled(False)
        m.addSeparator()
        if self.problems.get("sdrplay") == "service_stopped":
            m.addAction("⚠ " + t("sdr.svc_start"), self._start_sdrplay_service)
        m.addAction(t("sdr.lib_copy"), self._copy_libs)
        m.addAction(t("sdr.lib_open"), self._open_lib_dir)
        dl = m.addMenu(t("sdr.lib_download"))
        for kind, url in libs.DOWNLOADS.items():
            name = {"sdrplay": "SDRplay API", "hackrf": "HackRF", "rtlsdr": "RTL-SDR"}[kind]
            dl.addAction(name, lambda u=url: self._open_url(u))
        return m

    def _start_sdrplay_service(self):
        """Libraries › Start SDRplay service: Windows asks for permission, then the receivers are searched again
        (the service first loads the firmware, so give it a few seconds)."""
        from modules.sdr import sdrplay
        self.chip.setText(t("sdr.svc_starting"))
        self.chip.setStyleSheet(f"color: {S.MUTED};")
        QApplication.processEvents()
        ok = sdrplay.start_service()
        QTimer.singleShot(3000 if ok else 0, self.scan)

    def _copy_libs(self):
        from modules.sdr import libs
        was = self.eng.running
        self.stop()
        done = libs.copy_in()
        got = [k for k, v in done.items() if v]
        self.eng.error = ""
        self.chip.setText(t("sdr.lib_copied", n=len(got)))
        self.chip.setStyleSheet(f"color: {S.GREEN if got else S.AMBER};")
        self.chip.setToolTip("\n".join(f"{k}: {v or '—'}" for k, v in done.items()))
        if was:
            self.start()

    def _open_lib_dir(self):
        import os
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from modules.sdr import libs
        os.makedirs(libs.LIB_DIR, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(libs.LIB_DIR))

    def _open_url(self, url: str):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl(url))

    # ── receiver card: built from the device's controls ──
    def _build_rx(self, dev):
        while self.rx_body.count():
            it = self.rx_body.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
            elif it.layout() is not None:
                self._clear_layout(it.layout())
        self.rate_cb.blockSignals(True)
        self.rate_cb.clear()
        if dev is None:
            self.rx_card.cap.setText(t("sdr.card.rx").upper())
            self.rate_cb.setEnabled(False)
            self.rate_cb.blockSignals(False)
            self.rx_body.addWidget(label(t("sdr.rx_idle"), S.ui_font(12), S.MUTED))
            return
        self.rx_card.cap.setText(f"{t('sdr.card.rx')} · {dev.info.name}".upper())
        for r in dev.rates:
            self.rate_cb.addItem(f"{r / 1e6:g} MS/s".replace(".", ","), r)
        self.rate_cb.setCurrentIndex(max(0, self.rate_cb.findData(dev.rate)))
        self.rate_cb.setEnabled(True)
        self.rate_cb.blockSignals(False)
        toggles = QHBoxLayout()
        toggles.setSpacing(12)
        n_t = 0
        for c in dev.controls:
            tip = _tr(c.tip) if c.tip else ""
            if c.kind == "slider":
                box = QWidget()
                box.setObjectName("rxctl")             # no black panel behind label + slider (HUD stylesheets)
                box.setStyleSheet("QWidget#rxctl { background: transparent; }")
                bv = QVBoxLayout(box)
                bv.setContentsMargins(0, 0, 0, 0)
                bv.setSpacing(2)
                val = label("", S.mono_font(11), S.TEXT)
                bv.addLayout(_row_label(_tr(c.label), val))
                scale = 10 if isinstance(c.step, float) and c.step < 1 else 1
                sl = _slider(int(c.lo * scale), int(c.hi * scale), int(round(float(c.value) * scale)),
                             max(1, int(c.step * scale)))
                sl.setToolTip(tip)
                bv.addWidget(sl)

                def shown(v, c=c, val=val, scale=scale):
                    x = v / scale
                    if c.choices:
                        val.setText(dict(c.choices).get(int(x), str(int(x))))
                    elif c.key == "lna":
                        val.setText(t("sdr.lna_v", n=int(x), of=int(c.hi)))
                    else:
                        val.setText(f"{x:g} {c.unit}".strip().replace(".", ","))

                def moved(v, c=c, scale=scale, shown=shown, sl=sl):
                    if c.step and c.step >= 2:
                        v = int(round(v / c.step) * c.step)
                        if v != sl.value():
                            sl.blockSignals(True)
                            sl.setValue(v)
                            sl.blockSignals(False)
                    x = v / scale
                    self._set_control(c.key, x if scale > 1 else int(x))
                    shown(v)

                sl.valueChanged.connect(moved)
                shown(sl.value())
                c._slider = sl
                self.rx_body.addWidget(box)
            elif c.kind == "toggle":
                cb = QCheckBox(_tr(c.label))
                cb.setToolTip(tip)
                cb.setChecked(bool(c.value))
                cb.toggled.connect(lambda on, k=c.key: self._set_control(k, bool(on)))
                toggles.addWidget(cb)
                n_t += 1
                if n_t % 3 == 0:
                    self.rx_body.addLayout(toggles)
                    toggles = QHBoxLayout()
                    toggles.setSpacing(12)
            elif c.kind == "choice":
                cb = QComboBox()
                cb.setToolTip(tip)
                for val_, text in c.choices:
                    cb.addItem(_tr(text), val_)
                cb.setCurrentIndex(max(0, cb.findData(c.value)))
                cb.currentIndexChanged.connect(lambda i, k=c.key, cb=cb: self._set_control(k, cb.itemData(i)))
                self.rx_body.addLayout(_row_label(_tr(c.label), cb))
        if n_t % 3:
            toggles.addStretch(1)
            self.rx_body.addLayout(toggles)
        self._fonts()

    def _clear_layout(self, lay):
        while lay.count():
            it = lay.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
            elif it.layout() is not None:
                self._clear_layout(it.layout())

    def _set_control(self, key: str, value):
        dev = self.eng.dev
        if dev is None:
            return
        try:
            dev.set_control(key, value)
        except Exception as e:
            self.eng.error = str(e)
            self._show_state()
            return
        c = dev.control(key)
        if c is not None and key == "lna" and getattr(c, "_slider", None) is not None:
            c._slider.setMaximum(int(c.hi))
        where = dev.info.power_key if key in POWER_CONTROLS else dev.kind
        if not where:                                    # no serial number: antenna power is off next time
            return
        allc = dict(self.cfg.sdr_controls or {})
        mine = dict(allc.get(where, {}))
        mine[key] = value
        allc[where] = mine
        self.cfg.sdr_controls = allc
        self._save()

    def _rate(self, i: int):
        r = self.rate_cb.itemData(i)
        if not r or self.eng.dev is None or r == self.eng.dev.rate:
            return
        try:
            self.eng.set_rate(int(r))
        except Exception as e:
            self.eng.error = str(e)
            self._show_state()
            return
        rates = dict(self.cfg.sdr_rate or {})
        rates[self.eng.dev.kind] = int(r)
        self.cfg.sdr_rate = rates
        self._sync_view()
        self._save()

    # ── tuning ──
    def tune_to(self, hz: int, save: bool = True):
        try:
            self.eng.tune(int(hz))
        except Exception as e:
            self.eng.error = str(e)
            self._show_state()
        if self.eng.demod.wfm is not None and int(hz) != getattr(self, "_rds_hz", None):
            self.eng.demod.wfm.rds.reset()               # another station: start RDS afresh
        self._rds_hz = int(hz)
        self.freq.set_hz(self.eng.vfo)
        self.fmodel.current = self.eng.vfo
        self.table.viewport().update()
        self._sync_view()
        if save:
            self.cfg.sdr_freq = int(self.eng.vfo)
            self._save_later.start()                     # write it shortly after tuning stops (also if HAMIOS crashes)

    def tune_external(self, hz: int, mode: str = "") -> tuple[bool, str]:
        """From a frequency list (switch on SDR) or the decoder: start if needed, set the mode, tune."""
        if not self.eng.running and not self.start():
            return False, self.eng.error or ""
        m = radio_to_sdr_mode(mode, hz)
        if m and m != self.mode:
            self._apply_mode(m)
        self.tune_to(int(hz))
        return True, ""

    def _pano_tune(self, hz: int):
        st = int(self.step_cb.currentData() or 1)
        self.tune_to(int(round(hz / st) * st) if st >= 100 else hz)

    def _step(self, d: int):
        st = int(self.step_cb.currentData() or 1000)
        base = int(round(self.eng.vfo / st) * st)
        self.tune_to(base + d * st if base == self.eng.vfo else (base if (base - self.eng.vfo) * d > 0 else base + d * st))

    def _move_center(self, hz: int):
        if self.eng.dev is None:
            return
        self.eng.set_center(hz)
        if abs(self.eng.vfo - self.eng.center) > self.eng.rate * 0.48:
            self.eng.vfo = int(self.eng.center)
            self.eng._sync_offset()
            self.freq.set_hz(self.eng.vfo)
        self._sync_view()

    def set_mode(self, mode: str):
        self._apply_mode(mode)

    def _apply_mode(self, mode: str, save: bool = True):
        self.mode = mode
        for m, b in self.mode_btns.items():
            b.setChecked(m == mode)
        choices, default = dsp.BANDWIDTHS[mode]
        bw = int((self.cfg.sdr_bw or {}).get(mode, default))
        if bw not in choices:
            bw = default
        self.bw_cb.blockSignals(True)
        self.bw_cb.clear()
        for c in choices:
            self.bw_cb.addItem(_fmt_bw(c), c)
        self.bw_cb.setCurrentIndex(self.bw_cb.findData(bw))
        self.bw_cb.blockSignals(False)
        self.eng.set_mode(mode, bw)
        self.rds_box.setVisible(mode == "WFM")
        if mode == "WFM" and int(self.step_cb.currentData() or 0) < 100000:
            self.step_cb.setCurrentIndex(self.step_cb.findData(100000))
        self.freq.set_hz(self.eng.vfo)
        self._sync_view()
        if save:
            self.cfg.sdr_mode = mode
            self._save()

    def _bw(self, i: int):
        bw = self.bw_cb.itemData(i)
        if not bw:
            return
        self.eng.set_bw(int(bw))
        d = dict(self.cfg.sdr_bw or {})
        d[self.mode] = int(bw)
        self.cfg.sdr_bw = d
        self._sync_view()
        self._save()

    def _sync_view(self):
        self.pano.set_view(center=self.eng.center, rate=self.eng.rate, vfo=self.eng.vfo, mode=self.mode,
                           bw=self.eng.demod.bw, zoom=int(self.zoom_cb.currentData() or 1))

    # ── display settings ──
    def _auto_levels(self, on: bool):
        self.cfg.sdr_auto_levels = bool(on)
        self._save()

    def _follow_floor(self):
        """Auto: the noise floor sits just above black, so signals stand out whatever the gain."""
        fl = self.eng.floor_db
        if fl is None or not self.auto_lv.isChecked():
            return
        want = int(round(fl - 6))
        if abs(want - self.floor.value()) >= 2:
            self.floor.setValue(max(self.floor.minimum(), min(self.floor.maximum(), want)))

    def _levels(self):
        c, f = self.contrast.value(), self.floor.value()
        self.contrast_v.setText(t("sdr.contrast_v", n=c))
        self.floor_v.setText(f"{f} dBFS")
        self.pano.set_levels(c, f)
        self.cfg.sdr_contrast, self.cfg.sdr_floor = c, f

    def _zoom(self, _i):
        self.cfg.sdr_zoom = int(self.zoom_cb.currentData())
        self._sync_view()

    def _fft(self, _i):
        n = int(self.fft_cb.currentData())
        self.eng.set_fft(n)
        self.cfg.sdr_fft = n
        self.pano.clear()

    def _speed(self, _i):
        n = int(self.speed_cb.currentData())
        self.eng.fps = n
        self.cfg.sdr_speed = n

    def _audio_levels(self):
        v, q = self.vol.value(), self.sq.value()
        self.vol_v.setText(f"{v} %")
        self.sq_v.setText(t("sdr.off") if q <= -150 else f"{q} dBFS")
        self.eng.volume = (v / 100) ** 2 * 1.6
        self.eng.demod.squelch_db = -200.0 if q <= -150 else float(q)
        self.cfg.sdr_volume, self.cfg.sdr_squelch = v, q

    def _stereo(self, on: bool):
        self.eng.demod.set_stereo(on)
        self.cfg.sdr_stereo = bool(on)
        self._save()

    def _show_rds(self):
        w = self.eng.demod.wfm
        if w is None:
            return
        st = w.stereo and w.blend >= 0.1
        col = S.GREEN if st and w.blend >= 0.9 else S.AMBER if st else S.MUTED
        txt = t("sdr.st_on") if st else t("sdr.st_off")
        if st and w.blend < 0.9:
            txt += f" {w.blend * 100:.0f}%"                # partly mono: the signal is too noisy for full stereo
        self.st_chip.setText(txt)
        self.st_chip.setToolTip(t("sdr.st_tip", snr=f"{w.pilot_snr:.0f}", pct=f"{w.blend * 100:.0f}"))
        self.st_chip.setStyleSheet(f"color: {col}; border: 1px solid {col if st else 'rgba(255,255,255,0.18)'};"
                                   " border-radius: 4px; padding: 1px 6px;")
        r = w.rds
        self.rds_ps.setText(r.ps)
        if r.groups:
            bits = [r.pty_name, f"PI {r.pi:04X}"]
            if r.tp:
                bits.append("TP" + (" · TA" if r.ta else ""))
            if r.ct:
                bits.append(r.ct)
            self.rds_info.setText("  ·  ".join(b for b in bits if b))
        else:
            self.rds_info.setText(t("sdr.rds_wait"))
        fm = self.rds_rt.fontMetrics()
        self.rds_rt.setText(fm.elidedText(r.rt, Qt.TextElideMode.ElideRight, max(40, self.rds_rt.width())))
        self.rds_rt.setToolTip(r.rt)

    def _nb(self, on: bool):
        self.eng.demod.nb = bool(on)
        self.cfg.sdr_nb = bool(on)
        self._save()

    # ── sound output ──
    def _fill_outputs(self):
        self.out_cb.blockSignals(True)
        self.out_cb.clear()
        self.out_cb.addItem(t("sdr.out_default"), "")
        try:                                   # Qt Multimedia needs PulseAudio/PipeWire on Linux
            from PySide6.QtMultimedia import QMediaDevices
            outs = QMediaDevices.audioOutputs()
        except ImportError:
            outs = []
        for d in outs:
            self.out_cb.addItem(d.description(), bytes(d.id()).decode("utf-8", "replace"))
        self.out_cb.setCurrentIndex(max(0, self.out_cb.findData(self.cfg.sdr_audio_out)))
        self.out_cb.blockSignals(False)
        self.out_cb.setFont(S.ui_font(13))
        self.out2_cb.blockSignals(True)
        self.out2_cb.clear()
        self.out2_cb.addItem(t("sdr.out2_off"), "")
        for d in outs:
            self.out2_cb.addItem(d.description(), bytes(d.id()).decode("utf-8", "replace"))
        want2 = getattr(self.cfg, "sdr_audio_out2", "")
        i2 = self.out2_cb.findData(want2)
        if want2 and i2 < 0:                    # device unplugged: keep the choice, show it as missing
            self.out2_cb.addItem(t("sdr.out2_gone"), want2)
            i2 = self.out2_cb.count() - 1
        self.out2_cb.setCurrentIndex(max(0, i2))
        self.out2_cb.blockSignals(False)
        self.out2_cb.setFont(S.ui_font(13))

    def _out_changed(self, _i):
        self.cfg.sdr_audio_out = self.out_cb.currentData() or ""
        self._save()
        if self.eng.running:
            self._stop_audio()
            self._start_audio()

    def _out2_changed(self, _i):
        self.cfg.sdr_audio_out2 = self.out2_cb.currentData() or ""
        self._save()
        if self.eng.running:
            self._stop_audio2()
            self._start_audio2()

    def _start_audio2(self):
        """Second output: the demodulated audio before volume and mute, at a fixed level."""
        want = getattr(self.cfg, "sdr_audio_out2", "")
        if not want:
            return
        try:
            from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices
        except ImportError:
            return
        dev = next((d for d in QMediaDevices.audioOutputs()
                    if bytes(d.id()).decode("utf-8", "replace") == want), None)
        if dev is None:
            return
        fmt = QAudioFormat()
        fmt.setSampleRate(dsp.AUDIO_RATE)
        fmt.setChannelCount(2)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        self._sink2 = QAudioSink(dev, fmt, self)
        self._sink2.setBufferSize(int(dsp.AUDIO_RATE * 0.4) * 4)
        self._io2 = self._sink2.start()
        self._buf2 = collections.deque()
        self._buf2_n = 0
        self._buf2_lock = threading.Lock()

        def tap(mono):                                   # DSP thread
            with self._buf2_lock:
                self._buf2.append(mono)
                self._buf2_n += len(mono)
                while self._buf2_n > dsp.AUDIO_RATE and len(self._buf2) > 1:     # over 1 s behind: drop
                    self._buf2_n -= len(self._buf2.popleft())
        self._tap2 = tap
        self.eng.taps.append(tap)

    def _stop_audio2(self):
        tap = getattr(self, "_tap2", None)
        if tap is not None and tap in self.eng.taps:
            self.eng.taps.remove(tap)
        self._tap2 = None
        sink = getattr(self, "_sink2", None)
        if sink is not None:
            try:
                sink.stop()
            except Exception:
                pass
            sink.deleteLater()
        self._sink2 = None
        self._io2 = None

    def _pump_audio2(self):
        sink, io = getattr(self, "_sink2", None), getattr(self, "_io2", None)
        if sink is None or io is None:
            return
        free = sink.bytesFree() // 4
        if free <= 0:
            return
        with self._buf2_lock:
            if not self._buf2:
                return
            a = np.concatenate(list(self._buf2))
            self._buf2.clear()
            self._buf2_n = 0
            if len(a) > free:                            # keep the rest for the next round
                self._buf2.append(a[free:])
                self._buf2_n = len(a) - free
                a = a[:free]
        s = (np.clip(a, -1, 1) * 32000).astype("<i2")
        io.write(np.column_stack((s, s)).tobytes())

    def _start_audio(self):
        self._start_audio2()
        try:
            from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QMediaDevices
        except ImportError:
            return
        dev = QMediaDevices.defaultAudioOutput()
        want = self.cfg.sdr_audio_out
        for d in QMediaDevices.audioOutputs():
            if want and bytes(d.id()).decode("utf-8", "replace") == want:
                dev = d
        fmt = QAudioFormat()
        fmt.setSampleRate(dsp.AUDIO_RATE)
        fmt.setChannelCount(2)                                       # left, right (mono: the same on both)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        self._sink = QAudioSink(dev, fmt, self)
        self._sink.setBufferSize(int(dsp.AUDIO_RATE * 0.4) * 4)    # 400 ms in the sound card (2 × int16)
        self._io = self._sink.start()
        self._prebuf = True
        _ = QAudio

    def _stop_audio(self):
        self._stop_audio2()
        if self._sink is not None:
            try:
                self._sink.stop()
            except Exception:
                pass
            self._sink.deleteLater()
        self._sink = None
        self._io = None

    def _pump_audio(self):
        if self._io is None or self._sink is None:
            return
        free = self._sink.bytesFree() // 4                   # frames
        total = self._sink.bufferSize() // 4
        if free >= total and self.eng.audio_backlog() == 0:
            self._prebuf = True                              # ran dry: fill up again before playing
        if getattr(self, "_prebuf", True):
            if self.eng.audio_backlog() < int(dsp.AUDIO_RATE * 0.15):    # 150 ms jitter buffer first
                return
            self._prebuf = False
        if free <= 0:
            return
        a = self.eng.audio(free)
        if len(a):
            self._io.write((np.clip(a, -1, 1) * 32000).astype("<i2").tobytes())

    # ── timer ──
    def _tick(self):
        if not self.eng.running:
            if self.eng.error:
                self._show_state()
            return
        self._pump_audio()
        self._pump_audio2()
        lines = self.eng.lines()
        if lines:
            self.pano.add_lines(lines)
        self._follow_floor()
        if self.mode == "WFM":
            self._show_rds()
        db = self.eng.demod.level_db
        snr = self.eng.snr_db()
        self.smeter.set_db(db, snr)
        # fixed-width numbers: the text must not change length and make the panels shift
        txt = t("sdr.level", db=f"{db:4.0f}") + (f"  ·  {s_text(snr):<6}·  SNR {snr:3.0f} dB" if snr is not None else "")
        warn = []
        if getattr(self.eng.dev, "overload", False):
            warn.append(t("sdr.overload"))
        drops = int(getattr(self.eng, "dropped", 0)) + int(getattr(self.eng.dev, "gaps", 0) or 0)
        if drops != getattr(self, "_drops_seen", 0):
            self._drops_seen = drops
            self._drops_until = time.monotonic() + 3
        if time.monotonic() < getattr(self, "_drops_until", 0):
            warn.append(t("sdr.drops"))
        self.level_v.setText(txt + ("  ·  " + "  ·  ".join(warn) if warn else ""))
        self.level_v.setStyleSheet(f"color: {S.RED if warn else S.TEXT}; background: transparent;")
        dev = self.eng.dev
        diag = (f"DSP {self.eng.load * 100:.0f} %  ·  queue drops {self.eng.dropped}  ·  "
                f"driver gaps {getattr(dev, 'gaps', 0)}  ·  overloads {getattr(dev, 'overloads', 0)}")
        self.level_v.setToolTip((t("sdr.warn_tip") + "\n\n" if warn else "") + t("sdr.level_tip") + "\n\n" + diag)
        if self.eng.error:
            self._show_state()

    # ── my frequencies ──
    def _filter(self):
        q = self.search.text().strip().lower().replace(",", ".")
        key, rev = self._sort_key()
        rows = sorted(self.entries, key=SORT_KEYS[key], reverse=rev)
        if q:
            rows = [e for e in rows if q in f"{e['name']} {e['hz'] / 1000:g} {SF.fmt_khz(e['hz'])} {e['mode']} "
                                             f"{e['group']} {e['note']}".lower().replace(",", ".")]
        self._shown = rows
        self.fmodel.set_rows(rows)
        hh = self.table.horizontalHeader()
        hh.setSortIndicator(FreqModel.COLS.index(key),
                            Qt.SortOrder.DescendingOrder if rev else Qt.SortOrder.AscendingOrder)
        self._refresh_markers()
        self._sync_row_btns()

    def tune_entry(self, e: dict):
        if e["mode"] in dsp.MODES:
            if e.get("bw"):
                d = dict(self.cfg.sdr_bw or {})
                d[e["mode"]] = int(e["bw"])
                self.cfg.sdr_bw = d
            self._apply_mode(e["mode"])
        self.tune_to(int(e["hz"]))

    def save_current(self):
        """+ Save: the form with the frequency, mode and bandwidth you are on and an empty name. Already saved
        (same frequency and mode): that entry opens instead, to change it."""
        hz = int(self.eng.vfo)
        e = next((x for x in self.entries if x["hz"] == hz and x["mode"] == self.mode), None)
        if e is not None:
            self.edit_entry(e)
            return
        grp = "HF" if hz < 30_000_000 else "VHF/UHF"
        self._open_form(None, {"name": "", "hz": hz, "mode": self.mode, "bw": int(self.eng.demod.bw),
                               "group": grp, "note": ""})

    # ── the edit form under the list ──
    def _build_form(self) -> QFrame:
        f = QFrame()
        f.setObjectName("sdrform")
        f.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        f.setStyleSheet("QFrame#sdrform { background: rgba(255,154,31,0.05); border: 1px solid rgba(255,154,31,0.30);"
                        " border-radius: 10px; }" + FIELD_QSS +
                        f"QSpinBox {{ color: {S.TEXT}; background: rgba(255,255,255,0.05);"
                        " border: 1px solid rgba(255,255,255,0.14); border-radius: 8px; padding: 2px 8px; }"
                        f"QSpinBox:focus {{ border-color: {S.ACCENT}; }}"
                        "QLineEdit, QComboBox, QSpinBox { min-height: 26px; }")
        g = QGridLayout(f)
        g.setContentsMargins(10, 8, 10, 10)
        g.setHorizontalSpacing(8)
        g.setVerticalSpacing(6)
        self.form_title = caps_label(t("sdr.f.new"))
        g.addWidget(self.form_title, 0, 0, 1, 4)
        self.f_name = QLineEdit()
        self.f_name.setPlaceholderText(t("sdr.f.name_ph"))
        self.f_name.returnPressed.connect(self._form_save)
        self.f_freq = QLineEdit()
        self.f_freq.setToolTip(t("sdr.f.freq_tip"))
        self.f_freq.returnPressed.connect(self._form_save)
        self.f_mode = QComboBox()
        for m in dsp.MODES:
            self.f_mode.addItem(m, m)
        self.f_bw = QSpinBox()
        self.f_bw.setRange(0, 250_000)
        self.f_bw.setSingleStep(100)
        self.f_bw.setSuffix(" Hz")
        self.f_bw.setSpecialValueText("—")
        self.f_bw.setToolTip(t("sdr.f.bw_tip"))
        self.f_group = QComboBox()
        for grp in SF.GROUPS:
            self.f_group.addItem(t(f"sdr.group.{grp}"), grp)
        self.f_note = QLineEdit()
        self.f_note.setPlaceholderText(t("sdr.f.note"))
        rows = ((t("sdr.col.name"), self.f_name, None, None),
                (t("sdr.f.freq"), self.f_freq, t("sdr.col.mode"), self.f_mode),
                (t("sdr.f.bw"), self.f_bw, t("sdr.m.group"), self.f_group),
                (t("sdr.f.note"), self.f_note, None, None))
        for r, (l1, w1, l2, w2) in enumerate(rows, start=1):
            g.addWidget(label(l1, S.ui_font(11), S.MUTED), r, 0)
            if w2 is None:
                g.addWidget(w1, r, 1, 1, 3)
            else:
                g.addWidget(w1, r, 1)
                g.addWidget(label(l2, S.ui_font(11), S.MUTED), r, 2)
                g.addWidget(w2, r, 3)
        g.setColumnStretch(1, 3)
        g.setColumnStretch(3, 2)
        b = QHBoxLayout()
        cur = _btn(t("sdr.f.current"), h=28)          # take the receiver's frequency, mode, bandwidth
        cur.setToolTip(t("sdr.f.current_tip"))
        cur.clicked.connect(self._form_current)
        b.addWidget(cur)
        b.addStretch(1)
        cancel = _btn(t("sdr.f.cancel"), h=28)
        cancel.clicked.connect(self._close_form)
        b.addWidget(cancel)
        ok = _btn(t("sdr.f.save"), primary=True, h=28)
        ok.clicked.connect(self._form_save)
        b.addWidget(ok)
        g.addLayout(b, len(rows) + 1, 0, 1, 4)
        f.hide()
        self.form = f
        self._editing = None
        return f

    def _open_form(self, entry: dict | None, values: dict):
        self._editing = entry
        self.form_title.setText(t("sdr.f.edit") if entry is not None else t("sdr.f.new"))
        self.f_name.setText(values.get("name", ""))
        self.f_freq.setText(SF.fmt_khz(int(values["hz"])))
        self.f_freq.setStyleSheet("")
        i = self.f_mode.findData(values.get("mode"))
        self.f_mode.setCurrentIndex(max(0, i))
        self.f_bw.setValue(int(values.get("bw") or 0))
        i = self.f_group.findData(values.get("group", "Other"))
        self.f_group.setCurrentIndex(max(0, i))
        self.f_note.setText(values.get("note", ""))
        self.form.show()
        self.f_name.setFocus()
        self.f_name.selectAll()

    def edit_entry(self, e: dict | None):
        if e is not None:
            self._open_form(e, e)

    def _form_current(self):
        """Take what the receiver is on now: frequency, mode and bandwidth."""
        self.f_freq.setText(SF.fmt_khz(int(self.eng.vfo)))
        self.f_mode.setCurrentIndex(max(0, self.f_mode.findData(self.mode)))
        self.f_bw.setValue(int(self.eng.demod.bw))

    def _close_form(self):
        self.form.hide()
        self._editing = None

    def _form_save(self):
        hz = parse_freq(self.f_freq.text())
        if not hz:
            self.f_freq.setStyleSheet(f"QLineEdit {{ border: 1px solid {S.RED}; }}")
            self.f_freq.setFocus()
            return
        mode = self.f_mode.currentData()
        name = self.f_name.text().strip()
        if not name:                                     # left empty: band + mode, as before
            from modules.band_colors import band_of_khz
            b = band_of_khz(hz / 1000)
            name = f"{b} {mode}".strip() if b else f"{_fmt_hz(hz)} {mode}"
        vals = {"name": name, "hz": int(hz), "mode": mode, "bw": int(self.f_bw.value()),
                "group": self.f_group.currentData(), "note": self.f_note.text().strip()}
        e = self._editing
        if e is None:
            e = dict(vals)
            self.entries.append(e)
        else:
            e.update(vals)
        SF.save(self.entries)
        self._close_form()
        self.search.clear()
        self._filter()
        if e in self._shown:
            row = self._shown.index(e)
            self.table.selectRow(row)
            self.table.scrollTo(self.fmodel.index(row, 0))

    def _selected(self) -> dict | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if rows and 0 <= rows[0].row() < len(self._shown):
            return self._shown[rows[0].row()]
        return None

    def _sync_row_btns(self):
        on = self._selected() is not None
        self.edit_btn.setEnabled(on)
        self.del_btn.setEnabled(on)
        if not on:
            self._disarm_delete()

    def _delete_clicked(self):
        """🗑: the first click arms it (red, 3 s), the second deletes the selected frequency."""
        e = self._selected()
        if e is None:
            return
        if self._del_armed is e:
            self._disarm_delete()
            if self._editing is e:
                self._close_form()
            self._delete(e)
            return
        self._del_armed = e
        self.del_btn.setText(t("sdr.del_confirm"))
        self.del_btn.setStyleSheet(self._del_qss + f"QPushButton {{ color: {S.RED}; border-color: {S.RED}; }}")
        self._del_timer.start()

    def _disarm_delete(self):
        if self._del_armed is None:
            return
        self._del_armed = None
        self.del_btn.setText(t("sdr.del"))
        self.del_btn.setStyleSheet(self._del_qss)

    # ── sorting and markers ──
    def _sort_key(self) -> tuple[str, bool]:
        v = str(getattr(self.cfg, "sdr_freq_sort", "freq") or "freq")
        key = v.lstrip("-")
        return (key if key in SORT_KEYS else "freq"), v.startswith("-")

    def _sort_clicked(self, col: int):
        key = FreqModel.COLS[col]
        cur, rev = self._sort_key()
        rev = (not rev) if key == cur else False
        self.cfg.sdr_freq_sort = ("-" if rev else "") + key
        save_config(self.cfg)
        self._filter()

    def _markers_toggled(self, on: bool):
        self.cfg.sdr_markers = bool(on)
        save_config(self.cfg)
        self._refresh_markers()

    def _refresh_markers(self):
        if not hasattr(self, "pano"):
            return
        if not getattr(self.cfg, "sdr_markers", True):
            self.pano.markers = []
        else:
            from modules.band_colors import band_of_khz, band_color
            out = []
            for e in self.entries:
                b = band_of_khz(e["hz"] / 1000)
                out.append((int(e["hz"]), e["name"], band_color(b) if b else S.CYAN_LIGHT, e))
            self.pano.markers = out
        self.pano.update()

    def _row_menu(self, pos):
        ix = self.table.indexAt(pos)
        if not ix.isValid():
            return
        e = self._shown[ix.row()]
        m = _menu(self)
        m.addAction(t("sdr.m.tune"), lambda: self.tune_entry(e))
        m.addAction(t("sdr.m.edit"), lambda: self.edit_entry(e))
        m.addAction(t("sdr.m.rename"), lambda: self.table.edit(self.fmodel.index(ix.row(), 0)))
        m.addAction(t("sdr.m.update"), lambda: self._update_entry(e))
        g = m.addMenu(t("sdr.m.group"))
        for grp in SF.GROUPS:
            a = g.addAction(t(f"sdr.group.{grp}"), lambda gg=grp: self._set_group(e, gg))
            a.setCheckable(True)
            a.setChecked(e["group"] == grp)
        m.addSeparator()
        m.addAction(t("sdr.m.delete"), lambda: self._delete(e))
        m.exec(self.table.viewport().mapToGlobal(pos))

    def _update_entry(self, e: dict):
        e.update(hz=int(self.eng.vfo), mode=self.mode, bw=int(self.eng.demod.bw))
        SF.save(self.entries)
        self._filter()

    def _set_group(self, e: dict, grp: str):
        e["group"] = grp
        SF.save(self.entries)
        self._filter()

    def _delete(self, e: dict):
        self.entries = [x for x in self.entries if x is not e]
        SF.save(self.entries)
        self._filter()
