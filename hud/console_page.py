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

from PySide6.QtCore import Qt, QTimer, Signal, QRectF, QThread
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QLineEdit,
                               QFrame, QStackedWidget, QToolTip)

from modules.config import save_config

from .qtutil import on, when_visible
from . import console_model as CM
from . import style as S
from .bands import BANDS as HAM_BANDS, format_freq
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
                f"QPushButton:disabled {{ background: rgba(255,255,255,0.08); color: rgba(255,255,255,0.35); }}")


def _btn(text: str, w: int = 0, h: int = 32, checkable=False, min_w: int = 0) -> QPushButton:
    """min_w: mag tot die breedte krimpen (klein venster), anders vast w breed."""
    b = QPushButton(text)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFont(S.mono_font(12))
    b.setFixedHeight(h)
    if w and min_w:
        b.setMinimumWidth(min_w)
        b.setMaximumWidth(w)
    elif w:
        b.setFixedWidth(w)
    b.setCheckable(checkable)
    b.setStyleSheet(_BTN_QSS)
    return b


# ══════════════════════════════════════════════════════════════════════════════

# CW is received on one side: CW (CW-U) on the upper sideband, CW-R (CW-L) on the lower
CW_SIDE = {"CW": "USB", "CW-U": "USB", "CW-R": "LSB", "CWR": "LSB", "CW-L": "LSB"}

class _SMeter(QWidget):
    """30 segmenten zoals de mock-up: tot S9 cyaan, daarboven oranje."""
    SEGS = 30

    def __init__(self, parent=None):
        super().__init__(parent)
        self.frac = 0.0
        self.active = False
        self.setFixedHeight(6)                   # compact: in its own card next to PWR / SWR / ALC

    def set_value(self, frac):
        self.active = frac is not None
        self.frac = max(0.0, min(1.0, frac or 0.0))
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        n = self.SEGS
        gap = 2
        gap = 1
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


class _SCard(_MeterCard):
    """The S-meter as a small card like PWR / SWR / ALC, with the segmented bar."""

    def __init__(self, parent=None):
        super().__init__("S", S.CYAN, parent)
        lay = self.layout()
        lay.removeWidget(self.bar)
        self.bar.deleteLater()
        self.bar = _SMeter()
        lay.addWidget(self.bar)

    def set_value(self, text: str, frac):
        self.val.setText(text)
        self.bar.set_value(frac)


