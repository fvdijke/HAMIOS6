"""
HAMIOS 6 — Tune-knoppen alleen bruikbaar als er een radio antwoordt.

Zonder CAT (uit in de instellingen, of geen radio aangesloten / geen antwoord) kan
afstemmen niet; dan zijn alle Tune-knoppen grijs, met een tip waarom. Eén poort per
CatController volgt de CAT-status; knoppen melden zich aan met bind():

    gate = tune_gate(core.cat)
    gate.bind(button)                     # grijs zonder radio
    gate.want(button, has_frequency)      # eigen voorwaarde erbij (b.v. iets gekozen)
    gate.ok                               # voor getekende knoppen (tabellen)
"""

from __future__ import annotations

import weakref

from PySide6.QtCore import QObject, Qt, Signal

from .strings import t


class TuneGate(QObject):
    changed = Signal(bool)                  # radio wel/niet bruikbaar

    def __init__(self, cat):
        super().__init__(cat)
        self._cat = cat
        self._widgets: "weakref.WeakSet" = weakref.WeakSet()
        self._wants: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()
        self._tips: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()
        self._allow: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()
        cat.state_changed.connect(self._on_state)
        from . import listen_source as LS
        LS.BUS.changed.connect(self._refresh)       # CAT | SDR switched: buttons that tune through the SDR

    def allow(self, w, fn):
        """fn() True: the button works without a radio too (it tunes the SDR)."""
        self._allow[w] = fn
        if w in self._widgets:
            self._apply(w)

    def _refresh(self):
        for w in list(self._widgets):
            self._apply(w)

    @property
    def ok(self) -> bool:
        return getattr(self._cat, "state", "off") == "online"

    def reason(self) -> str:
        st = getattr(self._cat, "state", "off")
        return t("tune.need_cat_off") if st == "off" else t("tune.need_radio")

    def bind(self, w, want: bool = True):
        """Knop grijs zolang er geen radio is; zijn eigen tip komt terug zodra het kan."""
        self._widgets.add(w)
        self._wants[w] = bool(want)
        self._tips.setdefault(w, w.toolTip())
        self._apply(w)
        return w

    def want(self, w, want: bool):
        """Eigen voorwaarde van de knop (b.v. 'er is een station gekozen')."""
        if w not in self._widgets:
            self.bind(w, want)
            return
        self._wants[w] = bool(want)
        self._apply(w)

    def set_tip(self, w, tip: str):
        """Tip voor als afstemmen wel kan (de knop zet die zelf, b.v. per frequentie)."""
        self._tips[w] = tip
        self._apply(w)

    def _apply(self, w):
        try:
            fn = self._allow.get(w)
            ok = self.ok or bool(fn and fn())
            on = ok and self._wants.get(w, True)
            w.setEnabled(on)                     # grijs = niet klikbaar
            w.setCursor(Qt.CursorShape.PointingHandCursor if on else Qt.CursorShape.ArrowCursor)
            w.setToolTip(self._tips.get(w, "") if ok else self.reason())
        except RuntimeError:                 # widget al opgeruimd
            self._widgets.discard(w)

    def _on_state(self, _st):
        for w in list(self._widgets):
            self._apply(w)
        self.changed.emit(self.ok)


def tune_gate(cat) -> TuneGate:
    """De poort van deze CAT-verbinding (één per CatController)."""
    g = getattr(cat, "_tune_gate", None)
    if g is None:
        g = TuneGate(cat)
        cat._tune_gate = g
    return g
