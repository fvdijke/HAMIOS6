"""HAMIOS 6 — achtergrondthreads (QThread) veilig laten aflopen.

Een QThread mag pas verdwijnen als hij klaar is; anders breekt Qt het hele programma
af ("QThread: Destroyed while thread is still running": access violation op Windows,
segfault/abort op macOS). Dat gebeurde in twee gevallen:

  - de thread had een widget als Qt-ouder: verdwijnt die widget (venster dicht,
    paneel opnieuw opgebouwd, testvenster opgeruimd) terwijl de thread nog werkt
    (netwerk, rekenen), dan verwijdert Qt de thread mee;
  - de thread had geen ouder en alleen zijn eigenaar hield hem vast in Python:
    verdwijnt de eigenaar, dan ruimt Python de draaiende thread op.

keep_thread_alive(t) maakt de thread los van zijn ouder en houdt hem vast tot
`finished`. Signalen naar een eigenaar die intussen weg is, laat Qt vervallen (of ze
komen niets meer tegen); de thread zelf loopt gewoon af.
"""

from __future__ import annotations

import gc
import weakref

_LIVE_THREADS: set = set()


def keep_thread_alive(t):
    """Voor het starten aanroepen. Geeft t terug."""
    try:
        if t.parent() is not None:
            t.setParent(None)          # niet met de widget mee laten verwijderen
    except RuntimeError:
        return t
    _LIVE_THREADS.add(t)
    t.finished.connect(lambda th=t: _LIVE_THREADS.discard(th))
    return t


def weak_slot(obj, name: str):
    """Signaal van een thread → methode van een kaartlaag (QGraphicsItem, geen QObject).

    PySide houdt de laag bij zo'n verbinding niet vast en weet ook niet dat hij weg is:
    een melding die nog in de wachtrij staat, roept de methode dan aan op vrijgegeven
    geheugen (een willekeurig ander object, of een crash). Deze tussenfunctie kijkt eerst
    of de laag er nog is."""
    ref = weakref.ref(obj)

    def call(*args):
        o = ref()
        if o is not None:
            getattr(o, name)(*args)
    return call


# Seconden tussen de rondes. Nieuw: elke seconde (een paar ms). Oud: in stukjes. Volledig: zelden,
# want die kan met veel objecten 0,2 s duren en dan hapert de kaart.
_OLD_EVERY, _FULL_EVERY = 10, 300


def gc_on_gui_thread(app):
    """Python's opruimronde (kringverwijzingen) alleen nog op de GUI-thread.

    Normaal start die ronde in de thread die toevallig de grens haalt. Ruimt een
    achtergrondthread zo een QTimer op ("Timers cannot be stopped from another thread"),
    dan blijft die in Qt's timerlijst staan en crasht HAMIOS bij de volgende tik.
    Aanroepen op de GUI-thread, na het maken van de QApplication."""
    from PySide6.QtCore import QTimer
    gc.disable()
    t = QTimer(app)
    ticks = [0]

    def tick():
        ticks[0] += 1
        if ticks[0] % _FULL_EVERY == 0:
            gc.collect()
        elif ticks[0] % _OLD_EVERY == 0:
            gc.collect(1)
        elif gc.get_count()[0] > gc.get_threshold()[0]:
            gc.collect(0)
    t.timeout.connect(tick)
    t.start(1000)
    return t
