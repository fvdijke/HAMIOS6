"""
HAMIOS — digitale modi: standaard dial-frequenties (USB) voor FT8, FT4, WSPR, JS8Call, MSK144,
Q65 en verwante modi (WSJT-X-standaardwaarden + IARU-aanbevelingen). Getoond in hud/listen_views.py.
"""

# ── Frequentietabel ────────────────────────────────────────────────────────────
# (dial_khz, mode, band, regio, opmerkingen)

_FREQS = [
    # FT8 — standaard (bron: WSJT-X defaults + IARU)
    (1840.000,  "FT8",     "160m", "Wereld",  "Standaard 160m"),
    (3573.000,  "FT8",     "80m",  "Wereld",  "Standaard 80m"),
    (3568.000,  "FT8",     "80m",  "Japan",   "JA regio"),
    (5357.000,  "FT8",     "60m",  "USA/VK",  "5 MHz kanalen"),
    (7074.000,  "FT8",     "40m",  "Wereld",  "Standaard 40m"),
    (7056.000,  "FT8",     "40m",  "Europa",  "Alternatief EU"),
    (10136.000, "FT8",     "30m",  "Wereld",  "Standaard 30m"),
    (14074.000, "FT8",     "20m",  "Wereld",  "Standaard 20m"),
    (14090.000, "FT8",     "20m",  "Wereld",  "Alternatief / DX"),
    (18100.000, "FT8",     "17m",  "Wereld",  "Standaard 17m"),
    (21074.000, "FT8",     "15m",  "Wereld",  "Standaard 15m"),
    (21091.000, "FT8",     "15m",  "Wereld",  "Alternatief"),
    (24915.000, "FT8",     "12m",  "Wereld",  "Standaard 12m"),
    (28074.000, "FT8",     "10m",  "Wereld",  "Standaard 10m"),
    (28180.000, "FT8",     "10m",  "Wereld",  "Alternatief 10m"),
    (50313.000, "FT8",     "6m",   "Wereld",  "Standaard 6m"),
    (50323.000, "FT8",     "6m",   "Wereld",  "Alternatief 6m"),
    (70154.000, "FT8",     "4m",   "Europa",  "4m (EU)"),
    (144174.000,"FT8",     "2m",   "Wereld",  "Standaard 2m"),
    (432174.000,"FT8",     "70cm", "Wereld",  "Standaard 70cm"),
    (1296174.000,"FT8",    "23cm", "Wereld",  "Standaard 23cm"),

    # FT4
    (3575.000,  "FT4",     "80m",  "Wereld",  "Standaard 80m"),
    (7047.500,  "FT4",     "40m",  "Wereld",  "Standaard 40m"),
    (10140.000, "FT4",     "30m",  "Wereld",  "Standaard 30m"),
    (14080.000, "FT4",     "20m",  "Wereld",  "Standaard 20m"),
    (18104.000, "FT4",     "17m",  "Wereld",  "Standaard 17m"),
    (21140.000, "FT4",     "15m",  "Wereld",  "Standaard 15m"),
    (24919.000, "FT4",     "12m",  "Wereld",  "Standaard 12m"),
    (28180.000, "FT4",     "10m",  "Wereld",  "Standaard 10m"),
    (50318.000, "FT4",     "6m",   "Wereld",  "Standaard 6m"),
    (70132.000, "FT4",     "4m",   "Europa",  "4m (EU)"),
    (144170.000,"FT4",     "2m",   "Wereld",  "Standaard 2m"),

    # WSPR (dial USB)
    (136.000,   "WSPR",    "2200m","Wereld",  "LF"),
    (474.200,   "WSPR",    "630m", "Wereld",  "MF"),
    (1836.600,  "WSPR",    "160m", "Wereld",  "Standaard 160m"),
    (3568.600,  "WSPR",    "80m",  "Wereld",  "Standaard 80m"),
    (5287.200,  "WSPR",    "60m",  "Wereld",  "60m"),
    (7038.600,  "WSPR",    "40m",  "Wereld",  "Standaard 40m"),
    (10138.700, "WSPR",    "30m",  "Wereld",  "Standaard 30m"),
    (14095.600, "WSPR",    "20m",  "Wereld",  "Standaard 20m"),
    (18104.600, "WSPR",    "17m",  "Wereld",  "Standaard 17m"),
    (21094.600, "WSPR",    "15m",  "Wereld",  "Standaard 15m"),
    (24924.600, "WSPR",    "12m",  "Wereld",  "Standaard 12m"),
    (28124.600, "WSPR",    "10m",  "Wereld",  "Standaard 10m"),
    (50293.000, "WSPR",    "6m",   "Wereld",  "Standaard 6m"),
    (70091.000, "WSPR",    "4m",   "Europa",  "4m (EU)"),
    (144488.600,"WSPR",    "2m",   "Wereld",  "Standaard 2m"),

    # JS8Call
    (1842.000,  "JS8Call", "160m", "Wereld",  ""),
    (3578.000,  "JS8Call", "80m",  "Wereld",  ""),
    (7078.000,  "JS8Call", "40m",  "Wereld",  "Standaard 40m"),
    (10130.000, "JS8Call", "30m",  "Wereld",  ""),
    (14078.000, "JS8Call", "20m",  "Wereld",  "Standaard 20m"),
    (18104.000, "JS8Call", "17m",  "Wereld",  ""),
    (21078.000, "JS8Call", "15m",  "Wereld",  ""),
    (24922.000, "JS8Call", "12m",  "Wereld",  ""),
    (28078.000, "JS8Call", "10m",  "Wereld",  ""),
    (50318.000, "JS8Call", "6m",   "Wereld",  ""),

    # MSK144 (meteor scatter, 2m)
    (144360.000,"MSK144",  "2m",   "Wereld",  "Meteor scatter"),
    (432360.000,"MSK144",  "70cm", "Wereld",  "Meteor scatter"),

    # Q65 (EME / meteor scatter)
    (50275.000, "Q65",     "6m",   "Wereld",  "EME / scatter"),
    (144175.000,"Q65",     "2m",   "Wereld",  "EME standaard"),
    (144110.000,"Q65",     "2m",   "Wereld",  "EME alternatief"),
    (432100.000,"Q65",     "70cm", "Wereld",  "EME standaard"),
    (1296100.000,"Q65",    "23cm", "Wereld",  "EME standaard"),

    # JT65 (HF EME legacy)
    (14076.000, "JT65",    "20m",  "Wereld",  "HF legacy"),
    (21076.000, "JT65",    "15m",  "Wereld",  "HF legacy"),
    (7076.000,  "JT65",    "40m",  "Wereld",  "HF legacy"),

    # JT9
    (14078.000, "JT9",     "20m",  "Wereld",  "Naast JT65"),
    (7078.000,  "JT9",     "40m",  "Wereld",  "Naast JT65"),
    (10138.000, "JT9",     "30m",  "Wereld",  ""),
]


# Regio's en opmerkingen in de tabel staan in het Nederlands; Engelse weergave
_REGION_EN = {"Wereld": "World", "Europa": "Europe"}
_NOTE_EN = {"Naast JT65": "Next to JT65", "EME standaard": "EME standard",
            "EME alternatief": "EME alternative", "JA regio": "JA region",
            "5 MHz kanalen": "5 MHz channels", "Alternatief EU": "Alternative EU"}


def _loc(text: str, table: dict) -> str:
    """Tabeltekst in de interfacetaal (Standaard/Alternatief … → Standard/Alternative …)."""
    from .i18n import get_language
    if get_language() == "nl" or not text:           # tabel is Nederlands; andere talen: Engels
        return text
    if text in table:
        return table[text]
    for nl, en in (("Standaard", "Standard"), ("Alternatief", "Alternative")):
        if text.startswith(nl):
            return en + text[len(nl):]
    return text
