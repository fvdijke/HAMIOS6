"""
HAMIOS 6 — leesbare tooltips (muis-over) overal.

Qt geeft een tooltip de stylesheets van het onderdeel eronder (en zijn ouders) mee.
De HUD-panelen hebben regels als 'QWidget { background: transparent }' en donkere
tekst; daardoor waren tooltips leeg (zwarte tekst op zwart) of doorzichtig.

Oplossing zonder kosten per gebeurtenis:
  - elke stylesheet die HAMIOS zet krijgt achteraan de HUD-tooltipregel; binnen
    één stylesheet wint de laatste regel, dus 'QToolTip' verslaat 'QWidget';
  - de app-stijl krijgt dezelfde regel (onderdelen zonder eigen stylesheet);
  - QToolTip.showText (eigen tooltips: bandradar, beam-weergave, v5-panelen …)
    krijgt geen onderdeel meer mee, zodat alleen de app-stijl telt.

(Eerder ving een app-brede eventfilter elke gebeurtenis af: dat kostte bij elke
muisbeweging en tekenbeurt Python-tijd en gaf storingen bij half-opgebouwde onderdelen.)
"""

from __future__ import annotations

from PySide6.QtWidgets import QApplication, QToolTip, QWidget

_orig_show = QToolTip.showText
_orig_set_ss = QWidget.setStyleSheet
_installed = False


def _show(pos, text, w=None, *args, **kwargs):
    """Zoals QToolTip.showText, maar zonder de stylesheet van w over te nemen."""
    _orig_show(pos, text)


def _set_style_sheet(self, sheet):
    from .checks import TOOLTIP_QSS
    if sheet and "QToolTip" not in sheet:
        sheet = sheet + TOOLTIP_QSS
    if sheet == self.styleSheet():
        return          # Qt stylet anders de widget en al zijn kinderen opnieuw (bv. elke bandrij per verversing)
    _orig_set_ss(self, sheet)


def install(app: QApplication | None = None):
    """Eén keer per app: leesbare tooltips overal."""
    global _installed
    app = app or QApplication.instance()
    if app is None or _installed:
        return
    _installed = True
    from .checks import TOOLTIP_QSS
    if "QToolTip" not in (app.styleSheet() or ""):
        app.setStyleSheet((app.styleSheet() or "") + TOOLTIP_QSS)
    QWidget.setStyleSheet = _set_style_sheet
    QToolTip.showText = staticmethod(_show)
