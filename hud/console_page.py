"""
HAMIOS 6 — Console view: de radio en wat je er nu mee kunt werken.

  boven     radiopaneel: VFO, band- en modeknoppen, stappen, frequentie intypen
  links     Workable now: DX-spots gerangschikt op de kans vanaf de QTH
  midden    Beam view: de v5-azimutale kaart (richting, rotor draait mee)
  rechts    geselecteerd station: richting, afstand, kans nu en de komende
            uren; afstemmen, rotor draaien, op de watchlist zetten

Alles wat de radio aanstuurt loopt via CatController / Core.tune, net als de
CAT-balk op de andere schermen. De CAT-terminal (v5) zit onder de dockknop.
"""

from __future__ import annotations

import datetime as _dt

from PySide6.QtCore import Qt, QTimer, Signal, QRectF
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
                               QPushButton, QLineEdit, QFrame, QSizePolicy)

from modules.config import save_config
from modules.i18n import tr

from . import console_model as CM
from . import style as S
from .bands import BANDS as HAM_BANDS, band_of, format_freq
from .dock import PanelButton
from .glass import GlassPanel, caps_label, label
from .strings import t

_BTN_QSS = (f"QPushButton {{ color: {S.TEXT_2}; background: rgba(255,255,255,0.04);"
            f" border: 1px solid rgba(255,255,255,0.10); border-radius: 8px; }}"
            f"QPushButton:hover {{ border-color: {S.ACCENT}; color: {S.TEXT}; }}"
            f"QPushButton:checked {{ color: {S.ACCENT}; border-color: {S.ACCENT};"
            f" background: rgba(255,154,31,0.16); }}"
            f"QPushButton:disabled {{ color: rgba(255,255,255,0.25); border-color: rgba(255,255,255,0.05); }}")
_PRIMARY_QSS = (f"QPushButton {{ color: {S.ACCENT_INK}; background: {S.ACCENT}; border: none;"
                f" border-radius: 10px; font-weight: 700; }}"
                f"QPushButton:disabled {{ background: rgba(255,154,31,0.25); color: rgba(0,0,0,0.5); }}")


def _btn(text: str, w: int = 0, h: int = 32, checkable=False) -> QPushButton:
    b = QPushButton(text)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFont(S.mono_font(12))
    b.setFixedHeight(h)
    if w:
        b.setFixedWidth(w)
    b.setCheckable(checkable)
    b.setStyleSheet(_BTN_QSS)
    return b


# ══════════════════════════════════════════════════════════════════════════════
class _SMeter(QWidget):
    """30 segmenten zoals de mock-up: tot S9 cyaan, daarboven oranje."""
    SEGS = 30

    def __init__(self, parent=None):
        super().__init__(parent)
        self.frac = 0.0
        self.active = False
        self.setFixedHeight(14)

    def set_value(self, frac):
        self.active = frac is not None
        self.frac = max(0.0, min(1.0, frac or 0.0))
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        n = self.SEGS
        gap = 2
        w = (self.width() - gap * (n - 1)) / n
        lit = round(self.frac * n)
        s9 = round(128 / 255 * n)
        for i in range(n):
            if self.active and i < lit:
                col = QColor(S.CYAN if i < s9 else S.ACCENT)
            else:
                col = QColor(255, 255, 255, 20)
            p.fillRect(QRectF(i * (w + gap), 0, w, self.height()), col)


class _MeterBar(QWidget):
    def __init__(self, color: str, parent=None):
        super().__init__(parent)
        self.color = QColor(color)
        self.frac = 0.0
        self.setFixedHeight(4)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 20))
        p.drawRoundedRect(r, 2, 2)
        if self.frac > 0:
            p.setBrush(self.color)
            p.drawRoundedRect(QRectF(r.left(), r.top(), r.width() * self.frac, r.height()), 2, 2)


