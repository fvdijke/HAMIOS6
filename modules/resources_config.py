"""HAMIOS - Online Resource Configuration

Central definition of all monitored resources with customizable URLs.
Used by splash screen, resource monitor, and settings resource tab.
"""

import json
import os
import datetime
from ._appdir import APP_DIR as _HERE

_RESOURCES_FILE = os.path.join(_HERE, "config", "hamios_resources.json")


def _last_sunday(year: int, month: int) -> datetime.date:
    d = datetime.date(year, month, 31)               # maart en oktober hebben 31 dagen
    return d - datetime.timedelta(days=(d.weekday() + 1) % 7)


def eibi_season(day: datetime.date) -> str:
    """Omroepseizoen: 'a27' (zomer) loopt van de laatste zondag van maart tot die van oktober,
    'b27' (winter) van oktober 2027 tot maart 2028. De winterlijst houdt dus na nieuwjaar het
    jaartal waarin hij begon."""
    if day < _last_sunday(day.year, 3):
        return f"b{(day.year - 1) % 100:02d}"
    return f"{'a' if day < _last_sunday(day.year, 10) else 'b'}{day.year % 100:02d}"


def get_eibi_url(day: datetime.date | None = None) -> str:
    """URL van de EiBi-lijst van het lopende omroepseizoen."""
    day = day or datetime.datetime.now(datetime.timezone.utc).date()
    return f"http://www.eibispace.de/dx/sked-{eibi_season(day)}.csv"

# Default resources matching splash screen checks
# Uses "web_" prefix keys to match HAMIOS5.py splash screen resource keys
DEFAULT_RESOURCES = {
    # Solar & Ionosphere
    "web_noaa_swpc": {
        "name": "NOAA SWPC",
        "category": "Solar & Ionosphere",
        "url": "https://services.swpc.noaa.gov/products/summary/solar-wind-speed.json",
        "description": "Solar wind speed, magnetic field, Kp index",
        "method": "GET",
    },
    "web_hamqsl": {
        "name": "HamQSL",
        "category": "Solar & Ionosphere",
        "url": "https://www.hamqsl.com/solarxml.php",
        "description": "Solar flux index and parameters",
        "method": "GET",
    },
    # Satellites — TLE-bronnen (zie tle_sources.py). Niet in de opstartcontrole:
    # TLE wordt alleen handmatig (↻) en rate-limited opgehaald.
    "web_satnogs": {
        "name": "SatNOGS DB",
        "category": "Satellites",
        "url": "https://db.satnogs.org/",
        "description": "TLE data: ISS, weather satellites, CubeSats",
        "method": "HEAD",
    },
    "web_amsat": {
        "name": "AMSAT",
        "category": "Satellites",
        "url": "https://www.amsat.org/",
        "description": "TLE data: active amateur satellites",
        "method": "HEAD",
    },
    # Weak Signal Propagation
    "web_wsprnet": {
        # Sleutel ongewijzigd (opstartscherm); data komt sinds v5.7 van wspr.live
        "name": "wspr.live",
        "category": "Weak Signal Propagation",
        "url": "https://db1.wspr.live/?query=SELECT%201",
        "description": "WSPR spots (database of all WSPRnet spots)",
        "method": "GET",
    },
    # DX Spotting
    "web_dxwatch": {
        "name": "DXWatch",
        "category": "DX Spotting",
        "url": "https://dxwatch.com/dxsd1/s.php?s=0&r=100&cdxc=0",
        "description": "Real-time DX cluster spots",
        "method": "GET",
    },
    "web_pskreporter": {
        "name": "PSK Reporter",
        "category": "DX Spotting",
        "url": "https://pskreporter.info/cgi-bin/pskquery5.pl?encap=0&callback=_",
        "description": "Digital mode propagation reports",
        "method": "GET",
        # Opstartcontrole op de homepage: de zoekopdracht valt onder de limiet van
        # één per 5 minuten (anders HTTP 429 — ook voor de echte ophaalronde)
        "probe_url": "https://pskreporter.info/",
    },
    # Lightning
    "web_blitzortung": {
        "name": "Blitzortung",
        "category": "Lightning",
        "url": "https://www.blitzortung.org/",
        "description": "Real-time worldwide lightning detection",
        "method": "HEAD",
    },
    # Broadcast Schedules
    "web_eibi": {
        "name": "EIBI Space",
        "category": "Broadcast Schedules",
        "url": get_eibi_url(),
        "description": "Shortwave broadcast schedules (seasonal schedule)",
        "method": "GET",
    },
    # Map Data
    "web_wikimedia": {
        "name": "Wikimedia",
        "category": "Map Data",
        "url": "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8f/Whole_world_-_land_and_oceans_12000.jpg/1920px-Whole_world_-_land_and_oceans_12000.jpg",
        "description": "NASA Blue Marble world map",
        "method": "GET",
        "probe_method": "HEAD",          # opstartcontrole: niet elke keer ~300 KB downloaden
    },
}


class ResourceConfig:
    """Manage custom resource URLs."""

    @staticmethod
    def load_resources() -> dict:
        """Laad custom resource URLs of gebruik defaults."""
        try:
            if os.path.exists(_RESOURCES_FILE):
                with open(_RESOURCES_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass
        return DEFAULT_RESOURCES.copy()

    @staticmethod
    def save_resources(resources: dict):
        """Sla custom resource URLs op."""
        try:
            with open(_RESOURCES_FILE, "w", encoding="utf-8") as f:
                json.dump(resources, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Failed to save resources: {e}")