class RigPanel(GlassPanel):
    # radio modes (row of its own; later more radio controls go in that row too)
    MODES = ["LSB", "USB", "CW", "CW-R", "AM", "FM", "RTTY", "DATA"]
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
        self.vfo_b = label("", S.mono_font(13), S.TEXT_2)          # the other VFO, small
        self.vfo_b.setTextFormat(Qt.TextFormat.RichText)
        self.vfo_b.setToolTip(t("con.vfo_b_tip"))
        left.addWidget(self.status)
        left.addWidget(self.freq)
        left.addWidget(self.vfo_b)
        left.addLayout(chips)
        h.addLayout(left)

        # ── meters + bediening ───────────────────────────────────────────────
        mid = QVBoxLayout()
        mid.setSpacing(8)
        mrow = QHBoxLayout()
        mrow.setSpacing(10)
        self.m_s = _SCard()
        self.smeter, self.s_val = self.m_s.bar, self.m_s.val
        self.m_s.setToolTip(t("con.meters_tip"))
        mrow.addWidget(self.m_s, 1)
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
        # Krimpt op een kleiner venster (bv. 1440×900) i.p.v. over elkaar te vallen
        for d, txt in self.STEPS:
            b = _btn(txt, 54, h=28, min_w=40)
            b.clicked.connect(lambda _=False, dd=d: self._step(dd))
            ctl.addWidget(b)
            self.step_btns.append(b)
        self.entry = QLineEdit()
        self.entry.setPlaceholderText(t("con.enter"))
        self.entry.setToolTip(t("con.enter"))            # volledige tekst als het veld smal is
        self.entry.setFixedHeight(28)
        self.entry.setMinimumWidth(90)
        self.entry.setMaximumWidth(130)
        self.entry.setFont(S.mono_font(12))
        self.entry.setStyleSheet(f"QLineEdit {{ color: {S.TEXT}; background: rgba(255,255,255,0.05);"
                                 f" border: 1px solid rgba(255,255,255,0.12); border-radius: 8px; padding: 0 8px; }}"
                                 f"QLineEdit:focus {{ border-color: {S.ACCENT}; }}")
        self.entry.returnPressed.connect(self._enter)
        ctl.addWidget(self.entry)
        self.msg = label("", S.ui_font(12), S.MUTED)
        ctl.addWidget(self.msg, 1)
        mid.addLayout(ctl)
        # radio controls: the modes now; later buttons for more radio settings go in this row
        self.radio_row = QHBoxLayout()
        self.radio_row.setSpacing(6)
        self.radio_row.addWidget(label(t("con.mode"), S.ui_font(11), S.MUTED))
        self.mode_btns: dict = {}
        for m in self.MODES:
            b = _btn(m, 52, h=28, checkable=True, min_w=40)
            b.setToolTip(t("con.mode_tip", mode=m) if m != "DATA" else t("con.mode_data_tip"))
            b.clicked.connect(lambda _=False, mm=m: self._set_mode(mm))
            self.radio_row.addWidget(b)
            self.mode_btns[m] = b
        self._mode_qss = {m: b.styleSheet() for m, b in self.mode_btns.items()}
        self.radio_row.addStretch(1)
        mid.addLayout(self.radio_row)
        h.addLayout(mid, 1)

        # ── RX / TX ──────────────────────────────────────────────────────────
        self.rxtx = QLabel("RX")
        self.rxtx.setFont(S.mono_font(14, QFont.Weight.Bold))
        self.rxtx.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rxtx.setFixedSize(64, 40)
        rx_col = QVBoxLayout()
        rx_col.setSpacing(6)
        rx_col.addStretch(1)
        rx_col.addWidget(self.rxtx)
        rx_col.addSpacing(4)
        # antenna port: shows the radio's own choice, a click switches it
        self.ant_btns: dict = {}
        from modules.antenna_map import PORTS
        for port in PORTS:
            b = _btn(f"ANT {port}", 64, h=26, checkable=True)
            b.clicked.connect(lambda _=False, p=port: self._set_ant(p))
            rx_col.addWidget(b)
            self.ant_btns[port] = b
        self._ant_qss = b.styleSheet()
        rx_col.addStretch(1)
        h.addLayout(rx_col)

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
        self._cat.extra_changed.connect(lambda _d: self.refresh_extra())
        core.antenna_changed.connect(lambda _p: self.refresh_extra())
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
        from modules.band_colors import band_color
        for name, b in self.band_btns.items():
            b.setChecked(name == cur)
            c = QColor(band_color(name))                  # every band in its own colour
            rgba = f"rgba({c.red()},{c.green()},{c.blue()},%s)"
            if name == cur:
                b.setStyleSheet(_BTN_QSS + "QPushButton, QPushButton:checked { color: %s; border-color: %s;"
                                " background: %s; }" % (S.ACCENT_INK, c.name(), c.name()))
            elif name in self._open:                      # open now: tinted
                b.setStyleSheet(_BTN_QSS + "QPushButton { color: %s; border-color: %s; background: %s; }"
                                % (c.name(), rgba % "0.55", rgba % "0.14"))
            else:
                b.setStyleSheet(_BTN_QSS + "QPushButton { color: %s; }" % c.name())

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
        from modules.band_colors import band_color
        self.chip_band.setStyleSheet(self.chip_band.styleSheet().split("/*band*/")[0]
                                     + f"/*band*/ color: {band_color(cat.band) if cat.band else S.TEXT_2};")
        self.chip_mode.setVisible(online)
        self.chip_band.setVisible(online)
        from modules.panels5 import _CAT_DIGITAL
        cur = (cat.mode or "").upper()
        cur = "DATA" if cur in _CAT_DIGITAL else cur        # FT8, FT4, JS8 … run in the data mode
        side = CW_SIDE.get(cur)                         # CW: the sideband it listens on lights up too (dashed)
        for m, b in self.mode_btns.items():
            b.setChecked(m == cur)
            qss = self._mode_qss.get(m, "")
            if m == side:
                qss += (f"QPushButton {{ color: {S.ACCENT}; border: 1px dashed {S.ACCENT};"
                        " background: rgba(255,154,31,0.06); }")
                b.setToolTip(t("con.cw_side", mode=cur, side=side))
            elif b.toolTip() and m in ("USB", "LSB"):
                b.setToolTip(t("con.mode_tip", mode=m))
            if b.styleSheet() != qss:
                b.setStyleSheet(qss)
        self._style_bands()
        self.refresh_extra()
        if not online:
            self.set_meters({})

    def refresh_extra(self):
        """VFO B and the antenna port (read with every poll)."""
        cat = self._cat
        online = cat.state == "online"
        d = cat.extra if online else {}
        hz = d.get("vfo_b")
        head = f"<b style='color:{S.CYAN}'>VFO B</b>&nbsp;&nbsp;"
        if hz:
            from .bands import band_of
            main, rest = format_freq(hz)
            txt = f"{head}<b style='color:{S.TEXT}'>{main}</b>{rest} MHz"
            if band_of(hz):
                txt += f" · {band_of(hz)}"
            if d.get("split"):
                txt += f" · <span style='color:{S.RED}'>{t('con.split')}</span>"
        else:
            txt = f"{head}—"
        self.vfo_b.setText(txt)
        self.vfo_b.setVisible(online)
        have = self._core.antenna if online else 0
        can = online and cat.can_antenna
        warn = self._core.antenna_text(cat.freq) if have else ""
        for port, b in self.ant_btns.items():
            b.setEnabled(can)
            b.setChecked(port == have)
            qss = self._ant_qss
            if warn and port == have:                    # this band or frequency belongs on the other one
                qss += (f"QPushButton:checked {{ color: {S.AMBER}; border-color: {S.AMBER};"
                        " background: rgba(255,208,138,0.12); }")
            if b.styleSheet() != qss:
                b.setStyleSheet(qss)
            b.setToolTip(warn if warn and port == have else t("ant.btn_tip") if can or not online
                         else t("con.antenna_na"))

    def _set_ant(self, port: int):
        """Switch the radio and keep the port for this frequency (as the ANT buttons in Listen)."""
        ok, msg = self._core.set_antenna(port)
        if ok:
            from modules import antenna_map as AM
            from modules.config import save_config
            if self._cat.freq:
                AM.remember(self._core.cfg, self._cat.freq, port)
                save_config(self._core.cfg)
            self._say(t("ant.saved", port=port), True)
        else:
            self._say(t("ant.set_failed") + (f": {msg}" if msg else ""), False)
        self.refresh_extra()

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
        self.band.setFixedWidth(46)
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
        from modules.band_colors import band_color
        self.band.setStyleSheet(f"color: {band_color(w.band)}; background: transparent;")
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
        for key, wdt in (("con.col.dx", 84), ("con.col.band", 46), ("con.col.info", 0),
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


_BEAM_THREADS: set = set()                  # kaartthreads los van het widget (geen crash bij sluiten)


class _BeamRender(QThread):
    """Equirectangulair beeld → azimutaal-equidistant rond de QTH (v5-projectie)."""
    done = Signal(object, float, float)

    def __init__(self, make_img, lat, lon):
        super().__init__()
        self._make, self._lat, self._lon = make_img, lat, lon

    def run(self):
        from modules.azimuthal import render
        img = self._make()                     # laden en schalen (~0,1 s) ook hier, niet in het venster
        self.done.emit(None if img is None or img.isNull() else render(img, self._lat, self._lon, 720),
                       self._lat, self._lon)


def _beam_source(path: str, overlays: list):
    """Basiskaart op 2048 × 1024 met de gekozen lagen erop; None als het beeld niet te lezen is."""
    from PySide6.QtGui import QImage
    base = QImage(path)
    if base.isNull():
        return None
    base = base.scaled(2048, 1024, Qt.AspectRatioMode.IgnoreAspectRatio,
                       Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_RGB32)
    if overlays:
        p = QPainter(base)
        for o in overlays:
            p.drawImage(QRectF(0, 0, base.width(), base.height()), o)
        p.end()
    return base


class ConsoleLayers(GlassPanel):
    """Lagen van de Console-kaart: propagatiekaart (met band) en HF-absorptie (D-RAP)."""
    changed = Signal()

    def __init__(self, core, parent=None):
        from PySide6.QtWidgets import QCheckBox, QComboBox
        from modules.propagation import BANDS
        from modules.i18n import tr as _tr
        super().__init__(parent)
        self._core = core
        from .map_page import _CHECK_QSS
        self.setStyleSheet(_CHECK_QSS)                 # zelfde stijl als de andere Lagen-panelen
        c = core.cfg
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(6)
        v.addWidget(caps_label(t("con.layers_title")))
        row = QHBoxLayout()
        self.prop = QCheckBox(_tr("ov.propmap"))
        self.prop.setFont(S.ui_font(13))
        self.prop.setChecked(bool(getattr(c, "console_propmap", False)))
        self.band = QComboBox()
        self.band.addItems([b for b, _ in BANDS])
        self.band.setMaxVisibleItems(len(BANDS))
        self.band.view().setMinimumWidth(84)
        self.band.setCurrentText(getattr(c, "propmap_band", "20m"))
        row.addWidget(self.prop)
        row.addWidget(self.band)
        row.addStretch(1)
        v.addLayout(row)
        self.drap = QCheckBox(_tr("ov.drap"))
        self.drap.setFont(S.ui_font(13))
        self.drap.setChecked(bool(getattr(c, "console_drap", False)))
        v.addWidget(self.drap)
        note = label(t("con.layers_note"), S.ui_font(11), S.MUTED)
        note.setWordWrap(True)
        v.addWidget(note)
        self.prop.toggled.connect(lambda on: self._set("console_propmap", on))
        self.drap.toggled.connect(lambda on: self._set("console_drap", on))
        self.band.currentTextChanged.connect(self._band)
        from modules.band_colors import color_combo
        color_combo(self.band)                         # bands in their own colour
        self.hide()

    def _set(self, attr: str, on: bool):
        c = self._core.cfg
        setattr(c, attr, bool(on))
        save_config(c)
        if attr == "console_propmap" and on:
            self._core.refresh_propmap(force=True)
        self.changed.emit()

    def _band(self, band: str):
        self._core.set_propmap_band(band)
        self.changed.emit()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.band.blockSignals(True)                   # band kan elders gekozen zijn (Lagen, Path)
        self.band.setCurrentText(getattr(self._core.cfg, "propmap_band", "20m"))
        self.band.blockSignals(False)


class BeamSectorView(QWidget):
    """Beam view zoals de mock-up: kompasroos met de richtingen die nu open zijn
    (gearceerd, uit de werkbare stations), een gestippelde lijn naar het doel en
    de antennebundel op de rotorrichting. Klik = rotor naar die richting."""

    turn_requested = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.sectors: dict[int, int] = {}     # begin-graad (stappen van 15°) → beste kans %
        self.labels: dict[int, str] = {}      # sector → land van het beste station
        self.dots: list[tuple[float, float, int]] = []   # (lat, lon, kans) van werkbare stations
        self.qth = ""                          # midden = je QTH (locator)
        self.lat0 = self.lon0 = None
        self.map_img = None                    # azimutale kaart rond de QTH (achtergrond)
        self._render = None
        self.target: float | None = None
        self.heading: float | None = None
        self.setMinimumSize(260, 260)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def set_items(self, items: list):
        sec: dict[int, int] = {}
        lab: dict[int, str] = {}
        for w in items:
            k = int((w.bearing % 360) // 15) * 15
            if int(w.pct) > sec.get(k, -1):
                sec[k] = int(w.pct)
                lab[k] = getattr(w, "entity", "") or ""
        self.sectors, self.labels = sec, lab
        self.dots = [(w.lat, w.lon, int(w.pct)) for w in items]
        self.update()

    def set_source(self, lat: float, lon: float, make_img, key):
        """Achtergrondkaart (azimutaal-equidistant rond de QTH) uit een equirectangulair beeld
        (kaart + gekozen lagen) in een thread maken; make_img() geeft dat beeld, in die thread."""
        self.lat0, self.lon0 = round(float(lat), 2), round(float(lon), 2)
        if key == getattr(self, "_src_key", None):
            return
        self._src_key = key
        th = _BeamRender(make_img, float(lat), float(lon))
        th.done.connect(self._on_map)
        _BEAM_THREADS.add(th)
        th.finished.connect(lambda t=th: (_BEAM_THREADS.discard(t), t.deleteLater()))
        th.start()

    def _on_map(self, img, _lat, _lon):
        try:
            if img is None:                    # beeld niet te lezen: volgende keer opnieuw
                self._src_key = None
                return
            self.map_img = img
            self.update()
        except RuntimeError:                   # widget al opgeruimd
            pass

    def set_target(self, az):
        self.target = None if az is None else float(az) % 360
        self.update()

    def set_heading(self, az):
        self.heading = None if az is None else float(az) % 360
        self.update()

    def _geom(self):
        side = min(self.width(), self.height()) - 40
        r = max(60.0, side / 2)
        from PySide6.QtCore import QPointF
        return QPointF(self.width() / 2, self.height() / 2), r

    @staticmethod
    def _pt(c, r, az):
        import math
        from PySide6.QtCore import QPointF
        a = math.radians(az - 90)
        return QPointF(c.x() + r * math.cos(a), c.y() + r * math.sin(a))

    def paintEvent(self, _ev):
        import math
        from PySide6.QtGui import QPainterPath, QPen
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c, r = self._geom()
        # schijf
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.setBrush(QColor(4, 8, 14, 180))
        p.drawEllipse(c, r, r)
        if self.map_img is not None and not self.map_img.isNull():   # landen onder de roos
            clip = QPainterPath()
            clip.addEllipse(c, r, r)
            p.save()
            p.setClipPath(clip)
            p.setOpacity(0.78)
            p.drawImage(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), self.map_img)
            p.setOpacity(1.0)
            p.fillPath(clip, QColor(4, 8, 14, 70))                    # iets donkerder: sectoren blijven leesbaar
            p.restore()
        # open richtingen (gearceerd, sterker = grotere kans)
        acc = QColor(S.ACCENT)
        for start, pct in self.sectors.items():
            if pct < 30:
                continue
            col = QColor(acc)
            col.setAlpha(int(18 + pct * 0.55))          # rustig, zoals de mock-up (0.16–0.32)
            path = QPainterPath(c)
            rr = r * (0.55 + 0.4 * pct / 100)
            path.arcTo(c.x() - rr, c.y() - rr, 2 * rr, 2 * rr, 90 - start, -15)
            path.closeSubpath()
            p.fillPath(path, col)
        # werkbare stations op hun echte plek (afstand vanaf de QTH)
        if self.lat0 is not None and self.dots:
            from modules.azimuthal import project
            for lat, lon, pct in self.dots:
                x, y = project(self.lat0, self.lon0, lat, lon)
                col = QColor(S.ACCENT if pct > 60 else S.CYAN)
                p.setPen(QPen(QColor(4, 8, 14, 200), 1))
                p.setBrush(col)
                p.drawEllipse(QRectF(c.x() + x * r - 3, c.y() + y * r - 3, 6, 6))
        # landen bij de open richtingen
        p.setFont(S.ui_font(10, QFont.Weight.DemiBold))
        fm = p.fontMetrics()
        for start, name in self.labels.items():
            if not name or self.sectors.get(start, 0) < 30:
                continue
            q = self._pt(c, r * 0.72, start + 7.5)
            w = fm.horizontalAdvance(name) + 10
            box = QRectF(q.x() - w / 2, q.y() - 9, w, 18)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(4, 8, 14, 190))
            p.drawRoundedRect(box, 6, 6)
            p.setPen(QColor(S.TEXT))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, name)
        p.setBrush(Qt.BrushStyle.NoBrush)
        # ringen en kruis
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 22), 1))
        for f in (1 / 3, 2 / 3):
            p.drawEllipse(c, r * f, r * f)
        p.drawLine(self._pt(c, r, 0), self._pt(c, r, 180))
        p.drawLine(self._pt(c, r, 90), self._pt(c, r, 270))
        # graden
        p.setPen(QColor(S.MUTED))
        p.setFont(S.mono_font(10))
        for az in range(0, 360, 45):
            q = self._pt(c, r + 16, az)
            p.drawText(QRectF(q.x() - 22, q.y() - 8, 44, 16), Qt.AlignmentFlag.AlignCenter, f"{az}°")
        # antennebundel op de rotorrichting
        if self.heading is not None:
            lobe = QPainterPath(c)
            for d in range(-30, 31, 3):
                rr = r * 0.75 * math.cos(math.radians(d * 1.5)) ** 2
                lobe.lineTo(self._pt(c, rr, self.heading + d))
            lobe.closeSubpath()
            col = QColor(S.CYAN)
            col.setAlpha(46)
            p.setBrush(col)
            p.setPen(QPen(QColor(S.CYAN), 1.5))
            p.drawPath(lobe)
            p.setBrush(Qt.BrushStyle.NoBrush)
        # doel: gestippelde lijn en stip
        if self.target is not None:
            pen = QPen(QColor(255, 255, 255, 220), 2)
            pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(pen)
            end = self._pt(c, r * 0.9, self.target)
            p.drawLine(c, end)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(S.CYAN_LIGHT))
            p.drawEllipse(end, 6, 6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(c, 5, 5)
        if self.qth:                           # alle richtingen vanuit je QTH
            p.setPen(QColor(S.CYAN_LIGHT))
            p.setFont(S.mono_font(10, QFont.Weight.DemiBold))
            p.drawText(QRectF(c.x() - 50, c.y() + 8, 100, 16), Qt.AlignmentFlag.AlignCenter, f"QTH {self.qth}")

    def _az_at(self, pos) -> float | None:
        import math
        c, r = self._geom()
        dx, dy = pos.x() - c.x(), pos.y() - c.y()
        if math.hypot(dx, dy) > r + 4:
            return None
        return (math.degrees(math.atan2(dx, -dy)) + 360) % 360

    def mouseMoveEvent(self, ev):
        az = self._az_at(ev.position())
        if az is None:
            QToolTip.hideText()
            return
        k = int(az // 15) * 15
        pct = self.sectors.get(k)
        txt = f"{az:.0f}°" + (f" · {t('con.sector_open', pct=pct)}" if pct else "")
        QToolTip.showText(ev.globalPosition().toPoint(), txt, self)

    def mousePressEvent(self, ev):
        az = self._az_at(ev.position())
        if az is not None:
            self.turn_requested.emit(az)


def _ago(hhmm: str) -> str:
    """'14:35' (UTC) → '3 min' / '1 h 12 min'; '—' als onbekend."""
    if not hhmm:
        return "—"
    from .bands_model import _spot_time
    now = _dt.datetime.now(_dt.timezone.utc)
    m = max(0, int((now - _spot_time(hhmm, now)).total_seconds() // 60))
    return f"{m} min" if m < 60 else f"{m // 60} h {m % 60:02d} min"


class StationPanel(GlassPanel):
    turned = Signal(float)                     # rotor gevraagd naar deze richting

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
        for i, key in enumerate(("bearing", "distance", "chance", "heard")):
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
        core.antenna_warning.connect(self._ant_warn)        # tuned band belongs on the other antenna
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_tune = QPushButton(t("con.tune"))      # afstemmen en (met rotor) draaien, zoals de mock-up
        self.btn_tune.setFixedHeight(44)
        self.btn_tune.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_tune.setStyleSheet(_PRIMARY_QSS)
        self.btn_tune.clicked.connect(self._tune_and_turn)
        from . import tuned as TU
        TU.mark(self.btn_tune, lambda: int(round(self.w.freq_khz * 1000)) if getattr(self, "w", None) else None)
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
        for b in (self.btn_turn, self.btn_watch):
            b.setEnabled(on)
        from .tune_gate import tune_gate
        tune_gate(self._core.cat).want(self.btn_tune, on)   # ook grijs zonder radio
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
        self.facts["heard"].setText(_ago(w.heard))
        self.bars.set_values(CM.outlook(c.qth_lat, c.qth_lon, w.lat, w.lon, w.band, ENGINE,
                                        self._core.snr_db()))
        rotor = self._has_rotor()
        tune_txt = t("con.tune_to", f=f"{w.freq_khz / 1000:.3f}")
        self.btn_tune.setText(t("con.tune_turn", tune=tune_txt, az=f"{w.bearing:.0f}") if rotor else tune_txt)
        self.btn_turn.setText(t("con.turn_to", az=f"{w.bearing:.0f}"))
        from . import tuned as TU
        TU.refresh(self.btn_tune)
        on_wl = w.call in (getattr(c, "watchlist", []) or [])
        self.btn_watch._accent = on_wl                 # oranje vlak = staat op de watchlist
        self.btn_watch.update()
        self._set_enabled(True)

    def _say(self, text, ok):
        self.msg.setText(text)
        self.msg.setStyleSheet(f"color: {S.GREEN if ok else (S.RED if ok is False else S.MUTED)};"
                               " background: transparent;")

    def _ant_warn(self, hz: int, text: str):
        if self.w and abs(int(self.w.freq_khz * 1000) - int(hz)) < 1000:
            self.msg.setText(text)
            self.msg.setStyleSheet(f"color: {S.AMBER}; background: transparent;")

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
        if started:
            self.turned.emit(float(self.w.bearing))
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
    ft950_requested = Signal()                 # dock button FT-950: its own window (hud/window.py)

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
        bh = QHBoxLayout()
        bh.addWidget(caps_label(t("con.beam")))
        bh.addStretch(1)
        self.beam_hint = label(t("con.beam_hint"), S.ui_font(12), S.MUTED)
        bh.addWidget(self.beam_hint)
        self.beam_toggle = QPushButton(t("con.beam_map"))
        self.beam_toggle.setCheckable(True)
        self.beam_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.beam_toggle.setToolTip(t("con.beam_map_tip"))
        self.beam_toggle.setStyleSheet(_BTN_QSS + "QPushButton { padding: 2px 10px; }")
        self.beam_toggle.setFixedHeight(26)
        self.beam_toggle.toggled.connect(self._beam_mode)
        bh.addWidget(self.beam_toggle)
        bv.addLayout(bh)
        from modules.azimuthal import AzimuthalWidget
        from modules.mapview import MAP_FILE
        self.beam_stack = QStackedWidget()
        self.sector = BeamSectorView()                 # mock-up: open richtingen + bundel
        self.sector.turn_requested.connect(self._turn_to)
        self.az = AzimuthalWidget(cfg=core.cfg, map_file=MAP_FILE)
        self.az.setStyleSheet(f"QWidget {{ background: transparent; color: {S.TEXT_2}; }}")
        self.beam_stack.addWidget(self.sector)
        self.beam_stack.addWidget(self.az)
        bv.addWidget(self.beam_stack, 1)
        self._rot_heading = None
        self.beam_info = label("", S.mono_font(13), S.TEXT)
        self.beam_info.setTextFormat(Qt.TextFormat.RichText)
        self.beam_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bv.addWidget(self.beam_info)
        self._target_az = None
        self._beam_timer = QTimer(self)
        self._beam_timer.timeout.connect(self._update_beam_info)
        self._beam_timer.start(1000)
        dxl = core.map._dx_spots
        on(self, core.spots_updated, lambda _s: self.az.set_spots(dxl._raw_spots))
        core.map.path_target.connect(self.az.set_target)
        self.az.target_picked.connect(core.map.show_path)

        self.station.turned.connect(self._on_turned)
        self.work.picked.connect(self._pick)
        self.work.tune.connect(lambda w: (self._pick(w), self.station._tune()))
        # Verborgen niet rekenen (padmodel per spot): bij het tonen één keer
        on(self, core.spots_updated, lambda _s: when_visible(self, self.recalc))
        on(self, core.propagation_updated, lambda: when_visible(self, self.recalc))
        self._timer = QTimer(self)
        self._timer.timeout.connect(lambda: when_visible(self, self.recalc))
        self._timer.start(2 * 60_000)

        self.layers_popup = ConsoleLayers(core, self)
        self.layers_popup.changed.connect(lambda: QTimer.singleShot(200, self, self._update_beam_map))
        self.btn_layers = PanelButton("layers", t("dock.layers"))
        self.btn_layers.toggled.connect(self._toggle_layers)
        from .movable import make_movable
        make_movable(self.layers_popup, "con.layers", core.cfg, lambda: self.btn_layers.setChecked(False),
                     self._place_layers)
        # nieuwe propagatiekaart / D-RAP binnen → beam-kaart bijwerken
        on(self, core.data_mgr.drap_ready, lambda _d: QTimer.singleShot(1500, self, self._update_beam_map))
        self._beam_timer2 = QTimer(self)
        self._beam_timer2.timeout.connect(self._update_beam_map)
        self._beam_timer2.start(20_000)                 # propagatiekaart wordt in een thread berekend
        self.btn_log = PanelButton("console", t("con.cat_log"), checkable=False)
        self.btn_log.clicked.connect(self._open_log)
        self._log_win = None
        self.btn_radio = PanelButton("console", t("radio.button"), checkable=False)
        self.btn_radio.setToolTip(t("radio.button_tip"))
        self.btn_radio.clicked.connect(self._open_radio)
        self._radio_win = None
        self.btn_ft950 = PanelButton("panel", t("ft950.button"), checkable=False)
        self.btn_ft950.setToolTip(t("ft950.button_tip"))
        self.btn_ft950.clicked.connect(self.ft950_requested)
        QTimer.singleShot(0, self, lambda: when_visible(self, self.recalc))

    def dock_buttons(self):
        return {"layers": self.btn_layers, "catlog": self.btn_log, "radio": self.btn_radio,
                "ft950": self.btn_ft950}

    def recalc(self):
        from modules import cty
        from modules.propagation import ENGINE
        c = self._core.cfg
        # Eén keer rekenen (het padmodel per call is het dure deel): de top 80 voor de
        # open richtingen van de beam view, de eerste 12 (eigen kopieën) voor de lijst
        from dataclasses import replace as _copy
        many = CM.workable(list(self._core.map._dx_spots._raw_spots or []), c.qth_lat, c.qth_lon,
                           ENGINE, self._core.snr_db(), limit=max(80, WorkablePanel.MAX))
        for w in many:
            e = cty.lookup(w.call)
            w.entity = e.name if e else ""
        heard = {s.get("dx", ""): s.get("time", "") for s in (self._core.dx_spots or [])}
        items = [_copy(w, heard=heard.get(w.call, "")) for w in many[:WorkablePanel.MAX]]
        self.work.set_items(items)
        self.sector.set_items(many[:80])
        self._update_beam_map()
        loc = (getattr(c, "qth_locator", "") or "").strip().upper()[:6]
        if self.sector.qth != loc:
            self.sector.qth = loc
            self.beam_hint.setText(t("con.beam_hint_qth", qth=loc or "—"))
            self.sector.update()

    def _pick(self, w):
        self.work.select(w.call)
        self.station.set_station(w)
        self.az.set_target(w.lat, w.lon, w.call)
        self._target_az = float(w.bearing)
        self.sector.set_target(self._target_az)
        self._update_beam_info()

    def _update_beam_map(self):
        """Basiskaart (HUD-stijl) + gekozen lagen → bron voor de beam-kaart."""
        c = self._core.cfg
        path = self._beam_map_path()
        if not path:
            return
        m = self._core.map
        overlays = []
        if getattr(c, "console_propmap", False) and getattr(m._propmap, "_image", None) is not None:
            overlays.append(m._propmap._image)
        if getattr(c, "console_drap", False) and getattr(m._drap, "_image", None) is not None:
            overlays.append(m._drap._image)
        key = (path, round(c.qth_lat, 2), round(c.qth_lon, 2), tuple(o.cacheKey() for o in overlays))
        if key == getattr(self.sector, "_src_key", None):
            return
        layers = [o.copy() for o in overlays]            # eigen kopie voor de thread
        self.sector.set_source(c.qth_lat, c.qth_lon, lambda: _beam_source(path, layers), key)

    def _toggle_layers(self, on: bool):
        self.layers_popup.setVisible(on)
        if on:
            self._place_layers()
            self.layers_popup.raise_()

    def _place_layers(self):
        lp = self.layers_popup
        lp.adjustSize()
        lw, lh = max(300, lp.sizeHint().width()), lp.sizeHint().height()
        lp.setGeometry((self.width() - lw) // 2, self.height() - lh, lw, lh)
        from .movable import apply_pos
        apply_pos(lp)

    def _beam_map_path(self) -> str:
        """Kaart in de HUD-kaartstijl (gecachet), anders de gewone wereldkaart."""
        import os
        try:
            from .map_canvas import _cache_file
            style = self._core.map.style
            if style == "vector":
                style = "dark"                      # 'alleen kustlijnen' heeft geen land in het beeld
            p = _cache_file(style)
            if os.path.exists(p):
                return p
        except Exception:
            pass
        from modules import mapview as _mv
        for p in (_mv._HIRES_FILE, _mv.MAP_FILE):
            if os.path.exists(p):
                return p
        return ""

    def _beam_mode(self, on_map: bool):
        self.beam_stack.setCurrentWidget(self.az if on_map else self.sector)
        self.beam_hint.setVisible(not on_map)

    def _turn_to(self, az: float):
        """Klik in de beam view: rotor draaien (als er een rotor is)."""
        from modules import rotor
        if rotor.turn(self._core.cfg, az):
            self._on_turned(az)
            self.station._say(t("con.turning", az=f"{az:.0f}"), True)
        else:
            self.station._say(t("con.no_rotor"), None)

    def _on_turned(self, az: float):
        self._rot_heading = float(az)
        self.sector.set_heading(az)
        self._update_beam_info()

    def _update_beam_info(self):
        """Target · Rotator · Δ, zoals de mock-up (rotor = laatst gevraagde richting)."""
        rot = self._rot_heading
        if rot is None:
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

    def _open_radio(self):
        """Everything the radio tells over CAT, per category."""
        if self._radio_win is not None:
            return
        from .radio_info import RadioInfo
        from .sheet import open_sheet
        self._radio_win = RadioInfo(getattr(self._core.cat, "_cat", None))
        sh = open_sheet(self, self._radio_win, t("radio.title"), size=(1000, 860))   # FT-950: every card without scrolling
        sh.closed.connect(lambda: setattr(self, "_radio_win", None))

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