class _MeterCard(QWidget):
    """Klein vak: naam, waarde en een dun balkje (PWR / SWR / ALC)."""

    def __init__(self, name: str, color: str, parent=None):
        super().__init__(parent)
        self.setObjectName("meter")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QWidget#meter { background: rgba(255,255,255,0.04);"
                           " border: 1px solid rgba(255,255,255,0.06); border-radius: 8px; }")
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 6, 10, 8)
        v.setSpacing(6)
        row = QHBoxLayout()
        row.addWidget(label(name, S.ui_font(11), S.MUTED))
        row.addStretch(1)
        self.val = label("—", S.mono_font(12), S.TEXT)
        row.addWidget(self.val)
        v.addLayout(row)
        self.bar = _MeterBar(color)
        v.addWidget(self.bar)

    def set_value(self, text: str, frac):
        self.val.setText(text)
        self.bar.frac = max(0.0, min(1.0, frac or 0.0))
        self.bar.update()


def _s_text(raw: int) -> str:
    """Yaesu S-meter 0..255 → 'S7' / 'S9+20' (S9 ≈ 128, schaal bij benadering)."""
    if raw <= 128:
        return f"S{round(raw / 128 * 9)}"
    return f"S9+{round((raw - 128) / 127 * 6) * 10}"


class RigPanel(GlassPanel):
    MODES = ["LSB", "USB", "CW", "FT8", "AM", "FM"]
    STEPS = [(-1000, "−1k"), (-100, "−100"), (100, "+100"), (1000, "+1k")]

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core, self._cat = core, core.cat
        self._open: set = set()
        h = QHBoxLayout(self)
        h.setContentsMargins(24, 14, 20, 14)
        h.setSpacing(28)

        # ── VFO ──────────────────────────────────────────────────────────────
        left = QVBoxLayout()
        left.setSpacing(4)
        self.status = label("", S.ui_font(12), S.MUTED)
        self.status.setTextFormat(Qt.TextFormat.RichText)
        self.freq = label("—", S.mono_font(52, QFont.Weight.Bold), S.TEXT)
        self.freq.setTextFormat(Qt.TextFormat.RichText)
        chips = QHBoxLayout()
        chips.setSpacing(8)
        self.chip_mode = label("", S.mono_font(12), S.TEXT_2)
        self.chip_band = label("", S.mono_font(12), S.TEXT_2)
        for c in (self.chip_mode, self.chip_band):
            c.setStyleSheet(f"color: {S.TEXT_2}; background: rgba(255,255,255,0.06); border-radius: 4px; padding: 2px 8px;")
            chips.addWidget(c)
        self.sub = label("", S.mono_font(12), S.MUTED)
        chips.addWidget(self.sub)
        chips.addStretch(1)
        left.addWidget(self.status)
        left.addWidget(self.freq)
        left.addLayout(chips)
        h.addLayout(left)

        # ── meters + bediening ───────────────────────────────────────────────
        mid = QVBoxLayout()
        mid.setSpacing(8)
        srow = QHBoxLayout()
        srow.setSpacing(10)
        srow.addWidget(label("S", S.ui_font(11), S.MUTED))
        self.smeter = _SMeter()
        self.smeter.setToolTip(t("con.meters_tip"))
        srow.addWidget(self.smeter, 1)
        self.s_val = label("—", S.mono_font(13), S.TEXT)
        self.s_val.setFixedWidth(60)
        self.s_val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        srow.addWidget(self.s_val)
        mid.addLayout(srow)
        mrow = QHBoxLayout()
        mrow.setSpacing(10)
        self.m_pwr = _MeterCard("PWR", S.CYAN)
        self.m_swr = _MeterCard("SWR", S.GREEN)
        self.m_alc = _MeterCard("ALC", S.CYAN)
        for m in (self.m_pwr, self.m_swr, self.m_alc):
            m.setToolTip(t("con.meters_tip"))
            mrow.addWidget(m, 1)
        mid.addLayout(mrow)
        ctl = QHBoxLayout()
        ctl.setSpacing(6)
        self.step_btns = []
        for d, txt in self.STEPS:
            b = _btn(txt, 54, h=28)
            b.clicked.connect(lambda _=False, dd=d: self._step(dd))
            ctl.addWidget(b)
            self.step_btns.append(b)
        self.entry = QLineEdit()
        self.entry.setPlaceholderText(t("con.enter"))
        self.entry.setFixedSize(130, 28)
        self.entry.setFont(S.mono_font(12))
        self.entry.setStyleSheet(f"QLineEdit {{ color: {S.TEXT}; background: rgba(255,255,255,0.05);"
                                 f" border: 1px solid rgba(255,255,255,0.12); border-radius: 8px; padding: 0 8px; }}"
                                 f"QLineEdit:focus {{ border-color: {S.ACCENT}; }}")
        self.entry.returnPressed.connect(self._enter)
        ctl.addWidget(self.entry)
        ctl.addSpacing(8)
        self.mode_btns: dict = {}
        for m in self.MODES:
            b = _btn(m, 48, h=28, checkable=True)
            b.clicked.connect(lambda _=False, mm=m: self._set_mode(mm))
            ctl.addWidget(b)
            self.mode_btns[m] = b
        self.msg = label("", S.ui_font(12), S.MUTED)
        ctl.addWidget(self.msg, 1)
        mid.addLayout(ctl)
        h.addLayout(mid, 1)

        # ── RX / TX ──────────────────────────────────────────────────────────
        self.rxtx = QLabel("RX")
        self.rxtx.setFont(S.mono_font(14, QFont.Weight.Bold))
        self.rxtx.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rxtx.setFixedSize(64, 40)
        h.addWidget(self.rxtx, 0, Qt.AlignmentFlag.AlignVCenter)

        # ── banden ───────────────────────────────────────────────────────────
        grid = QGridLayout()
        grid.setSpacing(6)
        self.band_btns: dict = {}
        for i, (name, *_r) in enumerate(HAM_BANDS[:12]):
            b = _btn(name, 50, h=30, checkable=True)
            b.clicked.connect(lambda _=False, n=name: self._band(n))
            grid.addWidget(b, i // 6, i % 6)
            self.band_btns[name] = b
        h.addLayout(grid)

        self._cat.freq_changed.connect(lambda _h: self.refresh())
        self._cat.state_changed.connect(lambda _s: self.refresh())
        self._cat.mode_changed.connect(lambda _m: self.refresh())
        self._cat.meters_changed.connect(self.set_meters)
        core.propagation_updated.connect(self.refresh_open)
        self._msg_timer = QTimer(self)
        self._msg_timer.setSingleShot(True)
        self._msg_timer.timeout.connect(lambda: self.msg.setText(""))
        self.refresh_open()
        self.refresh()

    # ── weergave ─────────────────────────────────────────────────────────────
    def refresh_open(self):
        """Welke banden nu open zijn (≥ 50 %, zelfde model als Banden nu) → lichtblauw."""
        try:
            from modules.panels5 import _prop_now
            cond = _prop_now(self._core.cfg)
            self._open = {b for b, p in cond.band_pct.items() if p >= 50}
        except Exception:
            self._open = set()
        self._style_bands()

    def _style_bands(self):
        cur = self._cat.band
        for name, b in self.band_btns.items():
            b.setChecked(name == cur)
            if name in self._open and name != cur:
                b.setStyleSheet(_BTN_QSS + "QPushButton { color: %s; border-color: rgba(63,208,255,0.35);"
                                " background: rgba(63,208,255,0.08); }" % S.CYAN_LIGHT)
            else:
                b.setStyleSheet(_BTN_QSS)

    def refresh(self):
        cat = self._cat
        online = cat.state == "online"
        for b in self.step_btns + list(self.mode_btns.values()) + list(self.band_btns.values()):
            b.setEnabled(online)
        self.entry.setEnabled(online)
        dot = S.GREEN_DOT if online else S.MUTED
        cfg = self._core.cfg
        port = getattr(cfg, "cat_port", "") or "—"
        state = {"online": t("con.state.online"), "off": t("cat.off"), "connecting": t("cat.connecting"),
                 "offline": t("cat.offline"), "lost": t("cat.lost")}.get(cat.state, "")
        self.status.setText(f"<b style='color:{S.ACCENT}'>VFO A</b>&nbsp;&nbsp;{cat.radio_name or 'CAT'} · {port}"
                            f" · {state}&nbsp;&nbsp;<span style='color:{dot}'>●</span>")
        if online:
            main, rest = format_freq(cat.freq)
            self.freq.setText(f"{main}<span style='color:{S.MUTED}'>{rest}</span>")
            self.sub.setText("MHz")
        else:
            self.freq.setText("—")
            self.sub.setText(t("con.connect_hint"))
        self.chip_mode.setText(cat.mode or t("con.mode_unknown"))
        self.chip_band.setText(cat.band or "—")
        self.chip_mode.setVisible(online)
        self.chip_band.setVisible(online)
        for m, b in self.mode_btns.items():
            b.setChecked(m == cat.mode)
        self._style_bands()
        if not online:
            self.set_meters({})

    def set_meters(self, m: dict):
        s = m.get("s")
        self.smeter.set_value(None if s is None else s / 255)
        self.s_val.setText(_s_text(s) if s is not None else "—")
        pwr, swr, alc = m.get("pwr"), m.get("swr"), m.get("alc")
        self.m_pwr.set_value(f"{pwr} W" if pwr is not None else "—", (pwr or 0) / 100)
        self.m_swr.set_value(("~%.1f" % (1 + swr / 64)) if swr is not None else "—", (swr or 0) / 255)
        self.m_alc.set_value(f"{round((alc or 0) * 100 / 255)}%" if alc is not None else "—", (alc or 0) / 255)
        if not m:
            self.rxtx.setText("RX")
            self.rxtx.setStyleSheet(f"color: {S.MUTED}; background: transparent;"
                                    " border: 1px solid rgba(255,255,255,0.10); border-radius: 10px;")
            return
        tx = bool(m.get("tx"))
        col, bg, bd = (S.RED, "rgba(255,93,93,0.12)", "rgba(255,93,93,0.4)") if tx else \
            (S.GREEN, "rgba(61,220,132,0.10)", "rgba(61,220,132,0.35)")
        self.rxtx.setText("TX" if tx else "RX")
        self.rxtx.setStyleSheet(f"color: {col}; background: {bg}; border: 1px solid {bd}; border-radius: 10px;")

    def _say(self, text: str, ok):
        self.msg.setText(text)
        col = S.GREEN if ok else (S.RED if ok is False else S.MUTED)
        self.msg.setStyleSheet(f"color: {col}; background: transparent;")
        self._msg_timer.start(5000)

    def _step(self, d: int):
        if self._cat.freq:
            self._cat.tune(self._cat.freq + d)

    def _enter(self):
        hz = CM.parse_freq(self.entry.text())
        if hz is None:
            self._say(t("con.bad_freq"), False)
            return
        ok = self._cat.tune(hz)
        self._say(f"{hz / 1e6:.4f} MHz" if ok else t("con.tune_failed"), ok)
        if ok:
            self.entry.clear()

    def _set_mode(self, m: str):
        ok = self._cat.set_mode(m)
        if not ok:
            self._say(t("con.mode_failed", mode=m), False)
        self.refresh()

    def _band(self, name: str):
        hz = self._cat.stack.memory.get(name)
        if hz is None:
            from .bands import default_freq
            hz = default_freq(name)
        self._cat.stack.remember(self._cat.freq)
        self._cat.tune(hz)


class _ChanceBar(QWidget):
    W = 64

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pct = 0
        self.setFixedSize(self.W, 6)

    def set_pct(self, pct: int):
        self.pct = pct
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 20))
        p.drawRoundedRect(self.rect(), 3, 3)
        col = S.ACCENT if self.pct > 60 else (S.CYAN if self.pct > 30 else "#5b6875")
        p.setBrush(QColor(col))
        p.drawRoundedRect(0, 0, int(self.width() * self.pct / 100), self.height(), 3, 3)


