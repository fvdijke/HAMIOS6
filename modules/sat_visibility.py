"""
HAMIOS 6.0.13 — is een satelliet met het oog te zien, en hoe helder?

Een satelliet is te zien als:
  - hij boven de horizon staat (vanaf 10°: lager verdwijnt hij in de nevel);
  - hij zelf in de zon staat (niet in de schaduw van de aarde);
  - het bij de QTH donker genoeg is: de zon minstens 6° onder de horizon
    (burgerlijke schemering voorbij);
  - en hij helder genoeg is: magnitude ≤ 6 (grens van het blote oog onder een
    donkere hemel; in de stad eerder ~4).

Helderheid (magnitude, lager = helderder) uit de standaardmagnitude: hoe helder
de satelliet is op 1000 km afstand en half verlicht (fasehoek 90°):

    m = m_std + 5·log10(d / 1000) − 2,5·log10(sin φ + (π − φ)·cos φ)

met d de afstand in km en φ de fasehoek (zon – satelliet – waarnemer; 0° = vol
verlicht). Standaardmagnitudes zijn benaderingen (waarnemingen van amateurs,
o.a. de lijsten achter Heavens-Above); een satelliet die niet in de lijst staat
heeft een onbekende helderheid: dan zeggen we alleen of hij in de zon staat terwijl
het donker is. De schaduw van de aarde is een cilinder (verschil met de echte
kernschaduw: enkele seconden bij in- en uittreden).
"""

from __future__ import annotations

import datetime as _dt
import math
from dataclasses import dataclass

from .propagation import sun_position
from .sat_passes import R_EARTH, look_angles, sat_ecef

MIN_EL = 10.0                 # lager: nevel en horizon
SUN_MAX_ALT = -6.0            # zon dieper dan dit: donker genoeg
EYE_LIMIT = 6.0               # magnitude: grens blote oog (donkere hemel)

# Standaardmagnitude (1000 km, half verlicht) per NORAD-nummer; benaderingen.
STD_MAG_ID = {
    25544: -1.8,    # ISS (ZARYA)
    48274: -0.5,    # CSS (TIANHE): Chinees ruimtestation met modules
    20580: 2.2,     # HST
    25994: 3.5,     # TERRA
    27424: 3.5,     # AQUA
    28654: 4.5,     # NOAA 18
    33591: 4.5,     # NOAA 19
    25338: 4.5,     # NOAA 15
    40069: 4.5,     # METEOR-M 2
    44387: 4.5,     # METEOR-M2 2
    57166: 4.5,     # METEOR-M2 3
    43013: 4.0,     # NOAA 20
    54234: 4.0,     # NOAA 21
    37849: 4.0,     # SUOMI NPP
    39084: 4.5,     # LANDSAT 8
    49260: 4.5,     # LANDSAT 9
}
# Naar naamdeel (hoofdletters), als het nummer niet in de lijst staat.
STD_MAG_NAME = (
    ("ISS", -1.8),
    ("TIANHE", -0.5),
    ("CSS", -0.5),
    ("HST", 2.2),
    ("HUBBLE", 2.2),
    ("STARLINK", 5.0),
    ("ONEWEB", 7.5),
)


def std_mag(name: str, line1: str = "") -> float | None:
    """Standaardmagnitude van een satelliet, of None als die onbekend is."""
    try:
        norad = int(line1[2:7])
    except (ValueError, IndexError):
        norad = None
    if norad in STD_MAG_ID:
        return STD_MAG_ID[norad]
    up = (name or "").upper()
    for part, m in STD_MAG_NAME:
        if part == "ISS":                         # niet "ISS" in "MISSION" o.i.d.
            if up == "ISS" or up.startswith("ISS ") or up.startswith("ISS("):
                return m
        elif part in up:
            return m
    return None


def sun_dir(t: _dt.datetime) -> tuple[float, float, float]:
    """Eenheidsvector naar de zon in dezelfde aardvaste assen als sat_ecef."""
    decl, slon, _ = sun_position(t)
    d, lo = math.radians(decl), math.radians(slon)
    return math.cos(d) * math.cos(lo), math.cos(d) * math.sin(lo), math.sin(d)


def sun_alt(lat: float, lon: float, t: _dt.datetime) -> float:
    """Hoogte van de zon (°) boven de horizon bij (lat, lon)."""
    decl, slon, _ = sun_position(t)
    la, d = math.radians(lat), math.radians(decl)
    h = math.radians(lon - slon)
    s = math.sin(la) * math.sin(d) + math.cos(la) * math.cos(d) * math.cos(h)
    return math.degrees(math.asin(max(-1.0, min(1.0, s))))


