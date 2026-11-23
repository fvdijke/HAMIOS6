"""
HAMIOS 6 — Space view: ruimteweer en de ionosfeer.

  links    Solar / ionosfeer (SFI, SSN, K, A, X-ray, zonnewind, Bz)
           en de stormverwachting met het 27-dagen-vooruitzicht (NOAA)
  midden   grafieken in tabbladen (Kp 48 u, Bz 24 u, X-ray 24 u, zon- en
           bandgeschiedenis) en Model vs reality
  rechts   ionosondes: je eigen ionosonde en de stations in de buurt

Alle onderdelen zijn de v5-panelen, gevoed door dezelfde NOAA-gegevens als de
rest van HAMIOS 6 (Core.data_mgr).
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QStackedWidget, QButtonGroup

from . import style as S
from .embed import EmbedPanel, as_widget
from .glass import GlassPanel, caps_label
from .strings import t


class SpacePage(QWidget):
    backdrop = "blur"

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self.key = "space"
        self._core = core
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        dm, cfg = core.data_mgr, core.cfg

        from modules.charts import SolarParamsWidget, KpChart, BzChart, XrayChart
        from modules.panels5 import StormFcWidget, SolarHistChart, BandHistChart
        from modules.extra_panels import IonosondeWidget
        from modules.verify import VerifyWidget

        solar = SolarParamsWidget()
        dm.solar_ready.connect(solar.set_data)
        self.solar = EmbedPanel(t("space.solar"), solar, self)

        storm = StormFcWidget()
        dm.storm_ready.connect(storm.set_data)
        dm.outlook_ready.connect(storm.set_outlook)
        self.storm = EmbedPanel(t("space.storm"), storm, self)

        # grafieken met tabbladen
        self.charts = GlassPanel(self)
        cv = QVBoxLayout(self.charts)
        cv.setContentsMargins(16, 12, 16, 12)
        cv.setSpacing(8)
        bar = QHBoxLayout()
        bar.addWidget(caps_label(t("space.charts")))
        bar.addSpacing(12)
        self.chart_stack = QStackedWidget()
        self.chart_group = QButtonGroup(self)
        kp, bz, xr = KpChart(), BzChart(), XrayChart()
        dm.kp_ready.connect(kp.set_data)
        dm.bz_ready.connect(bz.set_data)
        dm.xray_ready.connect(xr.set_data)
        sh, bh = SolarHistChart(), BandHistChart()
        dm.solar_ready.connect(sh.set_data)
        dm.solar_ready.connect(bh.set_data)
        self.chart_buttons = []
        for i, (key, w) in enumerate((("kp", kp), ("bz", bz), ("xray", xr), ("solar_hist", sh),
                                      ("band_hist", bh))):
            b = QPushButton(t(f"space.chart.{key}"))
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFont(S.ui_font(12))
            b.setFixedHeight(28)
            b.setStyleSheet(f"QPushButton {{ color: {S.MUTED}; background: transparent; border: none;"
                            f" border-radius: 7px; padding: 0 10px; }}"
                            f"QPushButton:checked {{ color: {S.ACCENT}; background: rgba(255,154,31,0.16); }}")
            b.clicked.connect(lambda _=False, n=i: self.chart_stack.setCurrentIndex(n))
            self.chart_group.addButton(b)
            bar.addWidget(b)
            self.chart_buttons.append(b)
            self.chart_stack.addWidget(as_widget(w))
        bar.addStretch(1)
        cv.addLayout(bar)
        cv.addWidget(self.chart_stack, 1)

        self.verify = EmbedPanel(t("space.verify"), VerifyWidget(core.verifier), self)
        self.iono = EmbedPanel(t("space.iono"), IonosondeWidget(cfg=cfg), self)
        from .sun_panel import SunPanel
        self.sun = SunPanel(core, self)                  # zonnevlekken (SDO + NOAA)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        full, h, g = self.width(), self.height(), S.GAP
        w = min(full, S.SPACE_MAX_W)                 # compact: niet over de hele schermbreedte
        x0 = (full - w) // 2
        lw = min(400, int(w * 0.28))
        rw = min(440, int(w * 0.30))
        mw = w - lw - rw - 2 * g
        top = int(h * 0.42)
        self.solar.setGeometry(x0, 0, lw, top)
        self.storm.setGeometry(x0, top + g, lw, h - top - g)
        ch = int(h * 0.5)
        self.charts.setGeometry(x0 + lw + g, 0, mw, ch)
        self.verify.setGeometry(x0 + lw + g, ch + g, mw, h - ch - g)
        ih = int(h * 0.48)
        self.iono.setGeometry(x0 + w - rw, 0, rw, ih)
        self.sun.setGeometry(x0 + w - rw, ih + g, rw, h - ih - g)
