"""
HAMIOS 6 — bouwstenen van de glaslook.

GlassPanel tekent een afgerond, halfdoorzichtig paneel met een dunne rand.
Omdat child-widgets in Qt over het getekende ouder-venster heen komen, schijnt
de kaart (of de vervaagde kaart) erdoorheen — zo ontstaat de HUD-look zonder
dure live-blur.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QPainter, QPen, QPainterPath, QFont
from PySide6.QtWidgets import QWidget, QLabel, QPushButton

from . import style as S


class GlassPanel(QWidget):
    def __init__(self, parent=None, radius: int = S.RADIUS,
                 fill: QColor = S.GLASS_FILL, stroke: QColor = S.GLASS_STROKE):
        super().__init__(parent)
        self._radius = radius
        self._fill = fill
        self._stroke = stroke
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, self._radius, self._radius)
        p.fillPath(path, self._fill)
        p.setPen(QPen(self._stroke, 1))
        p.drawPath(path)


def label(text: str = "", font: QFont | None = None, color: str = S.TEXT,
          parent=None) -> QLabel:
    lb = QLabel(text, parent)
    lb.setFont(font or S.ui_font(14))
    lb.setStyleSheet(f"color: {color}; background: transparent;")
    return lb


def beta_badge(parent=None) -> QLabel:
    """Small 'BETA' tag: the decoders are still being tested (title rows of the decoder windows)."""
    from .strings import t
    lb = QLabel(t("beta.badge"), parent)
    lb.setFont(S.ui_font(10, QFont.Weight.Bold))
    lb.setStyleSheet(f"color: {S.ACCENT_INK}; background: {S.AMBER}; border-radius: 5px; padding: 1px 6px;")
    lb.setToolTip(t("beta.tip"))
    lb.setObjectName("beta")
    return lb


def caps_label(text: str, parent=None) -> QLabel:
    """Kleine kapitalen-kop zoals 'SPACE WEATHER' in de mock-ups."""
    f = S.ui_font(11, QFont.Weight.DemiBold)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.1)
    return label(text.upper(), f, S.MUTED, parent)


class IconMark(QWidget):
    """Alleen een icoon (geen knop), bv. het bliksem-merkteken in de bovenbalk."""

    def __init__(self, name: str, size: int, color: str, parent=None):
        super().__init__(parent)
        self._path = icon(name)
        self._color = color
        self.setFixedSize(size, size)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self.width() / 24
        p.scale(s, s)
        pen = QPen(QColor(self._color), 2.0)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPath(self._path)


class IconButton(QPushButton):
    """Vierkante knop met een eenvoudig lijn-icoon (QPainterPath in 24×24)."""

    def __init__(self, path: QPainterPath, tooltip: str, size: int = 38,
                 accent: bool = False, parent=None, danger: bool = False):
        super().__init__(parent)
        self._path = path
        self._accent = accent
        self._danger = danger           # rood vlak (Afsluiten)
        self._badge = ""
        self.setFixedSize(size, size)
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlat(True)
        self.setStyleSheet("QPushButton { border: none; background: transparent; }")

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        bg = QColor(S.ACCENT) if self._accent else QColor(S.FIELD_FILL)
        if self._danger:
            bg = QColor(S.DANGER_HOVER if self.underMouse() else S.DANGER)
        elif self.underMouse() and not self._accent:
            bg = QColor(255, 255, 255, 30)
        path = QPainterPath()
        path.addRoundedRect(r, S.RADIUS_SMALL, S.RADIUS_SMALL)
        p.fillPath(path, bg)
        if not self._accent and not self._danger:
            p.setPen(QPen(S.FIELD_STROKE, 1))
            p.drawPath(path)
        # icoon in het midden, 24×24 ontwerpraster geschaald naar ~45%
        s = self.width() * 0.45 / 24
        p.translate(self.width() / 2 - 12 * s, self.height() / 2 - 12 * s)
        p.scale(s, s)
        ink = S.ACCENT_INK if self._accent else ("#ffffff" if self._danger else S.TEXT)
        pen = QPen(QColor(ink), 1.9 / 1.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(self._path)
        p.resetTransform()
        if self._badge:
            p.setFont(S.ui_font(11, QFont.Weight.Bold))
            w = max(18, p.fontMetrics().horizontalAdvance(self._badge) + 8)
            br = QRectF(self.width() - w + 4, -4, w, 18)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(S.ACCENT))
            p.drawRoundedRect(br, 9, 9)
            p.setPen(QColor(S.ACCENT_INK))
            p.drawText(br, Qt.AlignmentFlag.AlignCenter, self._badge)


def _p() -> QPainterPath:
    return QPainterPath()


def _poly(path: QPainterPath, *pts):
    path.moveTo(*pts[0])
    for pt in pts[1:]:
        path.lineTo(*pt)
    return path


def _circle(path: QPainterPath, cx, cy, r):
    path.addEllipse(QRectF(cx - r, cy - r, 2 * r, 2 * r))
    return path


def _icon_bolt():
    p = _poly(_p(), (13, 2), (4, 14), (11, 14), (10, 22), (19, 10), (12, 10))
    p.closeSubpath()
    return p


def _icon_search():
    p = _circle(_p(), 11, 11, 7)
    return _poly(p, (20, 20), (16, 16))


def _icon_bell():
    p = _p()
    p.moveTo(6, 16)
    p.lineTo(6, 9)
    p.arcTo(QRectF(6, 3, 12, 12), 180, -180)
    p.lineTo(18, 16)
    p.lineTo(20, 17)
    p.lineTo(4, 17)
    p.lineTo(6, 16)
    return _poly(p, (10, 21), (14, 21))


def _icon_gear():
    p = _circle(_p(), 12, 12, 3)
    _circle(p, 12, 12, 7.5)
    for a, b in (((12, 1.5), (12, 4.5)), ((12, 19.5), (12, 22.5)), ((1.5, 12), (4.5, 12)),
                 ((19.5, 12), (22.5, 12)), ((4.6, 4.6), (6.7, 6.7)), ((17.3, 17.3), (19.4, 19.4)),
                 ((4.6, 19.4), (6.7, 17.3)), ((17.3, 6.7), (19.4, 4.6))):
        _poly(p, a, b)
    return p


def _icon_map():
    p = _poly(_p(), (3, 6), (9, 3), (15, 6), (21, 3), (21, 18), (15, 21), (9, 18), (3, 21))
    p.closeSubpath()
    _poly(p, (9, 3), (9, 18))
    return _poly(p, (15, 6), (15, 21))


def _icon_bands():
    p = _p()
    p.arcMoveTo(QRectF(3, 3, 18, 18), 0)
    p.arcTo(QRectF(3, 3, 18, 18), 0, 270)
    p.arcMoveTo(QRectF(7, 7, 10, 10), 0)
    p.arcTo(QRectF(7, 7, 10, 10), 0, 270)
    return _poly(p, (12, 12), (18, 6))


def _icon_console():
    p = _p()
    p.addRect(QRectF(4, 7, 16, 12))
    _poly(p, (8, 3), (12, 7), (16, 3))
    _poly(p, (8, 13), (9, 13))
    return _poly(p, (12, 13), (16, 13))


def _icon_sats():
    p = _poly(_p(), (14, 4), (20, 10), (16, 14), (10, 8))
    p.closeSubpath()
    _poly(p, (8, 10), (14, 16))
    _poly(p, (4, 20), (8, 16))
    return _poly(p, (3, 14), (10, 21))


def _icon_listen():
    p = _p()
    p.moveTo(3, 14)
    p.arcTo(QRectF(3, 3, 18, 18), 180, -180)
    p.addRect(QRectF(3, 14, 3, 6))
    p.addRect(QRectF(18, 14, 3, 6))
    return p


def _icon_space():
    p = _circle(_p(), 12, 12, 4)
    for a, b in (((12, 3), (12, 5)), ((12, 19), (12, 21)), ((3, 12), (5, 12)), ((19, 12), (21, 12)),
                 ((5.6, 5.6), (7, 7)), ((17, 17), (18.4, 18.4)), ((5.6, 18.4), (7, 17)), ((17, 7), (18.4, 5.6))):
        _poly(p, a, b)
    return p


def _icon_layers():
    p = _poly(_p(), (12, 3), (2, 8), (12, 13), (22, 8))
    p.closeSubpath()
    _poly(p, (2, 13), (12, 18), (22, 13))
    return _poly(p, (2, 17.5), (12, 22.5), (22, 17.5))


def _icon_panel():
    p = _p()
    p.addRoundedRect(QRectF(3, 4, 18, 16), 2, 2)
    return _poly(p, (15, 4), (15, 20))


def _icon_brief():
    p = _p()
    p.addRoundedRect(QRectF(3, 4, 18, 16), 2, 2)
    _poly(p, (7, 9), (17, 9))
    _poly(p, (7, 13), (17, 13))
    return _poly(p, (7, 17), (12, 17))


def _icon_close():
    p = _poly(_p(), (6, 6), (18, 18))
    return _poly(p, (18, 6), (6, 18))


def _icon_help():
    p = _circle(_p(), 12, 12, 9)
    p.moveTo(9.5, 9.5)
    p.quadTo(9.5, 7, 12, 7)
    p.quadTo(14.5, 7, 14.5, 9.5)
    p.quadTo(14.5, 11.5, 12, 12.5)
    p.lineTo(12, 14)
    return _poly(p, (12, 17), (12, 17.2))


def _icon_star():
    import math as _m
    p = _p()
    pts = []
    for i in range(10):
        r = 9.5 if i % 2 == 0 else 4.2
        a = _m.radians(-90 + i * 36)
        pts.append((12 + r * _m.cos(a), 12.5 + r * _m.sin(a)))
    _poly(p, *pts)
    p.closeSubpath()
    return p


def _icon_grid():
    p = _p()
    for x, y in ((4, 4), (13, 4), (4, 13), (13, 13)):
        p.addRoundedRect(x, y, 7, 7, 1.5, 1.5)
    return p


def _icon_power():
    p = _p()
    p.arcMoveTo(4, 4, 16, 16, 125)
    p.arcTo(4, 4, 16, 16, 125, 290)         # ring met de opening precies boven, rond het streepje
    return _poly(p, (12, 3), (12, 11))


def _icon_antenna():
    p = _poly(_p(), (12, 22), (12, 10))
    _poly(p, (5, 3), (12, 10), (19, 3))
    return _poly(p, (8, 6), (16, 6))


def _icon_antennas():
    """A beam from above: boom with three elements on a mast."""
    p = _p()
    for a, b in (((12, 22), (12, 9)), ((3, 9), (21, 9)), ((5, 5), (5, 13)), ((12, 4), (12, 14)), ((19, 6), (19, 12))):
        _poly(p, a, b)
    return p


def _icon_cable():
    p = _p()
    p.moveTo(2, 19)
    p.cubicTo(10, 19, 5, 10, 12, 10)
    p.addRect(QRectF(12, 6, 6, 8))
    return _poly(p, (18, 10), (22, 10))


def _icon_connect():
    """A ring core with its windings."""
    p = _circle(_circle(_p(), 12, 12, 8), 12, 12, 3.5)
    for a, b in (((12, 2.5), (12, 9)), ((12, 15), (12, 21.5)), ((5.3, 5.3), (9.6, 9.6)), ((14.4, 14.4), (18.7, 18.7))):
        _poly(p, a, b)
    return p


def _icon_shield():
    p = _poly(_p(), (12, 2.5), (20, 5.5), (20, 11))
    p.quadTo(20, 18, 12, 21.5)
    p.quadTo(4, 18, 4, 11)
    p.lineTo(4, 5.5)
    p.closeSubpath()
    _poly(p, (12, 8), (12, 13))
    return _poly(p, (12, 16), (12, 16.3))


ICONS = {
    "antennas": _icon_antennas, "cable": _icon_cable, "connect": _icon_connect, "shield": _icon_shield,
    "close": _icon_close, "help": _icon_help, "power": _icon_power, "grid": _icon_grid, "star": _icon_star, "antenna": _icon_antenna,
    "layers": _icon_layers, "panel": _icon_panel, "brief": _icon_brief,
    "bolt": _icon_bolt, "search": _icon_search, "bell": _icon_bell, "gear": _icon_gear,
    "minimize": lambda: _poly(_p(), (5, 18), (19, 18)),
    "left": lambda: _poly(_p(), (15, 5), (8, 12), (15, 19)),
    "right": lambda: _poly(_p(), (9, 5), (16, 12), (9, 19)),
    "expand": lambda: _poly(_poly(_poly(_poly(_p(), (14, 4), (20, 4), (20, 10)), (20, 4), (13, 11)),
                                  (10, 20), (4, 20), (4, 14)), (4, 20), (11, 13)),
    "map": _icon_map, "bands": _icon_bands, "console": _icon_console,
    "sats": _icon_sats, "listen": _icon_listen, "space": _icon_space,
}


def icon(name: str) -> QPainterPath:
    return ICONS[name]()
