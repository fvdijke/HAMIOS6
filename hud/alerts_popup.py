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
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QStackedWidget, QVBoxLayout

from . import style as S
from .embed import as_widget
from .glass import GlassPanel, IconButton, icon
from .strings import t


from modules.panels5 import AlertsWidget  # noqa: E402


class HudAlertsWidget(AlertsWidget):
    """Het v5-meldingenpaneel (zelfde regels en drempels), getekend als HUD-tegels."""

    def _build_items(self, items: list[tuple]):
        from PySide6.QtWidgets import QFrame, QLabel, QWidget
        from .glass import label
        from .overview_popup import _hud_color
        box = QWidget()
        box.setStyleSheet("background: transparent;")
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 4, 0)
        v.setSpacing(6)
        if not items:
            v.addWidget(label(tr_none(), S.ui_font(13), S.MUTED))
        for clr, ic, text, detail, tstr in items:
            col = _hud_color(clr)
            f = QFrame()
            f.setObjectName("alert")
            f.setStyleSheet("QFrame#alert { background: rgba(255,255,255,0.045);"
                            " border: 1px solid rgba(255,255,255,0.07);"
                            f" border-left: 3px solid {col}; border-radius: 10px; }}")
            h = QHBoxLayout(f)
            h.setContentsMargins(12, 9, 10, 9)
            h.setSpacing(10)
            i = QLabel(ic)
            i.setFont(S.ui_font(14))
            i.setStyleSheet("background: transparent; border: none;")
            i.setAlignment(Qt.AlignmentFlag.AlignTop)
            h.addWidget(i)
            col_v = QVBoxLayout()
            col_v.setSpacing(2)
            m = label(text, S.ui_font(13), S.TEXT)
            m.setWordWrap(True)
            m.setStyleSheet("color: %s; background: transparent; border: none;" % S.TEXT)
            col_v.addWidget(m)
            if detail:
                d = label(detail, S.ui_font(11), S.MUTED)
                d.setWordWrap(True)
                d.setStyleSheet("color: %s; background: transparent; border: none;" % S.MUTED)
                col_v.addWidget(d)
            h.addLayout(col_v, 1)
            if tstr:
                ts = label(tstr, S.mono_font(11), S.MUTED)
                ts.setStyleSheet("color: %s; background: transparent; border: none;" % S.MUTED)
                ts.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
                h.addWidget(ts)
            v.addWidget(f)
        v.addStretch(1)
        self._scroll.setWidget(box)
        self._scroll.viewport().setStyleSheet("background: transparent;")
        from modules.i18n import tr
        n = len(items)
        self._count_lbl.setText(tr("alerts.count1" if n == 1 else "alerts.count", n=n))


def tr_none() -> str:
    from modules.i18n import tr
    return tr("alerts.none_active")


class AlertsPopup(GlassPanel):
    def __init__(self, core, parent=None):
        super().__init__(parent)                        # HUD-glas, zoals de andere panelen
        self._core = core
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 12, 12)
        v.setSpacing(6)
        head = QHBoxLayout()
        self.tabs = []                                  # Meldingen | Nieuws
        for i, key in enumerate(("alerts.title", "news.tab")):
            b = QPushButton(t(key))
            b.setCheckable(True)
            b.setFont(S.ui_font(12, QFont.Weight.DemiBold))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(f"QPushButton {{ color: {S.MUTED}; background: transparent; border: none;"
                            f" border-radius: 8px; padding: 5px 12px; }}"
                            f"QPushButton:checked {{ color: {S.ACCENT}; background: rgba(255,154,31,0.16); }}")
            b.clicked.connect(lambda _=False, n=i: self.show_tab(n))
            head.addWidget(b)
            self.tabs.append(b)
        head.addStretch(1)
        close = IconButton(icon("close"), t("set6.close"), size=30)
        close.clicked.connect(self.hide)
        head.addWidget(close)
        v.addLayout(head)

        self.aw = HudAlertsWidget(cfg=core.cfg)
        # elke melding die het v5-paneel zelf maakt telt mee op de bel
        orig = self.aw.add_alert
        self._feeding = False

        def counted(icon_, text, color, detail=""):
            orig(icon_, text, color, detail)
            if not self._feeding:
                core.alerts.bump()
        self.aw.add_alert = counted
        from .news_card import NewsList
        self.news = NewsList(core)
        self.pages = QStackedWidget()
        self.pages.setStyleSheet("QStackedWidget { background: transparent; }")   # niet de kleur van het venster
        self.pages.addWidget(as_widget(self.aw))
        self.pages.addWidget(self.news)
        v.addWidget(self.pages, 1)
        self.show_tab(0)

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

    def show_tab(self, i: int):
        self.pages.setCurrentIndex(i)
        for n, b in enumerate(self.tabs):
            b.setChecked(n == i)

    def toggle(self):
        if self.isHidden():
            self.show()
            self.raise_()
            self._core.alerts.mark_read()
        else:
            self.hide()
