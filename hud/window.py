"""
HAMIOS 6 — hoofdvenster met de Focus HUD.

Opbouw (van achter naar voor):
  core.map        de echte wereldkaart (v5-MapView met alle lagen) — zichtbaar
                  achter schermen met backdrop "map" (Map, straks Sats)
  MapBackdrop     vervaagde momentopname van die kaart, achter de andere schermen
  views           zes schermen in een QStackedWidget, in het inhoudsvlak
  TopBar          linksboven, over de volle breedte min de CAT-balk
  CatBar          rechtsboven (op de Console verborgen: daar zit de volledige radio)
  Dock            onderaan in het midden; rechts de knoppen van het actieve scherm

Zonder Core (tests, of als de kaart niet kan laden) toont het venster de
statische kaartafbeelding en voor elk scherm de plaatshouder.

Sneltoetsen: Ctrl+1…6 kiest een scherm, Ctrl+K springt naar het zoekveld.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QRect, Signal, QTimer
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import QMainWindow, QWidget, QStackedWidget

from modules.config import save_config
from modules.i18n import tr
from modules.version import VERSION_LABEL

from . import map_styles as MS
from . import style as S
from .backdrop import MapBackdrop
from .cat_controller import CatController
from .catbar import CatBar
from .dock import Dock, VIEWS
from .topbar import TopBar
from .views import create_view

_LEVEL_CHIP = {0: "poor", 1: "fair", 2: "good", 3: "good"}


class HudWindow(QMainWindow):
    view_changed = Signal(str)

    def __init__(self, cfg, cat: CatController | None = None, core=None, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.core = core
        self.setWindowTitle(f"HAMIOS {VERSION_LABEL}")
        self.setMinimumSize(1280, 800)
        self.cat = cat or CatController(cfg, self)

        root = QWidget()
        root.setStyleSheet(f"background: {S.BG};")
        self.setCentralWidget(root)
        self._root = root

        self.map = None
        if core is not None:
            self.map = core.map
            self.map.setParent(root)
            self.map.setBackgroundBrush(QColor(S.BG))
        self.backdrop = MapBackdrop(root)

        self.stack = QStackedWidget(root)
        self.stack.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.stack.setStyleSheet("background: transparent;")
        self.views: dict[str, QWidget] = {}
        for key in VIEWS:
            v = self._make_view(key)
            self.views[key] = v
            self.stack.addWidget(v)

        self.topbar = TopBar(root)
        self.catbar = CatBar(self.cat, cfg, root)
        self.dock = Dock(root)

        self.dock.view_selected.connect(self.show_view)
        self.catbar.open_console.connect(lambda: self.dock.select("console"))
        self.topbar.alerts_requested.connect(self._on_alerts)

        if core is not None:
            core.advice_updated.connect(self._on_advice)
            core.alerts.changed.connect(lambda: self.topbar.set_alert_count(core.alerts.unread))
            core.map_style_changed.connect(self._on_map_style)
            self._on_map_style(core.map.style)

        for i, key in enumerate(VIEWS, start=1):
            QShortcut(QKeySequence(f"Ctrl+{i}"), self, activated=lambda k=key: self.dock.select(k))
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.topbar.focus_search)

        self.current = ""
        start = getattr(cfg, "hud_view", "map")
        self.dock.select(start if start in VIEWS else "map")

    def _make_view(self, key: str) -> QWidget:
        if self.core is not None:
            if key == "map":
                from .map_page import MapPage
                return MapPage(self.core)
            if key == "bands":
                from .bands_page import BandsPage
                return BandsPage(self.core)
            if key == "console":
                from .console_page import ConsolePage
                return ConsolePage(self.core)
            if key == "sats":
                from .sats_page import SatsPage
                return SatsPage(self.core)
            if key == "listen":
                from .listen_page import ListenPage
                return ListenPage(self.core)
            if key == "space":
                from .space_page import SpacePage
                return SpacePage(self.core)
        return create_view(key)

    # ── schermen ──────────────────────────────────────────────────────────────
    def show_view(self, key: str):
        view = self.views[key]
        mode = getattr(view, "backdrop", "blur")
        if mode == "sharp" and self.map is not None:
            mode = "map"                       # scherpe kaart = de echte kaart
        if mode == "map" and self.map is None:
            mode = "sharp"                     # geen Core: statische kaart
        if mode == "blur" and self.map is not None and self.map.isVisible():
            self.backdrop.set_source(self.map.grab())
        self.stack.setCurrentWidget(view)
        if self.map is not None:
            self.map.setVisible(mode == "map")
        self.backdrop.setVisible(mode != "map")
        self.backdrop.set_mode("blur" if mode == "blur" else "sharp")
        self.catbar.setVisible(key != "console")
        self.dock.set_panel_buttons(view.dock_buttons() if hasattr(view, "dock_buttons") else [])
        self.current = key
        if getattr(self.cfg, "hud_view", "") != key:
            self.cfg.hud_view = key
        self._layout()
        self.view_changed.emit(key)

    # ── koppelingen met de kern ───────────────────────────────────────────────
    def _on_advice(self, adv):
        from modules.advice_panel import _region
        lvl = tr(f"adv.level.{adv.level}")
        self.topbar.set_status(lvl, _LEVEL_CHIP.get(adv.level, "none"))
        if adv.recs:
            r = adv.recs[0]
            text = tr("adv.verdict", level=lvl, band=r.band, region=_region(r.region))
        else:
            text = tr("adv.verdict_none", level=lvl)
        events = [tr(e.key, **e.params) for e in adv.events if e.level in ("red", "amber")][:1]
        self.topbar.set_summary("  ·  ".join([text] + events))

    def _on_alerts(self):
        if self.core is not None:
            self.core.alerts.mark_read()       # meldingen-scherm: fase 4

    def _on_map_style(self, style: str):
        a = MS.GLASS_ALPHA.get(style, 200)
        S.GLASS_FILL.setAlpha(a)
        if self.map is not None and not self.backdrop.isHidden():
            self.backdrop.set_source(self.map.grab())
        self._root.update()

    # ── indeling ──────────────────────────────────────────────────────────────
    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._layout()

    def _layout(self):
        r = self._root.rect()
        m = S.MARGIN
        if self.map is not None:
            self.map.setGeometry(r)
        self.backdrop.setGeometry(r)
        cat_visible = not self.catbar.isHidden()
        top_w = r.width() - 2 * m - ((S.CATBAR_W + S.GAP) if cat_visible else 0)
        self.topbar.setGeometry(m, m, max(400, top_w), S.TOPBAR_H)
        self.catbar.move(r.width() - m - S.CATBAR_W, m)
        dw = self.dock.preferred_width()
        self.dock.setGeometry((r.width() - dw) // 2, r.height() - m - S.DOCK_H, dw, S.DOCK_H)
        top = m + S.TOPBAR_H + m
        bottom = r.height() - m - S.DOCK_H - m
        self.stack.setGeometry(QRect(m, top, r.width() - 2 * m, max(100, bottom - top)))
        for w in (self.stack, self.topbar, self.catbar, self.dock):
            w.raise_()

    def closeEvent(self, ev):
        self.cat.stop()
        if self.core is not None:
            self.core.stop()
        save_config(self.cfg)
        super().closeEvent(ev)
