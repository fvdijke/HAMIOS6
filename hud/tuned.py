"""
HAMIOS 6 — Tune buttons that show what the radio is tuned to.

After every successful tune (core.tune → listen_common.set_tuned) each Tune button
of that frequency turns green and inverted and says "Tuned" — in every panel:
Listen (list, detail panel, extra frequencies), Briefing, Console, Meteor scatter
and Bands. Any other tune makes it orange again.

    tuned.mark(button, lambda: hz)   # once; hz = the frequency the button tunes to (or None)
    tuned.refresh(button)            # after the owner changed its text (e.g. another station)
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, Signal

from . import style as S
from .strings import t


class _Bus(QObject):
    changed = Signal()


BUS = _Bus()


def tuned_hz() -> int | None:
    from .listen_common import tuned_hz as _hz
    return _hz()


def _green_qss() -> str:
    return (f"QPushButton {{ color: {S.ACCENT_INK}; background: {S.GREEN}; border: 1px solid {S.GREEN};"
            " border-radius: 8px; padding: 0 10px; }"
            "QPushButton:disabled { color: rgba(255,255,255,0.28); border-color: rgba(255,255,255,0.10);"
            " background: transparent; }")


def tuned_text(idle: str) -> str:
    """'Tune 14.074 MHz' -> 'Tuned 14.074 MHz'; a button without the word gets a tick and 'Tuned'."""
    for word in sorted({t("con.tune"), t("brief.tune")}, key=len, reverse=True):
        if word and idle.startswith(word):
            return t("con.tuned") + idle[len(word):]
    return f"✓ {t('con.tuned')}  {idle}".rstrip() if idle else t("con.tuned")


class _Watcher(QObject):
    """Child of the button: Qt drops the connection when the button goes away."""

    def __init__(self, btn):
        super().__init__(btn)
        self.btn = btn
        BUS.changed.connect(self.update)

    def update(self):
        refresh(self.btn)


def mark(btn, hz_fn: Callable[[], int | float | None]):
    btn._tuned_fn = hz_fn
    btn._tuned_on = False
    btn._tuned_watch = _Watcher(btn)
    refresh(btn)


def is_on(btn) -> bool:
    return bool(getattr(btn, "_tuned_on", False))


def refresh(btn):
    fn = getattr(btn, "_tuned_fn", None)
    if fn is None:
        return
    try:
        hz = fn()
    except Exception:
        hz = None
    cur = tuned_hz()
    on = bool(hz) and cur is not None and int(round(hz)) == cur
    if btn._tuned_on and btn.text() != getattr(btn, "_tuned_text", None):
        btn._tuned_idle_text = btn.text()            # the owner gave it a new text meanwhile
    if on and not btn._tuned_on:
        btn._tuned_idle_text = btn.text()
        btn._tuned_idle_qss = btn.styleSheet()
        btn.setStyleSheet(_green_qss())
    elif not on and btn._tuned_on:
        btn.setStyleSheet(getattr(btn, "_tuned_idle_qss", ""))
        btn.setText(getattr(btn, "_tuned_idle_text", btn.text()))
    btn._tuned_on = on
    if on:
        btn._tuned_text = tuned_text(btn._tuned_idle_text)
        btn.setText(btn._tuned_text)
