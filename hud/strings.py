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
        "card.space": "Space weather", "card.lightning": "Lightning · QRN",
        "card.lightning.off": "Lightning detection off",
        "card.lightning.off_sub": "Turn it on in Settings → Lightning",
        "card.qrn.none": "No QRN from lightning", "card.qrn.low": "Low QRN on LF / 160 m",
        "card.qrn.mod": "Moderate QRN on LF / 160 m", "card.qrn.high": "Heavy QRN on the low bands",
        "card.lightning.sub": "{n} strikes within 2000 km · nearest {near}",
        "card.nextpass": "Next pass", "card.nextpass.none": "No tracked satellite passes in the next 24 h",
        "card.nextpass.now": "now", "card.nextpass.in_min": "in {n} min",
        "card.nextpass.in_h": "in {h} h {m:02d} min",
        "brief.title": "Briefing", "brief.waiting": "Waiting for the first solar and propagation data…",
        "brief.tune": "Tune",
        "side.spots": "Spots", "side.wspr": "WSPR", "side.mysignal": "My signal",
        "side.watch": "Watchlist", "side.path": "Path",
        "layers.style": "Map style", "layers.follow": "Follow theme", "layers.title": "Map layers",
        "layers.downloading": "Downloading {name}…", "layers.dl_failed": "{name} could not be downloaded",
        "map.classic": "Classic (HAMIOS 5)", "map.dark": "Dark", "map.light": "Light",
        "map.contrast": "High contrast", "map.satellite": "Satellite", "map.night": "Night lights",
        "map.relief": "Relief",
        "dock.layers": "Layers", "dock.briefing": "Briefing", "dock.sidepanel": "Side panel",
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
        "card.space": "Ruimteweer", "card.lightning": "Onweer · QRN",
        "card.lightning.off": "Onweerdetectie uit",
        "card.lightning.off_sub": "Zet het aan in Instellingen → Onweer",
        "card.qrn.none": "Geen QRN van onweer", "card.qrn.low": "Weinig QRN op LF / 160 m",
        "card.qrn.mod": "Matige QRN op LF / 160 m", "card.qrn.high": "Veel QRN op de lage banden",
        "card.lightning.sub": "{n} inslagen binnen 2000 km · dichtstbij {near}",
        "card.nextpass": "Volgende pas", "card.nextpass.none": "Geen passen van gevolgde satellieten in de komende 24 uur",
        "card.nextpass.now": "nu", "card.nextpass.in_min": "over {n} min",
        "card.nextpass.in_h": "over {h} u {m:02d} min",
        "brief.title": "Briefing", "brief.waiting": "Wachten op de eerste zon- en propagatiegegevens…",
        "brief.tune": "Afstemmen",
        "side.spots": "Spots", "side.wspr": "WSPR", "side.mysignal": "Mijn signaal",
        "side.watch": "Watchlist", "side.path": "Pad",
        "layers.style": "Kaartstijl", "layers.follow": "Volg thema", "layers.title": "Kaartlagen",
        "layers.downloading": "{name} downloaden…", "layers.dl_failed": "{name} kon niet worden gedownload",
        "map.classic": "Klassiek (HAMIOS 5)", "map.dark": "Donker", "map.light": "Licht",
        "map.contrast": "Hoog contrast", "map.satellite": "Satelliet", "map.night": "Nachtlichten",
        "map.relief": "Reliëf",
        "dock.layers": "Lagen", "dock.briefing": "Briefing", "dock.sidepanel": "Zijpaneel",
    },
}


def t(key: str, **kw) -> str:
    lang = get_language() if get_language() in _T else "en"
    s = _T[lang].get(key) or _T["en"].get(key) or key
    return s.format(**kw) if kw else s