class WorkRow(QFrame):
    picked = Signal(object)
    tune = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.w = None
        self.setObjectName("work")
        self.setFixedHeight(40)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 0, 10, 0)
        h.setSpacing(10)
        self.call = label("", S.mono_font(13, QFont.Weight.DemiBold), S.CYAN_LIGHT)
        self.call.setFixedWidth(84)
        self.band = label("", S.mono_font(12), S.TEXT_2)
        self.band.setFixedWidth(40)
        self.info = label("", S.ui_font(12), S.MUTED)
        self.brg = label("", S.mono_font(12), S.TEXT_2)
        self.brg.setFixedWidth(40)
        self.bar = _ChanceBar()
        self.pct = label("", S.mono_font(12), S.TEXT)
        self.pct.setFixedWidth(36)
        for w_ in (self.call, self.band):
            h.addWidget(w_)
        h.addWidget(self.info, 1)
        for w_ in (self.brg, self.bar, self.pct):
            h.addWidget(w_)
        self.set_selected(False)

    def set_item(self, w: CM.Workable):
        self.w = w
        self.call.setText(w.call)
        self.band.setText(w.band)
        self.info.setText(f"{w.entity or ''} · {w.freq_khz:.1f}".strip(" ·"))
        self.brg.setText(f"{w.bearing:.0f}°")
        self.bar.set_pct(w.pct)
        self.pct.setText(f"{w.pct}%")
        self.setToolTip(t("con.row_tip"))

    def set_selected(self, on: bool):
        bg = "rgba(255,154,31,0.12)" if on else "transparent"
        self.setStyleSheet(f"QFrame#work {{ background: {bg}; border-radius: 8px; }}"
                           f"QFrame#work:hover {{ background: rgba(255,255,255,0.05); }}")

    def mousePressEvent(self, ev):
        print(f"console: klik op rij {self.w.call if self.w else '(leeg)'}")   # bèta: in hamios6.log
        if self.w is not None:
            self.picked.emit(self.w)
        super().mousePressEvent(ev)

    def mouseDoubleClickEvent(self, ev):
        if self.w is not None:
            self.tune.emit(self.w)


