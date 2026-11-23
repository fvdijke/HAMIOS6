"""
HAMIOS 6 — achtergrond van het venster: de wereldkaart.

Twee standen:
  sharp  — de kaart zelf (Map- en Sats-scherm; in fase 1 vervangen door de
           echte v5-MapView met alle lagen)
  blur   — een vervaagde, gedimde momentopname (Bands, Console, Listen, Space,
           Settings). De vervaging wordt één keer per venstergrootte berekend
           (verkleinen + weer vergroten), dus kost niets tijdens het werken.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Qt, QRectF, QPointF, QSize
from PySide6.QtGui import QPainter, QPixmap, QImage, QColor, QRadialGradient
from PySide6.QtWidgets import QWidget

from modules._appdir import APP_DIR

from . import style as S


def _cover(src: QPixmap, size: QSize, dpr: float = 1.0) -> QPixmap:
    """Schaal tot het vlak gevuld is en snij het midden uit (CSS object-fit: cover).

    Rekent in schermpixels (size × dpr) en geeft de pixmap die verhouding mee. Zonder
    dat wordt een kaartopname bij schermschaal 125 % ook 1,25× te klein getekend."""
    if src.isNull() or size.isEmpty():
        return QPixmap()
    dpr = dpr or 1.0
    want = QSize(max(1, round(size.width() * dpr)), max(1, round(size.height() * dpr)))
    scaled = src.scaled(want, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                        Qt.TransformationMode.SmoothTransformation)
    x = (scaled.width() - want.width()) // 2
    y = (scaled.height() - want.height()) // 2
    out = scaled.copy(x, y, want.width(), want.height())
    out.setDevicePixelRatio(dpr)
    return out


def blur_pixmap(pm: QPixmap, factor: int = 14) -> QPixmap:
    if pm.isNull():
        return pm
    small = pm.scaled(max(1, pm.width() // factor), max(1, pm.height() // factor),
                      Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    small = small.scaled(max(1, small.width() * 2), max(1, small.height() * 2),
                         Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return small.scaled(pm.size(), Qt.AspectRatioMode.IgnoreAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)


class MapBackdrop(QWidget):
    def __init__(self, parent=None, map_file: str | None = None):
        super().__init__(parent)
        self._mode = "sharp"
        path = map_file or os.path.join(APP_DIR, "worldmap_eq.jpg")
        self._src = QPixmap(path) if os.path.exists(path) else QPixmap()
        self._cache: dict[str, QPixmap] = {}
        self._cache_size = QSize()
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)

    @property
    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str):
        if mode != self._mode:
            self._mode = mode
            self.update()

    def set_source(self, pm: QPixmap):
        """Nieuwe bron (bv. een momentopname van de echte kaart met lagen)."""
        if pm is not None and not pm.isNull():
            self._src = pm
            self._cache.clear()
            self.update()

    def has_map(self) -> bool:
        return not self._src.isNull()

    def _pixmap(self) -> QPixmap:
        key = QSize(round(self.width() * self.devicePixelRatioF()), round(self.height() * self.devicePixelRatioF()))
        if self._cache_size != key:                 # ook bij een ander scherm (andere schaal)
            self._cache.clear()
            self._cache_size = key
        if self._mode not in self._cache:
            dpr = self.devicePixelRatioF()
            base = _cover(self._src, self.size(), dpr)
            if self._mode == "blur":
                base = blur_pixmap(base)
                base.setDevicePixelRatio(dpr)
            self._cache[self._mode] = base
        return self._cache[self._mode]

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(S.BG))
        pm = self._pixmap()
        if not pm.isNull():
            p.setOpacity(0.7 if self._mode == "sharp" else 0.5)
            p.drawPixmap(0, 0, pm)
            p.setOpacity(1.0)
        # dimmen + vignet, zoals in de mock-ups
        p.fillRect(self.rect(), QColor(4, 6, 10, 60 if self._mode == "sharp" else 110))
        c = QPointF(self.width() / 2, self.height() / 2)
        g = QRadialGradient(c, max(self.width(), self.height()) * 0.75)
        g.setColorAt(0.55, QColor(0, 0, 0, 0))
        g.setColorAt(1.0, QColor(0, 0, 0, 170))
        p.fillRect(self.rect(), g)
