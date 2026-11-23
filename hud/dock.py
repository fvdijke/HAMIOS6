"""
HAMIOS 6 — dock onderaan: wisselen tussen de zes schermen.

Links de schermknoppen (Map · Bands · Console · Sats · Listen · Space), rechts
een vak voor de paneelknoppen die bij het actieve scherm horen.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QRectF, Signal, QSize
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QFont
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QFrame, QWidget

from . import style as S
from .glass import GlassPanel, icon
from .strings import t

VIEWS = ["map", "bands", "console", "sats", "listen", "space"]


class ViewButton(QPushButton):
    def __init__(self, key: str, parent=None):
        super().__init__(parent)
        self.key = key
        self._icon = icon(key)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(S.ui_font(13, QFont.Weight.DemiBold))
        self.setText(t(f"view.{key}"))
        self.setAccessibleName(self.text())
        self.setFixedHeight(48)
        self.setStyleSheet("QPushButton { border: none; background: transparent; }")
        self.setMinimumWidth(self.sizeHint().width())     # nooit afgeknipte namen

    def sizeHint(self) -> QSize:
        w = self.fontMetrics().horizontalAdvance(self.text())
        return QSize(12 + 18 + 7 + w + 12, 48)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        if on or self.underMouse():
            path = QPainterPath()
            path.addRoundedRect(QRectF(self.rect()), 10, 10)
            p.fillPath(path, QColor(S.ACCENT) if on else QColor(255, 255, 255, 18))
        fg = QColor(S.ACCENT_INK if on else S.TEXT_2)
        # icoon 18×18
        p.save()
        p.translate(12, (self.height() - 18) / 2)
        p.scale(18 / 24, 18 / 24)
        pen = QPen(fg, 1.8 * 24 / 18)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPath(self._icon)
        p.restore()
        p.setPen(fg)
        p.setFont(self.font())
        p.drawText(QRectF(12 + 18 + 7, 0, self.width(), self.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())


class PanelButton(QPushButton):
    """Kleine aan/uit-knop rechts in het dock: icoon met label eronder."""

    def __init__(self, icon_name: str, text: str, checkable: bool = True, parent=None):
        super().__init__(parent)
        self._icon = icon(icon_name)
        self.setText(text)
        self.setAccessibleName(text)
        self.setToolTip(text)
        self.setCheckable(checkable)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(S.ui_font(11))
        self.setStyleSheet("QPushButton { border: none; background: transparent; }")
        w = max(58, self.fontMetrics().horizontalAdvance(text) + 14)
        self.setFixedSize(w, 52)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        if on or self.underMouse():
            path = QPainterPath()
            path.addRoundedRect(QRectF(self.rect()), 12, 12)
            p.fillPath(path, QColor(255, 154, 31, 36) if on else QColor(255, 255, 255, 14))
        fg = QColor(S.ACCENT if on else S.MUTED)
        p.save()
        p.translate((self.width() - 18) / 2, 8)
        p.scale(18 / 24, 18 / 24)
        pen = QPen(fg, 1.8 * 24 / 18)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPath(self._icon)
        p.restore()
        p.setPen(fg)
        p.setFont(self.font())
        p.drawText(QRectF(0, 30, self.width(), 16), Qt.AlignmentFlag.AlignHCenter, self.text())


class Dock(GlassPanel):
    view_selected = Signal(str)
    overview_toggled = Signal(bool)          # propagatie-overzicht als pop-up (op elk scherm)

    def __init__(self, parent=None):
        super().__init__(parent, radius=18)
        self.setFixedHeight(S.DOCK_H)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        seg = GlassPanel(radius=14, fill=QColor(255, 255, 255, 10), stroke=QColor(0, 0, 0, 0))
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(4, 4, 4, 4)
        sl.setSpacing(2)
        self.buttons: dict[str, ViewButton] = {}
        for key in VIEWS:
            b = ViewButton(key)
            b.clicked.connect(lambda _=False, k=key: self.select(k))
            sl.addWidget(b)
            self.buttons[key] = b
        lay.addWidget(seg)

        # vaste knop, op elk scherm: propagatie-overzicht (v5) als pop-up
        self.overview = PanelButton("grid", t("dock.overview"))
        self.overview.toggled.connect(self.overview_toggled)
        lay.addWidget(self.overview)

        self._sep = QFrame()
        self._sep.setFixedSize(1, 36)
        self._sep.setStyleSheet("background: rgba(255,255,255,0.10);")
        lay.addWidget(self._sep)

        self.panel_area = QWidget()
        self.panel_area.setStyleSheet("background: transparent;")
        self._panel_lay = QHBoxLayout(self.panel_area)
        self._panel_lay.setContentsMargins(0, 0, 0, 0)
        self._panel_lay.setSpacing(4)
        lay.addWidget(self.panel_area)
        self.set_panel_buttons([])
        self.current = ""

    def preferred_width(self) -> int:
        """Breedte uit de knoppen zelf (Qt's sizeHint loopt na het wisselen achter)."""
        seg = sum(b.sizeHint().width() for b in self.buttons.values())             + 2 * (len(self.buttons) - 1) + 8
        panel = [self._panel_lay.itemAt(i).widget() for i in range(self._panel_lay.count())]
        panel = [w for w in panel if w is not None]
        extra = 6 + self.overview.width()
        if panel:
            extra += 6 + 1 + 6 + sum(w.width() for w in panel) + 4 * (len(panel) - 1)
        return 8 + seg + extra + 8

    def select(self, key: str):
        for k, b in self.buttons.items():
            b.setChecked(k == key)
        if key != self.current:
            self.current = key
            self.view_selected.emit(key)

    def set_panel_buttons(self, widgets: list[QWidget]):
        """Vervang de paneelknoppen rechts (per scherm anders)."""
        while self._panel_lay.count():
            w = self._panel_lay.takeAt(0).widget()
            if w:
                w.setParent(None)
        for w in widgets:
            self._panel_lay.addWidget(w)
        has = bool(widgets)
        self._sep.setVisible(has)
        self.panel_area.setVisible(has)
        self._panel_lay.invalidate()
        self.panel_area.adjustSize()
        self.layout().invalidate()
        self.layout().activate()
        self.adjustSize()
