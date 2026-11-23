"""HAMIOS 6 — kleine Qt-hulpjes."""

from __future__ import annotations


def on(owner, signal, fn):
    """signal.connect(fn), maar los zodra owner verdwijnt.

    Een lambda aan een signaal van de (langer levende) Core blijft anders aan
    staan nadat het scherm is opgeruimd; het volgende signaal geeft dan
    'Internal C++ object already deleted'. Een gewone methode koppelt Qt zelf
    los, een lambda niet."""
    signal.connect(fn)

    def _drop(*_):
        try:
            signal.disconnect(fn)
        except (RuntimeError, TypeError):
            pass
    owner.destroyed.connect(_drop)
    return fn
