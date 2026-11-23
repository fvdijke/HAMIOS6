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
class RigPanel(GlassPanel):
    MODES = ["LSB", "USB", "CW", "FT8", "AM", "FM"]
    STEPS = [(-1000, "−1k"), (-100, "−100"), (100, "+100"), (1000, "+1k")]

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self._core, self._cat = core, core.cat
        h = QHBoxLayout(self)
        h.setContentsMargins(24, 14, 20, 14)
        h.setSpacing(28)

        left = QVBoxLayout()
        left.setSpacing(2)
        self.status = label("", S.ui_font(12), S.MUTED)
        self.freq = label("—", S.mono_font(52, QFont.Weight.Bold), S.TEXT)
        self.freq.setTextFormat(Qt.TextFormat.RichText)
        self.sub = label("", S.mono_font(13), S.TEXT_2)
        left.addWidget(self.status)
        left.addWidget(self.freq)
        left.addWidget(self.sub)
        h.addLayout(left)

        mid = QVBoxLayout()
        mid.setSpacing(8)
        steps = QHBoxLayout()
        steps.setSpacing(6)
        self.step_btns = []
        for d, txt in self.STEPS:
            b = _btn(txt, 64)
            b.clicked.connect(lambda _=False, dd=d: self._step(dd))
            steps.addWidget(b)
            self.step_btns.append(b)
        self.entry = QLineEdit()
        self.entry.setPlaceholderText(t("con.enter"))
        self.entry.setFixedSize(150, 32)
        self.entry.setFont(S.mono_font(13))
        self.entry.setStyleSheet(f"QLineEdit {{ color: {S.TEXT}; background: rgba(255,255,255,0.05);"
                                 f" border: 1px solid rgba(255,255,255,0.12); border-radius: 8px; padding: 0 8px; }}"
                                 f"QLineEdit:focus {{ border-color: {S.ACCENT}; }}")
        self.entry.returnPressed.connect(self._enter)
        steps.addSpacing(8)
        steps.addWidget(self.entry)
        steps.addStretch(1)
        mid.addLayout(steps)
        modes = QHBoxLayout()
        modes.setSpacing(6)
        self.mode_btns: dict[str, QPushButton] = {}
        for m in self.MODES:
            b = _btn(m, 64, checkable=True)
            b.clicked.connect(lambda _=False, mm=m: self._set_mode(mm))
            modes.addWidget(b)
            self.mode_btns[m] = b
        modes.addStretch(1)
        mid.addLayout(modes)
        self.msg = label("", S.ui_font(12), S.MUTED)
        mid.addWidget(self.msg)
        h.addLayout(mid, 1)

        grid = QGridLayout()
        grid.setSpacing(6)
        self.band_btns: dict[str, QPushButton] = {}
        for i, (name, *_r) in enumerate(HAM_BANDS[:12]):
            b = _btn(name, 54, checkable=True)
            b.clicked.connect(lambda _=False, n=name: self._band(n))
            grid.addWidget(b, i // 6, i % 6)
            self.band_btns[name] = b
        h.addLayout(grid)

        self._cat.freq_changed.connect(lambda _h: self.refresh())
        self._cat.state_changed.connect(lambda _s: self.refresh())
        self._cat.mode_changed.connect(lambda _m: self.refresh())
        self._msg_timer = QTimer(self)
        self._msg_timer.setSingleShot(True)
        self._msg_timer.timeout.connect(lambda: self.msg.setText(""))
        self.refresh()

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
        self.status.setText(f"<span style='color:{dot}'>●</span>  {cat.radio_name or 'CAT'} · {port} · {state}")
        self.status.setTextFormat(Qt.TextFormat.RichText)
        if online:
            main, rest = format_freq(cat.freq)
            self.freq.setText(f"{main}<span style='color:{S.MUTED}'>{rest}</span>")
            self.sub.setText(f"{cat.band or '—'} · {cat.mode or t('con.mode_unknown')} · MHz")
        else:
            self.freq.setText("—")
            self.sub.setText(t("con.connect_hint"))
        for name, b in self.band_btns.items():
            b.setChecked(name == cat.band)
        for m, b in self.mode_btns.items():
            b.setChecked(m == cat.mode)

    def _say(self, text: str, ok: bool | None):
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


# ══════════════════════════════════════════════════════════════════════════════
class _ChanceBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pct = 0
        self.setFixedSize(64, 6)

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
        self.btn_tune = QPushButton(t("con.tune"))
        self.btn_tune.setFixedHeight(44)
        self.btn_tune.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_tune.setStyleSheet(_PRIMARY_QSS)
        self.btn_tune.clicked.connect(self._tune)
        v.addWidget(self.btn_tune)
        row = QHBoxLayout()
        self.btn_turn = _btn(t("con.turn"), h=38)
        self.btn_turn.setFont(S.ui_font(13))
        self.btn_turn.clicked.connect(self._turn)
        self.btn_watch = _btn(t("con.watch"), h=38)
        self.btn_watch.setFont(S.ui_font(13))
        self.btn_watch.clicked.connect(self._watch)
        row.addWidget(self.btn_turn)
        row.addWidget(self.btn_watch)
        v.addLayout(row)
        self._set_enabled(False)

    def _set_enabled(self, on: bool):
        for b in (self.btn_tune, self.btn_turn, self.btn_watch):
            b.setEnabled(on)
        rotor = getattr(self._core.cfg, "rotor_type", "") in ("gs232", "rotctld")
        self.btn_turn.setEnabled(on and rotor)
        self.btn_turn.setToolTip("" if rotor else t("con.no_rotor"))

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
        self.btn_tune.setText(t("con.tune_to", f=f"{w.freq_khz / 1000:.3f}"))
        self.btn_turn.setText(t("con.turn_to", az=f"{w.bearing:.0f}"))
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
        rig_h = 150
        self.rig.setGeometry(0, 0, w, rig_h)
        y = rig_h + g
        bh = h - y
        ww, sw = min(540, int(w * 0.36)), 360
        self.work.setGeometry(0, y, ww, bh)
        self.station.setGeometry(w - sw, y, sw, bh)
        self.beam.setGeometry(ww + g, y, w - ww - sw - 2 * g, bh)
