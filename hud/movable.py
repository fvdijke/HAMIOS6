"""
HAMIOS 6 — panelen verslepen en verbergen.

make_movable() geeft een glaspaneel rechtsboven twee knopjes: een greep (slepen;
dubbelklik = terug naar de standaardplek) en een kruisje (verbergen; weer aanzetten
via het Lagen-paneel). Slepen kan ook op de achtergrond van het paneel zelf, op
plekken waar geen knop of tabel de muis gebruikt.

De plek wordt bewaard in cfg.panel_pos ({"map.brief": [x, y]}, linksboven, in
pixels van de pagina). De pagina deelt eerst alles in zoals altijd en roept daarna
apply_pos() aan: een bewaarde plek wint, binnen de pagina gehouden.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, QObject, QEvent, QPoint, QRectF, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget, QHBoxLayout

from . import style as S
from .strings import t

STRIP = 14          # extra ruimte bovenin het paneel voor de knopjes
BTN = 18            # knopjes zijn BTN × BTN
DRAG_MIN = 4        # pas slepen na zoveel pixels (een klik blijft een klik)


class _ChromeButton(QWidget):
    """Klein getekend knopje (zelf getekend: geen lettertype nodig op mac/Linux)."""
    clicked = Signal()

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind                        # "grip" of "close"
        self.setFixedSize(BTN, BTN)
        self._hover = False
        self.setCursor(Qt.CursorShape.OpenHandCursor if kind == "grip"
                       else Qt.CursorShape.PointingHandCursor)

    def enterEvent(self, ev):
        self._hover = True
        self.update()
        super().enterEvent(ev)

    def leaveEvent(self, ev):
        self._hover = False
        self.update()
        super().leaveEvent(ev)

    def mousePressEvent(self, ev):
        if self.kind == "close" and ev.button() == Qt.MouseButton.LeftButton:
            ev.accept()
            return
        ev.ignore()                              # greep: naar het paneel (slepen)

    def mouseReleaseEvent(self, ev):
        if self.kind == "close" and ev.button() == Qt.MouseButton.LeftButton:
            ev.accept()
            if self.rect().contains(ev.position().toPoint()):
                self.clicked.emit()
            return
        ev.ignore()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor(S.ACCENT) if self._hover else QColor(S.MUTED)
        if self._hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 22))
            p.drawRoundedRect(QRectF(self.rect()), 5, 5)
        if self.kind == "grip":                  # 2 × 3 stipjes
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            for cx in (7, 11):
                for cy in (5, 9, 13):
                    p.drawEllipse(QRectF(cx - 1.2, cy - 1.2, 2.4, 2.4))
        else:                                    # kruisje
            p.setPen(QPen(col, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPoint(5, 5), QPoint(13, 13))
            p.drawLine(QPoint(13, 5), QPoint(5, 13))


class _Chrome(QWidget):
    def __init__(self, parent, closable: bool = True):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(2)
        self.grip = _ChromeButton("grip", self)
        self.grip.setToolTip(t("panel.move_tip"))
        h.addWidget(self.grip)
        self.close_btn = None
        if closable:
            self.close_btn = _ChromeButton("close", self)
            self.close_btn.setToolTip(t("panel.hide_tip"))
            h.addWidget(self.close_btn)
        self.setFixedSize(2 * BTN + 2 if closable else BTN, BTN)

    def mousePressEvent(self, ev):
        ev.ignore()                              # tussenruimte: ook slepen


class Mover(QObject):
    """Maakt één paneel versleepbaar en verbergbaar."""

    def __init__(self, panel: QWidget, key: str, cfg, on_hide: Callable[[], None] | None,
                 relayout: Callable[[], None]):
        super().__init__(panel)
        self.panel, self.key, self.cfg = panel, key, cfg
        self._on_hide, self._relayout = on_hide, relayout
        self._press: QPoint | None = None        # globale muisplek bij indrukken
        self._start = QPoint()                   # paneelplek bij indrukken
        self._dragging = False
        lay = panel.layout()
        if lay is not None:                      # ruimte voor de knopjes: niets wordt bedekt
            m = lay.contentsMargins()
            lay.setContentsMargins(m.left(), m.top() + STRIP, m.right(), m.bottom())
        self.chrome = _Chrome(panel, closable=on_hide is not None)   # eigen sluitknop: alleen een greep
        if self.chrome.close_btn is not None:
            self.chrome.close_btn.clicked.connect(self._hide)
        panel._mover = self
        panel.installEventFilter(self)
        self._place_chrome()

    # ── plek ──────────────────────────────────────────────────────────────────
    def saved(self) -> list | None:
        pos = (getattr(self.cfg, "panel_pos", None) or {}).get(self.key)
        if isinstance(pos, (list, tuple)) and len(pos) == 2:
            return [int(pos[0]), int(pos[1])]
        return None

    def apply(self):
        """Bewaarde plek toepassen (na de gewone indeling van de pagina)."""
        pos = self.saved()
        if pos is not None:
            self.panel.move(self._clamp(QPoint(*pos)))

    def _clamp(self, p: QPoint) -> QPoint:
        par = self.panel.parentWidget()
        if par is None:
            return p
        x = max(0, min(p.x(), par.width() - self.panel.width()))
        y = max(0, min(p.y(), par.height() - self.panel.height()))
        return QPoint(x, y)

    def _store(self, p: QPoint | None):
        d = dict(getattr(self.cfg, "panel_pos", None) or {})
        if p is None:
            d.pop(self.key, None)
        else:
            d[self.key] = [p.x(), p.y()]
        self.cfg.panel_pos = d

    def reset(self):
        """Terug naar de standaardplek."""
        self._store(None)
        self._save()
        self._relayout()

    def _save(self):
        from modules.config import save_config
        save_config(self.cfg)

    def _hide(self):
        self._on_hide()

    def _place_chrome(self):
        self.chrome.move(self.panel.width() - self.chrome.width() - 8, 4)
        self.chrome.raise_()

    # ── muis ──────────────────────────────────────────────────────────────────
    def _draggable_at(self, pos: QPoint) -> bool:
        """Achtergrond, tekst en de greep: ja. Iets aanklikbaars (eigen cursor, zoals
        een rij in de Briefing die een klik doorlaat): nee."""
        w = self.panel.childAt(pos)
        while w is not None and w is not self.panel:
            if w is self.chrome.grip:
                return True
            if w.testAttribute(Qt.WidgetAttribute.WA_SetCursor):
                return False
            w = w.parentWidget()
        return True

    def eventFilter(self, obj, ev):
        if obj is not self.panel:
            return False
        et = ev.type()
        if et == QEvent.Type.Resize:
            self._place_chrome()
        elif et == QEvent.Type.MouseButtonDblClick:
            if self.chrome.geometry().contains(ev.position().toPoint()):
                self.reset()
                return True
        elif et == QEvent.Type.MouseButtonPress:
            if ev.button() == Qt.MouseButton.LeftButton and self._draggable_at(ev.position().toPoint()):
                self._press = ev.globalPosition().toPoint()
                self._start = self.panel.pos()
                self._dragging = False
                self.panel.grabMouse()
                return True
        elif et == QEvent.Type.MouseMove and self._press is not None:
            delta = ev.globalPosition().toPoint() - self._press
            if not self._dragging and delta.manhattanLength() < DRAG_MIN:
                return True
            if not self._dragging:
                self._dragging = True
                self.panel.setCursor(Qt.CursorShape.ClosedHandCursor)
                self.panel.raise_()
            self._store(self._clamp(self._start + delta))
            self._relayout()                     # pagina zet hem neer en past het masker aan
            return True
        elif et == QEvent.Type.MouseButtonRelease and self._press is not None:
            self.panel.releaseMouse()
            self._press = None
            if self._dragging:
                self._dragging = False
                self.panel.unsetCursor()
                self._save()
            return True
        return False


def make_movable(panel: QWidget, key: str, cfg, on_hide: Callable[[], None] | None,
                 relayout: Callable[[], None]) -> Mover:
    """on_hide=None: geen kruisje (het paneel heeft al een eigen sluitknop)."""
    return Mover(panel, key, cfg, on_hide, relayout)


def apply_pos(*panels: QWidget):
    for p in panels:
        m = getattr(p, "_mover", None)
        if m is not None:
            m.apply()


def reset_all(cfg, prefix: str):
    """Alle panelen van één scherm ('map.', 'sats.') terug naar hun standaardplek."""
    d = dict(getattr(cfg, "panel_pos", None) or {})
    cfg.panel_pos = {k: v for k, v in d.items() if not k.startswith(prefix)}
    from modules.config import save_config
    save_config(cfg)
