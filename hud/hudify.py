"""
HAMIOS 6 — v5-onderdelen in HUD-stijl zetten.

hudify(root) loopt over alle kind-onderdelen van een ingebouwd v5-paneel:
  • tabellen/lijsten: doorzichtige achtergrond, HUD-kleuren, rustige koppen,
    hogere regels — zonder de kleurcodes per cel (banden, status) te raken
  • lettertypen kleiner dan 9 pt gaan naar 9 pt (v5 gebruikt vaak 7–8 pt);
    grotere lettergroottes (bv. wat je zelf instelt voor de DX-tabel) blijven
  • knoppen, invoervelden, keuzelijsten en vinkjes: HUD-stijl
Onderdelen die later verschijnen (nieuwe rijen, meldingen) worden bijgewerkt
via een gebeurtenisfilter, zonder dat de v5-code hoeft te veranderen.
"""

from __future__ import annotations

import re

from PySide6.QtCore import QEvent, QObject, QTimer, Qt
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QAbstractSpinBox, QCheckBox,
                               QComboBox, QHeaderView, QLineEdit, QPushButton, QRadioButton,
                               QTableView, QTableWidget, QTreeWidget, QWidget)

from . import style as S

MIN_PT = 9.0

ITEM_QSS = (
    f"QAbstractItemView {{ background: transparent; color: {S.TEXT}; border: none;"
    f" gridline-color: rgba(255,255,255,0.04); alternate-background-color: rgba(255,255,255,0.025);"
    f" selection-background-color: rgba(255,154,31,0.20); selection-color: {S.TEXT}; outline: none; }}"
    f"QAbstractItemView::item {{ padding: 0px 2px; border: none; }}"
    f"QAbstractItemView::item:hover {{ background: rgba(255,255,255,0.04); }}"
    f"QHeaderView {{ background: transparent; border: none; }}"
    f"QHeaderView::section {{ background: transparent; color: {S.MUTED}; border: none;"
    f" border-bottom: 1px solid rgba(255,255,255,0.08); padding: 6px 6px; font-weight: 600; }}"
    f"QTableCornerButton::section {{ background: transparent; border: none; }}"
    f"QScrollBar:vertical {{ width: 8px; background: transparent; margin: 0; }}"
    f"QScrollBar::handle:vertical {{ background: rgba(255,255,255,0.18); border-radius: 4px; min-height: 24px; }}"
    f"QScrollBar:horizontal {{ height: 8px; background: transparent; margin: 0; }}"
    f"QScrollBar::handle:horizontal {{ background: rgba(255,255,255,0.18); border-radius: 4px; min-width: 24px; }}"
    f"QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}"
    f"QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}"
)
BUTTON_QSS = (
    f"QPushButton {{ background: rgba(255,255,255,0.05); color: {S.TEXT};"
    f" border: 1px solid rgba(255,255,255,0.14); border-radius: 8px; padding: 4px 12px; }}"
    f"QPushButton:hover {{ border-color: {S.ACCENT}; }}"
    f"QPushButton:checked {{ color: {S.ACCENT}; border-color: {S.ACCENT}; background: rgba(255,154,31,0.14); }}"
    f"QPushButton:disabled {{ color: rgba(255,255,255,0.3); border-color: rgba(255,255,255,0.06); }}"
)
INPUT_QSS = (
    f"QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background: rgba(255,255,255,0.05); color: {S.TEXT};"
    f" border: 1px solid rgba(255,255,255,0.12); border-radius: 8px; padding: 3px 8px; }}"
    f"QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {S.ACCENT}; }}"
    f"QComboBox QAbstractItemView {{ background: #0d141b; color: {S.TEXT};"
    f" selection-background-color: rgba(255,154,31,0.25); }}"
    # pijltjes boven elkaar aan de rechterkant (zoals in Instellingen); anders zet de
    # Windows-stijl ze naast elkaar over het getal heen en komt een klik niet aan
    f"QSpinBox, QDoubleSpinBox {{ padding-right: 20px; }}"
    f"QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button,"
    f" QDoubleSpinBox::down-button {{ width: 18px; }}"
)
SPIN_MIN_W = 76             # v5-dialogen gebruiken soms 56 px: dan valt het getal weg
from .checks import CHECK_QSS as _HUD_CHECKS
CHECK_QSS = f"QCheckBox, QRadioButton {{ color: {S.TEXT}; background: transparent; spacing: 8px; }}" + _HUD_CHECKS


def _bump_font(w: QWidget):
    f = w.font()
    pt = f.pointSizeF()
    if pt <= 0 and f.pixelSize() > 0:
        pt = f.pixelSize() * 0.75
    if 0 < pt < MIN_PT:
        f.setPointSizeF(MIN_PT)
        w.setFont(f)


_PT = re.compile(r"font-size:\s*(\d+(?:\.\d+)?)\s*(pt|px)", re.I)


def _bump_qss(w: QWidget):
    """Een stijlregel 'font-size: 7pt' wint van setFont: die ophogen."""
    qss = w.styleSheet()
    if not qss or "font-size" not in qss:
        return

    def fix(m):
        v, unit = float(m.group(1)), m.group(2).lower()
        if unit == "pt" and v < MIN_PT:
            return f"font-size: {MIN_PT:g}pt"
        if unit == "px" and v < MIN_PT / 0.75:
            return f"font-size: {MIN_PT / 0.75:.0f}px"
        return m.group(0)
    new = _PT.sub(fix, qss)
    if new != qss:
        w.setStyleSheet(new)


