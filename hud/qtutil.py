"""HAMIOS 6 — kleine Qt-hulpjes."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject


class _Relay(QObject):
    """Doorgeefluik dat bij owner hoort: Qt verbreekt de verbinding zelf als owner
    (en dus dit kind) verdwijnt — geen handmatig losmaken, ook niet als de bron al weg is."""

    def __init__(self, owner, fn):
        super().__init__(owner)
        self._fn = fn

    def relay(self, *args):
        self._fn(*args)


def on(owner, signal, fn):
    """signal.connect(fn), maar los zodra owner verdwijnt.

    Een lambda aan een signaal van de (langer levende) Core blijft anders aan
    staan nadat het scherm is opgeruimd; het volgende signaal geeft dan
    'Internal C++ object already deleted'. Een gewone methode koppelt Qt zelf
    los, een lambda niet; daarom gaat de lambda via een Qt-object van owner."""
    r = _Relay(owner, fn)
    signal.connect(r.relay)
    return fn


class _ShowGate(QObject):
    """Werk voor een scherm dat niet in beeld is: bewaren tot het getoond wordt."""

    def __init__(self, page):
        super().__init__(page)
        self._page = page
        self._pending: dict = {}
        page.installEventFilter(self)

    def run(self, fn):
        if self._page.isVisible():
            self._pending.pop(fn, None)
            fn()
        else:
            self._pending[fn] = True             # één keer, in volgorde van binnenkomst

    def eventFilter(self, obj, ev):
        if obj is self._page and ev.type() == QEvent.Type.Show and self._pending:
            todo, self._pending = list(self._pending), {}
            for fn in todo:                      # vóór de eerste tekenbeurt: meteen actueel
                fn()
        return False


def when_visible(page, fn):
    """fn() meteen als page in beeld is; anders één keer zodra page weer getoond wordt.

    Voor schermen die op elk binnenkomend signaal (spots, propagatie, zon) rekenen:
    verborgen kost dat niets meer, en bij het tonen klopt alles meteen weer."""
    gate = getattr(page, "_show_gate", None)
    if gate is None:
        gate = page._show_gate = _ShowGate(page)
    gate.run(fn)
