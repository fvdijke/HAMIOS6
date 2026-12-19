"""Picture modes in the decoder window (SSTV, WEFAX): the picture as it grows, and next to it
what is being decoded with all its parameters. Beta, like the rest of the decoder."""

from __future__ import annotations

import datetime as _dt

import numpy as np
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from modules.imaging.live import image_of, lines_of

from . import style as S
from .glass import label
from .strings import t

LPM_CHOICES = (0, 60, 90, 120, 180, 240)          # 0 = auto


def to_qimage(img: np.ndarray | None) -> QImage | None:
    if img is None or img.size == 0:
        return None
    a = np.ascontiguousarray(img, dtype=np.uint8)
    h, w = a.shape[:2]
    if a.ndim == 3:
        q = QImage(a.data, w, h, 3 * w, QImage.Format.Format_RGB888)
    else:
        q = QImage(a.data, w, h, w, QImage.Format.Format_Grayscale8)
    return q.copy()                                   # own the pixels: the array may go away


class ImageView(QWidget):
    """The picture. SSTV fits as a whole; long pictures (WEFAX) fill the width and show the
    newest lines at the bottom. An orange line marks where the picture is being written."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._img: QImage | None = None
        self._fit = True
        self._scan = -1                                # line being written (-1: none)
        self._empty = ""

    def set_image(self, img: QImage | None, fit_whole: bool, scan_line: int = -1):
        self._img, self._fit, self._scan = img, fit_whole, scan_line
        self.update()

    def set_empty_text(self, text: str):
        self._empty = text
        self.update()

    def image(self) -> QImage | None:
        return self._img

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.setBrush(QColor(7, 11, 16))
        p.drawRoundedRect(r, 10, 10)
        if self._img is None or self._img.isNull():
            p.setPen(QColor(S.MUTED))
            p.setFont(S.ui_font(13))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._empty)
            return
        W, H = self.width() - 12, self.height() - 12
        iw, ih = self._img.width(), self._img.height()
        s = W / iw
        if self._fit or ih * s <= H:
            s = min(W / iw, H / ih)
            dw, dh = iw * s, ih * s
            target = QRectF(6 + (W - dw) / 2, 6 + (H - dh) / 2, dw, dh)
            src = QRectF(0, 0, iw, ih)
        else:                                          # too tall: the newest lines, at the bottom
            vis = H / s
            target = QRectF(6, 6, W, H)
            src = QRectF(0, ih - vis, iw, vis)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(target, self._img, src)
        if 0 < self._scan < ih:
            y = target.top() + (self._scan - src.top()) * target.height() / src.height()
            p.setPen(QPen(QColor(S.ACCENT), 2))
            p.drawLine(int(target.left()), int(y), int(target.right()), int(y))


def _button(text: str, primary: bool = False) -> QPushButton:
    b = QPushButton(text)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFixedHeight(36)
    b.setFont(S.ui_font(12, QFont.Weight.DemiBold))
    if primary:
        b.setStyleSheet(f"QPushButton {{ color: {S.ACCENT_INK}; background: {S.ACCENT}; border: 1px solid {S.ACCENT};"
                        " border-radius: 9px; padding: 0 14px; } QPushButton:hover { background: #ffb24d; }"
                        " QPushButton:disabled { background: rgba(255,154,31,0.3); border-color: transparent; }")
    else:
        b.setStyleSheet(f"QPushButton {{ color: {S.TEXT}; background: transparent; border: 1px solid"
                        " rgba(255,255,255,0.18); border-radius: 9px; padding: 0 14px; }"
                        f"QPushButton:hover {{ border-color: {S.CYAN}; }}")
    return b


class ImagePane(QWidget):
    save_clicked = Signal()
    restart_clicked = Signal()
    open_clicked = Signal()
    folder_clicked = Signal()
    lpm_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.kind = "SSTV"
        self._level = None
        self._result = None
        self._source = ""                              # "" = live, else the recording's name
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(14)

        left = QVBoxLayout()
        left.setSpacing(8)
        self.view = ImageView()
        left.addWidget(self.view, 1)
        prow = QHBoxLayout()
        self.bar = QWidget()
        self.bar.setFixedHeight(8)
        self.bar.setObjectName("bar")
        self._frac = 0.0
        self.bar.paintEvent = self._paint_bar
        prow.addWidget(self.bar, 1)
        self.prog = label("", S.mono_font(12), S.TEXT_2)
        self.prog.setMinimumWidth(170)
        self.prog.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        prow.addWidget(self.prog)
        left.addLayout(prow)
        brow = QHBoxLayout()
        brow.setSpacing(8)
        self.save_btn = _button(t("img.save"), primary=True)
        self.save_btn.setToolTip(t("img.save_tip"))
        self.save_btn.clicked.connect(self.save_clicked.emit)
        self.restart_btn = _button(t("img.restart"))
        self.restart_btn.setToolTip(t("img.restart_tip"))
        self.restart_btn.clicked.connect(self.restart_clicked.emit)
        self.open_btn = _button(t("img.open"))
        self.open_btn.setToolTip(t("img.open_tip"))
        self.open_btn.clicked.connect(self.open_clicked.emit)
        self.folder_btn = _button(t("img.folder"))
        self.folder_btn.setToolTip(t("img.folder_tip"))
        self.folder_btn.clicked.connect(self.folder_clicked.emit)
        for b in (self.save_btn, self.restart_btn, self.open_btn, self.folder_btn):
            brow.addWidget(b)
        brow.addStretch(1)
        self.saved = label("", S.ui_font(12), S.GREEN)
        brow.addWidget(self.saved)
        left.addLayout(brow)
        h.addLayout(left, 3)

        card = QWidget()
        card.setObjectName("imgcard")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        card.setStyleSheet("QWidget#imgcard { background: rgba(255,255,255,0.03);"
                           " border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; }")
        card.setMinimumWidth(300)
        card.setMaximumWidth(380)
        cv = QVBoxLayout(card)
        cv.setContentsMargins(16, 14, 16, 14)
        cv.setSpacing(8)
        cap = label(t("img.what"), S.ui_font(10, QFont.Weight.DemiBold), S.MUTED)
        cv.addWidget(cap)
        self.head = label("", S.display_font(20), S.ACCENT)
        self.head.setWordWrap(True)
        cv.addWidget(self.head)
        self.sub = label("", S.ui_font(12), S.TEXT_2)
        self.sub.setWordWrap(True)
        cv.addWidget(self.sub)
        lrow = QHBoxLayout()
        self.lpm_lbl = label(t("img.lpm"), S.ui_font(12), S.MUTED)
        lrow.addWidget(self.lpm_lbl)
        self.lpm = QComboBox()
        for n in LPM_CHOICES:
            self.lpm.addItem(t("img.lpm_auto") if n == 0 else t("img.v.lpm", n=n), n)
        self.lpm.setToolTip(t("img.lpm_tip"))
        self.lpm.activated.connect(lambda _i: self.lpm_changed.emit(int(self.lpm.currentData() or 0)))
        lrow.addWidget(self.lpm)
        lrow.addStretch(1)
        cv.addLayout(lrow)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(7)
        self.grid.setColumnStretch(1, 1)
        cv.addLayout(self.grid)
        self._rows: list[tuple[QLabel, QLabel]] = []
        cv.addStretch(1)
        self.hint = label("", S.ui_font(11), S.MUTED)
        self.hint.setWordWrap(True)
        cv.addWidget(self.hint)
        h.addWidget(card, 0)
        self.set_kind("SSTV")

    # ── progress bar ──
    def _paint_bar(self, _ev):
        p = QPainter(self.bar)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.bar.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 20))
        p.drawRoundedRect(r, 4, 4)
        if self._frac > 0:
            p.setBrush(QColor(S.ACCENT))
            p.drawRoundedRect(QRectF(r.left(), r.top(), r.width() * min(1.0, self._frac), r.height()), 4, 4)

    # ── state ──
    def set_kind(self, kind: str, lpm: int = 0):
        self.kind = kind
        self._result = None
        self._source = ""
        is_fax = kind == "WEFAX"
        self.lpm_lbl.setVisible(is_fax)
        self.lpm.setVisible(is_fax)
        i = self.lpm.findData(int(lpm or 0))
        self.lpm.setCurrentIndex(max(0, i))
        self.hint.setText(t(f"img.hint.{kind}"))
        self.saved.setText("")
        self._show(None, 0.0)

    def set_level(self, db: float):
        self._level = db

    def clear(self):
        self._result = None
        self._source = ""
        self.saved.setText("")
        self._show(None, 0.0)

    def show_snapshot(self, snap):
        if snap.kind != self.kind or self._source:
            return                                     # a recording is on screen: leave it
        if snap.complete:
            return                                     # the finished picture came with done: keep it
        self._show(snap.result, snap.started)

    def show_done(self, snap, name: str):
        self._show(snap.result, snap.started)
        self.saved.setText(t("img.auto_saved", name=name))

    def show_file(self, res, name: str):
        self._source = name
        self._show(res, 0.0)
        if res is None:
            self.head.setText(t("img.file_fail", name=name))

    def show_decoding(self, name: str):
        self._source = name
        self.saved.setText("")
        self.view.set_image(None, True)
        self.view.set_empty_text(t("img.decoding", name=name))

    def current_image(self) -> np.ndarray | None:
        return image_of(self.kind, self._result)

    def current_result(self):
        return self._result

    def _show(self, res, started: float):
        self._result = res
        kind = self.kind
        img = image_of(kind, res)
        n, total = lines_of(kind, res)
        self.view.set_empty_text(t(f"img.wait.{kind}"))
        scan = n if (kind == "SSTV" and total and n < total) else -1
        self.view.set_image(to_qimage(img) if n else None, kind == "SSTV", scan)
        self._frac = (n / total) if total else 0.0
        self.bar.setVisible(bool(total))
        self.bar.update()
        if self._source:
            self.prog.setText(t("img.file", name=self._source))
        elif not n:
            self.prog.setText(t("img.state.wait"))
        else:
            self.prog.setText(t("img.prog", n=n, total=total) if total else t("img.prog_open", n=n))
        self.save_btn.setEnabled(bool(n))
        self._fill(res, started, n, total)

    def _fill(self, res, started: float, n: int, total):
        kind = self.kind
        ok, txt, warn, mute = S.GREEN, S.TEXT, S.AMBER, S.MUTED
        rows: list[tuple[str, str, str]] = []
        when = (_dt.datetime.fromtimestamp(started, _dt.timezone.utc).strftime("%H:%M:%S UTC")
                if started else "—")
        slant = getattr(res, "slant_ppm", 0.0) if res is not None else 0.0
        slant_txt = t("img.v.corrected", ppm=f"{slant:+.0f}")
        slant_col = warn if abs(slant) >= 50 else txt
        if res is None or not n:
            self.head.setText(t(f"img.title.{kind}"))
            self.sub.setText(t(f"img.wait.{kind}"))
        elif kind == "SSTV":
            m = res.mode
            self.head.setText(f"SSTV · {m.name}")
            self.sub.setText(t("img.sub.SSTV", vis=m.vis, w=m.width, h=m.height))
            q = res.sync_found
            rows = [(t("img.p.mode"), m.name, txt), (t("img.p.vis"), f"{m.vis} ✓", ok),
                    (t("img.p.res"), f"{m.width} × {m.height}", txt),
                    (t("img.p.line"), f"{1000 * m.group_s / m.lines_per_group:.1f} ms", txt),
                    (t("img.p.lines"), f"{n} / {total}", txt),
                    (t("img.p.sync"), f"{100 * q:.0f} %", ok if q >= 0.8 else warn),
                    (t("img.p.slant"), slant_txt, slant_col)]
        elif kind == "WEFAX":
            self.head.setText(f"WEFAX · {res.lpm} lpm, IOC {res.ioc}")
            self.sub.setText(t("img.sub.WEFAX_ph" if res.phased else "img.sub.WEFAX_guess"))
            rows = [(t("img.p.speed"), t("img.v.lpm", n=res.lpm), txt),
                    (t("img.p.ioc"), f"{res.ioc} ({res.gray.shape[1]} px)", txt),
                    (t("img.p.phasing"), t("img.v.found") if res.phased else t("img.v.guessed"),
                     ok if res.phased else warn),
                    (t("img.p.lines"), str(n), txt),
                    (t("img.p.slant"), slant_txt, slant_col),
                    (t("img.p.stop"), t("img.v.heard") if res.stopped else t("img.v.not_yet"),
                     ok if res.stopped else mute)]
        if rows:
            if not self._source:
                rows.append((t("img.p.started"), when, txt))
            if self._level is not None and not self._source:
                rows.append((t("img.p.signal"), f"{self._level:.0f} dBFS", txt))
        self._set_rows(rows)

    def _set_rows(self, rows):
        while len(self._rows) < len(rows):
            i = len(self._rows)
            k = label("", S.ui_font(12), S.MUTED)
            v = label("", S.mono_font(12), S.TEXT)
            v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.grid.addWidget(k, i, 0)
            self.grid.addWidget(v, i, 1)
            self._rows.append((k, v))
        for i, (k, v) in enumerate(self._rows):
            if i < len(rows):
                key, val, col = rows[i]
                k.setText(key)
                v.setText(val)
                v.setStyleSheet(f"color: {col};")
                k.show()
                v.show()
            else:
                k.hide()
                v.hide()

    def param_text(self) -> dict:
        """What the card shows, for tests: {key: value}."""
        return {k.text(): v.text() for k, v in self._rows if not k.isHidden()}
