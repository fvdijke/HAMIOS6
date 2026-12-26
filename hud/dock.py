"""
HAMIOS 6 — dock onderaan: wisselen tussen de zeven schermen.

Links de schermknoppen (Map · Bands · Console · Sats · Listen · Space · Antennas), rechts
een vak voor de paneelknoppen die bij het actieve scherm horen.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QRectF, Signal, QSize
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QFont
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QFrame, QWidget

from . import style as S
from .glass import GlassPanel, icon
from .strings import t

VIEWS = ["map", "bands", "sats", "space", "console", "listen", "antennas"]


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
        self._fit = 0
        self._pad, self._gap = self.FITS[0][1:]
        self.setMinimumWidth(self.sizeHint().width())     # nooit afgeknipte namen

    # letter, ruimte links/rechts, ruimte tussen icoon en naam; de laatste: alleen het icoon
    FITS = ((13, 12, 7), (12, 7, 5), (12, 10, 0))

    def set_fit(self, level: int):
        """0 = ruim, 1 = krap (kleinere letter), 2 = alleen het icoon (naam als tooltip)."""
        if level == self._fit:
            return
        self._fit = level
        size, self._pad, self._gap = self.FITS[level]
        self.setFont(S.ui_font(size, QFont.Weight.DemiBold))
        self.setToolTip(self.text() if level == 2 else "")
        self.setMinimumWidth(self.sizeHint().width())
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        w = 0 if self._fit == 2 else self.fontMetrics().horizontalAdvance(self.text())
        return QSize(self._pad + 18 + self._gap + w + self._pad, 48)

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
        p.translate(self._pad, (self.height() - 18) / 2)
        p.scale(18 / 24, 18 / 24)
        pen = QPen(fg, 1.8 * 24 / 18)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPath(self._icon)
        p.restore()
        if self._fit == 2:
            return
        p.setPen(fg)
        p.setFont(self.font())
        p.drawText(QRectF(self._pad + 18 + self._gap, 0, self.width(), self.height()),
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
        self._full_w = max(58, self.fontMetrics().horizontalAdvance(text) + 14)
        self._compact = False
        self.setFixedSize(self._full_w, 52)

    COMPACT_W = 44

    def set_compact(self, on: bool):
        """Smal venster: alleen het icoon (naam als tooltip), zodat het dock past."""
        on = bool(on)
        if on != self._compact:
            self._compact = on
            self.setFixedSize(self.COMPACT_W if on else self._full_w, 52)
            self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        if (on or self.underMouse()) and self.isEnabled():
            path = QPainterPath()
            path.addRoundedRect(QRectF(self.rect()), 12, 12)
            p.fillPath(path, QColor(255, 154, 31, 36) if on else QColor(255, 255, 255, 14))
        fg = QColor(S.ACCENT if on else S.MUTED)
        if not self.isEnabled():
            fg.setAlpha(70)                 # hoort niet bij dit scherm: grijs, niet te kiezen
        p.save()
        p.translate((self.width() - 18) / 2, 17 if self._compact else 8)
        p.scale(18 / 24, 18 / 24)
        pen = QPen(fg, 1.8 * 24 / 18)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPath(self._icon)
        p.restore()
        if self._compact:
            return
        p.setPen(fg)
        p.setFont(self.font())
        p.drawText(QRectF(0, 30, self.width(), 16), Qt.AlignmentFlag.AlignHCenter, self.text())


# Knoppen rechts in het dock: op elk scherm dezelfde, in deze volgorde. Een scherm
# geeft {vak: knop} voor wat bij hem hoort; de andere vakken tonen een grijze,
# niet-klikbare knop (zelfde icoon en tekst), zodat niets verspringt.
PANEL_SLOTS = [
    ("layers",  "layers",  "dock.layers"),          # Kaart, Console, Sats
    ("brief",   "brief",   "dock.briefing"),        # Kaart
    ("side",    "panel",   "dock.sidepanel"),       # Kaart
    ("now",     "bands",   "bands.view.now"),       # Banden
    ("next24",  "console", "bands.view.next24"),    # Banden
    ("catlog",  "console", "con.cat_log"),          # Console
    ("radio",   "console", "radio.button"),         # Console: everything the radio tells over CAT
    ("ft950",   "panel",   "ft950.button"),         # Console: front panel of the FT-950
    ("manage",  "sats",    "sats.manage_short"),    # Sats
]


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
        self._seg_lay = sl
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
        self.placeholders: dict[str, PanelButton] = {}
        for slot, ic, key in PANEL_SLOTS:
            ph = PanelButton(ic, t(key), checkable=False)
            ph.setEnabled(False)
            ph.setCursor(Qt.CursorShape.ArrowCursor)
            self.placeholders[slot] = ph
        self._compact = False
        self.set_panel_buttons({})
        self.current = ""

    def set_compact(self, on: bool):
        """Knoppen rechts (en Overzicht) alleen als icoon als het venster te smal is."""
        self._compact = bool(on)
        self.overview.set_compact(on)
        for i in range(self._panel_lay.count()):
            w = self._panel_lay.itemAt(i).widget()
            if isinstance(w, PanelButton):
                w.set_compact(on)
        self._panel_lay.invalidate()
        self.panel_area.adjustSize()
        self.layout().invalidate()
        self.layout().activate()

    def fit_width(self, available: int) -> int:
        """Breedte voor het venster: alle namen als dat past; anders rechts alleen iconen,
        dan de schermknoppen krapper en als laatste ook die alleen als icoon."""
        for compact, level in ((False, 0), (True, 0), (True, 1), (True, 2)):
            for b in self.buttons.values():
                b.set_fit(level)
            if self._compact != compact:
                self.set_compact(compact)
            w = self.preferred_width()
            if w <= available:
                break
        for lay in (self._seg_lay, self._panel_lay):       # Qt remembers old sizes until told
            lay.invalidate()
            lay.activate()
            lay.parentWidget().updateGeometry()
        self.layout().invalidate()
        self.layout().activate()
        return w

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

    def set_panel_buttons(self, buttons):
        """Paneelknoppen rechts: {vak: knop} van het scherm; de andere vakken grijs.
        (Een lijst zonder vakken kan ook nog: dan alleen die knoppen.)"""
        while self._panel_lay.count():
            w = self._panel_lay.takeAt(0).widget()
            if w:
                w.setParent(None)
        if isinstance(buttons, dict):
            widgets = [buttons.get(slot) or self.placeholders[slot] for slot, _i, _k in PANEL_SLOTS]
        else:
            widgets = list(buttons)
        for w in widgets:
            if isinstance(w, PanelButton):
                w.set_compact(getattr(self, "_compact", False))
            self._panel_lay.addWidget(w)
            w.show()
        has = bool(widgets)
        self._sep.setVisible(has)
        self.panel_area.setVisible(has)
        self._panel_lay.invalidate()
        self.panel_area.adjustSize()
        self.layout().invalidate()
        self.layout().activate()
        self.adjustSize()