def sunlit(sat: tuple[float, float, float], sun: tuple[float, float, float]) -> bool:
    """Staat de satelliet in de zon (buiten de cilindrische schaduw van de aarde)?"""
    along = sat[0] * sun[0] + sat[1] * sun[1] + sat[2] * sun[2]
    if along >= 0:                                 # aan de dagkant van de aarde
        return True
    r2 = sat[0] ** 2 + sat[1] ** 2 + sat[2] ** 2
    return r2 - along * along > R_EARTH * R_EARTH


def phase_angle(sat, sun, lat: float, lon: float) -> float:
    """Fasehoek (rad): hoek bij de satelliet tussen de zon en de waarnemer."""
    la, lo = math.radians(lat), math.radians(lon)
    obs = (R_EARTH * math.cos(la) * math.cos(lo), R_EARTH * math.cos(la) * math.sin(lo),
           R_EARTH * math.sin(la))
    to_obs = (obs[0] - sat[0], obs[1] - sat[1], obs[2] - sat[2])
    n = math.sqrt(sum(c * c for c in to_obs)) or 1.0
    c = (to_obs[0] * sun[0] + to_obs[1] * sun[1] + to_obs[2] * sun[2]) / n
    return math.acos(max(-1.0, min(1.0, c)))


def magnitude(m_std: float, dist_km: float, phase: float) -> float:
    f = math.sin(phase) + (math.pi - phase) * math.cos(phase)
    f = max(f, 1e-4)                               # tegenlicht: vrijwel onzichtbaar
    return m_std + 5 * math.log10(max(dist_km, 1.0) / 1000.0) - 2.5 * math.log10(f)


@dataclass
class Seen:
    """Hoe de satelliet er op één moment voor staat."""
    el: float                    # elevatie °
    lit: bool                    # in de zon
    dark: bool                   # zon ≥ 6° onder de horizon bij de QTH
    mag: float | None            # geschatte magnitude (None = onbekend of niet in de zon)

    @property
    def visible(self) -> bool:
        """Met het oog te zien (bij onbekende helderheid: belicht in het donker)."""
        return (self.el >= MIN_EL and self.lit and self.dark
                and (self.mag is None or self.mag <= EYE_LIMIT))

    @property
    def reason(self) -> str:
        """Kort waarom niet: 'low', 'day', 'shadow', 'faint' of '' (wel te zien)."""
        if self.el < MIN_EL:
            return "low"
        if not self.dark:
            return "day"
        if not self.lit:
            return "shadow"
        if self.mag is not None and self.mag > EYE_LIMIT:
            return "faint"
        return ""


def seen_at(line1: str, line2: str, lat: float, lon: float, t: _dt.datetime,
            m_std: float | None) -> Seen:
    sat = sat_ecef(line1, line2, t)
    sun = sun_dir(t)
    _, el, dist = look_angles(sat, lat, lon)
    lit = sunlit(sat, sun)
    mag = magnitude(m_std, dist, phase_angle(sat, sun, lat, lon)) if (lit and m_std is not None) else None
    return Seen(el, lit, sun_alt(lat, lon, t) <= SUN_MAX_ALT, mag)


@dataclass
class PassVis:
    """Zichtbaarheid tijdens één overkomst."""
    start: _dt.datetime          # eerste moment te zien
    end: _dt.datetime            # laatste moment te zien
    mag: float | None            # helderste magnitude in die tijd (None = onbekend)


def pass_visibility(line1: str, line2: str, lat: float, lon: float, p,
                    m_std: float | None, step_s: int = 10) -> PassVis | None:
    """Wanneer en hoe helder de overkomst p met het oog te zien is, of None."""
    if p.max_el < MIN_EL:
        return None
    # snel: overdag (zon hoog bij AOS én LOS en TCA) nooit te zien
    if all(sun_alt(lat, lon, t) > SUN_MAX_ALT for t in (p.aos, p.tca, p.los)):
        return None
    start = end = None
    best = None
    t = p.aos
    step = _dt.timedelta(seconds=step_s)
    while t <= p.los:
        s = seen_at(line1, line2, lat, lon, t, m_std)
        if s.visible:
            start = start or t
            end = t
            if s.mag is not None and (best is None or s.mag < best):
                best = s.mag
        t += step
    if start is None:
        return None
    return PassVis(start, end, best)


def annotate(passes, tles: dict, lat: float, lon: float):
    """Zet p.vis op elke overkomst: PassVis als hij te zien is, anders False."""
    for p in passes:
        tle = tles.get(p.name)
        if not tle:
            continue
        try:
            p.vis = pass_visibility(tle[0], tle[1], lat, lon, p, std_mag(p.name, tle[0])) or False
        except (ValueError, ZeroDivisionError):
            p.vis = False
    return passes


def fmt_mag(m: float) -> str:
    """Magnitude met één decimaal en een echt minteken: −2,1 (nl) of −2.1 (en)."""
    from .i18n import get_language
    s = f"{m:.1f}".replace("-", "−")
    return s.replace(".", ",") if get_language() in ("nl", "de", "fr") else s