def _fix_items(v: QAbstractItemView):
    """Cellen met een eigen (te klein) lettertype, en kolommen op inhoud."""
    if isinstance(v, QTableWidget):
        for r in range(v.rowCount()):
            for c in range(v.columnCount()):
                it = v.item(r, c)
                if it is not None:
                    f = it.font()
                    if 0 < f.pointSizeF() < MIN_PT:
                        f.setPointSizeF(MIN_PT)
                        it.setFont(f)
    elif isinstance(v, QTreeWidget):
        stack = [v.topLevelItem(i) for i in range(v.topLevelItemCount())]
        while stack:
            it = stack.pop()
            for c in range(v.columnCount()):
                f = it.font(c)
                if 0 < f.pointSizeF() < MIN_PT:
                    f.setPointSizeF(MIN_PT)
                    it.setFont(c, f)
            stack.extend(it.child(i) for i in range(it.childCount()))
    if isinstance(v, QTableView) and v.model() is not None and v.model().rowCount()             and not v.property("hud_keep_widths"):
        hh = v.horizontalHeader()
        last = hh.count() - 1
        for c in range(last):
            if hh.sectionResizeMode(c) == QHeaderView.ResizeMode.Interactive:
                v.resizeColumnToContents(c)


POPUP_QSS = (
    f"QAbstractItemView {{ background: #0d141b; color: {S.TEXT}; border: 1px solid rgba(255,255,255,0.15);"
    f" selection-background-color: rgba(255,154,31,0.25); selection-color: {S.TEXT}; outline: none; }}"
)


def _combo_popup(v: QWidget) -> bool:
    """Is dit de uitklaplijst van een keuzelijst? (die hangt als kind onder de QComboBox)"""
    p = v.parentWidget()
    while p is not None:
        if isinstance(p, QComboBox):
            return True
        p = p.parentWidget()
    return False


def _style_view(v: QAbstractItemView):
    if v.property("hud_done"):
        return
    v.setProperty("hud_done", True)
    if _combo_popup(v):
        # Niet doorzichtig maken: op Linux ligt het uitklapvenster op een witte
        # ondergrond, dan is de lichte tekst onleesbaar (Sats → Doppler)
        v.setStyleSheet(POPUP_QSS)
        return
    t = QTimer(v)
    t.setSingleShot(True)
    t.setInterval(120)
    t.timeout.connect(lambda vv=v: _fix_items(vv))
    m = v.model()
    if m is not None:
        for sig in (m.modelReset, m.rowsInserted, m.dataChanged, m.layoutChanged):
            sig.connect(t.start)
    v._hud_fix_timer = t
    t.start()
    v.setStyleSheet(ITEM_QSS)
    v.setFrameShape(QAbstractItemView.Shape.NoFrame)
    v.viewport().setAutoFillBackground(False)
    if isinstance(v, QTableView):
        v.setShowGrid(False)
        vh = v.verticalHeader()
        vh.setDefaultSectionSize(max(vh.defaultSectionSize(), 24))
        hh = v.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)


def hudify(root: QWidget):
    """Eén keer over root en alle kinderen lopen."""
    widgets = [root] + root.findChildren(QWidget)
    for w in widgets:
        if isinstance(w, QHeaderView):
            continue
        _bump_font(w)
        _bump_qss(w)
        if isinstance(w, QAbstractItemView):
            _style_view(w)
        elif isinstance(w, QPushButton) and not w.property("hud_done") and not w.objectName():
            w.setProperty("hud_done", True)
            w.setStyleSheet(BUTTON_QSS)
            w.setCursor(Qt.CursorShape.PointingHandCursor)
        elif isinstance(w, (QLineEdit, QComboBox, QAbstractSpinBox)) and not w.property("hud_done"):
            w.setProperty("hud_done", True)
            w.setStyleSheet(INPUT_QSS)
            if isinstance(w, QAbstractSpinBox) and w.buttonSymbols() != QAbstractSpinBox.ButtonSymbols.NoButtons:
                if w.maximumWidth() < SPIN_MIN_W:                    # vaste breedte uit v5
                    w.setFixedWidth(SPIN_MIN_W)
                w.setMinimumWidth(max(w.minimumWidth(), SPIN_MIN_W))
        elif isinstance(w, (QCheckBox, QRadioButton)) and not w.property("hud_done"):
            w.setProperty("hud_done", True)
            w.setStyleSheet(CHECK_QSS)


class _Watcher(QObject):
    """Houdt een paneel in HUD-stijl als er later onderdelen bijkomen."""

    def __init__(self, root: QWidget):
        super().__init__(root)
        self._root = root
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(150)
        self._timer.timeout.connect(lambda: hudify(self._root))
        self._watch(root)

    def _watch(self, w: QWidget):
        w.installEventFilter(self)
        for c in w.findChildren(QWidget):
            c.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.ChildAdded:
            child = ev.child()
            if isinstance(child, QWidget):
                child.installEventFilter(self)
            self._timer.start()
        return False


def keep_hud(root: QWidget) -> QWidget:
    """hudify nu, en opnieuw als er iets bijkomt. Geeft root terug."""
    hudify(root)
    if not root.property("hud_watch"):
        root.setProperty("hud_watch", True)
        root._hud_watcher = _Watcher(root)
    return root
