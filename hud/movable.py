"""
HAMIOS 6 — panelen verslepen, groter/kleiner maken en verbergen.

make_movable() geeft een glaspaneel rechtsboven twee knopjes: een greep (slepen;
dubbelklik = terug naar de standaardplek) en een kruisje (verbergen; weer aanzetten
via het Lagen-paneel). Slepen kan ook op de achtergrond van het paneel zelf, op
plekken waar geen knop of tabel de muis gebruikt.

Formaat (6.0.12): elke rand en hoek is te verslepen (de muis laat zien welke kant
op); rechtsonder staat een greepje als hint. Nooit kleiner dan de inhoud nodig heeft.

De plek wordt bewaard in cfg.panel_pos ({"map.brief": [x, y]} of, met formaat,
[x, y, w, h]; linksboven, in pixels van de pagina). De pagina deelt eerst alles in
zoals altijd en roept daarna apply_pos() aan: wat bewaard is wint, binnen de pagina.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, QObject, QEvent, QPoint, QRect, QRectF, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QWidget

from . import style as S
from .strings import t

STRIP = 14          # extra ruimte bovenin het paneel voor de knopjes
BTN = 18            # knopjes zijn BTN × BTN
DRAG_MIN = 4        # pas slepen na zoveel pixels (een klik blijft een klik)
EDGE = 6            # zo dicht bij de rand: formaat aanpassen
CORNER = 14         # zo dicht bij een hoek: twee kanten tegelijk
MIN_W, MIN_H = 180, 110
QMAX = 16777215     # QWIDGETSIZE_MAX

_CURSORS = {"l": Qt.CursorShape.SizeHorCursor, "r": Qt.CursorShape.SizeHorCursor,
            "t": Qt.CursorShape.SizeVerCursor, "b": Qt.CursorShape.SizeVerCursor,
            "tl": Qt.CursorShape.SizeFDiagCursor, "br": Qt.CursorShape.SizeFDiagCursor,
            "tr": Qt.CursorShape.SizeBDiagCursor, "bl": Qt.CursorShape.SizeBDiagCursor}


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


class _ResizeHint(QWidget):
    """Drie schuine streepjes rechtsonder: hier kun je het formaat aanpassen.
    Laat de muis door (het paneel zelf handelt het slepen af)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(12, 12)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(255, 255, 255, 70), 1.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for d in (3, 6, 9):
            p.drawLine(QPoint(11 - d, 11), QPoint(11, 11 - d))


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
        self._edge = ""                          # formaat aanpassen: welke kant(en)
        self._start_rect = QRect()
        self._cursor_set = False
        lay = panel.layout()
        if lay is not None:                      # ruimte voor de knopjes: niets wordt bedekt
            m = lay.contentsMargins()
            lay.setContentsMargins(m.left(), m.top() + STRIP, m.right(), m.bottom())
        self.chrome = _Chrome(panel, closable=on_hide is not None)   # eigen sluitknop: alleen een greep
        if self.chrome.close_btn is not None:
            self.chrome.close_btn.clicked.connect(self._hide)
        self.hint = _ResizeHint(panel)
        panel._mover = self
        _install_front_filter()                  # a click in any panel brings it to the front
        panel.setMouseTracking(True)             # cursor aan de rand, ook zonder knop
        panel.installEventFilter(self)
        self._place_chrome()

    # ── plek ──────────────────────────────────────────────────────────────────
    def _raw(self) -> list | None:
        v = (getattr(self.cfg, "panel_pos", None) or {}).get(self.key)
        if isinstance(v, (list, tuple)) and len(v) in (2, 4):
            try:
                return [int(x) for x in v]
            except (TypeError, ValueError):
                return None
        return None

    def saved(self) -> list | None:
        v = self._raw()
        return v[:2] if v else None

    def saved_size(self) -> list | None:
        v = self._raw()
        return v[2:] if v and len(v) == 4 else None

    def min_size(self) -> tuple[int, int]:
        h = self.panel.minimumSizeHint()
        return max(MIN_W, h.width()), max(MIN_H, h.height())

    def apply(self):
        """Bewaarde plek en formaat toepassen (na de gewone indeling van de pagina)."""
        size = self.saved_size()
        if size is not None:
            par = self.panel.parentWidget()
            mw, mh = self.min_size()
            w, h = max(mw, size[0]), max(mh, size[1])
            if par is not None:
                w, h = min(w, max(mw, par.width())), min(h, max(mh, par.height()))
            self.panel.setMinimumSize(0, 0)      # een vaste breedte van de pagina mag wijken
            self.panel.setMaximumSize(QMAX, QMAX)
            self.panel.resize(w, h)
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

    def _store(self, p: QPoint | None, size: tuple[int, int] | None = None):
        d = dict(getattr(self.cfg, "panel_pos", None) or {})
        if p is None:
            d.pop(self.key, None)
        else:
            size = size or (tuple(self.saved_size()) if self.saved_size() else None)
            d[self.key] = [p.x(), p.y()] + ([int(size[0]), int(size[1])] if size else [])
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
        self.hint.move(self.panel.width() - self.hint.width() - 4, self.panel.height() - self.hint.height() - 4)
        self.hint.raise_()

    def edge_at(self, pos: QPoint) -> str:
        """'' of de kant(en) waar je het formaat aanpast: l, r, t, b, tl, tr, bl, br."""
        w, h = self.panel.width(), self.panel.height()
        x, y = pos.x(), pos.y()
        if not (0 <= x < w and 0 <= y < h):
            return ""
        c = self.panel.childAt(pos)
        if c is not None and (c is self.chrome or self.chrome.isAncestorOf(c)):
            return ""
        near_l, near_r = x < CORNER, x >= w - CORNER
        near_t, near_b = y < CORNER, y >= h - CORNER
        on_l, on_r, on_t, on_b = x < EDGE, x >= w - EDGE, y < EDGE, y >= h - EDGE
        if (on_t or on_l) and near_t and near_l:
            return "tl"
        if (on_t or on_r) and near_t and near_r:
            return "tr"
        if (on_b or on_l) and near_b and near_l:
            return "bl"
        if (on_b or on_r) and near_b and near_r:
            return "br"
        return "l" if on_l else "r" if on_r else "t" if on_t else "b" if on_b else ""

    def _resized(self, delta: QPoint) -> QRect:
        """Nieuw vlak bij het slepen van een rand, binnen de pagina en niet te klein."""
        r = QRect(self._start_rect)
        mw, mh = self.min_size()
        par = self.panel.parentWidget()
        pw = par.width() if par is not None else 10 ** 6
        ph = par.height() if par is not None else 10 ** 6
        left, top, right, bottom = r.left(), r.top(), r.right() + 1, r.bottom() + 1
        e = self._edge
        if "l" in e:
            left = max(0, min(left + delta.x(), right - mw))
        if "r" in e:
            right = min(pw, max(right + delta.x(), left + mw))
        if "t" in e:
            top = max(0, min(top + delta.y(), bottom - mh))
        if "b" in e:
            bottom = min(ph, max(bottom + delta.y(), top + mh))
        return QRect(left, top, right - left, bottom - top)

    def _hover_cursor(self, pos: QPoint):
        e = self.edge_at(pos)
        if e:
            self.panel.setCursor(_CURSORS[e])
            self._cursor_set = True
        elif self._cursor_set:
            self.panel.unsetCursor()
            self._cursor_set = False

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
        elif et == QEvent.Type.Leave and self._press is None and self._cursor_set:
            self.panel.unsetCursor()
            self._cursor_set = False
        elif et == QEvent.Type.MouseButtonPress:
            pos = ev.position().toPoint()
            edge = self.edge_at(pos) if ev.button() == Qt.MouseButton.LeftButton else ""
            if edge:                             # formaat aanpassen
                self._edge = edge
                self._press = ev.globalPosition().toPoint()
                self._start_rect = self.panel.geometry()
                self._dragging = False
                self.panel.raise_()
                self.panel.grabMouse()
                return True
            if ev.button() == Qt.MouseButton.LeftButton and self._draggable_at(pos):
                self._press = ev.globalPosition().toPoint()
                self._start = self.panel.pos()
                self._dragging = False
                self.panel.grabMouse()
                return True
        elif et == QEvent.Type.MouseMove and self._press is None:
            self._hover_cursor(ev.position().toPoint())
        elif et == QEvent.Type.MouseMove and self._edge:
            r = self._resized(ev.globalPosition().toPoint() - self._press)
            self._dragging = True
            self._store(r.topLeft(), (r.width(), r.height()))
            self._relayout()                     # pagina zet hem neer en past het masker aan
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
            self._edge = ""
            if self._dragging:
                self._dragging = False
                self.panel.unsetCursor()
                self._cursor_set = False
                self._save()
            return True
        return False


