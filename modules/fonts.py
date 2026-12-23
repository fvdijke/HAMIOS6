"""
HAMIOS — lettertypen die op elk systeem bestaan.

"Segoe UI" en "Consolas" zijn van Windows. Vraagt een programma er op macOS om, dan bouwt Qt
eerst een lijst met alle lettertype-aliassen (~0,5 s extra opstarttijd) en kiest daarna zelf
iets. Hier staat per systeem een lettertype dat er altijd is; op Windows verandert er niets.
Op Linux zijn "Sans Serif" en "Monospace" vaste namen die het systeem zelf invult.
"""

import sys

if sys.platform == "win32":
    UI, MONO = "Segoe UI", "Consolas"
elif sys.platform == "darwin":
    UI, MONO = "Helvetica Neue", "Menlo"
else:
    UI, MONO = "Sans Serif", "Monospace"
