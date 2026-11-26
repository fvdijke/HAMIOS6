"""HAMIOS 6 — kleine Qt-hulpjes."""

from __future__ import annotations

from PySide6.QtCore import QObject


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
