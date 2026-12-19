"""
HAMIOS 6 — CAT-balk (rechtsboven op elk scherm behalve de Console).

RX-status, band ‹ / ›, frequentie met radio · band, rotorrichting en een knop
naar de Console. Alle radiobediening loopt via CatController.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget, QFrame

from . import style as S
from .bands import format_freq
from .cat_controller import CatController
from .glass import GlassPanel, IconButton, icon, label
from .strings import t


class CatBar(GlassPanel):
    open_console = Signal()

    def __init__(self, cat: CatController, cfg, parent=None):
        super().__init__(parent)
        self._cat = cat
        self._cfg = cfg
        self.setFixedSize(S.CATBAR_W, S.TOPBAR_H)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 8, 0)
        lay.setSpacing(8)

        self.rx = label("RX", S.mono_font(11, QFont.Weight.Bold), S.GREEN)
        lay.addWidget(self.rx, 0, Qt.AlignmentFlag.AlignVCenter)

        self.down = IconButton(icon("left"), t("cat.band_down"), size=30)
        self.down.clicked.connect(lambda: self._cat.band_step(-1))
        lay.addWidget(self.down)

        col = QVBoxLayout()
        col.setSpacing(0)
        self.freq = label("—", S.mono_font(18, QFont.Weight.Bold), S.TEXT)
        self.freq.setTextFormat(Qt.TextFormat.RichText)
        self.sub = label("", S.ui_font(10), S.MUTED)
        col.addStretch(1)
        col.addWidget(self.freq)
        col.addWidget(self.sub)
        col.addStretch(1)
        holder = QWidget()
        holder.setLayout(col)
        holder.setStyleSheet("background: transparent;")
        lay.addWidget(holder, 1)

        self.up = IconButton(icon("right"), t("cat.band_up"), size=30)
        self.up.clicked.connect(lambda: self._cat.band_step(+1))
        lay.addWidget(self.up)

        sep = QFrame()
        sep.setFixedSize(1, 28)
        sep.setStyleSheet("background: rgba(255,255,255,0.10);")
        lay.addWidget(sep)

        self.rotor = label("", S.mono_font(12), S.CYAN_LIGHT)
        self.rotor.setToolTip(t("cat.rotator"))
        lay.addWidget(self.rotor)

        self.console_btn = IconButton(icon("console"), t("cat.open_console"), size=34, accent=True)
        self.console_btn.clicked.connect(self.open_console)
        lay.addWidget(self.console_btn)

        cat.freq_changed.connect(lambda _hz: self.refresh())
        cat.state_changed.connect(lambda _st: self.refresh())
        self.refresh()

    def set_rotor_heading(self, deg: float | None):
        self.rotor.setText("" if deg is None else f"{deg:.0f}°")

    def refresh(self):
        st = self._cat.state
        online = st == "online"
        for b in (self.down, self.up):
            b.setEnabled(online)
        if online:
            main, rest = format_freq(self._cat.freq)
            self.freq.setText(f"{main}<span style='color:{S.MUTED}'>{rest}</span>")
            from modules.band_colors import band_color
            b = self._cat.band
            parts = [self._cat.radio_name, f"<span style='color:{band_color(b)}'>{b}</span>" if b else ""]
            self.sub.setText(" · ".join(p for p in parts if p))
            self.rx.setText("RX")
            self.rx.setStyleSheet(f"color: {S.GREEN}; background: rgba(61,220,132,0.12);"
                                  " border-radius: 6px; padding: 3px 6px;")
        else:
            msg = {"off": t("cat.off"), "connecting": t("cat.connecting"),
                   "offline": t("cat.offline"), "lost": t("cat.lost")}.get(st, "")
            self.freq.setText("—")
            self.sub.setText(msg)
            self.rx.setText("CAT")
            self.rx.setStyleSheet(f"color: {S.MUTED}; background: rgba(255,255,255,0.06);"
                                  " border-radius: 6px; padding: 3px 6px;")
