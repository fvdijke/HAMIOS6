"""
HAMIOS 6 — propagatie-overzicht als pop-up (zoals het v5-paneel).

Op elk scherm op te roepen met de knop Overzicht in het dock. Het glaspaneel
zweeft boven het dock. De inhoud (welke kaartjes, de teksten, het knipperende
stipje bij een wijziging) komt uit het v5-onderdeel PropTipsWidget; alleen het
tekenen van de kaartjes is HUD: rijen zoals in de Briefing, met een stip in de
statuskleur, zo hoog als hun tekst. Het paneel zelf is zo hoog als de kaartjes
samen, tot je het zelf een formaat geeft.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout

from modules.summary_panel import PropTipsWidget, _PulseDot

from . import style as S
from .glass import GlassPanel, caps_label
from .strings import t

# v5-kleuren van de kaartjes → HUD-kleuren (zelfde betekenis)
_COLOR = {
    "#4caf50": S.GREEN, "#f44336": S.RED, "#ffc107": S.AMBER, "#ff9800": S.ACCENT,
    "#2196f3": S.CYAN, "#03a9f4": S.CYAN, "#64b5f6": S.CYAN, "#29b6f6": S.CYAN,
    "#ef5350": S.RED, "#ffa726": S.ACCENT, "#fff176": S.AMBER, "#4fc3f7": S.CYAN,
    "#ff8a8a": S.RED, "#3fd0ff": S.CYAN,
}


def _hud_color(c: str) -> str:
    from modules.theme import ACCENT as V5_ACCENT, TEXT_DIM
    c0 = (c or "").lower()
    if c0 == str(TEXT_DIM).lower():
        return S.MUTED
    if c0 == str(V5_ACCENT).lower():
        return S.ACCENT
    return _COLOR.get(c0, c or S.TEXT_2)


class HudPropTips(PropTipsWidget):
    """Het v5-overzicht, met HUD-kaartjes die zo hoog zijn als hun tekst."""

    CARD_H = 0
    CARD_MIN_W = 300
    content_changed = Signal()

    def __init__(self, cfg=None, parent=None):
        super().__init__(cfg=cfg, parent=parent)
        self.layout().setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(8)
        self._cards_widget.setStyleSheet("background: transparent;")
        for sc in self.findChildren(QScrollArea):
            sc.setStyleSheet("QScrollArea { background: transparent; border: none; }"
                             "QScrollBar:vertical { width: 8px; background: transparent; }"
                             "QScrollBar::handle:vertical { background: rgba(255,255,255,0.18);"
                             " border-radius: 4px; min-height: 24px; }"
                             "QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }")
            sc.viewport().setStyleSheet("background: transparent;")

    def _make_card(self, icon_txt: str, text: str, color: str, changed: bool):
        col = _hud_color(color)
        dim = col == S.MUTED
        frame = QFrame()
        frame.setObjectName("tip")
        frame.setStyleSheet("QFrame#tip { background: rgba(255,255,255,0.04); border: none; border-radius: 8px; }")
        h = QHBoxLayout(frame)
        h.setContentsMargins(10, 8, 10, 8)
        h.setSpacing(10)
        # stip in de statuskleur (zoals elders in de HUD) in plaats van het v5-emoji
        dot_col = QVBoxLayout()
        dot_col.setContentsMargins(0, 5, 0, 0)          # midden van de eerste tekstregel
        ic = QFrame()
        ic.setObjectName("tipdot")
        ic.setFixedSize(8, 8)
        ic.setStyleSheet(f"QFrame#tipdot {{ background: {col}; border: none; border-radius: 4px; }}")
        dot_col.addWidget(ic)
        dot_col.addStretch(1)
        h.addLayout(dot_col)
        lbl = QLabel(text)
        lbl.setFont(S.ui_font(12))
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"color: {S.MUTED if dim else S.TEXT}; background: transparent; border: none;")
        lbl.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        h.addWidget(lbl, 1)
        dot = None
        if changed:
            dot = _PulseDot()
            dot.setFont(QFont(S.ui_font().family(), 9))
            h.addWidget(dot, 0, Qt.AlignmentFlag.AlignTop)
        return frame, dot

    def _build_cards(self, tips):
        super()._build_cards(tips)
        QTimer.singleShot(0, self, self.content_changed.emit)

    def _place_cards(self):
        super()._place_cards()
        QTimer.singleShot(0, self, self.content_changed.emit)

    def content_height(self, width: int) -> int:
        """Hoogte die de kaartjes nodig hebben bij deze breedte."""
        w = self._cards_widget
        if w.hasHeightForWidth():
            return w.heightForWidth(width)
        return w.sizeHint().height()


class OverviewPopup(GlassPanel):
    closed = Signal()
    resized = Signal()                 # inhoud veranderd → venster past de hoogte aan

    def __init__(self, core, parent=None):
        super().__init__(parent)                  # zelfde glas als de andere panelen (semi-transparant)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 12)      # als EmbedPanel; greep en kruisje komen van make_movable
        v.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(caps_label(t("dock.overview_title")))
        head.addStretch(1)
        v.addLayout(head)
        self._pref_h = -1
        self._pref_timer = QTimer(self)          # meerdere wijzigingen → één keer opnieuw indelen
        self._pref_timer.setSingleShot(True)
        self._pref_timer.setInterval(0)
        self._pref_timer.timeout.connect(self._content_changed)

        self.tips = HudPropTips(cfg=core.cfg)
        self.tips.setStyleSheet("background: transparent;")
        v.addWidget(self.tips, 1)
        if core.solar:                                   # meteen vullen, niet wachten op de volgende verversing
            self.tips.set_data(core.solar)
        core.data_mgr.solar_ready.connect(self.tips.set_data)
        core.propagation_updated.connect(self.tips._rebuild)
        self.tips.content_changed.connect(self._pref_timer.start)
        self.hide()

    def _content_changed(self):
        """Alleen opnieuw indelen als de benodigde hoogte echt anders is. Anders
        roept elke nieuwe kolomindeling een nieuwe indeling van het venster op en
        loopt HAMIOS vast tijdens het slepen van een rand."""
        if self.isHidden():
            return
        h = self.preferred_height(self.width())
        if h != self._pref_h:
            self._pref_h = h
            self.resized.emit()

    def preferred_height(self, width: int) -> int:
        m = self.layout().contentsMargins()          # boven: incl. de strook voor de greep
        inner = width - m.left() - m.right()
        head = m.top() + caps_label("X").sizeHint().height() + self.layout().spacing() + m.bottom()
        return head + self.tips.content_height(inner) + 4

    def hide_popup(self):
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.hide_popup()
            return
        super().keyPressEvent(ev)
