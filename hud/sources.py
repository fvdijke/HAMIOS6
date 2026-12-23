"""
HAMIOS 6 — alle externe gegevensbronnen op één plek: wat ze leveren, waar ze
vandaan komen en hoe vaak ze ververst worden (aanpasbaar in Instellingen →
Resources). Core past de tijden toe (Core.apply_intervals), houdt per bron bij
wanneer het laatst gelukt is (Core.source_status) en ververst op verzoek
(Core.refresh_source).

Tijden staan in cfg.source_intervals {sleutel: waarde in de eenheid van de bron};
de NOAA-ronde blijft cfg.refresh_interval (minuten, 0 = uit), zoals in v5.
"""

from __future__ import annotations

from dataclasses import dataclass

UNIT_MIN = {"min": 1, "h": 60, "d": 1440}


@dataclass(frozen=True)
class Source:
    key: str
    name: str
    site: str               # website van de bron (alleen ter informatie)
    default: float = 0      # in de eenheid hieronder
    lo: float = 1
    hi: float = 60
    unit: str = "min"       # "min", "h" of "d"
    kind: str = "timed"     # "timed" | "live" (doorlopend) | "once" (één keer)
    can_off: bool = False   # 0 = niet automatisch

    def minutes(self, value: float) -> float:
        return float(value) * UNIT_MIN[self.unit]


SOURCES: list[Source] = [
    Source("noaa", "NOAA SWPC · HamQSL", "swpc.noaa.gov · hamqsl.com", 5, 1, 60, "min", can_off=True),
    Source("dx", "DX cluster (DXWatch)", "dxwatch.com", 2, 1, 30, "min"),
    Source("psk", "PSKReporter", "pskreporter.info", 5, 2, 60, "min"),
    Source("wspr", "WSPR (wspr.live)", "wspr.live", 5, 2, 60, "min"),
    Source("msk", "Meteor scatter (PSKReporter MSK144)", "pskreporter.info", 5, 5, 60, "min"),
    Source("iono", "Ionosondes (KC2G)", "prop.kc2g.com", 15, 5, 120, "min"),
    Source("propmap", "Propagation map", "HAMIOS · KC2G", 10, 5, 120, "min"),
    Source("weather", "Weather (NOAA GMGSI · RainViewer)", "nowcoast.noaa.gov · rainviewer.com", 10, 5, 120, "min"),
    Source("sun", "Sun images (NASA SDO · NOAA)", "sdo.gsfc.nasa.gov", 30, 10, 240, "min"),
    Source("lightning", "Lightning (Blitzortung)", "blitzortung.org", kind="live"),
    Source("tle", "Satellite orbits (TLE)", "db.satnogs.org · amsat.org · celestrak.org · tle.ivanstanojevic.me",
           24, 6, 168, "h", can_off=True),
    Source("fireballs", "Fireballs (NASA CNEOS)", "cneos.jpl.nasa.gov", 24, 6, 168, "h", can_off=True),
    Source("launches", "Rocket launches (Launch Library 2)", "thespacedevs.com", 30, 15, 240, "min", can_off=True),
    Source("sstv", "SSTV from space (ARISS)", "ariss.org · hamios.space", 12, 3, 168, "h", can_off=True),
    Source("eibi", "Broadcast schedule (EiBi)", "eibispace.de", 7, 1, 90, "d", can_off=True),
    Source("cty", "DXCC country list (cty.dat)", "country-files.com", 30, 7, 365, "d"),
    Source("update", "Update check (HAMIOS)", "hamios.space", 6, 1, 48, "h", can_off=True),
    Source("maps", "World maps and coastlines (NASA · Natural Earth)", "commons.wikimedia.org · naturalearthdata.com",
           kind="once"),
]
BY_KEY = {s.key: s for s in SOURCES}


def value(cfg, key: str) -> float:
    """Ingestelde waarde (in de eenheid van de bron)."""
    s = BY_KEY[key]
    if key == "noaa":
        return float(getattr(cfg, "refresh_interval", s.default))
    v = (getattr(cfg, "source_intervals", None) or {}).get(key, s.default)
    try:
        v = float(v)
    except (TypeError, ValueError):
        v = s.default
    if v <= 0 and s.can_off:
        return 0.0
    return min(max(v, s.lo), s.hi)


def set_value(cfg, key: str, v: float):
    s = BY_KEY[key]
    v = 0 if (v <= 0 and s.can_off) else min(max(float(v), s.lo), s.hi)
    if key == "noaa":
        cfg.refresh_interval = int(v)
        return
    d = dict(getattr(cfg, "source_intervals", None) or {})
    d[key] = int(v) if float(v).is_integer() else v
    cfg.source_intervals = d


def minutes(cfg, key: str) -> float:
    """Ingestelde tijd in minuten (0 = niet automatisch)."""
    return BY_KEY[key].minutes(value(cfg, key))


def reset(cfg):
    cfg.source_intervals = {}
    cfg.refresh_interval = int(BY_KEY["noaa"].default)