class WorkablePanel(GlassPanel):
    picked = Signal(object)
    tune = Signal(object)
    MAX = 12

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core = core
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 16, 10, 10)
        v.setSpacing(2)
        head = QHBoxLayout()
        head.setContentsMargins(10, 0, 10, 6)
        head.addWidget(caps_label(t("con.workable")))
        head.addWidget(label(t("con.workable_sub"), S.ui_font(12), S.MUTED), 1)
        v.addLayout(head)
        cols = QHBoxLayout()
        cols.setContentsMargins(10, 0, 10, 6)
        cols.setSpacing(10)
        fh = S.ui_font(11, QFont.Weight.DemiBold)
        fh.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.8)
        for key, wdt in (("con.col.dx", 84), ("con.col.band", 40), ("con.col.info", 0),
                         ("con.col.brg", 40), ("con.col.chance", 0)):
            lb = label(t(key).upper(), fh, S.MUTED)
            if wdt:
                lb.setFixedWidth(wdt)
            cols.addWidget(lb, 1 if key == "con.col.info" else 0)
            if key == "con.col.chance":
                lb.setFixedWidth(_ChanceBar.W + 46)
        v.addLayout(cols)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background: rgba(255,255,255,0.08);")
        v.addWidget(line)
        self.empty = label(t("con.workable_none"), S.ui_font(13), S.MUTED)
        self.empty.setWordWrap(True)
        self.empty.setContentsMargins(10, 10, 10, 0)
        v.addWidget(self.empty)
        self.rows = []
        for _ in range(self.MAX):
            r = WorkRow()
            r.picked.connect(self.picked)
            r.tune.connect(self.tune)
            r.hide()
            v.addWidget(r)
            self.rows.append(r)
        v.addStretch(1)
        self.selected = ""

    def set_items(self, items: list):
        self.empty.setVisible(not items)
        for r, w in zip(self.rows, items + [None] * self.MAX):
            if w is None:
                r.hide()
            else:
                r.set_item(w)
                r.set_selected(w.call == self.selected)
                r.show()

    def select(self, call: str):
        self.selected = call
        for r in self.rows:
            r.set_selected(r.w is not None and r.w.call == call)


