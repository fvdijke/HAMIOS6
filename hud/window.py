"""
HAMIOS 6 — hoofdvenster met de Focus HUD.

Opbouw (van achter naar voor):
  MapBackdrop     de wereldkaart (scherp of vervaagd, per scherm)
  views           zes schermen in een QStackedWidget, in het inhoudsvlak
  TopBar          linksboven, over de volle breedte min de CAT-balk
  CatBar          rechtsboven (op de Console verborgen: daar zit de volledige radio)
  Dock            onderaan in het midden

Sneltoetsen: Ctrl+1…6 kiest een scherm, Ctrl+K springt naar het zoekveld,
Ctrl+, opent Instellingen.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QRect, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QMainWindow, QWidget, QStackedWidget

from modules.version import VERSION_LABEL

from . import style as S
from .backdrop import MapBackdrop
from .cat_controller import CatController
from .catbar import CatBar
from .dock import Dock, VIEWS
from .topbar import TopBar
from .views import create_view


class HudWindow(QMainWindow):
    view_changed = Signal(str)

    def __init__(self, cfg, cat: CatController | None = None, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle(f"HAMIOS {VERSION_LABEL}")
        self.setMinimumSize(1280, 800)
        self.cat = cat or CatController(cfg, self)

        root = QWidget()
        root.setStyleSheet(f"background: {S.BG};")
        self.setCentralWidget(root)
        self._root = root

        self.backdrop = MapBackdrop(root)

        self.stack = QStackedWidget(root)
        self.stack.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.stack.setStyleSheet("background: transparent;")
        self.views: dict[str, QWidget] = {}
        for key in VIEWS:
            v = create_view(key)
            self.views[key] = v
            self.stack.addWidget(v)

        self.topbar = TopBar(root)
        self.catbar = CatBar(self.cat, cfg, root)
        self.dock = Dock(root)

        self.dock.view_selected.connect(self.show_view)
        self.catbar.open_console.connect(lambda: self.dock.select("console"))

        for i, key in enumerate(VIEWS, start=1):
            QShortcut(QKeySequence(f"Ctrl+{i}"), self, activated=lambda k=key: self.dock.select(k))
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.topbar.focus_search)

        self.current = ""
        self.dock.select("map")

    def closeEvent(self, ev):
        self.cat.stop()
        super().closeEvent(ev)

    # ── schermen ──────────────────────────────────────────────────────────────
    def show_view(self, key: str):
        view = self.views[key]
        self.stack.setCurrentWidget(view)
        self.backdrop.set_mode(getattr(view, "backdrop", "blur"))
        self.catbar.setVisible(key != "console")
        self.current = key
        self._layout()
        self.view_changed.emit(key)

    # ── indeling ──────────────────────────────────────────────────────────────
    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._layout()

    def _layout(self):
        r = self._root.rect()
        m = S.MARGIN
        self.backdrop.setGeometry(r)
        cat_visible = not self.catbar.isHidden()
        top_w = r.width() - 2 * m - ((S.CATBAR_W + S.GAP) if cat_visible else 0)
        self.topbar.setGeometry(m, m, max(400, top_w), S.TOPBAR_H)
        self.catbar.move(r.width() - m - S.CATBAR_W, m)
        self.dock.adjustSize()
        dw = self.dock.sizeHint().width()
        self.dock.setGeometry((r.width() - dw) // 2, r.height() - m - S.DOCK_H, dw, S.DOCK_H)
        top = m + S.TOPBAR_H + m
        bottom = r.height() - m - S.DOCK_H - m
        self.stack.setGeometry(QRect(m, top, r.width() - 2 * m, max(100, bottom - top)))
        for w in (self.topbar, self.catbar, self.dock):
            w.raise_()
