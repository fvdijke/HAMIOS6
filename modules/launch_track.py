"""
HAMIOS 6.0.12 — geschatte grondbaan van een raket na de lancering.

Live telemetrie van raketten is niet vrij beschikbaar. Deze module schat waar een
raket ongeveer vliegt, uit:
  - de lanceerplaats (Launch Library 2: breedte/lengte van het platform);
  - de baan van de missie (ISS, SSO, polair, GTO …) → inclinatie → lanceerrichting
    (azimut = asin(cos i / cos φ));
  - een eenvoudig klimmodel: in ~9 minuten ~1900 km verder (zoals een Falcon 9 bij
    het afslaan van de tweede trap), daarna een baan van ~92 minuten, met de aarde
    die onder de baan door draait.

Het is nadrukkelijk een schatting: geschikt om te zien welke kant de raket op gaat
en waar hij ongeveer is, niet om een antenne op te richten.
"""

from __future__ import annotations

import math

R_EARTH_KM = 6371.0
ASCENT_S = 540.0                # tot de baan bereikt is (~9 min)
ASCENT_KM = 1900.0              # afstand over de grond tot dan
ORBIT_S = 5520.0                # omlooptijd lage baan (~92 min)
SIDEREAL_S = 86164.0
TRACK_S = 45 * 60               # zo lang na T-0 tonen

# inclinatie per baansoort (LL2 orbit.abbrev); None = onbekend → zo oostelijk mogelijk
ORBIT_INCL = {
    "ISS": 51.64, "SSO": 97.6, "PO": 90.0, "Polar": 90.0, "MEO": 55.0,
    "GTO": None, "GSO": None, "GEO": None, "LEO": None, "SO": None,
}
# platformen die (ook voor prograde banen) naar het zuiden lanceren
SOUTHWARD = ("vandenberg", "mahia", "wenchang", "taiyuan")


def inclination(orbit: str, mission: str = "") -> float | None:
    if "iss" in (mission or "").lower() or "tiangong" in (mission or "").lower():
        return 51.64 if "iss" in mission.lower() else 41.5
    return ORBIT_INCL.get((orbit or "").strip(), None)


def azimuth(lat: float, incl: float | None, southward: bool = False) -> float:
    """Lanceerrichting in graden (0 = noord, 90 = oost)."""
    cl = math.cos(math.radians(lat))
    if incl is None or cl <= 1e-6:
        return 90.0                          # onbekend: oost (for_launch kiest zuid voor zuidplatformen)
    r = math.cos(math.radians(incl)) / cl
    if abs(r) > 1:                          # inclinatie lager dan de breedte: zo oostelijk mogelijk
        return 90.0
    beta = math.degrees(math.asin(r))        # prograde: 0..90 (noordoost), retrograde: -90..0
    if incl > 90:                            # retrograde (SSO): naar het zuiden, iets west
        return (180.0 - beta) % 360
    return (180.0 - beta) if southward else beta


def destination(lat: float, lon: float, az: float, dist_km: float) -> tuple[float, float]:
    """Punt op dist_km langs een grootcirkel vanaf lat/lon in richting az."""
    d = dist_km / R_EARTH_KM
    la1, lo1, a = math.radians(lat), math.radians(lon), math.radians(az)
    la2 = math.asin(math.sin(la1) * math.cos(d) + math.cos(la1) * math.sin(d) * math.cos(a))
    lo2 = lo1 + math.atan2(math.sin(a) * math.sin(d) * math.cos(la1),
                           math.cos(d) - math.sin(la1) * math.sin(la2))
    lon2 = (math.degrees(lo2) + 540) % 360 - 180
    return math.degrees(la2), lon2


def downrange_km(t: float) -> float:
    """Afstand over de grond t seconden na T-0 (klim kwadratisch, daarna de baan)."""
    if t <= 0:
        return 0.0
    if t <= ASCENT_S:
        return ASCENT_KM * (t / ASCENT_S) ** 2
    return ASCENT_KM + 2 * math.pi * R_EARTH_KM * (t - ASCENT_S) / ORBIT_S


def position(lat: float, lon: float, az: float, t: float) -> tuple[float, float]:
    """Geschatte plek t seconden na T-0 (de aarde draait eronder door)."""
    la, lo = destination(lat, lon, az, downrange_km(t))
    lo -= 360.0 * max(0.0, t) / SIDEREAL_S
    return la, (lo + 540) % 360 - 180


def track(lat: float, lon: float, az: float, until_s: float = TRACK_S,
          step_s: float = 20.0) -> list[tuple[float, float]]:
    pts = []
    t = 0.0
    while t <= until_s + 1e-6:
        pts.append(position(lat, lon, az, t))
        t += step_s
    return pts


def for_launch(x: dict) -> dict | None:
    """Alles om een lancering te tekenen, of None zonder lanceerplaats."""
    lat, lon = x.get("lat"), x.get("lon")
    if lat is None or lon is None:
        return None
    loc = f"{x.get('pad', '')} {x.get('location', '')}".lower()
    south = any(s in loc for s in SOUTHWARD) or lat < -20
    incl = inclination(x.get("orbit", ""), x.get("mission", ""))
    az = azimuth(lat, incl, south)
    if incl is None and south:
        az = 180.0                          # b.v. Vandenberg zonder bekende baan: zuid
    return {"lat": lat, "lon": lon, "az": az, "incl": incl}
