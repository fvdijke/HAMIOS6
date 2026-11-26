"""
HAMIOS 6 — leesbare tooltips (muis-over) overal.

Qt geeft een tooltip de stylesheet van het onderdeel eronder mee. De HUD-panelen
hebben regels als 'background: transparent' en donkere tekst; daardoor waren
tooltips leeg (zwarte tekst op zwart) of doorzichtig. Hier worden alle tooltips
zonder dat onderdeel getoond, zodat alleen de HUD-tooltipstijl (TOOLTIP_QSS in de
app-stijl) geldt:

  - een app-filter vangt de gewone tooltip-gebeurtenis van elk onderdeel met een
    toolTip() en toont die tekst zelf;
  - QToolTip.showText (eigen tooltips: bandradar, beam-weergave, v5-panelen …)
    krijgt geen onderdeel meer mee.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QApplication, QToolTip, QWidget

_orig_show = QToolTip.showText


def _show(pos, text, w=None, *args, **kwargs):
    """Zoals QToolTip.showText, maar zonder de stylesheet van w over te nemen."""
    _orig_show(pos, text)


class _TipFilter(QObject):
    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.ToolTip and isinstance(obj, QWidget):
            text = obj.toolTip()
            if text:
                _orig_show(ev.globalPos(), text)
                return True
        return False


_filter: _TipFilter | None = None


def install(app: QApplication | None = None):
    """Eén keer per app: leesbare tooltips overal."""
    global _filter
    app = app or QApplication.instance()
    if app is None or _filter is not None:
        return
    from .checks import TOOLTIP_QSS
    if "QToolTip" not in (app.styleSheet() or ""):
        app.setStyleSheet((app.styleSheet() or "") + TOOLTIP_QSS)
    _filter = _TipFilter(app)
    app.installEventFilter(_filter)
    QToolTip.showText = staticmethod(_show)