class _OutlookBars(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.vals: list[int] = []
        self.setFixedHeight(54)

    def set_values(self, vals):
        self.vals = list(vals)
        self.update()

    def paintEvent(self, _ev):
        if not self.vals:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        n, gap = len(self.vals), 3
        bw = (self.width() - gap * (n - 1)) / n
        for i, v in enumerate(self.vals):
            hgt = max(2, self.height() * v / 100)
            col = S.ACCENT if v > 60 else (S.CYAN if v > 30 else "#33414e")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(col))
            p.drawRoundedRect(QRectF(i * (bw + gap), self.height() - hgt, bw, hgt), 2, 2)


class StationPanel(GlassPanel):
    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core = core
        self.w: CM.Workable | None = None
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)
        v.addWidget(caps_label(t("con.selected")))
        self.call = label("—", S.mono_font(30, QFont.Weight.Bold), S.CYAN_LIGHT)
        self.ent = label(t("con.pick_hint"), S.ui_font(13), S.TEXT_2)
        self.ent.setWordWrap(True)
        v.addWidget(self.call)
        v.addWidget(self.ent)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.facts: dict[str, QLabel] = {}
        for i, key in enumerate(("bearing", "distance", "chance", "freq")):
            box = QWidget()
            box.setObjectName("fact")
            box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            box.setStyleSheet("QWidget#fact { background: rgba(255,255,255,0.04);"
                              " border: 1px solid rgba(255,255,255,0.06); border-radius: 10px; }")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(12, 8, 12, 8)
            bl.setSpacing(2)
            bl.addWidget(label(t(f"con.fact.{key}"), S.ui_font(11), S.MUTED))
            val = label("—", S.mono_font(16, QFont.Weight.DemiBold), S.TEXT)
            bl.addWidget(val)
            self.facts[key] = val
            grid.addWidget(box, i // 2, i % 2)
        v.addLayout(grid)
        v.addWidget(label(t("con.outlook"), S.ui_font(12), S.MUTED))
        self.bars = _OutlookBars()
        v.addWidget(self.bars)
        v.addStretch(1)
        self.msg = label("", S.ui_font(12), S.MUTED)
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_tune = QPushButton(t("con.tune"))      # afstemmen en (met rotor) draaien, zoals de mock-up
        self.btn_tune.setFixedHeight(44)
        self.btn_tune.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_tune.setStyleSheet(_PRIMARY_QSS)
        self.btn_tune.clicked.connect(self._tune_and_turn)
        row.addWidget(self.btn_tune, 1)
        from .glass import IconButton, icon
        self.btn_watch = IconButton(icon("star"), t("con.watch"), size=44)
        self.btn_watch.clicked.connect(self._watch)
        row.addWidget(self.btn_watch)
        v.addLayout(row)
        self.btn_turn = _btn(t("con.turn"), h=30)       # alleen draaien (zonder afstemmen)
        self.btn_turn.setFont(S.ui_font(12))
        self.btn_turn.clicked.connect(self._turn)
        v.addWidget(self.btn_turn)
        self._set_enabled(False)

    def _has_rotor(self) -> bool:
        return getattr(self._core.cfg, "rotor_type", "") in ("gs232", "rotctld")

    def _set_enabled(self, on: bool):
        for b in (self.btn_tune, self.btn_turn, self.btn_watch):
            b.setEnabled(on)
        rotor = self._has_rotor()
        self.btn_turn.setEnabled(on and rotor)
        self.btn_turn.setVisible(rotor)
        self.btn_turn.setToolTip("" if rotor else t("con.no_rotor"))

    def _tune_and_turn(self):
        self._tune()
        if self.w and self._has_rotor():
            self._turn()

    def set_station(self, w: CM.Workable):
        from modules.propagation import ENGINE
        c = self._core.cfg
        self.w = w
        self.call.setText(w.call)
        self.ent.setText(f"{w.entity or '—'} · {t('con.spotted_by', who=w.spotter)}" if w.spotter
                         else (w.entity or "—"))
        self.facts["bearing"].setText(f"{w.bearing:.0f}°")
        self.facts["distance"].setText(f"{w.km:,} km".replace(",", " "))
        self.facts["chance"].setText(f"{w.pct}%")
        self.facts["chance"].setStyleSheet(f"color: {S.ACCENT if w.pct > 60 else S.TEXT}; background: transparent;")
        self.facts["freq"].setText(f"{w.freq_khz / 1000:.3f}")
        self.bars.set_values(CM.outlook(c.qth_lat, c.qth_lon, w.lat, w.lon, w.band, ENGINE,
                                        self._core.snr_db()))
        rotor = self._has_rotor()
        tune_txt = t("con.tune_to", f=f"{w.freq_khz / 1000:.3f}")
        self.btn_tune.setText(t("con.tune_turn", tune=tune_txt, az=f"{w.bearing:.0f}") if rotor else tune_txt)
        self.btn_turn.setText(t("con.turn_to", az=f"{w.bearing:.0f}"))
        on_wl = w.call in (getattr(c, "watchlist", []) or [])
        self.btn_watch._accent = on_wl                 # oranje vlak = staat op de watchlist
        self.btn_watch.update()
        self._set_enabled(True)

    def _say(self, text, ok):
        self.msg.setText(text)
        self.msg.setStyleSheet(f"color: {S.GREEN if ok else (S.RED if ok is False else S.MUTED)};"
                               " background: transparent;")

    def _tune(self):
        if not self.w:
            return
        ok, msg = self._core.tune(int(self.w.freq_khz * 1000), None)
        self._say(t("con.no_cat") if ok is None else (f"{self.w.freq_khz:.1f} kHz" if ok else msg), ok)

    def _turn(self):
        if not self.w:
            return
        from modules import rotor
        started = rotor.turn(self._core.cfg, float(self.w.bearing))
        self._say(t("con.turning", az=f"{self.w.bearing:.0f}") if started else t("con.no_rotor"),
                  True if started else None)

    def _watch(self):
        if not self.w:
            return
        c = self._core.cfg
        wl = list(getattr(c, "watchlist", []) or [])
        if self.w.call not in wl:
            wl.append(self.w.call)
            c.watchlist = wl
            save_config(c)
        self.btn_watch._accent = True
        self.btn_watch.update()
        self._say(t("con.watched", call=self.w.call), True)


# ══════════════════════════════════════════════════════════════════════════════
class ConsolePage(QWidget):
    backdrop = "blur"

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self.key = "console"
        self._core = core
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.rig = RigPanel(core, self)
        self.work = WorkablePanel(core, self)
        self.station = StationPanel(core, self)

        self.beam = GlassPanel(self)
        bv = QVBoxLayout(self.beam)
        bv.setContentsMargins(14, 14, 14, 10)
        bv.addWidget(caps_label(t("con.beam")))
        from modules.azimuthal import AzimuthalWidget
        from modules.mapview import MAP_FILE
        self.az = AzimuthalWidget(cfg=core.cfg, map_file=MAP_FILE)
        self.az.setStyleSheet(f"QWidget {{ background: transparent; color: {S.TEXT_2}; }}")
        bv.addWidget(self.az, 1)
        self.beam_info = label("", S.mono_font(13), S.TEXT)
        self.beam_info.setTextFormat(Qt.TextFormat.RichText)
        self.beam_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bv.addWidget(self.beam_info)
        self._target_az = None
        self._beam_timer = QTimer(self)
        self._beam_timer.timeout.connect(self._update_beam_info)
        self._beam_timer.start(1000)
        dxl = core.map._dx_spots
        core.spots_updated.connect(lambda _s: self.az.set_spots(dxl._raw_spots))
        core.map.path_target.connect(self.az.set_target)
        self.az.target_picked.connect(core.map.show_path)

        self.work.picked.connect(self._pick)
        self.work.tune.connect(lambda w: (self._pick(w), self.station._tune()))
        core.spots_updated.connect(lambda _s: self.recalc())
        core.propagation_updated.connect(self.recalc)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.recalc)
        self._timer.start(2 * 60_000)

        self.btn_log = PanelButton("console", t("con.cat_log"), checkable=False)
        self.btn_log.clicked.connect(self._open_log)
        self._log_win = None
        QTimer.singleShot(0, self, self.recalc)

    def dock_buttons(self):
        return [self.btn_log]

    def recalc(self):
        from modules import cty
        from modules.propagation import ENGINE
        c = self._core.cfg
        items = CM.workable(list(self._core.map._dx_spots._raw_spots or []), c.qth_lat, c.qth_lon,
                            ENGINE, self._core.snr_db(), limit=WorkablePanel.MAX)
        for w in items:
            e = cty.lookup(w.call)
            w.entity = e.name if e else ""
        self.work.set_items(items)

    def _pick(self, w):
        self.work.select(w.call)
        self.station.set_station(w)
        self.az.set_target(w.lat, w.lon, w.call)
        self._target_az = float(w.bearing)
        self._update_beam_info()

    def _update_beam_info(self):
        """Target · Rotator · Δ, zoals de mock-up (rotor = laatst gevraagde richting)."""
        rot = getattr(getattr(self.az, "_canvas", None), "_heading", None)
        m = S.MUTED
        parts = [f"<span style='color:{m}'>{t('con.target')}</span> "
                 + (f"{self._target_az:.0f}°" if self._target_az is not None else "—"),
                 f"<span style='color:{m}'>{t('con.rotator')}</span> "
                 + (f"<span style='color:{S.CYAN_LIGHT}'>{rot:.0f}°</span>" if rot is not None else "—")]
        if self._target_az is not None and rot is not None:
            d = abs((self._target_az - rot + 180) % 360 - 180)
            parts.append(f"<span style='color:{m}'>Δ</span> {d:.0f}°")
        self.beam_info.setText("&nbsp;&nbsp;&nbsp;&nbsp;".join(parts))

    def _open_log(self):
        from modules.cat_monitor import CatMonitorWindow
        if self._log_win is not None:
            return                                   # staat al open als sheet
        from .sheet import open_sheet
        self._log_win = CatMonitorWindow(self._core.cat._cat)
        sh = open_sheet(self, self._log_win, t("con.cat_log"), size=(760, 600))
        sh.closed.connect(lambda: setattr(self, "_log_win", None))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        w, h, g = self.width(), self.height(), S.GAP
        rig_h = 168
        self.rig.setGeometry(0, 0, w, rig_h)
        y = rig_h + g
        bh = h - y
        ww, sw = min(540, int(w * 0.36)), 360
        self.work.setGeometry(0, y, ww, bh)
        self.station.setGeometry(w - sw, y, sw, bh)
        self.beam.setGeometry(ww + g, y, w - ww - sw - 2 * g, bh)
