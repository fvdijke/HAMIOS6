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
