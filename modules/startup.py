"""HAMIOS — welke bestanden HAMIOS gebruikt en of ze er zijn (Instellingen → Over)."""

import os

from ._appdir import APP_DIR


# ── Bestandsdefinities ────────────────────────────────────────────────────────

_WORLDMAP  = os.path.join(APP_DIR, "worldmap_eq.jpg")
_CONFIG    = os.path.join(APP_DIR, "config", "hamios_config.json")
_PROFILES  = os.path.join(APP_DIR, "config", "hamios_profiles.json")
_SPY       = os.path.join(APP_DIR, "config", "hamios_spy_stations.json")
_HISTORY   = os.path.join(APP_DIR, "config", "HAMIOS_history.csv")
_TLE       = os.path.join(APP_DIR, "config", "hamios_tle.json")
_EIBI_CSV  = os.path.join(APP_DIR, "config", "hamios_eibi.csv")
_EIBI_META = os.path.join(APP_DIR, "config", "hamios_eibi_meta.json")


def file_status() -> list[dict]:
    """
    Geeft een lijst van alle HAMIOS-bestanden met hun status.
    Gebruikt in Instellingen → Over voor diagnostiek.
    """
    files = [
        (_WORLDMAP,  "worldmap_eq.jpg",       "Vereist"),
        (_CONFIG,    "config/hamios_config.json",     "Configuratie"),
        (_PROFILES,  "config/hamios_profiles.json",   "Profielen"),
        (_SPY,       "config/hamios_spy_stations.json","SpyStations"),
        (_HISTORY,   "config/HAMIOS_history.csv",     "Band history"),
        (_TLE,       "config/hamios_tle.json",        "Satelliet TLE"),
        (_EIBI_CSV,  "config/hamios_eibi.csv",        "EIBI cache"),
        (_EIBI_META, "config/hamios_eibi_meta.json",  "EIBI metadata"),
    ]
    result = []
    for path, name, label in files:
        exists = os.path.exists(path)
        size   = os.path.getsize(path) if exists else 0
        result.append({
            "name":   name,
            "label":  label,
            "path":   path,
            "exists": exists,
            "optional": path == _PROFILES,      # bestaat pas na het eerste opgeslagen profiel: geen fout
            "size_kb": round(size / 1024, 1),
        })
    return result
