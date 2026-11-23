"""
HAMIOS 6 — v5-dialogen als HUD-sheet in plaats van een los Windows-venster.

Een sheet is een glaspaneel midden in het HAMIOS-venster; de rest van het
venster wordt gedimd. De dialoog zelf blijft de v5-code (dezelfde knoppen,
signalen en opslag), alleen de stijl en de plek veranderen:

    open_sheet(host, dlg, "Manage satellites", size=(760, 820))

- QDialog: OK/Annuleren/Sluiten blijven werken; accept/reject sluit de sheet.
- Gewone QWidget-vensters (CAT-log): het kruisje sluit de sheet.
- Esc of een klik naast het paneel = Annuleren (reject) of sluiten.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QEvent, QObject, QRect, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout, QWidget

from . import style as S
from .embed import EMBED_QSS
from .glass import GlassPanel, IconButton, caps_label, icon

SHEET_QSS = EMBED_QSS + (
    "QPushButton:default { background: %(accent)s; color: %(ink)s; border-color: %(accent)s;"
    " font-weight: 600; }"
    "QCheckBox::indicator, QTreeView::indicator, QTableView::indicator, QListView::indicator {"
    " width: 14px; height: 14px; border: 1px solid rgba(255,255,255,0.28); border-radius: 4px;"
    " background: rgba(255,255,255,0.04); }"
    "QCheckBox::indicator:checked, QTreeView::indicator:checked, QTableView::indicator:checked,"
    " QListView::indicator:checked { background: %(accent)s; border-color: %(accent)s; }"
    "QRadioButton::indicator { width: 12px; height: 12px; border-radius: 7px;"
    " border: 1px solid rgba(255,255,255,0.28); background: rgba(255,255,255,0.04); }"
    "QRadioButton::indicator:checked { background: %(accent)s; border-color: %(accent)s; }"
    "QTreeView::item { padding: 2px 0; }"
    "QTreeView::item:selected { background: rgba(255,154,31,0.18); color: %(text)s; }"
    "QFrame[frameShape=\"4\"], QFrame[frameShape=\"5\"] { border: none;"
    " background: rgba(255,255,255,0.10); max-height: 1px; max-width: 16777215px; }"
) % {"accent": S.ACCENT, "ink": S.ACCENT_INK, "text": S.TEXT}

_PANEL_FILL = QColor(10, 15, 22, 255)      # dicht: niets van het scherm erachter schemert door


class _Dim(QWidget):
    """Donkere laag over het hele venster; vangt klikken naast het paneel."""

    clicked_outside = Signal()

    def paintEvent(self, _ev):
        QPainter(self).fillRect(self.rect(), QColor(0, 0, 0, 150))

    def mousePressEvent(self, ev):
        self.clicked_outside.emit()
        ev.accept()


class HudSheet(QWidget):
    """Gedimde laag + glaspaneel met kop, sluitknop en de v5-dialoog."""

    closed = Signal()

    def __init__(self, host: QWidget, content: QWidget, title: str, size=(720, 720)):
        super().__init__(host)
        self._host = host
        self._content = content
        self._want = size
        self._closing = False
        self.dim = _Dim(self)
        self.dim.clicked_outside.connect(self.cancel)

        self.panel = GlassPanel(self, fill=_PANEL_FILL)
        v = QVBoxLayout(self.panel)
        v.setContentsMargins(20, 14, 14, 16)
        v.setSpacing(10)
        head = QHBoxLayout()
        head.addWidget(caps_label(title))
        head.addStretch(1)
        self.close_btn = IconButton(icon("close"), "Esc", size=30)
        self.close_btn.clicked.connect(self.cancel)
        head.addWidget(self.close_btn)
        v.addLayout(head)

        content.setParent(self.panel)
        content.setWindowFlags(Qt.WindowType.Widget)
        if isinstance(content, QDialog):
            content.setModal(False)
            content.setSizeGripEnabled(False)
            content.finished.connect(lambda _r: self._finish())
        else:
            content.installEventFilter(self)        # eigen Sluiten-knop van een v5-venster
        content.setStyleSheet(SHEET_QSS)
        from .hudify import keep_hud
        keep_hud(content)
        v.addWidget(content, 1)
        content.show()

        host.installEventFilter(self)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._fit()
        self.show()
        self.raise_()
        self.setFocus()

    # ── indeling ──────────────────────────────────────────────────────────────
    def _fit(self):
        r = self._host.rect()
        self.setGeometry(r)
        self.dim.setGeometry(self.rect())
        m = S.MARGIN
        w = min(self._want[0], r.width() - 2 * m)
        h = min(self._want[1], r.height() - 2 * m)
        self.panel.setGeometry(QRect((r.width() - w) // 2, (r.height() - h) // 2, w, h))

    def eventFilter(self, obj, ev):
        if obj is self._host and ev.type() == QEvent.Type.Resize:
            self._fit()
            QTimer.singleShot(0, self, self.raise_)     # na de HUD-indeling bovenop blijven
        elif obj is self._content and ev.type() == QEvent.Type.Close and not self._closing:
            QTimer.singleShot(0, self, self._finish)    # na de closeEvent van het venster zelf
        return False

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.cancel()
            return
        super().keyPressEvent(ev)

    # ── sluiten ───────────────────────────────────────────────────────────────
    def cancel(self):
        """Esc, kruisje of klik ernaast: een dialoog annuleert, een venster sluit."""
        if isinstance(self._content, QDialog):
            self._content.reject()          # → finished → _finish
        else:
            self._content.close()
            self._finish()

    def _finish(self):
        if self._closing:
            return
        self._closing = True
        self._host.removeEventFilter(self)
        self.hide()
        self.closed.emit()
        self.deleteLater()                  # de dialoog gaat mee (kind van het paneel)


def open_sheet(anchor: QWidget, content: QWidget, title: str, size=(720, 720)) -> HudSheet:
    """Toon content als sheet over het HAMIOS-venster waar anchor in zit."""
    win = anchor.window()
    host = win.centralWidget() if hasattr(win, "centralWidget") and win.centralWidget() else win
    return HudSheet(host, content, title, size)
