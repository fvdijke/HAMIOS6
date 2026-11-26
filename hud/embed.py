"""
HAMIOS 6 — v5-onderdelen in een glaspaneel zetten.

Veel v5-panelen en -dialogen (tabellen, grafieken, EiBi, Doppler …) werken al
goed; ze krijgen hier een doorzichtige achtergrond en HUD-kleuren zodat ze in
een glaspaneel passen. Een QDialog wordt een gewoon onderdeel (geen eigen
venster meer) met as_widget().
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QObject, QEvent
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QDialog, QAbstractScrollArea,
                               QPushButton)

from . import style as S
from .checks import CHECK_QSS
from .glass import GlassPanel, caps_label

EMBED_QSS = (
    "QWidget { background: transparent; color: %(text)s; }"
    "QTableView, QTableWidget, QTreeWidget, QListWidget, QTextEdit, QPlainTextEdit {"
    " background: transparent; alternate-background-color: rgba(255,255,255,0.03);"
    " gridline-color: rgba(255,255,255,0.05); border: none;"
    " selection-background-color: rgba(255,154,31,0.22); selection-color: %(text)s; }"
    "QHeaderView::section { background: transparent; color: %(muted)s; border: none;"
    " border-bottom: 1px solid rgba(255,255,255,0.08); padding: 4px; }"
    "QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox { background: rgba(255,255,255,0.05);"
    " border: 1px solid rgba(255,255,255,0.10); border-radius: 6px; padding: 2px 6px; }"
    "QLineEdit:focus, QComboBox:focus { border-color: %(accent)s; }"
    "QSpinBox, QDoubleSpinBox { padding-right: 20px; }"
    "QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button,"
    " QDoubleSpinBox::down-button { width: 18px; }"
    "QPushButton { background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.12);"
    " border-radius: 6px; padding: 4px 10px; }"
    "QPushButton:hover { border-color: %(accent)s; }"
    "QPushButton:checked { color: %(accent)s; border-color: %(accent)s; background: rgba(255,154,31,0.14); }"
    "QTabBar::tab { background: transparent; color: %(muted)s; padding: 6px 12px; border: none; }"
    "QTabBar::tab:selected { color: %(accent)s; }"
    "QScrollBar:vertical { width: 8px; background: transparent; }"
    "QScrollBar::handle:vertical { background: rgba(255,255,255,0.18); border-radius: 4px; min-height: 24px; }"
    "QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }"
) % {"text": S.TEXT, "muted": S.MUTED, "accent": S.ACCENT} + CHECK_QSS


class _NoEscape(QObject):
    """Esc sluit een dialoog; als onderdeel van een scherm mag dat niet."""

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.KeyPress and ev.key() == Qt.Key.Key_Escape:
            return True
        return False


_CLOSE_TEXTS = {"close", "sluiten", "✕", "×"}


def as_widget(w: QWidget) -> QWidget:
    """Maak van een dialoog een gewoon kind-onderdeel (geen eigen venster,
    geen Sluiten-knop, Esc doet niets)."""
    if isinstance(w, QDialog):
        w.setWindowFlags(Qt.WindowType.Widget)
        w.setModal(False)
        w.setSizeGripEnabled(False)
        filt = _NoEscape(w)
        w.installEventFilter(filt)
        w._hud_noesc = filt
        for b in w.findChildren(QPushButton):
            if b.text().strip().lower() in _CLOSE_TEXTS:
                b.hide()
    w.setStyleSheet(EMBED_QSS)
    from .hudify import keep_hud
    return keep_hud(w)


def no_hscroll(w: QWidget):
    for area in w.findChildren(QAbstractScrollArea):
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)


class EmbedPanel(GlassPanel):
    """Glaspaneel met een kop en één v5-onderdeel eronder."""

    def __init__(self, title: str, widget: QWidget, parent=None, margins=(16, 14, 16, 12),
                 extra: list[QWidget] | None = None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(*margins)
        v.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(caps_label(title))
        head.addStretch(1)
        for x in extra or []:
            head.addWidget(x)
        v.addLayout(head)
        self.widget = as_widget(widget)
        v.addWidget(self.widget, 1)


def fit_height(panel: QWidget) -> int:
    """Hoogte die een paneel nodig heeft om de inhoud van zijn tabellen helemaal te tonen.

    Uitgangspunt is de gewone sizeHint; voor elke zichtbare tabel/lijst komt daar het
    verschil bij tussen 'alle rijen' en wat die tabel zelf als hoogte voorstelt.
    """
    from PySide6.QtWidgets import QAbstractItemView, QTableView, QTreeView, QListView
    h = panel.sizeHint().height()
    for view in panel.findChildren(QAbstractItemView):
        if not view.isVisibleTo(panel) or view.model() is None:
            continue
        model = view.model()
        rows = model.rowCount()
        if isinstance(view, QTableView):
            need = sum(view.rowHeight(r) for r in range(rows))
            if view.horizontalHeader().isVisibleTo(view):
                need += view.horizontalHeader().height()
        elif isinstance(view, (QTreeView, QListView)):
            need = sum(view.sizeHintForRow(r) for r in range(rows)) if rows else 0
            if isinstance(view, QTreeView) and not view.isHeaderHidden():
                need += view.header().height()
        else:
            continue
        need += 2 * view.frameWidth() + 6
        h += max(0, need - view.sizeHint().height())
    return h
