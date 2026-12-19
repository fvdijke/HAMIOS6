"""
HAMIOS 6 — Space view: ruimteweer en de ionosfeer.

  links    Solar / ionosfeer (SFI, SSN, K, A, X-ray, zonnewind, Bz)
           en de stormverwachting met het 27-dagen-vooruitzicht (NOAA)
  midden   grafieken in tabbladen (Kp 48 u, Bz 24 u, X-ray 24 u, zon- en
           bandgeschiedenis, Model vs reality) en daaronder Meteor scatter (6.2)
  rechts   ionosondes: je eigen ionosonde en de stations in de buurt

De meeste onderdelen zijn de v5-panelen, gevoed door dezelfde NOAA-gegevens als de
rest van HAMIOS 6 (Core.data_mgr); Meteor scatter is nieuw (hud/meteor_panel.py).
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
        self.charts_caps = caps_label(t("space.charts"))
        bar.addWidget(self.charts_caps)
        bar.addSpacing(12)
        self.chart_bar = bar
        self.chart_stack = QStackedWidget()
        self.chart_group = QButtonGroup(self)
        kp, bz, xr = KpChart(), BzChart(), XrayChart()
        dm.kp_ready.connect(kp.set_data)
        dm.bz_ready.connect(bz.set_data)
        dm.xray_ready.connect(xr.set_data)
        sh, bh = SolarHistChart(), BandHistChart()
        dm.solar_ready.connect(sh.set_data)
        dm.solar_ready.connect(bh.set_data)
        self.verify_w = VerifyWidget(core.verifier)      # 6.2: tabblad (onder de grafieken staat Meteor scatter)
        self.chart_buttons = []
        for i, (key, w) in enumerate((("kp", kp), ("bz", bz), ("xray", xr), ("solar_hist", sh),
                                      ("band_hist", bh), ("verify", self.verify_w))):
            b = QPushButton(t(f"space.chart.{key}"))
            b.setCheckable(True)
            b.setChecked(i == 0)
            if key == "verify":
                b.setToolTip(t("space.verify"))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFont(S.ui_font(12))
            b.setFixedHeight(28)
            b.setStyleSheet(f"QPushButton {{ color: {S.MUTED}; background: transparent; border: none;"
                            f" border-radius: 7px; padding: 0 8px; }}"
                            f"QPushButton:checked {{ color: {S.ACCENT}; background: rgba(255,154,31,0.16); }}")
            b.clicked.connect(lambda _=False, n=i: self.chart_stack.setCurrentIndex(n))
            self.chart_group.addButton(b)
            bar.addWidget(b)
            self.chart_buttons.append(b)
            self.chart_stack.addWidget(as_widget(w))
        bar.addStretch(1)
        cv.addLayout(bar)
        cv.addWidget(self.chart_stack, 1)

        from .meteor_panel import MeteorPanel
        self.meteor = MeteorPanel(core, self)            # meteor scatter (6.2)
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
        # side columns: each panel as tall as its content (with visible panel edges, panels that
        # filled the column looked stretched: rows spread out, empty space at the bottom)
        top, bot = self._fit_column(self.solar, self.storm, lw, h, g)
        self.solar.setGeometry(x0, 0, lw, top)
        self.storm.setGeometry(x0, top + g, lw, bot)
        # middle column: the charts keep a sensible aspect ratio and Meteor scatter is as tall as
        # its content; on a tall screen the room left over stays empty (no stretched charts)
        ch = min(int(h * 0.47), max(self.charts.minimumSizeHint().height(), int(mw * 0.62)))
        mh = min(h - ch - g, max(self._want(self.meteor, mw), int(mw * 0.74)))   # its bar chart grows with it
        self.charts.setGeometry(x0 + lw + g, 0, mw, ch)
        self.meteor.setGeometry(x0 + lw + g, ch + g, mw, mh)
        # zes tabbladen: past het niet, dan de kop 'Grafieken' weg (de knoppen zeggen genoeg)
        need = sum(b.sizeHint().width() for b in self.chart_buttons) + 6 * self.chart_bar.spacing() + 32
        self.charts_caps.setVisible(need + self.charts_caps.sizeHint().width() + 12 <= mw)
        ih, sh = self._fit_column(self.iono, self.sun, rw, h, g)
        self.iono.setGeometry(x0 + w - rw, 0, rw, ih)
        self.sun.setGeometry(x0 + w - rw, ih + g, rw, sh)

    @staticmethod
    def _want(p, width: int) -> int:
        lay = p.layout()
        if lay is not None and lay.hasHeightForWidth():
            return max(p.minimumSizeHint().height(), lay.heightForWidth(width))
        return max(p.minimumSizeHint().height(), p.sizeHint().height())

    @staticmethod
    def _fit_column(upper, lower, width: int, h: int, g: int) -> tuple[int, int]:
        """Heights for two stacked panels: their content height (heightForWidth where the layout
        has it), never more than the column; short on room, the upper one gives way first."""
        def want(p):
            lay = p.layout()
            if lay is not None and lay.hasHeightForWidth():
                return max(p.minimumSizeHint().height(), lay.heightForWidth(width))
            return max(p.minimumSizeHint().height(), p.sizeHint().height())
        wu, wl = want(upper), want(lower)
        if wu + g + wl <= h:
            return wu, wl
        lo = min(wl, max(lower.minimumSizeHint().height(), h // 2 - g))
        up = max(0, h - g - lo)
        return up, h - up - g
