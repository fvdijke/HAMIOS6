"""
HAMIOS 6 — rekenwerk voor de Console (geen widgets, los te testen).

  workable   DX-spots gerangschikt op de kans op een verbinding vanaf de QTH
             (padmodel voor de band van de spot), met richting en afstand
  outlook    kans op het pad naar één station, de komende uren per half uur
  parse_freq tekst die je intypt ('14.074', '14074', '7.1 MHz') → Hz
"""

from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass

from modules import propagation as P

from .bands import band_of


@dataclass
class Workable:
    call: str
    lat: float
    lon: float
    freq_khz: float
    band: str
    pct: int
    bearing: float
    km: int
    spotter: str = ""
    entity: str = ""
    heard: str = ""                 # tijd (UTC "HH:MM") van de laatste spot


def _band_mhz(band: str) -> float:
    return dict(P.BANDS).get(band, 14.0)


def workable(raw_spots: list, lat: float, lon: float, engine, snr_db: float = 0.0,
             now: _dt.datetime | None = None, limit: int = 12) -> list[Workable]:
    """raw_spots: tuples uit DXSpotsLayer._raw_spots
    (dx_lat, dx_lon, call, freq_khz, de_lat, de_lon, spotter).
    Eén regel per call (de laatste spot), hoogste kans eerst."""
    now = now or _dt.datetime.now(_dt.timezone.utc)
    by_call: dict[str, tuple] = {}
    for r in raw_spots:
        if len(r) >= 4 and r[2]:
            by_call[r[2]] = r                          # later in de lijst = recenter
    out: list[Workable] = []
    known = dict(P.BANDS)
    for call, r in by_call.items():
        dlat, dlon, _c, fkhz = r[0], r[1], r[2], float(r[3] or 0)
        band = band_of(int(fkhz * 1000))
        if not band or band not in known:
            continue
        det = engine.path_detail(lat, lon, dlat, dlon, now, snr_db, bands=[(band, _band_mhz(band))])
        out.append(Workable(call, dlat, dlon, fkhz, band, int(det["pct"].get(band, 0)),
                            round(P.bearing_deg(lat, lon, dlat, dlon)), int(det["km"]),
                            r[6] if len(r) > 6 else ""))
    out.sort(key=lambda w: (-w.pct, -w.km))
    return out[:limit]


def outlook(lat: float, lon: float, tlat: float, tlon: float, band: str, engine,
            snr_db: float = 0.0, hours: int = 6, now: _dt.datetime | None = None) -> list[int]:
    """Kans (%) per half uur voor de komende `hours` uur op het pad naar (tlat, tlon)."""
    now = now or _dt.datetime.now(_dt.timezone.utc)
    bands = [(band, _band_mhz(band))]
    return [int(engine.path_detail(lat, lon, tlat, tlon, now + _dt.timedelta(minutes=30 * i),
                                   snr_db, bands=bands)["pct"].get(band, 0))
            for i in range(hours * 2)]


_NUM = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(mhz|khz|hz)?\s*$", re.I)


def parse_freq(text: str) -> int | None:
    """'14.074' → 14 074 000 · '14074' → 14 074 000 (kHz) · '7.1 MHz' · '3573 kHz'.
    Zonder eenheid: < 1000 = MHz, anders kHz. None als het niet te lezen is."""
    m = _NUM.match(text or "")
    if not m:
        return None
    v = float(m.group(1).replace(",", "."))
    unit = (m.group(2) or "").lower()
    if unit == "hz":
        hz = v
    elif unit == "khz" or (not unit and v >= 1000):
        hz = v * 1000
    else:
        hz = v * 1_000_000
    hz = int(round(hz))
    return hz if 100_000 <= hz <= 470_000_000 else None
