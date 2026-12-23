"""
HAMIOS 6 — Space view: ruimteweer en de ionosfeer.

  links    Solar / ionosfeer (SFI, SSN, K, A, X-ray, zonnewind, Bz), het ruimteweer
           van nu met de gevolgen op de QTH (hud/space_now.py)
           en de stormverwachting met het 27-dagen-vooruitzicht (NOAA)
  midden   grafieken in tabbladen (Kp 48 u, Bz 24 u, X-ray 24 u, zon- en
           bandgeschiedenis, Model vs reality) en daaronder Meteor scatter (6.2)
  rechts   ionosondes: je eigen ionosonde en de stations in de buurt, de zonnevlekken
           en het propagatie-overzicht (op een breed scherm in een eigen kolom)

De meeste onderdelen zijn de v5-panelen, gevoed door dezelfde NOAA-gegevens als de
rest van HAMIOS 6 (Core.data_mgr); Meteor scatter is nieuw (hud/meteor_panel.py).
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QStackedWidget, QButtonGroup, QScrollArea

from . import style as S
from .embed import EmbedPanel, as_widget
from .glass import GlassPanel, caps_label
from .overview_popup import OverviewPopup
from .strings import t

WIDE = 1640          # page width from which the overview gets a column of its own


class _Overview(OverviewPopup):
    """The propagation overview as a fixed panel of this page (Esc does not hide it). It is always as
    tall as its cards, so it needs no scroll bar of its own: the page scrolls."""

    def __init__(self, core, parent=None):
        super().__init__(core, parent)
        for sc in self.tips.findChildren(QScrollArea):
            sc.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def hide_popup(self):
        pass


class SpacePage(QWidget):
    backdrop = "blur"

    def __init__(self, core, parent=None):
        super().__init__(parent)
        self.key = "space"
        self._core = core
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        dm, cfg = core.data_mgr, core.cfg
        self.scroll = QScrollArea(self)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; }"
                                  "QScrollBar:vertical { width: 8px; background: transparent; }"
                                  "QScrollBar::handle:vertical { background: rgba(255,255,255,0.22);"
                                  " border-radius: 4px; min-height: 30px; }"
                                  "QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }")
        self.scroll.viewport().setAutoFillBackground(False)
        self.body = QWidget()
        self.body.setObjectName("spacebody")
        self.body.setStyleSheet("QWidget#spacebody { background: transparent; }")
        self.scroll.setWidget(self.body)
        self.scroll.viewport().setStyleSheet("background: transparent;")

        from modules.charts import SolarParamsWidget, KpChart, BzChart, XrayChart
        from modules.panels5 import StormFcWidget, SolarHistChart, BandHistChart
        from modules.extra_panels import IonosondeWidget
        from modules.verify import VerifyWidget

        solar = SolarParamsWidget()
        dm.solar_ready.connect(solar.set_data)
        self.solar = EmbedPanel(t("space.solar"), solar, self.body)

        storm = StormFcWidget()
        dm.storm_ready.connect(storm.set_data)
        dm.outlook_ready.connect(storm.set_outlook)
        self.storm = EmbedPanel(t("space.storm"), storm, self.body)

        # grafieken met tabbladen
        self.charts = GlassPanel(self.body)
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
        self.meteor = MeteorPanel(core, self.body)            # meteor scatter (6.2)
        self.iono = EmbedPanel(t("space.iono"), IonosondeWidget(cfg=cfg), self.body)
        from .sun_panel import SunPanel
        self.sun = SunPanel(core, self.body)                  # zonnevlekken (SDO + NOAA)
        from .space_now import SpaceNowPanel
        self.now = SpaceNowPanel(core, self.body)        # NOAA scales, effects at the QTH, messages
        self.overview = _Overview(core, self.body)       # propagation overview, always here
        self.overview.show()
        self._later = QTimer(self)                       # content changed: one new layout
        self._later.setSingleShot(True)
        self._later.setInterval(100)
        self._later.timeout.connect(self.relayout)
        self.overview.tips.content_changed.connect(self._later.start)
        for p in (self.solar, self.now, self.storm, self.charts, self.meteor, self.iono, self.sun):
            p.installEventFilter(self)               # a panel's content asks for another size

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.LayoutRequest:
            self._later.start()
        return False

    def showEvent(self, ev):
        super().showEvent(ev)
        self.relayout()                              # the overview fills its cards when shown

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.scroll.setGeometry(self.rect())
        self.relayout()

    def relayout(self):
        """Columns of panels, each as tall as its content; higher than the window: the page scrolls."""
        full, h, g = self.width(), self.height(), S.GAP
        if full < 50 or h < 50:
            return
        wide = full >= WIDE                          # room for the overview in a column of its own
        w = min(full - 10, S.SPACE_WIDE_W if wide else S.SPACE_MAX_W)       # 10: the scroll bar
        x0 = (full - 10 - w) // 2
        lw = min(400, int(w * (0.22 if wide else 0.28)))
        rw = min(440, int(w * (0.24 if wide else 0.30)))
        ow = min(420, int(w * 0.22)) if wide else rw
        mw = w - lw - rw - 2 * g - (ow + g if wide else 0)
        # the charts keep a sensible aspect ratio (no stretched charts on a tall screen)
        ch = min(int(h * 0.47), max(self.charts.minimumSizeHint().height(), int(mw * 0.62)))
        mh = max(self._want(self.meteor, mw), min(h - ch - g, int(mw * 0.74)))    # its bar chart grows with it
        # six tabs: do they not fit, then without the heading 'Charts' (the buttons say enough)
        need = sum(b.sizeHint().width() for b in self.chart_buttons) + 6 * self.chart_bar.spacing() + 32
        self.charts_caps.setVisible(need + self.charts_caps.sizeHint().width() + 12 <= mw)
        columns = [(lw, [(self.solar, None), (self.now, None)]),
                   (mw, [(self.charts, ch), (self.meteor, mh)]),
                   (rw, [(self.iono, None), (self.sun, None)])]
        over = (self.overview, self.overview.preferred_height(ow))
        columns[2 if wide else 0][1].append((self.storm, None))
        if wide:
            columns.append((ow, [over]))
        else:
            columns[2][1].append(over)
        x, bottom = x0, 0
        for cw, panels in columns:
            y = 0
            for p, want in panels:
                ph = self._want(p, cw) if want is None else want
                p.setGeometry(x, y, cw, ph)
                y += ph + g
            bottom = max(bottom, y - g)
            x += cw + g
        self.body.setFixedSize(full - 10 if bottom > h else full, max(h, bottom))

    @staticmethod
    def _want(p, width: int) -> int:
        lay = p.layout()
        if lay is not None and lay.hasHeightForWidth():
            return max(p.minimumSizeHint().height(), lay.heightForWidth(width))
        return max(p.minimumSizeHint().height(), p.sizeHint().height())
