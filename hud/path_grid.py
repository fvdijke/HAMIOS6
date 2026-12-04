"""
HAMIOS 6 — padvoorspelling met vierkante vakjes.

Het v5-raster (banden × 24 uur) rekt de vakjes uit tot de hoogte van het
paneel; in het smalle, hoge zijpaneel werden dat lange balken. Hier is elk
vakje een vierkantje (hoogte = breedte) en is het raster precies zo hoog als
nodig. hudify_path_forecast() zet dit raster in een bestaand
PathForecastWidget, de rest van het v5-onderdeel blijft gelijk.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QRectF, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy

from modules import path_forecast as PF


class SquareGrid(PF._Grid):
    """Banden × 24 uur met vierkante vakjes. Klik op een band (naam of rij):
    band_clicked; de band van de propagatiekaart krijgt een kader."""

    PT = 16
    band_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(0)
        sp = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)
        self._last_w = 0
        self.current_band = None         # callable → band van de propagatiekaart (kader)

    def band_at(self, y: float) -> str | None:
        if not self._hours:
            return None
        c = self._cell(self.width())
        bi = int((y - self.PT) // c)
        return PF.BANDS[bi] if y >= self.PT and 0 <= bi < len(PF.BANDS) else None

    def mousePressEvent(self, e):
        b = self.band_at(e.position().y()) if e.button() == Qt.MouseButton.LeftButton else None
        if b is None:
            super().mousePressEvent(e)
            return
        e.accept()
        self.band_clicked.emit(b)
        self.update()

    def mouseMoveEvent(self, e):
        on_band = self.band_at(e.position().y()) is not None
        self.setCursor(Qt.CursorShape.PointingHandCursor if on_band else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        band = self.current_band() if callable(self.current_band) else None
        if not self._hours or band not in PF.BANDS:
            return
        c = self._cell(self.width())
        y = self.PT + PF.BANDS.index(band) * c
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(PF.ACCENT), 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(1, y - 0.5, self.PL + PF.HOURS * c - 1, c), 3, 3)
        p.end()

    def _cell(self, width: int) -> int:
        return max(4, (width - self.PL - 4) // PF.HOURS)

    def _geom(self):
        c = self._cell(self.width())
        return c, c

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        if not self._hours:
            return 90                                  # alleen de tekst "kies een doel"
        return self.PT + len(PF.BANDS) * self._cell(width) + 4

    def sizeHint(self):
        s = super().sizeHint()
        s.setHeight(self.heightForWidth(self.width() if self.width() > 50 else 320))
        return s

    def set_data(self, hours, grid):
        had = bool(self._hours)
        super().set_data(hours, grid)
        if had != bool(hours):
            self.updateGeometry()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.width() != self._last_w:
            self._last_w = self.width()
            self.updateGeometry()


def hudify_path_forecast(w: PF.PathForecastWidget) -> SquareGrid:
    """Vervang het v5-raster door het vierkante; de ruimte eronder blijft leeg."""
    lay = w.layout()
    old = w._grid
    grid = SquareGrid(w)
    idx = lay.indexOf(old)
    lay.replaceWidget(old, grid)
    lay.setStretch(idx, 0)
    old.hide()
    old.deleteLater()
    w._grid = grid
    lay.addStretch(1)
    return grid