def widen_list(box: QWidget):
    """The opened list of a dropdown (box = its frame): never cut off names in a narrow dropdown."""
    combo = box.parentWidget()
    view = combo.view()
    need = view.sizeHintForColumn(combo.modelColumn()) + 4
    if combo.count() > combo.maxVisibleItems():
        need += view.verticalScrollBar().sizeHint().width()
    scr = combo.screen()
    if need > box.width():
        x = box.x()
        if scr is not None:
            area = scr.availableGeometry()
            need = min(need, area.width())
            x = max(area.left(), min(x, area.right() + 1 - need))
        box.setGeometry(x, box.y(), need, box.height())


class _FrontFilter(QObject):
    """Application-wide: a mouse press anywhere in a movable panel brings that panel to the
    front. The panel's parent remembers it (_front_panel), so a relayout that raises the
    panels in their fixed order puts it back on top (see HudWindow._layout).
    Also: the opened list of a dropdown is made wide enough for its texts."""

    def eventFilter(self, obj, ev):
        et = ev.type()
        if et == QEvent.Type.Show and isinstance(obj, QFrame) and isinstance(obj.parentWidget(), QComboBox):
            widen_list(obj)
        elif et == QEvent.Type.MouseButtonPress and isinstance(obj, QWidget):
            w = obj
            while w is not None:
                if getattr(w, "_mover", None) is not None:
                    bring_to_front(w)
                    break
                w = w.parentWidget()
        return False


_FRONT: list = []


def _install_front_filter():
    if _FRONT:
        return
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        return
    f = _FrontFilter(app)
    app.installEventFilter(f)
    _FRONT.append(f)


def bring_to_front(panel: QWidget):
    panel.raise_()
    par = panel.parentWidget()
    if par is not None:
        par._front_panel = panel
        for ch in par.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly):
            if getattr(ch, "_stay_on_top", False) and ch.isVisible():
                ch.raise_()                       # e.g. the Layers panel of the map stays above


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
    """Alle panelen van één scherm ('map.', 'sats.') terug naar hun standaardplek en -formaat."""
    d = dict(getattr(cfg, "panel_pos", None) or {})
    cfg.panel_pos = {k: v for k, v in d.items() if not k.startswith(prefix)}
    from modules.config import save_config
    save_config(cfg)
