"""
HAMIOS 6 — propagatie-overzicht als pop-up (zoals het v5-paneel).

Op elk scherm op te roepen met de knop Overzicht in het dock. Het glaspaneel
zweeft boven het dock; de inhoud is het v5-onderdeel PropTipsWidget (kaartjes
per onderwerp, knipperend stipje bij een wijziging), in HUD-stijl.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout

from . import style as S
from .embed import as_widget
from .glass import GlassPanel, IconButton, caps_label, icon
from .strings import t


class OverviewPopup(GlassPanel):
    closed = Signal()

    def __init__(self, core, parent=None):
        super().__init__(parent, fill=QColor(9, 13, 19, 240), stroke=QColor(255, 255, 255, 30))
        from modules.summary_panel import PropTipsWidget
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 12, 12, 14)
        v.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(caps_label(t("dock.overview_title")))
        head.addStretch(1)
        x = IconButton(icon("close"), t("dock.close"), size=30)
        x.clicked.connect(self.hide_popup)
        head.addWidget(x)
        v.addLayout(head)

        self.tips = PropTipsWidget(cfg=core.cfg)
        v.addWidget(as_widget(self.tips), 1)
        if core.solar:                                   # meteen vullen, niet wachten op de volgende verversing
            self.tips.set_data(core.solar)
        core.data_mgr.solar_ready.connect(self.tips.set_data)
        core.propagation_updated.connect(self.tips._rebuild)
        self.hide()

    def hide_popup(self):
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, ev):
        from PySide6.QtCore import Qt
        if ev.key() == Qt.Key.Key_Escape:
            self.hide_popup()
            return
        super().keyPressEvent(ev)
