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
    newest lines at the bottom. An orange line marks where the picture is being written.
    With clickable on, a click reports where in the picture's width it landed (0..1)."""

    clicked_x = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._img: QImage | None = None
        self._fit = True
        self._scan = -1                                # line being written (-1: none)
        self._empty = ""
        self._target = QRectF()
        self.clickable = False

    def set_clickable(self, on: bool, tip: str = ""):
        self.clickable = on
        self.setCursor(Qt.CursorShape.CrossCursor if on else Qt.CursorShape.ArrowCursor)
        self.setToolTip(tip if on else "")

    def mousePressEvent(self, ev):
        r = self._target
        if self.clickable and self._img is not None and r.width() > 0:
            x = ev.position().x()
            if r.left() <= x <= r.right():
                self.clicked_x.emit((x - r.left()) / r.width())
                return
        super().mousePressEvent(ev)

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
        if self._fit:
            s = min(W / iw, H / ih)
            dw, dh = iw * s, ih * s
            target = QRectF(6 + (W - dw) / 2, 6 + (H - dh) / 2, dw, dh)
            src = QRectF(0, 0, iw, ih)
        elif ih * s <= H:                              # long picture: builds from the top down
            target = QRectF(6, 6, W, ih * s)
            src = QRectF(0, 0, iw, ih)
        else:                                          # too tall: the newest lines, at the bottom
            vis = H / s
            target = QRectF(6, 6, W, H)
            src = QRectF(0, ih - vis, iw, vis)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self._target = target
        p.drawImage(target, self._img, src)
        if 0 < self._scan <= ih:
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
    start_clicked = Signal()
    stop_clicked = Signal()
    open_clicked = Signal()
    folder_clicked = Signal()
    lpm_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.kind = "SSTV"
        self._level = None
        self._result = None
        self._source = ""                              # "" = live, else the recording's name
        self._status: dict | None = None               # WEFAX: what the signal looks like now
        self._forced = False                           # WEFAX: started by hand
        self._shift = 0.0                              # WEFAX: line start set by a click (share of the width)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(14)

        left = QVBoxLayout()
        left.setSpacing(8)
        self.view = ImageView()
        self.view.clicked_x.connect(self._set_line_start)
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
        self.start_btn = _button(t("img.start"))
        self.start_btn.setToolTip(t("img.start_tip"))
        self.start_btn.clicked.connect(lambda: (self.stop_clicked if self._forced else self.start_clicked).emit())
        self.open_btn = _button(t("img.open"))
        self.open_btn.setToolTip(t("img.open_tip"))
        self.open_btn.clicked.connect(self.open_clicked.emit)
        self.folder_btn = _button(t("img.folder"))
        self.folder_btn.setToolTip(t("img.folder_tip"))
        self.folder_btn.clicked.connect(self.folder_clicked.emit)
        for b in (self.save_btn, self.start_btn, self.restart_btn, self.open_btn, self.folder_btn):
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
        self._status, self._forced, self._shift = None, False, 0.0
        self._sync_start_btn()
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
        self._status, self._shift = None, 0.0
        self.saved.setText("")
        self._show(None, 0.0)

    def show_snapshot(self, snap):
        if snap.kind != self.kind or self._source:
            return                                     # a recording is on screen: leave it
        self._status = getattr(snap, "status", None)
        f = bool(getattr(snap, "forced", False))
        want = getattr(self, "_expect_forced", None)   # Start/Stop just pressed: older snapshots don't count
        if want is None or f == want:
            self._expect_forced = None
            self.set_forced(f)
        if snap.complete:
            return                                     # the finished picture came with done: keep it
        self._show(snap.result, snap.started)

    def status(self) -> dict | None:
        return self._status

    def set_forced(self, on: bool):
        """Start pressed (on) or stopped: the button becomes Stop / Start."""
        if on != self._forced:
            self._shift = 0.0
        self._forced = bool(on)
        self._sync_start_btn()

    def _sync_start_btn(self):
        on = self._forced
        self.start_btn.setText(t("img.stop") if on else t("img.start"))
        self.start_btn.setToolTip(t(f"img.{'stop' if on else 'start'}_tip" + ("_sstv" if self.kind == "SSTV" else "")))

    # ── WEFAX line start by a click ──
    def _set_line_start(self, frac: float):
        if self.kind != "WEFAX" or self._result is None:
            return
        self._shift = (self._shift + frac) % 1.0
        self._show(self._result, getattr(self, "_started", 0.0))

    def shifted(self, img: np.ndarray | None) -> np.ndarray | None:
        """The picture with the line start the user clicked (WEFAX), for showing and saving."""
        if img is None or not self._shift or self.kind != "WEFAX":
            return img
        return np.roll(img, -int(round(self._shift * img.shape[1])), axis=1)

    def show_done(self, snap, name: str):
        self._show(snap.result, snap.started)
        self.set_forced(False)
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

    def current_result(self):
        return self._result

    def _show(self, res, started: float):
        self._result = res
        self._started = started
        kind = self.kind
        img = self.shifted(image_of(kind, res))
        n, total = lines_of(kind, res)
        self.view.set_empty_text(t(f"img.wait.{kind}"))
        scan = n if (kind == "SSTV" and total and n < total) else -1
        if kind == "WEFAX" and n and not self._source and res is not None and not res.stopped:
            scan = n                                   # WEFAX: orange line under the newest line
        self.view.set_image(to_qimage(img) if n else None, kind == "SSTV", scan)
        self._frac = (n / total) if total else 0.0
        self.bar.setVisible(bool(total))
        self.bar.update()
        if self._source:
            self.prog.setText(t("img.file", name=self._source))
        elif not n:
            self.prog.setText(t("img.s.forced") if self._forced else t("img.state.wait"))
        else:
            self.prog.setText(t("img.prog", n=n, total=total) if total else t("img.prog_open", n=n))
        self.save_btn.setEnabled(bool(n))
        manual = kind == "WEFAX" and bool(n) and res is not None and not res.phased and not self._source
        self.view.set_clickable(manual, t("img.click_tip"))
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
            if kind == "WEFAX" and not self._source:
                st = self._status or {}
                state = self._state_text(st, False)
                if self._forced:
                    self.sub.setText(t("img.sub.WEFAX_forced_wait"))
                elif state == "midway":
                    self.sub.setText(t("img.sub.WEFAX_midway"))
                rows = [(t("img.p.state"), t(f"img.s.{state}"),
                         ok if state in ("start", "forced") else warn if state == "midway" else mute)]
                rows += self._signal_rows(st)
            elif kind == "SSTV" and not self._source:
                st = self._status or {}
                state = self._sstv_state(st)
                if self._forced and state != "header":
                    state = "forced"
                    self.sub.setText(t("img.sub.SSTV_forced_wait"))
                elif state == "sstv_midway":
                    self.sub.setText(t("img.sub.SSTV_midway", mode=st.get("mode") or "SSTV"))
                elif state == "header":
                    self.sub.setText(t("img.sub.SSTV_header"))
                rows = [(t("img.p.state"), t(f"img.s.{state}"),
                         ok if state in ("header", "forced") else warn if state == "sstv_midway" else mute)]
                rows += self._sstv_rows(st)
        elif kind == "SSTV":
            m = res.mode
            self.head.setText(f"SSTV · {m.name}")
            vis = getattr(res, "vis_heard", True)
            self.sub.setText(t("img.sub.SSTV" if vis else "img.sub.SSTV_forced", vis=m.vis, w=m.width, h=m.height))
            q = res.sync_found
            rows = [(t("img.p.mode"), m.name, txt), (t("img.p.vis"), f"{m.vis} ✓" if vis else t("img.v.by_rhythm"), ok if vis else warn),
                    (t("img.p.res"), f"{m.width} × {m.height}", txt),
                    (t("img.p.line"), f"{1000 * m.group_s / m.lines_per_group:.1f} ms", txt),
                    (t("img.p.lines"), f"{n} / {total}", txt),
                    (t("img.p.sync"), f"{100 * q:.0f} %", ok if q >= 0.8 else warn),
                    (t("img.p.slant"), slant_txt, slant_col)]
            if not self._source:
                rows += [r for r in self._sstv_rows(self._status or {})
                         if r[0] not in (t("img.p.rhythm"), t("img.p.sstv"))]
        elif kind == "WEFAX":
            self.head.setText(f"WEFAX · {res.lpm} lpm, IOC {res.ioc}")
            self.sub.setText(t("img.sub.WEFAX_ph" if res.phased else
                               "img.sub.WEFAX_forced" if self._forced else "img.sub.WEFAX_guess"))
            rows = [(t("img.p.speed"), t("img.v.lpm", n=res.lpm), txt),
                    (t("img.p.ioc"), f"{res.ioc} ({res.gray.shape[1]} px)", txt),
                    (t("img.p.phasing"), t("img.v.found") if res.phased else t("img.v.guessed"),
                     ok if res.phased else warn),
                    (t("img.p.lines"), str(n), txt),
                    (t("img.p.slant"), slant_txt, slant_col),
                    (t("img.p.stop"), t("img.v.heard") if res.stopped else t("img.v.not_yet"),
                     ok if res.stopped else mute)]
            if not self._source:
                rows += [r for r in self._signal_rows(self._status or {}) if r[0] != t("img.p.rhythm")]
        if rows:
            if not self._source and n:
                rows.append((t("img.p.started"), when, txt))
            if self._level is not None and not self._source:
                rows.append((t("img.p.signal"), f"{self._level:.0f} dBFS", txt))
        self._set_rows(rows)

    @staticmethod
    def _state_text(st: dict, receiving: bool) -> str:
        if receiving:
            return "receiving"
        if st.get("tone") == "start":
            return "start"
        if st.get("tone") == "stop":
            return "stop"
        if st.get("fax", 0) >= 0.5:
            return "midway"
        return "nofax" if st else "listen"

    @staticmethod
    def _sstv_state(st: dict) -> str:
        if not st:
            return "listen"
        if st.get("tone") == "header":
            return "header"
        if st.get("sstv", 0) >= 0.5:
            return "sstv_midway"
        return "nosstv"

    @staticmethod
    def _tuning_row(off) -> tuple[str, str, str] | None:
        if off is None:
            return None
        o = int(round(off / 10.0) * 10)
        s_off = f"{o:+d}"
        if abs(o) <= 30:
            return t("img.p.tuning"), t("img.v.tune_ok", off=s_off), S.GREEN
        key = "img.v.tune_up" if o > 0 else "img.v.tune_down"
        return t("img.p.tuning"), t(key, off=s_off, hz=abs(o)), S.AMBER

    def _sstv_rows(self, st: dict) -> list[tuple[str, str, str]]:
        """SSTV: is it SSTV, where the sync sits, the span of the picture tones, the tuning, the mode by rhythm."""
        ok, txt, warn, mute = S.GREEN, S.TEXT, S.AMBER, S.MUTED
        if not st:
            return []
        q = st.get("sstv", 0.0)
        pct = int(round(100 * q))
        rows = [(t("img.p.sstv"), t("img.v.fax_pct", pct=pct) if q >= 0.5 else
                 t("img.v.weak", pct=pct) if q > 0.15 else t("img.v.none"),
                 ok if q >= 0.5 else warn if q > 0.15 else mute)]
        if st.get("sync"):
            rows.append((t("img.p.sync_hz"), f"{st['sync']:.0f} Hz", txt))
        if st.get("black") and st.get("white"):
            rows.append((t("img.p.tones"), f"{st['black']:.0f} … {st['white']:.0f} Hz", txt))
        tr = self._tuning_row(st.get("offset"))
        if tr:
            rows.append(tr)
        m, rh = st.get("mode"), st.get("rhythm", 0.0)
        rows.append((t("img.p.rhythm"), t("img.v.rhythm_mode", mode=m, pct=int(round(100 * rh))) if m else "—",
                     ok if m and rh >= 0.4 else txt if m else mute))
        return rows

    def _signal_rows(self, st: dict) -> list[tuple[str, str, str]]:
        """What the signal looks like: is it fax, where black and white sit, the tuning, the rhythm."""
        ok, txt, warn, mute = S.GREEN, S.TEXT, S.AMBER, S.MUTED
        if not st:
            return []
        fax = st.get("fax", 0.0)
        pct = int(round(100 * fax))
        rows = [(t("img.p.fax"), t("img.v.fax_pct", pct=pct) if fax >= 0.5 else
                 t("img.v.weak", pct=pct) if fax > 0.15 else t("img.v.none"),
                 ok if fax >= 0.5 else warn if fax > 0.15 else mute)]
        b, w = st.get("black"), st.get("white")
        if b or w:
            rows.append((t("img.p.bw"), f"{b:.0f} / {w:.0f} Hz" if b and w else
                         f"{b:.0f} / — Hz" if b else f"— / {w:.0f} Hz", txt))
        off = st.get("offset")
        if off is not None:
            o = int(round(off / 10.0) * 10)
            s_off = f"{o:+d}"
            if abs(o) <= 30:
                rows.append((t("img.p.tuning"), t("img.v.tune_ok", off=s_off), ok))
            else:
                key = "img.v.tune_up" if o > 0 else "img.v.tune_down"
                rows.append((t("img.p.tuning"), t(key, off=s_off, hz=abs(o)), warn))
        lpm, rh = st.get("lpm"), st.get("rhythm", 0.0)
        rows.append((t("img.p.rhythm"), t("img.v.rhythm", lpm=lpm, pct=int(round(100 * rh))) if lpm else "—",
                     ok if lpm and rh >= 0.4 else txt if lpm else mute))
        return rows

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
