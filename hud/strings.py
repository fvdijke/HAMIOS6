"""
HAMIOS 6 — teksten van de HUD (EN/NL).

De v5-teksten blijven in modules/i18n.py; nieuwe HUD-teksten staan hier, zodat
de gekopieerde v5-module niet hoeft te groeien. De taal volgt modules.i18n.
"""

from __future__ import annotations

from modules.i18n import get_language

_T: dict[str, dict[str, str]] = {
    "en": {
        "view.map": "Map", "view.bands": "Bands", "view.console": "Console",
        "view.sats": "Sats", "view.listen": "Listen", "view.space": "Space",
        "top.search": "Search or ask…",
        "top.alerts": "Alerts", "top.settings": "Settings",
        "top.summary.none": "Briefing appears here once the first data is in",
        "cat.off": "CAT off — enable it in Settings",
        "cat.connecting": "Connecting…",
        "cat.offline": "Radio not answering",
        "cat.lost": "CAT connection lost",
        "cat.band_down": "Band down", "cat.band_up": "Band up",
        "cat.open_console": "Open the console",
        "cat.rotator": "Rotator heading",
        "view.coming": "This view is built in phase {phase}.",
        "view.coming.what": "What comes here",
        "import.title": "Settings from HAMIOS 5",
        "import.text": "HAMIOS 5 settings were found:\n{path}\n\n"
                       "Copy your station, CAT, rotator, alerts, watchlist and satellites to HAMIOS 6?\n"
                       "HAMIOS 5 itself is not changed.",
        "import.done": "Copied {n} settings from HAMIOS 5.",
    },
    "nl": {
        "view.map": "Kaart", "view.bands": "Banden", "view.console": "Console",
        "view.sats": "Sats", "view.listen": "Luisteren", "view.space": "Ruimte",
        "top.search": "Zoek of vraag…",
        "top.alerts": "Meldingen", "top.settings": "Instellingen",
        "top.summary.none": "De briefing verschijnt zodra de eerste gegevens binnen zijn",
        "cat.off": "CAT uit — zet het aan in Instellingen",
        "cat.connecting": "Verbinden…",
        "cat.offline": "Radio reageert niet",
        "cat.lost": "CAT-verbinding verbroken",
        "cat.band_down": "Band omlaag", "cat.band_up": "Band omhoog",
        "cat.open_console": "Console openen",
        "cat.rotator": "Rotorrichting",
        "view.coming": "Dit scherm wordt gebouwd in fase {phase}.",
        "view.coming.what": "Wat hier komt",
        "import.title": "Instellingen uit HAMIOS 5",
        "import.text": "Er zijn HAMIOS 5-instellingen gevonden:\n{path}\n\n"
                       "Station, CAT, rotor, meldingen, watchlist en satellieten overnemen in HAMIOS 6?\n"
                       "HAMIOS 5 zelf wordt niet gewijzigd.",
        "import.done": "{n} instellingen overgenomen uit HAMIOS 5.",
    },
}


def t(key: str, **kw) -> str:
    lang = get_language() if get_language() in _T else "en"
    s = _T[lang].get(key) or _T["en"].get(key) or key
    return s.format(**kw) if kw else s
