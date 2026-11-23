"""
HAMIOS 6 — Listen view: frequentielijsten om naar te luisteren.

Drie tabbladen met de v5-lijsten, nu als onderdeel van het scherm in plaats
van losse vensters — met al hun zoek- en filtermogelijkheden en afstemmen via
CAT (klik op een regel):
  • Broadcast (EiBi)   — omroepschema's van eibispace.de
  • Numbers stations   — SpyStations
  • Digital modes      — FT8/FT4/WSPR/… frequenties per band
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                               QStackedWidget, QButtonGroup)

from . import style as S
from .embed import as_widget
from .glass import GlassPanel, caps_label, label
from .strings import t


class ListenPage(QWidget):
    backdrop = "blur"
    TABS = ["eibi", "spy", "digital"]
    current = ""

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self.key = "listen"
        self._core = core
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.panel = GlassPanel(self)
        v = QVBoxLayout(self.panel)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(4)
        self.group = QButtonGroup(self)
        self.tab_buttons: dict[str, QPushButton] = {}
        for key in self.TABS:
            b = QPushButton(t(f"listen.{key}"))
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFont(S.ui_font(13, QFont.Weight.DemiBold))
            b.setFixedHeight(36)
            b.setStyleSheet(f"QPushButton {{ color: {S.TEXT_2}; background: transparent; border: none;"
                            f" border-radius: 9px; padding: 0 16px; }}"
                            f"QPushButton:checked {{ color: {S.ACCENT_INK}; background: {S.ACCENT}; }}"
                            f"QPushButton:hover:!checked {{ background: rgba(255,255,255,0.06); }}")
            b.clicked.connect(lambda _=False, k=key: self.select(k))
            self.group.addButton(b)
            head.addWidget(b)
            self.tab_buttons[key] = b
        head.addStretch(1)
        self.hint = label(t("listen.hint"), S.ui_font(12), S.MUTED)
        head.addWidget(self.hint)
        v.addLayout(head)
        self.stack = QStackedWidget()
        self._built: dict[str, QWidget] = {}
        v.addWidget(self.stack, 1)
        self.select("eibi")

    def _make(self, key: str) -> QWidget:
        """Lijsten pas bouwen als je het tabblad opent (EiBi laadt een groot bestand)."""
        if key == "eibi":                         # eigen HUD-scherm (mock-up), met paneel rechts
            from .eibi_view import EibiView
            self.eibi = EibiView(self._core, side_parent=self)
            return self.eibi
        if key == "spy":
            from modules.spy_dialog import SpyStationsDialog
            w = SpyStationsDialog(self)
        else:
            from modules.ft8_dialog import Ft8Dialog
            w = Ft8Dialog(self)
        if hasattr(w, "freq_selected"):
            w.freq_selected.connect(lambda hz: self._core.cat.note_tuned(hz)
                                    if self._core.cat and self._core.cat.state == "online" else None)
        return as_widget(w)

    def select(self, key: str):
        if key not in self._built:
            w = self._make(key)
            self._built[key] = w
            self.stack.addWidget(w)
        self.stack.setCurrentWidget(self._built[key])
        for k, b in self.tab_buttons.items():
            b.setChecked(k == key)
        self.current = key
        self.hint.setVisible(key != "eibi")
        self._place()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._place()

    def _place(self):
        side = getattr(getattr(self, "eibi", None), "side", None)
        show = side is not None and getattr(self, "current", "") == "eibi"
        if side is not None:
            side.setVisible(show)
        if show:
            sw = S.CATBAR_W
            self.panel.setGeometry(0, 0, self.width() - sw - S.GAP, self.height())
            side.setGeometry(self.width() - sw, 0, sw, self.height())
        else:
            self.panel.setGeometry(self.rect())
