"""
HAMIOS 6 — meldingenlijst onder de bel.

Het v5-meldingenpaneel (AlertsWidget) doet het echte werk: NOAA-meldingen,
drempels voor K-index, X-flares en betrouwbaarheid, en de satellieten die nu
boven je horizon staan. Alles wat de kern meldt (gebeurtenissen, bliksem,
watchlist, satellietpassen, verouderde TLE) komt er ook in. De bel telt elke
nieuwe melding, ook die het v5-paneel zelf maakt.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout

from . import style as S
from .embed import as_widget
from .glass import GlassPanel, IconButton, caps_label, icon
from .strings import t


class AlertsPopup(GlassPanel):
    def __init__(self, core, parent=None):
        super().__init__(parent, fill=QColor(9, 13, 19, 240), stroke=QColor(255, 255, 255, 34))
        self._core = core
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 12, 12)
        v.setSpacing(6)
        head = QHBoxLayout()
        head.addWidget(caps_label(t("alerts.title")))
        head.addStretch(1)
        close = IconButton(icon("close"), t("set6.close"), size=30)
        close.clicked.connect(self.hide)
        head.addWidget(close)
        v.addLayout(head)

        from modules.panels5 import AlertsWidget
        self.aw = AlertsWidget(cfg=core.cfg)
        # elke melding die het v5-paneel zelf maakt telt mee op de bel
        orig = self.aw.add_alert
        self._feeding = False

        def counted(icon_, text, color, detail=""):
            orig(icon_, text, color, detail)
            if not self._feeding:
                core.alerts.bump()
        self.aw.add_alert = counted
        v.addWidget(as_widget(self.aw), 1)

        core.data_mgr.alerts_ready.connect(self.aw.set_data)
        core.data_mgr.solar_ready.connect(self.aw.set_solar_data)
        core.alerts.added.connect(self._from_core)
        self._sat = QTimer(self)
        self._sat.timeout.connect(lambda: self.aw.set_sat_zone(core.sat_visible_now))
        self._sat.start(30_000)
        self.hide()

    def _from_core(self, a):
        self._feeding = True                 # al geteld door AlertCenter.add
        try:
            self.aw.add_alert(a.icon, a.text, a.color, a.source)
        finally:
            self._feeding = False

    def toggle(self):
        if self.isHidden():
            self.show()
            self.raise_()
            self._core.alerts.mark_read()
        else:
            self.hide()
